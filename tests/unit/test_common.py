import json
import logging
import math

import numpy as np
import pytest
from pyproj import Transformer

from seabeacon.cli import main as cli_main
from seabeacon.common.config import ConfigError, load_config, validate_tx_frequency_hz
from seabeacon.common.geo import (
    along_cross_track_sigma,
    cov_latlon_to_enu_m2,
    ecef_to_geodetic,
    ellipse_params_from_cov,
    enu_to_latlon,
    geodetic_to_ecef,
    great_circle_distance_m,
    latlon_to_enu,
)
from seabeacon.common.logging import JsonFormatter
from seabeacon.common.time import (
    UTC_EPOCH_2026,
    epoch2026_to_unix,
    gmst_rad,
    iso_to_unix,
    unix_to_epoch2026,
    unix_to_iso,
)
from seabeacon.common.types import Fix, FreqObs, Packet


def test_load_default_config_valid():
    cfg = load_config()
    assert cfg.radio.nominal_hz == 433_920_000.0
    assert cfg.hil.train_len == 4
    assert "pass" not in cfg.to_solver_dict()
    assert "api_key" not in cfg.to_safe_dict()


def test_config_rejects_out_of_band_frequency(tmp_path):
    cfg = load_config()
    raw = cfg.to_safe_dict()
    raw["radio"]["nominal_hz"] = 406_025_000.0
    bad = tmp_path / "bad.yaml"
    import yaml

    bad.write_text(yaml.safe_dump(raw), encoding="utf-8")
    with pytest.raises(ConfigError, match="433.05-434.79"):
        load_config(bad)

    with pytest.raises(ConfigError):
        validate_tx_frequency_hz(435_000_000.0)


def test_config_rejects_missing_section(tmp_path):
    bad = tmp_path / "missing.yaml"
    bad.write_text("run:\n  mode: virtual\n", encoding="utf-8")
    with pytest.raises(ConfigError, match="Missing required config section"):
        load_config(bad)


def test_time_helpers_roundtrip():
    t = iso_to_unix("2026-12-30T12:34:56Z")
    assert unix_to_iso(t) == "2026-12-30T12:34:56Z"
    s26 = unix_to_epoch2026(t)
    assert s26 == int(t - UTC_EPOCH_2026)
    assert epoch2026_to_unix(s26) == t
    assert unix_to_epoch2026(UTC_EPOCH_2026 - 10) == 0
    assert epoch2026_to_unix(0) == 0.0
    g = gmst_rad(t)
    assert 0.0 <= g < 2.0 * math.pi


def test_geo_roundtrip_under_1mm_and_matches_pyproj():
    tx = Transformer.from_crs("EPSG:4979", "EPSG:4978", always_xy=True)
    pts = [(13.0, 82.0, 0.0), (0.0, 0.0, 12.5), (-33.8688, 151.2093, 40.0), (60.39, 5.32, 100.0)]
    for lat, lon, alt in pts:
        ecef = geodetic_to_ecef(lat, lon, alt)
        px, py, pz = tx.transform(lon, lat, alt)
        assert np.linalg.norm(ecef - np.array([px, py, pz])) < 1e-3

        la2, lo2, h2 = ecef_to_geodetic(ecef)
        assert great_circle_distance_m(lat, lon, la2, lo2) < 1e-3
        assert abs(alt - h2) < 1e-3

        e, n, u = latlon_to_enu(lat + 0.05, lon - 0.04, lat, lon, alt + 3.0, alt)
        la3, lo3, h3 = enu_to_latlon(e, n, lat, lon, u, alt)
        assert great_circle_distance_m(lat + 0.05, lon - 0.04, la3, lo3) < 1e-3
        assert abs((alt + 3.0) - h3) < 1e-3


def test_covariance_and_ellipse_geometry():
    cov_deg2 = np.diag([1e-4, 4e-4])  # [lat, lon] deg^2
    cov_en = cov_latlon_to_enu_m2(cov_deg2, 13.0)
    assert cov_en[0, 0] > cov_en[1, 1]  # lon variance > lat variance at low latitude
    sa, sc = along_cross_track_sigma(cov_en, np.array([0.0, 1.0]))
    assert math.isclose(sa, math.sqrt(cov_en[1, 1]), rel_tol=1e-6)
    assert math.isclose(sc, math.sqrt(cov_en[0, 0]), rel_tol=1e-6)
    ep = ellipse_params_from_cov(cov_en, p=0.95)
    assert ep["semi_major_m"] > ep["semi_minor_m"]
    assert ep["area_km2"] > 0.0


def test_json_logger_and_types():
    rec = logging.LogRecord("seabeacon.test", logging.INFO, __file__, 1, "hello", (), None)
    rec.data = {"k": 1}
    parsed = json.loads(JsonFormatter().format(rec))
    assert parsed["msg"] == "hello" and parsed["data"]["k"] == 1

    obs = FreqObs(beacon_id=1, epoch_key=4, t_orbit=10.0, f_hz=123.4, sigma_hz=5.0, n_packets=4, train_len=4)
    assert obs.n_packets == 4
    pkt = Packet(run_id="r1", t_host=1.0, beacon_id=1, seq=1, ok=True, fei_hz=5.0, rssi=-70.0, snr=8.0)
    assert pkt.ok
    fix = Fix(
        beacon_id=1,
        t_utc=100.0,
        source="doppler",
        lat=13.0,
        lon=82.0,
        cov_en_m2=np.diag([100.0, 400.0]),
        sig_along_m=10.0,
        sig_cross_m=20.0,
        ambiguity="resolved",
    )
    dumped = fix.model_dump(mode="json")
    assert dumped["cov_en_m2"] == [[100.0, 0.0], [0.0, 400.0]]


def test_cli_selftest(capsys):
    rc = cli_main(["selftest"])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["tle_exists"] is True
    assert out["versions"]["sgp4"] != "not-installed"
