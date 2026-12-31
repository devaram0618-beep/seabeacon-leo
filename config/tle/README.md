# TLE Files

`default.tle` holds a current LEO weather satellite TLE fetched on **2026-12-30**:
- Satellite: **NOAA 20 (JPSS-1)**, NORAD Catalog ID **43013**
- Epoch: **2026-12-30T02:12:17Z** (`26364.09186840`, ~824 km sun-synchronous orbit, inc 98.7409°)
- Source: `https://tle.ivanstanojevic.me/api/tle/43013` (CelesTrak TLS reset from this network)

Replace `default.tle` with a fresh TLE near your validation/demo pass date for real-time HIL passes.
When no TLE file is provided, `orbit/sgp4_wrap.py` falls back to the labelled circular-orbit model (`CIRCULAR_FALLBACK`).
