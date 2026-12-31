"""BLIND Doppler least-squares solver (M7, spec section 9).

STRICT BLINDNESS RULE: This module must NEVER import scenario/truth modules
or accept truth positions / injected Doppler shifts as arguments.
Inputs: FreqObs list, orbit model (TLE/circular fallback), nominal carrier f0,
optional prior (lat_deg, lon_deg), and solver configuration.
"""
from __future__ import annotations

import math
from typing import Any

import numpy as np
from scipy.optimize import least_squares

from seabeacon.common.config import SolverCfg
from seabeacon.common.geo import (
    along_cross_track_sigma,
    cov_latlon_to_enu_m2,
    ecef_to_geodetic,
    enu_basis,
    geodetic_to_ecef,
    great_circle_distance_m,
)
from seabeacon.common.types import Fix, FreqObs, Insufficient
from seabeacon.orbit.pass_geometry import SPEED_OF_LIGHT, doppler, range_rate_and_elevation
from seabeacon.orbit.sgp4_wrap import OrbitModel


def _wrap_lon_deg(lon: float) -> float:
    return ((lon + 180.0) % 360.0) - 180.0


def _initial_candidates(
    t_arr: np.ndarray,
    f_arr: np.ndarray,
    orbit: OrbitModel,
    f0_hz: float,
) -> tuple[list[tuple[float, float]], float]:
    """Estimate (A, B) mirror candidates + bias estimate from Doppler zero-crossing and max slope."""
    order = np.argsort(t_arr)
    ts = t_arr[order]
    fs = f_arr[order]

    if len(ts) >= 3:
        # Smoothed finite differences avoid noise amplifying slope peak
        slopes = np.gradient(fs, ts)
        if len(slopes) >= 5:
            kernel = np.array([0.2, 0.6, 0.2])
            slopes = np.convolve(slopes, kernel, mode="same")
        k_tca = int(np.argmax(np.abs(slopes)))
        slope_max = float(abs(slopes[k_tca]))
        t0 = float(ts[k_tca])
        b0_est = float(fs[k_tca])
    else:
        t0 = float(np.mean(ts))
        slope_max = 10.0
        b0_est = float(np.median(fs))

    # Refine t0 by sign-change interpolation of (f - b0_est) if available
    centered = fs - b0_est
    sc = np.where(np.diff(np.signbit(centered)))[0]
    if len(sc) > 0:
        # Pick crossing closest to slope peak
        idx = int(sc[np.argmin(np.abs(ts[sc] - t0))])
        f1, f2 = float(centered[idx]), float(centered[idx + 1])
        denom = f2 - f1
        if abs(denom) > 1e-9:
            alpha = float(np.clip(-f1 / denom, 0.0, 1.0))
            t0 = float(ts[idx] + alpha * (ts[idx + 1] - ts[idx]))

    r_sat, v_sat = orbit.state_ecef(t0)
    r_sat = np.asarray(r_sat, dtype=float)
    v_sat = np.asarray(v_sat, dtype=float)
    sat_r = float(np.linalg.norm(r_sat))
    v_mag = float(np.linalg.norm(v_sat))

    sub_lat, sub_lon, _sub_alt = ecef_to_geodetic(r_sat)
    p_sub = geodetic_to_ecef(float(sub_lat), float(sub_lon), 0.0)
    h_sat = max(200_000.0, sat_r - float(np.linalg.norm(p_sub)))

    # Slant range approximation from max Doppler slope: |fdot|_max ~= f0 * v^2 / (c * rho_min)
    rho_min = f0_hz * (v_mag**2) / (SPEED_OF_LIGHT * max(slope_max, 1.0))
    # Cross-track ground distance estimate clamped to reasonable LEO visibility swath
    if rho_min > h_sat:
        cross_m = float(math.sqrt(max(0.0, rho_min * rho_min - h_sat * h_sat)))
    else:
        cross_m = 300_000.0
    cross_m = float(np.clip(cross_m, 150_000.0, 2_200_000.0))

    # Ground-track normal unit vector in ECEF
    nrm = np.cross(r_sat, v_sat)
    nrm_norm = float(np.linalg.norm(nrm))
    if nrm_norm < 1e-6:
        return [(float(sub_lat), float(sub_lon))], b0_est
    nrm = nrm / nrm_norm
    earth_r = float(np.linalg.norm(p_sub))
    ang = cross_m / earth_r

    candidates: list[tuple[float, float]] = []
    for sign in (+1.0, -1.0):
        # Rotate sub-satellite unit vector by +-ang around orbital velocity direction
        u_vec = (p_sub / earth_r) * math.cos(ang) + sign * nrm * math.sin(ang)
        lat_c, lon_c, _ = ecef_to_geodetic(u_vec * earth_r)
        candidates.append((float(lat_c), _wrap_lon_deg(float(lon_c))))
    return candidates, b0_est


def _mirror_about_orbit_plane(lat_deg: float, lon_deg: float, orbit: OrbitModel, t_mid: float) -> tuple[float, float]:
    """Compute approximate mirror position across the instantaneous orbital plane at t_mid."""
    r_sat, v_sat = orbit.state_ecef(t_mid)
    nrm = np.cross(np.asarray(r_sat, dtype=float), np.asarray(v_sat, dtype=float))
    nrm_norm = float(np.linalg.norm(nrm))
    if nrm_norm < 1e-6:
        return lat_deg, lon_deg
    nrm = nrm / nrm_norm
    p = geodetic_to_ecef(lat_deg, lon_deg, 0.0)
    pm = p - 2.0 * float(np.dot(p, nrm)) * nrm
    mlat, mlon, _ = ecef_to_geodetic(pm)
    return float(mlat), _wrap_lon_deg(float(mlon))


def _solve_from_guess(
    t_arr: np.ndarray,
    f_arr: np.ndarray,
    sig_arr: np.ndarray,
    orbit: OrbitModel,
    f0_hz: float,
    guess_lat_deg: float,
    guess_lon_deg: float,
    b0_est: float,
    fit_drift: bool,
) -> dict[str, Any]:
    t_ref = float(np.mean(t_arr))
    dt = t_arr - t_ref

    def residuals(x: np.ndarray) -> np.ndarray:
        lat_d, lon_d, b0 = float(x[0]), float(x[1]), float(x[2])
        b1 = float(x[3]) if fit_drift else 0.0
        f_pred, _ = doppler(t_arr, lat_d, lon_d, orbit, f0_hz)
        return (f_pred + b0 + b1 * dt - f_arr) / sig_arr

    x0 = np.array([guess_lat_deg, guess_lon_deg, b0_est] + ([0.0] if fit_drift else []), dtype=float)
    x_scale = np.array([0.05, 0.05, 100.0] + ([0.05] if fit_drift else []), dtype=float)
    sol = least_squares(residuals, x0, x_scale=x_scale, method="lm", max_nfev=400)
    lat_s = float(np.clip(sol.x[0], -89.9, 89.9))
    lon_s = _wrap_lon_deg(float(sol.x[1]))
    b0_s = float(sol.x[2])
    b1_s = float(sol.x[3]) if fit_drift else 0.0
    res_norm = sol.fun
    rms_norm = float(np.sqrt(np.mean(res_norm**2)))
    rms_hz = float(np.sqrt(np.mean((res_norm * sig_arr) ** 2)))

    # Covariance (deg^2 for [lat, lon] block) from normalized Jacobian
    jtj = sol.jac.T @ sol.jac
    cov_params = np.linalg.pinv(jtj)
    cov_latlon_deg2 = cov_params[:2, :2]
    cov_en_raw = cov_latlon_to_enu_m2(cov_latlon_deg2, lat_s)

    return {
        "lat": lat_s,
        "lon": lon_s,
        "bias_hz": b0_s,
        "drift_hz_s": b1_s,
        "cov_en_raw": cov_en_raw,
        "rms_norm": rms_norm,
        "rms_hz": rms_hz,
        "cost": float(sol.cost),
        "success": bool(sol.success),
        "nfev": int(sol.nfev),
        "t_ref": t_ref,
        "residuals_hz": (res_norm * sig_arr).tolist(),
    }


def _track_unit_en(lat_deg: float, lon_deg: float, orbit: OrbitModel, t_mid: float) -> np.ndarray:
    """Compute horizontal ground-track unit vector in local ENU at (lat_deg, lon_deg, t_mid)."""
    _, v_sat = orbit.state_ecef(t_mid)
    rot = enu_basis(lat_deg, lon_deg)
    v_enu = rot @ np.asarray(v_sat, dtype=float)
    v_en = v_enu[:2]
    nrm = float(np.linalg.norm(v_en))
    return v_en / nrm if nrm > 1e-9 else np.array([0.0, 1.0])


def localise(
    obs: list[FreqObs],
    orbit: OrbitModel,
    f0_hz: float,
    prior: tuple[float, float] | None = None,
    cfg: SolverCfg | None = None,
    *,
    allow_degenerate: bool = False,
) -> Fix | Insufficient:
    """Blindly estimate beacon position, oscillator bias/drift, and 2x2 covariance."""
    scfg = cfg or SolverCfg()
    n = len(obs)
    if n < scfg.min_epochs:
        return Insufficient(reason=f"Need at least {scfg.min_epochs} epochs, got {n}", n_epochs=n)

    t_arr = np.array([o.t_orbit for o in obs], dtype=float)
    f_arr = np.array([o.f_hz for o in obs], dtype=float)
    sig_arr = np.maximum(np.array([o.sigma_hz for o in obs], dtype=float), 0.1)
    span_s = float(t_arr.max() - t_arr.min())
    if span_s < scfg.min_span_s:
        return Insufficient(
            reason=f"Observation span {span_s:.1f} s < minimum {scfg.min_span_s:.1f} s",
            n_epochs=n,
            span_s=span_s,
        )

    guesses, b0_est = _initial_candidates(t_arr, f_arr, orbit, f0_hz)
    t_mid = float(np.mean(t_arr))

    sols = [
        _solve_from_guess(t_arr, f_arr, sig_arr, orbit, f0_hz, gl, go, b0_est, scfg.fit_drift)
        for gl, go in guesses
    ]

    # Ensure both mirror branches A and B are represented
    if len(sols) >= 2 and great_circle_distance_m(sols[0]["lat"], sols[0]["lon"], sols[1]["lat"], sols[1]["lon"]) < 50_000.0:
        mlat, mlon = _mirror_about_orbit_plane(sols[0]["lat"], sols[0]["lon"], orbit, t_mid)
        m_sol = _solve_from_guess(t_arr, f_arr, sig_arr, orbit, f0_hz, mlat, mlon, b0_est, scfg.fit_drift)
        if great_circle_distance_m(sols[0]["lat"], sols[0]["lon"], m_sol["lat"], m_sol["lon"]) >= 50_000.0:
            sols[1] = m_sol

    # Also test a refined seed if prior is supplied and neither candidate is close
    if prior is not None:
        p_lat, p_lon = prior
        if min(great_circle_distance_m(s["lat"], s["lon"], p_lat, p_lon) for s in sols) > 150_000.0:
            sols.append(_solve_from_guess(t_arr, f_arr, sig_arr, orbit, f0_hz, p_lat, p_lon, b0_est, scfg.fit_drift))

    valid_sols = [s for s in sols if np.isfinite(s["lat"]) and np.isfinite(s["lon"]) and np.all(np.isfinite(s["cov_en_raw"]))]
    if not valid_sols:
        return Insufficient(reason="Solver failed to converge to a finite solution", n_epochs=n, span_s=span_s)

    # Deduplicate keeping lowest cost per branch
    branches: list[dict[str, Any]] = []
    for cand in sorted(valid_sols, key=lambda s: s["cost"]):
        if all(great_circle_distance_m(cand["lat"], cand["lon"], b["lat"], b["lon"]) > 50_000.0 for b in branches):
            branches.append(cand)

    if prior is not None:
        p_lat, p_lon = prior
        branches.sort(key=lambda s: great_circle_distance_m(s["lat"], s["lon"], p_lat, p_lon))
        chosen = branches[0]
        alt = (branches[1]["lat"], branches[1]["lon"]) if len(branches) >= 2 else None
        ambiguity = "resolved" if alt is not None else "none"
    else:
        chosen = branches[0]
        alt = (branches[1]["lat"], branches[1]["lon"]) if len(branches) >= 2 else None
        ambiguity = "ambiguous" if alt is not None else "none"

    # Compute geometry max elevation at the chosen solution
    _, _, elevs = range_rate_and_elevation(t_arr, chosen["lat"], chosen["lon"], orbit)
    max_elev = float(np.max(elevs))
    degenerate = not (scfg.min_elevation_gate_deg <= max_elev <= scfg.max_elevation_gate_deg)

    if not allow_degenerate:
        if max_elev > scfg.max_elevation_gate_deg:
            return Insufficient(
                reason=f"Near-overhead degenerate pass (max elevation {max_elev:.1f} deg > {scfg.max_elevation_gate_deg:.1f} deg)",
                n_epochs=n,
                span_s=span_s,
                max_elev_deg=max_elev,
            )
        if max_elev < scfg.min_elevation_gate_deg:
            return Insufficient(
                reason=f"Low-elevation pass (max elevation {max_elev:.1f} deg < {scfg.min_elevation_gate_deg:.1f} deg)",
                n_epochs=n,
                span_s=span_s,
                max_elev_deg=max_elev,
            )
        if chosen["rms_norm"] > scfg.residual_gate_sigma:
            return Insufficient(
                reason=f"Residual RMS {chosen['rms_norm']:.2f} sigma exceeds gate {scfg.residual_gate_sigma:.2f} sigma",
                n_epochs=n,
                span_s=span_s,
                max_elev_deg=max_elev,
            )

    cov_en_raw = chosen["cov_en_raw"]
    cov_en_inflated = cov_en_raw * scfg.c_ls
    track_dir = _track_unit_en(chosen["lat"], chosen["lon"], orbit, t_mid)
    sig_along, sig_cross = along_cross_track_sigma(cov_en_inflated, track_dir)
    sig_along_raw, sig_cross_raw = along_cross_track_sigma(cov_en_raw, track_dir)

    # Fit curve points for dashboard Doppler panel
    t_dense = np.linspace(float(t_arr.min()), float(t_arr.max()), 80)
    f_dense, el_dense = doppler(t_dense, chosen["lat"], chosen["lon"], orbit, f0_hz)
    f_curve = f_dense + chosen["bias_hz"] + chosen["drift_hz_s"] * (t_dense - chosen["t_ref"])

    quality: dict[str, Any] = {
        "n_epochs": n,
        "span_s": span_s,
        "max_elev_deg": max_elev,
        "degenerate": degenerate,
        "bias_hz": chosen["bias_hz"],
        "drift_hz_s": chosen["drift_hz_s"],
        "rms_norm": chosen["rms_norm"],
        "rms_hz": chosen["rms_hz"],
        "c_ls": scfg.c_ls,
        "fit_drift": scfg.fit_drift,
        "nfev": chosen["nfev"],
        "orbit_source": orbit.source,
        "cov_en_raw_m2": cov_en_raw.tolist(),
        "sig_along_raw_m": sig_along_raw,
        "sig_cross_raw_m": sig_cross_raw,
        "track_unit_en": track_dir.tolist(),
        "ab_separation_km": (
            great_circle_distance_m(chosen["lat"], chosen["lon"], alt[0], alt[1]) / 1000.0 if alt else 0.0
        ),
        "t_ref": chosen["t_ref"],
        "residuals_hz": chosen["residuals_hz"],
        "fit_curve": {
            "t_orbit": t_dense.tolist(),
            "f_hz": f_curve.tolist(),
            "elev_deg": np.asarray(el_dense, dtype=float).tolist(),
        },
    }

    return Fix(
        beacon_id=obs[0].beacon_id,
        t_utc=t_mid,
        source="doppler",
        lat=chosen["lat"],
        lon=chosen["lon"],
        cov_en_m2=cov_en_inflated,
        sig_along_m=sig_along,
        sig_cross_m=sig_cross,
        ambiguity=ambiguity,
        alt=alt,
        quality=quality,
    )
