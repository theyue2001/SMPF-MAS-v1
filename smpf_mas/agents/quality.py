"""Quality checker (supervisory): independent G1–G4 hard checks.

It only reads and writes gate reports. It never edits domain content. Only the
hard rules in 05/01 and stage_gates_v06_draft.json are implemented; numeric
thresholds are not calibrated and are reported as such (DECISION_REGISTER #2).
"""
from __future__ import annotations

import re

from .. import rating_input
from .. import (FORMULA_VERSION, METHOD_VERSION, adjudication, calc, csi, g2_targeted, handoff, importance, limit_policy,
               limit_review, qc_scope, r3_audit, ranking_policy, rules_r3, rules_v0107, rules_v0108, scoring, soc_review,
               trace_checks)
from .. import evidence as ev
from ..schema import validate_named
from ..util import now_iso, sha256_obj
from ..views import approved_needs, approved_requirements, current_approval, human_importance, latest_weight_approval
from .domain import INVALID_OUTPUT_PREFIX, Agent


def _ruleset_label(config) -> str:
    """The candidate rule set of a v1-family run (engine 0.29.0: a v3 run's records say v3)."""
    from .. import r3_gov
    return r3_gov.ruleset_label(config)


SEV_ORDER = ("blocked", "escalate", "abstain")


class Issue(dict):
    pass


def make_issue(gate, code, severity, subject, message, *, waivable=False, content=None,
               requires_input=None, evidence_ids=(), detail=None):
    subject_hash = sha256_obj(content)[:16] if content is not None else "-"
    out = Issue(issue_id=sha256_obj([gate, code, subject, subject_hash])[:16], code=code, severity=severity,
                subject=str(subject), message=message, waivable=waivable, requires_input=requires_input,
                evidence_ids=list(evidence_ids), resolution="informational" if severity == "info" else "open")
    if detail is not None:  # engine 0.26.0 (r3_ruleset v1): structured detail; absent elsewhere (reports unchanged)
        out["detail"] = detail
    if content is not None:  # S5 M-4 (RD-R3-M2-IMPL-20261204): the hash already folded into issue_id, written out
        out["content_hash"] = subject_hash
    return out


V1_DETAIL_CODES = ("R3_TAGGED_ASSUMPTION_CONFIRM", "R3_CONSTRAINT_VIOLATION", "R3_CONSTRAINT_RULE_CONFLICT",
                   "R3_CONSTRAINT_NEEDS_REMAP", "R3_CONSTRAINT_PREMISE_REVIEW", "R3_ADJUDICATION_NOT_EFFECTIVE",
                   "R3_ADJUDICATION_STALE", "R3_ADJUDICATION_IMPLEMENTATION_CONFIRM",
                   "R3_ASSUMPTION_MATERIAL_UNRESOLVED", "R3_SELF_RECLASSIFY",
                   # engine 0.27.0 (v2): the records a person or a later check reads back
                   "R3_UR_CLAIM_UNSUPPORTED", "R3_CRITERION_WORDING_UNSUPPORTED", "R3_REDESIGN_EXIT",
                   "R3_ASSUMPTION_LINEAGE_MISSING", "R3_ASSUMPTION_LINEAGE_INVALID", "R3_SCOPE_EXPANSION_DECLINED",
                   "R3_SCOPE_DECLINE_CONTESTED", "R3_SCOPE_DECLINE_PENDING_QC",
                   # engine 0.45.1: an earlier decline replaced by a later one that passed the independent QC
                   "R3_SCOPE_DECLINE_SUPERSEDED")


def _norm_text(t: str) -> str:
    return re.sub(r"[\s\W_]+", "", (t or "").lower())


def empty_stage_output(payload) -> bool:
    """0.4.6: a stage output with nothing to review - status abstain and no items
    (e.g. the domain agent's packet was blocked). Its gate never passes on it: the
    deterministic checks return it to the domain agent."""
    if not isinstance(payload, dict) or payload.get("status") != "abstain":
        return False
    return not (payload.get("needs") or payload.get("requirements") or payload.get("assessments"))


class QualityChecker(Agent):
    AGENT_ID = "quality_checker"

    def __init__(self, ctx):
        super().__init__(ctx)
        self.evidence = {e["evidence_id"]: e for e in (self.mem.get("input/evidence") or [])}

    def _simulation_permitted(self) -> bool:
        """Engine 0.11.0 (v0.10.9-dev): SIMULATED SOC values are permitted (and labelled) in DEVELOPMENT mode - a
        development run or a pilot sandbox - and refused in a FORMAL run (including a legacy undeclared run)."""
        from .. import evaluation_mode
        return evaluation_mode.is_development(self.ctx.config, self.ctx.sandbox is not None)

    # ----------------------------------------------------------------- common
    def _waivers(self):
        return self.mem.get("workflow/waivers") or {}

    def _exclusions(self, gate):
        return set((self.mem.get("workflow/exclusions") or {}).get(gate, []))

    def _evidence_issues(self, gate, subject, ids, content):
        out = []
        for eid in ids:
            item = self.evidence.get(eid)
            if item is None:
                out.append(make_issue(gate, "EVIDENCE_NOT_FOUND", "blocked", subject,
                                      f"{subject} cites {eid}, which is not in the case evidence (possible source hallucination)",
                                      content=content, evidence_ids=[eid]))
                continue
            ok, why = ev.usable_for_analysis(item, self.ctx.authorization)
            if not ok:
                out.append(make_issue(gate, "EVIDENCE_NOT_AUTHORIZED", "blocked", subject,
                                      f"{subject} cites {eid}: {why}", content=content, evidence_ids=[eid]))
        return out

    def _status_issues(self, gate, subject, status, content, kind):
        if status == "approved":
            return [make_issue(gate, "AGENT_SELF_APPROVAL", "return", subject,
                               f"{kind} {subject} arrived as 'approved'; agents may only propose", content=content)]
        if status == "abstain":
            return [make_issue(gate, f"{kind.upper()}_ABSTAIN", "escalate", subject,
                               f"{kind} {subject} abstained; revise or explicitly not evaluate", content=content)]
        if status == "needs_review":
            return [make_issue(gate, f"{kind.upper()}_NEEDS_REVIEW", "escalate", subject,
                               f"{kind} {subject} flagged needs_review by the agent", waivable=True, content=content)]
        return []

    # ----------------------------------------------------------------- semantic review (advisory)
    SEMANTIC_KEYS = {"G1": "stage1/needs", "G2": "stage2/requirements", "G3": "stage3/soc"}

    # ---- Q-2 / Q-3 (engine 0.4.5, RD-Q2/RD-Q3-20261109)
    @staticmethod
    def qualifies_for_approval(rec) -> bool:
        """A review that may stand as the one complete, independent check before a gate
        approval: completed, full scope, every checklist item covered (Q-2/Q-3)."""
        return bool(rec) and rec.get("status") == "completed" and rec.get("scope") == "full" \
            and (rec.get("coverage") or {}).get("complete") is True

    def _qc_records(self, gate) -> list:
        key = f"gate/{gate}/semantic_qc"
        return [r for r in (self.mem.get(key, n) for n in range(1, (self.mem.latest_version(key) or 0) + 1)) if r]

    def _finding_issues(self, gate, rec) -> list:
        return [make_issue(gate, f"SEMANTIC_QC_{f['code']}", "escalate", f["subject"],
                           f"[semantic QC, advisory] {f['message']}", waivable=True, content=f,
                           evidence_ids=f["evidence_ids"]) for f in rec.get("findings") or []]

    def _open_findings(self, gate, rec) -> list:
        waived = self._waivers()
        return [i for i in self._finding_issues(gate, rec) if i["issue_id"] not in waived]

    def _g3_subject(self, soc_ref: dict, payload: dict, upto=None):
        """G3 review subject: the SOC output plus the human SOC rating reviews (P1) bound to
        that version, up to review entry `upto`. Researcher 2026-11-09: new SOC ratings must
        be checked before Gate approval, so a new review makes a new subject."""
        entries = [(v, e) for v, e in soc_review.load_entries(self.mem) if upto is None or v <= upto]
        reviews = soc_review.current_reviews(entries, soc_ref)
        if not reviews:
            return dict(soc_ref), payload, []
        eff, _ = soc_review.overlay(payload.get("assessments") or [], reviews)
        for a in eff:
            hr = {d: reviews[(a.get("requirement_id"), d)][0] for d in scoring.SOC_DIMS
                  if (a.get("requirement_id"), d) in reviews}
            if hr:
                a["human_reviews"] = hr
        ref = dict(soc_ref, soc_review={"key": soc_review.KEY, "version": max(v for _, v in reviews.values())})
        return ref, dict(payload, assessments=eff), [reviews[k][0] for k in sorted(reviews)]

    def _review_subject(self, gate: str, entry: dict):
        """(subject_ref, payload as reviewed, human SOC review records) for this gate's review."""
        ref = {"key": self.SEMANTIC_KEYS[gate], "version": entry["version"]}
        if gate != "G3":
            return ref, entry["payload"], []
        return self._g3_subject(ref, entry["payload"])

    def _payload_for_ref(self, gate: str, sref: dict):
        payload = self.mem.get(sref["key"], sref["version"])
        if gate == "G3" and sref.get("soc_review"):
            return self._g3_subject({"key": sref["key"], "version": sref["version"]}, payload,
                                    upto=sref["soc_review"]["version"])[1]
        return payload

    def _plan_scope(self, gate, ref, payload, records):
        """Q-3: impact scope when an earlier subject of this output had a complete full
        review at this gate and the change does not touch every item; otherwise full."""
        items = qc_scope.checklist_items(gate, payload)
        base = next((r for r in reversed(records) if self.qualifies_for_approval(r) and r["subject_ref"] != ref
                     and r["subject_ref"]["key"] == ref["key"] and r["subject_ref"]["version"] <= ref["version"]), None)
        if base is None:
            return "full", items, None
        imp = qc_scope.impact_items(gate, self._payload_for_ref(gate, base["subject_ref"]), payload,
                                    base.get("coverage"))
        if imp["is_everything"] or not imp["items"]:
            return "full", items, None
        by_id = {i["item_id"]: i for i in items}
        return "impact", [dict(by_id[i], reasons=imp["reasons"][i]) for i in imp["items"]], {
            "base_ref": base["subject_ref"], "changed_items": imp["changed"], "all_items": imp["all_items"]}

    def semantic_review(self, gate: str):
        """Ask the smpf-quality-checker subagent for an advisory semantic review of
        the current stage output. Findings only ever become escalations.

        0.4.5: every review carries the stage-specific checklist and must return one
        verdict per item (Q-2); between revisions only the changed and affected items
        are reviewed (Q-3, impact scope), and before the gate can pass the current
        output gets its own complete full-scope review, which sees no earlier QC result
        except the findings a person explicitly accepted."""
        from .backends import SEMANTIC_QC_CODES, SEMANTIC_QC_CODES_V1  # local: avoid import cycle at module load
        from .. import r3_gov
        v1 = r3_gov.is_v1(self.ctx.config)
        codes = SEMANTIC_QC_CODES_V1 if v1 else SEMANTIC_QC_CODES
        key = self.SEMANTIC_KEYS[gate]
        entry = self.mem.get_entry(key)
        if entry is None:
            return None
        ref, payload, human_soc = self._review_subject(gate, entry)
        records = self._qc_records(gate)
        mine = [r for r in records if r.get("subject_ref") == ref]
        latest = mine[-1] if mine else None
        if empty_stage_output(payload) and not human_soc:  # 0.4.6: no QC packet for an empty output
            if latest and latest.get("trigger") == "empty_stage_output":
                return latest
            rec = {"gate_id": gate, "subject_ref": ref, "status": "not_performed", "findings": [],
                   "invalid_findings": 0, "model_version": "n/a", "prompt_version": "n/a", "provenance": "engine",
                   "note": "nothing to review: the stage output is empty (status abstain, no items); no QC packet "
                           "was sent; the gate returns the output to the domain agent",
                   "scope": None, "trigger": "empty_stage_output", "review_run": 0,
                   "checklist_version": qc_scope.CHECKLIST_VERSION, "coverage": None, "change_impact": None}
            self.mem.put(f"gate/{gate}/semantic_qc", rec)
            return rec
        # engine 0.45.1: a completed review that holds no answer for one of the researcher's declines (a record made
        # before declines were keyed by decline_id) is asked again on the same version; nothing else changes
        stale_declines = bool(latest) and latest["status"] == "completed" and self.v2_declines_pending(gate)
        if latest and latest["status"] != "retry_requested" and not stale_declines:
            if self.qualifies_for_approval(latest) or latest["status"] != "completed":
                return latest  # complete full review; or not performed / incomplete (a person decides on a retry)
            if self._open_findings(gate, latest):
                return latest  # impact or pre-0.4.5 review with open findings: the person decides first
            scope, checklist, impact = "full", qc_scope.checklist_items(gate, payload), None
            trigger = "pre_approval_full_review"
        else:
            scope, checklist, impact = self._plan_scope(gate, ref, payload, records)
            trigger = "retry" if latest else ("change_impact" if impact else "first_review_of_version")
        items = payload.get("needs") or payload.get("requirements") or payload.get("assessments") or []
        cited = {e for it in items for e in it.get("evidence_ids", [])}
        cited |= {e for r in human_soc for e in r.get("evidence_ids", [])}
        if gate != "G1":
            cited |= {e for n in approved_needs(self.mem) for e in n.get("evidence_ids", [])}
        elif rules_v0108.is_v0108(self.ctx.config):
            # 0.10.0 handbook v0.10.8: the reviewer checks every evidence_audit status (context_only,
            # out_of_scope, ...) against its excerpt, so every audited item goes in, not only the cited ones
            cited |= {a.get("evidence_id") for a in payload.get("evidence_audit") or [] if isinstance(a, dict)}
        usable, _ = self.usable_evidence()
        from ..views import slim_evidence
        # engine bookkeeping (targeted_revision: request IDs with timestamps) is not review
        # content; the reviewer gets the human decisions themselves below (0.3.5)
        stage_output = {k: v for k, v in payload.items() if k not in ("targeted_revision", "r3_revision_scope")}
        if isinstance(stage_output.get("uncertainties"), list):  # 0.4.6: same rule for [engine] notes (request IDs)
            stage_output["uncertainties"] = [g2_targeted.review_safe(u) for u in stage_output["uncertainties"]]
        inputs = {"gate_id": gate, "stage_output": stage_output,
                  "evidence": [slim_evidence(e) for e in usable if e["evidence_id"] in cited]}
        from .. import r3_b1_general
        if gate == "G1" and r3_b1_general.rollback_enabled(self.ctx.config):
            cv = self.mem.latest_version("stage1/context_analysis")
            if cv and cv > 1:  # engine 0.44.0 (B1-GEN7): the context analysis was re-executed; the QC inspects it itself
                ca = self.mem.get("stage1/context_analysis") or {}
                inputs["context_analysis"] = {"version": cv, **{k: ca.get(k) for k in (
                    "context_summaries", "risks", "uncertainties", "conflicts", "data_gaps", "status")}}
        if gate == "G1" and payload.get("targeted_revision"):
            rounds = self._g1_rounds(payload)  # latest round first (0.3.7: every round, not only the last)
            inputs["human_adjudication"] = {
                "needs": rounds[0]["needs"],
                "conflicts": [{k: c[k] for k in ("conflict_text", "resolution", "rationale")}
                              for a in rounds for c in a["conflicts"]],
                "earlier_need_decisions": [e for a in rounds[1:] for e in a["needs"]]}
        if gate == "G2" and payload.get("targeted_revision"):  # E-1: the decided relation values / DR wording
            rounds = self._g2_rounds(payload)  # latest round first (0.4.1: one consolidated review)
            # 0.4.3: a UR-removal round (RD-OD19a) adds drop_need_columns; other rounds keep their shape
            def drop(r):
                return {"drop_need_columns": r["drop_need_columns"]} if "drop_need_columns" in r else {}
            inputs["human_adjudication"] = {"relations": rounds[0]["relations"],
                                            "requirements": rounds[0]["requirements"],
                                            "roof": rounds[0].get("roof", []),
                                            **drop(rounds[0]),
                                            "earlier_decisions": [dict({k: r.get(k, []) for k in
                                                                        ("relations", "requirements", "roof")},
                                                                       **drop(r))
                                                                  for r in rounds[1:]],
                                            "accepted_findings": self._accepted_findings(gate)}
        if gate in ("G2", "G3"):
            inputs["approved_needs"] = approved_needs(self.mem)
        if gate == "G3":
            inputs["approved_requirements"] = approved_requirements(self.mem)[0]
            if human_soc:  # P1 ratings a person entered: checked like the candidates before approval
                inputs["human_soc_reviews"] = human_soc
        # Q-2 / Q-3: what must be checked, item by item (deterministic, qc_scope.py)
        inputs["review_scope"] = scope
        inputs["checklist_version"] = qc_scope.CHECKLIST_VERSION
        inputs["checklist"] = checklist
        if impact:
            inputs["change_impact"] = {"changed_items": impact["changed_items"],
                                       "since_version": impact["base_ref"]["version"],
                                       **({"since_soc_review": impact["base_ref"]["soc_review"]["version"]}
                                          if impact["base_ref"].get("soc_review") else {})}
        # n-th review of this version: a retry or the pre-approval review is a new packet
        inputs["review_run"] = sum(1 for r in mine if r["status"] != "retry_requested") + 1
        if v1 and gate == "G2":  # engine 0.26.0: C-9 / C-10 / C-11 review inputs, C-8 change classification (D-3)
            inputs["r3_governance_v1"] = self._v1_qc_inputs(payload, entry["version"])
        v2_items = None
        if self._v2() and gate in ("G1", "G2"):  # engine 0.27.0 (R3-CANDIDATE-RULES-v2): structured assessments
            v2_items = self._v2_items(gate, payload)
            inputs["r3_v2"] = self._v2_qc_inputs(gate, v2_items)
        result = self.invoke("semantic_qc", key, inputs, entry["version"], [])
        findings, invalid = [], 0
        raw = result.payload if isinstance(result.payload, dict) else {}
        for f in raw.get("findings") or []:
            if isinstance(f, dict) and f.get("code") in codes and isinstance(f.get("subject"), str) \
                    and isinstance(f.get("message"), str):
                findings.append({"subject": f["subject"], "code": f["code"], "message": f["message"],
                                 "evidence_ids": [x for x in f.get("evidence_ids") or [] if isinstance(x, str)]})
            else:
                invalid += 1
        cov = qc_scope.validate_coverage(gate, payload, raw.get("checklist_results"), findings,
                                         required_ids=[c["item_id"] for c in checklist])
        notes = result.notes + ([result.error] if result.error else [])
        if result.payload is None or raw.get("status") != "completed":
            status = "not_performed"
        elif not cov["complete"]:
            status = "incomplete"  # Q-2: an incomplete ledger is not a completed review
            notes.append(f"checklist coverage incomplete: {cov['covered']}/{cov['required']} covered; missing "
                         f"{cov['missing'][:8]}{' …' if len(cov['missing']) > 8 else ''}; duplicate {cov['duplicate']}; "
                         f"invalid {cov['invalid'][:5]}; finding verdict without a finding {cov['finding_without_finding']}")
        else:
            status = "completed"
        v2_rec = None
        if v2_items is not None:  # engine 0.27.0 (C1, T-C1-N2): a missing or malformed assessment = incomplete review
            from .. import r3_v2
            vv = r3_v2.validate_assessments(v2_items, raw.get("r3_v2_assessments"))
            v2_rec = {"ruleset_id": _ruleset_label(self.ctx.config), "items": [{"item_id": i["item_id"], "type": i["type"]}
                                                                  for i in v2_items],
                      "assessments": r3_v2.kept_assessments(v2_items, raw.get("r3_v2_assessments")), "validation": vv}
            if status == "completed" and not vv["complete"]:
                status = "incomplete"
                notes.append(f"R3-CANDIDATE-RULES-v2 assessments incomplete: missing {vv['missing'][:8]}, invalid "
                             f"{vv['invalid'][:8]}")
        rec = {"gate_id": gate, "subject_ref": ref, "status": status, "findings": findings,
               "invalid_findings": invalid, "model_version": result.model_version,
               "prompt_version": result.prompt_version, "provenance": result.provenance,
               "note": "; ".join(notes),
               "scope": scope, "trigger": trigger, "review_run": inputs["review_run"],
               "checklist_version": qc_scope.CHECKLIST_VERSION, "coverage": cov,
               "change_impact": dict(impact, items=[c["item_id"] for c in checklist]) if impact else None}
        if v2_rec is not None:
            rec["r3_v2"] = v2_rec
        if v1 and gate == "G2":  # engine 0.26.0 (D-3): kept only for subjects the packet asked about
            asked = set((inputs.get("r3_governance_v1") or {}).get("change_classification_items") or [])
            rec["change_classifications"] = [
                {"subject": x["subject"], "verdict": x["verdict"], "reason": str(x.get("reason") or "")[:500]}
                for x in raw.get("change_classifications") or [] if isinstance(x, dict)
                and x.get("subject") in asked and x.get("verdict") in ("substantive", "wording")]
        self.mem.put(f"gate/{gate}/semantic_qc", rec)
        self.record_run(key, "needs_review" if findings or status != "completed" else "pass", sorted(cited),
                        model_version=result.model_version, prompt_version=result.prompt_version,
                        conflicts=[f"{f['code']} {f['subject']}" for f in findings], provenance=result.provenance)
        if status == "completed" and not self.qualifies_for_approval(rec) and not self._open_findings(gate, rec):
            return self.semantic_review(gate)  # Q-3: clean impact review -> the complete pre-approval review
        return rec

    def obsolete_qc_task(self, info: dict):
        """0.4.6: a pending semantic_qc task that has no output and whose packet's exact
        subject version is an empty abstain stage output (nothing to review) - the
        engine withdraws it. Returns {subject_ref, reason} or None (keep waiting)."""
        from pathlib import Path
        from ..util import read_json
        if info.get("task") != "semantic_qc" or Path(info.get("output_path") or "").exists():
            return None
        try:
            pk = read_json(info["packet_path"])
        except (OSError, ValueError, KeyError):
            return None
        inputs = pk.get("inputs") or {}
        key, version = self.SEMANTIC_KEYS.get(inputs.get("gate_id")), pk.get("attempt")
        if pk.get("task") != "semantic_qc" or not key or isinstance(version, bool) or not isinstance(version, int):
            return None
        if not (empty_stage_output(inputs.get("stage_output")) and empty_stage_output(self.mem.get(key, version))):
            return None
        return {"subject_ref": {"key": key, "version": version},
                "reason": f"{key}@v{version} is an empty abstain output (no items): nothing to review; the engine "
                          "withdraws the QC task and the gate returns the output to the domain agent"}

    def request_semantic_retry(self, gate: str, reason: str) -> dict:
        """Marks the current output's semantic review as to be performed again
        (the earlier not-performed record stays as an earlier memory version)."""
        entry = self.mem.get_entry(self.SEMANTIC_KEYS[gate])
        rec = {"gate_id": gate, "subject_ref": self._review_subject(gate, entry)[0],
               "status": "retry_requested", "findings": [], "invalid_findings": 0, "model_version": None,
               "prompt_version": None, "provenance": "engine", "note": reason}
        self.mem.put(f"gate/{gate}/semantic_qc", rec)
        return rec

    def _semantic_issues(self, gate: str) -> list:
        if gate not in self.SEMANTIC_KEYS or not self.ctx.config.get("semantic_qc"):
            return []
        entry = self.mem.get_entry(self.SEMANTIC_KEYS[gate])
        if entry is None:
            return []
        rec = self.mem.get(f"gate/{gate}/semantic_qc")
        ref = self._review_subject(gate, entry)[0]
        # researcher 2026-11-09: "Human approval cannot bypass required QC" -> not waivable (0.4.5);
        # the way forward is retry-semantic-qc (or new content), never an acceptance
        if not rec or rec["subject_ref"] != ref or rec["status"] != "completed":
            return [make_issue(gate, "SEMANTIC_QC_NOT_PERFORMED", "escalate", "semantic_qc",
                               "semantic review missing or not completed for the current output (cannot be accepted; "
                               "use retry-semantic-qc): " + (rec or {}).get("note", ""), waivable=False, content=ref)]
        out = self._finding_issues(gate, rec)
        if not self.qualifies_for_approval(rec) and not self._open_findings(gate, rec):
            # Q-3 safeguard: semantic_review runs the full review before this point; if the state
            # is inconsistent the gate must not pass on an impact-scope or pre-0.4.5 review
            out.append(make_issue(gate, "SEMANTIC_QC_NOT_PERFORMED", "escalate", "semantic_qc",
                                  "the complete full-scope review required before approval (RD-Q3-20261109) has not "
                                  f"been performed for the current output (latest review scope: {rec.get('scope') or 'pre-0.4.5'})",
                                  waivable=False, content={"ref": ref, "rule": "RD-Q3-20261109"}))
        if rec["invalid_findings"]:
            out.append(make_issue(gate, "SEMANTIC_QC_MALFORMED", "info", "semantic_qc",
                                  f"{rec['invalid_findings']} malformed finding(s) ignored"))
        return out

    def _finish(self, gate, attempt, issues, input_refs, summary=None):
        issues = list(issues) + self._semantic_issues(gate)
        csi_on = csi.is_csi(self.ctx.config)
        if csi_on:  # CSI-0.1 P0-7: critical evidence / dependency errors can never be accepted
            for i in issues:
                if i["code"] in csi.NON_WAIVABLE_CODES and i["severity"] != "info":
                    i["waivable"] = False
        if rules_v0108.is_v0108(self.ctx.config):  # 0.10.0: confirmed structural errors are never accepted
            for i in issues:
                if i["code"] in rules_v0108.NON_WAIVABLE and i["severity"] != "info":
                    i["waivable"] = False
        if rules_r3.is_r3(self.ctx.config):  # engine 0.17.0 (R3 B5): blockers the rules never let a person waive
            for i in issues:
                if i["code"] in r3_audit.NON_WAIVABLE and i["severity"] != "info":
                    i["waivable"] = False
        waivers = self._waivers()
        for i in issues:
            if i["issue_id"] in waivers and i["waivable"]:
                i["resolution"] = "waived_by_human"
            elif i["issue_id"] in waivers and i["code"] in r3_audit.PERSON_CONFIRMABLE \
                    and (waivers[i["issue_id"]] or {}).get("explicit_confirmation"):
                i["resolution"] = "waived_by_human"  # 0.21.0 (C-2b): a person named this issue; a bulk accept never does
        if self._v2() and self.ctx.condition_id == "B1" and gate in ("G1", "G2"):  # engine 0.27.0: declines
            issues = self._v2_declines(gate, issues)
        active = [i for i in issues if i["resolution"] == "open"]
        if rules_v0107.is_v0107(self.ctx.config) and gate in rules_v0107.GATE_ITEMS:
            # 0.6.0 handbook v0.10.7: G1 four / G2 five major items (presentation; the decision below is unchanged)
            summary = dict(summary or {}, handbook_rules=rules_v0107.rules_of(self.ctx.config),
                           gate_items=rules_v0107.gate_items_summary(gate, issues))
        if csi_on:  # CSI-0.1 P0-7 / P0-8: issue states and the 100 % re-check ledger of the last human decision
            summary = dict(summary or {}, csi=self._csi_summary(gate, attempt, issues, input_refs))
        if self.ctx.sandbox is not None:  # 0.6.2: every report of a pilot sandbox says so
            summary = dict(summary or {}, pilot_sandbox={
                "parent_run_id": self.ctx.sandbox["parent_run_id"], "decision_id": self.ctx.sandbox["decision_id"],
                "banner": self.ctx.sandbox["banner"], "not_g1_approval": True, "not_formal_evaluation": True})
        sev = {i["severity"] for i in active}
        if "return" in sev:
            decision = "return_to_domain_agent"
        elif "blocked" in sev:
            decision = "blocked"
        elif "escalate" in sev:
            decision = "escalate_to_human"
        elif "abstain" in sev:
            decision = "abstain"
        else:
            decision = "pass"
        report = {"gate_id": gate, "attempt": attempt, "decision": decision, "issues": issues,
                  "checked_at": now_iso(), "checked_by": "quality_checker",
                  "numeric_thresholds": "not_calibrated", "input_refs": input_refs, "summary": summary}
        errs = validate_named("gate_report", report)
        if errs:
            raise ValueError(f"gate report invalid: {errs}")
        v = self.mem.put(f"gate/{gate}/report", report)
        self.ctx.log.event("gate_check", gate_id=gate, agent_id=self.AGENT_ID, status=decision,
                           output_hash=sha256_obj(report),
                           details={"attempt": attempt, "report_ref": f"gate/{gate}/report@v{v}",
                                    "open_issue_codes": sorted({i["code"] for i in active})})
        return report

    def _r3_scope(self, stage: str, env: dict) -> list:
        """Engine 0.18.0 (R3 B6, R04): an output produced under a revision scope is checked against its bound base."""
        from .. import r3_lifecycle
        scope = env.get("r3_revision_scope")
        if not scope:
            return []
        ref = scope["base_ref"]
        if scope.get("justified_additions"):  # engine 0.45.0 (GOV-03): an evidence-bound addition is allowed, and logged
            added = r3_lifecycle.justified_additions(stage, self.mem.get(ref["key"], ref["version"]), env)
            if added:
                self.ctx.log.event("r3_justified_addition", gate_id={"stage1": "G1", "stage2": "G2"}.get(stage),
                                   agent_id=self.AGENT_ID, status="adopted",
                                   details={"stage": stage, "items": sorted(added),
                                            "evidence_ids": {k: v["evidence_ids"] for k, v in added.items()},
                                            "rule": "GOV-03 (B1-GEN8)"})
        return (r3_lifecycle.scope_findings(stage, self.mem.get(ref["key"], ref["version"]), env, scope)
                + r3_lifecycle.downgrade_findings(stage, env, self.mem.get, self.ctx.config))  # 0.21.0 (C-2b)

    def _v1_g2(self, env: dict, found: list, cons: list, needs: dict, excluded: set, offered: dict,
               cores: dict) -> tuple[list, dict]:
        """Engine 0.26.0 (R3-CANDIDATE-RULES-v1, B1): C-9 constraint checks and the rule-conflict lock, C-11
        adjudication effectiveness and staleness, on top of the shared findings. Reads only; the workflow stores what
        must persist (adjudication snapshots)."""
        from .. import r3_gov
        entry = self.mem.get_entry("stage2/requirements") or {}
        cov = {c.get("need_id"): c for c in env.get("coverage") or [] if isinstance(c, dict)}
        found = list(found) + r3_gov.check(env, cons, self.ctx.config, self.mem.get, "stage2/requirements",
                                           entry.get("version") or 0, set(needs), set(offered),
                                           env.get("r3_revision_scope"), cov)
        violated = {f[2] for f in found if f[0] == "R3_CONSTRAINT_VIOLATION"}
        out = []
        for f in found:  # a constraint violation replaces the person-confirmation issue of the same subject (3.8)
            if f[0] in ("R3_SELF_DOWNGRADE", "R3_SELF_RECLASSIFY", "R3_SELF_UNTAG") and f[2] in violated:
                continue
            out.append(f)
        cat4 = {f[2] for f in out if f[0] == "R3_ASSUMPTION_MATERIAL_UNRESOLVED"}
        adjs = self.mem.get(r3_gov.ADJ_KEY) or {}
        snaps = self._adjudication_snapshots(adjs)
        qc = self._latest_qc_findings("G2")
        adj_summary, effective, extra = [], {}, []
        for aid, adj in sorted(adjs.items()):
            if adj.get("status") in ("revoked", "superseded"):
                continue
            pair = adj["pair"]
            a, _, b = pair.partition("~")
            viol = [f[2] for f in out if f[0] == "R3_CONSTRAINT_VIOLATION" and f[2] in (f"roof:{pair}", a, b)]
            why = r3_gov.effectiveness(adj, env, cov, viol, cat4)
            stale = r3_gov.stale_reasons(adj, snaps.get(aid), env)
            subj = f"roof:{pair}"
            if stale:
                extra.append(("R3_ADJUDICATION_STALE", "escalate", subj, f"{aid} on {pair} no longer holds: {stale}. "
                              "The high conflict blocks again; the researcher re-adjudicates (C-11)", False,
                              {"adjudication_id": aid, "reasons": stale}, []))
                state = "adjudication_stale"
            elif why:
                extra.append(("R3_ADJUDICATION_NOT_EFFECTIVE", "return", subj, f"{aid} on {pair} is not yet "
                              f"implemented in the output: {why}", False, {"adjudication_id": aid, "reasons": why}, []))
                state = "adjudication_pending"
            else:
                state = "adjudicated"
                effective[subj] = adj
                if any(x["code"] == r3_gov.QC_ADJ_NOT_REFLECTED and x["subject"] in (subj, pair, a, b) for x in qc):
                    extra.append(("R3_ADJUDICATION_IMPLEMENTATION_CONFIRM", "escalate", subj, f"{aid}: the semantic "
                                  "QC doubts that the output reflects the selected alternative; the adjudicator "
                                  "confirms (accept naming this issue) or returns it", False,
                                  {"adjudication_id": aid, "dr_hashes": r3_gov.snapshot(env, pair)}, []))
            adj_summary.append({"adjudication_id": aid, "pair": pair, "state": state, "reasons": stale or why})
        locked = []
        final = []
        for code, sev, subj, msg, waiv, content, eids in out:
            norm = "roof:" + "~".join(sorted(subj[5:].split("~"))) if subj.startswith("roof:") else subj
            lk = [] if (code in r3_gov.R08_HIGH and norm in effective) else \
                r3_gov.lock_of(code, subj, content, cons, env)
            if lk and sev == "return":
                sev, msg = "escalate", msg + f" (locked: researcher constraints {lk} reserve every automatic exit to a person)"
            final.append((code, sev, subj, msg, waiv, content, eids))
            if lk:
                locked.append(subj)
                final.append(("R3_CONSTRAINT_RULE_CONFLICT", "escalate", subj,
                              f"{subj}: {code} blocks and researcher constraints {lk} reserve every automatic exit to "
                              "a person, so the output is not returned to the agent again (C-9 lock). Exits: authorised "
                              "evidence, amend or withdraw the constraint, a named confirmation, C-10c, C-11 "
                              "adjudication, explicitly_not_evaluate, or the researcher stops the run. The lock never "
                              "lifts the block", False, {"rule": code, "constraint_ids": lk, "subject": subj}, []))
        final += extra
        final = r3_gov.tagged(final, self.ctx.config)
        summary = {"ruleset_id": r3_gov.ruleset_label(self.ctx.config),
                   "categories": r3_gov.categories_of(env, self.ctx.config, r3_gov.material_blocks(cons, env)),
                   "constraints": [{"constraint_id": c["constraint_id"], "kind": c["kind"], "selector": c["selector"],
                                    "status": "violated" if any(f[0] == "R3_CONSTRAINT_VIOLATION" and
                                                                (f[5] or {}).get("constraint_id") == c["constraint_id"]
                                                                for f in final) else "kept"} for c in cons],
                   "locked_subjects": sorted(set(locked)), "adjudications": adj_summary, "effective": effective}
        return final, summary

    def _v1_qc_inputs(self, env: dict, version: int) -> dict:
        """Engine 0.26.0: what the B1 quality checker reviews in a v1 run besides the checklist: the assumptions with a
        harm if wrong (C-10 layer 2), the researcher constraints of semantic kind (C-9), the adjudications (C-11), and
        the subjects whose text changed while their structure did not (C-8, D-3: progress credit only)."""
        from .. import r3_gov
        det = r3_gov.details_of(env)
        harm = [{"requirement_id": rid, **{k: a.get(k) for k in ("assumption_id", "statement", "validation_type",
                                                                  "harm_if_wrong", "safeguard", "residual_risk",
                                                                  "requirement_effect")}}
                for rid, d in sorted(det.items()) for a in r3_gov.assumptions_of(d) if a.get("harm_if_wrong")]
        excl = self._exclusions("G2")
        cons = [{k: c.get(k) for k in ("constraint_id", "selector", "kind", "text")}
                for c in r3_gov.active(self.mem.get(r3_gov.KEY) or {}, excl)]
        adjs = [{k: a.get(k) for k in ("adjudication_id", "pair", "selected_alternative", "rationale",
                                       "need_fulfillment", "residual_risks")}
                for a in (self.mem.get(r3_gov.ADJ_KEY) or {}).values()
                if a.get("status") not in ("revoked", "superseded")]
        changed = []
        prev = self.mem.get("stage2/requirements", version - 1) if version and version > 1 else None
        if isinstance(prev, dict):
            from ..r3_gov_flow import _subjects
            for s in _subjects(env):
                a_, b_ = r3_gov.fingerprints(prev, s), r3_gov.fingerprints(env, s)
                if a_["text"] != b_["text"] and a_["design"] == b_["design"]:
                    changed.append(s)
        return {"harm_assumptions": harm, "researcher_constraints": cons, "adjudications": adjs,
                "change_classification_items": changed,
                "note": "constraints and adjudications are researcher decisions, not evidence; report a design that "
                        "does not reflect one (CONSTRAINT_NOT_REFLECTED / ADJUDICATION_NOT_REFLECTED); judge each harm "
                        "assumption's safeguard (SAFEGUARD_INADEQUATE / SAFEGUARD_UNCLEAR, subject = the DR id, name "
                        "the assumption id in the message); classify each change_classification_items subject as "
                        "substantive or wording in change_classifications"}

    def _adjudication_snapshots(self, adjs: dict) -> dict:
        """Engine 0.26.0 (C-11): for each adjudication, the stage-2 state of the first G2 report in which it held
        (re-derived from the stored reports and outputs, nothing persisted by the checker)."""
        from .. import r3_gov
        out = {}
        want = {a for a, x in adjs.items() if x.get("status") not in ("revoked", "superseded")}
        for v in range(1, (self.mem.latest_version("gate/G2/report") or 0) + 1):
            if not want - set(out):
                break
            rep = self.mem.get("gate/G2/report", v) or {}
            gov = (rep.get("summary") or {}).get("r3_governance_v1") or {}
            ref = (rep.get("input_refs") or {}).get("requirements") or {}
            for a in gov.get("adjudications") or []:
                aid = a.get("adjudication_id")
                if aid in want and aid not in out and a.get("state") == "adjudicated" and ref.get("version"):
                    env_v = self.mem.get(ref.get("key") or "stage2/requirements", ref["version"]) or {}
                    out[aid] = r3_gov.snapshot(env_v, adjs[aid]["pair"])
        return out

    def _latest_qc_findings(self, gate: str) -> list:
        """Findings of the latest semantic QC record of the current output version (advisory)."""
        entry = self.mem.get_entry(self.SEMANTIC_KEYS.get(gate, "")) if gate in self.SEMANTIC_KEYS else None
        recs = self._qc_records(gate)
        if not entry or not recs:
            return []
        rec = recs[-1]
        if (rec.get("subject_ref") or {}).get("version") != entry["version"]:
            return []
        return [f for f in rec.get("findings") or [] if isinstance(f, dict)]

    def _v1_adjudicated(self, g: str, issues: list, gov: dict) -> list:
        """Engine 0.26.0 (C-11): an effective adjudication turns the pair's R08 high issues into one informational
        R3_CONFLICT_ADJUDICATED; the conflict record itself is untouched and stays visible."""
        from .. import r3_gov
        eff = gov.get("effective") or {}
        if not eff:
            return issues
        out, done = [], set()
        for i in issues:
            subj = i["subject"]
            norm = "roof:" + "~".join(sorted(subj[5:].split("~"))) if subj.startswith("roof:") else subj
            if i["code"] in r3_gov.R08_HIGH and norm in eff:
                adj = eff[norm]
                if norm not in done:
                    done.add(norm)
                    out.append(make_issue(g, "R3_CONFLICT_ADJUDICATED", "info", norm,
                                          f"{norm}: high conflict kept and adjudicated by {adj['adjudication_id']} "
                                          f"({adj['decided_by']['reviewer_role']}): {adj['selected_alternative'][:200]}; "
                                          f"residual risks {[r.get('severity') for r in adj['residual_risks']]}; reviews "
                                          f"{adj['mandatory_reviews']}", content={"adjudication_id": adj["adjudication_id"],
                                                                                  "original_issue": i["code"]}))
                continue
            out.append(i)
        return out

    # ---------------------------------------------------------------- engine 0.27.0: R3-CANDIDATE-RULES-v2
    def _v2(self) -> bool:
        from .. import r3_v2
        return r3_v2.is_v2(self.ctx.config)

    def _v2_decisions(self, key: str) -> list:
        """B1's recorded researcher decisions of a v2 run (C4 clarifications / authorisations); [] for A and v0 / v1."""
        if not self._v2() or self.ctx.condition_id != "B1":
            return []
        return [x for x in (self.mem.get(key) or {}).values() if isinstance(x, dict)]

    def _v2_active_needs(self, env: dict) -> set:
        excl = self._exclusions("G1")
        return {n.get("need_id") for n in env.get("needs") or [] if isinstance(n, dict)
                and n.get("status") != "abstain" and n.get("need_id") not in excl}

    def _v3(self) -> bool:
        from .. import r3_v3
        return r3_v3.is_v3(self.ctx.config)

    def _v2_prior_claims(self) -> list:
        """C3: every claim an earlier G1 check of this run judged unsupported."""
        from .. import r3_v2
        prior = []
        for v in range(1, (self.mem.latest_version("gate/G1/report") or 0) + 1):
            for i in (self.mem.get("gate/G1/report", v) or {}).get("issues") or []:
                if i.get("code") == r3_v2.CLAIM_UNSUPPORTED and isinstance(i.get("detail"), dict):
                    prior.append(i["detail"])
        return prior

    def _v3_cores(self) -> dict:
        from .. import r3_audit
        ap1 = current_approval(self.mem, "G1")
        return r3_audit.core_map(self.mem.get(ap1["needs_ref"]["key"], ap1["needs_ref"]["version"]) if ap1 else {},
                                 self.ctx.config)

    def _v3_reviewed(self, gate: str):
        """Engine 0.29.1 (ENG-B15-02): the versions an independent QC of this gate completed (P-2 / P-4 baseline)."""
        from .. import r3_v3
        return r3_v3.qc_reviewed(self._qc_records(gate))

    def _v2_items(self, gate: str, payload: dict) -> list:
        from .. import r3_v2, r3_v3
        v3 = self._v3()  # engine 0.29.0 (D-17): the v3 items join the v2 ones, the same for A's self-check
        if gate == "G1":
            items = r3_v3.g1_items(payload, self._v2_active_needs(payload), self.mem.get("input/core_need_criteria"),
                                   self._v2_prior_claims(), self.mem.get, self._v3_reviewed("G1")) if v3 else \
                r3_v2.g1_items(payload, self._v2_active_needs(payload), self.mem.get("input/core_need_criteria"))
        elif gate == "G2":
            items = r3_v3.g2_items(payload, self.mem.get, self.ctx.config, self._v3_cores(),
                                   self._v3_reviewed("G2")) if v3 else \
                r3_v2.redesign_items(payload, r3_v2.lowered_after_return(payload, self.mem.get, self.ctx.config))
        else:
            return []
        if self.ctx.condition_id == "B1":
            items += r3_v2.decline_items(self.mem.get(r3_v2.DECLINE_KEY) or {}, gate)
        return items

    def _v2_qc_inputs(self, gate: str, items: list) -> dict:
        out = {"assessment_items": items,
               "note": "R3-CANDIDATE-RULES-v2: answer every assessment item in r3_v2_assessments (segment_assessments, "
                       "criterion_wording, redesign_assessments, scope_decline_assessments by item_id); a missing or "
                       "malformed answer makes the review incomplete. A correct quote alone is never support (C1); "
                       "criterion wording, clarifications and decisions are never evidence"}
        if self._v3():  # engine 0.29.0
            out["note"] += ("; R3-CANDIDATE-RULES-v3: also prior_claim_assessments, inference_assessments, "
                            "coverage_effect_assessments and counterevidence_removal_assessments by item_id")
        if gate == "G1":
            from .. import r3_need_rule
            crit = [] if r3_need_rule.enabled(self.ctx.config) else self.mem.get("input/core_need_criteria") or []
            if crit:
                out["core_need_criteria"] = crit
            clar = self._v2_decisions("human/criterion_clarifications")
            if clar:
                out["criterion_clarifications"] = [{k: c.get(k) for k in ("clarification_id", "criterion_id", "text",
                                                                        "applies_to", "label")} for c in clar]
            auths = self._v2_decisions("human/design_inference_authorizations")
            if auths:
                out["design_inference_authorizations"] = [{k: a.get(k) for k in ("authorization_id", "subject",
                                                                              "segment", "rationale")} for a in auths]
        return out

    def _v2_qc_rec(self, gate: str) -> dict | None:
        """The latest QC record of the current output version with v2 assessments (complete), or None."""
        entry = self.mem.get_entry(self.SEMANTIC_KEYS.get(gate, ""))
        recs = self._qc_records(gate)
        if not entry or not recs:
            return None
        rec = recs[-1]
        if (rec.get("subject_ref") or {}).get("version") != entry["version"] or rec.get("status") != "completed" \
                or not rec.get("r3_v2"):
            return None
        return rec

    def _v2_g1(self, env: dict, active: list) -> list:
        """R-8 / C1-C4 findings of a stage-1 output (B1; A runs the same functions in baseline.py)."""
        from .. import r3_gov, r3_v2
        usable, _ = self.usable_evidence()
        offered = {e["evidence_id"]: e for e in usable}
        act = {n.get("need_id") for n in active}
        from .. import r3_need_rule
        crit = [] if r3_need_rule.enabled(self.ctx.config) else self.mem.get("input/core_need_criteria") or []
        clar = self._v2_decisions("human/criterion_clarifications")
        auths = [a for a in self._v2_decisions("human/design_inference_authorizations")
                 if a.get("status", "active") == "active"]
        found = r3_v2.map_findings(env, act, offered, crit, clar, auths)
        rec = self._v2_qc_rec("G1")
        prior = self._v2_prior_claims()
        from .. import r3_v3
        v3 = self._v3()
        items = r3_v3.g1_items(env, act, crit, prior, self.mem.get, self._v3_reviewed("G1")) if v3 else \
            r3_v2.g1_items(env, act, crit)
        assessments = (rec or {}).get("r3_v2", {}).get("assessments")
        if rec is not None:
            found += r3_v2.assessment_findings_g1(env, act, items, assessments)
        if v3:  # engine 0.29.0 (D17-D1, P-1, P-4)
            found += r3_v3.carried_claims(prior, env, act, auths, offered, assessments, items)
            found += r3_v3.g1_extra_findings(items, assessments)
        else:
            found += r3_v2.carried_claims(prior, env, act, auths, offered, assessments, items)
        out, seen = [], set()
        for f in found:  # the same claim found now and carried from before is one issue
            k = (f[0], f[2], sha256_obj(f[5]))
            if k not in seen:
                seen.add(k)
                out.append(f)
        return r3_gov.tagged(out + self._ids1_findings("stage1", env), self.ctx.config)

    def _ids1_findings(self, stage: str, env: dict) -> list:
        """Engine 0.44.0 (IDS1): the identifier-stability findings of this stage output against the version it revises (A runs
        the same function in baseline.py). [] for a run without `r3_id_stability: "IDS1"`."""
        from .. import r3_idstab, r3_lifecycle
        if not r3_idstab.enabled(self.ctx.config):
            return []
        key = r3_lifecycle.STAGE_KEYS[stage]
        entry = self.mem.get_entry(key) or {}
        return r3_idstab.run_check(self.ctx.config, stage, env, entry.get("version"), self.mem.get, self.mem.get(
            "input/evidence") or [], self._ids1_active_needs() if stage == "stage2" else None)

    def _ids1_active_needs(self) -> set:
        from ..views import approved_needs
        return {n.get("need_id") for n in approved_needs(self.mem)}

    def _v2_g2(self, env: dict, found: list, cons: list, offered: dict) -> tuple[list, dict]:
        """D-22 / C5 redesign exits and C6 lineage of a stage-2 output (B1; A runs the same in baseline.py)."""
        from .. import r3_gov, r3_v2
        entry = self.mem.get_entry("stage2/requirements") or {}
        ver = entry.get("version")
        rec = self._v2_qc_rec("G2")
        assessments = (rec or {}).get("r3_v2", {}).get("assessments")
        prior = []
        for v in range(1, (self.mem.latest_version("gate/G2/report") or 0) + 1):
            rep = self.mem.get("gate/G2/report", v) or {}
            if ((rep.get("input_refs") or {}).get("requirements") or {}).get("version") == ver:
                continue
            prior += list(((rep.get("summary") or {}).get("r3_governance_v1") or {}).get("redesign_exits") or [])
        found, exits = r3_v2.apply_exits(list(found), env, self.mem.get, self.ctx.config, assessments, set(offered),
                                         cons, self._latest_qc_findings("G2") if rec is not None else [], prior)
        if self._v3():  # engine 0.29.0 (P-2, P-4)
            from .. import r3_gov, r3_v3
            items = r3_v3.g2_items(env, self.mem.get, self.ctx.config, self._v3_cores(), self._v3_reviewed("G2"))
            found = list(found) + r3_gov.tagged(r3_v3.g2_extra_findings(items, assessments, env, self.ctx.config), self.ctx.config)
        sc = env.get("r3_revision_scope")
        base, bver = None, None
        if isinstance(sc, dict) and isinstance(sc.get("base_ref"), dict):
            base = self.mem.get(sc["base_ref"]["key"], sc["base_ref"]["version"])
            bver = sc["base_ref"]["version"]
        found = list(found) + r3_v2.lineage_findings(base, env, self.ctx.config)
        found += self._ids1_findings("stage2", env)  # engine 0.44.0 (IDS1): DR ids and the UR - DR trace
        return found, {"redesign_exits": exits, "lineage": r3_v2.lineage_record(base, env, bver, ver),
                       "v2_assessed": rec is not None}

    def v2_declines_pending(self, gate: str) -> bool:
        """Engine 0.27.0: a researcher's decline of this gate that the QC of the current output has not assessed yet."""
        if not self._v2() or self.ctx.condition_id != "B1" or gate not in ("G1", "G2"):
            return False
        from .. import r3_v2
        mine = [d for d in (self.mem.get(r3_v2.DECLINE_KEY) or {}).values() if d.get("gate_id") == gate]
        if not mine:
            return False
        recs = self._qc_records(gate)
        entry = self.mem.get_entry(self.SEMANTIC_KEYS[gate])
        rec = recs[-1] if recs else None
        if not rec or not entry or (rec.get("subject_ref") or {}).get("version") != entry["version"] \
                or rec.get("status") == "retry_requested":
            return True
        asked = {i["item_id"] for i in (rec.get("r3_v2") or {}).get("items") or []}
        # engine 0.45.1: asked per decline_id (a pre-0.45.1 record keyed by item counts only for a single decline)
        return any(r3_v2.decline_qc_key(d, {x["decline_id"]: x for x in mine}, asked) is None for d in mine)

    def p4_judgement_pending(self, gate: str) -> bool:
        """ENG-S2-01 (engine version set at integration), only in a run with the governed revision_log channel (`r3_revision_log: "RLOG1"`): the
        current output removed a counterevidence AND carries an ACCEPTED reason for it in the revision log, but the
        independent QC has not judged the current version yet. P-4's rule is 'reason given, checker judges it justified'; the
        deterministic check returns the output while the judgement is missing, and a returned output is never reviewed
        (`_returns_without_qc`), so without this the checker could never be asked. The QC now runs for exactly this
        case (as for a pending scope decline); its verdict then decides as before (not_justified still returns it).
        False in every other run, so earlier configs behave as in 0.29.2."""
        from .. import r3_revlog
        if self.ctx.condition_id != "B1" or gate not in ("G1", "G2") or not r3_revlog.enabled(self.ctx.config):
            return False
        entry = self.mem.get_entry(self.SEMANTIC_KEYS[gate])
        if entry is None:
            return False
        ref, payload, _ = self._review_subject(gate, entry)
        if not any(i.get("type") == "counterevidence_removed" and i.get("revision_log_reason")
                   for i in self._v2_items(gate, payload)):
            return False
        rec = self.mem.get(f"gate/{gate}/semantic_qc")
        return not rec or rec.get("subject_ref") != ref or rec.get("status") != "completed"

    def _v2_declines(self, gate: str, issues: list) -> list:
        """The researcher's scope-expansion declines of this gate (B1): each clears only its own request, and only
        after the independent QC of the current version revalidated every condition; nothing else changes."""
        from .. import r3_gov, r3_v2
        declines = {k: d for k, d in (self.mem.get(r3_v2.DECLINE_KEY) or {}).items() if d.get("gate_id") == gate}
        if not declines:
            return issues
        rec = self._v2_qc_rec(gate)
        resolved, extra = r3_v2.decline_effects(declines, gate, issues, (rec or {}).get("r3_v2", {}).get("assessments"),
                                                rec is not None)
        for i in issues:
            if i["issue_id"] in resolved and i["resolution"] == "open":
                i["resolution"] = "waived_by_human"
                i["detail"] = dict(i.get("detail") or {}, resolved_by="researcher_scope_decline")
        for code, sev, subj, msg, waiv, content, eids in r3_gov.tagged(extra, self.ctx.config):
            issues.append(make_issue(gate, code, sev, subj, msg, waivable=False, content=content, evidence_ids=eids,
                                     detail=content))
        return issues

    def _r3_summary(self, issues: list) -> dict:
        """Engine 0.17.0 (R3 B5, A5): the candidate rule set the check applied and what each rule found."""
        rec = r3_audit.ruleset_record(self.ctx.config)
        fired: dict = {}
        for i in issues:
            rule = r3_audit.RULE_OF_CODE.get(i["code"])
            if rule:
                fired.setdefault(rule, []).append({"code": i["code"], "subject": i["subject"], "severity": i["severity"]})
        return {"ruleset_id": rec["ruleset_id"], "status": rec["status"], "params_sha256": rec["params_sha256"],
                "overridden": rec["overridden"], "fired": fired}

    def probe(self, gate: str) -> dict:
        """The report the deterministic Gate check would give now, written nowhere (no memory version, no
        log event): `put` and `event` are replaced by no-ops for the duration of the call, so `_finish` and
        the check_gX functions run unchanged. Used to see whether the current output will be returned to its
        domain agent anyway."""
        fn = {"G1": self.check_g1, "G2": self.check_g2, "G3": self.check_g3}[gate]
        mem_put, log_event = self.mem.put, self.ctx.log.event
        self.mem.put, self.ctx.log.event = (lambda *a, **k: 0), (lambda *a, **k: None)
        try:
            return fn(1)
        finally:
            self.mem.put, self.ctx.log.event = mem_put, log_event

    @staticmethod
    def _invalid_output_issues(gate, key, env):
        return [make_issue(gate, "AGENT_OUTPUT_INVALID", "return", key, u)
                for u in (env or {}).get("uncertainties", []) if INVALID_OUTPUT_PREFIX in u and key != "stage1/needs"]

    def _ref(self, key):
        e = self.mem.get_entry(key)
        return {"key": key, "version": e["version"]} if e else None

    # ----------------------------------------------------------------- G1
    def _g1_adjudication(self, env):
        """(base proposal, human adjudication) when this stage1/needs version applies
        a G1 human adjudication (0.3.2), else (None, None)."""
        tr = (env or {}).get("targeted_revision")
        if not tr:
            return None, None
        adj = self.mem.get("human/G1/adjudication", tr["adjudication_ref"]["version"])
        return self.mem.get("stage1/needs", tr["base_ref"]["version"]), adj["adjudication"]

    def _g1_rounds(self, env) -> list:
        """Every human G1 adjudication along this chain of targeted revisions, latest
        round first. A conflict the person ruled on in an earlier round stays ruled by
        that decision in later checks (0.3.7; before, it surfaced as a waiver)."""
        out, cur, seen = [], env, set()
        while cur and cur.get("targeted_revision"):
            tr = cur["targeted_revision"]
            v = tr["adjudication_ref"]["version"]
            if v in seen:
                break
            seen.add(v)
            out.append(self.mem.get("human/G1/adjudication", v)["adjudication"])
            cur = self.mem.get("stage1/needs", tr["base_ref"]["version"])
        return out

    def _g2_rounds(self, env) -> list:
        """Every human G2 targeted-revision record along this chain of revisions,
        latest round first (0.4.1)."""
        out, cur, seen = [], env, set()
        while cur and cur.get("targeted_revision"):
            tr = cur["targeted_revision"]
            if tr.get("source") == "ur_removal":  # 0.4.3 (RD-OD19a): columns dropped after a G1 UR removal
                key = ("ur_removal", tr["base_ref"]["version"])
                if key in seen:
                    break
                seen.add(key)
                out.append({"relations": [], "requirements": [],
                            "drop_need_columns": list(tr.get("removed_need_ids") or [])})
                cur = self.mem.get("stage2/requirements", tr["base_ref"]["version"])
                continue
            ref = tr.get("revision_ref") or {}
            v = ref.get("version")
            if ref.get("key") != "human/G2/revision" or v in seen:
                break
            seen.add(v)
            out.append(self.mem.get("human/G2/revision", v)["revision"])
            cur = self.mem.get("stage2/requirements", tr["base_ref"]["version"])
        return out

    def _removal_links(self, env) -> dict:
        """DR id -> the URs it was linked to that a G1 UR removal took away (RD-OD19a),
        along this chain of targeted stage-2 revisions. Empty on every other path."""
        out, cur, seen = {}, env, set()
        while cur and cur.get("targeted_revision"):
            tr = cur["targeted_revision"]
            v = (tr.get("base_ref") or {}).get("version")
            if v is None or v in seen:
                break
            seen.add(v)
            base = self.mem.get("stage2/requirements", v)
            if tr.get("source") == "ur_removal":
                removed = set(tr.get("removed_need_ids") or [])
                for r in (base or {}).get("requirements", []):
                    hit = removed & set(r.get("linked_need_ids") or [])
                    if hit:
                        out.setdefault(r.get("requirement_id"), set()).update(hit)
            cur = base
        return out

    def _accepted_findings(self, gate) -> list:
        """Issues of this gate the person explicitly accepted (code, subject,
        message only: no request IDs or timestamps reach the reviewer)."""
        reqs = self.mem.get("human/requests") or {}
        out = []
        for iid, w in sorted(self._waivers().items()):
            req = reqs.get(w.get("request_id")) or {}
            if req.get("gate_id") != gate:
                continue
            msg = next((i.get("message") for i in req.get("issues", []) if i.get("issue_id") == iid), None)
            out.append({"code": w.get("code"), "subject": w.get("subject"), "message": msg})
        return out

    def _conflict_issue(self, g, reporter, c, adj):
        res = adjudication.conflict_resolution(c, adj) if adj else None
        if res:
            return make_issue(g, "CONFLICT_ADJUDICATED", "info", reporter,
                              f"resolved by human adjudication ({res['resolution']}): {res['rationale']} | {c}",
                              content=c)
        return make_issue(g, "AGENT_REPORTED_CONFLICT", "escalate", reporter, c, waivable=True, content=c)

    # ----------------------------------------------------------------- CSI-0.1 (engine 0.8.0, RD-CSI-20261118)
    QUOTE_SEVERITY = {"QUOTE_NOT_IN_EVIDENCE": ("return", False), "QUOTE_SOURCE_MISATTRIBUTED": ("escalate", True),
                      "QUOTE_UNATTRIBUTED_NOT_FOUND": ("info", False)}

    def _csi_quote_issues(self, g, payload, *context, subject=None) -> list:
        """P0-3: quoted spans in an agent output's prose fields against the case evidence texts. `context` = other
        outputs whose UR / DR wording a quoted span may repeat (a reference, not a participant quotation).
        `subject` (ENG-RC-RETRY-20261123) names the output the span was found in when the generic record name
        ('output') would not say which agent must correct it."""
        out = []
        for code, subj, msg, eids, content in csi.quote_findings(payload, self.evidence,
                                                                 internal=csi.internal_texts(*context),
                                                                 attribution=csi.attribution_mode(self.ctx.config)):
            sev, waiv = self.QUOTE_SEVERITY[code]
            out.append(make_issue(g, code, sev, subject or subj, msg, waivable=waiv, content=content,
                                  evidence_ids=eids))
        return out

    def _csi_g1(self, g, env, ctx_env, active) -> list:
        issues = self._csi_quote_issues(g, ctx_env, env, subject="stage1/context_analysis") if ctx_env else []
        issues += self._csi_quote_issues(g, env)
        details = {d.get("need_id"): d for d in env.get("ur_details") or [] if isinstance(d, dict)}
        for n in active:
            nid = n.get("need_id")
            d = details.get(nid) or {}
            ids = [i for i in n.get("evidence_ids") or [] if i in self.evidence]
            classes = {csi.provenance_class(self.evidence[i]) for i in ids}
            if d.get("support_type") == "direct" and ids and not classes & {"participant_primary", "unspecified"}:
                issues.append(make_issue(g, "UR_DIRECT_WITHOUT_PRIMARY_EVIDENCE", "return", nid,
                                         f"{nid} is marked support_type 'direct' but every cited item is research-team "
                                         "synthesis (no participant statement, observation or survey answer): a direct "
                                         "need needs participant-primary evidence; otherwise it is 'inferred' or "
                                         "'insufficient' (P1-2)", waivable=False, content=d, evidence_ids=ids))
        return issues

    def _csi_importance(self, g, needs: dict) -> list:
        """P1-5: k candidates must name the anchor they applied and must not predate a merge / revision."""
        entry = self.mem.get_entry("stage2/importance")
        if entry is None:
            return []
        payload = entry["payload"] or {}
        decided = {r.get("need_id") for r in human_importance(self.mem)} | \
            {r["need_id"] for r in self.mem.get("input/importance_records") or []}
        cur = self.mem.latest_version("approved/G1")
        read = (payload.get("needs_ref") or {}).get("version")
        changed = {}
        if isinstance(read, int) and cur and read != cur:
            old, new = self._approved_need_map(read), self._approved_need_map(cur)
            changed = {nid: cur for nid, v in new.items() if old.get(nid) != v}
        props = [dict(p, needs_version=read) for p in payload.get("proposals") or [] if isinstance(p, dict)
                 and p.get("need_id") in needs and p.get("need_id") not in decided]
        return [make_issue(g, code, "escalate", subj, msg, waivable=False, content=content,
                           requires_input="importance_review")
                for code, subj, msg, content in csi.importance_findings(props, changed)]

    def _approved_need_map(self, version) -> dict:
        ap = self.mem.get("approved/G1", version) or {}
        ref = ap.get("needs_ref") or {}
        env = self.mem.get(ref["key"], ref["version"]) if ref.get("key") else None
        excl = set(ap.get("excluded_need_ids") or [])
        return {n.get("need_id"): (n.get("text"), tuple(sorted(n.get("evidence_ids") or [])))
                for n in (env or {}).get("needs", []) if n.get("need_id") not in excl}

    def _csi_g2(self, g, env, needs: dict, act: set, excluded: set, g1_excluded: set, calc2):
        issues = self._csi_quote_issues(g, env, list(needs.values()))
        imp = self.mem.get("stage2/importance")
        if imp:
            issues += self._csi_quote_issues(g, imp, list(needs.values()), env)
        for code, subj, msg, content in csi.reference_findings(env.get("requirements") or [], env.get("dr_details") or [],
                                                               act, set(needs), excluded, g1_excluded):
            issues.append(make_issue(g, code, "escalate", subj, msg, waivable=False, content=content))
        for code, subj, msg, content in csi.coverage_impact(env, set(needs), act, excluded):
            issues.append(make_issue(g, code, "escalate", subj, msg, waivable=True, content=content))
        for code, subj, msg, eids, content in csi.relation_ur_evidence_findings(env, needs, act):
            issues.append(make_issue(g, code, "escalate", subj, msg, waivable=True, content=content, evidence_ids=eids))
        for code, sev, subj, msg, waiv, content in csi.dr_quality_findings(env, act, set(needs)):
            issues.append(make_issue(g, code, sev, subj, msg, waivable=waiv, content=content))
        issues += self._csi_importance(g, needs)
        return issues, self._csi_dr_change_impact(env, needs, act, excluded, calc2)

    def _csi_dr_change_impact(self, env, needs: dict, act: set, excluded: set, calc2) -> dict:
        """P0-5 summary of what the DR exclusions changed: URs that lost DRs, and the Min–Max anchors and QFD-only
        ranks with and without the excluded DRs (pinned scoring functions, read-only; nothing is stored apart from
        this summary in the gate report)."""
        removed = sorted(excluded & {r.get("requirement_id") for r in env.get("requirements") or []})
        out = {"rules": csi.CSI_VERSION, "removed_drs": removed, "active_drs": len(act),
               "affected_urs": {x[1]: {k: x[3][k] for k in ("lost_drs", "remaining_drs", "claimed_status")}
                                for x in csi.coverage_impact(env, set(needs), act, excluded)},
               "downstream": "G3/G4 approvals that used the earlier DR set are superseded by the engine and recomputed "
                             "through G3 and G4; nothing downstream is reused silently"}
        if not removed or not calc2 or calc2.get("status") != "ok":
            return out
        k = {r["need_id"]: r["score"] for r in calc2.get("importance_used") or []}
        ids = [r["requirement_id"] for r in env.get("requirements") or []]
        rel = {}
        for r in env.get("requirements") or []:
            for x in r.get("relations") or []:
                if x.get("need_id") in k and isinstance(x.get("strength"), int):
                    rel[(x["need_id"], r["requirement_id"])] = x["strength"]
        if any((nid, rid) not in rel for nid in k for rid in ids):
            out["full_set_comparison"] = "not computable: an excluded DR has unevaluated cells"
            return out
        try:
            h_all = scoring.decimal_inputs_calculator().qfd_importance(k, ids, rel)  # 0.31.0: decimal k ok
            q_all = scoring.minmax_qfd(h_all)
        except ValueError as exc:
            out["full_set_comparison"] = f"not computable: {exc}"
            return out
        h_now, q_now = calc2["h"], calc2["q"]

        def anchors(h):
            lo, hi = min(h.values()), max(h.values())
            return {"min": sorted(x for x, v in h.items() if v == lo), "max": sorted(x for x, v in h.items() if v == hi),
                    "h_min": lo, "h_max": hi}
        rank_all = scoring.qfd_only_ranks(q_all)
        out["full_set_comparison"] = {
            "with_excluded": anchors(h_all), "active_set": anchors(h_now),
            "q_changed_for_remaining": sorted(x for x in q_now if abs(q_now[x] - q_all[x]) > 1e-12),
            "qfd_rank_with_excluded": {x: rank_all[x] for x in sorted(rank_all)},
            "note": "Min–Max is relative to the active DR set D; removing the DR that holds min(h) or max(h) changes "
                    "every remaining Q_j. Informational only; the approved calculation uses the active set."}
        return out

    def _csi_g3(self, g, env, issues: list, checked: set) -> list:
        reqs, _ = approved_requirements(self.mem)
        out = list(issues) + self._csi_quote_issues(g, env, reqs, approved_needs(self.mem))
        for code, subj, msg, content in csi.soc_findings(env, checked):
            out.append(make_issue(g, code, "return", subj, msg, waivable=False, content=content))
        if csi.amendment_on(self.ctx.config):  # CSI-0.2 (proposed): meaningfulness basis / link strength / endpoints
            chain = csi.goal_evidence_chain(reqs, approved_needs(self.mem))
            for code, subj, msg, content, sev, waiv in csi.soc_amendment_findings(
                    env, checked, chain, self.ctx.config.get("soc_human_review_drs") or []):
                out.append(make_issue(g, code, sev, subj, msg, waivable=waiv, content=content))
        for i in out:
            if i["code"] != "SOC_ABSTAIN":
                continue
            diag = csi.abstain_summary(env, i["subject"])
            text = "; ".join(f"{','.join(d.get('dimensions') or [])}: {d.get('reason')} ({(d.get('note') or '')[:160]})"
                             for d in diag) or "none recorded"
            i["message"] += (" | CSI-0.1 P0-4: the DR stays in the approved G2 set as SOC-unassessed and this review "
                             "request stays open; SOC insufficiency is never a reason to exclude it. Diagnosis: " + text +
                             ". Ways forward: inadequate_reasoning -> request_revision target stage3 (SOC re-evaluation "
                             "with the mechanism rubric); missing_evidence -> supplementary authorised evidence (new "
                             "intake) or a human SOC rating review where this run allows it; evaluation_limitation -> a "
                             "human SOC rating review where allowed, or a design-scope decision (explicitly_not_evaluate "
                             "with exclusion_basis design_scope / project_constraint / duplicate_or_invalid).")
        return out

    def _closure_state(self, gate: str, prev: dict, issue: dict, input_refs: dict | None) -> tuple[str, str]:
        """0.9.0 (RD-QF-20261119 P0-02): an issue that the re-check no longer finds is resolved_verified only when
        the subject's stored content changed after a recorded correction request (human decision or agent return);
        otherwise closure_unverified. Nothing is inferred beyond the stored versions."""
        from ..issue_registry import CORRECTION_DECISIONS, subject_content
        before = subject_content(self.mem, gate, prev.get("input_refs"), issue["subject"])
        after = subject_content(self.mem, gate, input_refs, issue["subject"])
        if before is None or after is None:
            return "closure_unverified", "subject not present before or after (removed or not traceable)"
        if sha256_obj(before) == sha256_obj(after):
            return "closure_unverified", "no longer reported, but the subject's stored content did not change"
        reqs = self.mem.get("human/requests") or {}
        asked = {r["request_id"] for r in reqs.values() if r.get("gate_id") == gate and any(
            x.get("issue_id") == issue["issue_id"] or (x.get("code"), x.get("subject")) == (issue["code"], issue["subject"])
            for x in r.get("issues") or [])}
        human = any(d.get("request_id") in asked and d.get("decision") in CORRECTION_DECISIONS
                    and str(d.get("decided_at") or "") >= str(prev.get("checked_at") or "")
                    for d in self.mem.get("human/decisions") or [])
        if human or prev.get("decision") == "return_to_domain_agent":
            return "resolved_verified", "content changed after a recorded correction request; the re-check no longer finds it"
        return "closure_unverified", "content changed, but no recorded correction request for this issue"

    def _csi_summary(self, gate: str, attempt: int, issues: list, input_refs: dict | None = None) -> dict:
        """P0-7 issue states and P0-8 re-check ledger (presentation and audit; the gate decision is unchanged)."""
        state = {"open": "unresolved", "waived_by_human": "approved_exception", "informational": "informational",
                 "carried_forward": "unresolved"}  # 0.38.0 B1-GEN1: a carried limitation is still unresolved
        counts = {"unresolved": 0, "approved_exception": 0, "informational": 0}
        for i in issues:
            counts[state[i["resolution"]]] += 1
        now_ids = {i["issue_id"]: i for i in issues}
        now_keys = {(i["code"], i["subject"]): i for i in issues}
        prev = self.mem.get(f"gate/{gate}/report")
        resolved = []
        self._closure_cache = {}
        for i in (prev or {}).get("issues") or []:
            if i["resolution"] == "informational" or i["issue_id"] in now_ids or (i["code"], i["subject"]) in now_keys:
                continue
            st, why = self._closure_state(gate, prev, i, input_refs)
            self._closure_cache[i["issue_id"]] = st
            resolved.append({"issue_id": i["issue_id"], "code": i["code"], "subject": i["subject"],
                             "previous_resolution": i["resolution"], "closure": st, "closure_reason": why})
        counts["resolved_verified"] = sum(1 for x in resolved if x["closure"] == "resolved_verified")
        counts["closure_unverified"] = sum(1 for x in resolved if x["closure"] == "closure_unverified")
        return {"rules": csi.CSI_VERSION, "status": csi.STATUS, "issue_states": counts,
                "resolved_since_previous_check": resolved,
                "approved_exceptions": [{"issue_id": i["issue_id"], "code": i["code"], "subject": i["subject"]}
                                        for i in issues if i["resolution"] == "waived_by_human"],
                "non_waivable_open": sorted({i["code"] for i in issues if i["resolution"] == "open"
                                             and i["code"] in csi.NON_WAIVABLE_CODES}),
                "recheck_ledger": self._recheck_ledger(gate, now_ids, now_keys)}

    def _recheck_ledger(self, gate: str, now_ids: dict, now_keys: dict):
        """Every issue of the last answered human request of this gate, with its state in this re-check."""
        reqs = [r for r in (self.mem.get("human/requests") or {}).values()
                if r.get("gate_id") == gate and r.get("status") == "resolved"]
        if not reqs:
            return None
        last = max(reqs, key=lambda r: (r.get("created_at") or "", r["request_id"]))
        dec = next((d for d in reversed(self.mem.get("human/decisions") or [])
                    if d.get("request_id") == last["request_id"]), {})
        state = {"open": "still_open", "waived_by_human": "approved_exception", "informational": "informational",
                 "carried_forward": "carried_forward"}
        items = []
        for i in last.get("issues") or []:
            cur = now_ids.get(i["issue_id"])
            if cur is not None:
                s = state[cur["resolution"]]
            elif (i["code"], i["subject"]) in now_keys:
                s = "changed_" + state[now_keys[(i["code"], i["subject"])]["resolution"]]
            else:  # 0.9.0: no longer found -> verified only with a documented correction (see _closure_state)
                s = (getattr(self, "_closure_cache", None) or {}).get(i["issue_id"], "closure_unverified")
            items.append({"issue_id": i["issue_id"], "code": i["code"], "subject": i["subject"], "state": s})
        return {"request_id": last["request_id"], "decision": dec.get("decision"), "gate_attempt": last.get("gate_attempt"),
                "items": items, "rechecked": len(items), "total": len(last.get("issues") or []),
                "complete": len(items) == len(last.get("issues") or [])}

    def check_g1(self, attempt: int) -> dict:
        g = "G1"
        issues = []
        ctx_env = self.mem.get("stage1/context_analysis")
        env = self.mem.get("stage1/needs")
        base_env, adj = self._g1_adjudication(env)
        pilot_exc = None  # set when the researcher's over-limit review covers this UR set (sandbox or tier policy)
        pid = limit_policy.policy_id(self.ctx.config)  # 0.7.0: UR-count policy of this run (None before v0.10.7)
        rounds = self._g1_rounds(env)
        rulings = {"conflicts": [c for a in rounds for c in a["conflicts"] + (a.get("added_conflicts") or [])]} \
            if rounds else None  # 0.6.1: a conflict the person added carries its own resolution
        refs = {"needs": self._ref("stage1/needs"), "context_analysis": self._ref("stage1/context_analysis")}
        if ctx_env is None:
            issues.append(make_issue(g, "CONTEXT_ANALYSIS_MISSING", "return", "stage1/context_analysis",
                                     "context analysis output missing"))
        else:
            for e in handoff.validate("stage1/context_analysis", ctx_env):
                issues.append(make_issue(g, "SCHEMA_INVALID", "return", "stage1/context_analysis", e))
            if ctx_env.get("status") in ("abstain", "needs_review"):
                code = "CONTEXT_ANALYSIS_ABSTAIN" if ctx_env["status"] == "abstain" else "CONTEXT_ANALYSIS_NEEDS_REVIEW"
                issues.append(make_issue(g, code, "escalate", "stage1/context_analysis",
                                         f"context analyst set {ctx_env['status']}: " + "; ".join(ctx_env.get("uncertainties", [])),
                                         waivable=True, content=ctx_env))
            for c in ctx_env.get("conflicts", []):
                issues.append(self._conflict_issue(g, "context_analyst", c, rulings))
            for x in ctx_env.get("excluded_evidence", []):
                issues.append(make_issue(g, "EVIDENCE_EXCLUDED", "info", x["evidence_id"], x["reason"]))
        if env is None:
            issues.append(make_issue(g, "NO_STAGE_OUTPUT", "return", "stage1/needs", "need structurer output missing"))
            return self._finish(g, attempt, issues, refs)
        for e in handoff.validate("stage1/needs", env) + list(env.get("format_errors") or []):
            issues.append(make_issue(g, "SCHEMA_INVALID", "return", "stage1/needs", e))
        excluded = self._exclusions(g)
        seen, texts = set(), {}
        active = []
        for n in env.get("needs", []):
            nid = n.get("need_id", "?")
            if nid in excluded:
                issues.append(make_issue(g, "EXCLUDED_BY_HUMAN", "info", nid, "explicitly not evaluated by reviewer"))
                continue
            active.append(n)
            if nid in seen:
                issues.append(make_issue(g, "DUPLICATE_ID", "return", nid, f"need_id {nid} repeated"))
            seen.add(nid)
            if n.get("case_id") != self.ctx.case_id:
                issues.append(make_issue(g, "CASE_MISMATCH", "return", nid, f"case_id {n.get('case_id')}"))
            issues += self._status_issues(g, nid, n.get("status"), n, "need")
            if n.get("importance") is not None:
                issues.append(make_issue(g, "IMPORTANCE_FROM_AGENT", "return", nid,
                                         "need structurer may not set importance", content=n))
            ids = n.get("evidence_ids") or []
            issues += self._evidence_issues(g, nid, ids, n)
            prof = ev.support_profile(ids, self.evidence)  # ENG-RC-EVIDENCE-20261123: repeats count once
            if prof["repeated_items"]:
                issues.append(make_issue(
                    g, "UR_SUPPORT_REPEATED_TEXT", "info", nid,
                    f"{nid} cites {prof['cited_items']} evidence items that are {prof['distinct_statements']} distinct "
                    f"statements from {prof['participants']} participant(s): {len(prof['repeated_items'])} item(s) repeat "
                    "another cited item of the same participant word for word and are one statement, not corroboration "
                    "(descriptive; the evidence stays cited and no threshold applies)",
                    content=prof, evidence_ids=prof["repeated_items"]))
            known = [self.evidence[i] for i in ids if i in self.evidence]
            if known and not any(ev.is_primary_user_evidence(x) for x in known):
                issues.append(make_issue(g, "INFERENCE_ONLY_SUPPORT", "escalate", nid,
                                         f"{nid} is supported only by researcher inference", waivable=True,
                                         content=n, evidence_ids=ids))
            if set(n.get("secondary_levels") or []) & {n.get("experience_level")} or \
               set(n.get("secondary_categories") or []) & {n.get("design_category")}:
                issues.append(make_issue(g, "SECONDARY_REPEATS_PRIMARY", "info", nid,
                                         "secondary tag repeats the primary class (no extra weighting applied)"))
            texts.setdefault(_norm_text(n.get("text", "")), []).append(nid)
        for t, ids in texts.items():
            if len(ids) > 1:
                issues.append(make_issue(g, "DUPLICATE_NEED_TEXT", "escalate", "+".join(ids),
                                         f"identical need text in {ids}", waivable=True, content=ids))
        lang = ev.output_language_mismatch([n.get("text") for n in active], self.evidence.values())
        if lang:  # ENG-RC-LANG-20261123: escalate (waivable), not a return: the content may be sound
            issues.append(make_issue(
                g, "OUTPUT_LANGUAGE_DIFFERS", "escalate", "stage1/needs",
                f"{lang['not_in_evidence_language']} of {lang['texts']} need texts are not in the language of the "
                "evidence (predominantly Chinese); a reviewer cannot compare them with the evidence or the other "
                "outputs of this case without translating. Common cause: reviewer notes in another language",
                waivable=True, content=lang))
        dedup = env.get("dedup_review") or {}
        if not dedup.get("performed"):
            issues.append(make_issue(g, "DEDUP_REVIEW_NOT_DOCUMENTED", "escalate", "dedup_review",
                                     "no merge/split record for duplicate or compound needs: "
                                     + str(dedup.get("note") or ""), waivable=True, content=dedup))
        for c in env.get("conflicts", []):
            issues.append(self._conflict_issue(g, "need_structurer", c, rulings))
        if adj is not None:  # 05/02 step 5: exactly the human decisions, nothing else
            for code, subject, msg in adjudication.check_fidelity(base_env, env, adj):
                issues.append(make_issue(g, code, "return", subject, msg, content=env.get("targeted_revision")))
            for r in env["targeted_revision"].get("revision_log", []):
                if r.get("applied") is False:
                    issues.append(make_issue(g, "ADJUDICATION_NOT_APPLICABLE", "escalate", str(r.get("need_id")),
                                             f"agent could not apply the human decision: {r.get('note')}",
                                             waivable=True, content=r))
        rc = env.get("replicate_check") or {}
        for d in rc.get("disagreements", []):  # same packet, independent replicates (OD-18)
            primary = d["field"] in ("experience_level", "design_category", "status", "structure")
            issues.append(make_issue(
                g, "CLASSIFICATION_UNSTABLE" if primary else "SECONDARY_TAGS_UNSTABLE",
                "escalate" if primary else "info", d.get("need_id") or "stage1/needs",
                f"replicate {d['replicate']} of {rc['replicates']} on identical inputs gave {d['field']}="
                f"{d['replicate_value']!r}; the proposal (replicate 1) has {d['canonical']!r}",
                waivable=primary, content=d))
        for r in env.get("classification_review") or []:
            alts = "; ".join(f"{a.get('experience_level')}/{a.get('design_category')} ({a.get('reason')})"
                             for a in r.get("alternatives") or [])
            if alts:
                issues.append(make_issue(g, "CLASSIFICATION_ALTERNATIVES", "info", r.get("need_id") or "?",
                                         f"agent-listed alternative primary classification(s): {alts}"))
        issues += self._invalid_output_issues(g, "stage1/context_analysis", ctx_env)
        for u in env.get("uncertainties", []):
            if INVALID_OUTPUT_PREFIX in u:
                issues.append(make_issue(g, "AGENT_OUTPUT_INVALID", "return", "stage1/needs", u))
            else:
                issues.append(make_issue(g, "AGENT_UNCERTAINTY", "info", "need_structurer", u))
        if not active:
            issues.append(make_issue(g, "NO_NEEDS", "escalate", "stage1/needs",
                                     "no user-need candidates to approve; revise stage 1 or pause", content=env))
        if rules_v0107.is_v0107(self.ctx.config):  # 0.6.0 handbook v0.10.7 G1-01 / G1-02 / G1-04
            all_ids = {n.get("need_id") for n in env.get("needs", [])}
            v0108 = rules_v0108.is_v0108(self.ctx.config)  # 0.10.0: no UR count limit under handbook v0.10.8
            from .. import r3_need_rule, r3_v2
            for code, sev, subj, msg, waiv, content, eids in rules_v0107.g1_findings(
                    env, active, all_ids, ur_limit=None if v0108 else rules_v0107.UR_LIMIT,
                    subaspect_extra=r3_v2.subaspect_extra(self.ctx.config),
                    not_carried_info=r3_need_rule.enabled(self.ctx.config),
                    r3=rules_r3.is_r3(self.ctx.config)):  # engine 0.43.0: an R3 run accepts the disposition out_of_scope
                if code == limit_review.LIMIT_CODE:
                    mode = "sandbox" if self.ctx.sandbox is not None else (
                        "tier" if limit_policy.tier(pid, len(active)) == "review" else None)
                    if mode:
                        new = self._limit_review_issues(g, subj, msg, content, active, eids, mode, pid)
                        issues.extend(new)
                        exc = [i for i in new if i["code"] in ("UR_LIMIT_PILOT_EXCEPTION", "UR_LIMIT_TRIAL_REVIEWED")]
                        if exc:
                            pilot_exc = {"mode": mode, "issue_id": exc[0]["issue_id"], "formal_urs": len(active),
                                         "limit": rules_v0107.UR_LIMIT, "pilot_only": mode == "sandbox",
                                         "policy_id": pid,
                                         "review_ref": {"key": limit_review.REVIEW_KEY,
                                                        "version": self.mem.latest_version(limit_review.REVIEW_KEY)},
                                         "review_decision_id": (self.mem.get(limit_review.REVIEW_KEY) or {}).get("decision_id")}
                        continue
                    if pid == limit_policy.TIER_TRIAL:  # 26 or more under the tier policy: stays blocking
                        msg += (f" [policy {pid}: {len(active)} URs are above the reviewable range "
                                f"(21-{limit_policy.max_reviewable(pid)}); no review can pass this count; re-check the "
                                "integration of the candidates and the research scope]")
                issues.append(make_issue(g, code, sev, subj, msg, waivable=waiv, content=content, evidence_ids=eids))
            if adj is not None:  # a targeted revision changes the v0.10.7 records of the decided URs only
                decided = {d.get("need_id") for d in adj.get("needs", [])}
                allowed = decided | (all_ids - {n.get("need_id") for n in base_env.get("needs", [])})
                cand_allowed = {c.get("candidate_id") for src in (base_env, env)
                                for c in src.get("candidate_needs") or []
                                if isinstance(c, dict) and set(c.get("formal_need_ids") or []) & allowed}
                cand_allowed |= {u.get("candidate_id") for u in adj.get("candidates") or []}  # 0.6.1
                changed = rules_v0107.unchanged_outside(base_env.get("ur_details"), env.get("ur_details"),
                                                        lambda x: x.get("need_id"), allowed)
                changed += rules_v0107.unchanged_outside(base_env.get("candidate_needs"), env.get("candidate_needs"),
                                                         lambda x: x.get("candidate_id"), cand_allowed)
                if changed:
                    issues.append(make_issue(g, "ADJUDICATION_FIDELITY_V0107", "return", "stage1/needs",
                                             f"the targeted revision changed v0.10.7 records outside the decided URs: "
                                             f"{changed[:10]}", content=changed))
                wrong = adjudication.check_candidates(base_env, env, adj)  # 0.6.1: decided candidate records
                if wrong:
                    issues.append(make_issue(g, "ADJUDICATION_FIDELITY_V0107", "return", "stage1/needs",
                                             f"candidate records differ from the human decision: {wrong[:10]}",
                                             content=wrong))
        if csi.is_csi(self.ctx.config):  # CSI-0.1 P0-2 / P0-3 / P1-2
            issues += self._csi_g1(g, env, ctx_env, active)
        coverage_v0108 = None
        if rules_v0108.is_v0108(self.ctx.config):  # 0.10.0 handbook v0.10.8: evidence audit, classification reasons
            usable, _ = self.usable_evidence()
            offered = {e["evidence_id"]: e for e in usable}
            all_ids = {n.get("need_id") for n in env.get("needs", [])}
            for code, sev, subj, msg, waiv, content, eids in rules_v0108.g1_findings(env, active, all_ids, offered,
                                                                                     set(excluded)):
                issues.append(make_issue(g, code, sev, subj, msg, waivable=waiv, content=content, evidence_ids=eids))
            coverage_v0108 = rules_v0108.evidence_coverage(env, offered, {n.get("need_id") for n in active},
                                                           set(excluded))
        r3_summary = None
        if rules_r3.is_r3(self.ctx.config):  # engine 0.17.0 (R3 B5): R01-R03 and the R06 core status (A runs the same)
            usable, _ = self.usable_evidence()
            for code, sev, subj, msg, waiv, content, eids in r3_audit.g1_findings(
                    env, active, {e["evidence_id"]: e for e in usable}, self.ctx.config,
                    core_criteria=self.mem.get("input/core_need_criteria"),
                    clarifications=self._v2_decisions("human/criterion_clarifications"),
                    excluded=set(excluded)) + self._r3_scope("stage1", env):
                issues.append(make_issue(g, code, sev, subj, msg, waivable=waiv, content=content, evidence_ids=eids))
            if self._v2():  # engine 0.27.0 (R-8 / C1-C4): the UR text evidence mapping, deterministic and assessed
                for code, sev, subj, msg, waiv, content, eids in self._v2_g1(env, active):
                    issues.append(make_issue(g, code, sev, subj, msg, waivable=waiv, content=content,
                                             evidence_ids=eids, detail=content if code in V1_DETAIL_CODES
                                             and isinstance(content, dict) else None))
            r3_summary = self._r3_summary(issues)
        summary = {"candidate_need_ids": [n.get("need_id") for n in active], "excluded": sorted(excluded)}
        if r3_summary is not None:
            summary["r3_candidate_rules"] = r3_summary
        if coverage_v0108 is not None:
            summary["evidence_coverage"] = coverage_v0108
        if pid:
            summary["ur_limit_policy"] = limit_policy.describe(pid, len(active))
        if pilot_exc:
            summary["pilot_limit_exception" if pilot_exc["mode"] == "sandbox" else "ur_limit_review"] = pilot_exc
        return self._finish(g, attempt, issues, refs, summary)

    def _limit_review_issues(self, g, subj, msg, content, active, eids, mode, pid) -> list:
        """UR_LIMIT_EXCEEDED answered by the researcher's over-limit review (limit_review.py), in two places:
          sandbox (0.6.2, RD-ULC-20261118): any count above 20, pilot only; codes UR_LIMIT_PILOT_*;
          tier   (0.7.0, RD-ULC-TIER-20261118): 21-25 URs under the development-trial tier policy; codes
                 UR_LIMIT_REVIEW_REQUIRED / UR_LIMIT_TRIAL_REVIEWED.
        Without a valid review for exactly this UR set and stage-1 version the count stays a blocking issue that
        accepts the review as its input (never `accept`). With one, the original issue is replaced in the report by
        an info issue naming the review and the rule version. A strict_20 run never reaches this path."""
        review = self.mem.get(limit_review.REVIEW_KEY)
        ids = [n.get("need_id") for n in active]
        tier_mode = mode == "tier"
        ok_code = "UR_LIMIT_TRIAL_REVIEWED" if tier_mode else "UR_LIMIT_PILOT_EXCEPTION"
        need_code = "UR_LIMIT_REVIEW_REQUIRED" if tier_mode else limit_review.LIMIT_CODE
        where = ("DEVELOPMENT-TRIAL rule " + str(pid) + " (candidate; not a ratified or formal rule)") if tier_mode             else "PILOT SANDBOX ONLY: not a G1 approval and not a formal evaluation result"
        ref = {"key": limit_review.REVIEW_KEY, "version": self.mem.latest_version(limit_review.REVIEW_KEY)}
        if limit_review.matches_current(review, ids, self._ref("stage1/needs")):
            return [make_issue(g, ok_code, "info", subj,
                               f"{len(ids)} URs exceed the limit UR<={rules_v0107.UR_LIMIT}; {where}: the researcher's "
                               f"over-limit review ({review['decision_id']}) covers every UR (E/S/C/R/Q) and the set. "
                               "Original issue: " + msg,
                               content={"original_code": limit_review.LIMIT_CODE, "formal_urs": len(ids),
                                        "limit": rules_v0107.UR_LIMIT, "review_decision_id": review["decision_id"],
                                        "review_ref": ref, "policy_id": pid, "pilot_only": not tier_mode},
                               evidence_ids=eids)]
        text = msg + (f" [{where}: answered only by provide_input {{'limit_review': ...}}, the researcher's complete per-UR "
                      "E/S/C/R/Q review; never by accept; see docs/G1_UR_LIMIT_TIER_RULE_TRIAL_20261118.md]")
        out = [make_issue(g, need_code, "escalate", subj, text, waivable=False, content=content,
                          requires_input="limit_review", evidence_ids=eids)]
        if review is not None:
            out.append(make_issue(g, "UR_LIMIT_PILOT_REVIEW_STALE", "escalate", subj,
                                  f"the recorded over-limit review ({review.get('decision_id')}) was written for another UR "
                                  "set or stage-1 version; it does not cover this one. Review again.",
                                  waivable=False, content={"review_ref": ref, "ur_ids": ids}))
        return out

    # ----------------------------------------------------------------- G2
    def check_g2(self, attempt: int) -> dict:
        g = "G2"
        issues = []
        env = self.mem.get("stage2/requirements")
        calc = self.mem.get("stage2/qfd_calc")
        refs = {"requirements": self._ref("stage2/requirements"), "qfd_calc": self._ref("stage2/qfd_calc"),
                "approved_G1": self._ref("approved/G1"), "importance": self._ref("stage2/importance")}
        if env is None:
            issues.append(make_issue(g, "NO_STAGE_OUTPUT", "return", "stage2/requirements", "QFD output missing"))
            return self._finish(g, attempt, issues, refs)
        needs = {n["need_id"]: n for n in approved_needs(self.mem)}
        # RD-OD19a (0.4.3): a DR whose links all went with a UR removed at G1 is kept for a person to
        # decide; the 06 schema's minItems 1 for its linked_need_ids is reported as that human-review
        # issue (REQUIREMENT_UNLINKED_AFTER_UR_REMOVAL) instead of SCHEMA_INVALID
        removal_links = self._removal_links(env)
        unlinked = {r.get("requirement_id") for r in env.get("requirements", [])
                    if r.get("requirement_id") in removal_links
                    and not [x for x in r.get("linked_need_ids") or [] if x in needs]}
        expected_schema = {f"requirements[{i}] $.linked_need_ids: fewer than 1 items"
                           for i, r in enumerate(env.get("requirements", [])) if r.get("requirement_id") in unlinked}
        for e in (handoff.validate("stage2/requirements", env) + list(env.get("format_errors") or [])):
            if e not in expected_schema:
                issues.append(make_issue(g, "SCHEMA_INVALID", "return", "stage2/requirements", e))
        issues += self._invalid_output_issues(g, "stage2/requirements", env)
        g1_excluded = set((current_approval(self.mem, "G1") or {}).get("excluded_need_ids", []))
        excluded = self._exclusions(g)
        seen, active_ids = set(), []
        for r in env.get("requirements", []):
            rid = r.get("requirement_id", "?")
            if rid in excluded:
                issues.append(make_issue(g, "EXCLUDED_BY_HUMAN", "info", rid, "explicitly not evaluated; outside the Min–Max set"))
                continue
            active_ids.append(rid)
            if rid in unlinked:
                issues.append(make_issue(g, "REQUIREMENT_UNLINKED_AFTER_UR_REMOVAL", "escalate", rid,
                                         f"{rid} links no approved UR after {sorted(removal_links[rid])} were removed "
                                         "at G1 (RD-OD19a-20261109); it is kept, not deleted. A person decides: "
                                         f"accept (keep it; h_j = 0), explicitly_not_evaluate {rid}, or request_revision",
                                         waivable=True, content=r))
            if rid in seen:
                issues.append(make_issue(g, "DUPLICATE_ID", "return", rid, f"requirement_id {rid} repeated"))
            seen.add(rid)
            if r.get("case_id") != self.ctx.case_id:
                issues.append(make_issue(g, "CASE_MISMATCH", "return", rid, f"case_id {r.get('case_id')}"))
            issues += self._status_issues(g, rid, r.get("status"), r, "requirement")
            linked = r.get("linked_need_ids", [])
            bad_links = [x for x in linked if x not in needs and x not in g1_excluded]
            if bad_links:
                issues.append(make_issue(g, "LINK_TO_UNAPPROVED_NEED", "return", rid,
                                         f"links to needs unknown at G1: {bad_links}", content=r))
            if any(x in g1_excluded for x in linked):
                issues.append(make_issue(g, "LINK_TO_EXCLUDED_NEED_IGNORED", "info", rid,
                                         "link/relation to a UR excluded by the reviewer at G1 is ignored"))
            rels = {}
            for rel in r.get("relations", []):
                nid = rel.get("need_id")
                if nid in g1_excluded:
                    continue
                if nid not in needs:
                    issues.append(make_issue(g, "RELATION_UNKNOWN_NEED", "return", rid,
                                             f"relation to {nid}, not an approved need", content=r))
                elif nid in rels:
                    issues.append(make_issue(g, "DUPLICATE_RELATION", "return", rid, f"two relations to {nid}"))
                rels[nid] = rel
            for nid in needs:
                rel = rels.get(nid)
                subj = f"{rid}|{nid}"
                if rel is None or rel.get("strength") is None:
                    issues.append(make_issue(g, "RELATION_NOT_EVALUATED", "escalate", subj,
                                             f"{subj} not evaluated; missing is not 0 and blocks h_j", content=r))
                    continue
                s, d = rel["strength"], rel.get("direction")
                if d == "negative":
                    if not rules_v0107.is_v0107(self.ctx.config):  # v0.10.7: NEGATIVE_IN_MAIN_MATRIX (return) instead
                        issues.append(make_issue(g, "NEGATIVE_RELATION_REVIEW", "escalate", subj,
                                                 "negative relation must be reviewed qualitatively; the QFD matrix "
                                                 "only holds non-negative strengths", waivable=True, content=rel))
                elif (s == 0 and d not in (None, "none")) or (s and d not in (None, "positive")):
                    issues.append(make_issue(g, "RELATION_DIRECTION_INCONSISTENT", "escalate", subj,
                                             f"strength {s} with direction {d}", waivable=True, content=rel))
            positive = {nid for nid, rel in rels.items() if (rel.get("strength") or 0) > 0}
            if {x for x in linked if x not in g1_excluded} != positive and not bad_links:
                issues.append(make_issue(g, "LINK_STRENGTH_MISMATCH", "escalate", rid,
                                         f"linked_need_ids {sorted(r.get('linked_need_ids', []))} vs strength>0 "
                                         f"{sorted(positive)}", waivable=True, content=r))
            issues += self._evidence_issues(g, rid, r.get("evidence_ids") or [], r)
        act = set(active_ids)
        pairs = set()
        for i, rf in enumerate(env.get("roof", [])):
            a, b = rf.get("requirement_a"), rf.get("requirement_b")
            subj = f"roof:{a}~{b}"
            if {a, b} & excluded:
                continue  # roof cells of a human-excluded DR are not shown
            if a == b or not {a, b} <= act:
                issues.append(make_issue(g, "ROOF_INVALID_PAIR", "return", subj, "roof pair must be two active DRs"))
            key = tuple(sorted([str(a), str(b)]))
            if key in pairs:
                issues.append(make_issue(g, "ROOF_DUPLICATE_PAIR", "return", subj, "pair listed twice"))
            pairs.add(key)
            if rf.get("correlation") is None:
                issues.append(make_issue(g, "ROOF_NOT_EVALUATED", "info", subj,
                                         "roof correlation not evaluated (shown blank, never assumed)"))
            if rf.get("status") in ("needs_review", "abstain"):
                issues.append(make_issue(g, "ROOF_NEEDS_REVIEW", "escalate", subj, f"roof status {rf.get('status')}",
                                         waivable=True, content=rf))
        for t in env.get("mandatory_review_tags", []):
            if t.get("requirement_id") not in act and t.get("requirement_id") not in excluded:
                issues.append(make_issue(g, "MANDATORY_TAG_UNKNOWN_DR", "return", str(t.get("requirement_id")),
                                         "mandatory review tag for a DR that is not active"))
        # 0.5.2 (round-1 review): deterministic evidence-traceability facts; gate severity from the run config
        # (`trace_check_severity`, default info = recorded, never stops the gate). Domain content is not changed.
        act_reqs = [r for r in env.get("requirements", []) if r.get("requirement_id") in act]
        rel_map = {(rel.get("need_id"), r.get("requirement_id")): rel.get("strength")
                   for r in act_reqs for rel in r.get("relations", []) if rel.get("need_id") in needs}
        act_roof = [rf for rf in env.get("roof", []) if {rf.get("requirement_a"), rf.get("requirement_b")} <= act]
        for f in trace_checks.requirement_findings(list(needs.values()), act_reqs, rel_map, act_roof,
                                                   excluded | g1_excluded):
            issues.append(make_issue(g, f["code"], trace_checks.severity_for(self.ctx.config, f["code"]),
                                     f["subject"], f["message"], waivable=True, content=f,
                                     evidence_ids=f["evidence_ids"]))
        csi_impact = None
        gov_summary = None  # engine 0.26.0 (r3_ruleset v1)
        if rules_v0107.is_v0107(self.ctx.config):  # 0.6.0 handbook v0.10.7 G2-02 / G2-03 / G2-04
            csi_cov = set()
            if csi.is_csi(self.ctx.config):  # CSI-0.1 P0-5: one coverage issue per UR a DR change touched
                csi_cov = {x[1] for x in csi.coverage_impact(env, set(needs), act, excluded)}
            r3_on = rules_r3.is_r3(self.ctx.config)
            for code, sev, subj, msg, waiv, content, eids in rules_v0107.g2_findings(
                    env, needs, act, excluded,
                    dr_limit=None if rules_v0108.is_v0108(self.ctx.config) else rules_v0107.DR_LIMIT, r3=r3_on):
                if code == "COVERAGE_GAP_AFTER_EXCLUSION" and subj in csi_cov:
                    continue  # reported by the CSI impact check with the remaining / lost DRs
                if code == "COVERAGE_GAP" and r3_on:
                    continue  # engine 0.17.0 (R3 B5, R06): graded by r3_audit (core / non-core, partial kept or not)
                issues.append(make_issue(g, code, sev, subj, msg, waivable=waiv, content=content, evidence_ids=eids))
            if r3_on:  # engine 0.17.0 (R3 B5): R01 (DRs), R05, R06, R08 - the same function A runs
                usable, _ = self.usable_evidence()
                ap1 = current_approval(self.mem, "G1")
                env1 = self.mem.get(ap1["needs_ref"]["key"], ap1["needs_ref"]["version"]) if ap1 else {}
                from .. import r3_gov
                offered = {e["evidence_id"]: e for e in usable}
                v1_cons = r3_gov.active(self.mem.get(r3_gov.KEY) or {}, excluded) \
                    if r3_gov.is_v1(self.ctx.config) else []
                found = r3_audit.g2_findings(env, needs, act, excluded, offered, self.ctx.config,
                                             r3_audit.core_map(env1, self.ctx.config),
                                             blocks=r3_gov.material_blocks(v1_cons, env) if v1_cons else None,
                                             condition="B1") + self._r3_scope("stage2", env)
                v2_summary = None
                if self._v2():  # engine 0.27.0 (D-22 / C5 / C6): the redesign exit and the assumption lineage
                    found, v2_summary = self._v2_g2(env, found, v1_cons, offered)
                if r3_gov.is_v1(self.ctx.config):  # engine 0.26.0: C-9 constraints, lock, C-11 adjudications
                    found, gov_summary = self._v1_g2(env, found, v1_cons, needs, excluded, offered,
                                                     r3_audit.core_map(env1, self.ctx.config))
                    if v2_summary is not None:
                        gov_summary.update(v2_summary)
                for code, sev, subj, msg, waiv, content, eids in found:
                    issues.append(make_issue(g, code, sev, subj, msg, waivable=waiv, content=content,
                                             evidence_ids=eids,
                                             detail=content if gov_summary is not None and code in V1_DETAIL_CODES
                                             and isinstance(content, dict) else None))
                if gov_summary is not None:
                    issues = self._v1_adjudicated(g, issues, gov_summary)
            if csi.is_csi(self.ctx.config):
                new, csi_impact = self._csi_g2(g, env, needs, act, excluded, g1_excluded, calc)
                issues += new
            if rules_v0108.is_v0108(self.ctx.config):  # 0.10.0 handbook v0.10.8: translation chain, relation matrix
                for code, sev, subj, msg, waiv, content, eids in rules_v0108.g2_findings(env, needs, act, excluded):
                    issues.append(make_issue(g, code, sev, subj, msg, waivable=waiv, content=content,
                                             evidence_ids=eids))
            tr0 = env.get("targeted_revision")
            if tr0 and tr0.get("source") != "ur_removal":
                issues += self._v0107_g2_fidelity(g, tr0)
        for c in env.get("conflicts", []):
            issues.append(make_issue(g, "AGENT_REPORTED_CONFLICT", "escalate", "qfd_translator", c,
                                     waivable=True, content=c))
        tr = env.get("targeted_revision")
        if tr and tr.get("source") == "ur_removal":  # RD-OD19a (0.4.3): only the removed URs' columns went
            base_env = self.mem.get("stage2/requirements", tr["base_ref"]["version"])
            removed = set(tr.get("removed_need_ids") or [])
            ap1 = current_approval(self.mem, "G1") or {}
            g1_env = self.mem.get(ap1["needs_ref"]["key"], ap1["needs_ref"]["version"]) if ap1 else {"needs": []}
            if removed & set(needs):
                issues.append(make_issue(g, "UR_REMOVAL_MISMATCH", "blocked", "stage2/requirements",
                                         f"URs {sorted(removed & set(needs))} are approved at G1 but listed as removed",
                                         content=tr))
            droppable = g2_targeted.droppable_evidence(g1_env["needs"], removed, list(needs))
            for code, subject, msg in g2_targeted.check_column_drop(base_env, env, removed, droppable):
                issues.append(make_issue(g, code, "return", subject, msg, content=tr))
            for r in tr.get("revision_log", []):
                if r.get("applied") is False:
                    issues.append(make_issue(g, "ADJUDICATION_NOT_APPLICABLE", "escalate", str(r.get("subject")),
                                             f"agent could not drop the column: {r.get('note')}",
                                             waivable=True, content=r))
        elif tr:  # E-1 (05/02 step 5): exactly the human decisions, nothing else
            rec = self.mem.get("human/G2/revision", tr["revision_ref"]["version"])
            base_env = self.mem.get("stage2/requirements", tr["base_ref"]["version"])
            for code, subject, msg in g2_targeted.check_fidelity(base_env, env, rec["revision"], list(needs.values())):
                issues.append(make_issue(g, code, "return", subject, msg, content=tr))
            for r in tr.get("revision_log", []):
                if r.get("applied") is False:
                    issues.append(make_issue(g, "ADJUDICATION_NOT_APPLICABLE", "escalate", str(r.get("subject")),
                                             f"agent could not apply the human decision: {r.get('note')}",
                                             waivable=True, content=r))
        if calc is None or calc.get("requirements_ref") != refs["requirements"]:
            issues.append(make_issue(g, "CALC_STALE", "blocked", "stage2/qfd_calc",
                                     "QFD calculation missing or not computed from the current DR version"))
        else:
            issues += self._importance_issues(g, calc, needs)
            st = calc["status"]
            if st == "minmax_undefined":
                issues.append(make_issue(g, "MINMAX_UNDEFINED", "escalate", "qfd_calc",
                                         f"STOP: {calc['error']} (max = min over active DRs)", content=calc["h"]))
            elif st == "no_active_requirements":
                issues.append(make_issue(g, "NO_ACTIVE_REQUIREMENTS", "escalate", "qfd_calc", "no active DRs"))
            elif st == "calc_error":
                issues.append(make_issue(g, "CALC_ERROR", "blocked", "qfd_calc", calc["error"]))
            if st == "ok" and set(calc["active_requirement_ids"]) != act:
                issues.append(make_issue(g, "ACTIVE_SET_MISMATCH", "blocked", "qfd_calc",
                                         "h_j / Min–Max active DR set differs from gate DR set"))
            if st == "ok" and set(calc["h"]) != set(calc["q"]):
                issues.append(make_issue(g, "ACTIVE_SET_MISMATCH", "blocked", "qfd_calc", "h and Q sets differ"))
        from .. import r3_qfd_rule  # engine 0.42.0 (QFD1, A and B1 alike): uncertainty / zero / negative / assumption records
        qfd1_changed = r3_qfd_rule.apply(issues, env, self.ctx.config)
        summ = {"active_requirement_ids": active_ids, "excluded": sorted(excluded),
                "calc_status": calc.get("status") if calc else None,
                "importance": self._importance_summary(needs)}
        if r3_qfd_rule.enabled(self.ctx.config):
            summ["r3_qfd1"] = {"rule": r3_qfd_rule.RULE_ID, "recorded_not_asked": [list(x) for x in qfd1_changed],
                               "not_carried_dr_records": len(r3_qfd_rule.not_carried(env))}
        if csi_impact is not None:
            summ["dr_change_impact"] = csi_impact
        if rules_r3.is_r3(self.ctx.config):
            summ["r3_candidate_rules"] = self._r3_summary(issues)
            summ["r3_deep_review"] = qc_scope.r3_deep_review(env)
            if gov_summary is not None:  # engine 0.26.0: categories, constraints, adjudications of this check
                summ["r3_governance_v1"] = {k: v for k, v in gov_summary.items() if k != "effective"}
        if rules_v0108.is_v0108(self.ctx.config):  # 0.10.0: descriptive matrix profile and k distribution (no quota)
            summ["matrix_profile"] = rules_v0108.matrix_profile(env, needs, act)
            ks = [r.get("score") for r in (calc or {}).get("importance_used") or []]
            props = [p.get("candidate_score") for p in (self.mem.get("stage2/importance") or {}).get("proposals") or []
                     if isinstance(p, dict)]
            summ["importance_distribution"] = {"k_in_calculation": rules_v0108.importance_distribution(ks),
                                               "ai_candidates": rules_v0108.importance_distribution(props)}
        return self._finish(g, attempt, issues, refs, summ)

    def _v0107_g2_fidelity(self, g: str, tr: dict) -> list:
        """0.6.0: a targeted G2 revision (E-1) may change the v0.10.7 records only where the decision reaches: the
        detail record and relation reasons of a DR whose wording or cells were decided, the coverage of the URs of
        decided cells (and of a re-worded DR's URs). Screening records never change in a targeted revision."""
        rec = self.mem.get("human/G2/revision", tr["revision_ref"]["version"])
        base = self.mem.get("stage2/requirements", tr["base_ref"]["version"])
        env = self.mem.get("stage2/requirements")
        decided = rec["revision"]
        cells = {(c["requirement_id"], c["need_id"]) for c in decided.get("relations") or []}
        worded = {r["requirement_id"] for r in decided.get("requirements") or []}
        drs = {c[0] for c in cells} | worded
        by_dr = {r.get("requirement_id"): r for r in base.get("requirements") or []}
        urs = {c[1] for c in cells} | {u for rid in worded for u in (by_dr.get(rid) or {}).get("linked_need_ids") or []}
        notes_allowed = cells | {(x.get("requirement_id"), x.get("need_id")) for src in (base, env)
                                 for x in src.get("relation_notes") or [] if isinstance(x, dict)
                                 and x.get("requirement_id") in worded}
        stamps = ("pair_id", "screen_rule_version", "screened_at")

        def plain(rows):
            return [{k: v for k, v in r.items() if k not in stamps} for r in rows or [] if isinstance(r, dict)]

        changed = rules_v0107.unchanged_outside(base.get("dr_details"), env.get("dr_details"),
                                                lambda x: x.get("requirement_id"), drs)
        changed += rules_v0107.unchanged_outside(base.get("relation_notes"), env.get("relation_notes"),
                                                 lambda x: (x.get("requirement_id"), x.get("need_id")), notes_allowed)
        changed += rules_v0107.unchanged_outside(base.get("coverage"), env.get("coverage"),
                                                 lambda x: x.get("need_id"), urs)
        neg_b = {}
        for x in base.get("negative_impacts") or []:
            if isinstance(x, dict):
                neg_b.setdefault(x.get("requirement_id"), []).append(x)
        neg_n = {}
        for x in env.get("negative_impacts") or []:
            if isinstance(x, dict):
                neg_n.setdefault(x.get("requirement_id"), []).append(x)
        changed += [f"negative_impacts:{k}" for k in sorted(set(neg_b) | set(neg_n), key=str)
                    if k not in drs and neg_b.get(k) != neg_n.get(k)]
        if plain(base.get("roof_screening")) != plain(env.get("roof_screening")):
            changed.append("roof_screening")
        if not changed:
            return []
        return [make_issue(g, "ADJUDICATION_FIDELITY_V0107", "return", "stage2/requirements",
                           "the targeted revision changed v0.10.7 records the decision does not reach: "
                           f"{[str(c) for c in changed[:10]]}", content=[str(c) for c in changed])]

    # 0.5.0 (RD-G2IMP-20261113) ---- UR importance k_i: user rating > evidence-bound AI candidate > human review
    def _importance_context(self, needs: dict):
        entry = self.mem.get_entry("stage2/importance")
        payload = entry["payload"] if entry else None
        usable, _ = self.usable_evidence()
        usable_ids = {e["evidence_id"] for e in usable}
        offered = {e for n in needs.values() for e in n.get("evidence_ids") or []}  # what the agent was shown
        user_rated = {r["need_id"] for r in self.mem.get("input/importance_records") or []}
        res = importance.assess(payload, list(needs), needs, usable_ids & offered, user_rated,
                                rules_v0108.is_v0108(self.ctx.config))
        return payload, entry, res

    def _importance_summary(self, needs: dict) -> dict:
        payload, entry, res = self._importance_context(needs)
        states = {}
        for v in res["per_need"].values():
            states[v["state"]] = states.get(v["state"], 0) + 1
        return {"rubric_version": importance.rubric_version_of(payload), "rubric_ratified": False,
                "proposal_ref": {"key": "stage2/importance", "version": entry["version"]} if entry else None,
                "unrated_states": states, "review_policy": self.ctx.config.get(
                    "importance_human_review_policy", importance.DEFAULT_POLICY)}

    def _rating_input_issues(self, g: str, step: int, used: list, expected_ids: list) -> list:
        """Engine 0.31.0: the G2 (step 5) / G3 (step 10) rating-input validation of the independent-participant mean -
        the same function condition A's self-check runs (rating_input.input_problems). Missing approved ratings are
        reported by the waiting state, so only problems of the values that are present become issues here."""
        ctx = self.ctx
        probs = rating_input.input_problems(
            step, used, ctx.config, case_id=ctx.case_id, run_id=ctx.run_id, condition=ctx.condition_id,
            expected_ids=expected_ids, mode=ctx.config.get("evaluation_mode") or "DEVELOPMENT",
            include_missing=False)  # a missing approved rating is the waiting state (USER_CONSENSUS_K_MISSING), not an issue here
        return [make_issue(g, p["code"], "blocked", p["item"], p["message"], waivable=False) for p in probs]

    def _importance_issues(self, g: str, calc: dict, needs: dict) -> list:
        from .. import rules_r3
        if rules_r3.is_r3(self.ctx.config):  # engine 0.16.0 (R3 B4, R09): k only from the users' confirmed consensus
            issues = []
            for nid in calc.get("importance_missing") or []:
                indep = rating_input.is_independent(self.ctx.config)
                issues.append(make_issue(g, "USER_CONSENSUS_K_MISSING", "blocked", nid,
                                         (f"no approved independent-mean k (participants' arithmetic mean) for the "
                                          f"current text of {nid}; the run waits for it (WAITING_USER_RATING) - never an "
                                          "AI candidate or a filled value" if indep else
                                          f"no confirmed user-consensus k for the current text of {nid}; the run waits "
                                          "for it (WAITING_USER_RATING) - never an AI candidate, average or filled value"),
                                         waivable=False))
            if rating_input.is_independent(self.ctx.config):  # engine 0.31.0: G2 rating-input validation (step 5)
                issues += self._rating_input_issues(g, 5, [dict(r, id=r["need_id"]) for r in
                                                           calc.get("importance_used") or []],
                                                    sorted(needs))
                return issues
            for rec in calc.get("importance_used") or []:
                if rec.get("provenance") != "user_consensus":
                    issues.append(make_issue(g, "K_SOURCE_NOT_CONSENSUS", "blocked", rec.get("need_id", "?"),
                                             f"k from {rec.get('provenance')!r}; R3 accepts the users' consensus only",
                                             waivable=False))
            return issues
        issues = []
        g_policy = importance.policy_problem(self.ctx.config)
        if g_policy:
            issues.append(make_issue(g, "IMPORTANCE_POLICY_NOT_APPROVED", "blocked", "config", g_policy))
        payload, entry, res = self._importance_context(needs)
        for nid in res["duplicate_need_ids"]:
            issues.append(make_issue(g, "DUPLICATE_ID", "return", nid, f"two importance candidates for {nid}"))
        g1_excluded = set((current_approval(self.mem, "G1") or {}).get("excluded_need_ids", []))
        for nid in res["unknown_need_ids"]:
            if nid in g1_excluded:  # the UR was removed at G1 after the proposal was made; its candidate is just unused
                issues.append(make_issue(g, "IMPORTANCE_CANDIDATE_FOR_REMOVED_UR_IGNORED", "info", nid,
                                         f"{nid} was removed at G1; its importance candidate is ignored"))
            else:
                issues.append(make_issue(g, "IMPORTANCE_UNKNOWN_NEED", "return", nid,
                                         f"importance candidate for {nid}, which is not an approved UR"))
        for nid in res["ignored_user_rated"]:
            issues.append(make_issue(g, "IMPORTANCE_AI_IGNORED_USER_RATING", "info", nid,
                                     f"the research team already rated {nid}; the AI candidate is ignored and the "
                                     "user rating is kept"))
        mode = importance.review_mode(self.ctx.config, self.ctx.condition_id)
        for nid in calc.get("importance_missing") or []:
            v = res["per_need"].get(nid)
            if res["legacy"] or v is None:
                issues.append(make_issue(g, "IMPORTANCE_MISSING", "blocked", nid,
                                         f"no recorded 1–5 importance for {nid} and no AI candidate was produced; "
                                         "k_i is never generated", requires_input="importance_records"))
                continue
            p, state = v["proposal"], v["state"]
            if state in ("absent", "invalid"):
                why = "no importance candidate for this UR" if state == "absent" else "; ".join(v["problems"])
                issues.append(make_issue(g, "IMPORTANCE_PROPOSAL_INVALID", "return", nid,
                                         f"importance candidate for {nid} unusable: {why}", content=p))
                continue
            brief = (f"AI candidate {p.get('candidate_score')} (source ai_estimate, rubric "
                     f"{importance.rubric_version_of(payload)}, unratified): {(p.get('rationale') or '').strip()[:240]}")
            code = {"valid": "IMPORTANCE_AI_CANDIDATE_REVIEW", "flagged": "IMPORTANCE_AI_NEEDS_REVIEW",
                    "abstain": "IMPORTANCE_AI_ABSTAIN"}[state]
            if state == "abstain":
                brief = f"the AI abstained ({(p.get('rationale') or p.get('uncertainty_note') or 'insufficient evidence')[:240]})"
            elif state == "valid" and mode != "human":  # cannot happen: qualified candidates are already k_i
                continue
            issues.append(make_issue(g, code, "blocked", nid, f"{nid}: {brief}. A person accepts the candidate or enters "
                                     "a score (importance_review); nothing is filled automatically.",
                                     content=p, requires_input="importance_review",
                                     evidence_ids=p.get("evidence_ids") or []))
        return issues

    # ----------------------------------------------------------------- G3
    def check_g3(self, attempt: int) -> dict:
        g = "G3"
        issues = []
        env = self.mem.get("stage3/soc")
        calc = self.mem.get("stage3/soc_calc")
        ap2 = current_approval(self.mem, "G2")
        refs = {"soc": self._ref("stage3/soc"), "soc_calc": self._ref("stage3/soc_calc"),
                "approved_G2": self._ref("approved/G2")}
        if ap2 and self.mem.latest_version("stage2/requirements") != ap2["requirements_ref"]["version"]:
            issues.append(make_issue(g, "UPSTREAM_CHANGED_AFTER_GATE", "blocked", "stage2/requirements",
                                     "DRs changed after G2 approval; must return through G2"))
        if env is None:
            issues.append(make_issue(g, "NO_STAGE_OUTPUT", "return", "stage3/soc", "SOC output missing"))
            return self._finish(g, attempt, issues, refs)
        indep = rating_input.is_independent(self.ctx.config)
        for e in (handoff.validate("stage3/soc", env, agg=indep) + list(env.get("format_errors") or [])):
            issues.append(make_issue(g, "SCHEMA_INVALID", "return", "stage3/soc", e))
        issues += self._invalid_output_issues(g, "stage3/soc", env)
        reqs, _ = approved_requirements(self.mem)
        active = [r["requirement_id"] for r in reqs]
        from .. import r3_idstab  # engine 0.44.0 (IDS1): the DR - SOC trace (an assessment of a DR that is not approved)
        if r3_idstab.enabled(self.ctx.config):
            for code, sev, subj, msg, waiv, content, eids in r3_idstab.soc_findings(env, set(active)):
                issues.append(make_issue(g, code, sev, subj, msg, waivable=waiv, content=content, evidence_ids=eids))
        if indep:  # engine 0.31.0: G3 rating-input validation (step 10), same function as A's self-check
            from .. import consensus
            soc_excl = set((self.mem.get("workflow/exclusions") or {}).get("G3") or [])
            act3 = [r for r in reqs if r["requirement_id"] not in soc_excl]
            issues += self._rating_input_issues(
                g, 10, consensus.soc_used_records(self.mem, approved_needs(self.mem), act3),
                [r["requirement_id"] for r in act3])
        g2_excluded = set((ap2 or {}).get("excluded_requirement_ids", []))
        reviews = soc_review.reviews_for(self.mem, refs["soc"])  # P1 (0.4.4): bound to this SOC version
        excluded = self._exclusions(g)
        # RD-G3EXCL-20261113: a G3 exclusion is carried into G2 (the engine re-checks G2 without the DR), so a DR that
        # is excluded here and no longer active needs no issue. The guard remains only for a DR that is still in the
        # approved G2 set (e.g. a run recorded before 0.5.1): M/P need SOC for every active DR, so it never passes silently.
        for rid in sorted(excluded & set(active)):
            issues.append(make_issue(g, "SOC_EXCLUDED_REQUIRES_G2_REVISION", "escalate", rid,
                                     f"{rid} explicitly not SOC-evaluated but still in the approved G2 DR set; M/P need SOC "
                                     "for every active DR, so G2 must be re-checked without it. See OD-4."))
        policy = self.ctx.config.get("soc_human_approval_policy", "all_candidates")
        from .. import rules_r3
        _r3 = rules_r3.is_r3(self.ctx.config)
        if policy == "flagged_only" and not self.ctx.config.get("soc_human_approval_policy_decision_id"):
            issues.append(make_issue(g, "SOC_APPROVAL_POLICY_NOT_APPROVED", "blocked", "config",
                                     "flagged_only SOC review needs a recorded researcher decision (DECISION_REGISTER #3)"))
        by_id = {}
        for a in env.get("assessments", []):
            rid = a.get("requirement_id", "?")
            if rid in by_id:
                issues.append(make_issue(g, "DUPLICATE_ID", "return", rid, "two SOC assessments for one DR"))
            by_id[rid] = a
            if rid not in active:
                if rid in g2_excluded:
                    issues.append(make_issue(g, "SOC_FOR_EXCLUDED_DR_IGNORED", "info", rid,
                                             "assessment for a DR excluded at G2 (or at G3, carried into G2) is ignored"))
                else:
                    issues.append(make_issue(g, "SOC_UNKNOWN_REQUIREMENT", "return", rid, "not an active approved DR"))
                continue
            if rid in excluded:
                continue  # excluded by a person at G3: its ratings are not checked (the guard above reports it)
            if a.get("case_id") != self.ctx.case_id:
                issues.append(make_issue(g, "CASE_MISMATCH", "return", rid, f"case_id {a.get('case_id')}"))
            ratings = a.get("ratings") or {}
            # P1 (0.4.4): human-reviewed ratings for this SOC version laid over the candidates;
            # without any review for this DR everything below is exactly as before (same issue IDs)
            rdims = soc_review.reviewed_dims(reviews, rid)
            eff = soc_review.overlay([a], reviews)[0][0]
            eff_ratings, eff_status = eff["ratings"], eff.get("status")
            content = a if not rdims else {"assessment": a, "human_review": {
                d: reviews[(rid, d)][0] for d in sorted(rdims)}}
            if rid not in excluded and rdims == set(scoring.SOC_DIMS):
                issues.append(make_issue(g, "SOC_HUMAN_REVIEWED", "info", rid,
                                         f"every dimension rated by human review: {eff_ratings}", content=content))
            else:
                soc_issues = []
                if any(eff_ratings.get(d) is None for d in scoring.SOC_DIMS) and eff_status != "abstain":
                    soc_issues.append(make_issue(g, "SOC_RATING_MISSING", "escalate", rid,
                                                 "a dimension is null; never filled with 1, 0 or 4", content=content))
                soc_issues += self._status_issues(g, rid, eff_status, content, "soc")
                flagged = a.get("status") in ("needs_review", "abstain")
                pending = [d for d in scoring.SOC_DIMS if d not in rdims]
                if rid not in excluded and eff_status == "human_reviewed":
                    soc_issues.append(make_issue(g, "SOC_CANDIDATE_APPROVAL", "escalate", rid,
                                                 f"missing ratings supplied by human review; candidate ratings for "
                                                 f"{pending} still need reviewer approval", waivable=True,
                                                 content=content, evidence_ids=a.get("evidence_ids") or []))
                elif rid not in excluded and (policy == "all_candidates" or flagged) and a.get("status") == "proposed" \
                        and not _r3:  # engine 0.16.0: R3 ratings are the users' consensus, not candidates to approve
                    soc_issues.append(make_issue(g, "SOC_CANDIDATE_APPROVAL", "escalate", rid,
                                                 f"candidate ratings {eff_ratings} need reviewer approval "
                                                 f"(policy {policy}; D3 pending)", waivable=True, content=content,
                                                 evidence_ids=a.get("evidence_ids") or []))
                for i in soc_issues:  # answerable with a human SOC rating review (provide_input)
                    i["requires_input"] = "soc_rating_review"
                issues += soc_issues
            issues += self._evidence_issues(g, rid, a.get("evidence_ids") or [], a)
        for rid in active:
            if rid not in by_id and rid not in excluded:
                issues.append(make_issue(g, "SOC_MISSING_FOR_DR", "return", rid, "no SOC assessment"))
        # 0.5.2 (round-1 review): SOC evidence must lie on the DR's evidence chain (severity from the run config)
        checked = set(active) - excluded
        for f in trace_checks.soc_findings(approved_needs(self.mem), [r for r in reqs if r["requirement_id"] in checked],
                                           [a for rid, a in by_id.items() if rid in checked]):
            issues.append(make_issue(g, f["code"], trace_checks.severity_for(self.ctx.config, f["code"]),
                                     f["subject"], f["message"], waivable=True, content=f,
                                     evidence_ids=f["evidence_ids"]))
        for c in env.get("conflicts", []):
            issues.append(make_issue(g, "AGENT_REPORTED_CONFLICT", "escalate", "soc_evaluator", c,
                                     waivable=True, content=c))
        if csi.is_csi(self.ctx.config):  # CSI-0.1 P0-3 / P0-4 / P1-7
            issues = self._csi_g3(g, env, issues, checked)
        if rules_v0108.is_v0108(self.ctx.config):  # 0.10.0: SOC evidence, simulation and consistency rules
            for code, sev, subj, msg, waiv, content, eids in rules_v0108.g3_findings(
                    env, checked, reqs, approved_needs(self.mem), reviews, self._simulation_permitted()):
                issues.append(make_issue(g, code, sev, subj, msg, waivable=waiv, content=content, evidence_ids=eids))
        elif any(rules_v0108.is_simulated_record(r) for r, _ in reviews.values()) and not self._simulation_permitted():
            # every rule version: a simulated value can never pass G3 of a formal (non-sandbox) run
            issues.append(make_issue(g, "SOC_SIMULATED_VALUE", "blocked", "soc_rating_review",
                                     "a SIMULATED SOC value is laid over the candidates of a run that is not a pilot "
                                     "sandbox; simulated values never enter a formal G3 / G4 calculation"))
        from .. import evaluation_mode, participant_ratings
        if evaluation_mode.participant_ratings_required(self.ctx.config, self.ctx.sandbox is not None):
            # engine 0.11.0 (v0.10.9-dev): FORMAL - S comes from participant ratings; never waivable, never imputed
            for code, sev, subj, msg, waiv in participant_ratings.g3_findings(self.mem, sorted(checked)):
                issues.append(make_issue(g, code, sev, subj, msg, waivable=waiv))
        w = latest_weight_approval(self.mem, "soc_weights")
        if w is None:
            issues.append(make_issue(g, "SOC_WEIGHTS_NOT_APPROVED", "blocked", "soc_weights",
                                     "SOC weights need a recorded case-specific approval",
                                     requires_input="soc_weights_approval"))
        else:
            try:
                scoring.validate_weights(w["weights"], scoring.SOC_DIMS)
            except ValueError as exc:
                issues.append(make_issue(g, "SOC_WEIGHTS_INVALID", "blocked", "soc_weights", str(exc),
                                         requires_input="soc_weights_approval"))
        if calc is None or calc.get("soc_ref") != refs["soc"]:
            issues.append(make_issue(g, "CALC_STALE", "blocked", "stage3/soc_calc",
                                     "SOC calculation missing or not computed from the current SOC version"))
        elif calc["status"] == "calc_error":
            issues.append(make_issue(g, "CALC_ERROR", "blocked", "soc_calc", calc["error"]))
        return self._finish(g, attempt, issues, refs,
                            {"active_requirement_ids": active, "policy": policy,
                             "calc_status": calc.get("status") if calc else None})

    # ----------------------------------------------------------------- G4
    def check_g4(self, attempt: int, prioritizer_result: dict) -> dict:
        g = "G4"
        issues = []
        refs = {"prioritization": self._ref("stage4/prioritization"),
                "final_selection": self._ref("stage4/final_selection"),
                "approved_G2": self._ref("approved/G2"), "approved_G3": self._ref("approved/G3")}
        ab = latest_weight_approval(self.mem, "integration_weights")
        if ab is None:
            issues.append(make_issue(g, "ALPHA_BETA_NOT_APPROVED", "blocked", "integration_weights",
                                     "alpha/beta need a recorded case-specific approval (no default 0.5/0.5)",
                                     requires_input="integration_weights_approval"))
            return self._finish(g, attempt, issues, refs)
        if prioritizer_result.get("status") != "ok":
            issues.append(make_issue(g, "PRIORITIZATION_NOT_COMPUTED", "blocked", "stage4",
                                     str(prioritizer_result.get("status"))))
            return self._finish(g, attempt, issues, refs)
        pri = self.mem.get("stage4/prioritization")
        for e in handoff.validate("stage4/prioritization", pri, r3=rules_r3.is_r3(self.ctx.config)):
            issues.append(make_issue(g, "SCHEMA_INVALID", "blocked", "stage4/prioritization", e))
        ap2, ap3 = current_approval(self.mem, "G2"), current_approval(self.mem, "G3")
        calc2 = self.mem.get(ap2["calc_ref"]["key"], ap2["calc_ref"]["version"])
        calc3 = self.mem.get(ap3["calc_ref"]["key"], ap3["calc_ref"]["version"])
        for row in pri["requirements"]:
            rid = row["requirement_id"]
            if row["qfd_normalized"] != calc2["q"].get(rid) or row["soc_weighted"] != calc3["s"].get(rid):
                issues.append(make_issue(g, "INTEGRITY_MISMATCH", "blocked", rid,
                                         "Q or S differs from the gate-approved values"))
            if row["qfd_only_rank"] != calc2["qfd_only_rank"].get(rid):
                issues.append(make_issue(g, "QFD_RANK_MISMATCH", "blocked", rid, "QFD-only rank differs from G2"))
        if set(r["requirement_id"] for r in pri["requirements"]) != set(calc2["q"]):
            issues.append(make_issue(g, "INTEGRITY_MISMATCH", "blocked", "stage4", "DR set differs from G2"))
        if pri["integration_weights"] != ab["weights"]:
            issues.append(make_issue(g, "INTEGRITY_MISMATCH", "blocked", "integration_weights",
                                     "weights used differ from the approval record"))
        from .. import r3_idstab  # engine 0.44.0 (IDS1, G4): the deterministic Evidence - UR - DR - QFD - SOC - prioritization trace
        if r3_idstab.enabled(self.ctx.config):
            for code, sev, subj, msg, waiv, content, eids in r3_idstab.g4_trace(
                    approved_needs(self.mem), approved_requirements(self.mem)[0], calc2, calc3, pri,
                    {e.get("evidence_id") for e in self.mem.get("input/evidence") or [] if isinstance(e, dict)}):
                # a stage-4 break cannot be regenerated (G4 has no revision budget): it blocks, like an integrity mismatch
                issues.append(make_issue(g, code, "blocked" if sev == "return" else sev, subj, msg, waivable=False,
                                         content=content, evidence_ids=eids))
        tags = self.mem.get(ap2["requirements_ref"]["key"], ap2["requirements_ref"]["version"]).get(
            "mandatory_review_tags", [])
        tags = [t for t in tags if t["requirement_id"] in set(calc2["q"])]
        if rules_r3.is_r3(self.ctx.config):  # engine 0.18.0 (R3 B6, A6): the recorded shared review, not an ack
            from .. import safety_review
            for r in safety_review.states(self.mem, "B1"):
                subj = f"{r['requirement_id']}:{r['category']}"
                if r["status"] == "block":
                    # engine 0.30.0 (O-P3-02): the chain decides, not the last record; a block is lifted only by a
                    # re-review that supersedes it, and a re-review that confirms it keeps the block
                    issues.append(make_issue(g, "R3_SAFETY_REVIEW_BLOCK", "info", subj,
                                             f"the named reviewer {r['reviewer_id']} blocked {subj} (review "
                                             f"{r['review_id']})"
                                             + ("; confirmed by a re-review" if r.get("block_confirmed") else "")
                                             + "; unresolved safety item: marked in the research output (engine 0.36.0), "
                                             "it does not block it; a low rank never removes it; only a re-review that "
                                             "supersedes the block lifts it", content=r))
                elif r["status"] in ("pending", "stale"):
                    issues.append(make_issue(g, "R3_SAFETY_REVIEW_PENDING", "info", subj,
                                             f"{subj} has no current mandatory safety review"
                                             + (f" (the earlier DR text was blocked by review "
                                                f"{r['prior_block_uncleared']['review_id']}: the new review answers that "
                                                "block's reason)" if r.get("prior_block_uncleared") else "")
                                             + "; unresolved safety item: marked in the research output (engine 0.36.0), "
                                             "not a passed review, and it does not block the output",
                                             content=r))
                else:
                    issues.append(make_issue(g, "R3_SAFETY_REVIEW_RECORDED", "info", subj,
                                             f"{subj}: {r['status']} by {r['reviewer_id']} (review {r['review_id']})"
                                             + (f"; block {r['cleared_block']['review_id']} lifted ({r['basis']})"
                                                if r.get("cleared_block") else "")
                                             + (f"; conditions {r['conditions']}" if r.get("conditions") else ""),
                                             content=r))
        else:
            issues.append(make_issue(g, "MANDATORY_REVIEW_ACK", "escalate", "mandatory_review_list",
                                     "confirm the separate safety / privacy / accessibility / regulatory review "
                                     f"(tagged: {[(t['requirement_id'], t['category']) for t in tags] or 'none'}); "
                                     "low rank never removes a mandatory requirement", waivable=True, content=tags))
        decision = self.mem.get("human/method_decision")
        v0107 = ranking_policy.applies(self.ctx.config)  # handbook v0.10.7+ or formal evaluation (RD-RANKING-STAGE-20261122)
        if decision is None:
            if pri.get("final_method") is not None:
                issues.append(make_issue(g, "SYSTEM_SELECTED_METHOD", "blocked", "final_method",
                                         "final_method set without a design-team decision"))
            if v0107:  # 0.6.0 handbook v0.10.7: M primary, P sensitivity; the team approves and records trade-offs
                issues.append(make_issue(g, "METHOD_SELECTION_REQUIRED", "escalate", "final_method",
                                         "all three rankings computed (QFD-only, M, P). Handbook v0.10.7: the "
                                         "multiplicative M (multiplicative_step12) is the primary joint ranking and the "
                                         "weighted additive P the sensitivity analysis. The design team approves the "
                                         "primary M ranking, the weights and the method version and records its design "
                                         "trade-offs (method_decision with method multiplicative_step12)",
                                         requires_input="method_decision"))
            else:
                issues.append(make_issue(g, "METHOD_SELECTION_REQUIRED", "escalate", "final_method",
                                         "all three rankings computed; the design team must select "
                                         "multiplicative_step12 or weighted_additive_step13 with a recorded decision",
                                         requires_input="method_decision"))
        else:
            if v0107 and decision.get("method") != rules_v0107.PRIMARY_METHOD:
                issues.append(make_issue(g, "METHOD_NOT_PRIMARY_V0107", "blocked", "method_decision",
                                         "ranking policy RD-RANKING-STAGE-20261122 (handbook v0.10.7+ / formal evaluation): "
                                         "the recorded decision must approve the primary and final multiplicative M "
                                         "ranking (multiplicative_step12); P stays the supplementary sensitivity analysis "
                                         "and QFD-only the comparison ranking",
                                         requires_input="method_decision"))
            errs = validate_named("method_selection_decision", decision)
            if errs:
                issues.append(make_issue(g, "METHOD_DECISION_INVALID", "blocked", "method_decision", "; ".join(errs),
                                         requires_input="method_decision"))
            if decision.get("method_version") not in (METHOD_VERSION, FORMULA_VERSION):
                issues.append(make_issue(g, "METHOD_VERSION_MISMATCH", "blocked", "method_decision",
                                         f"decision method_version {decision.get('method_version')!r} is not "
                                         f"{METHOD_VERSION!r} or {FORMULA_VERSION!r}", requires_input="method_decision"))
            w3 = latest_weight_approval(self.mem, "soc_weights")
            if decision.get("integration_weights") != ab["weights"] or \
               (w3 and decision.get("soc_weights") != w3["weights"]):
                issues.append(make_issue(g, "METHOD_DECISION_WEIGHTS_MISMATCH", "blocked", "method_decision",
                                         "decision weights differ from the approved weights used in calculation",
                                         requires_input="method_decision"))
            if pri.get("final_method") != decision.get("method"):
                issues.append(make_issue(g, "SYSTEM_SELECTED_METHOD", "blocked", "final_method",
                                         "final_method does not match the recorded design-team decision"))
            if refs["final_selection"] is None:
                issues.append(make_issue(g, "FINAL_SELECTION_MISSING", "blocked", "stage4/final_selection",
                                         "decision recorded but final ordering not produced"))
        summ = {"method_decision_present": decision is not None}
        if rules_v0108.is_v0108(self.ctx.config):  # 0.10.0: independent verification, robustness, simulation guard
            issues += self._v0108_g4(g, summ)
        return self._finish(g, attempt, issues, refs, summ)

    def _v0108_g4(self, g: str, summ: dict) -> list:
        issues = []
        # a design-team decision made before a dependency change superseded G4 never authorises the new ranking
        dec = self.mem.get_entry("human/method_decision")
        n = self.mem.latest_version("approved/G4") or 0
        inval = [self.mem.get("approved/G4", x) for x in range(1, n + 1)]
        inval = [x for x in inval if x and x.get("superseded") and str(x.get("reason") or "").startswith("dependency changed")]
        from .. import rules_r3  # engine 0.15.0: a pre-registered R3 ranking policy never goes stale (it names no ranking)
        if dec and inval and str(dec.get("created_at") or "") < str(inval[-1].get("superseded_at") or "") and \
                not rules_r3.is_registration_record(self.ctx.config, dec.get("payload")):
            issues.append(make_issue(g, "METHOD_DECISION_STALE", "blocked", "method_decision",
                                     "the recorded design-team decision predates a dependency change that superseded G4 "
                                     f"({inval[-1].get('reason')}); the team re-confirms the method on the recomputed "
                                     "rankings (a historical decision never authorises the modified version)",
                                     requires_input="method_decision", content={"superseded_at": inval[-1].get("superseded_at")}))
        ver = self.mem.get("stage4/calc_verification")
        cur = {"key": "stage4/prioritization", "version": self.mem.latest_version("stage4/prioritization")}
        if ver is None or ver.get("prioritization_ref") != cur:
            issues.append(make_issue(g, "CALC_STALE", "blocked", "stage4/calc_verification",
                                     "the independent verification was not computed for the current prioritization"))
        elif ver["status"] != "verified":
            issues.append(make_issue(g, "CALC_VERIFICATION_MISMATCH", "blocked", "stage4/calc_verification",
                                     f"independent exact recomputation differs: {ver['mismatches'][:5]} "
                                     f"{ver['rank_mismatches'][:5]} {ver.get('notes')}", content=ver))
        if ver is not None:
            summ["calc_verification"] = {k: ver.get(k) for k in ("status", "checked", "ties", "relative_zero")}
        rob = self.mem.get("stage4/robustness")
        if rob is not None:
            for x in rob.get("high_qfd_low_soc") or []:
                issues.append(make_issue(g, "HIGH_QFD_LOW_SOC_FLAG", "info", x["requirement_id"],
                                         f"{x['requirement_id']}: Q rank {x['q_rank']} (top third) but S rank "
                                         f"{x['s_rank']} (bottom third) in this case; M lowers it on purpose. Shown "
                                         "for the design team; no rating or rank changes"))
            summ["robustness"] = {"normalization": [{k: a[k] for k in ("normalization", "kendall_tau_b", "spearman_rho",
                                                                         "max_rank_shift")}
                                                    for a in rob["normalization"]["alternatives"]],
                                  "k_max_shift": rob["k_sensitivity"]["summary"]["max_rank_shift"],
                                  "r_max_shift": rob["r_sensitivity"]["summary"]["max_rank_shift"],
                                  "soc_max_shift": rob["soc_sensitivity"]["summary"]["max_rank_shift"],
                                  "m_vs_p_tau_b": rob["agreement"]["m_vs_p"]["kendall_tau_b"],
                                  "changes_nothing": True}
        from .. import soc_provenance
        sim = soc_provenance.for_view(self.ctx.memory.view("dependency_tracker"))["simulated"]
        if sim:
            issues.append(make_issue(g, "SOC_SIMULATED_VALUE", "info" if self._simulation_permitted() else "blocked",
                                     "soc:simulated", f"S_j of {sorted({r for r, _ in sim})} rests on SIMULATED values: "
                                     + ("DEVELOPMENT mode only, labelled DEVELOPMENT / SIMULATED, never a formal result"
                                        if self._simulation_permitted() else
                                        "a simulated value can never enter a formal G4 calculation"),
                                     content=[f"{r}:{d}" for r, d in sim]))
        return issues
