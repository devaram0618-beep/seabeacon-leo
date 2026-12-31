# SeaBeacon-LEO — 15-Minute Final Demo Script

Prepared for Pragyan / Ingenium'27, PS-03 (Offline Final, 15 minutes).
Follow the **honesty rule**: state clearly what is REAL, EMULATED, SYNTHETIC, and ASSUMED.

| Time | Segment | Commands / Operator Actions | What the Judges See |
|---|---|---|---|
| 0:00–1:30 | Problem & honest scope | Open dashboard → **Honesty & Spec** tab. | Real / emulated / synthetic matrix; no ML, no 406 MHz, bench-scale ≤10 mW ERP. |
| 1:30–4:00 | Hardware & live RF link | Power beacon from USB power bank (antenna attached!). Press SOS (or run `hil`). Start borrowed RTL-SDR check: `python tools/bench/sdr_cw_monitor.py`. | Beacon + receiver in hand; live RSSI, SNR, FEI, PER on **RF Link Panel**; CW carrier check. |
| 4:00–8:00 | HIL Doppler pass & blind fix | Run accelerated pass (idle gap only shortened, respecting 10% duty cycle at SF chosen by T2). In VIRTUAL fallback: `python -m seabeacon virtual --accelerated --serve`. | Doppler curve + residuals building; blind LM fix + anisotropic 2×2 ellipse; toggle **A/B Mirror Candidates** (~1,600 km apart without prior). |
| 8:00–10:30 | GNSS-denied step | Send `GNSS,FORCE_INVALID,1` (or `python -m seabeacon virtual --gnss-denied`). | GNSS reads `GNSS DENIED`; blind Doppler fix continues independently and is compared side-by-side when GNSS returns. |
| 10:30–12:30 | Synthetic ocean drift & search area | Scrub **Forecast Lead** slider across `1h → 3h → 6h → 12h → 24h`. | EKF drift trajectory polyline; 50/90/95% KDE highest-density search-area polygons (published OpenDrift `FISHING-VESSEL-1` leeway); `SYNTHETIC` / `CACHE` / `OPEN-METEO` badge. |
| 12:30–14:00 | Measured results & calibration | Open `data/runs/<run_id>/report.md` and `data/runs/bench/results.json`. | Week-1 gate T1–T4 results (labeled MEASURED once hardware arrives; VIRTUAL otherwise), NEES/coverage table, cost BOM. |
| 14:00–15:00 | Limits & LEO-PNT roadmap | Closing slide + Q&A. | Remaining limits (emulated orbit, no link-budget emulation, serial timing, regulatory conformance to be verified); multi-pass ambiguity resolution & real SDR roadmap. |

## Pre-demo Checklist
1. **Never transmit without a 17.3 cm wire or spring antenna connected to the Ra-02.**
2. Verify power bank does not auto-shutoff on low load.
3. Run `python -m seabeacon selftest` and confirm TLE + leeway JSON + config validation pass.
4. Keep a pre-recorded `REPLAY` run (`data/runs/<run_id>/serial.jsonl`) ready as offline fallback if RF/USB/internet fails at the venue.
5. Keep `config/local.yaml` with real `api_key` git-ignored; dashboard binds `127.0.0.1:8000` only.

## Accelerated Demo Duty-Cycle Constraint
- SF7 (`56.6 ms` airtime, `K=4`): minimum epoch interval for 10% duty = `2.26 s`
- SF9 (`205.8 ms` airtime, `K=4`): minimum epoch interval for 10% duty = `8.23 s`
- Intra-packet spacing inside a train is **never** compressed; only the idle gap between epochs shrinks.
