# HARDWARE (final stack)

## Bill of materials (planning estimates; replace with real invoices)
| Item | Qty | Est. cost (INR) | Notes |
|---|---|---|---|
| ESP32 DevKit (30-pin) | 2 | about 800 total (team estimate) | Beacon node and receiver node |
| Ra-02 (SX1278) 433 MHz module | 2 | 446-706 each incl. GST (team figure) | Confirm it is the 433 MHz version, not 868/915 |
| NEO-6M GNSS module with antenna | 1 | 310-499 | Beacon only; open sky needed |
| Wires and breadboard / perfboard | 1 set | about 100 |  |
| USB power bank (already owned) | 1 | 0 | Some banks switch off at low load: see below |
| Antennas: 17.3 cm wire at the Ra-02 ANT pad (quarter wave at 433.92 MHz) or spring antenna | 2 | 0-300 | Never transmit without an antenna |
| 470 uF capacitor + 100 nF, push button, LED, 330 ohm resistor | 1 set | 50-150 | Capacitor at the Ra-02 supply |
| USB data cables | 2 | 0-150 | Must carry data, not only power |
| RTL-SDR (borrowed from the college lab) | 1 | 0 | CW carrier/drift check; ideally with a TCXO |
| Optional: 30 dB SMA attenuator + pigtails | 1 | 400-800 | Only for conducted tests |

Estimated total ₹2,152–3,411 (~INR 2,150–3,400, excl. optional ₹400–800 attenuator; not verified against vendors).

## Pin map (ESP32 DevKit, both nodes use the same Ra-02 wiring)
| ESP32 pin | Function | Connects to | Node / note |
|---|---|---|---|
| GPIO18 | SPI SCK | Ra-02 SCK | both |
| GPIO19 | SPI MISO | Ra-02 MISO | both |
| GPIO23 | SPI MOSI | Ra-02 MOSI | both |
| GPIO5 | SPI NSS (chip select) | Ra-02 NSS | both; strapping pin, leave unloaded at boot |
| GPIO14 | Reset | Ra-02 RESET | both |
| GPIO26 | Interrupt DIO0 (TxDone / RxDone) | Ra-02 DIO0 | both |
| GPIO27 | DIO1 (timeouts, optional) | Ra-02 DIO1 | both |
| GPIO16 (RX2) | UART2 receive | NEO-6M TX | beacon only |
| GPIO17 (TX2) | UART2 transmit | NEO-6M RX | beacon only |
| GPIO32 | SOS button input (INPUT_PULLUP) | button to GND | beacon only |
| GPIO13 | Status LED | LED + 330 ohm to GND | beacon only |
| 3V3 / GND | Supply | Ra-02 VCC, NEO-6M VCC | add 470 uF + 100 nF at Ra-02 VCC |

## Power and safety
- Power the beacon from the power bank through the ESP32 USB port. Many banks turn off when the current is below roughly 50-100 mA; the ESP32 + Ra-02 + GPS load is usually above that while awake, but verify. Fallbacks: bank with a low-current mode, or an 18650 cell on a battery shield (INR 150-350).
- NEO-6M and Ra-02 run from the ESP32 3V3 pin; keep wires short; add 470 uF + 100 nF at the Ra-02 VCC.
- The Ra-02 must never transmit without an antenna or load.
- Keep the beacon and receiver antennas 1-2 m apart (indoor bench). With the PA_BOOST minimum of +2 dBm and a short wire antenna the radiated power is far below 10 mW ERP. If you use more than +8 dBm conducted, recheck the ERP.
- Do not place the RTL-SDR closer than about 2 m to a transmitting beacon; use low SDR gain and check that the IQ samples do not clip.
- Duty cycle: at most 10 % (G.S.R. 347(E), 2022 table, 433.05-434.79 MHz, 10 mW e.r.p.). A train of 4 packets at SF9 every 12 s is about 6.9 %.
- Do not use 406 MHz at any time.

## Bring-up checklist
1. Flash each ESP32 with a blink; then with the starter firmware; confirm `{"ev":"ready"...,"radio_ok":true}`.
2. Beacon: confirm GNSS NMEA characters arrive (`STATUS` shows gps_chars increasing); take it outdoors for a fix.
3. Receiver: `CFG,sf=9`; send a `TX,1,0,0,1` from the beacon; confirm an `rx` line with a plausible FEI (within a few kHz).
4. Measure the beacon supply during transmit (no resets).
5. SDR: run tools/bench/sdr_cw_monitor.py while the beacon sends `CW,0,5000`; confirm a tone near 433.92 MHz.
