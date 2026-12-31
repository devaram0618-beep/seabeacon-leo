"""Serial hub (M3): port auto-detect, reconnect, monotonic timestamping, asyncio queues, SYNC calibration."""
from __future__ import annotations

import asyncio
import json
import time
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass, field
from typing import Any, Literal, Protocol

import serial
from serial.tools import list_ports

from seabeacon.common.config import NodeCfg
from seabeacon.common.logging import get_logger
from seabeacon.common.time import mono_ns
from seabeacon.common.types import SerialEvent

logger = get_logger("io.serial_hub")

USB_VID_HINTS = ("CP210", "CH340", "CH910", "FTDI", "USB-SERIAL", "UART", "SLAB")


class ByteLinePort(Protocol):
    """Minimal serial-like interface so real pyserial and fake ports share identical logic."""

    def readline(self) -> bytes: ...
    def write(self, data: bytes) -> int: ...
    def close(self) -> None: ...


@dataclass
class DetectedPorts:
    beacon_port: str | None
    receiver_port: str | None
    candidates: list[dict[str, str]] = field(default_factory=list)


def detect_ports(node_cfg: NodeCfg | None = None) -> DetectedPorts:
    """Auto-detect USB-serial CP210x/CH340 ports for beacon and receiver ESP32 nodes."""
    ports = list(list_ports.comports())
    candidates: list[dict[str, str]] = []
    matching: list[str] = []
    for p in ports:
        desc = f"{p.description or ''} {p.manufacturer or ''} {p.hwid or ''}"
        info = {"device": p.device, "description": p.description or "", "hwid": p.hwid or ""}
        candidates.append(info)
        if any(h in desc.upper() for h in USB_VID_HINTS):
            matching.append(p.device)
    if not matching:
        matching = [p.device for p in ports]

    b_cfg = node_cfg.beacon_port if node_cfg else "auto"
    r_cfg = node_cfg.receiver_port if node_cfg else "auto"
    beacon = (matching[0] if len(matching) >= 1 else None) if b_cfg == "auto" else b_cfg
    receiver = None
    if r_cfg == "auto":
        for dev in matching:
            if dev != beacon:
                receiver = dev
                break
    else:
        receiver = r_cfg
    return DetectedPorts(beacon_port=beacon, receiver_port=receiver, candidates=candidates)


def parse_serial_line(
    node: Literal["beacon", "receiver"],
    raw_line: str,
    t_host_ns: int | None = None,
) -> SerialEvent | None:
    """Parse one ASCII JSON line with arrival monotonic timestamp; return None on malformed JSON."""
    stripped = raw_line.strip()
    if not stripped:
        return None
    ts_ns = mono_ns() if t_host_ns is None else t_host_ns
    try:
        payload = json.loads(stripped)
    except json.JSONDecodeError:
        logger.warning("Malformed JSON line from %s skipped", node, extra={"data": {"raw": stripped[:200]}})
        return None
    if not isinstance(payload, dict):
        logger.warning("Non-dict JSON line from %s skipped", node, extra={"data": {"raw": stripped[:200]}})
        return None
    return SerialEvent(
        node=node,
        t_host_ns=ts_ns,
        t_host=ts_ns * 1e-9,
        payload=payload,
        raw_line=stripped,
    )


def _default_open_serial(port_name: str, baud: int, timeout_s: float = 0.2) -> ByteLinePort:
    return serial.Serial(port=port_name, baudrate=baud, timeout=timeout_s)


class SerialHub:
    """Manages beacon and receiver serial streams with reconnect, asyncio fan-out, and SYNC calibration."""

    def __init__(
        self,
        node_cfg: NodeCfg,
        *,
        opener: Callable[[str, int], ByteLinePort] | None = None,
        reconnect_s: float = 2.0,
    ) -> None:
        self.node_cfg = node_cfg
        self._opener = opener or (lambda p, b: _default_open_serial(p, b, timeout_s=0.2))
        self.reconnect_s = reconnect_s
        self._ports: dict[Literal["beacon", "receiver"], ByteLinePort | None] = {
            "beacon": None,
            "receiver": None,
        }
        self._port_names: dict[Literal["beacon", "receiver"], str | None] = {
            "beacon": None,
            "receiver": None,
        }
        self._online: dict[Literal["beacon", "receiver"], bool] = {"beacon": False, "receiver": False}
        self._queue: asyncio.Queue[SerialEvent] = asyncio.Queue()
        self._tasks: list[asyncio.Task[None]] = []
        self._running = False
        self._sync_waiters: list[asyncio.Future[tuple[int, int, dict[str, Any]]]] = []
        self.health_events: list[dict[str, Any]] = []
        self.raw_log: list[dict[str, Any]] = []
        self.last_latency_ms: float | None = None

    @property
    def is_beacon_online(self) -> bool:
        return self._online["beacon"]

    @property
    def is_receiver_online(self) -> bool:
        return self._online["receiver"]

    def status(self) -> dict[str, Any]:
        return {
            "beacon_port": self._port_names["beacon"],
            "receiver_port": self._port_names["receiver"],
            "beacon_online": self._online["beacon"],
            "receiver_online": self._online["receiver"],
            "last_latency_ms": self.last_latency_ms,
        }

    def _resolve_port_names(self) -> None:
        if self.node_cfg.beacon_port != "auto" and self.node_cfg.receiver_port != "auto":
            self._port_names["beacon"] = self.node_cfg.beacon_port
            self._port_names["receiver"] = self.node_cfg.receiver_port
            return
        det = detect_ports(self.node_cfg)
        self._port_names["beacon"] = det.beacon_port if self.node_cfg.beacon_port == "auto" else self.node_cfg.beacon_port
        self._port_names["receiver"] = (
            det.receiver_port if self.node_cfg.receiver_port == "auto" else self.node_cfg.receiver_port
        )

    def _emit_health(self, node: str, state: str, level: str, message: str) -> None:
        rec = {"t": time.time(), "node": node, "state": state, "level": level, "message": message}
        self.health_events.append(rec)
        if level == "CRITICAL":
            logger.critical("%s: %s", node, message, extra={"data": rec})
        else:
            logger.info("%s: %s", node, message, extra={"data": rec})

    async def start(self) -> None:
        """Start reader tasks for both nodes."""
        if self._running:
            return
        self._resolve_port_names()
        self._running = True
        self._tasks = [
            asyncio.create_task(self._reader_loop("beacon")),
            asyncio.create_task(self._reader_loop("receiver")),
        ]

    async def stop(self) -> None:
        """Stop reader tasks and close ports."""
        self._running = False
        for task in self._tasks:
            task.cancel()
        if self._tasks:
            await asyncio.gather(*self._tasks, return_exceptions=True)
        self._tasks.clear()
        for node in ("beacon", "receiver"):
            port = self._ports[node]
            if port is not None:
                try:
                    port.close()
                except (OSError, serial.SerialException) as exc:
                    logger.debug("Close error on %s: %s", node, exc)
                self._ports[node] = None
            self._online[node] = False

    async def _reader_loop(self, node: Literal["beacon", "receiver"]) -> None:
        was_online = False
        while self._running:
            port = self._ports[node]
            if port is None:
                port_name = self._port_names[node]
                if not port_name:
                    self._resolve_port_names()
                    port_name = self._port_names[node]
                if not port_name:
                    if was_online:
                        self._emit_health(node, "offline", "CRITICAL", "node offline: no serial port found")
                        was_online = False
                    await asyncio.sleep(self.reconnect_s)
                    continue
                try:
                    port = await asyncio.to_thread(self._opener, port_name, self.node_cfg.baud)
                    self._ports[node] = port
                    self._online[node] = True
                    was_online = True
                    self._emit_health(node, "online", "INFO", f"connected to {port_name}")
                except (OSError, serial.SerialException) as exc:
                    self._online[node] = False
                    if was_online or not self.health_events:
                        self._emit_health(node, "offline", "CRITICAL", f"open failed on {port_name}: {exc}")
                    was_online = False
                    await asyncio.sleep(self.reconnect_s)
                    continue

            try:
                raw = await asyncio.to_thread(port.readline)
            except (OSError, serial.SerialException) as exc:
                self._online[node] = False
                try:
                    port.close()
                except (OSError, serial.SerialException) as close_exc:
                    logger.debug("Close error on %s after read failure: %s", node, close_exc)
                self._ports[node] = None
                self._emit_health(node, "offline", "CRITICAL", f"node offline: read error ({exc}); retrying")
                was_online = False
                await asyncio.sleep(self.reconnect_s)
                continue

            if not raw:
                await asyncio.sleep(0.005)
                continue

            ts_ns = mono_ns()
            text = raw.decode("utf-8", errors="replace")
            ev = parse_serial_line(node, text, t_host_ns=ts_ns)
            if ev is None:
                continue

            self.raw_log.append(ev.model_dump())
            if node == "receiver" and ev.payload.get("ev") == "sync" and self._sync_waiters:
                fut = self._sync_waiters.pop(0)
                if not fut.done():
                    fut.set_result((ts_ns, int(ev.payload.get("t_ms", 0)), ev.payload))
            await self._queue.put(ev)

    async def events(self) -> AsyncIterator[SerialEvent]:
        """Yield parsed SerialEvents as they arrive."""
        while self._running or not self._queue.empty():
            ev = await self._queue.get()
            yield ev

    async def get_event(self, timeout_s: float | None = None) -> SerialEvent | None:
        if timeout_s is None:
            return await self._queue.get()
        try:
            return await asyncio.wait_for(self._queue.get(), timeout=timeout_s)
        except TimeoutError:
            return None

    def send_line(self, node: Literal["beacon", "receiver"], cmd: str) -> bool:
        """Write one ASCII command line to beacon or receiver node."""
        port = self._ports[node]
        if port is None:
            return False
        data = (cmd.strip() + "\n").encode("ascii", errors="ignore")
        try:
            port.write(data)
            return True
        except (OSError, serial.SerialException) as exc:
            self._online[node] = False
            self._emit_health(node, "offline", "CRITICAL", f"write failed on {node}: {exc}")
            return False

    async def calibrate_latency(self, rounds: int = 5, timeout_s: float = 1.0) -> float | None:
        """Measure one-way serial latency estimate (RTT / 2 in ms) via receiver SYNC round-trips."""
        samples_ms: list[float] = []
        loop = asyncio.get_running_loop()
        for _ in range(rounds):
            if self._ports["receiver"] is None:
                break
            fut: asyncio.Future[tuple[int, int, dict[str, Any]]] = loop.create_future()
            self._sync_waiters.append(fut)
            t0_ns = mono_ns()
            if not self.send_line("receiver", "SYNC"):
                if fut in self._sync_waiters:
                    self._sync_waiters.remove(fut)
                continue
            try:
                t1_ns, _, _ = await asyncio.wait_for(fut, timeout=timeout_s)
                samples_ms.append(((t1_ns - t0_ns) * 1e-6) / 2.0)
            except TimeoutError:
                if fut in self._sync_waiters:
                    self._sync_waiters.remove(fut)
        if not samples_ms:
            return None
        samples_ms.sort()
        self.last_latency_ms = float(samples_ms[len(samples_ms) // 2])
        return self.last_latency_ms


async def open_hub(node_cfg: NodeCfg) -> SerialHub:
    """Convenience helper matching spec entry point."""
    hub = SerialHub(node_cfg)
    await hub.start()
    return hub
