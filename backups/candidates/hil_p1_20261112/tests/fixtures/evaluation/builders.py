"""Builders for the evaluation tests: synthetic A / B1 / B2 runs in temporary
directories (file backend, scripted synthetic reviewer, synthetic test method
decision passed in the config). Synthetic engineering data only."""
from __future__ import annotations

import json
import shutil
from pathlib import Path

from smpf_mas.agents.backends import FileBackend
from smpf_mas.cases import load_case
from smpf_mas.experiment import run_experiment
from smpf_mas.reviewer import review_until_blocked
from smpf_mas.util import read_json

from tests.helpers import SYN, SYN_CONFIG, test_decision

FIXTURES = Path(__file__).resolve().parent


def synthetic_config(case, **over) -> dict:
    cfg = read_json(SYN_CONFIG)
    cfg["method_decision"] = test_decision(case, "weighted_additive_step13")
    cfg.update(over)
    return cfg


def build_runs(folder, runs_dir, conditions=("A", "B1", "B2"), **cfg_over) -> dict:
    """{condition: run_dir} for one case, all from the same config."""
    case = load_case(folder)
    out = run_experiment(case, lambda: FileBackend(case.fixture_dir, "synthetic_fixture"),
                         synthetic_config(case, **cfg_over), runs_dir, conditions,
                         reviewer=lambda run: review_until_blocked(run, case))
    return {c: Path(r["run_dir"]) for c, r in out["results"].items()}


def copy_run(run_dir, dst_root, name) -> Path:
    dst = Path(dst_root) / name
    shutil.copytree(run_dir, dst)
    return dst


def edit_json(path, fn) -> None:
    p = Path(path)
    obj = json.loads(p.read_text(encoding="utf-8"))
    fn(obj)
    p.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")


def alignment_file(dst, run_a, run_b) -> Path:
    text = (FIXTURES / "alignment_crossed.json").read_text(encoding="utf-8")
    text = text.replace("<RUN_A>", run_a).replace("<RUN_B1>", run_b)
    p = Path(dst)
    p.write_text(text, encoding="utf-8")
    return p


SYN_B = SYN[1]
SYN_A = SYN[0]
