"""R3 method audit fields (engine 0.17.0, R3 B5, RD-R3-SHEET-20261130: D1-1 B5, A5).

Common analysis rules R3-R01 to R03 and R05 to R08 (v0.5-R3 / handbook v0.11 R3), output mapping
`06_共同串接及驗收/04_R3輸出與欄位映射.md`, exchange draft R3-ext-0.2-draft X05 `r3_audit` (DEC-01).

ONE module for both conditions. The single LLM (A) and the MAS agents (B1) return the same R3 output fields; the same
functions here derive the audit records and the same findings. B1 sees them as Gate issues (G1 / G2, independent QC and
a person where the rules say so); A runs them as the shared hard validation (no Gate, no QC, no person).

Every judgement criterion the specification marks as "待驗收" (to be accepted) is a CANDIDATE rule with parameters
(A5): `RULESET_ID`, `DEFAULT_PARAMS`, optionally overridden by the run's config `r3_candidate_params`, recorded at run
creation and in every check event. None of them is frozen; RG01-RG08 acceptance comes first, then the researcher
freezes them. Nothing here changes a formula, a scale, a weight or a threshold of the QFD / SOC calculation, and no
count, role or flag enters k, r, SOC or a ranking (R02, mapping table: "不直接進公式").
"""
from __future__ import annotations

import copy
from itertools import combinations

from . import itemhash
from .util import sha256_obj

RULESET_ID = "R3-CANDIDATE-RULES-v0"
RULESET_STATUS = "frozen"   # frozen 2026-12-09 (RD-R3-RULESET-FREEZE-20261209): RG01-RG10 PASS in the acceptance documents, then the researcher (A5); content unchanged
DECISION_ID = "RD-R3-SHEET-20261130"

ROLES = ("direct_support", "indirect_support", "counterevidence", "context", "uncertain")   # R01
SUPPORT_ROLES = ("direct_support", "indirect_support")
ASSUMPTION_CLASSES = ("direct_need_support", "reasonable_design_derivation", "assumption_to_validate",
                      "no_need_basis_or_material_risk")                                       # R05
UNRESOLVED_CLASSES = ("assumption_to_validate", "no_need_basis_or_material_risk")
MATERIAL_BASES = ("decides_need_response", "rating_object_undetermined", "safety_privacy_accessibility")
CORE_BASES = ("research_goal", "evidence_indispensable", "task_or_support_fails")             # R06 (待驗收)
CORE_NOT, CORE_UNDETERMINED = "not_core", "undetermined"
CORE_REGISTERED = "registered_criterion"  # engine 0.21.0 (C-1b): the researcher's pre-registered core-need criteria
RELATION_TYPES = ("conflict", "dependency", "cross_functional")                              # R08
SEVERITIES = ("low", "medium", "high")
NEGATIVE_ROOF = ("weak_negative", "strong_negative")
CANDIDATE_DISPOSITIONS_R3 = ("kept", "merged", "split", "not_carried", "out_of_scope")        # R02 / R03
ASPECT_STATUS_R3 = ("full", "partial", "unaddressed", "uncertain", "out_of_scope")            # R06
OPERATION = {"kept": "keep", "merged": "merge", "split": "split", "not_carried": "exclude",
             "out_of_scope": "out_of_scope"}
COVERAGE_EXPORT = {"full": "full", "partial": "partial", "unaddressed": "none", "uncertain": "uncertain",
                   "out_of_scope": "out_of_scope"}

# A5: candidate rules with parameters. Each entry: rule of the specification, what the engine does, parameters used.
DEFAULT_PARAMS = {
    "counterevidence_must_be_carried": True,      # R01-COUNTER: a DR's counterevidence is carried into a risk record
    "merge_keeps_all_evidence": True,             # R03-MERGE-EVIDENCE: a merge keeps every source's evidence
    "merged_ur_requires_subfacets": True,         # R03-MERGE-SUBFACETS: a UR merged from 2+ candidates names sub-aspects
    "material_tag_categories": ["safety", "privacy", "accessibility"],  # R05-MATERIAL-TAG / R08-SEVERITY-FLOOR
    "sole_primary_response_is_material": False,   # R05-MATERIAL-SOLE (off until RG05 decides)
    "sole_primary_min_strength": 7,
    "core_undetermined_blocks": True,             # R06-CORE-UNDETERMINED: an undetermined core status is treated as core
    "core_partial_requires_person": True,         # R06-CORE-PARTIAL: a core UR's partial coverage is not kept silently
    "deep_review_strengths": [7, 9],              # R07-DEEP: priority deep review
    "suspicious_zero_shared_evidence": True,      # R07-DEEP-ZERO: r = 0 although the UR and DR share evidence
    "severity_floor_untreated_tag": True,         # R08-SEVERITY-FLOOR: untreated conflict on a tagged DR is high
    # engine 0.18.0 (R3 B6): R04 revision scope and D04 conditional termination (candidate thresholds, A5)
    "scope_dependency_authorised": True,          # R04-DEPENDENCY: a listed dependency of an allowed item is authorised
    "stagnation_rounds": 2,                       # D04-T02: the same error unresolved for N consecutive revision rounds
    "stagnation_requires_no_other_progress": True,  # D04-T02: ... and no other error was resolved meanwhile
    "cycle_detection": True,                      # D04-T03: a revision returns to an earlier content state (A->B->A)
    "dev_round_cap": 6,                           # D04-T07 placeholder: development safety stop, NOT the R-2 limit
    # engine 0.21.0 (C-2b, RD-R3-SIMSHEET-20261201; user-confirmed RD-R3-CONFIRM-20261201): an agent's own label
    # lowered after a return on that very issue opens a person-confirmation issue instead of silently lifting the block
    "self_downgrade_needs_person": True,          # R05R08-DOWNGRADE
    # engine 0.22.0 (C-5b, RD-R3-C5-20261201, researcher decision): the same for an assumption-class relabel
    "reclassify_after_return_needs_person": True,  # R05-RECLASSIFY
    # engine 0.23.0 (C-6b, RD-R3-C6-20261201, researcher decision): the same for a mandatory review tag removed
    "untag_after_return_needs_person": True,      # R05R08-UNTAG
    # engine 0.21.0 (C-1b, same fill; user-confirmed RD-R3-CONFIRM-20261201): with a researcher registration,
    # core status rests on it alone
    "core_by_registered_criteria": True,          # R06-CORE-REGISTERED
    # Q1 (a) is the user's choice (RD-R3-Q-20261201).
    # engine 0.21.0 (Q1 (a), same simulated fill): price / cost wishes are a project constraint, not a UR or DR; the
    # engine only flags them (info, never blocks: a keyword is not a judgement)
    "price_terms": ["免費", "低成本", "便宜", "收費", "付費", "費用", "價格", "價錢", "free of charge", "low cost",
                    "low-cost", "cheap"],             # R02-PRICE-SCOPE
}
PARAM_TYPES = {k: type(v) for k, v in DEFAULT_PARAMS.items()}
RULES = {
    "R01-ROLE": ("R01", "每個引用的 Evidence 對該判斷都有角色；支持與反證不可混填；UR／DR 的 evidence_ids 只放支持角色", ()),
    "R01-COUNTER": ("R01", "DR 的反證必須帶進設計假設、衝突或負向影響紀錄（轉為限制、替代方案或緩解）",
                    ("counterevidence_must_be_carried",)),
    "R02-COUNTS": ("R02", "直接／間接／反向偏好人數由引擎依匿名參與者 ID 去重計算；直接與間接互斥；反向可重疊；未知不猜", ()),
    "R03-REASON": ("R03", "未帶入或範圍外的候選需求必須記錄原因", ()),
    "R03-MERGE-EVIDENCE": ("R03", "合併保留每個來源的 Evidence", ("merge_keeps_all_evidence",)),
    "R03-MERGE-SUBFACETS": ("R03", "由兩個以上候選合併的 UR 必須逐一記錄子面向", ("merged_ur_requires_subfacets",)),
    "R05-RECORD": ("R05", "每個 DR 有設計假設分類、理由與支持／反證；待驗證假設有驗證方向、責任與時機", ()),
    "R05-NO-BASIS": ("R05", "無需求依據的構想只能是候選，不進有效矩陣", ()),
    "R05-MATERIAL-TAG": ("R05", "帶安全／隱私／無障礙強制覆核標籤的 DR，其待驗證假設視為重大", ("material_tag_categories",)),
    "R05-MATERIAL-SOLE": ("R05", "DR 是某 UR 唯一的主要回應（r ≥ 門檻）時，其待驗證假設視為重大",
                          ("sole_primary_response_is_material", "sole_primary_min_strength")),
    "R05-MATERIAL-BLOCK": ("R05", "重大且未解決的假設阻擋", ()),
    "R06-CORE": ("R06", "每個 UR 標示是否核心及依據（研究目標、證據明示、缺失使主要任務或心理支持無法成立）；不得依頻率或 k", ()),
    "R05-RECLASSIFY": ("R05", "同一議題（重大未決假設）退回之後，代理把假設類別由待驗證改為已解決的類別（直接需求支持／合理設計推導）："
                       "另開不可豁免議題，處理方式與 C-2b 相同（C-5b，研究者決定的候選規則）",
                       ("reclassify_after_return_needs_person",)),
    "R05R08-UNTAG": ("R05/R08", "同一議題退回之後，代理拿掉該 DR（R05）或該對 DR（R08）的強制覆核標籤（安全／隱私／無障礙）："
                     "另開不可豁免議題，處理方式與 C-2b 相同，模擬確認一律拒絕（C-6b，研究者決定的候選規則）",
                     ("untag_after_return_needs_person",)),
    "R02-PRICE-SCOPE": ("R02", "只要求免費、便宜或低成本的陳述是專案限制，不是使用者需求：候選記為 out_of_scope 並寫原因，不形成 UR，"
                        "也不衍生 DR；引擎只以 info 標示含價格詞的 UR／DR，不阻擋（Q1 (a)，使用者選定的候選規則）", ("price_terms",)),
    "R06-CORE-REGISTERED": ("R06", "研究者事前登錄核心需求判準時，A 與 B1 都只依這份登錄判定核心：核心須以 registered_criterion "
                            "指名適用的判準；都不適用為非核心；只有無法判斷判準是否適用時才是判不出（C-1b，使用者確認的候選規則）",
                            ("core_by_registered_criteria",)),
    "R06-CORE-UNDETERMINED": ("R06", "無法判明是否核心時暫停釐清；判定前視為核心", ("core_undetermined_blocks",)),
    "R06-BLOCK": ("R06", "核心 UR 為 None／Uncertain 時阻擋，不得以例外繞過", ()),
    "R06-NONCORE-GAP": ("R06", "非核心 UR 為 None／Uncertain：先由 QFD 代理精修，仍不足時可列為核准例外", ()),
    "R06-PARTIAL": ("R06", "Partial 必須說明缺口與改善方向；核心 UR 的 Partial 需經確認才可保留",
                    ("core_partial_requires_person",)),
    "R07-STATE": ("R07", "每格評估狀態：有值＝已評估；null＝證據不足；缺格＝未評估；0 與 null 不同", ()),
    "R07-DEEP": ("R07", "7／9、反證、爭議及可疑 0 優先語意深審；其餘基本檢核，不宣稱全面深審",
                 ("deep_review_strengths", "suspicious_zero_shared_evidence")),
    "R08-RECORD": ("R08", "負向屋頂或篩檢為衝突／高風險的 DR 配對必須有衝突紀錄；嚴重度與屋頂相關分欄", ()),
    "R08-SEVERITY-FLOOR": ("R08", "高風險篩檢的配對，或涉及強制覆核標籤 DR 且未提緩解的衝突，嚴重度不得低於 high",
                           ("severity_floor_untreated_tag", "material_tag_categories")),
    "R08-HIGH": ("R08", "高度衝突阻擋；B1 升級適格真人；A 只適用共同必要安全覆核", ()),
    "R08-MEDIUM": ("R08", "中度衝突必須提出替代方案或緩解", ()),
    "R08-NEGATIVE-UR": ("R08", "負向 UR–DR 影響另列並指明受影響的 UR", ()),
    "R04-SCOPE": ("R04", "修訂封包綁定原版本／hash、議題與允許項目；範圍外的改動不採用", ()),
    "R04-DEPENDENCY": ("R04", "允許項目的相依項目（DR 連到的 UR 覆蓋、UR 覆蓋相關的 DR）經申請即授權；其他擴大範圍需治理或真人授權",
                       ("scope_dependency_authorised",)),
    "R05R08-DOWNGRADE": ("R05/R08", "同一議題退回之後，代理降低自己標的重大性（R05）或衝突嚴重度（R08）：另開不可豁免議題；"
                         "B1 只能由點名此議題的人確認（整批 accept 無效），A 記為未解決；涉及安全／隱私／無障礙標籤時拒絕"
                         "模擬確認（C-2b，使用者確認的候選規則）", ("self_downgrade_needs_person",)),
    "D04-T02": ("D04", "同一錯誤連續 N 輪修訂仍未解決且無其他實質改善：停止自動修訂",
                ("stagnation_rounds", "stagnation_requires_no_other_progress")),
    "D04-T03": ("D04", "修訂回到先前的內容狀態（A→B→A）：停止", ("cycle_detection",)),
    "D04-T07-DEV": ("D04", "開發用安全停止輪數（不是 R-2 的正式資源上限，R-2 待正式凍結時定）", ("dev_round_cap",)),
}
NON_WAIVABLE = frozenset({"R3_EVIDENCE_ROLE_MIXED", "R3_SUPPORT_ROLE_MISMATCH", "R3_MERGE_EVIDENCE_LOST",
                          "R3_ASSUMPTION_NO_NEED_BASIS", "R3_ASSUMPTION_MATERIAL_UNRESOLVED", "R3_COVERAGE_CORE_GAP",
                          "R3_CORE_UNDETERMINED", "R3_CONFLICT_HIGH", "R3_CONFLICT_SEVERITY_FLOOR", "ROOF_HIGH_RISK",
                          # engine 0.18.0 (R3 B6): R04 scope, the shared safety review
                          "R3_REVISION_OUT_OF_SCOPE", "R3_REVISION_BASE_MISMATCH", "R3_SCOPE_EXPANSION_REQUEST",
                          "R3_SAFETY_REVIEW_BLOCK", "R3_SAFETY_REVIEW_PENDING", "R3_SELF_DOWNGRADE",
                          "R3_SELF_RECLASSIFY", "R3_SELF_UNTAG",
                          # engine 0.26.0 (R3-CANDIDATE-RULES-v1, RD-R3-GOV-SHEET-20261202): C-9 / C-10 / C-11
                          "R3_ASSUMPTION_RECORD_INVALID", "R3_HARM_TAG_MISSING", "R3_ASSUMPTION_UNMIRRORED",
                          "R3_CATEGORY_MISMATCH", "R3_TAGGED_ASSUMPTION_CONFIRM", "R3_CONSTRAINT_VIOLATION",
                          "R3_CONSTRAINT_RULE_CONFLICT", "R3_CONSTRAINT_NEEDS_REMAP", "R3_CONSTRAINT_PREMISE_REVIEW",
                          "R3_ADJUDICATION_NOT_EFFECTIVE", "R3_ADJUDICATION_STALE",
                          "R3_ADJUDICATION_IMPLEMENTATION_CONFIRM"})
# engine 0.21.0 (C-2b): non-waivable for a bulk accept, cleared only by a person's accept that names the issue
PERSON_CONFIRMABLE = frozenset({"R3_SELF_DOWNGRADE", "R3_SELF_RECLASSIFY", "R3_SELF_UNTAG",  # 0.22.0 C-5b, 0.23.0 C-6b
                                # engine 0.26.0 (v1): C-10c named confirmation; C-11 implementation confirmation; C-9
                                # constraint issues (cleared only together with the constraint's amendment, 3.4)
                                "R3_TAGGED_ASSUMPTION_CONFIRM", "R3_ADJUDICATION_IMPLEMENTATION_CONFIRM",
                                "R3_CONSTRAINT_VIOLATION", "R3_CONSTRAINT_PREMISE_REVIEW", "R3_CONSTRAINT_NEEDS_REMAP"})
RULE_OF_CODE = {
    "R3_EVIDENCE_LINK_INVALID": "R01-ROLE", "R3_EVIDENCE_ROLE_MISSING": "R01-ROLE", "R3_EVIDENCE_ROLE_MIXED": "R01-ROLE",
    "R3_SUPPORT_ROLE_MISMATCH": "R01-ROLE", "R3_COUNTEREVIDENCE_UNHANDLED": "R01-COUNTER",
    "R3_SINGLE_PARTICIPANT": "R02-COUNTS", "R3_PARTICIPANT_UNKNOWN": "R02-COUNTS",
    "R3_CANDIDATE_REASON_MISSING": "R03-REASON", "R3_MERGE_EVIDENCE_LOST": "R03-MERGE-EVIDENCE",
    "R3_MERGE_SUBFACETS_MISSING": "R03-MERGE-SUBFACETS",
    "R3_CORE_NEED_MISSING": "R06-CORE", "R3_CORE_UNDETERMINED": "R06-CORE-UNDETERMINED",
    "R3_ASSUMPTION_MISSING": "R05-RECORD", "R3_ASSUMPTION_PLAN_MISSING": "R05-RECORD",
    "R3_ASSUMPTION_NO_NEED_BASIS": "R05-NO-BASIS", "R3_ASSUMPTION_MATERIAL_UNRESOLVED": "R05-MATERIAL-BLOCK",
    "R3_COVERAGE_CORE_GAP": "R06-BLOCK", "R3_COVERAGE_GAP": "R06-NONCORE-GAP",
    "R3_COVERAGE_PARTIAL_UNDOCUMENTED": "R06-PARTIAL", "R3_COVERAGE_CORE_PARTIAL": "R06-PARTIAL",
    "R3_COVERAGE_PARTIAL_KEPT": "R06-PARTIAL", "R3_ASPECT_OUT_OF_SCOPE_REASON": "R06-PARTIAL",
    "R3_CONFLICT_RECORD_MISSING": "R08-RECORD", "R3_CONFLICT_INVALID": "R08-RECORD",
    "R3_CONFLICT_SEVERITY_FLOOR": "R08-SEVERITY-FLOOR", "R3_CONFLICT_HIGH": "R08-HIGH",
    "R3_CONFLICT_MEDIUM_NO_PLAN": "R08-MEDIUM", "R3_CONFLICT_LOW": "R08-RECORD",
    "R3_NEGATIVE_IMPACT_NEED": "R08-NEGATIVE-UR",
    "R3_REVISION_OUT_OF_SCOPE": "R04-SCOPE", "R3_REVISION_BASE_MISMATCH": "R04-SCOPE",
    "R3_SCOPE_EXPANSION_REQUEST": "R04-DEPENDENCY", "R3_SELF_DOWNGRADE": "R05R08-DOWNGRADE",
    "R3_PRICE_TERM": "R02-PRICE-SCOPE", "R3_SELF_RECLASSIFY": "R05-RECLASSIFY",
    "R3_SELF_UNTAG": "R05R08-UNTAG",
    # engine 0.26.0 (R3-CANDIDATE-RULES-v1): C-9 / C-10 / C-11
    "R3_ASSUMPTION_RECORD_INVALID": "R05-V1-RECORD", "R3_ASSUMPTION_UNMIRRORED": "R05-V1-RECORD",
    "R3_CATEGORY_MISMATCH": "R05-V1-RECORD", "R3_HARM_TAG_MISSING": "R05-V1-HARM-TAG",
    "R3_TAGGED_ASSUMPTION_CONFIRM": "R05-V1-C10C", "R3_TAGGED_ASSUMPTION_PENDING_REVIEW": "R05-V1-C10C",
    "R3_CONSTRAINT_VIOLATION": "C9-CONSTRAINT", "R3_CONSTRAINT_RULE_CONFLICT": "C9-LOCK",
    "R3_CONSTRAINT_NEEDS_REMAP": "C9-INVALIDATION", "R3_CONSTRAINT_PREMISE_REVIEW": "C9-INVALIDATION",
    "R3_CONFLICT_ADJUDICATED": "C11-ADJUDICATION", "R3_ADJUDICATION_NOT_EFFECTIVE": "C11-ADJUDICATION",
    "R3_ADJUDICATION_STALE": "C11-ADJUDICATION", "R3_ADJUDICATION_IMPLEMENTATION_CONFIRM": "C11-ADJUDICATION",
}
# engine 0.26.0: the rules R3-CANDIDATE-RULES-v1 adds (spec docs/R3_GOVERNANCE_SPEC_C8_C11_20261202.md)
RULES_V1 = {
    "R05-V1-CATEGORY-4": ("R05 (C-10)", "逐假設四類；第 4 類（需求回應不確定、評分對象不明、傷害且 safeguard 未過確定性檢查、研究者"
                          "指定）阻擋 G2；R05-MATERIAL-TAG 改為「帶標籤的第 3 類需 safeguard 與具名覆核」",
                          ("residual_max_safety", "residual_max_other")),
    "R05-V1-RECORD": ("R05 (C-10)", "需求依據（DR）與下游驗證狀態（假設）分欄記錄；證據欄只放授權 Evidence ID", ()),
    "R05-V1-HARM-TAG": ("R05 (C-10)", "harm_if_wrong 的類別必須是 DR 的強制覆核標籤", ()),
    "R05-V1-C10C": ("R05 (C-10c)", "帶標籤或有傷害的第 3 類假設：B1 具名人員逐項確認（模擬拒絕）；A 帶入強制覆核", ()),
    "C9-CONSTRAINT": ("C-9", "研究者決定限制跨輪持續、由引擎檢查；不得被整批 accept 或不一致的決定默默凌駕",
                      ("simulated_constraints_allowed",)),
    "C9-LOCK": ("C-9", "阻擋的自動出口全被限制保留給人時，不自動退回，交研究者", ()),
    "C9-INVALIDATION": ("C-9", "限制只因明確修改、撤回或合法失效（移出評估、需重新對應、前提改變）停止生效", ()),
    "C11-ADJUDICATION": ("R08 (C-11)", "R08 高衝突的研究者裁決：原衝突保留不降級，回原閘門重新驗證；不能繞過證據、第 4 類、"
                         "不可接受風險或核心缺口", ("adjudication_impl_rounds", "adjudications_per_pair",
                                                     "simulated_adjudication_untagged")),
    "D04-V1-S1": ("D04 (C-8)", "自動修訂回到該主體先前被擋的非緊鄰語意狀態：停止自動修訂", ("semantic_cycle_detection",)),
    "D04-V1-S2": ("D04 (C-8)", "自動修訂重現人方退回時點名的狀態：停止自動修訂（B1）", ("rejected_state_recurrence",)),
    "D04-V1-S3": ("D04 (C-8)", "只改標示或措辭而結束的關切不算進展；T02 只看最近一輪", ("label_only_not_progress",
                                                                                  "qc_change_classification")),
    "D04-V1-BUDGET": ("D04 (C-8)", "修訂預算：連續自動輪、每關切自動／人方輪、同一狀態進入次數、每閘門與整個 run 的總輪數；"
                      "人方決定不歸零，延長一次＋2，硬上限", ("budget_window_auto", "budget_concern_auto",
                                                            "budget_concern_human", "budget_state_entries",
                                                            "budget_gate", "budget_gate_max", "budget_run",
                                                            "budget_run_max", "budget_extension_rounds")),
}


# ---------------------------------------------------------------- parameters (A5)
def params(config: dict | None) -> dict:
    from . import r3_gov, r3_v2
    p = copy.deepcopy(DEFAULT_PARAMS)
    if r3_gov.is_v1(config):  # engine 0.26.0: the v1 parameters (spec section 7, decision sheet)
        p.update(copy.deepcopy(r3_gov.V1_PARAMS))
    if r3_v2.is_v2(config):  # engine 0.27.0: R3-CANDIDATE-RULES-v2
        p.update(copy.deepcopy(r3_v2.V2_PARAMS))
    p.update(copy.deepcopy((config or {}).get("r3_candidate_params") or {}))
    from . import r3_need_rule  # engine 0.41.0 (COV1): no core status blocks or asks a person
    p.update(r3_need_rule.core_override(config))
    from . import r3_stage_budget  # engine 0.42.0 (BUD1): independent revision budget per gate, run limit 14
    p.update(r3_stage_budget.param_override(config))
    return p


def ruleset_id(config: dict | None) -> str:
    from . import r3_gov
    return r3_gov.ruleset_label(config) if r3_gov.is_v1(config) else RULESET_ID


def param_problems(raw, v1: bool = False) -> list[str]:
    from . import r3_gov
    if raw is None:
        return []
    if not isinstance(raw, dict):
        return ["r3_candidate_params must be an object"]
    from . import r3_v2
    out = r3_gov.param_problems(raw) if v1 else []
    for k, v in raw.items():
        if k in r3_v2.V2_PARAMS:  # engine 0.27.0: v2 switches stay fixed for a run (not tunable per config)
            out.append(f"r3_candidate_params.{k} is a fixed switch of {r3_v2.RULESET_V2}, not a run parameter")
            continue
        if k in r3_gov.V1_PARAMS:
            if not v1:
                out.append(f"r3_candidate_params.{k} is a parameter of {r3_gov.RULESET_V1} (r3_ruleset v1)")
            continue
        if k not in DEFAULT_PARAMS:
            out.append(f"r3_candidate_params.{k} is not a parameter of {RULESET_ID}")
        elif type(v) is not PARAM_TYPES[k]:  # noqa: E721 - bool is not int here on purpose
            out.append(f"r3_candidate_params.{k} must be {PARAM_TYPES[k].__name__}")
        elif isinstance(v, list) and k == "deep_review_strengths" and not set(v) <= {1, 3, 5, 7, 9}:
            out.append("r3_candidate_params.deep_review_strengths must be values of 1/3/5/7/9")
        elif isinstance(v, list) and k == "material_tag_categories" and \
                not set(v) <= {"safety", "privacy", "accessibility", "regulatory"}:
            out.append("r3_candidate_params.material_tag_categories must be mandatory-review categories")
        elif isinstance(v, int) and not isinstance(v, bool) and v < 1:
            out.append(f"r3_candidate_params.{k} must be at least 1")
    return out


def ruleset_record(config: dict | None) -> dict:
    from . import r3_gov, r3_v2
    p = params(config)
    rules = dict(RULES, **RULES_V1) if r3_gov.is_v1(config) else RULES
    if r3_v2.is_v2(config):  # engine 0.27.0
        rules = dict(rules, **r3_v2.RULES_V2)
    from . import r3_v3
    if r3_v3.is_v3(config):  # engine 0.29.0 (D-17)
        rules = dict(rules, **r3_v3.RULES_V3)
    return {"ruleset_id": ruleset_id(config), "status": RULESET_STATUS,
            "decision_id": DECISION_ID if not r3_gov.is_v1(config) else
            [DECISION_ID, *r3_gov.DECISION_IDS, *(r3_v2.DECISION_IDS if r3_v2.is_v2(config) else ()),
             *(r3_v3.DECISION_IDS if r3_v3.is_v3(config) else ())],
            "params": p, "overridden": sorted((config or {}).get("r3_candidate_params") or {}),
            "params_sha256": sha256_obj(p), "rules": {k: {"spec_rule": v[0], "params": list(v[2])}
                                                      for k, v in rules.items()}}


def _tag_v1(found: list, config: dict | None) -> list:
    """Engine 0.26.0: a v1 run's findings name the v1 rule set (the v0 tag is set where the finding is built)."""
    rid = ruleset_id(config)
    if rid == RULESET_ID:
        return found
    return [(c, s, subj, m.replace(f"{RULESET_ID} candidate", f"{rid} candidate"), w, ct, e)
            for c, s, subj, m, w, ct, e in found]


# ---------------------------------------------------------------- small helpers
def _ids(x) -> list:
    return [e for e in (x or []) if isinstance(e, str)]


def _text(x) -> bool:
    return isinstance(x, str) and x.strip() != ""


def _strength(rel) -> int | None:
    s = (rel or {}).get("strength")
    return s if isinstance(s, int) and not isinstance(s, bool) else None


def version_of(text: str) -> str | None:
    """Item version used in the audit records: the SMPF-ITEMHASH-1 hash of the item text (DEC-04)."""
    try:
        return itemhash.item_hash(text)
    except Exception:  # noqa: BLE001 - empty text has no version
        return None


def _finding(code, sev, subj, msg, waivable=False, content=None, eids=()):
    rule = RULE_OF_CODE.get(code)
    return (code, sev, subj, f"[{rule} {RULESET_ID} candidate] {msg}" if rule else msg, waivable, content, list(eids))


def links_of(env: dict) -> list[dict]:
    return [x for x in env.get("evidence_links") or [] if isinstance(x, dict)]


def role_map(links: list) -> dict:
    """(target, evidence) -> set of roles."""
    out: dict = {}
    for x in links:
        out.setdefault((x.get("target_id"), x.get("evidence_id")), set()).add(x.get("role"))
    return out


# ---------------------------------------------------------------- R01: evidence roles
def link_findings(env: dict, targets: dict, offered: set, kind: str, historical: frozenset | set = frozenset()) -> list:
    """`targets` = {UR or DR id: its evidence_ids}. Every link names a known target, an offered evidence item, a valid
    role and a reason; every cited evidence item has exactly one support role for that target.
    Engine 0.29.2 (ENG-P3-01): `historical` = ids a person explicitly excluded ('explicitly not evaluated'). A link
    whose target is one of them is kept as history: it is never reported as 'not an active' target (an excluded DR is
    not in `targets`, and the revision scope authorises no item that could remove it), it is never counted in any
    calculation, and its other fields are still checked. A target that is neither active nor excluded stays invalid."""
    f = []
    bad = []
    for i, x in enumerate(links_of(env)):
        why = []
        if x.get("target_id") not in targets and x.get("target_id") not in historical:
            why.append(f"target {x.get('target_id')!r} is not an active {kind}")
        if x.get("evidence_id") not in offered:
            why.append(f"evidence {x.get('evidence_id')!r} is not an authorised item of this run")
        if x.get("role") not in ROLES:
            why.append(f"role {x.get('role')!r} is not one of {'/'.join(ROLES)}")
        if not _text(x.get("rationale")):
            why.append("no rationale")
        if why:
            bad.append(f"evidence_links[{i}]: " + ", ".join(why))
    if bad:
        f.append(_finding("R3_EVIDENCE_LINK_INVALID", "return", "evidence_links", "; ".join(bad[:12]), content=bad))
    if not isinstance(env.get("evidence_links"), list):
        f.append(_finding("R3_EVIDENCE_ROLE_MISSING", "return", "evidence_links",
                          f"the output has no evidence_links: every cited evidence item needs its role for the {kind}"))
        return f
    roles = role_map(links_of(env))
    for (tid, eid), rs in sorted(roles.items(), key=lambda kv: (str(kv[0][0]), str(kv[0][1]))):
        if tid in targets and len(rs & set(ROLES)) > 1:
            f.append(_finding("R3_EVIDENCE_ROLE_MIXED", "return", tid, f"{eid} has more than one role for {tid}: "
                              f"{sorted(rs)} (support and counterevidence are never mixed for one judgement)",
                              eids=[eid]))
    for tid, cited in sorted(targets.items()):
        missing = [e for e in _ids(cited) if not roles.get((tid, e))]
        if missing:
            f.append(_finding("R3_EVIDENCE_ROLE_MISSING", "return", tid, f"{tid} cites {missing} without an "
                              "evidence_links role", eids=missing))
        wrong = [e for e in _ids(cited) if roles.get((tid, e)) and not roles[(tid, e)] <= set(SUPPORT_ROLES)]
        if wrong:
            f.append(_finding("R3_SUPPORT_ROLE_MISMATCH", "return", tid, f"{tid} lists {wrong} in evidence_ids, but "
                              "their role is not direct_support / indirect_support (evidence_ids hold support only; "
                              "counterevidence, context and uncertain items stay in evidence_links)", eids=wrong))
    return f


# ---------------------------------------------------------------- R02: de-duplicated participant counts
def ur_evidence_counts(needs: list, links: list, evidence: dict) -> list[dict]:
    """Descriptive counts per UR from the evidence roles and the items' anonymous participant IDs: direct and indirect
    exclusive (a participant with both counts as direct), opposing (counterevidence) may overlap with support, unknown
    participants are never guessed. Never an inclusion threshold, never k / r / SOC (R02)."""
    roles = role_map(links)
    out = []
    for n in needs:
        nid = n.get("need_id")
        cited = set(_ids(n.get("evidence_ids")))
        per = {"direct_support": set(), "indirect_support": set(), "counterevidence": set()}
        unknown = {"direct_support": 0, "indirect_support": 0, "counterevidence": 0}
        eids, counter = set(), []
        for (tid, eid), rs in roles.items():
            if tid != nid:
                continue
            for role in rs & set(per):
                eids.add(eid)
                pid = (evidence.get(eid) or {}).get("participant_id")
                if pid:
                    per[role].add(pid)
                else:
                    unknown[role] += 1
                if role == "counterevidence":
                    counter.append(eid)
        for e in cited:  # cited without a link: support of unknown kind is not counted, only listed
            eids.add(e)
        direct = per["direct_support"]
        indirect = per["indirect_support"] - direct
        note = None
        if any(unknown.values()):
            note = (f"未知來源：直接 {unknown['direct_support']}、間接 {unknown['indirect_support']}、反向 "
                    f"{unknown['counterevidence']} 筆證據沒有匿名參與者 ID；人數只計已知來源，不推測")
        out.append({"ur_id": nid, "ur_version": version_of(n.get("text") or ""),
                    "direct_count": len(direct), "indirect_count": len(indirect), "opposing_count": len(per["counterevidence"]),
                    "direct_participant_ids": sorted(direct), "indirect_participant_ids": sorted(indirect),
                    "opposing_participant_ids": sorted(per["counterevidence"]), "unknown_source_note": note,
                    "evidence_ids": sorted(eids),
                    "counterevidence": [{"evidence_id": e, "source_locator": (evidence.get(e) or {}).get("source_locator"),
                                         "note": None} for e in sorted(set(counter))]})
    return out


# ---------------------------------------------------------------- stage 1 (G1 / A after stage 1)
def core_map(env1: dict | None, config: dict | None = None) -> dict:
    """{need_id: True / False / None (undetermined)} from the stage-1 R3 core-need records; absent = None.
    Engine 0.41.0 (COV1): no core judgement exists, every UR reads as False (not core) for the coverage rules."""
    from . import r3_need_rule
    if r3_need_rule.enabled(config):
        return {n.get("need_id"): False for n in (env1 or {}).get("needs") or [] if isinstance(n, dict)}
    out = {}
    for d in (env1 or {}).get("ur_details") or []:
        if isinstance(d, dict) and isinstance(d.get("core_need"), dict):
            out[d.get("need_id")] = d["core_need"].get("is_core")
    return out


def g1_findings(env: dict, active: list, offered: dict, config: dict | None, core_criteria=None,
                clarifications=None, excluded=frozenset()) -> list:
    """(code, severity, subject, message, waivable, content, evidence_ids) for R01-R03 and the R06 core status.
    Engine 0.27.0 (v2, C4): `clarifications` = the researcher's recorded criterion clarifications (B1 only).
    Engine 0.29.2 (ENG-P3-01): `excluded` = URs a person explicitly excluded; their evidence links stay as history."""
    return _tag_v1(_g1_findings(env, active, offered, config, core_criteria, clarifications, excluded), config) \
        + _cap_finding("stage1", len(active), config)


def _g1_findings(env: dict, active: list, offered: dict, config: dict | None, core_criteria=None,
                 clarifications=None, excluded=frozenset()) -> list:
    p = params(config)
    f = []
    act = {n.get("need_id"): n for n in active}
    f += link_findings(env, {nid: n.get("evidence_ids") for nid, n in act.items()}, set(offered), "UR",
                       historical=set(excluded or ()))
    # R01: an item cited as counterevidence of a UR is not also audited as supporting it (v0.10.8 evidence_audit)
    roles = role_map(links_of(env))
    for a in env.get("evidence_audit") or []:
        if not isinstance(a, dict):
            continue
        for nid in _ids(a.get("need_ids")):
            if "counterevidence" in roles.get((nid, a.get("evidence_id")), set()):
                f.append(_finding("R3_EVIDENCE_ROLE_MIXED", "return", nid, f"{a.get('evidence_id')} is counterevidence "
                                  f"of {nid} but its evidence_audit entry lists {nid} as generated / supported",
                                  eids=[a.get("evidence_id")]))
    # R02: descriptive notes (info only)
    for c in ur_evidence_counts(list(act.values()), links_of(env), offered):
        known = set(c["direct_participant_ids"]) | set(c["indirect_participant_ids"])
        if len(known) == 1 and not c["unknown_source_note"]:
            f.append(_finding("R3_SINGLE_PARTICIPANT", "info", c["ur_id"], f"{c['ur_id']} rests on one participant "
                              f"({sorted(known)[0]}): kept when explicit and in scope, never described as a shared or "
                              "group view (descriptive, no threshold)", content=c))
        if c["unknown_source_note"]:
            f.append(_finding("R3_PARTICIPANT_UNKNOWN", "info", c["ur_id"], c["unknown_source_note"], content=c))
    # R03: candidate trace
    by_ur: dict = {}
    for c in env.get("candidate_needs") or []:
        if not isinstance(c, dict):
            continue
        disp = c.get("disposition")
        cid = c.get("candidate_id")
        if disp in ("not_carried", "out_of_scope") and not _text(c.get("reason")):
            f.append(_finding("R3_CANDIDATE_REASON_MISSING", "return", str(cid), f"candidate {cid} is {disp} without a "
                              "reason (a need that leaves the analysis is recorded with its reason, never dropped)",
                              content=c))
        targets = [u for u in _ids(c.get("formal_need_ids")) if u in act]
        for u in targets:
            by_ur.setdefault(u, []).append(c)
        if p["merge_keeps_all_evidence"] and disp in ("kept", "merged", "split") and targets:
            kept = {e for u in targets for e in _ids(act[u].get("evidence_ids"))}
            kept |= {e for (t, e) in roles if t in targets}
            lost = [e for e in _ids(c.get("evidence_ids")) if e not in kept]
            if lost:
                f.append(_finding("R3_MERGE_EVIDENCE_LOST", "return", str(cid), f"candidate {cid} ({disp} into "
                                  f"{targets}) cites {lost}, which none of those URs keeps or links (a merge or split "
                                  "keeps every source's evidence)", content=c, eids=lost))
    if p["merged_ur_requires_subfacets"]:
        details = {d.get("need_id"): d for d in env.get("ur_details") or [] if isinstance(d, dict)}
        for u, cs in sorted(by_ur.items()):
            if len([c for c in cs if c.get("disposition") in ("kept", "merged")]) >= 2 \
                    and not (details.get(u) or {}).get("sub_aspects"):
                f.append(_finding("R3_MERGE_SUBFACETS_MISSING", "return", u, f"{u} merges candidates "
                                  f"{sorted(c.get('candidate_id') for c in cs)} but records no sub_aspects (each merged "
                                  "sub-aspect stays identifiable with its evidence)"))
    # R06: core status per UR (judged where the UR is formed; A checks itself, B1's QC confirms)
    details = {d.get("need_id"): d for d in env.get("ur_details") or [] if isinstance(d, dict)}
    from . import r3_v2
    from . import r3_need_rule
    for nid in sorted(act):
        if r3_need_rule.enabled(config):
            break  # engine 0.41.0 (COV1): the core status is not judged; the coverage check uses the other records
        cn = (details.get(nid) or {}).get("core_need")
        if r3_v2.is_v2(config) and isinstance(cn, dict) and cn.get("basis") == r3_v2.CORE_CLARIFIED:
            prob = r3_v2.core_problem_v2(cn, registered_criteria(core_criteria, config), clarifications or [])
        else:
            prob = core_problem(cn, registered_criteria(core_criteria, config))
        if prob:
            f.append(_finding("R3_CORE_NEED_MISSING", "return", nid, f"{nid}: {prob}", content=cn))
        elif cn["is_core"] is None and p["core_undetermined_blocks"]:
            f.append(_finding("R3_CORE_UNDETERMINED", "escalate", nid, f"{nid}: whether this is a core need cannot be "
                              f"determined ({(cn.get('rationale') or '').strip()[:200]}); it is treated as core until "
                              "clarified (pause and clarify; frequency and k never decide it)", content=cn))
    f += price_findings([n for n in env.get("needs") or [] if isinstance(n, dict) and n.get("need_id") in act],
                        "text", "need_id", "UR", config)
    return f


def registered_criteria(raw, config: dict | None) -> list:
    """The researcher's registered core-need criteria the R06 check applies ([] = none, or the rule is off)."""
    if not params(config)["core_by_registered_criteria"] or not isinstance(raw, list):
        return []
    return [c for c in raw if isinstance(c, dict) and isinstance(c.get("criterion_id"), str)]


def price_findings(items: list, text_key: str, id_key: str, kind: str, config: dict | None) -> list:
    """Q1 (a) (engine 0.21.0, info only): UR / DR texts that name a price or cost term; a person reads them."""
    terms = [t for t in params(config)["price_terms"] if isinstance(t, str) and t]
    out = []
    for it in items:
        txt = str((it or {}).get(text_key) or "")
        hit = sorted({t for t in terms if t.lower() in txt.lower()})
        if hit:
            out.append(_finding("R3_PRICE_TERM", "info", it.get(id_key), f"{it.get(id_key)} ({kind}) names {hit}: a "
                                "wish for something to be free, cheap or low-cost is a project constraint, not a "
                                f"{kind} (Q1 (a), researcher's choice; flagged only, a person reads it)",
                                content={"terms": hit}))
    return out


def core_problem(cn, criteria: list | None = None) -> str | None:
    if not isinstance(cn, dict):
        return "ur_details has no core_need record {is_core, basis, rationale}"
    core, basis = cn.get("is_core"), cn.get("basis")
    if criteria:  # C-1b: a registration exists, so it is the only basis of a core status
        ids = {c["criterion_id"] for c in criteria}
        named = cn.get("criterion_ids")
        if core is True and basis != CORE_REGISTERED:
            return (f"core need with basis {basis!r}; the researcher registered core-need criteria, so a core status "
                    f"rests on them alone: basis {CORE_REGISTERED} with criterion_ids from {sorted(ids)}")
        if core is True and (not isinstance(named, list) or not named or not set(named) <= ids):
            return f"criterion_ids {named!r} must name registered criteria ({sorted(ids)})"
    elif basis == CORE_REGISTERED:
        return f"basis {CORE_REGISTERED} but no core-need criteria are registered for this case"
    if core is True and basis not in CORE_BASES + (CORE_REGISTERED,):
        return f"core need with basis {basis!r}; allowed: {'/'.join(CORE_BASES)} (never frequency or k)"
    if core is False and basis != CORE_NOT:
        return f"not core but basis {basis!r} (expected {CORE_NOT})"
    if core is None and basis != CORE_UNDETERMINED:
        return f"undetermined but basis {basis!r} (expected {CORE_UNDETERMINED})"
    if core not in (True, False, None):
        return "is_core must be true, false or null"
    if not _text(cn.get("rationale")):
        return "core_need has no rationale"
    return None


def candidate_mapping(env1: dict, stage1_version=None) -> list[dict]:
    """X05 `candidate_ur_mapping` rows from the stage-1 candidate records (R03)."""
    needs = {n.get("need_id"): n for n in env1.get("needs") or [] if isinstance(n, dict)}
    details = {d.get("need_id"): d for d in env1.get("ur_details") or [] if isinstance(d, dict)}
    rows = []
    for c in env1.get("candidate_needs") or []:
        if not isinstance(c, dict):
            continue
        after = [u for u in _ids(c.get("formal_need_ids")) if u in needs]
        first = needs.get(after[0]) if after else None
        aspects = [a.get("text") for u in after for a in (details.get(u) or {}).get("sub_aspects") or []
                   if isinstance(a, dict) and a.get("text")]
        disp = c.get("disposition")
        rows.append({"mapping_id": str(c.get("candidate_id")), "operation": OPERATION.get(disp, "exclude"),
                     "before_ids": [str(c.get("candidate_id"))],
                     "before_versions": [version_of(c.get("text") or "") or "unknown"],
                     "after_ids": after, "after_versions": [version_of(needs[u].get("text") or "") or "unknown"
                                                             for u in after],
                     "reason": (c.get("reason") or "").strip() or "(未記錄)", "subfacets": aspects,
                     "experience_level": (first or {}).get("experience_level"),
                     "design_category": (first or {}).get("design_category"),
                     "evidence_ids": _ids(c.get("evidence_ids")),
                     "exclusion_reason": (c.get("reason") or None) if disp in ("not_carried", "out_of_scope") else None})
    return rows


# ---------------------------------------------------------------- stage 2 (G2 / A after stage 2)
def _cells(reqs: dict, need_ids: set) -> dict:
    out = {}
    for rid, r in reqs.items():
        for rel in r.get("relations") or []:
            if isinstance(rel, dict) and rel.get("need_id") in need_ids:
                out[(rid, rel["need_id"])] = rel
    return out


def material_of(rid: str, a: dict, tags: dict, cells: dict, p: dict) -> list[str]:
    """Why the engine treats a DR's assumption as material (candidate rules; [] = not material)."""
    why = []
    if a.get("material") is True:
        why.append("agent:" + ",".join(_ids(a.get("material_basis"))))
    cats = set(tags.get(rid, ())) & set(p["material_tag_categories"])
    if cats and a.get("assumption_class") in UNRESOLVED_CLASSES:
        why.append("R05-MATERIAL-TAG:" + ",".join(sorted(cats)))
    if p["sole_primary_response_is_material"] and a.get("assumption_class") == "assumption_to_validate":
        by_ur: dict = {}
        for (d, u), rel in cells.items():
            s = _strength(rel)
            if s is not None and s >= p["sole_primary_min_strength"]:
                by_ur.setdefault(u, set()).add(d)
        sole = sorted(u for u, ds in by_ur.items() if ds == {rid})
        if sole:
            why.append("R05-MATERIAL-SOLE:" + ",".join(sole))
    return why


def deep_review_selection(env2: dict, need_ids: set | None = None, config: dict | None = None,
                          disputed: set | None = None) -> dict:
    """R07 priority cells: '{DR}|{UR}' -> reasons. 7/9, a counterevidence link on the UR or the DR, a disputed cell (a
    decided relation in a targeted revision, or given), and a suspicious 0 (the UR and DR share supporting evidence)."""
    p = params(config)
    reqs = {r.get("requirement_id"): r for r in env2.get("requirements") or [] if isinstance(r, dict)}
    need_ids = need_ids if need_ids is not None else {rel.get("need_id") for r in reqs.values()
                                                      for rel in r.get("relations") or [] if isinstance(rel, dict)}
    counter_targets = {x.get("target_id") for x in links_of(env2) if x.get("role") == "counterevidence"}
    disputed = set(disputed or ())
    tr = env2.get("targeted_revision") or {}
    disputed |= {str(x.get("subject")) for x in tr.get("revision_log") or [] if isinstance(x, dict)
                 and "|" in str(x.get("subject"))}
    notes = {(nt.get("requirement_id"), nt.get("need_id")): nt for nt in env2.get("relation_notes") or []
             if isinstance(nt, dict)}
    out: dict = {}
    for (rid, nid), rel in sorted(_cells(reqs, set(need_ids)).items()):
        s = _strength(rel)
        why = []
        if s in p["deep_review_strengths"]:
            why.append(f"r={s}")
        if s is not None and (rid in counter_targets or nid in counter_targets):
            why.append("counterevidence")
        if f"{rid}|{nid}" in disputed:
            why.append("disputed")
        if s == 0 and p["suspicious_zero_shared_evidence"]:
            dr_ev = set(_ids(reqs[rid].get("evidence_ids")))
            ur_ev = set(_ids((notes.get((rid, nid)) or {}).get("evidence_ids")))
            shared = dr_ev & (ur_ev | set(_ids(rel.get("evidence_ids"))))
            if shared or nid in _ids(reqs[rid].get("linked_need_ids")):
                why.append("suspicious_zero")
        if why:
            out[f"{rid}|{nid}"] = why
    return out


def deep_review_selection_with_needs(env2: dict, needs: dict, config: dict | None = None,
                                     disputed: set | None = None) -> dict:
    """As deep_review_selection, with the URs' own evidence for the suspicious-zero test."""
    sel = deep_review_selection(env2, set(needs), config, disputed)
    p = params(config)
    if not p["suspicious_zero_shared_evidence"]:
        return sel
    reqs = {r.get("requirement_id"): r for r in env2.get("requirements") or [] if isinstance(r, dict)}
    for (rid, nid), rel in _cells(reqs, set(needs)).items():
        if _strength(rel) == 0 and set(_ids(reqs[rid].get("evidence_ids"))) & set(_ids(needs[nid].get("evidence_ids"))):
            reasons = sel.setdefault(f"{rid}|{nid}", [])
            if "suspicious_zero" not in reasons:
                reasons.append("suspicious_zero")
    return dict(sorted(sel.items()))


def g2_findings(env: dict, needs: dict, act: set, excluded: set, offered: dict, config: dict | None,
                cores: dict, blocks: dict | None = None, condition: str = "B1") -> list:
    """(code, severity, subject, message, waivable, content, evidence_ids) for R01 (DRs), R05, R06, R08.
    `needs` = approved URs by id, `act` = active DR ids, `cores` = core_map of the stage-1 output that was approved.
    Engine 0.26.0: in an `r3_ruleset: v1` run R05 is the C-10 assumption-level classification (r3_gov); `blocks` =
    {DR: assumption IDs} a researcher constraint forces into category 4 (B1 only), `condition` = A or B1."""
    return _tag_v1(_g2_findings(env, needs, act, excluded, offered, config, cores, blocks, condition), config) \
        + _cap_finding("stage2", len(act), config)


def _cap_finding(stage: str, n_active: int, config: dict | None) -> list:
    """Engine 0.35.0: the shared 10 / 20 count control as one shared finding (condition A and B1 alike; empty without the
    config key `count_cap`). Non-waivable: no person's accept lifts an over-cap list (the Step-5 / Step-10 export would
    refuse it anyway)."""
    from . import r3_count_cap
    issue = r3_count_cap.exceeded_issue(stage, n_active, config)
    return [(issue["code"], issue["severity"], issue["subject"], issue["message"], False, None, [])] if issue else []


def _g2_findings(env, needs, act, excluded, offered, config, cores, blocks, condition) -> list:
    from . import r3_gov
    v1 = r3_gov.is_v1(config)
    p = params(config)
    f = []
    reqs = {r.get("requirement_id"): r for r in env.get("requirements") or [] if r.get("requirement_id") in act}
    f += link_findings(env, {rid: r.get("evidence_ids") for rid, r in reqs.items()}, set(offered), "DR",
                       historical=set(excluded or ()))
    cells = _cells(reqs, set(needs))
    tags: dict = {}
    for t in env.get("mandatory_review_tags") or []:
        if isinstance(t, dict) and t.get("requirement_id") in reqs:
            tags.setdefault(t["requirement_id"], set()).add(t.get("category"))
    details = {d.get("requirement_id"): d for d in env.get("dr_details") or [] if isinstance(d, dict)}
    conflicts = [c for c in env.get("dr_conflicts") or [] if isinstance(c, dict)]
    impacts = [x for x in env.get("negative_impacts") or [] if isinstance(x, dict)]
    # R01-COUNTER: a DR's counterevidence becomes a limitation, alternative or mitigation somewhere
    if p["counterevidence_must_be_carried"]:
        for x in links_of(env):
            rid, eid = x.get("target_id"), x.get("evidence_id")
            if x.get("role") != "counterevidence" or rid not in reqs:
                continue
            a = (details.get(rid) or {}).get("r3_assumption") or {}
            carried = eid in _ids(a.get("counterevidence_ids"))
            if v1:  # engine 0.26.0: the justification and the assumptions carry counterevidence
                dv = details.get(rid) or {}
                carried |= eid in _ids((dv.get("r3_justification") or {}).get("counterevidence_ids"))
                carried |= any(eid in _ids((x.get("evidence") or {}).get("counterevidence_ids"))
                               for x in dv.get("r3_assumptions") or [] if isinstance(x, dict)
                               and isinstance(x.get("evidence"), dict))
            carried |= any(eid in _ids(c.get("counterevidence_ids")) for c in conflicts
                           if rid in (c.get("requirement_a"), c.get("requirement_b")))
            carried |= any(eid in _ids(i.get("evidence_ids")) for i in impacts if i.get("requirement_id") == rid)
            if not carried:
                f.append(_finding("R3_COUNTEREVIDENCE_UNHANDLED", "return", rid, f"{eid} is counterevidence of {rid} "
                                  "but appears in none of its r3_assumption counterevidence, DR conflicts or negative "
                                  "impacts (counterevidence is turned into a limitation, alternative or mitigation; it is "
                                  "not a penalty and need not remove the DR)", eids=[eid]))
    # R05 design assumptions
    if v1:  # engine 0.26.0 (C-10): assumption-level categories replace the DR-level class below
        f += r3_gov.g2_findings(env, set(reqs), tags, set(offered), config, blocks, condition)
    for rid in sorted(reqs) if not v1 else []:
        a = (details.get(rid) or {}).get("r3_assumption")
        prob = assumption_problem(a)
        if prob:
            f.append(_finding("R3_ASSUMPTION_MISSING", "return", rid, f"{rid}: {prob}", content=a))
            continue
        cls = a["assumption_class"]
        mat = material_of(rid, a, tags, cells, p)
        if cls == "no_need_basis_or_material_risk":
            f.append(_finding("R3_ASSUMPTION_NO_NEED_BASIS", "return", rid, f"{rid} is classed as having no need basis "
                              "or a material risk: it can stay a candidate but not enter the valid matrix; re-base it on "
                              "authorised evidence, narrow it, make it conditional or drop it", content=a))
        elif mat and cls == "assumption_to_validate":
            f.append(_finding("R3_ASSUMPTION_MATERIAL_UNRESOLVED", "return", rid, f"{rid}: material assumption still "
                              f"to be validated ({'; '.join(mat)}). First a conditional design with a basis, a narrower "
                              "function or authorised evidence; a person when that fails (B1). A material blocker is "
                              "never relabelled as 'to prototype'", content={"assumption": a, "material": mat}))
        elif cls == "assumption_to_validate":
            miss = [k for k in ("validation_direction", "responsible_role", "timing") if not _text(a.get(k))]
            if miss:
                f.append(_finding("R3_ASSUMPTION_PLAN_MISSING", "return", rid, f"{rid}: assumption to validate without "
                                  f"{miss} (an assumption left to the prototype stage names how, who and when)",
                                  content=a))
    # R06 coverage (replaces the v0.10.7 COVERAGE_GAP person escalation in R3 runs)
    cov = {c.get("need_id"): c for c in env.get("coverage") or [] if isinstance(c, dict)}
    for nid in sorted(needs):
        c = cov.get(nid)
        if c is None:
            continue  # COVERAGE_MISSING (v0.10.7) reports it
        core = cores.get(nid)
        as_core = core is True or (core is None and p["core_undetermined_blocks"])
        st = c.get("status")
        gap_ok = _text(c.get("gap")) and _text(c.get("improvement"))
        label = "core" if core is True else ("core status undetermined" if core is None else "not core")
        if st in ("unaddressed", "uncertain"):
            if as_core:
                f.append(_finding("R3_COVERAGE_CORE_GAP", "return", nid, f"{nid} ({label}) is {st}: refine a DR or "
                                  "propose one with evidence; no exception bypasses the minimum response of a core need, "
                                  "and the UR is never removed to pass", content=c))
            else:
                f.append(_finding("R3_COVERAGE_GAP", "return", nid, f"{nid} ({label}) is {st}: refine a DR or propose "
                                  "one with evidence first; a documented gap can then become an approved exception",
                                  waivable=True, content=c))
        elif st == "partial":
            if not gap_ok:
                f.append(_finding("R3_COVERAGE_PARTIAL_UNDOCUMENTED", "return", nid, f"{nid} is partial without both a "
                                  "gap and an improvement direction", content=c))
            elif as_core and p["core_partial_requires_person"]:
                f.append(_finding("R3_COVERAGE_CORE_PARTIAL", "escalate", nid, f"{nid} ({label}) is partially "
                                  f"covered: gap = {c.get('gap')}; improvement = {c.get('improvement')}. Kept only when "
                                  "the remaining gap does not affect the necessary analysis or safety", waivable=True,
                                  content=c))
            else:
                f.append(_finding("R3_COVERAGE_PARTIAL_KEPT", "info", nid, f"{nid} partial, non-blocking: gap = "
                                  f"{c.get('gap')}; improvement = {c.get('improvement')}", content=c))
        for x in c.get("aspect_coverage") or []:
            if isinstance(x, dict) and x.get("status") == "out_of_scope" and not _text(x.get("gap")):
                f.append(_finding("R3_ASPECT_OUT_OF_SCOPE_REASON", "return", nid, f"{nid} sub-aspect "
                                  f"{x.get('aspect_id')} is out of scope without its reason in `gap`", content=x))
    # R08 conflicts, graded apart from the roof correlation
    roof = {}
    for x in env.get("roof") or []:
        if isinstance(x, dict) and {x.get("requirement_a"), x.get("requirement_b")} <= set(reqs):
            roof[frozenset((x["requirement_a"], x["requirement_b"]))] = x.get("correlation")
    screen = {}
    for s in env.get("roof_screening") or []:
        if isinstance(s, dict) and isinstance(s.get("pair"), str) and "~" in s["pair"]:
            a, _, b = s["pair"].partition("~")
            screen[frozenset((a.strip(), b.strip()))] = s.get("screen")
    recs: dict = {}
    bad = []
    for i, c in enumerate(conflicts):
        a, b = c.get("requirement_a"), c.get("requirement_b")
        why = []
        if a not in reqs or b not in reqs or a == b:
            why.append(f"{a}~{b} is not a pair of two different active DRs")
        if c.get("relation_type") not in RELATION_TYPES:
            why.append(f"relation_type {c.get('relation_type')!r}")
        if c.get("relation_type") == "conflict" and c.get("severity") not in SEVERITIES:
            why.append("a conflict needs severity low / medium / high")
        if c.get("relation_type") in ("dependency", "cross_functional") and c.get("severity") is not None:
            why.append("severity grades conflicts only (null for a dependency / cross-functional link)")
        if c.get("relation_type") == "conflict" and not _text(c.get("severity_rationale")):
            why.append("no severity_rationale")
        k = frozenset((a, b))
        if k in recs and recs[k].get("relation_type") == c.get("relation_type"):
            why.append("duplicate pair")
        if why:
            bad.append(f"dr_conflicts[{i}] {a}~{b}: " + ", ".join(why))
            continue
        recs[k] = c
    if bad:
        f.append(_finding("R3_CONFLICT_INVALID", "return", "dr_conflicts", "; ".join(bad[:12]), content=bad))
    conflict_pairs = {k for k, c in recs.items() if c.get("relation_type") == "conflict"}
    need_record = {k for k, corr in roof.items() if corr in NEGATIVE_ROOF}
    need_record |= {k for k, s in screen.items() if s in ("conflict", "high_risk") and k <= set(reqs)}
    for k in sorted(need_record - conflict_pairs, key=lambda s: sorted(s)):
        a, b = sorted(k)
        f.append(_finding("R3_CONFLICT_RECORD_MISSING", "return", f"roof:{a}~{b}", f"{a}~{b} has a negative roof "
                          f"correlation or a conflict / high-risk screen ({roof.get(k)}, {screen.get(k)}) but no "
                          "dr_conflicts record with severity (the governance grade is kept apart from the roof sign)"))
    for k in sorted(conflict_pairs, key=lambda s: sorted(s)):
        c = recs[k]
        a, b = sorted(k)
        subj = f"roof:{a}~{b}"
        sev = c["severity"]
        floor = []
        if screen.get(k) == "high_risk":
            floor.append("screened high_risk")
        if p["severity_floor_untreated_tag"] and not _text(c.get("mitigation")):
            cats = (tags.get(a, set()) | tags.get(b, set())) & set(p["material_tag_categories"])
            if cats:
                floor.append("untreated conflict on a DR tagged " + "/".join(sorted(cats)))
        if floor and sev != "high":
            f.append(_finding("R3_CONFLICT_SEVERITY_FLOOR", "return", subj, f"{a}~{b} graded {sev} but "
                              f"{'; '.join(floor)}: the grade cannot be below high (a weak negative roof is not a low "
                              "risk)", content=c))
            continue
        if sev == "high":
            f.append(_finding("R3_CONFLICT_HIGH", "escalate", subj, f"{a}~{b} high conflict: "
                              f"{(c.get('severity_rationale') or '').strip()[:200]}. Blocks: a reasonable proposal first; "
                              "B1 escalates to a qualified person when it cannot be resolved; confirming a conflict is "
                              "not resolving it", content=c))
        elif sev == "medium" and not (_text(c.get("alternatives")) or _text(c.get("mitigation"))):
            f.append(_finding("R3_CONFLICT_MEDIUM_NO_PLAN", "return", subj, f"{a}~{b} medium conflict without "
                              "alternatives or mitigation", content=c))
        elif sev == "low":
            f.append(_finding("R3_CONFLICT_LOW", "info", subj, f"{a}~{b} low conflict: local revision by the "
                              "responsible agent", content=c))
    # R08: negative UR-DR effects name the UR
    for x in impacts:
        if x.get("requirement_id") in reqs and x.get("need_id") not in needs:
            f.append(_finding("R3_NEGATIVE_IMPACT_NEED", "return", str(x.get("requirement_id")),
                              f"negative impact of {x.get('requirement_id')} names UR {x.get('need_id')!r}, which is "
                              "not an approved UR (a negative UR-DR effect is listed apart, never a negative r)",
                              content=x))
    f += price_findings([reqs[r] for r in sorted(reqs)], "requirement_text", "requirement_id", "DR", config)
    return f


def assumption_problem(a) -> str | None:
    if not isinstance(a, dict):
        return "dr_details has no r3_assumption record"
    if a.get("assumption_class") not in ASSUMPTION_CLASSES:
        return f"assumption_class {a.get('assumption_class')!r} not one of {'/'.join(ASSUMPTION_CLASSES)}"
    if not isinstance(a.get("material"), bool):
        return "material must be true or false"
    basis = _ids(a.get("material_basis"))
    if any(b not in MATERIAL_BASES for b in basis):
        return f"material_basis {basis} has values outside {'/'.join(MATERIAL_BASES)}"
    if a["material"] and not basis:
        return "material without material_basis"
    if not a["material"] and basis:
        return "material_basis given but material is false"
    if not _text(a.get("rationale")):
        return "no rationale"
    return None


# ---------------------------------------------------------------- the audit record (X05 r3_audit, B5 part)
def build(env1: dict | None, env2: dict | None, evidence: dict, config: dict | None = None,
          approved_need_ids: set | None = None, active_dr_ids: set | None = None, deep_reviewed: set | None = None,
          mandatory_states: list | None = None, redesign_exits: list | None = None) -> dict:
    """The seven B5 categories of X05 `r3_audit` from the stored outputs (rating_records come from B4 consensus, and
    issue_records from the B6 lifecycle; both are added by the export in B7). Read-only; nothing is filled in: a section
    whose output does not exist yet is an empty list."""
    env1, env2 = env1 or {}, env2 or {}
    needs = [n for n in env1.get("needs") or [] if isinstance(n, dict)
             and (approved_need_ids is None or n.get("need_id") in approved_need_ids)]
    need_by = {n["need_id"]: n for n in needs}
    reqs = [r for r in env2.get("requirements") or [] if isinstance(r, dict)
            and (active_dr_ids is None or r.get("requirement_id") in active_dr_ids)]
    req_by = {r["requirement_id"]: r for r in reqs}
    links = []
    for env, known in ((env1, need_by), (env2, req_by)):
        for x in links_of(env):
            if x.get("target_id") in known:
                text = known[x["target_id"]].get("text") or known[x["target_id"]].get("requirement_text") or ""
                links.append({"target_id": x["target_id"], "target_version": version_of(text),
                              "evidence_id": x.get("evidence_id"), "role": x.get("role"),
                              "rationale": x.get("rationale") or "",
                              "source_locator": (evidence.get(x.get("evidence_id")) or {}).get("source_locator") or ""})
    p = params(config)
    cores = core_map(env1, config)
    dr_det = {d.get("requirement_id"): d for d in env2.get("dr_details") or [] if isinstance(d, dict)}
    tags: dict = {}
    for t in env2.get("mandatory_review_tags") or []:
        if isinstance(t, dict):
            tags.setdefault(t.get("requirement_id"), set()).add(t.get("category"))
    cells = _cells(req_by, set(need_by))
    assumptions = []
    from . import r3_gov
    for rid, r in sorted(req_by.items()):
        if r3_gov.is_v1(config):  # engine 0.26.0 (C-10): one X05 row per assumption, same exchange shape
            base = {"requirement_id": rid, "dr_version": version_of(r.get("requirement_text") or "") or "unknown",
                    "linked_need_ids": [u for u in _ids(r.get("linked_need_ids")) if u in need_by], "issue_id": None}
            assumptions += r3_gov.x05_rows(env2, rid, r, config, base, redesign_exits)
            continue
        a = (dr_det.get(rid) or {}).get("r3_assumption")
        if assumption_problem(a):
            continue
        mat = material_of(rid, a, tags, cells, p)
        blocking = a["assumption_class"] == "no_need_basis_or_material_risk" or \
            (bool(mat) and a["assumption_class"] == "assumption_to_validate")
        assumptions.append({"requirement_id": rid, "dr_version": version_of(r.get("requirement_text") or "") or "unknown",
                            "linked_need_ids": [u for u in _ids(r.get("linked_need_ids")) if u in need_by],
                            "assumption_class": a["assumption_class"], "material": bool(mat),
                            "rationale": a["rationale"], "supporting_evidence_ids": _ids(a.get("supporting_evidence_ids")),
                            "counterevidence_ids": _ids(a.get("counterevidence_ids")),
                            **{k: a.get(k) for k in ("limitations", "risk", "validation_direction", "responsible_role",
                                                     "timing")},
                            "blocking": blocking, "issue_id": None})
    coverage = []
    for c in env2.get("coverage") or []:
        if not isinstance(c, dict) or c.get("need_id") not in need_by:
            continue
        nid = c["need_id"]
        as_core = cores.get(nid) is True or (cores.get(nid) is None and p["core_undetermined_blocks"])
        rows = [("(整體)", c)] + [(x.get("aspect_id") or "?", x) for x in c.get("aspect_coverage") or []
                                   if isinstance(x, dict)]
        for sub, x in rows:
            st = x.get("status")
            coverage.append({"ur_id": nid, "subfacet": sub, "dr_ids": _ids(x.get("supporting_requirement_ids")),
                             "status": COVERAGE_EXPORT.get(st, "uncertain"),
                             "reason": ((c.get("disposition_proposal") or c.get("gap")) if sub == "(整體)" else
                                        x.get("gap")) or "(未記錄)", "gap": x.get("gap") or "",
                             "blocking": st in ("unaddressed", "uncertain") and as_core and sub == "(整體)",
                             "improvement": c.get("improvement") if sub == "(整體)" else None,
                             "approval_basis": None})
    deep = deep_review_selection_with_needs(env2, need_by, config)
    notes = {(nt.get("requirement_id"), nt.get("need_id")): nt for nt in env2.get("relation_notes") or []
             if isinstance(nt, dict)}
    relations = []
    for rid, r in sorted(req_by.items()):
        given = {rel.get("need_id"): rel for rel in r.get("relations") or [] if isinstance(rel, dict)}
        for nid in sorted(need_by):
            rel = given.get(nid)
            s = _strength(rel) if rel else None
            state = "assessed" if s is not None else ("insufficient_evidence" if rel is not None else "not_assessed")
            nt = notes.get((rid, nid)) or {}
            cell = f"{rid}|{nid}"
            relations.append({"ur_id": nid, "dr_id": rid, "ur_version": version_of(need_by[nid].get("text") or ""),
                              "dr_version": version_of(r.get("requirement_text") or ""),
                              "strength": s, "assessment_state": state,
                              "rationale": nt.get("strength_rationale") or nt.get("reason") or None,
                              "evidence_ids": _ids(nt.get("evidence_ids")),
                              "deep_review_status": ("deep_reviewed" if cell in (deep_reviewed or set()) else "not_reviewed")
                              if cell in deep else "basic_check",
                              "negative_impact": next((x.get("risk") for x in env2.get("negative_impacts") or []
                                                       if isinstance(x, dict) and x.get("requirement_id") == rid
                                                       and x.get("need_id") == nid), None)})
    roof = {frozenset((x.get("requirement_a"), x.get("requirement_b"))): x.get("correlation")
            for x in env2.get("roof") or [] if isinstance(x, dict)}
    review = {}
    for s in mandatory_states or []:
        review.setdefault(s.get("requirement_id"), []).append(s)
    conflicts = []
    for i, c in enumerate(x for x in env2.get("dr_conflicts") or [] if isinstance(x, dict)):
        a, b = c.get("requirement_a"), c.get("requirement_b")
        if a not in req_by or b not in req_by:
            continue
        refs = [f"{s.get('requirement_id')}:{s.get('category')}:{s.get('state')}" for s in review.get(a, []) + review.get(b, [])]
        conflicts.append({"conflict_id": f"CF-{a}-{b}-{c.get('relation_type')}", "requirement_a": a, "requirement_b": b,
                          "context": c.get("context"), "relation_type": c.get("relation_type"),
                          "roof_correlation": roof.get(frozenset((a, b))), "severity": c.get("severity"),
                          "severity_rationale": c.get("severity_rationale"),
                          "evidence_ids": _ids(c.get("evidence_ids")), "counterevidence_ids": _ids(c.get("counterevidence_ids")),
                          "mitigation": c.get("mitigation"), "alternatives": c.get("alternatives"),
                          "residual_risk": c.get("residual_risk"), "review_ref": "; ".join(refs) or None,
                          "issue_id": None})
    negatives = [{"need_id": x.get("need_id"), "requirement_id": x.get("requirement_id"),
                  "description": x.get("risk") or x.get("affected") or "", "evidence_ids": _ids(x.get("evidence_ids")),
                  "mitigation": x.get("handling_proposal")}
                 for x in env2.get("negative_impacts") or [] if isinstance(x, dict)
                 and x.get("requirement_id") in req_by and x.get("need_id") in need_by]
    return {"ruleset": {"ruleset_id": ruleset_id(config), "status": RULESET_STATUS, "params_sha256": sha256_obj(p)},
            "ur_evidence_counts": ur_evidence_counts(needs, links_of(env1), evidence),
            "evidence_links": links, "coverage": coverage, "relation_rationales": relations,
            "candidate_ur_mapping": candidate_mapping(env1), "design_assumptions": assumptions,
            "conflicts": conflicts, "negative_ur_dr_impacts": negatives,
            "deep_review_selection": deep}


AUDIT_SECTIONS = ("ur_evidence_counts", "evidence_links", "coverage", "relation_rationales", "candidate_ur_mapping",
                  "design_assumptions", "conflicts", "negative_ur_dr_impacts")


def section_errors(audit: dict) -> list[str]:
    """Validate each B5 section against the X05 `r3_audit` item schemas of R3-ext-0.2-draft (DEC-01)."""
    from .schema import get_schema, validate
    props = get_schema("r3x05_r3_audit")["properties"]
    errs = []
    for k in AUDIT_SECTIONS + tuple(x for x in ("issue_records", "rating_records") if x in audit):
        errs += [f"{k}: {e}" for e in validate(audit.get(k), props[k])]
    return errs


def pairs(ids) -> list:
    return list(combinations(sorted(ids), 2))


# engine 0.27.0 (R3-CANDIDATE-RULES-v2, r3_v2.py): the v2 codes. They only ever occur in a v2 run, so adding them here
# changes nothing for v0 / v1 runs. C3: the evidence-fidelity codes are never PERSON_CONFIRMABLE.
def _v2_codes():
    from . import r3_v2
    return r3_v2
_r3v2 = _v2_codes()
NON_WAIVABLE = NON_WAIVABLE | _r3v2.NON_WAIVABLE
RULE_OF_CODE.update(_r3v2.RULE_OF_CODE)
assert not (PERSON_CONFIRMABLE & _r3v2.NOT_CONFIRMABLE)
# engine 0.29.0 (R3-CANDIDATE-RULES-v3, r3_v3.py): P-4's R3_COUNTEREVIDENCE_REMOVED only occurs in a v3 run
from . import r3_v3 as _r3v3  # noqa: E402
NON_WAIVABLE = NON_WAIVABLE | _r3v3.NON_WAIVABLE
NON_WAIVABLE = NON_WAIVABLE | frozenset({"R3_COUNT_CAP_EXCEEDED", "R3_COUNT_CAP_ESSENTIAL_LOST"})  # engine 0.35.0
RULE_OF_CODE.update(_r3v3.RULE_OF_CODE)
assert not (PERSON_CONFIRMABLE & _r3v3.NOT_CONFIRMABLE)
