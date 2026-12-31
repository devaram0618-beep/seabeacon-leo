"""Typed Pydantic v2 data models shared across SeaBeacon-LEO modules (spec section 7)."""
from __future__ import annotations

from typing import Any, Literal

import numpy as np
from pydantic import BaseModel, ConfigDict, Field, field_serializer, field_validator

from seabeacon.rf.frame import Frame

ModeType = Literal["real", "hil", "virtual", "replay"]
AlertLevel = Literal["DETECTED", "LOCATED", "TRACKED"]
EnvSource = Literal["OPEN-METEO", "CACHE", "SYNTHETIC"]


def _as_ndarray(value: Any, shape: tuple[int, ...]) -> np.ndarray:
    arr = np.asarray(value, dtype=float)
    if arr.shape != shape:
        raise ValueError(f"Expected array shape {shape}, got {arr.shape}")
    return arr


class Packet(BaseModel):
    """Decoded or raw packet observation arriving at the receiver node."""

    model_config = ConfigDict(arbitrary_types_allowed=True)

    run_id: str
    t_host: float
    beacon_id: int
    seq: int
    ok: bool
    fei_hz: float
    rssi: float
    snr: float
    frame: Frame | None = None
    raw_hex: str = ""
    err_code: int | None = None


class FreqObs(BaseModel):
    """Epoch-averaged frequency observation fed to the blind Doppler solver."""

    beacon_id: int
    epoch_key: int
    t_orbit: float
    f_hz: float
    sigma_hz: float
    n_packets: int
    train_len: int
    t_host: float = 0.0
    elev_deg: float | None = None


class GnssFix(BaseModel):
    """Self-reported position carried inside a decoded frame (real GNSS or SIM)."""

    beacon_id: int
    t_utc: float
    lat: float
    lon: float
    hacc_m: float
    source: Literal["gnss", "sim"]


class Fix(BaseModel):
    """Position fix (GNSS or blind Doppler) with full anisotropic 2x2 ENU covariance."""

    model_config = ConfigDict(arbitrary_types_allowed=True)

    beacon_id: int
    t_utc: float
    source: Literal["gnss", "doppler"]
    lat: float
    lon: float
    cov_en_m2: np.ndarray
    sig_along_m: float
    sig_cross_m: float
    ambiguity: Literal["none", "resolved", "ambiguous"]
    alt: tuple[float, float] | None = None
    quality: dict[str, Any] = Field(default_factory=dict)

    @field_validator("cov_en_m2", mode="before")
    @classmethod
    def validate_cov(cls, v: Any) -> np.ndarray:
        return _as_ndarray(v, (2, 2))

    @field_serializer("cov_en_m2")
    def serialize_cov(self, v: np.ndarray) -> list[list[float]]:
        return v.tolist()


class Insufficient(BaseModel):
    """Returned by the blind solver when geometry/observations do not meet gates."""

    reason: str
    n_epochs: int = 0
    span_s: float = 0.0
    max_elev_deg: float | None = None


class TrackState(BaseModel):
    """EKF state [E, N, bE, bN] in local ENU tangent plane plus geodetic coordinates."""

    model_config = ConfigDict(arbitrary_types_allowed=True)

    beacon_id: int
    t_utc: float
    x: np.ndarray
    P: np.ndarray
    lat: float
    lon: float
    ve_mps: float = 0.0
    vn_mps: float = 0.0
    discontinuity: bool = False

    @field_validator("x", mode="before")
    @classmethod
    def validate_x(cls, v: Any) -> np.ndarray:
        return _as_ndarray(v, (4,))

    @field_validator("P", mode="before")
    @classmethod
    def validate_p(cls, v: Any) -> np.ndarray:
        return _as_ndarray(v, (4, 4))

    @field_serializer("x", "P")
    def serialize_arr(self, v: np.ndarray) -> list[Any]:
        return v.tolist()


class Forecast(BaseModel):
    """Probabilistic search-area forecast for a single lead time."""

    beacon_id: int
    issued_utc: float
    lead_h: float
    polygons: dict[str, dict[str, Any]]
    area_km2: dict[str, float]
    ellipse: dict[str, Any]
    n_particles: int
    env_source: str
    branch: str = "primary"


class EnvVector(BaseModel):
    """Ambient ocean current (u_c, v_c) and 10 m wind (u_w, v_w) blowing TOWARDS in m/s (E, N)."""

    t_utc: float
    lat: float
    lon: float
    u_c: float
    v_c: float
    u_w: float
    v_w: float
    source: EnvSource


class LinkStats(BaseModel):
    """Rolling RF link quality statistics."""

    total_rx: int = 0
    ok_packets: int = 0
    bad_crc_packets: int = 0
    per: float = 0.0
    last_rssi: float | None = None
    last_snr: float | None = None
    last_fei_hz: float | None = None
    per_by_rssi_bin: dict[str, dict[str, float | int]] = Field(default_factory=dict)


class AlertEvent(BaseModel):
    """Rescue alert emitted on state transitions."""

    run_id: str
    beacon_id: int
    t_utc: float
    level: AlertLevel
    message: str
    ack_state: str = "unacked"


class SerialEvent(BaseModel):
    """Raw JSON event received from beacon or receiver serial link, stamped on arrival."""

    node: Literal["beacon", "receiver"]
    t_host_ns: int
    t_host: float
    payload: dict[str, Any]
    raw_line: str = ""
