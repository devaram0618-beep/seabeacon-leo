"""Bench test T3: 30-minute carrier drift and Allan deviation (docs/TEST_PLAN.md)."""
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


def overlapping_allan_deviation(y: np.ndarray, dt_s: float, taus_s: list[float]) -> dict[str, float]:
    """Compute overlapping Allan deviation sigma_y(tau) on frequency series y (Hz)."""
    n = len(y)
    out: dict[str, float] = {}
    for tau in taus_s:
        m = max(1, round(tau / dt_s))
        if 2 * m >= n:
            continue
        # Averages over non-overlapping blocks of length m
        k = n // m
        avgs = np.mean(y[: k * m].reshape(k, m), axis=1)
        if len(avgs) < 2:
            continue
        diff = np.diff(avgs)
        out[str(int(tau))] = float(np.sqrt(0.5 * np.mean(diff**2)))
    return out


def run_t3(out_dir: pathlib.Path, *, virtual: bool = True, duration_s: float = 1800.0, dt_s: float = 5.0, seed: int = 103) -> dict:
    if not virtual:
        raise RuntimeError(
            "Hardware mode requires connected ESP32 nodes (and optionally RTL-SDR). "
            "Pass --virtual to run against VirtualRadioPair."
        )
    cfg = load_config()
    vr = VirtualRadioPair(cfg.virtual_radio, nominal_hz=cfg.radio.nominal_hz, sf=cfg.radio.sf, seed=seed)
    ts: list[float] = []
    feis: list[float] = []
    t_s = 600.0  # after 10-minute warm-up
    seq = 0
    n_pts = int(duration_s / dt_s)
    for i in range(n_pts):
        ti = t_s + i * dt_s
        _, r_lines = vr.send_beacon_command(f"TX,{seq},0.0,0,1", t_s=ti)
        seq = (seq + 1) % 65536
        if not r_lines:
            continue
        rx = json.loads(r_lines[0])
        if rx["ev"] == "rx":
            ts.append(i * dt_s)
            feis.append(float(rx["fei_hz"]))

    t_arr = np.array(ts)
    y = np.array(feis)
    slope, intercept = np.polyfit(t_arr, y, 1)
    resid = y - (slope * t_arr + intercept)
    # 12-minute (720 s) window residual RMS
    mask_12m = t_arr <= 720.0
    resid_12m_rms = float(np.sqrt(np.mean(resid[mask_12m] ** 2)))
    adev = overlapping_allan_deviation(y, dt_s, [10, 30, 60, 120, 300, 600])

    out_dir.mkdir(parents=True, exist_ok=True)
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(7, 6))
    ax1.plot(t_arr / 60.0, y - intercept, lw=0.8, label="FEI - offset (VIRTUAL)")
    ax1.plot(t_arr / 60.0, slope * t_arr, "r--", lw=1.1, label=f"Linear fit ({slope:.4f} Hz/s)")
    ax1.set_xlabel("Time post warm-up (min)")
    ax1.set_ylabel("Delta f (Hz)")
    ax1.set_title("T3: 30-Minute Drift [VIRTUAL]")
    ax1.legend()
    ax1.grid(True, alpha=0.3)

    if adev:
        taus = [float(k) for k in adev]
        vals = [adev[k] for k in adev]
        ax2.loglog(taus, vals, "o-")
    ax2.set_xlabel("Averaging time tau (s)")
    ax2.set_ylabel("Allan dev (Hz)")
    ax2.grid(True, which="both", alpha=0.3)
    fig.tight_layout()
    plot_path = out_dir / "t3_drift_30min.png"
    fig.savefig(plot_path, dpi=120)
    plt.close(fig)

    res = {
        "test": "T3",
        "label": "VIRTUAL" if virtual else "MEASURED",
        "duration_s": duration_s,
        "offset_hz": float(intercept),
        "drift_rate_hz_s": float(slope),
        "residual_rms_12m_hz": resid_12m_rms,
        "residual_rms_full_hz": float(np.sqrt(np.mean(resid**2))),
        "allan_dev_hz": adev,
        "passed_target": bool(resid_12m_rms <= 15.0),
        "plot": str(plot_path),
    }
    (out_dir / "t3_results.json").write_text(json.dumps(res, indent=2), encoding="utf-8")
    return res


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--virtual", action="store_true")
    ap.add_argument("--out-dir", default="data/runs/bench")
    args = ap.parse_args()
    try:
        res = run_t3(pathlib.Path(args.out_dir), virtual=args.virtual)
    except RuntimeError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(res, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
