# ASSUMPTIONS AND UNVERIFIED ITEMS

| ID | Assumption | How to resolve |
|---|---|---|
| A1 | Final hardware: two ESP32 DevKits, two Ra-02 (SX1278, 433 MHz), one NEO-6M, wire/spring antennas, USB power bank, borrowed RTL-SDR. | Confirmed by the team; prices are the team's friend's estimates, not verified. |
| A2 | LoRa mode at 125 kHz, SF9 default, coding rate 4/5; SF chosen after test T2. | Needs FEI noise per SF. |
| A3 | Carrier 433.92 MHz; bench-scale, indoor, 10 mW ERP or less, duty cycle 10 % or less; regulatory conformance to be verified (G.S.R. 347(E), 9 May 2022; type approval and antenna wording unverified). | Rules read from the Gazette text. |
| A4 | FEI formula 2^24/Fxtal x BW/500 (0.131 Hz at 125 kHz) and Fstep = 32 MHz/2^19 = 61.035 Hz come from the SX127x datasheet as recalled. | Re-check against the datasheet revision in use. |
| A5 | The Ra-02 radiates through PA_BOOST (minimum +2 dBm). | Check the module schematic or measure. |
| A6 | Serial latency 15 ms and jitter small enough for along-track error of about 100 m or less. | Measure with SYNC. |
| A7 | NEO-6M horizontal error estimated as HDOP x 5 m. | Replace by a measured CEP at a surveyed point. |
| A8 | Round 2 about late January and final about late February 2027 (dates not given). | Re-base when announced. |
| A9 | Hardware arrival about 4 January 2027. | Depends on seller delivery. |
| A10 | All simulation results use simplified models with assumed noise and no thermal drift; they are expectations, not results. | Re-run with measured values after the Week-1 gate. |
| A11 | RTL-SDR may or may not have a TCXO; without one it is trusted only for short-term carrier steps, not absolute drift. | Repeat T3 on the SDR alone against a stable reference if possible. |
