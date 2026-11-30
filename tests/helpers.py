"""Shared test helpers. All runs go to temporary directories."""
from __future__ import annotations

import copy
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from smpf_mas import METHOD_VERSION
from smpf_mas.agents.backends import FileBackend
from smpf_mas.cases import load_case
from smpf_mas.util import ROOT, read_json
from smpf_mas.workflow import MASRun

PILOTS = ROOT / "07_Pilot_Cases"
SYN = [PILOTS / "synthetic_01", PILOTS / "synthetic_02"]
SYN_CONFIG = ROOT / "configs" / "synthetic_engineering_test.json"


class TmpCase(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="smpf_test_"))
        self.runs = self.tmp / "runs"

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def variant(self, src: Path, name: str, edit) -> Path:
        """Copy a pilot case and apply edit(files: dict[name -> obj]) in place."""
        dst = self.tmp / name
        shutil.copytree(src, dst)
        files = {p.name: read_json(p) for p in dst.glob("*.json")}
        edit(files)
        for fname, obj in files.items():
            (dst / fname).write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")
        return dst

    def mas(self, folder: Path, condition="B1", config=None, provenance="synthetic_fixture", backend=None):
        case = load_case(folder)
        be = backend or FileBackend(case.fixture_dir, provenance)
        return case, MASRun.create(case, condition, be, config or {}, self.runs)


def submit_output(packet: dict, text: str, encoding: str = "utf-8") -> Path:
    """Act as the orchestrator for one task packet: claim it (0.13.0 control plane: pending -> claimed, atomic, once)
    and then write the subagent's answer to its output_path. Legacy runs need no claim."""
    from smpf_mas import control
    out = Path(packet["output_path"])
    run_dir = out.parent.parent.parent  # <run_dir>/agent_tasks/<task_id>/output.json
    if control.enabled(run_dir):
        with control.RunControl(run_dir) as rc:
            p = rc.packet(out.parent.name)
            if p is not None and p["state"] == "pending":
                rc.claim(out.parent.name)
    out.write_text(text, encoding=encoding)
    return out


def test_decision(case, method="weighted_additive_step13", **over):
    d = {"decision_id": f"SYN-TEST-{case.case_id}", "decision_version": "1", "method": method,
         "approved_by_role": "synthetic_test_reviewer", "approved_by": "synthetic-script",
         "design_goal": "engineering test of the decision path", "reason": "synthetic test only",
         "method_version": METHOD_VERSION, "soc_weights": case.proposed_weights["soc_weights"],
         "integration_weights": case.proposed_weights["integration_weights"], "decided_at": "synthetic",
         "preregistered": False, "synthetic_test_only": True}
    d.update(over)
    return d


def decide(run, decision, **kw):
    req = run.requests()[0]
    d = {"request_id": req["request_id"], "decision": decision, "reviewer_id": "t1",
         "reviewer_role": "synthetic_test_reviewer", "rationale": "test", "channel": "test"}
    d.update(kw)
    return run.submit_decision(d)


def open_codes(run):
    return {i["code"] for r in run.requests() for i in r["issues"]}


def log_events(run, event_type=None):
    ev = run.ctx.log.read()
    return [e for e in ev if event_type is None or e["event_type"] == event_type]


def golden(folder: Path):
    return read_json(folder / "expected_calculation_output.json")


def assert_matches_golden(tc: unittest.TestCase, rows: list, folder: Path):
    g = {r["requirement_id"]: r for r in golden(folder)["all_requirement_scores_and_ranks"]}
    got = {r["requirement_id"]: r for r in rows}
    tc.assertEqual(set(g), set(got))
    for rid, exp in g.items():
        for k, v in exp.items():
            if isinstance(v, float):
                tc.assertAlmostEqual(got[rid][k], v, places=12, msg=f"{rid}.{k}")
            else:
                tc.assertEqual(got[rid][k], v, msg=f"{rid}.{k}")


def deep(o):
    return copy.deepcopy(o)
