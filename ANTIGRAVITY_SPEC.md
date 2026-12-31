# ANTIGRAVITY SPEC - SeaBeacon-LEO (final, v3)

This is the master specification. Read it together with docs/PROTOCOLS.md, docs/HARDWARE.md, docs/TEST_PLAN.md and config/default.yaml. Label convention: TARGET (goal), SIMULATED (reference sims), PUBLISHED (cited), MEASURE-ME (needs hardware), ASSUMPTION (decision where documents were silent).

## 1. Overview, scope and honesty
PS-03 asks for a low-cost beacon, a ground payload replica using an SDR or equivalent receiver, position estimation with accuracy and uncertainty, drift prediction using ocean-current and wind data, trajectory estimation with EKF or least squares and a continuously updated search area, and a rescue interface.

SeaBeacon-LEO answers with a bench-scale chain: a beacon that is also a hardware-in-the-loop (HIL) channel emulator, a receiver node that measures the carrier through the SX1278 frequency-error indicator (FEI), a BLIND Doppler solver, an EKF, a leeway ensemble and a dashboard.
- REAL: radio link, crystals, FEI measurement, decoding, GNSS (outdoors). EMULATED: orbit-induced Doppler (carrier stepped by the beacon along a TLE pass for a hidden position). SYNTHETIC: the drifting ocean used for the forecast demonstration.
- Not emulated: link budget (constant transmit power). Not used: machine learning, cloud services (Open-Meteo optional with cache and synthetic fallback), 406 MHz.
- Indoor, bench-scale, 10 mW ERP or less, duty cycle 10 % or less; regulatory conformance to be verified.
- Frequency resolution is not accuracy: the FEI step is 0.131 Hz at 125 kHz, the RegFrf step is 61.035 Hz; accuracy comes from the bench tests T1-T4.

## 2. Final hardware
Beacon node: ESP32 DevKit + Ra-02 + NEO-6M + button + LED, power bank. Receiver node: ESP32 DevKit + Ra-02, USB. Borrowed RTL-SDR (CW check). Laptop. Details, pins and safety: docs/HARDWARE.md.

## 3. Requirements
### Functional
| ID | Requirement |
|---|---|
| FR-01 | Beacon transmits CRC-protected frames (docs/PROTOCOLS.md) in AUTO mode (SOS held, periodic) and HIL mode (on TX commands). |
| FR-02 | Frames carry a GNSS fix when valid (or a SIM fix); otherwise GNSS_OK = 0 and zeroed position. |
| FR-03 | Receiver node reports every packet with FEI, RSSI, SNR and payload as one JSON line. |
| FR-04 | The host builds epoch observations (train averaging, sigma, time tag) from packets. |
| FR-05 | M6 computes Doppler for a hidden position along a TLE pass and drives the beacon in real time, skipping epochs below the elevation mask; it writes a private truth log. |
| FR-06 | The solver is blind (TLE, nominal carrier, time only) and returns lat, lon, bias, drift, 2x2 covariance, along/cross-track sigmas, and A/B candidates when no prior exists. |
| FR-07 | The system reports GNSS and Doppler fixes side by side with uncertainty ellipses and their difference. |
| FR-08 | EKF fuses fixes with full 2x2 R and learns a velocity bias. |
| FR-09 | Wind and current from Open-Meteo with cache and labelled synthetic fallback. |
| FR-10 | Search-area polygons (50/90/95 %) at 1, 3, 6, 12, 24 h, updated with every new fix. |
| FR-11 | Alerts DETECTED, LOCATED, TRACKED on the dashboard and as files; optional ACK through the receiver node. |
| FR-12 | Modes REAL, HIL, VIRTUAL, REPLAY with a permanent badge; VIRTUAL runs the full chain without hardware. |
| FR-13 | Bench tools T1-T4 and the SDR CW monitor produce plots and a results.json and propose (never apply) config changes. |
| FR-14 | Evaluator computes RMS, CEP, along/cross-track error, NEES, coverage, PER versus RSSI, area statistics and latency after a run. |

### Non-functional
- Reproducibility: config, git hash, versions, seeds and serial logs stored per run; REPLAY gives identical results.
- Blindness enforced by tests. Honesty labels on every displayed number. Offline operation except optional weather download.
- Timing: host timestamps good to tens of milliseconds (along-track error about 7 km/s x timing error). Latency from packet to dashboard under 1 s median.
- Security: bind 127.0.0.1, API key for control routes, no secrets in git, TX frequency range check.
- Quality: type hints, ruff clean, pytest, 80 % coverage on est/ and drift/.

## 4. Architecture and data flow
See docs/ARCHITECTURE.md. Data flow per epoch k: M6 computes shift_k from (hidden truth, TLE, t_k) -> TX commands (train of K packets) -> beacon transmits at nominal + shift_i (+ its real crystal error) -> receiver node prints rx JSON (FEI) -> M3 timestamps -> M4 groups and averages -> FreqObs(t, f, sigma) -> M7 solves when at least 4 epochs -> fix + covariance -> M10 -> M11 -> M13/M14. The GNSS position in the frame (or SIM position) gives a separate fix for M10.

## 5. Radio and Doppler injection
Parameters: docs/PROTOCOLS.md. Time: real-time passes for validation; if the 15-minute demo is accelerated later, shorten only the idle gap between epochs (never the intra-packet Doppler rate; keep the limitation that the crystals have less real time to drift). Doppler is emulated only; transmit power stays constant (+8 dBm default, optional step to +2 dBm for an RSSI sensitivity test). Pass schedule: TLE + pass start UTC (known to M6 and M7). Elevation mask 5 degrees: no packets below it. Planner: docs/PROTOCOLS.md section 5. Simulated effect of quantisation (SIMULATED, 40 degree pass, 10 Hz noise): plain 61 Hz rounding gives a systematic error (about 1.5 km mean at 60 epochs); dithering removes bias but adds random error; 4-packet trains reduce the mean error to about 0.4 km. Verify on the bench.

## 6. Modules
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

## 7. Interfaces (pydantic models, all times float seconds)
```python
class Packet:   run_id; t_host: float; beacon_id: int; seq: int; ok: bool; fei_hz: float; rssi: float; snr: float; frame: Frame|None
class FreqObs:  beacon_id: int; epoch_key: int; t_orbit: float; f_hz: float; sigma_hz: float; n_packets: int; train_len: int
class GnssFix:  beacon_id: int; t_utc: float; lat: float; lon: float; hacc_m: float; source: Literal['gnss','sim']
class Fix:      beacon_id: int; t_utc: float; source: Literal['gnss','doppler']; lat: float; lon: float; cov_en_m2: ndarray(2,2)  # already x c_ls
                sig_along_m: float; sig_cross_m: float; ambiguity: Literal['none','resolved','ambiguous']; alt: tuple[float,float]|None; quality: dict
class TrackState: beacon_id; t_utc; x: ndarray(4)  # [E,N,bE,bN]; P: ndarray(4,4); lat; lon
class Forecast: beacon_id; issued_utc; lead_h; polygons: dict(GeoJSON, p=0.5/0.9/0.95); area_km2: dict; ellipse: dict; n_particles; env_source
# entry points
serial_hub.open(cfg) -> AsyncIterator[Event]; observations.EpochBuilder(cfg).feed(Packet) -> list[FreqObs|GnssFix]
pass_geometry.doppler(t_orbit, lat, lon, tle, f0) -> (f_d_hz, elevation_deg)
doppler_ls.localise(obs: list[FreqObs], tle, f0, prior: tuple|None, cfg) -> Fix | Insufficient(reason)
ekf.EKF(cfg).predict(t, env); ekf.update(fix: Fix|GnssFix) -> TrackState
ensemble.forecast(track, env, cfg, rng) -> Forecast
```

## 8. Observation model and observation builder
Per packet: ok = hardware CRC passed AND application CRC-16 valid. FEI value y_i = fei_sign x fei_hz. Epoch = packets with equal (seq - train_idx) from one beacon within 3 s. Epoch value f_e = mean(y_i); time t_e = mean(host time) - serial_latency; sigma_e = sqrt(sigma_fei^2 / n + sigma_q^2) with sigma_q = fstep / (train_len x sqrt(12)) (n = packets received in the epoch; if n < train_len, use the exact subset mean and increase sigma_q accordingly). Drop epochs with n = 0. t_orbit = pass_start_utc + (t_e - run_start). Statistics: packet error rate by RSSI bin.

## 9. BLIND Doppler solver (M7)
Model: y_e = b0 + b1 (t_e - t_ref) + f_d(t_e; lat, lon) with f_d = -(f0 / c) x rhodot, rhodot = (r_s - x_b).(v_s - v_b) / |r_s - x_b| in ECEF, beacon stationary (v_b = 0), altitude 0. Satellite state from SGP4 (TEME -> ECEF via GMST). Unknowns x = [lat, lon, b0, b1]; weights 1/sigma_e^2.
```
def localise(obs, tle, f0, prior=None):
    if len(obs) < min_epochs or span < min_span_s: return Insufficient
    t0 = zero crossing of f_d (interpolate sign change of y - b0_est), slope_max = max |dy/dt|
    # along-track point = sub-satellite point at t0; slant range rho_min ~ f0 * v^2 / (c * slope_max)
    # cross-track ground offset d from rho_min and altitude; two candidates: +d and -d
    sols = [levenberg_marquardt(cost, guess) for guess in candidates]     # scipy.optimize.least_squares(method='lm')
    cov = inv(J^T W J)  # in (lat, lon, b0, b1); take the 2x2 lat/lon block, convert to metres (E, N), multiply by c_ls
    gates: max elevation in [10, 75] degrees, residual RMS < 3 sigma, n >= min_epochs
    if prior: pick nearest candidate -> ambiguity='resolved' else both -> 'ambiguous' (equal probability)
    return Fix(..., sig_along, sig_cross from eigen/projection onto the ground track direction)
```
The solver process receives only: observations, TLE, nominal carrier, pass start UTC, config. It must not import scenario or truth modules. Output covariance is anisotropic (cross-track typically about 1.5 x along-track in simulation); pass the full 2x2 to the EKF; never reduce it to a circle. Reference implementation of the geometry, least squares and Monte Carlo: tools/reference_sims/sim_doppler.py and sim_q.py.

## 10. Drift: leeway, EKF, ensemble
Leeway: v = u_c(x, t) + L_d w_hat + s L_c w_perp, L_d = a_d + b_d |W|, L_c = a_c + b_c |W|, s = +/-1 flipping with probability 0.04 per hour (config). Coefficients and standard errors come from config/leeway_classes.json built by tools/build_leeway_json.py from the published/OpenDrift object-class tables. Do not invent coefficients; an illustrative class is allowed only in tests and must be labelled.

EKF: state [E, N, bE, bN] (m, m/s) in a local tangent plane; x_{k+1} = x_k + (v_model(x_k, t_k) + b_k) dt; b_{k+1} = b_k + w; F = [[I + dv/dx dt, I dt],[0, I]]; Joseph-form update with full 2x2 R (GNSS: hAcc^2 I; Doppler: cov_en); gate nu^T S^-1 nu <= 13.8; defaults q_pos 15 m per step, q_bias 0.0035 m/s per step, p0_bias 0.1 m/s (ASSUMPTIONS). Reference: tools/reference_sims/sim_drift.py.

Ensemble: N = 500 particles from the EKF posterior; per-particle wind speed error (1.5 m/s), wind direction error (15 deg), current error (0.07 m/s), leeway coefficient errors and sign flips (all ASSUMPTIONS except the flip rate); RK4 with 5 min steps to 24 h; KDE (Scott bandwidth) highest-density regions at 50/90/95 % via contourpy; GeoJSON in lat/lon; Gaussian ellipse area = pi chi2(2, p) sqrt(det S), chi2(2, 0.95) = 5.991.

## 11. Environment service
Open-Meteo forecast API: wind_speed_10m, wind_direction_10m (direction the wind comes FROM; convert to the direction it blows TOWARDS). Open-Meteo marine API: ocean_current_velocity, ocean_current_direction (check the documented convention and units; convert to u, v). Interpolate bilinearly in space and linearly in time; cache responses to data/env_cache; if the network fails use the cache, else a smooth synthetic field labelled SYNTHETIC. Data licence CC BY 4.0 per the API description; attribute and verify terms.

## 12. Database and API
```sql
CREATE TABLE runs      (id TEXT PRIMARY KEY, started_utc REAL, mode TEXT, config_json TEXT, git_hash TEXT, versions_json TEXT);
CREATE TABLE packets   (id INTEGER PRIMARY KEY, run_id TEXT, t_host REAL, beacon_id INTEGER, seq INTEGER, ok INTEGER, fei_hz REAL, rssi REAL, snr REAL,
                        flags INTEGER, gnss_ok INTEGER, lat REAL, lon REAL, hacc_m REAL, train_idx INTEGER, train_len INTEGER, hex TEXT);
CREATE TABLE epochs    (id INTEGER PRIMARY KEY, run_id TEXT, beacon_id INTEGER, epoch_key INTEGER, t_orbit REAL, f_hz REAL, sigma_hz REAL, n_packets INTEGER, train_len INTEGER, elev_deg REAL);
CREATE TABLE fixes     (id INTEGER PRIMARY KEY, run_id TEXT, beacon_id INTEGER, t_utc REAL, source TEXT CHECK(source IN ('gnss','doppler')),
                        lat REAL, lon REAL, cov_en_json TEXT, sig_along_m REAL, sig_cross_m REAL, ambiguity TEXT, alt_lat REAL, alt_lon REAL, quality_json TEXT);
CREATE TABLE tracks    (id INTEGER PRIMARY KEY, run_id TEXT, beacon_id INTEGER, t_utc REAL, e_m REAL, n_m REAL, ve REAL, vn REAL, be REAL, bn REAL, lat REAL, lon REAL, cov_json TEXT);
CREATE TABLE forecasts (id INTEGER PRIMARY KEY, run_id TEXT, beacon_id INTEGER, issued_utc REAL, lead_h REAL, geojson TEXT, area_km2 REAL, ellipse_json TEXT, n_particles INTEGER, env_source TEXT);
CREATE TABLE env_samples(id INTEGER PRIMARY KEY, t_utc REAL, lat REAL, lon REAL, u_c REAL, v_c REAL, u_w REAL, v_w REAL, source TEXT);
CREATE TABLE alerts    (id INTEGER PRIMARY KEY, run_id TEXT, beacon_id INTEGER, t_utc REAL, level TEXT, message TEXT, ack_state TEXT);
CREATE TABLE events    (id INTEGER PRIMARY KEY, run_id TEXT, t_utc REAL, level TEXT, module TEXT, message TEXT, data_json TEXT);
-- The truth log is NOT in this database; it is data/truth/<run_id>.json, read only by the evaluator after the run.
```
| Method and path | Auth | Purpose |
|---|---|---|
| GET /api/v1/health | none | Ports, radio state, mode, uptime |
| GET /api/v1/state | none | Latest packet, fixes, track point, forecast summary, alerts, mode |
| GET /api/v1/packets?limit= | none | Packet log (FEI, RSSI, SNR, ok) |
| GET /api/v1/epochs | none | Epoch observations used by the solver |
| GET /api/v1/fixes?source=doppler/gnss | none | Fixes with covariance and A/B candidates |
| GET /api/v1/track | none | EKF track |
| GET /api/v1/forecast?lead_h=12 | none | Polygons (GeoJSON) and areas |
| GET /api/v1/metrics | none | Evaluator output (only after a run; may include truth-based errors) |
| POST /api/v1/run/start / stop | X-API-Key | Start or stop a run in a given mode |
| POST /api/v1/ack | X-API-Key | Operator acknowledgement (optional Tier 4) |
| WS /ws/live | none (localhost) | Events: packet, epoch, fix, track, forecast, alert, health |

WebSocket messages: `{"type": "packet|epoch|fix|track|forecast|alert|health", "t": float, "data": object}`. Errors: `{"error": {"code": str, "message": str}}` with 400, 401, 404, 409, 503. Control routes need `X-API-Key` (random 32 bytes stored in config/local.yaml, constant-time compare). The truth log is never served by the API during a run.

## 13. Dashboard requirements
Live map (Leaflet, bundled coastline, optional MBTiles): GNSS fix, Doppler fix with full 2x2 ellipse, A/B candidates, EKF track, 50/90/95 % polygons with a lead-time slider. Doppler panel: epoch frequencies, fitted curve, residuals. Link panel: RSSI, SNR, PER, last packet. Status: mode badge (REAL, HIL, VIRTUAL, REPLAY), source badges, STALE after 15 s without data, environment source tag. Honesty page: what is real, emulated, synthetic, assumed. Works offline; readable at 1366 x 768.

## 14. Testing
See docs/TEST_PLAN.md (Week-1 gate T1-T4, unit, integration, real-time validation, stress). The week-1 gate decision rule decides whether the FEI receiver stays.

## 15. Covariance calibration
After at least 20 real-time passes with different geometry: for each pass compute eps_i = e_i^T C_i^-1 e_i (e = error to truth in E, N; C = reported 2x2 covariance before inflation). Expected mean 2. Set c_ls = max(1, mean(eps)/2) after outlier removal; check 95 % coverage (fraction eps < 5.991); repeat for the EKF on synthetic scenarios (c_ekf). Write a proposed config patch; lock the values; confirm on a held-out set of passes.

## 16. Configuration
```yaml
# config/default.yaml  -  every tunable lives here. Values marked ASSUMPTION must be tuned or measured.
run:
  mode: virtual              # real | hil | virtual | replay
  data_dir: data
node:
  beacon_port: auto          # serial port of the beacon ESP32 (auto = first matching CP210x/CH340)
  receiver_port: auto
  baud: 115200
radio:
  nominal_hz: 433920000      # nominal carrier; receiver and solver know this
  sf: 9                      # chosen after test T2 (7..12)
  bw_khz: 125.0
  cr: 5                      # 4/5
  tx_power_dbm: 8            # PA_BOOST range +2..+17; keep radiated ERP <= 10 mW (docs/HARDWARE.md)
  fei_sign: 1                # +1 or -1: verified in test T1
  fei_lsb_hz: 0.131          # FEI register step at 125 kHz (informational; resolution, not accuracy)
  fstep_hz: 61.03515625      # RegFrf step = 32 MHz / 2^19
timing:
  serial_latency_ms: 15      # ASSUMPTION until measured with SYNC round trips
  host_clock: monotonic
hil:
  epoch_interval_s: 12.0     # real-time pass: one epoch every 12 s (about 62 epochs in a 745 s pass)
  train_len: 4               # packets per epoch (sub-step weighting), resolution = fstep/train_len
  guard_s: 0.05
  duty_cycle_limit: 0.10     # regulatory (G.S.R. 347(E)); planner refuses plans above this
  elevation_mask_deg: 5.0    # no packets when the emulated satellite is below this
  time_compression: 1.0      # 1.0 = real time (validation). If > 1, shorten ONLY the idle gap; never the intra-packet rate
pass:
  tle_file: config/tle/default.tle
  pass_start_utc: auto       # chosen by tools/find_passes.py for the virtual position
  truth_position: {lat: 13.0, lon: 82.0}   # HIDDEN from the solver (used only by scenario controller and evaluator)
virtual_radio:              # used only in VIRTUAL mode (software model of beacon + receiver)
  crystal_bias_sd_hz: 3000.0
  crystal_drift_sd_hz_s: 0.02
  fei_noise_sd_hz: 10.0      # ASSUMPTION until test T2
  fei_step_hz: 0.131
  packet_error_rate: 0.02
solver:
  min_epochs: 4
  min_span_s: 300
  max_elevation_gate_deg: 75
  min_elevation_gate_deg: 10
  fit_drift: true
  sigma_fei_hz: 10.0         # per-packet FEI sigma; replace with test T2 result per SF
  residual_gate_sigma: 3.0
  c_ls: 1.5                  # covariance inflation, ASSUMPTION until NEES calibration
ekf:
  step_s: 300
  q_pos_m: 15.0
  q_bias_mps: 0.0035
  p0_bias_mps: 0.10
  gate_chi2: 13.8
  c_ekf: 1.0
drift:
  object_class: fishing_vessel_default
  leeway_json: config/leeway_classes.json   # build from published/OpenDrift tables; never invent coefficients
  crosswind_flip_per_h: 0.04
  wind_sigma_mps: 1.5        # ASSUMPTION
  wind_dir_sigma_deg: 15     # ASSUMPTION
  current_sigma_mps: 0.07    # ASSUMPTION
  n_particles: 500
  horizon_h: 24
  lead_times_h: [1, 3, 6, 12, 24]
env:
  provider: open-meteo
  cache_dir: data/env_cache
  timeout_s: 5
  fallback: synthetic        # synthetic | cache_only
api: {host: 127.0.0.1, port: 8000}
rescue:
  file_drop: {enabled: true, dir: data/alerts}
  ack_via_receiver: false    # optional Tier-4 feature
logging: {level: INFO}
```

## 17. Error handling and security
- Serial port lost: CRITICAL event, retry every 2 s, UI shows 'node offline'; never crash the API.
- Packet with bad CRC: counted for PER, never used for positioning. Gap or duplicate seq: log.
- Insufficient geometry: return Insufficient(reason); UI shows the reason; publish no position.
- EKF divergence: re-initialise from the latest valid fix, flag a discontinuity.
- Environment failure: cache, then synthetic, with a label.
- Planner refuses plans above the duty-cycle limit; configuration outside 433.05-434.79 MHz is rejected.
- Bind 127.0.0.1; API key; no secrets in git; dependency audit before the final tag.

## 18. Folder structure
```
seabeacon-leo/
  README.md  ANTIGRAVITY_SPEC.md  ANTIGRAVITY_PROMPTS.md  pyproject.toml  Makefile
  config/ default.yaml, local.yaml (git-ignored), leeway_classes.json (generated), tle/
  docs/ HARDWARE.md PROTOCOLS.md TEST_PLAN.md ARCHITECTURE.md ASSUMPTIONS.md PROJECT_LOG.md (+ PLAN.md, open_questions.md by the agent)
  firmware/ beacon/ receiver/ tools/ (vectors)
  tools/ reference_sims/ bench/ find_passes.py build_leeway_json.py
  src/seabeacon/ common/ io/ rf/ orbit/ est/ drift/ scenario/ rescue/ api/ eval/ cli.py
  web/  tests/ unit/ integration/ hil/   data/ iq/ runs/ env_cache/ geo/ truth/ alerts/
```

## 19. Acceptance criteria
| ID | Criterion | Measured by |
|---|---|---|
| AC-01 | Frame vectors identical in Python and C++ (1,000 frames). | unit + host C++ check |
| AC-02 | VIRTUAL run end to end: hidden truth -> virtual radio -> blind solver -> EKF -> polygons; truth read only by the evaluator. | integration + blindness test |
| AC-03 | Solver noiseless exact (< 1 m); Monte Carlo within 30 % of the reference sims; > 75 degree pass flagged; A/B candidates when no prior. | unit |
| AC-04 | Planner: train mean within fstep/(2K) of target; duty limit enforced; epochs below the mask skipped. | unit |
| AC-05 | EKF NEES mean in [1.5, 2.6] over 100 seeded runs; leeway analytic checks pass. | unit |
| AC-06 | API contract tests pass; dashboard renders offline from VIRTUAL or REPLAY. | integration |
| AC-07 | REPLAY equivalence: identical results twice. | integration |
| AC-08 | Hardware: Week-1 gate report produced; 30-minute HIL run with no unhandled exception; drops reported. | T1-T4, HIL |
| AC-09 | UI shows mode and source badges; no hard-coded result values (grep test). | review |
| AC-10 | Fresh-machine setup under 30 minutes from README. | manual |

## 20. Known limits (state them in every report)
The satellite is emulated; no link budget is emulated; the receiver node is an 'equivalent RF receiver', the RTL-SDR is an independent instrument; accuracy numbers are SIMULATED until measured; timing comes from USB serial; GNSS accuracy is estimated from HDOP until measured; regulatory conformance is not established for a self-built prototype.
