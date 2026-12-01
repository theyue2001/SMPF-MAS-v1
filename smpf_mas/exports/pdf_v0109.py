"""SMPF_Quality_House.pdf pages of handbook v0.10.9-dev (engine 0.11.0, RD-V0109-20261122). Same model as the workbook."""
from __future__ import annotations

from .. import g2_audit
from ..soc_provenance import SOURCE_ZH
from .v0109 import cell


def _j(x) -> str:
    if isinstance(x, list):
        return "；".join(str(i) for i in x)
    return "" if x is None else str(x)


def v0109_pages(p) -> None:
    m = p.m
    x = m.get("v0109")
    if not x:
        return
    el = x["eligibility"]
    # ------------------------------------------------------------ evaluation mode and the four concepts
    title = "附頁 X｜評估模式與四項治理概念（v0.10.9-dev）"
    p.frame(title)
    dev = el["development_completion"]
    fo = el["formal_eligibility"]
    head = [["評估模式", {"v": f"{x['mode']['label_zh']}｜{x['label']}", "mark": "red" if x["mode"]["mode"] == "DEVELOPMENT" else None}],
            ["結果狀態", ((m.get("csi_report") or {}).get("result_status") or {}).get("label_zh") or "—"],
            ["3 開發技術流程完成", ("完成" if dev["complete"] else "未完成：" + "；".join(dev["reasons"]))
             if dev["applicable"] else "不適用（非開發模式）"],
            ["4 正式評估資格", {"v": ("符合" if fo["eligible"] else "不符合：" + "；".join(fo["reasons"])),
                           "mark": None if fo["eligible"] else "red"}],
            ["說明", "歷史核准只是紀錄；目前有效性看內容是否變更；開發技術流程完成不代表實證有效；正式資格依資料來源判定。"]]
    y = p.table(24, p.H - 82, [150, p.W - 198], ["項目", "內容"], head, title)
    cur = {g["gate"]: g for g in el["current_validity"]}
    ge = {g["gate"]: g for g in ((m.get("v01010") or {}).get("gate_effective") or [])}  # Round 6B (B)
    rows = []
    for h in el["historical_approval"]:
        c = cur[h["gate"]]
        e = ge.get(h["gate"])
        eff = ({"v": e["effective_zh"], "mark": "red" if e["effective_kind"] in ("blocked", "stale", "none") else
                ("yellow" if e["effective_kind"] in ("provisional", "conditional") else None)} if e else "—")
        rows.append([h["gate"], "歷史通過" if h["historical_passed"] else "未通過", h.get("approved_ref") or "—",
                     {"v": c["state_zh"], "mark": "red"} if c["state"] in ("stale", "invalid_dependency") else c["state_zh"],
                     eff, "、".join(c["changed"]) or "—"])
    rel = (el.get("rules_v01010") or {}).get("release")
    # Round 6: historical approval and current validity do not say the gate has no blocking issue; 0.23.5 C-7a: an R3 run shows its R3 release instead (RD-R3-C7-20261201)
    if rel and not rel.get("superseded_by_r3"):
        rows.append(["G2 放行", {"v": rel["state"], "mark": "red" if rel["state"] == "BLOCKED" else None},
                     f"阻擋 {rel['n_blocking']}／不阻擋 {rel['n_nonblocking']}", "—",
                     {"v": rel["downstream_label"], "mark": "red" if rel["provisional"] else None},
                     "歷史通過與目前有效只說明核准紀錄與內容指紋；放行狀態另看阻擋議題"])
    y = p.table(24, y - 12, [50, 70, 110, 150, 230, p.W - 48 - 610], ["Gate", "1 歷史核准（紀錄）", "核准紀錄", "2 內容有效性（指紋）",
                                                                       "3 目前有效狀態（綜合；歷史核准不覆蓋阻擋）", "變更的內容"], rows, title)
    sc = x["soc_source_counts"]
    rows = [["SOC 評分來源（格數）", f"SIMULATED {sc['simulated']}｜受測者 {sc['participant']}｜缺受測者 {sc['participant_missing']}｜"
                                 f"AI 候選 {sc['ai_candidate']}｜研究者人工 {sc['human_reviewed']}｜棄權 {sc['abstain']}"],
            ["議題治理分類", "；".join(f"{(x.get('governance_zh') or {}).get(g, g)} {n}"
                                    for g, n in (x.get("governance_counts") or {}).items())],
            ["人工決定", f"實際人工決定 {sum(1 for d in x['decision_states'] if d['kind'] == 'approved_human')}｜"
                       f"模擬／沙盒決定（非實際人工）{sum(1 for d in x['decision_states'] if d['kind'] == 'simulated')} 筆 Gate 決定"
                       f"（含模擬更正與重驗紀錄共 {x.get('simulated_records')} 筆，與評估模式頁同一統計）｜"
                       f"待決請求 {x['pending_requests']}"],
            (["最終方法", "最終排序：研究者預登錄排序政策（乘法式 M）"] if x.get("r3") else
             ["方法決策", "模擬（非設計團隊決策）" if x["method_decision_simulated"] else "見決策紀錄"])]
    p.table(24, y - 12, [150, p.W - 198], ["項目", "內容"], rows, title)
    # ------------------------------------------------------------ readable matrix continuation
    needs = m["needs"]
    blocks = x["matrix_blocks"]
    special = {tuple(c) for c in (((x.get("audit") or {}).get("deterministic") or {}).get("relations") or {}).get("special_cells") or []}
    for bi, ids in enumerate(blocks, 1):
        title = f"附頁 Y{bi}｜QFD 關係矩陣可讀續頁（DR {ids[0]}–{ids[-1]}，{bi}/{len(blocks)}）"
        p.frame(title)
        names = m.get("core_names") or {}
        head = ["UR", "需求", "k"] + [f"{rid}\n{names.get(rid) or ''}" for rid in ids]
        rows = []
        for u in needs:
            r = [u["need_id"], u["text"], "未評估" if u.get("k") is None else u["k"]]
            for rid in ids:
                v = cell(m, u["need_id"], rid)
                r.append({"v": v, "mark": "yellow"} if v not in ("—", 0) and (rid, u["need_id"]) in special
                         else v)
            rows.append(r)
        rows.append(["h_j", "", ""] + [round(m["h"][rid], 4) for rid in ids])
        rows.append(["Q_j", "", ""] + [round(m["q"][rid], 4) for rid in ids])
        w0 = [40, 220, 30]
        colw = (p.W - 48 - sum(w0)) / max(1, len(ids))
        p.table(24, p.H - 82, w0 + [colw] * len(ids), head, rows, title, size=9)
    # ------------------------------------------------------------ audit, conflicts, mandatory reviews
    audit = x.get("audit") or {}
    det = audit.get("deterministic") or {}
    title = "附頁 Z｜G2 稽核、UR 覆蓋、k 與 r、衝突與強制審查（v0.10.9-dev）"
    p.frame(title)
    props = {str(q.get("issue_id")): q for q in audit.get("issues") or []}
    rows = [[it["issue_id"], it.get("requirement_id") or "—", _j(it.get("need_ids")),
             g2_audit.CATEGORY_ZH.get(it["category"], it["category"]),
             (props.get(it["issue_id"]) or {}).get("proposal") or "（代理未提案）",
             _app(x, it["issue_id"])] for it in det.get("issues") or []]
    y = p.table(24, p.H - 82, [90, 40, 80, 110, p.W - 48 - 520, 200],
                ["議題", "DR", "UR", "類別", "代理提案（不是決定）", "套用狀態"], rows, title, size=6.5)
    cp = {q.get("need_id"): q for q in audit.get("coverage") or []}
    rows = [[c["need_id"], c["status"], (cp.get(c["need_id"]) or {}).get("intended_meaning") or "—",
             _j((cp.get(c["need_id"]) or {}).get("missing_components")) or "—",
             g2_audit.GAP_ZH.get((cp.get(c["need_id"]) or {}).get("gap_type"), "—")] for c in det.get("coverage") or []]
    y = p.table(24, y - 12, [40, 50, 300, p.W - 48 - 510, 120], ["UR", "覆蓋", "完整意涵", "缺少的元件", "缺口類型"], rows,
                title, size=6.5)
    imp = det.get("importance") or {}
    ip = {q.get("need_id"): q for q in audit.get("importance") or []}
    chg = [[nid, s["k"], s["source"], (ip.get(nid) or {}).get("proposed_k"), _app(x, nid)]
           for nid, s in sorted((imp.get("by_need") or {}).items())
           if (ip.get(nid) or {}).get("proposed_k") not in (None, s["k"])]
    y = p.table(24, y - 12, [50, 50, 200, 60, p.W - 48 - 360],
                [f"k 變更提案（分布 {imp.get('distribution')}）", "目前", "來源", "提案", "套用狀態"],
                chg or [["無變更提案", "", "", "", ""]], title, size=6.5)
    rr = [[q.get("requirement_id"), q.get("need_id"), q.get("current_strength"), q.get("proposed_strength"),
           g2_audit.RELATION_BASIS_ZH.get(q.get("basis"), q.get("basis")), str(q.get("rationale") or "")[:160],
           _app(x, f"{q.get('requirement_id')}|{q.get('need_id')}")]
          for q in audit.get("relation_rechecks") or []
          if q.get("proposed_strength") != q.get("current_strength")
          or (q.get("requirement_id"), q.get("need_id")) in special]
    y = p.table(24, y - 12, [40, 40, 40, 40, 160, p.W - 48 - 520, 200], ["DR", "UR", "目前 r", "提案 r", "依據", "理由", "套用狀態"],
                rr or [["無變更提案", "", "", "", "", "", ""]], title, size=6.5)
    rows = [[c["pair"], {"v": c["state_zh"], "mark": "red" if c["state"] == "resolved_simulated" else None},
             "是" if c["high_impact"] else "否", c.get("priority_rule") or "—", c.get("resolution") or "—"]
            for c in x["conflicts"]]
    y = p.table(24, y - 12, [70, 200, 40, 300, p.W - 48 - 610], ["衝突", "狀態（確認≠解決）", "高影響", "優先規則", "解決紀錄"],
                rows, title, size=6.5)
    from .v01010 import SOURCE_ZH as _MR_SRC  # Round 6B (C)
    ms = (m.get("v01010") or {}).get("mandatory_summary")
    if ms:
        y = p.table(24, y - 12, [110, p.W - 158], ["強制設計審查名單", "歷史、新增與現行"], [["名單與來源", ms["text"]]], title, size=6.5)
    rows = [[r["review_id"], _MR_SRC.get(r.get("source"), r.get("source") or "—"), r["category_zh"],
             {"v": r["state_zh"], "mark": "red" if r["state"] == "reviewed_simulated"
              else ("yellow" if r["state"] != "reviewed_formal" else None)},
             {"confirmed": "已確認", "hypothetical": "假設性"}.get(r.get("risk_status"), "—"), r.get("outcome") or "—",
             r["authority"]] for r in x["mandatory_reviews"]]
    p.table(24, y - 12, [70, 70, 50, 240, 60, 110, p.W - 48 - 600], ["強制審查", "來源", "類別", "實際審查狀態", "風險性質", "結果", "決定權責"],
            rows, title, size=6.5)
    _ = SOURCE_ZH


def _app(x, ref) -> str:
    a = (x.get("applied") or {}).get(str(ref))
    if not a:
        return "未套用（待決）"
    return ("SIMULATED 模擬決定套用" if a["simulated"] else "人工決定套用") + ("" if a.get("verified") else "（未見）")
