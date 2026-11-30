"""G2 audit (v0.10.10-dev: plus R01-R14 sections, see audit_v01010.py): unresolved G2 issues, UR coverage, UR importance k, the QFD relation matrix, DR-DR conflicts and mandatory
design reviews (engine 0.11.0, handbook v0.10.9-dev, RD-V0109-20261122).

Three layers, kept apart (domain agents propose, the quality checker independently re-checks, people decide):

  1. deterministic(view, info)  read-only facts from the run: every open G2 issue with its UR / DR / Evidence IDs and
                                category; partial URs with their supporting DRs; the k distribution with each k's
                                source (AI candidate accepted / researcher rule / override); the matrix profile
                                (0 = assessed no positive relation, null = not assessed, never converted) and the cells
                                that deserve an independent re-check (zero cells whose DR and UR share evidence,
                                positive cells argued as indirect, and the special-review cells derived from the active case); conflict and
                                mandatory-review states; the translation-chain completeness of every DR; the DR-count
                                policy. Nothing is scored, nothing is changed, no quota or threshold is applied.
  2. packets(run_dir)           task packets for three of the seven agents (Claude Code subagents, no API):
                                  smpf-qfd-translator   audit_g2           issue corrections, coverage gaps, relation
                                                                           re-assessment, conflicts, mandatory reviews
                                  smpf-need-structurer  audit_importance   consequence-based k re-assessment
                                  smpf-quality-checker  audit_recheck      independent re-check of the two proposals
                                (the external-transfer guard runs on every packet before anything is written)
  3. ingest(run_dir)            validates each output deterministically (Evidence IDs exist, values on the approved
                                scales, quotations verbatim) and stores it as a PROPOSAL; the merged record
                                audit/g2/proposals is what the exports show. A proposal changes nothing: an approved
                                value changes only through a recorded decision (post_run_correction.py; in DEVELOPMENT
                                mode a SIMULATED development decision may test that path, labelled as such).
"""
from __future__ import annotations

import json
from pathlib import Path

from . import (audit_v01010, conflicts, csi, dependency, evaluation_mode, importance, mandatory_review, rules_v01010,
               rules_v0107, rules_v0108)
from . import integrity as integ
from .util import now_iso, read_json, sha256_obj
from .views import current_approval, slim_evidence

VERSION = "G2-AUDIT-v0.10.10-dev"
KEYS = {"qfd_translator": "audit/g2/qfd_translator", "need_structurer": "audit/g2/need_structurer",
        "quality_checker": "audit/g2/quality_checker", "quality_verifier": audit_v01010.VERIFY_KEY}
MERGED_KEY = "audit/g2/proposals"
TASKS = {"qfd_translator": "audit_g2", "need_structurer": "audit_importance", "quality_checker": "audit_recheck",
         "quality_verifier": audit_v01010.VERIFY_TASK}
SUBAGENTS = {"qfd_translator": "smpf-qfd-translator", "need_structurer": "smpf-need-structurer",
             "quality_checker": "smpf-quality-checker", "quality_verifier": "smpf-quality-checker"}
CATEGORIES = ("evidence_attribution", "requirement_translation", "incomplete_ur_coverage", "qfd_relationship_strength",
              "unverified_design_assumption", "conflicting_design_requirements", "missing_human_decision")
CATEGORY_ZH = {"evidence_attribution": "證據歸屬", "requirement_translation": "需求轉譯", "incomplete_ur_coverage": "UR 覆蓋不完整",
               "qfd_relationship_strength": "QFD 關係強度", "unverified_design_assumption": "未驗證設計假設",
               "conflicting_design_requirements": "設計要求衝突", "missing_human_decision": "缺人工決定"}
GAP_TYPES = ("new_dr", "revise_dr", "additional_verification_criteria", "additional_evidence",
             "design_scope_exception", "no_gap")
GAP_ZH = {"new_dr": "新增 DR", "revise_dr": "修訂既有 DR", "additional_verification_criteria": "補驗收條件",
          "additional_evidence": "需補充證據", "design_scope_exception": "核准的設計範圍例外", "no_gap": "無缺口"}
RELATION_BASIS = ("direct_user_need", "indirect_reasonable_design_relationship", "unsupported_assumption")
RELATION_BASIS_ZH = {"direct_user_need": "直接表達的使用者需求", "indirect_reasonable_design_relationship": "間接但合理的設計關係",
                     "unsupported_assumption": "未獲支持的情緒結果假設"}
RISK_STATUS = ("confirmed", "hypothetical")
VERDICTS = ("agree", "disagree", "uncertain")
AUTO = ("automatic", "human_review")
WRITER = {"quality_verifier": "quality_checker"}  # the verification is the Quality Checking agent's own record
CODE_CATEGORY = {
    "IC_DESIGN_ASSUMPTION_UNCONFIRMED": "unverified_design_assumption", "SPEC_VALUE_WITHOUT_BASIS": "unverified_design_assumption",
    "DR_TECHNICAL_ASSUMPTION_UNVERIFIED": "unverified_design_assumption",
    "IC_UR_PARTIAL": "incomplete_ur_coverage", "COVERAGE_GAP": "incomplete_ur_coverage",
    "COVERAGE_ASPECT_GAP": "incomplete_ur_coverage", "IC_UR_UNADDRESSED": "incomplete_ur_coverage",
    "IC_COVERAGE_UNCERTAIN": "incomplete_ur_coverage", "IC_COVERAGE_RECHECK": "incomplete_ur_coverage",
    "RELATION_ZERO_REVIEW": "qfd_relationship_strength", "RELATION_REASON_MISSING": "qfd_relationship_strength",
    "RELATION_NOTE_INCOMPLETE": "qfd_relationship_strength", "RELATION_EVIDENCE_OFF_CHAIN": "evidence_attribution",
    "IC_QUOTE_NOT_IN_EVIDENCE": "evidence_attribution", "IC_QUOTE_SOURCE_MISATTRIBUTED": "evidence_attribution",
    "IC_EVIDENCE_NOT_FOUND": "evidence_attribution", "DR_USER_EVIDENCE_MISSING": "evidence_attribution",
    "ROOF_HIGH_RISK": "conflicting_design_requirements", "AGENT_REPORTED_CONFLICT": "conflicting_design_requirements",
    "DR_CHAIN_INCOMPLETE": "requirement_translation", "SEMANTIC_QC_VAGUE_REQUIREMENT": "requirement_translation",
    "IMPORTANCE_AI_ABSTAIN": "missing_human_decision", "MANDATORY_REVIEW_ACK": "missing_human_decision",
}
SPECIAL_CELL_COUNT = 3  # Round 7: the special-review cells are DERIVED from the active case (never hard-coded ids of another case)


def special_cells(env2: dict, active, calc2: dict, n: int = SPECIAL_CELL_COUNT) -> list:
    """The n positive relation cells of the CURRENT case with the largest k x r (ties by strength, then ids): the cells whose
    value moves the ranking most, so they get an independent re-check. Derived from the run's own data; no other case's ids."""
    kmap = {r["need_id"]: r.get("score") for r in calc2.get("importance_used") or []}
    cells = []
    for r in env2.get("requirements") or []:
        if r["requirement_id"] not in set(active):
            continue
        for x in r.get("relations") or []:
            s = x.get("strength") or 0
            if s > 0:
                cells.append(((kmap.get(x["need_id"]) or 1) * s, s, r["requirement_id"], x["need_id"]))
    cells.sort(key=lambda c: (-c[0], -c[1], c[2], c[3]))
    return [[c[2], c[3]] for c in cells[:n]]


class AuditError(ValueError):
    pass


def _get(view, key, version=None):
    try:
        return view.get(key, version)
    except Exception:  # noqa: BLE001
        return None


def _basis(view):
    ap1, ap2 = current_approval(view, "G1"), current_approval(view, "G2")
    if not ap1 or not ap2:
        raise AuditError("the G2 audit needs current G1 and G2 approvals")
    env1 = _get(view, ap1["needs_ref"]["key"], ap1["needs_ref"]["version"]) or {}
    env2 = _get(view, ap2["requirements_ref"]["key"], ap2["requirements_ref"]["version"]) or {}
    calc2 = _get(view, ap2["calc_ref"]["key"], ap2["calc_ref"]["version"]) or {}
    approved = set(ap1.get("approved_need_ids") or [])
    needs = [n for n in env1.get("needs") or [] if n.get("need_id") in approved]
    active = list(ap2.get("active_requirement_ids") or [])
    return ap1, ap2, env1, env2, calc2, needs, active


def _k_sources(view, calc2) -> dict:
    out = {}
    for r in calc2.get("importance_used") or []:
        note = str(r.get("review_note") or r.get("source_or_protocol") or "")
        if r.get("provenance") == "ai_candidate_accepted":
            src = "ai_candidate_accepted"
        elif r.get("provenance") == "human_entry" and r.get("ai_candidate_score") is None and "研究者規則" in note:
            src = "researcher_rule_placeholder"
        elif r.get("provenance") == "human_entry":
            src = "human_override"
        else:
            src = r.get("provenance") or "unknown"
        out[r["need_id"]] = {"k": r["score"], "source": src, "note": note[:300],
                             "ai_candidate_score": r.get("ai_candidate_score")}
    return out


def deterministic(view, info: dict) -> dict:
    from . import issue_registry
    ap1, ap2, env1, env2, calc2, needs, active = _basis(view)
    ev = {e["evidence_id"]: e for e in _get(view, "input/evidence") or []}
    need_by = {n["need_id"]: n for n in needs}
    reqs = {r["requirement_id"]: r for r in env2.get("requirements") or [] if r["requirement_id"] in active}
    det = {d["requirement_id"]: d for d in env2.get("dr_details") or [] if isinstance(d, dict)}
    notes = {(x["requirement_id"], x["need_id"]): x for x in env2.get("relation_notes") or []}
    ic = integ.current_integrity(view, info)
    reg = issue_registry.build_registry(view, ic)
    # 1. open G2 issues
    issues = []
    for it in reg["items"]:
        if it["gate"] != "G2" or it["status"] != "unresolved":
            continue
        cur = (it.get("current_integrity") or {}).get("detail") or {}
        rid = next((a for a in it["affected"] if a.startswith("DR")), None)
        urs = sorted({x["need_id"] for x in (reqs.get(rid) or {}).get("relations") or [] if (x.get("strength") or 0) > 0}) \
            if rid else [a for a in it["affected"] if a.startswith("UR")]
        d = det.get(rid) or {}
        issues.append({"issue_id": it["issue_id"], "code": it["code"], "subject": it["subject"], "requirement_id": rid,
                       "need_ids": urs, "category": CODE_CATEGORY.get(it["code"], "missing_human_decision"),
                       "stage": "stage2 (G2)", "problem": it["problem"],
                       "assumption_index": cur.get("assumption_index"), "assumption": cur.get("assumption"),
                       "assumption_status": cur.get("status"),
                       "evidence_ids": sorted(set(cur.get("evidence_ids") or []) | set(cur.get("counter_evidence_ids") or [])),
                       "counter_evidence_ids": cur.get("counter_evidence_ids") or [],
                       "dr_user_evidence_ids": ((d.get("evidence_basis") or {}).get("user_evidence_ids") or []),
                       "history": {"first_seen": it.get("first_seen"), "occurrences": it.get("occurrences"),
                                   "human_decisions": len(it.get("human_decisions") or [])}})
    # 2. coverage
    cov = []
    for c in env2.get("coverage") or []:
        if c.get("status") in ("full", None):
            continue
        nid = c["need_id"]
        sup = []
        for rid in c.get("supporting_requirement_ids") or []:
            s = next((x.get("strength") for x in (reqs.get(rid) or {}).get("relations") or [] if x["need_id"] == nid), None)
            sup.append({"requirement_id": rid, "strength": s, "core_name": (det.get(rid) or {}).get("core_name")})
        cov.append({"need_id": nid, "text": (need_by.get(nid) or {}).get("text"), "status": c["status"],
                    "evidence_ids": (need_by.get(nid) or {}).get("evidence_ids") or [], "supporting": sup,
                    "gap": c.get("gap"), "disposition_proposal": c.get("disposition_proposal")})
    # 3. importance
    ks = _k_sources(view, calc2)
    dist = {str(k): sum(1 for x in ks.values() if x["k"] == k) for k in range(1, 6)}
    # 4. relation matrix
    prof = rules_v0108.matrix_profile(env2, need_by, set(active))
    ur_ev = {n["need_id"]: set(n.get("evidence_ids") or []) for n in needs}
    special = special_cells(env2, active, calc2)
    recheck = []
    for rid, r in sorted(reqs.items()):
        d_ev = set(((det.get(rid) or {}).get("evidence_basis") or {}).get("user_evidence_ids") or []) | set(r.get("evidence_ids") or [])
        linked = set(r.get("linked_need_ids") or []) | set((det.get(rid) or {}).get("primary_need_ids") or []) \
            | set((det.get(rid) or {}).get("secondary_need_ids") or [])
        for x in r.get("relations") or []:
            nid, s = x["need_id"], x.get("strength")
            if nid not in need_by:
                continue
            shared = sorted(d_ev & ur_ev.get(nid, set()))
            note = notes.get((rid, nid))
            reasons = []
            if [rid, nid] in special:
                reasons.append("special_review")
            if s == 0 and shared:
                reasons.append("zero_with_shared_evidence")
            if s == 0 and nid in linked:
                reasons.append("zero_but_listed_as_linked")
            if s and s > 0 and note and ("間接" in str(note.get("strength_rationale")) + str(note.get("reason"))):
                reasons.append("positive_argued_as_indirect")
            if s and s > 0 and note is None:
                reasons.append("positive_without_note")
            if reasons:
                recheck.append({"requirement_id": rid, "need_id": nid, "strength": s, "reasons": reasons,
                                "shared_evidence_ids": shared, "note": note})
    # 5. translation chain completeness and the DR count policy
    chain = []
    for rid in sorted(reqs):
        d = det.get(rid) or {}
        tech = (d.get("evidence_basis") or {}).get("technical_assumptions") or []
        chain.append({"requirement_id": rid, "core_name": d.get("core_name"),
                      "has_functional_objective": bool(d.get("functional_objective")),
                      "has_principal_requirement": bool(d.get("principal_requirement")),
                      "verification_criteria": d.get("verification_criteria") or [],
                      "primary_need_ids": d.get("primary_need_ids") or [],
                      "unverified_technical_assumptions": [t.get("assumption") for t in tech
                                                           if isinstance(t, dict) and t.get("status") == "unverified"],
                      "design_assumptions": [{"assumption": a.get("assumption"), "status": a.get("status")}
                                             for a in d.get("design_assumptions") or []]})
    rules = (info.get("config") or {}).get("handbook_rules")
    dr_policy = {"active_drs": len(active), "rule_set": rules,
                 "dr_limit": None if rules_v0108.is_v0108(info.get("config")) else (
                     rules_v0107.DR_LIMIT if rules_v0107.is_v0107(info.get("config")) else None),
                 "decision": "RD-V0108-DRLIMIT（研究者 2026-11-21 選「取消 v0.10.8 的 DR 上限並拆開」）",
                 "status_zh": ("v0.10.8 起不設 DR 數量上限（研究者指示；手冊 v0.10.8 本身仍待研究者核定）。"
                               "歷史 DR≤25 只適用 v0.10.7 Run，不得為了符合舊上限刪除有效 DR。")}
    mode_dev = evaluation_mode.for_run(info, view)["mode"] == evaluation_mode.DEVELOPMENT
    cstates = conflicts.states(view)
    r1010 = audit_v01010.facts(view, info, env2, calc2, needs, active, reg, cstates, recheck,
                               _get(view, "human/importance") or [], mode_dev,
                               ur_details=env1.get("ur_details"))
    return {"version": VERSION, "built_at": now_iso(), "run_id": info.get("run_id"),
            "rules_v01010": r1010,
            "evaluation_mode": evaluation_mode.for_run(info, view)["mode"],
            "basis": {"approved_G1": ap1.get("needs_ref"), "approved_G2": ap2.get("requirements_ref"),
                      "calc": ap2.get("calc_ref")},
            "issues": issues, "coverage": cov,
            "importance": {"by_need": ks, "distribution": dist,
                           "k1": sorted(n for n, x in ks.items() if x["k"] == 1),
                           "k1_placeholder": sorted(n for n, x in ks.items() if x["k"] == 1
                                                    and x["source"] == "researcher_rule_placeholder"),
                           "note_zh": "k 只依未滿足後果判斷；提及頻率只是佐證；不得為分散而人為分配到五個等級。"},
            "relations": {"profile": prof, "recheck_candidates": recheck, "special_cells": special,
                          "zero_share": (prof["zero"] / prof["cells"]) if prof["cells"] else None,
                          "note_zh": "0＝已評估且確認無正向關係；null＝未評估；null 永不轉為 0；不設非零配額。"},
            "negative_impacts": env2.get("negative_impacts") or [],
            "conflicts": cstates, "mandatory_reviews": mandatory_review.states(view),
            "translation_chain": chain, "dr_count_policy": dr_policy,
            "registry_counts": reg["counts"], "governance_counts": reg.get("governance_counts")}


# ------------------------------------------------------------------------------------------------ packets
QFD_INSTRUCTIONS = """你是 SMPF–MAS 的 QFD 需求轉譯代理（smpf-qfd-translator），本任務是 G2 稽核（audit_g2），只提出**提案**，不決定、不核准、不改任何已核准值。
只依封包內的授權證據（evidence）；每個判斷都要附 Evidence ID；引號內只放證據原文逐字；技術假設與使用者證據必須分開寫。
不得捏造證據、技術規格、受訪者評分或人工核准。輸出寫成 JSON 到 output_path。任何文字欄位不得出現連續 8 位以上數字。

任務：
1. issues：對封包 issues 的每一項（目前未解決的 G2 議題），找出對應的 UR、DR、Evidence ID 與分析階段，判斷類別
   （evidence_attribution / requirement_translation / incomplete_ur_coverage / qfd_relationship_strength /
   unverified_design_assumption / conflicting_design_requirements / missing_human_decision），回到原始證據檢查，
   提出有證據的修正提案，並標明 handling：automatic（只有不改研究內容的機械性修正，例如狀態與其本身證據不一致）
   或 human_review（任何研究判斷）。設計假設若證據只部分支持，提案不得把它升為 supported；可提出要補的驗證或證據。
2. coverage：對每個 partial UR 說明完整意涵、已回應的部分、缺少的元件、缺口類型
   （new_dr / revise_dr / additional_verification_criteria / additional_evidence / design_scope_exception / no_gap），
   保留使用者需求之間的正當差異，不得把無關需求硬塞進同一個 DR。若提新 DR 或修訂，要依
   Evidence → 結構化需求 → 功能目標 → 具體設計要求 → 驗收條件 的鏈，寫出一個主要目標與可觀察的驗收條件。
3. relation_rechecks：對 recheck_candidates 每格，依實際設計機制與 r 錨點（0/1/3/5/7/9）重新評估，給 proposed_strength
   （與現值相同代表維持）與 basis（direct_user_need / indirect_reasonable_design_relationship / unsupported_assumption）。
   0＝已評估確認無正向關係；不要因為想讓矩陣變密而加分；不設任何非零配額；負面影響另列，不進正向矩陣。
   特別審查封包 special_cells 列出的格（依本案現行資料選出、對排名影響最大的正向關係；現值見封包）：區分直接表達的需求、間接但合理的設計關係、
   以及對結果未獲支持的假設；不得預設維持或預設降低。
4. conflicts：對封包 conflicts 每一組（特別是封包 engine_high_impact 為 true 的衝突；引擎只把屋頂關係為強負相關者標為高影響，這是引擎的標記，與你的語意判斷不同），說明衝突的實際來源、
   哪些是證據上的衝突、哪些是技術推論、相關使用情境、可行的實作替代方案、運作上的優先規則、能否以模式或條件共存，
   以及仍待決的決定；你自己認為影響重大（例如涉及安全、隱私或不可逆後果）者標 high_impact true，這是你的語意標記，不會自動變成阻擋；
   引擎另行以 engine_high_impact 決定阻擋。確認衝突存在不等於解決。
5. mandatory_reviews：對每個強制審查（隱私／安全／無障礙）寫出設計風險、可能影響、適用的審查準則、
   risk_status（confirmed＝證據已顯示；hypothetical＝推論）、合理的緩解措施、需要的決定權責。不得替覆核者做結論。
6. dr_count_review：依最新手冊檢查封包 drs 列出的每一項有效 DR（數量以封包為準）是否都有一個清楚的主要目標與可觀察驗收條件，指出需拆分或合併者；
   歷史 DR≤25 上限不得作為刪除有效 DR 的理由。

輸出 JSON：{"issues":[{"issue_id","category","need_ids","requirement_id","evidence_ids","evidence_check","proposal",
"proposed_change":{"type":"assumption_status|dr_detail|relation|coverage|evidence|none","detail":{...}},"handling":"automatic|human_review","rationale"}],
（proposed_change.detail 的結構：assumption_status → {"assumption_index":整數,"status":"supported|partly_supported|needs_evidence","evidence_ids":[只能刪減，不能新增支持證據],"counter_evidence_ids":[...]}；
 dr_detail → {"requirement_id":"DRxx", 只含要改的欄位："functional_objective"|"observable_result"|"verification_criteria":[...]|"open_points"}；
 coverage → {"need_id":"URxx","status":"partial|unaddressed|uncertain","gap":text}；其他類型寫文字說明即可。）
"coverage":[{"need_id","intended_meaning","addressed","missing_components","gap_type","proposal","proposed_dr":null|{"functional_objective","principal_requirement","verification_criteria":[...],"technical_assumptions":[...]},"evidence_ids","preserve_differences"}],
"relation_rechecks":[{"requirement_id","need_id","current_strength","proposed_strength","basis","dr_mechanism","ur_objective","rationale","evidence_ids","negative_effect":null|text}],
"conflicts":[{"pair":"DRa~DRb","source","evidence_vs_inference","scenarios":[...],"alternatives":[...],"priority_rule","coexistence","open_decision","high_impact","evidence_ids"}],
"mandatory_reviews":[{"requirement_id","category","risk","impact","review_criteria":[...],"risk_status","mitigations":[...],"decision_authority","evidence_ids"}],
"dr_count_review":{"each_dr_one_principal_objective":true|false,"split_or_merge_candidates":[...],"note"},
"uncertainties":[...]}"""

IMPORTANCE_INSTRUCTIONS = """你是 SMPF–MAS 的需求結構化代理（smpf-need-structurer），本任務是 G2 稽核的 UR 重要度 k 重新評估（audit_importance），只提出**提案**。
k 為整數 1–5（錨點見 k_rubric，候選、未校準）。k 依「UR 未被滿足時的後果」判斷：功能／任務（functional）、操作／流程（operational）、
心理支持（psychological_support）。提及頻率只是佐證，不得直接換算；不得為了分散而人為分配到五個等級；證據不足時棄權（proposed_k null 並寫 abstain_reason）。
目前有多項 k=1；其中標為 researcher_rule_placeholder 的是研究者先前因代理棄權而設的佔位規則，不是證據推出的值，請逐項回到證據重新判斷。
每一項都要附 Evidence ID（必須是該 UR 自己的證據），引號內只放證據原文逐字。任何文字欄位不得出現連續 8 位以上數字。
輸出 JSON 到 output_path：{"importance":[{"need_id","current_k","proposed_k":1-5|null,"abstain_reason":null|text,
"consequences":{"functional":text|null,"operational":text|null,"psychological_support":text|null},"evidence_ids":[...],
"rationale","disputed":true|false}],"uncertainties":[...]}。對所有 UR 都要回覆（維持現值也要寫理由）。"""

RECHECK_INSTRUCTIONS = """你是 SMPF–MAS 的品質檢核代理（smpf-quality-checker），本任務是 G2 稽核的獨立覆核（audit_recheck）。
你獨立檢查另外兩個代理的提案，不改任何答案，只給判定：agree / disagree / uncertain，附理由與 Evidence ID。
重點：有爭議或不確定的關係值（特別是 special_cells 的各格）、k 的變更、覆蓋缺口類型、衝突處理與強制審查的 risk_status（confirmed vs hypothetical）。
檢查引文是否為證據原文逐字、是否把技術推論當成使用者證據、是否為了分散或加密矩陣而改值。任何文字欄位不得出現連續 8 位以上數字。
必須覆核：proposals.qfd_translator 的每一項 issues、coverage、conflicts、mandatory_reviews；relation_rechecks 中提案值與現值不同者、
special_cells 的各格，以及所有現值為正的格；proposals.need_structurer 中提案值與現值不同者，以及現值來源為 researcher_rule_placeholder 的每一項。
ref 的寫法（必須完全一致）：issue → 議題ID（如 QI-G2-6155C8E6）；relation → "DRxx|URyy"；importance → "URxx"；coverage → "URxx"；
conflict → "DRa~DRb"（編號小的在前）；mandatory_review → "MR-DRxx"。
輸出 JSON 到 output_path：{"verdicts":[{"kind":"relation|importance|coverage|conflict|mandatory_review|issue","ref","verdict","reason","evidence_ids"}],"summary","uncertainties":[...]}。"""


QFD_INSTRUCTIONS = QFD_INSTRUCTIONS + audit_v01010.QFD_ADD
IMPORTANCE_INSTRUCTIONS = IMPORTANCE_INSTRUCTIONS + audit_v01010.IMPORTANCE_ADD
RECHECK_INSTRUCTIONS = RECHECK_INSTRUCTIONS + audit_v01010.RECHECK_ADD
VERIFY_INSTRUCTIONS = audit_v01010.VERIFY_INSTRUCTIONS


def _packet_safe(obj):
    """Floats rounded to 6 places (a float such as 0.0445075757575 is a digit run the external-transfer guard reads as
    a possible identifier); evidence text is never altered - the guard still checks it."""
    if isinstance(obj, float):
        return round(obj, 6)
    if isinstance(obj, dict):
        return {k: _packet_safe(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_packet_safe(v) for v in obj]
    return obj


def _packet_dir(run_dir: Path, agent: str, inputs: dict) -> Path:
    return run_dir / "agent_tasks" / f"audit__{agent}__{TASKS[agent]}__{sha256_obj(inputs)[:8]}"


def _common_inputs(view, info) -> tuple[dict, list]:
    ap1, ap2, env1, env2, calc2, needs, active = _basis(view)
    ev_all = {e["evidence_id"]: e for e in _get(view, "input/evidence") or []}
    det = {d["requirement_id"]: d for d in env2.get("dr_details") or [] if isinstance(d, dict)}
    used = set()
    for n in needs:
        used |= set(n.get("evidence_ids") or [])
    for r in env2.get("requirements") or []:
        if r["requirement_id"] in active:
            used |= set(r.get("evidence_ids") or [])
    used = sorted(e for e in used if e in ev_all)
    urs = [{k: n.get(k) for k in ("need_id", "text", "evidence_ids", "experience_level", "design_category")} for n in needs]
    drs = []
    for r in env2.get("requirements") or []:
        if r["requirement_id"] not in active:
            continue
        d = det.get(r["requirement_id"]) or {}
        drs.append({"requirement_id": r["requirement_id"], "requirement_text": r.get("requirement_text"),
                    "linked_need_ids": r.get("linked_need_ids"),
                    "positive_relations": {x["need_id"]: x["strength"] for x in r.get("relations") or []
                                           if (x.get("strength") or 0) > 0},
                    **{k: d.get(k) for k in ("core_name", "functional_objective", "principal_requirement",
                                             "verification_criteria", "observable_result", "design_assumptions",
                                             "evidence_basis", "specification_items", "open_points", "primary_need_ids",
                                             "secondary_need_ids", "trigger_context", "system_behavior")}})
    evidence = [slim_evidence(ev_all[e]) for e in used]
    return {"urs": urs, "drs": drs, "evidence": evidence}, [ev_all[e] for e in used]


def packets(run_dir, agents=("qfd_translator", "need_structurer")) -> list:
    """Write the audit task packets (nothing else). Returns the pending packets."""
    from .agents.backends import transfer_problems
    run_dir = Path(run_dir).resolve()
    info = read_json(run_dir / "run.json")
    info["_run_dir"] = str(run_dir)
    v = integ.ReadOnlyView(run_dir)
    try:
        det = deterministic(v, info)
        common, source = _common_inputs(v, info)
        meta = _get(v, "input/case_meta") or {}
        rules = (_get(v, "rules/method_rules") or {}).get("stage2")
        out = []
        for agent in agents:
            if agent == "qfd_translator":
                inputs = dict(common, issues=det["issues"], coverage=det["coverage"],
                              recheck_candidates=det["relations"]["recheck_candidates"],
                              matrix_profile=det["relations"]["profile"],
                              conflicts=[dict({k: c[k] for k in ("pair", "requirement_ids", "sources", "evidence_ids")},
                                              engine_high_impact=bool(c.get("high_impact")), engine_state=c.get("state"))
                                         for c in det["conflicts"]],
                              mandatory_reviews=[{k: m[k] for k in ("requirement_id", "category", "tag_note")}
                                                 for m in det["mandatory_reviews"]],
                              negative_impacts=det["negative_impacts"], dr_count_policy=det["dr_count_policy"],
                              relation_rules=rules, relation_scale=list(rules_v0108.RELATION_VALUES))
                x = det["rules_v01010"]
                inputs.update(risk_seed=x["risk_seed"], focus_urs=x["focus_urs"], dr_field_gaps=x["dr_field_gaps"],
                              stage_b_pairs=x["stage_ab"]["stage_b"]["pairs"], risk_categories=list(rules_v01010.RISK_CATEGORIES),
                              risk_levels=list(rules_v01010.RISK_LEVELS), coverage_values=list(rules_v01010.COVERAGE),
                              special_cells=det["relations"].get("special_cells") or [],
                              known_open_issue_concept_note="每個 issue 另需 assumption_concept（A–D）")
                instr = QFD_INSTRUCTIONS
            elif agent == "need_structurer":
                imp = det["importance"]["by_need"]
                inputs = dict(common, current_k=imp, k_rubric=rules_v0107.K_RUBRIC,
                              impact_dimensions=list(rules_v0108.IMPACT_DIMENSIONS),
                              k_distribution=det["importance"]["distribution"])
                inputs.pop("drs")
                inputs.update(split_focus=det["rules_v01010"]["split_focus"],
                              dr_titles={d["requirement_id"]: d.get("core_name") for d in common["drs"]},
                              classification_levels={"experience_level": ["本能", "行為", "反思"],
                                                     "design_category": ["造形", "功能", "使用", "情感"]})
                instr = IMPORTANCE_INSTRUCTIONS
            elif agent == "quality_verifier":
                from . import post_run_correction as prc
                ops = [o for o in prc.applied_ops(v) if o.get("verified") and o.get("audit_ref")]
                if not ops:
                    raise AuditError("no applied correction carries an audit reference: nothing to verify")
                inputs = dict(common, applied=[{k: o.get(k) for k in ("audit_ref", "type", "requirement_id", "need_id", "pair",
                                                                       "expect", "set", "rationale", "evidence_ids",
                                                                       "consequences")} for o in ops])
                instr = VERIFY_INSTRUCTIONS
            else:
                props = {a: (_get(v, KEYS[a]) or {}).get("output") for a in ("qfd_translator", "need_structurer")}
                if not all(props.values()):
                    raise AuditError("the independent re-check runs after both proposals were ingested")
                inputs = dict(common, proposals=props, special_cells=det["relations"].get("special_cells") or [],
                              current_k=det["importance"]["by_need"],
                              current_relations={f"{x['requirement_id']}|{x['need_id']}": x["strength"]
                                                 for x in det["relations"]["recheck_candidates"]},
                              issues=[{k: i[k] for k in ("issue_id", "requirement_id", "need_ids", "assumption",
                                                         "assumption_status", "evidence_ids")} for i in det["issues"]],
                              risk_seed=det["rules_v01010"]["risk_seed"], focus_urs=det["rules_v01010"]["focus_urs"])
                instr = RECHECK_INSTRUCTIONS
            inputs = _packet_safe(inputs)
            problems = transfer_problems(inputs, source, meta.get("authorization"))
            if problems:
                raise AuditError(f"external transfer blocked for {agent}: {problems[:3]}")
            d = _packet_dir(run_dir, agent, inputs)
            from . import control
            if control.enabled(run_dir):  # 0.13.0: registered once, never rewritten, claimed before dispatch
                d = _controlled_packet(run_dir, d, agent, info, instr, inputs)
                out.append({"agent": agent, "subagent": SUBAGENTS[agent], "packet_path": str(d / "task.json"),
                            "output_path": str((d / "output.json").resolve()), "answered": (d / "output.json").exists(),
                            "task_id": d.name,
                            "claim_command": f"python -m smpf_mas claim-packet {run_dir} {d.name}"})
                continue
            d.mkdir(parents=True, exist_ok=True)
            pk = {"task_id": d.name, "subagent": SUBAGENTS[agent], "agent_id": agent, "task": TASKS[agent],
                  "case_id": info["case_id"], "audit_version": VERSION, "created_at": now_iso(),
                  "instructions": instr, "inputs": inputs, "inputs_hash": sha256_obj(inputs),
                  "output_path": str((d / "output.json").resolve()), "proposal_only": True}
            (d / "task.json").write_text(json.dumps(pk, ensure_ascii=False, indent=1), encoding="utf-8")
            out.append({"agent": agent, "subagent": SUBAGENTS[agent], "packet_path": str(d / "task.json"),
                        "output_path": pk["output_path"], "answered": (d / "output.json").exists()})
        return out
    finally:
        v.close()


def _controlled_packet(run_dir: Path, base_dir: Path, agent: str, info: dict, instr, inputs) -> Path:
    """0.13.0 (C03/D07): the audit packet for these inputs, or its next technical attempt after an unreadable answer."""
    from . import control
    with control.RunControl(run_dir) as rc:
        base = base_dir.name
        chain = rc.chain(base)
        cur = chain[-1] if chain else None
        if cur is not None and cur["state"] == "technical_exhausted":
            raise AuditError(f"{base}: no usable answer after {control.MAX_TECHNICAL_RETRIES} automatic technical "
                             f"retries; the person grants another attempt with `python -m smpf_mas packet-retry "
                             f"{run_dir} {base} --reason ...`")
        if cur is not None and cur["state"] != "rejected_technical":
            return run_dir / cur["packet_dir"]
        idx = 1 if cur is None else cur["tech_index"] + 1
        d = base_dir if idx == 1 else base_dir.with_name(f"{base}__t{idx}")
        pk = {"task_id": d.name, "subagent": SUBAGENTS[agent], "agent_id": agent, "task": TASKS[agent],
              "case_id": info["case_id"], "audit_version": VERSION, "created_at": now_iso(),
              "instructions": instr, "inputs": inputs, "inputs_hash": sha256_obj(inputs),
              "output_path": str((d / "output.json").resolve()), "proposal_only": True}
        if idx > 1:
            pk.update(technical_attempt=idx, technical_retry_of=cur["task_id"])
        control.write_packet(rc, d, pk, base_id=base, tech_index=idx, kind="g2_audit")
        return d


def pending(run_dir) -> list:
    run_dir = Path(run_dir)
    out = []
    from . import control
    live = None
    if control.enabled(run_dir):  # 0.13.0: closed technical attempts are not listed
        live = {k: v["state"] for k, v in control.status(run_dir)["packets"].items()}
    for d in sorted((run_dir / "agent_tasks").glob("audit__*")):
        if live is not None and live.get(d.name) not in ("pending", "claimed", "consumed"):
            continue
        pk = read_json(d / "task.json")
        out.append({"agent": pk["agent_id"], "subagent": pk["subagent"], "packet_path": str(d / "task.json"),
                    "output_path": pk["output_path"], "answered": (d / "output.json").exists(), "task_id": d.name,
                    "audit_version": pk.get("audit_version")})
    return out


# ------------------------------------------------------------------------------------------------ ingest
def _ids_ok(ids, evidence: dict) -> list:
    return sorted(e for e in ids or [] if e not in evidence)


def validate_output(agent: str, out: dict, evidence: dict, need_ids: set, dr_ids: set, ur_evidence: dict,
                    internal=(), extra_facts: dict | None = None) -> list:
    """internal: the system's own UR / DR wording (repeating it inside quotation marks is a reference, not a
    participant quotation). Any other quoted span must occur verbatim in the case evidence."""
    errs = []
    if not isinstance(out, dict):
        return ["output must be a JSON object"]
    for code, subj, msg, _e, _c in csi.quote_findings(out, evidence, attribution=csi.ATTR_EVIDENCE,
                                                       internal=list(internal)):
        if code in ("QUOTE_NOT_IN_EVIDENCE", "QUOTE_SOURCE_MISATTRIBUTED", "QUOTE_UNATTRIBUTED_NOT_FOUND"):
            errs.append(f"{code} {subj}: {msg}")
    if agent == "qfd_translator":
        for k in ("issues", "coverage", "relation_rechecks", "conflicts", "mandatory_reviews"):
            if not isinstance(out.get(k), list):
                errs.append(f"{k} must be a list")
        for i, x in enumerate(out.get("issues") or []):
            if x.get("category") not in CATEGORIES:
                errs.append(f"issues[{i}].category must be one of {CATEGORIES}")
            if x.get("handling") not in AUTO:
                errs.append(f"issues[{i}].handling must be one of {AUTO}")
            if _ids_ok(x.get("evidence_ids"), evidence):
                errs.append(f"issues[{i}]: unknown evidence {_ids_ok(x.get('evidence_ids'), evidence)}")
        for i, x in enumerate(out.get("coverage") or []):
            if x.get("need_id") not in need_ids:
                errs.append(f"coverage[{i}].need_id unknown")
            if x.get("gap_type") not in GAP_TYPES:
                errs.append(f"coverage[{i}].gap_type must be one of {GAP_TYPES}")
            if _ids_ok(x.get("evidence_ids"), evidence):
                errs.append(f"coverage[{i}]: unknown evidence")
        for i, x in enumerate(out.get("relation_rechecks") or []):
            if x.get("requirement_id") not in dr_ids or x.get("need_id") not in need_ids:
                errs.append(f"relation_rechecks[{i}]: unknown DR / UR")
            if x.get("proposed_strength") not in rules_v0108.RELATION_VALUES:
                errs.append(f"relation_rechecks[{i}].proposed_strength must be one of {rules_v0108.RELATION_VALUES} "
                            "(null is 'not evaluated' and is not a proposal)")
            if x.get("basis") not in RELATION_BASIS:
                errs.append(f"relation_rechecks[{i}].basis must be one of {RELATION_BASIS}")
            if _ids_ok(x.get("evidence_ids"), evidence):
                errs.append(f"relation_rechecks[{i}]: unknown evidence")
        for i, x in enumerate(out.get("mandatory_reviews") or []):
            if x.get("risk_status") not in RISK_STATUS:
                errs.append(f"mandatory_reviews[{i}].risk_status must be one of {RISK_STATUS}")
            if x.get("requirement_id") not in dr_ids:
                errs.append(f"mandatory_reviews[{i}]: unknown DR")
        for i, x in enumerate(out.get("conflicts") or []):
            a, _, b = str(x.get("pair") or "").partition("~")
            if a not in dr_ids or b not in dr_ids:
                errs.append(f"conflicts[{i}].pair must name two active DRs (DRa~DRb)")
    elif agent == "need_structurer":
        seen = set()
        for i, x in enumerate(out.get("importance") or []):
            nid = x.get("need_id")
            seen.add(nid)
            if nid not in need_ids:
                errs.append(f"importance[{i}].need_id unknown")
                continue
            k = x.get("proposed_k")
            if k is None:
                if not str(x.get("abstain_reason") or "").strip():
                    errs.append(f"importance[{i}] ({nid}): an abstention needs abstain_reason")
            elif isinstance(k, bool) or k not in (1, 2, 3, 4, 5):
                errs.append(f"importance[{i}] ({nid}): proposed_k must be an integer 1-5 or null")
            cons = x.get("consequences") or {}
            if set(cons) != set(rules_v0108.IMPACT_DIMENSIONS):
                errs.append(f"importance[{i}] ({nid}): consequences needs exactly {list(rules_v0108.IMPACT_DIMENSIONS)}")
            off = sorted(set(x.get("evidence_ids") or []) - ur_evidence.get(nid, set()))
            if off:
                errs.append(f"importance[{i}] ({nid}): evidence {off} is not this UR's evidence")
            if k is not None and not x.get("evidence_ids"):
                errs.append(f"importance[{i}] ({nid}): a proposed k cites the UR's evidence")
        missing = sorted(need_ids - seen)
        if missing:
            errs.append(f"importance: every UR is answered; missing {missing}")
    elif agent == "quality_checker":
        for i, x in enumerate(out.get("verdicts") or []):
            if x.get("verdict") not in VERDICTS:
                errs.append(f"verdicts[{i}].verdict must be one of {VERDICTS}")
            if x.get("kind") not in audit_v01010.VERDICT_KINDS:
                errs.append(f"verdicts[{i}].kind must be one of {audit_v01010.VERDICT_KINDS}")
        if not isinstance(out.get("verdicts"), list) or not out.get("verdicts"):
            errs.append("verdicts must be a non-empty list")
    errs += audit_v01010.validate_extra(agent, out, evidence, need_ids, dr_ids, ur_evidence, extra_facts)
    return errs


def ingest(run_dir) -> dict:
    """Validate and store every answered audit packet; merge into audit/g2/proposals."""
    from .execlog import ExecutionLog
    from .memory import SharedMemory
    run_dir = Path(run_dir).resolve()
    info = read_json(run_dir / "run.json")
    info["_run_dir"] = str(run_dir)
    v = integ.ReadOnlyView(run_dir)
    try:
        ap1, ap2, env1, env2, calc2, needs, active = _basis(v)
        evidence = {e["evidence_id"]: e for e in _get(v, "input/evidence") or []}
        det = deterministic(v, info)
        have = {a: _get(v, KEYS[a]) for a in KEYS}
    finally:
        v.close()
    need_ids = {n["need_id"] for n in needs}
    ur_ev = {n["need_id"]: set(n.get("evidence_ids") or []) for n in needs}
    results, stored = {}, {}
    from . import control
    controlled = control.enabled(run_dir)
    for p in pending(run_dir):
        if not p["answered"]:
            results[p["agent"]] = "pending"
            continue
        if controlled:  # 0.13.0 (C02-C04, D07): claim / allowlist / generation checks, read-only snapshot
            with control.RunControl(run_dir) as rc:
                res = rc.consume(p["task_id"])
                if res["status"] == "technical":
                    r = rc.reject_technical(p["task_id"], res["reason"], res["output_sha256"])
                    results[p["agent"]] = {"status": "technical_failure", "reason": res["reason"][:300], **r,
                                           "next": "run `g2-audit packets` again for the next technical attempt"
                                           if r["state"] == "rejected_technical" else
                                           "the person decides: python -m smpf_mas packet-retry"}
                    continue
            out = res["payload"]
        else:
            out = json.loads(Path(p["output_path"]).read_text(encoding="utf-8"))
        out.pop("_meta", None)
        internal = [n.get("text") or "" for n in needs] + [r.get("requirement_text") or "" for r in env2.get("requirements") or []]
        for d in env2.get("dr_details") or []:
            internal += [str(d.get(k) or "") for k in ("core_name", "functional_objective", "principal_requirement",
                                                        "observable_result", "system_behavior", "design_objective",
                                                        "trigger_context")]
            internal += [str(x) for x in d.get("verification_criteria") or []]
            internal += [str(a.get("assumption") or "") for a in d.get("design_assumptions") or []]
            internal += [str(t.get("assumption") or "") for t in (d.get("evidence_basis") or {}).get("technical_assumptions") or []]
        r1010 = det.get("rules_v01010") or {}
        dets = {d["requirement_id"]: d for d in env2.get("dr_details") or [] if isinstance(d, dict)}
        xf = {"risk_seed": r1010.get("risk_seed"), "focus_urs": r1010.get("focus_urs"),
              "split_focus": r1010.get("split_focus"), "dr_details": dets,
              "require_extra": p.get("audit_version") == VERSION}
        errs = validate_output(p["agent"], out, evidence, need_ids, set(active), ur_ev, internal, xf)
        if errs:
            results[p["agent"]] = {"status": "refused", "errors": errs[:20]}
            continue
        stored[p["agent"]] = {"task_id": p["task_id"], "agent_id": p["agent"], "ingested_at": now_iso(),
                              "status": "proposal", "output": out, "output_sha256": sha256_obj(out)}
        results[p["agent"]] = "valid"
    log = ExecutionLog(run_dir / "execution_log.jsonl", info["run_id"], info["condition_id"], info["case_id"])
    mem = SharedMemory(run_dir / "memory.sqlite", info["case_id"], info["condition_id"], info["run_id"], log=log)
    try:
        for agent, rec in stored.items():
            if (have.get(agent) or {}).get("output_sha256") == rec["output_sha256"]:
                continue
            writer = WRITER.get(agent, agent)
            mem.put(writer, info["case_id"], KEYS[agent], None, rec)
            have[agent] = rec
            log.event("agent_run", agent_id=writer, status="proposal",
                      details={"task": TASKS[agent], "audit_version": VERSION, "task_id": rec["task_id"],
                               "proposal_only": True})
        merged = merge(det, have)
        mem.put("coordinator", info["case_id"], MERGED_KEY, None, merged)
    finally:
        mem.close()
    return {"results": results, "merged": {k: (len(v_) if isinstance(v_, list) else v_) for k, v_ in merged.items()
                                           if k in ("issues", "coverage", "relation_rechecks", "importance",
                                                    "conflicts", "mandatory_reviews", "status")}}


def conflict_flag_gap(det: dict, agent_conflicts: list) -> dict:
    """Round 9 (RD-R9-ROOTCAUSE), read-only: conflicts the domain agent flagged high_impact that the engine does not
    treat as high impact (engine rule: roof strong_negative only). The two flags answer different questions; this list
    makes the difference visible and never changes a blocking decision."""
    eng = {c["pair"]: bool(c.get("high_impact")) for c in det.get("conflicts") or []}
    gap = sorted(x["pair"] for x in agent_conflicts
                 if isinstance(x, dict) and x.get("high_impact") and x.get("pair") in eng and not eng[x["pair"]])
    return {"rule": "engine high_impact = a roof pair of strong_negative correlation; the agent flag is a semantic judgement",
            "agent_flagged_engine_not_high_impact": gap,
            "engine_high_impact": sorted(p for p, h in eng.items() if h),
            "changes_blocking": False}


def merge(det: dict, have: dict) -> dict:
    q = ((have.get("qfd_translator") or {}).get("output")) or {}
    n = ((have.get("need_structurer") or {}).get("output")) or {}
    r = ((have.get("quality_checker") or {}).get("output")) or {}
    vf = ((have.get("quality_verifier") or {}).get("output")) or {}
    verifications = {}
    for x in vf.get("verifications") or []:
        verifications.setdefault(str(x.get("ref")), []).append({k: x.get(k) for k in ("verdict", "reason", "evidence_ids")})
    verdicts = {}
    for x in r.get("verdicts") or []:
        verdicts.setdefault(str(x.get("ref")), []).append({k: x.get(k) for k in ("kind", "verdict", "reason", "evidence_ids")})
    return {"version": VERSION, "status": "proposals_not_decisions", "merged_at": now_iso(),
            "deterministic": det,
            "issues": q.get("issues") or [], "coverage": q.get("coverage") or [],
            "relation_rechecks": q.get("relation_rechecks") or [], "conflicts": q.get("conflicts") or [],
            "mandatory_reviews": q.get("mandatory_reviews") or [], "dr_count_review": q.get("dr_count_review"),
            "importance": n.get("importance") or [], "recheck_verdicts": verdicts,
            "risk_screen": q.get("risk_screen") or [], "coverage_tracks": q.get("coverage_tracks") or [],
            "split_review": n.get("split_review") or [], "need_tension": n.get("need_tension") or [],
            "verifications": verifications, "verification_summary": vf.get("summary"),
            "recheck_summary": r.get("summary"),
            "uncertainties": (q.get("uncertainties") or []) + (n.get("uncertainties") or []) + (r.get("uncertainties") or []),
            "sources": {a: (have.get(a) or {}).get("task_id") for a in KEYS},
            "conflict_flag_gap": conflict_flag_gap(det, q.get("conflicts") or []),
            "note_zh": "以上皆為代理提案與獨立覆核意見，不是決定；任何已核准值只能經記錄的人工決定（開發模式可用標示 SIMULATED 的模擬決定測試）變更。"}


def report(view, info) -> dict:
    """The merged audit when one is stored, else the deterministic part only (exports)."""
    m = _get(view, MERGED_KEY)
    if m:
        return m
    try:
        return {"version": VERSION, "status": "deterministic_only", "deterministic": deterministic(view, info)}
    except AuditError:
        return None


# ------------------------------------------------------------------------------------------------ to a correction
def _agreed(merged: dict, ref: str, kind: str | None = None) -> bool:
    vs = [x for x in (merged.get("recheck_verdicts") or {}).get(ref) or [] if kind is None or x.get("kind") == kind]
    return bool(vs) and all(x.get("verdict") == "agree" for x in vs)


def prc_proposal(view, info: dict, correction_id: str, selection: str = "qc_agreed") -> dict:
    """A post-run correction proposal (smpf-post-run-correction-0.1) built from the merged audit. Drafting decides
    nothing: the operations are applied only when a decision approves them (in DEVELOPMENT mode a SIMULATED development
    decision may test the path). selection 'qc_agreed': only proposals the independent quality check agreed with
    (verdict 'agree' on that reference); everything else stays a pending researcher decision."""
    from . import post_run_correction as prc
    merged = _get(view, MERGED_KEY)
    if not merged:
        raise AuditError("no merged audit (run g2-audit ingest first)")
    ap2 = current_approval(view, "G2")
    env2 = _get(view, ap2["requirements_ref"]["key"], ap2["requirements_ref"]["version"]) or {}
    calc2 = _get(view, ap2["calc_ref"]["key"], ap2["calc_ref"]["version"]) or {}
    k_now = {r["need_id"]: r["score"] for r in calc2.get("importance_used") or []}
    ops, cands, approve, relations, skipped = [], [], [], [], []
    n = 0

    def nid():
        nonlocal n
        n += 1
        return f"A{n:02d}"

    for x in merged.get("issues") or []:
        ch = x.get("proposed_change") or {}
        d = ch.get("detail") if isinstance(ch.get("detail"), dict) else {}
        ref = str(x.get("issue_id"))
        if selection == "qc_agreed" and not _agreed(merged, ref, "issue"):
            skipped.append({"ref": ref, "why": "independent re-check did not agree (or did not review)"})
            continue
        if ch.get("type") == "assumption_status" and x.get("requirement_id") and d.get("assumption_index"):
            a = prc._assumption(env2, x["requirement_id"], int(d["assumption_index"]))
            if a is None:
                skipped.append({"ref": ref, "why": "assumption not found"})
                continue
            st = {k: d[k] for k in ("status", "evidence_ids", "counter_evidence_ids") if k in d}
            if not st or all(prc._same(a.get(k), v) for k, v in st.items()):
                skipped.append({"ref": ref, "why": "no change proposed"})
                continue
            op = {"op_id": nid(), "type": "assumption_evidence", "decision_id": "RD-V0109-AUDIT", "requirement_id":
                  x["requirement_id"], "assumption_index": int(d["assumption_index"]),
                  "expect": {k: a.get(k) for k in st}, "set": st, "rationale": x.get("rationale") or x.get("proposal"),
                  "evidence_ids": x.get("evidence_ids") or [], "audit_ref": ref}
        elif ch.get("type") == "dr_detail" and (d.get("requirement_id") or x.get("requirement_id")):
            rid = d.get("requirement_id") or x.get("requirement_id")
            dd = prc._dd(env2, rid)
            st = {k: d[k] for k in prc.DR_DETAIL_FIELDS if k in d}
            if dd is None or not st:
                skipped.append({"ref": ref, "why": "no DR detail change"})
                continue
            op = {"op_id": nid(), "type": "dr_detail", "decision_id": "RD-V0109-AUDIT", "requirement_id": rid,
                  "expect": {k: dd.get(k) for k in st}, "set": st, "rationale": x.get("rationale") or x.get("proposal"),
                  "audit_ref": ref}
        else:
            skipped.append({"ref": ref, "why": f"proposal type {ch.get('type')!r} is not an automatic correction; "
                                               "pending researcher decision"})
            continue
        ops.append(op)
        approve.append(op["op_id"])
    for x in merged.get("relation_rechecks") or []:
        rid, nd, new = x.get("requirement_id"), x.get("need_id"), x.get("proposed_strength")
        ref = f"{rid}|{nd}"
        cur = prc._strength(env2, rid, nd)
        if new is None or new == cur:
            continue
        if selection == "qc_agreed" and not _agreed(merged, ref, "relation"):
            skipped.append({"ref": ref, "why": "independent re-check did not agree (or did not review)"})
            continue
        c = {"requirement_id": rid, "need_id": nd, "decision_id": "RD-V0109-AUDIT", "basis": x.get("basis"),
             "evidence_ids": x.get("evidence_ids") or [],
             "reason_if_changed": {str(new): x.get("rationale")}}
        if not cur and prc._note(env2, rid, nd) is None:
            c["note_if_new"] = {"ur_objective": x.get("ur_objective"), "dr_mechanism": x.get("dr_mechanism"),
                                "strength_rationale": x.get("rationale"), "evidence_ids": x.get("evidence_ids") or []}
        cands.append(c)
        relations.append(f"{rid}|{nd}={new}")
    for x in merged.get("importance") or []:
        k = x.get("proposed_k")
        if k is None or k == k_now.get(x.get("need_id")):
            continue
        ref = x["need_id"]
        if selection == "qc_agreed" and not _agreed(merged, ref, "importance"):
            skipped.append({"ref": ref, "why": "independent re-check did not agree (or did not review)"})
            continue
        op = {"op_id": nid(), "type": "importance_k", "decision_id": "RD-V0109-AUDIT", "need_id": ref,
              "expect": {"score": k_now.get(ref)}, "set": {"score": k}, "rationale": x.get("rationale"),
              "evidence_ids": x.get("evidence_ids") or [], "consequences": x.get("consequences") or {}, "audit_ref": ref}
        ops.append(op)
        approve.append(op["op_id"])
    det_conf = {c["pair"]: c for c in conflicts.states(view)}
    for x in merged.get("conflicts") or []:
        a, _, b = str(x.get("pair") or "").partition("~")
        pid = conflicts.pair_id(a, b)
        ref = pid
        if pid not in det_conf:
            continue
        if det_conf[pid]["high_impact"] or x.get("high_impact"):
            skipped.append({"ref": ref, "why": "high-impact conflict: escalated to the researcher / design team"})
            continue
        if selection == "qc_agreed" and not _agreed(merged, ref, "conflict"):
            skipped.append({"ref": ref, "why": "independent re-check did not agree (or did not review)"})
            continue
        op = {"op_id": nid(), "type": "conflict_state", "decision_id": "RD-V0109-AUDIT", "pair": pid,
              "set": {"state": "resolved", "resolution": "; ".join(x.get("alternatives") or [])[:600] or x.get("coexistence"),
                      "priority_rule": x.get("priority_rule"), "coexistence": x.get("coexistence"),
                      "cause": x.get("cause"), "competing_user_objectives": x.get("competing_user_objectives") or [],
                      "trigger_conditions": x.get("trigger_conditions") or [],
                      "acceptance_criteria": x.get("acceptance_criteria") or [],
                      "decision_authority": x.get("decision_authority"), "revalidation_gate": "G2"},
              "rationale": x.get("source") or "audit proposal", "audit_ref": ref}
        ops.append(op)
        approve.append(op["op_id"])
    # v0.10.10-dev: records (change no G2 value): risk screen (R12), coverage tracks (R02/R07), split candidates (R01),
    # contradictory needs (R13). Each carries the independent check's verdicts so a reader sees agreement or doubt.
    seed = ((merged.get("deterministic") or {}).get("rules_v01010") or {}).get("risk_seed") or {}
    vd = merged.get("recheck_verdicts") or {}

    def _vs(ref):
        return [x.get("verdict") for x in vd.get(ref) or []]

    for x in merged.get("risk_screen") or []:
        rid = x.get("requirement_id")
        ref = f"RISK-{rid}"
        if x.get("level") == "none" and not seed.get(rid):
            continue
        if selection == "qc_agreed" and not _agreed(merged, ref, "risk"):
            skipped.append({"ref": ref, "why": "independent re-check did not agree (or did not review)"})
            continue
        op = {"op_id": nid(), "type": "risk_record", "decision_id": "RD-V01010-AUDIT", "requirement_id": rid,
              "set": {k: x.get(k) for k in ("level", "categories", "detail", "risk_status", "mitigations",
                                            "decision_authority", "seed_reason", "evidence_ids")},
              "rationale": x.get("detail") or x.get("seed_reason") or "dynamic risk screen", "audit_ref": ref,
              "qc_verdicts": _vs(ref)}
        ops.append(op)
        approve.append(op["op_id"])
    for x in merged.get("coverage_tracks") or []:
        ref = f"TRACK-{x.get('need_id')}"
        if selection == "qc_agreed" and not _agreed(merged, ref, "coverage_track"):
            skipped.append({"ref": ref, "why": "independent re-check did not agree (or did not review)"})
            continue
        op = {"op_id": nid(), "type": "coverage_track", "decision_id": "RD-V01010-AUDIT", "need_id": x.get("need_id"),
              "set": {k: x.get(k) for k in ("requirement_coverage", "technical_feasibility", "specification_completeness",
                                            "product_effectiveness", "supporting_requirement_ids", "reason", "evidence_ids")},
              "rationale": x.get("reason") or "coverage tracks", "audit_ref": ref, "qc_verdicts": _vs(ref)}
        ops.append(op)
        approve.append(op["op_id"])
    for x in merged.get("split_review") or []:
        if x.get("verdict") == "keep_single":
            continue
        ref = f"SPLIT-{x.get('need_id')}"
        op = {"op_id": nid(), "type": "split_candidate", "decision_id": "RD-V01010-AUDIT", "need_id": x.get("need_id"),
              "set": {"status": "candidate_pending_review", "agent_verdict": x.get("verdict"),
                      "independent_objectives": x.get("independent_objectives"), "duplicate_check": x.get("duplicate_check"),
                      "k_reassessment": x.get("k_reassessment"), "relations_to_reassess": x.get("relations_to_reassess"),
                      "lineage": x.get("lineage"), "changes_no_ur_k_or_r": True},
              "rationale": "reviewable split candidate (R01); changes no UR, k or r until a person decides and the "
                           "G1 / G2 gates re-validate", "audit_ref": ref, "qc_verdicts": _vs(ref)}
        ops.append(op)
        approve.append(op["op_id"])
    for x in merged.get("need_tension") or []:
        ref = "TENSION-" + "~".join(sorted(x.get("need_ids") or []))
        op = {"op_id": nid(), "type": "need_tension", "decision_id": "RD-V01010-AUDIT", "pair": "~".join(sorted(x.get("need_ids") or [])),
              "set": {k: x.get(k) for k in ("need_ids", "nature", "evidence_ids_by_need", "usage_modes", "assessment")},
              "rationale": x.get("assessment") or "contradictory needs preserved", "audit_ref": ref, "qc_verdicts": _vs(ref)}
        ops.append(op)
        approve.append(op["op_id"])
    doc = {"schema": prc.SCHEMA, "correction_id": correction_id, "prepared_by": "g2_audit.prc_proposal (draft; decides nothing)",
           "base": {"run_id": info.get("run_id")}, "operations": ops, "relation_candidates": cands,
           "selection": selection, "skipped": skipped,
           "judgment_review": [{"note": "built from audit/g2/proposals; only proposals the independent quality check "
                                        "agreed with are listed (selection qc_agreed)"}]}
    return {"proposal": doc, "approve": approve, "relations": relations, "skipped": skipped}


def mr_proposal(view, info: dict, correction_id: str) -> dict:
    """A SIMULATED mandatory-review batch for DEVELOPMENT mode only: one review result per tagged DR, outcome
    approved_with_conditions with the agent's proposed mitigations as conditions (owner: design team, due before any
    participant testing). It tests the review workflow; it is never a reviewer's decision."""
    from . import post_run_correction as prc
    if evaluation_mode.for_run(info, view)["mode"] != evaluation_mode.DEVELOPMENT:
        raise AuditError("a simulated mandatory-review batch exists only in DEVELOPMENT mode")
    merged = _get(view, MERGED_KEY) or {}
    props = {x.get("requirement_id"): x for x in merged.get("mandatory_reviews") or []}
    ops, outcomes = [], []
    for i, m in enumerate(mandatory_review.states(view), 1):
        p = props.get(m["requirement_id"]) or {}
        mit = [str(t) for t in p.get("mitigations") or []][:5] or ["設計團隊依審查準則核定緩解措施"]
        conds = [{"id": f"C{j}", "text": f"SIMULATED 條件：{t}", "owner": "設計團隊（待指派；模擬）",
                  "due": "before_participant_testing"} for j, t in enumerate(mit, 1)]
        ops.append({"op_id": f"M{i:02d}", "type": "mandatory_review_result", "decision_id": "RD-V0109-AUDIT",
                    "review_id": m["review_id"], "requirement_id": m["requirement_id"], "categories": [m["category"]],
                    "set": {"conditions": conds}, "rationale": "SIMULATED development review: tests the mandatory-review "
                                                               "workflow; never a reviewer's decision"})
        outcomes.append(f"{m['review_id']}=approved_with_conditions")
    doc = {"schema": prc.SCHEMA, "correction_id": correction_id, "prepared_by": "g2_audit.mr_proposal (SIMULATED)",
           "base": {"run_id": info.get("run_id")}, "operations": ops, "simulated_review_batch": True}
    return {"proposal": doc, "approve": [o["op_id"] for o in ops], "review_outcomes": outcomes}
