# IMPLEMENTATION PLAN

Dates assume today is 28 December 2026, hardware arriving about 4 January 2027, Round 2 about late January and the final about late February 2027 (dates for Round 2 and the final are NOT given in the competition documents). Re-base when announced.

## Phases
| ID | Dates | Tasks | Deliverable | Dependencies | Risks |
|---|---|---|---|---|---|
| S0 | 28-31 Dec (Round 1 closes 31 Dec, 11:59 PM IST) | Order parts today; ask the college lab for an RTL-SDR; write and upload the Round 1 abstract using SIMULATED labels only (no hardware can arrive in time); unpack the package into Antigravity and run Q0. | Abstract uploaded by 30 Dec; parts ordered. | Antigravity access; package. | Parts delay. |
| S1 | 28 Dec - 3 Feb (parallel, no hardware needed) | Software foundations: common modules, frame and vectors, orbit (M5), VIRTUAL radio and scenario controller (M6), blind solver (M7), observation builder (M4), then drift stack (M8-M11, M15), evaluator (M16), CLI. | Full VIRTUAL demo: hidden truth -> virtual radio -> blind solver -> EKF -> search area. | Reference sims in tools/reference_sims. | Scope creep; library API changes. |
| H1 | 4-10 Jan (assumed hardware arrival) | Bring-up: flash both nodes, verify SPI and GNSS, then run the Week-1 gate T1 to T4 with the borrowed SDR; update config (sigma, FEI sign, SF). | Gate report with numbers and the decision (Section 8). | Parts, SDR. | FEI worse than assumed; SDR without TCXO. |
| H2 | 11-24 Jan | Tier 1 on hardware: beacon -> receiver -> M3/M4 -> dashboard; REAL mode with outdoor GNSS; HIL TX commands working end to end; ROUND 2 evidence (at least 50 %). | Live decode and position on the dashboard; PER statistics. | S1 (M3, M4, M13, M14 skeletons). | GNSS indoors; serial instability. |
| H3 | 18 Jan - 7 Feb | Tier 2: HIL Doppler injection with trains; blind solver live; real-time 12-minute passes (at least 20 for statistics); calibrate sigma, c_ls, bias; A/B handling. | Doppler fixes with error ellipses against the hidden truth; NEES table. | H1 results. | Quantisation bias; drift; timing jitter. |
| H4 | 1-14 Feb | Tier 3: EKF + leeway + ensemble live on the dashboard with the synthetic ocean; cached wind/current data. | Shrinking search-area polygons. | S1 drift stack. | API/format changes. |
| H5 | 8-18 Feb | Test campaign, calibration, evaluator report, honest results page; optional Tier 4 (ACK via receiver). | Metrics table, plots, experiment log. | H3, H4. | Findings that contradict targets. |
| H6 | 15-21 Feb (assumed final late Feb; date TBC) | Freeze, rehearse the 15-minute demo three times, pack hardware, backup video, README and data sheet. | Tagged release, demo kit. | H5. | Late changes. |

## Tiers (cut rule: nothing from a lower tier starts until the tier above works twice in a row)
1. MUST: beacon transmits, receiver decodes, dashboard shows packets and position (REAL/HIL).
2. MUST: epoch observations, HIL Doppler injection, blind solver with ellipse and A/B candidates, evaluator.
3. SHOULD: EKF, leeway ensemble, synthetic ocean, polygons.
4. COULD: acknowledgement via the receiver node, alert transports, second beacon.
Cut order if time runs short: live weather (use cache), then ACK, then dashboard polish; never the Doppler fix.

## Round milestones
- Round 1 (31 Dec 2026, 11:59 PM IST): abstract with SIMULATED labels only (hardware cannot arrive in time).
- Round 2 (at least 50 % built): Tier 1 on hardware plus the VIRTUAL full chain plus the Week-1 gate report.
- Final (15 minutes): demo script below.

## Demo script (15 minutes)
| Time | Content | What the judges see |
|---|---|---|
| 0:00-1:30 | Problem, PS-03, honest scope: real radio link and oscillators, emulated satellite Doppler, synthetic ocean. | Real / emulated / synthetic slide |
| 1:30-4:00 | Beacon on a power bank; press SOS (or send a HIL command); receiver node prints packets; dashboard shows FEI, RSSI, SNR, decoded frame; borrowed RTL-SDR CW check of the carrier. | Hardware in hand; live link panel |
| 4:00-8:00 | Accelerated HIL pass: only the idle gap between epochs is shortened (limited by the 10 % duty cycle at the chosen SF); Doppler curve builds; blind solver fix with the 2x2 ellipse and the A/B candidates; error against the truth revealed afterwards by the evaluator. | Doppler panel and map |
| 8:00-10:30 | GNSS-denied: FORCE_INVALID; the Doppler fix continues; compare with GNSS fix when valid. | Map with both fixes |
| 10:30-12:30 | Synthetic ocean scenario: EKF track and search-area polygons shrink as fixes arrive; wind and current layer (live or cached). | Polygons and lead-time slider |
| 12:30-14:00 | Measured results from real-time validation passes: Week-1 gate results, error statistics, NEES table, cost. | Results slide (labels REAL/HIL/VIRTUAL) |
| 14:00-15:00 | Limits, LEO-PNT roadmap, questions. | Closing slide |

## Risks
| Risk | Mitigation | Level |
|---|---|---|
| Parts or SDR arrive late | Software stream S1 needs no hardware (VIRTUAL mode); abstract uses SIMULATED labels. | Medium |
| FEI noise or drift worse than 20 Hz | Gate decision rule: larger covariance and honest claims, or fall back to FSK burst + SDR estimator (reference design in the earlier blueprint). | Medium |
| 61 Hz RegFrf quantisation bias | Packet trains of 4 (15 Hz effective step); verify on the bench; keep duty cycle at or below 10 %. | High |
| Timing jitter of USB serial | SYNC-based latency calibration; keep epochs at 12 s; along-track error is about 7 km/s times timing error. | Medium |
| Regulatory limits (10 mW ERP, 10 % duty, type approval) | Bench-scale, indoor, low power; conformance to be verified; do not use 406 MHz. | Medium |
| GNSS indoors | SIM mode for indoor demos; outdoor test for the REAL claim. | High (by design) |
| Power bank switching off | Keep a minimum load, or use a cell and shield; the beacon stays awake in the demo. | Medium |
| Scope creep (18 modules) | Tier rules; Tier 4 only if Tier 3 is stable; Antigravity phase prompts end with acceptance tests. | High |
| Over-claiming | Labels TARGET / SIMULATED / MEASURE-ME; real / emulated / synthetic slide; mode badge in the UI. | High |
| Antigravity produces untested or invented code | Master instruction rules: inspect first, test each module, report errors, never fabricate results. | Medium |
