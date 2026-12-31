"""VIRTUAL mode software radio (M6): models beacon + receiver nodes speaking docs/PROTOCOLS.md."""
from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from typing import Any

import numpy as np

from seabeacon.common.config import ConfigError, VirtualRadioCfg, validate_tx_frequency_hz
from seabeacon.common.time import unix_to_epoch2026
from seabeacon.rf.frame import Frame, encode

FSTEP_HZ = 32_000_000.0 / (1 << 19)  # 61.03515625 Hz


def lora_airtime_s(
    payload_bytes: int = 22,
    sf: int = 9,
    bw_khz: float = 125.0,
    cr: int = 5,
    preamble_symbols: int = 8,
    explicit_header: bool = True,
    crc_on: bool = True,
) -> float:
    """Semtech SX127x exact LoRa packet airtime (seconds)."""
    bw_hz = bw_khz * 1000.0
    t_sym = (1 << sf) / bw_hz
    t_preamble = (preamble_symbols + 4.25) * t_sym
    de = 1 if (sf >= 11 and bw_khz <= 125.0) or (t_sym >= 0.016) else 0
    ih = 0 if explicit_header else 1
    crc = 1 if crc_on else 0
    cr_code = cr - 4  # 1..4 for 4/5..4/8
    num = 8 * payload_bytes - 4 * sf + 28 + 16 * crc - 20 * ih
    den = 4 * (sf - 2 * de)
    payload_sym_nb = 8 + max(math.ceil(num / den) * (cr_code + 4), 0)
    return t_preamble + payload_sym_nb * t_sym


@dataclass
class VirtualRadioPair:
    """Combined software model of Beacon + Receiver emitting protocol-identical JSON lines."""

    vr_cfg: VirtualRadioCfg
    nominal_hz: float = 433_920_000.0
    sf: int = 9
    bw_khz: float = 125.0
    cr: int = 5
    pwr_dbm: int = 8
    beacon_id: int = 1
    fei_sign: int = 1
    mode: str = "hil"
    seed: int = 42
    sim_on: bool = False
    sim_lat: float = 0.0
    sim_lon: float = 0.0
    sim_hacc_m: float = 0.0
    sim_unix_s: float = 0.0
    sim_set_t_s: float = 0.0
    force_invalid: bool = False
    crystal_bias_hz: float = 0.0
    crystal_drift_hz_s: float = 0.0
    _t_ref_s: float = 0.0
    _t_s: float = 0.0
    _rng: np.random.Generator = field(init=False)
    last_beacon_lines: list[str] = field(default_factory=list)
    last_receiver_lines: list[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        validate_tx_frequency_hz(self.nominal_hz)
        self._rng = np.random.default_rng(self.seed)
        if self.crystal_bias_hz == 0.0 and self.vr_cfg.crystal_bias_sd_hz > 0:
            self.crystal_bias_hz = float(self._rng.normal(0.0, self.vr_cfg.crystal_bias_sd_hz))
        if self.crystal_drift_hz_s == 0.0 and self.vr_cfg.crystal_drift_sd_hz_s > 0:
            self.crystal_drift_hz_s = float(self._rng.normal(0.0, self.vr_cfg.crystal_drift_sd_hz_s))

    def ready_lines(self) -> tuple[str, str]:
        b = json.dumps({"ev": "ready", "node": "beacon", "radio_ok": True, "id": self.beacon_id, "virtual": True})
        r = json.dumps({"ev": "ready", "node": "receiver", "radio_ok": True, "virtual": True})
        return b, r

    def _current_fix(self, t_s: float) -> tuple[bool, float, float, float, int]:
        if self.force_invalid:
            return False, 0.0, 0.0, 0.0, 0
        if self.sim_on:
            unix_now = self.sim_unix_s + max(0.0, t_s - self.sim_set_t_s)
            return True, self.sim_lat, self.sim_lon, self.sim_hacc_m, unix_to_epoch2026(unix_now)
        return False, 0.0, 0.0, 0.0, 0

    def _quantise_fei(self, fei_hz: float) -> float:
        step = self.vr_cfg.fei_step_hz
        if step > 0:
            return round(fei_hz / step) * step
        return fei_hz

    def _model_rssi_snr(self) -> tuple[float, float]:
        # Constant-power bench link (link budget NOT emulated per spec §1/§5)
        base_rssi = -62.0 + (self.pwr_dbm - 8.0)
        rssi = float(base_rssi + self._rng.normal(0.0, 0.8))
        snr_base = 9.5 + (self.sf - 9) * 0.5 + (self.pwr_dbm - 8.0) * 0.25
        snr = float(snr_base + self._rng.normal(0.0, 0.4))
        return round(rssi, 1), round(snr, 2)

    def send_receiver_command(self, cmd: str, t_s: float | None = None) -> list[str]:
        now = self._t_s if t_s is None else t_s
        self._t_s = now
        line = cmd.strip()
        out: list[str] = []
        if line == "SYNC":
            out.append(json.dumps({"ev": "sync", "t_ms": int(now * 1000), "t_us": int(now * 1e6)}))
        elif line.startswith("CFG,"):
            for kv in line[4:].split(","):
                if "=" not in kv:
                    continue
                k, v = kv.split("=", 1)
                if k == "sf":
                    self.sf = int(v)
                elif k == "bw_khz":
                    self.bw_khz = float(v)
                elif k == "cr":
                    self.cr = int(v)
                elif k == "nominal_hz":
                    self.nominal_hz = validate_tx_frequency_hz(float(v))
                elif k == "pwr_dbm":
                    self.pwr_dbm = int(v)
            out.append(
                json.dumps(
                    {
                        "ev": "cfg",
                        "ok": True,
                        "sf": self.sf,
                        "bw_khz": self.bw_khz,
                        "nominal_hz": self.nominal_hz,
                    }
                )
            )
        elif line.startswith("TXACK,"):
            out.append(json.dumps({"ev": "txack", "status": "not_implemented"}))
        else:
            out.append(json.dumps({"ev": "error", "where": "receiver_cmd", "cmd": line}))
        self.last_receiver_lines = out
        return out

    def send_beacon_command(
        self,
        cmd: str,
        t_s: float | None = None,
        extra_noise_sd_hz: float | None = None,
    ) -> tuple[list[str], list[str]]:
        """Process a beacon ASCII command; returns (beacon_json_lines, receiver_json_lines)."""
        now = self._t_s if t_s is None else t_s
        self._t_s = now
        line = cmd.strip()
        b_out: list[str] = []
        r_out: list[str] = []

        if line.startswith("TX,"):
            parts = line.split(",")
            if len(parts) != 5:
                b_out.append(json.dumps({"ev": "error", "where": "TX parse"}))
                return b_out, r_out
            seq = int(parts[1]) & 0xFFFF
            shift_hz = float(parts[2])
            tidx = int(parts[3]) & 0xF
            tlen = max(1, min(15, int(parts[4])))
            target_hz = self.nominal_hz + shift_hz
            try:
                validate_tx_frequency_hz(target_hz)
            except ConfigError as exc:
                b_out.append(json.dumps({"ev": "error", "where": "freq_bounds", "msg": str(exc)}))
                return b_out, r_out

            frf = round(target_hz / FSTEP_HZ)
            actual_hz = frf * FSTEP_HZ
            actual_shift_hz = actual_hz - self.nominal_hz
            air_s = lora_airtime_s(22, self.sf, self.bw_khz, self.cr)

            gnss_ok, lat, lon, hacc, utc_s = self._current_fix(now)
            frame = Frame(
                beacon_id=self.beacon_id,
                seq=seq,
                utc_s=utc_s,
                lat=lat if gnss_ok else None,
                lon=lon if gnss_ok else None,
                hacc_m=hacc if gnss_ok else None,
                sos=True,
                gnss_ok=gnss_ok,
                hil=(self.mode == "hil"),
                train_idx=tidx,
                train_len=tlen,
            )
            raw = encode(frame)
            b_out.append(
                json.dumps(
                    {
                        "ev": "tx",
                        "seq": seq,
                        "status": 0,
                        "frf": frf,
                        "freq_hz": round(actual_hz, 3),
                        "actual_shift_hz": round(actual_shift_hz, 3),
                        "airtime_ms": round(air_s * 1000.0),
                        "hil": self.mode == "hil",
                        "gnss_ok": gnss_ok,
                    }
                )
            )

            # Receiver side: carrier offset = actual_shift + crystal bias + drift*(t-t_ref) + FEI noise
            noise_sd = self.vr_cfg.fei_noise_sd_hz if extra_noise_sd_hz is None else extra_noise_sd_hz
            true_offset_hz = actual_shift_hz + self.crystal_bias_hz + self.crystal_drift_hz_s * (now - self._t_ref_s)
            meas_offset_hz = self.fei_sign * self._quantise_fei(
                true_offset_hz + float(self._rng.normal(0.0, noise_sd))
            )
            rssi, snr = self._model_rssi_snr()
            t_rx = now + air_s
            if float(self._rng.random()) < self.vr_cfg.packet_error_rate:
                r_out.append(
                    json.dumps(
                        {
                            "ev": "rx_err",
                            "t_ms": int(t_rx * 1000),
                            "code": -7,
                            "rssi": rssi,
                            "snr": snr,
                            "fei_hz": round(meas_offset_hz, 3),
                        }
                    )
                )
            else:
                r_out.append(
                    json.dumps(
                        {
                            "ev": "rx",
                            "t_ms": int(t_rx * 1000),
                            "t_us": int(t_rx * 1e6),
                            "rssi": rssi,
                            "snr": snr,
                            "fei_hz": round(meas_offset_hz, 3),
                            "len": len(raw),
                            "hex": raw.hex(),
                        }
                    )
                )
        elif line.startswith("CW,"):
            parts = line.split(",")
            sh = float(parts[1])
            ms = int(parts[2])
            target_hz = validate_tx_frequency_hz(self.nominal_hz + sh)
            b_out.append(json.dumps({"ev": "cw", "status": 0, "freq_hz": round(target_hz, 3), "ms": ms}))
        elif line == "SIM,OFF":
            self.sim_on = False
            b_out.append(json.dumps({"ev": "sim", "on": False}))
        elif line.startswith("SIM,"):
            parts = line.split(",")
            u, la, lo, ha = float(parts[1]), float(parts[2]), float(parts[3]), float(parts[4])
            self.sim_on = True
            self.sim_unix_s = u
            self.sim_lat = la
            self.sim_lon = lo
            self.sim_hacc_m = ha
            self.sim_set_t_s = now
            b_out.append(json.dumps({"ev": "sim", "on": True}))
        elif line.startswith("GNSS,FORCE_INVALID,"):
            self.force_invalid = line.endswith("1")
            b_out.append(json.dumps({"ev": "gnss_force_invalid", "on": self.force_invalid}))
        elif line.startswith("CFG,"):
            for kv in line[4:].split(","):
                if "=" not in kv:
                    continue
                k, v = kv.split("=", 1)
                if k == "sf":
                    self.sf = int(v)
                elif k == "bw_khz":
                    self.bw_khz = float(v)
                elif k == "cr":
                    self.cr = int(v)
                elif k == "pwr_dbm":
                    self.pwr_dbm = int(v)
                elif k == "nominal_hz":
                    self.nominal_hz = validate_tx_frequency_hz(float(v))
                elif k == "id":
                    self.beacon_id = int(v)
                elif k == "mode":
                    self.mode = v
            b_out.append(
                json.dumps(
                    {
                        "ev": "cfg",
                        "ok": True,
                        "sf": self.sf,
                        "bw_khz": self.bw_khz,
                        "cr": self.cr,
                        "pwr_dbm": self.pwr_dbm,
                        "nominal_hz": self.nominal_hz,
                        "mode": self.mode,
                    }
                )
            )
        elif line == "STATUS":
            b_out.append(
                json.dumps(
                    {
                        "ev": "status",
                        "mode": self.mode,
                        "sim": self.sim_on,
                        "gps_chars": 0,
                        "gps_valid": self.sim_on and not self.force_invalid,
                        "sats": 0,
                    }
                )
            )
        else:
            b_out.append(json.dumps({"ev": "error", "where": "cmd", "cmd": line}))

        self.last_beacon_lines = b_out
        self.last_receiver_lines = r_out
        return b_out, r_out

    def true_carrier_hz(self, shift_hz: float, t_s: float) -> float:
        """True instantaneous RF carrier (Hz) for bench SDR simulator checks only."""
        frf = round((self.nominal_hz + shift_hz) / FSTEP_HZ)
        return frf * FSTEP_HZ + self.crystal_bias_hz + self.crystal_drift_hz_s * (t_s - self._t_ref_s)

    def snapshot_metadata(self) -> dict[str, Any]:
        """Return virtual radio parameters (for truth log in VIRTUAL mode)."""
        return {
            "crystal_bias_hz": self.crystal_bias_hz,
            "crystal_drift_hz_s": self.crystal_drift_hz_s,
            "fei_noise_sd_hz": self.vr_cfg.fei_noise_sd_hz,
            "fei_step_hz": self.vr_cfg.fei_step_hz,
            "packet_error_rate": self.vr_cfg.packet_error_rate,
            "fei_sign": self.fei_sign,
        }
