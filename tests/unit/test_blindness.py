"""Blindness enforcement test (Master Instruction rule 5, AC-02)."""
import ast
import pathlib

SRC_ROOT = pathlib.Path(__file__).resolve().parents[2] / "src" / "seabeacon"
FORBIDDEN_IMPORTS = ("seabeacon.scenario", "seabeacon.io", "scenario.hil", "scenario.virtual_radio")
FORBIDDEN_PARAM_NAMES = {
    "truth",
    "truth_lat",
    "truth_lon",
    "truth_position",
    "truth_path",
    "injected_shift",
    "doppler_schedule",
}


def test_est_and_drift_never_import_scenario_or_truth():
    for pkg in ("est", "drift"):
        for py in (SRC_ROOT / pkg).rglob("*.py"):
            tree = ast.parse(py.read_text(encoding="utf-8"), filename=str(py))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        for bad in FORBIDDEN_IMPORTS:
                            assert not alias.name.startswith(bad), f"{py}: forbidden import {alias.name}"
                elif isinstance(node, ast.ImportFrom) and node.module:
                    for bad in FORBIDDEN_IMPORTS:
                        assert not node.module.startswith(bad), f"{py}: forbidden import from {node.module}"
            # Also forbid referencing data/truth path string inside solver/tracker
            text = py.read_text(encoding="utf-8")
            assert "data/truth" not in text, f"{py}: references data/truth"
            assert "truth_position" not in text, f"{py}: references truth_position"


def test_solver_and_ekf_signatures_reject_truth_arguments():
    for target in (SRC_ROOT / "est" / "doppler_ls.py",):
        tree = ast.parse(target.read_text(encoding="utf-8"), filename=str(target))
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                args = [a.arg for a in node.args.args + node.args.kwonlyargs]
                for bad in FORBIDDEN_PARAM_NAMES:
                    assert bad not in args, f"{target}:{node.name} accepts forbidden arg {bad}"
