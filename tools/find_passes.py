"""Find visible LEO satellite passes for a ground location using config/tle/default.tle."""
from __future__ import annotations

import argparse
import json
import time

from seabeacon.common.config import load_config, resolve_path
from seabeacon.common.time import iso_to_unix, unix_to_iso
from seabeacon.orbit import find_passes, load_orbit_or_fallback


def main() -> int:
    parser = argparse.ArgumentParser(description="Find visible LEO passes")
    parser.add_argument("--lat", type=float, default=13.0)
    parser.add_argument("--lon", type=float, default=82.0)
    parser.add_argument("--tle", default=None)
    parser.add_argument("--start", default=None, help="ISO-8601 UTC start (default: now)")
    parser.add_argument("--hours", type=float, default=48.0)
    parser.add_argument("--mask-deg", type=float, default=5.0)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()

    cfg = load_config()
    tle_path = resolve_path(args.tle or cfg.pass_cfg.tle_file)
    orbit = load_orbit_or_fallback(tle_path)
    t0 = iso_to_unix(args.start) if args.start else time.time()
    passes = find_passes(args.lat, args.lon, orbit, t0, horizon_s=args.hours * 3600.0, mask_deg=args.mask_deg)
    rows = [
        {
            "start_utc": unix_to_iso(p.start_unix),
            "tca_utc": unix_to_iso(p.tca_unix),
            "end_utc": unix_to_iso(p.end_unix),
            "start_unix": round(p.start_unix, 1),
            "max_elev_deg": round(p.max_elev_deg, 2),
            "duration_s": round(p.duration_s, 1),
            "orbit_source": p.orbit_source,
            "satellite": orbit.name,
        }
        for p in passes
    ]
    if args.json:
        print(json.dumps(rows, indent=2))
    else:
        print(f"Satellite: {orbit.name} ({orbit.source}) | target ({args.lat:.3f}, {args.lon:.3f})")
        for r in rows:
            print(
                f"  {r['start_utc']} -> {r['end_utc']} | TCA {r['tca_utc']} "
                f"| max_el={r['max_elev_deg']:5.1f} deg | dur={r['duration_s']:5.0f} s"
            )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
