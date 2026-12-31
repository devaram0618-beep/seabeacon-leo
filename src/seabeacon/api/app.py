"""FastAPI REST + WebSocket server (M13, spec section 12). Binds 127.0.0.1, X-API-Key on control routes."""
from __future__ import annotations

import asyncio
import hmac
import json
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from fastapi import Depends, FastAPI, Header, HTTPException, Query, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from seabeacon.api.db import SeaBeaconDB
from seabeacon.api.schemas import AckRequest, RunStartRequest
from seabeacon.common.config import AppConfig, ensure_api_key, resolve_path


def _err(status: int, code: str, message: str) -> HTTPException:
    return HTTPException(status_code=status, detail={"error": {"code": code, "message": message}})


class AppState:
    def __init__(self, cfg: AppConfig, db: SeaBeaconDB, api_key: str) -> None:
        self.cfg = cfg
        self.db = db
        self.api_key = api_key
        self.started_at = time.time()
        self.mode: str = cfg.run.mode
        self.run_id: str | None = None
        self.running: bool = False
        self.last_data_utc: float | None = None
        self.link_stats: dict[str, Any] = {"total_rx": 0, "ok_packets": 0, "bad_crc_packets": 0, "per": 0.0}
        self.ports: dict[str, Any] = {"beacon_online": False, "receiver_online": False}
        self.metrics: dict[str, Any] | None = None
        self.ws_clients: list[WebSocket] = []
        self.run_starter: Callable[[RunStartRequest], dict[str, Any]] | None = None
        self.run_stopper: Callable[[], dict[str, Any]] | None = None
        self.ack_handler: Callable[[AckRequest], dict[str, Any]] | None = None

    async def broadcast(self, msg_type: str, data: Any) -> None:
        payload = json.dumps({"type": msg_type, "t": time.time(), "data": data}, default=str)
        dead: list[WebSocket] = []
        for ws in self.ws_clients:
            try:
                await ws.send_text(payload)
            except (RuntimeError, OSError, WebSocketDisconnect):
                dead.append(ws)
        for ws in dead:
            self.ws_clients.remove(ws)


def create_app(
    cfg: AppConfig,
    *,
    db_path: str | Path | None = None,
    api_key: str | None = None,
    run_id: str | None = None,
    static_dir: str | Path | None = None,
) -> FastAPI:
    """Create configured FastAPI app enforcing spec §12 contracts and localhost security."""
    db_file = Path(db_path) if db_path else resolve_path(cfg.run.data_dir) / "seabeacon.db"
    db = SeaBeaconDB(db_file)
    key = api_key or cfg.api_key or ensure_api_key()
    state = AppState(cfg, db, key)
    if run_id:
        state.run_id = run_id
    else:
        latest = db.latest_run()
        if latest:
            state.run_id = latest["id"]
            state.mode = latest["mode"]

    app = FastAPI(title="SeaBeacon-LEO API", version="0.1.0")
    app.state.sb = state

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://127.0.0.1:5173", "http://localhost:5173", "http://127.0.0.1:8000", "http://localhost:8000"],
        allow_methods=["GET", "POST"],
        allow_headers=["*"],
    )

    @app.exception_handler(HTTPException)
    async def http_exc_handler(_request, exc: HTTPException):
        if isinstance(exc.detail, dict) and "error" in exc.detail:
            return JSONResponse(status_code=exc.status_code, content=exc.detail)
        return JSONResponse(
            status_code=exc.status_code,
            content={"error": {"code": f"HTTP_{exc.status_code}", "message": str(exc.detail)}},
        )

    def require_api_key(x_api_key: str | None = Header(default=None, alias="X-API-Key")) -> None:
        if not x_api_key or not hmac.compare_digest(x_api_key, state.api_key):
            raise _err(401, "UNAUTHORIZED", "Missing or invalid X-API-Key header")

    @app.get("/api/v1/health")
    def health() -> dict[str, Any]:
        return {
            "status": "ok",
            "mode": state.mode,
            "run_id": state.run_id,
            "running": state.running,
            "uptime_s": round(time.time() - state.started_at, 2),
            "ports": state.ports,
            "radio": {
                "nominal_hz": cfg.radio.nominal_hz,
                "sf": cfg.radio.sf,
                "bw_khz": cfg.radio.bw_khz,
                "tx_power_dbm": cfg.radio.tx_power_dbm,
            },
            "stale": bool(state.last_data_utc is not None and (time.time() - state.last_data_utc) > 15.0),
        }

    @app.get("/api/v1/state")
    def get_state() -> dict[str, Any]:
        pkts = db.get_packets(state.run_id, limit=1)
        fixes = db.get_fixes(state.run_id)
        dop_fixes = [f for f in fixes if f["source"] == "doppler"]
        gnss_fixes = [f for f in fixes if f["source"] == "gnss"]
        track = db.get_track(state.run_id)
        forecasts = db.get_forecasts(state.run_id)
        alerts = db.get_alerts(state.run_id)
        env_samples = db.get_env_samples()
        env_src = forecasts[0]["env_source"] if forecasts else (env_samples[-1]["source"] if env_samples else "SYNTHETIC")
        return {
            "mode": state.mode,
            "run_id": state.run_id,
            "running": state.running,
            "last_packet": pkts[-1] if pkts else None,
            "latest_doppler_fix": dop_fixes[-1] if dop_fixes else None,
            "latest_gnss_fix": gnss_fixes[-1] if gnss_fixes else None,
            "latest_track": track[-1] if track else None,
            "forecast_summary": [
                {"lead_h": f["lead_h"], "area_km2": f["area_km2"], "env_source": f["env_source"], "n_particles": f["n_particles"]}
                for f in forecasts
            ],
            "alerts": alerts,
            "link_stats": state.link_stats,
            "env_source": env_src,
            "stale": bool(state.last_data_utc is not None and (time.time() - state.last_data_utc) > 15.0),
            "honesty": {
                "radio_link": "VIRTUAL" if state.mode == "virtual" else ("REPLAY" if state.mode == "replay" else "REAL"),
                "satellite_doppler": "EMULATED",
                "ocean_drift": env_src,
                "ml_used": False,
                "band": "433.92 MHz (<=10 mW ERP, <=10% duty; conformance to be verified)",
            },
        }

    @app.get("/api/v1/packets")
    def get_packets(limit: int = Query(default=200, ge=1, le=5000)) -> dict[str, Any]:
        return {"run_id": state.run_id, "packets": db.get_packets(state.run_id, limit=limit)}

    @app.get("/api/v1/epochs")
    def get_epochs() -> dict[str, Any]:
        return {"run_id": state.run_id, "epochs": db.get_epochs(state.run_id)}

    @app.get("/api/v1/fixes")
    def get_fixes(source: str | None = Query(default=None)) -> dict[str, Any]:
        if source is not None and source not in ("doppler", "gnss"):
            raise _err(400, "BAD_SOURCE", "source must be 'doppler' or 'gnss'")
        return {"run_id": state.run_id, "fixes": db.get_fixes(state.run_id, source=source)}

    @app.get("/api/v1/track")
    def get_track() -> dict[str, Any]:
        return {"run_id": state.run_id, "track": db.get_track(state.run_id)}

    @app.get("/api/v1/forecast")
    def get_forecast(lead_h: float = Query(default=12.0, gt=0.0, le=72.0)) -> dict[str, Any]:
        rows = db.get_forecasts(state.run_id, lead_h=lead_h)
        if not rows:
            raise _err(404, "NOT_FOUND", f"No forecast available for lead_h={lead_h}")
        return {"run_id": state.run_id, "forecast": rows[0]}

    @app.get("/api/v1/metrics")
    def get_metrics() -> dict[str, Any]:
        if state.running:
            # Never expose truth-based errors while a run is still executing (blindness rule)
            raise _err(409, "RUN_IN_PROGRESS", "Truth-based metrics are only available after a run completes")
        if state.metrics is not None:
            return {"run_id": state.run_id, "metrics": state.metrics}
        if state.run_id:
            mpath = resolve_path(cfg.run.data_dir) / "runs" / state.run_id / "metrics.json"
            if mpath.is_file():
                return {"run_id": state.run_id, "metrics": json.loads(mpath.read_text(encoding="utf-8"))}
        raise _err(404, "METRICS_NOT_FOUND", "No evaluator metrics found for the current run")

    @app.post("/api/v1/run/start", dependencies=[Depends(require_api_key)])
    def start_run(req: RunStartRequest) -> dict[str, Any]:
        if state.running:
            raise _err(409, "ALREADY_RUNNING", "A run is already in progress")
        if state.run_starter is None:
            raise _err(503, "NO_RUNNER", "No live runner attached to this API instance")
        return state.run_starter(req)

    @app.post("/api/v1/run/stop", dependencies=[Depends(require_api_key)])
    def stop_run() -> dict[str, Any]:
        if not state.running:
            raise _err(409, "NOT_RUNNING", "No run is currently active")
        if state.run_stopper is None:
            state.running = False
            return {"ok": True}
        return state.run_stopper()

    @app.post("/api/v1/ack", dependencies=[Depends(require_api_key)])
    def ack_alert(req: AckRequest) -> dict[str, Any]:
        if state.ack_handler is not None:
            return state.ack_handler(req)
        updated = db.update_alert_ack(state.run_id or "", req.beacon_id, f"acked(code={req.code})")
        if updated == 0:
            raise _err(404, "ALERT_NOT_FOUND", f"No alert for beacon_id={req.beacon_id}")
        return {"ok": True, "beacon_id": req.beacon_id, "ack_state": f"acked(code={req.code})", "txack_sent": False}

    @app.websocket("/ws/live")
    async def ws_live(websocket: WebSocket) -> None:
        await websocket.accept()
        state.ws_clients.append(websocket)
        try:
            await websocket.send_text(
                json.dumps({"type": "health", "t": time.time(), "data": health()}, default=str)
            )
            while True:
                await asyncio.sleep(10.0)
                await websocket.send_text(
                    json.dumps({"type": "health", "t": time.time(), "data": health()}, default=str)
                )
        except WebSocketDisconnect:
            pass
        finally:
            if websocket in state.ws_clients:
                state.ws_clients.remove(websocket)

    dist = Path(static_dir) if static_dir else resolve_path("web/dist")
    if dist.is_dir() and (dist / "index.html").is_file():
        assets = dist / "assets"
        if assets.is_dir():
            app.mount("/assets", StaticFiles(directory=str(assets)), name="assets")

        @app.get("/")
        def serve_index():
            return FileResponse(str(dist / "index.html"))

        @app.get("/{full_path:path}")
        def serve_spa(full_path: str):
            if full_path.startswith(("api/", "ws/")):
                raise _err(404, "NOT_FOUND", full_path)
            target = dist / full_path
            if target.is_file():
                return FileResponse(str(target))
            return FileResponse(str(dist / "index.html"))

    return app
