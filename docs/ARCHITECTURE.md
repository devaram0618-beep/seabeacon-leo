# ARCHITECTURE

```
BEACON NODE (ESP32 + Ra-02 + NEO-6M, power bank) --433.92 MHz LoRa--> RECEIVER NODE (ESP32 + Ra-02, USB)
        ^ USB: TX,... commands                                    | USB: JSON rx lines (FEI, RSSI, SNR, hex)
        |                                                          v
  M6 scenario controller (hidden truth + TLE)               M3 serial hub -> M4 observation builder -> FreqObs
        | truth log (private, read only by M16)                         |
        +---------------------------------------------------------------v
                                                          M7 BLIND Doppler solver (TLE + nominal carrier + time)
                                                                   |  fix + 2x2 covariance (+A/B)
   GNSS fix from frame ------------------------------------------>  M10 EKF -> M11 ensemble (M8 env, M9 leeway)
                                                                   |
                                                          M13 API -> M14 dashboard, M12 alerts, M16 evaluator
Borrowed RTL-SDR: tools/bench/sdr_cw_monitor.py (independent carrier/drift check; not in the live data path)
```

Modes: REAL (outdoor GNSS, AUTO beacon), HIL (hardware Doppler injection), VIRTUAL (software radio), REPLAY (recorded serial logs).

## Modules
| ID | Name | Path | Purpose | Notes | Tests |
|---|---|---|---|---|---|
| M1 | Beacon firmware | firmware/beacon/ | Frames, GNSS/SIM position, RegFrf stepping, serial commands, AUTO and HIL modes, CW test carrier. | Starter provided; compile, fix API differences, add UTC conversion, add watchdog. | Host test of frame.h against vectors.json; bench T1 to T4. |
| M2 | Receiver firmware | firmware/receiver/ | Receive LoRa packets and print one JSON line each with FEI, RSSI, SNR, hex payload; SYNC command; optional TXACK. | Starter provided; verify getFrequencyError units and sign. | Bench T1; packet-error counts. |
| M3 | Serial hub | src/seabeacon/io/serial_hub.py | Open both ports (auto-detect), reconnect, timestamp each line with host monotonic time, parse JSON, publish events on asyncio queues; SYNC-based latency calibration. | Events from M1/M2; commands to M1. | Fake serial pair; unplug/replug test. |
| M4 | Observation builder | src/seabeacon/rf/observations.py | Decode frames (frame.py), group packets into epochs (train fields + time window), average FEI, build sigma = sqrt(sigma_fei^2/n + sigma_q^2), apply latency correction, output FreqObs and GNSS fixes. | rx events -> FreqObs, GnssFix, link stats (PER, RSSI). | Synthetic streams; loss of packets in a train. |
| M5 | Orbit and passes | src/seabeacon/orbit/ | TLE loading, SGP4 propagation, TEME to ECEF (GMST), range-rate, elevation, pass finder for a given position. | Doppler matches an analytic circular-orbit case. | Unit tests; tools/find_passes.py. |
| M6 | Scenario controller (HIL) and virtual radio | src/seabeacon/scenario/hil.py, virtual_radio.py | Hidden truth position + TLE -> Doppler schedule; quantisation and train planner; real-time TX commands; truth log (private); VIRTUAL mode software radio that emits the same JSON lines. | Writes data/truth/<run>.json; solver never reads it. | Blindness test; duty-cycle planner test. |
| M7 | Blind Doppler solver | src/seabeacon/est/doppler_ls.py | LM least squares on lat, lon, bias, drift; initial guess from zero crossing and slope; A/B candidates; gates; 2x2 covariance in metres times c_ls. | Inputs: FreqObs, TLE, nominal carrier, pass schedule only. | Noiseless exact; Monte Carlo vs reference sims. |
| M8 | Environment service | src/seabeacon/drift/env_service.py | Open-Meteo wind and current (with direction conventions), cache, synthetic fallback, source tag. | u_c, v_c, u_w, v_w at (lat, lon, t). | Mocked HTTP; convention tests. |
| M9 | Leeway model | src/seabeacon/drift/leeway.py | Current + downwind + crosswind leeway; coefficients from JSON. | Velocity vector. | Zero wind, constant wind, sign flips. |
| M10 | EKF tracker | src/seabeacon/est/ekf.py, consistency.py | State [E, N, bE, bN]; GNSS and Doppler fixes with full 2x2 R; gating; NEES and coverage. | TrackState. | NEES in [1.5, 2.6] over 100 seeds. |
| M11 | Ensemble search area | src/seabeacon/drift/ensemble.py, areas.py | 500 particles, RK4, sign flips, KDE highest-density polygons at 1, 3, 6, 12, 24 h, Gaussian ellipse. | Forecast (GeoJSON). | Polygon validity; area grows with uncertainty. |
| M12 | Rescue interface | src/seabeacon/rescue/ | Alert states DETECTED, LOCATED, TRACKED; dashboard alerts, file drop; optional ACK via receiver TXACK. | Alerts. | State transitions. |
| M13 | API server | src/seabeacon/api/ | FastAPI REST and WebSocket, SQLite, schemas. | JSON. | Contract tests. |
| M14 | Dashboard | web/ | React + Vite + Leaflet (offline coastline): live map, Doppler plot, link panel, ellipse, polygons, alerts, mode badge. | REST/WS. | Render from a replayed run. |
| M15 | Synthetic ocean scenario | src/seabeacon/scenario/ocean.py | Truth drift with hidden coefficients that differ from the forecast model; seeded. | Truth track for the drift demonstration. | Seeded repeatability. |
| M16 | Evaluator | src/seabeacon/eval/ | RMS, CEP, along/cross-track error, NEES, coverage, PER versus RSSI, search-area statistics, latency; CSV and plots. | Reads truth after the run. | Metric unit tests. |
| M17 | CLI and orchestrator | src/seabeacon/cli.py | Sub-commands: selftest, virtual, hil, real, replay, evaluate, find-passes. | One command per mode. | CLI smoke tests. |
| M18 | Bench tools | tools/bench/ | t1_commanded_vs_fei.py, t2_noise_per_sf.py, t3_drift_30min.py, t4_drift_rate.py, sdr_cw_monitor.py, analysis plots and a results JSON that updates config. | Hardware logs. | Run on virtual radio first. |
