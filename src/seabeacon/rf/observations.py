"""Observation builder (M4): CRC validation, epoch train grouping, FEI sigma, GNSS fixes, link stats."""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Literal

from seabeacon.common.config import AppConfig
from seabeacon.common.logging import get_logger
from seabeacon.common.time import epoch2026_to_unix
from seabeacon.common.types import FreqObs, GnssFix, LinkStats, Packet, SerialEvent
from seabeacon.rf.frame import decode

logger = get_logger("rf.observations")


def _rssi_bin(rssi_dbm: float) -> str:
    lo = int(math.floor(rssi_dbm / 5.0) * 5)
    return f"{lo}..{lo + 5} dBm"


@dataclass
class _EpochBuffer:
    beacon_id: int
    epoch_key: int
    train_len: int
    first_t_host: float
    last_t_host: float
    packets: list[Packet] = field(default_factory=list)


class EpochBuilder:
    """Converts receiver SerialEvents / Packets into epoch FreqObs, GnssFixes, and LinkStats."""

    def __init__(
        self,
        cfg: AppConfig,
        *,
        run_id: str = "default",
        pass_start_utc: float = 0.0,
        run_start_t_host: float = 0.0,
        epoch_window_s: float = 3.0,
        gnss_source_default: Literal["gnss", "sim"] = "gnss",
    ) -> None:
        self.cfg = cfg
        self.run_id = run_id
        self.pass_start_utc = pass_start_utc
        self.run_start_t_host = run_start_t_host
        self.epoch_window_s = epoch_window_s
        self.gnss_source_default = gnss_source_default

        self._buffers: dict[tuple[int, int], _EpochBuffer] = {}
        self._seen_seq: set[tuple[int, int]] = set()
        self._last_seq: dict[int, int] = {}

        # Link metrics
        self.total_rx = 0
        self.ok_packets = 0
        self.bad_crc_packets = 0
        self.gap_count = 0
        self.dup_count = 0
        self.last_rssi: float | None = None
        self.last_snr: float | None = None
        self.last_fei_hz: float | None = None
        self._bins: dict[str, list[int]] = {}  # bin -> [total, bad]

    def set_time_anchor(self, pass_start_utc: float, run_start_t_host: float) -> None:
        """Align monotonic host timestamps to UTC orbit time."""
        self.pass_start_utc = pass_start_utc
        self.run_start_t_host = run_start_t_host

    def _record_link(self, pkt: Packet) -> None:
        self.total_rx += 1
        self.last_rssi = pkt.rssi
        self.last_snr = pkt.snr
        self.last_fei_hz = pkt.fei_hz
        bkey = _rssi_bin(pkt.rssi)
        counts = self._bins.setdefault(bkey, [0, 0])
        counts[0] += 1
        if pkt.ok:
            self.ok_packets += 1
        else:
            self.bad_crc_packets += 1
            counts[1] += 1

    def link_stats(self) -> LinkStats:
        per = (self.bad_crc_packets / self.total_rx) if self.total_rx > 0 else 0.0
        per_bins = {
            k: {"total": v[0], "bad": v[1], "per": round(v[1] / v[0], 4) if v[0] else 0.0}
            for k, v in sorted(self._bins.items())
        }
        return LinkStats(
            total_rx=self.total_rx,
            ok_packets=self.ok_packets,
            bad_crc_packets=self.bad_crc_packets,
            per=per,
            last_rssi=self.last_rssi,
            last_snr=self.last_snr,
            last_fei_hz=self.last_fei_hz,
            per_by_rssi_bin=per_bins,
        )

    def event_to_packet(self, event: SerialEvent) -> Packet | None:
        """Parse a receiver rx / rx_err SerialEvent into a Packet."""
        if event.node != "receiver":
            return None
        pl = event.payload
        ev = pl.get("ev")
        if ev == "rx_err":
            return Packet(
                run_id=self.run_id,
                t_host=event.t_host,
                beacon_id=0,
                seq=-1,
                ok=False,
                fei_hz=float(pl.get("fei_hz", 0.0)),
                rssi=float(pl.get("rssi", 0.0)),
                snr=float(pl.get("snr", 0.0)),
                frame=None,
                raw_hex=str(pl.get("hex", "")),
                err_code=int(pl.get("code", -7)),
            )
        if ev != "rx":
            return None

        raw_hex = str(pl.get("hex", ""))
        fei_raw = float(pl.get("fei_hz", 0.0))
        rssi = float(pl.get("rssi", 0.0))
        snr = float(pl.get("snr", 0.0))
        try:
            raw_bytes = bytes.fromhex(raw_hex)
        except ValueError:
            return Packet(
                run_id=self.run_id,
                t_host=event.t_host,
                beacon_id=0,
                seq=-1,
                ok=False,
                fei_hz=fei_raw,
                rssi=rssi,
                snr=snr,
                frame=None,
                raw_hex=raw_hex,
                err_code=-100,
            )

        frame = decode(raw_bytes)
        if frame is None:
            return Packet(
                run_id=self.run_id,
                t_host=event.t_host,
                beacon_id=0,
                seq=-1,
                ok=False,
                fei_hz=fei_raw,
                rssi=rssi,
                snr=snr,
                frame=None,
                raw_hex=raw_hex,
                err_code=-101,
            )

        return Packet(
            run_id=self.run_id,
            t_host=event.t_host,
            beacon_id=frame.beacon_id,
            seq=frame.seq,
            ok=True,
            fei_hz=fei_raw,
            rssi=rssi,
            snr=snr,
            frame=frame,
            raw_hex=raw_hex,
        )

    def _emit_buffer(self, buf: _EpochBuffer) -> FreqObs | None:
        n = len(buf.packets)
        if n == 0:
            return None
        fei_sign = float(self.cfg.radio.fei_sign)
        latency_s = self.cfg.timing.serial_latency_ms * 1e-3
        sigma_fei = self.cfg.solver.sigma_fei_hz
        fstep = self.cfg.radio.fstep_hz

        vals = [fei_sign * p.fei_hz for p in buf.packets]
        t_corr = [p.t_host - latency_s for p in buf.packets]
        f_mean = sum(vals) / n
        t_host_mean = sum(t_corr) / n
        t_orbit = self.pass_start_utc + (t_host_mean - self.run_start_t_host)

        # Quantisation term: fstep / (K * sqrt(12)) for full train, widened to fstep / (n * sqrt(12)) if packets dropped
        sigma_q = fstep / (max(1, n) * math.sqrt(12.0))
        if buf.train_len == 1:
            sigma_q = fstep / math.sqrt(12.0)
        sigma_e = math.sqrt((sigma_fei**2) / n + sigma_q**2)

        return FreqObs(
            beacon_id=buf.beacon_id,
            epoch_key=buf.epoch_key,
            t_orbit=t_orbit,
            f_hz=f_mean,
            sigma_hz=sigma_e,
            n_packets=n,
            train_len=buf.train_len,
            t_host=t_host_mean,
        )

    def _expire_old(self, current_t_host: float) -> list[FreqObs]:
        expired: list[tuple[int, int]] = []
        out: list[FreqObs] = []
        for key, buf in sorted(self._buffers.items(), key=lambda kv: kv[1].first_t_host):
            if current_t_host - buf.first_t_host >= self.epoch_window_s:
                expired.append(key)
                obs = self._emit_buffer(buf)
                if obs is not None:
                    out.append(obs)
        for key in expired:
            del self._buffers[key]
        return out

    def feed(self, pkt: Packet) -> tuple[list[FreqObs], list[GnssFix]]:
        """Feed one Packet; returns newly completed (FreqObs list, GnssFix list)."""
        self._record_link(pkt)
        obs_out = self._expire_old(pkt.t_host)
        gnss_out: list[GnssFix] = []

        if not pkt.ok or pkt.frame is None:
            return obs_out, gnss_out

        frame = pkt.frame
        # Duplicate / gap detection
        key_seq = (frame.beacon_id, frame.seq)
        if key_seq in self._seen_seq:
            self.dup_count += 1
            logger.warning("Duplicate seq %d from beacon %d", frame.seq, frame.beacon_id)
            return obs_out, gnss_out
        self._seen_seq.add(key_seq)
        prev = self._last_seq.get(frame.beacon_id)
        if prev is not None:
            diff = (frame.seq - prev) % 65536
            if diff > 1:
                self.gap_count += diff - 1
                logger.info("Seq gap on beacon %d: %d -> %d", frame.beacon_id, prev, frame.seq)
        self._last_seq[frame.beacon_id] = frame.seq

        # Optional GNSS / SIM fix carried in the frame
        if frame.gnss_ok and frame.lat is not None and frame.lon is not None:
            latency_s = self.cfg.timing.serial_latency_ms * 1e-3
            t_frame_utc = epoch2026_to_unix(frame.utc_s)
            if t_frame_utc <= 0.0:
                t_frame_utc = self.pass_start_utc + ((pkt.t_host - latency_s) - self.run_start_t_host)
            src: Literal["gnss", "sim"] = "sim" if frame.hil else self.gnss_source_default
            gnss_out.append(
                GnssFix(
                    beacon_id=frame.beacon_id,
                    t_utc=t_frame_utc,
                    lat=frame.lat,
                    lon=frame.lon,
                    hacc_m=frame.hacc_m if frame.hacc_m is not None and frame.hacc_m > 0 else 10.0,
                    source=src,
                )
            )

        # Group packet into its epoch train
        epoch_key = (frame.seq - frame.train_idx) % 65536
        tlen = max(1, frame.train_len)
        bkey = (frame.beacon_id, epoch_key)
        buf = self._buffers.get(bkey)
        if buf is None:
            buf = _EpochBuffer(
                beacon_id=frame.beacon_id,
                epoch_key=epoch_key,
                train_len=tlen,
                first_t_host=pkt.t_host,
                last_t_host=pkt.t_host,
            )
            self._buffers[bkey] = buf
        buf.packets.append(pkt)
        buf.last_t_host = pkt.t_host

        if len(buf.packets) >= buf.train_len:
            del self._buffers[bkey]
            obs = self._emit_buffer(buf)
            if obs is not None:
                obs_out.append(obs)
        return obs_out, gnss_out

    def feed_event(self, event: SerialEvent) -> tuple[Packet | None, list[FreqObs], list[GnssFix]]:
        pkt = self.event_to_packet(event)
        if pkt is None:
            return None, [], []
        obs, gnss = self.feed(pkt)
        return pkt, obs, gnss

    def flush(self) -> list[FreqObs]:
        """Flush all pending partial epochs (e.g. end of pass)."""
        out: list[FreqObs] = []
        for buf in sorted(self._buffers.values(), key=lambda b: b.first_t_host):
            obs = self._emit_buffer(buf)
            if obs is not None:
                out.append(obs)
        self._buffers.clear()
        return out
