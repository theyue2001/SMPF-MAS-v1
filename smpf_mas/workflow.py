"""Full SMPF–MAS run (conditions B1 / B2): four stages, G1–G4, independent QC,
coordinator state machine, human review, same-gate revalidation.

Flow (05/01): intake -> stage1 -> G1 -> stage2 -> G2 -> stage3 -> G3 -> stage4 -> G4.
After any human decision the run returns to the SAME gate (or, on an explicit
revision request, to the named stage and then forward through every gate).
"""
from __future__ import annotations

import re
from pathlib import Path

from . import (ENGINE_VERSION, METHOD_VERSION, SCHEMA_VERSION, adjudication, calc, csi, g2_targeted, importance,
               limit_policy, limit_review, sandbox, scoring, soc_review)
from . import evidence as ev
from . import evaluation_mode, r3_v2, rating_input, ranking_policy, rules_r3, rules_v01010, rules_v0107, rules_v0108, runguard
from .agents.backends import AgentExecutionFailed, AgentTaskPending, backend_from_spec
from .agents.domain import (Agent, ContextAnalyst, ImportanceAssessor, NeedStructurer, Prioritizer, QFDTranslator,
                            RunContext, SOCEvaluator)
from .agents.quality import QualityChecker, empty_stage_output
from .cases import CaseInput
from .execlog import ExecutionLog
from .memory import SharedMemory
from .schema import validate_named
from .util import SPEC_DIRS, new_id, now_iso, read_json, sha256_obj, sha256_text, spec_file, write_json
from .views import (WEIGHT_KEYS, approved_needs, approved_requirements, current_approval, human_importance,
                    latest_weight_approval)

GATE_OF = {"stage1": "G1", "stage2": "G2", "stage3": "G3", "stage4": "G4"}
# 01_Project_Brief/02: original SMPF steps covered by each engine phase
SMPF_STEPS = {"stage1": [1, 2, 3, 4], "G1": [1, 2, 3, 4], "stage2": [5, 6, 7], "G2": [8, 9],
              "stage3": [10], "G3": [10, 11], "stage4": [], "G4": [12, 13]}
STAGE_OF = {g: s for s, g in GATE_OF.items()}
GATE_ORDER = ("G1", "G2", "G3", "G4")
# 0.3.0: who actually recorded a human decision (see human_decision.schema.json)
CHANNEL_RECORDERS = {"ui": "human_via_ui", "cli": "human_via_terminal",
                     "claude_code_transcription": "claude_code_on_user_instruction",
                     "synthetic_script": "synthetic_script", "test": "automated_test"}
NEXT = {"G1": "stage2", "G2": "stage3", "G3": "stage4", "G4": "completed"}
DEFAULT_CONFIG = {"config_id": "interactive-default", "frozen": False,
                  "soc_human_approval_policy": "all_candidates", "max_domain_retries": 2, "semantic_qc": False,
                  "classification_replicates": 1,
                  "soc_weights_approval": None, "integration_weights_approval": None,
                  "method_decision": None}
# RD-OD21-20261109: frozen before a formal evaluation; never supplied or changed during such a run
FROZEN_INPUTS = ("soc_weights_approval", "integration_weights_approval", "method_decision")
# RD-OD19-20261109: a subject naming a UR (a DR|UR cell is DR-scoped and unchanged)
UR_SUBJECT = re.compile(r"^UR\d")


class DecisionError(ValueError):
    pass


# ---------------------------------------------------------------- run setup (shared by A and B)
def validate_config(config: dict) -> dict:
    cfg = dict(DEFAULT_CONFIG)
    cfg.update(config or {})
    errs = validate_named("experiment_config", cfg)
    if errs:
        raise ValueError(f"experiment config invalid: {errs}")
    try:
        limit_policy.check_config(cfg)
    except limit_policy.PolicyError as exc:
        raise ValueError(f"experiment config invalid: {exc}") from exc
    r3 = rules_r3.config_problems(cfg)  # engine 0.15.0 (R3 B3): conditions and pre-registered ranking policy
    if r3:
        raise ValueError("experiment config invalid (rule revision R3, D01 / D02): " + "; ".join(r3))
    problem = ranking_policy.config_problem(cfg)  # engine 0.11.1 (RD-RANKING-STAGE-20261122): same for A, B1, B2
    if problem:
        raise ValueError(f"experiment config invalid: {problem}")
    if cfg.get("formal_evaluation"):
        _check_formal_config(cfg)
    if cfg.get("csi_rules") and not rules_v0107.is_v0107(cfg):
        raise ValueError("experiment config invalid: csi_rules (RD-CSI-20261118) applies to handbook_rules v0.10.7 runs only")
    if cfg.get("rule_amendment") and not csi.is_csi(cfg):
        raise ValueError("experiment config invalid: rule_amendment (CSI-0.2 draft) amends the CSI-0.1 rules and needs "
                         "csi_rules CSI-0.1-20261118")
    if cfg.get("soc_human_review_drs") and not csi.amendment_on(cfg):
        raise ValueError("experiment config invalid: soc_human_review_drs belongs to rule_amendment CSI-0.2")
    if cfg.get("sensitivity_alphas") is not None:
        from . import supp_sensitivity
        supp_sensitivity.validate_alphas(cfg["sensitivity_alphas"])
    try:  # engine 0.11.0 (v0.10.9-dev): DEVELOPMENT / FORMAL, fixed at run creation
        evaluation_mode.check_config(cfg)
    except evaluation_mode.ModeError as exc:
        raise ValueError(f"experiment config invalid: {exc}") from exc
    return cfg


def _bind_ur_limit_policy(cfg: dict, case_id: str) -> dict:
    """Engine 0.8.0 (RD-CSI-20261118): the UR-count rule is written into run.json when the run is created.
    No key -> strict_20 (the handbook rule). The development-trial tier is a documented, case-specific decision:
    it needs the researcher decision ID and the case IDs it was authorised for, and is refused for any other case.
    Runs created before 0.8.0 are never re-written (their stored config keeps the earlier default)."""
    if not rules_v0107.is_v0107(cfg):
        return cfg
    cfg = dict(cfg)
    if rules_v0108.is_v0108(cfg):  # engine 0.10.0 (RD-V0108-20261121): handbook v0.10.8 has no UR count limit
        cfg["ur_limit_policy"] = limit_policy.NO_LIMIT
        return cfg
    if cfg.get("ur_limit_policy") is None:
        cfg["ur_limit_policy"] = limit_policy.STRICT
    if cfg["ur_limit_policy"] == limit_policy.TIER_TRIAL:
        if not (cfg.get("ur_limit_policy_decision_id") or "").strip():
            raise ValueError(f"{limit_policy.TIER_TRIAL} is a case-specific development-trial exception: give "
                             "ur_limit_policy_decision_id (the researcher decision that authorised it) and "
                             "ur_limit_policy_case_ids; it is not a default rule (RD-CSI-20261118)")
        if case_id not in (cfg.get("ur_limit_policy_case_ids") or []):
            raise ValueError(f"{limit_policy.TIER_TRIAL} was authorised for {cfg.get('ur_limit_policy_case_ids') or []} "
                             f"({cfg['ur_limit_policy_decision_id']}), not for case {case_id}; refused before anything "
                             "was created")
    return cfg


FORMAL_APPROVAL_KEYS = ("soc_weights_approval", "integration_weights_approval", "method_decision")
SYNTHETIC_ROLE = "synthetic_test_reviewer"


def _non_human_approval(rec) -> str | None:
    """engine 0.25.1 (RD-R3-SIMSHEET2-20261201, rehearsal P1): a formal config never carries a simulated or synthetic
    approval. Before, only the schema was checked, so a SOC-weight approval with approved_by_role simulated_* (provenance
    preregistered / human_entry) or synthetic_test_reviewer passed; it was hidden only because the R3 candidate rules
    are not frozen yet. Returns the reason, or None for a record that claims a person's approval."""
    if not isinstance(rec, dict):
        return None
    role = str(rec.get("approved_by_role") or "").strip().lower()
    raw = rec.get("provenance")
    flagged = bool(rec.get("simulated_decision") or (isinstance(raw, dict) and raw.get("simulated_decision")))
    prov = str((raw.get("source") if isinstance(raw, dict) else raw) or "").strip().lower()
    if flagged or role.startswith(evaluation_mode.SIMULATED_DECISION_ROLE_PREFIX) or prov.startswith(
            evaluation_mode.SIMULATED_DECISION_ROLE_PREFIX):
        return (f"is a SIMULATED record (approved_by_role {rec.get('approved_by_role')!r}, provenance "
                f"{rec.get('provenance')!r}); simulated values are never used for a formal case")
    if role == SYNTHETIC_ROLE or prov == SYNTHETIC_ROLE or rec.get("synthetic_test_only") is True:
        return "is a synthetic test approval (synthetic_test_reviewer / synthetic_test_only), not a research approval"
    return None


def _check_formal_config(cfg: dict) -> None:
    """RD-OD21-20261109: a formal evaluation runs only on a frozen, non-synthetic
    config that already carries valid SOC-weight, alpha/beta and method-decision
    approvals. Called before anything is created (MASRun.create, run_single_llm)."""
    problems = []
    if cfg.get("frozen") is not True:
        problems.append("frozen must be true")
    if cfg.get("synthetic_test_only") is not False:
        problems.append("synthetic_test_only must be false")
    for key in FORMAL_APPROVAL_KEYS:  # engine 0.25.1 (RD-R3-SIMSHEET2-20261201 rehearsal P1)
        why = _non_human_approval(cfg.get(key))
        if why:
            problems.append(f"{key} {why}")
        rec = cfg.get(key)  # engine 0.30.0: development-only weights are never a formal approval
        if isinstance(rec, dict) and rec.get("parameter_status") == "development_only":
            problems.append(f"{key} is marked parameter_status development_only: the researcher's approval for "
                            "DEVELOPMENT runs, not a formal approval of the weights")
    if rules_r3.is_r3(cfg):  # engine 0.15.0: R3 derives alpha/beta and the final method from the registration
        if cfg.get("soc_weights_approval"):
            try:
                _validate_weight_approval(cfg["soc_weights_approval"], "soc_weights")
            except DecisionError as exc:
                problems.append(str(exc))
        if problems:
            raise ValueError("RD-OD21-20261109 / R3: a formal R3 config must be frozen, not synthetic, and carry a "
                             "valid soc_weights_approval; refused: " + "; ".join(problems))
        return
    for kind, key in (("soc_weights", "soc_weights_approval"), ("integration_weights", "integration_weights_approval")):
        if not cfg.get(key):
            problems.append(f"{key} is missing")
            continue
        try:
            _validate_weight_approval(cfg[key], kind)
        except DecisionError as exc:
            problems.append(str(exc))
    if not cfg.get("method_decision"):
        problems.append("method_decision is missing")
    else:
        try:
            _validate_method_decision(cfg["method_decision"])
        except DecisionError as exc:
            problems.append(str(exc))
    if problems:
        raise ValueError("RD-OD21-20261109: a formal_evaluation config must be frozen, not synthetic, and carry valid "
                         "soc_weights_approval, integration_weights_approval and method_decision; refused: "
                         + "; ".join(problems))


def _validate_weight_approval(rec: dict, kind: str) -> dict:
    rec = dict(rec, kind=kind)
    errs = validate_named("weight_approval", rec)
    if errs:
        raise DecisionError(f"{kind} approval invalid: {errs}")
    keys = scoring.SOC_DIMS if kind == "soc_weights" else ("alpha", "beta")
    try:
        scoring.validate_weights(rec["weights"], keys)
    except ValueError as exc:
        raise DecisionError(f"{kind}: {exc}") from exc
    return rec


def _validate_method_decision(dec: dict) -> dict:
    errs = validate_named("method_selection_decision", dec)
    if errs:
        raise DecisionError(f"method decision invalid: {errs}")
    try:
        scoring.validate_weights(dec["soc_weights"], scoring.SOC_DIMS)
        scoring.validate_weights(dec["integration_weights"], ("alpha", "beta"))
    except ValueError as exc:
        raise DecisionError(f"method decision weights: {exc}") from exc
    return dec


# Longest file a run writes below its directory: agent_tasks/<task_id>/output.json with
# task_id = need_structurer__structure_needs__a99__<8 hex>__r99 (+ margin).
RUN_PATH_RESERVE = len("/agent_tasks/") + len("need_structurer__structure_needs__a99__00000000__r99")     + len("/output.json.tmp") + 8
WINDOWS_MAX_PATH = 259


def check_path_budget(run_dir: Path) -> None:
    """Refuse up front (before anything is written) when a run directory is so deep
    that task packets would exceed the Windows MAX_PATH limit mid-run."""
    import os
    if os.name != "nt":
        return
    need = len(str(Path(run_dir).resolve())) + RUN_PATH_RESERVE
    if need > WINDOWS_MAX_PATH:
        raise ValueError(f"run directory too deep for Windows MAX_PATH ({need} > {WINDOWS_MAX_PATH} characters "
                         f"needed for task packets); use a shorter --runs-dir: {run_dir}")


def init_run(case: CaseInput, condition_id: str, backend, config: dict, runs_dir) -> tuple[Path, RunContext]:
    cfg = _bind_ur_limit_policy(validate_config(config), case.case_id)
    cond_problem = rules_r3.condition_problem(cfg, condition_id)  # engine 0.15.0 (R3 B3, T13): before anything exists
    if cond_problem:
        raise ValueError(f"refused: {cond_problem}")
    # engine 0.14.0 (R3 B2, C01): inside an execution package only its own condition, only its own runs folder
    from .isolation.package import check_run_creation
    package_info = check_run_creation(condition_id, runs_dir)
    # engine 0.10.1: condition A under handbook v0.10.7 / v0.10.8 uses the same Structured I/O as B (baseline.steps_for:
    # assess_importance, v0.10.7 translate_qfd inputs / keys, v0.10.8 Step 12-13 verification); the 0.6.0-0.10.0
    # refusal of A under these rules is lifted. A still has no Gate, QC, coordinator or human escalation (08/04).
    run_id = new_id("RUN")
    run_dir = Path(runs_dir) / case.case_id / condition_id / run_id
    check_path_budget(run_dir)
    if hasattr(backend, "bind"):
        backend.bind(run_dir)
    log = ExecutionLog(run_dir / "execution_log.jsonl", run_id, condition_id, case.case_id)
    mem = SharedMemory(run_dir / "memory.sqlite", case.case_id, condition_id, run_id,
                       supplementary_retrieval_enabled=(condition_id != "B2"), log=log)
    meta = {"case_id": case.case_id, "title": case.title, "case_type": case.case_type,
            "source_format": case.source_format, "authorization": case.authorization,
            "input_hash": case.input_hash, "load_notes": case.load_notes}
    write_json(run_dir / "run.json", {"run_id": run_id, "case_id": case.case_id, "condition_id": condition_id,
                                      "created_at": now_iso(), "engine_version": ENGINE_VERSION,
                                      "method_version": METHOD_VERSION, "schema_version": SCHEMA_VERSION,
                                      "scoring_sha256": scoring.PINNED_SHA256, "input_hash": case.input_hash,
                                      "case_source": case.source_path, "backend": backend.spec, "config": cfg,
                                      **({"execution_package": package_info} if package_info else {})})
    # engine 0.13.0 (R3 B1, C02-C04): lease, task-packet state machine, consumed snapshots, audit mirror
    from . import control
    control_info = control.init_run(run_dir, run_id, condition_id)
    intake = mem.view("system_intake")
    evidence = list(case.evidence)
    synth = []
    if csi.is_csi(cfg):  # CSI-0.1 P0-1 / P0-2: the form's research-team need clues become citable, labelled items
        synth = csi.need_clue_evidence(case.case_id, case.need_clues, {e["evidence_id"] for e in evidence})
        evidence += synth
        meta["csi_form_synthesis_evidence"] = {"count": len(synth), "sha256": sha256_obj(synth),
                                               "provenance_class": "research_team_synthesis",
                                               "note": "derived verbatim from the form's preliminary_findings.need_clues"}
    intake.put("input/case_meta", meta)
    intake.put("input/evidence", evidence, evidence_ids=[e["evidence_id"] for e in evidence])
    intake.put("input/contexts", case.contexts)
    intake.put("input/need_clues", case.need_clues)
    from . import r3_need_rule
    if case.core_need_criteria and not r3_need_rule.enabled(cfg):  # 0.21.0 (C-1b); 0.41.0 (COV1): no core judgement, so no criteria
        intake.put("input/core_need_criteria", case.core_need_criteria)
    if case.case_background:  # 0.32.0 (R5): the common structured background, context only, A and B1 alike
        intake.put("input/case_background", case.case_background)
    intake.put("input/importance_records", case.importance_records)
    intake.put("input/proposed_weights", case.proposed_weights)
    # engine 0.20.0 (R3 B8): R3 runs store the live package rules, earlier rule sets the pinned v0.10 copy
    intake.put("rules/method_rules", read_json(spec_file(f"{SPEC_DIRS['method'].name}/method_rules_v07.json",
                                                         rules_r3.is_r3(cfg))))
    log.event("run_created", status="created", input_hash=case.input_hash,
              details={"engine_version": ENGINE_VERSION, "condition": condition_id, "backend": backend.spec,
                       "config_hash": sha256_obj(cfg), "case_type": case.case_type,
                       "supplementary_retrieval_enabled": condition_id != "B2",
                       "scoring_sha256": scoring.PINNED_SHA256, "load_notes": case.load_notes,
                       "ranking_policy": ranking_policy.describe(cfg), "run_control": control_info,
                       **({"case_background": {"schema": case.case_background["schema"],
                                               "field_names": [f["field_name"] for f in case.case_background["fields"]],
                                               "fields_sha256": sha256_obj(case.case_background["fields"]),
                                               "source_file_sha256": case.case_background["source"]["file_sha256"]}}
                          if case.case_background else {}),
                       **({"csi_rules": cfg["csi_rules"], "csi_form_synthesis_evidence": len(synth),
                           "ur_limit_policy": cfg.get("ur_limit_policy"),
                           "ur_limit_policy_decision_id": cfg.get("ur_limit_policy_decision_id")}
                          if csi.is_csi(cfg) else {})})
    human = mem.view("human")
    for kind, key in (("soc_weights", "soc_weights_approval"), ("integration_weights", "integration_weights_approval")):
        if cfg.get(key):
            rec = _validate_weight_approval(cfg[key], kind)
            human.put(WEIGHT_KEYS[kind], rec)
            log.event("preregistered_human_record", reviewer_role=rec["approved_by_role"], decision="weights",
                      details={"kind": kind, "decision_id": rec["decision_id"], "provenance": rec["provenance"],
                               "parameter_status": rec.get("parameter_status"), "weights_version": rec.get("weights_version")})
    if cfg.get("method_decision"):
        dec = _validate_method_decision(cfg["method_decision"])
        human.put("human/method_decision", dec)
        log.event("preregistered_human_record", reviewer_role=dec["approved_by_role"], decision=dec["method"],
                  details={"kind": "method_decision", "decision_id": dec["decision_id"],
                           "preregistered": dec["preregistered"]})
    if rules_r3.is_r3(cfg):  # engine 0.15.0 (R3 B3, D01 / D02): the researcher's pre-registered ranking policy
        derived = rules_r3.derived_records(cfg, METHOD_VERSION)
        w = _validate_weight_approval(derived["integration_weights"], "integration_weights")
        human.put(WEIGHT_KEYS["integration_weights"], w)
        dec = _validate_method_decision(derived["method_decision"])
        human.put("human/method_decision", dec)
        log.event("preregistered_human_record", reviewer_role=dec["approved_by_role"], decision=dec["method"],
                  details={"kind": "ranking_policy_registration", "policy_id": rules_r3.POLICY_ID,
                           "decision_id": dec["decision_id"], "provenance": w["provenance"],
                           "step13_baseline": w["weights"], "sensitivity_alphas": list(rules_r3.SENSITIVITY_ALPHAS),
                           "derived": [WEIGHT_KEYS["integration_weights"], "human/method_decision"],
                           "note": "pre-registered by the researcher (D01 / D02); not a design-team decision"})
        from . import r3_audit  # engine 0.17.0 (R3 B5, A5): the candidate rule set this run applies, fixed with it
        log.event("r3_candidate_rules", status="candidate", details=r3_audit.ruleset_record(cfg))
    ctx = RunContext(case.case_id, run_id, condition_id, mem, log, backend, cfg, case.authorization)
    return run_dir, ctx


def open_context(run_dir, backend=None) -> RunContext:
    run_dir = Path(run_dir)
    info = read_json(run_dir / "run.json")
    log = ExecutionLog(run_dir / "execution_log.jsonl", info["run_id"], info["condition_id"], info["case_id"])
    mem = SharedMemory(run_dir / "memory.sqlite", info["case_id"], info["condition_id"], info["run_id"],
                       supplementary_retrieval_enabled=(info["condition_id"] != "B2"), log=log)
    meta = mem.get("system_intake", info["case_id"], "input/case_meta")
    # 0.4.7 (RD-RG-20261110): a copied run dir gets its own agent_tasks folder, never the original's
    return RunContext(info["case_id"], info["run_id"], info["condition_id"], mem, log,
                      backend or backend_from_spec(runguard.bound_backend_spec(run_dir, info)), info["config"],
                      meta["authorization"], sandbox=sandbox.read(run_dir))


# ---------------------------------------------------------------- deterministic calculation steps
def ai_importance_records(ctx: RunContext, v, needs: list) -> list:
    """AI importance candidates that qualify as k_i without a person (importance.qualified_ai_records): none
    under the default policy (a person accepts each one), `valid` ones under a researcher-approved
    flagged_only policy, and `valid` ones in condition A (no in-run reviewer). Never fills a gap."""
    entry = v.get_entry("stage2/importance")
    if entry is None:
        return []
    usable = {e["evidence_id"] for e in (v.get("input/evidence") or [])
              if ev.usable_for_analysis(e, ctx.authorization)[0]}
    offered = {e for n in needs for e in n.get("evidence_ids") or []}
    by_id = {n["need_id"]: n for n in needs}
    user_rated = {r["need_id"] for r in v.get("input/importance_records") or []}
    mode = importance.review_mode(ctx.config, ctx.condition_id)
    if importance.policy_problem(ctx.config):
        mode = "human"  # an unapproved policy never auto-passes anything (the Gate also blocks on it)
    return importance.qualified_ai_records(entry["payload"], {"key": "stage2/importance", "version": entry["version"]},
                                           list(by_id), by_id, usable & offered, user_rated, mode,
                                           rules_v0108.is_v0108(ctx.config))


def ai_importance_state_counts(ctx: RunContext, v, needs: list) -> dict | None:
    """Round 9 (RD-R9-ROOTCAUSE), read-only: how many unrated URs are in each importance-candidate state
    (valid / flagged / abstain / invalid / absent). Used to explain why condition A cannot complete; changes no value."""
    entry = v.get_entry("stage2/importance")
    if entry is None:
        return None
    usable = {e["evidence_id"] for e in (v.get("input/evidence") or [])
              if ev.usable_for_analysis(e, ctx.authorization)[0]}
    offered = {e for n in needs for e in n.get("evidence_ids") or []}
    by_id = {n["need_id"]: n for n in needs}
    user_rated = {r["need_id"] for r in v.get("input/importance_records") or []}
    res = importance.assess(entry["payload"], list(by_id), by_id, usable & offered, user_rated,
                            rules_v0108.is_v0108(ctx.config))
    counts: dict = {}
    for x in res["per_need"].values():
        counts[x["state"]] = counts.get(x["state"], 0) + 1
    return counts


def run_stage2_calc(ctx: RunContext) -> dict:
    v = ctx.memory.view("deterministic_calculator")
    entry = v.get_entry("stage2/requirements")
    excluded = (v.get("workflow/exclusions") or {}).get("G2", [])
    needs = approved_needs(v)
    if rules_r3.is_r3(ctx.config):  # engine 0.16.0 (R3 B4, R09): k only from the users' confirmed consensus
        from . import consensus
        res = calc.compute_qfd(needs, entry["payload"]["requirements"], [], consensus.k_records(v, needs), excluded,
                               ai_importance=[], decimal_inputs=rating_input.is_independent(ctx.config))
    else:
        res = calc.compute_qfd(needs, entry["payload"]["requirements"], v.get("input/importance_records"),
                               human_importance(v), excluded, ai_importance=ai_importance_records(ctx, v, needs))
    res["requirements_ref"] = {"key": "stage2/requirements", "version": entry["version"]}
    ver = v.put("stage2/qfd_calc", res)
    ctx.log.event("calculation", stage="stage2", agent_id=None, status=res["status"],
                  model_version="deterministic:smpf_scoring", input_hash=res.get("input_hash"),
                  output_hash=sha256_obj({"h": res["h"], "q": res["q"]}), error=res["error"],
                  details={"step": "8-9", "ref": f"stage2/qfd_calc@v{ver}"})
    return res


def run_stage3_calc(ctx: RunContext) -> dict:
    v = ctx.memory.view("deterministic_calculator")
    entry = v.get_entry("stage3/soc")
    reqs, _ = approved_requirements(v)
    w = latest_weight_approval(v, "soc_weights")
    soc_ref = {"key": "stage3/soc", "version": entry["version"]}
    reviews = soc_review.reviews_for(v, soc_ref)  # P1 (0.4.4): human-reviewed ratings for THIS SOC version
    active = [r["requirement_id"] for r in reqs]
    sandbox_ = getattr(ctx, "sandbox", None) is not None
    pcells = None
    if evaluation_mode.participant_ratings_required(ctx.config, sandbox_):
        from . import participant_ratings
        pcells = participant_ratings.cells_for_view(v, active)
    indep = rating_input.is_independent(ctx.config)
    exact = None
    if indep:
        from . import consensus
        exact = consensus.soc_ratings_exact(v, approved_needs(v), reqs)
    res = calc.compute_soc(entry["payload"]["assessments"], active, w["weights"] if w else None, reviews=reviews,
                           refuse_simulated=not evaluation_mode.is_development(ctx.config, sandbox_),
                           participant_cells=pcells, decimal_inputs=indep, ratings_exact=exact)
    res["evaluation_mode"] = evaluation_mode.resolve(ctx.config, sandbox_)["mode"]
    res["soc_ref"] = soc_ref
    ver = v.put("stage3/soc_calc", res)
    ctx.log.event("calculation", stage="stage3", status=res["status"], model_version="deterministic:smpf_scoring",
                  output_hash=sha256_obj(res["s"]), error=res["error"],
                  details={"step": "10-11", "ref": f"stage3/soc_calc@v{ver}"})
    return res


def run_stage4_checks(ctx: RunContext) -> dict | None:
    """Engine 0.10.0 (handbook v0.10.8, RD-V0108-20261121): after Steps 12-13, an independent exact-arithmetic
    verification of h, Q, S, M, P and the ranks (verify_calc.py) and the descriptive robustness analyses
    (robustness.py). Both are stored for the G4 check and the exports; neither changes an approved value."""
    if not rules_v0108.is_v0108(ctx.config):
        return None
    from . import robustness, soc_provenance, verify_calc
    v = ctx.memory.view("deterministic_calculator")
    ap2, ap3 = current_approval(v, "G2"), current_approval(v, "G3")
    pri = v.get("stage4/prioritization")
    if not ap2 or not ap3 or pri is None:
        return None
    calc2 = v.get(ap2["calc_ref"]["key"], ap2["calc_ref"]["version"])
    calc3 = v.get(ap3["calc_ref"]["key"], ap3["calc_ref"]["version"])
    ver = verify_calc.verify(calc2, calc3, pri)
    ver["prioritization_ref"] = {"key": "stage4/prioritization", "version": v.latest_version("stage4/prioritization")}
    v.put("stage4/calc_verification", ver)
    sim = soc_provenance.for_view(ctx.memory.view("dependency_tracker"))["simulated"]
    rob = None
    if pri.get("status", "ok") == "ok" and calc2 and calc3 and calc3.get("s") is not None:
        rob = robustness.analyse(calc2, calc3, pri, rules_r3.sensitivity_alphas(ctx.config),
                                 simulated_drs={r for r, _ in sim})
        rob["prioritization_ref"] = ver["prioritization_ref"]
        v.put("stage4/robustness", rob)
    ctx.log.event("calculation", stage="stage4", status=ver["status"], model_version="deterministic:verify_calc",
                  details={"step": "12-13 verification + robustness", "mismatches": len(ver["mismatches"]),
                           "rank_mismatches": len(ver["rank_mismatches"]), "robustness": rob is not None,
                           "changes_nothing": True})
    return {"verification": ver, "robustness": rob}


# ---------------------------------------------------------------- coordinator
class Coordinator(Agent):
    """Supervisory + anticipatory: routes work, opens human requests, records
    gate promotions as references. Never edits domain content."""
    AGENT_ID = "coordinator"

    def load(self) -> dict:
        return self.mem.get("workflow/state")

    def save(self, st: dict) -> None:
        self.mem.put("workflow/state", st)

    def init_state(self) -> dict:
        anticipated = []
        if latest_weight_approval(self.mem, "soc_weights") is None:
            anticipated.append("soc_weights_approval (needed at G3)")
        if latest_weight_approval(self.mem, "integration_weights") is None:
            anticipated.append("integration_weights_approval (needed at G4)")
        if self.mem.get("human/method_decision") is None and not rules_r3.is_r3(self.ctx.config):
            anticipated.append("method_decision by the design team (needed after G4 computation)")
        anticipated.append("SOC candidate approval per DR (policy "
                           f"{self.ctx.config.get('soc_human_approval_policy')}; D3 pending)")
        st = {"phase": "stage1", "status": "running", "gate_attempts": {g: 0 for g in NEXT},
              "stage_attempts": {s: 0 for s in GATE_OF}, "domain_retries": {g: 0 for g in NEXT},
              "revision_notes": {}, "open_requests": [], "anticipated_human_inputs": anticipated,
              "history": []}
        self.mem.put("workflow/waivers", {})
        self.mem.put("workflow/exclusions", {"G1": [], "G2": [], "G3": []})
        self.mem.put("human/requests", {})
        self.save(st)
        self.ctx.log.event("anticipated_human_inputs", agent_id=self.AGENT_ID, status="info",
                           details={"items": anticipated})
        return st

    def promote(self, gate: str, report: dict) -> int:
        refs, summ = report["input_refs"], report.get("summary") or {}
        rep_ref = {"key": f"gate/{gate}/report", "version": self.mem.latest_version(f"gate/{gate}/report")}
        if gate == "G1":
            payload = {"needs_ref": refs["needs"], "context_ref": refs["context_analysis"],
                       "approved_need_ids": summ["candidate_need_ids"], "excluded_need_ids": summ["excluded"]}
        elif gate == "G2":
            payload = {"requirements_ref": refs["requirements"], "calc_ref": refs["qfd_calc"],
                       "importance_ref": refs.get("importance"),
                       "active_requirement_ids": summ["active_requirement_ids"],
                       "excluded_requirement_ids": summ["excluded"]}
        elif gate == "G3":
            payload = {"soc_ref": refs["soc"], "calc_ref": refs["soc_calc"],
                       "soc_weights_version": self.mem.latest_version(WEIGHT_KEYS["soc_weights"])}
        else:
            payload = {"prioritization_ref": refs["prioritization"], "final_selection_ref": refs["final_selection"],
                       "method_decision_version": self.mem.latest_version("human/method_decision")}
        payload.update(gate_report_ref=rep_ref,
                       waived_issue_ids=[i["issue_id"] for i in report["issues"] if i["resolution"] == "waived_by_human"])
        if gate == "G1" and (summ.get("ur_limit_review") or {}).get("mode") == "tier":  # 0.7.0: trial-rule exception
            lr = summ["ur_limit_review"]
            payload["ur_limit_review"] = {"policy_id": lr["policy_id"], "status": "development_trial_candidate",
                                          "formal_urs": lr["formal_urs"], "review_decision_id": lr["review_decision_id"],
                                          "review_ref": lr["review_ref"], "issue_id": lr["issue_id"],
                                          "not_a_formal_evaluation_rule": True}
        if rules_v0108.is_v0108(self.ctx.config):  # 0.10.0: the content this approval stands on (dependency.py)
            from . import dependency
            payload["dependency_fingerprints"] = dependency.approval_fingerprints(
                self.ctx.memory.view("dependency_tracker"), gate, payload,
                layout=dependency.LAYOUT if rules_v01010.is_v01010(self.ctx.config) else None)
        pilot = None
        if self.ctx.sandbox is not None:  # 0.6.2: a sandbox pass is a pilot record, never the formal run's approval
            pilot = {"pilot_sandbox": True, "parent_run_id": self.ctx.sandbox["parent_run_id"],
                     "not_g1_approval": True, "not_formal_evaluation": True,
                     "pilot_exception_issue_ids": [i["issue_id"] for i in report["issues"]
                                                   if i["code"] == "UR_LIMIT_PILOT_EXCEPTION"]}
            payload.update(pilot)
        if self._gate_decided_by_simulation(gate, payload.get("waived_issue_ids") or []):
            # Round 6 (AUDIT 20): a gate passed on a SIMULATED development decision is labelled so in the approval itself
            payload["simulated_decision"] = True
            payload["simulated_note"] = ("SIMULATED development decision (DEVELOPMENT mode): the gate passed on a decision with a "
                                         "simulated_* role (or waivers it granted); never a person's approval")
        v = self.mem.put(f"approved/{gate}", payload)
        self.ctx.log.event("gate_pass", gate_id=gate, agent_id=self.AGENT_ID, status="pass",
                           details={"approved_ref": f"approved/{gate}@v{v}", "attempt": report["attempt"],
                                    **({"pilot_sandbox": True} if pilot else {})})
        return v

    def _gate_decided_by_simulation(self, gate: str, waived_ids) -> bool:
        """True when a decision with a simulated_* role (or a waiver it granted) stands behind this gate pass."""
        waivers = self.mem.get("workflow/waivers") or {}
        if any((waivers.get(i) or {}).get("simulated") for i in waived_ids):
            return True
        reqs = self.mem.get("human/requests") or {}
        since = None
        n = self.mem.latest_version(f"approved/{gate}") or 0
        if n:
            e = self.mem.get_entry(f"approved/{gate}", n) if hasattr(self.mem, "get_entry") else None
            since = (e or {}).get("created_at")
        for d in self.mem.get("human/decisions") or []:
            req = reqs.get(d.get("request_id")) or {}
            if req.get("gate_id", req.get("gate")) != gate:
                continue
            if since and str(d.get("decided_at") or "") <= str(since):
                continue
            if evaluation_mode.is_simulated_decision(d):
                return True
        return False

    def supersede_approvals(self, from_gate: str, reason: str, request_id: str | None = None) -> list[str]:
        """Append a 'superseded' marker as a new version of approved/<gate> for
        from_gate and every later gate that still holds a live approval. The
        approval itself stays in memory and the log (immutable versions); the
        marker and an 'approval_superseded' log event make the change auditable."""
        done = []
        for g in GATE_ORDER[GATE_ORDER.index(from_gate):]:
            entry = self.mem.get_entry(f"approved/{g}")
            if not entry or entry["payload"].get("superseded"):
                continue
            marker = {"superseded": True, "gate_id": g,
                      "superseded_ref": {"key": f"approved/{g}", "version": entry["version"]},
                      "reason": reason, "request_id": request_id, "superseded_at": now_iso()}
            v = self.mem.put(f"approved/{g}", marker)
            self.ctx.log.event("approval_superseded", gate_id=g, agent_id=self.AGENT_ID, status="superseded",
                               original_output_ref=f"approved/{g}@v{entry['version']}",
                               corrected_output_ref=f"approved/{g}@v{v}",
                               details={"reason": reason, "request_id": request_id})
            done.append(g)
        return done

    def open_adjudication_request(self, st: dict, g1_request: dict, base: dict | None = None,
                                  issues: list | None = None, recovered_from: dict | None = None) -> dict:
        """After a targeted request_revision at G1: one request listing the same open
        issues; it is answered with per-item human decisions (provide_input
        g1_adjudication). Nothing is waived or changed here.
        Engine 0.9.2: when the G1 report checked an empty (execution-failed) output, the caller passes the last
        non-empty proposal, the issues raised against it and a `recovered_from` record; the request is built on
        those, never on the empty output."""
        # governance reads references only: the proposal version the G1 report checked
        base = dict(base or self.mem.get("gate/G1/report")["input_refs"]["needs"])
        req = {"request_id": new_id("REQ-G1ADJ"), "gate_id": "G1", "gate_attempt": g1_request["gate_attempt"],
               "kind": "adjudication", "issues": issues if issues is not None else g1_request["issues"],
               "evidence_ids": g1_request.get("evidence_ids", []),
               "allowed_decisions": ["pause", "provide_input", "request_revision"],
               "required_inputs": ["g1_adjudication"], "status": "open", "created_at": now_iso(),
               "adjudication_of": g1_request["request_id"],
               "base_ref": base}
        if recovered_from:
            req["recovered_from"] = recovered_from
        errs = validate_named("human_request", req)
        if errs:
            raise ValueError(errs)
        reqs = dict(self.mem.get("human/requests") or {})
        reqs[req["request_id"]] = req
        self.mem.put("human/requests", reqs)
        st["status"] = "awaiting_human"
        st["open_requests"] = [req["request_id"]]
        self.ctx.log.event("adjudication_requested", gate_id="G1", agent_id=self.AGENT_ID, status="paused_for_human",
                           evidence_ids=req["evidence_ids"], original_output_ref=f"stage1/needs@v{base['version']}",
                           details={"request_id": req["request_id"], "adjudication_of": g1_request["request_id"],
                                    "open_issues": len(req["issues"])})
        return req

    def open_ur_removal_request(self, st: dict, from_request: dict, info: dict) -> dict:
        """RD-OD19 (0.4.3): a targeted return from G2/G3/G4 to G1. One G1 request on
        the current G1-approved stage1/needs; it is answered only with 'exclude'
        decisions (provide_input g1_adjudication). There are no G1 issues to cover;
        nothing is regenerated, waived or changed here."""
        req = {"request_id": new_id("REQ-G1RM"), "gate_id": "G1", "gate_attempt": max(1, st["gate_attempts"]["G1"]),
               "kind": "adjudication", "scope": "ur_removal", "issues": [], "evidence_ids": [],
               "allowed_decisions": ["pause", "provide_input"], "required_inputs": ["g1_adjudication"],
               "status": "open", "created_at": now_iso(), "adjudication_of": from_request["request_id"],
               "returned_from": from_request["gate_id"], "base_ref": dict(info["needs_ref"]),
               "g1_approval_ref": info["g1_approval_ref"], "removable_need_ids": list(info["approved_need_ids"]),
               "stage2_base_ref": info["stage2_base_ref"]}
        errs = validate_named("human_request", req)
        if errs:
            raise ValueError(errs)
        reqs = dict(self.mem.get("human/requests") or {})
        reqs[req["request_id"]] = req
        self.mem.put("human/requests", reqs)
        st["status"] = "awaiting_human"
        st["open_requests"] = [req["request_id"]]
        self.ctx.log.event("adjudication_requested", gate_id="G1", agent_id=self.AGENT_ID, status="paused_for_human",
                           original_output_ref=f"stage1/needs@v{req['base_ref']['version']}",
                           details={"request_id": req["request_id"], "adjudication_of": from_request["request_id"],
                                    "scope": "ur_removal", "returned_from": from_request["gate_id"],
                                    "rule": "RD-OD19-20261109", "stage2_base_ref": req["stage2_base_ref"]})
        return req

    def open_request(self, st: dict, gate: str, report: dict, retries_exhausted: bool) -> dict:
        open_issues = [i for i in report["issues"] if i["resolution"] == "open"]
        allowed = {"pause", "request_revision"}
        from . import r3_audit  # 0.21.0 (C-2b): a person confirms a downgrade with an accept that names it
        if any(i["waivable"] or i["code"] in r3_audit.PERSON_CONFIRMABLE for i in open_issues):
            allowed.add("accept")
        if any(i["requires_input"] for i in open_issues):
            allowed.add("provide_input")
        if gate in ("G1", "G2", "G3"):
            allowed.add("explicitly_not_evaluate")
        from . import r3_gov, r3_gov_flow
        gov_info = None
        if r3_gov_flow.applies(self, gate):  # engine 0.26.0 (C-8, C-11)
            if gate == "G2" and any(i["code"] in r3_gov.R08_HIGH + ("R3_ADJUDICATION_STALE",) for i in open_issues):
                allowed.add("adjudicate_conflict")
            gov_info = r3_gov_flow.request_info(self, st, gate)
        if retries_exhausted:
            for i in open_issues:
                if i["severity"] == "return":
                    i["message"] += " (agent retry limit reached)"
        kind = "method_selection" if any(i["code"] == "METHOD_SELECTION_REQUIRED" for i in open_issues) else "gate_issues"
        req = {"request_id": new_id(f"REQ-{gate}"), "gate_id": gate, "gate_attempt": report["attempt"],
               "kind": kind, "issues": open_issues,
               "evidence_ids": sorted({e for i in open_issues for e in i.get("evidence_ids", [])}),
               "allowed_decisions": sorted(allowed),
               "required_inputs": sorted({i["requires_input"] for i in open_issues if i["requires_input"]}),
               "status": "open", "created_at": now_iso()}
        if gov_info is not None:
            req["governance"] = gov_info
        errs = validate_named("human_request", req)
        if errs:
            raise ValueError(errs)
        reqs = dict(self.mem.get("human/requests") or {})
        reqs[req["request_id"]] = req
        self.mem.put("human/requests", reqs)
        st["status"] = "awaiting_human"
        st["open_requests"] = [req["request_id"]]
        self.ctx.log.event("escalate_to_human", gate_id=gate, agent_id=self.AGENT_ID, status="paused_for_human",
                           exception_type=report["decision"], evidence_ids=req["evidence_ids"],
                           original_output_ref=f"gate/{gate}/report@v{self.mem.latest_version(f'gate/{gate}/report')}",
                           details={"request_id": req["request_id"], "kind": kind,
                                    "issue_codes": sorted({i['code'] for i in open_issues})})
        return req


class MASRun:
    """Handle for one B1/B2 run directory."""

    def __init__(self, run_dir, ctx: RunContext):
        self.run_dir, self.ctx = Path(run_dir), ctx
        self.coord = Coordinator(ctx)

    @classmethod
    def create(cls, case: CaseInput, condition_id: str, backend, config: dict | None = None,
               runs_dir="runs") -> "MASRun":
        if condition_id not in ("B1", "B2"):
            raise ValueError("MASRun handles B1/B2; use baseline.run_single_llm for condition A")
        run_dir, ctx = init_run(case, condition_id, backend, config or {}, runs_dir)
        run = cls(run_dir, ctx)
        run.coord.init_state()
        return run

    @classmethod
    def open(cls, run_dir, backend=None) -> "MASRun":
        return cls(run_dir, open_context(run_dir, backend))

    def close(self) -> None:
        self.ctx.memory.close()

    # ------------------------------------------------------------- driving
    def state(self) -> dict:
        return self.coord.load()

    def _supersede_g4_safety_requests(self, st: dict) -> None:
        """Engine 0.30.0 (O-P3-02, spec 3.5): an open G4 request whose R3_SAFETY_REVIEW_BLOCK issue no longer stands
        (a valid re_review lifted the block) is withdrawn as `superseded_by_re_review` - it is neither accepted nor
        waived - and G4 is checked again at once, without any revision, budget or decision. A block that a re-review
        confirms keeps its request."""
        if not rules_r3.is_r3(self.ctx.config) or st.get("phase") != "G4" or st.get("status") != "awaiting_human":
            return
        coord = self.coord
        reqs = dict(coord.mem.get("human/requests") or {})
        opened = [r for r in reqs.values() if r["status"] in ("open", "paused") and r["gate_id"] == "G4"]
        if not opened:
            return
        from . import safety_review
        rows = {f"{r['requirement_id']}:{r['category']}": r
                for r in safety_review.states(self.ctx.memory.view("human"), "B1")}
        for req in opened:
            lifted = [(i["subject"], rows[i["subject"]]) for i in req["issues"]
                      if i["code"] == "R3_SAFETY_REVIEW_BLOCK" and i["resolution"] == "open"
                      and rows.get(i["subject"]) and rows[i["subject"]]["status"] != "block"]
            if not lifted:
                continue
            ids = sorted({r["review_id"] for _, r in lifted if r.get("review_id")})
            req["status"] = "withdrawn"
            req["withdrawn"] = {"at": now_iso(), "by": "engine", "reason": "superseded_by_re_review",
                                "engine_version": ENGINE_VERSION, "kind": "safety_re_review",
                                "superseded_by_review_ids": ids}
            reqs[req["request_id"]] = req
            coord.mem.put("human/requests", reqs)
            st["open_requests"] = [r for r in st.get("open_requests", []) if r != req["request_id"]]
            self.ctx.log.event("safety_re_review_revalidation", gate_id="G4", agent_id="coordinator",
                               status="running", details={"request_id": req["request_id"],
                                                          "reason": "safety_re_review", "review_ids": ids,
                                                          "subjects": [s for s, _ in lifted]})
            st["history"].append({"at": now_iso(), "event": "G4 request superseded by a mandatory re-review",
                                  "request_id": req["request_id"], "review_ids": ids})
        if not st["open_requests"]:
            st["status"] = "running"

    def reconcile_approvals(self, st: dict) -> list[str]:
        """An approval for the current gate or a later one cannot be current while
        the run is back at an earlier stage. Idempotent; repairs pre-0.3.0 runs."""
        phase = st["phase"]
        if phase == "completed":
            return []
        gate = GATE_OF.get(phase, phase)
        return self.coord.supersede_approvals(
            gate, reason=f"reconciliation: run is at {phase}, so approvals from {gate} onward belong to an "
                         "earlier pass (recorded before supersession markers existed, engine < 0.3.0)")

    def invalidate_stale_approvals(self, st: dict) -> list[str]:
        """Engine 0.10.0 (handbook v0.10.8, RD-V0108-20261121): cross-gate change propagation. When the content a gate
        approval stands on changed (evidence, URs, classification, k, DRs, r, SOC ratings, weights, alpha/beta, method
        decision), the approval and every later one become history only (supersession marker + log event with the
        changed artifacts and the numbers to recompute) and the run returns to that gate: the calculation is redone and
        the SAME gate re-validates. Never while a human request is open (the person's answer comes first)."""
        if not rules_v0108.is_v0108(self.ctx.config) or st["status"] not in ("running", "completed"):
            return []
        from . import dependency
        rows = dependency.gate_validity(self.ctx.memory.view("dependency_tracker"))
        gate = dependency.earliest_invalid(rows)
        if gate is None:
            return []
        row = next(r for r in rows if r["gate"] == gate)
        reason = (f"dependency changed after approval (v0.10.8 change propagation): {gate} {row['state']}; changed "
                  f"{row['changed'] or ['upstream gate']}; recompute {row['recompute'] or ['downstream']}")
        done = self.coord.supersede_approvals(gate, reason=reason)
        self.ctx.log.event("dependency_invalidated", gate_id=gate, agent_id="coordinator", status="running",
                           details={"changed": row["changed"], "recompute": row["recompute"], "superseded": done,
                                    "state": row["state"], "rule": rules_v0108.DECISION_ID,
                                    "historical_approval_kept": True})
        st.setdefault("dependency_invalidations", []).append(
            {"at": now_iso(), "gate": gate, "changed": row["changed"], "superseded": done})
        if gate == "G2" and "drs" not in row["changed"] and "upstream_urs" not in row["changed"]:
            # the DRs are unchanged (only k or r): their SOC evaluation still applies -> after the G2 re-check the run
            # resumes at G3 (recomputed, re-checked) instead of re-running the SOC agent; if stage 2 / 3 outputs change
            # meanwhile, the normal path applies
            refs = self.ctx.memory.view("human")
            st["dependency_resume"] = {"requirements_version": refs.latest_version("stage2/requirements"),
                                       "soc_version": refs.latest_version("stage3/soc")}
        st["phase"], st["status"] = gate, "running"
        st["history"].append({"at": now_iso(), "event": f"{gate} re-validation after a dependency change",
                              "changed": row["changed"]})
        return done

    def advance(self, max_steps: int = 60) -> dict:
        st = self.coord.load()
        st.setdefault("stage_progress", {})
        st.setdefault("pending_tasks", [])
        self.reconcile_approvals(st)
        self.invalidate_stale_approvals(st)
        self._supersede_g4_safety_requests(st)  # engine 0.30.0 (O-P3-02): a re-review re-checks G4
        if st["status"] in ("waiting_user_rating", "waiting_safety_review"):  # re-check after an import / a review
            st["status"] = "running"
        if st["status"] == "execution_failed":  # 0.9.2: one new try per advance(); a failure stops it again
            self.ctx.log.event("execution_retry", stage=(st.get("execution_failure") or {}).get("stage"),
                               agent_id="coordinator", status="running",
                               details={"previous": st.get("execution_failure")})
            st["status"] = "running"
        for _ in range(max_steps):
            if st["status"] in ("completed", "failed", "awaiting_human", "execution_failed", "waiting_user_rating",
                                "waiting_safety_review", "stopped"):
                break
            if st["status"] == "awaiting_agent":
                missing = [t for t in st["pending_tasks"] if not Path(t["output_path"]).exists()]
                if missing:
                    # 0.4.6: only a semantic_qc task on an empty abstain output is withdrawn; anything else waits
                    qc = QualityChecker(self.ctx)
                    why = [qc.obsolete_qc_task(t) for t in missing]
                    if not all(why):
                        break
                    for t, w in zip(missing, why):
                        self.ctx.log.event("agent_task_withdrawn", agent_id="coordinator", status="running",
                                           details={"task_id": t["task_id"], "kind": "engine",
                                                    "subject_ref": w["subject_ref"], "reason": w["reason"]})
                        st.setdefault("withdrawn_tasks", []).append(
                            {"task_id": t["task_id"], "at": now_iso(), "kind": "engine", "subject_ref": w["subject_ref"]})
                answered = [t["task_id"] for t in st["pending_tasks"] if t not in missing]
                if answered:
                    self.ctx.log.event("agent_task_answered", agent_id="coordinator", status="running",
                                       details={"tasks": answered})
                st["status"], st["pending_tasks"] = "running", []
            phase = st["phase"]
            if phase in GATE_OF:
                if self._run_stage(phase, st):
                    st["phase"] = GATE_OF[phase]
            elif phase in NEXT:
                self._run_gate(phase, st)
            elif phase == "completed":
                st["status"] = "completed"
                self.ctx.log.event("run_completed", status="completed")
            self.coord.save(st)
        return st

    def _execution_failed(self, st: dict, stage: str, attempt: int, failure: AgentExecutionFailed) -> None:
        """Engine 0.9.2: a stage-1 agent call was blocked, failed or empty. The failure is recorded and the run stops in
        'execution_failed': nothing is written to the stage output, the gate does not run on it and no human request
        is opened. The next advance() tries again with a fresh attempt number."""
        counts = st.setdefault("execution_failures", {})
        counts[stage] = counts.get(stage, 0) + 1
        st["execution_failure"] = {"stage": stage, "agent_id": failure.agent_id, "task": failure.task,
                                   "attempt": attempt, "reason": failure.reason, "provenance": failure.provenance,
                                   "input_hash": failure.input_hash, "count": counts[stage], "at": now_iso(),
                                   "targeted_revision": st.get("targeted_revision")}
        st["stage_attempts"][stage] = attempt  # a retry uses a new attempt, so a new task id
        st["status"] = "execution_failed"
        self.ctx.log.event("agent_execution_failed", stage=stage, agent_id=failure.agent_id, status="execution_failed",
                           input_hash=failure.input_hash, error=failure.reason,
                           details={"task": failure.task, "attempt": attempt, "provenance": failure.provenance,
                                    "count": counts[stage], "stage_output_written": False, "gate_run": False,
                                    "human_request_opened": False})
        st["history"].append({"at": now_iso(), "event": f"{failure.agent_id} execution failed", "stage": stage,
                              "attempt": attempt, "reason": failure.reason[:200]})

    def _await_agent(self, st: dict, pending: AgentTaskPending) -> None:
        st["status"] = "awaiting_agent"
        st["pending_tasks"] = list(pending.all_info)
        for info in pending.all_info:
            st["history"].append({"at": now_iso(), "event": f"awaiting {info['subagent']}", "task_id": info["task_id"]})

    def _await_user_rating(self, st: dict, waiting) -> None:
        """Engine 0.16.0 (R3 B4, R09): Step 5 / Step 10 values are missing. WAITING_USER_RATING is not a revision, not
        a technical retry and not a MAS human review: no request is opened and no counter moves."""
        info = dict(waiting.info)
        st["status"] = "waiting_user_rating"
        prev = st.get("waiting_user_rating") or {}
        st["waiting_user_rating"] = info
        if (prev.get("step"), prev.get("exchange_id")) != (info.get("step"), info.get("exchange_id")):
            self.ctx.log.event("waiting_user_rating", agent_id="coordinator", status="waiting_user_rating",
                               details=info)
            st["history"].append({"at": now_iso(), "event": f"waiting for user consensus (step {info.get('step')})",
                                  "exchange_id": info.get("exchange_id")})

    def _run_stage(self, stage: str, st: dict) -> bool:
        """Runs the stage's agents in order; resumable when a Claude Code subagent
        task is pending. Returns True when the stage is complete."""
        attempt = st["stage_attempts"][stage] + 1
        notes = st["revision_notes"].get(stage, [])
        done = st["stage_progress"].setdefault(stage, [])
        if not done:
            self.ctx.log.event("stage_started", stage=stage, status="running",
                               details={"attempt": attempt, "revision_notes": notes, "smpf_steps": SMPF_STEPS[stage]})
        agents = {"stage1": [ContextAnalyst, NeedStructurer], "stage2": [QFDTranslator],
                  "stage3": [SOCEvaluator], "stage4": []}[stage]  # stage4: prioritizer runs inside every G4 check
        v0107 = rules_v0107.is_v0107(self.ctx.config)
        r3 = rules_r3.is_r3(self.ctx.config)
        if stage == "stage2" and v0107:  # 0.6.0 v0.10.7 G2-01: the need structurer proposes k, the translator DRs
            agents = [ImportanceAssessor, QFDTranslator]
        if r3 and stage in ("stage2", "stage3"):  # engine 0.16.0 (R3 B4, R09): no AI k or SOC candidates
            from . import consensus
            v = self.ctx.memory.view("deterministic_calculator")
            if stage == "stage2":  # A3: the Step-5 list goes out now; DRs and relations form while users rate
                consensus.ensure_export(self.ctx, self.run_dir, 5, consensus.step_items(5, approved_needs(v)), now_iso())
                agents = [QFDTranslator]
            else:
                try:
                    consensus.soc_stage(self.ctx, self.run_dir, approved_needs(v), approved_requirements(v)[0],
                                        now_iso())
                except consensus.ConsensusWaiting as waiting:
                    self._await_user_rating(st, waiting)
                    return False
                st.pop("waiting_user_rating", None)
                agents = []
        tr = st.get("targeted_revision") or {}
        targeted = tr if tr and tr.get("stage", "stage1") == stage else {}
        only = (st.get("retry_agents") or {}).get(stage)
        if only and not tr:  # ENG-RC-RETRY-20261123: a G1 return that does not concern the context analysis
            agents = [c for c in agents if c.AGENT_ID in only]
        if targeted:  # 05/02 step 5: only the responsible agent re-works the decided items
            agents = [NeedStructurer] if stage == "stage1" else [QFDTranslator]
        # v0.10.7 stage 2: the k assessment and the DR translation are independent; both packets go out together
        parallel = stage == "stage2" and v0107 and not targeted
        waiting = []
        for cls in agents:
            if cls.AGENT_ID in done:
                continue
            try:
                if targeted and stage == "stage2" and targeted.get("source") == "ur_removal":
                    cls(self.ctx).run_ur_removal(attempt, notes, targeted)  # RD-OD19a: no translate_qfd
                elif targeted and stage == "stage2":
                    cls(self.ctx).run_targeted(attempt, notes, targeted["revision_version"])
                elif targeted:
                    cls(self.ctx).run_targeted(attempt, notes, targeted["adjudication_version"])
                elif cls is NeedStructurer and NeedStructurer.v2_decision_inputs(self.ctx):  # engine 0.27.0 (C4)
                    cls(self.ctx).run(attempt, notes, scope=(st.get("r3_scope") or {}).get(stage),
                                      gov_inputs=NeedStructurer.v2_decision_inputs(self.ctx))
                elif cls is QFDTranslator and QFDTranslator.gov_inputs(self.ctx):  # engine 0.26.0 (C-9, C-11)
                    cls(self.ctx).run(attempt, notes, scope=(st.get("r3_scope") or {}).get(stage),
                                      gov_inputs=QFDTranslator.gov_inputs(self.ctx))
                elif cls in (NeedStructurer, QFDTranslator) and (st.get("r3_scope") or {}).get(stage):
                    cls(self.ctx).run(attempt, notes, scope=st["r3_scope"][stage])  # engine 0.18.0 (R3 B6, R04)
                else:
                    cls(self.ctx).run(attempt, notes)
            except AgentTaskPending as pending:
                if parallel:
                    waiting.append(pending)
                    continue
                self._await_agent(st, pending)
                return False
            except AgentExecutionFailed as failure:  # 0.9.2: no output written, no gate, no human request
                self._execution_failed(st, stage, attempt, failure)
                return False
            done.append(cls.AGENT_ID)
            if cls is ContextAnalyst and stage == "stage1" and only and not tr and NeedStructurer not in agents:
                impact = self._context_downstream_impact(attempt)
                if impact and impact["material"]:  # engine 0.44.0: the need structurer re-runs only when it is materially affected
                    agents.append(NeedStructurer)
                    only.append(NeedStructurer.AGENT_ID)  # kept in the run state, so a resume after the task packet still runs it
                    notes = list(notes) + [
                        "[engine] the context analysis was revised; downstream effect (structural, no wording read): "
                        + "; ".join(sorted({r["reason"] + (":" + str(r.get("context_id") or r.get("evidence_id") or "")
                                                          if (r.get("context_id") or r.get("evidence_id")) else "")
                                            for r in impact["reasons"]}))]
                    st["revision_notes"][stage] = notes  # persisted with the retry list: a resume reads the same notes
        if waiting:
            self._await_agent(st, AgentTaskPending.combine(waiting))
            return False
        from . import r3_b1_general
        if stage == "stage1" and only and list(only) == [ContextAnalyst.AGENT_ID] and not tr \
                and NeedStructurer.AGENT_ID not in done \
                and r3_b1_general.rollback_enabled(self.ctx.config) and self.ctx.config.get("semantic_qc"):
            # engine 0.44.0 (B1-GEN7): only the context analysis was re-executed; the needs are unchanged, so the independent
            # QC is asked to inspect the revised context output (a new full review of this version) before G1 decides again
            if QualityChecker(self.ctx).mem.get_entry("stage1/needs") is not None:
                QualityChecker(self.ctx).request_semantic_retry(
                    "G1", "B1-GEN7 context rollback: the context analysis was re-executed; the independent QC inspects it")
                self.ctx.log.event("context_rollback_qc_requested", gate_id="G1", agent_id="coordinator", status="running",
                                   details={"rule": "B1-GEN7", "stage_attempt": attempt, "needs_unchanged": True})
        st["stage_attempts"][stage] = attempt
        st.pop("execution_failure", None)
        st["revision_notes"].pop(stage, None)
        (st.get("retry_agents") or {}).pop(stage, None)
        (st.get("r3_scope") or {}).pop(stage, None)
        st["stage_progress"][stage] = []
        st["history"].append({"at": now_iso(), "event": f"{stage} run", "attempt": attempt})
        return True

    def _context_downstream_impact(self, attempt: int) -> dict | None:
        """Engine 0.44.0 (researcher decision 2026-12-17): after a controlled context-analysis re-execution, decide - from ids and
        structure only, without an LLM - whether the current needs are materially affected (r3_idstab.context_impact). The
        decision is logged either way. None when the rollback rule is off or there is no earlier context version."""
        from . import r3_b1_general, r3_idstab
        if not r3_b1_general.rollback_enabled(self.ctx.config):
            return None
        mem = QualityChecker(self.ctx).mem
        latest = mem.latest_version("stage1/context_analysis") or 0
        if latest < 2:
            return None
        prev, new = mem.get("stage1/context_analysis", latest - 1), mem.get("stage1/context_analysis", latest)
        needs = (mem.get("stage1/needs") or {}).get("needs") or []
        impact = r3_idstab.context_impact(prev, new, needs, mem.get("input/evidence") or [])
        self.ctx.log.event("context_downstream_impact", stage="stage1", agent_id="coordinator", status="re-execute"
                           if impact["material"] else "unchanged",
                           details={"rule": "B1-GEN7", "attempt": attempt, "from_version": latest - 1, "to_version": latest,
                                    "needs_materially_affected": impact["material"], "reasons": impact["reasons"],
                                    "reworded_contexts": impact["reworded_contexts"],
                                    "relied_contexts": impact["relied_contexts"],
                                    "need_structurer_re_executed": impact["material"],
                                    "basis": "structural: evidence mapping, exclusion, conflict / gap and status changes of the "
                                             "contexts the needs rely on; wording is judged by the independent QC"})
        return impact

    @staticmethod
    def _retry_agent_plan(gate: str, report: dict, config: dict | None = None) -> list | None:
        """ENG-RC-RETRY-20261123 (R2 pilot root cause). A G1 return used to re-run both stage-1 agents. When no open
        return-severity issue concerns the context analysis (its issues carry the subject stage1/context_analysis)
        only the need structurer is re-dispatched: a context analysis that already passes is not re-sampled (its
        third R2 run added a new fabricated quotation that blocked G1). None = re-run everything (the old rule).
        The coordinator decides from the Gate report only; no domain content is read or changed."""
        if gate != "G1":
            return None
        open_return = [i for i in report["issues"] if i["severity"] == "return" and i["resolution"] == "open"]
        from . import r3_b1_general
        if open_return and config is not None and r3_b1_general.rollback_enabled(config):
            # engine 0.44.0 (B1-GEN7): a controlled rollback - an issue that originates in the context analysis (a conflict the
            # context analyst reported, an issue on stage1/context_analysis) re-executes only that agent; the need structurer
            # is re-run only for the needs' own issues. Both ids stay in the plan order of the stage.
            ctx = [i for i in open_return if i["subject"] == "stage1/context_analysis"
                   or (i.get("code") == r3_b1_general.CONFLICT_CODE and i["subject"] == "context_analyst")]
            rest = [i for i in open_return if i not in ctx]
            if ctx:
                return [ContextAnalyst.AGENT_ID] + ([NeedStructurer.AGENT_ID] if rest else [])
            return [NeedStructurer.AGENT_ID]
        if not open_return or any(i["subject"] == "stage1/context_analysis" for i in open_return):
            return None
        return [NeedStructurer.AGENT_ID]

    @staticmethod
    def _returns_without_qc(qc, gate: str) -> bool:
        """True when the deterministic check will return a non-empty output to its domain agent anyway (P2a).
        An empty output still goes through semantic_review: it sends no packet and writes the engine's own
        'nothing to review' record (0.4.6)."""
        entry = qc.mem.get_entry(QualityChecker.SEMANTIC_KEYS[gate])
        if entry is None or empty_stage_output(entry["payload"]):
            return False
        return qc.probe(gate)["decision"] == "return_to_domain_agent"

    @staticmethod
    def _final_qc_pending(st: dict, qc, gate: str) -> bool:
        """Engine 0.42.0 (BUD1): the revision of this gate stopped on the current version, which has no completed semantic
        review yet; the review runs once before the gate decides again (it never starts a revision)."""
        from . import r3_stage_budget
        entry = qc.mem.get_entry(QualityChecker.SEMANTIC_KEYS[gate])
        return bool(entry) and r3_stage_budget.final_qc_key(gate, entry.get("version")) in \
            (st.get(r3_stage_budget.FINAL_QC_KEY) or {})

    def _request_final_qc(self, st: dict, need: dict, reasons: list) -> None:
        """Engine 0.42.0 (BUD1): record and start the one final review of the last version of a stage."""
        from . import r3_stage_budget
        st.setdefault(r3_stage_budget.FINAL_QC_KEY, {})[need["key"]] = {"requested_at": now_iso(),
                                                                         "stop_reasons": list(reasons)[:6]}
        st["phase"] = need["gate"]
        self.ctx.log.event("final_qc_requested", gate_id=need["gate"], agent_id="coordinator", status="running",
                           details={"version": need["version"], "stop_reasons": list(reasons)[:6],
                                    "rule": "BUD1: the last version of a stage always gets its quality check; the check "
                                            "never counts as, nor starts, a content revision round"})

    def _run_gate(self, gate: str, st: dict) -> None:
        qc = QualityChecker(self.ctx)
        if gate == "G2" and rules_r3.is_r3(self.ctx.config):  # engine 0.16.0 (R3 B4): Step 8 waits for consensus k
            from . import consensus
            try:
                consensus.k_ready(self.ctx, self.run_dir, approved_needs(self.ctx.memory.view("deterministic_calculator")),
                                  now_iso())
            except consensus.ConsensusWaiting as waiting:
                self._await_user_rating(st, waiting)
                return
            st.pop("waiting_user_rating", None)
        if gate == "G4" and rules_r3.is_r3(self.ctx.config):
            # engine 0.18.0 (R3 B6, A6); 0.36.0 RESEARCH-OUTPUT RULE (researcher direction 2026-12-15): the shared
            # mandatory safety review is recorded, never waited for; G4 lists the open items as info findings
            st.pop("waiting_safety_review", None)
        if gate == "G2":
            run_stage2_calc(self.ctx)
        elif gate == "G3":
            run_stage3_calc(self.ctx)
        if gate in QualityChecker.SEMANTIC_KEYS and self.ctx.config.get("semantic_qc") \
                and (not self._returns_without_qc(qc, gate) or qc.v2_declines_pending(gate)
                     or qc.p4_judgement_pending(gate)  # ENG-S2-01: only with r3_revision_log RLOG1
                     or self._final_qc_pending(st, qc, gate)):  # engine 0.42.0 (BUD1): the last version is always reviewed
            # engine 0.27.0 (v2): a researcher's scope decline waits for the independent QC revalidation, so the QC
            # runs even when the deterministic check would return the output (the budget may forbid that return)
            # an output the deterministic check returns to its domain agent cannot pass this attempt; its
            # semantic review would be spent on a version that is replaced (the corrected version is reviewed)
            try:
                qc.semantic_review(gate)
            except AgentTaskPending as pending:
                self._await_agent(st, pending)
                return
        st["gate_attempts"][gate] += 1
        attempt = st["gate_attempts"][gate]
        if attempt > 1:
            self.ctx.log.event("gate_revalidation", gate_id=gate, agent_id="coordinator", status="running",
                               details={"attempt": attempt, "smpf_steps": SMPF_STEPS[gate]})
        if gate == "G1":
            report = qc.check_g1(attempt)
        elif gate == "G2":
            report = qc.check_g2(attempt)
        elif gate == "G3":
            report = qc.check_g3(attempt)
        else:
            pr = Prioritizer(self.ctx).run()
            if pr.get("status") == "ok":
                run_stage4_checks(self.ctx)  # 0.10.0 (v0.10.8): independent verification + robustness, descriptive
            report = qc.check_g4(attempt, pr)
        st["history"].append({"at": now_iso(), "event": f"{gate} check", "attempt": attempt,
                              "decision": report["decision"]})
        from . import r3_gov_flow
        if r3_gov_flow.applies(self, gate):  # engine 0.26.0 (C-8): the gate's version history
            r3_gov_flow.record_check(self, st, gate, report, qc)
        from . import r3_b1_general
        if r3_b1_general.applies(self, gate):  # engine 0.38.0 (B1-GEN1): general findings are revised, else carried forward
            report = r3_b1_general.route(self, st, gate, report, qc)
        decision = report["decision"]
        if decision not in ("pass", "return_to_domain_agent") and gate in QualityChecker.SEMANTIC_KEYS:
            # engine 0.42.0 (BUD1): the gate would now ask a person (or stop) on a version whose required semantic review
            # was skipped (the deterministic check had returned it earlier, or the stalled concerns turned the return into a
            # block): the last version of a stage is reviewed once first. It never starts a revision.
            from . import r3_stage_budget
            need = r3_stage_budget.final_qc_needed(self, st, gate, qc)
            if need:
                self._request_final_qc(st, need, [f"BUD1: {gate} decision {decision} on a version without a completed review"])
                return
        self._l1_audit(qc, gate, st, report)
        if decision == "pass":
            tr = st.get("targeted_revision") or {}
            if gate in ("G1", "G2") and tr.get("stage", "stage1") == STAGE_OF[gate]:
                st.pop("targeted_revision", None)
            self.coord.promote(gate, report)
            if gate == "G1" and tr.get("ur_removal") and tr.get("stage", "stage1") == "stage1":
                self._start_stage2_carry_over(st, tr)
            st["phase"] = NEXT[gate]
            if (st.get("rollback") or {}).get("active"):  # engine 0.45.0 (GOV-05): a localized rollback re-passes its gates
                from . import r3_rollback
                r3_rollback.on_gate_passed(self, st, gate)
            if gate == "G2" and st.get("dependency_resume"):  # 0.10.0: k / r changed, DRs and SOC unchanged
                ret = st.pop("dependency_resume")
                refs = self.ctx.memory.view("human")
                if ret.get("requirements_version") == refs.latest_version("stage2/requirements") \
                        and ret.get("soc_version") is not None \
                        and ret.get("soc_version") == refs.latest_version("stage3/soc"):
                    st["phase"] = "G3"
                    self.ctx.log.event("dependency_resume_g3", gate_id="G2", agent_id="coordinator", status="running",
                                       details={"stage3_rerun": False, "reason": "DRs unchanged; SOC re-checked at G3"})
            if gate == "G2" and st.get("g3_exclusion_return"):
                ret = st.pop("g3_exclusion_return")
                refs = self.ctx.memory.view("human")
                if ret.get("requirements_version") == refs.latest_version("stage2/requirements") \
                        and ret.get("soc_version") == refs.latest_version("stage3/soc"):
                    st["phase"] = "G3"  # RD-G3EXCL-20261113: the SOC output is unchanged; re-check it at G3 only
                    self.ctx.log.event("g3_exclusion_resume_g3", gate_id="G2", agent_id="coordinator", status="running",
                                       details={"excluded_requirement_ids": ret["excluded"], "stage3_rerun": False})
                else:  # DR wording changed meanwhile: the normal path (Stage 3 re-runs) applies
                    self.ctx.log.event("g3_exclusion_resume_skipped", gate_id="G2", agent_id="coordinator",
                                       status="running", details={"reason": "stage2/stage3 output changed since the return"})
            if gate == "G4":
                st["phase"] = "completed"
            return
        if decision == "return_to_domain_agent" and rules_r3.is_r3(self.ctx.config) and gate in ("G1", "G2"):
            # engine 0.18.0 (R3 B6, D04 / R04): no fixed number of returns; stop on stagnation, a cycle or the
            # development cap, otherwise return again with the scope the engine binds
            if self._r3_return(gate, st, report, qc):
                return
            self.coord.open_request(st, gate, report, retries_exhausted=True)
            return
        if decision == "return_to_domain_agent":
            from . import r3_gov_flow, r3_stage_budget
            bud = r3_stage_budget.applies(self, gate)  # engine 0.42.0 (BUD1): G3 2 rounds, G4 none, counted in the run
            limit = r3_stage_budget.cap_of(self.ctx.config, gate) if bud else int(self.ctx.config.get("max_domain_retries", 2))
            if bud:
                if r3_gov_flow.run_total(st) >= r3_stage_budget.RUN_CAP:
                    limit = 0  # never above the run limit
            if st["domain_retries"][gate] < limit:
                st["domain_retries"][gate] += 1
                if bud:
                    r3_stage_budget.note_return(st, gate)
                st["revision_notes"][STAGE_OF[gate]] = [f"{i['code']} {i['subject']}: {i['message']}"
                                                        for i in report["issues"]
                                                        if i["severity"] == "return" and i["resolution"] == "open"]
                st["phase"] = STAGE_OF[gate]
                plan = self._retry_agent_plan(gate, report, self.ctx.config)
                retry = st.setdefault("retry_agents", {})
                if plan:
                    retry[STAGE_OF[gate]] = plan
                else:
                    retry.pop(STAGE_OF[gate], None)
                self._l1_note_return(qc, gate, st, report)
                self.ctx.log.event("return_to_domain_agent", gate_id=gate, agent_id="coordinator",
                                   status="return_to_domain_agent",
                                   details={"retry": st["domain_retries"][gate],
                                            "notes": st["revision_notes"][STAGE_OF[gate]],
                                            **({"rerun_agents": plan} if plan else {})})
                return
            if bud:
                need = r3_stage_budget.final_qc_needed(self, st, gate, qc)
                if need:  # the last version of the stage is reviewed before the gate decides again
                    self._request_final_qc(st, need, [f"BUD1: {gate} revision allowance used "
                                                      f"({st['domain_retries'][gate]}/{limit})"])
                    return
            self.coord.open_request(st, gate, report, retries_exhausted=True)
            return
        if self._auto_retry_semantic_qc(qc, gate, st, report):
            return
        self.coord.open_request(st, gate, report, retries_exhausted=False)

    def _r3_return(self, gate: str, st: dict, report: dict, qc) -> bool:
        """R3 (engine 0.18.0): D04 decides whether the gate returns the output to its agent again. True = returned
        (with a revision scope, R04); False = D04 stopped the automatic revision and governance escalates to a person."""
        from . import r3_b1_general, r3_gov_flow, r3_lifecycle
        stage = STAGE_OF[gate]
        key = r3_lifecycle.STAGE_KEYS[stage]
        entry = qc.mem.get_entry(key)
        env, ver = (entry or {}).get("payload") or {}, (entry or {}).get("version")
        ret = [i for i in report["issues"] if i["severity"] == "return" and i["resolution"] == "open"]
        if r3_gov_flow.applies(self, gate):  # engine 0.26.0 (C-8): budgets, S1 / S2 / S3, T03 instead of D04 v0
            ok, info = r3_gov_flow.auto_return(self, st, gate, report, ret)
            self.ctx.log.event("d04_round", gate_id=gate, agent_id="coordinator",
                               status="continue" if ok else "stop", details={"version": ver, **info,
                                                                             "rule": "D04 v1 (C-8)"})
            if not ok:
                from . import r3_stage_budget  # engine 0.42.0 (BUD1): review the last version first, then decide again
                need = r3_stage_budget.final_qc_needed(self, st, gate, qc)
                if need:
                    self._request_final_qc(st, need, info["reasons"])
                    return True
                for i in ret:
                    i["message"] += f" (C-8 stop: {'; '.join(info['reasons'])[:300]})"
                st.setdefault("d04_stops", []).append({"gate": gate, "at": now_iso(), "decision": "v1_stop",
                                                       "reasons": info["reasons"]})
                return False
            scope = r3_lifecycle.return_scope(stage, env, ver, ret, self.ctx.config, qc.mem.get,
                                              open_issues=[i for i in report["issues"] if i["resolution"] == "open"])
            scope = r3_gov_flow.unlock_scope(scope, report, stage, env)
            st.setdefault("r3_scope", {})[stage] = scope
            st["domain_retries"][gate] += 1
            st["revision_notes"][stage] = [f"{i['code']} {i['subject']}: {i['message']}" for i in ret]
            st["phase"] = stage
            plan = self._retry_agent_plan(gate, report, self.ctx.config)
            retry = st.setdefault("retry_agents", {})
            if plan:
                retry[stage] = plan
            else:
                retry.pop(stage, None)
            self._l1_note_return(qc, gate, st, report)
            self.ctx.log.event("return_to_domain_agent", gate_id=gate, agent_id="coordinator",
                               status="return_to_domain_agent",
                               details={"retry": st["domain_retries"][gate], "notes": st["revision_notes"][stage],
                                        "revision_scope": {k: scope.get(k) for k in ("allowed_items", "dependent_items",
                                                                                      "issue_keys", "locked_items")},
                                        **r3_lifecycle.scope_log(scope),
                                        **({"rerun_agents": plan} if plan and r3_b1_general.rollback_enabled(self.ctx.config)
                                           else {}),  # engine 0.44.0 (B1-GEN7): which agents the controlled rollback re-runs
                                        "rule": "D04 v1 continue / R04 scope (C-8, C-9 lock)"})
            return True
        hist = st.setdefault("d04", {}).setdefault(gate, [])
        hist.append({"round": len(hist), "version": ver, "content_sha": r3_lifecycle.content_sha(env),
                     "open": sorted({r3_lifecycle.issue_key(stage, i) for i in ret}),
                     "subjects": {r3_lifecycle.issue_key(stage, i): r3_lifecycle.subject_hash(stage, i["subject"], env)
                                  for i in ret}})
        dec = r3_lifecycle.d04(hist, self.ctx.config)
        self.ctx.log.event("d04_round", gate_id=gate, agent_id="coordinator", status=dec["decision"],
                           details={"round": hist[-1]["round"], "version": ver, "open": hist[-1]["open"][:40],
                                    "reason": dec["reason"]})
        if dec["decision"] in r3_lifecycle.STOP_OF:
            for i in ret:  # governance judges; a person decides (D04 T02 / T03 for B1)
                i["message"] += f" (D04 {dec['decision']}: {dec['reason']})"
            st["d04"][gate] = []  # a later automatic revision starts a new history after the person's decision
            st.setdefault("d04_stops", []).append({"gate": gate, "at": now_iso(), **dec})
            return False
        # engine 0.20.5 (R3 C): after an out-of-scope finding the next round stays bound to the adopted base
        scope = r3_lifecycle.return_scope(stage, env, ver, ret, self.ctx.config, qc.mem.get,
                                          open_issues=[i for i in report["issues"] if i["resolution"] == "open"])
        st.setdefault("r3_scope", {})[stage] = scope
        st["domain_retries"][gate] += 1
        st["revision_notes"][stage] = [f"{i['code']} {i['subject']}: {i['message']}" for i in ret]
        st["phase"] = stage
        plan = self._retry_agent_plan(gate, report, self.ctx.config)
        retry = st.setdefault("retry_agents", {})
        if plan:
            retry[stage] = plan
        else:
            retry.pop(stage, None)
        self._l1_note_return(qc, gate, st, report)
        self.ctx.log.event("return_to_domain_agent", gate_id=gate, agent_id="coordinator",
                           status="return_to_domain_agent",
                           details={"retry": st["domain_retries"][gate], "notes": st["revision_notes"][stage],
                                    "revision_scope": {k: scope[k] for k in ("allowed_items", "dependent_items",
                                                                              "issue_keys")},
                                    **r3_lifecycle.scope_log(scope),
                                    "rule": "D04 continue / R04 scope", **({"rerun_agents": plan} if plan else {})})
        return True

    def _l1_note_return(self, qc, gate: str, st: dict, report: dict) -> None:
        """P2c: remember the output version and the returning issues of a return-to-domain-agent retry so the
        next check can record a before/after audit (record only; no effect on any decision)."""
        entry = qc.mem.get_entry(QualityChecker.SEMANTIC_KEYS[gate]) if gate in QualityChecker.SEMANTIC_KEYS else None
        if entry is None:
            return
        st.setdefault("l1_pending", {})[gate] = {
            "before": {"key": QualityChecker.SEMANTIC_KEYS[gate], "version": entry["version"]},
            "issues": [{k: i[k] for k in ("issue_id", "code", "subject")} for i in report["issues"]
                       if i["severity"] == "return" and i["resolution"] == "open"]}

    def _l1_audit(self, qc, gate: str, st: dict, report: dict) -> None:
        pend = (st.get("l1_pending") or {}).pop(gate, None)
        if not pend or gate not in QualityChecker.SEMANTIC_KEYS:
            return
        from . import l1_audit
        after = qc.mem.get_entry(QualityChecker.SEMANTIC_KEYS[gate])
        before = qc.mem.get(pend["before"]["key"], pend["before"]["version"])
        if after is None or before is None:
            return
        tries = st.setdefault("l1_tries", {}).setdefault(gate, {})
        rec = l1_audit.audit(before, after["payload"], pend["issues"], report["issues"], previous_tries=tries)
        st["l1_tries"][gate] = rec["tries"]
        self.ctx.log.event("l1_correction_audit", gate_id=gate, agent_id="coordinator", status="running",
                           details={"before_ref": pend["before"], "after_ref": {"key": pend["before"]["key"],
                                                                               "version": after["version"]},
                                    **{k: rec[k] for k in ("diff", "named_items", "outside_issue_scope",
                                                           "persisting", "resolved", "tries", "decides_nothing")}})

    def _auto_retry_semantic_qc(self, qc, gate: str, st: dict, report: dict) -> bool:
        """Engine-run `retry-semantic-qc` (HIL-reduction P2b). Only when the sole open issue of the gate is
        SEMANTIC_QC_NOT_PERFORMED because a review that was sent did not complete (not_performed / incomplete;
        never the engine's own 'nothing to review' record). It waives nothing and skips nothing: the same gate is
        checked again after a new review; after `semantic_qc_auto_retries` (config, 0 = off, max 2) tries for the
        same output version the normal human request opens. Every try is logged."""
        limit = min(2, int(self.ctx.config.get("semantic_qc_auto_retries", 0) or 0))
        if limit <= 0 or report["decision"] != "escalate_to_human" or gate not in QualityChecker.SEMANTIC_KEYS:
            return False
        open_ = [i for i in report["issues"] if i["resolution"] == "open"]
        if not open_ or {i["code"] for i in open_} != {"SEMANTIC_QC_NOT_PERFORMED"}:
            return False
        rec = qc.mem.get(f"gate/{gate}/semantic_qc") or {}
        if rec.get("status") not in ("not_performed", "incomplete") or rec.get("trigger") == "empty_stage_output" \
                or rec.get("provenance") in ("engine", "blocked"):  # blocked = authorization/PII guard: a person decides
            return False
        ref = rec.get("subject_ref") or {}
        counter = st.setdefault("qc_auto_retries", {})
        ck = f"{gate}:{ref.get('key')}@v{ref.get('version')}"
        if counter.get(ck, 0) >= limit:
            return False
        counter[ck] = counter.get(ck, 0) + 1
        reason = (f"engine auto-retry {counter[ck]}/{limit}: semantic QC {rec.get('status')} "
                  f"({(rec.get('note') or '')[:200]})")
        qc.request_semantic_retry(gate, reason)
        self.ctx.log.event("semantic_qc_auto_retry", gate_id=gate, agent_id="coordinator", status="running",
                           details={"try": counter[ck], "max": limit, "subject": ck,
                                    "previous_status": rec.get("status"), "waives": False})
        st["history"].append({"at": now_iso(), "event": f"semantic QC auto-retry {counter[ck]} at {gate}"})
        st["phase"] = gate
        return True

    def _start_stage2_carry_over(self, st: dict, tr: dict) -> None:
        """RD-OD19a (0.4.3): G1 was re-approved after a UR-removal return. When a
        Stage-2 proposal existed before the return, Stage 2 does not run translate_qfd:
        the QFD translator only drops the relation columns of the URs that left the
        approved set. Otherwise Stage 2 runs in full (existing behaviour)."""
        rm, mem = tr["ur_removal"], self.coord.mem
        old = mem.get("approved/G1", rm["g1_approval_ref"]["version"]) or {}
        new = current_approval(mem, "G1") or {}
        removed = sorted(set(old.get("approved_need_ids", [])) - set(new.get("approved_need_ids", [])))
        added = sorted(set(new.get("approved_need_ids", [])) - set(old.get("approved_need_ids", [])))
        base = rm.get("stage2_base_ref")
        why = ("no Stage-2 proposal existed before the return" if not base else
               f"G1 re-approval added {added}" if added else "no UR left the approved set" if not removed else None)
        if why:
            self.ctx.log.event("stage2_carry_over_not_applicable", gate_id="G1", agent_id="coordinator",
                               status="running", details={"reason": why, "request_id": rm["request_id"],
                                                          "next": "full Stage 2 (translate_qfd)"})
            return
        st["targeted_revision"] = {"stage": "stage2", "source": "ur_removal", "base_ref": base,
                                   "adjudication_ref": {"key": "human/G1/adjudication",
                                                        "version": tr["adjudication_version"]},
                                   "removed_need_ids": removed, "request_id": rm["request_id"],
                                   "returned_from": rm["returned_from"]}
        st["revision_notes"]["stage2"] = [f"UR removal at G1 (RD-OD19a-20261109): drop the relation columns of "
                                          f"{', '.join(removed)}; keep every DR and everything else"]
        st["domain_retries"]["G2"] = 0
        self.ctx.log.event("targeted_revision_requested", gate_id="G2", agent_id="coordinator", status="running",
                           original_output_ref=f"{base['key']}@v{base['version']}",
                           details={"source": "ur_removal", "removed_need_ids": removed, "agent": "qfd_translator",
                                    "adjudication_ref": f"human/G1/adjudication@v{tr['adjudication_version']}",
                                    "kept": "every DR, every other relation cell, roof item, tag and conflict"})
        st["history"].append({"at": now_iso(), "event": "G1 re-approved after UR removal -> Stage 2 column drop",
                              "request_id": rm["request_id"]})

    # ------------------------------------------------------------- human review
    def requests(self, only_open: bool = True) -> list[dict]:
        reqs = (self.ctx.memory.get("human", self.ctx.case_id, "human/requests") or {}).values()
        return [r for r in reqs if not only_open or r["status"] in ("open", "paused")]

    def _with_provenance(self, dec: dict) -> dict:
        """Every decision states who recorded it and from what instruction (0.3.0).
        A decision that Claude Code records on a person's behalf must quote that
        person's instruction; its SHA-256 goes into the hash-chained log."""
        ch = dec.get("channel")
        if ch not in CHANNEL_RECORDERS:
            raise DecisionError(f"decision needs a channel, one of {sorted(CHANNEL_RECORDERS)}")
        prov = dict(dec.get("provenance") or {})
        expected = CHANNEL_RECORDERS[ch]
        if prov.setdefault("recorded_by", expected) != expected:
            raise DecisionError(f"channel '{ch}' is recorded_by '{expected}', not '{prov['recorded_by']}'")
        prov.setdefault("instruction_source", {"ui": "ui_form", "cli": "terminal", "synthetic_script": "script",
                                               "test": "test"}.get(ch))
        if ch == "claude_code_transcription":
            text = (prov.get("instruction_text") or "").strip()
            if not text:
                raise DecisionError("a decision recorded by Claude Code must quote the person's instruction "
                                    "(provenance.instruction_text)")
            if prov.get("instruction_source") not in ("chat_message", "ask_user_question"):
                raise DecisionError("provenance.instruction_source must be chat_message or ask_user_question")
            prov["instruction_sha256"] = sha256_text(text)
        meta = self.coord.mem.get("input/case_meta") or {}
        if rules_r3.declared_formal(self.ctx.config) and (dec.get("reviewer_role") == "synthetic_test_reviewer" or
                                                          dec.get("channel") == "synthetic_script"):
            # engine 0.25.2 (RD-R3-SIMSHEET2-20261201 P4-2): not left to the case label alone
            raise DecisionError("a declared FORMAL run refuses synthetic_test_reviewer / synthetic_script decisions "
                                "whatever the case label: a formal gate needs a person's decision")
        if dec.get("reviewer_role") == "synthetic_test_reviewer":
            if meta.get("case_type") != "synthetic":
                raise DecisionError("synthetic_test_reviewer decisions are only allowed on synthetic cases")
            prov["research_status"] = "synthetic_test_only: not a research approval"
        if evaluation_mode.is_simulated_decision(dec):
            # engine 0.11.0 (v0.10.9-dev): a SIMULATED development decision (reviewer_role 'simulated_*') tests the
            # human-review workflow; it is never a person's decision and is refused outside DEVELOPMENT mode
            if not evaluation_mode.is_development(self.ctx.config, self.ctx.sandbox is not None):
                raise DecisionError("a simulated decision (reviewer_role simulated_*) is accepted only in DEVELOPMENT "
                                    "mode; a FORMAL run needs the actual required approvals")
            prov["research_status"] = ("SIMULATED development decision (DEVELOPMENT mode): tests the review workflow; "
                                       "never a person's decision or approval")
        prov["engine_version"] = ENGINE_VERSION
        dec["provenance"] = prov
        return dec

    def submit_decision(self, decision: dict) -> dict:
        dec = dict(decision)
        dec.setdefault("decided_at", now_iso())
        dec = self._with_provenance(dec)
        errs = validate_named("human_decision", dec)
        if errs:
            raise DecisionError(f"decision invalid: {errs}")
        coord, human = self.coord, self.ctx.memory.view("human")
        reqs = dict(coord.mem.get("human/requests") or {})
        req = reqs.get(dec["request_id"])
        if req is None or req["status"] not in ("open", "paused"):
            raise DecisionError(f"request {dec['request_id']} is not open")
        gate = req["gate_id"]
        frozen = sorted(set(dec.get("payload") or {}) & set(FROZEN_INPUTS))
        if self.ctx.config.get("formal_evaluation") and dec["decision"] == "provide_input" and frozen:
            raise DecisionError(f"RD-OD21-20261109: this is a formal-evaluation run; {frozen} are frozen in the "
                                "pre-registered config and cannot be supplied or changed during the run (a change "
                                "needs a new config version and a re-run of every condition)")
        if dec["decision"] == "explicitly_not_evaluate" and gate != "G1":
            urs = self._ur_subjects(dec.get("subjects") or [])
            if urs:
                raise DecisionError(f"RD-OD19-20261109: a UR ({', '.join(urs)}) cannot be explicitly not evaluated at "
                                    f"{gate}; a UR is removed only at G1. Return to G1 with request_revision, "
                                    "target_stage 'stage1' and payload {'revision_scope': 'targeted'} on a G2–G4 "
                                    "gate_issues request, then exclude the UR in the G1 request that opens")
        if dec["decision"] not in req["allowed_decisions"]:
            raise DecisionError(f"{dec['decision']} not allowed; allowed: {req['allowed_decisions']}")
        st = coord.load()
        open_ids = {i["issue_id"]: i for i in req["issues"]}
        # validate everything before writing anything
        inputs, adj_record, targeted = {}, None, False
        if req["kind"] == "adjudication" and dec["decision"] == "provide_input":
            adj_record = self._validate_adjudication(dec.get("payload") or {}, req)
        elif dec["decision"] == "provide_input":
            inputs = self._validate_inputs(dec.get("payload") or {}, dec, gate, req)
        g2_record = ur_return = g3_exclusion = None
        if dec["decision"] == "request_revision" and (dec.get("payload") or {}).get("revision_scope") == "targeted":
            if gate == "G2" and req["kind"] == "gate_issues" and dec.get("target_stage") in (None, "stage2"):
                g2_record = self._validate_g2_revision(dec.get("payload") or {}, req)
            elif gate in ("G2", "G3", "G4") and req["kind"] == "gate_issues" and dec.get("target_stage") == "stage1":
                ur_return = self._validate_ur_return(dec.get("payload") or {}, req)
            elif gate != "G1" or req["kind"] != "gate_issues" or dec.get("target_stage") not in (None, "stage1"):
                raise DecisionError("a targeted revision is available only for a G1 gate_issues request with target "
                                    "stage1 (adjudication of disputed URs), a G2 gate_issues request with target "
                                    "stage2 (decided relation values / DR wording / roof rationale), or a G2–G4 "
                                    "gate_issues request with target stage1 (RD-OD19: return to G1 to remove URs)")
            targeted = True
        if dec["decision"] == "explicitly_not_evaluate":
            subjects = dec.get("subjects") or []
            if not subjects:
                raise DecisionError("explicitly_not_evaluate needs 'subjects' (UR or DR ids)")
            valid = {i["subject"] for i in req["issues"]}
            valid |= {s.split("|")[0] for s in valid if "|" in s}  # DR|UR issue -> whole DR may be excluded
            # 0.6.0 handbook v0.10.7 (G1-04 / G2-02): a UR or DR limit issue lets the person narrow the research /
            # design scope to any active UR (G1) or DR (G2); the engine itself never chooses what to drop
            limit = {"G1": ("UR_LIMIT_EXCEEDED", "candidate_need_ids"), "G2": ("DR_LIMIT_EXCEEDED", "active_requirement_ids")}
            if gate in limit and limit[gate][0] in {i["code"] for i in req["issues"]}:
                rep = human.get(f"gate/{gate}/report") or {}
                valid |= set((rep.get("summary") or {}).get(limit[gate][1]) or [])
            bad = [s for s in subjects if s not in valid]
            if bad:
                raise DecisionError(f"subjects {bad} are not subjects of this request")
            if gate == "G3":  # RD-G3EXCL-20261113: only a DR that is in the current G2 active set can be removed here
                ap2 = current_approval(human, "G2")
                active2 = set((ap2 or {}).get("active_requirement_ids", []))
                not_active = sorted({s.split("|")[0] for s in subjects} - active2)
                if not_active:
                    raise DecisionError(f"{not_active} are not active DRs of the current G2 approval; nothing to exclude at G3")
                basis = (dec.get("payload") or {}).get("exclusion_basis")
                if csi.is_csi(self.ctx.config) and basis not in csi.G3_EXCLUSION_BASES:
                    raise DecisionError(
                        "CSI-0.1 P0-4 (RD-CSI-20261118): at G3 a DR is excluded only as a design-scope decision; give "
                        f"payload {{'exclusion_basis': one of {list(csi.G3_EXCLUSION_BASES)}}}. Insufficient SOC "
                        "information is not an exclusion basis: the DR stays SOC-unassessed and its review stays open "
                        "(request_revision target stage3, a human SOC rating review where the run allows it, or "
                        "supplementary authorised evidence)")
                g3_exclusion = sorted({s.split("|")[0] for s in subjects})
        if dec["decision"] == "request_revision" and gate == "G4" and not dec.get("target_stage"):
            raise DecisionError("G4 revision needs target_stage (stage1–stage3)")
        confirmable = []  # engine 0.21.0 (C-2b): an agent's own downgrade is confirmed only by a person naming it
        if dec["decision"] == "accept" and rules_r3.is_r3(self.ctx.config):
            from . import r3_audit, r3_lifecycle
            named_c = [open_ids[i] for i in dec.get("issue_ids") or []
                       if i in open_ids and open_ids[i]["code"] in r3_audit.PERSON_CONFIRMABLE]
            if named_c and evaluation_mode.is_simulated_decision(dec):
                env2 = QualityChecker(self.ctx).mem.get(r3_lifecycle.STAGE_KEYS["stage2"]) or {}
                # 0.23.0 (C-6b): a removed tag is always a mandatory category, whatever the DR carries now
                tagged = {i["subject"]: (["removed mandatory tag"] if i["code"] == r3_lifecycle.UNTAG else
                                         r3_lifecycle.downgrade_tags("stage2", env2, i["subject"], self.ctx.config))
                          for i in named_c}
                tagged = {k: v for k, v in tagged.items() if v}
                if tagged:
                    raise DecisionError(f"C-2b / C-5b / C-6b (RD-R3-SIMSHEET-20261201, RD-R3-C5-20261201, "
                                        f"RD-R3-C6-20261201): {tagged} carry or lost a "
                                        "mandatory review tag; a simulated decision never confirms a downgrade, "
                                        "reclassification or tag removal there (CLAUDE.md: the named "
                                        "person's review of safety / privacy / accessibility is never replaced by a "
                                        "simulated accept)")
            confirmable = [i["issue_id"] for i in named_c]
        human_scope = None  # engine 0.20.1 (R3 C, R04): a person's same-stage return is bound to the issues named
        same_stage = STAGE_OF.get(gate)
        if dec["decision"] == "request_revision" and not targeted and rules_r3.is_r3(self.ctx.config) \
                and req["kind"] == "gate_issues" and dec.get("issue_ids") and same_stage in ("stage1", "stage2") \
                and (dec.get("target_stage") or same_stage) == same_stage:
            unknown = [i for i in dec["issue_ids"] if i not in open_ids]
            if unknown:
                raise DecisionError(f"issue_ids {unknown} are not issues of request {req['request_id']}")
            from . import r3_lifecycle
            qmem = QualityChecker(self.ctx).mem
            entry = qmem.get_entry(r3_lifecycle.STAGE_KEYS[same_stage])
            if entry is not None:  # engine 0.20.5: an output with refused changes is never the base of the return
                named = [open_ids[i] for i in dec["issue_ids"]]
                human_scope = r3_lifecycle.return_scope(
                    same_stage, entry["payload"] or {}, entry["version"], named, self.ctx.config, qmem.get,
                    open_issues=list(open_ids.values()),
                    authorised=tuple(sorted({str(i["subject"]) for i in named
                                             if i["code"] == r3_lifecycle.OUT_OF_SCOPE})))
        from . import r3_gov_flow
        gov_plan = None  # engine 0.26.0 (R3-CANDIDATE-RULES-v1, B1): C-8 budget, C-9, C-10c, C-11 - validated first
        if r3_gov_flow.applies(self, gate) and dec["decision"] != "pause":
            try:
                gov_plan = r3_gov_flow.person_plan(self, st, req, dec, open_ids)
            except r3_gov_flow.GovRefusal as exc:
                raise DecisionError(str(exc)) from exc
            confirmable = [i for i in confirmable if i not in set(gov_plan["unconfirm"])]
        elif dec["decision"] == "adjudicate_conflict":
            raise DecisionError("adjudicate_conflict exists only in an r3_ruleset v1 run of condition B1 at G2 (C-11)")
        decisions = list(human.get("human/decisions") or [])
        human.put("human/decisions", decisions + [dec])
        self.ctx.log.event("human_decision", gate_id=gate, status=dec["decision"], decision=dec["decision"],
                           reviewer_role=dec["reviewer_role"], evidence_ids=req.get("evidence_ids", []),
                           original_output_ref=f"gate/{gate}/report (attempt {req['gate_attempt']})",
                           details={"request_id": req["request_id"], "reviewer_id": dec["reviewer_id"],
                                    "rationale": dec["rationale"], "issue_ids": dec.get("issue_ids"), "channel": dec.get("channel"),
                                    "provenance": dec["provenance"],
                                    "subjects": dec.get("subjects"), "target_stage": dec.get("target_stage")})
        if gov_plan is not None:
            r3_gov_flow.apply_plan(self, st, req, dec, gov_plan)
            if gov_plan.get("declines"):  # engine 0.27.0 (v2): the independent QC revalidates the declines (cond. 5)
                QualityChecker(self.ctx).request_semantic_retry(
                    gate, "R3-CANDIDATE-RULES-v2: the researcher declined scope expansions "
                          f"{[d['decline_id'] for d in gov_plan['declines']]}; the independent QC revalidates the "
                          "decline conditions on the same output version (no revision, no budget round)")
        if dec["decision"] == "pause":
            req["status"] = "paused"
            reqs[req["request_id"]] = req
            coord.mem.put("human/requests", reqs)
            return st
        if dec["decision"] == "accept":
            chosen = dec.get("issue_ids") or list(open_ids)
            waivers = dict(coord.mem.get("workflow/waivers") or {})
            for iid in chosen:
                if iid in open_ids and open_ids[iid]["waivable"]:
                    waivers[iid] = {"request_id": req["request_id"], "code": open_ids[iid]["code"],
                                    "subject": open_ids[iid]["subject"], "reviewer_id": dec["reviewer_id"],
                                    "reviewer_role": dec["reviewer_role"], "decided_at": dec["decided_at"],
                                    **({"simulated": True} if evaluation_mode.is_simulated_decision(dec) else {})}
            for iid in confirmable:  # 0.21.0 (C-2b): named by the person; the gate re-check clears it
                waivers[iid] = {"request_id": req["request_id"], "code": open_ids[iid]["code"],
                                "subject": open_ids[iid]["subject"], "reviewer_id": dec["reviewer_id"],
                                "reviewer_role": dec["reviewer_role"], "decided_at": dec["decided_at"],
                                "explicit_confirmation": True,
                                "rule": {"R3_SELF_RECLASSIFY": "R05-RECLASSIFY (C-5b, RD-R3-C5-20261201)",
                                         "R3_SELF_UNTAG": "R05R08-UNTAG (C-6b, RD-R3-C6-20261201)"}.get(
                                    open_ids[iid]["code"],
                                    "R05R08-DOWNGRADE (C-2b, RD-R3-SIMSHEET-20261201, RD-R3-CONFIRM-20261201)"),
                                **({"simulated": True} if evaluation_mode.is_simulated_decision(dec) else {})}
            if confirmable:
                self.ctx.log.event("r3_downgrade_confirmed", gate_id=gate, agent_id="coordinator", status="confirmed",
                                   reviewer_role=dec["reviewer_role"],
                                   details={"request_id": req["request_id"], "issue_ids": confirmable,
                                            "subjects": [open_ids[i]["subject"] for i in confirmable],
                                            "simulated": evaluation_mode.is_simulated_decision(dec)})
            coord.mem.put("workflow/waivers", waivers)
        elif dec["decision"] == "explicitly_not_evaluate":
            excl = dict(coord.mem.get("workflow/exclusions") or {})
            excl[gate] = sorted(set(excl.get(gate, [])) | set(dec["subjects"]))
            if g3_exclusion:  # the DR leaves the effective set: the G2 Min–Max set is recomputed without it
                excl["G2"] = sorted(set(excl.get("G2", [])) | set(g3_exclusion))
            coord.mem.put("workflow/exclusions", excl)
        elif dec["decision"] == "provide_input" and adj_record is not None and adj_record.get("partial"):
            return self._record_partial_adjudication(st, req, dec, adj_record)
        elif dec["decision"] == "provide_input" and adj_record is not None:
            return self._start_targeted_revision(st, req, reqs, dec, adj_record)
        elif dec["decision"] == "provide_input":
            for key, value in inputs.items():
                human.put(key, value)
                self.ctx.log.event("human_input_recorded", gate_id=gate, reviewer_role=dec["reviewer_role"],
                                   decision="provide_input", corrected_output_ref=key)
                if key == limit_review.REVIEW_KEY and self.ctx.sandbox is None:  # 0.7.0: trial-rule exception + rule version
                    self.ctx.log.event("limit_review_recorded", gate_id=gate, reviewer_role=dec["reviewer_role"],
                                       decision="trial_limit_exception", status="development_trial",
                                       evidence_ids=sorted({e for n in value["needs"] for e in n["E"]["original_evidence_ids"]}),
                                       details={"request_id": req["request_id"], "decision_id": value["decision_id"],
                                                "reviewer_id": value["reviewer_id"], "active_count": value["active_count"],
                                                "needs_ref": value["needs_ref"], "policy": value["policy"],
                                                "not_a_formal_evaluation_rule": True})
                elif key == limit_review.REVIEW_KEY:  # 0.6.2: a pilot exception, traceable to the sandbox lineage
                    self.ctx.log.event("pilot_limit_review_recorded", gate_id=gate, reviewer_role=dec["reviewer_role"],
                                       decision="pilot_limit_exception", status="pilot_only",
                                       evidence_ids=sorted({e for n in value["needs"] for e in n["E"]["original_evidence_ids"]}),
                                       details={"request_id": req["request_id"], "decision_id": value["decision_id"],
                                                "reviewer_id": value["reviewer_id"], "active_count": value["active_count"],
                                                "limit": value["limit"], "needs_ref": value["needs_ref"],
                                                "sandbox_parent_run_id": self.ctx.sandbox["parent_run_id"],
                                                "sandbox_decision_id": self.ctx.sandbox["decision_id"],
                                                "not_g1_approval": True})
        req["status"] = "resolved"
        reqs[req["request_id"]] = req
        coord.mem.put("human/requests", reqs)
        st["open_requests"] = [r for r in st["open_requests"] if r != req["request_id"]]
        if g2_record is not None:
            return self._start_targeted_g2_revision(st, req, dec, g2_record)
        if ur_return is not None:
            return self._start_ur_removal_return(st, req, ur_return)
        if g3_exclusion:
            return self._start_g3_exclusion_return(st, req, g3_exclusion)
        if targeted:
            rbase, rissues, recovered = self._g1_recovery_context(
                dict(coord.mem.get("gate/G1/report")["input_refs"]["needs"]), req)
            coord.open_adjudication_request(st, req, rbase, rissues, recovered)
            if recovered:
                self.ctx.log.event("g1_revision_context_restored", gate_id="G1", agent_id="coordinator",
                                   status="paused_for_human", details=recovered)
            st["history"].append({"at": now_iso(), "event": "human request_revision (targeted) at G1",
                                  "request_id": req["request_id"]})
            coord.save(st)
            return st
        adj = (gov_plan or {}).get("adjudication")
        if dec["decision"] == "adjudicate_conflict" and adj and adj["implementation"] == "revise":
            from . import r3_lifecycle  # C-11: the targeted implementation, bound to the pair (R04)
            qmem = QualityChecker(self.ctx).mem
            entry = qmem.get_entry("stage2/requirements")
            named = [i for i in req["issues"] if i["code"] in ("R3_CONFLICT_HIGH", "ROOF_HIGH_RISK",
                                                                "R3_CONFLICT_SEVERITY_FLOOR", "R3_ADJUDICATION_STALE")
                     and "~".join(sorted(i["subject"][5:].split("~"))) == adj["pair"]]
            scope = r3_lifecycle.return_scope("stage2", entry["payload"] or {}, entry["version"], named,
                                              self.ctx.config, qmem.get, open_issues=list(open_ids.values()))
            st.setdefault("r3_scope", {})["stage2"] = scope
            st["revision_notes"]["stage2"] = [f"adjudication {adj['adjudication_id']} of {adj['pair']} by "
                                              f"{adj['decided_by']['reviewer_role']}: implement the selected "
                                              f"alternative: {adj['selected_alternative']}. Rationale: "
                                              f"{adj['rationale']}. Keep the conflict record (severity "
                                              f"{adj['prefill']['original_severity']}), record the residual risks and "
                                              "the declared need fulfilment in coverage; never lower the severity"]
            (st.get("retry_agents") or {}).pop("stage2", None)
            st["phase"] = "stage2"
            self.ctx.log.event("r3_revision_scope_bound", gate_id=gate, agent_id="coordinator", status="bound",
                               details={"by": "C-11 adjudication", "request_id": req["request_id"],
                                        "adjudication_id": adj["adjudication_id"],
                                        **{k: scope[k] for k in ("allowed_items", "dependent_items", "issue_keys")}})
        elif dec["decision"] == "request_revision":
            st.pop("targeted_revision", None)  # a full revision re-runs the whole stage
            target = dec.get("target_stage") or STAGE_OF[gate]
            notes = [f"reviewer: {dec['rationale']}"] + list((dec.get("payload") or {}).get("notes", []))
            st["revision_notes"][target] = notes
            (st.get("retry_agents") or {}).pop(target, None)  # a full revision re-runs every agent of the stage
            coord.supersede_approvals(GATE_OF[target], reason=f"request_revision at {gate} returned the run to {target}",
                                      request_id=req["request_id"])
            st["phase"] = target
            st["domain_retries"][GATE_OF[target]] = 0
            if human_scope is not None:  # R04: the Gate re-check refuses changes outside the bound items
                st.setdefault("r3_scope", {})[target] = human_scope
                if human_scope["allowed_items"] != "ALL" and target == "stage1":
                    st.setdefault("retry_agents", {})[target] = [NeedStructurer.AGENT_ID]
                self.ctx.log.event("r3_revision_scope_bound", gate_id=gate, agent_id="coordinator", status="bound",
                                   details={"by": "person's request_revision", "request_id": req["request_id"],
                                            **{k: human_scope[k] for k in ("allowed_items", "dependent_items",
                                                                            "issue_keys")},
                                            **r3_lifecycle.scope_log(human_scope)})
        else:
            st["phase"] = gate  # revalidate at the same gate
        if not st["open_requests"]:
            st["status"] = "running"
        st["history"].append({"at": now_iso(), "event": f"human {dec['decision']} at {gate}",
                              "request_id": req["request_id"]})
        coord.save(st)
        return st

    def retry_semantic_qc(self, request_id: str, reason: str) -> dict:
        """Perform again an advisory semantic QC that did not run because of a system
        fault (0.3.5; '每次介入或失敗都需要記錄並在同一個 Gate 重檢'). Only for an open
        gate request whose every issue is SEMANTIC_QC_NOT_PERFORMED. It decides nothing
        for a person and waives nothing: the request is withdrawn (not resolved), the
        same gate is checked again, and any finding opens a new human request."""
        if not (reason or "").strip():
            raise DecisionError("a reason is required")
        coord = self.coord
        reqs = dict(coord.mem.get("human/requests") or {})
        req = reqs.get(request_id)
        if req is None or req["status"] not in ("open", "paused"):
            raise DecisionError(f"request {request_id} is not open")
        if req["kind"] != "gate_issues" or {i["code"] for i in req["issues"]} != {"SEMANTIC_QC_NOT_PERFORMED"}:
            raise DecisionError("a semantic-QC retry is only possible for a gate request whose only issue is "
                                "SEMANTIC_QC_NOT_PERFORMED; every other issue needs a human decision")
        gate = req["gate_id"]
        qc = QualityChecker(self.ctx)
        prev = qc.mem.get(f"gate/{gate}/semantic_qc") or {}
        qc.request_semantic_retry(gate, reason)
        req["status"] = "withdrawn"
        req["withdrawn"] = {"at": now_iso(), "by": "engine", "reason": reason, "engine_version": ENGINE_VERSION}
        reqs[request_id] = req
        coord.mem.put("human/requests", reqs)
        st = coord.load()
        st["open_requests"] = [r for r in st["open_requests"] if r != request_id]
        st["phase"] = gate
        if not st["open_requests"]:
            st["status"] = "running"
        self.ctx.log.event("semantic_qc_retry", gate_id=gate, agent_id="coordinator", status="running",
                           details={"request_id": request_id, "reason": reason,
                                    "previous_status": prev.get("status"), "previous_note": prev.get("note")})
        st["history"].append({"at": now_iso(), "event": f"semantic QC retry at {gate}", "request_id": request_id})
        coord.save(st)
        return st

    # issue codes the current engine answers with an input path, per gate
    # (0.4.4 P1: SOC issues at G3 take a human SOC rating review)
    INPUT_PATHS = {"G2": {"importance_review": frozenset({"IMPORTANCE_AI_CANDIDATE_REVIEW", "IMPORTANCE_AI_NEEDS_REVIEW",
                                                          "IMPORTANCE_AI_ABSTAIN"})},
                   "G3": {"soc_rating_review": frozenset({"SOC_ABSTAIN", "SOC_NEEDS_REVIEW", "SOC_CANDIDATE_APPROVAL",
                                                          "SOC_RATING_MISSING"})}}

    def reissue_request(self, request_id: str, reason: str, instruction: str | None = None) -> dict:
        """Reissue a stale gate request (0.4.5; researcher instruction 2026-11-09: "Reissue
        the G3 human-review request at the same Gate"). Only for the run's open gate_issues
        request whose issues the current engine answers with an input path that the request
        does not offer because it was created by an older engine (e.g. SOC issues at G3 and
        soc_rating_review). It decides nothing for a person and waives nothing: the request is
        withdrawn by the engine (kept, not resolved), the same gate is checked again on the
        same stage outputs (no stage agent runs; semantic QC follows the Q-3 reuse rule) and
        the open issues come back in a new request. Accepted waivers stay bound to their
        issue IDs."""
        if not (reason or "").strip():
            raise DecisionError("a reason is required")
        coord = self.coord
        reqs = dict(coord.mem.get("human/requests") or {})
        req = reqs.get(request_id)
        if req is None or req["status"] not in ("open", "paused"):
            raise DecisionError(f"request {request_id} is not open")
        if req["kind"] != "gate_issues":
            raise DecisionError("only a gate_issues request can be reissued")
        st = coord.load()
        gate = req["gate_id"]
        if st.get("phase") != gate or request_id not in st.get("open_requests", []):
            raise DecisionError(f"{request_id} is not the run's current open request at {gate}")
        codes = {i["code"] for i in req["issues"]}
        paths = dict(self.INPUT_PATHS.get(gate, {}))
        if gate == "G1" and (self.ctx.sandbox is not None
                             or limit_policy.policy_id(self.ctx.config) == limit_policy.TIER_TRIAL):
            # 0.6.2 / 0.7.0: a sandbox, or a run under the tier policy, offers the over-limit review for a stale request
            paths["limit_review"] = frozenset({limit_review.LIMIT_CODE})
        missing = sorted(path for path, answered in paths.items()
                         if codes & answered and (path not in (req.get("required_inputs") or [])
                                                  or "provide_input" not in req["allowed_decisions"]))
        if not missing:
            raise DecisionError("nothing to reissue: the request already offers every input path the engine has "
                                "for its issues; decide it instead")
        ins_sha = sha256_text(instruction.strip()) if (instruction or "").strip() else None
        req["status"] = "withdrawn"
        req["withdrawn"] = {"at": now_iso(), "by": "engine", "reason": reason.strip(), "engine_version": ENGINE_VERSION,
                            "kind": "reissue", "missing_input_paths": missing, "instruction_sha256": ins_sha}
        reqs[request_id] = req
        coord.mem.put("human/requests", reqs)
        st["open_requests"] = [r for r in st["open_requests"] if r != request_id]
        st["phase"] = gate
        if not st["open_requests"]:
            st["status"] = "running"
        self.ctx.log.event("request_reissued", gate_id=gate, agent_id="coordinator", status="running",
                           details={"request_id": request_id, "gate_attempt": req.get("gate_attempt"),
                                    "reason": reason.strip(), "missing_input_paths": missing,
                                    "instruction_sha256": ins_sha, "issue_ids": [i["issue_id"] for i in req["issues"]]})
        st["history"].append({"at": now_iso(), "event": f"request reissued at {gate}", "request_id": request_id})
        coord.save(st)
        return st

    def adjudication_progress(self, req: dict) -> tuple[dict, list]:
        """(merged partial decisions recorded so far, open issues still undecided)."""
        decs = self.ctx.memory.get("human", self.ctx.case_id, "human/decisions") or []
        parts = [d["payload"]["g1_adjudication"] for d in decs
                 if d.get("request_id") == req["request_id"] and d.get("decision") == "provide_input"
                 and (d.get("payload") or {}).get("partial")]
        merged = adjudication.merge_payloads(parts)
        return merged, adjudication.uncovered(req, merged)

    def _g1_recovery_context(self, report_ref: dict, g1_request: dict):
        """Engine 0.9.2: (base_ref, issues, recovered_from) for an adjudication built on the proposal a G1 report
        checked. When that output is empty (an earlier targeted revision never produced a usable result) the context
        is restored from the last non-empty proposal in the targeted_revision.base_ref chain, with the issues of the
        adjudication request whose decision led to the empty output; nothing is rewritten and no history is altered.
        Returns the inputs unchanged (recovered_from None) when the checked output is not empty."""
        human = self.ctx.memory.view("human")
        env = human.get(report_ref["key"], report_ref["version"])
        if not empty_stage_output(env):
            return report_ref, g1_request["issues"], None
        ref, chain, seen, failed_request = dict(report_ref), [], set(), None
        while empty_stage_output(env):
            chain.append(ref["version"])
            tr = env.get("targeted_revision") or {}
            failed_request = failed_request or tr.get("request_id")
            nxt = tr.get("base_ref")
            seen.add(ref["version"])
            if not nxt or nxt.get("key") != ref["key"] or nxt["version"] in seen:
                raise DecisionError("the G1 report checked an empty stage-1 output without a usable non-empty base in "
                                    "its targeted_revision chain; no adjudication can be built on it")
            ref = dict(nxt)
            env = human.get(ref["key"], ref["version"])
        cover = (human.get("human/requests") or {}).get(failed_request or "")
        last = human.get("human/G1/adjudication") or {}
        if (cover is None or cover.get("gate_id") != "G1" or cover.get("kind") != "adjudication"
                or cover.get("status") != "resolved" or last.get("request_id") != failed_request
                or (cover.get("base_ref") or {}).get("version") != ref["version"]):
            raise DecisionError("the empty stage-1 output does not come from this run's latest G1 adjudication "
                                f"({failed_request}); no adjudication can be restored from it")
        empties = sorted(set(chain) | {x for x in range(ref["version"] + 1, report_ref["version"] + 1)
                                       if empty_stage_output(human.get(ref["key"], x))})
        info = {"reason": "the revision task for the earlier adjudication produced no usable output",
                "empty_output_versions": empties, "failed_adjudication_request": failed_request,
                "checked_g1_request": g1_request["request_id"], "restored_base": ref,
                "restored_ur_count": len(env.get("needs") or [])}
        return ref, cover["issues"], info

    # ------------------------------------------------------------- RD-OD19: targeted return to G1
    def _ur_subjects(self, subjects: list) -> list:
        """Subjects that name a UR (a DR|UR cell is DR-scoped and is not one)."""
        env = self.ctx.memory.get("human", self.ctx.case_id, "stage1/needs") or {}
        known = {n.get("need_id") for n in env.get("needs", [])}
        return [s for s in subjects if "|" not in str(s)
                and any(p.strip() in known or UR_SUBJECT.match(p.strip()) for p in str(s).split("+"))]

    def _validate_ur_return(self, payload: dict, req: dict) -> dict:
        """RD-OD19 (0.4.3): request_revision target stage1 + {'revision_scope': 'targeted'}
        on a G2/G3/G4 gate_issues request. Checked before anything is written."""
        if set(payload) != {"revision_scope"}:
            raise DecisionError("a targeted return to G1 (RD-OD19) takes payload {'revision_scope': 'targeted'} only; "
                                "the URs to remove are decided in the G1 request it opens")
        human = self.ctx.memory.view("human")
        entry = human.get_entry("approved/G1")
        ap = current_approval(human, "G1")
        if entry is None or ap is None:
            raise DecisionError("there is no current G1 approval to return to")
        base = None
        if req["gate_id"] == "G2":  # the proposal the G2 report checked
            report = human.get("gate/G2/report")
            if report and report["attempt"] == req["gate_attempt"]:
                base = report["input_refs"].get("requirements")
        else:  # G3/G4: the proposal G2 approved
            ap2 = current_approval(human, "G2")
            base = ap2["requirements_ref"] if ap2 else None
        return {"g1_approval_ref": {"key": "approved/G1", "version": entry["version"]}, "needs_ref": ap["needs_ref"],
                "approved_need_ids": list(ap["approved_need_ids"]), "stage2_base_ref": dict(base) if base else None}

    def _start_g3_exclusion_return(self, st, req, drs: list) -> dict:
        """RD-G3EXCL-20261113: a DR excluded at G3 leaves the effective set. The exclusion is also recorded at G2
        (already written by submit_decision), the G2 approval is superseded, and G2 is re-checked at the same gate:
        the QFD calculation is recomputed over the remaining DRs (Min–Max over the active set). No agent runs; the
        SOC output stays as it is, and when G2 passes again the run goes straight back to G3 (see _run_gate)."""
        coord = self.coord
        coord.supersede_approvals("G2", reason=f"G3 explicitly_not_evaluate {drs}: effective DR set changes, "
                                               "G2 is re-checked without them", request_id=req["request_id"])
        refs = self.ctx.memory.view("human")  # the coordinator may not read domain output; the reference is read-only
        st["g3_exclusion_return"] = {"request_id": req["request_id"], "excluded": list(drs),
                                     "requirements_version": refs.latest_version("stage2/requirements"),
                                     "soc_version": refs.latest_version("stage3/soc")}
        st["phase"], st["status"] = "G2", "running"
        st["domain_retries"]["G2"] = 0
        self.ctx.log.event("g3_exclusion_returned_to_g2", gate_id="G3", agent_id="coordinator", status="running",
                           details={"request_id": req["request_id"], "excluded_requirement_ids": list(drs),
                                    "agents_rerun": [], "soc_output_kept": True})
        st["history"].append({"at": now_iso(), "event": f"human explicitly_not_evaluate {drs} at G3 -> G2 re-check",
                              "request_id": req["request_id"]})
        coord.save(st)
        return st

    def _start_ur_removal_return(self, st, req, info) -> dict:
        """Open the G1 removal request and supersede every approval from G1 on (the
        existing marker mechanism). Nothing is regenerated."""
        coord = self.coord
        new = coord.open_ur_removal_request(st, req, info)
        coord.supersede_approvals("G1", reason=f"RD-OD19: targeted return from {req['gate_id']} to G1 to remove "
                                               "UR(s); G1 is not regenerated", request_id=req["request_id"])
        st.pop("targeted_revision", None)
        st["phase"] = "G1"
        st["domain_retries"]["G1"] = 0
        st["history"].append({"at": now_iso(), "event": f"human request_revision (targeted, RD-OD19) at {req['gate_id']} "
                                                       "-> G1 UR removal", "request_id": req["request_id"],
                              "opened": new["request_id"]})
        coord.save(st)
        return st

    def _validate_ur_removal(self, payload: dict, req: dict) -> dict:
        """The answer to a G1 UR-removal request: 'exclude' decisions only, at least
        one, each for a UR of the G1 approval the run returned from (RD-OD19a)."""
        if set(payload) != {"g1_adjudication"} or not isinstance(payload["g1_adjudication"], dict):
            raise DecisionError("a UR-removal request (RD-OD19) takes provide_input with payload {'g1_adjudication': "
                                "{'needs': [{'need_id', 'action': 'exclude', 'rationale'}]}} (no partial records)")
        adj = payload["g1_adjudication"]
        if set(adj) - {"needs"}:
            raise DecisionError(f"{sorted(set(adj) - {'needs'})} not accepted: a UR-removal request has no G1 issues "
                                "to answer; it takes 'needs' with 'exclude' decisions only")
        needs = adj.get("needs") or []
        if not isinstance(needs, list) or not needs or not all(isinstance(e, dict) for e in needs):
            raise DecisionError("a UR-removal request needs at least one 'exclude' decision")
        other = sorted({str(e.get("action")) for e in needs if e.get("action") != "exclude"})
        if other:
            raise DecisionError(f"actions {other} are out of scope of RD-OD19a-20261109: a return to G1 from G2–G4 only "
                                "removes URs ('exclude'); revise, split or merge needs a separate decision")
        allowed = set(req.get("removable_need_ids") or [])
        bad = sorted({str(e.get("need_id")) for e in needs if e.get("need_id") not in allowed})
        if bad:
            raise DecisionError(f"{bad} are not URs of the G1 approval this request returns to ({sorted(allowed)})")
        base = self.ctx.memory.get("human", self.ctx.case_id, "stage1/needs", req["base_ref"]["version"])
        evidence = {e["evidence_id"]: e for e in self.ctx.memory.get("human", self.ctx.case_id, "input/evidence") or []}
        try:
            rec = adjudication.validate(adj, base, req, evidence, self.ctx.authorization)
        except adjudication.AdjudicationError as exc:
            raise DecisionError(f"UR removal refused: {exc}") from exc
        self._refuse_untransmittable(rec, base, evidence)
        return rec

    def _refuse_untransmittable(self, rec: dict, base: dict, evidence: dict, v0107: bool = False) -> None:
        """Engine 0.9.2: refuse, before anything is recorded, a decision whose revision task the transfer guard
        would block (the same check the agent run is subject to). The protection itself is not relaxed."""
        chk = adjudication.transfer_check(rec, base, list(evidence.values()), self.ctx.authorization,
                                          self.ctx.memory.get("human", self.ctx.case_id, "rules/method_rules"), v0107)
        if not chk["ok"]:
            where = "; ".join(f"{x['path']} ({x['pattern']}: ...{x['excerpt']}...)" for x in chk["locations"][:5])
            raise DecisionError("decision refused: the revision task for it would be blocked by the transfer guard ("
                                + "; ".join(chk["problems"]) + (f"; at {where}" if where else "")
                                + ")" + (f". {chk['hint']}" if chk.get("hint") else ""))

    def _validate_adjudication(self, payload: dict, req: dict) -> dict:
        """A person may decide disputed items over several messages: 'partial'
        records are validated item by item and keep the request open; the final
        record is merged with them and must cover every open issue (0.3.3)."""
        if req.get("scope") == "ur_removal":
            return self._validate_ur_removal(payload, req)
        if not payload.get("g1_adjudication") or set(payload) - {"g1_adjudication", "partial"}:
            raise DecisionError("an adjudication request takes provide_input with payload "
                                "{'g1_adjudication': {...}, 'partial': true|false}")
        base = self.ctx.memory.get("human", self.ctx.case_id, "stage1/needs", req["base_ref"]["version"])
        evidence = {e["evidence_id"]: e for e in self.ctx.memory.get("human", self.ctx.case_id, "input/evidence") or []}
        earlier, _ = self.adjudication_progress(req)
        v0107 = rules_v0107.is_v0107(self.ctx.config)  # 0.6.1: merge / exclusion_kind / candidates / add_conflicts
        try:
            if payload.get("partial"):
                rec = adjudication.validate(payload["g1_adjudication"], base, req, evidence, self.ctx.authorization,
                                            require_coverage=False, v0107=v0107)
                merged = adjudication.merge_payloads([earlier, payload["g1_adjudication"]])
                adjudication.validate(merged, base, req, evidence, self.ctx.authorization, require_coverage=False,
                                      v0107=v0107)
                self._refuse_untransmittable(rec, base, evidence, v0107)
                return dict(rec, partial=True, pending=[i["issue_id"] for i in adjudication.uncovered(req, merged)],
                            replaced=sorted({e["need_id"] for e in payload["g1_adjudication"].get("needs") or []}
                                            & {e["need_id"] for e in earlier["needs"]}))
            merged = adjudication.merge_payloads([earlier, payload["g1_adjudication"]])
            rec = adjudication.validate(merged, base, req, evidence, self.ctx.authorization, v0107=v0107)
            self._refuse_untransmittable(rec, base, evidence, v0107)
            if v0107:  # recorded with the decision; the G1 re-check decides the limit, nothing is waived
                prior = (self.coord.mem.get("workflow/exclusions") or {}).get("G1", [])
                rec["projection"] = adjudication.projection(
                    base, rec, prior, ur_limit=None if rules_v0108.is_v0108(self.ctx.config) else rules_v0107.UR_LIMIT)
            return rec
        except adjudication.AdjudicationError as exc:
            raise DecisionError(f"adjudication refused: {exc}") from exc

    def precheck_adjudication(self, payload: dict) -> dict:
        """0.6.1 (RD-G1C-20261118) G1 修訂前預檢: read-only preview of a draft g1_adjudication for the
        open G1 request (gate_issues or adjudication). Records nothing, waives nothing, runs no agent."""
        reqs = [r for r in self.requests() if r["gate_id"] == "G1" and r["kind"] in ("gate_issues", "adjudication")]
        if not reqs:
            raise DecisionError("no open G1 gate_issues or adjudication request")
        req = reqs[-1]
        if req["kind"] == "adjudication":
            base_ref, earlier = req["base_ref"], self.adjudication_progress(req)[0]
        else:
            base_ref, earlier = self.coord.mem.get("gate/G1/report")["input_refs"]["needs"], None
            base_ref, issues, recovered = self._g1_recovery_context(dict(base_ref), req)  # 0.9.2: read-only
            if recovered:
                req = dict(req, issues=issues)
        base = self.ctx.memory.get("human", self.ctx.case_id, "stage1/needs", base_ref["version"])
        evidence = {e["evidence_id"]: e for e in self.ctx.memory.get("human", self.ctx.case_id, "input/evidence") or []}
        prior = (self.coord.mem.get("workflow/exclusions") or {}).get("G1", [])
        out = adjudication.precheck(payload, base, req, evidence, self.ctx.authorization, earlier=earlier,
                                    prior_excluded=prior, v0107=rules_v0107.is_v0107(self.ctx.config),
                                    ur_limit=None if rules_v0108.is_v0108(self.ctx.config) else rules_v0107.UR_LIMIT,
                                    subaspect_extra=r3_v2.subaspect_extra(self.ctx.config))
        pid = limit_policy.policy_id(self.ctx.config)  # 0.7.0: the count rule the re-check will apply
        if pid and out.get("projection"):
            out["ur_limit_policy"] = limit_policy.describe(pid, out["projection"]["after"])
        if req["kind"] != "adjudication" and recovered:
            out["recovered_from"] = recovered
        out.update(request_id=req["request_id"], request_kind=req["kind"],
                   base_ref=f"stage1/needs@v{base_ref['version']}",
                   next_steps=("gate_issues request: decide --decision request_revision --target-stage stage1 "
                               "--payload {\"revision_scope\": \"targeted\"} opens the adjudication request; then "
                               "decide --decision provide_input --payload <this file>" if req["kind"] == "gate_issues"
                               else "decide --decision provide_input --payload <this file>"),
                   note="Preview only. The need structurer applies the decisions, the quality checker verifies them "
                        "(fidelity + full semantic QC) and the G1 re-check decides; UR_LIMIT_EXCEEDED is never waived.")
        return out

    def _record_partial_adjudication(self, st, req, dec, record) -> dict:
        """Partial human decisions: recorded (decision log + human/decisions), nothing
        is changed or waived and no agent runs; the request stays open."""
        self.ctx.log.event("human_input_recorded", gate_id="G1", reviewer_role=dec["reviewer_role"],
                           decision="provide_input", original_output_ref=f"stage1/needs@v{req['base_ref']['version']}",
                           details={"request_id": req["request_id"], "partial": True,
                                    "decisions": {e["need_id"]: e["action"] for e in record["needs"]},
                                    "conflicts": {c["issue_id"]: c["resolution"] for c in record["conflicts"]},
                                    "accepted_issues": [o["issue_id"] for o in record["other_issues"]],
                                    "replaced_earlier_decisions": record["replaced"],
                                    "pending_issue_ids": record["pending"]})
        st["history"].append({"at": now_iso(), "event": f"partial G1 adjudication ({len(record['pending'])} issue(s) pending)",
                              "request_id": req["request_id"]})
        self.coord.save(st)
        return st

    def _start_targeted_revision(self, st, req, reqs, dec, record) -> dict:
        """Store the person's per-item decisions, waive only what they explicitly
        resolved, and send the need structurer a targeted revision (05/02 step 5)."""
        coord, human = self.coord, self.ctx.memory.view("human")
        entry = {"request_id": req["request_id"], "adjudication_of": req.get("adjudication_of"),
                 "base_ref": req["base_ref"], "decided_at": dec["decided_at"], "reviewer_id": dec["reviewer_id"],
                 "reviewer_role": dec["reviewer_role"], "channel": dec["channel"],
                 "instruction_sha256": dec["provenance"].get("instruction_sha256"), "adjudication": record}
        removal = req.get("scope") == "ur_removal"  # RD-OD19 (0.4.3): excludes only, after a return from G2–G4
        if removal:
            entry.update(scope="ur_removal", returned_from=req["returned_from"])
        v = human.put("human/G1/adjudication", entry)
        waivers = dict(coord.mem.get("workflow/waivers") or {})
        for item in record["conflicts"] + record["other_issues"]:
            waivers[item["issue_id"]] = {"request_id": req["request_id"],
                                         "code": item.get("code", "AGENT_REPORTED_CONFLICT"),
                                         "subject": item.get("subject", item.get("reported_by")),
                                         "reviewer_id": dec["reviewer_id"], "reviewer_role": dec["reviewer_role"],
                                         "decided_at": dec["decided_at"], "via": "g1_adjudication"}
        coord.mem.put("workflow/waivers", waivers)
        excluded = [e["need_id"] for e in record["needs"] if e["action"] == "exclude"]
        recovered = req.get("recovered_from") or {}
        stale = set()
        if recovered:  # 0.9.2: the earlier adjudication's revision never produced an output; its exclusions are replaced
            for ver in range(v - 1, 0, -1):
                old = human.get("human/G1/adjudication", ver) or {}
                if old.get("request_id") == recovered.get("failed_adjudication_request"):
                    stale = {e["need_id"] for e in (old.get("adjudication") or {}).get("needs") or []
                             if e.get("action") == "exclude"}
                    break
        if excluded or stale:
            excl = dict(coord.mem.get("workflow/exclusions") or {})
            excl["G1"] = sorted((set(excl.get("G1", [])) - stale) | set(excluded))
            coord.mem.put("workflow/exclusions", excl)
        self.ctx.log.event("human_input_recorded", gate_id="G1", reviewer_role=dec["reviewer_role"],
                           decision="provide_input", original_output_ref=f"stage1/needs@v{req['base_ref']['version']}",
                           corrected_output_ref=f"human/G1/adjudication@v{v}",
                           details={"request_id": req["request_id"],
                                    "decisions": {e["need_id"]: e["action"] for e in record["needs"]},
                                    **({"replaces_failed_adjudication": recovered.get("failed_adjudication_request"),
                                        "stale_exclusions_replaced": sorted(stale)} if recovered else {}),
                                    "conflicts": {c["issue_id"]: c["resolution"] for c in record["conflicts"]},
                                    "accepted_issues": [o["issue_id"] for o in record["other_issues"]],
                                    **({"merges": adjudication.merges_of(record),
                                        "exclusion_kinds": {e["need_id"]: e.get("exclusion_kind") or "scope"
                                                            for e in record["needs"] if e["action"] == "exclude"},
                                        "candidate_updates": [c["candidate_id"] for c in record["candidates"]],
                                        "added_conflicts": len(record.get("added_conflicts") or []),
                                        "projection": record.get("projection")}
                                       if "candidates" in record else {})})
        req["status"] = "resolved"
        reqs[req["request_id"]] = req
        coord.mem.put("human/requests", reqs)
        st["open_requests"] = [r for r in st["open_requests"] if r != req["request_id"]]
        st["revision_notes"]["stage1"] = adjudication.revision_notes(record)
        st["targeted_revision"] = {"stage": "stage1", "adjudication_version": v, "request_id": req["request_id"]}
        if removal:  # read back when G1 passes again (Stage 2 carry-over, RD-OD19a)
            st["targeted_revision"]["ur_removal"] = {
                "returned_from": req["returned_from"], "request_id": req["adjudication_of"],
                "g1_approval_ref": req["g1_approval_ref"], "stage2_base_ref": req.get("stage2_base_ref")}
        coord.supersede_approvals("G1", reason="targeted G1 revision after human adjudication",
                                  request_id=req["request_id"])
        st["phase"], st["status"] = "stage1", "running"
        st["domain_retries"]["G1"] = 0
        self.ctx.log.event("targeted_revision_requested", gate_id="G1", agent_id="coordinator", status="running",
                           details={"adjudication_ref": f"human/G1/adjudication@v{v}", "agent": "need_structurer",
                                    "kept": "context analysis and every UR without a human decision",
                                    **({"scope": "ur_removal", "returned_from": req["returned_from"]}
                                       if removal else {})})
        st["history"].append({"at": now_iso(), "event": "human adjudication at G1 -> targeted revision",
                              "request_id": req["request_id"]})
        coord.save(st)
        return st

    def _validate_g2_revision(self, payload: dict, req: dict) -> dict:
        """E-1 (0.4.0): the person sets individual relation values and/or has the
        wording of individual DRs revised; nothing else. Validated against the DR
        version the G2 report checked, before anything is written."""
        if set(payload) != {"revision_scope", "g2_revision"}:
            raise DecisionError("a targeted G2 revision takes payload {'revision_scope': 'targeted', "
                                "'g2_revision': {'relations': [...], 'requirements': [...], 'roof': [...]}}")
        human = self.ctx.memory.view("human")
        report = human.get("gate/G2/report")
        base_ref = (report or {}).get("input_refs", {}).get("requirements")
        if report is None or report["attempt"] != req["gate_attempt"] or not base_ref:
            raise DecisionError("the G2 report this request belongs to is not the current one")
        base = human.get(base_ref["key"], base_ref["version"])
        cover = req
        if empty_stage_output(base):  # 0.4.6 fix 3: the request was opened on an empty (blocked) output
            base_ref, base, cover = self._g2_revision_base_after_empty(human, base_ref, base, req)
        try:
            record = g2_targeted.validate(payload["g2_revision"], base, cover, approved_needs(human))
        except g2_targeted.G2RevisionError as exc:
            raise DecisionError(f"G2 revision refused: {exc}") from exc
        return {"base_ref": base_ref, "revision": record}

    def _g2_revision_base_after_empty(self, human, base_ref, base, req):
        """0.4.6 fix 3. When the targeted revision's agent packet could not be sent, G2
        sees only empty abstain outputs and finally opens a request on one of them. The
        proposal a person revises is then the last NON-empty version in the
        targeted_revision.base_ref chain; the issues to answer are those of the request
        whose decision produced the empty output - which must be this run's latest G2
        revision decision, so an older request can never be reused. The issues raised
        against the empty output are not required: the next output replaces it."""
        seen, chain_request = set(), None
        while empty_stage_output(base):
            tr = base.get("targeted_revision") or {}
            nxt = tr.get("base_ref")
            chain_request = chain_request or tr.get("request_id")
            if not nxt or (nxt.get("key"), nxt.get("version")) in seen or nxt.get("key") != base_ref["key"]:
                raise DecisionError("the G2 report checked an empty stage output without a usable "
                                    "targeted_revision base; no targeted revision is possible")
            seen.add((nxt["key"], nxt["version"]))
            base_ref, base = nxt, human.get(nxt["key"], nxt["version"])
        last_rev = human.get("human/G2/revision") or {}
        requests = human.get("human/requests") or {}
        cover = requests.get(chain_request or "")
        if (cover is None or cover.get("gate_id") != "G2" or cover.get("status") != "resolved"
                or last_rev.get("request_id") != chain_request or chain_request == req["request_id"]):
            raise DecisionError("the empty stage output does not come from this run's latest G2 revision "
                                f"decision ({chain_request}); no targeted revision is possible")
        return base_ref, base, cover

    def _start_targeted_g2_revision(self, st, req, dec, record) -> dict:
        """Store the person's G2 decisions and send the QFD translator a targeted
        revision; nothing is waived (05/02 step 5)."""
        coord, human = self.coord, self.ctx.memory.view("human")
        entry = {"request_id": req["request_id"], "base_ref": record["base_ref"], "decided_at": dec["decided_at"],
                 "reviewer_id": dec["reviewer_id"], "reviewer_role": dec["reviewer_role"], "channel": dec["channel"],
                 "instruction_sha256": dec["provenance"].get("instruction_sha256"), "revision": record["revision"]}
        v = human.put("human/G2/revision", entry)
        rev = record["revision"]
        self.ctx.log.event("human_input_recorded", gate_id="G2", reviewer_role=dec["reviewer_role"],
                           decision="request_revision",
                           original_output_ref=f"stage2/requirements@v{record['base_ref']['version']}",
                           corrected_output_ref=f"human/G2/revision@v{v}",
                           details={"request_id": req["request_id"],
                                    "relations": {f"{c['requirement_id']}|{c['need_id']}": c["strength"]
                                                  for c in rev["relations"]},
                                    "human_assessed": [f"{c['requirement_id']}|{c['need_id']}" for c in rev["relations"]
                                                       if c.get("human_assessed")],
                                    "wording": [r["requirement_id"] for r in rev["requirements"]],
                                    "roof_rationale": [f"{x['requirement_a']}|{x['requirement_b']}"
                                                       for x in rev.get("roof", []) if "correlation" not in x],
                                    # 0.4.6 (RD-E1R-20261110): present only when a correlation was decided
                                    **({"roof_correlation": {f"{x['requirement_a']}|{x['requirement_b']}":
                                                             x["correlation"]
                                                             for x in rev.get("roof", []) if "correlation" in x}}
                                       if any("correlation" in x for x in rev.get("roof", [])) else {})})
        # the request itself was resolved (and the decision logged) by submit_decision
        st["revision_notes"]["stage2"] = g2_targeted.revision_notes(rev)
        st["targeted_revision"] = {"stage": "stage2", "revision_version": v, "request_id": req["request_id"]}
        coord.supersede_approvals("G2", reason="targeted G2 revision after human decision",
                                  request_id=req["request_id"])
        st["phase"], st["status"] = "stage2", "running"
        st["domain_retries"]["G2"] = 0
        engine_only = g2_targeted.correlation_only(rev)  # 0.4.6: applied deterministically, no model or prompt
        self.ctx.log.event("targeted_revision_requested", gate_id="G2", agent_id="coordinator", status="running",
                           details={"revision_ref": f"human/G2/revision@v{v}", "agent": "qfd_translator",
                                    **({"applied_by": "engine (roof correlation only; no model or prompt runs)"}
                                       if engine_only else {}),
                                    "kept": "every DR, relation cell, roof item, tag and conflict without a decision"})
        st["history"].append({"at": now_iso(), "event": "human decision at G2 -> targeted revision",
                              "request_id": req["request_id"]})
        coord.save(st)
        return st

    def _validate_limit_review(self, review: dict, dec: dict, gate: str | None, req: dict | None) -> dict:
        """The researcher's over-limit review. Accepted (a) in a pilot sandbox of a v0.10.7 run (0.6.2, RD-ULC-20261118:
        any count above 20, pilot only) and (b) for 21-25 URs in a v0.10.7 run under the development-trial tier policy
        (0.7.0, RD-ULC-TIER-20261118). A formal-evaluation run (strict_20) refuses it, and 26 or more URs are refused
        everywhere in a real run: the count stays a blocking issue."""
        if not rules_v0107.is_v0107(self.ctx.config):
            raise DecisionError("the over-limit review applies to handbook v0.10.7 runs only")
        if self.ctx.config.get("formal_evaluation") or self.ctx.config.get("frozen"):
            raise DecisionError("RD-ULC-20261118: a frozen / formal-evaluation configuration admits no limit exception")
        pid = limit_policy.policy_id(self.ctx.config)
        if gate != "G1" or req is None or req["kind"] != "gate_issues" \
                or not {i["code"] for i in req["issues"]} & {limit_review.LIMIT_CODE, "UR_LIMIT_REVIEW_REQUIRED"}:
            raise DecisionError(f"an over-limit review answers an open G1 gate_issues request that lists "
                                f"{limit_review.LIMIT_CODE} or UR_LIMIT_REVIEW_REQUIRED")
        report = self.coord.mem.get("gate/G1/report")
        ref = report["input_refs"]["needs"]
        env = self.ctx.memory.get("human", self.ctx.case_id, "stage1/needs", ref["version"])
        active_ids = set((report.get("summary") or {}).get("candidate_need_ids") or [])
        active = [n for n in env.get("needs", []) if n.get("need_id") in active_ids]
        sandbox_mode = self.ctx.sandbox is not None
        policy = None
        if not sandbox_mode:
            if limit_policy.tier(pid, len(active)) != "review":
                raise DecisionError(
                    f"RD-ULC-TIER-20261118: policy {pid}: {len(active)} URs. An over-limit review is accepted only in a "
                    f"pilot sandbox, or for 21-25 URs under {limit_policy.TIER_TRIAL} (a development-trial candidate "
                    "that a formal-evaluation run may not use). This count stays a blocking issue that is never waived "
                    "or reviewed away; reduce the formal URs by per-UR decisions, re-check the research scope, or "
                    "wait for the researcher's ratified rule")
            policy = limit_policy.describe(pid, len(active))
        usable = {e["evidence_id"] for e in self.ctx.memory.get("human", self.ctx.case_id, "input/evidence") or []
                  if ev.usable_for_analysis(e, self.ctx.authorization)[0]}
        errs = limit_review.validate(review, active_needs=active, ur_details=env.get("ur_details") or [],
                                     usable_evidence_ids=usable, other_open_issues=req["issues"],
                                     reviewer_role=dec["reviewer_role"],
                                     max_count=None if sandbox_mode else limit_policy.max_reviewable(pid))
        if errs:
            raise DecisionError("over-limit review refused:\n- " + "\n- ".join(errs))
        return limit_review.record(review, active_needs=active, needs_ref=ref, decided_at=dec["decided_at"],
                                   request_id=req["request_id"], policy=policy)

    def _validate_inputs(self, payload: dict, dec: dict, gate: str | None = None, req: dict | None = None) -> dict:
        human = self.ctx.memory.view("human")
        out = {}
        allowed = {"importance_records", "importance_review", "soc_weights_approval", "integration_weights_approval",
                   "method_decision", "soc_rating_review", "limit_review",
                   # engine 0.11.0 (v0.10.9-dev): FORMAL participant ratings and the approved aggregation procedure
                   "participant_soc_ratings", "soc_aggregation_approval"}
        unknown = set(payload) - allowed
        if unknown or not payload:
            raise DecisionError(f"provide_input payload keys must be among {sorted(allowed)}")
        for key in payload:  # engine 0.15.0 (R3 B3): pre-registered, never supplied during an R3 run
            problem = rules_r3.input_problem(self.ctx.config, key)
            if problem:
                raise DecisionError(problem)
        if "limit_review" in payload:
            if len(payload) != 1:
                raise DecisionError("limit_review is sent on its own (one decision answers one request)")
            return {limit_review.REVIEW_KEY: self._validate_limit_review(payload["limit_review"], dec, gate, req)}
        if "importance_records" in payload:
            recs = []
            for r in payload["importance_records"]:
                r = dict(r)
                r.setdefault("provenance", "human_entry")
                r.setdefault("rater_role", dec["reviewer_role"])
                r.setdefault("rated_at", dec["decided_at"])
                errs = validate_named("importance_record", r)
                if errs:
                    raise DecisionError(f"importance record invalid: {errs}")
                recs.append(r)
            out["human/importance"] = list(human.get("human/importance") or []) + recs
        if "importance_review" in payload:
            recs = self._validate_importance_review(payload["importance_review"], dec, human)
            out["human/importance"] = list(out.get("human/importance") or human.get("human/importance") or []) + recs
        for kind, key in (("soc_weights", "soc_weights_approval"), ("integration_weights", "integration_weights_approval")):
            if key in payload:
                out[WEIGHT_KEYS[kind]] = _validate_weight_approval(payload[key], kind)
        if "method_decision" in payload:
            md = _validate_method_decision(payload["method_decision"])
            problem = ranking_policy.method_problem(self.ctx.config, md["method"])
            if problem:  # handbook v0.10.7+ / formal evaluation: M primary (RD-V0107-20261117, RD-RANKING-STAGE-20261122)
                raise DecisionError(problem + " The G4 decision approves the primary M ranking with its weights and "
                                    "method version and records the design team's trade-offs (design_goal / reason).")
            out["human/method_decision"] = md
        if "soc_rating_review" in payload:
            out[soc_review.KEY] = self._validate_soc_review(payload["soc_rating_review"], dec, gate)
        if "participant_soc_ratings" in payload or "soc_aggregation_approval" in payload:
            out.update(self._validate_participant_inputs(payload, dec, gate, human))
        return out

    def _validate_participant_inputs(self, payload: dict, dec: dict, gate: str | None, human) -> dict:
        """Engine 0.11.0 (v0.10.9-dev): FORMAL case evaluation - SOC ratings from actual study participants, kept as
        imported, and the research team's approved aggregation procedure. Accepted at G3 of an explicitly FORMAL run
        only; a simulated decision can never carry them."""
        from . import participant_ratings
        if not evaluation_mode.participant_ratings_required(self.ctx.config, self.ctx.sandbox is not None):
            raise DecisionError("participant SOC ratings belong to an explicitly FORMAL run (evaluation_mode FORMAL); "
                                "a DEVELOPMENT run tests the workflow with labelled simulated values instead")
        if gate != "G3":
            raise DecisionError("participant SOC ratings / the aggregation procedure are entered at G3")
        if evaluation_mode.is_simulated_decision(dec):
            raise DecisionError("a simulated decision can never enter participant ratings or approve their aggregation")
        reqs, _ = approved_requirements(human)
        active = [r["requirement_id"] for r in reqs]
        out = {}
        try:
            if "participant_soc_ratings" in payload:
                doc = participant_ratings.validate_import(payload["participant_soc_ratings"], active)
                doc.update(imported_at=dec["decided_at"], reviewer_id=dec["reviewer_id"],
                           reviewer_role=dec["reviewer_role"], request_id=dec["request_id"])
                out[participant_ratings.RATINGS_KEY] = doc
            if "soc_aggregation_approval" in payload:
                out[participant_ratings.AGGREGATION_KEY] = participant_ratings.validate_aggregation(
                    payload["soc_aggregation_approval"])
        except participant_ratings.ParticipantRatingError as exc:
            raise DecisionError(f"participant SOC input refused: {exc}") from exc
        return out

    def _validate_importance_review(self, items, dec: dict, human) -> list:
        """RD-G2IMP-20261113: a person's decision on the AI importance candidate of each UR.
        accept   -> the candidate score becomes k_i (provenance ai_candidate_accepted, source ai_estimate,
                    review_status human_accepted); only a valid or needs_review candidate can be accepted.
        override -> the person's own 1–5 score with a note (provenance human_entry, source human_reviewed).
        Nothing is filled for a UR left out; a UR the research team already rated cannot be changed here."""
        if not isinstance(items, list) or not items:
            raise DecisionError("importance_review must be a non-empty list of {need_id, action, score?, note?}")
        entry = human.get_entry("stage2/importance")
        needs = {n["need_id"]: n for n in approved_needs(human)}
        usable = {e["evidence_id"] for e in (human.get("input/evidence") or [])
                  if ev.usable_for_analysis(e, self.ctx.authorization)[0]}
        offered = {e for n in needs.values() for e in n.get("evidence_ids") or []}
        user_rated = {r["need_id"] for r in human.get("input/importance_records") or []}
        res = importance.assess(entry["payload"] if entry else None, list(needs), needs, usable & offered, user_rated,
                                rules_v0108.is_v0108(self.ctx.config))
        ref = {"key": "stage2/importance", "version": entry["version"]} if entry else None
        recs, seen = [], set()
        for it in items:
            nid, action = it.get("need_id"), it.get("action")
            if nid not in needs:
                raise DecisionError(f"importance_review: {nid!r} is not an approved UR")
            if nid in user_rated:
                raise DecisionError(f"importance_review: {nid} already has a rating from the research team")
            if nid in seen:
                raise DecisionError(f"importance_review: {nid} listed twice")
            seen.add(nid)
            v = res["per_need"].get(nid) or {"state": "absent", "problems": [], "proposal": None}
            note = (it.get("note") or "").strip()
            if action == "accept":
                if v["state"] not in ("valid", "flagged"):
                    raise DecisionError(f"importance_review: the AI candidate for {nid} is {v['state']} "
                                        f"{v['problems']}; it cannot be accepted - use action 'override' with your own score")
                recs.append(dict(importance.record_from_proposal(v["proposal"], importance.PROV_ACCEPTED, ref,
                                                                 "human_accepted", dec["reviewer_role"], dec["decided_at"],
                                                                 rubric_version=importance.rubric_version_of(
                                                                     entry["payload"] if entry else None)),
                                 review_note=note or None))
            elif action == "override":
                if not importance.is_valid_score(it.get("score")):
                    raise DecisionError(f"importance_review: {nid} needs an integer score 1-5")
                if not note:
                    raise DecisionError(f"importance_review: an override of {nid} needs a note (the reason or source)")
                p = v["proposal"] or {}
                recs.append({"need_id": nid, "score": it["score"], "source_or_protocol": note,
                             "provenance": "human_entry", "score_source": "human_reviewed",
                             "review_status": "human_override", "rater_role": dec["reviewer_role"],
                             "rated_at": dec["decided_at"],
                             "ai_candidate_score": p.get("candidate_score")
                             if importance.is_valid_score(p.get("candidate_score")) else None,
                             "proposal_ref": ref, "review_note": note})
            else:
                raise DecisionError(f"importance_review: action for {nid} must be 'accept' or 'override'")
        for r in recs:
            errs = validate_named("importance_record", r)
            if errs:
                raise DecisionError(f"importance record invalid: {errs}")
        return recs

    def _validate_soc_review(self, records, dec: dict, gate: str | None) -> dict:
        """P1 (0.4.4, RD-P1-20261109): a person's own SOC ratings at G3, bound to the
        SOC version under review. Nothing is filled for dimensions left out.

        Scope (RD-P1-20261109 was approved in a synthetic-case context; use on real cases
        is undecided): a non-synthetic case refuses this path unless the run config
        carries soc_human_rating_review_decision_id (a recorded researcher decision)."""
        meta = self.coord.mem.get("input/case_meta") or {}
        dev = evaluation_mode.is_development(self.ctx.config, self.ctx.sandbox is not None)
        all_sim = isinstance(records, list) and bool(records) and all(
            isinstance(r, dict) and rules_v0108.is_simulated_record(r) for r in records)
        # engine 0.11.0 (v0.10.9-dev): in DEVELOPMENT mode a submission of SIMULATED values only is a development test
        # input, not a person's rating; it needs no P1 decision id (a non-simulated rating still does)
        if meta.get("case_type") != "synthetic" and not self.ctx.config.get("soc_human_rating_review_decision_id") \
                and not (dev and all_sim):
            raise DecisionError("soc_rating_review on a non-synthetic case needs a recorded researcher decision: set "
                                "soc_human_rating_review_decision_id in the run config (RD-P1-20261109 covers synthetic "
                                "cases; use on real cases is still undecided)")
        if gate != "G3":
            raise DecisionError("soc_rating_review is only accepted on a G3 request")
        human = self.ctx.memory.view("human")
        entry = human.get_entry("stage3/soc")
        if entry is None:
            raise DecisionError("no SOC output to review")
        reqs, _ = approved_requirements(human)
        excluded = set((human.get("workflow/exclusions") or {}).get("G3", []))
        active = [r["requirement_id"] for r in reqs if r["requirement_id"] not in excluded]
        evidence = {e["evidence_id"]: e for e in (human.get("input/evidence") or [])}

        def evidence_ok(eid):
            item = evidence.get(eid)
            if item is None:
                return False, "not in the case evidence"
            return ev.usable_for_analysis(item, self.ctx.authorization)
        try:
            records = soc_review.validate(records, entry["payload"], active, evidence_ok,
                                          strict=rules_v0108.is_v0108(self.ctx.config),
                                          sandbox=evaluation_mode.is_development(self.ctx.config,
                                                                                 self.ctx.sandbox is not None))
        except soc_review.SOCReviewError as exc:
            raise DecisionError(f"SOC rating review refused: {exc}") from exc
        return {"soc_ref": {"key": "stage3/soc", "version": entry["version"]}, "request_id": dec["request_id"],
                "decided_at": dec["decided_at"], "reviewer_id": dec["reviewer_id"],
                "reviewer_role": dec["reviewer_role"], "channel": dec.get("channel"),
                "instruction_sha256": (dec.get("provenance") or {}).get("instruction_sha256"),
                "records": records}

    # ------------------------------------------------------------- reporting
    def summary(self) -> dict:
        st = self.state()
        v = self.ctx.memory.view("human")
        pri = v.get("stage4/prioritization")
        final = v.get("stage4/final_selection")
        return {"run_dir": str(self.run_dir), "case_id": self.ctx.case_id, "condition": self.ctx.condition_id,
                "phase": st["phase"], "status": st["status"], "gate_attempts": st["gate_attempts"],
                "pending_agent_tasks": st.get("pending_tasks", []),
                "waiting_user_rating": st.get("waiting_user_rating") if st["status"] == "waiting_user_rating" else None,
                "waiting_safety_review": st.get("waiting_safety_review") if st["status"] == "waiting_safety_review"
                else None, "stop": st.get("stop"), "legal_stages": st.get("legal_stages"),
                "execution_failure": st.get("execution_failure"),
                "open_requests": [{"request_id": r["request_id"], "gate": r["gate_id"], "kind": r["kind"],
                                   "issues": [f"{i['code']}:{i['subject']}" for i in r["issues"]],
                                   "allowed": r["allowed_decisions"]} for r in self.requests()],
                "final_method": pri.get("final_method") if pri else None,
                "final_order": final["ordered_requirement_ids"] if final else None,
                "rankings": pri["requirements"] if pri else None}
