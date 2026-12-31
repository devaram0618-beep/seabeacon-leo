"""Build config/leeway_classes.json from downloaded OpenDrift OBJECTPROP.DAT (zero invented values).

Source: https://github.com/OpenDrift/opendrift/blob/master/opendrift/models/OBJECTPROP.DAT
Units verified against OpenDrift opendrift/models/leeway.py:
  - DWSLOPE / CWRSLOPE / CWLSLOPE: % -> divided by 100 (dimensionless)
  - DWOFFSET / CWROFFSET / CWLOFFSET: cm/s -> divided by 100 (m/s)
  - DWSTD / CWRSTD / CWLSTD: cm/s -> divided by 100 (m/s)
"""
from __future__ import annotations

import argparse
import json
import pathlib
import sys

DEFAULT_ALIAS = "FISHING-VESSEL-1"


def parse_objectprop(text: str) -> dict[str, dict]:
    lines = text.splitlines()
    classes: dict[str, dict] = {}
    for i in range(0, len(lines) - 2, 3):
        header = lines[i].strip()
        if not header:
            break
        parts = header.split()
        obj_key = parts[0].strip()
        obj_num = int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else (i // 3 + 1)
        description = lines[i + 1].strip()
        nums = [float(x) for x in lines[i + 2].split()]
        if len(nums) != 9:
            raise ValueError(f"Expected 9 coefficients for {obj_key}, got {len(nums)}")
        classes[obj_key] = {
            "obj_key": obj_key,
            "obj_id": obj_num,
            "description": description,
            "dw_slope": nums[0] / 100.0,
            "dw_offset_mps": nums[1] / 100.0,
            "dw_std_mps": nums[2] / 100.0,
            "cwr_slope": nums[3] / 100.0,
            "cwr_offset_mps": nums[4] / 100.0,
            "cwr_std_mps": nums[5] / 100.0,
            "cwl_slope": nums[6] / 100.0,
            "cwl_offset_mps": nums[7] / 100.0,
            "cwl_std_mps": nums[8] / 100.0,
            "units": {"slope": "1", "offset": "m/s", "std": "m/s"},
            "raw_objectprop": {
                "DWSLOPE_pct": nums[0],
                "DWOFFSET_cm_s": nums[1],
                "DWSTD_cm_s": nums[2],
                "CWRSLOPE_pct": nums[3],
                "CWROFFSET_cm_s": nums[4],
                "CWRSTD_cm_s": nums[5],
                "CWLSLOPE_pct": nums[6],
                "CWLOFFSET_cm_s": nums[7],
                "CWLSTD_cm_s": nums[8],
            },
        }
    return classes


def build_json(src_path: pathlib.Path, out_path: pathlib.Path) -> int:
    if not src_path.is_file():
        print(
            f"ERROR: {src_path} not found. Download OpenDrift OBJECTPROP.DAT first; "
            "do not invent leeway coefficients.",
            file=sys.stderr,
        )
        return 1
    classes = parse_objectprop(src_path.read_text(encoding="utf-8"))
    if DEFAULT_ALIAS not in classes:
        print(f"ERROR: Expected key {DEFAULT_ALIAS} missing from {src_path}", file=sys.stderr)
        return 1

    payload = {
        "metadata": {
            "source": "OpenDrift OBJECTPROP.DAT (USCG Allen & Plourde 1999; Allen 2005; Breivik et al. 2012)",
            "source_url": "https://raw.githubusercontent.com/OpenDrift/opendrift/master/opendrift/models/OBJECTPROP.DAT",
            "license": "GPL-2.0 (OpenDrift table provenance)",
            "units_verified_against": "https://raw.githubusercontent.com/OpenDrift/opendrift/master/opendrift/models/leeway.py",
            "default_alias": {"fishing_vessel_default": DEFAULT_ALIAS},
            "count": len(classes),
        },
        "aliases": {"fishing_vessel_default": DEFAULT_ALIAS},
        "classes": classes,
    }
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(f"Wrote {len(classes)} published leeway classes to {out_path}")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", default="config/OBJECTPROP.DAT")
    ap.add_argument("--out", default="config/leeway_classes.json")
    args = ap.parse_args()
    return build_json(pathlib.Path(args.src), pathlib.Path(args.out))


if __name__ == "__main__":
    raise SystemExit(main())
