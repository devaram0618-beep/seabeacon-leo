# SeaBeacon-LEO

**GitHub Repository:** https://github.com/devaram0618-beep/seabeacon-leo

Pragyan / Ingenium'27 — **PS-03: LEO Satellite-Based Maritime Search and Rescue System**.

A bench-scale search-and-rescue chain: an ESP32 + Ra-02 (SX1278) beacon at **433.92 MHz** that doubles as a hardware-in-the-loop (HIL) Doppler emulator, a receiver node reporting SX1278 FEI / RSSI / SNR / payload over USB serial, a **BLIND** Levenberg-Marquardt Doppler solver (returning A/B mirror candidates and full anisotropic 2×2 covariance), an EKF tracker with velocity bias state, a published-coefficient leeway ensemble producing 50/90/95% search-area polygons, an alert layer, FastAPI + SQLite + WebSocket server, and an offline React + Leaflet operations dashboard.

> **Honesty & Safety**
> - **Never transmit without a 17.3 cm wire or spring antenna attached to the Ra-02.**
> - **Do not transmit on 406 MHz.** Transmit frequency is strictly restricted to `433.05–434.79 MHz` (≤ 10 mW ERP, ≤ 10% duty cycle; G.S.R. 347(E) conformance to be verified for a self-built prototype).
> - **What is real / emulated / synthetic:** Radio link, crystals, FEI/RSSI/SNR, CRC decoding, and outdoor GNSS are real (in `REAL`/`HIL` modes); LEO satellite Doppler is **EMULATED** via `RegFrf` stepping at constant power (no link-budget emulation); the ocean drift demo is **SYNTHETIC** (with Open-Meteo CC BY 4.0 support + offline cache/synthetic fallback). **No machine learning is used.**
> - No physical hardware measurements exist yet. All unmeasured numbers carry explicit labels (`VIRTUAL`, `REPLAY`, `SIMULATED`, `TARGET`, `ASSUMPTION`, `MEASURE-ME`).

## Quick Start (< 10 minutes software setup)

### Python Environment
```bash
pip install -e ".[dev]"
python -m seabeacon selftest
python -m pytest -q
python -m ruff check src tests tools/bench tools/build_leeway_json.py tools/find_passes.py
```

### Offline Dashboard Build
```bash
cd web
npm install        # Windows PowerShell: npm.cmd install
npm run build      # Windows PowerShell: npm.cmd run build
```

### Run End-to-End VIRTUAL Mode & Open Dashboard
```bash
python -m seabeacon virtual --seed 42 --serve
# Open http://127.0.0.1:8000
```

### CLI Commands
| Command | Purpose |
|---|---|
| `python -m seabeacon selftest` | Validate config, check TLE/leeway JSON, print library versions |
| `python -m seabeacon find-passes --lat 13 --lon 82` | List visible LEO passes using `config/tle/default.tle` (NOAA-20) |
| `python -m seabeacon virtual [--seed N] [--gnss-denied] [--accelerated] [--serve]` | Full software chain (hidden truth → virtual radio → blind solver → EKF → ensemble → evaluator) |
| `python -m seabeacon replay <source_run_id>` | Deterministic replay of recorded `serial.jsonl` |
| `python -m seabeacon hil [--gnss-denied]` | Live HIL Doppler-injection pass on connected ESP32 nodes |
| `python -m seabeacon real` | Live REAL mode listening for outdoor GNSS AUTO frames |
| `python -m seabeacon evaluate <run_id>` | Post-run evaluation against private `data/truth/<run_id>.json` |
| `python -m seabeacon calibrate` | Propose `c_ls` covariance inflation patch from completed runs (never overwrites config) |
| `python -m seabeacon serve [--run-id ID] [--port 8000]` | Launch FastAPI API + WebSocket + built offline dashboard |

### Bench Tools (Week-1 Hardware Gate)
```bash
python tools/bench/analyze.py --virtual --out-dir data/runs/bench_virtual
python tools/bench/sdr_cw_monitor.py --virtual
```
*(Pass without `--virtual` once ESP32 nodes and optional `pyrtlsdr` + RTL-SDR are attached.)*

### Published Data Provenance
- **TLE (`config/tle/default.tle`)**: NOAA 20 (JPSS-1, NORAD 43013), epoch `2026-12-30T02:12:17Z`, source `tle.ivanstanojevic.me/api/tle/43013`.
- **Leeway coefficients (`config/leeway_classes.json`)**: 85 published classes built by `tools/build_leeway_json.py` from OpenDrift `OBJECTPROP.DAT` (USCG Allen & Plourde 1999; Allen 2005; Breivik et al. 2012; GPL-2.0 table provenance). Default alias: `fishing_vessel_default -> FISHING-VESSEL-1`.
- **Offline coastline (`web/src/data/coastline.json`)**: Natural Earth 50m land polygons (public domain), clipped to Indian Ocean / Bay of Bengal.

## Hardware & Firmware Status
- **Final hardware BOM (~INR 2,150–3,400 est., exact table sum ₹2,152–3,411, unverified):** 2× ESP32 DevKit, 2× Ra-02 (SX1278 433 MHz), 1× NEO-6M, wire antennas, USB power bank, borrowed RTL-SDR, laptop. See [docs/HARDWARE.md](docs/HARDWARE.md).
- **Firmware (`firmware/beacon/`, `firmware/receiver/`)**: Hardened starters (added UTC civil-date conversion, 433.05–434.79 MHz bounds, receiver `SPI.begin`, ESP32 task watchdog). **Untested on physical hardware** — compile with PlatformIO when hardware arrives.
- **Host C++ frame test (`firmware/tools/frame_host_test.cpp`)**: Ready to compile via `make cpp-check` on a machine with `g++`.

## Documentation Map
- [ANTIGRAVITY_SPEC.md](ANTIGRAVITY_SPEC.md) — Master specification
- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) — Architecture & module list
- [docs/PROTOCOLS.md](docs/PROTOCOLS.md) — Frame format, serial protocol, HIL planner
- [docs/HARDWARE.md](docs/HARDWARE.md) — BOM, pinout, RF safety, bring-up
- [docs/TEST_PLAN.md](docs/TEST_PLAN.md) — Week-1 hardware gate T1–T4 & software tests
- [docs/PLAN.md](docs/PLAN.md) — Q0 audit plan & module status
- [docs/open_questions.md](docs/open_questions.md) — Contradictions, assumptions & hardware gaps
- [docs/CHANGELOG.md](docs/CHANGELOG.md) — Phase changelog & verified versions
- [docs/DEMO_SCRIPT.md](docs/DEMO_SCRIPT.md) — 15-minute final demonstration script
- [docs/ROUND1_ABSTRACT.md](docs/ROUND1_ABSTRACT.md) — Ready-to-submit Round 1 abstract (honesty labels intact)

## Security
- API binds `127.0.0.1:8000` by default.
- Control routes (`POST /api/v1/run/start`, `stop`, `ack`) require `X-API-Key` (env `SEABEACON_API_KEY` or git-ignored `config/local.yaml`, constant-time compare).
- Truth logs live strictly in `data/truth/<run_id>.json`, never in SQLite, never imported by solver/tracker, and never served while a run is active.

## License & Attribution
See [LICENSE](LICENSE) for full details. In summary, `config/OBJECTPROP.DAT` and derived `config/leeway_classes.json` retain upstream **GPL-2.0** provenance (OpenDrift / USCG Allen & Plourde 1999; Allen 2005; Breivik et al. 2012), `web/src/data/coastline.json` is Natural Earth 50m (public domain), and optional online weather/current fetches use Open-Meteo (CC BY 4.0). Team TESTBENCHERS code is currently shared for hackathon review (final license selection pending).
