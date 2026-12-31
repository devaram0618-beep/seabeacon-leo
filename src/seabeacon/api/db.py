"""SQLite persistence layer (M13, spec section 12). Truth logs are NEVER stored here."""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS runs (
    id TEXT PRIMARY KEY,
    started_utc REAL,
    mode TEXT,
    config_json TEXT,
    git_hash TEXT,
    versions_json TEXT
);
CREATE TABLE IF NOT EXISTS packets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT,
    t_host REAL,
    beacon_id INTEGER,
    seq INTEGER,
    ok INTEGER,
    fei_hz REAL,
    rssi REAL,
    snr REAL,
    flags INTEGER,
    gnss_ok INTEGER,
    lat REAL,
    lon REAL,
    hacc_m REAL,
    train_idx INTEGER,
    train_len INTEGER,
    hex TEXT
);
CREATE TABLE IF NOT EXISTS epochs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT,
    beacon_id INTEGER,
    epoch_key INTEGER,
    t_orbit REAL,
    f_hz REAL,
    sigma_hz REAL,
    n_packets INTEGER,
    train_len INTEGER,
    elev_deg REAL
);
CREATE TABLE IF NOT EXISTS fixes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT,
    beacon_id INTEGER,
    t_utc REAL,
    source TEXT CHECK(source IN ('gnss','doppler')),
    lat REAL,
    lon REAL,
    cov_en_json TEXT,
    sig_along_m REAL,
    sig_cross_m REAL,
    ambiguity TEXT,
    alt_lat REAL,
    alt_lon REAL,
    quality_json TEXT
);
CREATE TABLE IF NOT EXISTS tracks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT,
    beacon_id INTEGER,
    t_utc REAL,
    e_m REAL,
    n_m REAL,
    ve REAL,
    vn REAL,
    be REAL,
    bn REAL,
    lat REAL,
    lon REAL,
    cov_json TEXT
);
CREATE TABLE IF NOT EXISTS forecasts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT,
    beacon_id INTEGER,
    issued_utc REAL,
    lead_h REAL,
    geojson TEXT,
    area_km2 REAL,
    ellipse_json TEXT,
    n_particles INTEGER,
    env_source TEXT
);
CREATE TABLE IF NOT EXISTS env_samples (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    t_utc REAL,
    lat REAL,
    lon REAL,
    u_c REAL,
    v_c REAL,
    u_w REAL,
    v_w REAL,
    source TEXT
);
CREATE TABLE IF NOT EXISTS alerts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT,
    beacon_id INTEGER,
    t_utc REAL,
    level TEXT,
    message TEXT,
    ack_state TEXT
);
CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT,
    t_utc REAL,
    level TEXT,
    module TEXT,
    message TEXT,
    data_json TEXT
);
"""


class SeaBeaconDB:
    """Thread-safe lightweight SQLite wrapper matching spec §12 schema."""

    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.executescript(SCHEMA_SQL)
        self._conn.commit()

    def close(self) -> None:
        self._conn.close()

    def insert_run(
        self,
        run_id: str,
        started_utc: float,
        mode: str,
        config: dict[str, Any],
        git_hash: str,
        versions: dict[str, str],
    ) -> None:
        self._conn.execute(
            "INSERT OR REPLACE INTO runs (id, started_utc, mode, config_json, git_hash, versions_json) VALUES (?, ?, ?, ?, ?, ?)",
            (run_id, started_utc, mode, json.dumps(config), git_hash, json.dumps(versions)),
        )
        self._conn.commit()

    def insert_packet(self, row: dict[str, Any]) -> None:
        self._conn.execute(
            """INSERT INTO packets
            (run_id, t_host, beacon_id, seq, ok, fei_hz, rssi, snr, flags, gnss_ok, lat, lon, hacc_m, train_idx, train_len, hex)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                row["run_id"],
                row["t_host"],
                row["beacon_id"],
                row["seq"],
                1 if row["ok"] else 0,
                row["fei_hz"],
                row["rssi"],
                row["snr"],
                row.get("flags", 0),
                1 if row.get("gnss_ok") else 0,
                row.get("lat"),
                row.get("lon"),
                row.get("hacc_m"),
                row.get("train_idx", 0),
                row.get("train_len", 1),
                row.get("hex", ""),
            ),
        )
        self._conn.commit()

    def insert_epoch(self, row: dict[str, Any]) -> None:
        self._conn.execute(
            """INSERT INTO epochs
            (run_id, beacon_id, epoch_key, t_orbit, f_hz, sigma_hz, n_packets, train_len, elev_deg)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                row["run_id"],
                row["beacon_id"],
                row["epoch_key"],
                row["t_orbit"],
                row["f_hz"],
                row["sigma_hz"],
                row["n_packets"],
                row["train_len"],
                row.get("elev_deg"),
            ),
        )
        self._conn.commit()

    def insert_fix(self, row: dict[str, Any]) -> None:
        alt = row.get("alt")
        self._conn.execute(
            """INSERT INTO fixes
            (run_id, beacon_id, t_utc, source, lat, lon, cov_en_json, sig_along_m, sig_cross_m, ambiguity, alt_lat, alt_lon, quality_json)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                row["run_id"],
                row["beacon_id"],
                row["t_utc"],
                row["source"],
                row["lat"],
                row["lon"],
                json.dumps(row["cov_en_m2"]),
                row["sig_along_m"],
                row["sig_cross_m"],
                row["ambiguity"],
                alt[0] if alt else None,
                alt[1] if alt else None,
                json.dumps(row.get("quality", {})),
            ),
        )
        self._conn.commit()

    def insert_track(self, row: dict[str, Any]) -> None:
        self._conn.execute(
            """INSERT INTO tracks
            (run_id, beacon_id, t_utc, e_m, n_m, ve, vn, be, bn, lat, lon, cov_json)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                row["run_id"],
                row["beacon_id"],
                row["t_utc"],
                row["e_m"],
                row["n_m"],
                row["ve"],
                row["vn"],
                row["be"],
                row["bn"],
                row["lat"],
                row["lon"],
                json.dumps(row["cov"]),
            ),
        )
        self._conn.commit()

    def insert_forecast(self, row: dict[str, Any]) -> None:
        self._conn.execute(
            """INSERT INTO forecasts
            (run_id, beacon_id, issued_utc, lead_h, geojson, area_km2, ellipse_json, n_particles, env_source)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                row["run_id"],
                row["beacon_id"],
                row["issued_utc"],
                row["lead_h"],
                json.dumps(row["geojson"]),
                row["area_km2"],
                json.dumps(row["ellipse"]),
                row["n_particles"],
                row["env_source"],
            ),
        )
        self._conn.commit()

    def insert_alert(self, row: dict[str, Any]) -> None:
        self._conn.execute(
            "INSERT INTO alerts (run_id, beacon_id, t_utc, level, message, ack_state) VALUES (?, ?, ?, ?, ?, ?)",
            (row["run_id"], row["beacon_id"], row["t_utc"], row["level"], row["message"], row["ack_state"]),
        )
        self._conn.commit()

    def insert_env_sample(self, row: dict[str, Any]) -> None:
        self._conn.execute(
            "INSERT INTO env_samples (t_utc, lat, lon, u_c, v_c, u_w, v_w, source) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (row["t_utc"], row["lat"], row["lon"], row["u_c"], row["v_c"], row["u_w"], row["v_w"], row["source"]),
        )
        self._conn.commit()

    def insert_event(self, run_id: str, t_utc: float, level: str, module: str, message: str, data: dict[str, Any] | None = None) -> None:
        self._conn.execute(
            "INSERT INTO events (run_id, t_utc, level, module, message, data_json) VALUES (?, ?, ?, ?, ?, ?)",
            (run_id, t_utc, level, module, message, json.dumps(data or {})),
        )
        self._conn.commit()

    def update_alert_ack(self, run_id: str, beacon_id: int, ack_state: str) -> int:
        cur = self._conn.execute(
            "UPDATE alerts SET ack_state = ? WHERE id = (SELECT id FROM alerts WHERE run_id = ? AND beacon_id = ? ORDER BY id DESC LIMIT 1)",
            (ack_state, run_id, beacon_id),
        )
        self._conn.commit()
        return cur.rowcount

    def latest_run(self) -> dict[str, Any] | None:
        row = self._conn.execute("SELECT * FROM runs ORDER BY started_utc DESC LIMIT 1").fetchone()
        return dict(row) if row else None

    def get_packets(self, run_id: str | None = None, limit: int = 200) -> list[dict[str, Any]]:
        if run_id:
            rows = self._conn.execute("SELECT * FROM packets WHERE run_id = ? ORDER BY id DESC LIMIT ?", (run_id, limit)).fetchall()
        else:
            rows = self._conn.execute("SELECT * FROM packets ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
        return [dict(r) for r in reversed(rows)]

    def get_epochs(self, run_id: str | None = None) -> list[dict[str, Any]]:
        if run_id:
            rows = self._conn.execute("SELECT * FROM epochs WHERE run_id = ? ORDER BY t_orbit ASC", (run_id,)).fetchall()
        else:
            rows = self._conn.execute("SELECT * FROM epochs ORDER BY t_orbit ASC").fetchall()
        return [dict(r) for r in rows]

    def get_fixes(self, run_id: str | None = None, source: str | None = None) -> list[dict[str, Any]]:
        clauses = []
        params: list[Any] = []
        if run_id:
            clauses.append("run_id = ?")
            params.append(run_id)
        if source:
            clauses.append("source = ?")
            params.append(source)
        where = ("WHERE " + " AND ".join(clauses)) if clauses else ""
        rows = self._conn.execute(f"SELECT * FROM fixes {where} ORDER BY t_utc ASC", params).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["cov_en_m2"] = json.loads(d.pop("cov_en_json"))
            d["quality"] = json.loads(d.pop("quality_json"))
            d["alt"] = [d["alt_lat"], d["alt_lon"]] if d["alt_lat"] is not None else None
            out.append(d)
        return out

    def get_track(self, run_id: str | None = None) -> list[dict[str, Any]]:
        if run_id:
            rows = self._conn.execute("SELECT * FROM tracks WHERE run_id = ? ORDER BY t_utc ASC", (run_id,)).fetchall()
        else:
            rows = self._conn.execute("SELECT * FROM tracks ORDER BY t_utc ASC").fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["cov"] = json.loads(d.pop("cov_json"))
            out.append(d)
        return out

    def get_forecasts(self, run_id: str | None = None, lead_h: float | None = None) -> list[dict[str, Any]]:
        clauses = []
        params: list[Any] = []
        if run_id:
            clauses.append("run_id = ?")
            params.append(run_id)
        if lead_h is not None:
            clauses.append("ABS(lead_h - ?) < 0.01")
            params.append(lead_h)
        where = ("WHERE " + " AND ".join(clauses)) if clauses else ""
        rows = self._conn.execute(f"SELECT * FROM forecasts {where} ORDER BY issued_utc DESC, lead_h ASC", params).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["geojson"] = json.loads(d["geojson"])
            d["ellipse"] = json.loads(d.pop("ellipse_json"))
            out.append(d)
        return out

    def get_alerts(self, run_id: str | None = None) -> list[dict[str, Any]]:
        if run_id:
            rows = self._conn.execute("SELECT * FROM alerts WHERE run_id = ? ORDER BY id ASC", (run_id,)).fetchall()
        else:
            rows = self._conn.execute("SELECT * FROM alerts ORDER BY id ASC").fetchall()
        return [dict(r) for r in rows]

    def get_env_samples(self) -> list[dict[str, Any]]:
        rows = self._conn.execute("SELECT * FROM env_samples ORDER BY t_utc ASC LIMIT 100").fetchall()
        return [dict(r) for r in rows]
