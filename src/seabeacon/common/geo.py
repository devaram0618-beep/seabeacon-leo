"""Geodetic utilities: WGS84 <-> ECEF <-> local ENU, distances, and covariance geometry."""
from __future__ import annotations

import math
from typing import Any

import numpy as np

# WGS84 ellipsoid constants
WGS84_A = 6_378_137.0
WGS84_F = 1.0 / 298.257223563
WGS84_B = WGS84_A * (1.0 - WGS84_F)
WGS84_E2 = 2.0 * WGS84_F - WGS84_F * WGS84_F
WGS84_EP2 = (WGS84_A * WGS84_A - WGS84_B * WGS84_B) / (WGS84_B * WGS84_B)
EARTH_MEAN_RADIUS_M = 6_371_000.0
CHI2_2_50 = 1.3862943611198906
CHI2_2_90 = 4.605170185988092
CHI2_2_95 = 5.991464547107979


def geodetic_to_ecef(
    lat_deg: float | np.ndarray,
    lon_deg: float | np.ndarray,
    alt_m: float | np.ndarray = 0.0,
) -> np.ndarray:
    """Convert WGS84 geodetic coordinates (deg, deg, m) to ECEF metres (..., 3)."""
    lat_b, lon_b, alt_b = np.broadcast_arrays(lat_deg, lon_deg, alt_m)
    lat = np.deg2rad(lat_b)
    lon = np.deg2rad(lon_b)
    sin_lat = np.sin(lat)
    cos_lat = np.cos(lat)
    sin_lon = np.sin(lon)
    cos_lon = np.cos(lon)
    n_val = WGS84_A / np.sqrt(1.0 - WGS84_E2 * sin_lat * sin_lat)
    x = (n_val + alt_b) * cos_lat * cos_lon
    y = (n_val + alt_b) * cos_lat * sin_lon
    z = (n_val * (1.0 - WGS84_E2) + alt_b) * sin_lat
    return np.stack([x, y, z], axis=-1)


def ecef_to_geodetic(ecef_m: np.ndarray) -> tuple[float, float, float] | tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Convert ECEF metres (..., 3) to WGS84 (lat_deg, lon_deg, alt_m) using Bowring's method."""
    arr = np.asarray(ecef_m, dtype=float)
    scalar = arr.ndim == 1
    if scalar:
        arr = arr[None, :]
    x, y, z = arr[..., 0], arr[..., 1], arr[..., 2]
    p = np.hypot(x, y)
    lon = np.arctan2(y, x)
    theta = np.arctan2(z * WGS84_A, p * WGS84_B)
    sin_t = np.sin(theta)
    cos_t = np.cos(theta)
    lat = np.arctan2(
        z + WGS84_EP2 * WGS84_B * sin_t**3,
        p - WGS84_E2 * WGS84_A * cos_t**3,
    )
    # Two Newton refinements for sub-millimetre accuracy at all altitudes
    for _ in range(2):
        sin_l = np.sin(lat)
        n_val = WGS84_A / np.sqrt(1.0 - WGS84_E2 * sin_l * sin_l)
        safe_cos = np.where(np.abs(np.cos(lat)) > 1e-6, np.cos(lat), 1.0)
        safe_sin = np.where(np.abs(sin_l) > 1e-12, np.abs(sin_l), 1.0)
        alt = np.where(np.abs(np.cos(lat)) > 1e-6, p / safe_cos - n_val, np.abs(z) / safe_sin - n_val * (1.0 - WGS84_E2))
        lat = np.arctan2(z, p * (1.0 - WGS84_E2 * n_val / (n_val + alt)))
    sin_l = np.sin(lat)
    cos_l = np.cos(lat)
    n_val = WGS84_A / np.sqrt(1.0 - WGS84_E2 * sin_l * sin_l)
    safe_cos = np.where(np.abs(cos_l) > 1e-6, cos_l, 1.0)
    safe_sin = np.where(np.abs(sin_l) > 1e-12, np.abs(sin_l), 1.0)
    alt = np.where(
        np.abs(cos_l) > 1e-6,
        p / safe_cos - n_val,
        np.abs(z) / safe_sin - n_val * (1.0 - WGS84_E2),
    )
    lat_deg = np.rad2deg(lat)
    lon_deg = np.rad2deg(lon)
    if scalar:
        return float(lat_deg[0]), float(lon_deg[0]), float(alt[0])
    return lat_deg, lon_deg, alt


def enu_basis(lat_deg: float, lon_deg: float) -> np.ndarray:
    """Return 3x3 rotation matrix whose rows are unit [East, North, Up] vectors in ECEF."""
    lat = math.radians(lat_deg)
    lon = math.radians(lon_deg)
    sl, cl = math.sin(lat), math.cos(lat)
    so, co = math.sin(lon), math.cos(lon)
    return np.array(
        [
            [-so, co, 0.0],
            [-sl * co, -sl * so, cl],
            [cl * co, cl * so, sl],
        ],
        dtype=float,
    )


def latlon_to_enu(
    lat_deg: float | np.ndarray,
    lon_deg: float | np.ndarray,
    ref_lat_deg: float,
    ref_lon_deg: float,
    alt_m: float | np.ndarray = 0.0,
    ref_alt_m: float = 0.0,
) -> tuple[float, float, float] | tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Convert WGS84 coordinates to local ENU metres relative to (ref_lat_deg, ref_lon_deg, ref_alt_m)."""
    p = geodetic_to_ecef(lat_deg, lon_deg, alt_m)
    p0 = geodetic_to_ecef(ref_lat_deg, ref_lon_deg, ref_alt_m)
    rot = enu_basis(ref_lat_deg, ref_lon_deg)
    diff = p - p0
    enu = diff @ rot.T
    if np.ndim(enu) == 1:
        return float(enu[0]), float(enu[1]), float(enu[2])
    return enu[..., 0], enu[..., 1], enu[..., 2]


def enu_to_latlon(
    east_m: float | np.ndarray,
    north_m: float | np.ndarray,
    ref_lat_deg: float,
    ref_lon_deg: float,
    up_m: float | np.ndarray = 0.0,
    ref_alt_m: float = 0.0,
) -> tuple[float, float, float] | tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Convert local ENU metres back to WGS84 (lat_deg, lon_deg, alt_m)."""
    p0 = geodetic_to_ecef(ref_lat_deg, ref_lon_deg, ref_alt_m)
    rot = enu_basis(ref_lat_deg, ref_lon_deg)
    e_b, n_b, u_b = np.broadcast_arrays(east_m, north_m, up_m)
    enu = np.stack([e_b, n_b, u_b], axis=-1)
    ecef = p0 + enu @ rot
    return ecef_to_geodetic(ecef)


def local_meter_scales(lat_deg: float) -> tuple[float, float]:
    """Return (meters_per_deg_lat, meters_per_deg_lon) on WGS84 at lat_deg."""
    lat = math.radians(lat_deg)
    sl = math.sin(lat)
    denom = math.sqrt(1.0 - WGS84_E2 * sl * sl)
    m_lat = math.radians(1.0) * WGS84_A * (1.0 - WGS84_E2) / (denom**3)
    m_lon = math.radians(1.0) * WGS84_A * math.cos(lat) / denom
    return m_lat, m_lon


def great_circle_distance_m(lat1_deg: float, lon1_deg: float, lat2_deg: float, lon2_deg: float) -> float:
    """Great-circle distance in metres (Haversine on mean Earth radius, matches reference sims)."""
    p1 = math.radians(lat1_deg)
    p2 = math.radians(lat2_deg)
    dp = math.radians(lat2_deg - lat1_deg)
    dl = math.radians(lon2_deg - lon1_deg)
    a = math.sin(dp / 2.0) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2.0) ** 2
    return 2.0 * EARTH_MEAN_RADIUS_M * math.asin(min(1.0, math.sqrt(a)))


def cov_latlon_to_enu_m2(cov_deg2: np.ndarray, lat_deg: float) -> np.ndarray:
    """Convert 2x2 covariance ordered [lat, lon] in deg^2 to [East, North] in m^2."""
    m_lat, m_lon = local_meter_scales(lat_deg)
    # J maps [dlat_deg, dlon_deg] -> [dE_m, dN_m]
    jac = np.array([[0.0, m_lon], [m_lat, 0.0]], dtype=float)
    cov_en = jac @ np.asarray(cov_deg2, dtype=float) @ jac.T
    return 0.5 * (cov_en + cov_en.T)


def cov_latlon_rad_to_enu_m2(cov_rad2: np.ndarray, lat_rad: float) -> np.ndarray:
    """Convert 2x2 covariance ordered [lat, lon] in rad^2 to [East, North] in m^2."""
    cov_deg2 = np.asarray(cov_rad2, dtype=float) * (180.0 / math.pi) ** 2
    return cov_latlon_to_enu_m2(cov_deg2, math.degrees(lat_rad))


def along_cross_track_sigma(cov_en_m2: np.ndarray, track_vec_en: np.ndarray) -> tuple[float, float]:
    """Project 2x2 ENU covariance onto along-track and cross-track unit axes."""
    norm = float(np.linalg.norm(track_vec_en))
    if norm < 1e-12:
        vals = np.maximum(np.linalg.eigvalsh(cov_en_m2), 0.0)
        return float(math.sqrt(vals[0])), float(math.sqrt(vals[1]))
    along = np.asarray(track_vec_en, dtype=float) / norm
    cross = np.array([-along[1], along[0]], dtype=float)
    var_along = max(0.0, float(along @ cov_en_m2 @ along))
    var_cross = max(0.0, float(cross @ cov_en_m2 @ cross))
    return math.sqrt(var_along), math.sqrt(var_cross)


def ellipse_params_from_cov(cov_en_m2: np.ndarray, p: float = 0.95) -> dict[str, Any]:
    """Compute Gaussian error ellipse parameters and area (km^2) for confidence level p."""
    c = 0.5 * (np.asarray(cov_en_m2, dtype=float) + np.asarray(cov_en_m2, dtype=float).T)
    vals, vecs = np.linalg.eigh(c)
    vals = np.maximum(vals, 0.0)
    chi2_val = -2.0 * math.log(max(1.0 - p, 1e-12))
    semi_major_m = math.sqrt(chi2_val * float(vals[1]))
    semi_minor_m = math.sqrt(chi2_val * float(vals[0]))
    v_major = vecs[:, 1]
    # Angle measured CCW from East (math) and CW from North (bearing)
    angle_deg_ccw_east = math.degrees(math.atan2(float(v_major[1]), float(v_major[0])))
    bearing_deg_cw_north = (90.0 - angle_deg_ccw_east) % 360.0
    det = max(0.0, float(np.linalg.det(c)))
    area_km2 = math.pi * chi2_val * math.sqrt(det) / 1e6
    return {
        "p": p,
        "chi2": chi2_val,
        "semi_major_m": semi_major_m,
        "semi_minor_m": semi_minor_m,
        "angle_deg": angle_deg_ccw_east,
        "bearing_deg": bearing_deg_cw_north,
        "area_km2": area_km2,
    }


def ellipse_polygon_latlon(
    lat_deg: float,
    lon_deg: float,
    cov_en_m2: np.ndarray,
    p: float = 0.95,
    n_pts: int = 72,
) -> list[list[float]]:
    """Return closed GeoJSON-ordered [[lon, lat], ...] ring for the p-confidence covariance ellipse."""
    params = ellipse_params_from_cov(cov_en_m2, p=p)
    theta = np.linspace(0.0, 2.0 * math.pi, n_pts, endpoint=False)
    ang = math.radians(params["angle_deg"])
    ca, sa = math.cos(ang), math.sin(ang)
    lx = params["semi_major_m"] * np.cos(theta)
    ly = params["semi_minor_m"] * np.sin(theta)
    east = ca * lx - sa * ly
    north = sa * lx + ca * ly
    lats, lons, _ = enu_to_latlon(east, north, lat_deg, lon_deg)
    ring = [[float(lo), float(la)] for lo, la in zip(lons, lats, strict=True)]
    ring.append(ring[0])
    return ring
