"""Bench test T2: FEI noise, PER, RSSI, SNR, and airtime across SF7..SF12 (docs/TEST_PLAN.md)."""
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
from seabeacon.scenario.virtual_radio import VirtualRadioPair, lora_airtime_s


def run_t2(out_dir: pathlib.Path, *, virtual: bool = True, packets_per_setting: int = 200, seed: int = 102) -> dict:
    if not virtual:
        raise RuntimeError(
            "Hardware mode requires connected ESP32 beacon and receiver nodes. "
            "Pass --virtual to run against VirtualRadioPair."
        )
    cfg = load_config()
    rows = []
    for pwr in (8, 2):
        for sf in range(7, 13):
            vr = VirtualRadioPair(
                cfg.virtual_radio,
                nominal_hz=cfg.radio.nominal_hz,
                sf=sf,
                pwr_dbm=pwr,
                fei_sign=cfg.radio.fei_sign,
                seed=seed + sf * 10 + pwr,
            )
            feis: list[float] = []
            rssis: list[float] = []
            snrs: list[float] = []
            rx_err = 0
            for seq in range(packets_per_setting):
                _, r_lines = vr.send_beacon_command(f"TX,{seq},0.0,0,1", t_s=seq * 1.0)
                if not r_lines:
                    rx_err += 1
                    continue
                rx = json.loads(r_lines[0])
                if rx["ev"] != "rx":
                    rx_err += 1
                    continue
                feis.append(float(rx["fei_hz"]))
                rssis.append(float(rx["rssi"]))
                snrs.append(float(rx["snr"]))

            air_s = lora_airtime_s(22, sf=sf, bw_khz=125.0, cr=5)
            min_interval_10pct_s = air_s / 0.10
            arr = np.array(feis) if feis else np.array([0.0])
            rows.append(
                {
                    "sf": sf,
                    "pwr_dbm": pwr,
                    "n_sent": packets_per_setting,
                    "n_ok": len(feis),
                    "per": round(rx_err / packets_per_setting, 4),
                    "fei_mean_hz": float(np.mean(arr)),
                    "fei_std_hz": float(np.std(arr, ddof=1)) if len(arr) > 1 else 0.0,
                    "rssi_mean_dbm": float(np.mean(rssis)) if rssis else 0.0,
                    "snr_mean_db": float(np.mean(snrs)) if snrs else 0.0,
                    "airtime_s": round(air_s, 4),
                    "min_interval_10pct_single_s": round(min_interval_10pct_s, 2),
                    "min_interval_10pct_k4_s": round(min_interval_10pct_s * 4.0, 2),
                    "k4_12s_ok": bool(4.0 * air_s / 12.0 <= cfg.hil.duty_cycle_limit),
                }
            )

    eligible = [r for r in rows if r["pwr_dbm"] == 8 and r["k4_12s_ok"] and r["fei_std_hz"] <= 20.0]
    best_sf = eligible[-1]["sf"] if eligible else 9

    out_dir.mkdir(parents=True, exist_ok=True)
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(9, 4))
    for pwr, col in [(8, "tab:blue"), (2, "tab:orange")]:
        sub = [r for r in rows if r["pwr_dbm"] == pwr]
        ax1.plot([r["sf"] for r in sub], [r["fei_std_hz"] for r in sub], "o-", color=col, label=f"+{pwr} dBm")
    ax1.axhline(20.0, color="r", ls="--", lw=0.8, label="TARGET 20 Hz")
    ax1.set_xlabel("Spreading Factor")
    ax1.set_ylabel("FEI std (Hz)")
    ax1.set_title("T2: FEI Noise per SF [VIRTUAL]")
    ax1.legend()
    ax1.grid(True, alpha=0.3)

    sub8 = [r for r in rows if r["pwr_dbm"] == 8]
    ax2.bar([r["sf"] for r in sub8], [r["min_interval_10pct_k4_s"] for r in sub8], color="tab:green", alpha=0.7)
    ax2.axhline(12.0, color="r", ls="--", lw=0.9, label="12 s epoch")
    ax2.set_xlabel("Spreading Factor")
    ax2.set_ylabel("Min K=4 interval @ 10% duty (s)")
    ax2.set_title("Duty-Cycle Limit (K=4)")
    ax2.legend()
    ax2.grid(True, alpha=0.3)
    fig.tight_layout()
    plot_path = out_dir / "t2_noise_per_sf.png"
    fig.savefig(plot_path, dpi=120)
    plt.close(fig)

    res = {
        "test": "T2",
        "label": "VIRTUAL" if virtual else "MEASURED",
        "rows": rows,
        "recommended_sf": best_sf,
        "recommended_sigma_fei_hz": float(
            next((r["fei_std_hz"] for r in rows if r["sf"] == best_sf and r["pwr_dbm"] == 8), cfg.solver.sigma_fei_hz)
        ),
        "passed_target": bool(any(r["sf"] == best_sf and r["fei_std_hz"] <= 20.0 for r in rows)),
        "plot": str(plot_path),
    }
    (out_dir / "t2_results.json").write_text(json.dumps(res, indent=2), encoding="utf-8")
    return res


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--virtual", action="store_true")
    ap.add_argument("--out-dir", default="data/runs/bench")
    ap.add_argument("--n", type=int, default=200)
    args = ap.parse_args()
    try:
        res = run_t2(pathlib.Path(args.out_dir), virtual=args.virtual, packets_per_setting=args.n)
    except RuntimeError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(res, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
