"""Environment service (M8, spec section 11): Open-Meteo wind & ocean currents, cache, synthetic fallback."""
from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

import httpx
import numpy as np

from seabeacon.common.config import EnvCfg, resolve_path
from seabeacon.common.logging import get_logger
from seabeacon.common.time import iso_to_unix
from seabeacon.common.types import EnvSource, EnvVector

logger = get_logger("drift.env_service")

OPEN_METEO_FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
OPEN_METEO_MARINE_URL = "https://marine-api.open-meteo.com/v1/marine"
ATTRIBUTION = "Weather/marine data by Open-Meteo.com (CC BY 4.0) when live; SYNTHETIC fallback when offline."


def wind_from_to_uv(speed_mps: float, dir_from_deg: float) -> tuple[float, float]:
    """Convert meteorological wind (FROM direction, 0=N, 90=E) to (u_east, v_north) blowing TOWARDS."""
    to_rad = math.radians((dir_from_deg + 180.0) % 360.0)
    return speed_mps * math.sin(to_rad), speed_mps * math.cos(to_rad)


def current_to_uv(speed_mps: float, dir_to_deg: float) -> tuple[float, float]:
    """Convert oceanographic current (TO direction, 0=N, 90=E) to (u_east, v_north) m/s."""
    to_rad = math.radians(dir_to_deg % 360.0)
    return speed_mps * math.sin(to_rad), speed_mps * math.cos(to_rad)


class EnvProvider(Protocol):
    source: EnvSource

    def sample(self, t_utc: float, lat_deg: float, lon_deg: float) -> EnvVector: ...


@dataclass
class SyntheticEnvField:
    """Smooth analytic Bay-of-Bengal-like synthetic wind/current field labelled SYNTHETIC."""

    base_wind_mps: float = 7.2
    base_wind_to_deg: float = 225.0
    wind_phase_rad: float = 0.4
    base_current_u: float = 0.20
    base_current_v: float = 0.08
    ref_lat_deg: float = 13.0
    ref_lon_deg: float = 82.0
    source: EnvSource = "SYNTHETIC"

    def sample(self, t_utc: float, lat_deg: float, lon_deg: float) -> EnvVector:
        # Diurnal breeze + gentle spatial curl
        w_spd = self.base_wind_mps + 1.8 * math.sin(2.0 * math.pi * t_utc / 86400.0 + self.wind_phase_rad)
        w_dir = self.base_wind_to_deg + 20.0 * math.sin(2.0 * math.pi * t_utc / (1.5 * 86400.0))
        w_rad = math.radians(w_dir)
        u_w = w_spd * math.sin(w_rad)
        v_w = w_spd * math.cos(w_rad)

        dy_m = (lat_deg - self.ref_lat_deg) * 111_320.0
        dx_m = (lon_deg - self.ref_lon_deg) * 111_320.0 * math.cos(math.radians(self.ref_lat_deg))
        tide_u = 0.10 * math.cos(2.0 * math.pi * t_utc / 44_712.0)
        tide_v = 0.10 * math.sin(2.0 * math.pi * t_utc / 44_712.0)
        grad_u = 2.0e-7 * dy_m
        grad_v = -2.0e-7 * dx_m
        return EnvVector(
            t_utc=t_utc,
            lat=lat_deg,
            lon=lon_deg,
            u_c=self.base_current_u + tide_u + grad_u,
            v_c=self.base_current_v + tide_v + grad_v,
            u_w=u_w,
            v_w=v_w,
            source="SYNTHETIC",
        )


@dataclass
class GridEnvField:
    """Bilinear (lat, lon) + linear (time) interpolator over cached/fetched Open-Meteo grid."""

    lats: np.ndarray
    lons: np.ndarray
    times_utc: np.ndarray
    u_c: np.ndarray  # (T, Lat, Lon)
    v_c: np.ndarray
    u_w: np.ndarray
    v_w: np.ndarray
    source: EnvSource = "OPEN-METEO"

    def _interp_3d(self, arr: np.ndarray, t_utc: float, lat: float, lon: float) -> float:
        # Time index
        t_c = float(np.clip(t_utc, self.times_utc[0], self.times_utc[-1]))
        it = int(np.searchsorted(self.times_utc, t_c, side="right") - 1)
        it = max(0, min(it, len(self.times_utc) - 2)) if len(self.times_utc) > 1 else 0
        if len(self.times_utc) > 1:
            dt = self.times_utc[it + 1] - self.times_utc[it]
            wt = (t_c - self.times_utc[it]) / dt if dt > 0 else 0.0
            slc = (1.0 - wt) * arr[it] + wt * arr[it + 1]
        else:
            slc = arr[0]

        # Bilinear spatial interp
        if len(self.lats) == 1 or len(self.lons) == 1:
            return float(slc[0, 0])
        la = float(np.clip(lat, self.lats[0], self.lats[-1]))
        lo = float(np.clip(lon, self.lons[0], self.lons[-1]))
        il = max(0, min(int(np.searchsorted(self.lats, la, side="right") - 1), len(self.lats) - 2))
        io = max(0, min(int(np.searchsorted(self.lons, lo, side="right") - 1), len(self.lons) - 2))
        wl = (la - self.lats[il]) / max(self.lats[il + 1] - self.lats[il], 1e-9)
        wo = (lo - self.lons[io]) / max(self.lons[io + 1] - self.lons[io], 1e-9)
        v00, v01 = float(slc[il, io]), float(slc[il, io + 1])
        v10, v11 = float(slc[il + 1, io]), float(slc[il + 1, io + 1])
        return (1.0 - wl) * ((1.0 - wo) * v00 + wo * v01) + wl * ((1.0 - wo) * v10 + wo * v11)

    def sample(self, t_utc: float, lat_deg: float, lon_deg: float) -> EnvVector:
        return EnvVector(
            t_utc=t_utc,
            lat=lat_deg,
            lon=lon_deg,
            u_c=self._interp_3d(self.u_c, t_utc, lat_deg, lon_deg),
            v_c=self._interp_3d(self.v_c, t_utc, lat_deg, lon_deg),
            u_w=self._interp_3d(self.u_w, t_utc, lat_deg, lon_deg),
            v_w=self._interp_3d(self.v_w, t_utc, lat_deg, lon_deg),
            source=self.source,
        )


def _cache_file(cache_dir: Path, lat: float, lon: float, days: int) -> Path:
    key = f"openmeteo_{lat:.2f}_{lon:.2f}_{days}d"
    h = hashlib.sha1(key.encode("utf-8")).hexdigest()[:10]
    return cache_dir / f"{key}_{h}.json"


def _parse_open_meteo_payload(wind_json: dict, marine_json: dict, lat: float, lon: float, source: EnvSource) -> GridEnvField:
    wh = wind_json["hourly"]
    mh = marine_json["hourly"]
    times = [iso_to_unix(ts) for ts in wh["time"]]
    ws = wh["wind_speed_10m"]
    wd = wh["wind_direction_10m"]
    cs = mh["ocean_current_velocity"]
    cd = mh["ocean_current_direction"]
    n = min(len(times), len(ws), len(wd), len(cs), len(cd))
    u_w = np.zeros((n, 1, 1), dtype=float)
    v_w = np.zeros((n, 1, 1), dtype=float)
    u_c = np.zeros((n, 1, 1), dtype=float)
    v_c = np.zeros((n, 1, 1), dtype=float)
    for i in range(n):
        uw_i, vw_i = wind_from_to_uv(float(ws[i] or 0.0), float(wd[i] or 0.0))
        uc_i, vc_i = current_to_uv(float(cs[i] or 0.0), float(cd[i] or 0.0))
        u_w[i, 0, 0], v_w[i, 0, 0] = uw_i, vw_i
        u_c[i, 0, 0], v_c[i, 0, 0] = uc_i, vc_i
    return GridEnvField(
        lats=np.array([lat], dtype=float),
        lons=np.array([lon], dtype=float),
        times_utc=np.array(times[:n], dtype=float),
        u_c=u_c,
        v_c=v_c,
        u_w=u_w,
        v_w=v_w,
        source=source,
    )


class EnvService:
    """Fetches Open-Meteo wind & marine currents with disk cache and SYNTHETIC fallback."""

    def __init__(self, cfg: EnvCfg, *, client: httpx.Client | None = None) -> None:
        self.cfg = cfg
        self.cache_dir = resolve_path(cfg.cache_dir)
        self._client = client

    def load_field(
        self,
        lat_deg: float,
        lon_deg: float,
        *,
        forecast_days: int = 2,
        offline: bool = False,
    ) -> EnvProvider:
        cpath = _cache_file(self.cache_dir, lat_deg, lon_deg, forecast_days)

        if not offline:
            try:
                client = self._client or httpx.Client(timeout=self.cfg.timeout_s)
                close_after = self._client is None
                try:
                    rw = client.get(
                        OPEN_METEO_FORECAST_URL,
                        params={
                            "latitude": lat_deg,
                            "longitude": lon_deg,
                            "hourly": "wind_speed_10m,wind_direction_10m",
                            "wind_speed_unit": "ms",
                            "forecast_days": forecast_days,
                        },
                    )
                    rw.raise_for_status()
                    rm = client.get(
                        OPEN_METEO_MARINE_URL,
                        params={
                            "latitude": lat_deg,
                            "longitude": lon_deg,
                            "hourly": "ocean_current_velocity,ocean_current_direction",
                            "wind_speed_unit": "ms",
                            "forecast_days": forecast_days,
                        },
                    )
                    rm.raise_for_status()
                    w_json = rw.json()
                    m_json = rm.json()
                finally:
                    if close_after:
                        client.close()
                self.cache_dir.mkdir(parents=True, exist_ok=True)
                cpath.write_text(
                    json.dumps({"wind": w_json, "marine": m_json, "attribution": ATTRIBUTION}, indent=2),
                    encoding="utf-8",
                )
                return _parse_open_meteo_payload(w_json, m_json, lat_deg, lon_deg, source="OPEN-METEO")
            except (httpx.HTTPError, ValueError, KeyError) as exc:
                logger.warning("Open-Meteo fetch failed (%s); falling back to cache/synthetic", exc)

        if cpath.is_file():
            cached = json.loads(cpath.read_text(encoding="utf-8"))
            return _parse_open_meteo_payload(cached["wind"], cached["marine"], lat_deg, lon_deg, source="CACHE")

        if self.cfg.fallback == "cache_only":
            raise RuntimeError(f"No cached environment data for ({lat_deg}, {lon_deg}) and fallback=cache_only")
        return SyntheticEnvField(ref_lat_deg=lat_deg, ref_lon_deg=lon_deg)
