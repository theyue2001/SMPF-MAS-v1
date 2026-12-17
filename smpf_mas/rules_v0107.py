"""Handbook v0.10.7 rules (researcher handbook 2026-11-17: "SMPF–MAS 八類完整內容手冊 v0.10.7 G1G2精簡與G4匯出").

Opt-in per run: experiment config `handbook_rules: "v0.10.7"`. The value is stored in run.json when the run is
created and never changes during the run. A run without it keeps the v0.10 behaviour unchanged (legacy runs and
their tests). Recorded as RD-V0107-20261117 in docs/V0107_RULES_IMPLEMENTATION_20261117.md.

What this module adds (deterministic checks only; the QFD / SOC / M / P formulas, Min–Max and the pinned
calculator are untouched):
  G1-01..04  candidate -> formal UR trace, direct / inferred / insufficient support, UR <= 20
  G2-01      k candidates come from the need structurer after G1 (v0.10.7 candidate anchors, 須試行校準)
  G2-02      DR detail record (core name, objective, trigger, behaviour, verification, primary / secondary URs,
             specification items with a source label), DR <= 25
  G2-03      per-UR coverage (full / partial / unaddressed / uncertain) and a reason + evidence for every r > 0
  G2-04      negative effects kept out of the main matrix; every DR pair lightly screened; flagged pairs deep-reviewed
  G1/G2      issues grouped under the four G1 items and five G2 items in the gate report summary
  G4         multiplicative M is the primary joint ranking, weighted additive P the sensitivity analysis
What it never decides: numeric quality thresholds, the validity of any anchor, or any human decision.
"""
from __future__ import annotations

import re
from itertools import combinations

RULES_VERSION = "v0.10.7"
LEGACY_RULES = "v0.10"
RULES_SOURCE = "SMPF-MAS_八類完整內容手冊_v0.10.7_G1G2精簡與G4匯出.docx (researcher, 2026-11-17)"
DECISION_ID = "RD-V0107-20261117"

UR_LIMIT = 20  # 每案正式 UR≤20（無最低數量）
DR_LIMIT = 25  # 每案正式 DR≤25

SUPPORT_TYPES = ("direct", "inferred", "insufficient")
# engine 0.9.1 (RD-SUBASPECT-20261119): optional ur_details.sub_aspects (Stage 1) and coverage.aspect_coverage
# (Stage 2) so that a UR with parts of different support or coverage is never judged as one block
SUBASPECT_FIELDS = ("aspect_id", "text", "support_type", "evidence_ids")
SUPPORT_RANK = {"direct": 3, "inferred": 2, "insufficient": 1}
CANDIDATE_DISPOSITIONS = ("kept", "merged", "split", "not_carried")
# engine 0.43.0: the R3 rules (R02 / R03, r3_audit.CANDIDATE_DISPOSITIONS_R3) add `out_of_scope` (a price-only wish or another
# statement outside the research goal is recorded with its reason and forms no UR); the packet, the schema and the prompts
# of an R3 run already allow it, so the candidate check of an R3 run has to accept it too
CANDIDATE_DISPOSITIONS_R3 = CANDIDATE_DISPOSITIONS + ("out_of_scope",)
COVERAGE_STATUSES = ("full", "partial", "unaddressed", "uncertain")
SPEC_SOURCES = ("user_statement", "design_derivation", "design_team_decision", "external_standard")
SPEC_STATUSES = ("candidate", "approved")
ROOF_SCREEN_VALUES = ("no_flag", "synergy", "conflict", "dependency", "uncertain", "high_risk")
ROOF_SCREEN_RULE_VERSION = "ROOF-SCREEN-v0.10.7-candidate-0.1"
PRIMARY_METHOD = "multiplicative_step12"
SENSITIVITY_METHOD = "weighted_additive_step13"

# G2-01 k anchors: v0.10.7 候選解釋（須試行校準）. Candidate guidance only; never presented as validated.
K_ANCHORS_VERSION = "UR-K-ANCHORS-v0.10.7-CANDIDATE"
K_RUBRIC = {
    "version": K_ANCHORS_VERSION,
    "ratified": False,
    "status_note": "v0.10.7 candidate anchors (須試行校準); not validated; no numeric threshold is calibrated",
    "scale": "integer 1–5; judged by the impact on the core task, process obstacles and psychological-support needs "
             "when the UR is NOT met; mention frequency is supporting evidence only and is never converted directly",
    "anchors": {
        "1": "次要偏好；缺少時幾乎不影響核心任務 (minor preference; its absence hardly affects the core task)",
        "2": "附加改善；造成局部不便但可因應 (added improvement; local inconvenience the user can cope with)",
        "3": "實質需求；明顯影響效率、流程或心理感受 (substantive need; clearly affects efficiency, process or feelings)",
        "4": "高重要度；反覆造成主要任務困難或壓力 (high importance; repeatedly makes the main task hard or stressful)",
        "5": "關鍵需求；主要任務可能停滯或難以完成 (critical need; the main task may stall or be hard to complete)",
    },
    "rules": ["merged or split URs are re-assessed from their own evidence: never the maximum, mean or sum of the "
              "former candidates' values",
              "frequency of mention supports a judgement but is never converted into k",
              "abstain when the evidence does not show what happens when the need is not met"],
    "abstain_when": ["the evidence does not show how much this need matters to the user",
                     "the only evidence is praise or satisfaction with how current products perform, with no statement of what happens when the need is not met",
                     "the evidence for this UR conflicts about its importance",
                     "only researcher inference (no user-side evidence) supports the UR"],
    "do_not": ["infer importance from the UR's category or experience level", "treat an unrated UR as 0",
               "invent evidence, quotes or participant statements", "overwrite a user-supplied rating"],
}

# every issue code the v0.10.7 checks emit (the authority table must name each one; tests assert it)
ISSUE_CODES = (
    "UR_LIMIT_EXCEEDED", "UR_LIMIT_REVIEW_REQUIRED", "UR_LIMIT_TRIAL_REVIEWED", "UR_LIMIT_PILOT_EXCEPTION",
    "UR_LIMIT_PILOT_REVIEW_STALE", "UR_DETAIL_DUPLICATE", "UR_DETAIL_UNKNOWN", "UR_DETAIL_MISSING", "UR_SUPPORT_INSUFFICIENT",
    "UR_SUPPORT_INFERRED", "CANDIDATE_TRACE_MISSING", "CANDIDATE_TRACE_INVALID", "CANDIDATE_NOT_CARRIED",
    "CANDIDATE_TRACE_INCOMPLETE", "INTEGRATION_RATIONALE_MISSING", "CANDIDATE_EVIDENCE_DROPPED",
    "DR_LIMIT_EXCEEDED", "DR_DETAIL_DUPLICATE", "DR_DETAIL_UNKNOWN", "DR_DETAIL_MISSING", "DR_DETAIL_INCOMPLETE",
    "DR_DETAIL_CORE_NAME_MULTILINE", "DR_UR_ROLE_MISMATCH", "SPEC_ITEM_APPROVAL_CLAIMED", "SPEC_ITEM_SOURCE_UNSUPPORTED",
    "RELATION_REASON_MISSING", "RELATION_EVIDENCE_OFF_CHAIN", "COVERAGE_DUPLICATE", "COVERAGE_UNKNOWN_NEED",
    "COVERAGE_MISSING", "COVERAGE_LINK_MISMATCH", "COVERAGE_GAP_AFTER_EXCLUSION", "COVERAGE_GAP",
    "UR_SUBASPECT_INVALID", "COVERAGE_ASPECT_MISSING", "COVERAGE_ASPECT_INCONSISTENT", "COVERAGE_ASPECT_GAP",
    "NEGATIVE_IMPACT_UNKNOWN_DR", "NEGATIVE_IMPACT_REVIEW", "NEGATIVE_IN_MAIN_MATRIX", "ROOF_SCREENING_INVALID",
    "ROOF_SCREENING_UNKNOWN_PAIR", "ROOF_SCREENING_DUPLICATE", "ROOF_SCREENING_INCOMPLETE", "ROOF_DEEP_REVIEW_MISSING",
    "ROOF_HIGH_RISK",
)

GATE_ITEMS = {
    "G1": [("G1-01", "證據與需求完整性"), ("G1-02", "需求整合合理性"), ("G1-03", "雙層分類正確性"),
           ("G1-04", "數量與例外處理")],
    "G2": [("G2-01", "UR 重要度 k"), ("G2-02", "DR 轉譯品質"), ("G2-03", "需求覆蓋與證據一致性"),
           ("G2-04", "QFD 關係／屋頂／計算"), ("G2-05", "爭議處理與放行")],
}

_SEMANTIC_ITEM = {
    "G1": {"EVIDENCE_DOES_NOT_SUPPORT": "G1-01", "RESEARCHER_INFERENCE_AS_USER_VOICE": "G1-01",
           "UNSUPPORTED_NEED": "G1-01", "COMPOUND_NEED": "G1-02", "DUPLICATE_MEANING": "G1-02",
           "SOLUTION_AS_NEED": "G1-02", "CLASSIFICATION_DOUBT": "G1-03"},
    "G2": {"EVIDENCE_DOES_NOT_SUPPORT": "G2-03", "RESEARCHER_INFERENCE_AS_USER_VOICE": "G2-03",
           "UNSUPPORTED_NEED": "G2-03", "VAGUE_REQUIREMENT": "G2-02", "COMPOUND_NEED": "G2-02",
           "DUPLICATE_MEANING": "G2-02", "SOLUTION_AS_NEED": "G2-02", "RELATION_DOUBT": "G2-04"},
}
_EXACT_ITEM = {
    "G1": {"INFERENCE_ONLY_SUPPORT": "G1-01", "UR_SUPPORT_INSUFFICIENT": "G1-01", "UR_SUPPORT_INFERRED": "G1-01",
           "CANDIDATE_NOT_CARRIED": "G1-01", "NO_NEEDS": "G1-01", "UR_DETAIL_MISSING": "G1-01",
           "UR_DETAIL_UNKNOWN": "G1-01", "UR_DETAIL_DUPLICATE": "G1-01", "UR_SUBASPECT_INVALID": "G1-01",
           "DEDUP_REVIEW_NOT_DOCUMENTED": "G1-02", "DUPLICATE_NEED_TEXT": "G1-02",
           "CANDIDATE_TRACE_MISSING": "G1-02", "CANDIDATE_TRACE_INCOMPLETE": "G1-02",
           "CANDIDATE_TRACE_INVALID": "G1-02", "CANDIDATE_EVIDENCE_DROPPED": "G1-02",
           "INTEGRATION_RATIONALE_MISSING": "G1-02",
           "CLASSIFICATION_UNSTABLE": "G1-03", "SECONDARY_TAGS_UNSTABLE": "G1-03",
           "CLASSIFICATION_ALTERNATIVES": "G1-03", "SECONDARY_REPEATS_PRIMARY": "G1-03",
           "UR_LIMIT_EXCEEDED": "G1-04", "UR_LIMIT_REVIEW_REQUIRED": "G1-04", "UR_LIMIT_TRIAL_REVIEWED": "G1-04",
           "UR_LIMIT_PILOT_EXCEPTION": "G1-04", "UR_LIMIT_PILOT_REVIEW_STALE": "G1-04"},
    "G2": {"DR_LIMIT_EXCEEDED": "G2-02", "REQUIREMENT_NEEDS_REVIEW": "G2-02", "REQUIREMENT_ABSTAIN": "G2-02",
           "LINK_TO_UNAPPROVED_NEED": "G2-02", "LINK_TO_EXCLUDED_NEED_IGNORED": "G2-02",
           "REQUIREMENT_UNLINKED_AFTER_UR_REMOVAL": "G2-02", "MANDATORY_TAG_UNKNOWN_DR": "G2-02",
           "DUPLICATE_ID": "G2-02", "CASE_MISMATCH": "G2-02", "AGENT_SELF_APPROVAL": "G2-02",
           "LINK_STRENGTH_MISMATCH": "G2-04", "DUPLICATE_RELATION": "G2-04", "MINMAX_UNDEFINED": "G2-04",
           "ACTIVE_SET_MISMATCH": "G2-04", "NO_ACTIVE_REQUIREMENTS": "G2-04", "EXCLUDED_BY_HUMAN": "G2-04"},
}
_PREFIX_ITEM = {
    "G1": [("EVIDENCE_", "G1-01"), ("CONTEXT_ANALYSIS_", "G1-01"), ("CLASSIFICATION_", "G1-03")],
    "G2": [("IMPORTANCE_", "G2-01"), ("DR_DETAIL_", "G2-02"), ("DR_UR_ROLE", "G2-02"), ("SPEC_ITEM_", "G2-02"),
           ("COVERAGE_", "G2-03"), ("RELATION_REASON", "G2-03"), ("RELATION_EVIDENCE", "G2-03"),
           ("TRACE_", "G2-03"), ("EVIDENCE_", "G2-03"), ("RELATION_", "G2-04"), ("NEGATIVE_", "G2-04"),
           ("ROOF_", "G2-04"), ("CALC_", "G2-04")],
}
_FALLBACK = {"G1": "G1-04", "G2": "G2-05"}


def rules_of(config: dict | None) -> str:
    return (config or {}).get("handbook_rules") or LEGACY_RULES


def is_v0107(config: dict | None) -> bool:
    """True for a handbook v0.10.7 run and for a v0.10.8 run (v0.10.8 is a superset of v0.10.7, RD-V0108-20261121)."""
    return rules_of(config) in (RULES_VERSION, "v0.10.8")


def gate_item(gate: str, code: str) -> str | None:
    """Major G1/G2 item an issue code belongs to (presentation only; never changes a decision)."""
    if gate not in GATE_ITEMS:
        return None
    if code.startswith("SEMANTIC_QC_"):
        return _SEMANTIC_ITEM[gate].get(code[len("SEMANTIC_QC_"):], _FALLBACK[gate])
    from .csi import GATE_ITEM as _CSI_ITEM  # engine 0.8.0: CSI-0.1 codes sit under the existing major items
    if code in _CSI_ITEM.get(gate, {}):
        return _CSI_ITEM[gate][code]
    from .rules_v0108 import GATE_ITEM as _V0108_ITEM  # engine 0.10.0: handbook v0.10.8 codes
    if code in _V0108_ITEM.get(gate, {}):
        return _V0108_ITEM[gate][code]
    if code in _EXACT_ITEM[gate]:
        return _EXACT_ITEM[gate][code]
    for prefix, item in _PREFIX_ITEM[gate]:
        if code.startswith(prefix):
            return item
    return _FALLBACK[gate]


def gate_items_summary(gate: str, issues: list) -> list | None:
    """One line per major item: 'pass' when no open (non-informational, non-waived) issue is left."""
    if gate not in GATE_ITEMS:
        return None
    out = []
    for item_id, title in GATE_ITEMS[gate]:
        mine = [i for i in issues if gate_item(gate, i["code"]) == item_id]
        open_ = [i for i in mine if i.get("resolution") == "open"]
        out.append({"item_id": item_id, "title": title, "status": "open" if open_ else "pass",
                    "open_issues": len(open_), "waived_issues": sum(1 for i in mine if i.get("resolution") == "waived_by_human"),
                    "open_codes": sorted({i["code"] for i in open_})})
    return out


def pair_key(a, b) -> tuple:
    return tuple(sorted([str(a), str(b)]))


def parse_pair(text) -> tuple | None:
    if not isinstance(text, str):
        return None
    a, sep, b = text.replace("roof:", "").partition("~")
    a, b = a.strip(), b.strip()
    if not sep or not a or not b:
        return None
    return pair_key(a, b)


def _nonempty(x) -> bool:
    return isinstance(x, str) and bool(x.strip())


def _ids(x) -> list:
    return [i for i in (x or []) if isinstance(i, str)] if isinstance(x, list) else []


def subaspect_problems(need_id: str, aspects, ur_evidence_ids, ur_support_type=None, extra_fields=()) -> list:
    """Problems of one UR's sub_aspects (engine 0.9.1, RD-SUBASPECT-20261119); [] when they are sound.
    Each part keeps its own evidence (a subset of the UR's) and support type; the UR-level support type must be
    the strongest of its parts, so a direct UR never stands for a part that is only inferred.
    extra_fields (0.27.1, ENG-B13-01): further fields a part may carry in this run (r3_ruleset v2: r3_text_map);
    empty for v0 / v1, so their check and messages are unchanged."""
    if not isinstance(aspects, list) or len(aspects) < 2:
        return ["sub_aspects needs at least two parts (leave it out for a single-aspect UR)"]
    out, seen = [], set()
    ur_ev = set(_ids(ur_evidence_ids))
    for k, a in enumerate(aspects, 1):
        w = f"sub_aspects[{k}]"
        if not isinstance(a, dict):
            out.append(f"{w} must be an object")
            continue
        extra = sorted(set(a) - set(SUBASPECT_FIELDS) - set(extra_fields))
        missing = [x for x in SUBASPECT_FIELDS if x not in a]
        if extra or missing:
            out.append(f"{w} must have exactly {SUBASPECT_FIELDS}"
                       + (f" (optional {tuple(extra_fields)})" if extra_fields else "")
                       + f" (missing {missing}, unknown {extra})")
        aid = a.get("aspect_id")
        if not (isinstance(aid, str) and re.fullmatch(rf"{re.escape(str(need_id))}-[A-Z]", aid)):
            out.append(f"{w}.aspect_id {aid!r} must be '{need_id}-A', '{need_id}-B', ...")
        elif aid in seen:
            out.append(f"{w}.aspect_id {aid} is used twice")
        seen.add(aid)
        if not _nonempty(a.get("text")):
            out.append(f"{w}.text is required")
        if a.get("support_type") not in SUPPORT_TYPES:
            out.append(f"{w}.support_type must be one of {SUPPORT_TYPES}")
        ids = _ids(a.get("evidence_ids"))
        if not ids:
            out.append(f"{w}.evidence_ids must name at least one evidence ID")
        off = sorted(set(ids) - ur_ev)
        if off:
            out.append(f"{w}.evidence_ids {off} are not evidence of {need_id}")
    ranks = [SUPPORT_RANK[a["support_type"]] for a in aspects if isinstance(a, dict)
             and a.get("support_type") in SUPPORT_RANK]
    if ur_support_type in SUPPORT_RANK and ranks and max(ranks) != SUPPORT_RANK[ur_support_type]:
        strongest = next(t for t, r in SUPPORT_RANK.items() if r == max(ranks))
        out.append(f"{need_id} support_type '{ur_support_type}' must equal the strongest sub-aspect ('{strongest}')")
    return out


def aspect_label(aspects) -> dict:
    """aspect_id -> support type, for messages."""
    return {a.get("aspect_id"): a.get("support_type") for a in aspects or [] if isinstance(a, dict)}


# ----------------------------------------------------------------- G1 (stage 1 envelope)
def candidate_ids_by_need(env: dict) -> dict:
    """formal UR id -> candidate ids that formed it (derived from candidate_needs)."""
    out: dict = {}
    for c in env.get("candidate_needs") or []:
        if not isinstance(c, dict):
            continue
        for nid in _ids(c.get("formal_need_ids")):
            out.setdefault(nid, []).append(c.get("candidate_id"))
    return out


def g1_findings(env: dict, active: list, all_need_ids: set, ur_limit: int | None = UR_LIMIT,
                subaspect_extra=(), not_carried_info: bool = False, r3: bool = False) -> list:
    """(code, severity, subject, message, waivable, content, evidence_ids) for the v0.10.7 G1 rules.
    ur_limit None (handbook v0.10.8, RD-V0108-20261121): no UR count limit at all.
    subaspect_extra (0.27.1, ENG-B13-01): extra sub-aspect fields of this run (r3_v2.subaspect_extra).
    not_carried_info (0.41.0, COV1): a candidate left out of the formal URs is a recorded decision (info), not a question.
    r3 (0.43.0): an R3 run accepts the disposition `out_of_scope` (recorded with its reason, no formal UR); it is handled
    like `not_carried` (info under COV1, otherwise a person confirms the scope), and r3_audit still demands its reason."""
    f = []
    n_active = len(active)
    if ur_limit is not None and n_active > ur_limit:
        note = (env.get("limit_note") or "").strip()
        f.append(("UR_LIMIT_EXCEEDED", "escalate", "stage1/needs",
                  f"{n_active} formal URs exceed the v0.10.7 limit UR<={UR_LIMIT} (G1-04). The engine deletes nothing. "
                  "A person adjusts the research/design scope (explicitly_not_evaluate URs outside the scope), splits "
                  "the case, or returns stage 1 with integration instructions; the gate then re-checks. "
                  + (f"Need structurer's note on what cannot be integrated: {note}" if note else
                     "The need structurer gave no note on what cannot be integrated."),
                  False, {"formal_urs": n_active, "limit": UR_LIMIT, "limit_note": note or None}, []))
    details: dict = {}
    for d in env.get("ur_details") or []:
        if not isinstance(d, dict):
            continue
        nid = d.get("need_id")
        if nid in details:
            f.append(("UR_DETAIL_DUPLICATE", "return", str(nid), f"two ur_details entries for {nid}", False, d, []))
        details[nid] = d
        if nid not in all_need_ids:
            f.append(("UR_DETAIL_UNKNOWN", "return", str(nid), f"ur_details entry for {nid}, which is not a UR "
                      "in this output", False, d, []))
    by_need = {n.get("need_id"): n for n in active}
    for nid, n in by_need.items():
        d = details.get(nid)
        if d is None or d.get("support_type") not in SUPPORT_TYPES:
            f.append(("UR_DETAIL_MISSING", "return", nid, f"{nid} has no ur_details entry with support_type "
                      f"{'/'.join(SUPPORT_TYPES)} (G1-01: direct need, reasonable inference or insufficient evidence)",
                      False, d or n, []))
            continue
        if d["support_type"] == "insufficient":
            f.append(("UR_SUPPORT_INSUFFICIENT", "escalate", nid, f"{nid}: the need structurer marks the evidence as "
                      "insufficient (G1-01: kept for a person to decide; never filled from imagination). "
                      + (d.get("support_note") or ""), True, d, _ids(n.get("evidence_ids"))))
        elif d["support_type"] == "inferred":
            f.append(("UR_SUPPORT_INFERRED", "info", nid, f"{nid} is a reasonable inference, not a direct statement: "
                      + (d.get("support_note") or ""), False, None, []))
        if d.get("sub_aspects") is not None:  # engine 0.9.1: structured parts, checked part by part
            probs = subaspect_problems(nid, d["sub_aspects"], n.get("evidence_ids"), d.get("support_type"),
                                       extra_fields=subaspect_extra)
            if probs:
                f.append(("UR_SUBASPECT_INVALID", "return", nid, f"{nid} sub_aspects (G1-01): " + "; ".join(probs),
                          False, d, []))
            elif d["support_type"] == "direct":
                weaker = [a for a in d["sub_aspects"] if a.get("support_type") != "direct"]
                if weaker:
                    f.append(("UR_SUPPORT_INFERRED", "info", nid, f"{nid} is direct only for its directly stated "
                              "sub-aspects; " + "; ".join(f"{a['aspect_id']} ({a['text']}) is {a['support_type']}"
                                                          for a in weaker), False, None, []))
    cands =[c for c in env.get("candidate_needs") or [] if isinstance(c, dict)]
    if not cands:
        f.append(("CANDIDATE_TRACE_MISSING", "return", "candidate_needs",
                  "no candidate_needs list: v0.10.7 G1-02 requires the candidate -> formal UR trace "
                  "(every extracted candidate, its evidence and the formal UR it became)", False, None, []))
        return f
    seen = set()
    formed: dict = {}
    for c in cands:
        cid = c.get("candidate_id")
        subj = str(cid)
        problems = []
        if not _nonempty(cid):
            problems.append("candidate_id missing")
        elif cid in seen:
            problems.append(f"candidate_id {cid} repeated")
        seen.add(cid)
        disp = c.get("disposition")
        targets = _ids(c.get("formal_need_ids"))
        allowed_disp = CANDIDATE_DISPOSITIONS_R3 if r3 else CANDIDATE_DISPOSITIONS
        if disp not in allowed_disp:
            problems.append(f"disposition {disp!r} not in {allowed_disp}")
        if not _ids(c.get("evidence_ids")):
            problems.append("no evidence_ids")
        unknown = [t for t in targets if t not in all_need_ids]
        if unknown:
            problems.append(f"formal_need_ids {unknown} are not URs of this output")
        if disp in ("kept", "merged", "split") and not targets:
            problems.append(f"disposition {disp} but no formal_need_ids")
        if disp in ("not_carried", "out_of_scope") and targets:
            problems.append(f"disposition {disp} but formal_need_ids given")
        if disp == "split" and len(targets) < 2:
            problems.append("disposition split needs at least two formal URs")
        if problems:
            f.append(("CANDIDATE_TRACE_INVALID", "return", subj, f"candidate {subj}: " + "; ".join(problems), False, c,
                      []))
            continue
        for t in targets:
            formed.setdefault(t, []).append(c)
        if disp == "out_of_scope" and not_carried_info:
            f.append(("CANDIDATE_NOT_CARRIED", "info", subj,
                      f"candidate {subj} is recorded as outside the research goal and scope and forms no formal UR (full "
                      f"text, Evidence IDs and reason stay in the record; the independent check judges the scope reason): "
                      f"{(c.get('reason') or '').strip() or '(no reason)'}", False, c, _ids(c.get("evidence_ids"))))
        elif disp == "out_of_scope":
            f.append(("CANDIDATE_NOT_CARRIED", "escalate", subj,
                      f"candidate {subj} is recorded as outside the research scope: "
                      f"{(c.get('reason') or '').strip() or '(no reason)'} — a person confirms that it is outside the "
                      "scope and nothing important is lost", True, c, _ids(c.get("evidence_ids"))))
        elif disp == "not_carried" and not_carried_info:
            f.append(("CANDIDATE_NOT_CARRIED", "info", subj,
                      f"candidate {subj} is kept as a candidate record, not carried into a formal UR (COV1: the agent "
                      f"selected at most the UR limit; full text, Evidence IDs and reason stay in the record): "
                      f"{(c.get('reason') or '').strip() or '(no reason)'}", False, c, _ids(c.get("evidence_ids"))))
        elif disp == "not_carried":
            f.append(("CANDIDATE_NOT_CARRIED", "escalate", subj,
                      f"candidate {subj} was not carried into any formal UR: {(c.get('reason') or '').strip() or '(no reason)'} "
                      "— v0.10.7 forbids dropping a need for low frequency, an unapproved k or the UR limit; a person "
                      "confirms nothing important is lost", True, c, _ids(c.get("evidence_ids"))))
    for nid, n in by_need.items():
        mine = formed.get(nid) or []
        if not mine:
            f.append(("CANDIDATE_TRACE_INCOMPLETE", "return", nid, f"formal {nid} is not traced to any candidate in "
                      "candidate_needs (G1-02 candidate -> formal UR -> Evidence)", False, n, []))
            continue
        if len(mine) > 1 and not _nonempty((details.get(nid) or {}).get("integration_note")):
            f.append(("INTEGRATION_RATIONALE_MISSING", "return", nid, f"{nid} integrates candidates "
                      f"{[c.get('candidate_id') for c in mine]} but ur_details.integration_note is empty (same core "
                      "purpose, context and expected result must be stated)", False, details.get(nid) or n, []))
        have = set(_ids(n.get("evidence_ids")))
        for c in mine:
            if c.get("disposition") == "split":
                continue  # a split candidate's evidence is divided between its parts
            lost = [e for e in _ids(c.get("evidence_ids")) if e not in have]
            if lost:
                f.append(("CANDIDATE_EVIDENCE_DROPPED", "escalate", nid,
                          f"{nid} does not cite {lost}, evidence of candidate {c.get('candidate_id')} it was formed from "
                          "(G1-02: integration must not lose information); a person confirms or returns stage 1",
                          True, {"need": nid, "candidate": c.get("candidate_id"), "lost": lost}, lost))
    for c in cands:  # split candidates: every evidence item must land in at least one part
        if c.get("disposition") != "split":
            continue
        parts = set()
        for t in _ids(c.get("formal_need_ids")):
            parts |= set(_ids((by_need.get(t) or {}).get("evidence_ids")))
        lost = [e for e in _ids(c.get("evidence_ids")) if e not in parts]
        if lost and any(t in by_need for t in _ids(c.get("formal_need_ids"))):
            f.append(("CANDIDATE_EVIDENCE_DROPPED", "escalate", str(c.get("candidate_id")),
                      f"split candidate {c.get('candidate_id')}: {lost} cited by none of its parts", True,
                      {"candidate": c.get("candidate_id"), "lost": lost}, lost))
    return f


# ----------------------------------------------------------------- G2 (stage 2 envelope)
def positive_cells(reqs: list, need_ids: set) -> dict:
    """(DR, UR) -> strength for every r > 0 between the given DRs and approved URs."""
    out = {}
    for r in reqs:
        for rel in r.get("relations") or []:
            s = rel.get("strength")
            if rel.get("need_id") in need_ids and isinstance(s, int) and not isinstance(s, bool) and s > 0:
                out[(r.get("requirement_id"), rel.get("need_id"))] = s
    return out


def aspect_coverage_review(nid: str, aspects: list, c: dict, pos_drs: set, excluded: set, r3: bool = False) -> tuple:
    """Engine 0.9.1 (RD-SUBASPECT-20261119): G2-03 coverage of one UR judged per sub-aspect.
    Returns (findings, summary lines). A UR is never 'full' while one of its sub-aspects is not fully covered;
    a sub-aspect whose supporting DRs a person excluded is a gap for a person to record, not a return.
    Engine 0.17.0 (R3 B5, R06): in an R3 run a sub-aspect may be `out_of_scope` (recorded with its reason, it does not
    keep the UR from being full)."""
    statuses = COVERAGE_STATUSES + (("out_of_scope",) if r3 else ())
    want = [a.get("aspect_id") for a in aspects if isinstance(a, dict)]
    ac = c.get("aspect_coverage")
    if not want:
        if ac:
            return [("COVERAGE_ASPECT_MISSING", "return", nid, f"{nid} coverage has aspect_coverage, but the approved "
                     "UR has no sub_aspects (G2-03)", False, c, [])], []
        return [], []
    if not isinstance(ac, list):
        return [("COVERAGE_ASPECT_MISSING", "return", nid, f"{nid} has sub-aspects {want} but its coverage entry has "
                 "no aspect_coverage (G2-03: every sub-aspect is judged on its own)", False, c, [])], []
    got: dict = {}
    probs = []
    for x in ac:
        if not isinstance(x, dict):
            probs.append("an aspect_coverage entry is not an object")
            continue
        aid = x.get("aspect_id")
        if aid in got:
            probs.append(f"{aid} is judged twice")
        got[aid] = x
        if aid not in want:
            probs.append(f"{aid} is not a sub-aspect of {nid}")
        if x.get("status") not in statuses:
            probs.append(f"{aid} status {x.get('status')!r} is not one of {'/'.join(statuses)}")
    missing = [a for a in want if a not in got]
    if missing:
        probs.append(f"no aspect_coverage entry for {missing}")
    if probs:
        return [("COVERAGE_ASPECT_MISSING", "return", nid, f"{nid} aspect_coverage (G2-03): " + "; ".join(probs),
                 False, c, [])], []
    support = aspect_label(aspects)
    lines, incons, lost = [], [], []
    for aid in want:
        x = got[aid]
        st = x["status"]
        sup = _ids(x.get("supporting_requirement_ids"))
        wrong = [r for r in sup if r not in excluded and r not in pos_drs]
        if wrong:
            incons.append(f"{aid} names {wrong}, which have no r>0 to {nid}")
        act = [r for r in sup if r not in excluded and r in pos_drs]
        gone = [r for r in sup if r in excluded]
        if st in ("full", "partial") and not act:
            if gone:
                lost.append(aid)
            else:
                incons.append(f"{aid} is '{st}' but names no supporting DR")
        lines.append(f"{aid} [{support.get(aid)}] {st}" + (f" via {act}" if act else "")
                     + (f", excluded {gone}" if gone else "") + (f"; gap: {x['gap']}" if x.get("gap") else ""))
    ur = c.get("status")
    weak = [a for a in want if got[a]["status"] not in (("full", "out_of_scope") if r3 else ("full",))]
    if ur == "full" and weak:
        incons.append(f"{nid} is 'full' although {weak} are not fully covered; one covered sub-aspect never makes "
                      "the UR full")
    covered = [a for a in want if got[a]["status"] in ("full", "partial")]
    if ur == "unaddressed" and covered:
        incons.append(f"{nid} is 'unaddressed' although {covered} are covered")
    f = []
    if incons:
        f.append(("COVERAGE_ASPECT_INCONSISTENT", "return", nid, f"{nid} aspect_coverage (G2-03): " + "; ".join(incons),
                  False, c, []))
    if lost:
        f.append(("COVERAGE_ASPECT_GAP", "escalate", nid, f"{nid}: sub-aspect(s) {lost} lost every supporting DR to a "
                  "person's exclusion, so the UR is no longer fully covered. The UR stays in the matrix; a person records "
                  "the gap and its disposition. Sub-aspects: " + " | ".join(lines), True, c, []))
    return f, lines


def g2_findings(env: dict, needs: dict, active_ids: set, excluded: set, dr_limit=DR_LIMIT, r3: bool = False) -> list:
    """(code, severity, subject, message, waivable, content, evidence_ids) for the v0.10.7 G2 rules.
    `needs` = approved URs by id; `active_ids` = DRs in the effective set; `excluded` = DRs a person excluded.
    dr_limit None (handbook v0.10.8, RD-V0108-DRLIMIT-20261121): no DR count limit."""
    f = []
    if dr_limit is not None and len(active_ids) > dr_limit:
        f.append(("DR_LIMIT_EXCEEDED", "escalate", "stage2/requirements",
                  f"{len(active_ids)} DRs exceed the v0.10.7 limit DR<={DR_LIMIT} (G2-02). The engine deletes nothing; "
                  "independent design purposes must not be merged just to fit. A person adjusts the design scope "
                  "(explicitly_not_evaluate DRs) or returns stage 2; the gate then re-checks.",
                  False, {"active_drs": len(active_ids), "limit": DR_LIMIT}, []))
    reqs = {r.get("requirement_id"): r for r in env.get("requirements") or [] if r.get("requirement_id") in active_ids}
    cells = positive_cells(list(reqs.values()), set(needs))
    pos_by_dr: dict = {}
    pos_by_ur: dict = {}
    for (rid, nid) in cells:
        pos_by_dr.setdefault(rid, set()).add(nid)
        pos_by_ur.setdefault(nid, set()).add(rid)
    # G2-02 DR detail records
    details: dict = {}
    for d in env.get("dr_details") or []:
        if not isinstance(d, dict):
            continue
        rid = d.get("requirement_id")
        if rid in excluded:
            continue
        if rid in details:
            f.append(("DR_DETAIL_DUPLICATE", "return", str(rid), f"two dr_details entries for {rid}", False, d, []))
        details[rid] = d
        if rid not in reqs:
            f.append(("DR_DETAIL_UNKNOWN", "return", str(rid), f"dr_details entry for {rid}, which is not an active DR",
                      False, d, []))
    for rid, r in reqs.items():
        d = details.get(rid)
        if d is None:
            f.append(("DR_DETAIL_MISSING", "return", rid, f"{rid} has no dr_details record (core name, design objective, "
                      "trigger context, system behaviour, verification, primary/secondary URs)", False, r, []))
            continue
        missing = [k for k in ("core_name", "design_objective", "trigger_context", "system_behavior", "verification")
                   if not _nonempty(d.get(k))]
        if missing:
            f.append(("DR_DETAIL_INCOMPLETE", "return", rid, f"{rid} dr_details missing {missing}", False, d, []))
        elif "\n" in d["core_name"]:
            f.append(("DR_DETAIL_CORE_NAME_MULTILINE", "return", rid, f"{rid} core_name must be one line naming one "
                      "main verifiable design behaviour", False, d, []))
        prim, sec = _ids(d.get("primary_need_ids")), _ids(d.get("secondary_need_ids"))
        linked = {x for x in pos_by_dr.get(rid, set())}
        problems = []
        if not prim and linked:
            problems.append("no primary UR")
        if set(prim) & set(sec):
            problems.append(f"{sorted(set(prim) & set(sec))} both primary and secondary")
        if (set(prim) | set(sec)) != linked:
            problems.append(f"primary+secondary {sorted(set(prim) | set(sec))} != URs with r>0 {sorted(linked)}")
        if problems:
            f.append(("DR_UR_ROLE_MISMATCH", "return", rid, f"{rid}: " + "; ".join(problems), False, d, []))
        for i, s in enumerate(d.get("specification_items") or []):
            if not isinstance(s, dict):
                continue
            label = f"{rid} specification item {i + 1} ({(s.get('item') or '').strip()[:40]})"
            if s.get("status") == "approved":
                f.append(("SPEC_ITEM_APPROVAL_CLAIMED", "return", rid, f"{label} is marked approved; only the design "
                          "team approves a specification value (agents propose candidates)", False, s, []))
            if s.get("source") == "user_statement" and not _ids(s.get("evidence_ids")):
                f.append(("SPEC_ITEM_SOURCE_UNSUPPORTED", "return", rid, f"{label} claims a user statement but cites "
                          "no evidence", False, s, []))
    # G2-03 relation reasons for every r > 0
    notes: dict = {}
    for nt in env.get("relation_notes") or []:
        if isinstance(nt, dict):
            notes[(nt.get("requirement_id"), nt.get("need_id"))] = nt
    for (rid, nid), s in sorted(cells.items()):
        nt = notes.get((rid, nid))
        subj = f"{rid}|{nid}"
        if nt is None or not _nonempty(nt.get("reason")) or not _ids(nt.get("evidence_ids")):
            f.append(("RELATION_REASON_MISSING", "return", subj, f"{subj} (r={s}) has no relation_notes entry with a "
                      "reason and evidence_ids (G2-03: Evidence -> UR -> DR -> relation reason)", False, nt, []))
            continue
        chain = set(_ids(needs[nid].get("evidence_ids"))) | set(_ids(reqs[rid].get("evidence_ids")))
        off = [e for e in _ids(nt.get("evidence_ids")) if e not in chain]
        if off:
            f.append(("RELATION_EVIDENCE_OFF_CHAIN", "escalate", subj, f"{subj}: relation reason cites {off}, evidence "
                      f"of neither {nid} nor {rid}", True, nt, off))
    # G2-03 coverage per approved UR
    cov: dict = {}
    for c in env.get("coverage") or []:
        if not isinstance(c, dict):
            continue
        nid = c.get("need_id")
        if nid in cov:
            f.append(("COVERAGE_DUPLICATE", "return", str(nid), f"two coverage entries for {nid}", False, c, []))
        cov[nid] = c
        if nid not in needs:
            f.append(("COVERAGE_UNKNOWN_NEED", "return", str(nid), f"coverage entry for {nid}, which is not an "
                      "approved UR", False, c, []))
    for nid in needs:
        c = cov.get(nid)
        if c is None or c.get("status") not in COVERAGE_STATUSES:
            f.append(("COVERAGE_MISSING", "return", nid, f"{nid} has no coverage entry with status "
                      f"{'/'.join(COVERAGE_STATUSES)} (G2-03)", False, c, []))
            continue
        sup = _ids(c.get("supporting_requirement_ids"))
        gone = [x for x in sup if x in excluded]
        sup_active = [x for x in sup if x not in excluded]
        wrong = [x for x in sup_active if x not in pos_by_ur.get(nid, set())]
        if wrong:
            f.append(("COVERAGE_LINK_MISMATCH", "return", nid, f"{nid} coverage names {wrong} as supporting DRs, but "
                      f"they have no r>0 to {nid}", False, c, []))
            continue
        status = c["status"]
        if status in ("full", "partial") and not sup_active:
            if gone:
                f.append(("COVERAGE_GAP_AFTER_EXCLUSION", "escalate", nid, f"{nid} was '{status}' through {gone}, which "
                          "a person excluded; no active DR is left for it — a person records the gap and its "
                          "disposition", True, c, []))
            else:
                f.append(("COVERAGE_LINK_MISMATCH", "return", nid, f"{nid} coverage '{status}' names no supporting DR",
                          False, c, []))
            continue
        aspect_lines: list = []
        if needs[nid].get("sub_aspects") or c.get("aspect_coverage"):  # engine 0.9.1: judged part by part
            af, aspect_lines = aspect_coverage_review(nid, needs[nid].get("sub_aspects") or [], c,
                                                      pos_by_ur.get(nid, set()), excluded, r3=r3)
            f += af
        if status != "full":
            gap = (c.get("gap") or "").strip() or "(no gap described)"
            disp = (c.get("disposition_proposal") or "").strip() or "(none proposed)"
            f.append(("COVERAGE_GAP", "escalate", nid, f"{nid} coverage '{status}': gap = {gap}; proposed disposition = "
                      f"{disp}. A person decides (accept the gap / exception, defer, or return stage 2); the UR stays "
                      "in the matrix" + (f". Sub-aspects: {' | '.join(aspect_lines)}" if aspect_lines else ""),
                      True, c, []))
    # G2-04 negative effects outside the main matrix
    for x in env.get("negative_impacts") or []:
        if not isinstance(x, dict):
            continue
        rid = x.get("requirement_id")
        if rid in excluded:
            continue
        if rid not in reqs:
            f.append(("NEGATIVE_IMPACT_UNKNOWN_DR", "return", str(rid), f"negative impact recorded for {rid}, which "
                      "is not an active DR", False, x, []))
            continue
        f.append(("NEGATIVE_IMPACT_REVIEW", "escalate", str(rid), f"{rid} negative effect on "
                  f"{x.get('affected') or '?'}: {(x.get('risk') or '').strip()} — proposed handling: "
                  f"{(x.get('handling_proposal') or '(none)').strip()} (risk record, never a negative r)", True, x,
                  _ids(x.get("evidence_ids"))))
    for rid, r in reqs.items():
        for rel in r.get("relations") or []:
            if rel.get("direction") == "negative":
                f.append(("NEGATIVE_IN_MAIN_MATRIX", "return", f"{rid}|{rel.get('need_id')}",
                          "v0.10.7: a negative effect is never a direction=negative cell of the main QFD matrix; record "
                          "it in negative_impacts and give the cell its non-negative assessed strength", False, rel, []))
    # G2-04 roof: every pair of active DRs lightly screened; flagged pairs deep-reviewed
    act = sorted(reqs)
    expected = {pair_key(a, b) for a, b in combinations(act, 2)}
    given: dict = {}
    for s in env.get("roof_screening") or []:
        if not isinstance(s, dict):
            continue
        k = parse_pair(s.get("pair"))
        if k is None:
            f.append(("ROOF_SCREENING_INVALID", "return", "roof_screening", f"unreadable pair {s.get('pair')!r}", False,
                      s, []))
            continue
        if set(k) & excluded:
            continue
        if k not in expected:
            f.append(("ROOF_SCREENING_UNKNOWN_PAIR", "return", f"roof:{k[0]}~{k[1]}", "screened pair is not two "
                      "different active DRs", False, s, []))
            continue
        if k in given:
            f.append(("ROOF_SCREENING_DUPLICATE", "return", f"roof:{k[0]}~{k[1]}", "pair screened twice", False, s, []))
        given[k] = s
    missing = sorted(expected - set(given))
    if missing:
        f.append(("ROOF_SCREENING_INCOMPLETE", "return", "roof_screening",
                  f"{len(missing)} of {len(expected)} DR pairs have no screening record (v0.10.7: all n(n-1)/2 pairs "
                  f"are screened pair by pair; a summary count is not a record): "
                  + ", ".join(f"{a}~{b}" for a, b in missing[:12]) + (" …" if len(missing) > 12 else ""),
                  False, {"missing": len(missing), "expected": len(expected)}, []))
    deep = {pair_key(x.get("requirement_a"), x.get("requirement_b")) for x in env.get("roof") or []
            if isinstance(x, dict)}
    for k, s in sorted(given.items()):
        screen = s.get("screen")
        if screen not in ROOF_SCREEN_VALUES:
            f.append(("ROOF_SCREENING_INVALID", "return", f"roof:{k[0]}~{k[1]}", f"screen {screen!r} not in "
                      f"{ROOF_SCREEN_VALUES}", False, s, []))
            continue
        if screen != "no_flag" and k not in deep:
            f.append(("ROOF_DEEP_REVIEW_MISSING", "return", f"roof:{k[0]}~{k[1]}", f"pair flagged '{screen}' at "
                      "screening has no deep-review roof item", False, s, []))
        if screen == "high_risk":
            f.append(("ROOF_HIGH_RISK", "escalate", f"roof:{k[0]}~{k[1]}", f"pair flagged high risk at screening: "
                      f"{(s.get('note') or '').strip()} — unresolved high risk cannot pass G2; a person decides", True,
                      s, []))
    return f


def stamp_roof_screening(env: dict, at: str) -> None:
    """Engine stamps the screening rule version and time on every pair record (v0.10.7: pair_id, status, rule
    version, time). In place; content of the agent's entries is not changed."""
    rows = []
    for s in env.get("roof_screening") or []:
        if isinstance(s, dict):
            k = parse_pair(s.get("pair"))
            rows.append(dict(s, pair_id=f"{k[0]}~{k[1]}" if k else s.get("pair"),
                             screen_rule_version=ROOF_SCREEN_RULE_VERSION, screened_at=at))
    if "roof_screening" in env:
        env["roof_screening"] = rows


# ----------------------------------------------------------------- targeted-revision fidelity (new sections)
def unchanged_outside(base: list, new: list, key, allowed: set) -> list:
    """Keys whose entries differ between base and new although they are outside `allowed`."""
    b = {key(x): x for x in base or [] if isinstance(x, dict)}
    n = {key(x): x for x in new or [] if isinstance(x, dict)}
    return sorted(str(k) for k in set(b) | set(n) if k not in allowed and b.get(k) != n.get(k))


V0107_STAGE1_KEYS = ("candidate_needs", "ur_details", "limit_note")
V0107_STAGE2_KEYS = ("dr_details", "relation_notes", "coverage", "negative_impacts", "roof_screening")
