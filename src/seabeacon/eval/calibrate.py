"""Covariance calibration tool (spec section 15): proposes c_ls patch from >=20 passes."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np
import yaml

from seabeacon.common.geo import CHI2_2_95, latlon_to_enu
from seabeacon.est.consistency import compute_consistency_stats


def calibrate_from_runs(runs_root: Path, truth_root: Path, out_patch: Path) -> dict[str, Any]:
    """Compute uninflated NEES across runs and write a proposed c_ls YAML patch (never overwrites config)."""
    errors: list[np.ndarray] = []
    covs: list[np.ndarray] = []
    used_runs: list[str] = []

    for mpath in sorted(runs_root.glob("*/metrics.json")):
        rid = mpath.parent.name
        tpath = truth_root / f"{rid}.json"
        if not tpath.is_file():
            continue
        metrics = json.loads(mpath.read_text(encoding="utf-8"))
        truth = json.loads(tpath.read_text(encoding="utf-8"))
        fixes_path = mpath.parent / "fixes.json"
        if not fixes_path.is_file():
            continue
        fixes = json.loads(fixes_path.read_text(encoding="utf-8"))
        tlat = float(truth["truth_position"]["lat"])
        tlon = float(truth["truth_position"]["lon"])
        for f in fixes:
            if f.get("source") != "doppler":
                continue
            q = f.get("quality", {})
            if "cov_en_raw_m2" not in q:
                continue
            e_m, n_m, _ = latlon_to_enu(float(f["lat"]), float(f["lon"]), tlat, tlon)
            errors.append(np.array([float(e_m), float(n_m)]))
            covs.append(np.asarray(q["cov_en_raw_m2"], dtype=float))
            used_runs.append(f"{rid}:{metrics.get('label', 'UNKNOWN')}")

    if not errors:
        raise ValueError("No eligible Doppler fixes with cov_en_raw_m2 found for calibration")

    stats = compute_consistency_stats(np.array(errors), np.array(covs))
    inflated_covs = np.array(covs) * stats["proposed_c"]
    after = compute_consistency_stats(np.array(errors), inflated_covs)

    patch = {
        "# NOTE": "PROPOSED CALIBRATION PATCH ONLY - lock after confirming on >=20 held-out real-time passes",
        "solver": {"c_ls": round(stats["proposed_c"], 3)},
    }
    out_patch.parent.mkdir(parents=True, exist_ok=True)
    out_patch.write_text(yaml.safe_dump(patch, sort_keys=False), encoding="utf-8")

    return {
        "n_passes": len(errors),
        "sufficient_20_passes": len(errors) >= 20,
        "before_raw": stats,
        "after_proposed_c_ls": after,
        "chi2_95_threshold": CHI2_2_95,
        "proposed_patch": str(out_patch),
        "runs": used_runs,
    }
