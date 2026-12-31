"""Time helpers: monotonic host clock, UTC conversion, and 2026-01-01 frame epoch."""
from __future__ import annotations

import datetime as dt
import time

# Unix timestamp of 2026-01-01T00:00:00Z (frame utc_s origin per docs/PROTOCOLS.md)
UTC_EPOCH_2026: int = 1767225600
_EPOCH_2026_DT = dt.datetime(2026, 1, 1, 0, 0, 0, tzinfo=dt.UTC)


def mono_ns() -> int:
    """Host monotonic clock in nanoseconds."""
    return time.monotonic_ns()


def mono_s() -> float:
    """Host monotonic clock in float seconds."""
    return time.monotonic_ns() * 1e-9


def utc_now() -> float:
    """Current UTC Unix timestamp as float seconds."""
    return time.time()


def unix_to_epoch2026(unix_s: float) -> int:
    """Convert Unix UTC seconds to uint32 seconds since 2026-01-01T00:00:00Z (0 if before/unknown)."""
    if unix_s <= UTC_EPOCH_2026:
        return 0
    return min(0xFFFFFFFF, round(unix_s - UTC_EPOCH_2026))


def epoch2026_to_unix(utc_s: int) -> float:
    """Convert seconds since 2026-01-01T00:00:00Z to Unix UTC float seconds (0.0 if unknown)."""
    if utc_s <= 0:
        return 0.0
    return float(UTC_EPOCH_2026 + utc_s)


def unix_to_iso(unix_s: float) -> str:
    """Format Unix UTC timestamp as ISO-8601 Z string."""
    return dt.datetime.fromtimestamp(unix_s, tz=dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def iso_to_unix(iso_str: str) -> float:
    """Parse an ISO-8601 timestamp string into Unix UTC float seconds."""
    s = iso_str.strip()
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    parsed = dt.datetime.fromisoformat(s)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=dt.UTC)
    return parsed.timestamp()


def unix_to_datetime(unix_s: float) -> dt.datetime:
    """Return timezone-aware UTC datetime for Unix seconds."""
    return dt.datetime.fromtimestamp(unix_s, tz=dt.UTC)


def gmst_rad(unix_s: float) -> float:
    """Compute Greenwich Mean Sidereal Time (radians) from Unix UTC seconds (Vallado eq. 3-47)."""
    jd = unix_s / 86400.0 + 2440587.5
    t_ut1 = (jd - 2451545.0) / 36525.0
    theta_sec = (
        67310.54841
        + (876600.0 * 3600.0 + 8640184.812866) * t_ut1
        + 0.093104 * t_ut1 * t_ut1
        - 6.2e-6 * t_ut1 * t_ut1 * t_ut1
    )
    return ((theta_sec % 86400.0) / 86400.0) * 2.0 * 3.141592653589793
