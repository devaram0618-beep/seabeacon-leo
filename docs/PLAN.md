# SeaBeacon-LEO Execution Plan (Q0 Audit & End-to-End Delivery)

## System Summary (20 lines)
SeaBeacon-LEO (Pragyan / Ingenium'27, PS-03) is a bench-scale, GNSS-optional maritime search-and-rescue chain.
The beacon node (ESP32 + Ra-02 SX1278 at 433.92 MHz + NEO-6M GNSS) transmits 22-byte CRC-16-protected LoRa frames.
In HIL mode the beacon emulates LEO orbit Doppler ONLY by stepping RegFrf (61.035 Hz step) at constant power (+8 dBm default).
Sub-step weighting via packet trains (default K=4, 12 s epoch interval, <=10% duty cycle) mitigates 61 Hz quantisation bias.
The receiver node (ESP32 + Ra-02) emits JSON lines with FEI, RSSI, SNR, and hex payload over USB serial.
A borrowed RTL-SDR in CW mode provides an independent carrier/drift check (not in the live positioning path).
The host serial hub (M3) timestamps lines with host monotonic time, reconnects automatically, and calibrates latency via SYNC.
The observation builder (M4) verifies CRC-16, groups trains by `(seq - train_idx) mod 65536`, and computes epoch mean and sigma.
Orbit utilities (M5) propagate TLEs via SGP4 (with labelled circular-orbit fallback), convert TEME to ECEF, and find passes.
The scenario controller (M6) computes hidden-truth Doppler schedules, enforces duty cycle, logs private truth, and runs VIRTUAL radio.
The blind Doppler solver (M7) receives ONLY FreqObs, TLE, nominal carrier, and time; it solves [lat, lon, bias, drift] via LM.
When no prior exists, M7 returns both A/B mirror candidates and full anisotropic 2x2 covariance scaled by c_ls.
Blindness is enforced by process/module separation and `tests/unit/test_blindness.py` (no scenario/truth imports or arguments).
Environment service (M8) queries Open-Meteo wind (FROM) and marine current (TO) with `wind_speed_unit=ms`, cache, and synthetic fallback.
Leeway model (M9) uses published OpenDrift `OBJECTPROP.DAT` coefficients (USCG Allen & Plourde 1999 / Allen 2005); zero invented values.
The EKF tracker (M10) fuses GNSS and Doppler fixes using full 2x2 R, Joseph form, chi2 gating, and velocity-bias states [E, N, bE, bN].
The ensemble forecaster (M11) integrates 500 particles (RK4, 4%/h sign flips) to KDE 50/90/95% GeoJSON polygons at 1/3/6/12/24 h.
Rescue alerts (M12), FastAPI/SQLite/WS server (M13), and offline React+Leaflet dashboard (M14) present live state with mode/source badges.
Evaluator (M16), bench tools (M18), CLI orchestrator (M17), and covariance calibration run end-to-end across VIRTUAL/REPLAY/HIL/REAL.
All unmeasured values carry explicit HONESTY labels (SIMULATED / VIRTUAL / ASSUMPTION / TARGET / MEASURE-ME); hardware validation awaits parts.

## Module Status at Q0 Audit
| ID | Module | Path | Initial Status | Target Phase |
|---|---|---|---|---|
| M1 | Beacon firmware | `firmware/beacon/` | Starter (untested; UTC TODO, freq bounds, watchdog, WDT) | Q5/hardening |
| M2 | Receiver firmware | `firmware/receiver/` | Starter (untested; TXACK stub, SPI.begin missing!) | Q5/hardening |
| M3 | Serial hub | `src/seabeacon/io/serial_hub.py` | Missing | Q3 |
| M4 | Observation builder | `src/seabeacon/rf/observations.py` | Missing (`frame.py` DONE & tested) | Q3 |
| M5 | Orbit and passes | `src/seabeacon/orbit/` | Missing | Q2 |
| M6 | Scenario controller & virtual radio | `src/seabeacon/scenario/hil.py`, `virtual_radio.py` | Missing | Q2/Q4 |
| M7 | Blind Doppler solver | `src/seabeacon/est/doppler_ls.py` | Missing | Q2 |
| M8 | Environment service | `src/seabeacon/drift/env_service.py` | Missing | Q6 |
| M9 | Leeway model | `src/seabeacon/drift/leeway.py` | Missing (`OBJECTPROP.DAT` fetched!) | Q6 |
| M10 | EKF tracker & consistency | `src/seabeacon/est/ekf.py`, `consistency.py` | Missing | Q6 |
| M11 | Ensemble & search areas | `src/seabeacon/drift/ensemble.py`, `areas.py` | Missing | Q6 |
| M12 | Rescue interface | `src/seabeacon/rescue/` | Missing | Q7 |
| M13 | API server & DB | `src/seabeacon/api/` | Missing | Q7 |
| M14 | Dashboard | `web/` | Missing | Q7 |
| M15 | Synthetic ocean scenario | `src/seabeacon/scenario/ocean.py` | Missing | Q6 |
| M16 | Evaluator & calibration | `src/seabeacon/eval/` | Missing | Q8 |
| M17 | CLI & orchestrator | `src/seabeacon/cli.py` | Missing | Q1/Q8 |
| M18 | Bench tools T1-T4 & SDR monitor | `tools/bench/` | Missing | Q5 |

## Environment Findings at Q0
- Python 3.12.10 (`pip install -e .[dev]` succeeded cleanly)
- Node v24.19.0 / npm.cmd 11.17.0
- Unavailable tools: `g++`/`gcc`, `make`, `platformio`/`pio`, `pyrtlsdr`, ESP32/Ra-02/NEO-6M/RTL-SDR hardware (documented honestly as gaps; firmware host C++ test file `firmware/tools/frame_host_test.cpp` will be authored, and Python verification will run directly)
- Existing tests: 6/6 passing (`tests/unit/test_frame.py`, `tests/unit/test_vectors.py`)

## Risks & Execution Order
1. **Q1 Foundations**: `common/{config,logging,time,geo,types}.py`, full 1,000-vector round-trip test, `cli.py` skeleton, `Makefile`.
2. **Q2 Orbit, Blind Solver, Virtual Radio**: `orbit/{sgp4_wrap,pass_geometry}.py`, `tools/find_passes.py`, `est/doppler_ls.py`, `scenario/virtual_radio.py`, verify against `tools/reference_sims/sim_doppler_results.json`.
3. **Q3 Serial Hub & Observations**: `io/serial_hub.py`, `rf/observations.py`, fake serial pair + unplug/replug tests.
4. **Q4 HIL Controller & Blindness**: `scenario/hil.py`, train planner + duty-cycle enforcement, `tests/unit/test_blindness.py`.
5. **Q5 Bench Tools & Firmware Hardening**: `tools/bench/{t1_commanded_vs_fei,t2_noise_per_sf,t3_drift_30min,t4_drift_rate,sdr_cw_monitor,analyze}.py`, run all against virtual radio; harden `firmware/beacon` & `firmware/receiver` (UTC conversion, frequency bounds check, `SPI.begin` on receiver, watchdog timer) + `firmware/tools/frame_host_test.cpp`.
6. **Q6 Drift Stack**: `tools/build_leeway_json.py` (from downloaded OpenDrift `OBJECTPROP.DAT`), `drift/{env_service,leeway,ensemble,areas}.py`, `est/{ekf,consistency}.py`, `scenario/ocean.py`; verify against `sim_drift_results.json` & NEES in `[1.5, 2.6]`.
7. **Q7 API, DB, Alerts, Offline Dashboard**: `api/{db,app,schemas}.py`, `rescue/alerts.py`, `web/` (Vite + React + TypeScript + Leaflet + bundled Natural Earth / offline Bay of Bengal & Indian Ocean coastline GeoJSON — zero CDN!).
8. **Q8 Integration, Evaluator, Calibration, Demo**: full `cli.py` orchestration (`selftest`, `virtual`, `hil`, `real`, `replay`, `evaluate`, `find-passes`, `calibrate`), `eval/`, `docs/DEMO_SCRIPT.md`, dashboard screenshot saved to `docs/`, honesty page, CHANGELOG, updated README.
9. **Round 1 Submission Readiness**: create `docs/ROUND1_ABSTRACT.md` (no fabricated hardware values, clean SIMULATED labels) and verify all deliverables & tests.
