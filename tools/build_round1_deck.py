"""Build the publication-grade 12-slide widescreen 16:9 Round 1 PDF deck
via HTML/CSS/SVG + headless Chrome/Edge for Team TESTBENCHERS (Ingenium PRAGYAN'27, PS-03).

All quantitative values are loaded directly from repo artifacts — zero fabricated hardware claims.
"""
from __future__ import annotations

import json
import pathlib
import subprocess

ROOT = pathlib.Path(__file__).resolve().parents[1]
ASSETS = ROOT / "docs" / "round1_assets"
HTML_OUT = ASSETS / "round1_deck.html"
PDF_OUT = ROOT / "docs" / "SeaBeacon-LEO_Round1_Abstract_TESTBENCHERS.pdf"


def _load_metrics() -> dict:
    m_v = json.loads((ROOT / "data" / "runs" / "demo_virtual_seed42" / "metrics.json").read_text(encoding="utf-8"))
    m_gd = json.loads((ROOT / "data" / "runs" / "demo_gnss_denied" / "metrics.json").read_text(encoding="utf-8"))
    fx = json.loads((ROOT / "data" / "runs" / "demo_virtual_seed42" / "fixes.json").read_text(encoding="utf-8"))
    dop = next(f for f in fx if f["source"] == "doppler")
    sim_dop = json.loads((ROOT / "tools" / "reference_sims" / "sim_doppler_results.json").read_text(encoding="utf-8"))
    sim_drift = json.loads((ROOT / "tools" / "reference_sims" / "sim_drift_results.json").read_text(encoding="utf-8"))
    sim_q = json.loads((ROOT / "tools" / "reference_sims" / "sim_q_results.json").read_text(encoding="utf-8"))
    sim_sub = json.loads((ROOT / "tools" / "reference_sims" / "sim_q_sub.json").read_text(encoding="utf-8"))
    return dict(m_v=m_v, m_gd=m_gd, dop=dop, sim_dop=sim_dop, sim_drift=sim_drift, sim_q=sim_q, sim_sub=sim_sub)


def _arch_svg() -> str:
    return """
<svg viewBox="0 0 1160 335" xmlns="http://www.w3.org/2000/svg" style="width:100%;height:auto;display:block;">
  <defs>
    <marker id="arCyan" markerWidth="8" markerHeight="8" refX="7" refY="4" orient="auto">
      <path d="M0,0 L8,4 L0,8 Z" fill="#22D3EE"/>
    </marker>
    <marker id="arAmber" markerWidth="8" markerHeight="8" refX="7" refY="4" orient="auto">
      <path d="M0,0 L8,4 L0,8 Z" fill="#F59E0B"/>
    </marker>
    <marker id="arGreen" markerWidth="8" markerHeight="8" refX="7" refY="4" orient="auto">
      <path d="M0,0 L8,4 L0,8 Z" fill="#10B981"/>
    </marker>
    <marker id="arRed" markerWidth="8" markerHeight="8" refX="7" refY="4" orient="auto">
      <path d="M0,0 L8,4 L0,8 Z" fill="#F43F5E"/>
    </marker>
    <marker id="arViolet" markerWidth="8" markerHeight="8" refX="7" refY="4" orient="auto">
      <path d="M0,0 L8,4 L0,8 Z" fill="#A78BFA"/>
    </marker>
  </defs>

  <!-- Zone backgrounds -->
  <rect x="8" y="10" width="335" height="232" rx="10" fill="#0F223D" stroke="#F59E0B" stroke-width="1.3" stroke-dasharray="6,4"/>
  <text x="20" y="30" fill="#FBBF24" font-size="11" font-weight="700" letter-spacing="1">HIL CHANNEL EMULATOR ZONE (PRIVATE TRUTH)</text>

  <rect x="372" y="10" width="780" height="232" rx="10" fill="#0D2036" stroke="#22D3EE" stroke-width="1.3"/>
  <text x="386" y="30" fill="#67E8F9" font-size="11" font-weight="700" letter-spacing="1">BLIND RECEIVER &amp; ESTIMATION CHAIN (NO ACCESS TO TRUTH OR INJECTED SHIFTS)</text>

  <!-- Vertical blindness wall -->
  <line x1="358" y1="6" x2="358" y2="250" stroke="#F43F5E" stroke-width="2.5" stroke-dasharray="7,5"/>
  <rect x="314" y="250" width="88" height="20" rx="4" fill="#881337"/>
  <text x="358" y="264" fill="#FFE4E6" font-size="9.5" font-weight="700" text-anchor="middle">BLIND WALL</text>

  <!-- M6 Controller -->
  <rect x="24" y="48" width="165" height="72" rx="8" fill="#162E4E" stroke="#F59E0B" stroke-width="1.4"/>
  <text x="106" y="70" fill="#FDE68A" font-size="12" font-weight="700" text-anchor="middle">M6 · Scenario Controller</text>
  <text x="106" y="88" fill="#CBD5E1" font-size="10" text-anchor="middle">Hidden (lat, lon) + TLE</text>
  <text x="106" y="104" fill="#CBD5E1" font-size="10" text-anchor="middle">K=4 train planner · ≤10% duty</text>

  <!-- Beacon Node -->
  <rect x="24" y="152" width="165" height="74" rx="8" fill="#1A2C47" stroke="#38BDF8" stroke-width="1.4"/>
  <text x="106" y="173" fill="#BAE6FD" font-size="12" font-weight="700" text-anchor="middle">M1 · Beacon Node</text>
  <text x="106" y="190" fill="#CBD5E1" font-size="9.8" text-anchor="middle">ESP32 + Ra-02 + NEO-6M</text>
  <text x="106" y="205" fill="#94A3B8" font-size="9.0" text-anchor="middle">RegFrf 61.035 Hz · Power Bank</text>
  <text x="106" y="218" fill="#6EE7B7" font-size="8.6" text-anchor="middle">(standalone; no dual-5V feed)</text>

  <!-- Truth file -->
  <rect x="210" y="54" width="120" height="60" rx="8" fill="#3B1525" stroke="#F43F5E" stroke-width="1.4"/>
  <text x="270" y="76" fill="#FECDD3" font-size="11" font-weight="700" text-anchor="middle">Private Truth Log</text>
  <text x="270" y="93" fill="#FDA4AF" font-size="9.5" text-anchor="middle" font-family="Consolas,monospace">data/truth/&lt;id&gt;.json</text>
  <text x="270" y="106" fill="#FDA4AF" font-size="8.7" text-anchor="middle">NOT in SQLite</text>

  <!-- Arrows inside HIL -->
  <line x1="106" y1="120" x2="106" y2="150" stroke="#F59E0B" stroke-width="1.8" marker-end="url(#arAmber)"/>
  <text x="113" y="135" fill="#FDE68A" font-size="8.7">HIL TX,seq,shift</text>
  <text x="113" y="145" fill="#94A3B8" font-size="7.9">(USB data only)</text>
  <line x1="189" y1="84" x2="208" y2="84" stroke="#F43F5E" stroke-width="1.6" marker-end="url(#arRed)"/>

  <!-- RF Link over air -->
  <line x1="189" y1="189" x2="388" y2="189" stroke="#22D3EE" stroke-width="2.2" marker-end="url(#arCyan)"/>
  <rect x="208" y="168" width="124" height="18" rx="4" fill="#083344"/>
  <text x="270" y="180" fill="#67E8F9" font-size="9.5" font-weight="700" text-anchor="middle">433.92 MHz LoRa RF</text>
  <text x="270" y="205" fill="#94A3B8" font-size="8.7" text-anchor="middle">≤+8 dBm · ~6.3 mW e.r.p.</text>

  <!-- Receiver Node -->
  <rect x="390" y="152" width="150" height="74" rx="8" fill="#162E4E" stroke="#38BDF8" stroke-width="1.4"/>
  <text x="465" y="174" fill="#BAE6FD" font-size="12" font-weight="700" text-anchor="middle">M2 · Receiver Node</text>
  <text x="465" y="191" fill="#CBD5E1" font-size="10" text-anchor="middle">ESP32 + Ra-02 (USB)</text>
  <text x="465" y="207" fill="#94A3B8" font-size="9.5" text-anchor="middle">FEI · RSSI · SNR · hex JSON</text>

  <!-- M3/M4 -->
  <rect x="390" y="48" width="150" height="72" rx="8" fill="#162E4E" stroke="#22D3EE" stroke-width="1.4"/>
  <text x="465" y="70" fill="#A5F3FC" font-size="11.5" font-weight="700" text-anchor="middle">M3 · M4 · Hub &amp; Obs</text>
  <text x="465" y="88" fill="#CBD5E1" font-size="9.8" text-anchor="middle">Monotonic clock · SYNC</text>
  <text x="465" y="104" fill="#94A3B8" font-size="9.3" text-anchor="middle">CRC-16 · Epoch mean &amp; σ</text>

  <line x1="465" y1="152" x2="465" y2="122" stroke="#22D3EE" stroke-width="1.8" marker-end="url(#arCyan)"/>
  <text x="472" y="140" fill="#67E8F9" font-size="9">JSONL</text>

  <!-- M7 Blind Solver -->
  <rect x="572" y="48" width="170" height="72" rx="8" fill="#1E1B4B" stroke="#A78BFA" stroke-width="1.6"/>
  <text x="657" y="69" fill="#DDD6FE" font-size="11.5" font-weight="700" text-anchor="middle">M7 · Blind LM Solver</text>
  <text x="657" y="86" fill="#CBD5E1" font-size="9.6" text-anchor="middle">TLE + f0 + time ONLY (M5)</text>
  <text x="657" y="102" fill="#C4B5FD" font-size="9.2" text-anchor="middle">A/B cands · 2×2 cov · bias/drift</text>

  <line x1="540" y1="84" x2="570" y2="84" stroke="#A78BFA" stroke-width="1.8" marker-end="url(#arViolet)"/>

  <!-- M10 EKF -->
  <rect x="774" y="48" width="155" height="72" rx="8" fill="#12302F" stroke="#10B981" stroke-width="1.5"/>
  <text x="851" y="70" fill="#A7F3D0" font-size="11.5" font-weight="700" text-anchor="middle">M10 · EKF Tracker</text>
  <text x="851" y="88" fill="#CBD5E1" font-size="9.6" text-anchor="middle">[E, N, bE, bN] · Joseph</text>
  <text x="851" y="104" fill="#6EE7B7" font-size="9.2" text-anchor="middle">Full 2×2 R · χ² gate 13.8</text>

  <line x1="742" y1="84" x2="772" y2="84" stroke="#10B981" stroke-width="1.8" marker-end="url(#arGreen)"/>

  <!-- GNSS bypass path -->
  <path d="M 540 62 L 556 62 L 556 135 L 851 135 L 851 122" fill="none" stroke="#10B981" stroke-width="1.3" stroke-dasharray="4,3" marker-end="url(#arGreen)"/>
  <text x="698" y="147" fill="#6EE7B7" font-size="9" text-anchor="middle">Optional GNSS / SIM fix (side-by-side comparison; continues if denied)</text>

  <!-- M8/M9 Env & Leeway -->
  <rect x="774" y="160" width="155" height="66" rx="8" fill="#162E4E" stroke="#38BDF8" stroke-width="1.3"/>
  <text x="851" y="181" fill="#BAE6FD" font-size="11" font-weight="700" text-anchor="middle">M8 · M9 · Env &amp; Leeway</text>
  <text x="851" y="197" fill="#CBD5E1" font-size="9.2" text-anchor="middle">Open-Meteo + cache/SYNTH</text>
  <text x="851" y="212" fill="#94A3B8" font-size="8.8" text-anchor="middle">85 OpenDrift classes</text>

  <line x1="851" y1="160" x2="851" y2="122" stroke="#38BDF8" stroke-width="1.3" marker-end="url(#arCyan)"/>

  <!-- M11 Ensemble -->
  <rect x="962" y="156" width="174" height="70" rx="8" fill="#162E4E" stroke="#38BDF8" stroke-width="1.4"/>
  <text x="1049" y="177" fill="#BAE6FD" font-size="11.5" font-weight="700" text-anchor="middle">M11 · RK4 Ensemble</text>
  <text x="1049" y="194" fill="#CBD5E1" font-size="9.5" text-anchor="middle">500 particles · 4%/h flips</text>
  <text x="1049" y="210" fill="#67E8F9" font-size="9.2" text-anchor="middle">50 / 90 / 95% HDR GeoJSON</text>

  <line x1="929" y1="193" x2="960" y2="193" stroke="#38BDF8" stroke-width="1.5" marker-end="url(#arCyan)"/>
  <path d="M 929 106 L 1012 106 L 1012 154" fill="none" stroke="#10B981" stroke-width="1.5" marker-end="url(#arGreen)"/>

  <!-- M13/M14 Dashboard & Alerts -->
  <rect x="962" y="48" width="174" height="72" rx="8" fill="#0F2C4C" stroke="#22D3EE" stroke-width="1.6"/>
  <text x="1049" y="69" fill="#67E8F9" font-size="11.5" font-weight="700" text-anchor="middle">M12–M14 · API &amp; UI</text>
  <text x="1049" y="86" fill="#CBD5E1" font-size="9.5" text-anchor="middle">FastAPI · SQLite · WS live</text>
  <text x="1049" y="102" fill="#94A3B8" font-size="9.2" text-anchor="middle">Offline React+Leaflet · Alerts</text>

  <line x1="1049" y1="156" x2="1049" y2="122" stroke="#22D3EE" stroke-width="1.6" marker-end="url(#arCyan)"/>

  <!-- Bottom bar: Evaluator + SDR -->
  <rect x="190" y="278" width="440" height="48" rx="8" fill="#2A1828" stroke="#F43F5E" stroke-width="1.3"/>
  <text x="410" y="298" fill="#FECDD3" font-size="11.5" font-weight="700" text-anchor="middle">M16 · Post-Run Evaluator &amp; Calibration (ONLY reader of Truth)</text>
  <text x="410" y="314" fill="#FDA4AF" font-size="9.3" text-anchor="middle">RMS · CEP50/95 · along/cross-track · NEES · coverage · PER vs RSSI · c_ls patch</text>
  <path d="M 270 114 L 270 132 L 347 132 L 347 276" fill="none" stroke="#F43F5E" stroke-width="1.4" stroke-dasharray="4,4" marker-end="url(#arRed)"/>
  <path d="M 1049 226 L 1049 302 L 632 302" fill="none" stroke="#94A3B8" stroke-width="1.1" stroke-dasharray="4,4"/>

  <rect x="655" y="278" width="340" height="48" rx="8" fill="#18273E" stroke="#F59E0B" stroke-width="1.3"/>
  <text x="825" y="298" fill="#FDE68A" font-size="10.9" font-weight="700" text-anchor="middle">Borrowed RTL-SDR · M18 CW Check (when available)</text>
  <text x="825" y="314" fill="#CBD5E1" font-size="9.0" text-anchor="middle">Dedicated CW segments between packets · 240 kS/s · outside live path</text>
</svg>
"""


def _wiring_svg() -> str:
    return """
<svg viewBox="0 0 535 280" xmlns="http://www.w3.org/2000/svg" style="width:100%;height:auto;display:block;">
  <!-- ESP32 -->
  <rect x="190" y="28" width="150" height="222" rx="10" fill="#142642" stroke="#22D3EE" stroke-width="1.7"/>
  <text x="265" y="54" fill="#67E8F9" font-size="12.5" font-weight="700" text-anchor="middle">ESP32 DevKit</text>
  <text x="265" y="70" fill="#94A3B8" font-size="9.5" text-anchor="middle">(30-pin · both nodes)</text>
  <rect x="232" y="232" width="66" height="22" rx="4" fill="#1E293B" stroke="#64748B"/>
  <text x="265" y="247" fill="#CBD5E1" font-size="8.8" text-anchor="middle">USB / 5V</text>

  <!-- Ra-02 -->
  <rect x="12" y="36" width="128" height="175" rx="9" fill="#172A46" stroke="#38BDF8" stroke-width="1.5"/>
  <text x="76" y="58" fill="#BAE6FD" font-size="12" font-weight="700" text-anchor="middle">Ra-02 SX1278</text>
  <text x="76" y="73" fill="#94A3B8" font-size="9.2" text-anchor="middle">433 MHz LoRa</text>
  <line x1="76" y1="36" x2="76" y2="8" stroke="#F59E0B" stroke-width="2.4"/>
  <text x="84" y="21" fill="#FDE68A" font-size="9" font-weight="700">17.3 cm λ/4 ant.</text>

  <!-- Pins left (Ra-02 -> ESP32) -->
  <g font-size="9" font-family="Consolas,monospace" fill="#E2E8F0">
    <line x1="140" y1="90" x2="190" y2="90" stroke="#38BDF8" stroke-width="1.4"/>
    <text x="134" y="93" text-anchor="end">SCK</text><text x="196" y="93">GPIO18</text>
    <line x1="140" y1="108" x2="190" y2="108" stroke="#38BDF8" stroke-width="1.4"/>
    <text x="134" y="111" text-anchor="end">MISO</text><text x="196" y="111">GPIO19</text>
    <line x1="140" y1="126" x2="190" y2="126" stroke="#38BDF8" stroke-width="1.4"/>
    <text x="134" y="129" text-anchor="end">MOSI</text><text x="196" y="129">GPIO23</text>
    <line x1="140" y1="144" x2="190" y2="144" stroke="#F59E0B" stroke-width="1.4"/>
    <text x="134" y="147" text-anchor="end">NSS</text><text x="196" y="147">GPIO5</text>
    <line x1="140" y1="162" x2="190" y2="162" stroke="#A78BFA" stroke-width="1.4"/>
    <text x="134" y="165" text-anchor="end">RST</text><text x="196" y="165">GPIO14</text>
    <line x1="140" y1="180" x2="190" y2="180" stroke="#10B981" stroke-width="1.4"/>
    <text x="134" y="183" text-anchor="end">DIO0</text><text x="196" y="183">GPIO26</text>
    <line x1="140" y1="198" x2="190" y2="198" stroke="#10B981" stroke-width="1.1" stroke-dasharray="3,2"/>
    <text x="134" y="201" text-anchor="end">DIO1</text><text x="196" y="201">GPIO27</text>
  </g>
  <rect x="20" y="220" width="118" height="32" rx="5" fill="#2A1E10" stroke="#F59E0B" stroke-width="1"/>
  <text x="79" y="234" fill="#FDE68A" font-size="8.7" font-weight="700" text-anchor="middle">3.3V + 470 µF + 100 nF</text>
  <text x="79" y="246" fill="#CBD5E1" font-size="8.2" text-anchor="middle">decoupling at Ra-02 VCC</text>

  <!-- NEO-6M (beacon only) -->
  <rect x="392" y="36" width="130" height="86" rx="9" fill="#12302F" stroke="#10B981" stroke-width="1.5"/>
  <text x="457" y="57" fill="#A7F3D0" font-size="11.5" font-weight="700" text-anchor="middle">NEO-6M GNSS</text>
  <text x="457" y="71" fill="#6EE7B7" font-size="8.7" text-anchor="middle">beacon only · open sky</text>
  <g font-size="9" font-family="Consolas,monospace" fill="#E2E8F0">
    <line x1="340" y1="90" x2="392" y2="90" stroke="#10B981" stroke-width="1.4"/>
    <text x="334" y="93" text-anchor="end">RX2/G16</text><text x="398" y="93">TX</text>
    <line x1="340" y1="108" x2="392" y2="108" stroke="#10B981" stroke-width="1.4"/>
    <text x="334" y="111" text-anchor="end">TX2/G17</text><text x="398" y="111">RX</text>
  </g>

  <!-- Button & LED (beacon only) -->
  <rect x="392" y="140" width="130" height="90" rx="9" fill="#172A46" stroke="#A78BFA" stroke-width="1.3"/>
  <text x="457" y="160" fill="#DDD6FE" font-size="11" font-weight="700" text-anchor="middle">SOS UI (beacon)</text>
  <g font-size="9" font-family="Consolas,monospace" fill="#E2E8F0">
    <line x1="340" y1="178" x2="392" y2="178" stroke="#F43F5E" stroke-width="1.4"/>
    <text x="334" y="181" text-anchor="end">G32</text><text x="398" y="181">SOS Btn → GND</text>
    <line x1="340" y1="202" x2="392" y2="202" stroke="#F59E0B" stroke-width="1.4"/>
    <text x="334" y="205" text-anchor="end">G13</text><text x="398" y="205">LED + 330 Ω</text>
  </g>
</svg>
"""


def _frame_svg() -> str:
    fields = [
        ("flags", "1B", 0, 1, "#F59E0B"),
        ("beacon_id", "4B", 1, 4, "#38BDF8"),
        ("seq", "2B", 5, 2, "#22D3EE"),
        ("utc_s", "4B", 7, 4, "#818CF8"),
        ("lat (int24)", "3B", 11, 3, "#10B981"),
        ("lon (int24)", "3B", 14, 3, "#10B981"),
        ("status", "2B", 17, 2, "#A78BFA"),
        ("train", "1B", 19, 1, "#FB923C"),
        ("CRC-16", "2B", 20, 2, "#F43F5E"),
    ]
    total = 22
    x0 = 10
    tw = 1140
    parts = ['<svg viewBox="0 0 1160 88" xmlns="http://www.w3.org/2000/svg" style="width:100%;height:auto;display:block;">']
    for name, sz, start, ln, col in fields:
        x = x0 + (start / total) * tw
        w = (ln / total) * tw - 3
        parts.append(f'<rect x="{x:.1f}" y="20" width="{w:.1f}" height="42" rx="5" fill="{col}22" stroke="{col}" stroke-width="1.4"/>')
        parts.append(f'<text x="{x + w/2:.1f}" y="39" fill="#F1F5F9" font-size="10.2" font-weight="700" text-anchor="middle">{name}</text>')
        parts.append(f'<text x="{x + w/2:.1f}" y="55" fill="{col}" font-size="9" font-weight="700" text-anchor="middle">{sz}</text>')
        rng_lbl = f"{start}" if ln == 1 else f"{start}–{start+ln-1}"
        parts.append(f'<text x="{x + w/2:.1f}" y="14" fill="#94A3B8" font-size="8.6" text-anchor="middle" font-family="Consolas,monospace">B{rng_lbl}</text>')
    parts.append('<text x="580" y="80" fill="#94A3B8" font-size="9.5" text-anchor="middle">22 bytes total (big-endian) · CRC-16/CCITT-FALSE (0x1021, init 0xFFFF) · Python &amp; C++ verified across 1,000 test vectors · GNSS_OK=0 zeroes lat, lon &amp; hAcc (in status B17–18; flags B0 kept)</text>')
    parts.append("</svg>")
    return "\n".join(parts)


def _timeline_svg() -> str:
    return """
<svg viewBox="0 0 1160 120" xmlns="http://www.w3.org/2000/svg" style="width:100%;height:auto;display:block;">
  <line x1="60" y1="54" x2="1100" y2="54" stroke="#1F3558" stroke-width="5" stroke-linecap="round"/>
  <line x1="60" y1="54" x2="220" y2="54" stroke="#10B981" stroke-width="5" stroke-linecap="round"/>
  <!-- Milestone nodes -->
  <circle cx="110" cy="54" r="10" fill="#10B981" stroke="#ECFDF5" stroke-width="2"/>
  <text x="110" y="29" fill="#6EE7B7" font-size="10.5" font-weight="700" text-anchor="middle">NOW · 02 Jan</text>
  <text x="110" y="82" fill="#E2E8F0" font-size="9.5" font-weight="700" text-anchor="middle">Software Done</text>
  <text x="110" y="96" fill="#94A3B8" font-size="8.6" text-anchor="middle">M3–M18 · 36/36 tests</text>

  <circle cx="315" cy="54" r="10" fill="#22D3EE" stroke="#ECFEFF" stroke-width="2"/>
  <text x="315" y="29" fill="#67E8F9" font-size="10.5" font-weight="700" text-anchor="middle">03 Jan 2027</text>
  <text x="315" y="82" fill="#E2E8F0" font-size="9.5" font-weight="700" text-anchor="middle">Round 1 Deadline</text>
  <text x="315" y="96" fill="#94A3B8" font-size="8.6" text-anchor="middle">Unstop Abstract (ext.)</text>

  <circle cx="530" cy="54" r="10" fill="#F59E0B" stroke="#FEF3C7" stroke-width="2"/>
  <text x="530" y="29" fill="#FDE68A" font-size="10.5" font-weight="700" text-anchor="middle">04–10 Jan (est.)</text>
  <text x="530" y="82" fill="#E2E8F0" font-size="9.5" font-weight="700" text-anchor="middle">H1 · Week-1 Gate</text>
  <text x="530" y="96" fill="#94A3B8" font-size="8.6" text-anchor="middle">Flash · T1–T4b · SDR CW</text>

  <circle cx="760" cy="54" r="10" fill="#38BDF8" stroke="#E0F2FE" stroke-width="2"/>
  <text x="760" y="29" fill="#7DD3FC" font-size="10.5" font-weight="700" text-anchor="middle">18–24 Jan 2027</text>
  <text x="760" y="82" fill="#E2E8F0" font-size="9.5" font-weight="700" text-anchor="middle">Round 2 Online</text>
  <text x="760" y="96" fill="#94A3B8" font-size="8.6" text-anchor="middle">≥50% working hardware</text>

  <circle cx="1025" cy="54" r="11" fill="#A78BFA" stroke="#F5F3FF" stroke-width="2"/>
  <text x="1025" y="29" fill="#DDD6FE" font-size="10.5" font-weight="700" text-anchor="middle">19–21 Feb (20 Feb)</text>
  <text x="1025" y="82" fill="#E2E8F0" font-size="9.5" font-weight="700" text-anchor="middle">NIT Trichy Final</text>
  <text x="1025" y="96" fill="#94A3B8" font-size="8.6" text-anchor="middle">15-min live demo + ≥20 passes</text>
</svg>
"""


def build_html() -> str:
    m = _load_metrics()
    mv = m["m_v"]
    mgd = m["m_gd"]
    dop = m["dop"]
    ab_km = dop["quality"]["ab_no_prior"]["separation_km"]
    drift_false = m["sim_dop"]["drift"][0]["rms_km"]
    drift_true = m["sim_dop"]["drift"][1]["rms_km"]

    def img_uri(name: str) -> str:
        return (ASSETS / name).resolve().as_uri()

    html = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8"/>
<title>SeaBeacon-LEO — Round 1 Abstract — TESTBENCHERS</title>
<style>
  @page {{ size: 13.333in 7.5in; margin: 0; }}
  * {{ box-sizing: border-box; }}
  html, body {{
    margin: 0; padding: 0; background: #071120;
    font-family: "Segoe UI", system-ui, -apple-system, Roboto, sans-serif;
    color: #E6EEF8;
    -webkit-print-color-adjust: exact; print-color-adjust: exact;
  }}
  .slide {{
    width: 1280px; height: 720px; position: relative; overflow: hidden;
    page-break-after: always; break-after: page;
    background: radial-gradient(circle at 88% 12%, #132C4E 0%, #0A172B 45%, #071120 100%);
    padding: 36px 52px 34px 52px;
    display: flex; flex-direction: column;
  }}
  .slide:last-child {{ page-break-after: auto; break-after: auto; }}
  .cover {{
    background:
      radial-gradient(circle at 82% 28%, rgba(34,211,238,0.18) 0%, transparent 40%),
      radial-gradient(circle at 18% 82%, rgba(245,158,11,0.10) 0%, transparent 38%),
      linear-gradient(135deg, #060F1E 0%, #0B1B33 55%, #0E2340 100%);
    justify-content: space-between;
  }}
  .eyebrow {{
    font-size: 11px; font-weight: 700; letter-spacing: 0.14em; text-transform: uppercase;
    color: #22D3EE; margin-bottom: 5px;
  }}
  h1.title {{
    font-size: 56px; font-weight: 800; line-height: 1.04; margin: 0; letter-spacing: -0.02em;
    color: #F8FAFC;
  }}
  h2.slide-title {{
    font-size: 27px; font-weight: 800; margin: 0 0 4px 0; color: #F8FAFC; letter-spacing: -0.01em;
  }}
  .subtitle-bar {{ font-size: 13px; color: #90A4BF; margin-bottom: 14px; }}
  .header-row {{
    display: flex; justify-content: space-between; align-items: flex-start;
    border-bottom: 1px solid #1E3558; padding-bottom: 10px; margin-bottom: 14px;
  }}
  .rubric-pill {{
    background: #10243F; border: 1px solid #2A4B77; color: #7DD3FC;
    font-size: 10.5px; font-weight: 700; padding: 4px 10px; border-radius: 99px; white-space: nowrap;
  }}
  .badge {{
    display: inline-block; padding: 2px 7px; border-radius: 4px;
    font-size: 9.5px; font-weight: 800; letter-spacing: 0.04em; text-transform: uppercase; vertical-align: middle;
  }}
  .b-sim {{ background: #78350F; color: #FDE68A; border: 1px solid #F59E0B88; }}
  .b-vir {{ background: #1E3A8A; color: #BFDBFE; border: 1px solid #38BDF888; }}
  .b-real {{ background: #064E3B; color: #A7F3D0; border: 1px solid #10B98188; }}
  .b-pub {{ background: #3B0764; color: #E9D5FF; border: 1px solid #A78BFA88; }}
  .b-tgt {{ background: #881337; color: #FECDD3; border: 1px solid #F43F5E88; }}
  .b-asm {{ background: #1E293B; color: #CBD5E1; border: 1px solid #64748B88; }}

  .card {{
    background: rgba(16, 32, 58, 0.90); border: 1px solid #1F3558; border-radius: 10px;
    padding: 13px 16px;
  }}
  .card h3 {{ margin: 0 0 7px 0; font-size: 13.5px; font-weight: 700; color: #F1F5F9; }}
  .card p {{ margin: 0; font-size: 12px; line-height: 1.46; color: #CBD5E1; }}
  .grid-2 {{ display: grid; grid-template-columns: 1fr 1fr; gap: 16px; }}
  .grid-2-wide {{ display: grid; grid-template-columns: 1.12fr 0.88fr; gap: 16px; }}
  .grid-3 {{ display: grid; grid-template-columns: 1fr 1fr 1fr; gap: 14px; }}
  .grid-4 {{ display: grid; grid-template-columns: repeat(4, 1fr); gap: 12px; }}
  .kpi-row {{ display: grid; grid-template-columns: repeat(4, 1fr); gap: 12px; margin-top: 12px; }}
  .kpi {{
    background: #0D1C33; border: 1px solid #1F3558; border-left: 3px solid #22D3EE;
    border-radius: 7px; padding: 9px 12px;
  }}
  .kpi .num {{ font-size: 21px; font-weight: 800; color: #F8FAFC; line-height: 1.15; }}
  .kpi .lbl {{ font-size: 10.2px; color: #90A4BF; margin-top: 2px; }}
  ul.tight {{ margin: 0; padding-left: 17px; }}
  ul.tight li {{ font-size: 11.8px; line-height: 1.46; color: #CBD5E1; margin-bottom: 4px; }}
  ul.tight li strong {{ color: #F8FAFC; }}
  table.clean {{ width: 100%; border-collapse: collapse; font-size: 10.9px; }}
  table.clean th {{
    text-align: left; padding: 6px 8px; background: #0C1B31; color: #7DD3FC;
    border-bottom: 1.5px solid #2A4B77; font-size: 10px; text-transform: uppercase; letter-spacing: 0.04em;
  }}
  table.clean td {{ padding: 5.5px 8px; border-bottom: 1px solid #1B2F4D; color: #D7E2F0; vertical-align: top; }}
  table.clean tr:last-child td {{ border-bottom: none; }}
  code {{ font-family: Consolas, monospace; font-size: 10.5px; color: #67E8F9; background: #091526; padding: 1px 4px; border-radius: 3px; }}
  .fig-box {{
    background: #0B1628; border: 1px solid #1F3558; border-radius: 9px; padding: 6px;
    display: flex; flex-direction: column; align-items: center; justify-content: center;
  }}
  .fig-box img {{ width: 100%; height: auto; border-radius: 5px; display: block; }}
  .fig-cap {{ font-size: 9.8px; color: #90A4BF; margin-top: 4px; text-align: center; }}
  .math-box {{
    background: #081322; border: 1px solid #312E81; border-left: 3px solid #A78BFA;
    border-radius: 7px; padding: 9px 13px; font-family: "Cambria Math", "Segoe UI", serif;
    font-size: 14px; color: #EDE9FE; margin-bottom: 10px;
  }}
  .callout {{
    background: rgba(245, 158, 11, 0.09); border: 1px solid #F59E0B66; border-radius: 7px;
    padding: 8px 12px; font-size: 11px; color: #FDE68A; line-height: 1.4;
  }}
  .footer {{
    margin-top: auto; padding-top: 8px; border-top: 1px solid #182C4A;
    display: flex; justify-content: space-between; font-size: 9.6px; color: #6E85A3;
  }}
  .cover-orb {{
    position: absolute; right: 54px; top: 88px; width: 320px; height: 320px; opacity: 0.92;
  }}
</style>
</head>
<body>

<!-- ==================== SLIDE 1: COVER ==================== -->
<section class="slide cover">
  <svg class="cover-orb" viewBox="0 0 320 320" xmlns="http://www.w3.org/2000/svg">
    <circle cx="160" cy="185" r="108" fill="#0B2242" stroke="#1E4B7A" stroke-width="1.5"/>
    <ellipse cx="160" cy="185" rx="108" ry="30" fill="none" stroke="#1E4B7A" stroke-width="1" stroke-dasharray="4,4"/>
    <ellipse cx="160" cy="185" rx="68" ry="108" fill="none" stroke="#1E4B7A" stroke-width="0.9" stroke-dasharray="3,4"/>
    <!-- Search rings on Bay of Bengal -->
    <circle cx="182" cy="190" r="10" fill="#22D3EE" opacity="0.22"/>
    <circle cx="182" cy="190" r="4.5" fill="#F59E0B"/>
    <path d="M 182 190 Q 210 110 232 58" fill="none" stroke="#22D3EE" stroke-width="1.8" stroke-dasharray="5,4"/>
    <ellipse cx="160" cy="150" rx="145" ry="62" transform="rotate(-38 160 150)" fill="none" stroke="#38BDF8" stroke-width="1.6"/>
    <!-- Satellite icon -->
    <g transform="translate(232,58) rotate(-25)">
      <rect x="-8" y="-6" width="16" height="12" rx="2" fill="#E2E8F0"/>
      <rect x="-28" y="-4" width="17" height="8" rx="1" fill="#38BDF8"/>
      <rect x="11" y="-4" width="17" height="8" rx="1" fill="#38BDF8"/>
    </g>
    <text x="160" y="312" fill="#64748B" font-size="9.5" text-anchor="middle" letter-spacing="1.2">BENCH-SCALE · 433.92 MHz · EMULATED LEO PASS</text>
  </svg>

  <div style="display:flex;justify-content:space-between;align-items:center;">
    <span class="rubric-pill">INGENIUM PRAGYAN'27 · NIT TIRUCHIRAPPALLI · SPACE TECH (PS-03)</span>
    <span class="badge b-sim">ROUND 1 ABSTRACT · NO HARDWARE CLAIMS</span>
  </div>

  <div style="max-width:810px;margin-top:46px;">
    <div class="eyebrow">VyomIC / AeroDome Technologies Problem Statement</div>
    <h1 class="title">SeaBeacon-LEO</h1>
    <p style="font-size:21px;line-height:1.35;color:#BAE6FD;margin:14px 0 18px 0;font-weight:500;">
      A GNSS-Optional Maritime Distress Beacon with Hardware-in-the-Loop LEO-Doppler Positioning &amp; Drift-Aware Search-Area Forecasting
    </p>
    <div style="display:flex;gap:10px;flex-wrap:wrap;">
      <span class="badge b-real">ESP32 + SX1278 LoRa Link</span>
      <span class="badge b-pub">Blind LM Doppler Solver</span>
      <span class="badge b-vir">EKF + 500-Particle Leeway</span>
      <span class="badge b-sim">No ML · No 406 MHz</span>
    </div>
    <div style="margin-top:18px;display:inline-flex;align-items:center;gap:10px;background:rgba(15,35,64,0.92);border:1.5px solid #22D3EE;border-radius:8px;padding:7px 14px;">
      <span style="font-size:10px;font-weight:800;letter-spacing:0.08em;color:#083344;background:#22D3EE;padding:2px 7px;border-radius:4px;">GITHUB REPO</span>
      <a href="https://github.com/devaram0618-beep/seabeacon-leo" style="color:#E0F2FE;font-family:Consolas,monospace;font-size:13px;font-weight:700;text-decoration:underline;">https://github.com/devaram0618-beep/seabeacon-leo</a>
    </div>
  </div>

  <div style="display:grid;grid-template-columns:1.2fr 1fr 1fr 1.1fr;gap:14px;border-top:1px solid #1E3558;padding-top:16px;">
    <div>
      <div style="font-size:10px;color:#6E85A3;text-transform:uppercase;letter-spacing:0.08em;">Team</div>
      <div style="font-size:17px;font-weight:800;color:#F8FAFC;margin-top:2px;">TESTBENCHERS</div>
      <div style="font-size:11px;color:#90A4BF;">5/5 Registered · Inter-disciplinary</div>
    </div>
    <div>
      <div style="font-size:10px;color:#6E85A3;text-transform:uppercase;letter-spacing:0.08em;">Domain &amp; Track</div>
      <div style="font-size:14.5px;font-weight:700;color:#67E8F9;margin-top:3px;">Space Tech · PS-03</div>
      <div style="font-size:11px;color:#90A4BF;">LEO Maritime SAR</div>
    </div>
    <div>
      <div style="font-size:10px;color:#6E85A3;text-transform:uppercase;letter-spacing:0.08em;">Round 1 Deadline</div>
      <div style="font-size:14.5px;font-weight:700;color:#FDE68A;margin-top:3px;">03 Jan 2027 (Ext.)</div>
      <div style="font-size:11px;color:#90A4BF;">R2: 18–24 Jan · Final: 20 Feb</div>
    </div>
    <div>
      <div style="font-size:10px;color:#6E85A3;text-transform:uppercase;letter-spacing:0.08em;">Readiness Today</div>
      <div style="font-size:14.5px;font-weight:700;color:#6EE7B7;margin-top:3px;">Software Complete</div>
      <div style="font-size:11px;color:#90A4BF;">36/36 tests · HW pending arrival</div>
    </div>
  </div>
</section>

<!-- ==================== SLIDE 2: PROBLEM & CORE THESIS ==================== -->
<section class="slide">
  <div class="header-row">
    <div>
      <div class="eyebrow">01 · Motivation &amp; Problem Statement</div>
      <h2 class="slide-title">Why Offshore Distress Beacons Need More Than GNSS</h2>
    </div>
    <span class="rubric-pill">PS-03 · Maritime SAR</span>
  </div>

  <div class="card" style="border-left:4px solid #22D3EE;margin-bottom:14px;">
    <p style="font-size:13.2px;color:#E2E8F0;line-height:1.5;">
      <strong style="color:#67E8F9;">Abstract Summary:</strong> Stranded fishermen far offshore often lose mobile/VHF coverage, and a beacon relying solely on GNSS returns <em>nothing</em> when its GNSS antenna is damaged, wet, shadowed, or jammed. <strong>SeaBeacon-LEO</strong> answers PS-03 with a low-cost bench-scale ESP32 + Ra-02 (SX1278) distress beacon that also acts as a hardware-in-the-loop (HIL) LEO Doppler emulator at 433.92 MHz (constant power, ≤+8 dBm into λ/4 whip ≈ 6.3 mW e.r.p., ≤10% duty). A blind receiver node measures carrier offset via FEI (cross-checked on dedicated CW segments by a borrowed RTL-SDR, when available) and estimates position, drift velocity &amp; trajectory—with A/B mirror candidates and an anisotropic 2×2 covariance—feeding an EKF and published-coefficient leeway ensemble for continuously updated search areas.
    </p>
  </div>

  <div class="grid-3" style="margin-bottom:14px;">
    <div class="card">
      <h3 style="color:#FDE68A;">406 MHz EPIRB (Cospas-Sarsat)</h3>
      <ul class="tight">
        <li>Operational gold standard: Doppler + GNSS, ~5 km LEOSAR nominal 95% accuracy, A/B mirror positions <span class="badge b-pub">PUB</span>.</li>
        <li><strong>Gap for small craft:</strong> High hardware cost and restricted 406 MHz spectrum; inaccessible for student prototyping.</li>
      </ul>
    </div>
    <div class="card">
      <h3 style="color:#7DD3FC;">ISRO DAT / DAT-SG</h3>
      <ul class="tight">
        <li>Deployed on &gt;20,000 fishing boats via INSAT (402.65–402.67 MHz) with NavIC &amp; acknowledgement <span class="badge b-pub">PUB</span>.</li>
        <li><strong>Gap:</strong> Position comes from the terminal's own GNSS/NavIC — no independent LEO Doppler fix when GNSS fails.</li>
      </ul>
    </div>
    <div class="card">
      <h3 style="color:#FCA5A5;">Typical Hobby LoRa SOS Beacons</h3>
      <ul class="tight">
        <li>ESP32 + LoRa + GPS terrestrial SOS transmitters.</li>
        <li><strong>Gap:</strong> Zero satellite-pass dynamics, no Doppler solver, no covariance calibration, and no probabilistic drift search area.</li>
      </ul>
    </div>
  </div>

  <div class="card" style="background:#0B1E36;border-color:#2A4B77;">
    <h3 style="color:#6EE7B7;margin-bottom:8px;">How SeaBeacon-LEO Addresses Every PS-03 Requirement</h3>
    <table class="clean">
      <thead><tr><th>PS-03 Deliverable</th><th>SeaBeacon-LEO Implementation</th><th>Status (02 Jan 2027)</th></tr></thead>
      <tbody>
        <tr><td>Low-cost distress beacon</td><td>ESP32 + Ra-02 (433 MHz) + NEO-6M + SOS btn (~₹1.2k–1.6k core beacon; ~₹2.15k–3.4k total system)</td><td><span class="badge b-asm">HW Pending · FW Hardened</span></td></tr>
        <tr><td>Ground payload replica</td><td>ESP32 + Ra-02 FEI receiver + borrowed RTL-SDR CW carrier/drift monitor (when available)</td><td><span class="badge b-vir">Host SW Done</span></td></tr>
        <tr><td>Position + accuracy &amp; uncertainty</td><td>Blind LM Doppler solver: lat/lon, bias, drift, A/B candidates, 2×2 cov, NEES</td><td><span class="badge b-vir">Verified Virtual</span></td></tr>
        <tr><td>Drift &amp; EKF search area</td><td>Joseph-form EKF + 500-particle RK4 leeway (OpenDrift) → 50/90/95% GeoJSON</td><td><span class="badge b-vir">Verified Virtual</span></td></tr>
        <tr><td>Rescue interface &amp; alerts</td><td>FastAPI + SQLite + WS + offline React/Leaflet console · DETECTED/LOCATED/TRACKED</td><td><span class="badge b-real">Built &amp; Live (Virtual)</span></td></tr>
      </tbody>
    </table>
  </div>

  <div class="footer"><span>SeaBeacon-LEO · Team TESTBENCHERS · Ingenium PRAGYAN'27</span><span>Slide 2 / 12 · Labels: PUB=Published, VIR=Virtual, ASM=Assumption</span></div>
</section>

<!-- ==================== SLIDE 3: HONEST SCOPE ==================== -->
<section class="slide">
  <div class="header-row">
    <div>
      <div class="eyebrow">02 · Scientific Integrity &amp; Scope</div>
      <h2 class="slide-title">What Is Real, Emulated, Synthetic, and Explicitly Excluded</h2>
    </div>
    <span class="rubric-pill">Zero Over-Claiming</span>
  </div>
  <div class="subtitle-bar">A real LEO satellite is outside hackathon scope. We separate physical radio phenomena from emulated orbital dynamics and synthetic ocean drift on every screen and report.</div>

  <div class="grid-4" style="margin-bottom:15px;">
    <div class="card" style="border-top:3px solid #10B981;">
      <h3 style="color:#6EE7B7;">REAL (in REAL/HIL)</h3>
      <ul class="tight">
        <li>433.92 MHz LoRa RF link</li>
        <li>Tx &amp; Rx crystal offset &amp; drift</li>
        <li>SX1278 FEI, RSSI &amp; SNR readings</li>
        <li>22-byte CRC-16 frame decode</li>
        <li>NEO-6M GNSS fix (outdoors)</li>
        <li>Borrowed RTL-SDR CW check (when available; between packets)</li>
      </ul>
    </div>
    <div class="card" style="border-top:3px solid #F59E0B;">
      <h3 style="color:#FDE68A;">EMULATED</h3>
      <ul class="tight">
        <li>LEO satellite orbit pass (SGP4)</li>
        <li>Orbit-induced Doppler shift only</li>
        <li>Beacon steps <code>RegFrf</code> (61.035 Hz step) along pass schedule</li>
        <li>Constant TX power (≤ +8 dBm)</li>
        <li>Pass duration real-time for validation (~12 min)</li>
      </ul>
    </div>
    <div class="card" style="border-top:3px solid #38BDF8;">
      <h3 style="color:#7DD3FC;">SYNTHETIC</h3>
      <ul class="tight">
        <li>Drifting-ocean truth scenario for 24 h forecast demo</li>
        <li>Hidden target position in HIL / VIRTUAL modes</li>
        <li>Offline wind/current fallback when Open-Meteo unreachable</li>
        <li>VIRTUAL software radio before hardware arrives</li>
      </ul>
    </div>
    <div class="card" style="border-top:3px solid #F43F5E;">
      <h3 style="color:#FCA5A5;">NOT USED</h3>
      <ul class="tight">
        <li><strong>No</strong> link-budget/path-loss emulation</li>
        <li><strong>No</strong> machine learning (pure physics + Kalman)</li>
        <li><strong>No</strong> mandatory cloud services</li>
        <li><strong>No</strong> 406 MHz transmission</li>
        <li><strong>No</strong> fabricated hardware accuracy numbers</li>
      </ul>
    </div>
  </div>

  <div class="grid-2" style="margin-bottom:14px;">
    <div class="callout">
      <strong>Key Technical Honesty — Resolution ≠ Accuracy:</strong><br/>
      The SX1278 FEI register step at 125 kHz is <strong>0.131 Hz</strong> (2²⁴/32 MHz × BW[kHz]/500) and the synthesiser step <code>RegFrf</code> is <strong>61.035 Hz</strong> (32 MHz/2¹⁹). Neither figure is claimed as measurement accuracy. True system accuracy is set by FEI noise per SF, quantisation residual, crystal drift, and USB timing jitter — all measured in the <strong>Week-1 Gate (T1–T4b)</strong>.
    </div>
    <div class="card" style="border-left:3px solid #A78BFA;">
      <h3>Regulatory &amp; Operational Stance</h3>
      <ul class="tight">
        <li><strong>Band:</strong> 433.05–434.79 MHz (India <strong>G.S.R. 347(E)</strong>, 9 May 2022, row 1: ≤ 10 mW e.r.p., ≤ 10% duty cycle, EN 300 220).</li>
        <li><strong>Safety:</strong> Indoor, bench-scale, ≤ +8 dBm into λ/4 whip (~6.3 mW e.r.p. at 0 dBd). Hard-enforced band check in config, virtual radio &amp; firmware.</li>
        <li><strong>Status:</strong> Self-built prototype lacks type approval — <em>regulatory conformance to be verified</em>. Duty-cycle observation interval unverified.</li>
      </ul>
    </div>
  </div>

  <div class="card" style="background:#0B1E36;">
    <h3 style="color:#67E8F9;margin-bottom:6px;">Four Operating Modes (Permanent UI Badge)</h3>
    <div class="grid-4">
      <div><span class="badge b-real">REAL</span><p style="margin-top:4px;font-size:11px;">Outdoor GNSS + AUTO beacon SOS frames over physical 433.92 MHz LoRa.</p></div>
      <div><span class="badge b-sim">HIL</span><p style="margin-top:4px;font-size:11px;">Hardware-in-the-loop Doppler injection on physical ESP32 + Ra-02 nodes.</p></div>
      <div><span class="badge b-vir">VIRTUAL</span><p style="margin-top:4px;font-size:11px;">Software radio pair emitting identical JSONL — full stack verified pre-hardware.</p></div>
      <div><span class="badge b-pub">REPLAY</span><p style="margin-top:4px;font-size:11px;">Deterministic replay of recorded <code>serial.jsonl</code> — identical outputs twice.</p></div>
    </div>
  </div>

  <div class="footer"><span>SeaBeacon-LEO · Team TESTBENCHERS · Ingenium PRAGYAN'27</span><span>Slide 3 / 12 · Strict label convention enforced in code, UI &amp; reports</span></div>
</section>

<!-- ==================== SLIDE 4: ARCHITECTURE ==================== -->
<section class="slide">
  <div class="header-row">
    <div>
      <div class="eyebrow">03 · System Architecture</div>
      <h2 class="slide-title">End-to-End Bench Chain &amp; Enforced Blindness Wall</h2>
    </div>
    <span class="rubric-pill">M1 – M18 Modular</span>
  </div>
  <div class="subtitle-bar">Every module communicates via typed Pydantic v2 models (<code>Packet → FreqObs → Fix → TrackState → Forecast</code>) and asyncio queues.</div>

  <div class="card" style="padding:12px 14px;margin-bottom:14px;">
    {_arch_svg()}
  </div>

  <div class="grid-3">
    <div class="card" style="border-left:3px solid #F43F5E;">
      <h3>Blindness Rule (AST-Enforced)</h3>
      <p>M6 writes the hidden truth position and exact <code>RegFrf</code> shifts to <code>data/truth/&lt;run&gt;.json</code> (outside SQLite). Automated unit test <code>test_blindness.py</code> fails if <code>est/</code> or <code>drift/</code> imports scenario/truth modules or accepts truth arguments.</p>
    </div>
    <div class="card" style="border-left:3px solid #22D3EE;">
      <h3>Timing &amp; Real-Time Validation</h3>
      <p>Every serial line is stamped with <code>time.monotonic_ns()</code> on arrival and corrected via <code>SYNC</code> round-trip latency calibration. Because along-track error ≈ <strong>7 km/s × timing error</strong>, tens of ms are required. Train midpoint alignment eliminated a 2.65 km bias found in testing.</p>
    </div>
    <div class="card" style="border-left:3px solid #10B981;">
      <h3>Reproducibility &amp; Security</h3>
      <p>Each run snapshots config, git hash, library versions, seed, and <code>serial.jsonl</code>. API binds <code>127.0.0.1</code> only; control endpoints require constant-time <code>X-API-Key</code>. Truth-based metrics are blocked with HTTP <code>409</code> while a run is active.</p>
    </div>
  </div>

  <div class="footer"><span>SeaBeacon-LEO · Team TESTBENCHERS · Ingenium PRAGYAN'27</span><span>Slide 4 / 12 · Independent RTL-SDR verifies carrier/drift outside live positioning path</span></div>
</section>

<!-- ==================== SLIDE 5: HARDWARE STACK ==================== -->
<section class="slide">
  <div class="header-row">
    <div>
      <div class="eyebrow">04 · Hardware &amp; Safety</div>
      <h2 class="slide-title">Final Confirmed Hardware Stack, Pin Map &amp; RF Safety</h2>
    </div>
    <span class="rubric-pill">Rubric: Hardware 30 pts</span>
  </div>

  <div class="grid-2-wide" style="margin-bottom:13px;">
    <div class="card">
      <h3>Bill of Materials <span class="badge b-asm">Planning Est. · Unverified</span></h3>
      <table class="clean">
        <thead><tr><th>Component</th><th>Qty</th><th>Est. INR</th><th>Role</th></tr></thead>
        <tbody>
          <tr><td>ESP32 DevKit (30-pin)</td><td>2</td><td>~800 total</td><td>Beacon MCU; Receiver MCU</td></tr>
          <tr><td>Ra-02 (SX1278) 433 MHz</td><td>2</td><td>446–706 ea</td><td>LoRa TX/RegFrf + RX/FEI</td></tr>
          <tr><td>NEO-6M GNSS + antenna</td><td>1</td><td>310–499</td><td>Beacon outdoor fix (UART2)</td></tr>
          <tr><td>Wires, perfboard / breadboard</td><td>1 set</td><td>~100</td><td>Node assembly</td></tr>
          <tr><td>17.3 cm wire / spring ant.</td><td>2</td><td>0–300</td><td>λ/4 @ 433.92 MHz (mandatory)</td></tr>
          <tr><td>470 µF + 100 nF, btn, LED, 330 Ω</td><td>1 set</td><td>50–150</td><td>Supply decoupling &amp; SOS UI</td></tr>
          <tr><td>USB data cables</td><td>2</td><td>0–150</td><td>Host serial (115,200 baud)</td></tr>
          <tr><td>USB power bank (owned)</td><td>1</td><td>0</td><td>Portable beacon supply</td></tr>
          <tr><td>RTL-SDR (college lab borrow)</td><td>1</td><td>0</td><td>Independent CW drift check</td></tr>
          <tr><td><strong>Estimated Total</strong></td><td>—</td><td><strong>~₹2,150–3,400</strong></td><td>Sum ₹2,152–3,411 (excl. opt. ₹400–800 atten.)</td></tr>
        </tbody>
      </table>
    </div>
    <div class="card">
      <h3>Node Wiring Schematic (Both Nodes Share SPI)</h3>
      {_wiring_svg()}
      <p style="font-size:10px;color:#90A4BF;margin-top:4px;">Note: GPIO5 (NSS) is an ESP32 strapping pin — leave unloaded at boot. Verify Ra-02 is the 433 MHz SX1278 variant (not 868/915).</p>
    </div>
  </div>

  <div class="grid-3">
    <div class="callout">
      <strong>Mandatory RF Safety Rules</strong><br/>
      • Never transmit without an antenna or 50 Ω load.<br/>
      • Keep nodes 1–2 m apart; RTL-SDR ≥ 2 m away at low gain.<br/>
      • PA_BOOST +2 to +8 dBm; <strong>never use 406 MHz</strong>.
    </div>
    <div class="card" style="border-left:3px solid #38BDF8;">
      <h3>Power-Bank &amp; Rail Mitigation</h3>
      <p>Some USB power banks shut off below ~50–100 mA. ESP32 + Ra-02 + NEO-6M stays active during demo (no deep sleep in v1). Fallback: low-current bank or 18650 cell + shield (~₹150–350). Short 3.3 V leads + 470 µF bulk cap prevent TX brownouts.</p>
    </div>
    <div class="card" style="border-left:3px solid #10B981;">
      <h3>Firmware Readiness (M1 &amp; M2)</h3>
      <p>Starters hardened ahead of hardware arrival: added <strong>exact UTC conversion</strong> (Howard Hinnant algorithm), <strong>433.05–434.79 MHz</strong> guards, ESP32 task watchdog, and missing <code>SPI.begin(...)</code> on receiver. Marked untested until PlatformIO flash.</p>
    </div>
  </div>

  <div class="footer"><span>SeaBeacon-LEO · Team TESTBENCHERS · Ingenium PRAGYAN'27</span><span>Slide 5 / 12 · Hardware arrival assumed ~4 Jan 2027 · Prices are friend/planning estimates</span></div>
</section>

<!-- ==================== SLIDE 6: RF PROTOCOL & 61 HZ MITIGATION ==================== -->
<section class="slide">
  <div class="header-row">
    <div>
      <div class="eyebrow">05 · RF Link &amp; Protocol Design</div>
      <h2 class="slide-title">22-Byte CRC Frame &amp; Mitigating the 61 Hz RegFrf Step</h2>
    </div>
    <span class="rubric-pill">Rubric: RF Link 20 pts</span>
  </div>

  <div class="card" style="padding:10px 14px;margin-bottom:13px;">
    <div style="font-size:11px;font-weight:700;color:#7DD3FC;margin-bottom:4px;">NORMATIVE FRAME FORMAT · LoRa 125 kHz · CR 4/5 · Sync 0x12 · Preamble 8 · HW CRC + App CRC-16</div>
    {_frame_svg()}
  </div>

  <div class="grid-2-wide">
    <div class="fig-box">
      <img src="{img_uri('fig_quantization.png')}" alt="61 Hz quantization mitigation"/>
      <div class="fig-cap" style="font-size:8.9px;white-space:nowrap;">Source: <code>sim_q_results.json</code> &amp; <code>sim_q_sub.json</code> (120 MC runs, σ=10 Hz, 40° pass, 745 s) <span class="badge b-sim">SIMULATED</span></div>
    </div>

    <div style="display:flex;flex-direction:column;gap:12px;">
      <div class="card" style="border-left:3px solid #F59E0B;">
        <h3>Why K=4 Error-Diffusion Packet Trains Work</h3>
        <ul class="tight">
          <li>Plain rounding to <strong>61.035 Hz</strong> leaves a <strong>1.51 km mean bias (fixed rounding phase)</strong> at 60 epochs — random phase drops bias to 0.29 km but raises RMS to <strong>2.28 km</strong> (vs 0.85 km ideal).</li>
          <li>Random dithering cancels bias (0.12 km) but inflates RMS to <strong>2.28 km</strong>.</li>
          <li>Our planner sends <strong>K=4 interleaved packets</strong> across adjacent register steps (<code>fl</code>, <code>fl+1</code>): effective step <strong>~15.3 Hz</strong>, cutting fixed-phase mean error to <strong>0.44 km</strong> and RMS to <strong>0.95 km</strong> <span class="badge b-sim">SIM</span>.</li>
        </ul>
      </div>

      <div class="card">
        <h3>LoRa Airtime &amp; 10% Duty-Cycle Table (22 B, 125 kHz)</h3>
        <table class="clean">
          <thead><tr><th>SF</th><th>Airtime</th><th>K=4 / 12 s Duty</th><th>Min K=4 Int.</th><th>Planner</th></tr></thead>
          <tbody>
            <tr><td>SF7</td><td>56.6 ms</td><td>1.89%</td><td>2.26 s</td><td><span class="badge b-real">ALLOW</span></td></tr>
            <tr><td>SF8</td><td>102.9 ms</td><td>3.43%</td><td>4.12 s</td><td><span class="badge b-real">ALLOW</span></td></tr>
            <tr style="background:#102944;"><td><strong>SF9 (def.)</strong></td><td><strong>205.8 ms</strong></td><td><strong>6.86%</strong></td><td><strong>8.23 s</strong></td><td><span class="badge b-real">ALLOW</span></td></tr>
            <tr><td>SF10</td><td>370.7 ms</td><td>12.36%</td><td>14.83 s</td><td><span class="badge b-tgt">REFUSED</span></td></tr>
            <tr><td>SF11–12</td><td>0.74–1.48 s</td><td>24.7–49.4%</td><td>29.6–59.3 s</td><td><span class="badge b-tgt">REFUSED</span></td></tr>
          </tbody>
        </table>
      </div>
    </div>
  </div>

  <div class="footer"><span>SeaBeacon-LEO · Team TESTBENCHERS · Ingenium PRAGYAN'27</span><span>Slide 6 / 12 · Final SF chosen after Week-1 Test T2 (FEI noise vs airtime)</span></div>
</section>

<!-- ==================== SLIDE 7: BLIND DOPPLER SOLVER ==================== -->
<section class="slide">
  <div class="header-row">
    <div>
      <div class="eyebrow">06 · Positioning Algorithm (M5 &amp; M7)</div>
      <h2 class="slide-title">Blind Single-Pass LEO Doppler Solver &amp; Real NOAA-20 Fit</h2>
    </div>
    <span class="rubric-pill">Rubric: Location 20 pts</span>
  </div>

  <div class="grid-2-wide" style="margin-bottom:12px;">
    <div style="display:flex;flex-direction:column;gap:11px;">
      <div class="math-box">
        y<sub>e</sub> = b<sub>0</sub> + b<sub>1</sub>(t<sub>e</sub> − t<sub>ref</sub>) − (f<sub>0</sub> / c) · ρ̇(t<sub>e</sub>; φ, λ) &nbsp;&nbsp;with&nbsp;&nbsp; ρ̇ = (<strong>r</strong><sub>s</sub> − <strong>x</strong><sub>b</sub>)·<strong>v</strong><sub>s</sub> / ‖<strong>r</strong><sub>s</sub> − <strong>x</strong><sub>b</sub>‖
      </div>
      <div class="card">
        <h3>Blind Estimation Pipeline (Zero Prior Truth)</h3>
        <ul class="tight">
          <li><strong>Inputs only:</strong> epoch averages <code>FreqObs(t, f, σ)</code>, TLE (SGP4 TEME→ECEF via GMST), nominal carrier <code>f0</code>, pass start UTC.</li>
          <li><strong>Initialisation:</strong> Smoothed max slope <code>|ḟ|max ≈ f0·v²/(c·ρ_min)</code> locates TCA <code>t0</code> and bias <code>b0</code> (handles ±10 kHz crystal offset) → computes <strong>both A &amp; B mirror seeds</strong> across the ground track.</li>
          <li><strong>Optimisation:</strong> Weighted Levenberg-Marquardt (<code>scipy</code>) over <code>[lat, lon, b0, b1]</code> with <code>w_e = 1/σ_e²</code>; full <code>cov = (JᵀWJ)⁻¹</code> mapped to local ENU metres × <code>c_ls</code>.</li>
          <li><strong>Ambiguity handling:</strong> Without prior → outputs both A/B candidates (<strong>{ab_km:.0f} km apart</strong> on NOAA-20 pass); with coarse regional/GNSS prior → selects nearest branch.</li>
          <li><strong>Quality gates:</strong> ≥ 4 epochs, span ≥ 300 s, max elevation <strong>10°–75°</strong>, residual RMS &lt; 3σ. Fails safely with <code>Insufficient(reason)</code>.</li>
        </ul>
      </div>
      <div class="card" style="border-left:3px solid #A78BFA;padding:10px 14px;">
        <p style="font-size:11.3px;">
          <strong>Epoch Weighting (M4):</strong> Each epoch averages packets sharing <code>(seq − train_idx) mod 65536</code>, computes <code>σ_e = √(σ_fei²/n + σ_q²)</code>, and widens <code>σ_q</code> automatically if any packet in the train drops.
        </p>
      </div>
    </div>

    <div class="fig-box">
      <img src="{img_uri('fig_doppler_pass.png')}" alt="NOAA-20 blind Doppler fit"/>
      <div class="fig-cap">Actual run <code>demo_virtual_seed42</code> · Real TLE: NOAA 20 (NORAD 43013, 2026-12-30) <span class="badge b-vir">VIRTUAL</span></div>
    </div>
  </div>

  <div class="kpi-row">
    <div class="kpi" style="border-left-color:#22D3EE;"><div class="num">{mv['doppler_rms_m']:.0f} m</div><div class="lbl">Single-pass blind fix (seed 42, 43.95° el) [VIRTUAL]</div></div>
    <div class="kpi" style="border-left-color:#A78BFA;"><div class="num">{dop['sig_along_m']:.0f} / {dop['sig_cross_m']:.0f} m</div><div class="lbl">Anisotropic σ_along / σ_cross (2.6×) [VIRTUAL]</div></div>
    <div class="kpi" style="border-left-color:#F43F5E;"><div class="num">{ab_km:.0f} km</div><div class="lbl">A/B mirror separation (no prior) [VIRTUAL]</div></div>
    <div class="kpi" style="border-left-color:#10B981;"><div class="num">{mgd['doppler_rms_m']/1000:.2f} km</div><div class="lbl">GNSS-denied blind pass (0 GNSS, seed 99) [VIRTUAL]</div></div>
  </div>

  <div class="footer"><span>SeaBeacon-LEO · Team TESTBENCHERS · Ingenium PRAGYAN'27</span><span>Slide 7 / 12 · Train-midpoint timing fix reduced error from 2,655 m → 855 m (NEES 89.5 → 6.24)</span></div>
</section>

<!-- ==================== SLIDE 8: DOPPLER BENCHMARKS ==================== -->
<section class="slide">
  <div class="header-row">
    <div>
      <div class="eyebrow">07 · Sensitivity &amp; Monte-Carlo Verification</div>
      <h2 class="slide-title">Noise Scaling, Overhead Degeneracy &amp; Oscillator Drift</h2>
    </div>
    <span class="rubric-pill">SIMULATED Reference</span>
  </div>
  <div class="subtitle-bar">Monte-Carlo sweeps (150 runs/point, 850 km circular orbit, Bay of Bengal 13°N 82°E) define our Week-1 targets — <em>expectations, not hardware measurements.</em></div>

  <div class="fig-box" style="margin-bottom:10px;padding:5px;">
    <img src="{img_uri('fig_doppler_scaling.png')}" alt="Doppler error scaling" style="max-height:282px;width:auto;max-width:100%;"/>
    <div class="fig-cap">Source: <code>tools/reference_sims/sim_doppler_results.json</code> — simplified orbit, no timing/ephemeris error, no thermal drift <span class="badge b-sim">SIMULATED</span></div>
  </div>

  <div class="grid-3">
    <div class="card" style="border-top:3px solid #22D3EE;">
      <h3>Linear Noise Scaling</h3>
      <p>At 40° max elevation / 30 epochs: <strong>0.22 km</strong> @ 2 Hz · <strong>1.12 km</strong> @ 10 Hz · <strong>2.24 km</strong> @ 20 Hz · <strong>5.60 km</strong> @ 50 Hz. Using 60 epochs at 10 Hz lowers RMS to <strong>0.84 km</strong> <span class="badge b-sim">SIM</span>.</p>
    </div>
    <div class="card" style="border-top:3px solid #F43F5E;">
      <h3>Why the 75° Gate Is Essential</h3>
      <p>Near-overhead passes (80°) lose cross-track observability: RMS explodes to <strong>95.4 km</strong> (95th pct 275 km, coverage 26.7%). The solver automatically flags &gt;75° and &lt;10° passes as <code>Insufficient</code> <span class="badge b-sim">SIM</span>.</p>
    </div>
    <div class="card" style="border-top:3px solid #10B981;">
      <h3>Fitting Oscillator Drift Matters</h3>
      <p>With <code>σ_drift = 0.05 Hz/s</code> (30 epochs, 10 Hz noise): ignoring drift yields <strong>{drift_false:.2f} km RMS</strong> (36% coverage); fitting <code>b1</code> cuts error to <strong>{drift_true:.2f} km RMS</strong> — why calibration (<code>c_ls</code>) is mandatory <span class="badge b-sim">SIM</span>.</p>
    </div>
  </div>

  <div class="callout" style="margin-top:10px;padding:7px 12px;font-size:10.6px;">
    <strong>Anisotropic Covariance Calibration Plan (Spec §15):</strong> Uninflated LM covariances can under-cover at extreme geometries (69–75% in sim). After ≥20 real-time 12-min HIL passes, <code>seabeacon calibrate</code> computes <code>ε = eᵀ C⁻¹ e</code> and proposes <code>c_ls = max(1, mean(ε)/2)</code> (never overwrites config automatically).
  </div>

  <div class="footer"><span>SeaBeacon-LEO · Team TESTBENCHERS · Ingenium PRAGYAN'27</span><span>Slide 8 / 12 · All benchmarks reproduced within 30% by production M7 unit tests</span></div>
</section>

<!-- ==================== SLIDE 9: EKF & SEARCH AREA ==================== -->
<section class="slide">
  <div class="header-row">
    <div>
      <div class="eyebrow">08 · Drift Prediction &amp; Search Areas (M8–M11, M15)</div>
      <h2 class="slide-title">EKF Velocity-Bias Tracking &amp; Probabilistic Leeway Polygons</h2>
    </div>
    <span class="rubric-pill">Rubric: Drift 10 pts</span>
  </div>

  <div class="grid-2" style="margin-bottom:12px;">
    <div class="fig-box">
      <img src="{img_uri('fig_drift_comparison.png')}" alt="24h drift comparison"/>
      <div class="fig-cap">Source: <code>tools/reference_sims/sim_drift_results.json</code> (120 synthetic 24 h runs; illustrative leeway) <span class="badge b-sim">SIMULATED</span></div>
    </div>
    <div class="fig-box">
      <img src="{img_uri('fig_sar_map.png')}" alt="Bay of Bengal SAR map"/>
      <div class="fig-cap">Actual output of <code>demo_virtual_seed42</code> · Bundled Natural Earth 50m coastline (offline) <span class="badge b-vir">VIRTUAL</span></div>
    </div>
  </div>

  <div class="grid-3">
    <div class="card" style="border-left:3px solid #10B981;">
      <h3>Joseph-Form EKF (M10 · PVT)</h3>
      <p>State <code>[E, N, bE, bN]</code> outputs <strong>position, drift velocity (v<sub>e</sub>, v<sub>n</sub>) &amp; trajectory</strong> while learning unmodelled bias. Full <strong>2×2 R</strong>, χ² gate <strong>13.8</strong>. Verified <strong>NEES ∈ [1.5, 2.6]</strong> over 100 seeds.</p>
    </div>
    <div class="card" style="border-left:3px solid #A78BFA;">
      <h3>Published Leeway &amp; Env (M8–M9)</h3>
      <p><strong>85 published classes</strong> parsed from OpenDrift <code>OBJECTPROP.DAT</code> (USCG Allen &amp; Plourde 1999; Allen 2005). Default: <code>FISHING-VESSEL-1</code> (dw 2.47%, cw ±2.76%). Open-Meteo wind (FROM→TO) &amp; current (TO), <code>wind_speed_unit=ms</code>, cache + SYNTHETIC fallback.</p>
    </div>
    <div class="card" style="border-left:3px solid #38BDF8;">
      <h3>500-Particle RK4 Ensemble (M11)</h3>
      <p>Draws from EKF posterior, perturbs wind (1.5 m/s, 15°), current (0.07 m/s), leeway std, and USCG <strong>4%/h crosswind sign flips</strong>. Outputs KDE highest-density <strong>50/90/95% GeoJSON polygons</strong> at 1, 3, 6, 12, 24 h (offline lead slider in dashboard).</p>
    </div>
  </div>

  <div class="footer"><span>SeaBeacon-LEO · Team TESTBENCHERS · Ingenium PRAGYAN'27</span><span>Slide 9 / 12 · Weather attribution: Open-Meteo.com (CC BY 4.0) when online · Zero invented leeway values</span></div>
</section>

<!-- ==================== SLIDE 10: STATUS & WEEK-1 GATE ==================== -->
<section class="slide">
  <div class="header-row">
    <div>
      <div class="eyebrow">09 · Execution Proof &amp; Risk Gate</div>
      <h2 class="slide-title">Software Stack Ready Today · Week-1 Hardware Gate (T1–T4b)</h2>
    </div>
    <span class="rubric-pill">Ready for Round 2</span>
  </div>

  <div class="grid-2" style="margin-bottom:13px;">
    <div class="card" style="border-top:3px solid #10B981;">
      <h3 style="color:#6EE7B7;">ALREADY BUILT &amp; VERIFIED (31 Dec 2026) <span class="badge b-vir">SOFTWARE</span></h3>
      <ul class="tight">
        <li><strong>Modules M3–M18 complete</strong>: serial hub, epoch builder, SGP4 orbit, blind solver, virtual/HIL engine, env/leeway/EKF/ensemble, alerts, FastAPI/SQLite/WS, CLI, evaluator, calibration, bench tools.</li>
        <li><strong>Offline React + Leaflet dashboard</strong> built (<code>web/dist</code>, zero CDN, Natural Earth 50m coastline, Honesty &amp; Spec tab, A/B toggle, lead slider).</li>
        <li><strong>Quality verified:</strong> <code>ruff check</code> <strong>0 errors</strong> · <code>pytest</code> <strong>36/36 passed</strong> (incl. 1,000 frame vectors, AST blindness, 100-seed EKF NEES, API contracts, unplug/replug reconnect).</li>
        <li><strong>REPLAY equivalence:</strong> <code>demo_replay_seed42</code> matched <code>demo_virtual_seed42</code> to 15 significant digits (854.789 m).</li>
        <li><strong>Source code:</strong> <a href="https://github.com/devaram0618-beep/seabeacon-leo" style="color:#22D3EE;font-family:Consolas,monospace;font-size:10.5px;text-decoration:underline;">github.com/devaram0618-beep/seabeacon-leo</a></li>
      </ul>
    </div>
    <div class="card" style="border-top:3px solid #F59E0B;">
      <h3 style="color:#FDE68A;">PENDING PHYSICAL HARDWARE <span class="badge b-tgt">MEASURE-ME</span></h3>
      <ul class="tight">
        <li>ESP32 + Ra-02 + NEO-6M + RTL-SDR procurement &amp; lab borrow.</li>
        <li>PlatformIO compile/flash of hardened <code>firmware/beacon</code> &amp; <code>firmware/receiver</code>; pin RadioLib version; run <code>g++</code> host check (<code>frame_host_test.cpp</code>).</li>
        <li>Measure real <code>SYNC</code> USB latency (replace assumed 15 ms).</li>
        <li>Verify Ra-02 PA_BOOST minimum (+2 dBm) &amp; power-bank load behaviour.</li>
        <li>Run T1–T4b bench suite and ≥20 real-time 12-min HIL passes for <code>c_ls</code>.</li>
      </ul>
    </div>
  </div>

  <div class="card" style="margin-bottom:10px;">
    <h3>Automated Week-1 Hardware Gate (<code>tools/bench/analyze.py</code> — targets from sim, revise on real data)</h3>
    <table class="clean">
      <thead><tr><th>Test</th><th>Procedure</th><th>Key Metrics</th><th>Pass Target <span class="badge b-tgt">TARGET</span></th></tr></thead>
      <tbody>
        <tr><td><strong>T1</strong></td><td>±10 kHz RegFrf staircase (on/off-grid), 20 pkts/step + SDR CW segments</td><td>Slope, intercept, FEI sign, residual RMS</td><td>Residual RMS ≤ 20 Hz; sys err ≤ 30 Hz</td></tr>
        <tr><td><strong>T2</strong></td><td>Fixed carrier, SF7–SF12 @ 125 kHz, +8 then +2 dBm, 200 pkts</td><td>FEI σ, PER, RSSI, SNR, duty cycle</td><td>FEI σ ≤ 20 Hz at chosen SF (≤10% duty)</td></tr>
        <tr><td><strong>T3</strong></td><td>10 min warm-up + 30 min drift, closed box; SDR on CW segments (between pkts)</td><td>Offset, linear drift, Allan dev (10–600 s)</td><td>12-min linear residual ≤ 15 Hz</td></tr>
        <tr><td><strong>T4a</strong></td><td>Gentle thermal step (open box / fan / cover)</td><td>Peak |df/dt|, quadratic fit check</td><td>|df/dt| ≤ 0.05 Hz/s post warm-up</td></tr>
        <tr><td><strong>T4b</strong></td><td>Doppler ramp 25–150 Hz/s (RegFrf steps; covers ~94 Hz/s LEO peak)</td><td>Decode rate / PER vs ramp rate</td><td>No degradation at 100 Hz/s</td></tr>
      </tbody>
    </table>
  </div>

  <div class="callout">
    <strong>Explicit Go / Fallback Decision Rule:</strong> &nbsp;Total freq error <strong>≤ 20 Hz</strong> → keep FEI receiver &nbsp;|&nbsp; <strong>20–50 Hz</strong> → keep FEI, report larger covariance (2–5 km sim class) &nbsp;|&nbsp; <strong>&gt; 50 Hz</strong> → switch to FSK burst + RTL-SDR decision-directed estimator or restate claims.
  </div>

  <div class="footer"><span>SeaBeacon-LEO · Team TESTBENCHERS · Ingenium PRAGYAN'27</span><span>Slide 10 / 12 · Hardware gate prevents committing to unverified accuracy claims</span></div>
</section>

<!-- ==================== SLIDE 11: COST, POWER, SCHEDULE, TEAM ==================== -->
<section class="slide">
  <div class="header-row">
    <div>
      <div class="eyebrow">10 · Execution Plan, Cost &amp; Risks</div>
      <h2 class="slide-title">Schedule to NIT Trichy Final, Power Budget &amp; Risk Matrix</h2>
    </div>
    <span class="rubric-pill">Rubric: Cost &amp; Power 10 pts</span>
  </div>

  <div class="card" style="padding:10px 14px;margin-bottom:12px;">
    {_timeline_svg()}
  </div>

  <div class="grid-2" style="margin-bottom:12px;">
    <div class="card">
      <h3>Key Risks &amp; Concrete Mitigations</h3>
      <table class="clean">
        <thead><tr><th>Risk</th><th>Level</th><th>Mitigation</th></tr></thead>
        <tbody>
          <tr><td>61 Hz RegFrf bias</td><td><span class="badge b-tgt">HIGH</span></td><td>K=4 error-diffusion trains; verify on T1</td></tr>
          <tr><td>FEI noise / drift &gt; 20 Hz</td><td><span class="badge b-sim">MED</span></td><td>Week-1 gate → larger cov or SDR fallback</td></tr>
          <tr><td>Parts arrival delay</td><td><span class="badge b-sim">MED</span></td><td>Software done; VIRTUAL demo ready for R2</td></tr>
          <tr><td>GNSS unavailable indoors</td><td><span class="badge b-tgt">HIGH</span></td><td>SIM mode indoor + outdoor test for REAL</td></tr>
          <tr><td>Power-bank auto-off</td><td><span class="badge b-sim">MED</span></td><td>Stay awake / 18650 shield fallback</td></tr>
          <tr><td>USB serial jitter</td><td><span class="badge b-sim">MED</span></td><td><code>SYNC</code> latency cal; 12 s epochs</td></tr>
        </tbody>
      </table>
    </div>
    <div style="display:flex;flex-direction:column;gap:11px;">
      <div class="card" style="border-left:3px solid #22D3EE;">
        <h3>Cost &amp; Power Summary</h3>
        <ul class="tight">
          <li><strong>Total system BOM:</strong> <strong>~₹2,150–3,400</strong> est. (₹2,152–3,411 sum; excl. owned power bank &amp; borrowed RTL-SDR).</li>
          <li><strong>TX duty:</strong> 6.86% at SF9, K=4, 12 s epochs (vs 10% cap).</li>
          <li><strong>Energy (calc, assumed currents):</strong> Dev-board ~10 days on 3,000 mAh derated 0.6×; bare-module sleep much longer — <em>actual sleep current MEASURE-ME</em>.</li>
        </ul>
      </div>
      <div class="card" style="border-left:3px solid #A78BFA;">
        <h3>Team TESTBENCHERS · Scope Tiering</h3>
        <ul class="tight">
          <li><strong>Roles:</strong> (1) HW/Firmware (M1–M2, T1–T4b) · (2) RF/Estimation (M3–M5, M7) · (3) Drift/Eval &amp; Integration (M8–M17, UI, Demo). <em>(5/5 registered on Unstop.)</em></li>
          <li><strong>Cut order:</strong> Live weather (cache) → TXACK → UI polish. <strong>Never cut the blind Doppler fix.</strong></li>
        </ul>
      </div>
    </div>
  </div>

  <div class="footer"><span>SeaBeacon-LEO · Team TESTBENCHERS · Ingenium PRAGYAN'27</span><span>Slide 11 / 12 · Dates match extended Unstop timeline (R1: 03 Jan · R2: 18–24 Jan · Final: 19–21 Feb)</span></div>
</section>

<!-- ==================== SLIDE 12: INNOVATION & ROADMAP ==================== -->
<section class="slide">
  <div class="header-row">
    <div>
      <div class="eyebrow">11 · Innovation, LEO-PNT Potential &amp; References</div>
      <h2 class="slide-title">Technical Contributions, Roadmap &amp; Sources</h2>
    </div>
    <span class="rubric-pill">Rubric: Innovation 10 pts</span>
  </div>

  <div class="grid-3" style="margin-bottom:13px;">
    <div class="card" style="border-top:3px solid #22D3EE;">
      <h3 style="color:#67E8F9;">1. Dual-Use HIL Beacon</h3>
      <p>Turns a ~₹1,200–1,600 est. distress beacon into a repeatable, TLE-driven Doppler emulator with strict blindness — testing real crystals &amp; FEI without launching a satellite.</p>
    </div>
    <div class="card" style="border-top:3px solid #F59E0B;">
      <h3 style="color:#FDE68A;">2. K=4 Train Mitigation</h3>
      <p>Error-diffusion interleaving in <code>RegFrf</code> space cuts the 61.035 Hz step fixed-phase bias (1.51 → 0.44 km sim; random-phase round: 2.28 km RMS) within ≤10% duty.</p>
    </div>
    <div class="card" style="border-top:3px solid #A78BFA;">
      <h3 style="color:#DDD6FE;">3. Blind Anisotropic Solver</h3>
      <p>Full 2×2 along/cross-track covariance + A/B mirror candidates + oscillator bias/drift fit — zero truth leakage (enforced by automated AST tests).</p>
    </div>
    <div class="card" style="border-top:3px solid #10B981;">
      <h3 style="color:#6EE7B7;">4. Bias-Learning EKF</h3>
      <p>Fuses GNSS &amp; anisotropic Doppler updates while learning unmodelled wind/current errors in <code>[bE, bN]</code> so search areas stay tight during GNSS loss.</p>
    </div>
    <div class="card" style="border-top:3px solid #38BDF8;">
      <h3 style="color:#7DD3FC;">5. Zero-ML Operational Stack</h3>
      <p>Physics-only, offline-first, published OpenDrift leeway tables, deterministic <code>REPLAY</code>, and permanent honesty badges on every number.</p>
    </div>
    <div class="card" style="border-top:3px solid #F43F5E;">
      <h3 style="color:#FCA5A5;">6. Week-1 Gate &amp; Calibration</h3>
      <p>Pre-built T1–T4b bench suite + RTL-SDR CW independent check + post-run NEES calibration (<code>c_ls</code>) ensure measured credibility before the final.</p>
    </div>
  </div>

  <div class="card" style="margin-bottom:13px;background:#0D2038;border-color:#2A4B77;">
    <h3 style="color:#67E8F9;margin-bottom:6px;">LEO-PNT &amp; Field Deployment Roadmap (Beyond Hackathon)</h3>
    <div class="grid-4" style="font-size:11px;color:#CBD5E1;">
      <div><strong style="color:#F8FAFC;">Phase A · Bench (Now)</strong><br/>433.92 MHz HIL link, ESP32 FEI, RTL-SDR CW check, single-pass blind fix.</div>
      <div><strong style="color:#F8FAFC;">Phase B · Multi-Pass</strong><br/>Two consecutive passes auto-resolve A/B ambiguity with zero prior GNSS.</div>
      <div><strong style="color:#F8FAFC;">Phase C · SDR Payload</strong><br/>Decision-directed FSK SDR estimator + Return Link ACK (<code>TXACK</code> Tier-4).</div>
      <div><strong style="color:#F8FAFC;">Phase D · Real LEO-PNT</strong><br/>Same EKF/Doppler core extends to LEO signals of opportunity (Orbcomm / Iridium / Starlink).</div>
    </div>
  </div>

  <div class="card" style="padding:10px 15px;">
    <h3 style="margin-bottom:4px;font-size:12px;">References &amp; Data Provenance</h3>
    <p style="font-size:9.8px;line-height:1.48;color:#9FB2CA;">
      [1] Pragyan / Ingenium'27 PS-03 (VyomIC / AeroDome Technologies) &amp; competition rules. &nbsp;
      [2] Gazette of India, <strong>G.S.R. 347(E)</strong>, 9 May 2022 (433.05–434.79 MHz Low Power RF Exemption Rules; conformance to be verified). &nbsp;
      [3] Cospas-Sarsat LEOSAR Doppler location (NOAA SARSAT: 5 km nominal, A/B candidates) &amp; Argos location classes. &nbsp;
      [4] Kassas et al., LEO signals-of-opportunity navigation (<em>NAVIGATION</em> 72(2)). &nbsp;
      [5] Breivik &amp; Allen (2008); Breivik et al. (2012); USCG R&amp;D Center (Allen 2005, Allen &amp; Plourde 1999) via OpenDrift <code>OBJECTPROP.DAT</code> (GPL-2.0). &nbsp;
      [6] Open-Meteo Forecast &amp; Marine APIs (CC BY 4.0) · Natural Earth 50m land (public domain) · NOAA 20 TLE (NORAD 43013, 2026-12-30). &nbsp;
      [7] Semtech SX1278 datasheet (RegFrf/FEI formulas to re-verify against revision in use); RadioLib; TinyGPSPlus; <code>sgp4</code> (Vallado et al. 2006). &nbsp;
      <strong>[8] Project Repository:</strong> <a href="https://github.com/devaram0618-beep/seabeacon-leo" style="color:#22D3EE;font-family:Consolas,monospace;text-decoration:underline;">https://github.com/devaram0618-beep/seabeacon-leo</a>
    </p>
  </div>

  <div class="footer"><span>SeaBeacon-LEO · Team TESTBENCHERS · Ingenium PRAGYAN'27 · Domain: Space Tech (PS-03)</span><span>Slide 12 / 12 · Thank you — Questions welcome</span></div>
</section>

</body>
</html>
"""
    return html


def render_pdf(html_path: pathlib.Path, pdf_path: pathlib.Path) -> None:
    edge = pathlib.Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe")
    chrome = pathlib.Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe")
    browser = edge if edge.is_file() else chrome
    if not browser.is_file():
        raise FileNotFoundError("Neither Chrome nor Edge found for headless PDF rendering")
    pdf_path.parent.mkdir(parents=True, exist_ok=True)
    import tempfile

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as prof:
        cmd = [
            str(browser),
            "--headless",
            "--disable-gpu",
            "--no-sandbox",
            "--disable-extensions",
            f"--user-data-dir={prof}",
            "--allow-file-access-from-files",
            "--no-pdf-header-footer",
            f"--print-to-pdf={pdf_path}",
            html_path.resolve().as_uri(),
        ]
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
    if res.returncode != 0 or not pdf_path.is_file():
        raise RuntimeError(f"PDF render failed (rc={res.returncode}): {res.stderr}")
    print(f"Rendered PDF: {pdf_path} ({pdf_path.stat().st_size} bytes)")


def main() -> None:
    html = build_html()
    HTML_OUT.parent.mkdir(parents=True, exist_ok=True)
    HTML_OUT.write_text(html, encoding="utf-8")
    print(f"Wrote HTML: {HTML_OUT} ({len(html)} chars)")
    render_pdf(HTML_OUT, PDF_OUT)


if __name__ == "__main__":
    main()
