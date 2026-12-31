"""Evaluator (M16, spec §3 FR-14 & §6): the ONLY module permitted to read data/truth/<run_id>.json."""
from __future__ import annotations

import csv
import json
import math
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from seabeacon.common.geo import CHI2_2_95, great_circle_distance_m, latlon_to_enu
from seabeacon.est.consistency import nees_2d


def evaluate_run(
    run_dir: Path,
    truth_path: Path,
    *,
    fixes: list[dict[str, Any]],
    epochs: list[dict[str, Any]],
    packets: list[dict[str, Any]],
    forecasts: list[dict[str, Any]],
    latencies_ms: list[float] | None = None,
    eval_run_id: str | None = None,
    eval_label: str | None = None,
) -> dict[str, Any]:
    """Compute RMS, CEP50/95, along/cross-track error, NEES, coverage, PER vs RSSI, area stats, latency."""
    truth = json.loads(truth_path.read_text(encoding="utf-8"))
    t_lat = float(truth["truth_position"]["lat"])
    t_lon = float(truth["truth_position"]["lon"])
    rid = eval_run_id or str(truth["run_id"])
    mode = (eval_label or str(truth.get("mode", "virtual"))).upper()

    dop_fixes = [f for f in fixes if f.get("source") == "doppler"]
    gnss_fixes = [f for f in fixes if f.get("source") == "gnss"]

    dop_errs_m: list[float] = []
    along_errs_m: list[float] = []
    cross_errs_m: list[float] = []
    nees_raw_list: list[float] = []
    nees_infl_list: list[float] = []

    for f in dop_fixes:
        e_m, n_m, _ = latlon_to_enu(float(f["lat"]), float(f["lon"]), t_lat, t_lon)
        err_vec = np.array([float(e_m), float(n_m)], dtype=float)
        dop_errs_m.append(float(np.linalg.norm(err_vec)))
        q = f.get("quality", {})
        t_unit = np.asarray(q.get("track_unit_en", [0.0, 1.0]), dtype=float)
        tn = float(np.linalg.norm(t_unit))
        t_unit = t_unit / tn if tn > 1e-9 else np.array([0.0, 1.0])
        c_unit = np.array([-t_unit[1], t_unit[0]])
        along_errs_m.append(float(err_vec @ t_unit))
        cross_errs_m.append(float(err_vec @ c_unit))
        cov_infl = np.asarray(f["cov_en_m2"], dtype=float)
        cov_raw = np.asarray(q.get("cov_en_raw_m2", cov_infl), dtype=float)
        nees_infl_list.append(nees_2d(err_vec, cov_infl))
        nees_raw_list.append(nees_2d(err_vec, cov_raw))

    gnss_errs_m = [great_circle_distance_m(float(f["lat"]), float(f["lon"]), t_lat, t_lon) for f in gnss_fixes]

    # PER by RSSI bin
    rssi_bins: dict[str, list[int]] = {}
    for p in packets:
        rssi = float(p.get("rssi", 0.0))
        lo = int(math.floor(rssi / 5.0) * 5)
        b = f"{lo}..{lo + 5} dBm"
        cnt = rssi_bins.setdefault(b, [0, 0])
        cnt[0] += 1
        if not p.get("ok"):
            cnt[1] += 1
    per_total = (sum(1 for p in packets if not p.get("ok")) / len(packets)) if packets else 0.0
    per_by_rssi = {k: {"total": v[0], "bad": v[1], "per": round(v[1] / v[0], 4)} for k, v in sorted(rssi_bins.items())}

    area_stats = {
        f"{float(fc['lead_h']):g}h": float(fc["area_km2"])
        for fc in forecasts
    }

    metrics: dict[str, Any] = {
        "run_id": rid,
        "label": mode,
        "orbit_name": truth.get("orbit_name"),
        "orbit_source": truth.get("orbit_source"),
        "max_elev_deg": truth.get("max_elev_deg"),
        "duty_cycle_pct": round(float(truth.get("duty_cycle", 0.0)) * 100.0, 2),
        "n_packets": len(packets),
        "n_epochs": len(epochs),
        "n_doppler_fixes": len(dop_fixes),
        "n_gnss_fixes": len(gnss_fixes),
        "per_total": round(per_total, 4),
        "per_by_rssi": per_by_rssi,
        "doppler_rms_m": float(np.sqrt(np.mean(np.square(dop_errs_m)))) if dop_errs_m else None,
        "doppler_cep50_m": float(np.median(dop_errs_m)) if dop_errs_m else None,
        "doppler_cep95_m": float(np.percentile(dop_errs_m, 95)) if dop_errs_m else None,
        "along_track_err_m": along_errs_m,
        "cross_track_err_m": cross_errs_m,
        "nees_raw": nees_raw_list,
        "nees_inflated": nees_infl_list,
        "nees_raw_mean": float(np.mean(nees_raw_list)) if nees_raw_list else None,
        "coverage_95_inflated": float(np.mean(np.array(nees_infl_list) <= CHI2_2_95)) if nees_infl_list else None,
        "gnss_rms_m": float(np.sqrt(np.mean(np.square(gnss_errs_m)))) if gnss_errs_m else None,
        "search_area_95_km2": area_stats,
        "latency_median_ms": float(np.median(latencies_ms)) if latencies_ms else None,
        "honesty_note": (
            f"All numbers carry label [{mode}]. Satellite Doppler is EMULATED; ocean drift is SYNTHETIC; "
            "no hardware measurement is claimed in VIRTUAL/REPLAY modes."
        ),
    }

    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / "metrics.json").write_text(json.dumps(metrics, indent=2), encoding="utf-8")

    # CSV summary
    csv_path = run_dir / "metrics.csv"
    with csv_path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["metric", "value", "label"])
        for k in (
            "max_elev_deg",
            "duty_cycle_pct",
            "n_packets",
            "n_epochs",
            "per_total",
            "doppler_rms_m",
            "doppler_cep50_m",
            "doppler_cep95_m",
            "nees_raw_mean",
            "coverage_95_inflated",
            "gnss_rms_m",
            "latency_median_ms",
        ):
            w.writerow([k, metrics[k], mode])

    # Evaluation plot (Doppler curve + residuals)
    if epochs:
        fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(7, 5.5), sharex=True)
        ts = np.array([float(e["t_orbit"]) for e in epochs])
        t0 = ts[0]
        fs = np.array([float(e["f_hz"]) for e in epochs])
        sigs = np.array([float(e["sigma_hz"]) for e in epochs])
        ax1.errorbar(ts - t0, fs, yerr=sigs, fmt="o", ms=3, lw=0.8, label=f"Epoch FEI [{mode}]")
        if dop_fixes and dop_fixes[-1].get("quality", {}).get("fit_curve"):
            fc = dop_fixes[-1]["quality"]["fit_curve"]
            ax1.plot(np.array(fc["t_orbit"]) - t0, fc["f_hz"], "r-", lw=1.2, label="Blind LM fit")
        ax1.set_ylabel("Frequency offset (Hz)")
        ax1.set_title(f"Run {rid} [{mode}] — Doppler Fit")
        ax1.legend()
        ax1.grid(True, alpha=0.3)

        if dop_fixes and dop_fixes[-1].get("quality", {}).get("residuals_hz"):
            res = np.array(dop_fixes[-1]["quality"]["residuals_hz"])
            ax2.axhline(0.0, color="k", lw=0.8)
            ax2.bar(ts[: len(res)] - t0, res, width=5.0, alpha=0.7)
        ax2.set_xlabel("Time since pass start (s)")
        ax2.set_ylabel("Residual (Hz)")
        ax2.grid(True, alpha=0.3)
        fig.tight_layout()
        fig.savefig(run_dir / "eval_doppler.png", dpi=120)
        plt.close(fig)

    # Markdown report
    dop_rms_s = f"{metrics['doppler_rms_m'] / 1000:.3f} km" if metrics["doppler_rms_m"] is not None else "n/a"
    gnss_rms_s = f"{metrics['gnss_rms_m']:.1f} m" if metrics["gnss_rms_m"] is not None else "n/a"
    rep = f"""# Evaluation Report — {rid} [{mode}]

- **Orbit:** {metrics['orbit_name']} ({metrics['orbit_source']}), max elevation {metrics['max_elev_deg']:.2f}°
- **Packets / Epochs / PER:** {metrics['n_packets']} packets, {metrics['n_epochs']} epochs, PER {metrics['per_total']*100:.2f}%, duty cycle {metrics['duty_cycle_pct']:.2f}%
- **Blind Doppler error [{mode}]:** {dop_rms_s} (along-track {along_errs_m[0] if along_errs_m else 'n/a'} m, cross-track {cross_errs_m[0] if cross_errs_m else 'n/a'} m)
- **GNSS/SIM error [{mode}]:** {gnss_rms_s}
- **NEES (raw, before c_ls):** {metrics['nees_raw_mean']}
- **95% search area:** {area_stats}

## Known Limits
{metrics['honesty_note']}
Regulatory conformance (G.S.R. 347(E), 2022) is to be verified.
"""
    (run_dir / "report.md").write_text(rep, encoding="utf-8")
    return metrics
