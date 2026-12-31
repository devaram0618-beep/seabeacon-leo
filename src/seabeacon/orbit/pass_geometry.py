"""Pass geometry: range-rate, Doppler shift, elevation, and pass finder."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from seabeacon.common.geo import geodetic_to_ecef
from seabeacon.orbit.sgp4_wrap import OrbitModel

SPEED_OF_LIGHT = 299_792_458.0


@dataclass(frozen=True)
class PassWindow:
    """Contiguous visible satellite pass above the elevation mask."""

    start_unix: float
    tca_unix: float
    end_unix: float
    max_elev_deg: float
    duration_s: float
    orbit_source: str


def range_rate_and_elevation(
    t_unix: float | np.ndarray,
    lat_deg: float,
    lon_deg: float,
    orbit: OrbitModel,
    alt_m: float = 0.0,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Compute (range_rate_mps, range_m, elevation_deg) in ECEF for a stationary target."""
    r_sat, v_sat = orbit.state_ecef(t_unix)
    r_sat = np.atleast_2d(r_sat)
    v_sat = np.atleast_2d(v_sat)

    p_b = geodetic_to_ecef(lat_deg, lon_deg, alt_m)
    diff = r_sat - p_b[None, :]
    rho = np.linalg.norm(diff, axis=-1)
    # Analytic range rate: (r_s - x_b) . v_s / |r_s - x_b| (beacon stationary in ECEF)
    rhodot = np.sum(diff * v_sat, axis=-1) / np.maximum(rho, 1e-6)
    up = p_b / np.linalg.norm(p_b)
    sin_el = np.clip((diff @ up) / np.maximum(rho, 1e-6), -1.0, 1.0)
    elev_deg = np.rad2deg(np.arcsin(sin_el))
    if np.ndim(t_unix) == 0:
        return float(rhodot[0]), float(rho[0]), float(elev_deg[0])
    return rhodot, rho, elev_deg


def doppler(
    t_orbit: float | np.ndarray,
    lat_deg: float,
    lon_deg: float,
    orbit: OrbitModel,
    f0_hz: float,
    alt_m: float = 0.0,
) -> tuple[np.ndarray | float, np.ndarray | float]:
    """Return (f_doppler_hz, elevation_deg) matching spec section 7/9."""
    rhodot, _, elev_deg = range_rate_and_elevation(t_orbit, lat_deg, lon_deg, orbit, alt_m=alt_m)
    f_d = -(f0_hz / SPEED_OF_LIGHT) * rhodot
    return f_d, elev_deg


def find_passes(
    lat_deg: float,
    lon_deg: float,
    orbit: OrbitModel,
    start_unix: float,
    horizon_s: float = 48.0 * 3600.0,
    step_s: float = 10.0,
    mask_deg: float = 5.0,
) -> list[PassWindow]:
    """Search [start_unix, start_unix + horizon_s] for passes exceeding mask_deg."""
    t_grid = np.arange(start_unix, start_unix + horizon_s + step_s, step_s, dtype=float)
    _, _, el = range_rate_and_elevation(t_grid, lat_deg, lon_deg, orbit)
    vis = np.where(el >= mask_deg)[0]
    if len(vis) == 0:
        return []

    splits = np.where(np.diff(vis) > 1)[0] + 1
    segments = np.split(vis, splits)
    passes: list[PassWindow] = []
    for seg in segments:
        if len(seg) < 2:
            continue
        seg_el = el[seg]
        k_local = int(np.argmax(seg_el))
        t_tca_coarse = float(t_grid[seg[k_local]])
        # Refine TCA on 1 s grid
        t_fine = np.arange(max(start_unix, t_tca_coarse - step_s), t_tca_coarse + step_s + 1.0, 1.0)
        _, _, el_fine = range_rate_and_elevation(t_fine, lat_deg, lon_deg, orbit)
        k_fine = int(np.argmax(el_fine))
        t_start = float(t_grid[seg[0]])
        t_end = float(t_grid[seg[-1]])
        passes.append(
            PassWindow(
                start_unix=t_start,
                tca_unix=float(t_fine[k_fine]),
                end_unix=t_end,
                max_elev_deg=float(el_fine[k_fine]),
                duration_s=t_end - t_start,
                orbit_source=orbit.source,
            )
        )
    return passes


def select_best_pass(
    passes: list[PassWindow],
    target_min_elev_deg: float = 20.0,
    target_max_elev_deg: float = 65.0,
    preferred_elev_deg: float = 40.0,
) -> PassWindow | None:
    """Pick a well-conditioned pass inside [target_min, target_max], closest to preferred."""
    good = [p for p in passes if target_min_elev_deg <= p.max_elev_deg <= target_max_elev_deg]
    pool = good if good else passes
    if not pool:
        return None
    return min(pool, key=lambda p: abs(p.max_elev_deg - preferred_elev_deg))
