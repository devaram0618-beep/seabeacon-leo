"""Ensemble drift forecaster (M11, spec section 10): 500 particles, RK4, 4%/h sign flips, HDR polygons."""
from __future__ import annotations

import math

import numpy as np

from seabeacon.common.config import DriftCfg, EkfCfg
from seabeacon.common.geo import enu_to_latlon
from seabeacon.common.types import Forecast, TrackState
from seabeacon.drift.areas import hdr_polygons_from_particles
from seabeacon.drift.env_service import EnvProvider
from seabeacon.drift.leeway import LeewayClass, leeway_velocity_batch


def run_ensemble(
    track: TrackState,
    env: EnvProvider,
    leeway_class: LeewayClass,
    drift_cfg: DriftCfg,
    ekf_cfg: EkfCfg,
    *,
    ref_lat_deg: float,
    ref_lon_deg: float,
    rng: np.random.Generator | None = None,
    branch: str = "primary",
    dt_s: float = 300.0,
) -> list[Forecast]:
    """Propagate N particles via RK4 from EKF posterior and return Forecasts at configured lead times."""
    gen = rng if rng is not None else np.random.default_rng(0)
    n = drift_cfg.n_particles

    # Draw initial [E, N, bE, bN] ensemble from EKF posterior
    p_sym = 0.5 * (track.P + track.P.T) + 1e-9 * np.eye(4)
    vals, vecs = np.linalg.eigh(p_sym)
    sqrt_p = vecs @ np.diag(np.sqrt(np.maximum(vals, 0.0)))
    init = track.x[None, :] + (sqrt_p @ gen.normal(size=(4, n))).T
    pos = init[:, :2].copy()
    bias = init[:, 2:].copy()

    # Per-particle environmental & leeway coefficient perturbations (spec §10 ASSUMPTIONS)
    dw_slope = np.maximum(0.0, leeway_class.dw_slope + gen.normal(0.0, 0.003, size=n))
    dw_offset = leeway_class.dw_offset_mps + gen.normal(0.0, leeway_class.dw_std_mps * 0.5, size=n)
    cw_slope = np.maximum(0.0, leeway_class.cwr_slope + gen.normal(0.0, 0.003, size=n))
    cw_offset = leeway_class.cwr_offset_mps + gen.normal(0.0, leeway_class.cwr_std_mps * 0.5, size=n)
    wind_spd_err = gen.normal(0.0, drift_cfg.wind_sigma_mps, size=n)
    wind_dir_err = np.deg2rad(gen.normal(0.0, drift_cfg.wind_dir_sigma_deg, size=n))
    cos_wd, sin_wd = np.cos(wind_dir_err), np.sin(wind_dir_err)
    curr_u_err = gen.normal(0.0, drift_cfg.current_sigma_mps, size=n)
    curr_v_err = gen.normal(0.0, drift_cfg.current_sigma_mps, size=n)
    sign = gen.choice(np.array([-1.0, 1.0]), size=n)

    def rhs(t_val: float, xy: np.ndarray, b_xy: np.ndarray) -> np.ndarray:
        # Sample environment at ensemble centroid (fast & accurate for tens-of-km spread)
        mean_e, mean_n = float(np.mean(xy[:, 0])), float(np.mean(xy[:, 1]))
        clat, clon, _ = enu_to_latlon(mean_e, mean_n, ref_lat_deg, ref_lon_deg)
        ev = env.sample(t_val, float(clat), float(clon))
        spd0 = math.hypot(ev.u_w, ev.v_w)
        if spd0 > 1e-6:
            scale = np.maximum(0.0, spd0 + wind_spd_err) / spd0
            uw_p = (ev.u_w * cos_wd - ev.v_w * sin_wd) * scale
            vw_p = (ev.u_w * sin_wd + ev.v_w * cos_wd) * scale
        else:
            uw_p = np.zeros(n)
            vw_p = np.zeros(n)
        uc_p = np.full(n, ev.u_c) + curr_u_err
        vc_p = np.full(n, ev.v_c) + curr_v_err
        u_tot, v_tot = leeway_velocity_batch(uc_p, vc_p, uw_p, vw_p, dw_slope, dw_offset, cw_slope, cw_offset, sign)
        return np.column_stack([u_tot + b_xy[:, 0], v_tot + b_xy[:, 1]])

    lead_hours = sorted(drift_cfg.lead_times_h)
    max_s = lead_hours[-1] * 3600.0
    next_idx = 0
    forecasts: list[Forecast] = []
    t_rel = 0.0
    flip_prob = drift_cfg.crosswind_flip_per_h * (dt_s / 3600.0)
    q_b_step = ekf_cfg.q_bias_mps * math.sqrt(dt_s / ekf_cfg.step_s)
    q_pos_step = ekf_cfg.q_pos_m * math.sqrt(dt_s / ekf_cfg.step_s)

    while t_rel < max_s + 1e-6 and next_idx < len(lead_hours):
        h = min(dt_s, lead_hours[next_idx] * 3600.0 - t_rel)
        if h > 1e-6:
            # Flip crosswind sign with configured hourly probability (USCG 4%/h)
            flips = gen.random(n) < flip_prob * (h / dt_s)
            sign = np.where(flips, -sign, sign)

            t_abs = track.t_utc + t_rel
            k1 = rhs(t_abs, pos, bias)
            k2 = rhs(t_abs + 0.5 * h, pos + 0.5 * h * k1, bias)
            k3 = rhs(t_abs + 0.5 * h, pos + 0.5 * h * k2, bias)
            k4 = rhs(t_abs + h, pos + h * k3, bias)
            pos = pos + (h / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
            pos = pos + gen.normal(0.0, q_pos_step * 0.5, size=pos.shape)
            bias = bias + gen.normal(0.0, q_b_step, size=bias.shape)
            t_rel += h

        if abs(t_rel - lead_hours[next_idx] * 3600.0) <= 1e-3:
            lead_h = lead_hours[next_idx]
            polys, areas, ell = hdr_polygons_from_particles(pos, ref_lat_deg, ref_lon_deg, probs=(0.50, 0.90, 0.95))
            forecasts.append(
                Forecast(
                    beacon_id=track.beacon_id,
                    issued_utc=track.t_utc,
                    lead_h=float(lead_h),
                    polygons=polys,
                    area_km2=areas,
                    ellipse=ell,
                    n_particles=n,
                    env_source=env.source,
                    branch=branch,
                )
            )
            next_idx += 1

    return forecasts
