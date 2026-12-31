"""Tests for Q3 (serial hub, observations) and Q4 (HIL planner, duty cycle, virtual pass)."""
import asyncio
import json

import pytest

from seabeacon.common.config import NodeCfg, load_config, resolve_path
from seabeacon.common.geo import great_circle_distance_m
from seabeacon.common.time import iso_to_unix
from seabeacon.common.types import Fix
from seabeacon.est.doppler_ls import localise
from seabeacon.io.serial_hub import SerialHub, parse_serial_line
from seabeacon.orbit import find_passes, load_tle, select_best_pass
from seabeacon.rf.frame import Frame, encode
from seabeacon.rf.observations import EpochBuilder
from seabeacon.scenario.hil import (
    build_pass_schedule,
    compute_duty_cycle,
    plan_packet_train,
    run_virtual_pass,
)
from seabeacon.scenario.virtual_radio import FSTEP_HZ


class FakeSerialPort:
    def __init__(self, lines: list[bytes], fail_after: int | None = None, on_write=None) -> None:
        self._lines = list(lines)
        self._idx = 0
        self._fail_after = fail_after
        self._on_write = on_write
        self.closed = False

    def readline(self) -> bytes:
        if self._fail_after is not None and self._idx >= self._fail_after:
            raise OSError("USB device disconnected")
        if self._idx < len(self._lines):
            val = self._lines[self._idx]
            self._idx += 1
            return val
        return b""

    def write(self, data: bytes) -> int:
        if self._on_write:
            self._on_write(data)
        return len(data)

    def close(self) -> None:
        self.closed = True


def test_serial_hub_unplug_replug_and_sync():
    async def _run():
        attempts = {"rx": 0}
        rx_port_ref: dict[str, FakeSerialPort] = {}

        def _on_rx_write(data: bytes) -> None:
            if data.strip() == b"SYNC":
                rx_port_ref["p"]._lines.append(b'{"ev":"sync","t_ms":123,"t_us":123000}\n')

        def opener(port: str, baud: int):
            if port == "FAKE_RX":
                attempts["rx"] += 1
                if attempts["rx"] == 1:
                    # First connection drops after one line
                    return FakeSerialPort([b'{"ev":"ready","node":"receiver","radio_ok":true}\n'], fail_after=1)
                p = FakeSerialPort([b"NOT_JSON\n", b'{"ev":"ready","node":"receiver","radio_ok":true}\n'], on_write=_on_rx_write)
                rx_port_ref["p"] = p
                return p
            return FakeSerialPort([b'{"ev":"ready","node":"beacon","radio_ok":true}\n'])

        hub = SerialHub(NodeCfg(beacon_port="FAKE_TX", receiver_port="FAKE_RX"), opener=opener, reconnect_s=0.05)
        await hub.start()
        try:
            for _ in range(60):
                if attempts["rx"] >= 2 and hub.is_receiver_online:
                    break
                await asyncio.sleep(0.05)
            assert attempts["rx"] >= 2
            assert hub.is_receiver_online
            assert any(h["level"] == "CRITICAL" for h in hub.health_events)
            lat_ms = await hub.calibrate_latency(rounds=3, timeout_s=0.5)
            assert lat_ms is not None and lat_ms >= 0.0
        finally:
            await hub.stop()

    asyncio.run(_run())


def test_observation_builder_partial_train_and_bad_crc():
    cfg = load_config()
    ob = EpochBuilder(cfg, run_id="t1", pass_start_utc=1000.0, run_start_t_host=10.0)
    # Train of K=4 where packet 2 is dropped and packet 3 has corrupt CRC
    for idx, fei in [(0, 100.0), (1, 161.0), (3, 100.0)]:
        raw = encode(Frame(beacon_id=1, seq=10 + idx, gnss_ok=True, lat=13.0, lon=82.0, hacc_m=6.0, hil=True, train_idx=idx, train_len=4))
        ev = parse_serial_line(
            "receiver",
            json.dumps({"ev": "rx", "rssi": -62.0, "snr": 9.0, "fei_hz": fei, "len": 22, "hex": raw.hex()}),
            t_host_ns=int((10.0 + idx * 0.25) * 1e9),
        )
        assert ev is not None
        ob.feed_event(ev)

    bad_ev = parse_serial_line("receiver", json.dumps({"ev": "rx_err", "code": -7, "rssi": -63.0, "snr": 2.0, "fei_hz": 999.0}), t_host_ns=int(10.9 * 1e9))
    assert bad_ev is not None
    ob.feed_event(bad_ev)

    flushed = ob.flush()
    assert len(flushed) == 1
    ep = flushed[0]
    assert ep.n_packets == 3 and ep.train_len == 4
    assert abs(ep.f_hz - ((100.0 + 161.0 + 100.0) / 3.0)) < 1e-6
    # Partial train sigma must exceed full K=4 sigma
    full_sig = (cfg.solver.sigma_fei_hz**2 / 4 + (cfg.radio.fstep_hz / (4 * 12**0.5)) ** 2) ** 0.5
    assert ep.sigma_hz > full_sig
    st = ob.link_stats()
    assert st.total_rx == 4 and st.bad_crc_packets == 1 and abs(st.per - 0.25) < 1e-6


def test_train_planner_mean_and_duty_cycle_enforced():
    for shift in (-9123.4, -15.2, 0.0, 22.9, 1450.7, 9411.3):
        train = plan_packet_train(shift, nominal_hz=433_920_000.0, train_len=4, fstep_hz=FSTEP_HZ)
        assert len(train) == 4
        mean_err = abs(sum(train) / 4.0 - shift)
        assert mean_err <= FSTEP_HZ / (2 * 4) + 1e-6

    duty_sf9, _ = compute_duty_cycle(sf=9, bw_khz=125.0, cr=5, train_len=4, epoch_interval_s=12.0)
    assert duty_sf9 < 0.10
    duty_sf10, _ = compute_duty_cycle(sf=10, bw_khz=125.0, cr=5, train_len=4, epoch_interval_s=12.0)
    assert duty_sf10 > 0.10

    cfg = load_config(overrides={"radio": {"sf": 10}})
    orb = load_tle(resolve_path(cfg.pass_cfg.tle_file))
    pw = select_best_pass(find_passes(13.0, 82.0, orb, iso_to_unix("2026-12-30T03:00:00Z")))
    assert pw is not None
    with pytest.raises(ValueError, match="Duty cycle"):
        build_pass_schedule(cfg, orb, "duty_fail", pw)


def test_end_to_end_virtual_pass_to_blind_solver(tmp_path):
    cfg = load_config()
    orb = load_tle(resolve_path(cfg.pass_cfg.tle_file))
    pw = select_best_pass(find_passes(13.0, 82.0, orb, iso_to_unix("2026-12-30T03:00:00Z")))
    assert pw is not None
    sched, rx_events, truth_path, serial_path = run_virtual_pass(
        cfg,
        orb,
        "pytest_virtual_1",
        seed=12,
        pass_window=pw,
        truth_dir=tmp_path / "truth",
        runs_dir=tmp_path / "runs" / "pytest_virtual_1",
    )
    assert truth_path.is_file() and serial_path.is_file()
    assert len(sched.epochs) > 20

    ob = EpochBuilder(cfg, run_id="pytest_virtual_1", pass_start_utc=sched.pass_start_utc, run_start_t_host=1000.0)
    obs = []
    gnss_fixes = []
    for ev in rx_events:
        _, new_obs, new_gnss = ob.feed_event(ev)
        obs.extend(new_obs)
        gnss_fixes.extend(new_gnss)
    obs.extend(ob.flush())
    assert len(obs) >= 15
    assert len(gnss_fixes) >= 15

    # Blind solver receives ONLY obs, orbit, nominal carrier, prior (coarse), solver cfg
    fix = localise(obs, orb, cfg.radio.nominal_hz, prior=(13.6, 81.4), cfg=cfg.solver)
    assert isinstance(fix, Fix)
    err_km = great_circle_distance_m(fix.lat, fix.lon, 13.0, 82.0) / 1000.0
    assert err_km < 5.0, f"Unexpected virtual blind error: {err_km:.2f} km"
