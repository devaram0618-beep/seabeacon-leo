"""Leeway drift model (M9, spec section 10) backed by published OpenDrift OBJECTPROP.DAT."""
from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from seabeacon.common.config import resolve_path


@dataclass(frozen=True)
class LeewayClass:
    obj_key: str
    description: str
    dw_slope: float
    dw_offset_mps: float
    dw_std_mps: float
    cwr_slope: float
    cwr_offset_mps: float
    cwr_std_mps: float
    cwl_slope: float
    cwl_offset_mps: float
    cwl_std_mps: float
    source: str = "OpenDrift OBJECTPROP.DAT"


def load_leeway_class(class_name: str, json_path: str | Path = "config/leeway_classes.json") -> LeewayClass:
    """Load a published leeway object class (resolving aliases like fishing_vessel_default)."""
    p = resolve_path(json_path)
    if not p.is_file():
        raise FileNotFoundError(
            f"Leeway table {p} not found. Run `python tools/build_leeway_json.py` from OpenDrift OBJECTPROP.DAT."
        )
    data = json.loads(p.read_text(encoding="utf-8"))
    aliases = data.get("aliases", {})
    key = aliases.get(class_name, class_name)
    classes = data.get("classes", {})
    if key not in classes:
        raise KeyError(f"Leeway class '{class_name}' (resolved '{key}') not found in {p}")
    entry = classes[key]
    src = data.get("metadata", {}).get("source", "OpenDrift OBJECTPROP.DAT")
    return LeewayClass(
        obj_key=entry["obj_key"],
        description=entry["description"],
        dw_slope=float(entry["dw_slope"]),
        dw_offset_mps=float(entry["dw_offset_mps"]),
        dw_std_mps=float(entry["dw_std_mps"]),
        cwr_slope=float(entry["cwr_slope"]),
        cwr_offset_mps=float(entry["cwr_offset_mps"]),
        cwr_std_mps=float(entry["cwr_std_mps"]),
        cwl_slope=float(entry["cwl_slope"]),
        cwl_offset_mps=float(entry["cwl_offset_mps"]),
        cwl_std_mps=float(entry["cwl_std_mps"]),
        source=src,
    )


def leeway_velocity(
    u_c: float,
    v_c: float,
    u_w: float,
    v_w: float,
    coeff: LeewayClass,
    sign: float = 0.0,
) -> tuple[float, float]:
    """Return total drift velocity (u, v) m/s given current, 10 m wind (TOWARDS), and crosswind sign.

    sign = +1 uses right-of-downwind (rotated -90 deg from w_hat),
    sign = -1 uses left-of-downwind (rotated +90 deg from w_hat),
    sign = 0 gives nominal downwind-only expectation.
    Note: OBJECTPROP.DAT stores CWL slopes as negative values matching left-handed sign;
    taking abs(cwl_*) with explicit unit perpendicular keeps sign convention unambiguous.
    """
    spd = math.hypot(u_w, v_w)
    if spd < 1e-9:
        return u_c, v_c
    wx = u_w / spd
    wy = v_w / spd
    # Perpendicular unit vectors: left = (-wy, wx), right = (wy, -wx)
    l_dw = coeff.dw_offset_mps + coeff.dw_slope * spd
    if sign > 0:
        l_cw = coeff.cwr_offset_mps + coeff.cwr_slope * spd
        px, py = wy, -wx
    elif sign < 0:
        l_cw = -(coeff.cwl_offset_mps + coeff.cwl_slope * spd)
        px, py = -wy, wx
    else:
        l_cw = 0.0
        px, py = 0.0, 0.0
    return u_c + l_dw * wx + l_cw * px, v_c + l_dw * wy + l_cw * py


def leeway_velocity_batch(
    u_c: np.ndarray,
    v_c: np.ndarray,
    u_w: np.ndarray,
    v_w: np.ndarray,
    dw_slope: np.ndarray,
    dw_offset: np.ndarray,
    cw_slope: np.ndarray,
    cw_offset: np.ndarray,
    sign: np.ndarray,
) -> tuple[np.ndarray, np.ndarray]:
    """Vectorized leeway drift velocity (m/s) for particle ensembles."""
    spd = np.hypot(u_w, v_w)
    safe = np.where(spd > 1e-9, spd, 1.0)
    wx = np.where(spd > 1e-9, u_w / safe, 0.0)
    wy = np.where(spd > 1e-9, v_w / safe, 0.0)
    # Right-perpendicular (wy, -wx) scaled by sign in {-1, +1}
    l_dw = np.where(spd > 1e-9, dw_offset + dw_slope * spd, 0.0)
    l_cw = np.where(spd > 1e-9, cw_offset + cw_slope * spd, 0.0)
    px = sign * wy
    py = -sign * wx
    return u_c + l_dw * wx + l_cw * px, v_c + l_dw * wy + l_cw * py
