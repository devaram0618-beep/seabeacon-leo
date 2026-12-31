"""Combine Week-1 bench outputs T1-T4 into results.json and a PROPOSED config patch (never overwrites config)."""
from __future__ import annotations

import argparse
import json
import math
import pathlib

import yaml
from t1_commanded_vs_fei import run_t1
from t2_noise_per_sf import run_t2
from t3_drift_30min import run_t3
from t4_drift_rate import run_t4

from seabeacon.scenario.virtual_radio import FSTEP_HZ


def decision_from_total_hz(total_hz: float) -> str:
    if total_hz <= 20.0:
        return "KEEP_FEI_RECEIVER (<= 20 Hz target class)"
    if total_hz <= 50.0:
        return "KEEP_FEI_LARGER_COV (20-50 Hz; 2-5 km simulated class)"
    return "FALLBACK_FSK_SDR_ESTIMATOR (> 50 Hz; restate claims)"


def analyze_bench(out_dir: pathlib.Path, *, run_virtual: bool = False) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    if run_virtual:
        t1 = run_t1(out_dir, virtual=True)
        t2 = run_t2(out_dir, virtual=True, packets_per_setting=100)
        t3 = run_t3(out_dir, virtual=True)
        t4 = run_t4(out_dir, virtual=True)
    else:
        t1 = json.loads((out_dir / "t1_results.json").read_text(encoding="utf-8"))
        t2 = json.loads((out_dir / "t2_results.json").read_text(encoding="utf-8"))
        t3 = json.loads((out_dir / "t3_results.json").read_text(encoding="utf-8"))
        t4 = json.loads((out_dir / "t4_results.json").read_text(encoding="utf-8"))

    sigma_q_k4 = FSTEP_HZ / (4.0 * math.sqrt(12.0))
    sigma_fei = float(t2["recommended_sigma_fei_hz"])
    drift_res = float(t3["residual_rms_12m_hz"])
    total_hz = math.sqrt(sigma_q_k4**2 + (sigma_fei**2) / 4.0 + drift_res**2)

    proposed_patch = {
        "# NOTE": "PROPOSED PATCH ONLY - review before copying into config/default.yaml",
        "radio": {
            "sf": int(t2["recommended_sf"]),
            "fei_sign": int(t1["fei_sign_detected"]),
        },
        "solver": {
            "sigma_fei_hz": round(sigma_fei, 3),
            "fit_drift": bool(t3["drift_rate_hz_s"] > 0.005 or t4["max_abs_dfdt_hz_s"] > 0.01),
        },
    }
    patch_path = out_dir / "proposed_config_patch.yaml"
    patch_path.write_text(yaml.safe_dump(proposed_patch, sort_keys=False), encoding="utf-8")

    summary = {
        "label": t1["label"],
        "t1_residual_rms_hz": t1["residual_rms_hz"],
        "t1_fei_sign": t1["fei_sign_detected"],
        "t2_recommended_sf": t2["recommended_sf"],
        "t2_sigma_fei_hz": sigma_fei,
        "t3_residual_rms_12m_hz": drift_res,
        "t3_drift_rate_hz_s": t3["drift_rate_hz_s"],
        "t4_max_abs_dfdt_hz_s": t4["max_abs_dfdt_hz_s"],
        "sigma_q_k4_hz": sigma_q_k4,
        "total_rss_freq_error_hz": total_hz,
        "gate_decision": decision_from_total_hz(total_hz),
        "proposed_config_patch": str(patch_path),
        "note": "VIRTUAL bench run validates tooling only; hardware gate decision requires MEASURED logs.",
    }
    (out_dir / "results.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", default="data/runs/bench")
    ap.add_argument("--virtual", action="store_true", help="Run T1-T4 on virtual radio first")
    args = ap.parse_args()
    res = analyze_bench(pathlib.Path(args.out_dir), run_virtual=args.virtual)
    print(json.dumps(res, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
