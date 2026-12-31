"""Bench test T1: commanded RegFrf offset vs receiver FEI staircase (docs/TEST_PLAN.md)."""
from __future__ import annotations

import argparse
import json
import pathlib
import sys

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from seabeacon.common.config import load_config
from seabeacon.scenario.virtual_radio import FSTEP_HZ, VirtualRadioPair


def run_t1(out_dir: pathlib.Path, *, virtual: bool = True, packets_per_step: int = 20, seed: int = 101) -> dict:
    if not virtual:
        raise RuntimeError(
            "Hardware mode requires connected ESP32 beacon and receiver nodes. "
            "Pass --virtual to run against VirtualRadioPair."
        )
    cfg = load_config()
    vr = VirtualRadioPair(cfg.virtual_radio, nominal_hz=cfg.radio.nominal_hz, sf=cfg.radio.sf, fei_sign=cfg.radio.fei_sign, seed=seed)
    # On-grid and off-grid staircase over +-10 kHz
    offsets = [-9765.625, -7500.0, -5000.0, -2500.0, -500.0, 0.0, 30.5, 500.0, 2500.0, 5000.0, 7500.0, 9765.625]
    cmd_x: list[float] = []
    actual_x: list[float] = []
    fei_y: list[float] = []
    seq = 0
    t_s = 0.0
    for off in offsets:
        for _ in range(packets_per_step):
            b_lines, r_lines = vr.send_beacon_command(f"TX,{seq},{off:.3f},0,1", t_s=t_s)
            seq = (seq + 1) % 65536
            t_s += 0.5
            tx_ev = json.loads(b_lines[0])
            if not r_lines:
                continue
            rx_ev = json.loads(r_lines[0])
            if rx_ev["ev"] != "rx":
                continue
            cmd_x.append(off)
            actual_x.append(float(tx_ev["actual_shift_hz"]))
            fei_y.append(float(rx_ev["fei_hz"]))

    x = np.array(actual_x)
    y = np.array(fei_y)
    slope, intercept = np.polyfit(x, y, 1)
    resid = y - (slope * x + intercept)
    rms_hz = float(np.sqrt(np.mean(resid**2)))
    max_sys_hz = float(np.max(np.abs([np.mean(resid[np.array(cmd_x) == o]) for o in offsets if np.any(np.array(cmd_x) == o)])))
    fei_sign = 1 if slope >= 0 else -1

    out_dir.mkdir(parents=True, exist_ok=True)
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(7, 6), sharex=True)
    ax1.scatter(x / 1e3, y / 1e3, s=8, alpha=0.6, label="FEI samples (VIRTUAL)")
    ax1.plot(x / 1e3, (slope * x + intercept) / 1e3, "r-", lw=1.2, label=f"Fit slope={slope:.6f}")
    ax1.set_ylabel("FEI (kHz)")
    ax1.set_title("T1: Commanded Actual RegFrf Shift vs FEI [VIRTUAL]")
    ax1.legend()
    ax1.grid(True, alpha=0.3)
    ax2.scatter(x / 1e3, resid, s=8, alpha=0.6)
    ax2.axhline(20, color="r", ls="--", lw=0.8)
    ax2.axhline(-20, color="r", ls="--", lw=0.8)
    ax2.set_xlabel("Actual commanded shift (kHz)")
    ax2.set_ylabel("Residual (Hz)")
    ax2.grid(True, alpha=0.3)
    fig.tight_layout()
    plot_path = out_dir / "t1_commanded_vs_fei.png"
    fig.savefig(plot_path, dpi=120)
    plt.close(fig)

    res = {
        "test": "T1",
        "label": "VIRTUAL" if virtual else "MEASURED",
        "n_samples": len(y),
        "slope": float(slope),
        "intercept_hz": float(intercept),
        "fei_sign_detected": fei_sign,
        "residual_rms_hz": rms_hz,
        "max_step_mean_error_hz": max_sys_hz,
        "fstep_hz": FSTEP_HZ,
        "passed_target": bool(rms_hz <= 20.0 and max_sys_hz <= 30.0),
        "plot": str(plot_path),
    }
    (out_dir / "t1_results.json").write_text(json.dumps(res, indent=2), encoding="utf-8")
    return res


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--virtual", action="store_true")
    ap.add_argument("--out-dir", default="data/runs/bench")
    ap.add_argument("--packets-per-step", type=int, default=20)
    args = ap.parse_args()
    try:
        res = run_t1(pathlib.Path(args.out_dir), virtual=args.virtual, packets_per_step=args.packets_per_step)
    except RuntimeError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(res, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
