"""Engine 0.19.0, R3 B7: the R3 sheets of SMPF_Results.xlsx (field mapping 06_共同串接及驗收/04, R3-ext-0.2-draft X05).

The same writer serves conditions A and B1 and the complete and the partial / blocked workbook, so both conditions get
one common format. Every value comes from `r3_export.gather`; nothing is computed here. A missing value is shown as
missing, never invented; ranks appear only when the release is complete (R10, V-12).
"""
from __future__ import annotations

import json

from openpyxl.styles import Font

from .. import consensus, rating_input
from .. import r3_export as rx
from ..r3_a_handover import BASIS_RA2_ZH, BASIS_ZH, is_ra2_limitations
from ..r3_lifecycle import R3_STATUS_ZH
from .xlsx import _header as header
from .xlsx import _row as row
from .xlsx import _widths as widths

RED = Font(color="C00000", bold=True)
ROLE_ZH = {"direct_support": "直接支持", "indirect_support": "間接支持", "counterevidence": "反證",
           "context": "情境", "uncertain": "不確定"}
ASSUMPTION_ZH = {"direct_need_support": "直接需求支持", "reasonable_design_derivation": "合理設計推導",
                 "assumption_to_validate": "待驗證假設", "no_need_basis_or_material_risk": "無需求依據或重大風險"}
COVERAGE_ZH = {"full": "Full", "partial": "Partial", "none": "None", "uncertain": "Uncertain",
               "out_of_scope": "範圍外"}
OPERATION_ZH = {"keep": "保留", "merge": "合併", "split": "拆分", "exclude": "未納入", "out_of_scope": "範圍外"}
STAGE_ZH = {"passed": "通過", "partial": "部分", "blocked": "阻擋", "not_reached": "未到達",
            "in_progress": "進行中（未核准）"}  # engine 0.29.1 (ENG-B15-01): diagnostic exports of a running run only
REVIEW_ZH = {"pass": "通過", "conditional": "附條件通過", "block": "阻擋", "pending": "待覆核", "stale": "待覆核（DR 已改）"}
BASIS_REVIEW_ZH = {"cleared_by_re_review": "經重審解除阻擋", "block_confirmed": "重審後仍阻擋",
                   "cleared_by_text_change": "DR 文字修訂後重新審查，已回應先前阻擋"}  # engine 0.30.0 (O-P3-02)
KIND_ZH = {"PERSON": "具名真人", "SIMULATED": "SIMULATED（非真人）", "TEST_FIXTURE": "ENGINEERING TEST ONLY（非任何人的覆核）",
           "unknown_legacy": "舊紀錄（種類未記）"}
TYPE_ZH = {"review": "審查", "re_review": "重審"}


def review_suffix(r: dict) -> str:
    """Engine 0.30.0: how one mandatory-review row is qualified (simulated, engineering test, re-review basis)."""
    out = ""
    if r.get("simulated"):
        out += "（SIMULATED，非真人覆核）"
    if r.get("record_kind") == "TEST_FIXTURE":
        out += "（ENGINEERING TEST ONLY，非任何人的覆核）"
    if r.get("basis") in BASIS_REVIEW_ZH:
        out += "（" + BASIS_REVIEW_ZH[r["basis"]] + "）"
    return out
def safety_open_text(rel: dict) -> str | None:
    """Engine 0.36.0 (RESEARCH-OUTPUT RULE): the unresolved safety items of a release, as one line; None when none."""
    so = rel.get("safety_open") or {}
    parts = []
    if so.get("isolated"):
        parts.append(f"隔離項目（排除於有效計算與排序之外，原始分析紀錄保留）：{'、'.join(so['isolated'])}")
    if so.get("reviews_pending"):
        parts.append(f"強制覆核未完成（不是通過）：{'、'.join(so['reviews_pending'])}")
    if so.get("reviews_blocked"):
        parts.append(f"覆核結果為阻擋（未解決）：{'、'.join(so['reviews_blocked'])}")
    if so.get("invalidated_records"):
        parts.append("已由追加更正紀錄標為無效、不算覆核的先前登錄："
                     + "、".join(f"{x['review_id']}（{x['requirement_id']} {x['category']}）" for x in so["invalidated_records"]))
    return "；".join(parts) or None


RATING_ZH = {"confirmed": "已確認", "waiting_user_rating": "等待共識", "invalidated": "已失效（文字已實質變更）"}
MISSING = "未產生"

# the sheet names, in order (tests compare both conditions against this list)
SHEETS = ("R3發布狀態", "排序政策", "UR需求證據追溯", "R3候選UR對照", "R3設計假設", "R3 UR覆蓋", "R3關係與深審",
          "R3衝突與負向影響", "R3評分來源", "R3議題帳", "R3排序與敏感度")


def _ids(xs) -> str:
    return ", ".join(xs or []) or "—"


def _v(x):
    return MISSING if x is None else x


def front_sheets(wb, data: dict, index: int = 1) -> None:
    """「R3發布狀態」 and 「排序政策」, placed right after the description sheet."""
    rel = data["release"]
    ws = wb.create_sheet("R3發布狀態", index)
    ws["A1"] = "R3 發布狀態（R10）：分析完整度、產品驗證與正式資格分開記錄"
    ws["A1"].font = Font(bold=True, size=13)
    rows = [("分析完整度", rx.ANALYSIS_ZH[rel["analysis_status"]]),
            ("名次可公開", "是" if rel["ranks_publishable"] else "否：" + rx.NO_RANK_ZH),
            ("產品驗證", "not_validated（未驗證；完成分析不代表產品有效）"),
            ("正式評估資格", "不符合：" + "；".join(rel["formal_eligibility"]["reasons"])
             if not rel["formal_eligibility"]["eligible"] else "符合"),
            ("評估模式", data["evaluation_mode"]),
            ("含模擬值", "是：" + ("SIMULATED_PARTICIPANT_RATINGS" if data["ratings"].get("independent_mean") else "SIMULATED_USER_CONSENSUS") + " 等開發模擬值，不是使用者評分或任何人的決定"
             + ("；" + (rating_input.SIM_NOTICE_ZH if data["ratings"].get("independent_mean")
                      else consensus.SIMULATION_NOTICE_ZH) if data["ratings"]["simulated"] else "")
             if data["contains_simulated"] else "否"),
            ("阻擋／未完成原因", "；".join(rel["reasons"]) or "無"),
            *([("研究用輸出聲明", rel["safety_notice"])] if rel.get("safety_notice") else []),
            *([("未解決安全項目與隔離項目（已標記，不阻擋研究用輸出）", safety_open_text(rel))]
              if safety_open_text(rel) else []),
            ("合法成果階段", "、".join(rel["legal_stages"]) or "無"),
            ("Run 狀態", data["run_status"]),
            ("規則修訂", "R3（手冊 v0.11 R3／實驗二 v0.5-R3）"),
            ("候選規則", f"{data['ruleset']['ruleset_id']}（{data['ruleset']['status']}；參數 sha256 "
                     f"{data['ruleset']['params_sha256'][:16]}…；研究者於 RG 測試後凍結）"),
            ("case_id／run_id／條件", f"{data['case_id']}／{data['run_id']}／{data['condition']}")]
    lim = rel.get("a_handover_limitations") or []
    if lim:  # engine 0.28.0 (R-A1); 0.33.0 (R-A2)
        ra2 = is_ra2_limitations(lim)
        rows.append((f"A 交棒限制（{'R-A2' if ra2 else 'R-A1'}）", f"{len(lim)} 項；" + (BASIS_RA2_ZH if ra2 else BASIS_ZH)
                     + "：" + "；".join(f"{x['stage']} {x['code']}（{x['tier']}）{x.get('subject') or ''}" for x in lim)))
        exc = rel.get("a_handover_excluded") or []
        if exc:
            rows.append(("A 排除的無效輸入（R-A2）", f"{len(exc)} 項，仍留在紀錄中、不進計算：" + "；".join(
                f"{x['stage']} {x['id']}" for x in exc)))
    iso = rel.get("a_handover_isolated") or []
    if iso:  # engine 0.34.0 (R-A2): the diagnostic Quality House
        rows.append(("隔離的強制項目（R-A2，已標記）", f"{len(iso)} 項強制（安全／隱私／無障礙）項目未解並被隔離，計算與排序不含這些項目，"
                                               "原始分析紀錄保留；研究用輸出不阻擋，也不代表已通過安全審查：" + "；".join(
                                                   f"{x['stage']} {x['id']}（{'、'.join(x.get('codes') or [])}）" for x in iso)))
    stop = rel.get("stop")
    if stop:
        rows.append(("停止紀錄", f"{stop.get('reason')}｜階段 {stop.get('stage')}｜{stop.get('detail') or ''}"
                                 + (f"｜由 {stop['by']}" if stop.get("by") else "") + f"｜{stop.get('at') or ''}"))
    for i, (k, v) in enumerate(rows, 3):
        row(ws, i, [k, v])
        if k in ("分析完整度", "名次可公開") and rel["analysis_status"] != "complete":
            ws.cell(row=i, column=2).font = RED
        if k.startswith("未解決安全項目") or k.startswith("隔離的強制項目"):
            ws.cell(row=i, column=2).font = RED
    i = len(rows) + 4
    header(ws, i, ["階段", "狀態", "最終版本 hash"])
    for s in data["stage_status"]:
        i += 1
        row(ws, i, [f"Stage {s['stage']}", STAGE_ZH[s["status"]], s["final_version_hash"] or "—"])
    i += 2
    header(ws, i, ["強制覆核 DR", "類別", "狀態", "覆核者", "角色", "時間", "條件（責任角色、時限）"])
    if not rel["mandatory_reviews"]:
        i += 1
        row(ws, i, ["—", "", "無強制覆核標籤", "", "", "", ""])
    for r in rel["mandatory_reviews"]:
        i += 1
        conds = "；".join(f"{c.get('condition')}（{c.get('responsible_role')}，{c.get('due')}）"
                         for c in r.get("conditions") or [] if isinstance(c, dict)) or "—"
        row(ws, i, [r["requirement_id"], r["category"], REVIEW_ZH.get(r["status"], r["status"]) + review_suffix(r),
                    r.get("reviewer_id") or "—", r.get("reviewer_role") or "—", r.get("reviewed_at") or "—", conds])
    if rel.get("contains_review_test_fixture"):
        i += 1
        ws.cell(row=i, column=1, value="ENGINEERING TEST ONLY：本表含工程測試覆核紀錄（TEST_FIXTURE），不是任何人的覆核")
        ws.cell(row=i, column=1).font = RED
    hist = [(r, h) for r in rel["mandatory_reviews"] for h in r.get("history") or []]
    if hist:  # engine 0.30.0 (O-P3-02): every record, superseded and ineffective ones included (append-only)
        i += 2
        ws.cell(row=i, column=1, value="強制覆核歷程（只增不刪；被取代的阻擋仍列在此）")
        ws.cell(row=i, column=1).font = Font(bold=True)
        i += 1
        header(ws, i, ["DR／類別", "紀錄ID", "類型／種類", "結果", "取代的紀錄", "覆核者／角色", "時間", "依據"])
        for r, h in hist:
            i += 1
            row(ws, i, [f"{r['requirement_id']} {r['category']}", h["review_id"],
                        f"{TYPE_ZH.get(h['record_type'], h['record_type'])}／{KIND_ZH.get(h['record_kind'], h['record_kind'])}",
                        REVIEW_ZH.get(h["outcome"], h["outcome"]) + ("（無效，不算覆核）" if h.get("invalidated") else ""),
                        h.get("supersedes_id") or "—",
                        f"{h['reviewer_id']}／{h['reviewer_role']}", h["recorded_at"],
                        ("已由更正紀錄 " + str(h.get("invalidation_id")) + " 標為無效；原紀錄保留，不算覆核"
                         if h.get("invalidated") else "、".join(h.get("change_basis") or []) or "—")])
    widths(ws, [22, 70, 30, 18, 20, 26, 50, 30])

    ws = wb.create_sheet("排序政策", index + 1)
    ws["A1"] = "排序政策（研究者預登錄；D01、D02）"
    ws["A1"].font = Font(bold=True, size=13)
    reg = data["config"].get("ranking_policy_registration") or {}
    w = data["weights"]
    rows = [("說明", rx.POLICY_ZH),
            ("主要且最終排序", "Step 12 乘法式 M（M＝Q×S）"),
            ("補充排序", "Step 13 加權加法式 P（P＝αQ＋βS），基準 α/β＝0.5/0.5"),
            ("敏感度", "固定五組 α（QFD）＝0.1、0.3、0.5、0.7、0.9，β（SOC）＝1−α"),
            ("比較排序", "QFD-only"),
            ("並列", "競賽名次 1,1,3（與鎖定計算模組相同）"),
            ("登錄編號", reg.get("registration_id") or MISSING), ("政策編號", reg.get("policy_id") or MISSING),
            ("登錄者角色", reg.get("registered_by_role") or MISSING), ("登錄時間", reg.get("registered_at") or MISSING),
            ("SOC 權重", ", ".join(f"{k} {v}" for k, v in (w.get("weights") or {}).items()) or MISSING),
            ("SOC 權重核准", f"{w.get('decision_id') or MISSING}（{w.get('approved_by_role') or '—'}）"),
            ("SOC 權重核准性質", rx.soc_weights_status_zh(w)),
            ("公式", "未更動：QFD Min–Max、SOC (x−1)/6、Step 12 乘法、Step 13 加權加法；計算模組 sha256 見「說明」")]
    if reg.get("registered_by_role") == "synthetic_test_reviewer":
        rows.append(("性質", "合成工程測試登錄（synthetic_test_reviewer），不是研究核准"))
    for i, (k, v) in enumerate(rows, 3):
        row(ws, i, [k, v])
    widths(ws, [20, 110])


def record_sheets(wb, data: dict) -> None:
    a = data["audit"]
    links = {}
    for x in a.get("evidence_links") or []:
        links.setdefault((x["target_id"], x["role"]), []).append(x)
    ev = data["evidence"]
    ver = data["versions"]
    text = {n["need_id"]: n["text"] for n in data["needs"]}

    # UR evidence trace (R01 / R02)
    ws = wb.create_sheet("UR需求證據追溯")
    ws["A1"] = ("人數＝依匿名參與者 ID 去重；直接與間接互斥（同一人只算較強的一類），反向可與支持重疊；沒有參與者 ID 的證據列為"
                "未知來源，不推測。人數、反證、覆蓋、衝突與假設不進公式，也不是評估指標。品質屋 UR 文字不加人數。")
    ws["A1"].font = Font(bold=True)
    header(ws, 2, ["UR", "版本", "需求", "直接提及人數", "直接 匿名ID", "直接 Evidence ID", "間接支持人數",
                   "間接 匿名ID", "間接 Evidence ID", "反向偏好人數", "反向 匿名ID", "反證 Evidence ID（定位）",
                   "未知來源", "推論理由", "情境／不確定 Evidence ID"])
    rows = a.get("ur_evidence_counts") or []
    for i, x in enumerate(rows, 3):
        u = x["ur_id"]
        counter = "；".join(f"{c['evidence_id']}（{c.get('source_locator') or '無定位'}）"
                           for c in x.get("counterevidence") or []) or "—"
        row(ws, i, [u, ver.get(("UR", u), "—"), text.get(u, "—"), _v(x["direct_count"]), _ids(x["direct_participant_ids"]),
                    _ids([y["evidence_id"] for y in links.get((u, "direct_support"), [])]),
                    _v(x["indirect_count"]), _ids(x["indirect_participant_ids"]),
                    _ids([y["evidence_id"] for y in links.get((u, "indirect_support"), [])]),
                    _v(x["opposing_count"]), _ids(x["opposing_participant_ids"]), counter,
                    x.get("unknown_source_note") or "—", x.get("inference_rationale") or "—",
                    _ids([y["evidence_id"] for r in ("context", "uncertain") for y in links.get((u, r), [])])])
    if not rows:
        row(ws, 3, ["—", "", f"{MISSING}：第一階段沒有合法成果"])
    widths(ws, [8, 8, 36, 10, 16, 18, 10, 16, 18, 10, 16, 30, 40, 36, 20])
    ws.freeze_panes = "B3"

    # candidate UR mapping (R03)
    ws = wb.create_sheet("R3候選UR對照")
    header(ws, 1, ["對照", "處置", "原 ID", "原版本", "後 ID", "後版本", "理由", "子面向", "經驗層次", "設計面向",
                   "Evidence ID", "排除原因"])
    rows = a.get("candidate_ur_mapping") or []
    for i, x in enumerate(rows, 2):
        row(ws, i, [x["mapping_id"], OPERATION_ZH.get(x["operation"], x["operation"]), _ids(x["before_ids"]),
                    _ids(x["before_versions"]), _ids(x["after_ids"]), _ids(x["after_versions"]), x["reason"],
                    _ids(x["subfacets"]), x.get("experience_level") or "—", x.get("design_category") or "—",
                    _ids(x["evidence_ids"]), x.get("exclusion_reason") or "—"])
    if not rows:
        row(ws, 2, ["—", MISSING])
    widths(ws, [10, 8, 12, 14, 12, 14, 40, 24, 10, 10, 20, 36])

    # design assumptions (R05)
    ws = wb.create_sheet("R3設計假設")
    ws["A1"] = ("四類設計假設與重大旗標（R05）。待原型驗證的只能是非關鍵的效果、可行性或數值；重大未解假設阻擋，不得改標為待原型。")
    ws["A1"].font = Font(bold=True)
    header(ws, 2, ["DR", "版本", "連結 UR", "假設類型", "重大", "理由", "支持 Evidence ID", "反證 Evidence ID", "限制",
                   "風險", "驗證方向", "責任角色", "時機", "阻擋", "議題"])
    rows = a.get("design_assumptions") or []
    for i, x in enumerate(rows, 3):
        row(ws, i, [x["requirement_id"], ver.get(("DR", x["requirement_id"]), "—"), _ids(x["linked_need_ids"]),
                    ASSUMPTION_ZH.get(x["assumption_class"], x["assumption_class"]), "是" if x["material"] else "否",
                    x["rationale"], _ids(x["supporting_evidence_ids"]), _ids(x["counterevidence_ids"]),
                    x.get("limitations") or "—", x.get("risk") or "—", x.get("validation_direction") or "—",
                    x.get("responsible_role") or "—", x.get("timing") or "—", "是" if x["blocking"] else "否",
                    x.get("issue_id") or "—"])
        if x["blocking"]:
            ws.cell(row=i, column=14).font = RED
    if not rows:
        row(ws, 3, ["—", "", f"{MISSING}：第二階段沒有合法成果"])
    widths(ws, [8, 8, 14, 16, 6, 40, 16, 16, 24, 24, 24, 14, 12, 6, 12])

    # coverage (R06)
    ws = wb.create_sheet("R3 UR覆蓋")
    ws["A1"] = "轉譯覆蓋（R06），不是產品效果；r 高或 DR 多不代表 Full。核心 UR 為 None／Uncertain 時阻擋。"
    ws["A1"].font = Font(bold=True)
    header(ws, 2, ["UR", "子面向", "DR", "狀態", "理由", "剩餘缺口", "改善方案", "阻擋", "核准依據"])
    rows = a.get("coverage") or []
    for i, x in enumerate(rows, 3):
        row(ws, i, [x["ur_id"], x["subfacet"], _ids(x["dr_ids"]), COVERAGE_ZH.get(x["status"], x["status"]),
                    x["reason"], x["gap"] or "—", x.get("improvement") or "—", "是" if x["blocking"] else "否",
                    x.get("approval_basis") or "—"])
        if x["blocking"]:
            ws.cell(row=i, column=8).font = RED
    if not rows:
        row(ws, 3, ["—", MISSING])
    widths(ws, [8, 20, 18, 10, 44, 30, 30, 6, 20])

    # relations (R07)
    ws = wb.create_sheet("R3關係與深審")
    ws["A1"] = ("每個 UR×DR 格：0＝已評估無正向回應；null＝依證據無法評估（不是 0，計算等待）；負向影響另記於負向影響表。"
                "深審：r＝7／9、反證、爭議、可疑零值者優先，未宣稱全部深審。")
    ws["A1"].font = Font(bold=True)
    header(ws, 2, ["UR", "UR 版本", "DR", "DR 版本", "r", "評估狀態", "理由", "Evidence ID", "深審狀態", "負向影響"])
    rows = a.get("relation_rationales") or []
    for i, x in enumerate(rows, 3):
        row(ws, i, [x["ur_id"], ver.get(("UR", x["ur_id"]), "—"), x["dr_id"], ver.get(("DR", x["dr_id"]), "—"),
                    "null（未評估）" if x["strength"] is None else x["strength"], x["assessment_state"],
                    x.get("rationale") or "—", _ids(x["evidence_ids"]), x.get("deep_review_status") or "—",
                    x.get("negative_impact") or "—"])
    if not rows:
        row(ws, 3, ["—", "", MISSING])
    widths(ws, [8, 8, 8, 8, 10, 12, 50, 18, 14, 30])

    # conflicts and negative impacts (R08)
    ws = wb.create_sheet("R3衝突與負向影響")
    ws["A1"] = "衝突分級與屋頂相關分欄記錄（R08）：弱負屋頂不自動等於低風險；高風險衝突阻擋。"
    ws["A1"].font = Font(bold=True)
    header(ws, 2, ["衝突", "DR A", "DR B", "情境", "關係類型", "屋頂相關", "嚴重度", "分級理由", "Evidence ID",
                   "反證 Evidence ID", "緩解", "替代方案", "剩餘風險", "覆核", "議題"])
    rows = a.get("conflicts") or []
    from ..r3_export import adjudicated_pairs  # engine 0.26.0 (D-12): an adjudicated conflict stays, labelled
    adj = adjudicated_pairs(data.get("governance_v1"))
    for i, x in enumerate(rows, 3):
        pk = "~".join(sorted((x["requirement_a"], x["requirement_b"])))
        sev = x.get("severity") or "—"
        if pk in adj:
            sev = f"{sev}（已裁決 {adj[pk]['adjudication_id']}）"
        row(ws, i, [x["conflict_id"], x["requirement_a"], x["requirement_b"], x.get("context") or "—",
                    x["relation_type"], x.get("roof_correlation") or "—", sev,
                    x.get("severity_rationale") or "—", _ids(x["evidence_ids"]), _ids(x["counterevidence_ids"]),
                    x.get("mitigation") or "—", x.get("alternatives") or "—", x.get("residual_risk") or "—",
                    x.get("review_ref") or "—", x.get("issue_id") or "—"])
    i = len(rows) + 3
    if not rows:
        row(ws, i, ["—", "", "", "無衝突紀錄"])
    i += 2
    header(ws, i, ["負向影響 UR", "DR", "說明", "Evidence ID", "緩解"])
    negs = a.get("negative_ur_dr_impacts") or []
    for x in negs:
        i += 1
        row(ws, i, [x["need_id"], x["requirement_id"], x["description"], _ids(x["evidence_ids"]),
                    x.get("mitigation") or "—"])
    if not negs:
        row(ws, i + 1, ["—", "", "無負向影響紀錄"])
    widths(ws, [12, 8, 8, 24, 12, 14, 8, 30, 16, 16, 24, 24, 20, 12, 12])

    # rating sources (R09)
    rt = data["ratings"]
    ws = wb.create_sheet("R3評分來源")
    ind = bool(rt.get("independent_mean"))
    ws["A1"] = ((rating_input.SOURCE_SENTENCE_ZH + "。"
                 + (("本 run 含 " + rating_input.SIM_LABEL_ZH + "。" + rating_input.SIM_NOTICE_ZH + "。") if rt["simulated"] else ""))
                if ind else
                ("Step 5 重要度 k 與 Step 10 SOC 只來自使用者共識（R09），由研究者錄入並確認；沒有 AI 候選、代填或跨組值。"
                 + ("本 run 含 SIMULATED_USER_CONSENSUS（開發產生器，不是使用者評分）。" + consensus.SIMULATION_NOTICE_ZH + "。"
                    if rt["simulated"] else "")))
    ws["A1"].font = RED if rt["simulated"] else Font(bold=True)
    summary = [("Step 5 完整", "是" if rt["step5"]["complete"] else "否：等待 " + _ids(rt["step5"]["missing"])),
               ("Step 10 完整", "是" if rt["step10"]["complete"] else "否：等待 " + _ids(rt["step10"]["missing"])),
               ("匿名版本", rt["anonymous_version_id"] or MISSING),
               ("中立確認範本", "不適用（獨立評分，沒有共識會議）" if ind else rt["neutral_template"]),
               ("匯入紀錄", "；".join(f"{x['exchange_id']}（step {x['step']}，{x['imported_by']}，{x['imported_at']}"
                                     + ("，SIMULATED" if x["contains_simulated"] else "") + "）"
                                     for x in rt["imports"]) or "無")]
    for i, (k, v) in enumerate(summary, 2):
        row(ws, i, [k, v])
    i = len(summary) + 3
    header(ws, i, ["Step", "項目", "版本", "項目 hash", "構面", rating_input.SCORE_COL_ZH if ind else "共識分數", "狀態", "確認者", "確認時間", "匿名版本",
                   "中立確認（原分→最終分）", "改綁自", "來源交換檔"])
    for x in a.get("rating_records") or []:
        i += 1
        nc = x.get("neutral_confirmation")
        row(ws, i, [x["step"], x["item_id"], x["item_version"], x["item_hash"], x.get("dimension") or "—",
                    ("null" if x.get("approved_score") is None else x["approved_score"]) if ind else
                    ("null" if x["consensus_score"] is None else x["consensus_score"]),
                    (rating_input.RATING_STATUS_ZH.get(x["rating_status"]) if ind else None)
                    or RATING_ZH.get(x["rating_status"], x["rating_status"]), x.get("confirmed_by") or "—",
                    x.get("confirmed_at") or "—", x["anonymous_version_id"],
                    f"{nc['original_score']}→{nc['final_score']}（{nc['outcome']}，{nc['template_id']}）" if nc else "—",
                    x.get("rebound_from_item_hash") or "—", x["source_exchange_id"]])
    if not a.get("rating_records"):
        row(ws, i + 1, ["—", MISSING + ("：尚未匯入任何獨立評分彙整" if ind else "：尚未匯入任何共識評分")])
    widths(ws, [8, 10, 8, 20, 16, 10, 16, 30, 26, 14, 26, 20, 30])

    # issue ledger (A2 labels)
    ws = wb.create_sheet("R3議題帳")
    ws["A1"] = ("R3 八種議題標籤（A2）：提案不是修正；警示消失記為「不再出現但修正未證實」；核准例外不是修正。")
    ws["A1"].font = Font(bold=True)
    header(ws, 2, ["議題", "狀態", "原版本", "修訂版本", "驗證依據", "阻擋", "理由", "原問題", "Evidence ID", "影響項目",
                   "嚴重度", "責任角色", "授權範圍", "初稿 hash", "修訂 hash", "驗證者", "驗證時間", "驗證結果",
                   "例外依據"])
    rows = a.get("issue_records") or []
    for i, x in enumerate(rows, 3):
        row(ws, i, [x["issue_id"], R3_STATUS_ZH.get(x["status"], x["status"]), x["original_version"],
                    x.get("revised_version") or "—", x.get("verification_ref") or "—", "是" if x["blocking"] else "否",
                    x["reason"], x.get("original_problem") or "—", _ids(x.get("evidence_ids")),
                    _ids(x.get("affected_ids")), x.get("severity") or "—", x.get("responsible_role") or "—",
                    x.get("authorized_scope") or "—", x.get("draft_hash") or "—", x.get("revision_hash") or "—",
                    x.get("verified_by") or "—", x.get("verified_at") or "—", x.get("verification_result") or "—",
                    x.get("exception_basis") or "—"])
    if not rows:
        row(ws, 3, ["—", "無議題紀錄"])
    widths(ws, [16, 18, 10, 10, 16, 6, 40, 30, 16, 16, 10, 14, 20, 18, 18, 14, 20, 16, 20])

    # ranks and the fixed sensitivity sets (D01 / D02)
    ws = wb.create_sheet("R3排序與敏感度")
    pub = data["release"]["ranks_publishable"]
    ws["A1"] = ("主要且最終排序：Step 12 乘法式 M；補充：Step 13 P（基準 0.5/0.5）與五組敏感度；比較：QFD-only。數值皆為鎖定"
                "計算模組的輸出。" + ("" if pub else rx.NO_RANK_ZH))
    ws["A1"].font = Font(bold=True) if pub else RED
    alphas = [0.1, 0.3, 0.5, 0.7, 0.9]
    header(ws, 2, ["DR", "h", "Q", "n_C", "n_M", "n_Me", "S", "M（Step 12）", "P 基準（0.5/0.5）", "QFD-only 名次",
                   "M 名次（最終）", "P 基準名次"] + [f"P α={x}" for x in alphas] + [f"P 名次 α={x}" for x in alphas])
    rows = data["scores"]
    for i, x in enumerate(rows, 3):
        n = x["soc_normalized"] or {}
        sens = {s["alpha_qfd"]: s for s in x["p_step13_sensitivity"]}
        rk = (lambda f: _v(x[f])) if pub else (lambda f: "不公開")
        row(ws, i, [x["requirement_id"], _v(x["h_raw"]), _v(x["q_normalized"]), _v(n.get("comprehensibility")),
                    _v(n.get("manageability")), _v(n.get("meaningfulness")), _v(x["s_weighted"]), _v(x["m_step12"]),
                    _v(x["p_step13_baseline"]), rk("rank_qfd_only"), rk("rank_step12_m"), rk("rank_step13_baseline")]
            + [(sens[a]["p"] if a in sens else ("不公開" if not pub else MISSING)) for a in alphas]
            + [(sens[a]["rank"] if a in sens else ("不公開" if not pub else MISSING)) for a in alphas])
    if not rows:
        row(ws, 3, ["—", f"{MISSING}：第二階段沒有合法成果"])
    widths(ws, [8, 8, 10, 8, 8, 8, 10, 12, 14, 12, 12, 12] + [10] * 10)


def governance_sheet(wb, data: dict) -> None:
    """Engine 0.26.0 (D-12, r3_ruleset v1, B1): the researcher's decisions, kept apart from the evidence sheets."""
    gov = data.get("governance_v1")
    if not gov:
        return
    ws = wb.create_sheet("R3研究者決定（非實證）")
    ws["A1"] = ("研究者決定（非實證證據）：決定限制（C-9）與高衝突裁決（C-11）是決定紀錄，不是 Evidence。"
                "被裁決的衝突保留原嚴重度，不刪除、不隱藏。" + gov["ruleset_id"])
    ws["A1"].font = Font(bold=True)
    header(ws, 2, ["限制", "類型", "選擇", "狀態", "原文", "決定者角色", "模擬", "來源"])
    i = 2
    for c in gov["constraints"]:
        i += 1
        row(ws, i, [c["constraint_id"], c["kind"], json.dumps(c["selector"], ensure_ascii=False), c["status"],
                    c["text"], c["role"] or "—", "SIMULATED" if c["simulated"] else "否",
                    json.dumps(c["source"], ensure_ascii=False) if c.get("source") else "—"])
    if not gov["constraints"]:
        i += 1
        row(ws, i, ["—", "無限制"])
    i += 2
    header(ws, i, ["裁決", "DR 對", "原嚴重度", "選定取捨", "理由", "需求滿足", "殘餘風險", "強制覆核", "狀態",
                   "決定者角色", "模擬"])
    for x in gov["adjudications"]:
        i += 1
        row(ws, i, [x["adjudication_id"], x["pair"], x["original_severity"], x["selected_alternative"], x["rationale"],
                    "；".join(f"{n['need_id']} {n['status']}" + (f"（未滿足：{n.get('unmet')}）" if n.get("unmet") else "")
                             for n in x["need_fulfillment"]),
                    "；".join(f"{r.get('severity')}：{r.get('description')}" for r in x["residual_risks"]),
                    _ids(x["mandatory_reviews"]), x["state"], x["role"] or "—",
                    "SIMULATED" if x["simulated"] else "否"])
    if not gov["adjudications"]:
        i += 1
        row(ws, i, ["—", "無裁決"])
    v2 = gov.get("v2")
    if v2:  # engine 0.27.0 (R3-CANDIDATE-RULES-v2): C4 records, declines, redesign exits, lineage (decisions, not evidence)
        i += 2
        header(ws, i, ["v2 研究者決定", "類型", "對象", "內容", "理由／條件", "狀態"])
        for c in v2["criterion_clarifications"]:
            i += 1
            row(ws, i, [c["clarification_id"], "判準釐清（分類依據，非證據）", c["criterion_id"], c["text"],
                        c["applies_to"], "recorded"])
        for a in v2["design_inference_authorizations"]:
            i += 1
            row(ws, i, [a["authorization_id"], "授權的設計推論（非證據）", a["subject"], a["segment"], a["rationale"],
                        a.get("status") or "active"])
        for d in v2["scope_declines"]:
            i += 1
            row(ws, i, [d["decline_id"], "婉拒範圍擴大", d["item_id"],
                        f"缺口：{(d.get('coverage_gap') or {}).get('gap')}", f"{d.get('rationale')}；風險：{d.get('risk_statement')}",
                        d.get("status") or "—"])
        i += 2
        header(ws, i, ["重新設計出口", "DR", "原假設", "原版本", "後繼假設", "變更元素", "標示"])
        for e in v2["redesign_exits"]:
            i += 1
            row(ws, i, ["R3_REDESIGN_EXIT", e.get("requirement_id"), e.get("assumption_id"), e.get("from_version"),
                        "、".join(e.get("successors") or []), "、".join(e.get("changed_elements") or []), e.get("label")])
        if not v2["redesign_exits"]:
            i += 1
            row(ws, i, ["—", "無重新設計出口"])
        i += 2
        header(ws, i, ["假設沿革", "DR", "假設", "前版", "本版", "方式", "取代／被取代", "改變欄位"])
        for rid, rows_ in sorted((v2.get("lineage") or {}).items()):
            for x in rows_:
                i += 1
                row(ws, i, ["C6", rid, x.get("assumption_id"), x.get("from_version"), x.get("to_version"), x.get("how"),
                            "、".join(x.get("supersedes") or x.get("superseded_by") or []),
                            "、".join(x.get("changed_fields") or [])])
    widths(ws, [18, 22, 26, 14, 50, 16, 10, 30, 12, 12, 10])


def r3_sheets(wb, data: dict, front: int = 1) -> None:
    front_sheets(wb, data, front)
    record_sheets(wb, data)
    governance_sheet(wb, data)


# stored legacy statements (written into a run's records before R3) that name the design team's method decision; under
# R3 the record they refer to is the researcher's pre-registered ranking policy (D01)
R3_WORDING = (("設計團隊方法決策", "預登錄排序政策（最終方法）"),)


def r3_wording(wb) -> None:
    """Show the R3 meaning of a few legacy phrases in the workbook (the run's stored records are not changed); verbatim
    records whose hash is shown next to them (指示原文) keep their original wording."""
    for ws in wb.worksheets:
        cells = [c for r in ws.iter_rows() for c in r if isinstance(c.value, str)]
        keep = {c.column for c in cells if c.value == "指示原文"}
        for c in cells:
            if c.column in keep:
                continue
            for old, new in R3_WORDING:
                if old in c.value:
                    c.value = c.value.replace(old, new)
