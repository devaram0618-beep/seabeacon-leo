import json
import math
import pathlib

import numpy as np
import pytest

from seabeacon.common.config import ConfigError, SolverCfg, VirtualRadioCfg, load_config, resolve_path
from seabeacon.common.geo import great_circle_distance_m
from seabeacon.common.time import iso_to_unix
from seabeacon.common.types import Fix, FreqObs, Insufficient
from seabeacon.est.doppler_ls import localise
from seabeacon.orbit import CircularOrbitModel, doppler, find_passes, load_tle, select_best_pass
from seabeacon.scenario.virtual_radio import VirtualRadioPair, lora_airtime_s

F0_HZ = 433_920_000.0


def _find_circular_raan(lat_deg: float, lon_deg: float, target_max_el: float) -> tuple[CircularOrbitModel, np.ndarray]:
    t_grid = np.arange(0.0, 6 * 3600.0, 10.0)
    best = None
    for raan_deg in np.arange(0.0, 360.0, 0.5):
        orb = CircularOrbitModel(alt_m=850_000.0, inc_deg=98.7, raan_rad=math.radians(raan_deg))
        _, el = doppler(t_grid, lat_deg, lon_deg, orb, F0_HZ)
        em = float(np.max(el))
        if em <= 0:
            continue
        err = abs(em - target_max_el)
        if best is None or err < best[0]:
            best = (err, orb)
    assert best is not None
    orb = best[1]
    t_1s = np.arange(0.0, 6 * 3600.0, 1.0)
    _, el_1s = doppler(t_1s, lat_deg, lon_deg, orb, F0_HZ)
    vis = np.where(el_1s >= 5.0)[0]
    kmax = int(np.argmax(el_1s))
    segs = np.split(vis, np.where(np.diff(vis) != 1)[0] + 1)
    seg = next(sg for sg in segs if kmax in sg)
    return orb, t_1s[seg]


def test_real_noaa20_tle_loads_and_finds_passes():
    cfg = load_config()
    orb = load_tle(resolve_path(cfg.pass_cfg.tle_file))
    t0 = iso_to_unix("2026-12-30T03:00:00Z")
    passes = find_passes(13.0, 82.0, orb, t0, horizon_s=48 * 3600.0, mask_deg=5.0)
    assert len(passes) >= 2
    best = select_best_pass(passes)
    assert best is not None and 20.0 <= best.max_elev_deg <= 65.0
    assert best.duration_s > 300.0
    assert best.orbit_source == "SGP4"


def test_noiseless_exact_recovery_sgp4_and_ab_candidates():
    cfg = load_config()
    orb = load_tle(resolve_path(cfg.pass_cfg.tle_file))
    lat_true, lon_true = 13.0, 82.0
    t0 = iso_to_unix("2026-12-30T03:00:00Z")
    best = select_best_pass(find_passes(lat_true, lon_true, orb, t0, horizon_s=48 * 3600.0))
    assert best is not None
    ts = np.linspace(best.start_unix, best.end_unix, 30)
    fd, _ = doppler(ts, lat_true, lon_true, orb, F0_HZ)
    bias_true = 2750.0
    drift_true = -0.03
    t_ref = float(np.mean(ts))
    obs = [
        FreqObs(
            beacon_id=1,
            epoch_key=i,
            t_orbit=float(t),
            f_hz=float(f + bias_true + drift_true * (t - t_ref)),
            sigma_hz=10.0,
            n_packets=4,
            train_len=4,
        )
        for i, (t, f) in enumerate(zip(ts, fd, strict=True))
    ]
    # Blind without prior: returns ambiguous with both A and B candidates
    scfg = SolverCfg(c_ls=1.5, fit_drift=True)
    fix_no_prior = localise(obs, orb, F0_HZ, prior=None, cfg=scfg)
    assert isinstance(fix_no_prior, Fix)
    assert fix_no_prior.ambiguity == "ambiguous"
    assert fix_no_prior.alt is not None
    err_a = great_circle_distance_m(fix_no_prior.lat, fix_no_prior.lon, lat_true, lon_true)
    err_b = great_circle_distance_m(fix_no_prior.alt[0], fix_no_prior.alt[1], lat_true, lon_true)
    assert min(err_a, err_b) < 1.0
    assert fix_no_prior.quality["ab_separation_km"] > 500.0

    # With coarse prior (100 km off): selects true branch and recovers < 1 m
    fix_prior = localise(obs, orb, F0_HZ, prior=(lat_true + 0.8, lon_true - 0.6), cfg=scfg)
    assert isinstance(fix_prior, Fix)
    assert fix_prior.ambiguity == "resolved"
    assert great_circle_distance_m(fix_prior.lat, fix_prior.lon, lat_true, lon_true) < 1.0
    assert abs(fix_prior.quality["bias_hz"] - bias_true) < 0.1
    assert abs(fix_prior.quality["drift_hz_s"] - drift_true) < 1e-4


def test_degenerate_overhead_pass_flagged():
    orb, t_vis = _find_circular_raan(13.0, 82.0, 80.0)
    ts = np.linspace(t_vis[0], t_vis[-1], 30)
    fd, _ = doppler(ts, 13.0, 82.0, orb, F0_HZ)
    obs = [
        FreqObs(beacon_id=1, epoch_key=i, t_orbit=float(t), f_hz=float(f), sigma_hz=10.0, n_packets=4, train_len=4)
        for i, (t, f) in enumerate(zip(ts, fd, strict=True))
    ]
    res = localise(obs, orb, F0_HZ, prior=(13.5, 82.5), cfg=SolverCfg())
    assert isinstance(res, Insufficient)
    assert "overhead" in res.reason.lower()


def test_monte_carlo_matches_reference_sim():
    ref_path = pathlib.Path(__file__).resolve().parents[2] / "tools" / "reference_sims" / "sim_doppler_results.json"
    ref = json.loads(ref_path.read_text(encoding="utf-8"))
    ref_row = next(r for r in ref["sweep_sigma"] if r["sigma_f"] == 10 and r["n"] == 30)

    orb, t_vis = _find_circular_raan(13.0, 82.0, 40.0)
    lat_true, lon_true = 13.0, 82.0
    rng = np.random.default_rng(1)
    errs_km = []
    scfg = SolverCfg(fit_drift=False, c_ls=1.0, residual_gate_sigma=5.0)
    for _ in range(60):
        tb = np.clip(np.linspace(t_vis[0], t_vis[-1], 30) + rng.uniform(-0.5, 0.5, 30), t_vis[0], t_vis[-1])
        fd, _ = doppler(tb, lat_true, lon_true, orb, F0_HZ)
        bias = float(rng.normal(0.0, 3000.0))
        fm = fd + bias + rng.normal(0.0, 10.0, 30)
        obs = [
            FreqObs(beacon_id=1, epoch_key=i, t_orbit=float(t), f_hz=float(f), sigma_hz=10.0, n_packets=1, train_len=1)
            for i, (t, f) in enumerate(zip(tb, fm, strict=True))
        ]
        fix = localise(obs, orb, F0_HZ, prior=(lat_true + 0.5, lon_true - 0.5), cfg=scfg)
        assert isinstance(fix, Fix)
        errs_km.append(great_circle_distance_m(fix.lat, fix.lon, lat_true, lon_true) / 1000.0)
    rms_km = float(np.sqrt(np.mean(np.square(errs_km))))
    rel_diff = abs(rms_km - ref_row["rms_km"]) / ref_row["rms_km"]
    assert rel_diff <= 0.30, f"MC rms {rms_km:.3f} km vs ref {ref_row['rms_km']:.3f} km"


def test_lora_airtimes_match_protocols_doc():
    expected = {7: 0.057, 8: 0.103, 9: 0.206, 10: 0.371, 11: 0.741, 12: 1.483}
    for sf, exp_s in expected.items():
        got = lora_airtime_s(22, sf=sf, bw_khz=125.0, cr=5)
        assert abs(got - exp_s) < 0.002, f"SF{sf}: {got:.4f} vs {exp_s}"


def test_virtual_radio_protocol_and_safety():
    vr = VirtualRadioPair(VirtualRadioCfg(packet_error_rate=0.0, fei_noise_sd_hz=0.0), seed=7)
    b_rdy, r_rdy = vr.ready_lines()
    assert json.loads(b_rdy)["ev"] == "ready"
    assert json.loads(r_rdy)["ev"] == "ready"
    b_sim, _ = vr.send_beacon_command("SIM,1798600000,13.0,82.0,6.5", t_s=1.0)
    assert json.loads(b_sim[0])["on"] is True
    b_tx, r_rx = vr.send_beacon_command("TX,10,123.4,0,4", t_s=2.0)
    tx_ev = json.loads(b_tx[0])
    rx_ev = json.loads(r_rx[0])
    assert tx_ev["ev"] == "tx" and rx_ev["ev"] == "rx" and rx_ev["len"] == 22
    assert abs(tx_ev["actual_shift_hz"] - 123.4) <= 61.03515625 / 2.0 + 1e-3

    # Out-of-band frequency rejected
    b_bad, r_bad = vr.send_beacon_command("TX,11,-28000000,0,1", t_s=3.0)
    assert json.loads(b_bad[0])["ev"] == "error" and not r_bad
    with pytest.raises(ConfigError):
        vr.send_beacon_command("CFG,nominal_hz=406025000", t_s=4.0)

    sync = json.loads(vr.send_receiver_command("SYNC", t_s=5.0)[0])
    assert sync["ev"] == "sync" and sync["t_ms"] == 5000
