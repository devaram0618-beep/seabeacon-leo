"""Generate crisp, dark-theme publication-grade figures for the Round 1 submission deck
directly from actual repo data (NO fabricated hardware measurements).
"""
from __future__ import annotations

import json
import pathlib

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.patches import Polygon as MplPolygon

ROOT = pathlib.Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "round1_assets"

# Palette matching maritime/aerospace slide theme
BG = "#0B1628"
PANEL = "#10203A"
GRID = "#1F3558"
TEXT = "#E6EEF8"
MUTED = "#90A4BF"
CYAN = "#22D3EE"
BLUE = "#38BDF8"
AMBER = "#F59E0B"
ORANGE = "#F97316"
RED = "#F43F5E"
GREEN = "#10B981"
VIOLET = "#A78BFA"


def _style_ax(ax: plt.Axes) -> None:
    ax.set_facecolor(PANEL)
    ax.tick_params(colors=MUTED, labelsize=8.5)
    ax.xaxis.label.set_color(TEXT)
    ax.yaxis.label.set_color(TEXT)
    ax.title.set_color(TEXT)
    for sp in ax.spines.values():
        sp.set_color(GRID)
        sp.set_linewidth(0.9)
    ax.grid(True, color=GRID, linewidth=0.6, alpha=0.85)


def fig_quantization() -> None:
    sim_q = json.loads((ROOT / "tools" / "reference_sims" / "sim_q_results.json").read_text(encoding="utf-8"))
    sim_sub = json.loads((ROOT / "tools" / "reference_sims" / "sim_q_sub.json").read_text(encoding="utf-8"))

    # Filter sigma=10 Hz, n=60 epochs
    q_rows = {r["mode"]: r for r in sim_q["runs"] if r["sigma"] == 10 and r["n"] == 60}
    sub4 = next(r for r in sim_sub if r["sub"] == 4 and r["n"] == 60)

    labels = ["Ideal\n(no step)", "Plain Round\n(61 Hz, K=1)", "Dithered\n(61 Hz, K=1)", "Packet Train\n(K=4, ~15 Hz)"]
    rms = [q_rows["none"]["rms_km"], q_rows["round"]["rms_km"], q_rows["dither"]["rms_km"], sub4["rms_km"]]
    bias = [q_rows["none"]["bias_km"], q_rows["round"]["bias_km"], q_rows["dither"]["bias_km"], sub4["bias_km"]]

    x = np.arange(len(labels))
    w = 0.36
    fig, ax = plt.subplots(figsize=(6.4, 3.3), facecolor=BG)
    _style_ax(ax)
    b1 = ax.bar(x - w / 2, rms, w, label="Total RMS error (km)", color=BLUE, edgecolor="none", zorder=3)
    b2 = ax.bar(x + w / 2, bias, w, label="Systematic mean bias (km)", color=AMBER, edgecolor="none", zorder=3)
    for bars, col in ((b1, TEXT), (b2, "#FDE68A")):
        for bar in bars:
            h = bar.get_height()
            ax.text(
                bar.get_x() + bar.get_width() / 2,
                h + 0.05,
                f"{h:.2f}",
                ha="center",
                va="bottom",
                fontsize=8,
                fontweight="bold",
                color=col,
            )
    ax.set_xticks(x)
    ax.set_xticklabels(labels, color=TEXT, fontsize=8.5)
    ax.set_ylabel("Position error (km)", fontsize=9)
    ax.set_ylim(0, max(rms) * 1.24)
    ax.set_title("RegFrf 61.035 Hz Quantisation (Fixed Phase) — 40°, 60 ep, σ=10 Hz  [SIMULATED]", fontsize=8.8, pad=8, fontweight="bold")
    leg = ax.legend(frameon=True, facecolor=BG, edgecolor=GRID, fontsize=8, loc="upper right")
    for t in leg.get_texts():
        t.set_color(TEXT)
    fig.tight_layout(pad=0.9)
    fig.savefig(OUT / "fig_quantization.png", dpi=240, facecolor=BG)
    plt.close(fig)


def fig_doppler_pass() -> None:
    run_dir = ROOT / "data" / "runs" / "demo_virtual_seed42"
    epochs = json.loads((run_dir / "epochs.json").read_text(encoding="utf-8"))
    fixes = json.loads((run_dir / "fixes.json").read_text(encoding="utf-8"))
    metrics = json.loads((run_dir / "metrics.json").read_text(encoding="utf-8"))
    dop = next(f for f in fixes if f["source"] == "doppler")
    q = dop["quality"]

    t0 = epochs[0]["t_orbit"]
    ts = np.array([e["t_orbit"] - t0 for e in epochs])
    fs = np.array([e["f_hz"] for e in epochs])
    sigs = np.array([e["sigma_hz"] for e in epochs])
    fc_t = np.array(q["fit_curve"]["t_orbit"]) - t0
    fc_f = np.array(q["fit_curve"]["f_hz"])
    res = np.array(q["residuals_hz"])

    fig, (ax1, ax2) = plt.subplots(
        2, 1, figsize=(6.3, 3.8), sharex=True, gridspec_kw={"height_ratios": [2.2, 1.0]}, facecolor=BG
    )
    _style_ax(ax1)
    _style_ax(ax2)

    ax1.plot(fc_t, fc_f / 1000.0, color=RED, lw=1.8, label="Blind LM fit (NOAA-20 SGP4)", zorder=2)
    ax1.errorbar(
        ts,
        fs / 1000.0,
        yerr=sigs / 1000.0,
        fmt="o",
        ms=3.2,
        color=CYAN,
        ecolor="#0E7490",
        elinewidth=0.9,
        label=f"{len(epochs)} epochs (K=4 trains)",
        zorder=3,
    )
    ax1.set_ylabel("FEI offset (kHz)", fontsize=8.8)
    ax1.set_title(
        f"NOAA-20 Pass ({metrics['max_elev_deg']:.1f}° max el) — Blind Error: {metrics['doppler_rms_m']:.0f} m  [VIRTUAL]",
        fontsize=9.2,
        pad=8,
        fontweight="bold",
    )
    leg = ax1.legend(frameon=True, facecolor=BG, edgecolor=GRID, fontsize=7.8, loc="upper right")
    for t in leg.get_texts():
        t.set_color(TEXT)

    ax2.axhline(0.0, color=MUTED, lw=0.8)
    colors = [GREEN if abs(r) <= 20 else AMBER for r in res]
    ax2.bar(ts[: len(res)], res, width=6.5, color=colors, alpha=0.85, zorder=3)
    ax2.axhline(20, color=RED, ls="--", lw=0.7, alpha=0.7)
    ax2.axhline(-20, color=RED, ls="--", lw=0.7, alpha=0.7)
    ax2.set_ylabel("Resid. (Hz)", fontsize=8.5)
    ax2.set_xlabel("Time since pass start (s)", fontsize=8.8)
    ax2.set_ylim(-max(26, np.max(np.abs(res)) * 1.25), max(26, np.max(np.abs(res)) * 1.25))

    fig.tight_layout(pad=0.8)
    fig.savefig(OUT / "fig_doppler_pass.png", dpi=240, facecolor=BG)
    plt.close(fig)


def fig_doppler_scaling() -> None:
    sim = json.loads((ROOT / "tools" / "reference_sims" / "sim_doppler_results.json").read_text(encoding="utf-8"))
    sw_s = sim["sweep_sigma"]
    sw_e = sim["sweep_el"]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.8, 3.35), facecolor=BG)
    _style_ax(ax1)
    _style_ax(ax2)

    s_vals = [r["sigma_f"] for r in sw_s]
    s_rms = [r["rms_km"] for r in sw_s]
    s_p95 = [r["p95_km"] for r in sw_s]
    ax1.plot(s_vals, s_rms, "o-", color=CYAN, lw=2.0, ms=5.5, label="RMS error (km)")
    ax1.plot(s_vals, s_p95, "s--", color=AMBER, lw=1.6, ms=4.5, label="95th percentile (km)")
    ax1.axvline(20, color=GREEN, ls=":", lw=1.3, label="Week-1 gate target (20 Hz)")
    ax1.axhline(5, color=RED, ls=":", lw=1.1, label="LEOSAR ref (5 km)")
    ax1.set_xlabel("Frequency noise σ (Hz)", fontsize=9)
    ax1.set_ylabel("Position error (km)", fontsize=9)
    ax1.set_title("Error vs Frequency Noise (40° pass, 30 epochs)  [SIMULATED]", fontsize=9.5, pad=8, fontweight="bold")
    leg1 = ax1.legend(frameon=True, facecolor=BG, edgecolor=GRID, fontsize=7.6, loc="upper left")
    for t in leg1.get_texts():
        t.set_color(TEXT)

    # Bar chart for elevation sweep (log scale because 80 deg blows up to 95.4 km!)
    els = [f"{r['maxel']}°" for r in sw_e]
    el_rms = [r["rms_km"] for r in sw_e]
    cols = [AMBER if r["maxel"] == 10 else (RED if r["maxel"] > 75 else BLUE) for r in sw_e]
    x = np.arange(len(els))
    bars = ax2.bar(x, el_rms, width=0.58, color=cols, zorder=3)
    ax2.set_yscale("log")
    ax2.set_ylim(0.5, 220)
    for bar, r in zip(bars, sw_e, strict=True):
        val = r["rms_km"]
        ax2.text(
            bar.get_x() + bar.get_width() / 2,
            val * 1.18,
            f"{val:.1f} km",
            ha="center",
            va="bottom",
            fontsize=8,
            fontweight="bold",
            color=RED if r["maxel"] > 75 else TEXT,
        )
    ax2.axvline(3.5, color=RED, ls="--", lw=1.2)
    ax2.text(3.42, 130, "75° gate\nrejects →", ha="right", va="center", color=RED, fontsize=7.5, fontweight="bold")
    ax2.set_xticks(x)
    ax2.set_xticklabels(els, color=TEXT, fontsize=9)
    ax2.set_xlabel("Pass maximum elevation", fontsize=9)
    ax2.set_ylabel("RMS position error (km, log scale)", fontsize=9)
    ax2.set_title("Geometry Sensitivity (σ=10 Hz, 30 epochs)  [SIMULATED]", fontsize=9.5, pad=8, fontweight="bold")

    fig.tight_layout(pad=1.0)
    fig.savefig(OUT / "fig_doppler_scaling.png", dpi=240, facecolor=BG)
    plt.close(fig)


def fig_drift_comparison() -> None:
    d = json.loads((ROOT / "tools" / "reference_sims" / "sim_drift_results.json").read_text(encoding="utf-8"))
    leads = [6, 12, 24]
    series = [
        ("Static last-known", "static", RED, "o--"),
        ("Model-only leeway", "modelonly", AMBER, "s--"),
        ("EKF (GNSS lost @ 3h)", "gnss_only", BLUE, "^-"),
        ("EKF + Doppler fixes", "gnss_doppler", GREEN, "D-"),
    ]
    fig, ax = plt.subplots(figsize=(5.7, 3.45), facecolor=BG)
    _style_ax(ax)
    for label, key, color, fmt in series:
        ys = [d[f"('{key}', 'err', {h})"]["median"] / 1000.0 for h in leads]
        ax.plot(leads, ys, fmt, color=color, lw=2.0, ms=5.5, label=label, zorder=3)
        ax.text(leads[-1] + 0.5, ys[-1], f"{ys[-1]:.1f} km", va="center", ha="left", fontsize=7.7, color=color, fontweight="bold")
    ax.set_xticks(leads)
    ax.set_xticklabels(["6 h", "12 h", "24 h"], color=TEXT, fontsize=9)
    ax.set_xlim(5.2, 28.2)
    ax.set_ylabel("Median 2D position error (km)", fontsize=9)
    ax.set_xlabel("Time since release (GNSS lost at 3 h)", fontsize=9)
    ax.set_title("24 h Drift Forecast Benchmark (120 runs)  [SIMULATED]", fontsize=9.3, pad=8, fontweight="bold")
    leg = ax.legend(frameon=True, facecolor=BG, edgecolor=GRID, fontsize=7.6, loc="upper left")
    for t in leg.get_texts():
        t.set_color(TEXT)
    fig.tight_layout(pad=0.85)
    fig.savefig(OUT / "fig_drift_comparison.png", dpi=240, facecolor=BG)
    plt.close(fig)


def _draw_geojson(ax: plt.Axes, geom: dict, **kwargs) -> None:
    gtype = geom.get("type")
    if gtype == "Polygon":
        polys = [geom["coordinates"]]
    elif gtype == "MultiPolygon":
        polys = geom["coordinates"]
    else:
        return
    for poly in polys:
        if not poly:
            continue
        ext = np.array(poly[0], dtype=float)
        ax.add_patch(MplPolygon(ext, closed=True, **kwargs))


def fig_sar_map() -> None:
    coast = json.loads((ROOT / "web" / "src" / "data" / "coastline.json").read_text(encoding="utf-8"))
    run_dir = ROOT / "data" / "runs" / "demo_virtual_seed42"
    fixes = json.loads((run_dir / "fixes.json").read_text(encoding="utf-8"))
    track = json.loads((run_dir / "track.json").read_text(encoding="utf-8"))
    forecasts = json.loads((run_dir / "forecasts.json").read_text(encoding="utf-8"))
    dop = next(f for f in fixes if f["source"] == "doppler")
    gnss = next(f for f in fixes if f["source"] == "gnss")
    fc12 = next(fc for fc in forecasts if abs(fc["lead_h"] - 12.0) < 0.01)

    fig, (ax_ov, ax_zm) = plt.subplots(1, 2, figsize=(6.3, 3.45), gridspec_kw={"width_ratios": [1.0, 1.3]}, facecolor=BG)
    for ax in (ax_ov, ax_zm):
        ax.set_facecolor("#071222")
        for sp in ax.spines.values():
            sp.set_color(GRID)
        ax.tick_params(colors=MUTED, labelsize=7.2)
        ax.grid(True, color="#142947", lw=0.5, ls="--")
        for feat in coast["features"]:
            _draw_geojson(ax, feat["geometry"], facecolor="#1B2B44", edgecolor="#4B668D", lw=0.65, zorder=1)

    # Overview panel: India / Sri Lanka + A/B mirror candidates!
    ab = dop["quality"]["ab_no_prior"]
    a_lat, a_lon = ab["a"]
    b_lat, b_lon = ab["b"]
    ax_ov.plot([a_lon, b_lon], [a_lat, b_lat], ls="--", color=RED, lw=1.0, alpha=0.8, zorder=3)
    ax_ov.scatter([a_lon], [a_lat], s=55, facecolors="none", edgecolors=VIOLET, lw=1.8, zorder=4, label="Cand. A")
    ax_ov.scatter([b_lon], [b_lat], s=55, facecolors="none", edgecolors=RED, lw=1.8, zorder=4, label="Cand. B")
    ax_ov.text(a_lon - 0.5, a_lat + 0.8, "A", color=VIOLET, fontsize=8, fontweight="bold", ha="right")
    ax_ov.text(b_lon + 0.5, b_lat + 0.8, "B", color=RED, fontsize=8, fontweight="bold", ha="left")
    ax_ov.set_xlim(min(74, b_lon - 3), max(98, b_lon + 4))
    ax_ov.set_ylim(5, 21)
    ax_ov.set_title(f"A/B Ambiguity ({ab['separation_km']:.0f} km)", fontsize=8.3, color=TEXT, fontweight="bold", pad=6)
    ax_ov.set_xlabel("Longitude (°E)", fontsize=7.5, color=MUTED)
    ax_ov.set_ylabel("Latitude (°N)", fontsize=7.5, color=MUTED)

    # Zoomed panel: 12 h HDR search-area polygons + EKF track + 2x2 Doppler ellipse + GNSS
    pstyle = {
        0.95: dict(facecolor=BLUE, edgecolor=BLUE, alpha=0.22, lw=1.2, zorder=2),
        0.9: dict(facecolor=AMBER, edgecolor=AMBER, alpha=0.28, lw=1.3, zorder=3),
        0.5: dict(facecolor=ORANGE, edgecolor=ORANGE, alpha=0.45, lw=1.6, zorder=4),
    }
    feats = sorted(fc12["geojson"]["features"], key=lambda f: -float(f["properties"]["prob"]))
    lons_all, lats_all = [dop["lon"], gnss["lon"]], [dop["lat"], gnss["lat"]]
    for feat in feats:
        pr = float(feat["properties"]["prob"])
        _draw_geojson(ax_zm, feat["geometry"], **pstyle.get(pr, pstyle[0.95]))
        g = feat["geometry"]
        rings = [g["coordinates"][0]] if g["type"] == "Polygon" else [p[0] for p in g["coordinates"]]
        for rng in rings:
            arr = np.array(rng)
            lons_all.extend(arr[:, 0].tolist())
            lats_all.extend(arr[:, 1].tolist())

    tr_lats = [p["lat"] for p in track]
    tr_lons = [p["lon"] for p in track]
    ax_zm.plot(tr_lons, tr_lats, color=CYAN, lw=1.8, zorder=5, label="EKF track")
    ring_d = np.array(dop["quality"]["ellipse_95"])
    ax_zm.plot(ring_d[:, 0], ring_d[:, 1], color=VIOLET, lw=1.4, zorder=6, label="95% 2×2 ellipse")
    ax_zm.scatter([dop["lon"]], [dop["lat"]], s=30, color=VIOLET, edgecolor="white", lw=0.6, zorder=7, label="Blind fix")
    ax_zm.scatter([gnss["lon"]], [gnss["lat"]], s=24, color=GREEN, edgecolor="white", lw=0.6, zorder=7, label="SIM GNSS")

    pad_x = (max(lons_all) - min(lons_all)) * 0.22 + 0.03
    pad_y = (max(lats_all) - min(lats_all)) * 0.22 + 0.03
    ax_zm.set_xlim(min(lons_all) - pad_x, max(lons_all) + pad_x)
    ax_zm.set_ylim(min(lats_all) - pad_y, max(lats_all) + pad_y)
    ax_zm.set_title(f"12 h HDR Search Area ({fc12['area_km2']:.0f} km²) [VIRTUAL]", fontsize=8.3, color=TEXT, fontweight="bold", pad=6)
    ax_zm.set_xlabel("Longitude (°E)", fontsize=7.5, color=MUTED)
    leg = ax_zm.legend(frameon=True, facecolor=BG, edgecolor=GRID, fontsize=6.6, loc="lower left")
    for t in leg.get_texts():
        t.set_color(TEXT)

    fig.tight_layout(pad=0.8)
    fig.savefig(OUT / "fig_sar_map.png", dpi=240, facecolor=BG)
    plt.close(fig)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    fig_quantization()
    fig_doppler_pass()
    fig_doppler_scaling()
    fig_drift_comparison()
    fig_sar_map()
    for p in sorted(OUT.glob("*.png")):
        print("Wrote", p.name, p.stat().st_size, "bytes")


if __name__ == "__main__":
    main()
