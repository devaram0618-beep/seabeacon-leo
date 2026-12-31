"""Command-line entry point for SeaBeacon-LEO (`python -m seabeacon ...`)."""
from __future__ import annotations

import argparse
import asyncio
import importlib.metadata
import json
import sys
import time
from collections.abc import Sequence
from pathlib import Path

import uvicorn

from seabeacon.api.app import create_app
from seabeacon.common.config import ConfigError, ensure_api_key, load_config, resolve_path
from seabeacon.common.logging import setup_logging
from seabeacon.common.time import iso_to_unix, unix_to_iso
from seabeacon.eval.calibrate import calibrate_from_runs
from seabeacon.eval.evaluator import evaluate_run
from seabeacon.orbit import find_passes, load_orbit_or_fallback
from seabeacon.orchestrator import (
    execute_hil_or_real_run,
    execute_replay_run,
    execute_virtual_run,
    preflight,
)

KEY_PACKAGES = [
    "numpy",
    "scipy",
    "sgp4",
    "pyproj",
    "pyserial",
    "pyyaml",
    "pydantic",
    "fastapi",
    "uvicorn",
    "httpx",
    "shapely",
    "contourpy",
    "psutil",
    "matplotlib",
    "pytest",
    "ruff",
    "pyrtlsdr",
]


def _installed_versions() -> dict[str, str]:
    out: dict[str, str] = {"python": sys.version.split()[0]}
    for pkg in KEY_PACKAGES:
        try:
            out[pkg] = importlib.metadata.version(pkg)
        except importlib.metadata.PackageNotFoundError:
            out[pkg] = "not-installed"
    return out


def cmd_selftest(args: argparse.Namespace) -> int:
    try:
        cfg = load_config(args.config)
    except ConfigError as exc:
        print(f"CONFIG ERROR: {exc}", file=sys.stderr)
        return 1
    tle_path = resolve_path(cfg.pass_cfg.tle_file)
    leeway_path = resolve_path(cfg.drift.leeway_json)
    result = {
        "ok": True,
        "mode_default": cfg.run.mode,
        "radio_nominal_hz": cfg.radio.nominal_hz,
        "sf": cfg.radio.sf,
        "train_len": cfg.hil.train_len,
        "duty_cycle_limit": cfg.hil.duty_cycle_limit,
        "tle_exists": tle_path.is_file(),
        "tle_file": str(tle_path),
        "leeway_json_exists": leeway_path.is_file(),
        "leeway_json": str(leeway_path),
        "preflight_virtual": preflight(cfg, "virtual"),
        "versions": _installed_versions(),
    }
    print(json.dumps(result, indent=2))
    return 0


def cmd_find_passes(args: argparse.Namespace) -> int:
    cfg = load_config(args.config)
    orbit = load_orbit_or_fallback(resolve_path(args.tle or cfg.pass_cfg.tle_file))
    t0 = iso_to_unix(args.start) if args.start else time.time()
    passes = find_passes(args.lat, args.lon, orbit, t0, horizon_s=args.hours * 3600.0)
    rows = [
        {
            "start_utc": unix_to_iso(p.start_unix),
            "tca_utc": unix_to_iso(p.tca_unix),
            "end_utc": unix_to_iso(p.end_unix),
            "max_elev_deg": round(p.max_elev_deg, 2),
            "duration_s": round(p.duration_s, 1),
            "orbit_source": p.orbit_source,
            "satellite": orbit.name,
        }
        for p in passes
    ]
    print(json.dumps(rows, indent=2))
    return 0


def cmd_virtual(args: argparse.Namespace) -> int:
    cfg = load_config(args.config)
    tc = 1.0
    if args.accelerated:
        # Respect SF9 10% duty cycle: idle gap compressed within duty limit
        tc = 1.4
    res = execute_virtual_run(
        cfg,
        run_id=args.run_id,
        seed=args.seed,
        gnss_denied=args.gnss_denied,
        time_compression=tc,
        offline_env=not args.live_env,
    )
    print(json.dumps(res, indent=2))
    if args.serve:
        app = create_app(cfg, run_id=res["run_id"], api_key=ensure_api_key())
        uvicorn.run(app, host=cfg.api.host, port=cfg.api.port)
    return 0


def cmd_replay(args: argparse.Namespace) -> int:
    cfg = load_config(args.config)
    res = execute_replay_run(cfg, args.source_run_id, new_run_id=args.run_id)
    print(json.dumps(res, indent=2))
    return 0


def cmd_hil_or_real(args: argparse.Namespace, mode: str) -> int:
    cfg = load_config(args.config)
    try:
        res = asyncio.run(execute_hil_or_real_run(cfg, mode, run_id=args.run_id, gnss_denied=getattr(args, "gnss_denied", False)))
    except RuntimeError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(res, indent=2))
    return 0


def cmd_evaluate(args: argparse.Namespace) -> int:
    cfg = load_config(args.config)
    data_dir = resolve_path(cfg.run.data_dir)
    run_dir = data_dir / "runs" / args.run_id
    truth_path = data_dir / "truth" / f"{args.run_id}.json"
    if not truth_path.is_file():
        print(f"ERROR: truth file not found: {truth_path}", file=sys.stderr)
        return 1
    fixes = json.loads((run_dir / "fixes.json").read_text(encoding="utf-8"))
    epochs = json.loads((run_dir / "epochs.json").read_text(encoding="utf-8"))
    forecasts = json.loads((run_dir / "forecasts.json").read_text(encoding="utf-8"))
    res = evaluate_run(run_dir, truth_path, fixes=fixes, epochs=epochs, packets=[], forecasts=forecasts)
    print(json.dumps(res, indent=2))
    return 0


def cmd_calibrate(args: argparse.Namespace) -> int:
    cfg = load_config(args.config)
    data_dir = resolve_path(cfg.run.data_dir)
    out = Path(args.out) if args.out else data_dir / "calibration_patch.yaml"
    res = calibrate_from_runs(data_dir / "runs", data_dir / "truth", out)
    print(json.dumps(res, indent=2))
    return 0


def cmd_serve(args: argparse.Namespace) -> int:
    cfg = load_config(args.config)
    key = ensure_api_key()
    app = create_app(cfg, run_id=args.run_id, api_key=key)
    print(f"SeaBeacon-LEO API & Dashboard listening on http://{cfg.api.host}:{cfg.api.port}", file=sys.stderr)
    uvicorn.run(app, host=cfg.api.host, port=args.port or cfg.api.port)
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="seabeacon", description="SeaBeacon-LEO CLI")
    parser.add_argument("--config", default=None, help="Path to YAML config (default: config/default.yaml)")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("selftest", help="Validate config and report library versions")

    pv = sub.add_parser("virtual", help="Run full end-to-end VIRTUAL mode (no hardware)")
    pv.add_argument("--run-id", default=None)
    pv.add_argument("--seed", type=int, default=42)
    pv.add_argument("--gnss-denied", action="store_true")
    pv.add_argument("--accelerated", action="store_true")
    pv.add_argument("--live-env", action="store_true", help="Attempt live Open-Meteo fetch")
    pv.add_argument("--serve", action="store_true", help="Serve dashboard after run finishes")

    ph = sub.add_parser("hil", help="Run HIL Doppler-injection pass with beacon and receiver nodes")
    ph.add_argument("--run-id", default=None)
    ph.add_argument("--gnss-denied", action="store_true")

    pr = sub.add_parser("real", help="Run REAL mode listening for outdoor GNSS AUTO frames")
    pr.add_argument("--run-id", default=None)

    prp = sub.add_parser("replay", help="Replay recorded serial/event logs")
    prp.add_argument("source_run_id")
    prp.add_argument("--run-id", default=None)

    pe = sub.add_parser("evaluate", help="Evaluate a completed run against private truth log")
    pe.add_argument("run_id")

    pf = sub.add_parser("find-passes", help="Find visible LEO satellite passes for a lat/lon")
    pf.add_argument("--lat", type=float, default=13.0)
    pf.add_argument("--lon", type=float, default=82.0)
    pf.add_argument("--tle", default=None)
    pf.add_argument("--start", default=None)
    pf.add_argument("--hours", type=float, default=48.0)

    pc = sub.add_parser("calibrate", help="Propose covariance calibration patch from >=20 runs")
    pc.add_argument("--out", default=None)

    ps = sub.add_parser("serve", help="Launch FastAPI dashboard/API server")
    ps.add_argument("--run-id", default=None)
    ps.add_argument("--port", type=int, default=None)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    setup_logging("INFO")
    if args.command == "selftest":
        return cmd_selftest(args)
    if args.command == "virtual":
        return cmd_virtual(args)
    if args.command == "replay":
        return cmd_replay(args)
    if args.command == "hil":
        return cmd_hil_or_real(args, "hil")
    if args.command == "real":
        return cmd_hil_or_real(args, "real")
    if args.command == "evaluate":
        return cmd_evaluate(args)
    if args.command == "find-passes":
        return cmd_find_passes(args)
    if args.command == "calibrate":
        return cmd_calibrate(args)
    if args.command == "serve":
        return cmd_serve(args)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
