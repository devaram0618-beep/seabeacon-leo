"""Bench test T4: maximum drift rate |df/dt| under gentle thermal perturbation (docs/TEST_PLAN.md)."""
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
from seabeacon.scenario.virtual_radio import VirtualRadioPair


def run_t4(out_dir: pathlib.Path, *, virtual: bool = True, duration_s: float = 900.0, dt_s: float = 5.0, seed: int = 104) -> dict:
    if not virtual:
        raise RuntimeError(
            "Hardware mode requires connected ESP32 nodes. Pass --virtual to run against VirtualRadioPair."
        )
    cfg = load_config()
    vr = VirtualRadioPair(cfg.virtual_radio, nominal_hz=cfg.radio.nominal_hz, sf=cfg.radio.sf, seed=seed)
    ts: list[float] = []
    feis: list[float] = []
    seq = 0
    for i in range(int(duration_s / dt_s)):
        ti = i * dt_s
        # Gentle synthetic thermal ramp between t=300..540 s (0.025 Hz/s peak slope)
        extra_hz = 12.0 * np.tanh((ti - 420.0) / 180.0)
        vr.crystal_drift_hz_s = 0.015
        _, r_lines = vr.send_beacon_command(f"TX,{seq},0.0,0,1", t_s=ti)
        seq = (seq + 1) % 65536
        if not r_lines:
            continue
        rx = json.loads(r_lines[0])
        if rx["ev"] == "rx":
            ts.append(ti)
            feis.append(float(rx["fei_hz"]) + float(extra_hz))

    t_arr = np.array(ts)
    y = np.array(feis)
    # 60-second sliding slope avoids noise differentiating at 5 s
    win = max(3, round(60.0 / dt_s))
    slopes = []
    slope_t = []
    for i in range(len(t_arr) - win):
        s, _ = np.polyfit(t_arr[i : i + win], y[i : i + win], 1)
        slopes.append(abs(float(s)))
        slope_t.append(float(t_arr[i + win // 2]))
    max_rate = float(max(slopes)) if slopes else 0.0

    # Compare linear vs quadratic residual RMS
    c1 = np.polyfit(t_arr, y, 1)
    c2 = np.polyfit(t_arr, y, 2)
    rms1 = float(np.sqrt(np.mean((y - np.polyval(c1, t_arr)) ** 2)))
    rms2 = float(np.sqrt(np.mean((y - np.polyval(c2, t_arr)) ** 2)))
    needs_quad = bool(rms2 < 0.8 * rms1 and (rms1 - rms2) > 3.0)

    out_dir.mkdir(parents=True, exist_ok=True)
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(7, 6), sharex=True)
    ax1.plot(t_arr / 60.0, y - y[0], lw=0.9, label="Thermal step trace (VIRTUAL)")
    ax1.set_ylabel("Delta f (Hz)")
    ax1.set_title("T4: Drift Rate Under Thermal Change [VIRTUAL]")
    ax1.legend()
    ax1.grid(True, alpha=0.3)
    ax2.plot(np.array(slope_t) / 60.0, slopes, lw=1.0)
    ax2.axhline(0.05, color="r", ls="--", lw=0.8, label="TARGET 0.05 Hz/s")
    ax2.set_xlabel("Time (min)")
    ax2.set_ylabel("|df/dt| (Hz/s)")
    ax2.legend()
    ax2.grid(True, alpha=0.3)
    fig.tight_layout()
    plot_path = out_dir / "t4_drift_rate.png"
    fig.savefig(plot_path, dpi=120)
    plt.close(fig)

    res = {
        "test": "T4",
        "label": "VIRTUAL" if virtual else "MEASURED",
        "max_abs_dfdt_hz_s": max_rate,
        "linear_rms_hz": rms1,
        "quadratic_rms_hz": rms2,
        "needs_quadratic_term": needs_quad,
        "passed_target": bool(max_rate <= 0.05),
        "plot": str(plot_path),
    }
    (out_dir / "t4_results.json").write_text(json.dumps(res, indent=2), encoding="utf-8")
    return res


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--virtual", action="store_true")
    ap.add_argument("--out-dir", default="data/runs/bench")
    args = ap.parse_args()
    try:
        res = run_t4(pathlib.Path(args.out_dir), virtual=args.virtual)
    except RuntimeError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(res, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
