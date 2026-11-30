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

from . import calc, handoff, rules_v0107, rules_v0108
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
    return steps


def _r3(ctx) -> bool:
    from . import rules_r3
    return rules_r3.is_r3(ctx.config)


class _Fail(Exception):
    def __init__(self, stage, reason):
        super().__init__(reason)
        self.stage, self.reason = stage, reason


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
        errs = handoff.validate(key, payload)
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
            env1 = self._checked("stage1/needs")
            if _r3(ctx):  # engine 0.17.0 (R3 B5): the same R01-R03 / R06 functions B1's G1 uses (shared validation)
                from . import r3_audit
                active = [n for n in env1.get("needs") or [] if n.get("status") != "abstain"]
                self._r3_shared_check("stage1", r3_audit.g1_findings(env1, active, self._offered(), ctx.config))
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
            c2 = calc.compute_qfd(needs2, env2["requirements"], [], k, [], ai_importance=[])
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
            self._checked("stage3/soc")
        elif step == "stage2":
            QFDTranslator(ctx, AGENT).run()
            env2 = self._checked("stage2/requirements")
            if _r3(ctx):  # engine 0.17.0 (R3 B5): R01 (DRs), R05, R06, R08 - the function B1's G2 uses
                from . import r3_audit
                needs = {n["need_id"]: n for n in QFDTranslator(ctx, AGENT)._needs()}
                act = {r["requirement_id"] for r in env2.get("requirements") or []}
                self._r3_shared_check("stage2", r3_audit.g2_findings(
                    env2, needs, act, set(), self._offered(), ctx.config, r3_audit.core_map(v.get("stage1/needs"))))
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
            c3 = calc.compute_soc(env3["assessments"], c2["active_requirement_ids"], w["weights"] if w else None,
                                  reviews=None if sim_doc is None else _sim_soc.reviews_of(sim_doc))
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

    def _offered(self) -> dict:
        usable, _ = Agent(self.ctx, AGENT).usable_evidence()
        return {e["evidence_id"]: e for e in usable}

    def _r3_shared_check(self, stage: str, findings: list) -> None:
        """Engine 0.17.0 (R3 B5): R3 candidate rules as condition A's shared hard validation. A has no Gate, no QC and
        no person, so every finding that is not informational stops the stage (a B1 human can accept a waivable gap;
        A has no analysis exception, RD-R3 R10). The self-check revision loop of A is work package B6."""
        from . import r3_audit
        rec = r3_audit.ruleset_record(self.ctx.config)
        rows = [{"code": c, "severity": sev, "subject": subj, "rule": r3_audit.RULE_OF_CODE.get(c), "message": m[:300]}
                for c, sev, subj, m, _w, _c, _e in findings]
        blocking = [r for r in rows if r["severity"] != "info"]
        self.ctx.log.event("r3_shared_check", stage=stage, agent_id="deterministic_check",
                           status="ok" if not blocking else "blocked",
                           details={"ruleset_id": rec["ruleset_id"], "ruleset_status": rec["status"],
                                    "params_sha256": rec["params_sha256"], "findings": rows[:60],
                                    "blocking": len(blocking)})
        if blocking:
            raise _Fail(stage, "R3 shared check (" + rec["ruleset_id"] + ", candidate): "
                        + "; ".join(f"{r['code']} {r['subject']}" for r in blocking[:12]))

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
        ctx.log.event("calculation", stage="stage4", status=ver["status"], model_version="deterministic:verify_calc",
                      details={"step": "12-13 verification + robustness", "mismatches": len(ver["mismatches"]),
                               "rank_mismatches": len(ver["rank_mismatches"]), "robustness": rob is not None,
                               "changes_nothing": True})
        if ver["status"] != "verified":
            raise _Fail("stage4", f"independent calculation verification: {ver['status']} "
                                  f"{ver['mismatches'][:3]} {ver['rank_mismatches'][:3]} {ver.get('notes')}")

    # ------------------------------------------------------------ driving
    def advance(self) -> dict:
        from .consensus import ConsensusWaiting
        st = self._load()
        if st["status"] in ("completed", "failed"):
            return self.result()
        if st["status"] == "waiting_user_rating":  # engine 0.16.0 (R3 B4): re-check after an import
            st["status"] = "running"
        if st["status"] == "awaiting_agent":
            if not all(Path(t["output_path"]).exists() for t in st["pending_tasks"]):
                return self.result()
            st["status"], st["pending_tasks"] = "running", []
        for step in self.steps:
            if step in st["done"]:
                continue
            try:
                self._step(step)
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
               "final_method": pri["final_method"] if pri else None,
               "final_order": final["ordered_requirement_ids"] if final else None,
               "rankings": pri["requirements"] if pri else None}
        if st["status"] in ("completed", "failed"):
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
