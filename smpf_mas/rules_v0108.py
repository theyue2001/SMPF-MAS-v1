"""Handbook v0.10.8 rules (researcher instruction 2026-11-21, RD-V0108-20261121). Deterministic checks only.

Opt-in per run: experiment config `handbook_rules: "v0.10.8"`, stored in run.json when the run is created and never
changed during the run. v0.10.8 is a SUPERSET of the v0.10.7 rules (`rules_v0107.is_v0107` is true for a v0.10.8
run, so every v0.10.7 / CSI-0.1 check still applies) with these changes. Runs created with v0.10 or v0.10.7 keep
their behaviour byte for byte (handbook v0.10.7 stays the historical reference).

  G1  every authorised evidence item gets one documented analysis status (evidence_audit: generates a new UR,
      supports an existing UR, context only, out of scope, needs human review) with a reason for every item that
      did not produce a UR; a psychological-support signal that did not reach a UR goes to a person; evidence
      coverage is reported in the gate summary; every UR carries the reason for each of its two classifications and
      an evidence-based justification. The UR<=20 limit is REMOVED (no count limit at all, no minimum either): URs
      are merged only when their core purposes and meanings genuinely overlap.
  G2  importance (k, integers 1-5, the v0.10.7 anchors) is argued from the consequences of the unmet need
      (functional / operational / psychological support), never from mention frequency alone; the full 1-5 scale
      is allowed and the distribution is reported, never forced. Requirement translation chain Evidence -> UR ->
      functional objective -> one principal DR -> observable verification criteria, with user evidence, design
      inference and unverified technical assumptions kept apart. Relation matrix: only 0/1/3/5/7/9 (0 = assessed,
      no positive relation; null = not assessed and never read as 0); every r > 0 states the UR objective, the DR
      mechanism, the evidence and the strength rationale; zero cells whose DR and UR share evidence are put to a
      person (sparse-matrix review, no minimum quota).
  G3  every SOC rating rests on evidence on the DR's chain; a rating without evidence is not a rating (never a
      default 4); simulated values are labelled and can never enter a formal G4; meaningfulness is checked for
      consistent treatment across DRs that rest on the same evidence.
  G4  M = Q x S stays the primary joint ranking, P the sensitivity analysis; robustness and independent verification
      (robustness.py, verify_calc.py) are descriptive and change nothing.
  All cross-gate dependency tracking (dependency.py) treats a historical approval as history only.

Nothing here changes a formula, an anchor, a weight or a human decision, and no numeric quality threshold is set.
"""
from __future__ import annotations

import re

RULES_VERSION = "v0.10.8"
BASE_RULES = "v0.10.7"
DECISION_ID = "RD-V0108-20261121"
STATUS = "implemented_from_researcher_instruction_not_ratified"
SOURCE = ("Researcher instruction of 2026-11-21 (Claude Code session): evidence completeness, requirement-translation "
          "quality, scoring consistency, deterministic calculation and governance reliability (items 1-11)")
UR_POLICY_ID = "UR-NO-LIMIT-v0.10.8"

EVIDENCE_STATUSES = ("generates_new_ur", "supports_existing_ur", "context_only", "out_of_scope", "needs_human_review")
EVIDENCE_STATUS_ZH = {"generates_new_ur": "產生新 UR", "supports_existing_ur": "支持既有 UR", "context_only": "情境資訊",
                      "out_of_scope": "研究範圍外", "needs_human_review": "需人工判斷"}
UR_STATUSES = ("generates_new_ur", "supports_existing_ur")
IMPACT_DIMENSIONS = ("functional", "operational", "psychological_support")
IMPACT_ZH = {"functional": "功能", "operational": "操作／流程", "psychological_support": "心理支持"}
RELATION_VALUES = (0, 1, 3, 5, 7, 9)
TECH_ASSUMPTION_STATUSES = ("unverified", "evidence_supported")
STRONG_LINK = 5  # the relation level from which a link counts as "strong" in the consistency comparison (v0.10.7 anchor 5)

STAGE1_KEYS = ("evidence_audit",)
DR_CHAIN_KEYS = ("functional_objective", "principal_requirement", "verification_criteria", "evidence_basis")
RELATION_NOTE_KEYS = ("ur_objective", "dr_mechanism", "strength_rationale")

ISSUE_CODES = (
    "EVIDENCE_AUDIT_MISSING", "EVIDENCE_AUDIT_INCOMPLETE", "EVIDENCE_AUDIT_INVALID", "EVIDENCE_AUDIT_INCONSISTENT",
    "EVIDENCE_NEEDS_HUMAN_REVIEW", "EVIDENCE_OUT_OF_SCOPE", "EVIDENCE_CONTEXT_ONLY", "EVIDENCE_PSYCH_SIGNAL_NOT_CARRIED",
    "UR_CLASSIFICATION_REASON_MISSING", "UR_JUSTIFICATION_MISSING",
    "DR_CHAIN_INCOMPLETE", "DR_USER_EVIDENCE_MISSING", "DR_USER_EVIDENCE_OFF_CHAIN", "DR_TECHNICAL_ASSUMPTION_UNVERIFIED",
    "DR_TECHNICAL_ASSUMPTION_INVALID", "RELATION_NOTE_INCOMPLETE", "RELATION_VALUE_INVALID", "RELATION_ZERO_REVIEW",
    "SOC_SCORE_WITHOUT_EVIDENCE", "SOC_SIMULATED_VALUE", "SOC_MEANINGFULNESS_INCONSISTENT",
    "CALC_VERIFICATION_MISMATCH", "HIGH_QFD_LOW_SOC_FLAG", "METHOD_DECISION_STALE",
)
# (a k candidate without a consequence is reported through the existing IMPORTANCE_PROPOSAL_INVALID return; a stale
#  gate is reported by the current integrity check IC_GATE_STALE and re-validated by the engine, not by a gate code)

# major G1 / G2 item of each v0.10.8 code (presentation only; rules_v0107.gate_item consults this)
GATE_ITEM = {
    "G1": {"EVIDENCE_AUDIT_MISSING": "G1-01", "EVIDENCE_AUDIT_INCOMPLETE": "G1-01", "EVIDENCE_AUDIT_INVALID": "G1-01",
           "EVIDENCE_AUDIT_INCONSISTENT": "G1-01", "EVIDENCE_NEEDS_HUMAN_REVIEW": "G1-01",
           "EVIDENCE_OUT_OF_SCOPE": "G1-01", "EVIDENCE_CONTEXT_ONLY": "G1-01", "EVIDENCE_PSYCH_SIGNAL_NOT_CARRIED": "G1-01",
           "UR_CLASSIFICATION_REASON_MISSING": "G1-03", "UR_JUSTIFICATION_MISSING": "G1-01"},
    "G2": {"DR_CHAIN_INCOMPLETE": "G2-02", "DR_USER_EVIDENCE_MISSING": "G2-03",
           "DR_USER_EVIDENCE_OFF_CHAIN": "G2-03", "DR_TECHNICAL_ASSUMPTION_UNVERIFIED": "G2-02",
           "DR_TECHNICAL_ASSUMPTION_INVALID": "G2-02", "RELATION_NOTE_INCOMPLETE": "G2-03",
           "RELATION_VALUE_INVALID": "G2-04", "RELATION_ZERO_REVIEW": "G2-04"},
}
# a person can never `accept` these (they are confirmed structural errors, not review questions)
NON_WAIVABLE = frozenset({"SOC_SIMULATED_VALUE", "SOC_SCORE_WITHOUT_EVIDENCE", "RELATION_VALUE_INVALID",
                          "CALC_VERIFICATION_MISMATCH", "METHOD_DECISION_STALE"})

SIMULATED_PREFIX = "SIMULATED"


def is_v0108(config: dict | None) -> bool:
    return (config or {}).get("handbook_rules") == RULES_VERSION


def _nonempty(x) -> bool:
    return isinstance(x, str) and bool(x.strip())


def _ids(x) -> list:
    return [i for i in x if isinstance(i, str)] if isinstance(x, list) else []


def is_relation_value(v) -> bool:
    """0/1/3/5/7/9 as an integer (a bool is never a strength)."""
    return isinstance(v, int) and not isinstance(v, bool) and v in RELATION_VALUES


# ----------------------------------------------------------------- G1: evidence audit and UR reasoning
def g1_findings(env: dict, active: list, all_need_ids: set, offered: dict, excluded: set = frozenset()) -> list:
    """(code, severity, subject, message, waivable, content, evidence_ids) for the v0.10.8 G1 rules.
    `offered` = evidence_id -> evidence item for every usable (authorised) item the need structurer received;
    `excluded` = URs a person removed at G1 (their audit entries stay as history)."""
    f = []
    audit = env.get("evidence_audit")
    by_need_ev = {n.get("need_id"): set(_ids(n.get("evidence_ids"))) for n in env.get("needs") or []}
    if not isinstance(audit, list) or not audit:
        f.append(("EVIDENCE_AUDIT_MISSING", "return", "evidence_audit",
                  "no evidence_audit: v0.10.8 G1-01 needs one documented analysis status for every authorised evidence "
                  f"item ({len(offered)} offered): {'/'.join(EVIDENCE_STATUSES)}, with need_ids and a reason",
                  False, None, []))
        audit = []
    entries: dict = {}
    for k, a in enumerate(audit):
        if not isinstance(a, dict):
            f.append(("EVIDENCE_AUDIT_INVALID", "return", "evidence_audit", f"evidence_audit[{k}] is not an object",
                      False, a, []))
            continue
        eid = a.get("evidence_id")
        problems = []
        if eid not in offered:
            problems.append(f"{eid!r} is not an authorised evidence item of this packet")
        if eid in entries:
            problems.append("audited twice")
        st = a.get("status")
        if st not in EVIDENCE_STATUSES:
            problems.append(f"status {st!r} not in {EVIDENCE_STATUSES}")
        nids = _ids(a.get("need_ids"))
        unknown = [x for x in nids if x not in all_need_ids]
        if unknown:
            problems.append(f"need_ids {unknown} are not URs of this output")
        if st in UR_STATUSES and not nids:
            problems.append(f"status {st} names no UR")
        if st in ("context_only", "out_of_scope", "needs_human_review") and not _nonempty(a.get("reason")):
            problems.append(f"status {st} needs a reason (why this item produced no UR)")
        if not isinstance(a.get("psychological_support_signal"), bool):
            problems.append("psychological_support_signal must be true or false")
        if problems:
            f.append(("EVIDENCE_AUDIT_INVALID", "return", str(eid), f"evidence audit of {eid}: " + "; ".join(problems),
                      False, a, [eid] if eid in offered else []))
            if eid in offered:
                entries.setdefault(eid, a)
            continue
        entries[eid] = a
    if audit:
        missing = sorted(set(offered) - set(entries))
        if missing:
            f.append(("EVIDENCE_AUDIT_INCOMPLETE", "return", "evidence_audit",
                      f"{len(missing)} of {len(offered)} authorised evidence items have no analysis status: "
                      + ", ".join(missing[:15]) + (" …" if len(missing) > 15 else ""), False, {"missing": missing},
                      []))
    # consistency both ways: a UR's evidence is audited as generating / supporting that UR, and vice versa
    incons = []
    origin: dict = {}
    for eid, a in entries.items():
        if a.get("status") not in EVIDENCE_STATUSES:
            continue
        for nid in _ids(a.get("need_ids")):
            if a["status"] in UR_STATUSES and eid not in by_need_ev.get(nid, set()):
                incons.append(f"{eid} is audited as {a['status']} for {nid}, but {nid} does not cite it")
            if a["status"] == "generates_new_ur":
                origin.setdefault(nid, []).append(eid)
    for n in active:
        nid = n.get("need_id")
        for eid in _ids(n.get("evidence_ids")):
            a = entries.get(eid)
            if eid not in offered or a is None:
                continue  # reported as unknown evidence / incomplete audit elsewhere
            if a.get("status") not in UR_STATUSES or nid not in _ids(a.get("need_ids")):
                incons.append(f"{nid} cites {eid}, but its audit says {a.get('status')} {_ids(a.get('need_ids'))}")
        if audit and not origin.get(nid):
            incons.append(f"{nid} has no evidence audited as generates_new_ur (every UR originates in evidence)")
    if incons:
        f.append(("EVIDENCE_AUDIT_INCONSISTENT", "return", "evidence_audit",
                  "evidence audit and UR evidence disagree (G1-01): " + "; ".join(incons[:12])
                  + (f" … ({len(incons)} in total)" if len(incons) > 12 else ""), False, {"problems": incons}, []))
    for eid, a in sorted(entries.items()):
        st, why = a.get("status"), (a.get("reason") or "").strip()
        psych = a.get("psychological_support_signal") is True
        if st == "needs_human_review":
            f.append(("EVIDENCE_NEEDS_HUMAN_REVIEW", "escalate", eid, f"{eid}: the need structurer could not decide "
                      f"whether this item states a user need: {why} — a person decides (G1-01)", True, a, [eid]))
        elif st == "out_of_scope":
            f.append(("EVIDENCE_OUT_OF_SCOPE", "escalate", eid, f"{eid} judged outside the research scope: {why} — "
                      "a person confirms the scope judgement (no evidence is dropped silently)", True, a, [eid]))
        elif st == "context_only":
            f.append(("EVIDENCE_CONTEXT_ONLY", "info", eid, f"{eid} is context information, no user need: {why}",
                      False, None, [eid]))
        if psych and st in ("context_only", "out_of_scope"):
            f.append(("EVIDENCE_PSYCH_SIGNAL_NOT_CARRIED", "escalate", eid,
                      f"{eid} carries a psychological-support signal but reached no UR ({st}: {why}). Low-frequency "
                      "psychological-support needs are kept: a person confirms that nothing important is lost or "
                      "returns stage 1", True, a, [eid]))
    # UR reasoning: the reason for each classification layer and an evidence-based justification
    details = {d.get("need_id"): d for d in env.get("ur_details") or [] if isinstance(d, dict)}
    for n in active:
        nid = n.get("need_id")
        d = details.get(nid) or {}
        cr = d.get("classification_rationale")
        missing = []
        if not isinstance(cr, dict) or not _nonempty(cr.get("experience_level")):
            missing.append("experience_level reason (visceral / behavioral / reflective)")
        if not isinstance(cr, dict) or not _nonempty(cr.get("design_category")):
            missing.append("design_category reason (form / function / use / emotion)")
        if missing:
            f.append(("UR_CLASSIFICATION_REASON_MISSING", "return", nid, f"{nid} ur_details.classification_rationale "
                      f"lacks the {' and the '.join(missing)} (G1-03: each layer is argued from the cited evidence)",
                      False, d or n, []))
        if not _nonempty(d.get("justification")):
            f.append(("UR_JUSTIFICATION_MISSING", "return", nid, f"{nid} has no ur_details.justification (the "
                      "evidence-based reason this UR is a user need)", False, d or n, []))
    return f


def evidence_coverage(env: dict, offered: dict, active_ids: set, excluded: set = frozenset()) -> dict:
    """Gate-summary record of how the authorised evidence was used (counts per status, effective coverage, and the
    reason for every item that did not produce an active UR). Presentation only."""
    entries = {a.get("evidence_id"): a for a in env.get("evidence_audit") or [] if isinstance(a, dict)}
    counts = {s: 0 for s in EVIDENCE_STATUSES}
    counts["unaudited"] = 0
    not_used, psych = [], []
    cited_active = {e for n in env.get("needs") or [] if n.get("need_id") in active_ids for e in _ids(n.get("evidence_ids"))}
    for eid in sorted(offered):
        a = entries.get(eid)
        st = a.get("status") if a else None
        counts[st if st in EVIDENCE_STATUSES else "unaudited"] += 1
        if a and a.get("psychological_support_signal") is True:
            psych.append({"evidence_id": eid, "status": st, "need_ids": _ids(a.get("need_ids"))})
        if eid not in cited_active:
            gone = [x for x in _ids((a or {}).get("need_ids")) if x in excluded]
            not_used.append({"evidence_id": eid, "status": st or "unaudited",
                             "reason": ((a or {}).get("reason") or "").strip()
                             or (f"its URs {gone} were removed at G1" if gone else "no reason recorded"),
                             "removed_with_urs": gone})
    n = len(offered)
    used = len([e for e in offered if e in cited_active])
    # ENG-RC-PSYCH (R2 root cause, proposal P3, presentation only): psychological-support items whose every active
    # UR has no emotion category (primary or secondary). The deterministic check above counts such an item as
    # carried; the semantic QC did not (B1 UR24 / UR30). No issue, no threshold: the researcher decides the standard.
    cat = {n_.get("need_id"): n_ for n_ in env.get("needs") or [] if isinstance(n_, dict)}
    functional_only = []
    for it in psych:
        urs = [u for u in it["need_ids"] if u in active_ids and u in cat]
        if it["status"] in UR_STATUSES and urs and not any(
                cat[u].get("design_category") == "emotion" or "emotion" in (cat[u].get("secondary_categories") or [])
                for u in urs):
            functional_only.append({"evidence_id": it["evidence_id"], "need_ids": urs})
    return {"rules": RULES_VERSION, "offered": n, "counts": counts, "used_by_active_urs": used,
            "coverage_share": (used / n) if n else None, "not_used": not_used, "psychological_support_items": psych,
            "psychological_support_only_in_non_emotion_urs": functional_only,
            "note": "coverage_share is descriptive (items cited by an active UR / authorised items); no threshold"}


# ----------------------------------------------------------------- G2: importance from consequences
def importance_problems(p: dict) -> list:
    """v0.10.8 additions to importance.proposal_problems for one k candidate."""
    if p.get("candidate_score") is None or p.get("status") == "abstain":
        return []
    out = []
    uc = p.get("unmet_consequences")
    if not isinstance(uc, dict) or set(uc) != set(IMPACT_DIMENSIONS):
        out.append(f"unmet_consequences must have exactly {list(IMPACT_DIMENSIONS)} (text or null each)")
    elif not any(_nonempty(uc.get(d)) for d in IMPACT_DIMENSIONS):
        out.append("unmet_consequences names no functional, operational or psychological-support consequence of the "
                   "unmet need: k is argued from what happens when the need is not met, never from frequency alone")
    return out


def importance_distribution(scores) -> dict:
    """Counts per level 1-5 (descriptive; ratings are never re-distributed)."""
    out = {str(k): 0 for k in range(1, 6)}
    for s in scores:
        if isinstance(s, int) and not isinstance(s, bool) and 1 <= s <= 5:
            out[str(s)] += 1
    return {"counts": out, "levels_used": sorted(int(k) for k, v in out.items() if v),
            "note": "descriptive only: v0.10.8 forbids spreading ratings artificially over the five levels"}


# ----------------------------------------------------------------- G2: translation chain and relation matrix
def _cells(reqs: dict, need_ids: set) -> dict:
    out = {}
    for rid, r in reqs.items():
        for rel in r.get("relations") or []:
            if rel.get("need_id") in need_ids:
                out[(rid, rel.get("need_id"))] = rel.get("strength")
    return out


def g2_findings(env: dict, needs: dict, active_ids: set, excluded: set) -> list:
    """(code, severity, subject, message, waivable, content, evidence_ids) for the v0.10.8 G2 rules."""
    f = []
    reqs = {r.get("requirement_id"): r for r in env.get("requirements") or [] if r.get("requirement_id") in active_ids}
    cells = _cells(reqs, set(needs))
    # relation values: only 0/1/3/5/7/9; null = not assessed (reported by RELATION_NOT_EVALUATED, never read as 0)
    for (rid, nid), s in sorted(cells.items()):
        if s is not None and not is_relation_value(s):
            f.append(("RELATION_VALUE_INVALID", "return", f"{rid}|{nid}", f"{rid}|{nid} strength {s!r} is not one of "
                      f"{list(RELATION_VALUES)} (or null for not assessed)", False, {"strength": s}, []))
    pos = {k: s for k, s in cells.items() if is_relation_value(s) and s > 0}
    linked: dict = {}
    for (rid, nid) in pos:
        linked.setdefault(rid, set()).add(nid)
    # translation chain per DR
    details = {d.get("requirement_id"): d for d in env.get("dr_details") or [] if isinstance(d, dict)}
    for rid, r in sorted(reqs.items()):
        d = details.get(rid)
        if d is None:
            continue  # DR_DETAIL_MISSING (v0.10.7) already returns it
        missing = [k for k in ("functional_objective", "principal_requirement") if not _nonempty(d.get(k))]
        crit = d.get("verification_criteria")
        if not isinstance(crit, list) or not [c for c in crit if _nonempty(c)]:
            missing.append("verification_criteria (observable criteria)")
        basis = d.get("evidence_basis")
        if not isinstance(basis, dict):
            missing.append("evidence_basis")
        if missing:
            f.append(("DR_CHAIN_INCOMPLETE", "return", rid, f"{rid}: the Evidence -> UR -> functional objective -> DR -> "
                      f"verification chain lacks {missing}", False, d, []))
        if not isinstance(basis, dict):
            continue
        chain = set()
        for nid in linked.get(rid, set()):
            chain |= set(_ids(needs[nid].get("evidence_ids")))
        user_ev = _ids(basis.get("user_evidence_ids"))
        if not user_ev:
            f.append(("DR_USER_EVIDENCE_MISSING", "escalate", rid, f"{rid} names no user evidence: it rests on design "
                      f"inference only ({(basis.get('design_inference') or '(none stated)').strip()[:200]}). A person "
                      "decides whether a design solution without user evidence stays (G2-03)", True, basis, []))
        off = sorted(set(user_ev) - chain)
        if off:
            f.append(("DR_USER_EVIDENCE_OFF_CHAIN", "return", rid, f"{rid}: user_evidence_ids {off} are not evidence of "
                      f"the URs it addresses ({sorted(linked.get(rid, set()))}); the source-to-requirement chain must "
                      "hold", False, basis, off))
        for i, t in enumerate(basis.get("technical_assumptions") or [], 1):
            if not isinstance(t, dict) or not _nonempty(t.get("assumption")) \
                    or t.get("status") not in TECH_ASSUMPTION_STATUSES:
                f.append(("DR_TECHNICAL_ASSUMPTION_INVALID", "return", rid, f"{rid} technical assumption #{i} needs "
                          f"`assumption` and `status` in {TECH_ASSUMPTION_STATUSES}", False, t, []))
                continue
            if t["status"] == "evidence_supported" and not _ids(t.get("evidence_ids")):
                f.append(("DR_TECHNICAL_ASSUMPTION_INVALID", "return", rid, f"{rid} technical assumption #{i} is "
                          "marked evidence_supported but cites no evidence", False, t, []))
            elif t["status"] == "unverified":
                f.append(("DR_TECHNICAL_ASSUMPTION_UNVERIFIED", "escalate", rid,
                          f"{rid} relies on an unverified technical assumption: {t['assumption'].strip()[:240]} — not a "
                          "user requirement and not a verified capability; the design team confirms or the DR is "
                          "revised (no unsupported capability is generated)", True, t, _ids(t.get("evidence_ids"))))
    # structured reason for every positive cell
    notes = {(x.get("requirement_id"), x.get("need_id")): x for x in env.get("relation_notes") or [] if isinstance(x, dict)}
    for (rid, nid), s in sorted(pos.items()):
        nt = notes.get((rid, nid))
        if nt is None:
            continue  # RELATION_REASON_MISSING (v0.10.7) returns it
        miss = [k for k in RELATION_NOTE_KEYS if not _nonempty(nt.get(k))]
        if miss:
            f.append(("RELATION_NOTE_INCOMPLETE", "return", f"{rid}|{nid}", f"{rid}|{nid} (r={s}) relation note lacks "
                      f"{miss}: state the UR objective, the DR mechanism and why this strength", False, nt, []))
    # sparse-matrix review: a zero cell whose DR and UR share evidence may hide a direct or indirect relation
    for rid, r in sorted(reqs.items()):
        dr_ev = set(_ids(r.get("evidence_ids"))) | set(_ids(((details.get(rid) or {}).get("evidence_basis") or {})
                                                            .get("user_evidence_ids")))
        hits = []
        for nid, n in sorted(needs.items()):
            if cells.get((rid, nid)) == 0:
                shared = sorted(dr_ev & set(_ids(n.get("evidence_ids"))))
                if shared:
                    hits.append((nid, shared))
        if hits:
            f.append(("RELATION_ZERO_REVIEW", "escalate", rid,
                      f"{rid}: assessed 0 for " + "; ".join(f"{nid} (shared evidence {', '.join(s)})" for nid, s in hits)
                      + ". The DR and these URs rest on the same evidence: confirm each zero (legitimate zeros are "
                        "kept) or return stage 2 for an overlooked direct or indirect relation. No minimum number of "
                        "relations is required", True, {"cells": [h[0] for h in hits]},
                      sorted({e for _, s in hits for e in s})))
    return f


def matrix_profile(env: dict, needs: dict, active_ids: set) -> dict:
    """Descriptive sparsity profile of the main matrix (gate summary / exports). No quota, no threshold."""
    reqs = {r.get("requirement_id"): r for r in env.get("requirements") or [] if r.get("requirement_id") in active_ids}
    cells = _cells(reqs, set(needs))
    total = len(reqs) * len(needs)
    assessed = sum(1 for s in cells.values() if is_relation_value(s))
    nulls = total - assessed
    zero = sum(1 for s in cells.values() if s == 0)
    positive = assessed - zero
    per_dr = {rid: sum(1 for (d, _), s in cells.items() if d == rid and is_relation_value(s) and s > 0) for rid in reqs}
    per_ur = {nid: sum(1 for (_, u), s in cells.items() if u == nid and is_relation_value(s) and s > 0) for nid in needs}
    values = {str(v): sum(1 for s in cells.values() if s == v and is_relation_value(s)) for v in RELATION_VALUES}
    return {"cells": total, "assessed": assessed, "not_assessed_null": nulls, "zero": zero, "positive": positive,
            "density_positive": (positive / total) if total else None, "values": values,
            "drs_with_one_link": sorted(r for r, c in per_dr.items() if c == 1),
            "drs_without_link": sorted(r for r, c in per_dr.items() if c == 0),
            "urs_without_link": sorted(u for u, c in per_ur.items() if c == 0),
            "note": "0 = assessed, no positive relation; null = not assessed (never 0). Descriptive; no minimum quota"}


# ----------------------------------------------------------------- G3: SOC evidence, simulation, consistency
def is_simulated_record(rec: dict | None) -> bool:
    """A human SOC review record that is a simulation (explicit basis, or the 0.9.8 'SIMULATED' rationale label)."""
    if not isinstance(rec, dict):
        return False
    return rec.get("basis") == "simulated" or str(rec.get("rationale") or "").lstrip().upper().startswith(SIMULATED_PREFIX)


def chain_strength(requirements: list, needs: list) -> dict:
    """DR -> {evidence_id: link class}: 'strong' (reached through a linked UR with r >= 5), 'weak' (only through
    r 1-3) or 'own' (cited by the DR itself but reached through no linked UR). A QFD link is a design hypothesis, so the
    class says how the evidence reaches the DR, not that it is user support for SOC."""
    ev = {n.get("need_id"): set(_ids(n.get("evidence_ids"))) for n in needs}
    out = {}
    rank = {"own": 0, "weak": 1, "strong": 2}
    for r in requirements:
        rid = r.get("requirement_id")
        m: dict = {}
        for rel in r.get("relations") or []:
            s = rel.get("strength")
            if not is_relation_value(s) or s == 0:
                continue
            cls = "strong" if s >= STRONG_LINK else "weak"
            for e in ev.get(rel.get("need_id"), set()):
                if rank[cls] > rank.get(m.get(e), -1):
                    m[e] = cls
        for e in _ids(r.get("evidence_ids")):
            m.setdefault(e, "own")
        out[rid] = m
    return out


def _dim_records(env: dict) -> dict:
    out = {}
    for x in env.get("dimension_rationales") or []:
        if isinstance(x, dict):
            out[(x.get("requirement_id"), x.get("dimension"))] = x
    return out


def g3_findings(env: dict, active: set, requirements: list, needs: list, reviews: dict, sandbox: bool,
                dims=("comprehensibility", "manageability", "meaningfulness")) -> list:
    """(code, severity, subject, message, waivable, content, evidence_ids) for the v0.10.8 G3 rules.
    `reviews` = {(rid, dim): (record, version)} human SOC review records bound to this SOC version."""
    f = []
    recs = _dim_records(env)
    by_id = {a.get("requirement_id"): a for a in env.get("assessments") or [] if isinstance(a, dict)}
    for rid in sorted(active):
        a = by_id.get(rid)
        if a is None:
            continue
        for d in dims:
            hit = reviews.get((rid, d))
            if hit is not None:  # a person's rating replaces the candidate for this dimension
                rec = hit[0]
                if is_simulated_record(rec):
                    f.append(("SOC_SIMULATED_VALUE", "info" if sandbox else "blocked", f"{rid}:{d}",
                              f"{rid}.{d} = {rec.get('rating')} is a SIMULATED value (no evidence). "
                              + ("Pilot sandbox only: it is labelled everywhere and never a formal result."
                                 if sandbox else "A simulated value can never enter a formal G3 / G4 calculation."),
                              False, rec, []))
                elif not _ids(rec.get("evidence_ids")) and rec.get("basis") != "system_level_judgment":
                    f.append(("SOC_SCORE_WITHOUT_EVIDENCE", "blocked", f"{rid}:{d}",
                              f"{rid}.{d} = {rec.get('rating')} (human review) cites no evidence and is not marked "
                              "basis system_level_judgment: missing evidence is never replaced by a score", False, rec, []))
                continue
            val = (a.get("ratings") or {}).get(d)
            if val is None:
                continue
            ev = _ids((recs.get((rid, d)) or {}).get("evidence_ids")) or ([] if recs else _ids(a.get("evidence_ids")))
            if not ev:
                f.append(("SOC_SCORE_WITHOUT_EVIDENCE", "return", f"{rid}:{d}",
                          f"{rid}.{d} = {val} cites no evidence (dimension record without evidence IDs). A rating needs "
                          "evidence on the DR's chain; otherwise the dimension is null with an abstain diagnosis — "
                          "never a default value such as 4", False, recs.get((rid, d)) or a, []))
    f += meaningfulness_consistency(env, active, requirements, needs, reviews)
    return f


def meaningfulness_consistency(env: dict, active: set, requirements: list, needs: list, reviews: dict | None = None,
                               dim: str = "meaningfulness") -> list:
    """Same evidence, same treatment: a DR that abstains on meaningfulness while another DR is rated on evidence that
    reaches BOTH DRs through the same link class (own / strong / weak) is an inconsistency for a person to resolve
    (rate both, or abstain on both). Escalated on both DRs; nothing is changed or filled."""
    reviews = reviews or {}
    chain = chain_strength([r for r in requirements if r.get("requirement_id") in active], needs)
    recs = _dim_records(env)
    by_id = {a.get("requirement_id"): a for a in env.get("assessments") or [] if isinstance(a, dict)}
    rated, abstained = {}, []
    for rid in sorted(active):
        a = by_id.get(rid)
        if a is None or (rid, dim) in reviews:
            continue
        val = (a.get("ratings") or {}).get(dim)
        if val is None:
            abstained.append(rid)
        else:
            rated[rid] = (val, set(_ids((recs.get((rid, dim)) or {}).get("evidence_ids"))))
    out = []
    for rid in abstained:
        mine = chain.get(rid, {})
        hits = []
        for other, (val, ev) in sorted(rated.items()):
            same = sorted(e for e in ev if e in mine and chain.get(other, {}).get(e) == mine[e])
            if same:
                hits.append((other, val, same, mine[same[0]]))
        if hits:
            out.append(("SOC_MEANINGFULNESS_INCONSISTENT", "escalate", f"{rid}:{dim}",
                        f"{rid} abstains on {dim}, but " + "; ".join(
                            f"{o} is rated {v} on {', '.join(s)} ({c} link, which also reaches {rid})" for o, v, s, c in hits)
                        + ". Same evidence and link class, different treatment: a person decides whether both are "
                          "rated or both abstain (the abstention is preserved until then)", True,
                        {"abstaining": rid, "rated": [{"requirement_id": o, "rating": v, "evidence_ids": s, "link": c}
                                                      for o, v, s, c in hits]},
                        sorted({e for _, _, s, _ in hits for e in s})))
    return out
