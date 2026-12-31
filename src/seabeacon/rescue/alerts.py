"""Rescue interface and alert state machine (M12, spec §3 FR-11 & §6)."""
from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import ClassVar

from seabeacon.common.config import RescueCfg, resolve_path
from seabeacon.common.types import AlertEvent, AlertLevel


class AlertManager:
    """Manages DETECTED -> LOCATED -> TRACKED transitions, file drop, and optional TXACK hook."""

    ORDER: ClassVar[dict[AlertLevel, int]] = {"DETECTED": 1, "LOCATED": 2, "TRACKED": 3}

    def __init__(
        self,
        cfg: RescueCfg,
        run_id: str,
        *,
        on_txack: Callable[[int, int, int], bool] | None = None,
    ) -> None:
        self.cfg = cfg
        self.run_id = run_id
        self._on_txack = on_txack
        self._state: dict[int, AlertLevel] = {}
        self.history: list[AlertEvent] = []
        self._drop_dir: Path = resolve_path(cfg.file_drop.dir)

    def current_level(self, beacon_id: int) -> AlertLevel | None:
        return self._state.get(beacon_id)

    def _emit(self, beacon_id: int, t_utc: float, level: AlertLevel, message: str) -> AlertEvent:
        ev = AlertEvent(
            run_id=self.run_id,
            beacon_id=beacon_id,
            t_utc=t_utc,
            level=level,
            message=message,
            ack_state="unacked",
        )
        self._state[beacon_id] = level
        self.history.append(ev)
        if self.cfg.file_drop.enabled:
            self._drop_dir.mkdir(parents=True, exist_ok=True)
            out = self._drop_dir / f"{self.run_id}_beacon{beacon_id}_{level.lower()}.json"
            out.write_text(json.dumps(ev.model_dump(), indent=2), encoding="utf-8")
        return ev

    def on_packet_detected(self, beacon_id: int, t_utc: float, seq: int) -> AlertEvent | None:
        if beacon_id not in self._state:
            return self._emit(beacon_id, t_utc, "DETECTED", f"Distress frame received from beacon {beacon_id} (seq {seq})")
        return None

    def on_fix_located(self, beacon_id: int, t_utc: float, source: str, lat: float, lon: float) -> AlertEvent | None:
        cur = self._state.get(beacon_id)
        if cur is None or self.ORDER[cur] < self.ORDER["LOCATED"]:
            return self._emit(
                beacon_id,
                t_utc,
                "LOCATED",
                f"Beacon {beacon_id} located via {source.upper()} at ({lat:.4f}, {lon:.4f})",
            )
        return None

    def on_track_updated(self, beacon_id: int, t_utc: float, lat: float, lon: float) -> AlertEvent | None:
        cur = self._state.get(beacon_id)
        if cur is None or self.ORDER[cur] < self.ORDER["TRACKED"]:
            return self._emit(
                beacon_id,
                t_utc,
                "TRACKED",
                f"Beacon {beacon_id} active EKF drift track updated at ({lat:.4f}, {lon:.4f})",
            )
        return None

    def acknowledge(self, beacon_id: int, seq: int = 0, code: int = 1) -> tuple[AlertEvent | None, bool]:
        """Mark latest alert for beacon_id as acknowledged; optionally invoke receiver TXACK."""
        target: AlertEvent | None = None
        for ev in reversed(self.history):
            if ev.beacon_id == beacon_id:
                ev.ack_state = f"acked(code={code})"
                target = ev
                break
        txack_sent = False
        if self.cfg.ack_via_receiver and self._on_txack is not None:
            txack_sent = bool(self._on_txack(beacon_id, seq, code))
        return target, txack_sent
