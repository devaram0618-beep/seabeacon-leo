"""Tests for Q5 bench tools & SDR tone estimator."""
import json
import pathlib
import sys

import numpy as np

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "tools" / "bench"))

from analyze import analyze_bench
from sdr_cw_monitor import SAMPLE_RATE_HZ, estimate_tone_offset_hz, run_sdr_monitor


def test_sdr_tone_estimator_accuracy():
    rng = np.random.default_rng(1)
    n = 65536
    t = np.arange(n) / SAMPLE_RATE_HZ
    true_f = 2345.67
    iq = 0.4 * np.exp(1j * 2.0 * np.pi * true_f * t) + 0.01 * (rng.normal(size=n) + 1j * rng.normal(size=n))
    res = estimate_tone_offset_hz(iq, SAMPLE_RATE_HZ)
    assert abs(res["f_hz"] - true_f) < 0.5
    assert not res["clipped"]


def test_bench_virtual_suite_and_proposed_patch(tmp_path):
    summary = analyze_bench(tmp_path / "bench", run_virtual=True)
    assert (tmp_path / "bench" / "results.json").is_file()
    assert (tmp_path / "bench" / "proposed_config_patch.yaml").is_file()
    assert (tmp_path / "bench" / "t1_commanded_vs_fei.png").is_file()
    assert (tmp_path / "bench" / "t2_noise_per_sf.png").is_file()
    assert (tmp_path / "bench" / "t3_drift_30min.png").is_file()
    assert (tmp_path / "bench" / "t4_drift_rate.png").is_file()
    assert summary["label"] == "VIRTUAL"
    assert summary["t1_fei_sign"] == 1

    sdr_out = run_sdr_monitor(captures=3, virtual=True, out_path=tmp_path / "bench" / "sdr.json")
    assert sdr_out["label"] == "VIRTUAL" and len(sdr_out["records"]) == 3
    loaded = json.loads((tmp_path / "bench" / "sdr.json").read_text(encoding="utf-8"))
    assert abs(loaded["records"][0]["offset_hz"] - loaded["records"][0]["true_offset_hz_virtual"]) < 2.0
