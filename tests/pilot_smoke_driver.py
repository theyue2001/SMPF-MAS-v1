"""Scripted end-to-end driver for the pilot environment - SYNTHETIC cases only (engineering smoke test).

It plays the Claude Code side of a pilot: answers every pending task packet from the synthetic fixture files (the
same test doubles the engine tests use), transcribes a clearly-labelled placeholder usage record (not real usage),
and makes the B-condition human decisions with the scripted synthetic reviewer. It refuses any real case.
"""
from __future__ import annotations

import json
from pathlib import Path

from smpf_mas import METHOD_VERSION
from smpf_mas.cases import load_case
from smpf_mas.pilot import core
from smpf_mas.reviewer import ROLE, review_until_blocked
from smpf_mas.runlock import run_lock
from smpf_mas.util import ROOT, read_json, write_json
from smpf_mas.workflow import MASRun
from tests.helpers import submit_output

SYN01 = ROOT / "07_Pilot_Cases" / "synthetic_01"
SYN_CONFIG = ROOT / "configs" / "synthetic_engineering_test.json"
SMOKE_USAGE_SOURCE = "smoke_test_scripted_answer (placeholder, NOT real usage)"


def make_case(dest: Path) -> Path:
    """synthetic_01 with the research-team k ratings removed, so k candidates are needed (v0.10.8 path)."""
    import shutil
    dest = Path(dest)
    shutil.copytree(SYN01, dest)
    p = dest / "structured_needs.json"
    needs = read_json(p)
    for n in needs:
        n["importance"] = None
    write_json(p, needs)
    return dest


def synthetic_method_decision(case) -> dict:
    pw = case.proposed_weights
    return {"decision_id": f"SYN-PREREG-{case.case_id}", "decision_version": "1", "method": "multiplicative_step12",
            "approved_by_role": ROLE, "approved_by": "synthetic-script",
            "design_goal": "engineering smoke test of the pre-registered decision path",
            "reason": "synthetic test only; not a design-team decision", "method_version": METHOD_VERSION,
            "soc_weights": pw["soc_weights"], "integration_weights": pw["integration_weights"],
            "decided_at": "synthetic", "preregistered": True, "synthetic_test_only": True}


def make_config(case_dir: Path, dest: Path, **over) -> Path:
    case = load_case(case_dir)
    cfg = read_json(SYN_CONFIG)
    cfg.update(config_id="PILOT-SMOKE-SYN01-V0108", handbook_rules="v0.10.8", semantic_qc=True,
               sensitivity_alphas=[0, 0.5, 1], method_decision=synthetic_method_decision(case),
               evidence_provenance="synthetic_engineering_case",
               description="synthetic pilot smoke test (engineering only)")
    cfg.update(over)
    write_json(dest, cfg)
    return Path(dest)


def answer_packet(folder: Path, pk: dict) -> dict:
    from tests.test_phase3_claude_code import fixture_answer
    from tests.test_v0108 import answer
    if pk["task"] == "semantic_qc":
        return fixture_answer(folder, pk)
    return answer(folder, pk)


def _human(run_dir: Path, case) -> bool:
    """One round of scripted synthetic decisions on a MAS run; True when something was decided."""
    with run_lock(run_dir):
        run = MASRun.open(run_dir)
        try:
            reqs = run.requests()
            if not reqs:
                return False
            req = reqs[0]
            if "importance_review" in req["required_inputs"]:
                ap = run.ctx.memory.get("human", case.case_id, "approved/G1")
                run.submit_decision({"request_id": req["request_id"], "decision": "provide_input",
                                     "reviewer_id": "synthetic-script", "reviewer_role": ROLE,
                                     "rationale": "synthetic smoke test: accept every k candidate",
                                     "channel": "synthetic_script",
                                     "payload": {"importance_review": [{"need_id": u, "action": "accept"}
                                                                       for u in ap["approved_need_ids"]]}})
                return True
            before = len(run.ctx.memory.get("human", case.case_id, "human/decisions") or [])
            review_until_blocked(run, case, max_rounds=8)
            after = len(run.ctx.memory.get("human", case.case_id, "human/decisions") or [])
            return after > before
        finally:
            run.close()


def drive(pdir: Path, folder: Path, max_loops: int = 80) -> dict:
    case = load_case(folder)
    if case.case_type != "synthetic":
        raise RuntimeError("the scripted pilot driver only runs on synthetic engineering cases")
    answered = 0
    for _ in range(max_loops):
        progressed = False
        nxt = core.pilot_next(pdir)
        for run in nxt["runs"]:
            for a in run["actions"]:
                if a["type"] == "dispatch_subagent" and not a["answered"]:
                    pk = read_json(a["packet_path"])
                    submit_output(a, json.dumps(answer_packet(folder, pk), ensure_ascii=False),
                                                      encoding="utf-8")
                    core.record_usage(pdir, a["packet_path"], 0, 0, 0, source=SMOKE_USAGE_SOURCE)
                    answered += 1
                    progressed = True
            if run["status"] == "awaiting_human" and run["engine_condition"] != "A":
                progressed |= _human(Path(run["run_dir"]), case)
        core.pilot_advance(pdir)
        st = core.status(pdir)
        if all(r["status"] in ("completed", "failed") for r in st["runs"]) or not progressed:
            break
    return {"packets_answered": answered, "status": core.status(pdir)}
