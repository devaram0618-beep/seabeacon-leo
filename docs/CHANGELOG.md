# CHANGELOG — SeaBeacon-LEO

All notable changes recorded per Master Instruction rule 7.

## [0.1.0] — 2026-12-30 (Full Software Stack & Firmware Hardening Complete; Hardware Pending)

### Added
- **Q0 Audit**: `docs/PLAN.md`, `docs/open_questions.md`; fetched current NOAA-20 (JPSS-1, NORAD 43013) TLE dated `2026-12-30T02:12:17Z` into `config/tle/default.tle`; downloaded real OpenDrift `OBJECTPROP.DAT` (85 published classes) into `config/OBJECTPROP.DAT`.
- **Q1 Foundations**: `src/seabeacon/common/{config,logging,time,geo,types}.py`, `src/seabeacon/__main__.py`, full 1,000-vector encode/decode/re-encode test (`tests/unit/test_vectors.py`), `tests/unit/test_common.py`, updated `Makefile`.
- **Q2 Orbit, Blind Solver, Virtual Radio**: `src/seabeacon/orbit/{sgp4_wrap,pass_geometry}.py`, `tools/find_passes.py`, `src/seabeacon/est/doppler_ls.py`, `src/seabeacon/scenario/virtual_radio.py`, `tests/unit/test_orbit_solver.py`.
- **Q3 Serial Hub & Observations**: `src/seabeacon/io/serial_hub.py`, `src/seabeacon/rf/observations.py`.
- **Q4 HIL Controller & Blindness**: `src/seabeacon/scenario/hil.py` (error-diffusion train planner, exact Semtech LoRa airtime, duty-cycle gate, private truth log), `tests/unit/test_blindness.py`, `tests/unit/test_hil_obs_hub.py`.
- **Q5 Bench Tools & Firmware Hardening**: `tools/bench/{t1_commanded_vs_fei,t2_noise_per_sf,t3_drift_30min,t4_drift_rate,sdr_cw_monitor,analyze}.py`, `firmware/tools/frame_host_test.cpp`, `tests/unit/test_bench.py`. Hardened `firmware/beacon/src/main.cpp` (UTC civil-date conversion, 433.05–434.79 MHz bounds, watchdog) and `firmware/receiver/src/main.cpp` (added missing `SPI.begin(...)`, frequency bounds, watchdog).
- **Q6 Drift Stack**: `tools/build_leeway_json.py`, generated `config/leeway_classes.json` (85 published classes, `fishing_vessel_default -> FISHING-VESSEL-1`), `src/seabeacon/drift/{env_service,leeway,areas,ensemble}.py`, `src/seabeacon/est/{ekf,consistency}.py`, `src/seabeacon/scenario/ocean.py`, `tests/unit/test_drift_ekf.py`.
- **Q7 API, Alerts, Offline Dashboard**: `src/seabeacon/rescue/alerts.py`, `src/seabeacon/api/{db,schemas,app}.py`, `web/` (Vite + React + TypeScript + Leaflet + bundled Natural Earth 50m coastline GeoJSON — zero CDN).
- **Q8 Orchestrator, Evaluator, Calibration, Demo**: `src/seabeacon/orchestrator.py`, full `src/seabeacon/cli.py`, `src/seabeacon/eval/{evaluator,calibrate}.py`, `tests/integration/test_api_replay.py`, `docs/DEMO_SCRIPT.md`, `docs/ROUND1_ABSTRACT.md`, live offline dashboard screenshot in `docs/`.

### Verified Library Versions
- Python `3.12.10`, Node `v24.19.0`, `npm` `11.17.0`
- `numpy 2.4.6`, `scipy 1.17.1`, `sgp4 2.27`, `pyproj 3.8.0`, `pyserial 3.5`, `pyyaml 6.0.3`, `pydantic 2.9.0`, `fastapi 0.115.0`, `uvicorn 0.30.0`, `httpx 0.27.0`, `shapely 2.2.0`, `contourpy 1.3.3`, `psutil 7.2.2`, `matplotlib 3.11.1`, `pytest 9.1.1`, `hypothesis 6.179.0`, `ruff 0.17.8`
- Optional / absent in this environment: `pyrtlsdr`, `g++`, `make`, `platformio`, physical ESP32 / Ra-02 / NEO-6M / RTL-SDR hardware.

### Known Unverified Items
- Hardware compilation and execution of `firmware/beacon` and `firmware/receiver` (PlatformIO).
- Host C++ execution of `firmware/tools/frame_host_test.cpp` (`g++` not installed in this environment).
- Bench tests T1–T4 on physical hardware and ≥20 real-time HIL passes for covariance calibration (`c_ls`).
- Regulatory conformance (G.S.R. 347(E), 9 May 2022) for a self-built prototype.

### Fixes Found During Verification
- **Train-midpoint timing bias (`hil.py`)**: Initial `demo_virtual_seed42` showed `2,655 m` along-track error and `8.7 m` cross-track error (`~0.38 s × 7 km/s`), revealing that epoch Doppler was evaluated at the train start `t_cur` rather than the train midpoint matching `mean(packet_times)`. Fixed by evaluating Doppler at `t_cur + 0.5 * (K - 1) * (air_s + guard_s)`. Post-fix: `demo_virtual_seed42` dropped to `854.8 m` (`along -676 m`, `cross +523 m`, `NEES raw 6.24`, 95% ellipse covered truth); `demo_gnss_denied` = `1,124.7 m` (0 GNSS fixes, 95% ellipse covered truth); `demo_replay_seed42` matched `demo_virtual_seed42` identically.
- **Replay label propagation (`evaluator.py`, `orchestrator.py`)**: Passed `eval_run_id` and `eval_label="REPLAY"` so replay reports are labelled `[REPLAY]` instead of echoing the source run label.
- **Open-Meteo URL check (`test_drift_ekf.py`)**: Matched `/forecast` path instead of `"forecast"` substring (which matched `forecast_days` query param on the marine URL).
- **NumPy scalar/array broadcasting (`common/geo.py`)**: Used `np.broadcast_arrays` before `np.stack` in `geodetic_to_ecef` and `enu_to_latlon`; guarded division-by-zero warning at poles.
- **SerialHub explicit port resolution (`io/serial_hub.py`)**: Skipped `list_ports.comports()` when explicit ports are given and guarded closed stderr streams in `common/logging.py`.
