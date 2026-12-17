"""Domain agents: context analyst, need structurer, QFD translator, SOC evaluator
(semantic, backend-driven) and the prioritizer (rule-based, no LLM)."""
from __future__ import annotations

import re
from dataclasses import dataclass

from .. import METHOD_VERSION, SCHEMA_VERSION, calc, handoff, importance
from .. import evidence as ev
from .. import csi, rules_v0107, rules_v0108
from ..schema import validate_named
from ..util import now_iso, sha256_obj
from ..views import (approved_needs, approved_requirements, current_approval, human_importance,
                     latest_weight_approval, slim_evidence, with_sub_aspects)
from .backends import (CONFLICT_KINDS, R3_STAGE1_KEYS, R3_STAGE2_KEYS, AgentExecutionFailed, AgentTask,
                       AgentTaskPending, execution_failure_reason, timed_generate)
from .roles import ROLES, SINGLE_LLM

STAGE_NAME = {"stage1": "need_structuring", "stage2": "qfd_translation",
              "stage3": "soc_evaluation", "stage4": "joint_prioritization"}
INVALID_OUTPUT_PREFIX = "BACKEND_OUTPUT_INVALID:"
ORIGINAL_AGENT_STATUSES = {"proposed", "approved", "pass", "return_to_domain_agent", "needs_review",
                           "abstain", "escalate_to_human"}

# A "conflict" entry that only reports that there is NO conflict (seen in the
# 2026-11-09 acceptance run) is returned to the agent instead of being escalated.
_NO_CONFLICT = re.compile(
    r"^\s*(?:no|none|nothing|not any|there (?:is|are|were|was) no)\b[^.。;；]{0,60}?"
    r"(?:conflict|contradict|disagree|inconsisten)"
    r"|^\s*(?:未發現|未见|未見|沒有|没有|無|无|並無|并无|不存在)[^。；;]{0,20}?(?:矛盾|衝突|冲突|不一致)"
    r"|^\s*(?:none|n/?a|無|无)\s*[.。]?\s*$", re.I)


def normalize_conflicts(raw, strict: bool) -> tuple[list[str], list[str]]:
    """Structured conflict entries -> stored strings, plus invalid-output notes.

    strict (Claude Code subagent output): each entry must be an object
    {kind, description, evidence_ids, subjects}; an evidence contradiction cites
    at least two evidence IDs; an entry that states the ABSENCE of a conflict is
    rejected (the agent must return conflicts: []). Non-strict (pre-authored
    fixture files) keeps legacy plain strings."""
    out, errs = [], []
    for i, c in enumerate(raw or []):
        where = f"conflicts[{i}]"
        if isinstance(c, str) and not strict:
            out.append(c)
            continue
        if not isinstance(c, dict):
            errs.append(f"{INVALID_OUTPUT_PREFIX} {where} must be an object "
                        f"{{kind, description, evidence_ids, subjects}}; got {type(c).__name__}: {str(c)[:120]}")
            continue
        kind, desc = c.get("kind"), str(c.get("description") or "").strip()
        ids = [x for x in (c.get("evidence_ids") or []) if isinstance(x, str)]
        subjects = [x for x in (c.get("subjects") or []) if isinstance(x, str)]
        if kind not in CONFLICT_KINDS:
            errs.append(f"{INVALID_OUTPUT_PREFIX} {where}.kind {kind!r} not in {CONFLICT_KINDS}")
        elif not desc:
            errs.append(f"{INVALID_OUTPUT_PREFIX} {where}.description is empty")
        elif _NO_CONFLICT.search(desc):
            errs.append(f"{INVALID_OUTPUT_PREFIX} {where} states that there is no conflict ({desc[:100]!r}); "
                        "when there is no conflict return conflicts: [] and do not add an entry")
        elif not ids:
            errs.append(f"{INVALID_OUTPUT_PREFIX} {where} cites no evidence_ids")
        elif kind == "evidence_contradiction" and len(set(ids)) < 2:
            errs.append(f"{INVALID_OUTPUT_PREFIX} {where} is an evidence_contradiction but cites fewer than two evidence IDs")
        else:
            out.append(f"[{kind}] {'+'.join(subjects) or '-'} | {','.join(ids)} | {desc}")
    return out, errs


@dataclass
class RunContext:
    case_id: str
    run_id: str
    condition_id: str
    memory: object
    log: object
    backend: object
    config: dict
    authorization: dict
    sandbox: dict | None = None  # 0.6.2: sandbox.json record when this run dir is a pilot sandbox (never for a formal run)


class Agent:
    AGENT_ID = ""

    def __init__(self, ctx: RunContext, agent_id: str | None = None):
        self.ctx = ctx
        self.agent_id = agent_id or self.AGENT_ID
        self.role = SINGLE_LLM if self.agent_id == "single_llm" else ROLES[self.agent_id]
        self.mem = ctx.memory.view(self.agent_id)

    # ---------------------------------------------------------------- ENG-S2-01 (engine version set at integration): governed revision_log
    def _rlog1(self) -> bool:
        """B1's regeneration only (A has its own self-revision channel); opt-in per run (r3_revlog.enabled)."""
        from .. import r3_revlog
        return self.agent_id != "single_llm" and r3_revlog.enabled(self.ctx.config)

    def _rlog1_inputs(self, inputs: dict, stage: str) -> None:
        if not self._rlog1():
            return
        from .. import r3_revlog
        # a new revision logs only itself; the earlier log stays in the earlier (append-only) version
        if isinstance(inputs.get("previous_output"), dict):
            inputs["previous_output"].pop("revision_log", None)
        ex = r3_revlog.excluded_inputs(self.ctx, stage)
        if ex:
            inputs["excluded_targets"] = ex

    def _ids1_inputs(self, inputs: dict, stage: str) -> None:
        """Engine 0.44.0 (IDS1): a revision packet carries the id registry (ids, active / retired, evidence ids; no wording)."""
        from .. import r3_idstab
        from ..r3_lifecycle import STAGE_KEYS
        reg = r3_idstab.registry_input(self.ctx.config, self.mem, STAGE_KEYS[stage], stage)
        if reg:
            inputs["id_registry"] = reg

    def _rlog1_attach(self, env: dict, result, stage: str, scope: dict | None) -> None:
        if self._rlog1():
            from .. import r3_revlog
            r3_revlog.attach(env, result.payload, stage, scope, r3_revlog.excluded_targets(self.ctx, stage))

    def _rlog1_record(self, env: dict, stage: str, version: int) -> None:
        if self._rlog1():
            from .. import r3_revlog
            r3_revlog.record(self.ctx, stage, self.KEY, version, env, self.agent_id)

    # ---------------------------------------------------------------- records
    def record_run(self, stage_key: str, status: str, evidence_ids, *, model_version="n/a",
                   prompt_version="n/a", uncertainties=(), conflicts=(), output_ref=None, attempt=1,
                   provenance=None, started_at=None, revision_note=None, human_review_required=False):
        rec = {"run_id": self.ctx.run_id, "case_id": self.ctx.case_id,
               "stage": STAGE_NAME[stage_key.split("/")[0]], "agent_id": self.agent_id,
               "schema_version": SCHEMA_VERSION, "method_version": METHOD_VERSION,
               "model_version": model_version, "prompt_version": prompt_version, "status": status,
               "source_evidence_ids": sorted(set(evidence_ids)), "human_review_required": human_review_required,
               "uncertainties": list(uncertainties), "conflicts": list(conflicts),
               "revision_note": revision_note, "output_reference": output_ref}
        ext = dict(rec, condition_id=self.ctx.condition_id, attempt=attempt, provenance=provenance,
                   started_at=started_at or now_iso(), ended_at=now_iso())
        errors = validate_named("agent_run_ext", ext)
        if self.agent_id != "single_llm" and status in ORIGINAL_AGENT_STATUSES:
            errors += validate_named("agent_run", rec)  # original 06 schema still enforced
        if errors:
            raise ValueError(f"agent_run record invalid: {errors}")
        self.ctx.log.event("agent_run", stage=stage_key.split("/")[0], agent_id=self.agent_id, status=status,
                           model_version=model_version, prompt_version=prompt_version,
                           evidence_ids=rec["source_evidence_ids"], details=ext)
        return ext

    def usable_evidence(self) -> tuple[list, list]:
        items = self.mem.get("input/evidence") or []
        usable, excluded = [], []
        for it in items:
            ok, why = ev.usable_for_analysis(it, self.ctx.authorization)
            (usable if ok else excluded).append(it if ok else {"evidence_id": it["evidence_id"], "reason": why})
        return usable, excluded

    def invoke(self, task: str, stage_key: str, inputs: dict, attempt: int, notes: list, replicate: int = 1):
        if not self.role.uses_llm:
            raise PermissionError(f"{self.agent_id} is rule-based and may not call a semantic backend")
        from .. import g2_targeted  # 0.4.6: engine request IDs in [engine] notes are bookkeeping, not packet content
        inputs = g2_targeted.review_safe_tree(inputs)
        sent = {e.get("evidence_id") for e in inputs.get("evidence", [])}
        full = [e for e in (self.mem.get("input/evidence") or []) if e["evidence_id"] in sent]
        t = AgentTask(self.agent_id, task, self.ctx.case_id, inputs, self.ctx.authorization, attempt, notes, full,
                      replicate, csi.packet_rules(self.ctx.config))
        try:
            result, ms = timed_generate(self.ctx.backend, t)
        except AgentTaskPending as pending:
            self.ctx.log.event("agent_task_pending", stage=stage_key.split("/")[0], agent_id=self.agent_id,
                               status="awaiting_agent", input_hash=sha256_obj(inputs), details=pending.info)
            raise
        self.ctx.log.event("backend_call", stage=stage_key.split("/")[0], agent_id=self.agent_id,
                           status="ok" if result.payload is not None else "no_output",
                           model_version=result.model_version, prompt_version=result.prompt_version,
                           input_hash=sha256_obj(inputs),
                           output_hash=sha256_obj(result.payload) if result.payload is not None else None,
                           duration_ms=round(ms, 3), tokens_in=result.tokens_in, tokens_out=result.tokens_out,
                           retries=attempt - 1, error=result.error,
                           details={"task": task, "provenance": result.provenance, "notes": result.notes,
                                    "replicate": replicate})
        return result

    @staticmethod
    def _envelope_lists(payload, provenance=None):
        if isinstance(payload, dict):
            conf, errs = normalize_conflicts(payload.get("conflicts"), strict=provenance == "claude_code_subagent")
            unc = payload.get("uncertainties")
            unc = unc if isinstance(unc, list) else ([unc] if isinstance(unc, str) and unc else [])
            return list(unc) + errs, conf
        return [], []

    @staticmethod
    def _no_output_note(result):
        note = "; ".join(result.notes + ([result.error] if result.error else [])) or "no output"
        if result.error and not result.error.startswith("external transfer blocked"):
            return f"{INVALID_OUTPUT_PREFIX} {note}"
        return note


class ContextAnalyst(Agent):
    AGENT_ID = "context_analyst"
    KEY = "stage1/context_analysis"

    def run(self, attempt: int = 1, notes: list | None = None) -> int:
        started = now_iso()
        usable, excluded = self.usable_evidence()
        contexts = self.mem.get("input/contexts") or []
        meta = self.mem.get("input/case_meta")
        groups: dict[str, list] = {}
        for e in usable:
            groups.setdefault(e.get("context_id") or "UNSPECIFIED", []).append(e)
        gaps = [f"context {c['context_id']} has no usable evidence"
                for c in contexts if c.get("context_id") and c["context_id"] not in groups]
        if "UNSPECIFIED" in groups:
            gaps.append(f"{len(groups['UNSPECIFIED'])} usable evidence item(s) carry no context_id")
        uncertainties, conflicts, risks, summaries = [], [], [], {}
        result = None
        previous_read = None
        if usable:
            inputs = {"case_title": meta.get("title"), "contexts": contexts,
                      "context_groups": [{"context_id": cid, "evidence_ids": [e["evidence_id"] for e in items]}
                                         for cid, items in sorted(groups.items())],
                      "evidence": [slim_evidence(e) for e in usable]}
            bg = self.mem.get("input/case_background")
            if bg:  # 0.32.0 (R5): the same field names and verbatim text for A and B1; context only, never evidence
                inputs["case_background"] = {
                    "fields": bg["fields"],
                    "use": "Research-team background for understanding the situation only. It is NOT evidence: it has "
                           "no Evidence ID and must never be cited as support for a need, a design requirement or a "
                           "rating. Evidence is the interview answers listed under 'evidence'."}
            from .. import r3_b1_general
            if notes and r3_b1_general.rollback_enabled(self.ctx.config):
                # engine 0.44.0 (researcher decision 2026-12-17): during a controlled rollback the analyst gets ONLY its own
                # immediately preceding output of this task in this case (memory.get_previous_own; a plain read stays denied)
                prev_entry = self.mem.get_previous_own(self.KEY)
                if prev_entry is not None:
                    previous_read = prev_entry["version"]
                    inputs["previous_output"] = {"version": prev_entry["version"],
                                                 **{k: v for k, v in prev_entry["payload"].items() if k != "case_id"}}
            result = self.invoke("context_analysis", self.KEY, inputs, attempt, notes or [])
            if isinstance(result.payload, dict):
                u, c = self._envelope_lists(result.payload, result.provenance)
                uncertainties += u
                conflicts += c
                risks += list(result.payload.get("risks") or [])
                for s in result.payload.get("context_summaries") or []:
                    if s.get("context_id") in groups:
                        summaries[s["context_id"]] = s.get("summary")
                    else:
                        uncertainties.append(f"backend summary for unknown context {s.get('context_id')} ignored")
            else:
                uncertainties.append("semantic context summary not generated: " + self._no_output_note(result))
        else:
            uncertainties.append("no usable evidence after authorization checks")
        env = {"case_id": self.ctx.case_id,
               "context_summaries": [{"context_id": cid,
                                      "evidence_ids": [e["evidence_id"] for e in items],
                                      "participant_ids": sorted({e["participant_id"] for e in items if e.get("participant_id")}),
                                      "summary": summaries.get(cid)} for cid, items in sorted(groups.items())],
               "data_gaps": gaps, "risks": risks, "excluded_evidence": excluded,
               "uncertainties": uncertainties, "conflicts": conflicts,
               "status": "proposed" if usable else "abstain"}
        agent_status = result.payload.get("status") if result is not None and isinstance(result.payload, dict) else None
        if agent_status in ("needs_review", "abstain"):
            env["status"] = agent_status  # the agent's own abstention is kept, never overridden
        ids = [e["evidence_id"] for e in usable]
        version = self.mem.put(self.KEY, env, evidence_ids=ids)
        self.record_run(self.KEY, env["status"], ids, model_version=getattr(result, "model_version", "n/a"),
                        prompt_version=getattr(result, "prompt_version", "n/a"), uncertainties=uncertainties,
                        conflicts=conflicts, output_ref=f"{self.KEY}@v{version}", attempt=attempt,
                        provenance=getattr(result, "provenance", None), started_at=started,
                        revision_note="; ".join(notes or []) or None)
        from .. import r3_b1_general
        if notes and version > 1 and r3_b1_general.rollback_enabled(self.ctx.config):
            # engine 0.44.0 (B1-GEN7): a controlled re-execution. The analyst reads only its own immediately preceding output
            # (get_previous_own) and the revision notes carry the issues; the evidence ids and context ids of the new version
            # are built by the engine from the case evidence, exactly as in the first version, and the earlier versions stay
            # in memory (append-only).
            self.ctx.log.event("context_analysis_rollback", stage="stage1", agent_id=self.AGENT_ID, status="re-executed",
                               details={"rule": "B1-GEN7", "from_version": version - 1, "to_version": version,
                                        "attempt": attempt, "issue_notes": len(notes),
                                        "evidence_ids": "engine-built from the case evidence",
                                        "previous_output_read": previous_read,
                                        "earlier_versions_kept": True})
        return version


class NeedStructurer(Agent):
    AGENT_ID = "need_structurer"
    KEY = "stage1/needs"

    def build_inputs(self, view=None) -> dict:
        view = view or self.mem
        usable, _ = self.usable_evidence()
        rules = view.get("rules/method_rules") or {}
        ctx = view.get("stage1/context_analysis") or {}
        out = {"evidence": [slim_evidence(e) for e in usable],
               "context_summaries": ctx.get("context_summaries", []),
               "need_clues": view.get("input/need_clues") or [],
               "classification_rules": rules.get("stage1", {})}
        if rules_v0108.is_v0108(self.ctx.config):  # 0.10.0: evidence audit statuses; no UR count limit
            out["handbook_v0108"] = {"evidence_statuses": list(rules_v0108.EVIDENCE_STATUSES), "ur_limit": None,
                                     "audit_every_evidence_id": [e["evidence_id"] for e in usable]}
            from .. import r3_count_cap  # engine 0.35.0: a configured cap IS the UR limit (the first version obeys it)
            if r3_count_cap.configured(self.ctx.config):
                out["handbook_v0108"]["ur_limit"] = r3_count_cap.cap_of(self.ctx.config, "max_ur")
        from .. import r3_count_cap as _cap  # engine 0.35.0: stage-1 generation AND self-revision carry the shared cap
        if _cap.configured(self.ctx.config):
            out["count_cap"] = _cap.packet_input(self.ctx.config)
        from .. import r3_audit, rules_r3
        if rules_r3.is_r3(self.ctx.config):  # 0.17.0 (R3 B5): the R01 roles and R06 core bases, both conditions alike
            out["r3"] = {"evidence_roles": list(r3_audit.ROLES), "support_roles": list(r3_audit.SUPPORT_ROLES),
                         "core_bases": list(r3_audit.CORE_BASES) + [r3_audit.CORE_NOT, r3_audit.CORE_UNDETERMINED],
                         "candidate_dispositions": list(r3_audit.CANDIDATE_DISPOSITIONS_R3),
                         "candidate_ruleset": r3_audit.ruleset_id(self.ctx.config)}
            from .. import r3_need_rule
            if r3_need_rule.enabled(self.ctx.config):  # engine 0.41.0 (COV1): no core judgement, no core bases sent
                out["r3"].pop("core_bases", None)
            crit = r3_audit.registered_criteria(view.get("input/core_need_criteria"), self.ctx.config)
            if crit:  # 0.21.0 (C-1b): core status only by the researcher's registered criteria, A and B1 alike
                out["r3"]["core_need_criteria"] = crit
                out["r3"]["core_bases"] = [r3_audit.CORE_REGISTERED, r3_audit.CORE_NOT, r3_audit.CORE_UNDETERMINED]
            from .. import r3_v2
            if r3_v2.is_v2(self.ctx.config):  # engine 0.27.0 (R-8 / C1-C4): the UR text map, A and B1 alike
                out["r3"]["v2_text_map"] = {
                    "segment_kinds": list(r3_v2.SEG_KINDS),
                    "rule": "every UR and sub-aspect text is cut into segments that, in order, join back to the text "
                            "(white space and punctuation aside); supported = an Evidence ID the UR cites and a verbatim "
                            "quote of that evidence; inferred = the reasoning from evidence (the support type is then not "
                            "direct); connective = joining words with no claim; design_inference = only a segment the "
                            "researcher authorised. Criterion wording is never evidence."}
        return out

    @staticmethod
    def v2_decision_inputs(ctx) -> dict:
        """Engine 0.27.0 (C4, B1 only): the researcher's criterion clarifications and design-inference authorisations,
        read by the workflow through the coordinator's view (decisions, not evidence; no agent permission changes).
        Condition A has no runtime researcher, so it never gets them (the A / B1 difference is recorded)."""
        from .. import r3_v2
        if not r3_v2.is_v2(ctx.config) or ctx.condition_id != "B1":
            return {}
        view = ctx.memory.view("coordinator")
        clar = [c for c in (view.get("human/criterion_clarifications") or {}).values() if isinstance(c, dict)]
        auths = [a for a in (view.get("human/design_inference_authorizations") or {}).values()
                 if isinstance(a, dict) and a.get("status", "active") == "active"]
        out = {}
        if clar:
            out["criterion_clarifications"] = {
                "note": "researcher-defined classification criterion clarifications, NOT empirical evidence: use them "
                        "only to judge the core status (basis registered_criterion_clarified with clarification_ids); "
                        "never cite them as evidence and never write their wording into a UR",
                "clarifications": [{k: c.get(k) for k in ("clarification_id", "criterion_id", "text", "applies_to")}
                                   for c in sorted(clar, key=lambda c: c["clarification_id"])]}
        if auths:
            out["design_inference_authorizations"] = {
                "note": "segments the researcher authorised as labelled design inferences (not evidence): map exactly "
                        "these segments as kind design_inference; the UR's support type is then not direct",
                "authorizations": [{k: a.get(k) for k in ("authorization_id", "subject", "segment", "rationale")}
                                   for a in sorted(auths, key=lambda a: a["authorization_id"])]}
        return out

    def replicates(self) -> int:
        """Independent repeats of the same packet (classification-stability check,
        OD-18). Only for the MAS need structurer; condition A never repeats."""
        if self.agent_id != "need_structurer":
            return 1
        return max(1, int(self.ctx.config.get("classification_replicates") or 1))

    def run_targeted(self, attempt: int, notes: list | None, adjudication_version: int) -> int:
        """Targeted revision after a G1 human adjudication (0.3.2, spec 05/02 step 5):
        one packet, no replicates (the person decided the disputed classifications),
        context analysis untouched. Fidelity is checked by the quality checker."""
        started = now_iso()
        adj = self.mem.get("human/G1/adjudication", adjudication_version)
        base = self.mem.get("stage1/needs", adj["base_ref"]["version"])
        decided = adj["adjudication"]
        usable, _ = self.usable_evidence()
        rules = self.mem.get("rules/method_rules") or {}
        from ..adjudication import revision_inputs  # engine 0.9.2: the builder the transmission-safety check also uses
        inputs = revision_inputs(base, decided, usable, rules, rules_v0107.is_v0107(self.ctx.config))
        result = self.invoke("revise_needs", self.KEY, inputs, attempt, notes or [])
        why = execution_failure_reason(result)
        if why:  # engine 0.9.2: blocked / failed / empty is an execution failure, never a stage-1 output
            raise AgentExecutionFailed(self.agent_id, "revise_needs", why, result.provenance, sha256_obj(inputs))
        env = normalize_needs_payload(result, self.ctx.case_id)
        payload = result.payload if isinstance(result.payload, dict) else {}
        env["targeted_revision"] = {
            "base_ref": adj["base_ref"], "adjudication_ref": {"key": "human/G1/adjudication", "version": adjudication_version},
            "request_id": adj["request_id"],
            "revision_log": [r for r in (payload.get("revision_log") or []) if isinstance(r, dict)]}
        ids = sorted({e for n in env["needs"] for e in n.get("evidence_ids", [])})
        version = self.mem.put(self.KEY, env, evidence_ids=ids)
        self.record_run(self.KEY, env["status"], ids, model_version=result.model_version,
                        prompt_version=result.prompt_version, uncertainties=env["uncertainties"],
                        conflicts=env["conflicts"], output_ref=f"{self.KEY}@v{version}", attempt=attempt,
                        provenance=result.provenance, started_at=started,
                        revision_note=f"targeted revision applying human adjudication {adj['request_id']}")
        return version

    def run(self, attempt: int = 1, notes: list | None = None, scope: dict | None = None,
            gov_inputs: dict | None = None) -> int:
        started = now_iso()
        inputs = self.build_inputs()
        from .. import r3_count_cap  # engine 0.34.0: the shared cap is told to A and B1 alike (opt-in config key)
        if r3_count_cap.configured(self.ctx.config):
            inputs["count_cap"] = r3_count_cap.packet_input(self.ctx.config)
        if gov_inputs and self.agent_id != "single_llm":  # engine 0.27.0 (C4): B1 v2 researcher decisions
            inputs.update(gov_inputs)
        if scope:  # engine 0.18.0 (R3 B6, R04): a return to this agent is bound to its revision scope
            from .. import r3_lifecycle
            inputs["revision_scope"] = r3_lifecycle.packet_scope(scope)
            # engine 0.20.2 (R3 C): the bound base itself, so the agent can keep every item outside the scope as it
            # is (the live need structurer declined a scoped revision it had no base for)
            ref = scope["base_ref"]
            inputs["previous_output"] = contract_form(self.mem.get(ref["key"], ref["version"]) or {})
            self._rlog1_inputs(inputs, "stage1")
            self._ids1_inputs(inputs, "stage1")
        results, pending = [], []
        for r in range(1, self.replicates() + 1):
            try:
                results.append(self.invoke("structure_needs", self.KEY, inputs, attempt, notes or [], replicate=r))
            except AgentTaskPending as p:
                pending.append(p)
        if pending:  # every replicate packet is written before the run waits
            raise AgentTaskPending.combine(pending)
        result = results[0]  # replicate 1 is the canonical proposal; the others only check it
        env = normalize_needs_payload(result, self.ctx.case_id)
        if len(results) > 1:
            env["replicate_check"] = compare_replicates(
                [env] + [normalize_needs_payload(r, self.ctx.case_id) for r in results[1:]])
        if scope:
            env["r3_revision_scope"] = scope  # engine stamp: G1 checks the change against it (R04)
        self._rlog1_attach(env, result, "stage1", scope)
        ids = sorted({e for n in env["needs"] for e in n.get("evidence_ids", [])})
        version = self.mem.put(self.KEY, env, evidence_ids=ids)
        self._rlog1_record(env, "stage1", version)
        self.record_run(self.KEY, env["status"], ids, model_version=result.model_version,
                        prompt_version=result.prompt_version, uncertainties=env["uncertainties"],
                        conflicts=env["conflicts"], output_ref=f"{self.KEY}@v{version}", attempt=attempt,
                        provenance=result.provenance, started_at=started,
                        revision_note="; ".join(notes or []) or None)
        return version


def normalize_needs_payload(result, case_id: str) -> dict:
    payload = result.payload
    unc, conf = [], []
    dedup, review = None, []
    format_errors = []  # 0.14.0: a wrongly shaped answer is reported to QC (SCHEMA_INVALID -> return), never a crash
    if isinstance(payload, dict):
        raw = payload.get("needs")
        if raw is None:
            needs = []
        elif isinstance(raw, list):
            needs = list(raw)
        else:
            needs = []
            format_errors.append(f"needs must be an array, got {type(raw).__name__}")
        u, conf = Agent._envelope_lists(payload, result.provenance)
        unc += u
        dedup = payload.get("dedup_review")
        review = [r for r in (payload.get("classification_review") or []) if isinstance(r, dict)]
    elif isinstance(payload, list):
        needs = list(payload)
    else:
        needs = []
        unc.append("no structured needs generated: " + Agent._no_output_note(result))
    alts = {r.get("need_id"): [a for a in (r.get("alternatives") or []) if isinstance(a, dict)] for r in review}
    out = []
    for i, n in enumerate(needs):
        if not isinstance(n, dict):
            format_errors.append(f"needs[{i}] must be an object, got {type(n).__name__}")
            continue
        n = dict(n)
        n.setdefault("case_id", case_id)
        if n.get("importance") is not None:
            unc.append(f"{n.get('need_id')}: importance in backend output ignored (k_i comes only from recorded ratings)")
        n["importance"] = None
        # escalation rule (not a classification rule): an agent that names another
        # plausible PRIMARY classification cannot also call the UR settled
        if alts.get(n.get("need_id")) and n.get("status") == "proposed":
            n["status"] = "needs_review"
            unc.append(f"{n.get('need_id')}: status set to needs_review because the agent listed alternative "
                       f"primary classification(s): " + "; ".join(
                           f"{a.get('experience_level')}/{a.get('design_category')}" for a in alts[n.get("need_id")]))
        out.append(n)
    if not isinstance(dedup, dict):
        dedup = {"performed": False, "merges": [], "splits": [],
                 "note": "backend output contains no merge/split record"}
    env = {"case_id": case_id, "needs": out, "dedup_review": dedup, "uncertainties": unc,
           "conflicts": conf, "status": "proposed" if out else "abstain"}
    if review:
        env["classification_review"] = review
    if format_errors:
        env["format_errors"] = format_errors
    if isinstance(payload, dict):  # 0.6.0 (v0.10.7 G1): kept verbatim; checked at G1, never filled by the engine
        # 0.10.0: + v0.10.8 evidence_audit; 0.17.0: + R3 evidence_links (present only in an R3 run's answer)
        for k in rules_v0107.V0107_STAGE1_KEYS + rules_v0108.STAGE1_KEYS + R3_STAGE1_KEYS:
            if k in payload:
                env[k] = payload[k]
    return env


def compare_replicates(envs: list[dict]) -> dict:
    """Deterministic comparison of independent need-structuring replicates run on
    identical inputs. URs are matched by their evidence-ID set (IDs like UR03 may
    differ between replicates). Nothing is merged or voted: replicate 1 stays the
    proposal and every difference is reported for the G1 reviewer."""
    def groups(env):
        g = {}
        for n in env["needs"]:
            g.setdefault(tuple(sorted(n.get("evidence_ids") or [])), []).append(n)
        return g

    base = groups(envs[0])
    report = {"replicates": len(envs), "canonical_replicate": 1, "compared_urs": 0, "disagreements": []}
    for idx, env in enumerate(envs[1:], start=2):
        other = groups(env)
        for key, items in base.items():
            peers = other.get(key, [])
            for j, n in enumerate(items):
                report["compared_urs"] += 1
                m = peers[j] if j < len(peers) else None
                if m is None:
                    report["disagreements"].append({"need_id": n.get("need_id"), "replicate": idx, "field": "structure",
                                                    "canonical": n.get("text"),
                                                    "replicate_value": "no UR built from the same evidence"})
                    continue
                for f in ("experience_level", "design_category", "status"):
                    if n.get(f) != m.get(f):
                        report["disagreements"].append({"need_id": n.get("need_id"), "replicate": idx, "field": f,
                                                        "canonical": n.get(f), "replicate_value": m.get(f)})
                for f in ("secondary_levels", "secondary_categories"):
                    if sorted(n.get(f) or []) != sorted(m.get(f) or []):
                        report["disagreements"].append({"need_id": n.get("need_id"), "replicate": idx, "field": f,
                                                        "canonical": sorted(n.get(f) or []),
                                                        "replicate_value": sorted(m.get(f) or [])})
        for key in other.keys() - base.keys():
            for m in other[key]:
                report["disagreements"].append({"need_id": None, "replicate": idx, "field": "structure",
                                                "canonical": "no UR built from the same evidence",
                                                "replicate_value": f"{m.get('need_id')}: {m.get('text')} {list(key)}"})
    return report


class QFDTranslator(Agent):
    AGENT_ID = "qfd_translator"
    KEY = "stage2/requirements"
    SUPPLEMENTARY = ("stage1/context_analysis", "input/contexts", "input/need_clues")

    def _needs(self) -> list:
        if self.agent_id == "single_llm":  # condition A: no gates, reads its own stage-1 output
            env = self.mem.get("stage1/needs") or {"needs": []}
            needs = [n for n in env["needs"] if n.get("status") != "abstain"]
            gone = set(((self.mem.get("stage1/exclusions") or {}).get("excluded_need_ids")) or [])
            if gone:  # engine 0.33.0 (R-A2): URs A handed over as invalid (open T2 issue) leave every calculation
                needs = [n for n in needs if n.get("need_id") not in gone]
            # engine 0.10.1: under handbook v0.10.7 / v0.10.8 the URs travel with the same structure as B's G1 hand-off
            return with_sub_aspects(env, needs) if rules_v0107.is_v0107(self.ctx.config) else needs
        return approved_needs(self.mem)

    def _v0107(self) -> bool:
        """0.6.0: handbook v0.10.7 rules apply to the MAS QFD translator of a run created with them. Engine 0.10.1:
        and to the condition-A single LLM of such a run (same translate_qfd packet, inputs and output keys)."""
        return self.agent_id in ("qfd_translator", "single_llm") and rules_v0107.is_v0107(self.ctx.config)

    @staticmethod
    def _v0107_inputs(v0108: bool = False) -> dict:
        return {"dr_limit": None if v0108 else rules_v0107.DR_LIMIT, "coverage_statuses": list(rules_v0107.COVERAGE_STATUSES),
                "roof_screen_values": list(rules_v0107.ROOF_SCREEN_VALUES),
                "specification_sources": list(rules_v0107.SPEC_SOURCES)}

    def r3_inputs(self) -> dict | None:
        """Engine 0.17.0 (R3 B5): the R3 vocabularies and each UR's core status (R06) for the translate_qfd packet.
        A reads its own stage-1 output, B1 the G1-approved one; None outside R3 (packets stay identical)."""
        from .. import r3_audit, rules_r3
        if not rules_r3.is_r3(self.ctx.config):
            return None
        if self.agent_id == "single_llm":
            env = self.mem.get("stage1/needs") or {}
        else:
            ap = current_approval(self.mem, "G1")
            env = self.mem.get(ap["needs_ref"]["key"], ap["needs_ref"]["version"]) if ap else {}
        cores = r3_audit.core_map(env, self.ctx.config)
        from .. import r3_need_rule
        return {**({} if r3_need_rule.enabled(self.ctx.config) else
                   {"core_needs": [{"need_id": n["need_id"], "is_core": cores.get(n["need_id"])} for n in self._needs()]}),
                "evidence_roles": list(r3_audit.ROLES), "support_roles": list(r3_audit.SUPPORT_ROLES),
                "assumption_classes": list(r3_audit.ASSUMPTION_CLASSES),
                "material_bases": list(r3_audit.MATERIAL_BASES),
                "aspect_statuses": list(r3_audit.ASPECT_STATUS_R3),
                "conflict_relation_types": list(r3_audit.RELATION_TYPES), "severities": list(r3_audit.SEVERITIES),
                "candidate_ruleset": r3_audit.ruleset_id(self.ctx.config), **self._r3_v1_vocab()}

    def _r3_v1_vocab(self) -> dict:
        """Engine 0.26.0 (R3-CANDIDATE-RULES-v1, C-10): the assumption-level vocabularies, both conditions alike;
        {} in a v0 run (packets unchanged)."""
        from .. import r3_audit, r3_gov
        if not r3_gov.is_v1(self.ctx.config):
            return {}
        p = r3_audit.params(self.ctx.config)
        return {"v1_assumptions": {
            "justification_bases": list(r3_gov.JUSTIFICATION), "validation_types": list(r3_gov.VALIDATION_TYPES),
            "downstream_types": list(r3_gov.DOWNSTREAM), "blocking_types": list(r3_gov.BLOCKING_TYPES),
            "validation_statuses": list(r3_gov.VALIDATION_STATUS), "fail_states": list(r3_gov.FAIL_STATES),
            "harm_categories": list(r3_gov.HARM_CATS), "need_fulfillment": list(r3_gov.FULFILMENT),
            "residual_max": {"safety": p["residual_max_safety"], "privacy": p["residual_max_other"],
                             "accessibility": p["residual_max_other"]},
            "categories": {str(k): v for k, v in r3_gov.CATEGORY_ZH.items()}},
            **self._r3_v2_vocab()}

    def _r3_v2_vocab(self) -> dict:
        """Engine 0.27.0 (R3-CANDIDATE-RULES-v2: D-22, C6, section 3): {} outside v2 (packets unchanged)."""
        from .. import r3_v2
        if not r3_v2.is_v2(self.ctx.config):
            return {}
        return {"v2_redesign": {
            "design_elements": list(r3_v2.DESIGN_ELEMENTS),
            "rule": "after a return, record every replaced assumption in supersedes and the DR's design change in "
                    "redesign {from_version, changed_elements, reason, removed_capability [{item_quote, "
                    "harm_categories}], dropped_dependencies [{assumption_id, reason}]}; a removed capability must be a "
                    "specification item or verification criterion of the earlier version, quoted verbatim, and gone "
                    "now; never drop an assumption without naming its successor"}}

    @staticmethod
    def gov_inputs(ctx) -> dict:
        """Engine 0.26.0 (C-9, C-11): the researcher constraints and adjudications in force, for B1's translator only
        (runtime human intervention is B1's, spec 3.7). Decisions, not evidence. Read by the workflow through the
        coordinator's view and handed to the packet, so no agent's memory permission changes."""
        from .. import r3_gov
        if not r3_gov.is_v1(ctx.config) or ctx.condition_id != "B1":
            return {}
        view = ctx.memory.view("coordinator")
        excl = set((view.get("workflow/exclusions") or {}).get("G2") or [])
        cons = r3_gov.active(view.get(r3_gov.KEY) or {}, excl)
        adjs = [a for a in (view.get(r3_gov.ADJ_KEY) or {}).values()
                if a.get("status") not in ("revoked", "superseded")]
        out = {}
        if cons:
            out["researcher_constraints"] = {
                "note": "researcher decisions (not evidence): keep them in every revision; never cite them as evidence; "
                        "if one cannot be kept, leave the item as it is and say why in revision_log",
                "constraints": [{k: c.get(k) for k in ("constraint_id", "selector", "kind", "value", "text")}
                                for c in cons]}
        if adjs:
            out["adjudications"] = [{"adjudication_id": a["adjudication_id"], "pair": a["pair"],
                                     "selected_alternative": a["selected_alternative"], "rationale": a["rationale"],
                                     "need_fulfillment": a["need_fulfillment"], "residual_risks": a["residual_risks"],
                                     "mandatory_reviews": a["mandatory_reviews"],
                                     "original_severity": a["prefill"]["original_severity"]} for a in adjs]
        return out

    def _finish_v0107(self, env: dict) -> dict:
        if self._v0107():
            rules_v0107.stamp_roof_screening(env, now_iso())
            from .. import r3_audit, rules_r3
            if rules_r3.is_r3(self.ctx.config):  # 0.17.0 (R3 B5, R07): the engine's priority deep-review cells
                needs = {n["need_id"]: n for n in self._needs()}
                env["r3_deep_review"] = r3_audit.deep_review_selection_with_needs(env, needs, self.ctx.config)
        return env

    def run(self, attempt: int = 1, notes: list | None = None, scope: dict | None = None,
            gov_inputs: dict | None = None) -> int:
        started = now_iso()
        needs = self._needs()
        ev_ids = sorted({e for n in needs for e in n["evidence_ids"]})
        usable, _ = self.usable_evidence()
        v0107 = self._v0107()
        unrated = []
        if v0107:  # 0.6.0 (v0.10.7 G2-01): k candidates come from the need structurer, not from this agent
            inputs = {"approved_needs": needs,
                      "evidence": [slim_evidence(e) for e in usable if e["evidence_id"] in ev_ids],
                      "relation_scale": [0, 1, 3, 5, 7, 9],
                      "qfd_rules": (self.mem.get("rules/method_rules") or {}).get("stage2", {}),
                      "handbook_v0107": self._v0107_inputs(rules_v0108.is_v0108(self.ctx.config))}
        else:
            k, _, missing = calc.resolve_importance([n["need_id"] for n in needs],
                                                    self.mem.get("input/importance_records"), human_importance(self.mem))
            # 0.5.0 (RD-G2IMP-20261113): importance is assessed here from evidence. A rating the research team already
            # supplied (existing rating / approved protocol) is read-only and is never re-scored.
            user_k, user_used, unrated = calc.resolve_importance([n["need_id"] for n in needs],
                                                                 self.mem.get("input/importance_records"), [])
            inputs = {"approved_needs": needs,
                      "evidence": [slim_evidence(e) for e in usable if e["evidence_id"] in ev_ids],
                      "importance_readonly": k, "importance_missing": missing,
                      "user_importance_ratings": [{"need_id": r["need_id"], "score": r["score"],
                                                   "provenance": r["provenance"],
                                                   "source_or_protocol": r["source_or_protocol"]} for r in user_used],
                      "importance_needed_for": unrated, "importance_rubric": importance.RUBRIC,
                      "relation_scale": [0, 1, 3, 5, 7, 9],
                      "qfd_rules": (self.mem.get("rules/method_rules") or {}).get("stage2", {})}
        r3 = self.r3_inputs() if v0107 else None
        if r3 is not None:
            inputs["r3"] = r3
        from .. import r3_count_cap  # engine 0.34.0
        if r3_count_cap.configured(self.ctx.config):
            inputs["count_cap"] = r3_count_cap.packet_input(self.ctx.config)
        if gov_inputs and self.agent_id != "single_llm":  # engine 0.26.0: B1 v1 constraints / adjudications
            inputs.update(gov_inputs)
        if scope:  # engine 0.18.0 (R3 B6, R04): a return to this agent is bound to its revision scope
            from .. import r3_lifecycle
            inputs["revision_scope"] = r3_lifecycle.packet_scope(scope)
            # engine 0.20.2 (R3 C): the bound base itself, so the agent can keep every item outside the scope as it
            # is (the live need structurer declined a scoped revision it had no base for)
            ref = scope["base_ref"]
            inputs["previous_output"] = contract_form(self.mem.get(ref["key"], ref["version"]) or {})
            self._rlog1_inputs(inputs, "stage2")
            self._ids1_inputs(inputs, "stage2")
        supp = self.mem.retrieve_cross_stage({"keys": list(self.SUPPLEMENTARY), "evidence_ids": ev_ids})
        if supp["enabled"]:
            inputs["supplementary_context"] = supp["results"]
        result = self.invoke("translate_qfd", self.KEY, inputs, attempt, notes or [])
        env = normalize_stage_payload(result, self.ctx.case_id, "requirements",
                                      extra={"roof": [], "mandatory_review_tags": []},
                                      keep=rules_v0107.V0107_STAGE2_KEYS + R3_STAGE2_KEYS if v0107 else ())
        self._finish_v0107(env)
        if scope:
            env["r3_revision_scope"] = scope  # engine stamp: G2 checks the change against it (R04)
        self._rlog1_attach(env, result, "stage2", scope)
        ids = sorted({e for r in env["requirements"] for e in r.get("evidence_ids", [])})
        version = self.mem.put(self.KEY, env, evidence_ids=ids)
        self._rlog1_record(env, "stage2", version)
        if not v0107:
            self._store_importance(result, version, unrated)
        self.record_run(self.KEY, env["status"], ids, model_version=result.model_version,
                        prompt_version=result.prompt_version, uncertainties=env["uncertainties"],
                        conflicts=env["conflicts"], output_ref=f"{self.KEY}@v{version}", attempt=attempt,
                        provenance=result.provenance, started_at=started,
                        revision_note="; ".join(notes or []) or None)
        return version

    IMPORTANCE_KEY = "stage2/importance"

    def _store_importance(self, result, requirements_version: int, unrated: list) -> None:
        """Keep the agent's importance candidates apart from the DR proposal (a DR revision never touches them).
        A backend output without the field (legacy fixture) writes nothing: the Gate then reports
        IMPORTANCE_MISSING exactly as before. The engine records candidates as given; it never fills a gap."""
        raw = result.payload.get("importance_proposals") if isinstance(result.payload, dict) else None
        if raw is None and isinstance(result.payload, dict) and result.provenance == "claude_code_subagent":
            raw = []  # a live agent must answer the field; leaving it out is a gap the Gate returns, not a legacy output
        if raw is None:
            return
        props = [dict(p, need_id=p.get("need_id")) for p in raw if isinstance(p, dict)]
        payload = {"case_id": self.ctx.case_id, "proposals": props, "rubric_version": importance.RUBRIC_VERSION,
                   "rubric_ratified": False, "requirements_ref": {"key": self.KEY, "version": requirements_version}}
        ids = sorted({e for p in props for e in (p.get("evidence_ids") or []) if isinstance(e, str)})
        v = self.mem.put(self.IMPORTANCE_KEY, payload, evidence_ids=ids)
        self.ctx.log.event("importance_proposed", stage="stage2", agent_id=self.agent_id, status="proposed",
                           details={"ref": f"{self.IMPORTANCE_KEY}@v{v}", "proposals": len(props),
                                    "needed_for": unrated, "rubric_version": importance.RUBRIC_VERSION,
                                    "rubric_ratified": False})

    def run_targeted(self, attempt: int, notes: list | None, revision_version: int) -> int:
        """Targeted revision after a G2 human decision (E-1, 0.4.0; roof rationale
        0.4.1): one packet that applies only the decided relation values, DR wording
        and roof rationale corrections to the proposal the person reviewed. Fidelity
        is checked by the quality checker."""
        started = now_iso()
        rec = self.mem.get("human/G2/revision", revision_version)
        base = self.mem.get(self.KEY, rec["base_ref"]["version"])
        decided = rec["revision"]
        from .. import g2_targeted
        if g2_targeted.correlation_only(decided):  # 0.4.6 (RD-E1R-20261110): no model or prompt runs
            env, log = g2_targeted.apply_correlation_only(base, decided, f"human/G2/revision@v{revision_version}")
            env["targeted_revision"] = {
                "base_ref": rec["base_ref"], "revision_ref": {"key": "human/G2/revision", "version": revision_version},
                "request_id": rec["request_id"], "revision_log": log}
            ids = sorted({e for r in env["requirements"] for e in r.get("evidence_ids", [])})
            version = self.mem.put(self.KEY, env, evidence_ids=ids)
            self.record_run(self.KEY, env["status"], ids, model_version="n/a (engine)", prompt_version="n/a (engine)",
                            uncertainties=env["uncertainties"], conflicts=env["conflicts"],
                            output_ref=f"{self.KEY}@v{version}", attempt=attempt,
                            provenance="engine_applied_human_decision", started_at=started,
                            revision_note=f"targeted G2 revision applying human decision {rec['request_id']}: roof "
                                          "correlation only, applied deterministically by the engine (no model or "
                                          "prompt ran)")
            return version
        needs = self._needs()
        by_dr = {r["requirement_id"]: r for r in base["requirements"]}
        from ..g2_targeted import pair
        roof_decided = decided.get("roof", [])  # 0.4.1: roof rationale corrections
        roof_pairs = {pair(x["requirement_a"], x["requirement_b"]) for x in roof_decided}
        drs = {c["requirement_id"] for c in decided["relations"]} | {r["requirement_id"] for r in decided["requirements"]}
        drs |= {d for p in roof_pairs for d in p}
        urs = {c["need_id"] for c in decided["relations"]}
        for rid in drs:
            urs |= set(by_dr[rid].get("linked_need_ids") or [])
        cited = {e for rid in drs for e in by_dr[rid].get("evidence_ids") or []}
        cited |= {e for n in needs if n["need_id"] in urs for e in n.get("evidence_ids") or []}
        cited |= {e for x in base.get("roof") or [] if pair(x.get("requirement_a"), x.get("requirement_b")) in roof_pairs
                  for e in x.get("evidence_ids") or []}
        usable, _ = self.usable_evidence()
        from ..adjudication import conflict_object
        v0107 = self._v0107()
        prev_keys = ("requirements", "roof", "mandatory_review_tags", "uncertainties")
        if v0107:  # 0.6.0: the v0.10.7 sections travel with the proposal (stamps are re-applied by the engine)
            prev_keys += tuple(k for k in rules_v0107.V0107_STAGE2_KEYS + R3_STAGE2_KEYS if k in base)
        prev = {k: base.get(k) for k in prev_keys}
        if v0107 and "roof_screening" in prev:
            prev["roof_screening"] = [{k: v for k, v in s.items() if k not in ("pair_id", "screen_rule_version",
                                                                             "screened_at")}
                                      for s in prev["roof_screening"] if isinstance(s, dict)]
        prev["conflicts"] = [conflict_object(c) for c in base.get("conflicts") or []]
        inputs = {"previous_output": prev,
                  "human_revision": {"relations": decided["relations"], "requirements": decided["requirements"],
                                     "roof": roof_decided},
                  "approved_needs": [n for n in needs if n["need_id"] in urs],
                  "evidence": [slim_evidence(e) for e in usable if e["evidence_id"] in cited],
                  "relation_scale": [0, 1, 3, 5, 7, 9],
                  "qfd_rules": (self.mem.get("rules/method_rules") or {}).get("stage2", {})}
        if v0107:
            inputs["handbook_v0107"] = self._v0107_inputs(rules_v0108.is_v0108(self.ctx.config))
        result = self.invoke("revise_requirements", self.KEY, inputs, attempt, notes or [])
        env = normalize_stage_payload(result, self.ctx.case_id, "requirements",
                                      extra={"roof": [], "mandatory_review_tags": []},
                                      keep=rules_v0107.V0107_STAGE2_KEYS + R3_STAGE2_KEYS if v0107 else ())
        self._finish_v0107(env)
        # 0.4.6: the base's [engine] notes stay verbatim (the agent saw them review-safe)
        env["uncertainties"] = g2_targeted.restore_engine_notes(base.get("uncertainties"), env["uncertainties"])
        payload = result.payload if isinstance(result.payload, dict) else {}
        env["targeted_revision"] = {
            "base_ref": rec["base_ref"], "revision_ref": {"key": "human/G2/revision", "version": revision_version},
            "request_id": rec["request_id"],
            "revision_log": [r for r in (payload.get("revision_log") or []) if isinstance(r, dict)]}
        ids = sorted({e for r in env["requirements"] for e in r.get("evidence_ids", [])})
        version = self.mem.put(self.KEY, env, evidence_ids=ids)
        self.record_run(self.KEY, env["status"], ids, model_version=result.model_version,
                        prompt_version=result.prompt_version, uncertainties=env["uncertainties"],
                        conflicts=env["conflicts"], output_ref=f"{self.KEY}@v{version}", attempt=attempt,
                        provenance=result.provenance, started_at=started,
                        revision_note=f"targeted G2 revision applying human decision {rec['request_id']}")
        return version

    def run_ur_removal(self, attempt: int, notes: list | None, carry: dict) -> int:
        """Stage 2 carry-over after URs were removed at G1 (RD-OD19a, 0.4.3): one
        revise_requirements packet that drops only the removed URs' relation columns
        from the proposal made before the return; no translate_qfd. Fidelity is
        checked by the quality checker; a DR left unlinked is kept for a person."""
        from ..adjudication import conflict_object
        from ..g2_targeted import droppable_evidence
        started = now_iso()
        base = self.mem.get(self.KEY, carry["base_ref"]["version"])
        removed = sorted(carry["removed_need_ids"])
        ap = current_approval(self.mem, "G1")
        g1_env = self.mem.get(ap["needs_ref"]["key"], ap["needs_ref"]["version"])
        droppable = droppable_evidence(g1_env["needs"], removed, ap["approved_need_ids"])
        v0107 = self._v0107()
        prev_keys = ("requirements", "roof", "mandatory_review_tags", "uncertainties")
        if v0107:
            prev_keys += tuple(k for k in rules_v0107.V0107_STAGE2_KEYS + R3_STAGE2_KEYS if k in base)
        prev = {k: base.get(k) for k in prev_keys}
        if v0107 and "roof_screening" in prev:
            prev["roof_screening"] = [{k: v for k, v in s.items() if k not in ("pair_id", "screen_rule_version",
                                                                             "screened_at")}
                                      for s in prev["roof_screening"] if isinstance(s, dict)]
        prev["conflicts"] = [conflict_object(c) for c in base.get("conflicts") or []]
        inputs = {"previous_output": prev,
                  "human_revision": {"relations": [], "requirements": [], "roof": [], "drop_need_columns": removed},
                  "droppable_evidence_ids": sorted(droppable),
                  "relation_scale": [0, 1, 3, 5, 7, 9],
                  "qfd_rules": (self.mem.get("rules/method_rules") or {}).get("stage2", {})}
        if v0107:
            inputs["handbook_v0107"] = self._v0107_inputs(rules_v0108.is_v0108(self.ctx.config))
        result = self.invoke("revise_requirements", self.KEY, inputs, attempt, notes or [])
        env = normalize_stage_payload(result, self.ctx.case_id, "requirements",
                                      extra={"roof": [], "mandatory_review_tags": []},
                                      keep=rules_v0107.V0107_STAGE2_KEYS + R3_STAGE2_KEYS if v0107 else ())
        self._finish_v0107(env)
        payload = result.payload if isinstance(result.payload, dict) else {}
        env["targeted_revision"] = {
            "source": "ur_removal", "base_ref": carry["base_ref"], "revision_ref": carry["adjudication_ref"],
            "approved_G1_ref": {"key": "approved/G1", "version": self.mem.latest_version("approved/G1")},
            "removed_need_ids": removed, "request_id": carry["request_id"],
            "revision_log": [r for r in (payload.get("revision_log") or []) if isinstance(r, dict)]}
        ids = sorted({e for r in env["requirements"] for e in r.get("evidence_ids", [])})
        version = self.mem.put(self.KEY, env, evidence_ids=ids)
        self.record_run(self.KEY, env["status"], ids, model_version=result.model_version,
                        prompt_version=result.prompt_version, uncertainties=env["uncertainties"],
                        conflicts=env["conflicts"], output_ref=f"{self.KEY}@v{version}", attempt=attempt,
                        provenance=result.provenance, started_at=started,
                        revision_note=f"UR removal carry-over (RD-OD19a): drop the columns of {', '.join(removed)}")
        return version


class ImportanceAssessor(Agent):
    """Handbook v0.10.7 G2-01 (0.6.0, RD-V0107-20261117): after G1 the NEED STRUCTURER proposes an evidence-bound
    k_i candidate (1–5) for every formal UR the research team did not rate, with the v0.10.7 candidate anchors.
    Candidates are labelled ai_estimate and become k_i only through the importance review (development / pilot:
    a person reviews every candidate). A merged or split UR is assessed from its own evidence. The engine never
    fills a gap. Kept apart from the DR proposal: a DR revision or return never re-assesses k while the approved
    URs are unchanged and the candidates are usable."""
    AGENT_ID = "need_structurer"
    KEY = "stage2/importance"

    def _usable_state(self, payload, needs: list, unrated: list) -> bool:
        usable, _ = self.usable_evidence()
        offered = {e for n in needs for e in n.get("evidence_ids") or []}
        user_rated = {r["need_id"] for r in self.mem.get("input/importance_records") or []}
        res = importance.assess(payload, [n["need_id"] for n in needs], {n["need_id"]: n for n in needs},
                                {e["evidence_id"] for e in usable} & offered, user_rated,
                                rules_v0108.is_v0108(self.ctx.config))
        return not res["duplicate_need_ids"] and not res["unknown_need_ids"] and all(
            v["state"] not in ("absent", "invalid") for v in res["per_need"].values())

    def run(self, attempt: int = 1, notes: list | None = None) -> int:
        started = now_iso()
        if self.agent_id == "single_llm":  # engine 0.10.1 condition A: no G1, its own non-abstained stage-1 URs
            needs = QFDTranslator(self.ctx, "single_llm")._needs()
            needs_ref = {"key": "stage1/needs", "version": self.mem.latest_version("stage1/needs")}
        else:
            needs = approved_needs(self.mem)
            needs_ref = {"key": "approved/G1", "version": self.mem.latest_version("approved/G1")}
        _, user_used, unrated = calc.resolve_importance([n["need_id"] for n in needs],
                                                        self.mem.get("input/importance_records"), [])
        prev = self.mem.get_entry(self.KEY)
        if prev and prev["payload"].get("needs_ref") == needs_ref and self._usable_state(prev["payload"], needs, unrated):
            return prev["version"]  # same approved URs, usable candidates: k is not re-assessed on a DR return
        ev_ids = sorted({e for n in needs for e in n["evidence_ids"]})
        usable, _ = self.usable_evidence()
        if unrated:
            inputs = {"approved_needs": needs,
                      "evidence": [slim_evidence(e) for e in usable if e["evidence_id"] in ev_ids],
                      "user_importance_ratings": [{"need_id": r["need_id"], "score": r["score"],
                                                   "provenance": r["provenance"],
                                                   "source_or_protocol": r["source_or_protocol"]} for r in user_used],
                      "importance_needed_for": unrated, "importance_rubric": rules_v0107.K_RUBRIC}
            if rules_v0108.is_v0108(self.ctx.config):  # 0.10.0: k argued from the consequences of the unmet need
                inputs["consequence_dimensions"] = list(rules_v0108.IMPACT_DIMENSIONS)
            result = self.invoke("assess_importance", self.KEY, inputs, attempt, notes or [])
            raw = result.payload.get("proposals") if isinstance(result.payload, dict) else None
            unc, conf = self._envelope_lists(result.payload, result.provenance)
            if raw is None:
                unc.append("no importance proposals generated: " + self._no_output_note(result))
            meta = dict(model_version=result.model_version, prompt_version=result.prompt_version,
                        provenance=result.provenance)
        else:  # every UR already has a research-team rating: nothing to propose, no packet
            raw, unc, conf = [], [], []
            meta = dict(model_version="n/a", prompt_version="n/a", provenance="engine")
        props = [dict(p) for p in raw or [] if isinstance(p, dict)]
        payload = {"case_id": self.ctx.case_id, "proposals": props, "rubric_version": rules_v0107.K_ANCHORS_VERSION,
                   "rubric_ratified": False, "requirements_ref": None, "needs_ref": needs_ref,
                   "proposed_by": self.agent_id}
        ids = sorted({e for p in props for e in (p.get("evidence_ids") or []) if isinstance(e, str)})
        v = self.mem.put(self.KEY, payload, evidence_ids=ids)
        self.ctx.log.event("importance_proposed", stage="stage2", agent_id=self.agent_id, status="proposed",
                           details={"ref": f"{self.KEY}@v{v}", "proposals": len(props), "needed_for": unrated,
                                    "rubric_version": rules_v0107.K_ANCHORS_VERSION, "rubric_ratified": False,
                                    "handbook_rules": rules_v0107.rules_of(self.ctx.config)})
        self.record_run(self.KEY, "proposed" if props or not unrated else "abstain", ids,
                        model_version=meta["model_version"], prompt_version=meta["prompt_version"],
                        uncertainties=unc, conflicts=conf, output_ref=f"{self.KEY}@v{v}", attempt=attempt,
                        provenance=meta["provenance"], started_at=started,
                        revision_note="; ".join(notes or []) or None)
        return v


class SOCEvaluator(Agent):
    AGENT_ID = "soc_evaluator"
    KEY = "stage3/soc"
    SUPPLEMENTARY = ("stage1/context_analysis", "input/contexts", "input/need_clues")

    def _inputs(self):
        if self.agent_id == "single_llm":  # condition A: reads its own earlier outputs
            calc2 = self.mem.get("stage2/qfd_calc") or {}
            active = set(calc2.get("active_requirement_ids") or [])
            env = self.mem.get("stage2/requirements") or {"requirements": []}
            reqs = [r for r in env["requirements"] if r["requirement_id"] in active]
            return reqs, {n["need_id"]: n for n in QFDTranslator(self.ctx, "single_llm")._needs()}
        reqs, _ = approved_requirements(self.mem)
        return reqs, {n["need_id"]: n for n in approved_needs(self.mem)}

    def run(self, attempt: int = 1, notes: list | None = None) -> int:
        started = now_iso()
        reqs, needs = self._inputs()
        ev_ids = sorted({e for r in reqs for e in r["evidence_ids"]} |
                        {e for r in reqs for nid in r["linked_need_ids"] for e in needs.get(nid, {}).get("evidence_ids", [])})
        usable, _ = self.usable_evidence()
        w = latest_weight_approval(self.mem, "soc_weights")
        inputs = {"approved_requirements": reqs,
                  "linked_needs": [needs[n] for n in sorted({x for r in reqs for x in r["linked_need_ids"]}) if n in needs],
                  "evidence": [slim_evidence(e) for e in usable if e["evidence_id"] in ev_ids],
                  "soc_rules": (self.mem.get("rules/method_rules") or {}).get("stage3", {}),
                  # display copy only (the calculation reads the approval record itself): a float such as
                  # 1/3 = 0.3333333333333333 is a 16-digit run that the external-transfer guard reads as an identifier
                  "approved_soc_weights_readonly": ({k: round(x, 6) for k, x in w["weights"].items()} if w else None)}
        if csi.amendment_on(self.ctx.config):  # proposed amendment CSI-0.2: which evidence may carry a goal (R-E)
            chain = csi.goal_evidence_chain(reqs, list(needs.values()))
            inputs["soc_amendment"] = {
                # no 8-digit run in anything sent to an agent: the transfer guard reads it as a possible identifier
                "amendment_id": csi.AMENDMENT_PACKET_LABEL, "status": csi.AMENDMENT_STATUS,
                "strong_link_min": csi.STRONG_LINK_MIN,
                "human_review_drs": list(self.ctx.config.get("soc_human_review_drs") or []),
                "per_dr": {rid: {"goal_evidence_ids": sorted(c["strong"]), "context_only_evidence_ids": sorted(c["weak"]),
                                 "qfd_links": {u: s for u, s in sorted(c["links"].items())}}
                           for rid, c in sorted(chain.items())}}
        supp = self.mem.retrieve_cross_stage({"keys": list(self.SUPPLEMENTARY), "evidence_ids": ev_ids})
        if supp["enabled"]:
            inputs["supplementary_context"] = supp["results"]
        result = self.invoke("evaluate_soc", self.KEY, inputs, attempt, notes or [])
        env = normalize_stage_payload(result, self.ctx.case_id, "assessments",
                                      keep=csi.STAGE3_KEYS if csi.is_csi(self.ctx.config) else ())
        ids = sorted({e for a in env["assessments"] for e in a.get("evidence_ids", [])})
        version = self.mem.put(self.KEY, env, evidence_ids=ids)
        self.record_run(self.KEY, env["status"], ids, model_version=result.model_version,
                        prompt_version=result.prompt_version, uncertainties=env["uncertainties"],
                        conflicts=env["conflicts"], output_ref=f"{self.KEY}@v{version}", attempt=attempt,
                        provenance=result.provenance, started_at=started,
                        revision_note="; ".join(notes or []) or None)
        return version


def normalize_stage_payload(result, case_id: str, items_key: str, extra: dict | None = None,
                            keep: tuple = ()) -> dict:
    """`keep` (0.6.0, v0.10.7): envelope sections copied verbatim when the agent returned them; a missing one stays
    missing (the Gate reports it; the engine never fills it)."""
    payload = result.payload
    unc, conf = [], []
    format_errors = []  # 0.14.0: wrong shapes go to QC as SCHEMA_INVALID (return), never a crash or a silent abstain

    def as_list(value, name):
        if value is None:
            return []
        if isinstance(value, list):
            return list(value)
        format_errors.append(f"{name} must be an array, got {type(value).__name__}")
        return []
    env = {"case_id": case_id, items_key: []}
    env.update({k: list(v) for k, v in (extra or {}).items()})
    if isinstance(payload, dict):
        env[items_key] = as_list(payload.get(items_key), items_key)
        for k in (extra or {}):
            env[k] = as_list(payload.get(k), k)
        for k in keep:
            if k in payload:
                env[k] = payload[k]
        u, conf = Agent._envelope_lists(payload, result.provenance)
        unc += u
    elif isinstance(payload, list):
        env[items_key] = list(payload)
    else:
        unc.append(f"no {items_key} generated: " + Agent._no_output_note(result))
    items = []
    for i, x in enumerate(env[items_key]):
        if isinstance(x, dict):
            items.append(dict(x, case_id=x.get("case_id", case_id)))
        else:
            format_errors.append(f"{items_key}[{i}] must be an object, got {type(x).__name__}")
    env[items_key] = items
    env.update(uncertainties=unc, conflicts=conf, status="proposed" if env[items_key] else "abstain")
    if format_errors:
        env["format_errors"] = format_errors
    return env


class Prioritizer(Agent):
    """Reactive / rule-based: calls the fixed calculator, never an LLM."""
    AGENT_ID = "prioritizer"
    KEY = "stage4/prioritization"

    def run(self) -> dict:
        started = now_iso()
        ap2, ap3 = current_approval(self.mem, "G2"), current_approval(self.mem, "G3")
        calc2 = self.mem.get(ap2["calc_ref"]["key"], ap2["calc_ref"]["version"])
        calc3 = self.mem.get(ap3["calc_ref"]["key"], ap3["calc_ref"]["version"])
        ab = latest_weight_approval(self.mem, "integration_weights")
        if ab is None:
            self.record_run(self.KEY, "abstain", [], uncertainties=["alpha/beta not approved; nothing computed"],
                            started_at=started, provenance="deterministic_calculator")
            return {"status": "alpha_beta_not_approved"}
        decision = self.mem.get("human/method_decision")
        out = build_prioritization(self.ctx.case_id, calc2["q"], calc3["s"], ab["weights"], decision)
        from .. import rules_r3
        handoff.require_valid(self.KEY, out["prioritization"], r3=rules_r3.is_r3(self.ctx.config))
        v = self.mem.put(self.KEY, out["prioritization"])
        result = {"status": "ok", "prioritization_ref": {"key": self.KEY, "version": v},
                  "integration_weights_approval": ab}
        if out["final_selection"] is not None:
            fv = self.mem.put("stage4/final_selection", out["final_selection"])
            result["final_selection_ref"] = {"key": "stage4/final_selection", "version": fv}
        self.record_run(self.KEY, "proposed", [], model_version="deterministic:smpf_scoring",
                        prompt_version="n/a (rule-based)", output_ref=f"{self.KEY}@v{v}",
                        started_at=started, provenance="deterministic_calculator")
        return result


def build_prioritization(case_id: str, q: dict, s: dict, ab: dict, decision: dict | None) -> dict:
    rows = calc.compute_prioritization(q, s, ab)
    pri = {"case_id": case_id, "formula_version": "0.7", "final_method": None,
           "method_selection_decision": None, "integration_weights": ab, "requirements": rows,
           "system_status": "awaiting_design_team_method_selection"}
    final = None
    if decision:
        from .. import rules_r3
        ordered = calc.apply_method_decision(rows, decision)
        pri.update(final_method=decision["method"], method_selection_decision=decision,
                   system_status=("final_method_from_preregistered_ranking_policy"  # engine 0.15.0, R3 D01
                                  if rules_r3.is_policy_record(decision) else "final_method_selected_by_design_team"))
        final = {"decision_id": decision["decision_id"], "decision_version": decision["decision_version"],
                 "method": decision["method"], "ordered_requirement_ids": [r["requirement_id"] for r in ordered],
                 "rows": ordered}
    return {"prioritization": pri, "final_selection": final}


# ---------------------------------------------------------------- engine 0.18.0 (R3 B6): condition A self-check
class SelfCheckInvalid(Exception):
    """A's self-check answer does not have one verdict per checklist item or a valid finding list."""


SELF_CHECK_GATE = {"stage1": "G1", "stage2": "G2"}  # only to reuse the same checklist items as B1 (A has no Gate)
SELF_STAGE_KEY = {"stage1": "stage1/needs", "stage2": "stage2/requirements"}
SELF_REVISE_TASK = {"stage1": "self_revise_needs", "stage2": "self_revise_requirements"}
STAMPS = ("r3_deep_review", "r3_revision_scope", "targeted_revision", "format_errors")


def _strip(env: dict) -> dict:
    return {k: v for k, v in (env or {}).items() if k not in STAMPS}


def contract_form(env: dict) -> dict:
    """A stored stage output as the agent's output contract writes it (engine 0.20.6, R3 C): engine stamps left out,
    the stored conflict strings back to objects and the roof screening without the engine's screening fields, as the
    targeted revisions already give their previous_output. A scoped return or A's self-revision tells the agent to
    copy every other item exactly as in previous_output; with the stored forms the live QFD translator copied the
    conflict strings and its answer failed the output schema (build6, G2)."""
    from ..adjudication import conflict_object
    prev = _strip(env)
    if isinstance(prev.get("conflicts"), list):
        prev["conflicts"] = [conflict_object(c) if isinstance(c, str) else c for c in prev["conflicts"]]
    if isinstance(prev.get("roof_screening"), list):
        prev["roof_screening"] = [{k: v for k, v in s.items() if k not in ("pair_id", "screen_rule_version",
                                                                         "screened_at")}
                                  for s in prev["roof_screening"] if isinstance(s, dict)]
    return prev


class SelfCheck(Agent):
    """Condition A only (A rule steps 3-4): the same single LLM checks its own stage output in a new packet, then
    revises it locally. The engine supplies the shared hard validation findings, the same checklist items B1's QC
    reviews, and the revision scope (R04); it never analyses for A."""
    AGENT_ID = "single_llm"

    def _evidence(self, stage: str, env: dict) -> list:
        usable, _ = self.usable_evidence()
        if stage == "stage1":
            return [slim_evidence(e) for e in usable]
        needs = QFDTranslator(self.ctx, self.agent_id)._needs()
        cited = {e for n in needs for e in n.get("evidence_ids") or []}
        cited |= {e for r in env.get("requirements") or [] for e in r.get("evidence_ids") or []}
        return [slim_evidence(e) for e in usable if e["evidence_id"] in cited]

    def v2_items(self, stage: str, env: dict, prior_claims: list | None = None, reviewed=None) -> list:
        """Engine 0.27.0 (R3-CANDIDATE-RULES-v2, P1): the same assessment items B1's QC answers (A has no declines).
        Engine 0.29.0 (v3, D-17): plus the v3 items; `prior_claims` = the claims A's checks judged unsupported."""
        from .. import r3_audit, r3_v2, r3_v3
        if not r3_v2.is_v2(self.ctx.config):
            return []
        v3 = r3_v3.is_v3(self.ctx.config)
        if stage == "stage1":
            act = {n.get("need_id") for n in env.get("needs") or [] if isinstance(n, dict)
                   and n.get("status") != "abstain"}
            if v3:
                return r3_v3.g1_items(env, act, self.mem.get("input/core_need_criteria"), prior_claims, self.mem.get,
                                      reviewed)
            return r3_v2.g1_items(env, act, self.mem.get("input/core_need_criteria"))
        if v3:
            return r3_v3.g2_items(env, self.mem.get, self.ctx.config, r3_audit.core_map(self.mem.get("stage1/needs"), self.ctx.config),
                                  reviewed)
        return r3_v2.redesign_items(env, r3_v2.lowered_after_return(env, self.mem.get, self.ctx.config))

    def check(self, stage: str, env: dict, version: int, engine_findings: list, round_no: int,
              prior_claims: list | None = None, reviewed=None) -> dict:
        """`reviewed(key, version)` (engine 0.29.1, ENG-B15-02): the versions A's complete self-checks reviewed, from
        the run's own self-check history (the agent's memory view does not read selfcheck/)."""
        from .. import qc_scope, r3_v2
        from .backends import SEMANTIC_QC_CODES, SEMANTIC_QC_CODES_V1
        key = SELF_STAGE_KEY[stage]
        checklist = qc_scope.checklist_items(SELF_CHECK_GATE[stage], env)
        inputs = {"stage": stage, "round": round_no, "output_ref": {"key": key, "version": version},
                  "stage_output": _strip(env), "evidence": self._evidence(stage, env),
                  "engine_findings": engine_findings, "checklist": checklist}
        if stage == "stage2":
            inputs["approved_needs"] = QFDTranslator(self.ctx, self.agent_id)._needs()
        v2 = r3_v2.is_v2(self.ctx.config)
        items = self.v2_items(stage, env, prior_claims, reviewed) if v2 else []
        if v2:  # engine 0.27.0: the same v2 items and criteria as B1's QC, judged by A itself (not independent, P1)
            inputs["r3_v2"] = {"assessment_items": items,
                               "note": "R3-CANDIDATE-RULES-v2: answer every assessment item in r3_v2_assessments; a "
                                       "correct quote alone is never support (C1); criterion wording is never "
                                       "evidence"}
            from .. import r3_v3
            if r3_v3.is_v3(self.ctx.config):  # engine 0.29.0: the same note as B1's QC packet
                inputs["r3_v2"]["note"] += ("; R3-CANDIDATE-RULES-v3: also prior_claim_assessments, "
                                            "inference_assessments, coverage_effect_assessments and "
                                            "counterevidence_removal_assessments by item_id")
            from .. import r3_need_rule
            crit = [] if r3_need_rule.enabled(self.ctx.config) else self.mem.get("input/core_need_criteria") or []
            if stage == "stage1" and crit:
                inputs["r3_v2"]["core_need_criteria"] = crit
        result = self.invoke("self_check", key, inputs, round_no + 1, [])
        p = result.payload if isinstance(result.payload, dict) else {}
        findings = [f for f in p.get("findings") or [] if isinstance(f, dict)]
        codes = SEMANTIC_QC_CODES_V1 if v2 else SEMANTIC_QC_CODES  # 0.27.0: E7 parity with B1's QC
        bad = [f for f in findings if f.get("code") not in codes or not isinstance(f.get("subject"), str)
               or not str(f.get("message") or "").strip()]
        cov = qc_scope.validate_coverage(SELF_CHECK_GATE[stage], env, p.get("checklist_results"), findings)
        vv = r3_v2.validate_assessments(items, p.get("r3_v2_assessments")) if v2 else {"complete": True, "missing": []}
        if not isinstance(result.payload, dict) or bad or not cov["complete"] or not vv["complete"]:
            raise SelfCheckInvalid(f"{stage} self-check round {round_no}: invalid answer (findings invalid "
                                   f"{len(bad)}, checklist missing {cov['missing'][:5]}, unbacked "
                                   f"{cov['finding_without_finding'][:5]}, v2 assessments missing "
                                   f"{vv['missing'][:5]} invalid {vv.get('invalid', [])[:5]})")
        rec = {"stage": stage, "round": round_no, "output_ref": inputs["output_ref"], "findings": findings,
               "checklist_coverage": {k: cov[k] for k in ("required", "covered", "complete", "verdicts",
                                                          "verdict_by_item")},
               "engine_findings": engine_findings, "prompt_version": result.prompt_version,
               "model_version": result.model_version, "provenance": result.provenance}
        if v2:
            from .. import r3_gov
            rec["r3_v2"] = {"ruleset_id": r3_gov.ruleset_label(self.ctx.config),
                            "items": [{"item_id": i["item_id"], "type": i["type"]} for i in items],
                            "assessments": r3_v2.kept_assessments(items, p.get("r3_v2_assessments")),
                            "validation": vv, "judged_by": "A self-check (same single LLM, not independent)"}
        self.mem.put(f"selfcheck/{stage}", rec)
        self.ctx.log.event("self_check", stage=stage, agent_id=self.agent_id, status="findings" if findings else "ok",
                           prompt_version=result.prompt_version, model_version=result.model_version,
                           details={"round": round_no, "version": version, "findings": len(findings),
                                    "engine_findings": len(engine_findings),
                                    "codes": sorted({f["code"] for f in findings})})
        return rec

    def revise(self, stage: str, env: dict, version: int, issues: list, scope: dict, round_no: int):
        """One self-revision. Returns (normalised env, result); the caller checks the scope before storing it."""
        task = SELF_REVISE_TASK[stage]
        if stage == "stage1":
            inputs = NeedStructurer(self.ctx, self.agent_id).build_inputs()
        else:
            qt = QFDTranslator(self.ctx, self.agent_id)
            needs = qt._needs()
            ev_ids = sorted({e for n in needs for e in n["evidence_ids"]})
            usable, _ = self.usable_evidence()
            inputs = {"approved_needs": needs, "evidence": [slim_evidence(e) for e in usable
                                                            if e["evidence_id"] in ev_ids],
                      "relation_scale": [0, 1, 3, 5, 7, 9],
                      "qfd_rules": (self.mem.get("rules/method_rules") or {}).get("stage2", {}),
                      "handbook_v0107": qt._v0107_inputs(rules_v0108.is_v0108(self.ctx.config))}
            r3 = qt.r3_inputs()
            if r3 is not None:
                inputs["r3"] = r3
            from .. import r3_count_cap  # engine 0.35.0: the self-revision of stage 2 carries the shared cap too
            if r3_count_cap.configured(self.ctx.config):
                inputs["count_cap"] = r3_count_cap.packet_input(self.ctx.config)
        from .. import r3_lifecycle
        inputs.update(previous_output=contract_form(env), issues=issues, revision_scope=r3_lifecycle.packet_scope(scope))
        from .. import r3_idstab  # engine 0.44.0 (IDS1): A's self-revision gets the same id registry as B1's regeneration
        _reg = r3_idstab.registry_input(self.ctx.config, self.mem, SELF_STAGE_KEY[stage], stage)
        if _reg:
            inputs["id_registry"] = _reg
        result = self.invoke(task, SELF_STAGE_KEY[stage], inputs, round_no + 1, [])
        if stage == "stage1":
            new = normalize_needs_payload(result, self.ctx.case_id)
        else:
            new = normalize_stage_payload(result, self.ctx.case_id, "requirements",
                                          extra={"roof": [], "mandatory_review_tags": []},
                                          keep=rules_v0107.V0107_STAGE2_KEYS + R3_STAGE2_KEYS)
            QFDTranslator(self.ctx, self.agent_id)._finish_v0107(new)
        if isinstance(result.payload, dict) and isinstance(result.payload.get("revision_log"), list):
            new["revision_log"] = result.payload["revision_log"]
        new["r3_revision_scope"] = scope
        return new, result

    def restore(self, stage: str, env: dict, from_version: int, round_no: int) -> int:
        """Engine 0.35.0 (R-A2 last valid version): an earlier stored version becomes the stage output again, as a NEW
        stored version with the same content (nothing is rewritten, nothing is invented); the engine's log event
        `r3_a_version_fallback` says which version it is."""
        key = SELF_STAGE_KEY[stage]
        items = env.get("needs") if stage == "stage1" else env.get("requirements")
        ids = sorted({e for x in items or [] for e in x.get("evidence_ids", [])})
        version = self.mem.put(key, env, evidence_ids=ids)
        self.record_run(key, env.get("status", "proposed"), ids, model_version="n/a (engine restore)",
                        prompt_version="n/a", uncertainties=env.get("uncertainties") or [],
                        conflicts=env.get("conflicts") or [], output_ref=f"{key}@v{version}", attempt=round_no + 1,
                        provenance=None,
                        revision_note=f"engine restored the content of v{from_version}: the latest version meeting the "
                                      "count cap and the execution conditions (R-A2, no agent output)")
        return version

    def store(self, stage: str, new: dict, result, round_no: int) -> int:
        key = SELF_STAGE_KEY[stage]
        items = new.get("needs") if stage == "stage1" else new.get("requirements")
        ids = sorted({e for x in items or [] for e in x.get("evidence_ids", [])})
        version = self.mem.put(key, new, evidence_ids=ids)
        self.record_run(key, new.get("status", "proposed"), ids, model_version=result.model_version,
                        prompt_version=result.prompt_version, uncertainties=new.get("uncertainties") or [],
                        conflicts=new.get("conflicts") or [], output_ref=f"{key}@v{version}", attempt=round_no + 1,
                        provenance=result.provenance, revision_note=f"self-revision round {round_no} (R3 B6)")
        return version
