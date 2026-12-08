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


def claimable(p: dict, ctl: dict, output_exists: bool) -> bool:
    """Whether `claim-packet` would accept this packet now - the same rule as control.RunControl.claim: a pending
    packet, or one claimed under a generation that has ended (no current lease, or an older generation than the
    current one) with no output written (2026-12-08: after a person's takeover-run the packet was re-claimable but
    next-actions offered no claim command, so the orchestrator stopped and the documented recovery could not go on)."""
    if p.get("state") == "pending":
        return True
    if p.get("state") != "claimed" or output_exists:
        return False
    lease = ctl.get("lease")
    return lease is None or (p.get("claim_generation") or 0) < lease["generation"]


def next_actions(run_dir) -> dict:
    """What Claude Code (or a person) has to do next for this run."""
    from . import control
    ctl = control.status(run_dir)  # read-only; {"protocol": None} for a legacy run
    if (ctl.get("provenance") or {}).get("status") == control.COMPROMISED:
        return {"run_dir": str(run_dir), "status": control.COMPROMISED, "phase": None,
                "control": {k: ctl.get(k) for k in ("protocol", "lease", "generation", "provenance")},
                "actions": [{"type": "provenance_compromised", "note": "integrity verification failed; this run is "
                             "development evidence only and is never resumed or compared. Start a new run.",
                             "problems": ctl["provenance"].get("problems", [])[:10]}]}
    s = summarize(run_dir)
    pending = s.get("pending_agent_tasks") or []
    actions = []
    for t in pending:
        done = Path(t["output_path"]).exists()
        a = {"type": "dispatch_subagent", "subagent": t["subagent"], "task": t["task"],
             "packet_path": t["packet_path"], "output_path": t["output_path"], "answered": done}
        if ctl.get("protocol"):  # 0.13.0: claim (atomic, once) before dispatching; refusal = do not dispatch
            p = (ctl.get("packets") or {}).get(t.get("task_id")) or {}
            a.update(task_id=t.get("task_id"), packet_state=p.get("state"), claimed_by=p.get("claimed_by"),
                     claim_command=f"python -m smpf_mas claim-packet {run_dir} {t.get('task_id')}"
                     if claimable(p, ctl, done) else None)
            if p.get("state") == "claimed" and a["claim_command"]:
                a["note"] = ("claimed under an ended generation with no output: claim-packet re-claims it for the "
                             "current session (packet_reclaimed)")
        actions.append(a)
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
    if s.get("status") == "waiting_user_rating":  # engine 0.16.0 (R3 B4, R09)
        w = s.get("waiting_user_rating") or {}
        actions.append({"type": "waiting_user_rating", "step": w.get("step"), "pending_list": w.get("export"),
                        "exchange_id": w.get("exchange_id"), "missing_items": w.get("missing"),
                        "how": "STOP. The researcher has the same group of users rate the anonymous items and brings "
                               "back their consensus file; the PERSON runs `python -m smpf_mas consensus-import "
                               f"{run_dir} <file> --imported-by <id>`, then advance. Claude Code never rates, imports "
                               "or estimates a score; this is not a revision, a technical retry or a human review.",
                        "development_only": "outside an execution package, a DEVELOPMENT run may use the registered "
                                            "generator (RD-R3-SHEET-20261130 A7): `python -m smpf_mas consensus-simulate "
                                            f"{run_dir} --step {w.get('step')} --seed <N>`, then consensus-import; "
                                            "labelled SIMULATED_USER_CONSENSUS, refused in FORMAL"})
    if s.get("status") == "waiting_safety_review":  # engine 0.18.0 (R3 B6, A6): shared by A and B1
        w = s.get("waiting_safety_review") or {}
        actions.append({"type": "waiting_safety_review", "pending": w.get("pending"),
                        "how": "STOP. A named, qualified reviewer records each mandatory safety / privacy / "
                               "accessibility / regulatory review; the PERSON runs `python -m smpf_mas safety-review "
                               f"{run_dir} --requirement <DR> --category <c> --outcome pass|conditional|block "
                               "--reviewer-id <id> --reviewer-role <role> --rationale <text>`, then advance. Claude "
                               "Code never records, simulates or decides a review; it answers safety only and gives "
                               "no analysis instruction. (A SIMULATED review exists only where the researcher "
                               "explicitly authorizes one for a DEVELOPMENT run, RD-R3-SIMREVIEW-20261201; never "
                               "from an execution-package session.)"})
    if s.get("status") == "stopped":  # engine 0.18.0 (R3 B6, R10 / D04)
        actions.append({"type": "stopped", "stop": s.get("stop"),
                        "how": "STOP. The run ended without a complete analysis (D04 or the researcher's stop); the "
                               "legal results are kept and nothing is filled in. Read the release record: "
                               f"`python -m smpf_mas r3-release {run_dir}`. The person may export the legal results "
                               f"(SMPF_Results_PARTIAL / _BLOCKED, no ranks, X05 sealed): "
                               f"`python -m smpf_mas export {run_dir}`."})
    if s.get("status") == "completed":
        actions.append({"type": "export", "command": f"python -m smpf_mas export {run_dir}"})
    if s.get("status") == "awaiting_agent" and pending and all(a["answered"] for a in actions
                                                                  if a["type"] == "dispatch_subagent"):
        actions.insert(0, {"type": "advance", "command": f"python -m smpf_mas advance {run_dir}"})
    if s.get("status") == "running" and not actions:  # engine 0.20.1 (R3 C): e.g. a decision recorded --no-advance
        actions.append({"type": "advance", "command": f"python -m smpf_mas advance {run_dir}",
                        "why": "the run is running with nothing pending or open; advance builds the next step"})
    out = {"run_dir": str(run_dir), "case_id": s.get("case_id"), "condition": s.get("condition"),
           "status": s.get("status"), "phase": s.get("phase"), "actions": actions}
    exhausted = _technical_exhausted(run_dir, ctl) if ctl.get("protocol") else []
    if exhausted:  # 0.14.0 (B1 limitation 5, D07): the run pauses for the person; nothing to dispatch or advance
        chains = {t for x in exhausted for t in x["chain"]}
        keep = [a for a in actions if a["type"] != "advance"
                and not (a["type"] == "dispatch_subagent" and a.get("task_id") in chains)]
        out["actions"] = exhausted + keep
        out["status_detail"] = "TECHNICAL_RETRIES_EXHAUSTED"
    if ctl.get("protocol"):
        out["control"] = {k: ctl.get(k) for k in ("protocol", "lease", "generation", "provenance")}
        out["dispatch_rule"] = ("re-read next-actions, run the packet's claim_command, dispatch only if the claim "
                                "succeeded; a refused claim means another session owns or already dispatched it")
    return out


def _technical_exhausted(run_dir, ctl: dict) -> list[dict]:
    """Packet chains whose last technical attempt is exhausted (D07): a STOP action for the person."""
    from . import control
    bases = {}
    for tid, p in (ctl.get("packets") or {}).items():
        bases.setdefault(p.get("base_id") or tid, []).append((p.get("tech_index") or 1, tid, p.get("state")))
    out = []
    for base, chain in sorted(bases.items()):
        chain.sort()
        if chain[-1][2] != "technical_exhausted":
            continue
        with control.RunControl(run_dir, read_only=True) as rc:
            last = rc.packet(chain[-1][1]) or {}
            allowed = rc.technical_allowance(base)
        out.append({"type": "technical_retries_exhausted", "base_id": base, "last_task_id": chain[-1][1],
                    "chain": [t for _, t, _ in chain], "attempts_used": len(chain), "attempts_allowed": allowed,
                    "last_reason": last.get("reason"),
                    "note": "no usable answer after the initial attempt and the automatic technical retries (D07); "
                            "the run pauses. Claude Code stops here: the person removes the cause and, in their own "
                            "terminal, grants one more attempt - or leaves the run paused.",
                    "person_command": f"python -m smpf_mas packet-retry {run_dir} {base} --reason \"...\""})
    return out


def evidence_view(run) -> list[dict]:
    v = run.ctx.memory.view("human")
    out = []
    for it in v.get("input/evidence") or []:
        ok, why = ev.usable_for_analysis(it, run.ctx.authorization)
        ok_ext, why_ext = ev.usable_for_external_llm(it, run.ctx.authorization)
        out.append({**it, "usable": ok, "reason": why, "sent_to_claude_code_allowed": ok_ext,
                    "external_reason": why_ext})
    return out
