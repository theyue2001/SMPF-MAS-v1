"""SMPF_Results.xlsx sheets of handbook v0.10.9-dev (engine 0.11.0, RD-V0109-20261122). Same model as the PDF."""
from __future__ import annotations

from openpyxl.styles import Font

from .. import conflicts as cf
from .. import g2_audit, mandatory_review as mr, soc_provenance

RED = Font(color="C00000", bold=True)


def _j(x) -> str:
    if isinstance(x, list):
        return "；".join(str(i) for i in x)
    if isinstance(x, dict):
        return "；".join(f"{k}：{v}" for k, v in x.items() if v not in (None, ""))
    return "" if x is None else str(x)


def _verdict(audit: dict, ref: str) -> str:
    vs = ((audit or {}).get("recheck_verdicts") or {}).get(str(ref)) or []
    return "；".join(f"{x.get('verdict')}：{x.get('reason') or ''}"[:200] for x in vs) or "（未覆核）"


def _applied(x: dict, ref: str) -> str:
    a = (x.get("applied") or {}).get(str(ref))
    if not a:
        return "未套用（待研究者決定）"
    return ("已套用（SIMULATED 模擬決定，非實際人工決定）" if a["simulated"] else "已套用（人工決定）") + \
        f" {a['decision_ref']}" + ("" if a.get("verified") else "（目前核准版本未見此值）")


def v0109_sheets(wb, m, header, row, widths, review_fill) -> None:
    x = m.get("v0109")
    if not x:
        return
    el = x["eligibility"]
    # ------------------------------------------------------------ evaluation mode and the four concepts
    ws = wb.create_sheet("評估模式與資格", 0)
    ws["A1"] = f"評估模式：{x['mode']['label_zh']}｜標示：{x['label']}"
    ws["A1"].font = RED if x["mode"]["mode"] == "DEVELOPMENT" else Font(bold=True)
    ws["A2"] = ("四項概念分開呈現：歷史 Gate 核准（紀錄）≠ 目前版本有效性 ≠ 開發技術流程完成 ≠ 正式評估資格。"
                "正式資格依資料來源判定（模擬值、模擬決定、受測者評分、強制審查），改標籤或檔名不能把開發結果變成正式結果。")
    header(ws, 4, ["Gate", "1 歷史核准（紀錄）", "核准紀錄", "核准時間", "2 內容有效性（指紋）", "變更的內容", "需重算", "3 目前有效狀態（綜合；歷史核准不覆蓋阻擋）"])
    ge = {g["gate"]: g for g in ((m.get("v01010") or {}).get("gate_effective") or [])}  # Round 6B (B)
    cur = {g["gate"]: g for g in el["current_validity"]}
    i = 5
    for h in el["historical_approval"]:
        c = cur.get(h["gate"]) or {}
        bad = c.get("state") in ("stale", "invalid_dependency")
        row(ws, i, [h["gate"], "歷史通過" if h["historical_passed"] else "未通過", h.get("approved_ref") or "—",
                    h.get("approved_at") or "—", c.get("state_zh"), "、".join(c.get("changed") or []) or "—",
                    ", ".join(c.get("recompute") or []) or "—", (ge.get(h["gate"]) or {}).get("effective_zh") or "—"],
            fill=review_fill if bad or (ge.get(h["gate"]) or {}).get("effective_kind") in ("blocked", "provisional", "stale") else None)
        i += 1
    rel = (el.get("rules_v01010") or {}).get("release")
    # Round 6: a gate can be historically passed AND currently valid AND still carry blocking issues (R11); 0.23.5 C-7a: an R3 run shows its R3 release instead (RD-R3-C7-20261201)
    if rel and not rel.get("superseded_by_r3"):
        row(ws, i, ["G2 條件放行（R11）", rel["state"], f"阻擋 {rel['n_blocking']}／不阻擋 {rel['n_nonblocking']}", "—", rel["downstream_label"],
                    "歷史通過與目前有效只說明核准紀錄與內容指紋；放行狀態另看阻擋議題", "—"],
            fill=review_fill if rel["state"] == "BLOCKED" else None)
        i += 1
    dev, fo = el["development_completion"], el["formal_eligibility"]
    i += 1
    row(ws, i, ["3 開發技術流程完成", "適用" if dev["applicable"] else "不適用（非開發模式）",
                "完成" if dev["complete"] else "未完成", dev["note_zh"]])
    for why in dev["reasons"]:
        i += 1
        row(ws, i, ["", "未完成原因", why])
    i += 1
    row(ws, i, ["4 正式評估資格", "符合" if fo["eligible"] else "不符合"])
    ws.cell(row=i, column=2).font = RED if not fo["eligible"] else Font(bold=True)
    for why in fo["reasons"]:
        i += 1
        row(ws, i, ["", "不符合原因", why])
    i += 2
    sc = x["soc_source_counts"]
    header(ws, i, ["SOC 評分來源（DR×構面格數）", "SIMULATED 模擬", "受測者 PARTICIPANT", "缺受測者評分", "AI 候選",
                   "研究者人工評分", "棄權（未評估）"] + (
                       ["獨立評分平均（非共識）" if x.get("independent_mean") else "使用者共識（R09）"] if x.get("r3") else []))
    row(ws, i + 1, ["格數", sc["simulated"], sc["participant"], sc["participant_missing"], sc["ai_candidate"],
                    sc["human_reviewed"], sc["abstain"]] + (
                        [sc.get("user_consensus", 0) + sc.get("independent_mean", 0)] if x.get("r3") else []))
    i += 3
    header(ws, i, ["議題治理分類", "件數"])
    for g, n in (x.get("governance_counts") or {}).items():
        i += 1
        row(ws, i, [(x.get("governance_zh") or {}).get(g, g), n])
    i += 2
    header(ws, i, ["人工決定類別", "件數"])
    kinds = {}
    for d in x["decision_states"]:
        kinds[d["kind"]] = kinds.get(d["kind"], 0) + 1
    row(ws, i + 1, ["實際人工決定（已記錄）", kinds.get("approved_human", 0)])
    row(ws, i + 2, ["模擬／沙盒決定（非實際人工決定；Gate 決定）", kinds.get("simulated", 0)])
    row(ws, i + 3, ["模擬決定紀錄合計（含模擬更正與重驗；與評估模式頁同一統計）", x.get("simulated_records")])
    row(ws, i + 4, ["待決的人工請求", x["pending_requests"]])
    widths(ws, [22, 22, 22, 26, 24, 30, 22])
    # ------------------------------------------------------------ SOC sources per cell
    ws = wb.create_sheet("SOC評分來源（模式）")
    ws["A1"] = ("每格 SOC 分數的來源：SIMULATED（開發模擬，非證據、非受測者）／受測者 PARTICIPANT（正式）／AI 候選／研究者人工評分／"
                "棄權。公式與量尺兩種模式相同。" + (
                    ("R3：分數為目標使用者獨立評分的算術平均（不是共識），經研究者核准後匯入；SIMULATED＝"
                     "SIMULATED_PARTICIPANT_RATINGS 開發產生器，不是使用者評分。")
                    if x.get("r3") and x.get("independent_mean") else
                    ("R3：分數只來自使用者共識（R09），由研究者錄入並確認；SIMULATED＝"
                     "SIMULATED_USER_CONSENSUS 開發產生器，不是使用者評分。" if x.get("r3") else "")))
    ws["A1"].font = Font(bold=True)
    header(ws, 2, ["DR", "構面", "分數", "來源", "受測者人數", "AI 候選（參考）"])
    i = 3
    for rid, dims in sorted(x["soc_cells"].items()):
        for d, c in dims.items():
            row(ws, i, [rid, d, c["value"] if c["value"] is not None else "未評估",
                        soc_provenance.SOURCE_ZH.get(c["state"], c["state"]), c.get("raters") or "—",
                        c.get("ai_candidate_reference") if c.get("ai_candidate_reference") is not None else "—"],
                fill=review_fill if c["state"] in ("simulated", "abstain", "participant_missing") else None)
            if c["state"] == "simulated":
                ws.cell(row=i, column=4).font = RED
            i += 1
    widths(ws, [8, 18, 8, 26, 12, 16])
    audit = x.get("audit") or {}
    det = audit.get("deterministic") or {}
    # ------------------------------------------------------------ G2 issues
    ws = wb.create_sheet("G2稽核議題")
    ws["A1"] = ("未解決 G2 議題逐項稽核：對應 UR／DR／Evidence、類別、代理提案（提案，不是決定）、獨立覆核、是否經記錄的決定套用。"
                f"稽核版本 {audit.get('version') or '—'}；狀態 {audit.get('status') or '—'}")
    ws["A1"].font = Font(bold=True)
    header(ws, 2, ["議題ID", "DR", "UR", "類別", "設計假設（狀態）", "Evidence ID", "代理提案", "處理方式", "獨立覆核",
                   "套用狀態"])
    props = {str(p.get("issue_id")): p for p in audit.get("issues") or []}
    for i, it in enumerate(det.get("issues") or [], 3):
        p = props.get(it["issue_id"]) or {}
        row(ws, i, [it["issue_id"], it.get("requirement_id"), _j(it.get("need_ids")),
                    g2_audit.CATEGORY_ZH.get(p.get("category") or it["category"], it["category"]),
                    f"{it.get('assumption') or '—'}（{it.get('assumption_status') or '—'}）",
                    _j(sorted(set(it.get("evidence_ids") or []) | set(p.get("evidence_ids") or []))),
                    p.get("proposal") or "（代理未提案）", {"automatic": "可自動（機械性）", "human_review": "需人工審查"}.get(
                        p.get("handling"), "—"), _verdict(audit, it["issue_id"]), _applied(x, it["issue_id"])])
    widths(ws, [16, 7, 14, 16, 36, 30, 60, 14, 40, 30])
    # ------------------------------------------------------------ coverage
    ws = wb.create_sheet("UR覆蓋缺口稽核")
    header(ws, 1, ["UR", "需求", "目前覆蓋", "支持 DR（r）", "完整意涵", "已回應", "缺少的元件", "缺口類型", "提案",
                   "提案 DR（功能目標／驗收條件）", "Evidence ID", "獨立覆核"])
    cp = {p.get("need_id"): p for p in audit.get("coverage") or []}
    for i, c in enumerate(det.get("coverage") or [], 2):
        p = cp.get(c["need_id"]) or {}
        pd = p.get("proposed_dr") or {}
        row(ws, i, [c["need_id"], c.get("text"), c["status"], _j([f"{s['requirement_id']}（{s['strength']}）"
                                                                    for s in c.get("supporting") or []]),
                    p.get("intended_meaning") or "—", _j(p.get("addressed")) or "—", _j(p.get("missing_components")) or "—",
                    g2_audit.GAP_ZH.get(p.get("gap_type"), p.get("gap_type") or "—"), p.get("proposal") or "—",
                    (f"{pd.get('functional_objective')}／" + _j(pd.get("verification_criteria"))) if pd else "—",
                    _j(p.get("evidence_ids")), _verdict(audit, c["need_id"])])
    widths(ws, [7, 30, 10, 26, 30, 26, 30, 16, 40, 40, 26, 36])
    # ------------------------------------------------------------ k audit
    ws = wb.create_sheet("k稽核")
    imp = det.get("importance") or {}
    ws["A1"] = ("UR 重要度 k（1–5）依未滿足後果判斷；不為分散而人為分配。分布：" +
                "、".join(f"k={k}：{n}" for k, n in (imp.get("distribution") or {}).items()) +
                f"；其中研究者佔位規則 k=1：{len(imp.get('k1_placeholder') or [])} 項")
    ws["A1"].font = Font(bold=True)
    header(ws, 2, ["UR", "目前 k", "來源", "提案 k", "功能後果", "操作／流程後果", "心理支持後果", "Evidence ID", "理由",
                   "獨立覆核", "套用狀態"])
    ip = {p.get("need_id"): p for p in audit.get("importance") or []}
    src_zh = {"ai_candidate_accepted": "AI 候選（人工接受）", "researcher_rule_placeholder": "研究者佔位規則（非證據）",
              "human_override": "人工覆寫", "user_consensus": "使用者共識（R09）",
              "independent_participant_mean": "參與者獨立評分平均（非共識）"}
    if x.get("r3"):  # engine 0.19.0 (R3 B7, R09): no AI k proposal exists; the proposal / applied columns do not apply
        ws["A1"] = ws["A1"].value + (
            "｜R3：k 為目標使用者獨立評分的算術平均（不是共識），沒有 AI 提案；「提案 k」「套用狀態」不適用"
            if x.get("independent_mean") else
            "｜R3：k 只來自使用者共識（R09），沒有 AI 提案；「提案 k」「套用狀態」不適用")
    for i, (nid, s) in enumerate(sorted((imp.get("by_need") or {}).items()), 3):
        p = ip.get(nid) or {}
        cons = p.get("consequences") or {}
        row(ws, i, [nid, s["k"], src_zh.get(s["source"], s["source"]),
                    p.get("proposed_k") if p.get("proposed_k") is not None else ("棄權：" + str(p.get("abstain_reason"))
                                                                                if p else "—"),
                    cons.get("functional") or "—", cons.get("operational") or "—", cons.get("psychological_support") or "—",
                    _j(p.get("evidence_ids")), p.get("rationale") or "—", _verdict(audit, nid),
                    "不適用（R3）" if x.get("r3") else _applied(x, nid)],
            fill=review_fill if s["source"] == "researcher_rule_placeholder" else None)
    widths(ws, [7, 8, 22, 10, 30, 30, 30, 26, 40, 36, 30])
    # ------------------------------------------------------------ relation audit
    ws = wb.create_sheet("r稽核")
    prof = (det.get("relations") or {}).get("profile") or {}
    ws["A1"] = (f"關係矩陣 {prof.get('cells')} 格：已評估 {prof.get('assessed')}、0（已評估無正向關係）{prof.get('zero')}、"
                f"正向 {prof.get('positive')}、null（未評估）{prof.get('not_assessed_null')}。null 永不轉為 0；不設非零配額；"
                "負向影響另列，不進正向矩陣。")
    ws["A1"].font = Font(bold=True)
    header(ws, 2, ["DR", "UR", "目前 r", "提案 r", "依據類型", "DR 機制", "UR 目標", "理由", "Evidence ID", "負向影響",
                   "獨立覆核", "套用狀態"])
    special_set = {tuple(c) for c in (det.get("relations") or {}).get("special_cells") or []}
    for i, p in enumerate(audit.get("relation_rechecks") or [], 3):
        ref = f"{p.get('requirement_id')}|{p.get('need_id')}"
        special = (p.get("requirement_id"), p.get("need_id")) in special_set
        row(ws, i, [p.get("requirement_id"), p.get("need_id"), p.get("current_strength"), p.get("proposed_strength"),
                    g2_audit.RELATION_BASIS_ZH.get(p.get("basis"), p.get("basis")), p.get("dr_mechanism"),
                    p.get("ur_objective"), ("【特別審查】" if special else "") + str(p.get("rationale") or ""),
                    _j(p.get("evidence_ids")), p.get("negative_effect") or "—", _verdict(audit, ref), _applied(x, ref)],
            fill=review_fill if special or p.get("proposed_strength") != p.get("current_strength") else None)
    widths(ws, [7, 7, 8, 8, 22, 30, 30, 50, 26, 26, 36, 30])
    # ------------------------------------------------------------ conflicts
    ws = wb.create_sheet("衝突狀態")
    ws["A1"] = "DR–DR 衝突：確認衝突存在 ≠ 已解決。高影響者升級人工審查。"
    ws["A1"].font = Font(bold=True)
    header(ws, 2, ["DR 組", "狀態", "高影響", "來源", "證據 vs 推論", "使用情境", "替代方案", "優先規則", "共存方式",
                   "待決事項", "解決紀錄", "Evidence ID"])
    pc = {}
    for p in audit.get("conflicts") or []:
        a, _, b = str(p.get("pair") or "").partition("~")
        pc[cf.pair_id(a, b)] = p
    for i, c in enumerate(x["conflicts"], 3):
        p = pc.get(c["pair"]) or {}
        row(ws, i, [c["pair"], c["state_zh"], "是" if c["high_impact"] else "否",
                    "；".join(s["kind"] for s in c["sources"]), p.get("evidence_vs_inference") or "—",
                    _j(p.get("scenarios")) or "—", _j(p.get("alternatives")) or "—",
                    c.get("priority_rule") or p.get("priority_rule") or "—", c.get("coexistence") or p.get("coexistence") or "—",
                    p.get("open_decision") or "—", (c.get("resolution") or "—") + (f"（{c['decision_ref']}）" if c.get("decision_ref") else ""),
                    _j(c.get("evidence_ids"))],
            fill=review_fill if not c["resolved"] else None)
        if c["state"] == "resolved_simulated":
            ws.cell(row=i, column=2).font = RED
    widths(ws, [12, 26, 8, 22, 30, 30, 40, 30, 30, 30, 30, 26])
    # ------------------------------------------------------------ mandatory reviews
    ws = wb.create_sheet("強制設計審查")
    from .v01010 import SOURCE_ZH as _MR_SRC  # Round 6B (C)
    ms = (m.get("v01010") or {}).get("mandatory_summary")
    ws["A1"] = ("強制設計審查不因 QFD×SOC 排序低而排除。確認清單 ≠ 審查；模擬審查（開發）≠ 實際具名覆核。"
                + ((" " + ms["text"]) if ms else ""))
    ws["A1"].font = Font(bold=True)
    header(ws, 2, ["審查ID", "DR", "類別", "實際審查狀態", "設計風險", "可能影響", "審查準則", "風險性質", "緩解措施", "決定權責",
                   "結果", "覆核者", "Evidence ID", "名單來源"])
    for i, r in enumerate(x["mandatory_reviews"], 3):
        from ..mandatory_review import CATEGORY_ZH as _MR_CAT  # Round 9: categories the risk screen added are shown, not lost
        _added = r.get("categories_added_by_risk_screen") or []
        _cat = r["category_zh"] + (("；風險篩查新增：" + "、".join(_MR_CAT.get(c, c) for c in _added)) if _added else "")
        row(ws, i, [r["review_id"], r["requirement_id"], _cat, r["state_zh"], r.get("risk") or r.get("tag_note"),
                    r.get("impact") or "—", _j(r.get("review_criteria")) or "—",
                    {"confirmed": "已確認（證據）", "hypothetical": "假設性（推論）"}.get(r.get("risk_status"), "—"),
                    _j(r.get("mitigations")) or "—", r["authority"], r.get("outcome") or "—",
                    f"{r.get('reviewer_role') or '—'} {r.get('reviewer_id') or ''}".strip(), _j(r.get("evidence_ids")),
                    _MR_SRC.get(r.get("source"), r.get("source") or "—")],
            fill=review_fill if r["state"] != "reviewed_formal" else None)
        if r["state"] == "reviewed_simulated":
            ws.cell(row=i, column=4).font = RED
    widths(ws, [10, 7, 8, 30, 36, 30, 36, 14, 40, 30, 16, 26, 26, 14])
    # ------------------------------------------------------------ issue governance per item
    ws = wb.create_sheet("議題治理分類")
    ws["A1"] = "五類：已修訂且不再被偵測（舊稱「已驗證解決」，不是 VERIFIED_RESOLVED）／已接受限制（實際人工）／模擬開發決定（非實際人工）／待決定／不再出現但未驗證（不算解決）"
    ws["A1"].font = Font(bold=True)
    header(ws, 2, ["議題ID", "Gate", "對象", "代碼", "原狀態", "治理分類"])
    for i, it in enumerate((m.get("registry") or {}).get("items") or [], 3):
        row(ws, i, [it["issue_id"], it["gate"], it["subject"], it["code"], it["status_zh"], it.get("governance_zh")],
            fill=review_fill if it.get("governance_class") in ("pending_decision", "simulated_development_decision") else None)
    widths(ws, [16, 6, 24, 34, 20, 30])
    # ------------------------------------------------------------ robustness additions
    ex = x.get("robustness_extra") or {}
    ws = wb.create_sheet("穩健性（錨點與零值）")
    ws["A1"] = "診斷用：移除 Min–Max 錨點後的排序比較；核准的正規化不變。相對零值說明（Q＝0 不代表沒有設計價值）。"
    ws["A1"].font = Font(bold=True)
    ar = ex.get("anchor_removal") or {}
    header(ws, 2, ["情境", "移除的 DR", "剩餘", "Kendall τ-b", "Spearman ρ", "最大名次變動", "Top-k 重疊"])
    i = 3
    for s in ar.get("scenarios") or []:
        row(ws, i, [s["scenario"], _j(s.get("removed")), s.get("remaining", "—"), s.get("kendall_tau_b", "—"),
                    s.get("spearman_rho", "—"), s.get("max_rank_shift", s.get("status", "—")),
                    _j([f"top{t['k']}：{t['overlap']}" for t in s.get("top_k") or []])])
        i += 1
    i += 1
    header(ws, i, ["DR", "h", "Q", "S", "說明"])
    for z in ex.get("zero_q_notes") or []:
        i += 1
        row(ws, i, [z["requirement_id"], z["h"], z["q"], z["s"], z["note_zh"]])
    widths(ws, [20, 20, 8, 12, 12, 14, 70])
