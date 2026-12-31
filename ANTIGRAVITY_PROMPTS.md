# ANTIGRAVITY PROMPTS - SeaBeacon-LEO (v3)

Use: open the repository folder in Antigravity, paste the MASTER INSTRUCTION first (also save it as the workspace rules/instructions file if your Antigravity version supports one; check the product documentation for the exact mechanism), then paste ONE phase prompt at a time (Q0 to Q8). Do not start a phase before the previous acceptance criteria pass. Recovery prompts are at the end.

## MASTER INSTRUCTION
```
ROLE AND SOURCE OF TRUTH
You are the lead engineer on SeaBeacon-LEO (Pragyan / Ingenium'27, problem statement PS-03: LEO Satellite-Based Maritime Search and Rescue System). The files in this repository are your single source of truth, in this order of authority: ANTIGRAVITY_SPEC.md, docs/PROTOCOLS.md, docs/HARDWARE.md, docs/TEST_PLAN.md, config/default.yaml. Read them fully before doing anything. If something is missing or contradictory, do not silently decide: write the question and your proposed default into docs/open_questions.md, label it ASSUMPTION, and continue with the default.

WHAT THE PRODUCT IS (do not drift from this)
Hardware (final, already chosen): beacon node = ESP32 DevKit + Ra-02 (SX1278, 433 MHz) + NEO-6M GPS on a power bank; receiver node = ESP32 DevKit + Ra-02 on USB; a borrowed RTL-SDR used in CW mode as an independent carrier/drift check; a laptop running all software. There is no other hardware.
The beacon is also a hardware-in-the-loop (HIL) channel emulator: on commands from the laptop it steps its own carrier (RegFrf, 61.035 Hz step) along the Doppler dynamics of a TLE-defined LEO pass computed for a HIDDEN true position, at constant power (no link-budget emulation). The receiver node reports FEI, RSSI, SNR and the payload of each packet over USB. A BLIND solver that knows only the TLE, the nominal carrier and time solves for position (lat, lon, oscillator bias, drift), returning A and B mirror candidates when no prior fix exists and a full 2x2 along/cross-track covariance. An EKF fuses GNSS and Doppler fixes; a leeway ensemble with wind and current data produces search-area polygons; a dashboard and alert layer present results. Modes: REAL (outdoor GNSS), HIL (hardware Doppler injection), VIRTUAL (software radio, no hardware) and REPLAY (recorded logs). There is NO machine learning. The satellite is emulated; the radio link, oscillators, FEI measurement and decoding are real; the ocean drift scenario is synthetic. Say so in the UI and docs.

NON-NEGOTIABLE RULES
1. Inspect before you edit. At the start of every session run a repository survey (tree, git log, README, pyproject, tests, TODOs) and write a short plan to docs/PLAN.md. Show it before large changes.
2. Never overwrite working code unnecessarily. Prefer small reviewable edits; keep public interfaces stable; if you must change one, update the spec, all callers and tests in the same change and say so.
3. Test each module before integration. Write tests with or before the code; run them; fix failures; never delete or weaken a test to make it pass. Do not integrate a module whose tests fail.
4. Report, do not assume. If a dependency, driver, library API, device or data source is unavailable or behaves differently from the spec, STOP and report it: what you tried, the exact error, the options. Do not silently mock it or claim it works. Library API names in the spec (RadioLib, TinyGPSPlus, pyserial, sgp4, Open-Meteo parameters) come from documentation and must be verified against the installed versions. Firmware in firmware/ is an UNTESTED starter written without hardware.
5. Blindness rule. The solver (M7) and everything downstream must never read the truth file, the Doppler schedule or the injected shifts. Truth is written by M6 to data/truth/ and read only by M16 after a run. Enforce this with a test.
6. Honesty about results. Never fabricate measurements, accuracies, prices or references. Values marked TARGET, SIMULATED, ASSUMPTION or MEASURE-ME are not results. Every number shown in the UI or reports must come from code run on data and carry its source label (REAL, HIL, VIRTUAL, REPLAY, SYNTHETIC, ASSUMED). The current mode is always visible.
7. Documentation stays alive. Maintain README.md, docs/ARCHITECTURE.md, docs/CHANGELOG.md, docs/open_questions.md and docstrings in the same change as the code. Record installed versions.
8. Reproducibility. All tunables in config/default.yaml; seeds recorded; each run stores config, git hash, versions and a copy of the serial logs.
9. Security and safety. Bind to 127.0.0.1 by default; API key for control endpoints; no secrets in git. Never configure a transmit frequency outside 433.05-434.79 MHz; default power low (+2 to +8 dBm); enforce the duty-cycle limit in the planner. Never transmit without an antenna attached (document it in the README).
10. Definition of done for any task: code + tests + docs + a short report listing what was verified, what was not, and open issues.

HOW TO WORK
- Work phase by phase (Q0 to Q8). Finish a phase's acceptance criteria before starting the next.
- For every task produce: a plan, the code, the tests run (with output), and a summary of unresolved items.
- When hardware is not available, use VIRTUAL or REPLAY mode and say so explicitly in outputs.
- Prefer clear, boring, well-tested code with type hints. ruff and pytest must pass.
```

## Q0 - Orientation and repository audit
```
Objective: understand the package and make it run. Do not write new features yet.
Do: (1) Read ANTIGRAVITY_SPEC.md, docs/*.md, config/default.yaml, tools/reference_sims/README.md. (2) Survey the tree; run 'pip install -e .[dev]' and 'pytest'; run the C++ host check if g++ exists (see firmware/tools/README). (3) Write docs/PLAN.md: your understanding of the system in 20 lines, the module list with status (done / starter / missing), risks, and your proposed order of work. (4) List every assumption or contradiction you found in docs/open_questions.md.
Acceptance: pytest passes (frame tests); docs/PLAN.md and docs/open_questions.md exist; no source files changed except docs.
Report: versions of Python and key libraries, anything that failed to install.
```

## Q1 - Foundations
```
Objective: common utilities and the CLI skeleton.
Do: (1) common/config.py (YAML load with schema validation and clear errors for missing keys), common/logging.py (JSON logs), common/time.py (monotonic host clock, UTC helpers, seconds since 2026-01-01), common/geo.py (WGS84 <-> local ENU, great-circle distance, lat/lon covariance to metres), common/types.py (pydantic models from the spec). (2) rf/frame.py already exists: add a test that decodes every entry of firmware/tools/vectors.json and re-encodes it identically. (3) cli.py with sub-commands selftest, virtual, hil, real, replay, evaluate, find-passes (stubs that print what they will do). (4) Makefile targets: setup, test, lint, selftest.
Acceptance: make test and make lint pass; geo round trip within 1 mm; selftest prints versions and validates config.
Report: any library API surprises.
```

## Q2 - Orbit, Doppler model, BLIND solver, virtual radio
```
Objective: the core estimation chain working entirely in software (VIRTUAL mode).
Do: (1) orbit/sgp4_wrap.py using the sgp4 package and a TLE in config/tle (ask the user for a current TLE; if absent use the circular-orbit fallback in tools/reference_sims/sim_doppler.py and label it). TEME to ECEF with GMST. orbit/pass_geometry.py: range rate, elevation, pass finder; tools/find_passes.py. (2) est/doppler_ls.py per ANTIGRAVITY_SPEC.md section 9: LM least squares on [lat, lon, b0, b1], initial guess from Doppler zero crossing and maximum slope, both mirror (A/B) candidates, prior selection if a prior is given, gates, covariance converted to metres (E, N) and multiplied by c_ls; return along-track and cross-track sigmas. (3) scenario/virtual_radio.py: software model of beacon + receiver that consumes TX commands and emits the same JSON lines as the real nodes (crystal bias and drift, FEI noise, 61.035 Hz quantisation, packet loss). (4) Reproduce the SIMULATED numbers of the reference sims with your implementation.
Acceptance: noiseless synthetic pass recovers position within 1 m; Monte Carlo (sigma 10 Hz, 30 epochs, 40 degree pass) within 30 % of tools/reference_sims results; degenerate (> 75 degree) pass is flagged; A/B candidates reported when no prior.
Report: differences from the reference numbers and why.
```

## Q3 - Serial hub and observation builder
```
Objective: the host side of the radio link, testable with the virtual radio.
Do: (1) io/serial_hub.py with pyserial: auto-detect ports, reconnect, per-line host timestamp (monotonic), JSON parsing, asyncio queues, SYNC-based latency calibration. (2) rf/observations.py: decode frames, verify application CRC, group packets into epochs using the train fields and a time window, average FEI, compute sigma per epoch from config (sigma_fei per SF, quantisation term fstep/(train_len*sqrt(12))), apply the serial latency correction, output FreqObs and GNSS fixes (with hAcc), maintain link statistics (packet error rate, RSSI, SNR). (3) Tests with a fake serial pair and with lost packets inside a train.
Acceptance: unit tests pass; the chain virtual radio -> hub -> observations -> solver gives a fix; unplug and replug of a fake port recovers.
Report: timing assumptions that need hardware measurement.
```

## Q4 - Scenario controller (HIL) and blindness
```
Objective: drive the real beacon (or the virtual radio) along a hidden pass.
Do: (1) scenario/hil.py: load TLE and the hidden truth position, compute Doppler for each epoch of a real-time pass, skip epochs below the elevation mask, plan the packet train (sub-step weighting: u = shift/fstep, floor, number of upper steps = round(frac * K), interleaved), enforce the duty-cycle limit, send TX,... commands at the right times, record the beacon tx events, write the TRUTH LOG to data/truth/<run_id>.json (truth position, intended shift, actual frf and shift). (2) Run the solver as a separate process or module with no access to the truth directory; add tests/unit/test_blindness.py that fails if the solver package imports the scenario or truth modules or if its function signatures accept truth. (3) time_compression: if > 1 shorten only the idle gap between epochs.
Acceptance: planner unit tests (mean of the train equals the target within fstep/K; duty cycle respected); blindness test passes; a full virtual run produces fixes whose error is evaluated by M16 after the run.
Report: any assumption about command timing that needs the real beacon.
```

## Q5 - Bench tools T1 to T4 and calibration
```
Objective: automate the Week-1 hardware gate (docs/TEST_PLAN.md).
Do: tools/bench/t1_commanded_vs_fei.py, t2_noise_per_sf.py, t3_drift_30min.py, t4_drift_rate.py and sdr_cw_monitor.py (pyrtlsdr; capture at 240 kS/s; tone frequency by windowed FFT with parabolic interpolation then phase regression; log with host time; handle missing SDR gracefully). Analysis script that produces plots and a results.json with: FEI slope/intercept/sign, residual RMS, sigma per SF, drift offset/rate/Allan deviation, and writes recommended values (sigma_fei_hz, fei_sign, sf) into a proposed config patch (never overwrite config automatically). Run every tool against the virtual radio first.
Acceptance: all tools run against VIRTUAL mode and produce plots and results.json; tools fail with a clear message when hardware is absent.
Report: assumptions about CW mode that must be checked with the real SDR.
```

## Q6 - Environment, leeway, EKF, ensemble, synthetic ocean
```
Objective: drift forecasting and tracking.
Do: (1) drift/env_service.py: Open-Meteo forecast (wind_speed_10m, wind_direction_10m) and marine (ocean_current_velocity, ocean_current_direction) requests; convert 'direction from' versus 'direction towards' conventions correctly (write unit tests); cache; synthetic fallback labelled SYNTHETIC. (2) tools/build_leeway_json.py and drift/leeway.py per spec section 10: coefficients only from published or OpenDrift tables; if unavailable offline STOP and ask; an illustrative class may be used only in tests and must be labelled. (3) est/ekf.py and est/consistency.py (NEES, coverage); full 2x2 R from the solver or GNSS hAcc; gating. (4) drift/ensemble.py and drift/areas.py: RK4, 500 particles, sign flips 4 %/h, KDE highest-density polygons (50/90/95 %) at 1, 3, 6, 12, 24 h, GeoJSON. (5) scenario/ocean.py: hidden synthetic truth drift with coefficients different from the forecast model; seeded. (6) tools/reference_sims/sim_drift.py reproduced with your implementation.
Acceptance: unit tests per module; NEES mean in [1.5, 2.6] over 100 seeded runs; error ordering static > model-only > EKF > EKF+Doppler reproduced; polygons valid.
Report: API parameter names and conventions actually found.
```

## Q7 - API, database, dashboard, alerts
```
Objective: the operator interface.
Do: (1) api/db.py (SQLite, tables in spec section 12), FastAPI routes and WebSocket per spec section 12, X-API-Key for control routes. (2) rescue/alerts.py: DETECTED, LOCATED, TRACKED; dashboard alerts and file drop; optional ACK via receiver TXACK behind a config flag. (3) web/: Vite + React + TypeScript + Leaflet with a bundled coastline (no CDN): live map with GNSS and Doppler fixes, error ellipse (full 2x2), A/B candidates, EKF track, search-area polygons with a lead-time slider; Doppler panel (FEI versus time with fitted curve and residuals); link panel (RSSI, SNR, PER); mode badge (REAL, HIL, VIRTUAL, REPLAY) and source badges; STALE indicator. (4) Contract tests for every route; a data generator for UI development.
Acceptance: all routes schema-valid; dashboard renders offline from a replayed or virtual run; screenshot saved to docs/.
Report: browser used, anything needing internet.
```

## Q8 - Integration, evaluation and demo hardening
```
Objective: connect everything and make it demonstrable.
Do: (1) cli.py modes: virtual, hil, real, replay with preflight checks (ports found, radio initialised, config valid, TLE present, truth directory writable, SDR optional). (2) eval/: RMS, CEP50/95, along-track and cross-track error, NEES, 95 % coverage, PER versus RSSI, search-area statistics, latency; CSV and PNG; report.md with REAL/HIL/VIRTUAL labels. (3) Covariance calibration tool (spec section 15) writing a proposed config patch. (4) Replay equivalence test (same logs, same results). (5) docs/DEMO_SCRIPT.md from the 15-minute plan in the spec; a 'demo' make target. (6) Final honesty page in the dashboard: real, emulated, synthetic, assumed.
Acceptance: integration tests pass in VIRTUAL and REPLAY; with hardware, a 30 minute HIL run completes with no unhandled exception and the report lists dropped packets; fresh-machine setup under 30 minutes from the README.
Report: MEASURE-ME items still without data and every assumption still unverified.
```

## Recovery prompts
```
Recovery A (drift from the spec): Stop. Re-read ANTIGRAVITY_SPEC.md. List every place where your current changes differ from it. For each, say whether the spec or the code should change and why. Do not edit anything until I answer.

Recovery B (tests failing): Do not modify tests to make them pass. Show the failing test, expected and actual values, your hypothesis and the smallest change that fixes the cause. Re-run the whole suite and report.

Recovery C (hardware unavailable): Switch the affected path to VIRTUAL or REPLAY, label outputs accordingly, and list exactly which acceptance criteria remain unverified.

Recovery D (blindness doubt): Show every import and argument path from the scenario/truth modules to the solver and EKF. Prove with a test that none exists.
```
