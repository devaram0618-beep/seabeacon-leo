"""KDE highest-density search-area polygons (50/90/95%) via contourpy & shapely (M11)."""
from __future__ import annotations

import math
from typing import Any

import contourpy
import numpy as np
from scipy.stats import gaussian_kde
from shapely.geometry import Polygon, mapping
from shapely.ops import unary_union

from seabeacon.common.geo import ellipse_params_from_cov, ellipse_polygon_latlon, enu_to_latlon


def _ring_to_geojson_coords(ring_en: np.ndarray, ref_lat: float, ref_lon: float) -> list[list[float]]:
    lats, lons, _ = enu_to_latlon(ring_en[:, 0], ring_en[:, 1], ref_lat, ref_lon)
    coords = [[float(lo), float(la)] for lo, la in zip(lons, lats, strict=True)]
    if coords and coords[0] != coords[-1]:
        coords.append(coords[0])
    return coords


def hdr_polygons_from_particles(
    particles_en: np.ndarray,
    ref_lat_deg: float,
    ref_lon_deg: float,
    probs: tuple[float, ...] = (0.50, 0.90, 0.95),
    grid_n: int = 80,
) -> tuple[dict[str, dict[str, Any]], dict[str, float], dict[str, Any]]:
    """Compute KDE HDR GeoJSON polygons, areas (km^2), and Gaussian 95% ellipse."""
    pts = np.asarray(particles_en, dtype=float)
    mu = np.mean(pts, axis=0)
    cov = np.cov(pts.T)
    if cov.ndim == 0:
        cov = np.eye(2) * float(cov)
    cov = 0.5 * (cov + cov.T) + 1e-6 * np.eye(2)
    ell = ellipse_params_from_cov(cov, p=0.95)
    ell["center_lat"], ell["center_lon"], _ = enu_to_latlon(float(mu[0]), float(mu[1]), ref_lat_deg, ref_lon_deg)
    ell["ring_lonlat"] = ellipse_polygon_latlon(float(ell["center_lat"]), float(ell["center_lon"]), cov, p=0.95)

    # Fallback cleanly to Gaussian ellipse polygons if particle cloud is nearly singular
    try:
        kde = gaussian_kde(pts.T, bw_method="scott")
    except (ValueError, np.linalg.LinAlgError):
        kde = None

    polygons: dict[str, dict[str, Any]] = {}
    areas_km2: dict[str, float] = {}

    if kde is None:
        for p in probs:
            key = f"{p:.2f}"
            ring = ellipse_polygon_latlon(float(ell["center_lat"]), float(ell["center_lon"]), cov, p=p)
            ep = ellipse_params_from_cov(cov, p=p)
            polygons[key] = {"type": "Polygon", "coordinates": [ring]}
            areas_km2[key] = float(ep["area_km2"])
        return polygons, areas_km2, ell

    std_x = max(float(np.std(pts[:, 0])), 10.0)
    std_y = max(float(np.std(pts[:, 1])), 10.0)
    x_min, x_max = float(pts[:, 0].min() - 2.0 * std_x), float(pts[:, 0].max() + 2.0 * std_x)
    y_min, y_max = float(pts[:, 1].min() - 2.0 * std_y), float(pts[:, 1].max() + 2.0 * std_y)
    xs = np.linspace(x_min, x_max, grid_n)
    ys = np.linspace(y_min, y_max, grid_n)
    gx, gy = np.meshgrid(xs, ys)
    dx = (x_max - x_min) / (grid_n - 1)
    dy = (y_max - y_min) / (grid_n - 1)
    cell_area_m2 = dx * dy

    zz = kde(np.vstack([gx.ravel(), gy.ravel()])).reshape(gx.shape)
    flat_z = np.sort(zz.ravel())[::-1]
    cum_prob = np.cumsum(flat_z) * cell_area_m2
    total_mass = float(cum_prob[-1]) if len(cum_prob) else 1.0
    if total_mass > 0:
        cum_prob = cum_prob / total_mass

    cg = contourpy.contour_generator(x=xs, y=ys, z=zz)
    for p in probs:
        key = f"{p:.2f}"
        idx = int(np.searchsorted(cum_prob, p))
        idx = min(idx, len(flat_z) - 1)
        level = float(flat_z[idx])
        lines = cg.lines(level)
        polys: list[Polygon] = []
        for ln in lines:
            if len(ln) >= 4:
                poly = Polygon(ln)
                if not poly.is_valid:
                    poly = poly.buffer(0)
                if not poly.is_empty and poly.area > 0:
                    polys.append(poly)
        if not polys:
            ring = ellipse_polygon_latlon(float(ell["center_lat"]), float(ell["center_lon"]), cov, p=p)
            ep = ellipse_params_from_cov(cov, p=p)
            polygons[key] = {"type": "Polygon", "coordinates": [ring]}
            areas_km2[key] = float(ep["area_km2"])
            continue

        merged = unary_union(polys)
        area_km2 = float(merged.area) / 1e6
        areas_km2[key] = area_km2 if math.isfinite(area_km2) else 0.0

        # Convert ENU shapely geometry to WGS84 GeoJSON
        if merged.geom_type == "Polygon":
            ext = _ring_to_geojson_coords(np.asarray(merged.exterior.coords), ref_lat_deg, ref_lon_deg)
            holes = [_ring_to_geojson_coords(np.asarray(h.coords), ref_lat_deg, ref_lon_deg) for h in merged.interiors]
            polygons[key] = {"type": "Polygon", "coordinates": [ext, *holes]}
        else:
            coords_list = []
            for sub in merged.geoms:
                if sub.geom_type == "Polygon" and sub.area > 0:
                    ext = _ring_to_geojson_coords(np.asarray(sub.exterior.coords), ref_lat_deg, ref_lon_deg)
                    holes = [_ring_to_geojson_coords(np.asarray(h.coords), ref_lat_deg, ref_lon_deg) for h in sub.interiors]
                    coords_list.append([ext, *holes])
            polygons[key] = mapping(Polygon()) if not coords_list else {"type": "MultiPolygon", "coordinates": coords_list}
    return polygons, areas_km2, ell
