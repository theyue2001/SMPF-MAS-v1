"""Handbook v0.10.10-dev rules R01-R14 (researcher instruction 2026-11-22, RD-V01010-20261122). Pure functions.

This module holds what the fourteen approved rules need that is deterministic: the issue lifecycle (R09), the G2
conditional-release classification (R11), the dynamic risk screen seed (R12), the selective-invalidation matrix (R13),
the k-review policy (R06), the integrated House-of-Quality scope (R10), the evidence / coverage tracks (R02, R07), the
QFD stage-A / stage-B selection (R04) and the UR split / merge lineage checks (R01, R05).

It never decides anything. It reads recorded content, applies a documented rule and reports; a person (in DEVELOPMENT
mode: a labelled SIMULATED development decision) decides. No numeric quality threshold is set here, and no formula,
anchor or weight is changed (pinned scoring SHA unchanged).
"""
from __future__ import annotations

import re

RULES_VERSION = "v0.10.10"
HANDBOOK_VERSION = "v0.10.10-dev"
DECISION_ID = "RD-V01010-20261122"
STATUS = "implemented_from_researcher_instruction_not_ratified"
SOURCE = "Researcher instruction of 2026-11-22: R01-R14 comprehensive rule revision and fifth-round development test"

def is_v01010(config: dict | None) -> bool:
    """True for a run whose config declares the v0.10.10 overlay (`rules_overlay`). v0.10.10 is a superset of v0.10.8:
    handbook_rules v0.10.8 stays in force; the overlay adds R01-R14. Never changed during a run."""
    return (config or {}).get("rules_overlay") == RULES_VERSION


# ------------------------------------------------------------------------------------------------ R09 lifecycle
LIFECYCLE = ("OPEN", "RESOLUTION_PROPOSED", "REVISION_APPLIED", "REVALIDATION_PENDING", "VERIFIED_RESOLVED",
             "ACCEPTED_LIMITATION", "NEEDS_EVIDENCE", "ESCALATED", "SIMULATED_RESOLUTION")
LIFECYCLE_ZH = {"OPEN": "開放", "RESOLUTION_PROPOSED": "已有解決提案（提案不是修正）", "REVISION_APPLIED": "已套用修正（尚未驗證）",
                "REVALIDATION_PENDING": "待重新驗證", "VERIFIED_RESOLVED": "已驗證解決",
                "ACCEPTED_LIMITATION": "已接受的限制（不是修正）", "NEEDS_EVIDENCE": "待補證據",
                "ESCALATED": "已升級給人決定", "SIMULATED_RESOLUTION": "模擬解決（開發測試，非實際人工決定）"}
# R09: verification needs ALL of these; a missing one keeps the issue below VERIFIED_RESOLVED
VERIFIED_NEEDS = ("authorized_correction_applied", "affected_recalculated", "independent_qc_verified",
                  "version_consistent")


def lifecycle(it: dict, ctx: dict) -> dict:
    """The R09 state of one registry item. ctx: {audit: merged g2 audit | None, ops: applied post-run operations,
    gates_current: bool, development: bool, conflicts: {pair: state}}. The item is never closed because a warning
    disappeared; history stays in the item itself."""
    gov = it.get("governance_class")
    iid = it.get("issue_id")
    audit = ctx.get("audit") or {}
    props = {str(x.get("issue_id")): x for x in audit.get("issues") or [] if isinstance(x, dict)}
    verdicts = (audit.get("recheck_verdicts") or {}).get(iid) or []
    ver = (audit.get("verifications") or {}).get(iid) or []
    verified_by_qc = bool(ver) and all(v.get("verdict") == "verified" for v in ver)
    qc_agree = bool(verdicts) and all(v.get("verdict") == "agree" for v in verdicts)
    qc_disagree = any(v.get("verdict") in ("disagree", "uncertain") for v in verdicts)
    ops = [o for o in ctx.get("ops") or [] if o.get("audit_ref") == iid]
    applied = [o for o in ops if o.get("verified") and o.get("type") not in ("record",)]
    gates_current = bool(ctx.get("gates_current", True))
    prop = props.get(iid)
    status = it.get("status")
    flags = {"authorized_correction_applied": False, "affected_recalculated": False, "independent_qc_verified": False,
             "version_consistent": gates_current}

    def out(state, reason):
        return {"state": state, "state_zh": LIFECYCLE_ZH[state], "reason": reason, "verified_conditions": flags,
                "history_preserved": True}

    if status == "resolved_verified":
        hd = it.get("human_decisions") or []
        flags["authorized_correction_applied"] = bool(it.get("change_record") or it.get("corrected_by") or applied
                                                      or any(h.get("decision") in ("request_revision", "provide_input")
                                                             or str(h.get("decision") or "").startswith("post_run")
                                                             for h in hd))
        rv = it.get("revalidation") or {}
        flags["affected_recalculated"] = rv.get("result") in ("verified", "not_detected") or bool(applied)
        # R09: a warning that merely stopped appearing (`not_detected`) is not an independent verification; only an
        # affirmative Quality Checking verification record counts
        flags["independent_qc_verified"] = verified_by_qc
        if all(flags.values()):
            return out("VERIFIED_RESOLVED", "authorized correction applied, affected values recalculated, independent "
                                            "check verified, gate versions consistent")
        if not gates_current and flags["authorized_correction_applied"]:
            return out("REVALIDATION_PENDING", "correction applied but a downstream gate is not current")
        return out("REVISION_APPLIED", "marked resolved, but not every verification condition is met: "
                   + ", ".join(k for k, v in flags.items() if not v))
    if status == "closure_unverified":
        return out("OPEN", "the warning is no longer detected, but no verified correction exists (not a fix)")
    if gov == "simulated_development_decision":
        return out("SIMULATED_RESOLUTION", "closed or excepted by a SIMULATED development decision; not a human decision")
    if status == "approved_exception":
        return out("ACCEPTED_LIMITATION", "accepted by an actual human decision as a limitation; not a verified fix")
    # unresolved from here
    if applied:
        flags["authorized_correction_applied"] = True
        flags["independent_qc_verified"] = verified_by_qc
        return out("REVALIDATION_PENDING" if not gates_current else "REVISION_APPLIED",
                   "a correction for this issue is recorded; independent verification is not complete")
    if prop is not None:
        concept = prop.get("assumption_concept")
        ch = (prop.get("proposed_change") or {}).get("type")
        if concept in ("need", "mechanism") and (ch in ("evidence", "none") or "needs_evidence" in str(prop.get("proposal"))):
            return out("NEEDS_EVIDENCE", "the agent's evidence check found the claim lacks supporting evidence")
        if str(prop.get("gap_type")) == "additional_evidence" or ch == "evidence":
            return out("NEEDS_EVIDENCE", "more evidence is required before the issue can be decided")
        if qc_disagree or prop.get("handling") == "human_review" and prop.get("escalate"):
            return out("ESCALATED", "independent check disagreed or was uncertain; the decision goes to a person")
        return out("RESOLUTION_PROPOSED", "a proposal exists (agent); it is not a fix until applied and verified")
    if it.get("assumption_status") == "needs_evidence" or "needs_evidence" in str(it.get("problem") or ""):
        return out("NEEDS_EVIDENCE", "the recorded assumption status is needs_evidence")
    return out("OPEN", "no resolution recorded")


# ------------------------------------------------------------------------------------------------ R11 release
ASSUMPTION_CONCEPTS = ("need", "mechanism", "feasibility", "effectiveness")
CONCEPT_ZH = {"need": "A 使用者需求證據", "mechanism": "B 設計機制理由", "feasibility": "C 技術可行性",
              "effectiveness": "D 實際效果"}
# classification table of the G2 conditional release (R11). type -> severity
RELEASE_TYPES = {
    "documented_untested_feasibility": "nonblocking",   # C: documented, untested technical feasibility
    "documented_untested_effectiveness": "nonblocking",  # D: effect not yet shown, labelled as an assumption
    "approved_limitation": "nonblocking",               # a real, recorded human decision accepted the limitation
    "partly_supported_design_mechanism": "nonblocking", # B supported by some evidence, the rest labelled
    "material_missing_need": "blocking",
    "incorrect_evidence": "blocking",
    "unresolved_scoring_dispute": "blocking",
    "unauthorized_assumption": "blocking",              # an assumption about the user's need (A) without evidence
    "unresolved_high_risk_conflict": "blocking",
    "unclassified_issue": "blocking",                   # not yet classified: conservative, never released silently
}
RELEASE_TYPE_ZH = {"documented_untested_feasibility": "有文件記載、尚未測試的技術可行性（不阻擋）",
                   "documented_untested_effectiveness": "有標示的效果假設，尚未實測（不阻擋）",
                   "approved_limitation": "已核准限制（不阻擋）", "partly_supported_design_mechanism": "部分有證據支持的設計機制（不阻擋）",
                   "material_missing_need": "重大需求缺漏（阻擋）", "incorrect_evidence": "證據錯誤（阻擋）",
                   "unresolved_scoring_dispute": "未解決的重大評分爭議（阻擋）", "unauthorized_assumption": "未授權假設（阻擋）",
                   "unresolved_high_risk_conflict": "未解決的高風險衝突（阻擋）", "unclassified_issue": "尚未分類（阻擋，保守處理）"}
EVIDENCE_CODES = {"IC_QUOTE_NOT_IN_EVIDENCE", "IC_QUOTE_SOURCE_MISATTRIBUTED", "IC_EVIDENCE_NOT_FOUND", "QUOTE_NOT_IN_EVIDENCE",
                  "QUOTE_SOURCE_MISATTRIBUTED", "EVIDENCE_NOT_FOUND", "EVIDENCE_NOT_AUTHORIZED", "RELATION_EVIDENCE_OFF_CHAIN",
                  "DR_USER_EVIDENCE_OFF_CHAIN", "DR_USER_EVIDENCE_MISSING", "UR_DIRECT_WITHOUT_PRIMARY_EVIDENCE"}
MISSING_NEED_CODES = {"IC_UR_UNADDRESSED", "UR_UNADDRESSED_AFTER_DR_CHANGE", "TRACE_UR_NOT_ADDRESSED"}
SCORING_CODES = {"RELATION_VALUE_INVALID", "CALC_VERIFICATION_MISMATCH", "SOC_SCORE_WITHOUT_EVIDENCE"}
FEASIBILITY_CODES = {"DR_TECHNICAL_ASSUMPTION_UNVERIFIED", "SPEC_VALUE_WITHOUT_BASIS"}
ASSUMPTION_CODES = {"IC_DESIGN_ASSUMPTION_UNCONFIRMED"}


def release_type(it: dict, ctx: dict) -> dict:
    """Severity and type of one OPEN G2 item. An assumption item takes its concept (A-D) from the agent's evidence
    check (`assumption_concept`); without that label it stays blocking (conservative: R07 says an unsupported
    need or inference remains UNCERTAIN / NEEDS_REVIEW, never silently accepted)."""
    code, status = it.get("code"), it.get("status")
    lc = (it.get("lifecycle") or {}).get("state")
    if status == "approved_exception" and lc == "ACCEPTED_LIMITATION":
        t = "approved_limitation"
    elif code in EVIDENCE_CODES:
        t = "incorrect_evidence"
    elif code in MISSING_NEED_CODES:
        t = "material_missing_need"
    elif code in SCORING_CODES:
        t = "unresolved_scoring_dispute"
    elif code in FEASIBILITY_CODES:
        t = "documented_untested_feasibility"
    elif code in ASSUMPTION_CODES:
        concept = (ctx.get("concepts") or {}).get(it.get("issue_id"))
        ast = (ctx.get("assumption_status") or {}).get(it.get("issue_id"))
        if concept == "feasibility":
            t = "documented_untested_feasibility"
        elif concept == "effectiveness":
            t = "documented_untested_effectiveness"
        elif concept == "mechanism" and ast in ("partly_supported", "supported"):
            t = "partly_supported_design_mechanism"
        elif concept == "mechanism":
            t = "unauthorized_assumption"
        elif concept == "need":
            t = "unauthorized_assumption" if ast not in ("partly_supported", "supported") else "partly_supported_design_mechanism"
        else:
            t = "unclassified_issue"
    else:
        t = "unclassified_issue"
    return {"type": t, "type_zh": RELEASE_TYPE_ZH[t], "severity": RELEASE_TYPES[t]}


def g2_release(open_items: list, conflicts_open_high: list, ctx: dict, development: bool) -> dict:
    """R11. open_items: unresolved G2 registry items (with `lifecycle`). conflicts_open_high: high-impact conflicts
    that are neither resolved nor settled by a real decision. Returns PASS / CONDITIONAL / BLOCKED and what that
    allows downstream. In DEVELOPMENT a BLOCKED (or simulated-only) G2 still allows DIAGNOSTIC G3 / G4, but every
    downstream result stays PROVISIONAL and is never officially approved."""
    rows = []
    for it in open_items:
        if it.get("gate") != "G2" or it.get("status") != "unresolved":
            continue
        c = release_type(it, ctx)
        rows.append({"issue_id": it.get("issue_id"), "code": it.get("code"), "subject": it.get("subject"), **c,
                     "lifecycle": (it.get("lifecycle") or {}).get("state")})
    basis = ctx.get("conflict_basis") or {}
    for pair in conflicts_open_high:
        rows.append({"issue_id": f"CONFLICT-{pair}", "code": "HIGH_RISK_CONFLICT", "subject": pair,
                     "type": "unresolved_high_risk_conflict", "type_zh": RELEASE_TYPE_ZH["unresolved_high_risk_conflict"],
                     "severity": "blocking", "lifecycle": "ESCALATED",
                     "basis": basis.get(pair, "engine_roof_strong_negative")})
    for ref in ctx.get("k_disputes") or []:  # Round 9 D4: a quality-check `disagree` on k is an open scoring dispute
        rows.append({"issue_id": f"KDISPUTE-{ref}", "code": "K_QC_DISAGREE", "subject": ref,
                     "type": "unresolved_scoring_dispute", "type_zh": RELEASE_TYPE_ZH["unresolved_scoring_dispute"],
                     "severity": "blocking", "lifecycle": "ESCALATED"})
    blocking = [r for r in rows if r["severity"] == "blocking"]
    nonblocking = [r for r in rows if r["severity"] == "nonblocking"]
    state = "BLOCKED" if blocking else ("CONDITIONAL" if nonblocking else "PASS")
    diag = state != "BLOCKED" or development
    provisional = state == "BLOCKED"
    return {"state": state, "blocking": blocking, "nonblocking": nonblocking, "n_blocking": len(blocking),
            "n_nonblocking": len(nonblocking), "diagnostic_downstream_allowed": diag,
            "downstream_label": ("PROVISIONAL（G2 阻擋議題未解決；僅診斷用，永不標為正式核准）" if provisional
                                 else ("CONDITIONAL（含不阻擋的限制）" if state == "CONDITIONAL" else "PASS")),
            "provisional": provisional, "development_only_diagnostic": provisional and development,
            "formal_blocked": provisional and not development}


R3_NOT_APPLICABLE = "NOT_APPLICABLE_R3"
R3_NOT_APPLICABLE_LABEL = "不適用：R3 run 以 R3 發布狀態（r3-release）為準（RD-R3-C7-20261201）"


def superseded_by_r3(release: dict) -> dict:
    """Engine 0.23.5 (RD-R3-C7-20261201, C-7a): an R3 run is released by its R3 release status (r3_lifecycle.release:
    complete / partial / blocked), not by this R11 layer. The R11 result is kept only as internal audit data
    (`not_applied_v01010`); no BLOCKED / PROVISIONAL from it reaches a status line, an eligibility reason, a gate's
    effective state or an export page. R3's own blocks (R05, R08, mandatory reviews, D04) are unaffected."""
    return {"state": R3_NOT_APPLICABLE, "blocking": [], "nonblocking": [], "n_blocking": 0, "n_nonblocking": 0,
            "diagnostic_downstream_allowed": True, "downstream_label": R3_NOT_APPLICABLE_LABEL, "provisional": False,
            "development_only_diagnostic": False, "formal_blocked": False, "superseded_by_r3": True,
            "rule_decision": "RD-R3-C7-20261201",
            "not_applied_v01010": {k: release.get(k) for k in ("state", "n_blocking", "n_nonblocking", "downstream_label")}
            | {"blocking": [{k: b.get(k) for k in ("code", "subject", "type")} for b in release.get("blocking") or []]}}


# ------------------------------------------------------------------------------------------------ R12 risk screen
RISK_CATEGORIES = ("privacy", "safety", "accessibility", "security", "regulatory", "other_significant")
RISK_CATEGORY_ZH = {"privacy": "隱私", "safety": "安全", "accessibility": "無障礙", "security": "資訊安全",
                    "regulatory": "法規", "other_significant": "其他重大風險"}
RISK_LEVELS = ("none", "low", "material", "serious")
SEED = {  # a deterministic SEED only: a hit asks a domain agent to look, a miss does not clear a DR
    "privacy": ("位置", "定位", "個人", "辨識", "人臉", "影像", "攝影", "鏡頭", "麥克風", "收音", "語音", "聲音", "錄音", "習慣",
                "學習", "資料", "追蹤", "帳號", "雲端", "外傳", "感測", "偵測有人", "有人區域", "體溫", "各使用者", "到家"),
    "safety": ("過熱", "觸電", "漏電", "雷射", "負離子", "臭氧", "結露", "凝露", "滴水", "電池", "高溫", "冷凍", "睡眠",
               "嬰", "幼", "長者", "老人", "寵物", "直吹", "風感"),
    "accessibility": ("夜間", "未開燈", "觸覺", "視覺", "聽覺", "語音", "按鍵", "標示", "看得懂", "字體", "長者", "老人", "操作"),
    "security": ("遠端", "連網", "無線", "藍牙", "App", "app", "更新", "雲端", "帳號"),
    "regulatory": ("法規", "認證", "電磁", "冷媒", "雷射", "負離子"),
}


def seed_hits(text: str) -> dict:
    out = {}
    for cat, terms in SEED.items():
        hit = sorted({t for t in terms if t in (text or "")})
        if hit:
            out[cat] = hit
    return out


def risk_seed(env2: dict, active: list) -> dict:
    """Per active DR: keyword-seed categories over the DR's own wording (text, behaviour, trigger, open points)."""
    det = {d.get("requirement_id"): d for d in env2.get("dr_details") or [] if isinstance(d, dict)}
    out = {}
    for r in env2.get("requirements") or []:
        rid = r.get("requirement_id")
        if rid not in active:
            continue
        d = det.get(rid) or {}
        text = " ".join(str(x) for x in (r.get("requirement_text"), d.get("system_behavior"), d.get("trigger_context"),
                                         d.get("open_points"), d.get("design_objective")) if x)
        out[rid] = seed_hits(text)
    return out


def risk_validate(entries: list, dr_ids: set, seed: dict) -> list:
    """Problems with an agent's risk screen: every active DR is answered exactly once; a seed hit that the agent screened
    as `none` needs a stated reason (the screen is never silently cleared); serious risks name a decision authority."""
    errs, seen = [], set()
    for i, x in enumerate(entries or []):
        rid = x.get("requirement_id")
        if rid not in dr_ids:
            errs.append(f"risk_screen[{i}]: unknown DR {rid!r}")
            continue
        if rid in seen:
            errs.append(f"risk_screen[{i}]: {rid} answered twice")
        seen.add(rid)
        lvl = x.get("level")
        if lvl not in RISK_LEVELS:
            errs.append(f"risk_screen[{i}] ({rid}): level must be one of {RISK_LEVELS}")
        cats = x.get("categories")
        if not isinstance(cats, list) or any(c not in RISK_CATEGORIES for c in cats):
            errs.append(f"risk_screen[{i}] ({rid}): categories must be a list drawn from {RISK_CATEGORIES}")
        if lvl in ("material", "serious"):
            if not cats:
                errs.append(f"risk_screen[{i}] ({rid}): a material/serious risk names its category")
            for k in ("detail", "mitigations", "decision_authority"):
                if not x.get(k):
                    errs.append(f"risk_screen[{i}] ({rid}): a material/serious risk states {k}")
            if x.get("risk_status") not in ("confirmed", "hypothetical"):
                errs.append(f"risk_screen[{i}] ({rid}): risk_status must be confirmed or hypothetical")
        if lvl == "none" and seed.get(rid) and not str(x.get("seed_reason") or "").strip():
            errs.append(f"risk_screen[{i}] ({rid}): keyword seed {sorted(seed[rid])} hit but the DR is screened 'none' "
                        "without seed_reason")
    missing = sorted(dr_ids - seen)
    if missing:
        errs.append(f"risk_screen: every active DR is screened; missing {missing}")
    return errs


# ------------------------------------------------------------------------------------------------ R13 invalidation
CHANGE_KINDS = ("ur_or_evidence", "classification", "k", "r", "dr_mechanism", "soc_scores", "soc_weights", "alpha_beta",
                "method_decision", "risk_record", "conflict_state")
# change kind -> (gates whose approved content changes, what is recomputed, what is NOT invalidated)
INVALIDATION = {
    "ur_or_evidence": {"gates": ["G1", "G2", "G3", "G4"], "recompute": ["h", "Q", "S", "M", "P", "ranks"],
                       "note": "affected URs and their dependants (G1 and every downstream gate built on them)"},
    "classification": {"gates": ["G1"], "recompute": [], "note": "classification changes the G1 record only"},
    "k": {"gates": ["G2", "G4"], "recompute": ["h", "Q", "M", "P", "ranks"],
          "note": "QFD (h, Q) and G4 are recalculated; SOC ratings and S are unaffected"},
    "r": {"gates": ["G2", "G4"], "recompute": ["h", "Q", "M", "P", "ranks"],
          "note": "QFD (h, Q) and G4 are recalculated; SOC ratings and S are unaffected"},
    "dr_mechanism": {"gates": ["G2", "G3", "G4"], "recompute": ["Q", "S", "M", "P", "ranks"],
                     "note": "the DR's own G2 record, its SOC basis (G3, affected DRs only), its risk review and G4"},
    "soc_scores": {"gates": ["G3", "G4"], "recompute": ["S", "M", "P", "ranks"], "note": "SOC and G4; QFD unaffected"},
    "soc_weights": {"gates": ["G3", "G4"], "recompute": ["S", "M", "P", "ranks"], "note": "SOC and G4; QFD unaffected"},
    "alpha_beta": {"gates": ["G4"], "recompute": ["P", "ranks"], "note": "the weighted additive sensitivity analysis only"},
    "method_decision": {"gates": ["G4"], "recompute": ["final order"], "note": "the design team's method decision only"},
    "risk_record": {"gates": [], "recompute": [], "note": "a risk review record changes no gate content"},
    "conflict_state": {"gates": [], "recompute": [], "note": "a conflict record changes no gate content"},
}


def invalidation(kinds) -> dict:
    """The gates a set of change kinds invalidates and what is preserved. Unaffected approved data is preserved."""
    kinds = [k for k in kinds if k in INVALIDATION]
    gates = sorted({g for k in kinds for g in INVALIDATION[k]["gates"]})
    rec = sorted({x for k in kinds for x in INVALIDATION[k]["recompute"]})
    return {"kinds": sorted(set(kinds)), "invalidated_gates": gates, "recompute": rec,
            "preserved_gates": [g for g in ("G1", "G2", "G3", "G4") if g not in gates],
            "notes": {k: INVALIDATION[k]["note"] for k in kinds}}


def op_change_kinds(ops) -> list:
    """The R13 change kinds of a list of post-run operations."""
    kinds = set()
    for o in ops:
        t = o.get("type")
        if t == "importance_k":
            kinds.add("k")
        elif t in ("relation", "relation_strength", "new_link", "removed_link", "relation_note"):
            kinds.add("r")
        elif t in ("dr_detail", "assumption_evidence", "dr_text", "coverage_status", "verification_criteria"):
            kinds.add("dr_mechanism" if t in ("dr_detail", "dr_text", "verification_criteria") else "dr_mechanism")
        elif t == "conflict_state":
            kinds.add("conflict_state")
        elif t in ("mandatory_review_result", "risk_record", "split_candidate", "coverage_track", "need_tension"):
            kinds.add("risk_record")
    return sorted(kinds)


# ------------------------------------------------------------------------------------------------ R02 / R07 tracks
COVERAGE = ("FULL", "PARTIAL", "UNADDRESSED", "UNCERTAIN")
FEASIBILITY = ("untested", "documented_assumption", "supported", "unknown")
SPEC_COMPLETE = ("complete", "partial", "incomplete")
EFFECTIVENESS = ("not_tested", "supported", "unknown")
EVIDENCE_CONCEPTS = ("A_user_need", "B_design_mechanism", "C_technical_feasibility", "D_effectiveness")
DR_REQUIRED = ("design_objective", "trigger_context", "system_behavior", "verification_criteria", "primary_need_ids")


def dr_field_gaps(det: dict) -> list:
    """R02: what a DR record still lacks to qualify as a specified candidate (never fabricated - only reported)."""
    gaps = []
    for k in DR_REQUIRED:
        v = det.get(k)
        if v in (None, "", [], {}):
            gaps.append(k)
    eb = det.get("evidence_basis") or {}
    if not eb.get("user_evidence_ids"):
        gaps.append("evidence_basis.user_evidence_ids")
    if "design_assumptions" not in det:
        gaps.append("design_assumptions")
    return gaps


def vague_dr(det: dict) -> bool:
    """R02: a DR without a meaningful design behaviour or observable verification cannot make a UR FULL."""
    return not (str(det.get("system_behavior") or "").strip() and (det.get("verification_criteria") or det.get("verification")))


def track_problems(track: dict, dr_dets: dict, supporting: list) -> list:
    """Validate one UR's four coverage tracks. FULL needs at least one supporting DR that is not vague (and it never
    needs proven feasibility or effectiveness); the four tracks are kept apart."""
    errs = []
    if track.get("requirement_coverage") not in COVERAGE:
        errs.append(f"requirement_coverage must be one of {COVERAGE}")
    if track.get("technical_feasibility") not in FEASIBILITY:
        errs.append(f"technical_feasibility must be one of {FEASIBILITY}")
    if track.get("specification_completeness") not in SPEC_COMPLETE:
        errs.append(f"specification_completeness must be one of {SPEC_COMPLETE}")
    if track.get("product_effectiveness") not in EFFECTIVENESS:
        errs.append(f"product_effectiveness must be one of {EFFECTIVENESS}")
    if track.get("requirement_coverage") == "FULL":
        good = [r for r in supporting if r in dr_dets and not vague_dr(dr_dets[r])]
        if not good:
            errs.append("FULL needs a supporting DR with a stated system behaviour and verification criteria")
    return errs


# ------------------------------------------------------------------------------------------------ R04 stage A / B
def stage_ab(env2: dict, need_ids, active, recheck_candidates: list, agent_disagreements: list | None = None) -> dict:
    """Stage A: every valid UR x DR pair carries a value (0 = assessed, none positive; null = not assessed, never 0).
    Stage B: pairs selected for deeper review (the existing deterministic reasons plus agent disagreements)."""
    need_ids, active = set(need_ids), set(active)
    cells = assessed = zero = pos = null = 0
    for r in env2.get("requirements") or []:
        if r.get("requirement_id") not in active:
            continue
        have = {x.get("need_id"): x.get("strength") for x in r.get("relations") or []}
        for nid in need_ids:
            cells += 1
            if nid not in have or have[nid] is None:
                null += 1
            else:
                assessed += 1
                if have[nid] == 0:
                    zero += 1
                else:
                    pos += 1
    b = {}
    for c in recheck_candidates or []:
        key = f"{c['requirement_id']}|{c['need_id']}"
        b.setdefault(key, set()).update(c.get("reasons") or [])
    for key in agent_disagreements or []:
        b.setdefault(key, set()).add("agent_disagreement")
    return {"stage_a": {"valid_pairs": cells, "assessed": assessed, "zero": zero, "positive": pos, "not_assessed_null": null,
                        "complete": null == 0, "no_positive_quota": True},
            "stage_b": {"selected": len(b), "pairs": {k: sorted(v) for k, v in sorted(b.items())}}}


# ------------------------------------------------------------------------------------------------ R05 / R06 k review
PILOT_CASE_ROLES = ("pilot", "calibration")


def k_review_policy(config: dict | None, development: bool) -> dict:
    """R06. Pilot / calibration cases keep researcher review of ALL k. Sandbox simulations are allowed only when labelled
    SIMULATED. Selective review (formal operation) exists only after pilot calibration and a recorded researcher
    approval (`k_review_policy` in the config naming a decision id); no numeric escalation threshold is invented."""
    cfg = config or {}
    role = cfg.get("case_role")
    sel = cfg.get("k_review_policy") if isinstance(cfg.get("k_review_policy"), dict) else None
    selective_ok = bool(sel and sel.get("mode") == "selective" and str(sel.get("decision_id") or "").strip()
                        and str(sel.get("approved_by") or "").strip())
    if development:
        mode = "all_k_simulated_allowed"
    elif role in PILOT_CASE_ROLES or not selective_ok:
        mode = "all_k_researcher_review"
    else:
        mode = "selective_after_calibration"
    return {"mode": mode, "case_role": role, "selective_approved": selective_ok,
            "escalation_triggers": ["evidence_insufficient", "rationale_contradictory", "important_need_underestimated",
                                    "agent_judgments_disagree", "result_sensitive_to_rating", "exceeds_agent_authority"],
            "numeric_threshold": None,
            "note_zh": "試行與校準案例：所有 k 由研究者逐項審查；沙盒模擬決定須標示 SIMULATED；選擇性審查須待試行校準並經研究者核准，"
                       "不自訂數值門檻。"}


def k_review_status(k_used: list, human_importance: list, development: bool, fork_at: str | None = None) -> dict:
    """How many k values rest on a person's review. A record written inside a pilot sandbox after its fork, or by a
    simulated role, is a SIMULATED review (counted apart): it tests the workflow, it is not the researcher's review."""
    from . import evaluation_mode as em
    human = {}
    for r in human_importance or []:
        human[r.get("need_id")] = r
    real = sim = ai_only = 0
    rows = []
    for r in k_used or []:
        h = human.get(r.get("need_id"))
        if h is None:
            st = "ai_candidate_or_rule"
            ai_only += 1
        elif em.is_simulated_decision({"reviewer_role": h.get("reviewer_role") or h.get("rater_role")}) or (
                fork_at and str(h.get("rated_at") or "") > str(fork_at)):
            st = "simulated_review"
            sim += 1
        else:
            st = "researcher_review"
            real += 1
        placeholder = bool(h and h.get("provenance") == "human_entry" and h.get("ai_candidate_score") is None
                           and "研究者規則" in str(h.get("review_note") or ""))
        if placeholder and st == "researcher_review":
            # Round 6 (AUDIT 20): a researcher DECISION exists (the placeholder rule), but it is not a researcher REVIEW of an
            # evidence-derived k; it is counted apart so "33/33 reviewed" can never be read as 33 evidence-based reviews
            st = "researcher_rule_placeholder"
            real -= 1
        rows.append({"need_id": r.get("need_id"), "k": r.get("score"), "review": st,
                     "provenance": (h or {}).get("provenance"), "rule_placeholder": placeholder})
    return {"n": len(rows), "researcher_review": real, "simulated_review": sim, "no_person_review": ai_only,
            "rule_placeholder": sum(1 for x in rows if x["rule_placeholder"]), "rows": rows}


# ------------------------------------------------------------------------------------------------ R01 lineage
LINEAGE_KEYS = ("split_from", "merged_from", "history")


def split_problems(cand: dict, ur_ids: set, evidence: dict) -> list:
    """R01 checks for one split / merge candidate: independent objectives each with evidence, classification kept in
    both levels, duplicate check, and a FRESH k assessment per child (never a copy / division / average of the parent)."""
    errs = []
    parent = cand.get("need_id")
    if parent not in ur_ids:
        errs.append(f"unknown parent UR {parent!r}")
    verdict = cand.get("verdict")
    if verdict not in ("split_recommended", "keep_single", "uncertain_keep_candidate"):
        errs.append("verdict must be split_recommended / keep_single / uncertain_keep_candidate")
    objs = cand.get("independent_objectives") or []
    if verdict in ("split_recommended", "uncertain_keep_candidate"):
        if len(objs) < 2:
            errs.append("a split candidate lists at least two independent objectives")
        for i, o in enumerate(objs):
            if not str(o.get("objective") or "").strip():
                errs.append(f"independent_objectives[{i}].objective is empty")
            if not o.get("evidence_ids"):
                errs.append(f"independent_objectives[{i}] needs Evidence IDs")
            miss = sorted(e for e in o.get("evidence_ids") or [] if e not in evidence)
            if miss:
                errs.append(f"independent_objectives[{i}]: unknown evidence {miss}")
            cl = o.get("classification") or {}
            if not cl.get("experience_level") or not cl.get("design_category"):
                errs.append(f"independent_objectives[{i}] keeps the two-level classification (experience_level, design_category)")
        ks = cand.get("k_reassessment") or []
        if len(ks) != len(objs):
            errs.append("k_reassessment answers every child objective independently")
        for i, kk in enumerate(ks):
            if kk.get("proposed_k") is not None and (isinstance(kk.get("proposed_k"), bool) or kk.get("proposed_k") not in (1, 2, 3, 4, 5)):
                errs.append(f"k_reassessment[{i}].proposed_k must be 1-5 or null")
            if kk.get("proposed_k") is not None and not str(kk.get("rationale") or "").strip():
                errs.append(f"k_reassessment[{i}] states the consequence-based rationale")
            if kk.get("method") in ("copied", "divided", "averaged", "summed"):
                errs.append("k is never copied, divided, averaged or summed from the parent")
    if not isinstance(cand.get("duplicate_check"), dict):
        errs.append("duplicate_check (semantic duplication / double counting) is required")
    return errs


# ------------------------------------------------------------------------------------------------ R10 integrated HoQ
def hoq_scope(env2: dict, active: list, need_ids: list, info: dict | None = None) -> dict:
    """R10: one case = one integrated House of Quality. No UR / DR count cap of any kind; one matrix, one normalisation
    scope (Q is min-max over ALL active DRs), one comparable DR ranking."""
    return {"n_ur": len(need_ids), "n_dr": len(active), "ur_cap": None, "dr_cap": None, "replacement_cap": None,
            "matrix_cells": len(need_ids) * len(active), "normalization_scope": "all_active_DRs_of_the_case",
            "independent_thematic_houses": False,
            "note_zh": "一案一個整合品質屋：全部有效 UR／DR 在同一矩陣、同一正規化範圍、可比較的 DR 總排序；"
                       "大型矩陣只用續頁呈現，不拆成各自正規化的主題品質屋；完整資料在 Excel。"}


NUMERIC_CAP_RE = re.compile(r"(UR|DR)\s*(?:<=|≤)\s*\d+")
