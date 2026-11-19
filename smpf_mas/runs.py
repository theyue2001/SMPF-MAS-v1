"""Run discovery and condition-agnostic helpers shared by the CLI, the UI and skills."""
from __future__ import annotations

from pathlib import Path

from . import evidence as ev
from .agents.backends import ClaudeCodeTaskBackend, FileBackend, NullBackend
from .baseline import BaselineRun, is_baseline_run
from .cases import CaseLoadError, load_case
from .util import ROOT, SPEC_DIRS, read_json
from .workflow import MASRun

CASE_ROOTS = [SPEC_DIRS["pilots"], SPEC_DIRS["intake"] / "examples", ROOT / "data" / "cases"]


def make_backend(kind: str, case, fixtures=None, provenance=None):
    if kind == "claude_code":
        return ClaudeCodeTaskBackend()
    if kind == "file":
        directory = fixtures or case.fixture_dir
        if not directory:
            raise ValueError("file backend needs a fixtures directory for bundle cases")
        return FileBackend(directory, provenance or ("synthetic_fixture" if case.case_type == "synthetic"
                                                     else "human_authored"))
    if kind == "none":
        return NullBackend()
    raise ValueError(f"unknown backend {kind!r}; API backends are intentionally not supported")


def list_cases() -> list[dict]:
    from .intake.pipeline import DEFAULT_WORKSPACE, confirmation_status
    out = []
    for root in CASE_ROOTS + [DEFAULT_WORKSPACE]:
        if not root.exists():
            continue
        if root == DEFAULT_WORKSPACE:    # bundles built by `intake run` (one folder per case)
            cands = list(root.glob("*/*.bundle.json"))
        else:
            cands = [p.parent for p in root.glob("*/run_config.json")] + \
                    [p for p in root.glob("*.json") if p.name not in ("six_section_intake_blank.json",)]
        for p in sorted(cands):
            try:
                c = load_case(p)
            except (CaseLoadError, KeyError, ValueError) as exc:
                out.append({"path": str(p.relative_to(ROOT)), "loadable": False, "error": str(exc)[:200]})
                continue
            conf = confirmation_status(p) if p.is_file() else {"required": False, "confirmed": True}
            out.append({"path": str(p.relative_to(ROOT)), "loadable": True, "case_id": c.case_id, "title": c.title,
                        "intake_confirmation_required": conf["required"], "intake_confirmed": conf["confirmed"],
                        "case_type": c.case_type, "format": c.source_format, "evidence": len(c.evidence),
                        "has_fixtures": bool(c.fixture_dir), "notes": c.load_notes,
                        "external_ai_processing_approved": bool(c.authorization.get("external_ai_processing_approved"))})
    return out


def list_runs(runs_dir) -> list[dict]:
    out = []
    for info_path in sorted(Path(runs_dir).glob("*/*/*/run.json")):
        rd = info_path.parent
        try:
            s = summarize(rd)
        except Exception as exc:  # a broken run must not hide the others
            s = {"status": "unreadable", "error": str(exc)[:200]}
        info = read_json(info_path)
        out.append({"run_id": info["run_id"], "case_id": info["case_id"], "condition": info["condition_id"],
                    "created_at": info["created_at"], "backend": info["backend"].get("type"), "run_dir": str(rd),
                    "status": s.get("status"), "phase": s.get("phase")})
    return sorted(out, key=lambda r: r["created_at"], reverse=True)


def find_run(runs_dir, run_id: str) -> Path:
    hits = list(Path(runs_dir).glob(f"*/*/{run_id}/run.json"))
    if len(hits) != 1:
        raise FileNotFoundError(f"run {run_id} not found")
    return hits[0].parent


def open_run(run_dir):
    return BaselineRun.open(run_dir) if is_baseline_run(run_dir) else MASRun.open(run_dir)


def summarize(run_dir) -> dict:
    run = open_run(run_dir)
    try:
        if isinstance(run, BaselineRun):
            return run.result()
        return run.summary()
    finally:
        run.ctx.memory.close()


def next_actions(run_dir) -> dict:
    """What Claude Code (or a person) has to do next for this run."""
    s = summarize(run_dir)
    pending = s.get("pending_agent_tasks") or []
    actions = []
    for t in pending:
        done = Path(t["output_path"]).exists()
        actions.append({"type": "dispatch_subagent", "subagent": t["subagent"], "task": t["task"],
                        "packet_path": t["packet_path"], "output_path": t["output_path"],
                        "answered": done})
    if s.get("status") == "awaiting_human":
        for r in s.get("open_requests", []):
            actions.append({"type": "human_decision", "request_id": r["request_id"], "gate": r["gate"],
                            "kind": r["kind"], "issues": r["issues"], "allowed": r["allowed"],
                            "how": "decide in the local UI (python -m smpf_mas ui) or run `python -m smpf_mas "
                                   "decide` yourself; Claude Code must not decide for a person"})
    if s.get("status") == "execution_failed":  # engine 0.9.2: no output, no gate, no human request
        f = s.get("execution_failure") or {}
        actions.append({"type": "execution_failed", "stage": f.get("stage"), "agent": f.get("agent_id"),
                        "reason": f.get("reason"), "count": f.get("count"),
                        "note": "the agent call produced no usable output; nothing was written to the stage output "
                                "and no human request was opened. Fix the cause, then advance to try again; a person "
                                "decides nothing here.",
                        "command": f"python -m smpf_mas advance {run_dir}"})
    if s.get("status") == "completed":
        actions.append({"type": "export", "command": f"python -m smpf_mas export {run_dir}"})
    if s.get("status") == "awaiting_agent" and pending and all(a["answered"] for a in actions
                                                                  if a["type"] == "dispatch_subagent"):
        actions.insert(0, {"type": "advance", "command": f"python -m smpf_mas advance {run_dir}"})
    return {"run_dir": str(run_dir), "case_id": s.get("case_id"), "condition": s.get("condition"),
            "status": s.get("status"), "phase": s.get("phase"), "actions": actions}


def evidence_view(run) -> list[dict]:
    v = run.ctx.memory.view("human")
    out = []
    for it in v.get("input/evidence") or []:
        ok, why = ev.usable_for_analysis(it, run.ctx.authorization)
        ok_ext, why_ext = ev.usable_for_external_llm(it, run.ctx.authorization)
        out.append({**it, "usable": ok, "reason": why, "sent_to_claude_code_allowed": ok_ext,
                    "external_reason": why_ext})
    return out
