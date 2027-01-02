"""Build an editable native 12-slide widescreen 16:9 PowerPoint (.pptx) companion deck
for Team TESTBENCHERS (Ingenium PRAGYAN'27, PS-03) matching the PDF submission deck.
"""
from __future__ import annotations

import json
import pathlib

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import PP_ALIGN
from pptx.util import Inches, Pt

ROOT = pathlib.Path(__file__).resolve().parents[1]
ASSETS = ROOT / "docs" / "round1_assets"
PPTX_OUT = ROOT / "docs" / "SeaBeacon-LEO_Round1_Abstract_TESTBENCHERS.pptx"

BG = RGBColor(0x07, 0x11, 0x20)
CARD = RGBColor(0x10, 0x20, 0x3A)
BORDER = RGBColor(0x1F, 0x35, 0x58)
CYAN = RGBColor(0x22, 0xD3, 0xEE)
BLUE = RGBColor(0x7D, 0xD3, 0xFC)
AMBER = RGBColor(0xFD, 0xE6, 0x8A)
GREEN = RGBColor(0x6E, 0xE7, 0xB7)
VIOLET = RGBColor(0xDD, 0xD6, 0xFE)
RED = RGBColor(0xFC, 0xA5, 0xA5)
WHITE = RGBColor(0xF8, 0xFA, 0xFC)
TEXT = RGBColor(0xCB, 0xD5, 0xE1)
MUTED = RGBColor(0x90, 0xA4, 0xBF)


def _bg(slide) -> None:
    fill = slide.background.fill
    fill.solid()
    fill.fore_color.rgb = BG


def _box(slide, x, y, w, h, fill_rgb=CARD, line_rgb=BORDER, radius=True):
    shape_type = MSO_SHAPE.ROUNDED_RECTANGLE if radius else MSO_SHAPE.RECTANGLE
    sh = slide.shapes.add_shape(shape_type, Inches(x), Inches(y), Inches(w), Inches(h))
    sh.fill.solid()
    sh.fill.fore_color.rgb = fill_rgb
    sh.line.color.rgb = line_rgb
    sh.line.width = Pt(1.0)
    if radius:
        try:
            sh.adjustments[0] = 0.04
        except Exception:
            pass
    return sh


def _text(slide, x, y, w, h, text, size=12, color=TEXT, bold=False, align=PP_ALIGN.LEFT):
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.margin_left = tf.margin_right = Inches(0.05)
    tf.margin_top = tf.margin_bottom = Inches(0.03)
    p = tf.paragraphs[0]
    p.alignment = align
    r = p.add_run()
    r.text = text
    r.font.name = "Segoe UI"
    r.font.size = Pt(size)
    r.font.color.rgb = color
    r.font.bold = bold
    return tb


def _bullets(slide, x, y, w, h, items, size=11, color=TEXT, space_after=5):
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.margin_left = Inches(0.08)
    tf.margin_top = Inches(0.04)
    for i, item in enumerate(items):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.space_after = Pt(space_after)
        r = p.add_run()
        r.text = f"•  {item}"
        r.font.name = "Segoe UI"
        r.font.size = Pt(size)
        r.font.color.rgb = color
    return tb


def _header(slide, eyebrow, title, pill, slide_no):
    _bg(slide)
    _text(slide, 0.55, 0.28, 9.5, 0.25, eyebrow.upper(), size=9.5, color=CYAN, bold=True)
    _text(slide, 0.55, 0.50, 9.8, 0.45, title, size=22, color=WHITE, bold=True)
    pb = _box(slide, 10.25, 0.42, 2.53, 0.34, fill_rgb=RGBColor(0x10, 0x24, 0x3F), line_rgb=RGBColor(0x2A, 0x4B, 0x77))
    _text(slide, 10.25, 0.46, 2.53, 0.28, pill, size=9, color=BLUE, bold=True, align=PP_ALIGN.CENTER)
    sep = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0.55), Inches(1.02), Inches(12.23), Inches(0.015))
    sep.fill.solid()
    sep.fill.fore_color.rgb = BORDER
    sep.line.fill.background()
    _text(slide, 0.55, 7.10, 9.0, 0.26, "SeaBeacon-LEO  ·  Team TESTBENCHERS  ·  Ingenium PRAGYAN'27  ·  Space Tech (PS-03)", size=8.5, color=MUTED)
    _text(slide, 10.8, 7.10, 2.0, 0.26, f"Slide {slide_no} / 12", size=8.5, color=MUTED, align=PP_ALIGN.RIGHT)
    return pb


def _table(slide, x, y, w, h, rows, col_widths=None, font_size=9.5):
    tbl_sh = slide.shapes.add_table(len(rows), len(rows[0]), Inches(x), Inches(y), Inches(w), Inches(h))
    tbl = tbl_sh.table
    if col_widths:
        for idx, cw in enumerate(col_widths):
            tbl.columns[idx].width = Inches(cw)
    for r_idx, row in enumerate(rows):
        for c_idx, val in enumerate(row):
            cell = tbl.cell(r_idx, c_idx)
            cell.fill.solid()
            cell.fill.fore_color.rgb = RGBColor(0x0C, 0x1B, 0x31) if r_idx == 0 else CARD
            cell.margin_left = cell.margin_right = Inches(0.08)
            cell.margin_top = cell.margin_bottom = Inches(0.04)
            tf = cell.text_frame
            tf.word_wrap = True
            p = tf.paragraphs[0]
            r = p.add_run()
            r.text = str(val)
            r.font.name = "Segoe UI"
            r.font.size = Pt(font_size)
            r.font.bold = r_idx == 0 or c_idx == 0
            r.font.color.rgb = BLUE if r_idx == 0 else TEXT


def build_pptx() -> None:
    mv = json.loads((ROOT / "data" / "runs" / "demo_virtual_seed42" / "metrics.json").read_text(encoding="utf-8"))
    mgd = json.loads((ROOT / "data" / "runs" / "demo_gnss_denied" / "metrics.json").read_text(encoding="utf-8"))
    fx = json.loads((ROOT / "data" / "runs" / "demo_virtual_seed42" / "fixes.json").read_text(encoding="utf-8"))
    dop = next(f for f in fx if f["source"] == "doppler")
    sim_dop = json.loads((ROOT / "tools" / "reference_sims" / "sim_doppler_results.json").read_text(encoding="utf-8"))
    ab_km = dop["quality"]["ab_no_prior"]["separation_km"]

    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    blank = prs.slide_layouts[6]

    # Slide 1: Cover
    s = prs.slides.add_slide(blank)
    _bg(s)
    _box(s, 0.55, 0.50, 6.4, 0.36, fill_rgb=RGBColor(0x10, 0x24, 0x3F), line_rgb=RGBColor(0x2A, 0x4B, 0x77))
    _text(s, 0.65, 0.54, 6.2, 0.28, "INGENIUM PRAGYAN'27  ·  NIT TIRUCHIRAPPALLI  ·  SPACE TECH (PS-03)", size=9, color=CYAN, bold=True)
    _box(s, 9.5, 0.50, 3.25, 0.36, fill_rgb=RGBColor(0x78, 0x35, 0x0F), line_rgb=RGBColor(0xF5, 0x9E, 0x0B))
    _text(s, 9.55, 0.54, 3.15, 0.28, "ROUND 1 ABSTRACT · NO HW CLAIMS", size=8.8, color=AMBER, bold=True, align=PP_ALIGN.CENTER)
    _text(s, 0.55, 1.80, 10.0, 0.35, "VYOMIC / AERODOME TECHNOLOGIES PROBLEM STATEMENT", size=11, color=CYAN, bold=True)
    _text(s, 0.55, 2.15, 10.5, 1.0, "SeaBeacon-LEO", size=54, color=WHITE, bold=True)
    _text(
        s, 0.55, 3.20, 9.8, 1.1,
        "A GNSS-Optional Maritime Distress Beacon with Hardware-in-the-Loop LEO-Doppler Positioning & Drift-Aware Search-Area Forecasting",
        size=21, color=BLUE,
    )
    _text(s, 0.55, 4.45, 9.5, 0.4, "ESP32 + Ra-02 (433.92 MHz LoRa)  ·  Blind LM Doppler Solver  ·  EKF + 500-Particle Leeway  ·  No ML · No 406 MHz", size=12, color=AMBER, bold=True)
    _box(s, 0.55, 4.92, 6.75, 0.48, fill_rgb=RGBColor(0x0F, 0x23, 0x40), line_rgb=CYAN)
    repo_tb = s.shapes.add_textbox(Inches(0.68), Inches(4.99), Inches(6.50), Inches(0.34))
    rtf = repo_tb.text_frame
    rtf.margin_left = rtf.margin_right = Inches(0.04)
    rp = rtf.paragraphs[0]
    r1 = rp.add_run()
    r1.text = "GITHUB REPO:  "
    r1.font.name = "Segoe UI"; r1.font.size = Pt(10.5); r1.font.color.rgb = CYAN; r1.font.bold = True
    r2 = rp.add_run()
    r2.text = "https://github.com/devaram0618-beep/seabeacon-leo"
    r2.font.name = "Consolas"; r2.font.size = Pt(11.0); r2.font.color.rgb = WHITE; r2.font.bold = True; r2.font.underline = True
    r2.hyperlink.address = "https://github.com/devaram0618-beep/seabeacon-leo"
    sep = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0.55), Inches(5.65), Inches(12.23), Inches(0.02))
    sep.fill.solid(); sep.fill.fore_color.rgb = BORDER; sep.line.fill.background()
    for i, (k, v, sub, col) in enumerate([
        ("TEAM", "TESTBENCHERS", "5/5 Registered · Inter-disciplinary", WHITE),
        ("DOMAIN & TRACK", "Space Tech · PS-03", "LEO Maritime SAR", CYAN),
        ("EXTENDED DEADLINE", "03 Jan 2027", "R2: 18–24 Jan · Final: 20 Feb", AMBER),
        ("STATUS TODAY", "Software Complete", "36/36 pytest · HW pending", GREEN),
    ]):
        xx = 0.55 + i * 3.1
        _text(s, xx, 5.85, 2.9, 0.25, k, size=8.5, color=MUTED, bold=True)
        _text(s, xx, 6.10, 2.9, 0.35, v, size=15, color=col, bold=True)
        _text(s, xx, 6.48, 2.9, 0.25, sub, size=9.5, color=MUTED)

    # Slide 2: Problem & Abstract
    s = prs.slides.add_slide(blank)
    _header(s, "01 · Motivation & Problem Statement", "Why Offshore Distress Beacons Need More Than GNSS", "PS-03 · Maritime SAR", 2)
    _box(s, 0.55, 1.25, 12.23, 1.45, line_rgb=CYAN)
    _text(s, 0.72, 1.38, 11.88, 1.20,
          "Abstract Summary: Stranded fishermen far offshore lose mobile/VHF coverage, and GNSS-only beacons transmit nothing when GNSS is damaged, shadowed, or jammed. "
          "SeaBeacon-LEO is a bench-scale ESP32 + Ra-02 (SX1278) distress beacon that also acts as a hardware-in-the-loop (HIL) LEO Doppler emulator at 433.92 MHz "
          "(constant power, ≤+8 dBm into λ/4 whip ≈ 6.3 mW e.r.p., ≤10% duty). A blind receiver node measures carrier offset via FEI (cross-checked on dedicated CW segments by a borrowed RTL-SDR, when available) and estimates "
          "position, drift velocity & trajectory—with A/B mirror candidates and a full 2×2 anisotropic covariance—feeding an EKF and published-coefficient leeway ensemble for search-area polygons.",
          size=12.5, color=WHITE)
    for i, (t, col, items) in enumerate([
        ("406 MHz EPIRB (Cospas-Sarsat)", AMBER, ["Nominal ~5 km LEOSAR 95% accuracy, A/B candidates [PUBLISHED].", "Gap: High cost & restricted 406 MHz band."]),
        ("ISRO DAT / DAT-SG", BLUE, [">20,000 units via INSAT (402.65–402.67 MHz) + NavIC [PUBLISHED].", "Gap: No independent LEO Doppler fix if GNSS fails."]),
        ("Hobby LoRa SOS Beacons", RED, ["ESP32 + LoRa + GPS terrestrial transmitters.", "Gap: No orbit Doppler, no covariance, no drift forecast."]),
    ]):
        xx = 0.55 + i * 4.15
        _box(s, xx, 2.95, 3.92, 1.55)
        _text(s, xx + 0.14, 3.08, 3.64, 0.30, t, size=12, color=col, bold=True)
        _bullets(s, xx + 0.12, 3.45, 3.66, 0.95, items, size=10.5)
    _table(s, 0.55, 4.75, 12.23, 2.10, [
        ["PS-03 Deliverable", "SeaBeacon-LEO Implementation", "Status (02 Jan 2027)"],
        ["Low-cost beacon", "ESP32 + Ra-02 (433 MHz) + NEO-6M + SOS (~₹1.2k–1.6k core; ~₹2.15k–3.4k total)", "HW pending · FW hardened"],
        ["Ground payload replica", "ESP32 + Ra-02 FEI receiver + RTL-SDR CW check (when available)", "Host SW complete"],
        ["Position + uncertainty", "Blind LM solver: lat/lon, bias, drift, A/B, 2×2 cov, NEES", "Verified VIRTUAL"],
        ["Drift & search area", "Joseph EKF + 500-particle RK4 leeway → 50/90/95% GeoJSON", "Verified VIRTUAL"],
        ["Rescue UI & alerts", "FastAPI + SQLite + WS + offline React/Leaflet console", "Built & Live (Virtual)"],
    ], col_widths=[2.7, 6.8, 2.73], font_size=10)

    # Slide 3: Honest Scope
    s = prs.slides.add_slide(blank)
    _header(s, "02 · Scientific Integrity & Scope", "What Is Real, Emulated, Synthetic, and Excluded", "Zero Over-Claiming", 3)
    for i, (t, col, items) in enumerate([
        ("REAL (in REAL/HIL)", GREEN, ["433.92 MHz LoRa link", "Tx/Rx crystal offset & drift", "SX1278 FEI, RSSI, SNR", "22-byte CRC-16 decode", "NEO-6M GNSS (outdoors)", "RTL-SDR CW (when avail.)"]),
        ("EMULATED", AMBER, ["LEO orbit pass (SGP4)", "Doppler dynamics only", "RegFrf step 61.035 Hz", "Constant power (≤+8 dBm)", "Real-time 12-min passes"]),
        ("SYNTHETIC", BLUE, ["Drifting ocean demo", "Hidden HIL target pos", "Offline env fallback", "VIRTUAL software radio"]),
        ("NOT USED", RED, ["No link-budget fading", "No machine learning", "No cloud requirement", "No 406 MHz TX", "No fabricated metrics"]),
    ]):
        xx = 0.55 + i * 3.10
        _box(s, xx, 1.30, 2.92, 2.65, line_rgb=col)
        _text(s, xx + 0.14, 1.44, 2.64, 0.30, t, size=12, color=col, bold=True)
        _bullets(s, xx + 0.12, 1.82, 2.68, 2.0, items, size=10.8)
    _box(s, 0.55, 4.20, 6.0, 1.35, line_rgb=AMBER)
    _text(s, 0.72, 4.32, 5.65, 1.12,
          "Resolution ≠ Accuracy:\nFEI register step = 0.131 Hz @ 125 kHz (2²⁴/32 MHz × BW[kHz]/500). RegFrf step = 61.035 Hz (32 MHz/2¹⁹). "
          "Real accuracy is set by FEI noise, quantisation, crystal drift, and USB timing — measured in the Week-1 Gate (T1–T4b).",
          size=10.5, color=AMBER)
    _box(s, 6.78, 4.20, 6.0, 1.35, line_rgb=VIOLET)
    _text(s, 6.95, 4.32, 5.65, 1.12,
          "Regulatory Stance (G.S.R. 347(E), 9 May 2022):\nBand 433.05–434.79 MHz, ≤10 mW e.r.p., ≤10% duty, EN 300 220. Indoor bench-scale, ≤+8 dBm into λ/4 whip (~6.3 mW e.r.p.). "
          "Self-built prototype has no type approval: regulatory conformance to be verified.",
          size=10.5, color=TEXT)
    _box(s, 0.55, 5.75, 12.23, 1.10)
    _text(s, 0.72, 5.88, 11.9, 0.85,
          "Four Modes (Permanent UI Badge):   REAL (outdoor GNSS + AUTO)   |   HIL (hardware Doppler injection)   |   VIRTUAL (software radio)   |   REPLAY (deterministic recorded logs)",
          size=11.5, color=CYAN, bold=True)

    # Slide 4: Architecture
    s = prs.slides.add_slide(blank)
    _header(s, "03 · System Architecture", "End-to-End Bench Chain & Enforced Blindness Wall", "M1 – M18 Modular", 4)
    _box(s, 0.55, 1.25, 12.23, 3.65, line_rgb=CYAN)
    _text(s, 0.78, 1.48, 3.6, 0.32, "HIL EMULATOR (PRIVATE TRUTH)", size=10, color=AMBER, bold=True)
    _box(s, 0.78, 1.90, 3.0, 0.90, line_rgb=AMBER)
    _text(s, 0.92, 2.02, 2.7, 0.65, "M6 Scenario Controller\nHidden (lat, lon) + TLE → K=4 trains\nWrites data/truth/<run>.json", size=10, color=WHITE)
    _box(s, 0.78, 3.15, 3.0, 0.90, line_rgb=BLUE)
    _text(s, 0.92, 3.27, 2.7, 0.65, "M1 Beacon Node\nESP32 + Ra-02 + NEO-6M\nPower Bank (standalone; no dual-5V)", size=9.6, color=WHITE)
    wall = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(4.15), Inches(1.40), Inches(0.06), Inches(3.30))
    wall.fill.solid(); wall.fill.fore_color.rgb = RED; wall.line.fill.background()
    _text(s, 3.70, 4.46, 0.96, 0.28, "BLIND WALL", size=8, color=RED, bold=True, align=PP_ALIGN.CENTER)
    for i, (ttl, body, col) in enumerate([
        ("M2 Receiver → M3/M4", "ESP32 + Ra-02 FEI JSONL\nMonotonic clock · SYNC cal\nCRC-16 · Epoch mean & σ", BLUE),
        ("M7 Blind LM Solver", "TLE + f0 + time ONLY (M5)\n[lat, lon, bias, drift]\nA/B cands · 2×2 covariance", VIOLET),
        ("M10 EKF + M8/M9/M11", "State [E, N, bE, bN]\n85 OpenDrift leeway classes\n500-pt RK4 → 50/90/95% HDR", GREEN),
        ("M12–M14 API & UI", "FastAPI · SQLite · WS live\nOffline React + Leaflet\nDETECTED/LOCATED/TRACKED", CYAN),
    ]):
        xx = 4.48 + i * 2.04
        _box(s, xx, 1.90, 1.92, 1.75, line_rgb=col)
        _text(s, xx + 0.10, 2.04, 1.72, 0.42, ttl, size=10, color=col, bold=True)
        _text(s, xx + 0.10, 2.52, 1.72, 1.0, body, size=9.2, color=TEXT)
    _box(s, 4.48, 3.92, 4.0, 0.72, line_rgb=RED)
    _text(s, 4.62, 4.02, 3.72, 0.52, "M16 Post-Run Evaluator (ONLY reader of Truth)\nRMS · CEP · NEES · coverage · PER vs RSSI · c_ls", size=9.2, color=RED, bold=True)
    _box(s, 8.70, 3.92, 3.85, 0.72, line_rgb=AMBER)
    _text(s, 8.84, 4.02, 3.55, 0.52, "Borrowed RTL-SDR · M18 CW (when available)\nCW segments between packets · 240 kS/s", size=9.0, color=AMBER, bold=True)
    for i, (h, b) in enumerate([
        ("Blindness Enforced", "AST unit test test_blindness.py fails if est/ or drift/ imports scenario/truth modules or accepts truth arguments."),
        ("Timing & Midpoint Fix", "Host monotonic clock + SYNC RTT/2 calibration. Train-midpoint evaluation fixed a 2.65 km along-track bias."),
        ("Security & Replay", "API binds 127.0.0.1 only, X-API-Key constant-time auth, truth excluded from SQLite, HTTP 409 during active runs."),
    ]):
        xx = 0.55 + i * 4.15
        _box(s, xx, 5.18, 3.92, 1.65)
        _text(s, xx + 0.14, 5.32, 3.64, 0.30, h, size=12, color=CYAN, bold=True)
        _text(s, xx + 0.14, 5.68, 3.64, 1.0, b, size=10.5, color=TEXT)

    # Slide 5: Hardware Stack
    s = prs.slides.add_slide(blank)
    _header(s, "04 · Hardware & Safety", "Final Confirmed Hardware Stack, Pin Map & RF Safety", "Hardware: 30 pts", 5)
    _table(s, 0.55, 1.25, 7.15, 3.95, [
        ["Component", "Qty", "Est. INR", "Role"],
        ["ESP32 DevKit (30-pin)", "2", "~800 total", "Beacon & Receiver MCUs"],
        ["Ra-02 (SX1278) 433 MHz", "2", "446–706 ea", "LoRa TX/RegFrf + RX/FEI"],
        ["NEO-6M GNSS + antenna", "1", "310–499", "Outdoor fix (UART2)"],
        ["Wires, perfboard", "1 set", "~100", "Assembly"],
        ["17.3 cm wire / spring ant.", "2", "0–300", "λ/4 antenna (mandatory)"],
        ["470 µF + 100 nF, btn, LED", "1 set", "50–150", "Decoupling & SOS UI"],
        ["USB data cables", "2", "0–150", "115,200 baud serial"],
        ["Power bank / RTL-SDR", "1+1", "0 (own/lab)", "Beacon power / CW check"],
        ["Estimated Total", "—", "~₹2,150–3,400", "Sum ₹2,152–3,411 (excl. opt. atten.)"],
    ], col_widths=[2.65, 0.7, 1.45, 2.35], font_size=9.5)
    _table(s, 7.95, 1.25, 4.83, 3.95, [
        ["ESP32 Pin", "Connects To", "Node"],
        ["GPIO18 / 19 / 23", "Ra-02 SCK/MISO/MOSI", "Both"],
        ["GPIO5 (strapping)", "Ra-02 NSS", "Both"],
        ["GPIO14", "Ra-02 RESET", "Both"],
        ["GPIO26 / 27", "Ra-02 DIO0 / DIO1", "Both"],
        ["GPIO16 / 17 (UART2)", "NEO-6M TX / RX", "Beacon"],
        ["GPIO32 / 13", "SOS Btn / LED+330Ω", "Beacon"],
        ["3V3 / GND", "470 µF + 100 nF cap", "Ra-02 VCC"],
    ], col_widths=[1.85, 2.05, 0.93], font_size=9.2)
    _box(s, 0.55, 5.45, 12.23, 1.38, line_rgb=AMBER)
    _text(s, 0.74, 5.60, 11.85, 1.12,
          "Safety & Firmware Readiness:\n"
          "•  Never transmit without an antenna; keep nodes 1–2 m apart; RTL-SDR ≥ 2 m away at low gain; PA_BOOST +2..+8 dBm; NEVER 406 MHz.\n"
          "•  Beacon & receiver starters hardened (UTC civil-date conversion, 433.05–434.79 MHz bounds, watchdog, receiver SPI.begin); PlatformIO flash pending hardware.",
          size=10.5, color=AMBER)

    # Slide 6: RF Link & 61 Hz
    s = prs.slides.add_slide(blank)
    _header(s, "05 · RF Link & Protocol Design", "22-Byte CRC Frame & Mitigating the 61 Hz RegFrf Step", "RF Link: 20 pts", 6)
    _box(s, 0.55, 1.25, 12.23, 0.85, line_rgb=BLUE)
    _text(s, 0.70, 1.34, 11.9, 0.65,
          "22-Byte Big-Endian Frame:   [0] flags  |  [1–4] beacon_id  |  [5–6] seq  |  [7–10] utc_s (since 2026)  |  [11–13] lat (int24)  |  [14–16] lon (int24)  |  [17–18] status (hAcc)  |  [19] train_idx/len  |  [20–21] CRC-16\n"
          "LoRa 125 kHz · CR 4/5 · Sync 0x12 · Preamble 8 · HW CRC + App CRC-16 · 1,000 test vectors · GNSS_OK=0 zeroes lat, lon & hAcc (in status B17–18; flags B0 kept)",
          size=9.6, color=WHITE, bold=True)
    s.shapes.add_picture(str(ASSETS / "fig_quantization.png"), Inches(0.55), Inches(2.30), width=Inches(6.65))
    _table(s, 7.45, 2.30, 5.33, 2.15, [
        ["SF", "Airtime", "K=4/12s Duty", "Min Int.", "Planner"],
        ["SF7", "56.6 ms", "1.89%", "2.26 s", "ALLOW"],
        ["SF8", "102.9 ms", "3.43%", "4.12 s", "ALLOW"],
        ["SF9 (def.)", "205.8 ms", "6.86%", "8.23 s", "ALLOW"],
        ["SF10", "370.7 ms", "12.36%", "14.83 s", "REFUSED"],
        ["SF11–12", "0.74–1.48 s", "24.7–49.4%", "29.6–59.3 s", "REFUSED"],
    ], col_widths=[1.15, 1.05, 1.2, 0.98, 0.95], font_size=9.2)
    _box(s, 7.45, 4.65, 5.33, 1.95, line_rgb=AMBER)
    _text(s, 7.62, 4.78, 5.0, 0.30, "K=4 Error-Diffusion Train Planner [SIMULATED]", size=11, color=AMBER, bold=True)
    _bullets(s, 7.60, 5.12, 5.02, 1.4, [
        "Plain 61 Hz rounding → 1.51 km bias (fixed rounding phase); random phase: 0.29 km bias / 2.28 km RMS.",
        "Dithering cancels bias (0.12 km) but raises RMS to 2.28 km.",
        "K=4 interleaved train (~15.3 Hz eff. step) → 0.44 km fixed-phase mean, 0.95 km RMS.",
    ], size=10.2)

    # Slide 7: Blind Doppler Solver
    s = prs.slides.add_slide(blank)
    _header(s, "06 · Positioning Algorithm (M5 & M7)", "Blind Single-Pass LEO Doppler Solver & Real NOAA-20 Fit", "Location: 20 pts", 7)
    _box(s, 0.55, 1.25, 5.95, 0.65, line_rgb=VIOLET)
    _text(s, 0.70, 1.38, 5.65, 0.45, "y_e = b0 + b1(t_e − t_ref) − (f0/c)·ρ̇(t_e; lat, lon)    [SGP4 TEME→ECEF]", size=11.5, color=VIOLET, bold=True)
    _box(s, 0.55, 2.05, 5.95, 3.35)
    _bullets(s, 0.70, 2.20, 5.65, 3.05, [
        "Inputs ONLY: FreqObs(t, f, σ), TLE, nominal f0, pass start UTC.",
        "Init from smoothed max slope & zero crossing → handles ±10 kHz bias.",
        "Outputs both A & B mirror candidates (~1,447 km apart) when no prior.",
        "Weighted LM over [lat, lon, b0, b1]; full 2×2 cov in ENU × c_ls.",
        "Gates: ≥4 epochs, span ≥300 s, max el 10°–75°, residual RMS < 3σ.",
        "Epoch σ_e = √(σ_fei²/n + σ_q²), widened automatically on packet drops.",
    ], size=10.8, space_after=8)
    s.shapes.add_picture(str(ASSETS / "fig_doppler_pass.png"), Inches(6.72), Inches(1.25), width=Inches(6.06))
    for i, (num, lbl, col) in enumerate([
        (f"{mv['doppler_rms_m']:.0f} m", "Single-pass blind (seed 42, 43.95° el) [VIR]", CYAN),
        (f"{dop['sig_along_m']:.0f} / {dop['sig_cross_m']:.0f} m", "σ_along / σ_cross (2.6×) [VIRTUAL]", VIOLET),
        (f"{ab_km:.0f} km", "A/B mirror separation [VIRTUAL]", RED),
        (f"{mgd['doppler_rms_m']/1000:.2f} km", "GNSS-denied blind (0 GNSS, seed 99) [VIR]", GREEN),
    ]):
        xx = 0.55 + i * 3.10
        _box(s, xx, 5.65, 2.92, 1.05, line_rgb=col)
        _text(s, xx + 0.15, 5.80, 2.62, 0.45, num, size=22, color=WHITE, bold=True)
        _text(s, xx + 0.15, 6.26, 2.62, 0.32, lbl, size=9.2, color=MUTED)

    # Slide 8: Doppler Scaling
    s = prs.slides.add_slide(blank)
    _header(s, "07 · Sensitivity & Monte-Carlo Verification", "Noise Scaling, Overhead Degeneracy & Oscillator Drift", "SIMULATED Ref.", 8)
    s.shapes.add_picture(str(ASSETS / "fig_doppler_scaling.png"), Inches(0.55), Inches(1.25), width=Inches(12.23))
    for i, (h, b, col) in enumerate([
        ("Linear Noise Scaling [SIM]", "40° pass, 30 epochs: 0.22 km @ 2 Hz · 1.12 km @ 10 Hz · 2.24 km @ 20 Hz · 5.60 km @ 50 Hz. 60 epochs @ 10 Hz: 0.84 km.", CYAN),
        ("75° Overhead Gate [SIM]", "Near-overhead (80°) loses cross-track observability: RMS explodes to 95.4 km (27% coverage). Flagged Insufficient.", RED),
        ("Oscillator Drift Fit [SIM]", f"σ_drift=0.05 Hz/s: ignoring drift gives {sim_dop['drift'][0]['rms_km']:.2f} km RMS (36% cov); fitting b1 cuts error to {sim_dop['drift'][1]['rms_km']:.2f} km RMS.", GREEN),
    ]):
        xx = 0.55 + i * 4.15
        _box(s, xx, 5.05, 3.92, 1.65, line_rgb=col)
        _text(s, xx + 0.14, 5.20, 3.64, 0.30, h, size=11.5, color=col, bold=True)
        _text(s, xx + 0.14, 5.56, 3.64, 0.98, b, size=10.2, color=TEXT)

    # Slide 9: EKF & Search Area
    s = prs.slides.add_slide(blank)
    _header(s, "08 · Drift Prediction & Search Areas (M8–M11)", "EKF Velocity-Bias Tracking & Probabilistic Leeway Polygons", "Drift: 10 pts", 9)
    s.shapes.add_picture(str(ASSETS / "fig_drift_comparison.png"), Inches(0.55), Inches(1.25), width=Inches(5.85))
    s.shapes.add_picture(str(ASSETS / "fig_sar_map.png"), Inches(6.62), Inches(1.25), width=Inches(6.16))
    for i, (h, b, col) in enumerate([
        ("Joseph-Form EKF (M10 · PVT)", "State [E, N, bE, bN] outputs position, drift velocity (ve, vn) & trajectory. Full 2×2 R, χ² 13.8. NEES ∈ [1.5, 2.6] (100 seeds).", GREEN),
        ("Published Leeway & Env (M8–M9)", "85 published OpenDrift OBJECTPROP.DAT classes (default FISHING-VESSEL-1). Open-Meteo FROM/TO + cache/SYNTHETIC fallback.", VIOLET),
        ("500-Particle RK4 Ensemble (M11)", "Perturbs wind (1.5 m/s, 15°), current (0.07 m/s), 4%/h sign flips. KDE 50/90/95% GeoJSON at 1, 3, 6, 12, 24 h.", BLUE),
    ]):
        xx = 0.55 + i * 4.15
        _box(s, xx, 5.10, 3.92, 1.60, line_rgb=col)
        _text(s, xx + 0.14, 5.25, 3.64, 0.30, h, size=11, color=col, bold=True)
        _text(s, xx + 0.14, 5.60, 3.64, 0.95, b, size=10, color=TEXT)

    # Slide 10: Readiness & Week-1 Gate
    s = prs.slides.add_slide(blank)
    _header(s, "09 · Execution Proof & Risk Gate", "Software Stack Ready Today · Week-1 Hardware Gate (T1–T4b)", "Ready for R2", 10)
    _box(s, 0.55, 1.25, 6.0, 2.35, line_rgb=GREEN)
    _text(s, 0.72, 1.38, 5.6, 0.30, "ALREADY BUILT & VERIFIED (31 Dec 2026) [SOFTWARE]", size=11, color=GREEN, bold=True)
    _bullets(s, 0.70, 1.72, 5.68, 1.78, [
        "M3–M18 complete: hub, obs, SGP4, blind solver, HIL/virtual, drift/EKF/ensemble, API/SQLite/WS, alerts, CLI, evaluator, bench tools.",
        "Offline React+Leaflet dashboard built (zero CDN, Natural Earth 50m).",
        "ruff clean (0 errors) · pytest 36/36 passed · REPLAY bit-identical.",
        "Repo: https://github.com/devaram0618-beep/seabeacon-leo",
    ], size=10.2)
    _box(s, 6.78, 1.25, 6.0, 2.35, line_rgb=AMBER)
    _text(s, 6.95, 1.38, 5.6, 0.30, "PENDING PHYSICAL HARDWARE [MEASURE-ME]", size=11, color=AMBER, bold=True)
    _bullets(s, 6.93, 1.72, 5.68, 1.78, [
        "ESP32, Ra-02, NEO-6M & borrowed RTL-SDR arrival (~4 Jan 2027 est.).",
        "PlatformIO compile/flash + g++ host check (frame_host_test.cpp).",
        "Measure real SYNC USB latency, T1–T4b gate & ≥20 passes for c_ls.",
    ], size=10.2)
    _table(s, 0.55, 3.85, 12.23, 2.00, [
        ["Test", "Procedure", "Metrics", "Pass Target [TARGET]"],
        ["T1", "±10 kHz RegFrf staircase (20 pkts/step) + SDR CW segments", "Slope, intercept, FEI sign, RMS", "RMS ≤ 20 Hz; sys err ≤ 30 Hz"],
        ["T2", "SF7–SF12 @ 125 kHz, +8/+2 dBm, 200 pkts", "FEI σ, PER, RSSI, SNR, duty", "FEI σ ≤ 20 Hz at chosen SF"],
        ["T3", "10m warm-up + 30m closed-box drift; SDR on CW segments", "Offset, drift, Allan dev", "12-min residual ≤ 15 Hz"],
        ["T4a", "Gentle thermal step (box/fan/cover)", "Peak |df/dt|, quadratic check", "|df/dt| ≤ 0.05 Hz/s"],
        ["T4b", "Doppler ramp 25–150 Hz/s (~94 Hz/s LEO peak)", "Decode rate / PER", "No degradation at 100 Hz/s"],
    ], col_widths=[0.8, 4.7, 3.4, 3.33], font_size=9.5)
    _box(s, 0.55, 6.05, 12.23, 0.72, line_rgb=AMBER)
    _text(s, 0.72, 6.20, 11.9, 0.45,
          "Decision Rule:   ≤ 20 Hz → keep FEI   |   20–50 Hz → keep FEI w/ larger cov (2–5 km sim class)   |   > 50 Hz → FSK burst + RTL-SDR estimator fallback",
          size=10.8, color=AMBER, bold=True)

    # Slide 11: Cost, Power, Schedule, Team
    s = prs.slides.add_slide(blank)
    _header(s, "10 · Execution Plan, Cost & Risks", "Schedule to NIT Trichy Final, Power Budget & Risk Matrix", "Cost & Power: 10 pts", 11)
    for i, (dt_s, lbl, sub, col) in enumerate([
        ("NOW · 02 Jan", "Software Done", "M3–M18 · 36/36 tests", GREEN),
        ("03 Jan 2027", "Round 1 (Ext.)", "Unstop Abstract", CYAN),
        ("04–10 Jan est.", "H1 Week-1 Gate", "Flash · T1–T4b · SDR", AMBER),
        ("18–24 Jan 2027", "Round 2 Online", "≥50% working HW", BLUE),
        ("19–21 Feb (20 Feb)", "NIT Trichy Final", "15-min live demo", VIOLET),
    ]):
        xx = 0.55 + i * 2.50
        _box(s, xx, 1.30, 2.26, 1.15, line_rgb=col)
        _text(s, xx + 0.12, 1.44, 2.02, 0.28, dt_s, size=10.5, color=col, bold=True, align=PP_ALIGN.CENTER)
        _text(s, xx + 0.12, 1.76, 2.02, 0.28, lbl, size=11, color=WHITE, bold=True, align=PP_ALIGN.CENTER)
        _text(s, xx + 0.12, 2.05, 2.02, 0.26, sub, size=9, color=MUTED, align=PP_ALIGN.CENTER)
    _table(s, 0.55, 2.75, 6.25, 3.85, [
        ["Risk", "Lvl", "Mitigation"],
        ["61 Hz RegFrf bias", "HIGH", "K=4 error-diffusion trains; verify T1"],
        ["FEI noise/drift > 20 Hz", "MED", "Week-1 gate → cov / SDR fallback"],
        ["Parts arrival delay", "MED", "Software ready; VIRTUAL R2 demo"],
        ["GNSS indoors", "HIGH", "SIM indoor + outdoor test for REAL"],
        ["Power-bank auto-off", "MED", "Stay awake / 18650 shield"],
        ["USB serial jitter", "MED", "SYNC cal; 12 s epochs"],
    ], col_widths=[2.1, 0.85, 3.3], font_size=9.5)
    _box(s, 7.08, 2.75, 5.70, 1.85, line_rgb=CYAN)
    _text(s, 7.25, 2.90, 5.35, 0.30, "Cost & Power Summary", size=12, color=CYAN, bold=True)
    _bullets(s, 7.22, 3.28, 5.4, 1.25, [
        "Total BOM: ~₹2,150–3,400 est. (sum ₹2,152–3,411; excl. bank & SDR).",
        "SF9, K=4, 12 s duty cycle: 6.86% (vs 10% cap).",
        "3,000 mAh derated 0.6×: ~10 d dev-board est. (MEASURE-ME).",
    ], size=10.2)
    _box(s, 7.08, 4.80, 5.70, 1.80, line_rgb=VIOLET)
    _text(s, 7.25, 4.95, 5.35, 0.30, "Team TESTBENCHERS · Scope Cut Order", size=12, color=VIOLET, bold=True)
    _bullets(s, 7.22, 5.32, 5.4, 1.20, [
        "5/5 members registered on Unstop (HW/FW · RF/Est · Drift/UI).",
        "Cut order: live weather (cache) → TXACK → UI polish.",
        "Never cut the blind Doppler fix.",
    ], size=10.2)

    # Slide 12: Innovation & Roadmap
    s = prs.slides.add_slide(blank)
    _header(s, "11 · Innovation, LEO-PNT Potential & References", "Technical Contributions, Roadmap & Sources", "Innovation: 10 pts", 12)
    for idx, (t, b, col) in enumerate([
        ("1. Dual-Use HIL Beacon", "~₹1,200–1,600 est. beacon doubles as repeatable TLE Doppler emulator testing real crystals & FEI.", CYAN),
        ("2. K=4 Train Mitigation", "Error-diffusion RegFrf cuts 61 Hz fixed-phase bias (1.51 → 0.44 km sim; random phase: 2.28 km RMS).", AMBER),
        ("3. Blind Anisotropic Solver", "Full 2×2 cov + A/B mirror candidates + bias/drift fit; AST-enforced blindness wall.", VIOLET),
        ("4. Bias-Learning EKF", "Learns unmodelled ocean/wind bias [bE, bN] to keep search areas tight during GNSS outages.", GREEN),
        ("5. Zero-ML Offline Stack", "Pure physics, 85 published OpenDrift classes, deterministic REPLAY, permanent honesty badges.", BLUE),
        ("6. Week-1 Gate & Calibration", "Automated T1–T4b + SDR CW monitor + post-run NEES c_ls calibration before final claims.", RED),
    ]):
        row, col_i = divmod(idx, 3)
        xx = 0.55 + col_i * 4.15
        yy = 1.28 + row * 1.62
        _box(s, xx, yy, 3.92, 1.42, line_rgb=col)
        _text(s, xx + 0.14, yy + 0.14, 3.64, 0.30, t, size=11.5, color=col, bold=True)
        _text(s, xx + 0.14, yy + 0.50, 3.64, 0.78, b, size=10, color=TEXT)
    _box(s, 0.55, 4.62, 12.23, 0.95, line_rgb=CYAN)
    _text(s, 0.72, 4.74, 11.9, 0.72,
          "LEO-PNT Roadmap:   Phase A Bench (433.92 MHz HIL)   →   Phase B Multi-Pass (auto A/B resolution)   →   Phase C FSK+SDR Payload & TXACK   →   Phase D Real LEO SoOP (Orbcomm/Iridium/Starlink)",
          size=11, color=WHITE, bold=True)
    _box(s, 0.55, 5.75, 12.23, 1.15)
    _text(s, 0.72, 5.87, 11.9, 0.95,
          "References:  [1] Pragyan / Ingenium'27 PS-03 (VyomIC / AeroDome)  ·  [2] Gazette of India G.S.R. 347(E), 9 May 2022  ·  [3] Cospas-Sarsat LEOSAR & Argos classes  ·  "
          "[4] Kassas et al., LEO SoOP (NAVIGATION 72(2))  ·  [5] Breivik & Allen 2008 / USCG Allen 2005 via OpenDrift OBJECTPROP.DAT (GPL-2.0)  ·  "
          "[6] Open-Meteo (CC BY 4.0) · Natural Earth 50m · NOAA 20 TLE (NORAD 43013)  ·  [7] Semtech SX1278 datasheet · RadioLib · sgp4 (Vallado 2006)  ·  "
          "[8] Source Repository: https://github.com/devaram0618-beep/seabeacon-leo",
          size=9.2, color=MUTED)

    PPTX_OUT.parent.mkdir(parents=True, exist_ok=True)
    prs.save(str(PPTX_OUT))
    print(f"Saved PPTX: {PPTX_OUT} ({PPTX_OUT.stat().st_size} bytes)")


if __name__ == "__main__":
    build_pptx()
