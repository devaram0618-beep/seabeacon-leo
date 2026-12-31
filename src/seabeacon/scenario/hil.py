"""HIL scenario controller (M6): hidden-truth Doppler schedule, train planner, duty-cycle gate, private truth log."""
from __future__ import annotations

import asyncio
import json
import math
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from seabeacon.common.config import AppConfig, resolve_path, validate_tx_frequency_hz
from seabeacon.common.logging import get_logger
from seabeacon.common.time import iso_to_unix, mono_ns, unix_to_iso
from seabeacon.common.types import SerialEvent
from seabeacon.io.serial_hub import SerialHub, parse_serial_line
from seabeacon.orbit import OrbitModel, PassWindow, doppler, find_passes, select_best_pass
from seabeacon.scenario.virtual_radio import FSTEP_HZ, VirtualRadioPair, lora_airtime_s

logger = get_logger("scenario.hil")


def plan_packet_train(
    shift_hz: float,
    nominal_hz: float = 433_920_000.0,
    train_len: int = 4,
    fstep_hz: float = FSTEP_HZ,
) -> list[float]:
    """Sub-step error-diffusion train planner in RegFrf register space (docs/PROTOCOLS.md section 5)."""
    if train_len < 1:
        raise ValueError("train_len must be >= 1")
    validate_tx_frequency_hz(nominal_hz + shift_hz)
    u = (nominal_hz + shift_hz) / fstep_hz
    fl = math.floor(u)
    frac = u - fl
    n_up = round(frac * train_len)
    n_up = max(0, min(train_len, n_up))

    # Error-diffusion interleaving distributes upper steps evenly across the train
    steps: list[int] = []
    acc = 0.0
    ratio = n_up / train_len
    up_count = 0
    for i in range(train_len):
        acc += ratio
        if up_count < n_up and (acc >= 0.5 or (train_len - i) <= (n_up - up_count)):
            steps.append(fl + 1)
            acc -= 1.0
            up_count += 1
        else:
            steps.append(fl)

    shifts = [float(st * fstep_hz - nominal_hz) for st in steps]
    for sh in shifts:
        validate_tx_frequency_hz(nominal_hz + sh)
    return shifts


def compute_duty_cycle(
    sf: int,
    bw_khz: float,
    cr: int,
    train_len: int,
    epoch_interval_s: float,
    payload_bytes: int = 22,
) -> tuple[float, float]:
    """Return (duty_cycle_fraction, packet_airtime_s)."""
    air_s = lora_airtime_s(payload_bytes, sf=sf, bw_khz=bw_khz, cr=cr)
    duty = (air_s * train_len) / max(epoch_interval_s, 1e-6)
    return duty, air_s


@dataclass
class PlannedEpoch:
    epoch_idx: int
    t_orbit: float
    t_rel_s: float
    elev_deg: float
    target_shift_hz: float
    train_shifts_hz: list[float]
    seqs: list[int]


@dataclass
class PassSchedule:
    run_id: str
    pass_start_utc: float
    pass_end_utc: float
    max_elev_deg: float
    orbit_name: str
    orbit_source: str
    duty_cycle: float
    packet_airtime_s: float
    effective_epoch_interval_s: float
    time_compression: float
    epochs: list[PlannedEpoch]
    skipped_below_mask: int


def resolve_pass_window(cfg: AppConfig, orbit: OrbitModel, ref_unix: float | None = None) -> PassWindow:
    """Resolve config pass_start_utc ('auto' or ISO/float) for the hidden truth position."""
    lat = cfg.pass_cfg.truth_position.lat
    lon = cfg.pass_cfg.truth_position.lon
    raw_start = cfg.pass_cfg.pass_start_utc
    if isinstance(raw_start, str) and raw_start.lower() == "auto":
        t0 = ref_unix if ref_unix is not None else time.time()
        passes = find_passes(lat, lon, orbit, t0, horizon_s=48.0 * 3600.0, mask_deg=cfg.hil.elevation_mask_deg)
        chosen = select_best_pass(passes, target_min_elev_deg=20.0, target_max_elev_deg=65.0, preferred_elev_deg=40.0)
        if chosen is None:
            raise RuntimeError(f"No visible pass found for ({lat}, {lon}) within 48 h")
        return chosen

    t_start = iso_to_unix(raw_start) if isinstance(raw_start, str) else float(raw_start)
    passes = find_passes(lat, lon, orbit, t_start - 300.0, horizon_s=3600.0, mask_deg=cfg.hil.elevation_mask_deg)
    if passes:
        return passes[0]
    return PassWindow(
        start_unix=t_start,
        tca_unix=t_start + 370.0,
        end_unix=t_start + 740.0,
        max_elev_deg=40.0,
        duration_s=740.0,
        orbit_source=orbit.source,
    )


def build_pass_schedule(
    cfg: AppConfig,
    orbit: OrbitModel,
    run_id: str,
    pass_window: PassWindow,
    *,
    time_compression: float | None = None,
    epoch_interval_s: float | None = None,
) -> PassSchedule:
    """Build Doppler-injection schedule enforcing elevation mask and duty-cycle limit."""
    tc = cfg.hil.time_compression if time_compression is None else float(time_compression)
    ep_int = cfg.hil.epoch_interval_s if epoch_interval_s is None else float(epoch_interval_s)
    k = cfg.hil.train_len
    air_s = lora_airtime_s(22, sf=cfg.radio.sf, bw_khz=cfg.radio.bw_khz, cr=cfg.radio.cr)
    # Time compression shortens ONLY the idle gap between epochs, never intra-packet spacing
    train_dur_s = k * (air_s + cfg.hil.guard_s)
    raw_idle_s = max(0.0, ep_int - train_dur_s)
    effective_ep_int = train_dur_s + (raw_idle_s / max(tc, 1.0))

    duty = (air_s * k) / effective_ep_int
    if duty > cfg.hil.duty_cycle_limit + 1e-9:
        raise ValueError(
            f"Duty cycle {duty * 100:.2f}% exceeds limit {cfg.hil.duty_cycle_limit * 100:.2f}% "
            f"(SF{cfg.radio.sf}, K={k}, airtime={air_s * 1000:.1f} ms, epoch_interval={effective_ep_int:.2f} s). "
            "Reduce train_len, lower SF, or lengthen epoch_interval_s / reduce time_compression."
        )

    truth_lat = cfg.pass_cfg.truth_position.lat
    truth_lon = cfg.pass_cfg.truth_position.lon
    t_cur = pass_window.start_unix
    half_train_s = 0.5 * (k - 1) * (air_s + cfg.hil.guard_s)
    epochs: list[PlannedEpoch] = []
    skipped = 0
    seq = 0
    epoch_idx = 0
    while t_cur <= pass_window.end_unix:
        # Evaluate target Doppler at the train midpoint so mean(packet_times) aligns with mean(train_shifts)
        t_eval = t_cur + half_train_s
        fd_hz, elev_deg = doppler(t_eval, truth_lat, truth_lon, orbit, cfg.radio.nominal_hz)
        if float(elev_deg) < cfg.hil.elevation_mask_deg:
            skipped += 1
        else:
            shifts = plan_packet_train(float(fd_hz), cfg.radio.nominal_hz, k, cfg.radio.fstep_hz)
            seqs = [(seq + i) % 65536 for i in range(k)]
            seq = (seq + k) % 65536
            epochs.append(
                PlannedEpoch(
                    epoch_idx=epoch_idx,
                    t_orbit=float(t_eval),
                    t_rel_s=float(t_cur - pass_window.start_unix),
                    elev_deg=float(elev_deg),
                    target_shift_hz=float(fd_hz),
                    train_shifts_hz=shifts,
                    seqs=seqs,
                )
            )
            epoch_idx += 1
        t_cur += ep_int

    return PassSchedule(
        run_id=run_id,
        pass_start_utc=pass_window.start_unix,
        pass_end_utc=pass_window.end_unix,
        max_elev_deg=pass_window.max_elev_deg,
        orbit_name=orbit.name,
        orbit_source=orbit.source,
        duty_cycle=duty,
        packet_airtime_s=air_s,
        effective_epoch_interval_s=effective_ep_int,
        time_compression=tc,
        epochs=epochs,
        skipped_below_mask=skipped,
    )


def write_truth_log(
    cfg: AppConfig,
    schedule: PassSchedule,
    tx_events: list[dict[str, Any]],
    *,
    mode: str,
    radio_meta: dict[str, Any] | None = None,
    gnss_denied: bool = False,
    truth_track: list[dict[str, Any]] | None = None,
    out_dir: Path | None = None,
) -> Path:
    """Write PRIVATE truth log to data/truth/<run_id>.json (read ONLY by M16 evaluator)."""
    truth_dir = out_dir or (resolve_path(cfg.run.data_dir) / "truth")
    truth_dir.mkdir(parents=True, exist_ok=True)
    path = truth_dir / f"{schedule.run_id}.json"
    payload: dict[str, Any] = {
        "run_id": schedule.run_id,
        "mode": mode,
        "created_utc": unix_to_iso(time.time()),
        "truth_position": {
            "lat": cfg.pass_cfg.truth_position.lat,
            "lon": cfg.pass_cfg.truth_position.lon,
        },
        "gnss_denied": gnss_denied,
        "orbit_name": schedule.orbit_name,
        "orbit_source": schedule.orbit_source,
        "pass_start_utc": schedule.pass_start_utc,
        "pass_end_utc": schedule.pass_end_utc,
        "max_elev_deg": schedule.max_elev_deg,
        "duty_cycle": schedule.duty_cycle,
        "packet_airtime_s": schedule.packet_airtime_s,
        "time_compression": schedule.time_compression,
        "skipped_below_mask": schedule.skipped_below_mask,
        "virtual_radio": radio_meta or {},
        "epochs": [asdict(ep) for ep in schedule.epochs],
        "tx_events": tx_events,
        "truth_track": truth_track or [],
    }
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return path


def run_virtual_pass(
    cfg: AppConfig,
    orbit: OrbitModel,
    run_id: str,
    *,
    seed: int = 42,
    pass_window: PassWindow | None = None,
    sim_gnss: bool = True,
    gnss_denied: bool = False,
    time_compression: float = 1.0,
    epoch_interval_s: float | None = None,
    truth_dir: Path | None = None,
    runs_dir: Path | None = None,
) -> tuple[PassSchedule, list[SerialEvent], Path, Path]:
    """Execute a complete VIRTUAL pass returning (schedule, rx_events, truth_path, serial_log_path)."""
    pw = pass_window or resolve_pass_window(cfg, orbit)
    schedule = build_pass_schedule(
        cfg,
        orbit,
        run_id,
        pw,
        time_compression=time_compression,
        epoch_interval_s=epoch_interval_s,
    )
    vr = VirtualRadioPair(
        cfg.virtual_radio,
        nominal_hz=cfg.radio.nominal_hz,
        sf=cfg.radio.sf,
        bw_khz=cfg.radio.bw_khz,
        cr=cfg.radio.cr,
        pwr_dbm=cfg.radio.tx_power_dbm,
        fei_sign=cfg.radio.fei_sign,
        mode="hil",
        seed=seed,
    )

    vr.send_beacon_command(
        f"CFG,sf={cfg.radio.sf},bw_khz={cfg.radio.bw_khz},cr={cfg.radio.cr},pwr_dbm={cfg.radio.tx_power_dbm},nominal_hz={cfg.radio.nominal_hz:.0f},mode=hil",
        t_s=0.0,
    )
    if sim_gnss and not gnss_denied:
        vr.send_beacon_command(
            f"SIM,{schedule.pass_start_utc:.0f},{cfg.pass_cfg.truth_position.lat:.6f},{cfg.pass_cfg.truth_position.lon:.6f},8.0",
            t_s=0.0,
        )
    elif gnss_denied:
        vr.send_beacon_command("GNSS,FORCE_INVALID,1", t_s=0.0)

    k = cfg.hil.train_len
    air_s = schedule.packet_airtime_s
    guard_s = cfg.hil.guard_s
    latency_s = cfg.timing.serial_latency_ms * 1e-3
    base_host_s = 1000.0  # synthetic monotonic origin for deterministic REPLAY

    rx_events: list[SerialEvent] = []
    tx_events: list[dict[str, Any]] = []
    all_log_lines: list[dict[str, Any]] = []

    for ep in schedule.epochs:
        for i, (sh, sq) in enumerate(zip(ep.train_shifts_hz, ep.seqs, strict=True)):
            t_pkt_rel = ep.t_rel_s + i * (air_s + guard_s)
            cmd = f"TX,{sq},{sh:.3f},{i},{k}"
            b_lines, r_lines = vr.send_beacon_command(cmd, t_s=t_pkt_rel)
            t_host_tx = base_host_s + t_pkt_rel
            for bl in b_lines:
                b_ev = parse_serial_line("beacon", bl, t_host_ns=int(t_host_tx * 1e9))
                if b_ev is not None:
                    tx_events.append({**b_ev.payload, "t_orbit": ep.t_orbit + i * (air_s + guard_s), "target_shift_hz": sh})
                    all_log_lines.append(b_ev.model_dump())
            # Receipt arrives at host = tx_time + serial_latency (host subtracts latency_s -> recovers t_orbit!)
            t_host_rx = t_host_tx + latency_s
            for rl in r_lines:
                r_ev = parse_serial_line("receiver", rl, t_host_ns=int(t_host_rx * 1e9))
                if r_ev is not None:
                    rx_events.append(r_ev)
                    all_log_lines.append(r_ev.model_dump())

    truth_path = write_truth_log(
        cfg,
        schedule,
        tx_events,
        mode="virtual",
        radio_meta=vr.snapshot_metadata(),
        gnss_denied=gnss_denied,
        out_dir=truth_dir,
    )

    rdir = runs_dir or (resolve_path(cfg.run.data_dir) / "runs" / run_id)
    rdir.mkdir(parents=True, exist_ok=True)
    serial_log_path = rdir / "serial.jsonl"
    with serial_log_path.open("w", encoding="utf-8") as fh:
        for rec in all_log_lines:
            fh.write(json.dumps(rec) + "\n")

    return schedule, rx_events, truth_path, serial_log_path


async def run_hil_pass(
    cfg: AppConfig,
    orbit: OrbitModel,
    hub: SerialHub,
    run_id: str,
    *,
    pass_window: PassWindow | None = None,
    sim_gnss: bool = True,
    gnss_denied: bool = False,
    truth_dir: Path | None = None,
) -> tuple[PassSchedule, Path]:
    """Drive real ESP32 beacon/receiver nodes along a real-time pass schedule."""
    pw = pass_window or resolve_pass_window(cfg, orbit)
    schedule = build_pass_schedule(cfg, orbit, run_id, pw)

    hub.send_line(
        "beacon",
        f"CFG,sf={cfg.radio.sf},bw_khz={cfg.radio.bw_khz},cr={cfg.radio.cr},pwr_dbm={cfg.radio.tx_power_dbm},nominal_hz={cfg.radio.nominal_hz:.0f},mode=hil",
    )
    hub.send_line(
        "receiver",
        f"CFG,sf={cfg.radio.sf},bw_khz={cfg.radio.bw_khz},cr={cfg.radio.cr},nominal_hz={cfg.radio.nominal_hz:.0f}",
    )
    await hub.calibrate_latency()
    if sim_gnss and not gnss_denied:
        hub.send_line(
            "beacon",
            f"SIM,{schedule.pass_start_utc:.0f},{cfg.pass_cfg.truth_position.lat:.6f},{cfg.pass_cfg.truth_position.lon:.6f},8.0",
        )
    elif gnss_denied:
        hub.send_line("beacon", "GNSS,FORCE_INVALID,1")

    t0 = mono_ns() * 1e-9
    k = cfg.hil.train_len
    air_s = schedule.packet_airtime_s
    guard_s = cfg.hil.guard_s
    tc = schedule.time_compression
    tx_events: list[dict[str, Any]] = []
    for ep in schedule.epochs:
        raw_idle_s = max(0.0, ep.t_rel_s / tc)
        wait = (t0 + raw_idle_s) - (mono_ns() * 1e-9)
        if wait > 0:
            await asyncio.sleep(wait)
        for i, (sh, sq) in enumerate(zip(ep.train_shifts_hz, ep.seqs, strict=True)):
            hub.send_line("beacon", f"TX,{sq},{sh:.3f},{i},{k}")
            tx_events.append(
                {
                    "seq": sq,
                    "epoch_idx": ep.epoch_idx,
                    "train_idx": i,
                    "train_len": k,
                    "target_shift_hz": sh,
                    "t_orbit": ep.t_orbit + i * (air_s + guard_s),
                }
            )
            await asyncio.sleep(air_s + guard_s)

    truth_path = write_truth_log(
        cfg,
        schedule,
        tx_events,
        mode="hil",
        gnss_denied=gnss_denied,
        out_dir=truth_dir,
    )
    return schedule, truth_path
