"""SGP4 TLE wrapper with TEME->ECEF GMST conversion and labelled circular-orbit fallback."""
from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

import numpy as np
from sgp4.api import Satrec

from seabeacon.common.geo import EARTH_MEAN_RADIUS_M
from seabeacon.common.time import gmst_rad

OMEGA_EARTH_RAD_S = 7.2921159e-5
MU_EARTH = 3.986004418e14


class OrbitModel(Protocol):
    """Common interface for SGP4 and circular-orbit fallback propagators."""

    source: str
    name: str

    def state_ecef(self, t_unix: float | np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """Return (position_m, velocity_m_s) in ECEF frame for scalar or 1D array timestamps."""
        ...


@dataclass(frozen=True)
class TleOrbitModel:
    """Real SGP4 propagator converting TEME states to ECEF via GMST."""

    satrec: Satrec
    name: str = "LEO-SAT"
    source: str = "SGP4"

    def state_ecef(self, t_unix: float | np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        t_arr = np.asarray(t_unix, dtype=float)
        scalar = t_arr.ndim == 0
        t_flat = np.atleast_1d(t_arr)

        # Split Unix time into Julian date integer + fraction for best sgp4 precision
        jd_total = t_flat / 86400.0 + 2440587.5
        jd = np.floor(jd_total)
        fr = jd_total - jd
        err, r_km, v_km_s = self.satrec.sgp4_array(jd, fr)
        if np.any(err != 0):
            bad = int(err[err != 0][0])
            raise RuntimeError(f"SGP4 propagation error code {bad}")

        r_teme = r_km * 1000.0
        v_teme = v_km_s * 1000.0

        # GMST rotation TEME -> ECEF around Z-axis
        gmst = np.array([gmst_rad(float(ts)) for ts in t_flat], dtype=float)
        cg = np.cos(gmst)
        sg = np.sin(gmst)

        rx = cg * r_teme[:, 0] + sg * r_teme[:, 1]
        ry = -sg * r_teme[:, 0] + cg * r_teme[:, 1]
        rz = r_teme[:, 2]
        r_ecef = np.stack([rx, ry, rz], axis=-1)

        vx_rot = cg * v_teme[:, 0] + sg * v_teme[:, 1]
        vy_rot = -sg * v_teme[:, 0] + cg * v_teme[:, 1]
        vz_rot = v_teme[:, 2]
        # Subtract Earth rotation omega_e x r_ecef = [-w*ry, w*rx, 0]
        vx = vx_rot + OMEGA_EARTH_RAD_S * ry
        vy = vy_rot - OMEGA_EARTH_RAD_S * rx
        vz = vz_rot
        v_ecef = np.stack([vx, vy, vz], axis=-1)

        if scalar:
            return r_ecef[0], v_ecef[0]
        return r_ecef, v_ecef


@dataclass(frozen=True)
class CircularOrbitModel:
    """Analytic circular-orbit fallback (matches tools/reference_sims/sim_doppler.py)."""

    alt_m: float = 850_000.0
    inc_deg: float = 98.7
    raan_rad: float = 0.0
    u0_rad: float = 0.0
    t0_unix: float = 0.0
    name: str = "CIRCULAR-850KM"
    source: str = "CIRCULAR_FALLBACK"

    def state_ecef(self, t_unix: float | np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        t_arr = np.asarray(t_unix, dtype=float)
        scalar = t_arr.ndim == 0
        dt = np.atleast_1d(t_arr) - self.t0_unix

        a = EARTH_MEAN_RADIUS_M + self.alt_m
        n = math.sqrt(MU_EARTH / (a**3))
        u = self.u0_rad + n * dt
        inc = math.radians(self.inc_deg)
        ci, si = math.cos(inc), math.sin(inc)
        cr, sr = math.cos(self.raan_rad), math.sin(self.raan_rad)

        xo, yo = a * np.cos(u), a * np.sin(u)
        vxo, vyo = -a * n * np.sin(u), a * n * np.cos(u)

        x = cr * xo - sr * ci * yo
        y = sr * xo + cr * ci * yo
        z = si * yo
        vx_i = cr * vxo - sr * ci * vyo
        vy_i = sr * vxo + cr * ci * vyo
        vz_i = si * vyo

        th = OMEGA_EARTH_RAD_S * dt
        ct, st = np.cos(th), np.sin(th)

        rx = ct * x + st * y
        ry = -st * x + ct * y
        rz = z
        r_ecef = np.stack([rx, ry, rz], axis=-1)

        vx = ct * vx_i + st * vy_i + OMEGA_EARTH_RAD_S * ry
        vy = -st * vx_i + ct * vy_i - OMEGA_EARTH_RAD_S * rx
        vz = vz_i
        v_ecef = np.stack([vx, vy, vz], axis=-1)

        if scalar:
            return r_ecef[0], v_ecef[0]
        return r_ecef, v_ecef


def load_tle(tle_path: str | Path) -> TleOrbitModel:
    """Load a 2-line or 3-line TLE file into a TleOrbitModel."""
    p = Path(tle_path)
    if not p.is_file():
        raise FileNotFoundError(f"TLE file not found: {p}")
    lines = [ln.strip() for ln in p.read_text(encoding="utf-8").splitlines() if ln.strip() and not ln.strip().startswith("#")]
    if len(lines) >= 3 and lines[1].startswith("1 ") and lines[2].startswith("2 "):
        name, l1, l2 = lines[0], lines[1], lines[2]
    elif len(lines) >= 2 and lines[0].startswith("1 ") and lines[1].startswith("2 "):
        name, l1, l2 = "LEO-SAT", lines[0], lines[1]
    else:
        raise ValueError(f"Unrecognised TLE format in {p}")
    sat = Satrec.twoline2rv(l1, l2)
    return TleOrbitModel(satrec=sat, name=name, source="SGP4")


def load_orbit_or_fallback(tle_path: str | Path | None) -> OrbitModel:
    """Load TLE if available, otherwise return clearly labelled CircularOrbitModel."""
    if tle_path is not None and Path(tle_path).is_file():
        return load_tle(tle_path)
    return CircularOrbitModel()
