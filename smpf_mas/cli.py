"""Command line: python -m smpf_mas <command> ...

Run `python -m smpf_mas -h` for the command list. Nothing here calls a network
API. LLM work is done by Claude Code subagents through task packets.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from . import CONDITIONS, ENGINE_VERSION, METHOD_VERSION
from .agents.backends import FileBackend, NullBackend
from .baseline import run_single_llm
from .runlock import run_lock
from .runs import make_backend, next_actions, open_run, summarize
from .cases import load_case
from .execlog import ExecutionLog
from .util import ROOT, SPEC_DIRS, read_json
from .workflow import DecisionError, MASRun, open_context


def _print(obj):
    sys.stdout.write(json.dumps(obj, ensure_ascii=False, indent=2) + "\n")


def _backend(args, case):
    try:
        return make_backend(args.backend, case, args.fixtures, args.provenance)
    except ValueError as exc:
        raise SystemExit(str(exc)) from exc


def cmd_validate_spec(args):
    from . import schema, scoring
    out = {"engine_version": ENGINE_VERSION, "method_version": METHOD_VERSION,
           "scoring_sha256_ok": scoring.scoring_file_digest() == scoring.PINNED_SHA256}
    for n in schema.all_schema_names():
        schema.get_schema(n)
    out["schemas_loaded"] = len(schema.all_schema_names())
    cases = {}
    for p in sorted(SPEC_DIRS["pilots"].glob("synthetic_*/")):
        c = load_case(p)
        cases[p.name] = {"case_id": c.case_id, "evidence": len(c.evidence), "input_hash": c.input_hash[:16]}
    out["pilot_cases"] = cases
    _print(out)
    return 0 if out["scoring_sha256_ok"] else 1


def _intake_guard(case) -> bool:
    """Stage 1 must not start for an intake-built bundle without the researcher's confirmation."""
    from .intake.common import IntakeError
    from .intake.pipeline import MESSAGES, require_confirmed
    try:
        require_confirmed(case)
        return True
    except IntakeError as exc:
        sys.stderr.write(json.dumps({"error": exc.code, "detail": exc.detail, "fix": MESSAGES[exc.code][1]},
                                    ensure_ascii=False, indent=2))
        sys.stderr.write(chr(10))
        return False


def cmd_run(args):
    case = load_case(args.case)
    if not _intake_guard(case):
        return 2
    config = read_json(args.config) if args.config else {}
    backend = _backend(args, case)
    if args.condition == "A":
        _print(run_single_llm(case, backend, config, args.runs_dir))
        return 0
    run = MASRun.create(case, args.condition, backend, config, args.runs_dir)
    with run_lock(run.run_dir):  # 0.13.0: the first advance holds the run lock like every later write
        run.advance()
    _print(run.summary())
    return 0


def cmd_advance(args):
    with run_lock(args.run_dir):
        run = open_run(args.run_dir)
        run.advance()
        run.ctx.memory.close()
    _print(summarize(args.run_dir))
    return 0


def cmd_status(args):
    _print(summarize(args.run_dir))
    return 0


def cmd_next_actions(args):
    out = next_actions(args.run_dir)
    try:  # 0.11.0: unanswered G2-audit packets (proposal-only tasks for the qfd translator / need structurer / QC)
        from . import g2_audit
        pend = [p for p in g2_audit.pending(args.run_dir) if not p["answered"]]
        if pend and isinstance(out, dict):
            out.setdefault("actions", [])
            from . import control
            states = control.status(args.run_dir).get("packets") or {}
            out["actions"] += [{"type": "dispatch_subagent", "subagent": p["subagent"], "task": p["task_id"],
                                "packet_path": p["packet_path"], "output_path": p["output_path"], "answered": False,
                                "note": "G2 audit (proposal only); afterwards: python -m smpf_mas g2-audit ingest <run>",
                                **({"task_id": p["task_id"], "packet_state": states[p["task_id"]]["state"],
                                    "claim_command": f"python -m smpf_mas claim-packet {args.run_dir} {p['task_id']}"
                                    if states[p["task_id"]]["state"] == "pending" else None}
                                   if p["task_id"] in states else {})}
                               for p in pend]
    except Exception:  # noqa: BLE001 - a run without audit packets
        pass
    _print(out)
    return 0


def cmd_review(args):
    run = MASRun.open(args.run_dir)
    _print(run.requests())
    return 0


def cmd_rankings(args):
    """Read-only view of the three computed rankings (used by smpf-prioritizer)."""
    ctx = open_context(args.run_dir, NullBackend())
    v = ctx.memory.view("human")
    pri, final = v.get("stage4/prioritization"), v.get("stage4/final_selection")
    if pri is None:
        _print({"status": "not_computed"})
        return 0
    rows = [{**r, "rank_difference_M_minus_P": r["multiplicative_rank"] - r["weighted_additive_rank"],
             "rank_difference_QFDonly_minus_P": r["qfd_only_rank"] - r["weighted_additive_rank"]}
            for r in pri["requirements"]]
    _print({"integration_weights": pri["integration_weights"], "final_method": pri["final_method"],
            "final_order": final["ordered_requirement_ids"] if final else None, "rows": rows,
            "note": "Descriptive only. The design team selects the final method; no recommendation is made."})
    return 0


def cmd_export(args):
    from .exports.runner import ExportNotReady, export_run
    try:
        with run_lock(args.run_dir):
            alphas = None
            if args.sensitivity_alphas is not None or args.sensitivity_step is not None:
                from .sensitivity import SensitivityError, alphas_from_step, parse_alphas
                try:
                    alphas = (parse_alphas(args.sensitivity_alphas) if args.sensitivity_alphas is not None
                              else alphas_from_step(args.sensitivity_step))
                except SensitivityError as exc:
                    _print({"error": str(exc)})
                    return 2
            _print(export_run(args.run_dir, args.out, draft=args.draft, include_excerpts=args.include_excerpts,
                              sensitivity_alphas=alphas, layout=getattr(args, "layout", None),
                              diagnostic=getattr(args, "diagnostic", False)))
    except ExportNotReady as exc:
        _print({"error": str(exc)})
        return 2
    return 0


def cmd_integrity(args):
    """Read-only (sqlite mode=ro): never writes the run, so it is safe on historical runs."""
    import json
    from . import integrity as integ
    from . import issue_registry, versioning
    from .util import read_json
    info = read_json(Path(args.run_dir) / "run.json")
    v = integ.ReadOnlyView(args.run_dir)
    try:
        from . import csi, post_run_review
        review = post_run_review.load(args.run_dir) if csi.is_csi(info.get("config")) else None  # 0.9.3
        ic = integ.current_integrity(v, info)
        from . import attribution_audit  # 0.10.0: verified quote-attribution corrections (history kept)
        reg = issue_registry.build_registry(v, ic, review, attribution=attribution_audit.audit(v, info))
        out = {"run_id": info["run_id"], **{k: x for k, x in versioning.revision_info(v, info["run_id"], review).items()
                                            if k != "run_id"},
               "analysis": integ.analysis_status(v, ic, reg, review), "integrity": ic,
               "registry": {"counts": reg["counts"], "open_red": reg["open_red"], "open_yellow": reg["open_yellow"],
                            "items": reg["items"]}}
    finally:
        v.close()
    if args.out:
        Path(args.out).write_text(json.dumps(out, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    _print({"run_id": out["run_id"], "revision_id": out["revision_id"], "analysis": out["analysis"],
            "integrity_status": ic["status"], "integrity_counts": ic["counts"],
            "historical_gates": ic["historical_gates"], "registry_counts": reg["counts"], "open_red": reg["open_red"],
            "red_items": [{"issue_id": i["issue_id"], "subject": i["subject"], "code": i["code"]}
                          for i in reg["items"] if i["blocking"]], **({"written": args.out} if args.out else {})})
    return 0


def cmd_baseline_supplement(args):
    """Round 9 (RD-R9-SIM-D1): the labelled A-SUPP-1 diagnostic (AI candidates, unreviewed, QFD-only). Not an engine run;
    it works on a temporary copy of the run directory and never changes the run."""
    import json as _json
    from . import baseline_supplement
    from .util import write_json
    res = baseline_supplement.from_run(args.run_dir)
    if args.out:
        write_json(Path(args.out), res)
    print(_json.dumps({k: res.get(k) for k in ("rule", "label", "status", "n_ur", "n_ur_used", "n_dr", "n_dr_ranked",
                                               "left_out_urs", "dr_not_computable")} |
                      {"top5": (res.get("ranking") or [])[:5]}, ensure_ascii=False, indent=2))
    return 0


def cmd_attribution_audit(args):
    """0.10.0 (handbook v0.10.8): verify every historical quote-to-evidence-ID misattribution issue of a run against
    the original evidence and re-check it with the quality checker's quote rule (read-only; the run is unchanged)."""
    from . import attribution_audit
    from . import integrity as integ
    from .util import read_json, write_json
    info = read_json(Path(args.run_dir) / "run.json")
    v = integ.ReadOnlyView(args.run_dir)
    try:
        res = attribution_audit.audit(v, info)
    finally:
        v.close()
    if args.out:
        write_json(Path(args.out), res)
    if args.out_md:
        Path(args.out_md).write_text(attribution_audit.to_markdown(res), encoding="utf-8")
    _print({"run_id": info["run_id"], "summary": res["summary"],
            "items": [{"gate": r["gate"], "subject": r["subject"], "quote": r.get("quote"), "status": r["status"],
                       "corrected_source": (r.get("correction") or {}).get("corrected_source_evidence_ids")}
                      for r in res["items"]], **({"written": [x for x in (args.out, args.out_md) if x]}
                                                 if args.out or args.out_md else {})})
    return 0


def cmd_validity(args):
    """0.10.0 (handbook v0.10.8): historical gate approvals next to their CURRENT validity (content fingerprints) and
    whether the run may carry a FINAL label. Read-only."""
    from . import dependency, soc_provenance
    from . import integrity as integ
    from .util import read_json
    info = read_json(Path(args.run_dir) / "run.json")
    v = integ.ReadOnlyView(args.run_dir)
    try:
        ic = integ.current_integrity(v, info)
        prov = soc_provenance.for_view(v)
        fin = dependency.final_status(v, ic, sandbox=(Path(args.run_dir) / "sandbox.json").exists(),
                                      simulated=bool(prov["simulated"]))
    finally:
        v.close()
    _print({"run_id": info["run_id"], "handbook_rules": (info.get("config") or {}).get("handbook_rules"),
            "final_eligible": fin["final_eligible"], "blocking_reasons": fin["blocking_reasons"],
            "gates": [{k: r[k] for k in ("gate", "historical_passed", "approved_ref", "state", "state_zh", "changed",
                                         "recompute")} for r in fin["gates"]],
            "soc_provenance_counts": prov["counts"], "simulated_soc_cells": len(prov["simulated"])})
    return 0


def cmd_verify_calc(args):
    """0.10.0 (handbook v0.10.8): independent exact recomputation of h, Q, S, M, P and the ranks, plus the G4
    robustness analyses, on the run's gate-approved basis. Read-only; changes nothing."""
    from . import robustness, soc_provenance, verify_calc
    from . import integrity as integ
    from .util import read_json, write_json
    from .views import current_approval
    info = read_json(Path(args.run_dir) / "run.json")
    v = integ.ReadOnlyView(args.run_dir)
    try:
        ap2, ap3 = current_approval(v, "G2"), current_approval(v, "G3")
        calc2 = v.get(ap2["calc_ref"]["key"], ap2["calc_ref"]["version"]) if ap2 else None
        calc3 = v.get(ap3["calc_ref"]["key"], ap3["calc_ref"]["version"]) if ap3 else None
        pri = v.get("stage4/prioritization") if ap3 else None
        ver = verify_calc.verify(calc2, calc3, pri)
        sim = soc_provenance.for_view(v)["simulated"]
        alphas = args.alphas and [float(x) for x in args.alphas.split(",")] or (info.get("config") or {}).get("sensitivity_alphas")
        rob = robustness.analyse(calc2, calc3, pri, alphas, {r for r, _ in sim}) \
            if calc2 and calc3 and pri and calc3.get("s") is not None else None
    finally:
        v.close()
    out = {"run_id": info["run_id"], "verification": ver, "robustness": rob,
           "simulated_soc_cells": [f"{r}:{d}" for r, d in sim],
           "label": "SIMULATED SOC VALUES - NOT A RESULT" if sim else None}
    if args.out:
        write_json(Path(args.out), out)
    _print({"run_id": info["run_id"], "verification_status": ver["status"], "checked": ver["checked"],
            "mismatches": ver["mismatches"][:10], "rank_mismatches": ver["rank_mismatches"][:10], "ties": ver["ties"],
            "robustness": None if rob is None else {
                "m_vs_p_tau_b": rob["agreement"]["m_vs_p"]["kendall_tau_b"],
                "normalization": [{k: a[k] for k in ("normalization", "kendall_tau_b", "max_rank_shift")}
                                  for a in rob["normalization"]["alternatives"]],
                "k_max_shift": rob["k_sensitivity"]["summary"]["max_rank_shift"],
                "r_max_shift": rob["r_sensitivity"]["summary"]["max_rank_shift"],
                "soc_max_shift": rob["soc_sensitivity"]["summary"]["max_rank_shift"],
                "high_qfd_low_soc": [x["requirement_id"] for x in rob["high_qfd_low_soc"]]},
            "simulated_soc_cells": len(sim), **({"written": args.out} if args.out else {})})
    return 0


def cmd_post_run_correction(args):
    """0.9.4: preview (read-only) or submit (the researcher's decision, applied on a new copy) a post-run correction."""
    import json
    from . import post_run_correction as prc
    approve = [a.strip() for a in (args.approve or "").split(",") if a.strip()]
    try:
        if args.mode == "preview":
            out = prc.preview(args.run_dir, args.proposal, approve, args.relation, args.review_file,
                              args.review_outcome)
            if args.out:
                Path(args.out).write_text(json.dumps(out, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
            _print({k: out[k] for k in ("run_id", "correction_id", "review_id", "applied_op_ids", "keys_written_on_submit",
                                        "before", "after", "note")}
                   | {"recheck": {k: out["recheck"][k] for k in ("decision", "integrity_before", "integrity_after",
                                                                  "new_red_findings", "calculation")}})
            return 0
        if not (args.reviewer_id and args.reviewer_role and args.suffix):
            raise prc.CorrectionError("submit needs --reviewer-id, --reviewer-role and --suffix")
        _print(prc.submit(args.run_dir, args.proposal, approve, args.relation, args.reviewer_id, args.reviewer_role,
                          args.suffix, args.review_file, args.review_outcome))
        return 0
    except prc.CorrectionError as exc:
        sys.stderr.write(f"post-run correction refused: {exc}\n")
        return 2


def cmd_release_criteria(args):
    """0.9.4/0.9.5: the G4 release criteria next to the current analysis status (read-only). They bind only after
    the researcher's PRR-D14 adoption is recorded through post-run-correction submit; otherwise they are a proposal."""
    from . import csi, integrity as integ, issue_registry, post_run_review, release_criteria
    from .util import read_json
    info = read_json(Path(args.run_dir) / "run.json")
    v = integ.ReadOnlyView(args.run_dir)
    try:
        review = post_run_review.load(args.run_dir) if csi.is_csi(info.get("config")) else None
        ic = integ.current_integrity(v, info)
        from . import attribution_audit  # 0.10.0: verified quote-attribution corrections (history kept)
        reg = issue_registry.build_registry(v, ic, review, attribution=attribution_audit.audit(v, info))
        an = integ.analysis_status(v, ic, reg, review)
        rc = release_criteria.evaluate(ic, reg, review, an, release_criteria.context_from_view(v, review))
    finally:
        v.close()
    _print({"run_id": info["run_id"], "analysis_status": an["analysis_status"], "analysis_rule": an["rule"],
            "criteria_version": rc["version"], "binding": rc["binding"], "adopted_by": rc["adopted_by"],
            "would_be_status": rc["would_be_status"], "layers": rc["layers"],
            "criteria": [{k: c[k] for k in ("id", "status", "open_count", "text_zh")} for c in rc["criteria"]],
            "note": rc["note"]})
    return 0


def cmd_ui(args):
    from .ui.server import serve
    serve(args.runs_dir, args.port)
    return 0


def _decision_provenance(args) -> tuple[str, dict]:
    """A decision typed in a terminal is attributed to a person. Inside Claude Code
    (CLAUDECODE is set for every command it runs) the decision can only be
    recorded as a transcription that quotes the person's instruction."""
    inside_claude_code = bool(os.environ.get("CLAUDECODE"))
    channel = args.channel or ("claude_code_transcription" if inside_claude_code else "cli")
    if inside_claude_code and channel != "claude_code_transcription":
        raise SystemExit("refused: this command runs inside Claude Code, so it cannot be recorded as a person typing "
                         "in a terminal. Use --channel claude_code_transcription with --instruction-text/-file quoting "
                         "the person's instruction, or let the person decide in the local UI or their own terminal.")
    if channel != "claude_code_transcription":
        return channel, {}
    text = args.instruction_text
    if args.instruction_file:
        text = Path(args.instruction_file).read_text(encoding="utf-8")
    if not (text or "").strip():
        raise SystemExit("--channel claude_code_transcription needs --instruction-text or --instruction-file")
    return channel, {"recorded_by": "claude_code_on_user_instruction", "instruction_source": args.instruction_source,
                     "instruction_text": text.strip(), "instruction_received_at": args.instruction_received_at,
                     "transcriber": args.transcriber}


def cmd_decide(args):
    channel, prov = _decision_provenance(args)
    dec = {"channel": channel, "request_id": args.request, "decision": args.decision, "reviewer_id": args.reviewer_id,
           "reviewer_role": args.reviewer_role, "rationale": args.rationale}
    if prov:
        dec["provenance"] = prov
    if args.issue_ids:
        dec["issue_ids"] = args.issue_ids
    if args.subjects:
        dec["subjects"] = args.subjects
    if args.target_stage:
        dec["target_stage"] = args.target_stage
    if args.payload:
        dec["payload"] = read_json(args.payload)
    with run_lock(args.run_dir):  # 0.4.5: every command that writes a run holds its lock
        run = MASRun.open(args.run_dir)
        try:
            try:
                run.submit_decision(dec)
            except DecisionError as exc:
                raise SystemExit(f"decision refused: {exc}") from exc
            if not args.no_advance:
                run.advance()
            summary = run.summary()
        finally:
            run.close()
    _print(summary)
    return 0


def cmd_retry_semantic_qc(args):
    with run_lock(args.run_dir):
        run = MASRun.open(args.run_dir)
        try:
            try:
                run.retry_semantic_qc(args.request, args.reason)
            except DecisionError as exc:
                raise SystemExit(f"retry refused: {exc}") from exc
            run.advance()
            summary = run.summary()
        finally:
            run.close()
    _print(summary)
    return 0


def cmd_reissue_request(args):
    text = args.instruction_text
    if args.instruction_file:
        text = Path(args.instruction_file).read_text(encoding="utf-8")
    with run_lock(args.run_dir):
        run = MASRun.open(args.run_dir)
        try:
            try:
                run.reissue_request(args.request, args.reason, instruction=text)
            except DecisionError as exc:
                raise SystemExit(f"reissue refused: {exc}") from exc
            run.advance()
            summary = run.summary()
        finally:
            run.close()
    _print(summary)
    return 0


def cmd_adjudication_report(args):
    """Read-only: G1 adjudication report + decision template, or G2 review report +
    worksheet (smpf_mas/g2_adjudication.py), for the open request. Writes into <run_dir>/reports/."""
    from .adjudication import render_report
    from .g2_adjudication import render_report as render_g2_report
    run = MASRun.open(args.run_dir)
    try:
        reqs = [r for r in run.requests() if r["gate_id"] in ("G1", "G2")]
        if not reqs:
            raise SystemExit("no open G1 or G2 request in this run")
        req = reqs[-1]
        if req.get("scope") == "ur_removal":
            from .g2_adjudication import render_ur_removal
            md, template = render_ur_removal(run, req)
            stem, suffix = f"G1_ur_removal_{req['request_id']}", "template"
        elif req["gate_id"] == "G2":
            md, template = render_g2_report(run, req)
            stem, suffix = f"G2_review_{req['request_id']}", "worksheet"
        else:
            md, template = render_report(run, req,
                                         run.adjudication_progress(req) if req["kind"] == "adjudication" else None)
            stem, suffix = f"G1_adjudication_{req['request_id']}", "template"
    finally:
        run.close()
    out = Path(args.out) if args.out else Path(args.run_dir) / "reports"
    out.mkdir(parents=True, exist_ok=True)
    (out / f"{stem}.md").write_text(md, encoding="utf-8")
    (out / f"{stem}_{suffix}.json").write_text(json.dumps(template, ensure_ascii=False, indent=2), encoding="utf-8")
    _print({"request_id": req["request_id"], "gate": req["gate_id"], "kind": req["kind"],
            "report": str(out / f"{stem}.md"), "template": str(out / f"{stem}_{suffix}.json")})
    return 0


def cmd_adjudication_check(args):
    """Read-only G1 修訂前預檢 (0.6.1, RD-G1C-20261118): validate a draft g1_adjudication against the
    open G1 request and preview the revised UR list, count and v0.10.7 findings. Records nothing."""
    payload = json.loads(Path(args.payload).read_text(encoding="utf-8"))
    run = MASRun.open(args.run_dir)
    try:
        try:
            result = run.precheck_adjudication(payload)
        except DecisionError as exc:
            raise SystemExit(f"pre-check refused: {exc}") from exc
    finally:
        run.close()
    if args.out:
        Path(args.out).write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        result = {k: result[k] for k in ("request_id", "valid", "errors", "uncovered")} | {
            "projection": {k: (result["projection"] or {}).get(k) for k in ("before", "after", "limit", "within_limit")},
            "written": args.out}
    _print(result)
    return 0


def cmd_pilot_fork(args):
    """0.6.2 (RD-ULC-20261118 P1): copy a run into an independent, hash-linked pilot sandbox. The parent run is only
    read (its core files are hashed before and after). Needs a recorded researcher decision id."""
    from . import sandbox
    try:
        rec = sandbox.fork(args.run_dir, purpose=args.purpose, decision_id=args.decision_id,
                           approved_by=args.approved_by, approver_role=args.approver_role, label=args.label)
    except sandbox.SandboxError as exc:
        raise SystemExit(f"pilot-fork refused: {exc}") from exc
    _print({"sandbox_dir": rec["sandbox_dir"], "parent_run_id": rec["parent_run_id"],
            "parent_core_sha256": rec["parent_core_sha256"], "parent_log_seq": rec["parent_log_seq"],
            "banner": rec["banner"],
            "next": "advance the sandbox like any run (python -m smpf_mas advance <sandbox_dir>); nothing here is a G1 "
                    "approval and nothing is written back to the parent"})
    return 0


def cmd_pilot_soc_review(args):
    """Human SOC rating review (P1): switch it on in a pilot sandbox only (engine 0.9.8). Needs the researcher's
    decision id and purpose; ratings are still entered through `decide ... provide_input` with soc_rating_review."""
    from . import sandbox
    try:
        rec = sandbox.enable_soc_human_rating_review(args.sandbox_dir, decision_id=args.decision_id,
                                                     approved_by=args.approved_by, purpose=args.purpose,
                                                     approver_role=args.approver_role)
    except sandbox.SandboxError as exc:
        raise SystemExit(f"pilot-soc-review refused: {exc}") from exc
    _print({"sandbox_dir": rec["sandbox_dir"], "config_after": rec["config_after"], "decision_id": rec["decision_id"],
            "next": "enter ratings at the open G3 request with provide_input and a {\"soc_rating_review\": [...]} payload; "
                    "this switch rates nothing and approves nothing"})
    return 0


def cmd_pilot_simulate_k(args):
    """Fix branch: labelled SIMULATED k for a failed condition-A pilot sandbox (DEVELOPMENT only); the parent run stays failed."""
    from . import sandbox, sandbox_simulated_importance as sim
    try:
        rec = sim.apply(args.sandbox_dir, decision_id=args.decision_id, approved_by=args.approved_by,
                        purpose=args.purpose, approver_role=args.approver_role,
                        fallback_seed=args.fallback_seed)
    except sandbox.SandboxError as exc:
        raise SystemExit(f"pilot-simulate-k refused: {exc}") from exc
    _print({k: rec[k] for k in ("sandbox_dir", "decision_id", "filled", "scores", "signature", "generator", "random_need_ids", "label")} |
           {"next": "advance the sandbox (python -m smpf_mas advance <sandbox_dir>); A continues at stage 2 and, with no "
                    "human channel, still fails later if a SOC cell is abstained"})
    return 0


def cmd_pilot_simulate_soc(args):
    """Fix branch: labelled SIMULATED SOC cells (only the abstained ones) for a failed condition-A pilot sandbox."""
    from . import sandbox, sandbox_simulated_soc as sim
    try:
        rec = sim.apply(args.sandbox_dir, decision_id=args.decision_id, approved_by=args.approved_by,
                        purpose=args.purpose, seed=args.seed, approver_role=args.approver_role)
    except sandbox.SandboxError as exc:
        raise SystemExit(f"pilot-simulate-soc refused: {exc}") from exc
    _print({k: rec[k] for k in ("sandbox_dir", "decision_id", "cells", "requirement_ids", "seed", "generator",
                                "signature", "label")} |
           {"next": "advance the sandbox (python -m smpf_mas advance <sandbox_dir>); A continues at stage 3 calculation"})
    return 0


def cmd_pilot_amend(args):
    """Rule amendment CSI-0.2 (proposed, not ratified): turn it on in a pilot sandbox only. Needs the researcher's
    decision id; the parent run and everything stored in the sandbox stay as they are."""
    from . import sandbox
    try:
        rec = sandbox.apply_rule_amendment(args.sandbox_dir, decision_id=args.decision_id, approved_by=args.approved_by,
                                           human_review_drs=args.human_review_drs or [],
                                           approver_role=args.approver_role)
    except sandbox.SandboxError as exc:
        raise SystemExit(f"pilot-amend refused: {exc}") from exc
    _print({"sandbox_dir": rec["sandbox_dir"], "amendment_id": rec["amendment_id"], "status": rec["status"],
            "config_after": rec["config_after"], "decision_id": rec["decision_id"],
            "next": "the sandbox's open G3 request is unchanged; a researcher's request_revision (target_stage stage3) "
                    "makes the SOC evaluator run under the amended rules. Nothing here is a G3 approval."})
    return 0


def cmd_ur_sensitivity(args):
    """0.6.2 (RD-ULC-20261118 P1): read-only UR-subset sensitivity of the three rankings for a run that passed G3.
    The run is not touched (inputs are read from a temporary copy); --out must be outside the run dir."""
    from . import ur_sensitivity
    run_dir = Path(args.run_dir).resolve()
    out = Path(args.out).resolve() if args.out else None
    if out is not None and (out == run_dir or run_dir in out.parents):
        raise SystemExit("ur-sensitivity refused: --out must be outside the run dir (the analysis never writes into a run)")
    scenarios = {}
    for s in args.scenario or []:
        name, _, ids = s.partition("=")
        if not name or not ids:
            raise SystemExit(f"--scenario expects NAME=UR01,UR02 (got {s!r})")
        scenarios[name] = [x.strip() for x in ids.split(",") if x.strip()]
    try:
        report = ur_sensitivity.analyse(ur_sensitivity.load_inputs(run_dir), scenarios, leave_one_out=not args.no_leave_one_out)
    except ur_sensitivity.SensitivityError as exc:
        raise SystemExit(f"ur-sensitivity refused: {exc}") from exc
    if out is not None:
        out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        report = {"written": str(out), "n_urs": report["n_urs"], "n_drs": report["n_drs"],
                  "scenarios": sorted(report["scenarios"]), "threshold_scan": report["threshold_scan"]}
    _print(report)
    return 0


def cmd_qc_rounds(args):
    """Read-only (RD-Q3-20261109): per-round new/carried/reopened/repeated/resolved findings,
    blocking/advisory counts, human workload and first-pass coverage for each gate."""
    from . import qc_rounds
    run = MASRun.open(args.run_dir)
    try:
        v = run.ctx.memory.view("human")
        gates = ["G1", "G2", "G3", "G4"] if args.gate == "all" else [args.gate]
        tracked = {g: qc_rounds.track(v, g) for g in gates}
        case_id = run.ctx.case_id
    finally:
        run.close()
    out = Path(args.out) if args.out else Path(args.run_dir) / "reports"
    out.mkdir(parents=True, exist_ok=True)
    written = {}
    for g, t in tracked.items():
        if not t["rounds"]:
            continue
        (out / f"QC_rounds_{g}.md").write_text(qc_rounds.render_markdown(t, case_id), encoding="utf-8")
        (out / f"QC_rounds_{g}.json").write_text(json.dumps(t, ensure_ascii=False, indent=2), encoding="utf-8")
        written[g] = {"rounds": len(t["rounds"]), "totals": t["totals"],
                      "coverage_proxy": t["first_pass"].get("coverage_proxy"), "report": str(out / f"QC_rounds_{g}.md")}
    _print(written)
    return 0


def cmd_issue_groups(args):
    """Read-only (RD-Q1-20261109): open issues of every open request grouped by DR / UR /
    shared evidence, with each issue's ID and decision history."""
    from . import issue_groups
    run = MASRun.open(args.run_dir)
    try:
        v = run.ctx.memory.view("human")
        rendered = [(r, *issue_groups.render_request(v, r, run.ctx.case_id)) for r in run.requests()]
    finally:
        run.close()
    out = Path(args.out) if args.out else Path(args.run_dir) / "reports"
    out.mkdir(parents=True, exist_ok=True)
    written = []
    for req, md, js in rendered:
        stem = f"{req['gate_id']}_groups_{req['request_id']}"
        (out / f"{stem}.md").write_text(md, encoding="utf-8")
        (out / f"{stem}.json").write_text(json.dumps(js, ensure_ascii=False, indent=2), encoding="utf-8")
        written.append({"request_id": req["request_id"], "groups": len(js["groups"]), "report": str(out / f"{stem}.md")})
    _print(written)
    return 0


def cmd_dr_review(args):
    """Read-only (engine 0.42.1): the open issues of every open request as one card per DR, with the mandatory-review
    rows copied from the run's own records. Presentation only: no decision, waiver or record is written to the run."""
    from . import dr_review
    run = MASRun.open(args.run_dir)
    try:
        v = run.ctx.memory.view("human")
        rendered = []
        for r in run.requests():
            lines, central = dr_review.render_for_view(v, r, None, run.ctx.config, heading="##")
            head = [f"# {r['gate_id']} 以 DR 為單位的集中審查 — {run.ctx.case_id}", "",
                    f"- 請求：`{r['request_id']}`（{r.get('kind')}，第 {r.get('gate_attempt')} 次檢核）；"
                    f"可用裁決：{'、'.join(f'`{d}`' for d in r.get('allowed_decisions') or [])}",
                    "- 唯讀：不提議、不豁免、不核准任何項目，也不改任何強制覆核紀錄。", ""]
            rendered.append((r, "\n".join(head + lines) + "\n", dr_review.worksheet_summary(central)))
    finally:
        run.close()
    out = Path(args.out) if args.out else Path(args.run_dir) / "reports"
    out.mkdir(parents=True, exist_ok=True)
    written = []
    for req, md, js in rendered:
        stem = f"{req['gate_id']}_dr_review_{req['request_id']}"
        (out / f"{stem}.md").write_text(md, encoding="utf-8")
        (out / f"{stem}.json").write_text(json.dumps(js, ensure_ascii=False, indent=2), encoding="utf-8")
        written.append({"request_id": req["request_id"], "dr_cards": len(js["dr_cards"]),
                        "every_open_issue_once": js["invariants"]["every_open_issue_once"],
                        "report": str(out / f"{stem}.md")})
    _print(written)
    return 0


def cmd_claim_run(args):
    from . import control, runguard
    if control.enabled(args.run_dir):  # 0.13.0: the control-plane lease replaces the opt-in run_owner.json
        if args.transfer_reason:
            raise SystemExit("refused: on a 0.13 control run a session never takes another session's run over; the "
                             "person runs `python -m smpf_mas takeover-run` in their own terminal")
        act = control.actor()
        if args.session_id and args.session_id != act.get("session_id"):
            raise SystemExit("refused: a session claims a run for itself; the person hands it to another session "
                             "with `takeover-run --to-session`")
        with control.RunControl(args.run_dir) as rc:
            _print(rc.ensure_writer(act, label=args.label))
        return 0
    try:
        _print(runguard.claim(args.run_dir, args.label, session_id=args.session_id,
                              transfer_reason=args.transfer_reason))
    except runguard.RunOwned as exc:
        raise SystemExit(str(exc)) from exc
    return 0


def cmd_release_run(args):
    from . import control, runguard
    if control.enabled(args.run_dir):
        with control.RunControl(args.run_dir) as rc:
            _print(rc.release(args.reason))
        return 0
    try:
        _print(runguard.release(args.run_dir, args.reason))
    except runguard.RunOwned as exc:
        raise SystemExit(str(exc)) from exc
    return 0


def cmd_run_owner(args):
    from . import control, runguard
    info = read_json(Path(args.run_dir) / "run.json")
    out = {"ownership": runguard.ownership(args.run_dir), "this_process": runguard.current_writer(),
           "tasks_dir": runguard.tasks_dir_binding(args.run_dir, info)}
    if control.enabled(args.run_dir):
        st = control.status(args.run_dir)
        out["control"] = {k: st[k] for k in ("protocol", "lease", "generation", "provenance")}
    _print(out)
    return 0


# ---------------------------------------------------------------- 0.16.0 user-consensus ratings (R3 B4)
def _r3_run_or_exit(run_dir, why: str = "user-consensus exchange files belong to rule revision R3 runs") -> None:
    from . import rules_r3
    if not rules_r3.is_r3(read_json(Path(run_dir) / "run.json").get("config")):
        raise SystemExit(f"refused: {why}")


def cmd_r3_audit(args):
    """Engine 0.17.0 (R3 B5): the R3 method audit records of a run (R01-R03, R05-R08), derived read-only from its stored
    outputs with the run's candidate rules, and checked against the X05 `r3_audit` item schemas of R3-ext-0.2-draft.
    A draft for review and acceptance tests; the sealed X05 is written by the export (engine 0.19.0, B7)."""
    from . import r3_audit, r3_export
    from .baseline import is_baseline_run
    from .runs import open_run
    _r3_run_or_exit(args.run_dir, "the R3 method audit belongs to rule revision R3 runs")
    run = open_run(args.run_dir)
    try:
        audit = r3_export.audit_for(run, is_baseline_run(args.run_dir))
        errs = r3_audit.section_errors(audit)
    finally:
        run.ctx.memory.close()
    _print({"run_dir": str(args.run_dir), "condition": run.ctx.condition_id, "status": "draft_not_sealed",
            "schema": "R3-ext-0.2-draft X05 r3_audit: B5 sections, issue_records (B6) and rating_records (B4); the "
                      "sealed X05 comes with `export` (B7)",
            "schema_errors": errs, "release": release_of(args.run_dir), "r3_audit": audit})
    return 0


def cmd_consensus_status(args):
    from . import consensus
    from .runs import open_run
    _r3_run_or_exit(args.run_dir)
    run = open_run(args.run_dir)
    try:
        v = run.ctx.memory.view("human")
        exp, imps = consensus._exports(v), consensus._imports(v)
        st = run.result() if hasattr(run, "result") else run.summary()
        _print({"run_dir": str(run.run_dir), "status": st["status"], "waiting_user_rating": st.get("waiting_user_rating"),
                "anonymous_version_id": exp.get("anonymous_version_id"),
                "exports": [{k: e[k] for k in ("exchange_id", "step", "file", "file_sha256", "created_at")} |
                            {"items": len(e["items_index"])} for e in exp["exports"]],
                "imports": [{k: i[k] for k in ("exchange_id", "step", "file_sha256", "imported_at", "imported_by",
                                               "contains_simulated", "rater_group_id")} |
                            {"confirmed": sum(1 for r in i["records"] if consensus.is_usable(r)),
                             "waiting": sum(1 for r in i["records"] if not consensus.is_usable(r)),
                             "responds_to": i["responds_to"]["exchange_id"]} for i in imps]})
    finally:
        run.ctx.memory.close()
    return 0


def cmd_consensus_import(args):
    from . import consensus
    from .runs import open_run
    from .util import now_iso
    refuse_in_package_session("consensus-import")
    _r3_run_or_exit(args.run_dir)
    with run_lock(args.run_dir):
        run = open_run(args.run_dir)
        try:
            try:
                res = consensus.import_file(run.ctx, run.run_dir, args.file, args.imported_by, now_iso())
            except consensus.ConsensusError as exc:
                raise SystemExit(str(exc)) from exc
        finally:
            run.ctx.memory.close()
    res["next"] = f"python -m smpf_mas advance {args.run_dir}"
    _print(res)
    return 0


def cmd_consensus_simulate(args):
    from . import consensus
    from .runs import open_run
    from .util import now_iso
    refuse_in_package_session("consensus-simulate")
    _r3_run_or_exit(args.run_dir)
    with run_lock(args.run_dir):
        run = open_run(args.run_dir)
        try:
            try:
                res = consensus.simulate_file(run.ctx, run.run_dir, args.step, args.seed, now_iso(),
                                              generator=args.generator)
            except consensus.ConsensusError as exc:
                raise SystemExit(str(exc)) from exc
        finally:
            run.ctx.memory.close()
    res["next"] = f"python -m smpf_mas consensus-import {args.run_dir} {res['file']} --imported-by <your id>"
    res["label"] = "SIMULATED_USER_CONSENSUS: development test values, not a user consensus (RD-R3-SHEET-20261130 A7)"
    if args.generator == consensus.GENERATOR_M2_ID:
        res["label"] += "; " + consensus.SIMULATION_NOTICE_EN
    _print(res)
    return 0


def refuse_in_package_session(what: str) -> None:
    """A person-only command: an execution package's Claude Code session never runs it (its tool guard also denies
    it); the person runs it in their own terminal."""
    import os
    if os.environ.get("CLAUDECODE") == "1" and Path("smpf_package.json").is_file():
        raise SystemExit(f"refused: {what} is the person's command (the researcher enters and confirms the users' "
                         "consensus, a named reviewer records a safety review, the researcher stops a run); it never "
                         "runs inside an execution package's Claude Code session")


def _split_list(text):
    return [x.strip() for x in (text or "").split(",") if x.strip()]


def cmd_safety_review(args):
    """Engine 0.18.0 (R3 B6, A6): a named reviewer's outcome of one mandatory safety / privacy / accessibility /
    regulatory review, shared by conditions A and B1. Person only."""
    from . import safety_review
    from .runs import open_run
    from .util import now_iso
    refuse_in_package_session("safety-review")
    _r3_run_or_exit(args.run_dir, "the shared mandatory safety review record belongs to rule revision R3 runs")
    conds = json.loads(Path(args.conditions).read_text(encoding="utf-8")) if args.conditions else []
    auth = args.simulated_authorization_text  # engine 0.23.4 (RD-R3-SIMREVIEW-20261201): simulated_* role only
    if args.simulated_authorization_file:
        auth = Path(args.simulated_authorization_file).read_text(encoding="utf-8")
    with run_lock(args.run_dir):
        run = open_run(args.run_dir)
        try:
            try:
                st = run.state() if hasattr(run, "state") else run.coord.load()  # A: state file; B1: workflow state
                rec = safety_review.submit(run.ctx, run.ctx.condition_id, args.requirement, args.category,
                                           args.outcome, args.reviewer_id, args.reviewer_role, args.rationale, conds,
                                           now_iso(), simulated_authorization=auth,
                                           record_type=args.record_type, supersedes_id=args.supersedes,
                                           change_basis=_split_list(args.change_basis),
                                           new_evidence_refs=list(args.new_evidence_ref or []),
                                           design_change_ref=args.design_change_ref,
                                           addresses_block_reason=args.addresses_block_reason,
                                           record_kind=args.record_kind, designation_ref=args.designation_ref,
                                           countersign_ref=args.countersign_ref,
                                           original_blocker_notified=args.original_blocker_notified,
                                           run_status=(st or {}).get("status"))
            except safety_review.SafetyReviewError as exc:
                codes = f" [{', '.join(exc.codes)}]" if exc.codes else ""
                raise SystemExit(f"refused{codes}: {exc}") from exc
        finally:
            run.ctx.memory.close()
    _print({"recorded": rec, "next": f"python -m smpf_mas advance {args.run_dir}"})
    return 0


def cmd_rollback_plan(args):
    """Engine 0.45.0 (GOV-05): read-only localized-rollback plan - origin stage of each issue, affected and preserved
    items (ids and hashes), downstream revalidation, QFD reach. Opens the run's stores read-only; writes only to --out."""
    from . import r3_rollback
    from .integrity import ReadOnlyView
    urs = _split_list(args.urs)
    ids = _split_list(args.issues)
    v = ReadOnlyView(args.run_dir)
    try:
        try:
            doc = r3_rollback.plan(v, urs=urs or None, issue_ids=ids or None, origin=args.origin)
        except r3_rollback.RollbackError as exc:
            raise SystemExit(f"refused: {exc}") from exc
    finally:
        v.close()
    if args.out:
        out = Path(args.out)
        out.mkdir(parents=True, exist_ok=True)
        (out / "rollback_plan.json").write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
        (out / "rollback_plan.md").write_text(r3_rollback.render_plan_md(doc), encoding="utf-8")
    _print({"plan_sha256": doc["plan_sha256"], "origin_stage": doc["origin_stage"], "affected": {
            k: doc["affected"][k] for k in ("urs", "drs", "sole_upstream_drs", "pairs", "coverage_items")},
            "preserved": {"urs": doc["preserved"]["urs"], "drs": doc["preserved"]["drs"]},
            "approvals_to_supersede": doc["downstream"]["approvals_to_supersede"],
            "qfd_recompute_matches_engine": doc["qfd"]["recompute_matches_engine_calc"],
            "written": args.out or None})
    return 0


def cmd_rollback_branch(args):
    """Engine 0.45.0 (GOV-05): a verified copy of the run as a recovery branch (the original is never written). Person only."""
    from . import r3_rollback
    refuse_in_package_session("rollback-branch")
    plan_sha = None
    if args.plan:
        plan_sha = read_json(Path(args.plan)).get("plan_sha256")
    try:
        new_cfg = read_json(Path(args.adopt_config)) if getattr(args, "adopt_config", None) else None
        rec = r3_rollback.create_branch(args.run_dir, args.suffix, args.reviewer_id, args.reviewer_role, args.rationale,
                                        plan_sha, into_runs_dir=getattr(args, "into", None), adopt_config=new_cfg)
    except r3_rollback.RollbackError as exc:
        raise SystemExit(f"refused: {exc}") from exc
    _print({"branch_dir": rec["branch_dir"], "parent_run_id": rec["parent_run_id"],
            "parent_log_seq": rec["parent_log_seq"], "next": f"python -m smpf_mas rollback-apply {rec['branch_dir']} "
            "--plan <rollback_plan.json> --reviewer-id <id> --reviewer-role researcher --rationale <text> "
            "--recovery-rounds <N>"})
    return 0


def cmd_rollback_apply(args):
    """Engine 0.45.0 (GOV-05): the researcher's rollback decision on a recovery branch (with its recovery allowance).
    Person only; the original run is never written."""
    from . import r3_rollback
    refuse_in_package_session("rollback-apply")
    doc = read_json(Path(args.plan))
    with run_lock(args.branch_dir):
        try:
            res = r3_rollback.apply_rollback(args.branch_dir, doc, args.reviewer_id, args.reviewer_role, args.rationale,
                                             args.recovery_rounds)
        except r3_rollback.RollbackError as exc:
            raise SystemExit(f"refused: {exc}") from exc
    _print(res)
    return 0


def cmd_safety_review_invalidate(args):
    """Engine 0.36.0 (researcher direction 2026-12-15): append a CORRECTION record that marks earlier mandatory-review
    records invalid (for example, records whose reviewer id, role and reason were template placeholders). The original
    records are not rewritten or deleted; they stop counting as reviews. Works on a finished run."""
    from . import safety_review
    from .runs import open_run
    from .util import now_iso
    refuse_in_package_session("safety-review-invalidate")
    _r3_run_or_exit(args.run_dir, "the shared mandatory safety review record belongs to rule revision R3 runs")
    with run_lock(args.run_dir):
        run = open_run(args.run_dir)
        try:
            try:
                recs = safety_review.invalidate(run.ctx, list(args.review_id), args.reason, args.authority,
                                                args.recorded_by, now_iso())
            except safety_review.SafetyReviewError as exc:
                raise SystemExit(f"refused: {exc}") from exc
        finally:
            run.ctx.memory.close()
    _print({"corrections": [{k: r[k] for k in ("correction_id", "review_id", "requirement_id", "category")}
                            for r in recs]})
    return 0


def cmd_dev_case_overlap(args):
    """Engine 0.25.0 (D09, item 12): read-only fingerprint comparison of a candidate case with the development-case
    registry. Reports overlaps; never decides eligibility."""
    from . import dev_cases
    reg = dev_cases.load_registry(args.registry) if args.registry else None
    res = dev_cases.overlap(args.case, reg)
    _print(res)
    return 0 if res["status"] == "NO_OVERLAP_FOUND" else 3


def cmd_freeze_draft(args):
    """Engine 0.24.0 (D10): a freeze DRAFT for the researcher - verify-pair, two deterministic package ZIPs and their
    hashes, the engine source and the 13 checklist items with empty researcher fields. Never freezes or signs."""
    from . import freeze
    evidence = json.loads(Path(args.evidence).read_text(encoding="utf-8")) if args.evidence else None
    try:
        doc = freeze.draft(args.package_a, args.package_b, args.out, evidence)
    except freeze.FreezeError as exc:
        raise SystemExit(f"refused: {exc}") from exc
    _print({"status": doc["status"], "frozen": doc["frozen"], "out": str(Path(args.out).resolve()),
            "packages": [{k: p[k] for k in ("condition", "package_id", "zip", "zip_sha256", "content_digest")}
                         for p in doc["packages"]],
            "not_freezable_because": doc["not_freezable_because"]})
    return 0 if doc["status"] != "REFUSED" else 2


def cmd_r3_stop(args):
    """Engine 0.18.0 (R3 B6, R10 / D04 / D05): the researcher stops a run that cannot be completed (no user consensus
    obtainable, a resource limit, or another documented reason). The legal results stay; the release is partial or
    blocked; nothing is filled in. Person only; the same command for A and B1."""
    from . import r3_lifecycle
    from .baseline import is_baseline_run, legal_stages
    from .runs import open_run
    from .util import now_iso
    from .views import current_approval
    refuse_in_package_session("r3-stop")
    _r3_run_or_exit(args.run_dir, "r3-stop belongs to rule revision R3 runs")
    if not (args.by or "").strip() or not (args.note or "").strip():
        raise SystemExit("refused: --by and --note are required (who stops the run and why)")
    with run_lock(args.run_dir):
        run = open_run(args.run_dir)
        try:
            base = is_baseline_run(args.run_dir)
            st = run._load() if base else run.coord.load()
            if st["status"] in r3_lifecycle.TERMINAL:
                raise SystemExit(f"refused: the run is already {st['status']}")
            if base:
                legal = legal_stages(st.get("done"))
                stage = next((s for s in run.steps if s not in st["done"]), None)
            else:
                v = run.ctx.memory.view("human")
                legal = [f"stage{i}" for i, g in enumerate(("G1", "G2", "G3", "G4"), 1) if current_approval(v, g)]
                stage = st.get("phase")
            st.update(status="stopped", legal_stages=legal,
                      stop={"reason": args.reason, "stage": stage, "detail": args.note.strip(), "by": args.by.strip(),
                            "at": now_iso(), "open_issue_keys": []})
            run._save(st) if base else run.coord.save(st)
            run.ctx.log.event("run_stopped", agent_id="human", status="stopped",
                              details=st["stop"] | {"legal_stages": legal})
            if base:
                run.result()
        finally:
            run.ctx.memory.close()
    _print({"status": "stopped", "stop": st["stop"], "legal_stages": legal,
            "release": f"python -m smpf_mas r3-release {args.run_dir}"})
    return 0


def release_of(run_dir) -> dict:
    """The R10 release record of an R3 run (read-only)."""
    from . import r3_export
    from .baseline import is_baseline_run
    from .runs import open_run
    run = open_run(run_dir)
    try:
        return r3_export.release_for(run, is_baseline_run(run_dir))
    finally:
        run.ctx.memory.close()


def cmd_x05_verify_log(args):
    """Engine 0.30.0 (O-P3-03, S4 Q-5): read-only offline check of a sealed X05 against the run's execution log. A
    formal evaluation takes only X05 files that pass this (its sha256 equals the log's r3_x05_sealed output_hash and the
    log's hash chain is intact). Writes nothing."""
    from . import x05_integrity
    rep = x05_integrity.verify_log(args.run_dir, args.file)
    _print(rep)
    return 0 if rep["status"] == "verified" else 1


def cmd_r3_release(args):
    _r3_run_or_exit(args.run_dir, "the R3 release record belongs to rule revision R3 runs")
    _print(release_of(args.run_dir))
    return 0


# ---------------------------------------------------------------- 0.13.0 control plane (R3 B1)
def cmd_claim_packet(args):
    from . import control
    if not control.enabled(args.run_dir):
        raise SystemExit("refused: legacy run without the 0.13 control plane; packets there are not claimed")
    with control.RunControl(args.run_dir) as rc:
        p = rc.claim(args.task_id)
        _print({"claimed": p["task_id"], "state": p["state"], "generation": p["claim_generation"],
                "claimed_by": p["claimed_by"], "packet_path": str(rc.run_dir / p["packet_dir"] / "task.json"),
                "output_path": str(rc.run_dir / p["packet_dir"] / "output.json")})
    return 0


def cmd_packet_status(args):
    from . import control
    if not control.enabled(args.run_dir):
        _print({"protocol": None, "note": "legacy run without the 0.13 control plane"})
        return 0
    out = control.status(args.run_dir)
    if args.events:
        with control.RunControl(args.run_dir, read_only=True) as rc:
            out["events"] = rc.events()
    _print(out)
    return 0


def cmd_verify_run(args):
    from . import control
    res = control.verify_run(args.run_dir)
    _print(res)
    return 0 if res["status"] in ("ok", "legacy") else 1


def cmd_isolation(args):
    """0.14.0 (R3 B2): development execution packages for A and B1 - build, verify, T15 pair check, preflight."""
    from .isolation import package as iso
    from .isolation.guard import verify_log
    if args.iso_cmd == "build":
        _print(iso.build(args.case, out_root=args.out, config_path=args.config, model_id=args.model_id,
                         build_id=args.build_id, audit_base=args.audit_base, formal=args.formal,
                         approval_id=getattr(args, "approval_id", None),
                         conditions=tuple(c.strip() for c in (getattr(args, "conditions", None) or "A,B1").split(",")
                                          if c.strip())))
        return 0
    if args.iso_cmd == "verify":
        res = iso.verify_package(args.package)
        _print(res)
        return 0 if res["ok"] else 1
    if args.iso_cmd == "verify-pair":
        res = iso.verify_pair(args.package_a, args.package_b, formal=args.formal)
        _print(res)
        return 0 if res["status"] != "REFUSED" else 1
    if args.iso_cmd == "preflight":
        res = iso.preflight(args.package)
        _print(res)
        return 0 if res["ok"] else 1
    if args.iso_cmd == "events":
        ident = iso.read_json(Path(args.package) / iso.PACKAGE_FILE)
        ev = iso._hook_events(ident)
        if args.denied:
            ev = [e for e in ev if e.get("decision") == "deny"]
        _print({"event_log": ident.get("event_log"), "chain_problems": verify_log(ident.get("event_log") or ""),
                "count": len(ev), "events": ev[-args.last:] if args.last else ev})
        return 0
    return 2


def cmd_takeover_run(args):
    from . import control
    with control.RunControl(args.run_dir) as rc:
        _print(rc.takeover(args.reason, args.old_owner_stopped, to_session=args.to_session, label=args.label))
    return 0


def cmd_packet_retry(args):
    from . import control
    with control.RunControl(args.run_dir) as rc:
        _print(rc.grant_technical_retry(args.base_task_id, args.reason))
    return 0


def cmd_quarantine_packet(args):
    from . import control
    from .runguard import check_writer
    check_writer(args.run_dir)
    # the files are moved while the run lock is held, but WITHOUT the integrity guard (which would mark the run
    # compromised for the very files the person is isolating)
    with control.file_lock(Path(args.run_dir) / control.LOCK_NAME, timeout=15.0, describe={"cmd": "quarantine"}):
        with control.RunControl(args.run_dir) as rc:
            _print(rc.quarantine(args.task_id, args.reason))
    return 0


def cmd_qc_consistency(args):
    from . import qc_consistency
    return qc_consistency.main([args.run_dir, "--gate", args.gate] + (["--out", args.out] if args.out else []))


def cmd_trace(args):
    from .trace import trace_requirement
    _print(trace_requirement(open_context(args.run_dir), args.requirement_id))
    return 0


def cmd_verify_log(args):
    info = read_json(Path(args.run_dir) / "run.json")
    ok, problems = ExecutionLog(Path(args.run_dir) / "execution_log.jsonl", info["run_id"],
                                info["condition_id"], info["case_id"]).verify()
    _print({"ok": ok, "problems": problems})
    return 0 if ok else 1


def cmd_demo(args):
    """Both synthetic cases through B1 with the scripted synthetic reviewer. The run
    stops at the design-team method decision unless --test-decision is given."""
    from .reviewer import review_until_blocked
    out = {}
    for p in sorted(SPEC_DIRS["pilots"].glob("synthetic_*/")):
        case = load_case(p)
        run = MASRun.create(case, "B1", FileBackend(case.fixture_dir, "synthetic_fixture"), {}, args.runs_dir)
        decision = None
        if args.test_decision:
            pw = case.proposed_weights
            decision = {"decision_id": f"SYN-TEST-{case.case_id}", "decision_version": "1",
                        "method": args.test_decision, "approved_by_role": "synthetic_test_reviewer",
                        "approved_by": "synthetic-script", "design_goal": "engineering test of the decision path",
                        "reason": "synthetic test; not a design-team decision", "method_version": METHOD_VERSION,
                        "soc_weights": pw["soc_weights"], "integration_weights": pw["integration_weights"],
                        "decided_at": "synthetic", "preregistered": False, "synthetic_test_only": True}
        r = review_until_blocked(run, case, method_decision=decision)
        s = run.summary()
        golden = read_json(p / "expected_calculation_output.json")
        rows = {x["requirement_id"]: x for x in (s["rankings"] or [])}
        match = bool(rows) and all(
            abs(rows[g["requirement_id"]][k] - g[k]) < 1e-12 if isinstance(g[k], float) else rows[g["requirement_id"]][k] == g[k]
            for g in golden["all_requirement_scores_and_ranks"] for k in g)
        out[case.case_id] = {"run_dir": s["run_dir"], "status": s["status"], "phase": s["phase"],
                             "gate_attempts": s["gate_attempts"], "reviewer_trail": r["trail"],
                             "open_requests": s["open_requests"], "matches_golden": match,
                             "final_method": s["final_method"], "final_order": s["final_order"]}
    _print(out)
    return 0


def cmd_experiment(args):
    from .isolation.package import refuse_in_package
    refuse_in_package("an A/B experiment")  # 0.14.0 (R3 B2, C01)
    from .experiment import run_experiment
    from .reviewer import review_until_blocked
    case = load_case(args.case)
    if not _intake_guard(case):
        return 2
    config = read_json(args.config)
    reviewer = None
    if args.synthetic_review:
        reviewer = lambda run: review_until_blocked(run, case)  # noqa: E731
    _print(run_experiment(case, lambda: _backend(args, case), config, args.runs_dir,
                          tuple(args.conditions.split(",")), reviewer))
    return 0


def build_parser():
    p = argparse.ArgumentParser(prog="smpf_mas", description=f"SMPF–MAS engine {ENGINE_VERSION}")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("validate-spec", help="check pinned calculator, schemas, pilot cases").set_defaults(fn=cmd_validate_spec)

    def backend_args(sp):
        sp.add_argument("--backend", choices=["claude_code", "file", "none"], default="file",
                        help="claude_code = Claude Code subagents via task packets (no API); "
                             "file = pre-authored outputs; none = agents abstain")
        sp.add_argument("--fixtures", help="directory of pre-authored agent outputs (file backend)")
        sp.add_argument("--provenance", choices=["synthetic_fixture", "human_authored"])
        sp.add_argument("--runs-dir", default=str(ROOT / "runs"))

    r = sub.add_parser("run", help="create a run and advance until it needs a human")
    r.add_argument("--case", required=True)
    r.add_argument("--condition", choices=sorted(CONDITIONS), default="B1")
    r.add_argument("--config", help="experiment/run config JSON (pre-registered approvals)")
    backend_args(r)
    r.set_defaults(fn=cmd_run)
    for name, fn, hlp in (("advance", cmd_advance, "continue a run (after subagent outputs or decisions)"),
                          ("status", cmd_status, "show run status"),
                          ("next-actions", cmd_next_actions, "what Claude Code / a person must do next"),
                          ("review", cmd_review, "list open human review requests"),
                          ("rankings", cmd_rankings, "read-only three-ranking view"),
                          ("verify-log", cmd_verify_log, "verify the execution log hash chain")):
        sp = sub.add_parser(name, help=hlp)
        sp.add_argument("run_dir")
        sp.set_defaults(fn=fn)
    d = sub.add_parser("decide", help="record a human decision on a review request")
    d.add_argument("run_dir")
    d.add_argument("--request", required=True)
    d.add_argument("--decision", required=True,
                   choices=["accept", "request_revision", "explicitly_not_evaluate", "pause", "provide_input",
                            "adjudicate_conflict"])  # engine 0.26.0 (C-11, r3_ruleset v1, B1 G2)
    d.add_argument("--reviewer-id", required=True)
    d.add_argument("--reviewer-role", required=True)
    d.add_argument("--rationale", required=True)
    d.add_argument("--issue-ids", nargs="*")
    d.add_argument("--subjects", nargs="*")
    d.add_argument("--target-stage", choices=["stage1", "stage2", "stage3", "stage4"])
    d.add_argument("--payload", help="JSON file: importance_records / importance_review / *_weights_approval / method_decision; "
                                     "r3_ruleset v1: constraints / amend_constraints / withdraw_constraints / "
                                     "assumption_confirmations / adjudication / budget_extension / new_information")
    d.add_argument("--no-advance", action="store_true")
    d.add_argument("--channel", choices=["cli", "claude_code_transcription"],
                   help="default: cli in a normal terminal; inside Claude Code only claude_code_transcription is accepted")
    d.add_argument("--instruction-text", help="verbatim instruction from the person (transcription only)")
    d.add_argument("--instruction-file", help="UTF-8 file with the verbatim instruction (transcription only)")
    d.add_argument("--instruction-source", choices=["chat_message", "ask_user_question"], default="chat_message")
    d.add_argument("--instruction-received-at", help="when the instruction was received (ISO time)")
    d.add_argument("--transcriber", default="claude-code-main-session")
    d.set_defaults(fn=cmd_decide)
    rq = sub.add_parser("retry-semantic-qc", help="perform again a semantic QC that did not run (system fault); "
                                                   "only for a request whose only issue is SEMANTIC_QC_NOT_PERFORMED")
    rq.add_argument("run_dir")
    rq.add_argument("--request", required=True)
    rq.add_argument("--reason", required=True)
    rq.set_defaults(fn=cmd_retry_semantic_qc)
    ri = sub.add_parser("reissue-request", help="withdraw a stale gate request (created by an older engine without an "
                                                 "input path the gate now offers) and check the same gate again; "
                                                 "decides nothing, waives nothing, runs no stage agent")
    ri.add_argument("run_dir")
    ri.add_argument("--request", required=True)
    ri.add_argument("--reason", required=True)
    ri.add_argument("--instruction-text", help="verbatim instruction from the person that asked for the reissue")
    ri.add_argument("--instruction-file", help="UTF-8 file with that verbatim instruction (its SHA-256 is logged)")
    ri.set_defaults(fn=cmd_reissue_request)
    ex = sub.add_parser("export", help="write SMPF_Quality_House.pdf and SMPF_Results.xlsx")
    ex.add_argument("run_dir")
    ex.add_argument("--out", help="output directory (default <run_dir>/exports)")
    ex.add_argument("--draft", action="store_true", help="watermarked review copy before the design-team decision")
    ex.add_argument("--include-excerpts", action="store_true", help="include de-identified evidence excerpts")
    sx = ex.add_mutually_exclusive_group()  # 0.5.2: opt-in supplementary α comparison (no default grid, OD-21)
    sx.add_argument("--sensitivity-alphas", help="comma-separated α values for the supplementary Step-13 comparison")
    sx.add_argument("--sensitivity-step", type=float, help="α grid 0, step, 2·step, … ≤ 1 for the same comparison")
    ex.add_argument("--layout", choices=["decision", "legacy"],
                    help="0.8.0 (CSI-0.1): PDF layout; default decision for a CSI run, legacy otherwise")
    ex.add_argument("--diagnostic", action="store_true",
                    help="0.9.0: when the run stopped at a gate, write clearly labelled *_DIAGNOSTIC files instead of "
                         "failing (never a complete result)")
    ex.set_defaults(fn=cmd_export)
    ig_ = sub.add_parser("integrity", help="0.9.0: historical gate record next to the current integrity validation "
                                           "and the issue registry (sqlite read-only; writes nothing in the run)")
    ig_.add_argument("run_dir")
    ig_.add_argument("--out", help="also write the JSON report to this file")
    ig_.set_defaults(fn=cmd_integrity)
    pc = sub.add_parser("post-run-correction",
                        help="0.9.4: the researcher's correction of G2 fields of a completed run, applied by the engine "
                             "on a NEW copy of the run (preview writes nothing; submit never writes the source run)")
    pc.add_argument("mode", choices=("preview", "submit"))
    pc.add_argument("run_dir", help="the source run directory (opened read-only)")
    pc.add_argument("--proposal", required=True, help="the correction proposal file (smpf-post-run-correction-0.1)")
    pc.add_argument("--approve", default="", help="comma-separated operation IDs the researcher approves (e.g. C01,C02)")
    pc.add_argument("--relation", action="append", default=[],
                    help="a relation value the researcher decides for a listed candidate, e.g. 'DR25|UR25=5' "
                         "(the current value records that it is kept)")
    pc.add_argument("--review-outcome", action="append", default=[],
                    help="0.9.5: the named reviewer's outcome of a mandatory review in this submission, e.g. "
                         "'MR-DR09=approved_with_conditions' (approved / approved_with_conditions / revise_dr / "
                         "not_acceptable); never pre-filled in a file")
    pc.add_argument("--review-file", help="post_run_review.json draft to read the state with (preview) / to place "
                                          "in the new copy (submit)")
    pc.add_argument("--reviewer-id", help="submit: the researcher's own reviewer id")
    pc.add_argument("--reviewer-role", help="submit: e.g. researcher (never claude_*)")
    pc.add_argument("--suffix", help="submit: name of the new copy, e.g. PRC-20261119-01")
    pc.add_argument("--out", help="preview: also write the JSON preview to this file")
    pc.set_defaults(fn=cmd_post_run_correction)
    rcq = sub.add_parser("release-criteria", help="evaluate the G4 release criteria (G4-RC-0.2) on a run (read-only). "
                                                  "Binding, and deciding the analysis status, only when the researcher's "
                                                  "PRR-D14 adoption is recorded via post-run-correction submit; "
                                                  "otherwise a proposal that leaves the status unchanged")
    rcq.add_argument("run_dir")
    rcq.set_defaults(fn=cmd_release_criteria)
    ui = sub.add_parser("ui", help="start the local review interface (127.0.0.1 only)")
    ui.add_argument("--port", type=int, default=8765)
    ui.add_argument("--runs-dir", default=str(ROOT / "runs"))
    ui.set_defaults(fn=cmd_ui)
    ar = sub.add_parser("adjudication-report",
                        help="G1 adjudication report + template, or G2 review report + worksheet (read-only)")
    ar.add_argument("run_dir")
    ar.add_argument("--out", help="output directory (default <run_dir>/reports)")
    ar.set_defaults(fn=cmd_adjudication_report)
    ac = sub.add_parser("adjudication-check",
                        help="G1 pre-check: validate a draft g1_adjudication and preview the revised URs (read-only)")
    ac.add_argument("run_dir")
    ac.add_argument("--payload", required=True, help="draft JSON ({'g1_adjudication': {...}} or the bare object)")
    ac.add_argument("--out", help="write the full preview JSON here (default: print it)")
    ac.set_defaults(fn=cmd_adjudication_check)
    pf = sub.add_parser("pilot-fork",
                        help="copy a run into an independent pilot sandbox (parent only read; researcher decision id required)")
    pf.add_argument("run_dir")
    pf.add_argument("--purpose", required=True)
    pf.add_argument("--decision-id", required=True, help="the researcher's recorded decision (e.g. RD-...)")
    pf.add_argument("--approved-by", required=True)
    pf.add_argument("--approver-role", default="researcher")
    pf.add_argument("--label", default="SBX01")
    pf.set_defaults(fn=cmd_pilot_fork)
    pa = sub.add_parser("pilot-amend", help="proposed rule amendment CSI-0.2: turn it on in a pilot sandbox only")
    pa.add_argument("sandbox_dir")
    pa.add_argument("--decision-id", required=True, help="the researcher's recorded decision (e.g. RD-...)")
    pa.add_argument("--approved-by", required=True)
    pa.add_argument("--approver-role", default="researcher")
    pa.add_argument("--human-review-drs", nargs="*", help="DR IDs listed for human review of SOC meaningfulness")
    pa.set_defaults(fn=cmd_pilot_amend)
    ps = sub.add_parser("pilot-soc-review", help="switch the human SOC rating review (P1) on in a pilot sandbox only")
    ps.add_argument("sandbox_dir")
    ps.add_argument("--decision-id", required=True, help="the researcher's recorded decision (e.g. RD-...)")
    ps.add_argument("--approved-by", required=True)
    ps.add_argument("--purpose", required=True)
    ps.add_argument("--approver-role", default="researcher")
    ps.set_defaults(fn=cmd_pilot_soc_review)
    sk = sub.add_parser("pilot-simulate-k", help="SIMULATED k (AI candidate unchanged) for a failed condition-A pilot "
                                                 "sandbox, DEVELOPMENT only")
    sk.add_argument("sandbox_dir")
    sk.add_argument("--decision-id", required=True, help="the researcher's recorded decision (e.g. RD-...)")
    sk.add_argument("--approved-by", required=True)
    sk.add_argument("--purpose", required=True)
    sk.add_argument("--approver-role", default="researcher")
    sk.add_argument("--fallback-seed", type=int, default=None,
                    help="explicit integer seed: a UR with NO usable AI candidate (abstained / invalid / absent) gets a "
                         "labelled seeded draw 1-5 instead of refusing the whole operation; valid candidates stay unchanged")
    sk.set_defaults(fn=cmd_pilot_simulate_k)
    ss = sub.add_parser("pilot-simulate-soc", help="SIMULATED SOC cells (abstained only, seeded generator) for a failed "
                                                  "condition-A pilot sandbox, DEVELOPMENT only")
    ss.add_argument("sandbox_dir")
    ss.add_argument("--decision-id", required=True, help="the researcher's recorded decision (e.g. RD-...)")
    ss.add_argument("--approved-by", required=True)
    ss.add_argument("--purpose", required=True)
    ss.add_argument("--seed", type=int, required=True, help="explicit integer seed (no default)")
    ss.add_argument("--approver-role", default="researcher")
    ss.set_defaults(fn=cmd_pilot_simulate_soc)
    us = sub.add_parser("ur-sensitivity",
                        help="read-only: rankings with URs removed vs the full set (run must have passed G3)")
    us.add_argument("run_dir")
    us.add_argument("--scenario", action="append", help="NAME=UR01,UR02 (UR ids removed in that scenario); repeatable")
    us.add_argument("--no-leave-one-out", action="store_true")
    us.add_argument("--out", help="write the full report JSON here (must be outside the run dir)")
    us.set_defaults(fn=cmd_ur_sensitivity)
    qr = sub.add_parser("qc-rounds", help="per-round finding tracking, workload and first-pass coverage (read-only)")
    qr.add_argument("run_dir")
    qr.add_argument("--gate", choices=["G1", "G2", "G3", "G4", "all"], default="all")
    qr.add_argument("--out", help="output directory (default <run_dir>/reports)")
    qr.set_defaults(fn=cmd_qc_rounds)
    ig = sub.add_parser("issue-groups", help="open issues grouped by DR / UR / shared evidence (read-only)")
    ig.add_argument("run_dir")
    ig.add_argument("--out", help="output directory (default <run_dir>/reports)")
    ig.set_defaults(fn=cmd_issue_groups)
    dv = sub.add_parser("dr-review", help="open issues as one card per DR with its mandatory-review rows (read-only)")
    dv.add_argument("run_dir")
    dv.add_argument("--out", help="output directory (default <run_dir>/reports)")
    dv.set_defaults(fn=cmd_dr_review)
    qx = sub.add_parser("qc-consistency", help="QC consistency + first-pass detection; sqlite read-only, "
                                               "adds no access rows (safe on a live run)")
    qx.add_argument("run_dir")
    qx.add_argument("--gate", choices=["G1", "G2", "G3", "all"], default="all")
    qx.add_argument("--out", help="output directory (nothing is written without it)")
    qx.set_defaults(fn=cmd_qc_consistency)
    cs = sub.add_parser("consensus-status", help="0.16.0 (R3 B4): exported pending ratings and imported user "
                                                 "consensus files of a run (read-only)")
    cs.add_argument("run_dir")
    cs.set_defaults(fn=cmd_consensus_status)
    ra = sub.add_parser("r3-audit", help="0.17.0 (R3 B5): the R3 method audit records (evidence roles, participant "
                                         "counts, candidate trace, design assumptions, coverage, relation states, "
                                         "conflicts) of a run, read-only, checked against R3-ext-0.2-draft")
    ra.add_argument("run_dir")
    ra.set_defaults(fn=cmd_r3_audit)
    sr = sub.add_parser("safety-review", help="0.18.0 (R3 B6, A6): a named reviewer records one mandatory safety / "
                                              "privacy / accessibility / regulatory review (person only; A and B1)")
    sr.add_argument("run_dir")
    sr.add_argument("--requirement", required=True)
    sr.add_argument("--category", required=True, choices=["safety", "privacy", "accessibility", "regulatory"])
    sr.add_argument("--outcome", required=True, choices=["pass", "conditional", "block"])
    sr.add_argument("--reviewer-id", required=True)
    sr.add_argument("--reviewer-role", required=True)
    sr.add_argument("--rationale", required=True, help="the safety reason (no analysis instruction)")
    sr.add_argument("--conditions", help="JSON file: [{condition, responsible_role, due}] for a conditional pass")
    sr.add_argument("--simulated-authorization-text",
                    help="0.23.4: with a simulated_* reviewer role only (DEVELOPMENT): the researcher's verbatim "
                         "authorization for a SIMULATED review (RD-R3-SIMREVIEW-20261201)")
    sr.add_argument("--simulated-authorization-file", help="UTF-8 file with that verbatim authorization")
    sr.add_argument("--record-type", choices=["review", "re_review"], default="review",
                    help="0.30.0 (O-P3-02): `re_review` lifts a block (or confirms it) and supersedes it")
    sr.add_argument("--supersedes", help="0.30.0: the review_id of the record this one supersedes (re_review; a "
                                         "block after a pass)")
    sr.add_argument("--change-basis", help="0.30.0: comma list of dr_text_changed, new_evidence_refs, "
                                           "design_change_ref, reviewer_reconsideration (the engine fixes "
                                           "dr_text_changed itself)")
    sr.add_argument("--new-evidence-ref", action="append", help="0.30.0: an evidence id the re-review rests on "
                                                                 "(repeatable)")
    sr.add_argument("--design-change-ref", help="0.30.0: the design change the re-review rests on")
    sr.add_argument("--addresses-block-reason", help="0.30.0: the point-by-point answer to the block's reason")
    sr.add_argument("--record-kind", choices=["PERSON", "SIMULATED", "TEST_FIXTURE"],
                    help="0.30.0: stated kind (inferred from the role and id when omitted; a reserved test id is "
                         "never a PERSON)")
    sr.add_argument("--designation-ref", help="0.30.0: the researcher's designation of this reviewer (FORMAL)")
    sr.add_argument("--countersign-ref", help="0.30.0: the researcher's countersign of a clearing re-review (FORMAL)")
    sr.add_argument("--original-blocker-notified", action="store_true",
                    help="0.30.0 (D-1): a different reviewer states the original blocker has been notified")
    sr.set_defaults(fn=cmd_safety_review)
    si = sub.add_parser("safety-review-invalidate",
                        help="0.36.0: append a correction record that marks earlier mandatory-review records invalid "
                             "(nothing is rewritten or deleted; works on a finished run)")
    si.add_argument("run_dir")
    si.add_argument("--review-id", action="append", required=True, help="a recorded review_id (repeatable)")
    si.add_argument("--reason", required=True)
    si.add_argument("--authority", required=True, help="what the correction rests on (e.g. the researcher's instruction)")
    si.add_argument("--recorded-by", required=True)
    si.set_defaults(fn=cmd_safety_review_invalidate)
    rs = sub.add_parser("r3-stop", help="0.18.0 (R3 B6): the researcher stops a run that cannot be completed; the "
                                        "legal results stay, the release is partial or blocked (person only)")
    rs.add_argument("run_dir")
    rs.add_argument("--reason", required=True, choices=["no_consensus", "resource_limit", "researcher_stop"])
    rs.add_argument("--by", required=True)
    rs.add_argument("--note", required=True)
    rs.set_defaults(fn=cmd_r3_stop)
    rp = sub.add_parser("rollback-plan", help="0.45.0 (GOV-05): read-only localized rollback plan: origin stage of each "
                                              "issue, affected / preserved items (ids and hashes), downstream "
                                              "revalidation, QFD reach")
    rp.add_argument("run_dir")
    rp.add_argument("--urs", help="comma-separated URs to roll back, e.g. UR05,UR06")
    rp.add_argument("--issues", help="comma-separated issue ids of the G1 / G2 reports or requests")
    rp.add_argument("--origin", choices=["stage1", "context"], help="a person's decision of the origin stage")
    rp.add_argument("--out", help="write rollback_plan.json / .md to this folder")
    rp.set_defaults(fn=cmd_rollback_plan)
    rb = sub.add_parser("rollback-branch", help="0.45.0 (GOV-05): verified copy of the run as a recovery branch "
                                                "(person only; the original is never written)")
    rb.add_argument("run_dir")
    rb.add_argument("--suffix", required=True, help="e.g. RCV-20261217-01")
    rb.add_argument("--reviewer-id", required=True)
    rb.add_argument("--reviewer-role", required=True)
    rb.add_argument("--rationale", required=True)
    rb.add_argument("--plan", help="rollback_plan.json (its hash is recorded in the lineage)")
    rb.add_argument("--into", help="the runs folder of the package that will drive the recovery (default: the parent's own)")
    rb.add_argument("--adopt-config", help="the B1-GEN8 config the branch adopts (only the routing rule and the label may "
                                           "differ from the run's config; recorded as recovery_config_adopted)")
    rb.set_defaults(fn=cmd_rollback_branch)
    ra = sub.add_parser("rollback-apply", help="0.45.0 (GOV-05): the researcher's rollback decision on a recovery branch, "
                                               "with its recovery allowance (person only)")
    ra.add_argument("branch_dir")
    ra.add_argument("--plan", required=True)
    ra.add_argument("--reviewer-id", required=True)
    ra.add_argument("--reviewer-role", required=True)
    ra.add_argument("--rationale", required=True)
    ra.add_argument("--recovery-rounds", type=int, required=True,
                    help="rounds of the separate recovery allowance this decision grants (0 = refused)")
    ra.set_defaults(fn=cmd_rollback_apply)
    xv = sub.add_parser("x05-verify-log", help="0.30.0 (O-P3-03): read-only - the sha256 of a sealed X05 file against the "
                                               "run's execution log (hash chain, r3_x05_sealed event); exit 1 on any "
                                               "difference")
    xv.add_argument("run_dir")
    xv.add_argument("file")
    xv.set_defaults(fn=cmd_x05_verify_log)
    rr = sub.add_parser("r3-release", help="0.18.0 (R3 B6, R10): complete / partial / blocked, product validation and "
                                           "formal eligibility of an R3 run (read-only)")
    rr.add_argument("run_dir")
    rr.set_defaults(fn=cmd_r3_release)
    ci = sub.add_parser("consensus-import", help="0.16.0 (R3 B4, R09): the person imports the users' consensus file "
                                                 "(X02 Step 5 / X04 Step 10) into the run it answers")
    ci.add_argument("run_dir")
    ci.add_argument("file")
    ci.add_argument("--imported-by", required=True, help="the researcher who enters and confirms the consensus")
    ci.set_defaults(fn=cmd_consensus_import)
    cm = sub.add_parser("consensus-simulate", help="0.16.0 (R3 B4, A7): DEVELOPMENT only - write a labelled "
                                                   "SIMULATED_USER_CONSENSUS response to the run's open pending list")
    cm.add_argument("run_dir")
    cm.add_argument("--step", type=int, choices=(5, 10), required=True)
    cm.add_argument("--seed", type=int, required=True, help="explicit seed (no default)")
    cm.add_argument("--generator", choices=("SIMULATED_USER_CONSENSUS/uniform_int_seeded_v1",
                                            "SIMULATED_USER_CONSENSUS/evidence_keyed_mean_v1"),
                    default="SIMULATED_USER_CONSENSUS/uniform_int_seeded_v1",
                    help="registered generator; the default is the original uniform_int_seeded_v1 (unchanged); "
                         "evidence_keyed_mean_v1 = M-2 (a value depends only on seed, step, dimension and the "
                         "item's own Evidence IDs); simulated scores are for workflow testing only")
    cm.set_defaults(fn=cmd_consensus_simulate)
    cp = sub.add_parser("claim-packet", help="0.13.0: claim one task packet (pending -> claimed, atomic, once) "
                                             "before dispatching it; a refusal means: do not dispatch")
    cp.add_argument("run_dir")
    cp.add_argument("task_id")
    cp.set_defaults(fn=cmd_claim_packet)
    ps = sub.add_parser("packet-status", help="0.13.0: lease, generation, provenance and every task packet's state "
                                              "(read-only)")
    ps.add_argument("run_dir")
    ps.add_argument("--events", action="store_true", help="also list the control events (refusals included)")
    ps.set_defaults(fn=cmd_packet_status)
    iso = sub.add_parser("isolation", help="0.14.0 (R3 B2): isolated development execution packages for A and B1 "
                                           "(build / verify / verify-pair / preflight / events)")
    isub = iso.add_subparsers(dest="iso_cmd", required=True)
    ib = isub.add_parser("build", help="build the two sibling development packages (synthetic case only; formal "
                                       "packaging is refused)")
    ib.add_argument("--case", required=True)
    ib.add_argument("--config", default=None, help="engine config copied into both packages")
    ib.add_argument("--out", default=None, help="parent folder (default ~/SMPF_R3_ISOLATION_DEV); keep it outside "
                                                 "any repository so no parent CLAUDE.md applies")
    ib.add_argument("--model-id", default=None, help="pin one model for the session and every subagent (D06); "
                                                     "default: none, recorded as unknown / inherit")
    ib.add_argument("--build-id", default=None)
    ib.add_argument("--audit-base", default=None, help="default ~/.smpf_mas/audit/packages")
    ib.add_argument("--formal", action="store_true",
                    help="refused for every synthetic case and for every real case without a valid FORMAL release: a "
                         "signed FORMAL --config plus a committed FORMAL approval entry (--approval-id); the "
                         "researcher's sign-off of the manifest is still required afterwards")
    ib.add_argument("--conditions", default="A,B1",
                    help="0.33.0: the conditions to package, e.g. A for a single-condition development test "
                         "(default A,B1: the pair, unchanged)")
    ib.add_argument("--approval-id", default=None,
                    help="a REAL case only: the researcher's approval in configs/isolation/"
                         "restricted_real_case_approvals.v1.json (the file ships empty; without a valid approval a "
                         "real case is refused)")
    iv = isub.add_parser("verify", help="manifest, extra files, guard (read-only)")
    iv.add_argument("package")
    ip_ = isub.add_parser("verify-pair", help="T15: consistency of an A / B1 pair; never freezes anything")
    ip_.add_argument("package_a")
    ip_.add_argument("package_b")
    ip_.add_argument("--formal", action="store_true", help="formal criteria: an unregistered model is refused")
    ipf = isub.add_parser("preflight", help="C01: what else Claude Code would load in this package (read-only)")
    ipf.add_argument("package")
    iev = isub.add_parser("events", help="the tool guard's hash-chained decision log for a package (read-only)")
    iev.add_argument("package")
    iev.add_argument("--denied", action="store_true")
    iev.add_argument("--last", type=int, default=0)
    iso.set_defaults(fn=cmd_isolation)
    fz = sub.add_parser("freeze-draft", help="0.24.0 (D10): a freeze draft for the researcher (verify-pair, two "
                                             "deterministic package ZIP hashes, engine source, the 13 checklist items "
                                             "with empty researcher fields); never freezes or signs")
    fz.add_argument("--package-a", required=True)
    fz.add_argument("--package-b", required=True)
    fz.add_argument("--out", required=True, help="a new (or empty) folder")
    fz.add_argument("--evidence", help="JSON {source, items: {\"1\": {status, evidence, missing}, ...}}: the "
                                       "developers' engineering evidence (never a sign-off)")
    fz.set_defaults(fn=cmd_freeze_draft)
    dco = sub.add_parser("dev-case-overlap", help="0.25.0 (D09): does a candidate case share a case id, input hash, "
                                                  "source file or any evidence text with a development case? "
                                                  "Read-only; not an eligibility decision")
    dco.add_argument("--case", required=True, help="pilot-case folder or bundle .json")
    dco.add_argument("--registry", help="default configs/development_case_registry.v1.json")
    dco.set_defaults(fn=cmd_dev_case_overlap)
    vr = sub.add_parser("verify-run", help="0.13.0: integrity verification of consumed outputs, snapshots, ledgers, "
                                           "log chain, memory hashes and packet folders (read-only)")
    vr.add_argument("run_dir")
    vr.set_defaults(fn=cmd_verify_run)
    tk = sub.add_parser("takeover-run", help="0.13.0: the person ends the current owner session's lease after "
                                             "confirming it stopped (own terminal only)")
    tk.add_argument("run_dir")
    tk.add_argument("--reason", required=True)
    tk.add_argument("--old-owner-stopped", action="store_true",
                    help="the person confirms the old owner session is no longer running")
    tk.add_argument("--to-session", help="hand the run to this Claude Code session id at once (optional)")
    tk.add_argument("--label")
    tk.set_defaults(fn=cmd_takeover_run)
    pr = sub.add_parser("packet-retry", help="0.13.0 (D07): the person grants one more technical attempt after the "
                                             "automatic technical retries are exhausted (own terminal only)")
    pr.add_argument("run_dir")
    pr.add_argument("base_task_id")
    pr.add_argument("--reason", required=True)
    pr.set_defaults(fn=cmd_packet_retry)
    qp = sub.add_parser("quarantine-packet", help="0.13.0 (C02): the person moves the files of an unconsumed packet "
                                                  "that may not be consumed into quarantine/ (never deleted); the "
                                                  "packet must be claimed again")
    qp.add_argument("run_dir")
    qp.add_argument("task_id")
    qp.add_argument("--reason", required=True)
    qp.set_defaults(fn=cmd_quarantine_packet)
    co = sub.add_parser("claim-run", help="mark a run as owned by one Claude Code session (0.4.7 run ownership); "
                                          "other sessions are then refused by every write command")
    co.add_argument("run_dir")
    co.add_argument("--label", required=True, help="readable owner name, e.g. the session name")
    co.add_argument("--session-id", help="owner session id (default: this session's CLAUDE_CODE_SESSION_ID)")
    co.add_argument("--transfer-reason", help="required to replace another owner (owner session or own terminal)")
    co.set_defaults(fn=cmd_claim_run)
    rr = sub.add_parser("release-run", help="release run ownership (owner session or the person's own terminal)")
    rr.add_argument("run_dir")
    rr.add_argument("--reason")
    rr.set_defaults(fn=cmd_release_run)
    ow = sub.add_parser("run-owner", help="who may write this run, and how its task packets are bound (read-only)")
    ow.add_argument("run_dir")
    ow.set_defaults(fn=cmd_run_owner)
    t = sub.add_parser("trace", help="trace a DR back to URs and evidence")
    t.add_argument("run_dir")
    t.add_argument("requirement_id")
    t.set_defaults(fn=cmd_trace)
    aa = sub.add_parser("attribution-audit", help="0.10.0: verify historical quote-to-evidence-ID misattribution issues "
                                                  "against the original evidence and re-check them (read-only)")
    aa.add_argument("run_dir")
    aa.add_argument("--out", help="write the full audit JSON here")
    aa.add_argument("--out-md", help="write a Markdown table here")
    aa.set_defaults(fn=cmd_attribution_audit)
    bs = sub.add_parser("baseline-supplement", help="Round 9: labelled A-SUPP-1 diagnostic - AI candidates (unreviewed), "
                                                    "QFD-only, same rule for A and B (read-only, not an engine run)")
    bs.add_argument("run_dir")
    bs.add_argument("--out", help="write the full result JSON here")
    bs.set_defaults(fn=cmd_baseline_supplement)
    va = sub.add_parser("validity", help="0.10.0: historical gate approvals vs current validity; FINAL eligibility")
    va.add_argument("run_dir")
    va.set_defaults(fn=cmd_validity)
    vc = sub.add_parser("verify-calc", help="0.10.0: independent exact recomputation + G4 robustness (read-only)")
    vc.add_argument("run_dir")
    vc.add_argument("--alphas", help="explicit alpha list, e.g. 0,0.25,0.5 (default: the run config's)")
    vc.add_argument("--out")
    vc.set_defaults(fn=cmd_verify_calc)
    dm = sub.add_parser("demo-synthetic", help="both synthetic cases through B1 with the scripted test reviewer")
    dm.add_argument("--runs-dir", default=str(ROOT / "runs"))
    dm.add_argument("--test-decision", choices=["multiplicative_step12", "weighted_additive_step13"],
                    help="also record a clearly-labelled SYNTHETIC test method decision")
    dm.set_defaults(fn=cmd_demo)
    e = sub.add_parser("experiment", help="run A / B1 / B2 on one case with one frozen config")
    e.add_argument("--case", required=True)
    e.add_argument("--config", required=True)
    e.add_argument("--conditions", default="A,B1",
                   help="default A,B1 (Experiment 2 v0.5-R3: no B2 formal condition); B2 only for legacy configs")
    e.add_argument("--synthetic-review", action="store_true", help="use the scripted reviewer (synthetic cases only)")
    backend_args(e)
    e.set_defaults(fn=cmd_experiment)
    # Phase 4 / workstream modules (each owns its subcommands; see docs/PARALLEL_WORKSTREAMS.md)
    from . import sensitivity
    from .evaluation.cli import register as register_eval
    from .intake.cli import register as register_intake
    from .pilot.cli import register as register_pilot
    sensitivity.register(sub)
    register_intake(sub)
    register_eval(sub)
    register_pilot(sub)  # 0.10.1: isolated pilot-testing environment
    from .v0109_cli import register as register_v0109
    register_v0109(sub)  # 0.11.0 (v0.10.9-dev): evaluation mode, G2 audit, simulated SOC, re-validation
    return p


def main(argv=None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    args = build_parser().parse_args(argv)
    from .isolation.package import pin_tempdir
    pin_tempdir()  # 0.14.0 (R3 B2, T16): inside a package, temporary files stay in the package's own runs/.tmp
    return args.fn(args)
