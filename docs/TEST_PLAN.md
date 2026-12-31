# TEST PLAN

## Week-1 hardware gate (run when the parts arrive; automated by tools/bench)
Thresholds are TARGET values from simulation and must be revised after the first data.

| Test | Name | Setup / procedure | Metrics | Pass (TARGET) |
|---|---|---|---|---|
| T1 | Commanded versus FEI | Beacon and receiver 1 to 2 m apart; RTL-SDR watching a CW carrier. Command RegFrf offsets as a staircase over about +-10 kHz (on-grid and off-grid), 20 packets per step; log FEI and the SDR carrier. | Slope/intercept of FEI versus commanded; residual RMS; nonlinearity; FEI sign; agreement with SDR. | Residual RMS at most 20 Hz; no systematic error above 30 Hz. |
| T2 | FEI noise per SF | Fixed carrier, 125 kHz, SF7..SF12, TX +8 dBm then +2 dBm; 200 packets per setting. | FEI mean and standard deviation, packet loss, RSSI, SNR, airtime, duty-cycle limit. | FEI sigma at most 20 Hz at the chosen SF. |
| T3 | 30-minute drift | 10 minute warm-up, closed box, fixed carrier; FEI every 5 s; SDR CW carrier in parallel. | Offset, linear drift, residual after linear fit, Allan deviation at 10 to 600 s; separate beacon, receiver, SDR contributions. | Residual at most 15 Hz over 12 minutes. |
| T4 | Maximum drift rate | As T3 with a gentle thermal change (open box, fan, cover). | Maximum /df/dt/; need for a quadratic term. | At most 0.05 Hz/s after warm-up. |

**Decision rule.** Total frequency error (quantisation after mitigation, FEI noise, drift residual) at most 20 Hz: keep the FEI receiver. 20-50 Hz: keep it, report the larger covariance and the 2-5 km class. Above 50 Hz: switch to the FSK burst + SDR decision-directed estimator (reference design in the earlier blueprint) or restate claims.

## Software tests
- Unit: frame/CRC vectors (Python and C++), geo, orbit Doppler against analytic circular orbit, solver noiseless exactness, Monte Carlo against reference sims, EKF NEES, leeway analytic cases, planner (train mean, duty cycle), blindness, observation builder (lost packets), API contracts.
- Integration: VIRTUAL run end to end; REPLAY equivalence; HIL dry run with the real nodes; serial unplug/replug.
- Real-time validation: at least 20 real-time passes (about 12 minutes each) at different maximum elevations (20-60 degrees) with the hidden truth; evaluator reports RMS, CEP95, along- and cross-track error, NEES and coverage after the run.
- Stress and failure: GNSS invalid, packet loss in a train, port loss, internet loss (synthetic/cache fallback), CPU load.

## Metrics and labels
Every reported number carries a label: MEASURED (hardware), HIL, VIRTUAL, SIMULATED, ASSUMED.
