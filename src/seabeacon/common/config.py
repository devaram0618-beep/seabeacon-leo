"""Configuration loading and strict schema validation for SeaBeacon-LEO."""
from __future__ import annotations

import copy
import os
import secrets
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

ISM_MIN_HZ = 433_050_000.0
ISM_MAX_HZ = 434_790_000.0


class ConfigError(ValueError):
    """Raised when configuration is missing keys or violates safety/schema rules."""


def repo_root() -> Path:
    """Return the repository root containing config/default.yaml."""
    here = Path(__file__).resolve()
    for parent in here.parents:
        if (parent / "config" / "default.yaml").is_file():
            return parent
    return Path.cwd()


class RunCfg(BaseModel):
    model_config = ConfigDict(extra="forbid")
    mode: Literal["real", "hil", "virtual", "replay"] = "virtual"
    data_dir: str = "data"


class NodeCfg(BaseModel):
    model_config = ConfigDict(extra="forbid")
    beacon_port: str = "auto"
    receiver_port: str = "auto"
    baud: int = Field(default=115200, ge=9600, le=2_000_000)


class RadioCfg(BaseModel):
    model_config = ConfigDict(extra="forbid")
    nominal_hz: float = 433_920_000.0
    sf: int = Field(default=9, ge=7, le=12)
    bw_khz: Literal[62.5, 125.0, 250.0] = 125.0
    cr: int = Field(default=5, ge=5, le=8)
    tx_power_dbm: int = Field(default=8, ge=2, le=17)
    fei_sign: Literal[-1, 1] = 1
    fei_lsb_hz: float = Field(default=0.131, gt=0.0)
    fstep_hz: float = Field(default=32_000_000.0 / (1 << 19), gt=0.0)

    @field_validator("nominal_hz")
    @classmethod
    def check_ism_band(cls, v: float) -> float:
        if not (ISM_MIN_HZ <= v <= ISM_MAX_HZ):
            raise ValueError(
                f"radio.nominal_hz={v:.1f} Hz is outside permitted 433.05-434.79 MHz band"
            )
        return float(v)


class TimingCfg(BaseModel):
    model_config = ConfigDict(extra="forbid")
    serial_latency_ms: float = Field(default=15.0, ge=0.0, le=5000.0)
    host_clock: Literal["monotonic"] = "monotonic"


class HilCfg(BaseModel):
    model_config = ConfigDict(extra="forbid")
    epoch_interval_s: float = Field(default=12.0, gt=0.0)
    train_len: int = Field(default=4, ge=1, le=15)
    guard_s: float = Field(default=0.05, ge=0.0, le=5.0)
    duty_cycle_limit: float = Field(default=0.10, gt=0.0, le=0.10)
    elevation_mask_deg: float = Field(default=5.0, ge=0.0, le=60.0)
    time_compression: float = Field(default=1.0, ge=1.0)


class LatLonCfg(BaseModel):
    model_config = ConfigDict(extra="forbid")
    lat: float = Field(ge=-90.0, le=90.0)
    lon: float = Field(ge=-180.0, le=180.0)


class PassCfg(BaseModel):
    model_config = ConfigDict(extra="forbid")
    tle_file: str = "config/tle/default.tle"
    pass_start_utc: str | float = "auto"
    truth_position: LatLonCfg


class VirtualRadioCfg(BaseModel):
    model_config = ConfigDict(extra="forbid")
    crystal_bias_sd_hz: float = Field(default=3000.0, ge=0.0)
    crystal_drift_sd_hz_s: float = Field(default=0.02, ge=0.0)
    fei_noise_sd_hz: float = Field(default=10.0, ge=0.0)
    fei_step_hz: float = Field(default=0.131, ge=0.0)
    packet_error_rate: float = Field(default=0.02, ge=0.0, lt=1.0)


class SolverCfg(BaseModel):
    model_config = ConfigDict(extra="forbid")
    min_epochs: int = Field(default=4, ge=4)
    min_span_s: float = Field(default=300.0, gt=0.0)
    max_elevation_gate_deg: float = Field(default=75.0, gt=0.0, le=90.0)
    min_elevation_gate_deg: float = Field(default=10.0, ge=0.0, lt=90.0)
    fit_drift: bool = True
    sigma_fei_hz: float = Field(default=10.0, gt=0.0)
    residual_gate_sigma: float = Field(default=3.0, gt=0.0)
    c_ls: float = Field(default=1.5, ge=1.0)


class EkfCfg(BaseModel):
    model_config = ConfigDict(extra="forbid")
    step_s: float = Field(default=300.0, gt=0.0)
    q_pos_m: float = Field(default=15.0, gt=0.0)
    q_bias_mps: float = Field(default=0.0035, gt=0.0)
    p0_bias_mps: float = Field(default=0.10, gt=0.0)
    gate_chi2: float = Field(default=13.8, gt=0.0)
    c_ekf: float = Field(default=1.0, ge=1.0)


class DriftCfg(BaseModel):
    model_config = ConfigDict(extra="forbid")
    object_class: str = "fishing_vessel_default"
    leeway_json: str = "config/leeway_classes.json"
    crosswind_flip_per_h: float = Field(default=0.04, ge=0.0, le=1.0)
    wind_sigma_mps: float = Field(default=1.5, ge=0.0)
    wind_dir_sigma_deg: float = Field(default=15.0, ge=0.0)
    current_sigma_mps: float = Field(default=0.07, ge=0.0)
    n_particles: int = Field(default=500, ge=50)
    horizon_h: float = Field(default=24.0, gt=0.0)
    lead_times_h: list[float] = Field(default_factory=lambda: [1, 3, 6, 12, 24])


class EnvCfg(BaseModel):
    model_config = ConfigDict(extra="forbid")
    provider: Literal["open-meteo"] = "open-meteo"
    cache_dir: str = "data/env_cache"
    timeout_s: float = Field(default=5.0, gt=0.0)
    fallback: Literal["synthetic", "cache_only"] = "synthetic"


class ApiCfg(BaseModel):
    model_config = ConfigDict(extra="forbid")
    host: str = "127.0.0.1"
    port: int = Field(default=8000, ge=1, le=65535)


class FileDropCfg(BaseModel):
    model_config = ConfigDict(extra="forbid")
    enabled: bool = True
    dir: str = "data/alerts"


class RescueCfg(BaseModel):
    model_config = ConfigDict(extra="forbid")
    file_drop: FileDropCfg = Field(default_factory=FileDropCfg)
    ack_via_receiver: bool = False


class LoggingCfg(BaseModel):
    model_config = ConfigDict(extra="forbid")
    level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"


class AppConfig(BaseModel):
    """Root validated configuration matching config/default.yaml."""

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    run: RunCfg
    node: NodeCfg
    radio: RadioCfg
    timing: TimingCfg
    hil: HilCfg
    pass_cfg: PassCfg = Field(alias="pass")
    virtual_radio: VirtualRadioCfg
    solver: SolverCfg
    ekf: EkfCfg
    drift: DriftCfg
    env: EnvCfg
    api: ApiCfg
    rescue: RescueCfg
    logging: LoggingCfg
    api_key: str | None = None

    def to_safe_dict(self) -> dict[str, Any]:
        """Serialize config without secrets or truth_position leaks for logs/API."""
        d = self.model_dump(by_alias=True, exclude={"api_key"})
        return d

    def to_solver_dict(self) -> dict[str, Any]:
        """Return only fields allowed in the blind solver (strips pass.truth_position)."""
        d = self.to_safe_dict()
        d.pop("pass", None)
        d.pop("virtual_radio", None)
        d.pop("hil", None)
        return d


REQUIRED_SECTIONS = (
    "run",
    "node",
    "radio",
    "timing",
    "hil",
    "pass",
    "virtual_radio",
    "solver",
    "ekf",
    "drift",
    "env",
    "api",
    "rescue",
    "logging",
)


def _deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    out = copy.deepcopy(base)
    for k, v in override.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _deep_merge(out[k], v)
        else:
            out[k] = copy.deepcopy(v)
    return out


def validate_tx_frequency_hz(freq_hz: float) -> float:
    """Reject any transmit frequency outside 433.05-434.79 MHz (G.S.R. 347(E))."""
    if not (ISM_MIN_HZ <= freq_hz <= ISM_MAX_HZ):
        raise ConfigError(
            f"TX frequency {freq_hz:.1f} Hz outside allowed 433.05-434.79 MHz band"
        )
    return freq_hz


def load_config(
    config_path: str | Path | None = None,
    local_path: str | Path | None = None,
    overrides: dict[str, Any] | None = None,
) -> AppConfig:
    """Load, merge local overrides, and strictly validate YAML configuration."""
    root = repo_root()
    cfg_file = Path(config_path) if config_path else root / "config" / "default.yaml"
    if not cfg_file.is_file():
        raise ConfigError(f"Configuration file not found: {cfg_file}")

    raw = yaml.safe_load(cfg_file.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ConfigError(f"Configuration root in {cfg_file} must be a mapping")

    missing = [sec for sec in REQUIRED_SECTIONS if sec not in raw]
    if missing:
        raise ConfigError(f"Missing required config section(s) in {cfg_file}: {', '.join(missing)}")

    loc_file = Path(local_path) if local_path else cfg_file.parent / "local.yaml"
    if local_path is not None and not loc_file.is_file():
        raise ConfigError(f"Local config file not found: {loc_file}")
    if loc_file.is_file():
        loc_raw = yaml.safe_load(loc_file.read_text(encoding="utf-8"))
        if isinstance(loc_raw, dict):
            raw = _deep_merge(raw, loc_raw)

    if overrides:
        raw = _deep_merge(raw, overrides)

    # Environment variable override for API key (never committed to git)
    env_key = os.environ.get("SEABEACON_API_KEY")
    if env_key:
        raw["api_key"] = env_key

    try:
        return AppConfig.model_validate(raw)
    except ValidationError as exc:
        msgs = [f"{'.'.join(str(p) for p in e['loc'])}: {e['msg']}" for e in exc.errors()]
        raise ConfigError("Invalid configuration:\n  " + "\n  ".join(msgs)) from exc


def resolve_path(rel_or_abs: str | Path, base: Path | None = None) -> Path:
    """Resolve a path relative to the repository root (or supplied base)."""
    p = Path(rel_or_abs)
    return p if p.is_absolute() else (base or repo_root()) / p


def ensure_api_key(local_path: str | Path | None = None) -> str:
    """Return configured API key from env/local.yaml or generate a random 32-byte hex key."""
    env_key = os.environ.get("SEABEACON_API_KEY")
    if env_key:
        return env_key
    loc = Path(local_path) if local_path else repo_root() / "config" / "local.yaml"
    if loc.is_file():
        data = yaml.safe_load(loc.read_text(encoding="utf-8"))
        if isinstance(data, dict) and data.get("api_key") and data["api_key"] != "change-me":
            return str(data["api_key"])
    key = secrets.token_hex(32)
    return key
