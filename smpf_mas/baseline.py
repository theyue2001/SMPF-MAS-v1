"""Condition A: single-LLM baseline (08/04).

One agent ('single_llm', Claude Code subagent smpf-single-llm) completes the four
stages in order with the SAME Shared Memory, Execution Log, Structured I/O
hand-off validator, deterministic calculator, input bundle and pre-registered
human settings as condition B. It has no independent QC, no Stage Gates, no
coordinator and no conditional human escalation; a hand-off or calculation
failure ends the run as 'failed'.

The run is resumable: when a Claude Code subagent task is pending it pauses
with status 'awaiting_agent' and continues on the next advance().

Engine 0.10.1: a run created with handbook_rules v0.10.7 / v0.10.8 uses the same Structured I/O as B under those
rules - the k candidates come from the assess_importance task (stage2_importance), translate_qfd gets the v0.10.7
inputs and output keys, and under v0.10.8 the same independent exact verification and descriptive robustness
analysis run after Steps 12-13 (stage4_checks). Legacy (v0.10) runs keep their original step list unchanged. A still
has no Gate: none of the G1-G4 checks run, and a calculation or verification failure ends the run as 'failed'.
"""
from __future__ import annotations

from pathlib import Path

from . import calc, handoff, rating_input, rules_v0107, rules_v0108
from . import sandbox_simulated_soc as _sim_soc
from .agents.backends import AgentTaskPending, backend_from_spec
from .agents.domain import (Agent, ContextAnalyst, ImportanceAssessor, NeedStructurer, QFDTranslator, SOCEvaluator,
                            build_prioritization)
from .cases import CaseInput
from .util import read_json, write_json
from .views import human_importance, latest_weight_approval

AGENT = "single_llm"
STEPS = ("stage1_context", "stage1_needs", "stage1_handoff", "stage2", "stage2_calc", "stage3", "stage3_calc",
         "stage4")  # legacy (handbook v0.10) runs; kept byte-identical
V0107_STEPS = ("stage1_context", "stage1_needs", "stage1_handoff", "stage2_importance", "stage2", "stage2_calc",
               "stage3", "stage3_calc", "stage4")


def steps_for(config: dict | None) -> tuple:
    """Engine 0.10.1: condition A's step list for the run's rule set (fixed at run creation by run.json config).
    Engine 0.16.0 (R3 B4, R09): no AI k candidates - the Step-5 list goes out after stage 1 (r3_k_export), Step 8
    waits for the users' consensus k and Step 10 for their SOC consensus, exactly as in B1."""
    if not rules_v0107.is_v0107(config):
        return STEPS
    steps = V0107_STEPS + (("stage4_checks",) if rules_v0108.is_v0108(config) else ())
    from . import rules_r3
    if rules_r3.is_r3(config):
        steps = tuple("r3_k_export" if s == "stage2_importance" else s for s in steps)
        # engine 0.18.0 (R3 B6): self-check and local self-revision after each analysis stage (A rule steps 2-5), and
        # the shared mandatory safety review before completion (A6)
        out = []
        for s in steps:
            out.append(s)
            if s == "stage1_needs":
                out.append("stage1_selfcheck")
            elif s == "stage2":
                out.append("stage2_selfcheck")
        steps = tuple(out) + ("r3_safety_review",)
    return steps


def _r3(ctx) -> bool:
    from . import rules_r3
    return rules_r3.is_r3(ctx.config)


class _Fail(Exception):
    def __init__(self, stage, reason):
        super().__init__(reason)
        self.stage, self.reason = stage, reason


class _Stop(Exception):
    """Engine 0.18.0 (R3 B6): a conditional stop (D04 T02 / T03 / development cap, or a safety review that blocks):
    the legal results so far are kept and the release is partial or blocked; nothing is filled in."""
    def __init__(self, stage, reason, detail, keys=()):
        super().__init__(detail)
        self.stage, self.reason, self.detail, self.keys = stage, reason, detail, list(keys)


LEGAL_AFTER = (("stage1", "stage1_handoff"), ("stage2", "stage2_calc"), ("stage3", "stage3_calc"),
               ("stage4", "stage4_checks"))


def legal_stages(done) -> list:
    return [stage for stage, step in LEGAL_AFTER if step in (done or [])]


class BaselineRun:
    def __init__(self, run_dir, ctx):
        self.run_dir, self.ctx = Path(run_dir), ctx
        self.v = ctx.memory.view(AGENT)
        self.state_path = self.run_dir / "baseline_state.json"
        self.steps = steps_for(ctx.config)

    @classmethod
    def create(cls, case: CaseInput, backend, config: dict | None = None, runs_dir="runs") -> "BaselineRun":
        from .workflow import init_run  # local import avoids a cycle
        run_dir, ctx = init_run(case, "A", backend, config or {}, runs_dir)
        run = cls(run_dir, ctx)
        run._save({"status": "running", "done": [], "pending_tasks": [], "result": None})
        return run

    @classmethod
    def open(cls, run_dir, backend=None) -> "BaselineRun":
        from .workflow import open_context
        return cls(run_dir, open_context(run_dir, backend))

    def _load(self) -> dict:
        return read_json(self.state_path)

    def _save(self, st: dict) -> None:
        write_json(self.state_path, st)

    def state(self) -> dict:
        return self._load()

    # ------------------------------------------------------------ steps
    def _checked(self, key: str) -> dict:
        payload = self.v.get(key)
        from . import rules_r3
        errs = handoff.validate(key, payload, r3=rules_r3.is_r3(self.ctx.config),
                                agg=rating_input.is_independent(self.ctx.config))
        if isinstance(payload, dict):  # 0.14.0: a wrongly shaped answer (normalize_needs_payload) is a hand-off error
            errs += list(payload.get("format_errors") or [])
        self.ctx.log.event("handoff_validation", stage=key.split("/")[0], agent_id=AGENT,
                           status="ok" if not errs else "invalid", details={"key": key, "errors": errs[:20]})
        if errs:
            raise _Fail(key.split("/")[0], f"{key} failed hand-off validation")
        return payload

    def _missing_k_reasons(self, missing) -> dict:
        """{need_id: {candidate_status, note}} from the importance proposals (no score is read or returned)."""
        entry = self.v.get_entry("stage2/importance")
        by_id = {p.get("need_id"): p for p in ((entry or {}).get("payload") or {}).get("proposals") or []
                 if isinstance(p, dict)}
        out = {}
        for nid in missing or []:
            p = by_id.get(nid)
            out[nid] = {"candidate_status": p.get("status") if p else "no_proposal",
                        "note": ((p or {}).get("uncertainty_note") or "")[:300] or None}
        return out

    def _step(self, step: str) -> None:
        ctx, v = self.ctx, self.v
        if step == "stage1_context":
            ContextAnalyst(ctx, AGENT).run()
        elif step == "stage1_needs":
            NeedStructurer(ctx, AGENT).run()
        elif step == "stage1_handoff":
            self._checked("stage1/context_analysis")
            self._checked("stage1/needs")
        elif step in ("stage1_selfcheck", "stage2_selfcheck"):  # engine 0.18.0 (R3 B6)
            self._self_check_loop(step.split("_")[0])
        elif step == "r3_safety_review":  # engine 0.18.0 (R3 B6, A6); 0.36.0: recorded, never waited for
            from . import safety_review
            rows = safety_review.states(ctx.memory.view("deterministic_calculator"), "A")
            open_ = safety_review.open_items(rows)
            # RESEARCH-OUTPUT RULE (researcher direction 2026-12-15): the run does not wait for, or stop on, a mandatory
            # review; unresolved items are listed in the check, the release record and the outputs, never hidden
            ctx.log.event("safety_review_check", stage="stage4", agent_id="deterministic_check",
                          status="open_items_marked" if open_ else "ok",
                          details={"reviews": [{k: r[k] for k in ("requirement_id", "category", "status")} for r in rows],
                                   "release_effect": "none (research output, engine 0.36.0); not a passed review"})
        elif step == "stage2_importance":  # 0.10.1 (v0.10.7 G2-01 in B): k candidates in their own task
            ImportanceAssessor(ctx, AGENT).run()
        elif step == "r3_k_export":  # engine 0.16.0 (R3 B4, A3): the Step-5 list goes out; DRs form meanwhile
            from . import consensus
            from .util import now_iso
            consensus.ensure_export(ctx, self.run_dir, 5,
                                    consensus.step_items(5, QFDTranslator(ctx, AGENT)._needs()), now_iso())
        elif step == "stage2_calc" and _r3(ctx):  # engine 0.16.0 (R3 B4, R09): k only from the users' consensus
            from . import consensus
            from .util import now_iso
            env2 = v.get("stage2/requirements")
            needs2 = QFDTranslator(ctx, AGENT)._needs()
            k = consensus.k_ready(ctx, self.run_dir, needs2, now_iso())  # raises ConsensusWaiting
            indep = rating_input.is_independent(ctx.config)
            if indep:  # G2-equivalent rating-input validation, the same function B1's gate runs (0.31.0)
                self._rating_input_stop(5, k, [n["need_id"] for n in needs2])
            c2 = calc.compute_qfd(needs2, env2["requirements"], [], k, self._excluded_drs(), ai_importance=[],
                                  decimal_inputs=indep)  # 0.33.0 (R-A2): the DRs A handed over as invalid leave the set
            v.put("stage2/qfd_calc", c2)
            ctx.log.event("calculation", stage="stage2", status=c2["status"], model_version="deterministic:smpf_scoring",
                          error=c2["error"], details={"step": "8-9", "k_source": "user_consensus"})
            if c2["status"] != "ok":
                raise _Fail("stage2", f"QFD calculation: {c2['status']} {c2.get('error') or ''} "
                                      f"missing_rel={c2['relations_missing'][:5]}")
        elif step == "stage3" and _r3(ctx):  # engine 0.16.0 (R3 B4): the users' SOC consensus, no AI rating
            from . import consensus
            from .util import now_iso
            c2 = v.get("stage2/qfd_calc")
            active = set(c2["active_requirement_ids"])
            reqs = [r for r in v.get("stage2/requirements")["requirements"] if r["requirement_id"] in active]
            consensus.soc_stage(ctx, self.run_dir, QFDTranslator(ctx, AGENT)._needs(), reqs, now_iso())
            if rating_input.is_independent(ctx.config):  # G3-equivalent rating-input validation (0.31.0)
                self._rating_input_stop(10, consensus.soc_used_records(ctx.memory.view(consensus.ACTOR),
                                                                       QFDTranslator(ctx, AGENT)._needs(), reqs),
                                        [r["requirement_id"] for r in reqs])
            self._checked("stage3/soc")
        elif step == "stage2":
            QFDTranslator(ctx, AGENT).run()
            if not _r3(ctx):  # R3: the self-check loop validates and revises (engine 0.18.0)
                self._checked("stage2/requirements")
        elif step == "stage2_calc":
            env2 = v.get("stage2/requirements")
            # Same resolution path as B. human/importance stays empty in A because the
            # baseline has no in-run human escalation through which k_i could be added.
            from .workflow import ai_importance_records  # late import: workflow imports this module's peers
            needs2 = QFDTranslator(ctx, AGENT)._needs()
            # 0.5.0: same k_i resolution as B (user rating > human entry; AI candidate lowest). Condition A has no
            # in-run reviewer, so only a `valid` candidate is used, labelled unreviewed_single_llm; an abstained,
            # flagged or invalid one stays missing and the QFD calculation fails (nothing is filled).
            ai_k = ai_importance_records(ctx, v, needs2)
            # fix branch (pilot sandbox only): labelled SIMULATED k for the URs A has no k for; [] for every ordinary run
            from . import sandbox_simulated_importance as _sim
            try:
                ai_k = ai_k + _sim.load_for_run(self.run_dir, ctx.condition_id)
            except Exception as exc:  # noqa: BLE001 - an altered or misplaced record file stops the run, never feeds k
                raise _Fail("stage2", f"simulated k records refused: {exc}") from exc
            c2 = calc.compute_qfd(needs2, env2["requirements"], v.get("input/importance_records"),
                                  human_importance(v), [], ai_importance=ai_k)
            v.put("stage2/qfd_calc", c2)
            ctx.log.event("calculation", stage="stage2", status=c2["status"], model_version="deterministic:smpf_scoring",
                          error=c2["error"], details={"step": "8-9"})
            if c2["status"] != "ok":
                # Round 9 (RD-R9-ROOTCAUSE) + ENG-RC-DIAG-20261123 (merged on dev/r3-integration): say WHY, in the
                # record. This is the designed outcome of condition A (OD-12, OD-28: only `valid` AI candidates count;
                # flagged / abstained / invalid stay missing, nothing is filled), not a software fault. The event names
                # each missing k's own candidate status and reason (never its score); the message adds the state counts
                # and the rule.
                from .workflow import ai_importance_state_counts
                st = ai_importance_state_counts(ctx, v, needs2)
                note = (f" | k candidate states={st} (valid=used; flagged=needs_review with a score, NOT used; "
                        f"abstain/invalid/absent=missing). Designed condition-A outcome (OD-12/OD-28), no value filled"
                        if st is not None else "")
                why = self._missing_k_reasons(c2["importance_missing"])
                ctx.log.event("importance_missing_detail", stage="stage2", status="failed", agent_id=AGENT,
                              details={"missing_k": c2["importance_missing"], "reasons": why,
                                       "policy": "condition A uses only `valid` candidates; needs_review, abstain and "
                                                 "invalid ones are never turned into k (importance.py, OD-25/OD-28)"})
                raise _Fail("stage2", f"QFD calculation: {c2['status']} {c2.get('error') or ''} "
                                      f"missing_k={c2['importance_missing']} missing_rel={c2['relations_missing'][:5]} "
                                      f"candidate_status={ {u: r['candidate_status'] for u, r in why.items()} }{note}")
        elif step == "stage3":
            SOCEvaluator(ctx, AGENT).run()
            self._checked("stage3/soc")
        elif step == "stage3_calc":
            env3, c2 = v.get("stage3/soc"), v.get("stage2/qfd_calc")
            w = latest_weight_approval(v, "soc_weights")
            # fix branch (pilot sandbox only): labelled SIMULATED cells for the SOC dimensions A abstained on; None for
            # every ordinary run, whose calculation is exactly as before
            sim_doc = self._simulated_soc()
            indep = rating_input.is_independent(ctx.config)
            exact = None
            if indep:
                from . import consensus
                act = set(c2["active_requirement_ids"])
                exact = consensus.soc_ratings_exact(
                    ctx.memory.view("deterministic_calculator"), QFDTranslator(ctx, AGENT)._needs(),
                    [r for r in v.get("stage2/requirements")["requirements"] if r["requirement_id"] in act])
            c3 = calc.compute_soc(env3["assessments"], c2["active_requirement_ids"], w["weights"] if w else None,
                                  reviews=None if sim_doc is None else _sim_soc.reviews_of(sim_doc),
                                  decimal_inputs=indep, ratings_exact=exact)
            if sim_doc is not None:
                _sim_soc.label_result(c3, sim_doc)
            v.put("stage3/soc_calc", c3)
            ctx.log.event("calculation", stage="stage3", status=c3["status"], model_version="deterministic:smpf_scoring",
                          error=c3["error"], details={"step": "10-11"})
            if c3["status"] != "ok":
                raise _Fail("stage3", f"SOC calculation: {c3['status']} {c3.get('error') or ''} missing={c3['missing']}")
        elif step == "stage4":
            ab = latest_weight_approval(v, "integration_weights")
            if ab is None:
                raise _Fail("stage4", "alpha/beta not pre-approved (condition A has no human escalation)")
            c2, c3 = v.get("stage2/qfd_calc"), v.get("stage3/soc_calc")
            out = build_prioritization(ctx.case_id, c2["q"], c3["s"], ab["weights"], v.get("human/method_decision"))
            v.put("stage4/prioritization", out["prioritization"])
            self._checked("stage4/prioritization")
            if out["final_selection"]:
                v.put("stage4/final_selection", out["final_selection"])
            Agent(ctx, AGENT).record_run("stage4/prioritization", "proposed", [],
                                        model_version="deterministic:smpf_scoring",
                                        prompt_version="n/a (rule-based)", provenance="deterministic_calculator")
        elif step == "stage4_checks":  # 0.10.1: the v0.10.8 Step 12-13 verification + robustness B runs before G4
            self._stage4_checks()

    def _run_step(self, step: str) -> None:
        """Engine 0.34.0: an export refused by the shared cap is a legal stop before the question list (not a failure)."""
        from . import r3_count_cap
        try:
            self._step(step)
        except r3_count_cap.CountCapExceeded as exc:
            stage = {"r3_k_export": "stage1", "stage2_calc": "stage2", "stage3": "stage3"}.get(step, "stage2")
            self.ctx.log.event("r3_count_cap_stop", stage=stage, agent_id="deterministic_check", status="stopped",
                               details={"step": step, "before_question_list": True, "reason": str(exc)[:300]})
            raise _Stop(stage, r3_count_cap.STOP_REASON, str(exc)) from exc

    def _rating_input_stop(self, step: int, used: list, expected_ids: list) -> None:
        """Engine 0.31.0: A's equivalent of the G2 (step 5) / G3 (step 10) rating-input checks - the same function B1's
        gate runs (rating_input.input_problems). A has no gate agent: a problem stops the run with the exact reason."""
        ctx = self.ctx
        probs = rating_input.input_problems(
            step, used, ctx.config, case_id=ctx.case_id, run_id=ctx.run_id, condition=ctx.condition_id,
            expected_ids=expected_ids, mode=ctx.config.get("evaluation_mode") or "DEVELOPMENT")
        if probs:
            ctx.log.event("rating_input_check", stage=f"step{step}", status="blocked",
                          details={"problems": probs[:20], "same_function_as_b1_gate": True})
            raise _Fail(f"stage{2 if step == 5 else 3}", "rating input check failed: " + "; ".join(
                f"{p['code']} {p['item']}" for p in probs[:8]))
        ctx.log.event("rating_input_check", stage=f"step{step}", status="ok",
                      details={"items": len(used), "same_function_as_b1_gate": True})

    def _offered(self) -> dict:
        usable, _ = Agent(self.ctx, AGENT).usable_evidence()
        return {e["evidence_id"]: e for e in usable}

    def _hard_findings(self, stage: str) -> list:
        """The shared hard validation of A's current stage output: hand-off schema and the R3 candidate rules (the
        same functions B1's G1 / G2 run). Every non-informational finding is an issue A must revise (engine 0.18.0;
        0.17.0 stopped the run instead)."""
        from . import r3_audit
        from .agents.domain import SELF_STAGE_KEY
        ctx, v = self.ctx, self.v
        key = SELF_STAGE_KEY[stage]
        env = v.get(key) or {}
        out = [{"code": "SCHEMA_INVALID", "severity": "return", "subject": key, "message": e, "evidence_ids": []}
               for e in handoff.validate(key, env, agg=rating_input.is_independent(ctx.config))
               + list(env.get("format_errors") or [])]
        from . import r3_gov, r3_v2
        if stage == "stage1":
            active = [n for n in env.get("needs") or [] if n.get("status") != "abstain"]
            found = r3_audit.g1_findings(env, active, self._offered(), ctx.config,
                                         core_criteria=v.get("input/core_need_criteria"))  # 0.21.0 (C-1b)
            if r3_v2.is_v2(ctx.config):  # engine 0.27.0 (R-8 / C2 / C4): A has no researcher, so no C4 records
                found += r3_gov.tagged(r3_v2.map_findings(env, {n.get("need_id") for n in active}, self._offered(),
                                                          v.get("input/core_need_criteria") or [], [], []), ctx.config)
        else:
            needs = {n["need_id"]: n for n in QFDTranslator(ctx, AGENT)._needs()}
            act = {r["requirement_id"] for r in env.get("requirements") or []}
            found = r3_audit.g2_findings(env, needs, act, set(), self._offered(), ctx.config,
                                         r3_audit.core_map(v.get("stage1/needs"), ctx.config), condition="A")
            from . import r3_lifecycle  # 0.21.0 (C-2b): nobody confirms a downgrade in A, so it stays an open issue
            found += r3_lifecycle.downgrade_findings("stage2", env, v.get, ctx.config)
            sc_ = env.get("r3_revision_scope")
            if r3_v2.is_v2(ctx.config) and isinstance(sc_, dict):  # engine 0.27.0 (C6): assumption lineage
                ref = sc_["base_ref"]
                found += r3_gov.tagged(r3_v2.lineage_findings(v.get(ref["key"], ref["version"]), env, ctx.config),
                                       ctx.config)
        rec = r3_audit.ruleset_record(ctx.config)
        rows = [{"code": c, "severity": sev, "subject": subj, "rule": r3_audit.RULE_OF_CODE.get(c), "message": m[:300]}
                for c, sev, subj, m, _w, _c, _e in found]
        ctx.log.event("r3_shared_check", stage=stage, agent_id="deterministic_check",
                      status="ok" if not [r for r in rows if r["severity"] != "info"] and not out else "issues",
                      details={"ruleset_id": rec["ruleset_id"], "ruleset_status": rec["status"],
                               "params_sha256": rec["params_sha256"], "findings": rows[:60],
                               "schema_errors": len(out)})
        out += [{"code": c, "severity": sev, "subject": subj, "message": m, "evidence_ids": list(e),
                 **({"detail": ct} if isinstance(ct, dict) and c.startswith("R3_UR_CLAIM") else {})}
                for c, sev, subj, m, _w, ct, e in found if sev != "info"]
        for i in out:
            i["issue_key"] = f"{stage}:{i['code']}:{i['subject']}"
            i["source"] = "shared_validation"
        from . import r3_count_cap  # engine 0.34.0: the shared 10 / 20 cap (opt-in config key `count_cap`)
        if r3_count_cap.configured(ctx.config):
            items = env.get("needs" if stage == "stage1" else "requirements") or []
            n_active = len([x for x in items if isinstance(x, dict) and x.get("status") != "abstain"])
            ver1 = v.latest_version(key)
            have = {i["issue_key"] for i in out}  # engine 0.35.0: the shared findings carry the "exceeded" issue already
            out += [i for i in r3_count_cap.hard_issues(stage, env, n_active, v.get(key, 1) if ver1 and ver1 > 1
                                                        else None, ctx.config) if i["issue_key"] not in have]
        return out

    def _v1_d04(self, stage: str, env: dict, issues: list, sc: dict) -> dict:
        """Engine 0.26.0 (R3-CANDIDATE-RULES-v1, C-8 shared part): the self-revision rounds of A under the same
        concern identities, semantic states, S1 / S3 and automatic budgets as B1 (A has no person: no S2, no person
        budget, no extension)."""
        from . import r3_gov, r3_lifecycle
        from .r3_audit import params
        p = params(self.ctx.config)
        h = sc["history"][-1]
        h["origin"] = "initial" if h["round"] == 0 else "self_revision"
        h["concerns"] = r3_gov.open_concerns(stage, [dict(i, waivable=False) for i in issues])
        prev = sc["history"][-2] if len(sc["history"]) > 1 else None
        h["scope_concerns"] = list((prev or {}).get("concerns") or []) if prev else []
        if stage == "stage2":
            cats = r3_gov.categories_of(env, self.ctx.config)
            fps = {}
            for s in sorted({r.get("requirement_id") for r in env.get("requirements") or []}
                            | {"roof:" + "~".join(sorted((x["requirement_a"], x["requirement_b"])))
                               for k in ("dr_conflicts", "roof") for x in env.get(k) or []
                               if isinstance(x, dict) and x.get("requirement_a") and x.get("requirement_b")}):
                fp = r3_gov.fingerprints(env, s, cats, {})
                fps[s] = {k: fp[k] for k in ("state", "label", "design", "evidence", "text")}
            h["fps"], h["states"] = fps, {s: fp["state"] for s, fp in fps.items()}
            h["changes"] = {s: r3_gov.change_classes((prev or {}).get("fps", {}).get(s) if prev else None, fp)
                            for s, fp in fps.items()}
        else:
            h.setdefault("states", {})
        if not h["open"]:
            return {"decision": "T01", "keys": [], "reason": "every necessary condition passes"}
        hist = sc["history"]
        total = sum(len([x for x in s_.get("history") or [] if x.get("round", 0) > 0])
                    for s_ in (self._st.get("self_check") or {}).values())
        b = r3_gov.budget(hist, p, None, total)
        trig = [t for t in r3_gov.triggers(hist, p) if t["trigger"] == "S1"]
        why = []
        if trig:
            return {"decision": "S1", "keys": list(h["open"]), "reason": f"S1 semantic cycle {trig}"}
        if b["window_auto"] >= b["window_cap"]:
            why.append(f"{b['window_auto']} self-revision rounds (limit {b['window_cap']})")
        for c in h["concerns"]:
            if b["concern_auto"].get(c, 0) >= b["concern_auto_cap"]:
                why.append(f"{c}: {b['concern_auto'][c]} rounds")
            if r3_gov.max_state_entries(b, r3_gov.concern_subject(c)) >= b["state_entries_cap"]:
                why.append(f"{r3_gov.concern_subject(c)} entered one state {b['state_entries_cap']} times")
        if b["gate_total"] >= b["gate_cap"] or total >= b["run_cap"]:
            why.append(f"{b['gate_total']} rounds in {stage} (limit {b['gate_cap']}), {total} in the run "
                       f"(limit {b['run_cap']})")
        if why:
            return {"decision": "BUDGET", "keys": list(h["open"]), "reason": "C-8 budget: " + "; ".join(why)}
        n = p["stagnation_rounds"]
        if len(hist) >= n + 1 and not r3_gov.progressed(hist, p):
            stuck = set(hist[-(n + 1)]["concerns"])
            for x in hist[-n:]:
                stuck &= set(x["concerns"])
            if stuck:
                return {"decision": "T02", "keys": sorted(stuck),
                        "reason": f"{sorted(stuck)} open over {n} rounds without substantive progress (S3)"}
        if p["cycle_detection"] and len(hist) >= 3 and hist[-1]["content_sha"] != hist[-2]["content_sha"] and \
                hist[-1]["content_sha"] in {x["content_sha"] for x in hist[:-2]}:
            return {"decision": "T03", "keys": list(h["open"]), "reason": "content returns to an earlier version"}
        return {"decision": "continue", "keys": list(h["open"]), "reason": "open issues; budget left"}

    def _reviewed(self, stage: str):
        """Engine 0.29.1 (ENG-B15-02): the versions A's self-check reviewed, from the run's own self-check history (a
        round is recorded only after a complete, valid self-check of that version; A's memory view writes selfcheck/
        but does not read it, and no permission changes). A checks every stored version before revising it, so the
        P-2 / P-4 baseline is the version it revised from, as before."""
        from . import r3_v3
        from .agents.domain import SELF_STAGE_KEY
        hist = (((self._st or {}).get("self_check") or {}).get(stage) or {}).get("history") or []
        return r3_v3.versions_reviewed(SELF_STAGE_KEY[stage], [h.get("version") for h in hist])

    def _v2_after_check(self, stage: str, env: dict, ver: int, hard: list, rec: dict, sc: dict) -> tuple:
        """Engine 0.27.0 (R3-CANDIDATE-RULES-v2): stage 1 - the C1 / R-8 findings from A's own assessments and the
        carried unsupported claims (C3); stage 2 - the redesign exit (D-22 / C5) judged with A's own assessment: an
        exit replaces A's open R3_SELF_RECLASSIFY of that DR. The deterministic part equals B1's; A's judgement is not
        independent (P1), recorded as such."""
        from . import r3_audit, r3_gov, r3_lifecycle, r3_v2, r3_v3
        ctx, v = self.ctx, self.v
        assess = (rec.get("r3_v2") or {}).get("assessments")
        v3 = r3_v3.is_v3(ctx.config)  # engine 0.29.0 (D-17): the same v3 items and findings as B1
        own = []
        if stage == "stage1":
            act = {n.get("need_id") for n in env.get("needs") or [] if n.get("status") != "abstain"}
            prior = list(sc.get("v2_claims") or [])  # C3: every claim A's checks judged unsupported so far
            items = r3_v3.g1_items(env, act, v.get("input/core_need_criteria"), prior, v.get,
                                   self._reviewed(stage)) if v3 else \
                r3_v2.g1_items(env, act, v.get("input/core_need_criteria"))
            found = r3_v2.assessment_findings_g1(env, act, items, assess)
            from . import r3_idstab  # engine 0.44.0 (IDS1): the same identifier-stability check as B1's QC (A's own log is its revision_log)
            found += r3_idstab.run_check(ctx.config, "stage1", env, ver, v.get, v.get("input/evidence") or [])
            if v3:
                found += r3_v3.carried_claims(prior, env, act, [], self._offered(), assess, items)
                found += r3_v3.g1_extra_findings(items, assess)
            else:
                found += r3_v2.carried_claims(prior, env, act, [], self._offered(), assess, items)
            for f in found:
                if f[0] == r3_v2.CLAIM_UNSUPPORTED and isinstance(f[5], dict) and f[5] not in prior:
                    sc.setdefault("v2_claims", []).append(f[5])
            for c, sev, subj, m, _w, ct, e in r3_gov.tagged(found, ctx.config):
                if sev != "info":
                    own.append({"code": c, "severity": sev, "subject": subj, "message": m, "evidence_ids": list(e),
                                "source": "shared_validation", "issue_key": f"{stage}:{c}:{subj}",
                                **({"detail": ct} if isinstance(ct, dict) else {})})
            return hard, own
        found = r3_lifecycle.downgrade_findings("stage2", env, v.get, ctx.config)
        rest, exits = r3_v2.apply_exits(found, env, v.get, ctx.config, assess, set(self._offered()), [],
                                        list(rec.get("findings") or []), list(sc.get("redesign_exits") or []))
        if v3:  # engine 0.29.0 (P-2, P-4): the same items A's self-check answered
            items = r3_v3.g2_items(env, v.get, ctx.config, r3_audit.core_map(v.get("stage1/needs"), ctx.config),
                                   self._reviewed(stage))
            for c, sev, subj, m, _w, ct, e in r3_gov.tagged(r3_v3.g2_extra_findings(items, assess, env, ctx.config), ctx.config):
                own.append({"code": c, "severity": sev, "subject": subj, "message": m, "evidence_ids": list(e),
                            "source": "shared_validation", "issue_key": f"{stage}:{c}:{subj}",
                            **({"detail": ct} if isinstance(ct, dict) else {})})
        from . import r3_idstab  # engine 0.44.0 (IDS1): DR ids and the UR - DR trace in A's self-check, as in B1's QC
        _act = {n.get("need_id") for n in (v.get("stage1/needs") or {}).get("needs") or []
                if isinstance(n, dict) and n.get("status") != "abstain"}
        for c, sev, subj, m, _w, ct, e in r3_idstab.run_check(ctx.config, "stage2", env, ver, v.get, v.get("input/evidence") or [],
                                                              _act):
            if sev != "info":
                own.append({"code": c, "severity": sev, "subject": subj, "message": m, "evidence_ids": list(e),
                            "source": "shared_validation", "issue_key": f"{stage}:{c}:{subj}",
                            **({"detail": ct} if isinstance(ct, dict) else {})})
        keep = {f[2] for f in rest if f[0] == "R3_SELF_RECLASSIFY"}
        hard = [h for h in hard if not (h["code"] == "R3_SELF_RECLASSIFY" and h["subject"] not in keep)]
        known = {(e.get("requirement_id"), e.get("assumption_id"), e.get("from_version"))
                 for e in sc.get("redesign_exits") or []}
        for e in exits:
            if (e["requirement_id"], e["assumption_id"], e["from_version"]) not in known:
                sc.setdefault("redesign_exits", []).append(dict(e, version=ver))
                ctx.log.event("r3_redesign_exit", stage=stage, agent_id="deterministic_check", status="exit",
                              details=dict(e, version=ver, judged_by="A self-check (not independent)"))
        return hard, own

    def _self_check_loop(self, stage: str) -> None:
        """A rule steps 2-5 with D04 (engine 0.18.0, R3 B6). The initial version v1 stays stored; each round the same
        agent checks the current version (shared validation findings in hand), then revises locally within the R04
        scope the engine binds; a change outside the scope that A did not record as an expansion is refused and never
        becomes the stage output. T01 hands over; T02 / T03 / the development cap stop with the legal results kept."""
        from . import r3_lifecycle
        from .agents.domain import SELF_STAGE_KEY, SelfCheck, SelfCheckInvalid
        from .util import now_iso
        ctx, v = self.ctx, self.v
        st = self._st
        sc = st.setdefault("self_check", {}).setdefault(stage, {"round": 0, "phase": "check", "history": [],
                                                                "issues": {}, "expansions": [], "refused": []})
        key = SELF_STAGE_KEY[stage]
        agent = SelfCheck(ctx, AGENT)
        while sc["phase"] != "done":
            env, ver = v.get(key) or {}, v.latest_version(key)
            if sc["phase"] == "check":
                hard = self._hard_findings(stage)
                try:
                    rec = agent.check(stage, env, ver, [{k: h[k] for k in ("issue_key", "code", "subject", "message")}
                                                        for h in hard], sc["round"],
                                      prior_claims=list(sc.get("v2_claims") or []),  # 0.29.0 (v3, D17-D1)
                                      reviewed=self._reviewed(stage))  # 0.29.1 (ENG-B15-02)
                except SelfCheckInvalid as exc:
                    raise _Fail(stage, str(exc)) from exc
                own = [{"code": f["code"], "severity": "return", "subject": f["subject"], "message": f["message"],
                        "evidence_ids": list(f.get("evidence_ids") or []), "source": "self_check",
                        "issue_key": f"{stage}:{f['code']}:{f['subject']}"} for f in rec["findings"]]
                from . import r3_v2
                if r3_v2.is_v2(ctx.config):  # engine 0.27.0: the v2 assessments of A's own self-check (P1)
                    hard, own2 = self._v2_after_check(stage, env, ver, hard, rec, sc)
                    own += own2
                issues = list({i["issue_key"]: i for i in hard + own}.values())
                sc["history"].append({"round": sc["round"], "version": ver, "content_sha": r3_lifecycle.content_sha(env),
                                      "open": sorted(i["issue_key"] for i in issues),
                                      "subjects": {i["issue_key"]: r3_lifecycle.subject_hash(stage, i["subject"], env)
                                                   for i in issues}})
                for i in issues:
                    sc["issues"].setdefault(i["issue_key"], {k: i.get(k) for k in ("code", "subject", "message",
                                                                                   "severity", "evidence_ids", "source")})
                from . import r3_gov
                if r3_gov.is_v1(ctx.config):  # engine 0.26.0 (C-8): shared S1 / S3 / budgets, no person in A
                    dec = self._v1_d04(stage, env, issues, sc)
                else:
                    dec = r3_lifecycle.d04(sc["history"], ctx.config)
                ctx.log.event("d04_round", stage=stage, agent_id="revision_control", status=dec["decision"],
                              details={"round": sc["round"], "version": ver, "open": sc["history"][-1]["open"][:40],
                                       "reason": dec["reason"]})
                if dec["decision"] == "T01":
                    sc["phase"] = "done"
                    break
                from . import r3_a_handover, r3_count_cap
                cap_open = [i for i in issues if i["code"] in r3_count_cap.CODES]
                fb = self._last_valid_version(stage, sc, env, issues, cap_open) \
                    if dec["decision"] in r3_a_handover.handover_decisions(ctx.config) \
                    and r3_a_handover.version_rule(ctx.config) else None  # engine 0.35.0
                if fb:  # the stop leaves A with the LATEST version that meets the cap and the execution conditions
                    new_ver = agent.restore(stage, fb["env"], fb["version"], sc["round"])
                    ctx.log.event("r3_a_version_fallback", stage=stage, agent_id="revision_control", status="restored",
                                  details={"trigger": dec["decision"], "round": sc["round"], "from_version": ver,
                                           "restored_content_of_version": fb["version"], "stored_as_version": new_ver,
                                           "reason": fb["reason"], "open_issues_of_restored_version":
                                           [i["issue_key"] for i in fb["issues"]][:40]})
                    sc["version_fallback"] = {"trigger": dec["decision"], "round": sc["round"], "from_version": ver,
                                              "restored_content_of_version": fb["version"],
                                              "stored_as_version": new_ver, "reason": fb["reason"]}
                    env, ver = v.get(key) or {}, v.latest_version(key)
                    issues, cap_open = fb["issues"], []
                if cap_open and dec["decision"] != "continue":  # engine 0.34.0: over the shared cap, never handed over
                    detail = "; ".join(f"{i['code']}: {i['message'][:240]}" for i in cap_open)
                    ctx.log.event("r3_count_cap_stop", stage=stage, agent_id="deterministic_check", status="stopped",
                                  details={"round": sc["round"], "version": ver, "codes": [i["code"] for i in cap_open],
                                           "revision_stop": dec["decision"], "before_question_list": True})
                    raise _Stop(stage, r3_count_cap.STOP_REASON, detail, [i["issue_key"] for i in cap_open])
                if dec["decision"] in r3_a_handover.handover_decisions(ctx.config) and \
                        r3_a_handover.enabled(ctx.config):  # engine 0.28.0 (R-A1); 0.33.0 (R-A2): every stop
                    ho = r3_a_handover.decide(issues, ctx.config, r3_a_handover.valid_ids_of(stage, env))
                    rule = r3_a_handover.rule_id(ctx.config)
                    ctx.log.event("r3_a_handover", stage=stage, agent_id="revision_control",
                                  status="handover" if ho["allowed"] else "stop",
                                  details={"rule": rule, "round": sc["round"], "version": ver,
                                           "trigger": dec["decision"], "tiers": ho["tiers"],
                                           "blocking": ho["blocking"], "budget_reason": dec["reason"]})
                    if ho["allowed"]:
                        ra2 = r3_a_handover.is_ra2(ctx.config)
                        t2 = r3_a_handover.excluded_ids(stage, issues, ho["tiers"], env) if ra2 else []
                        iso = r3_a_handover.isolated_ids(stage, issues, ho["tiers"], env) if ra2 else {}
                        excl = sorted(set(t2) | set(iso))
                        record = {"rule": rule, "round": sc["round"], "version": ver,
                                  "trigger": dec["decision"], "budget_reason": dec["reason"],
                                  "limitations": r3_a_handover.limitations(issues, ho["tiers"], ctx.config),
                                  "excluded": excl}
                        if iso:  # engine 0.34.0: unresolved mandatory (T1 / T4) items, isolated with the dependency check
                            record.update(self._isolation_record(stage, env, iso, set(excl), ho["tiers"]))
                        sc["handover"] = record
                        if iso:
                            ctx.log.event("r3_a_isolation", stage=stage, agent_id="revision_control",
                                          status="isolated" if record["dependency"]["ok"] else "blocked",
                                          details={"isolated": record["isolated"],
                                                   "dependency": record["dependency"], "kept_in_record": True,
                                                   "released_as": "unresolved mandatory limit; never accepted"})
                            if not record["dependency"]["ok"]:
                                bad = record["dependency"]["problems"]
                                raise _Stop(stage, "safety_isolation_blocked",
                                            "the remaining steps depend on isolated item(s) " + ", ".join(sorted(iso))
                                            + ": " + "; ".join(f"{x['step']} {x['item']}: {x['fix']}" for x in bad[:4]),
                                            [i["issue_key"] for i in issues if ho["tiers"][i["issue_key"]]
                                             in r3_a_handover.ISOLATABLE_TIERS])
                        if excl:
                            self._record_exclusions(stage, excl, rule, dec["reason"])
                        sc["phase"] = "done"
                        break
                if dec["decision"] in r3_lifecycle.STOP_OF:
                    raise _Stop(stage, r3_lifecycle.STOP_OF[dec["decision"]], dec["reason"], dec["keys"])
                sc["pending_issues"] = issues
                sc["phase"] = "revise"
            issues = sc["pending_issues"]
            scope = r3_lifecycle.scope_of(stage, env, ver, issues, ctx.config)
            new, result = agent.revise(stage, env, ver, [{k: i.get(k) for k in ("issue_key", "code", "subject",
                                                                                 "message", "evidence_ids", "source")}
                                                         for i in issues], scope, sc["round"])
            sc["round"] += 1
            requested = r3_lifecycle.expansion_requests(new)
            if requested:  # A records its own scope expansion (R04: no governance agent, no person in A)
                sc["expansions"].append({"round": sc["round"], "items": sorted({x["item_id"] for x in requested}),
                                         "requests": requested})
                ctx.log.event("r3_scope_expansion_recorded", stage=stage, agent_id=AGENT, status="recorded",
                              details={"round": sc["round"], "requests": requested[:20]})
            viol = r3_lifecycle.scope_violations(stage, env, new, scope, {x["item_id"] for x in requested})
            if viol:
                ref = self.run_dir / "revision_refused" / f"{stage}_round{sc['round']}.json"
                ref.parent.mkdir(exist_ok=True)
                write_json(ref, new)
                sc["refused"].append({"round": sc["round"], "items": viol, "file": str(ref.relative_to(self.run_dir))})
                ctx.log.event("r3_revision_refused", stage=stage, agent_id="revision_control", status="refused",
                              details={"round": sc["round"], "out_of_scope_items": viol, "base_version": ver,
                                       "kept_version": ver, "file": sc["refused"][-1]["file"], "at": now_iso()})
            else:
                agent.store(stage, new, result, sc["round"])
            sc["phase"] = "check"

    def _version_acceptable(self, stage: str, env: dict, issues: list, cap_open: list) -> tuple:
        """Engine 0.35.0: (ok, why) - a version is usable for the later steps when it is within the shared cap and the
        existing execution conditions hold: nothing the stop cannot hand over, and an isolation (if any) whose
        dependency check passes. All program-decided; A's judgement plays no part."""
        from . import r3_a_handover
        if cap_open:
            return False, "over the shared count cap"
        ho = r3_a_handover.decide(issues, self.ctx.config, r3_a_handover.valid_ids_of(stage, env))
        if not ho["allowed"]:
            return False, "an issue the stop cannot hand over: " + ", ".join(ho["blocking"][:4])
        iso = r3_a_handover.isolated_ids(stage, issues, ho["tiers"], env)
        if iso:
            t2 = r3_a_handover.excluded_ids(stage, issues, ho["tiers"], env)
            dep = self._isolation_record(stage, env, iso, set(t2) | set(iso), ho["tiers"])["dependency"]
            if not dep["ok"]:
                return False, "the isolation of " + ", ".join(sorted(iso)) + " breaks the remaining steps"
        return True, ""

    def _last_valid_version(self, stage: str, sc: dict, env: dict, issues: list, cap_open: list):
        """Engine 0.35.0 (R-A2, `r3_a_last_valid_version`): None when the current version is usable (or none is);
        else {version, env, issues, reason} of the LATEST earlier stored version that meets the shared cap and the
        existing execution conditions."""
        from . import r3_count_cap
        from .agents.domain import SELF_STAGE_KEY
        ok, why = self._version_acceptable(stage, env, issues, cap_open)
        if ok:
            return None
        key = SELF_STAGE_KEY[stage]
        seen = {sc["history"][-1]["version"]}
        for h in reversed(sc["history"][:-1]):
            if h["version"] in seen:
                continue
            seen.add(h["version"])
            issues_h = [dict(sc["issues"][k], issue_key=k) for k in h["open"] if k in sc["issues"]]
            env_h = self.v.get(key, h["version"]) or {}
            cap_h = [i for i in issues_h if i["code"] in r3_count_cap.CODES]
            ok_h, _ = self._version_acceptable(stage, env_h, issues_h, cap_h)
            if ok_h:
                return {"version": h["version"], "env": env_h, "issues": issues_h,
                        "reason": f"the stopped version failed: {why}"}
        return None

    def _isolation_record(self, stage: str, env: dict, iso: dict, gone: set, tiers: dict) -> dict:
        """Engine 0.34.0 (R-A2): what the isolated T1 / T4 items touch and whether the remaining steps can run (program
        computed from the stored outputs; A's judgement plays no part)."""
        from . import r3_a_handover, r3_audit
        core = r3_audit.core_map(self.v.get("stage1/needs"), self.ctx.config)
        needs = QFDTranslator(self.ctx, AGENT)._needs() if stage == "stage2" else []
        dep = r3_a_handover.dependency_check(stage, env, needs, gone, core)
        return {"isolated": [dict(row, codes=iso[row["id"]], safety_status="unresolved_mandatory_limit",
                                  kept_in_record=True)
                             for row in r3_a_handover.impact_of(stage, iso, env)],
                "dependency": dep}

    def _record_exclusions(self, stage: str, excluded: list, rule: str, reason: str) -> None:
        """Engine 0.33.0 (R-A2): the invalid inputs A hands over with are listed, never hidden and never counted.
        Stage-1 URs go to the shared-memory key `stage1/exclusions` (A's need list reads it); stage-2 DRs stay in the
        handover record and leave the QFD set at stage2_calc. The excluded item itself stays in its stage output."""
        ctx = self.ctx
        if stage == "stage1":
            self.v.put("stage1/exclusions", {"excluded_need_ids": list(excluded), "rule": rule,
                                              "basis": "open evidence-fidelity (T2) issue at the stop of the "
                                                       "self-revision; A's own judgement, not independently checked"})
        ctx.log.event("r3_a_exclusion", stage=stage, agent_id="revision_control", status="excluded",
                      details={"rule": rule, "excluded_ids": list(excluded), "reason": reason[:300],
                               "kept_in_record": True})

    def _excluded_drs(self) -> list:
        h = ((((self._st or {}).get("self_check") or {}).get("stage2") or {}).get("handover") or {})
        return sorted(h.get("excluded") or [])

    def _simulated_soc(self):
        try:
            return _sim_soc.load_for_run(self.run_dir, self.ctx.condition_id)
        except Exception as exc:  # noqa: BLE001 - an altered or misplaced record file stops the run, never feeds SOC
            raise _Fail("stage3", f"simulated SOC records refused: {exc}") from exc

    def _stage4_checks(self) -> None:
        """Same functions and stored keys as workflow.run_stage4_checks, on A's own computed steps (A has no
        approvals). A verification mismatch is a calculation failure in A (B blocks G4 on it)."""
        from . import robustness, verify_calc
        ctx, v = self.ctx, self.v
        dc = ctx.memory.view("deterministic_calculator")
        c2, c3, pri = v.get("stage2/qfd_calc"), v.get("stage3/soc_calc"), v.get("stage4/prioritization")
        ver = verify_calc.verify(c2, c3, pri)
        ver["prioritization_ref"] = {"key": "stage4/prioritization", "version": v.latest_version("stage4/prioritization")}
        dc.put("stage4/calc_verification", ver)
        rob = None
        if pri.get("status", "ok") == "ok" and c2 and c3 and c3.get("s") is not None:
            # simulated SOC values exist only in a pilot sandbox of a MAS run; condition A never has any
            sim_doc = self._simulated_soc()  # simulated SOC cells exist only in a sandbox fill of A (labelled, never a result)
            from . import rules_r3  # engine 0.15.0: R3 has the fixed D02 sets, others the config's explicit list
            rob = robustness.analyse(c2, c3, pri, rules_r3.sensitivity_alphas(ctx.config),
                                     simulated_drs=set() if sim_doc is None else set(sim_doc["requirement_ids"]))
            rob["prioritization_ref"] = ver["prioritization_ref"]
            dc.put("stage4/robustness", rob)
        from . import r3_idstab  # engine 0.44.0 (IDS1, G4): the same deterministic trace as B1's G4 check, on A's own outputs
        trace = []
        if r3_idstab.enabled(ctx.config):
            _needs = [n for n in (v.get("stage1/needs") or {}).get("needs") or [] if isinstance(n, dict)
                      and n.get("status") != "abstain"]
            _reqs = [r for r in (v.get("stage2/requirements") or {}).get("requirements") or [] if isinstance(r, dict)]
            trace = r3_idstab.g4_trace(_needs, _reqs, c2, c3, pri, {e.get("evidence_id") for e in v.get("input/evidence") or []
                                                                  if isinstance(e, dict)})
            ctx.log.event("id_trace_checked", stage="stage4", agent_id="deterministic_check",
                          status="broken" if any(f[1] == "return" for f in trace) else "ok",
                          details={"rule": "IDS1", "findings": r3_idstab.summarize(trace), "changes_nothing": True})
        ctx.log.event("calculation", stage="stage4", status=ver["status"], model_version="deterministic:verify_calc",
                      details={"step": "12-13 verification + robustness", "mismatches": len(ver["mismatches"]),
                               "rank_mismatches": len(ver["rank_mismatches"]), "robustness": rob is not None,
                               "changes_nothing": True})
        broken = [f for f in trace if f[1] == "return"]
        if broken:
            raise _Fail("stage4", f"IDS1 trace: {len(broken)} broken link(s) {[(f[0], f[2]) for f in broken[:4]]}")
        if ver["status"] != "verified":
            raise _Fail("stage4", f"independent calculation verification: {ver['status']} "
                                  f"{ver['mismatches'][:3]} {ver['rank_mismatches'][:3]} {ver.get('notes')}")

    # ------------------------------------------------------------ driving
    def advance(self) -> dict:
        from .consensus import ConsensusWaiting
        from .safety_review import SafetyReviewWaiting
        st = self._load()
        self._st = st  # engine 0.18.0: the self-check loop keeps its round state in the run state
        if st["status"] in ("completed", "failed", "stopped"):
            return self.result()
        if st["status"] in ("waiting_user_rating", "waiting_safety_review"):  # re-check after an import / a review
            st["status"] = "running"
        if st["status"] == "awaiting_agent":
            if not all(Path(t["output_path"]).exists() for t in st["pending_tasks"]):
                return self.result()
            st["status"], st["pending_tasks"] = "running", []
        for step in self.steps:
            if step in st["done"]:
                continue
            try:
                self._run_step(step)
            except AgentTaskPending as pending:
                st["status"], st["pending_tasks"] = "awaiting_agent", [pending.info]
                self._save(st)
                return self.result()
            except ConsensusWaiting as waiting:  # R09: not a failure, not a retry, not a human review
                prev = st.get("waiting_user_rating") or {}
                st["status"], st["waiting_user_rating"] = "waiting_user_rating", waiting.info
                if (prev.get("step"), prev.get("exchange_id")) != (waiting.info.get("step"),
                                                                   waiting.info.get("exchange_id")):
                    self.ctx.log.event("waiting_user_rating", agent_id=AGENT, status="waiting_user_rating",
                                       details=waiting.info)
                self._save(st)
                return self.result()
            except SafetyReviewWaiting as waiting:  # engine 0.18.0 (A6): shared with B1; not an analysis review
                prev = st.get("waiting_safety_review") or {}
                st["status"], st["waiting_safety_review"] = "waiting_safety_review", waiting.info
                if prev.get("pending") != waiting.info.get("pending"):
                    self.ctx.log.event("waiting_safety_review", agent_id=AGENT, status="waiting_safety_review",
                                       details=waiting.info)
                self._save(st)
                return self.result()
            except _Stop as s:  # engine 0.18.0 (R3 B6, D04 / R10): partial or blocked, the legal results kept
                st.update(status="stopped", stop={"reason": s.reason, "stage": s.stage, "detail": s.detail,
                                                  "open_issue_keys": s.keys[:40]},
                          legal_stages=legal_stages(st["done"]))
                self.ctx.log.event("run_stopped", stage=s.stage, agent_id="revision_control", status="stopped",
                                   details=st["stop"] | {"legal_stages": st["legal_stages"]})
                self._save(st)
                return self.result()
            except _Fail as f:
                self.ctx.log.event("run_failed", stage=f.stage, agent_id=AGENT, status="failed", error=f.reason)
                st.update(status="failed", failed_stage=f.stage, error=f.reason)
                self._save(st)
                return self.result()
            st["done"].append(step)
            self._save(st)
        self.ctx.log.event("run_completed", agent_id=AGENT, status="completed")
        st["status"] = "completed"
        self._save(st)
        return self.result()

    def result(self) -> dict:
        st = self._load()
        pri = self.v.get("stage4/prioritization") if "stage4" in st["done"] else None
        final = self.v.get("stage4/final_selection") if pri else None
        res = {"run_dir": str(self.run_dir), "case_id": self.ctx.case_id, "condition": "A", "status": st["status"],
               "phase": next((s for s in self.steps if s not in st["done"]), "completed"),
               "pending_agent_tasks": st.get("pending_tasks", []),
               "failed_stage": st.get("failed_stage"), "error": st.get("error"),
               "waiting_user_rating": st.get("waiting_user_rating") if st["status"] == "waiting_user_rating" else None,
               "waiting_safety_review": st.get("waiting_safety_review") if st["status"] == "waiting_safety_review"
               else None, "stop": st.get("stop"), "legal_stages": st.get("legal_stages"),
               "final_method": pri["final_method"] if pri else None,
               "final_order": final["ordered_requirement_ids"] if final else None,
               "rankings": pri["requirements"] if pri else None}
        if st["status"] in ("completed", "failed", "stopped"):
            write_json(self.run_dir / "result.json", res)
        return res


def run_single_llm(case: CaseInput, backend, config: dict | None = None, runs_dir="runs") -> dict:
    from .runlock import run_lock
    run = BaselineRun.create(case, backend, config, runs_dir)
    with run_lock(run.run_dir):  # 0.13.0: the first advance holds the run lock like every later write
        return run.advance()


def is_baseline_run(run_dir) -> bool:
    return (Path(run_dir) / "baseline_state.json").exists()


__all__ = ["BaselineRun", "run_single_llm", "is_baseline_run", "backend_from_spec", "steps_for"]
