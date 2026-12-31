"""Integration tests for Q7/Q8: API contracts, auth, alerts, full VIRTUAL chain, REPLAY equivalence."""
import json
import math

from fastapi.testclient import TestClient

from seabeacon.api.app import create_app
from seabeacon.common.config import load_config
from seabeacon.orchestrator import execute_replay_run, execute_virtual_run
from seabeacon.rescue.alerts import AlertManager


def test_alert_manager_transitions_and_file_drop(tmp_path):
    cfg = load_config()
    cfg.rescue.file_drop.enabled = True
    cfg.rescue.file_drop.dir = str(tmp_path / "alerts")
    am = AlertManager(cfg.rescue, "run_x")

    e1 = am.on_packet_detected(1, 100.0, 1)
    assert e1 is not None and e1.level == "DETECTED"
    assert am.on_packet_detected(1, 101.0, 2) is None
    e2 = am.on_fix_located(1, 200.0, "doppler", 13.0, 82.0)
    assert e2 is not None and e2.level == "LOCATED"
    e3 = am.on_track_updated(1, 300.0, 13.01, 82.01)
    assert e3 is not None and e3.level == "TRACKED"
    assert len(list((tmp_path / "alerts").glob("*.json"))) == 3
    acked, txack = am.acknowledge(1, seq=1, code=2)
    assert acked is not None and acked.ack_state == "acked(code=2)" and txack is False


def test_virtual_pipeline_replay_equivalence_and_api_contracts(tmp_path):
    cfg = load_config(overrides={"run": {"data_dir": str(tmp_path / "data")}})
    db_path = tmp_path / "data" / "seabeacon.db"

    res_v = execute_virtual_run(cfg, run_id="v_int_1", seed=42, db_path=db_path)
    assert res_v["n_packets"] > 50
    assert res_v["n_epochs"] > 15
    assert res_v["n_fixes"] == 2
    assert res_v["n_forecasts"] == 5
    assert res_v["metrics"] is not None
    assert res_v["metrics"]["label"] == "VIRTUAL"
    assert res_v["metrics"]["doppler_rms_m"] < 5000.0

    # Replay equivalence (AC-07): identical results twice
    res_r1 = execute_replay_run(cfg, "v_int_1", new_run_id="r_int_1", db_path=db_path)
    res_r2 = execute_replay_run(cfg, "v_int_1", new_run_id="r_int_2", db_path=db_path)
    f1 = json.loads((tmp_path / "data" / "runs" / "r_int_1" / "fixes.json").read_text(encoding="utf-8"))
    f2 = json.loads((tmp_path / "data" / "runs" / "r_int_2" / "fixes.json").read_text(encoding="utf-8"))
    assert len(f1) == len(f2)
    for a, b in zip(f1, f2, strict=True):
        assert math.isclose(a["lat"], b["lat"], abs_tol=1e-12)
        assert math.isclose(a["lon"], b["lon"], abs_tol=1e-12)
        assert a["sig_along_m"] == b["sig_along_m"]
    assert res_r1["metrics"]["doppler_rms_m"] == res_r2["metrics"]["doppler_rms_m"]

    # API contract tests (AC-06)
    api_key = "test-secret-key-123456"
    app = create_app(cfg, db_path=db_path, api_key=api_key, run_id="v_int_1")
    client = TestClient(app)

    assert client.get("/api/v1/health").status_code == 200
    st = client.get("/api/v1/state")
    assert st.status_code == 200
    st_json = st.json()
    assert st_json["mode"] == "virtual"
    assert st_json["latest_doppler_fix"] is not None
    assert st_json["latest_gnss_fix"] is not None
    assert "honesty" in st_json

    assert client.get("/api/v1/packets?limit=10").status_code == 200
    assert len(client.get("/api/v1/packets?limit=10").json()["packets"]) == 10
    assert len(client.get("/api/v1/epochs").json()["epochs"]) == res_v["n_epochs"]
    assert len(client.get("/api/v1/fixes?source=doppler").json()["fixes"]) == 1
    assert client.get("/api/v1/fixes?source=bad").status_code == 400
    assert "error" in client.get("/api/v1/fixes?source=bad").json()
    assert len(client.get("/api/v1/track").json()["track"]) == res_v["n_track"]
    assert client.get("/api/v1/forecast?lead_h=12").status_code == 200
    assert client.get("/api/v1/forecast?lead_h=7").status_code == 404
    assert client.get("/api/v1/metrics").status_code == 200

    # Control routes require X-API-Key
    assert client.post("/api/v1/ack", json={"beacon_id": 1, "seq": 1, "code": 1}).status_code == 401
    assert client.post("/api/v1/run/start", json={"mode": "virtual"}).status_code == 401
    ok_ack = client.post("/api/v1/ack", json={"beacon_id": 1, "seq": 1, "code": 1}, headers={"X-API-Key": api_key})
    assert ok_ack.status_code == 200 and ok_ack.json()["ok"] is True

    # WebSocket live endpoint
    with client.websocket_connect("/ws/live") as ws:
        msg = json.loads(ws.receive_text())
        assert msg["type"] == "health"
