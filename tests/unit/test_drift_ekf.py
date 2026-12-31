"""Tests for Q6: env_service conventions, leeway, EKF NEES (100 seeds), ensemble polygons, ocean truth."""
import math

import httpx
import numpy as np
from shapely.geometry import shape

from seabeacon.common.config import DriftCfg, EkfCfg, EnvCfg
from seabeacon.common.geo import latlon_to_enu
from seabeacon.common.types import Fix, GnssFix
from seabeacon.drift.ensemble import run_ensemble
from seabeacon.drift.env_service import EnvService, SyntheticEnvField, current_to_uv, wind_from_to_uv
from seabeacon.drift.leeway import leeway_velocity, load_leeway_class
from seabeacon.est.consistency import nees_2d
from seabeacon.est.ekf import EKF
from seabeacon.scenario.ocean import simulate_synthetic_ocean


def test_wind_from_and_current_to_conventions():
    # Wind FROM North (0 deg) blows SOUTH -> (0, -speed)
    u, v = wind_from_to_uv(10.0, 0.0)
    assert abs(u) < 1e-9 and math.isclose(v, -10.0, rel_tol=1e-9)
    # Wind FROM East (90 deg) blows WEST -> (-speed, 0)
    u, v = wind_from_to_uv(10.0, 90.0)
    assert math.isclose(u, -10.0, rel_tol=1e-9) and abs(v) < 1e-9
    # Current TO North (0 deg) -> (0, +speed)
    uc, vc = current_to_uv(0.5, 0.0)
    assert abs(uc) < 1e-9 and math.isclose(vc, 0.5, rel_tol=1e-9)
    # Current TO East (90 deg) -> (+speed, 0)
    uc, vc = current_to_uv(0.5, 90.0)
    assert math.isclose(uc, 0.5, rel_tol=1e-9) and abs(vc) < 1e-9


def test_env_service_mocked_http_cache_and_synthetic_fallback(tmp_path):
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/forecast"):
            assert request.url.params.get("wind_speed_unit") == "ms"
            return httpx.Response(
                200,
                json={
                    "hourly": {
                        "time": ["2026-12-30T00:00", "2026-12-30T01:00"],
                        "wind_speed_10m": [10.0, 10.0],
                        "wind_direction_10m": [90.0, 90.0],
                    }
                },
            )
        return httpx.Response(
            200,
            json={
                "hourly": {
                    "time": ["2026-12-30T00:00", "2026-12-30T01:00"],
                    "ocean_current_velocity": [0.5, 0.5],
                    "ocean_current_direction": [0.0, 0.0],
                }
            },
        )

    client = httpx.Client(transport=httpx.MockTransport(handler))
    cfg = EnvCfg(cache_dir=str(tmp_path / "cache"))
    svc = EnvService(cfg, client=client)
    field = svc.load_field(13.0, 82.0)
    assert field.source == "OPEN-METEO"
    s = field.sample(1798588800.0 + 1800.0, 13.0, 82.0)
    assert math.isclose(s.u_w, -10.0, abs_tol=1e-6)
    assert math.isclose(s.v_c, 0.5, abs_tol=1e-6)

    # Offline reads cache
    cached_field = svc.load_field(13.0, 82.0, offline=True)
    assert cached_field.source == "CACHE"

    # Uncached offline falls back to SYNTHETIC
    synth_field = svc.load_field(14.5, 83.5, offline=True)
    assert synth_field.source == "SYNTHETIC"


def test_leeway_published_class_analytic_checks():
    lw = load_leeway_class("fishing_vessel_default")
    assert lw.obj_key == "FISHING-VESSEL-1"
    # Zero wind -> pure current
    u, v = leeway_velocity(0.3, -0.2, 0.0, 0.0, lw, sign=1.0)
    assert math.isclose(u, 0.3) and math.isclose(v, -0.2)
    # Pure northward wind (10 m/s): right = +East, left = -East
    ur, vr = leeway_velocity(0.0, 0.0, 0.0, 10.0, lw, sign=+1.0)
    ul, vl = leeway_velocity(0.0, 0.0, 0.0, 10.0, lw, sign=-1.0)
    assert math.isclose(vr, lw.dw_offset_mps + lw.dw_slope * 10.0, rel_tol=1e-9)
    assert math.isclose(vl, vr, rel_tol=1e-9)
    assert ur > 0 and ul < 0 and math.isclose(ur, -ul, rel_tol=1e-9)


def test_ekf_nees_100_seeds_and_error_ordering():
    lw = load_leeway_class("fishing_vessel_default")
    ekf_cfg = EkfCfg()
    t0 = 1798588800.0
    ref_lat, ref_lon = 13.0, 82.0

    # 1) Filter NEES consistency over 100 matched linear-Gaussian+drift seeded runs (AC-05)
    nees_samples = []
    for seed in range(100):
        rng = np.random.default_rng(1000 + seed)
        env = SyntheticEnvField(ref_lat_deg=ref_lat, ref_lon_deg=ref_lon)
        # True state evolves with matching process model so NEES checks EKF math & covariance propagation
        true_x = np.array([0.0, 0.0, float(rng.normal(0.0, ekf_cfg.p0_bias_mps)), float(rng.normal(0.0, ekf_cfg.p0_bias_mps))])
        ekf = EKF(ekf_cfg, beacon_id=1, ref_lat_deg=ref_lat, ref_lon_deg=ref_lon, t_utc=t0, leeway_class=lw)
        for k in range(1, 25):
            tk = t0 + k * ekf_cfg.step_s
            ev = env.sample(tk - ekf_cfg.step_s, ref_lat, ref_lon)
            u_m, v_m = leeway_velocity(ev.u_c, ev.v_c, ev.u_w, ev.v_w, lw, sign=0.0)
            true_x[0] += (u_m + true_x[2]) * ekf_cfg.step_s + float(rng.normal(0.0, ekf_cfg.q_pos_m))
            true_x[1] += (v_m + true_x[3]) * ekf_cfg.step_s + float(rng.normal(0.0, ekf_cfg.q_pos_m))
            true_x[2] += float(rng.normal(0.0, ekf_cfg.q_bias_mps))
            true_x[3] += float(rng.normal(0.0, ekf_cfg.q_bias_mps))
            ekf.predict(tk, env)
            if k % 2 == 0:
                from seabeacon.common.geo import enu_to_latlon

                la_z, lo_z, _ = enu_to_latlon(
                    true_x[0] + float(rng.normal(0.0, 12.0)),
                    true_x[1] + float(rng.normal(0.0, 12.0)),
                    ref_lat,
                    ref_lon,
                )
                ekf.update(GnssFix(beacon_id=1, t_utc=tk, lat=float(la_z), lon=float(lo_z), hacc_m=12.0, source="gnss"))
        st = ekf.state()
        nees_samples.append(nees_2d(st.x[:2] - true_x[:2], st.P[:2, :2]))
    mean_nees = float(np.mean(nees_samples))
    assert 1.5 <= mean_nees <= 2.6, f"EKF NEES mean {mean_nees:.3f} outside [1.5, 2.6]"

    # 2) Error ordering: static > model_only > EKF (GNSS-only) > EKF + Doppler (40 seeds)
    err_static, err_model, err_ekf, err_ekf_dop = [], [], [], []
    t_loss = 3.0 * 3600.0
    for seed in range(40):
        oc = simulate_synthetic_ocean(seed, t0_utc=t0, ref_lat_deg=ref_lat, ref_lon_deg=ref_lon, forecast_leeway=lw)
        rng = np.random.default_rng(5000 + seed)
        # Model-only
        ekf_m = EKF(ekf_cfg, beacon_id=1, ref_lat_deg=ref_lat, ref_lon_deg=ref_lon, t_utc=t0, leeway_class=lw)
        ekf_g = EKF(ekf_cfg, beacon_id=1, ref_lat_deg=ref_lat, ref_lon_deg=ref_lon, t_utc=t0, leeway_class=lw)
        ekf_d = EKF(ekf_cfg, beacon_id=1, ref_lat_deg=ref_lat, ref_lon_deg=ref_lon, t_utc=t0, leeway_class=lw)
        next_pass = t0 + t_loss + 1200.0
        for k in range(1, len(oc.times_utc)):
            tk = float(oc.times_utc[k])
            ekf_m.predict(tk, oc.forecast_env)
            ekf_g.predict(tk, oc.forecast_env)
            ekf_d.predict(tk, oc.forecast_env)
            if tk - t0 <= t_loss and k % 2 == 0:
                la_z = float(oc.lats[k] + rng.normal(0.0, 10.0 / 111320.0))
                lo_z = float(oc.lons[k] + rng.normal(0.0, 10.0 / (111320.0 * math.cos(math.radians(ref_lat)))))
                gf = GnssFix(beacon_id=1, t_utc=tk, lat=la_z, lon=lo_z, hacc_m=10.0, source="gnss")
                ekf_g.update(gf)
                ekf_d.update(gf)
            elif tk - t0 > t_loss and tk >= next_pass:
                from seabeacon.common.geo import enu_to_latlon

                de, dn = float(rng.normal(0.0, 1200.0)), float(rng.normal(0.0, 1800.0))
                la_d, lo_d, _ = enu_to_latlon(oc.east_m[k] + de, oc.north_m[k] + dn, ref_lat, ref_lon)
                dfix = Fix(
                    beacon_id=1,
                    t_utc=tk,
                    source="doppler",
                    lat=float(la_d),
                    lon=float(lo_d),
                    cov_en_m2=np.diag([1200.0**2, 1800.0**2]),
                    sig_along_m=1200.0,
                    sig_cross_m=1800.0,
                    ambiguity="resolved",
                )
                ekf_d.update(dfix)
                next_pass += 6000.0
        tx, ty = float(oc.east_m[-1]), float(oc.north_m[-1])
        err_static.append(math.hypot(tx, ty))
        err_model.append(math.hypot(ekf_m.x[0] - tx, ekf_m.x[1] - ty))
        err_ekf.append(math.hypot(ekf_g.x[0] - tx, ekf_g.x[1] - ty))
        err_ekf_dop.append(math.hypot(ekf_d.x[0] - tx, ekf_d.x[1] - ty))

    assert np.median(err_static) > np.median(err_model) > np.median(err_ekf) > np.median(err_ekf_dop), (
        f"Ordering failed: static={np.median(err_static):.0f} model={np.median(err_model):.0f} "
        f"ekf={np.median(err_ekf):.0f} ekf+dop={np.median(err_ekf_dop):.0f}"
    )


def test_ensemble_polygons_valid_and_growing_with_uncertainty():
    lw = load_leeway_class("fishing_vessel_default")
    env = SyntheticEnvField()
    ekf_cfg = EkfCfg()
    ekf = EKF(ekf_cfg, beacon_id=1, ref_lat_deg=13.0, ref_lon_deg=82.0, t_utc=1798588800.0, leeway_class=lw)
    dcfg = DriftCfg(n_particles=250, lead_times_h=[1, 6, 24])
    fcs = run_ensemble(
        ekf.state(),
        env,
        lw,
        dcfg,
        ekf_cfg,
        ref_lat_deg=13.0,
        ref_lon_deg=82.0,
        rng=np.random.default_rng(7),
    )
    assert len(fcs) == 3
    for fc in fcs:
        assert fc.area_km2["0.50"] < fc.area_km2["0.90"] <= fc.area_km2["0.95"] + 1e-6
        for key in ("0.50", "0.90", "0.95"):
            geom = shape(fc.polygons[key])
            assert geom.is_valid and not geom.is_empty
    # Search area must grow with lead time
    assert fcs[0].area_km2["0.95"] < fcs[1].area_km2["0.95"] < fcs[2].area_km2["0.95"]


def test_synthetic_ocean_seeded_repeatability():
    lw = load_leeway_class("fishing_vessel_default")
    a = simulate_synthetic_ocean(42, t0_utc=1000.0, ref_lat_deg=13.0, ref_lon_deg=82.0, forecast_leeway=lw)
    b = simulate_synthetic_ocean(42, t0_utc=1000.0, ref_lat_deg=13.0, ref_lon_deg=82.0, forecast_leeway=lw)
    assert np.allclose(a.lats, b.lats) and np.allclose(a.lons, b.lons)
    # Check latlon_to_enu consistency
    e, n, _ = latlon_to_enu(a.lats[-1], a.lons[-1], 13.0, 82.0)
    assert abs(e - a.east_m[-1]) < 5.0 and abs(n - a.north_m[-1]) < 5.0
