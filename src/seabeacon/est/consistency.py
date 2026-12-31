"""Filter/solver consistency metrics: NEES, coverage, and covariance calibration (spec section 15)."""
from __future__ import annotations

import math

import numpy as np

from seabeacon.common.geo import CHI2_2_95


def nees_2d(err_en_m: np.ndarray, cov_en_m2: np.ndarray) -> float:
    """Compute 2D Normalised Estimation Error Squared e^T C^-1 e (expected mean = 2)."""
    e = np.asarray(err_en_m, dtype=float).reshape(2)
    c = 0.5 * (np.asarray(cov_en_m2, dtype=float) + np.asarray(cov_en_m2, dtype=float).T)
    return float(e @ np.linalg.solve(c + 1e-9 * np.eye(2), e))


def compute_consistency_stats(errors_en_m: np.ndarray, covs_en_m2: np.ndarray) -> dict[str, float]:
    """Return NEES mean, trimmed mean, 95% coverage, and proposed inflation factor c."""
    vals = np.array([nees_2d(e, c) for e, c in zip(errors_en_m, covs_en_m2, strict=True)], dtype=float)
    vals = vals[np.isfinite(vals)]
    if len(vals) == 0:
        return {"n": 0, "nees_mean": math.nan, "nees_trimmed_mean": math.nan, "coverage_95": math.nan, "proposed_c": 1.0}
    # Trim top/bottom 5% outliers when sample size allows
    if len(vals) >= 10:
        lo, hi = np.percentile(vals, [5, 95])
        trimmed = vals[(vals >= lo) & (vals <= hi)]
    else:
        trimmed = vals
    tmean = float(np.mean(trimmed))
    return {
        "n": len(vals),
        "nees_mean": float(np.mean(vals)),
        "nees_trimmed_mean": tmean,
        "coverage_95": float(np.mean(vals <= CHI2_2_95)),
        "proposed_c": float(max(1.0, tmean / 2.0)),
    }
