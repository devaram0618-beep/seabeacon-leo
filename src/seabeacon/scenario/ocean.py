"""Synthetic drifting-ocean truth scenario (M15, spec §6): hidden leeway differs from forecast model."""
from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from seabeacon.common.geo import enu_to_latlon
from seabeacon.drift.env_service import SyntheticEnvField
from seabeacon.drift.leeway import LeewayClass, leeway_velocity


@dataclass
class OceanTruthResult:
    times_utc: np.ndarray
    east_m: np.ndarray
    north_m: np.ndarray
    lats: np.ndarray
    lons: np.ndarray
    hidden_leeway: LeewayClass
    truth_env: SyntheticEnvField
    forecast_env: SyntheticEnvField


def simulate_synthetic_ocean(
    seed: int,
    *,
    t0_utc: float,
    ref_lat_deg: float,
    ref_lon_deg: float,
    forecast_leeway: LeewayClass,
    duration_h: float = 24.0,
    dt_s: float = 300.0,
    crosswind_flip_per_h: float = 0.04,
) -> OceanTruthResult:
    """Generate a seeded drifting truth track whose leeway & environment differ from forecast."""
    rng = np.random.default_rng(seed)

    # Hidden truth environment
    w0 = float(rng.uniform(5.0, 10.0))
    wdir_to = float(rng.uniform(180.0, 270.0))
    ph = float(rng.uniform(0.0, 2.0 * math.pi))
    c0_u = float(rng.uniform(0.05, 0.35))
    c0_v = float(rng.uniform(-0.10, 0.20))
    truth_env = SyntheticEnvField(
        base_wind_mps=w0,
        base_wind_to_deg=wdir_to,
        wind_phase_rad=ph,
        base_current_u=c0_u,
        base_current_v=c0_v,
        ref_lat_deg=ref_lat_deg,
        ref_lon_deg=ref_lon_deg,
    )
    # Forecast environment includes realistic wind/current errors (spec §10 ASSUMPTIONS)
    forecast_env = SyntheticEnvField(
        base_wind_mps=max(0.5, w0 + float(rng.normal(0.0, 1.5))),
        base_wind_to_deg=wdir_to + float(rng.normal(0.0, 15.0)),
        wind_phase_rad=ph,
        base_current_u=c0_u + float(rng.normal(0.0, 0.07)),
        base_current_v=c0_v + float(rng.normal(0.0, 0.07)),
        ref_lat_deg=ref_lat_deg,
        ref_lon_deg=ref_lon_deg,
    )
    # Hidden leeway coefficients perturbed from forecast_leeway
    hidden_lw = LeewayClass(
        obj_key=f"{forecast_leeway.obj_key}_HIDDEN",
        description="SYNTHETIC hidden truth leeway coefficients",
        dw_slope=max(0.005, forecast_leeway.dw_slope + float(rng.normal(0.0, 0.006))),
        dw_offset_mps=forecast_leeway.dw_offset_mps + float(rng.normal(0.0, forecast_leeway.dw_std_mps * 0.25)),
        dw_std_mps=forecast_leeway.dw_std_mps,
        cwr_slope=max(0.0, forecast_leeway.cwr_slope + float(rng.normal(0.0, 0.003))),
        cwr_offset_mps=forecast_leeway.cwr_offset_mps,
        cwr_std_mps=forecast_leeway.cwr_std_mps,
        cwl_slope=min(0.0, forecast_leeway.cwl_slope + float(rng.normal(0.0, 0.003))),
        cwl_offset_mps=forecast_leeway.cwl_offset_mps,
        cwl_std_mps=forecast_leeway.cwl_std_mps,
        source="SYNTHETIC",
    )

    n_steps = round(duration_h * 3600.0 / dt_s)
    times = np.zeros(n_steps + 1, dtype=float)
    east = np.zeros(n_steps + 1, dtype=float)
    north = np.zeros(n_steps + 1, dtype=float)
    lats = np.zeros(n_steps + 1, dtype=float)
    lons = np.zeros(n_steps + 1, dtype=float)
    times[0] = t0_utc
    lats[0], lons[0] = ref_lat_deg, ref_lon_deg
    sgn = float(rng.choice([-1.0, 1.0]))

    for k in range(n_steps):
        t = t0_utc + k * dt_s
        if rng.random() < crosswind_flip_per_h * (dt_s / 3600.0):
            sgn = -sgn
        ev = truth_env.sample(t, lats[k], lons[k])
        u, v = leeway_velocity(ev.u_c, ev.v_c, ev.u_w, ev.v_w, hidden_lw, sign=sgn)
        east[k + 1] = east[k] + u * dt_s + float(rng.normal(0.0, 8.0))
        north[k + 1] = north[k] + v * dt_s + float(rng.normal(0.0, 8.0))
        times[k + 1] = t + dt_s
        la, lo, _ = enu_to_latlon(east[k + 1], north[k + 1], ref_lat_deg, ref_lon_deg)
        lats[k + 1], lons[k + 1] = float(la), float(lo)

    return OceanTruthResult(
        times_utc=times,
        east_m=east,
        north_m=north,
        lats=lats,
        lons=lons,
        hidden_leeway=hidden_lw,
        truth_env=truth_env,
        forecast_env=forecast_env,
    )
