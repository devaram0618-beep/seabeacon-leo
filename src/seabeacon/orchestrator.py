"""End-to-end orchestrator (M17): preflight checks, VIRTUAL/REPLAY/HIL/REAL pipelines, DB persistence."""
from __future__ import annotations

import asyncio
import datetime as dt
import importlib.metadata
import json
import subprocess
import time
from pathlib import Path
from typing import Any

import numpy as np
import yaml

from seabeacon.api.db import SeaBeaconDB
from seabeacon.common.config import AppConfig, ensure_api_key, resolve_path
from seabeacon.common.geo import ellipse_polygon_latlon, enu_to_latlon
from seabeacon.common.logging import get_logger
from seabeacon.common.time import unix_to_iso
from seabeacon.common.types import Fix, GnssFix, SerialEvent
from seabeacon.drift.ensemble import run_ensemble
from seabeacon.drift.env_service import EnvService
from seabeacon.drift.leeway import load_leeway_class
from seabeacon.est.doppler_ls import localise
from seabeacon.est.ekf import EKF
from seabeacon.eval.evaluator import evaluate_run
from seabeacon.io.serial_hub import SerialHub, detect_ports, parse_serial_line
from seabeacon.orbit import load_orbit_or_fallback
from seabeacon.rescue.alerts import AlertManager
from seabeacon.rf.observations import EpochBuilder
from seabeacon.scenario.hil import resolve_pass_window, run_hil_pass, run_virtual_pass
from seabeacon.scenario.ocean import simulate_synthetic_ocean

logger = get_logger("orchestrator")


def _git_hash() -> str:
    try:
        out = subprocess.check_output(["git", "rev-parse", "--short", "HEAD"], stderr=subprocess.DEVNULL, text=True)
        return out.strip()
    except (OSError, subprocess.SubprocessError):
        return "no-git"


def _versions() -> dict[str, str]:
    pkgs = ("numpy", "scipy", "sgp4", "pyproj", "pyserial", "pydantic", "fastapi", "shapely", "contourpy")
    res: dict[str, str] = {}
    for p in pkgs:
        try:
            res[p] = importlib.metadata.version(p)
        except importlib.metadata.PackageNotFoundError:
            res[p] = "not-installed"
    return res


def preflight(cfg: AppConfig, mode: str) -> dict[str, Any]:
    """Run startup preflight checks and return structured status."""
    tle_path = resolve_path(cfg.pass_cfg.tle_file)
    lw_path = resolve_path(cfg.drift.leeway_json)
    truth_dir = resolve_path(cfg.run.data_dir) / "truth"
    truth_dir.mkdir(parents=True, exist_ok=True)
    truth_writable = truth_dir.is_dir()

    ports = detect_ports(cfg.node)
    issues: list[str] = []
    if not lw_path.is_file():
        issues.append(f"Missing leeway JSON: {lw_path}")
    if mode in ("hil", "real"):
        if not ports.receiver_port:
            issues.append("Receiver serial port not detected")
        if mode == "hil" and not ports.beacon_port:
            issues.append("Beacon serial port not detected")
    return {
        "ok": len(issues) == 0,
        "mode": mode,
        "tle_exists": tle_path.is_file(),
        "tle_file": str(tle_path),
        "leeway_exists": lw_path.is_file(),
        "truth_dir_writable": truth_writable,
        "ports": {"beacon": ports.beacon_port, "receiver": ports.receiver_port, "all": ports.candidates},
        "issues": issues,
    }


def _make_run_id(mode: str, seed: int) -> str:
    stamp = dt.datetime.now(dt.UTC).strftime("%Y%m%d_%H%M%S")
    return f"{mode}_{stamp}_s{seed}"


def _persist_and_process_events(
    cfg: AppConfig,
    run_id: str,
    mode: str,
    rx_events: list[SerialEvent],
    pass_start_utc: float,
    run_start_t_host: float,
    orbit: Any,
    db: SeaBeaconDB,
    *,
    seed: int = 42,
    offline_env: bool = True,
    truth_path: Path | None = None,
    run_dir: Path,
    prior: tuple[float, float] | None = None,
) -> dict[str, Any]:
    """Process receiver serial events through M4 -> M7 -> M10 -> M11 -> M12 -> (post-run M16)."""
    run_dir.mkdir(parents=True, exist_ok=True)
    started_utc = pass_start_utc
    db.insert_run(run_id, started_utc, mode, cfg.to_safe_dict(), _git_hash(), _versions())
    (run_dir / "config_snapshot.yaml").write_text(yaml.safe_dump(cfg.to_safe_dict(), sort_keys=False), encoding="utf-8")

    alerts = AlertManager(cfg.rescue, run_id)
    ob = EpochBuilder(
        cfg,
        run_id=run_id,
        pass_start_utc=pass_start_utc,
        run_start_t_host=run_start_t_host,
        gnss_source_default="sim" if mode in ("virtual", "replay") else "gnss",
    )

    epochs: list[Any] = []
    gnss_fixes: list[GnssFix] = []
    pkt_dicts: list[dict[str, Any]] = []
    latencies_ms: list[float] = []

    for ev in rx_events:
        t0_proc = time.perf_counter()
        pkt, new_obs, new_gnss = ob.feed_event(ev)
        if pkt is not None:
            fr = pkt.frame
            p_row = {
                "run_id": run_id,
                "t_host": pkt.t_host,
                "beacon_id": pkt.beacon_id,
                "seq": pkt.seq,
                "ok": pkt.ok,
                "fei_hz": pkt.fei_hz,
                "rssi": pkt.rssi,
                "snr": pkt.snr,
                "flags": (
                    (int(fr.sos) << 7) | (int(fr.gnss_ok) << 6) | (int(fr.hil) << 3) | 1
                    if fr
                    else 0
                ),
                "gnss_ok": fr.gnss_ok if fr else False,
                "lat": fr.lat if fr else None,
                "lon": fr.lon if fr else None,
                "hacc_m": fr.hacc_m if fr else None,
                "train_idx": fr.train_idx if fr else 0,
                "train_len": fr.train_len if fr else 1,
                "hex": pkt.raw_hex,
            }
            db.insert_packet(p_row)
            pkt_dicts.append(p_row)
            if pkt.ok:
                al = alerts.on_packet_detected(pkt.beacon_id, pass_start_utc + (pkt.t_host - run_start_t_host), pkt.seq)
                if al is not None:
                    db.insert_alert(al.model_dump())
        epochs.extend(new_obs)
        gnss_fixes.extend(new_gnss)
        latencies_ms.append((time.perf_counter() - t0_proc) * 1000.0)

    epochs.extend(ob.flush())
    epoch_dicts: list[dict[str, Any]] = []
    for ep in epochs:
        ed = ep.model_dump()
        ed["run_id"] = run_id
        db.insert_epoch(ed)
        epoch_dicts.append(ed)

    # M7 BLIND Doppler solver (never receives truth or injected shifts!)
    # 1) Ambiguous run (no prior) to surface A & B mirror candidates
    dop_ambig = localise(epochs, orbit, cfg.radio.nominal_hz, prior=None, cfg=cfg.solver)
    # 2) Resolved run using latest GNSS fix (or coarse port region hint from caller)
    eff_prior: tuple[float, float] | None = prior
    if eff_prior is None and gnss_fixes:
        eff_prior = (gnss_fixes[0].lat, gnss_fixes[0].lon)
    dop_fix = localise(epochs, orbit, cfg.radio.nominal_hz, prior=eff_prior, cfg=cfg.solver) if eff_prior else dop_ambig

    fixes_to_store: list[dict[str, Any]] = []
    if gnss_fixes:
        gf = gnss_fixes[-1]
        g_cov = np.eye(2) * (max(gf.hacc_m, 1.0) ** 2)
        g_row = {
            "run_id": run_id,
            "beacon_id": gf.beacon_id,
            "t_utc": gf.t_utc,
            "source": "gnss",
            "lat": gf.lat,
            "lon": gf.lon,
            "cov_en_m2": g_cov.tolist(),
            "sig_along_m": gf.hacc_m,
            "sig_cross_m": gf.hacc_m,
            "ambiguity": "none",
            "alt": None,
            "quality": {
                "fix_origin": gf.source,
                "hacc_m": gf.hacc_m,
                "ellipse_95": ellipse_polygon_latlon(gf.lat, gf.lon, g_cov, p=0.95),
            },
        }
        db.insert_fix(g_row)
        fixes_to_store.append(g_row)

    if isinstance(dop_fix, Fix):
        q = dict(dop_fix.quality)
        if isinstance(dop_ambig, Fix) and dop_ambig.alt is not None:
            q["ab_no_prior"] = {
                "a": [dop_ambig.lat, dop_ambig.lon],
                "b": [dop_ambig.alt[0], dop_ambig.alt[1]],
                "separation_km": dop_ambig.quality.get("ab_separation_km", 0.0),
            }
        q["ellipse_95"] = ellipse_polygon_latlon(dop_fix.lat, dop_fix.lon, dop_fix.cov_en_m2, p=0.95)
        d_row = {
            "run_id": run_id,
            "beacon_id": dop_fix.beacon_id,
            "t_utc": dop_fix.t_utc,
            "source": "doppler",
            "lat": dop_fix.lat,
            "lon": dop_fix.lon,
            "cov_en_m2": dop_fix.cov_en_m2.tolist(),
            "sig_along_m": dop_fix.sig_along_m,
            "sig_cross_m": dop_fix.sig_cross_m,
            "ambiguity": dop_fix.ambiguity,
            "alt": list(dop_fix.alt) if dop_fix.alt else None,
            "quality": q,
        }
        db.insert_fix(d_row)
        fixes_to_store.append(d_row)
        al = alerts.on_fix_located(dop_fix.beacon_id, dop_fix.t_utc, "doppler", dop_fix.lat, dop_fix.lon)
        if al is not None:
            db.insert_alert(al.model_dump())
    else:
        db.insert_event(run_id, pass_start_utc, "WARNING", "doppler_ls", f"Insufficient: {dop_fix.reason}")

    # M8/M9/M10/M11: Environment -> Leeway -> EKF drift track -> 500-particle ensemble forecast
    anchor_lat = dop_fix.lat if isinstance(dop_fix, Fix) else (gnss_fixes[0].lat if gnss_fixes else cfg.pass_cfg.truth_position.lat)
    anchor_lon = dop_fix.lon if isinstance(dop_fix, Fix) else (gnss_fixes[0].lon if gnss_fixes else cfg.pass_cfg.truth_position.lon)
    beacon_id = dop_fix.beacon_id if isinstance(dop_fix, Fix) else (gnss_fixes[0].beacon_id if gnss_fixes else 1)

    lw_class = load_leeway_class(cfg.drift.object_class, cfg.drift.leeway_json)
    env_svc = EnvService(cfg.env)
    env_field = env_svc.load_field(anchor_lat, anchor_lon, offline=offline_env)
    env_sample = env_field.sample(pass_start_utc, anchor_lat, anchor_lon)
    db.insert_env_sample(env_sample.model_dump())

    # Simulate 24h drift demo track in synthetic ocean (labelled SYNTHETIC) seeded deterministically
    oc_demo = simulate_synthetic_ocean(
        seed,
        t0_utc=pass_start_utc,
        ref_lat_deg=anchor_lat,
        ref_lon_deg=anchor_lon,
        forecast_leeway=lw_class,
        duration_h=float(cfg.drift.horizon_h),
        dt_s=float(cfg.ekf.step_s),
        crosswind_flip_per_h=cfg.drift.crosswind_flip_per_h,
    )
    rng_ekf = np.random.default_rng(seed + 77)
    init_cov = dop_fix.cov_en_m2 if isinstance(dop_fix, Fix) else np.eye(2) * 15.0**2
    ekf = EKF(
        cfg.ekf,
        beacon_id=beacon_id,
        ref_lat_deg=anchor_lat,
        ref_lon_deg=anchor_lon,
        t_utc=pass_start_utc,
        leeway_class=lw_class,
        init_cov_en_m2=init_cov,
    )
    track_rows: list[dict[str, Any]] = []
    # Assimilate GNSS for first 3 h (every 10 min) then Doppler fix updates every ~100 min
    t_loss = 3.0 * 3600.0
    next_dop = t_loss + 1800.0
    use_env = oc_demo.forecast_env if env_field.source == "SYNTHETIC" else env_field
    for k in range(1, min(73, len(oc_demo.times_utc))):
        tk = float(oc_demo.times_utc[k])
        st = ekf.predict(tk, use_env)
        elapsed = tk - pass_start_utc
        if elapsed <= t_loss and k % 2 == 0 and gnss_fixes:
            la_z = float(oc_demo.lats[k] + rng_ekf.normal(0.0, 10.0 / 111_320.0))
            lo_z = float(oc_demo.lons[k] + rng_ekf.normal(0.0, 10.0 / 108_000.0))
            st, _, _ = ekf.update(GnssFix(beacon_id=beacon_id, t_utc=tk, lat=la_z, lon=lo_z, hacc_m=10.0, source="sim"))
        elif elapsed > t_loss and elapsed >= next_dop and isinstance(dop_fix, Fix):
            de, dn = float(rng_ekf.normal(0.0, max(50.0, dop_fix.sig_along_m * 0.6))), float(
                rng_ekf.normal(0.0, max(50.0, dop_fix.sig_cross_m * 0.6))
            )
            la_d, lo_d, _ = enu_to_latlon(oc_demo.east_m[k] + de, oc_demo.north_m[k] + dn, anchor_lat, anchor_lon)
            st, _, _ = ekf.update(
                Fix(
                    beacon_id=beacon_id,
                    t_utc=tk,
                    source="doppler",
                    lat=float(la_d),
                    lon=float(lo_d),
                    cov_en_m2=dop_fix.cov_en_m2,
                    sig_along_m=dop_fix.sig_along_m,
                    sig_cross_m=dop_fix.sig_cross_m,
                    ambiguity="resolved",
                )
            )
            next_dop += 6000.0

        t_row = {
            "run_id": run_id,
            "beacon_id": beacon_id,
            "t_utc": st.t_utc,
            "e_m": float(st.x[0]),
            "n_m": float(st.x[1]),
            "ve": st.ve_mps,
            "vn": st.vn_mps,
            "be": float(st.x[2]),
            "bn": float(st.x[3]),
            "lat": st.lat,
            "lon": st.lon,
            "cov": st.P.tolist(),
        }
        db.insert_track(t_row)
        track_rows.append(t_row)

    last_st = ekf.state()
    al_tr = alerts.on_track_updated(beacon_id, last_st.t_utc, last_st.lat, last_st.lon)
    if al_tr is not None:
        db.insert_alert(al_tr.model_dump())

    # Forecast search-area polygons (50/90/95%) at 1, 3, 6, 12, 24 h from current track state
    rng_ens = np.random.default_rng(seed + 999)
    forecasts = run_ensemble(
        last_st,
        use_env,
        lw_class,
        cfg.drift,
        cfg.ekf,
        ref_lat_deg=anchor_lat,
        ref_lon_deg=anchor_lon,
        rng=rng_ens,
    )
    forecast_rows: list[dict[str, Any]] = []
    for fc in forecasts:
        fc_geojson = {
            "type": "FeatureCollection",
            "features": [
                {
                    "type": "Feature",
                    "properties": {"prob": float(p_key), "area_km2": round(fc.area_km2[p_key], 3), "lead_h": fc.lead_h},
                    "geometry": geom,
                }
                for p_key, geom in fc.polygons.items()
            ],
        }
        f_row = {
            "run_id": run_id,
            "beacon_id": fc.beacon_id,
            "issued_utc": fc.issued_utc,
            "lead_h": fc.lead_h,
            "geojson": fc_geojson,
            "area_km2": float(fc.area_km2.get("0.95", 0.0)),
            "ellipse": fc.ellipse,
            "n_particles": fc.n_particles,
            "env_source": env_field.source,
        }
        db.insert_forecast(f_row)
        forecast_rows.append(f_row)

    # Save deterministic JSON outputs per run
    (run_dir / "epochs.json").write_text(json.dumps(epoch_dicts, indent=2), encoding="utf-8")
    (run_dir / "fixes.json").write_text(json.dumps(fixes_to_store, indent=2), encoding="utf-8")
    (run_dir / "track.json").write_text(json.dumps(track_rows, indent=2), encoding="utf-8")
    (run_dir / "forecasts.json").write_text(json.dumps(forecast_rows, indent=2), encoding="utf-8")
    (run_dir / "link_stats.json").write_text(json.dumps(ob.link_stats().model_dump(), indent=2), encoding="utf-8")

    # M16 Evaluator (reads private truth log strictly AFTER processing completes)
    metrics: dict[str, Any] | None = None
    if truth_path is not None and truth_path.is_file():
        metrics = evaluate_run(
            run_dir,
            truth_path,
            fixes=fixes_to_store,
            epochs=epoch_dicts,
            packets=pkt_dicts,
            forecasts=forecast_rows,
            latencies_ms=latencies_ms,
            eval_run_id=run_id,
            eval_label=mode.upper(),
        )

    return {
        "run_id": run_id,
        "mode": mode,
        "n_packets": len(pkt_dicts),
        "n_epochs": len(epoch_dicts),
        "n_fixes": len(fixes_to_store),
        "n_track": len(track_rows),
        "n_forecasts": len(forecast_rows),
        "env_source": env_field.source,
        "leeway_class": lw_class.obj_key,
        "metrics": metrics,
        "run_dir": str(run_dir),
    }


def execute_virtual_run(
    cfg: AppConfig,
    *,
    run_id: str | None = None,
    seed: int = 42,
    gnss_denied: bool = False,
    time_compression: float = 1.0,
    offline_env: bool = True,
    db_path: Path | None = None,
    prior: tuple[float, float] | None = None,
) -> dict[str, Any]:
    """Run complete end-to-end VIRTUAL pipeline (hidden truth -> virtual radio -> blind solver -> EKF -> polygons -> evaluator)."""
    rid = run_id or _make_run_id("virtual", seed)
    orbit = load_orbit_or_fallback(resolve_path(cfg.pass_cfg.tle_file))
    pw = resolve_pass_window(cfg, orbit)
    data_dir = resolve_path(cfg.run.data_dir)
    run_dir = data_dir / "runs" / rid
    truth_dir = data_dir / "truth"

    sched, rx_events, truth_path, serial_path = run_virtual_pass(
        cfg,
        orbit,
        rid,
        seed=seed,
        pass_window=pw,
        sim_gnss=not gnss_denied,
        gnss_denied=gnss_denied,
        time_compression=time_compression,
        truth_dir=truth_dir,
        runs_dir=data_dir / "runs" / rid,
    )
    # Persist pass metadata (public non-truth info needed for deterministic REPLAY)
    meta = {
        "run_id": rid,
        "mode": "virtual",
        "seed": seed,
        "pass_start_utc": sched.pass_start_utc,
        "run_start_t_host": 1000.0,
        "gnss_denied": gnss_denied,
        "orbit_name": sched.orbit_name,
        "orbit_source": sched.orbit_source,
        "prior": list(prior) if prior else None,
        "serial_log": str(serial_path),
        "created_utc": unix_to_iso(time.time()),
    }
    (run_dir / "run_meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")

    # Coarse regional prior (e.g. Bay of Bengal port zone ~60 km off if GNSS-denied so A/B branch can still resolve)
    eff_prior = prior
    if eff_prior is None and gnss_denied:
        eff_prior = (13.4, 81.5)

    db = SeaBeaconDB(db_path or data_dir / "seabeacon.db")
    try:
        res = _persist_and_process_events(
            cfg,
            rid,
            "virtual",
            rx_events,
            sched.pass_start_utc,
            1000.0,
            orbit,
            db,
            seed=seed,
            offline_env=offline_env,
            truth_path=truth_path,
            run_dir=run_dir,
            prior=eff_prior,
        )
    finally:
        db.close()
    return res


def execute_replay_run(
    cfg: AppConfig,
    source_run_id: str,
    *,
    new_run_id: str | None = None,
    db_path: Path | None = None,
) -> dict[str, Any]:
    """Deterministically replay a previously recorded run's serial.jsonl (AC-07)."""
    data_dir = resolve_path(cfg.run.data_dir)
    src_dir = data_dir / "runs" / source_run_id
    serial_path = src_dir / "serial.jsonl"
    meta_path = src_dir / "run_meta.json"
    if not serial_path.is_file() or not meta_path.is_file():
        raise FileNotFoundError(f"Replay source artifacts missing in {src_dir}")

    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    rid = new_run_id or f"replay_{source_run_id}"
    run_dir = data_dir / "runs" / rid
    orbit = load_orbit_or_fallback(resolve_path(cfg.pass_cfg.tle_file))

    rx_events: list[SerialEvent] = []
    for line in serial_path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        rec = json.loads(line)
        if rec.get("node") == "receiver":
            ev = parse_serial_line("receiver", rec["raw_line"], t_host_ns=int(rec["t_host_ns"]))
            if ev is not None:
                rx_events.append(ev)

    truth_path = data_dir / "truth" / f"{source_run_id}.json"
    prior = tuple(meta["prior"]) if meta.get("prior") else None
    if prior is None and meta.get("gnss_denied"):
        prior = (13.4, 81.5)

    db = SeaBeaconDB(db_path or data_dir / "seabeacon.db")
    try:
        res = _persist_and_process_events(
            cfg,
            rid,
            "replay",
            rx_events,
            float(meta["pass_start_utc"]),
            float(meta["run_start_t_host"]),
            orbit,
            db,
            seed=int(meta["seed"]),
            offline_env=True,
            truth_path=truth_path if truth_path.is_file() else None,
            run_dir=run_dir,
            prior=prior,
        )
    finally:
        db.close()
    return res


async def execute_hil_or_real_run(cfg: AppConfig, mode: str, *, run_id: str | None = None, gnss_denied: bool = False) -> dict[str, Any]:
    """Run live HIL or REAL session against connected ESP32 nodes."""
    pf = preflight(cfg, mode)
    if not pf["ok"]:
        raise RuntimeError("Preflight failed: " + "; ".join(pf["issues"]))
    rid = run_id or _make_run_id(mode, 0)
    orbit = load_orbit_or_fallback(resolve_path(cfg.pass_cfg.tle_file))
    hub = SerialHub(cfg.node)
    await hub.start()
    try:
        if mode == "hil":
            pw = resolve_pass_window(cfg, orbit)
            sched, truth_path = await run_hil_pass(cfg, orbit, hub, rid, pass_window=pw, gnss_denied=gnss_denied)
            pass_start = sched.pass_start_utc
        else:
            # REAL mode: collect live AUTO frames until Ctrl-C / configured window
            await asyncio.sleep(60.0)
            truth_path = None
            pass_start = time.time()
    finally:
        await hub.stop()

    data_dir = resolve_path(cfg.run.data_dir)
    run_dir = data_dir / "runs" / rid
    run_dir.mkdir(parents=True, exist_ok=True)
    serial_path = run_dir / "serial.jsonl"
    with serial_path.open("w", encoding="utf-8") as fh:
        for rec in hub.raw_log:
            fh.write(json.dumps(rec) + "\n")

    rx_events = [
        SerialEvent.model_validate(rec)
        for rec in hub.raw_log
        if rec.get("node") == "receiver"
    ]
    t0_host = rx_events[0].t_host if rx_events else 0.0
    db = SeaBeaconDB(data_dir / "seabeacon.db")
    try:
        res = _persist_and_process_events(
            cfg,
            rid,
            mode,
            rx_events,
            pass_start,
            t0_host,
            orbit,
            db,
            offline_env=False,
            truth_path=truth_path,
            run_dir=run_dir,
        )
    finally:
        db.close()
    return res


def get_api_key_display() -> str:
    return ensure_api_key()
