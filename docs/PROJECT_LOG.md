# PROJECT LOG - SeaBeacon-LEO (Pragyan / Ingenium'27, PS-03)

Log updated: 28 December 2026 (first version 22 Dec; dates corrected, see Step 8)
Status: planning and documentation complete; **no hardware built, no measurements taken yet.**
Label convention used everywhere: TARGET (design goal), SIMULATED (my Monte-Carlo code), PUBLISHED (cited), MEASURE-ME (must be measured), ASSUMPTION (decision where the documents were silent).

---

## 1. Key facts and deadlines

| Item | Detail | Source |
|---|---|---|
| Competition | Pragyan 2027 / Ingenium'27, NIT Tiruchirappalli | Supplied documents |
| Selected problem | PS-03: LEO Satellite-Based Maritime Search and Rescue System (Space Tech, VYOMIC / AeroDome Technologies), Hardware + Software | Supplied PS-03 |
| Round 1 | Abstract (PPT, PDF or video) on Unstop, **deadline 31 Dec 2026, 11:59 PM IST** | Screenshot supplied by you |
| Round 2 | Online prototype demo, at least 50 % built, consistent with Round 1 | Pragyan rules |
| Round 3 (final) | Offline at NIT Trichy, 15-minute presentation and demo, all members present, working hardware | Pragyan rules |
| Round 2 and final dates | **Not stated** in any supplied document (assumed: final in February 2027, as Pragyan 2026 ran 19-22 Feb) | Assumption |
| PS-03 budget cap | None stated | Supplied PS-03 |
| PS-03 scoring | Hardware prototype 30, RF transmission/reception 20, location detection 20, drift prediction 10, cost and power 10, innovation / LEO-PNT potential 10 | Supplied PS-03 |

---

## 2. Chronological log

### Step 1 - Documents analysed
Read all four supplied documents: Pragyan general rules, PS-01 (Eb/N0 and SNR estimator, CONSTELLI), PS-02 (early failure detection in LPBF, INTECH Additive), PS-03 (LEO maritime SAR, VYOMIC). Extracted requirements, deliverables, scoring weights, constraints and rules (team of 2-5, original work, library credit, hardware safety, Round 1/2/3 structure).

### Step 2 - Research done (web searches)
Topics researched and what was taken from them:
- **Argos Doppler location**: location classes 3/2/1/0 (nominal 68 %-level radii 250 m, 500 m, 1,500 m, over 1,500 m); four or more messages per pass; assumes stable transmit frequency, motionless transmitter, known altitude.
- **Cospas-Sarsat LEOSAR**: Doppler location from at least three bursts, two candidate positions (A and B), ambiguity resolved by a second pass; accuracy normally within 5 km (95 % for nominal solutions); Return Link Service concept.
- **ISRO DAT / DAT-SG**: fishermen's distress transmitter via INSAT (402.65-402.67 MHz), NavIC receiver and messaging, acknowledgement, more than 20,000 units; position supplied by the terminal itself (no independent LEO Doppler fix).
- **LEO signals-of-opportunity navigation** (Kassas group): Doppler positioning from Orbcomm, Iridium, Starlink and OneWeb with EKF.
- **Leeway drift modelling**: Breivik and Allen (2008), Breivik et al. (2012), USCG R&D Center report (crosswind sign change 4 % per hour); OpenDrift leeway library.
- **Open-Meteo marine and forecast APIs**: ocean_current_velocity/direction and wind variables, keyless, CC BY 4.0 (terms to be verified).
- **India spectrum rules**: 433.05-434.79 MHz low-power exemption rules 2022 (ERP limits not verified), 865-867 MHz rules.
- **Hardware references**: Semtech SX1278 (FSK 1.2-300 kbit/s, 61 Hz synthesiser step, up to +20 dBm), Espressif ESP32 datasheet (deep-sleep figures), RTL-SDR Blog shop (1 ppm TCXO, V4 end-of-life note, USD prices).
- **Prior art / what competitors will likely build**: LoRa + GNSS + ESP32 SOS beacons for fishermen (journal papers, Thinger.io, Hackaday) - terrestrial only, no satellite chain, no drift forecast.
- **Pragyan dates**: Pragyan 2026 ran 19-22 Feb (basis for the February 2027 assumption); Pragyan 2027 dates not found.
- Not retrieved (cited from general knowledge, flagged in the PDF): Rife and Boorstyn frequency-estimation bound, Vallado SGP4 paper, RadioLib, SparkFun u-blox library, OpenDrift repository.

### Step 3 - Problem-statement comparison and selection
Scored on the ten requested parameters with the importance weights (Very High = 10, High = 7), normalised to 100. My own judgement scores, not measurements.

| Problem statement | Weighted score |
|---|---|
| **PS-03 LEO maritime SAR (selected)** | **80.0** |
| PS-01 Eb/N0 estimator | 63.9 |
| PS-02 LPBF early-failure testbed | 61.8 |

Reasons: PS-03 is the only one needing a real radio link, positioning, estimation and operator interface together; PS-01 is mostly one algorithm scored on a hidden set with hardware as a loopback; PS-02 is mechanically heavy under a hard ₹15,000 cap.
(Correction: in an earlier message I quoted roughly 62 for PS-01 and 61 for PS-02. The computed values are 63.9 and 61.8; the ranking is unchanged.)

### Step 4 - Project defined: SeaBeacon-LEO
- **Title:** SeaBeacon-LEO: A GNSS-Optional Distress Beacon with LEO-Doppler Positioning and Drift-Aware Search-Area Forecasting.
- **Beacon:** ESP32 + SX1278 (433.92 MHz 2-FSK, 2,400 bit/s, ±1.2 kHz) + GNSS, battery powered, SOS button / water-immersion trigger, 48-byte CRC-protected frame (about 0.16 s on air).
- **Payload replica:** RTL-SDR at 240 kS/s on a laptop; burst detector, FSK demodulator, CRC check.
- **Core innovation:** decision-directed carrier-frequency measurement (decoded bits remove the FSK modulation, then a linear least-squares fit gives the carrier frequency).
- **Channel emulator:** SGP4 orbit, Doppler, range loss and noise applied to the REAL captured samples to emulate a LEO pass (the satellite is emulated; this is stated everywhere).
- **Positioning:** GNSS fix from the frame plus an independent Doppler least-squares fix (lat, lon, frequency bias, drift) with mirror-ambiguity handling and a covariance; works with GNSS invalid.
- **Tracking and drift:** EKF with state [E, N, bias E, bias N] fusing GNSS and Doppler fixes; leeway model (current + downwind + crosswind) with 500-particle ensemble; 50/90/95 % search-area polygons at 1, 3, 6, 12, 24 h.
- **Rescue interface:** dashboard, alerts, optional acknowledgement frame back to the beacon.
- **No machine learning** and no mandatory cloud dependence (environment data has cache and synthetic fallback).
- Six declared contributions: decision-directed estimator, RF-in-the-loop emulator, GNSS-optional location, calibrated uncertainty, model-error bias state in the drift filter, return-link acknowledgement. No world-first claim is made.

### Step 5 - Simulations run (my code, simplified models; SIMULATED only)
**Doppler positioning Monte Carlo** (850 km circular orbit, beacon at 13.0 N 82.0 E, 150 runs per point):
- 10 Hz frequency noise, 30 bursts, 40 degree pass: RMS about 1.1 km, 95th percentile about 2 km.
- About 0.2 km at 2 Hz noise and about 5.6 km at 50 Hz noise (error scales roughly linearly).
- Error falls with more bursts (about 3.4 km with 4 bursts, 0.84 km with 60 at 10 Hz).
- Near-overhead passes (80 degrees) are degenerate: quality gate rejects passes above 75 degrees.
- Ignoring beacon-oscillator drift gave about 4.6 km versus about 1.8 km when fitted; covariance coverage was sometimes only 69-75 %, so calibration is required.
- Peak Doppler about ±9.4 kHz and peak Doppler rate about 94 Hz/s at 433.92 MHz (computed).

**Drift and search area** (120 synthetic 24-hour runs, illustrative leeway coefficients, synthetic environment):
- Median 24 h position error: about 36 km static last-known, about 10 km model-only, about 2.5 km EKF after GNSS lost at 3 h, about 1.3 km EKF plus Doppler fixes.
- 95 % search area at 24 h: about 15 km2 (EKF plus Doppler) versus about 131 km2 (EKF only).
- Ensemble coverage of the 95 % region was only 82-88 %, so it is slightly over-confident and needs calibration.

**Link budget (analysis with assumed gains):** a +20 dBm beacon closes the link to a real LEO satellite only near zenith; a real product needs several watts or a lower rate. The emulator models range loss so low-elevation bursts fail realistically.
**Energy budget (assumed currents):** bare-module estimate tens of days, development-board estimate about 10 days on a 3,000 mAh cell; the sleep current must be measured.
**Frequency-estimator thermal bound:** well below 1 Hz; achievable accuracy will be set by oscillator stability and timing, not noise.

### Step 6 - Deliverables produced (in the outputs folder)
| File | Content |
|---|---|
| Pragyan_SeaBeacon-LEO_Project_Proposal_and_Implementation_Blueprint.pdf | 53-page blueprint: sections 1-24 (executive summary through references) plus Appendix A (Round 1 PPT outline), B (assumptions register), C (questions for organisers), D (low-cost variant) |
| ANTIGRAVITY_SPEC.md | Self-contained implementation specification: requirements, interfaces, frame format, configuration, module instructions, algorithms, acceptance criteria |
| ANTIGRAVITY_PROMPTS.md | Master instruction plus eight phase prompts (P1-P8) for Antigravity |
| PROJECT_LOG.md | This log |

Supporting material built in the working area: simulation scripts (Doppler Monte Carlo, drift/EKF/ensemble, link and energy calculations), 14 diagrams and plots, the PDF builder.

### Step 7 - Your feedback and decisions
1. **Risks you raised:** 17 modules and about 5 weeks to the half-prototype check means scope creep is the main danger; the emulated satellite must be stated clearly with a real/emulated/synthetic slide.
   - Response: added Section 17.4 (scope tiers and cut order). Build order: beacon transmits -> SDR decodes -> Doppler fix (a valid prototype by itself) -> drift forecast as simulation -> acknowledgement only if time remains.
   - Agreed that measured numbers beat targets; a one-day bench test (about 200 bursts) can give real decode rate and frequency noise. Position error needs the full chain, so until then it is shown as SIMULATED.
2. **Round 1 deadline given:** 31 Dec 2026, 11:59 PM IST on Unstop (PPT, PDF or video).
3. **Cost question:** original full-spec system came to about ₹8,930-14,830 (beacon about ₹2,880-4,530).
   - Correction: my first summary quoted ₹2,900-4,200 and ₹9,100-14,400, which did not match the itemised table; the PDF was fixed so both agree.
4. **Budget cut requested:** you need about ₹6,000 and want the idea kept strong. Lean variant (Appendix D): about ₹4,020-6,970 (midpoint about ₹5,500).
   - Removed: TCXO SDR (use generic RTL-SDR), return-link transmitter and splitter, NEO-M8N (use NEO-6M), separate charger/LDO/MOSFET parts (use an 18650 battery shield), extra attenuator, branded cell, metal enclosure.
   - Kept: everything that carries the innovation and the PS-03 marks.

### Step 8 - Corrections and fixes made along the way
- Cover page: title was navy on navy and invisible; fixed.
- Cost summary mismatch between the executive summary and the bill of materials; fixed.
- PS-01 and PS-02 scores misquoted from memory; corrected above.
- Argos and ISRO statements re-checked against sources and wording adjusted.
- **Date error (corrected twice):** I first said Round 1 was "14 days away (17 December)", then "9 days away (22 December)". The system clock and the current date are **28 December 2026**, so **31 December is only 3 days away**. The schedule in Section 7 and the new package use 28 December.

---

## 3. Final design snapshot (low-cost variant)

**Beacon:** ESP32-WROOM-32 DevKit, Ra-02 SX1278 433 MHz, NEO-6M GPS, 18650 cell on a battery shield (5 V to the ESP32, 3.3 V rail for the modules), SOS button, two stainless-screw immersion probes, LED, buzzer, perfboard, plastic box.
**Receiver:** generic RTL-SDR (RTL2832U + R820T2) with antenna, 30 dB SMA attenuator, SMA cable and adapters. Cable link beacon -> attenuator -> SDR at 0 dBm or less.
**Software (kept):** beacon firmware, IQ source, burst detector, demodulator, frequency estimator, channel emulator, Doppler least squares, environment service, leeway model, EKF, ensemble, API, dashboard, scenario engine, evaluator, orchestrator. **Dropped:** acknowledgement and MQTT/Telegram transports.
**Main technical risk:** the generic SDR crystal drifts while warming up. Mitigations: 30-minute warm-up, week-1 decision gate (record beacon frequency for 30 minutes; if drift after warm-up is not small, borrow or buy a TCXO dongle), compressed 40-second demo pass, quadratic drift term if needed, borrow an SDR from the college lab first.

---

## 4. Decisions register

| # | Decision | Reason |
|---|---|---|
| D1 | Select PS-03 | Highest score, best hardware-software integration |
| D2 | 433.92 MHz 2-FSK, 2,400 bit/s | Cheap module, Doppler similar to 406 MHz, delicensed band (rules to be read) |
| D3 | Cable (conducted) RF link through attenuator | Repeatable, avoids regulatory doubt |
| D4 | Emulate the satellite pass on real IQ; say so everywhere | PS-03 puts a real satellite out of scope |
| D5 | No machine learning | No training data, no benefit |
| D6 | Build in tiers; cut live weather, then ACK, then dashboard polish; never the Doppler fix | Scope control |
| D7 | Low-cost variant: generic SDR, no ACK hardware | Budget about ₹6,000 |
| D8 | Never claim numbers that are not measured or labelled TARGET/SIMULATED | Judging honesty |

---

## 5. Assumptions and unverified items (must be checked)
- Round 2 and final dates (not given).
- Indian rupee prices (all planning ranges; generic RTL-SDR price not verified; only the vendor's USD price was found).
- Power limit (ERP) in the 433.05-434.79 MHz 2022 rules: not verified.
- Link-budget gains, wind/current error sizes, EKF tuning values, current-draw figures: assumptions.
- Leeway coefficients: must come from the published/OpenDrift tables; the illustrative ones used in the simulation are not the real values.
- Open-Meteo terms of use for this purpose; coverage of the demo region.
- Library API names (RadioLib, pyrtlsdr, u-blox library) must be checked against installed versions.
- Whether the NEO-6M variant needs NMEA instead of UBX parsing (accuracy then comes from the GST sentence or a labelled assumed value).

## 6. Open questions for the organisers
1. Is there a cost cap or expected cost range for PS-03, and is cost judged on beacon only or the whole system?
2. Is a time-compressed emulated pass acceptable if declared, and may the vessel position be virtual (SIM mode)?
3. May the team demonstrate through a cable and attenuators at 433.92 MHz; are a table and mains socket available; any RF restriction at the venue?
4. Exact dates for Round 1 review, Round 2 and the final.
5. Is internet guaranteed at the final?

---

## 7. Next steps (re-based to 28 Dec 2026; Round 1 closes 31 Dec 11:59 PM IST)

| Date | Task | Note |
|---|---|---|
| 28 Dec | Order the parts; ask the college lab for an RTL-SDR; unpack the Antigravity package and run phase Q0 | Hardware cannot arrive and be measured before 31 Dec |
| 28-30 Dec | Write the Round 1 deck/PDF from the revised abstract (SIMULATED labels only), real/emulated/synthetic slide, architecture figure, schedule, cost | Do not insert any number you did not measure |
| 30 Dec | Upload to Unstop and confirm the submission | 31 Dec is buffer only |
| About 4-10 Jan (assumed arrival) | Bring-up and the Week-1 gate T1 to T4 | Decision rule in the test plan |
| Jan-Feb | Tiers 1 to 3 on hardware (Doppler injection, blind solver, EKF and drift), calibration, demo rehearsal | Round 2 and final dates not yet announced |

## 8. Offers pending from the assistant
- Draft the 10-slide Round 1 PPT with diagrams and simulated results placed and brackets only for numbers still to be measured.
- Set weekly gates once the Round 2 and final dates are known.

---

## 9. Later work (after Step 8)

### Step 9 - Review points from a friend and the v2 document
Seven review points were incorporated: (1) do not headline 0.131 Hz as accuracy (it is the FEI register step at 125 kHz: 2^24/32 MHz x 125/500; characterise the 61 Hz RegFrf step, per-SF FEI noise and crystal offset/drift instead); (2) emulate Doppler dynamics only, not the link budget; (3) say bench-scale, indoor, 10 mW ERP or less, regulatory conformance to be verified; (4) call the beacon a HIL channel emulator with a blind receiver; (5) no kilometre promise before simulation, anisotropic covariance into the EKF/ensemble, A/B candidates without a prior fix; (6) real-time passes for validation, never compress intra-packet Doppler rate; (7) borrowed RTL-SDR in CW mode as an independent check. Output: SeaBeacon-LEO_v2_Revised_Abstract_and_Week1_Gate.pdf.
- Regulatory check: the Gazette PDF of G.S.R. 347(E) (9 May 2022) was read: row 1 = 433.05-434.79 MHz, 10 mW e.r.p., at most 10 % duty cycle, bandwidth not specified, EN 300 220, type approval required. Antenna wording and the duty-cycle observation interval remain unverified.
- New simulation: the 61.035 Hz RegFrf step causes a systematic position error with plain rounding (about 1.5 km mean at 60 epochs); dithering removes bias but adds random error; 4-packet trains cut the mean error to about 0.4 km (SIMULATED).

### Step 10 - Hardware decision
Final stack confirmed: two ESP32 DevKits, two Ra-02 (433 MHz), one NEO-6M, wire antennas, power bank, borrowed RTL-SDR; est. total about INR 2,700-3,700 (unverified). Valid for PS-03 (SDR or equivalent receiver); risks: no SDR unless borrowed, GPS indoors, power bank auto-off, duty cycle.

### Step 11 - Final implementation package (28 Dec)
- SeaBeacon-LEO_FINAL_Implementation_Plan.pdf (11 pages): hardware, architecture, radio and protocols, firmware, software modules, algorithms, test plan and Week-1 gate, schedule, demo, risks.
- seabeacon-leo_antigravity_package.zip: ANTIGRAVITY_SPEC.md, ANTIGRAVITY_PROMPTS.md (master instruction + phases Q0-Q8), docs (hardware, protocols, test plan, architecture, implementation plan, assumptions, log), config/default.yaml, frame/CRC module with passing tests, C++ twin verified against the Python encoder (300 vectors, 0 mismatches), untested firmware starters for both nodes, reference simulations.
- Key design points of v3: HIL channel emulator on the beacon with packet trains; blind solver; VIRTUAL mode so software can be developed before the hardware arrives; four modes REAL, HIL, VIRTUAL, REPLAY.

### Housekeeping
- The user asked to ignore an unrelated project that had been discussed by mistake in this chat; it is excluded from all Pragyan documents and its file was removed from the outputs.
