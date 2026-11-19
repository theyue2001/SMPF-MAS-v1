"""Decision-oriented pages of SMPF_Quality_House.pdf (CSI-0.1 P2-6, engine 0.8.0, RD-CSI-20261118).

Order after the integrated quality house (page 1, unchanged, 01_Project_Brief reference layout):
  2 one-page design decision summary          5 complete active DR list in priority order
  3 top-priority DRs with explanations         6 QFD / SOC prioritisation and sensitivity
  4 unmet needs and critical design risks      7 implementation dependencies and cross-functional requirements
                                               8 concise evidence and audit references
Raw audit logs stay in SMPF_Results.xlsx. Every number shown is a value the pinned calculator produced during the
run (or, on page 6, a labelled supplementary recomputation with the same pinned functions). Nothing here ranks,
decides or recommends; the design team's recorded decision is shown as recorded.
"""
from __future__ import annotations

from .. import csi
from ..csi_reporting import RESOLUTION_ZH, ROOF_FLAG_ZH, ROOF_STATE_ZH
from .model import CATEGORY_ZH, LEVEL_ZH, METHOD_ZH
from .review import ranking_rows

TOP_N = 5  # presentation: the first five positions (ties included); not a research threshold
COV_ZH = {"full": "完整", "partial": "部分", "unaddressed": "未回應", "uncertain": "不確定", "needs_recheck": "需重判",
          "unresolved": "未定", None: "—"}
SOC_ZH = {"comprehensibility": "可理解性", "manageability": "可管理性", "meaningfulness": "意義感"}
MANDATORY_ZH = {"privacy": "隱私", "safety": "安全", "accessibility": "無障礙", "regulatory": "法規"}


def _mand(cats) -> str:
    return "、".join(MANDATORY_ZH.get(c, c) for c in cats)

TITLES = {2: "2｜設計決策摘要", 3: "3｜優先設計要求與說明", 4: "4｜未滿足需求與關鍵設計風險",
          5: "5｜完整有效 DR 優先清單", 6: "6｜QFD／SOC 排序與敏感度分析", 7: "7｜實作相依與跨功能要求",
          8: "8｜證據與稽核索引（摘要）"}


def _order(m) -> tuple[list, str]:
    """Display order: the team's recorded method; before a decision the primary multiplicative M (provisional)."""
    rk = {r["requirement_id"]: r for r in m["rankings"]}
    if m.get("final"):
        return m["final"]["ordered"], f"依設計團隊決策（{METHOD_ZH[m['final']['method']]}）"
    return sorted(m["dr_ids"], key=lambda d: (rk[d]["multiplicative_rank"], d)), "暫定：依主要排序乘法 M（尚無設計團隊決策）"


def _T(p, x, y, widths, header, rows, title, size=7.5):
    """Painter.table on the decision pages: column widths are stretched in proportion to fill the usable page width
    and the type size grows with the page (the quality house may need A2 / A1); content is never cut."""
    k = max(1.0, p.W / 1191.0)
    total = p.W - 48
    s = sum(widths)
    ws = [w * total / s for w in widths] if s else widths
    return p.table(x, y, ws, header, rows, title, size=size * k)


def _name(m, rid) -> str:
    return f"{rid} {m['core_names'].get(rid) or ''}".strip()


def _mk(m, subject, value=None):
    """engine 0.9.0: the shared registry marker of a UR / DR (red text = confirmed error, yellow = requires review)."""
    mk = (m.get("markers") or {}).get(subject)
    v = subject if value is None else value
    return {"v": v, "mark": mk["class"]} if mk else v


def _issue_ids(m, subject) -> str:
    mk = (m.get("markers") or {}).get(subject)
    return "、".join(mk["issues"][:3]) + ("…" if mk and len(mk["issues"]) > 3 else "") if mk else ""


def quality_summary(p, y) -> float:
    """Decision summary block: historical gates next to the current integrity status, then the confirmed errors."""
    m = p.m
    ic, reg, an = m.get("integrity"), m.get("registry"), m.get("analysis")
    if not ic:
        return y
    from ..integrity import STATUS_ZH
    hist = "；".join(f"{h['gate']} {'通過' if h['passed'] else ('已取代' if h['superseded'] else '未通過')}"
                    f"（{h['attempts']} 次）" for h in ic["historical_gates"])
    cnt = reg["counts"]
    rows = [["歷史 Gate（照原紀錄）", hist],
            ["目前完整性（今日重新檢核）", {"v": f"{STATUS_ZH[ic['status']]}｜紅字 {ic['counts']['red']} 項、黃底 {ic['counts']['yellow']} 項"
                                     "（歷史通過不覆蓋目前的確認錯誤）", "mark": "red" if ic["status"] == "blocked" else
                                     ("yellow" if ic["status"] == "review_required" else None)}],
            ["議題狀態（Excel 同一份登錄）", f"已修正並驗證 {cnt['resolved_verified']}｜核准例外 {cnt['approved_exception']}｜"
                                     f"未解決 {cnt['unresolved']}｜不再出現但修正未證實 {cnt['closure_unverified']}（不算已修正）"],
            ["版本", f"run_id {m['ids']['run_id']}｜revision_id {m['ids'].get('revision_id')}｜export_id {m['ids'].get('export_id') or '-'}"]]
    y = _T(p, 24, y, [200, p.W - 48 - 200], ["分析狀態：" + an["label_zh"], "內容"], rows, p._title) - 8
    red = [it for it in reg["items"] if it["blocking"]]
    if red:
        rr = [[{"v": it["issue_id"], "mark": "red"}, {"v": it["subject"], "mark": "red"},
               (it.get("current_integrity") or {}).get("code") or it["code"], it["problem"][:150]] for it in red[:12]]
        if len(red) > 12:
            rr.append(["…", "", "", f"另 {len(red) - 12} 項，見 Excel「議題登錄」"])
        y = _T(p, 24, y, [110, 80, 170, p.W - 48 - 360], ["關鍵議題（紅字＝確認錯誤）", "對象", "代碼", "說明"], rr,
               p._title, size=7) - 8
    return y


def _top(m) -> list:
    rk = {r["requirement_id"]: r for r in m["rankings"]}
    order, _ = _order(m)
    field = "multiplicative_rank"
    if m.get("final"):
        from ..scoring import METHOD_RANK_FIELD
        field = METHOD_RANK_FIELD[m["final"]["method"]]
    return [rid for rid in order if rk[rid][field] <= TOP_N]


def _status_line(m) -> str:
    rs = m["csi_report"]["result_status"]
    return f"結果狀態：{rs['label_zh']}" + ("" if rs["completeness"] == "complete" else
                                           "　（部分結果原因見本頁「仍未完成」）")


def _box(p, y, title, rows, widths=None):
    widths = widths or [180, p.W - 48 - 180]
    return _T(p, 24, y, widths, [title, "內容"], rows, p._title) - 10


def decision_pages(p) -> None:
    m, rep = p.m, p.m["csi_report"]
    rk = {r["requirement_id"]: r for r in m["rankings"]}
    texts = {r["requirement_id"]: r for r in m["requirements"]}
    needs = {u["need_id"]: u for u in m["needs"]}
    cov = rep["coverage"]["per_ur"]
    order, order_note = _order(m)

    # ---------------------------------------------------------------- 2 decision summary
    p._title = TITLES[2]
    p.frame(p._title)
    rs = rep["result_status"]
    y = _T(p, 24, p.H - 62, [p.W - 48], ["結果狀態"], [[_status_line(m)]], p._title, size=10) - 8
    y = quality_summary(p, y)
    d = m.get("decision")
    if d:
        dec = [["主要排序方法", f"{METHOD_ZH[d['method']]}（乘法 M 為主要排序；加權加法 P 為敏感度分析）"],
               ["決策編號／版本", f"{d['decision_id']} v{d['decision_version']}｜{d['approved_by_role']} {d['approved_by']}"],
               ["設計目標", d["design_goal"]], ["決策理由", d["reason"]],
               ["權重", f"SOC {', '.join(f'{k}={v:.3f}' for k, v in d['soc_weights'].items())}｜α/β "
                        f"{d['integration_weights']['alpha']:.3f}/{d['integration_weights']['beta']:.3f}"]]
    else:
        dec = [["主要排序方法", "尚無設計團隊決策；三種排序皆已計算並保留，本頁為暫定版"]]
    wa = m["weight_approvals"]
    if any(w and w.get("parameter_status") == "development_test" for w in wa.values()):
        dec.append(["權重性質", "開發測試參數（非正式案例權重）"])
    y = _box(p, y, "決策", dec)
    led = rep["issue_ledger"]
    unmet = [u for u, x in cov.items() if x["recomputed"] in ("partial", "unaddressed", "needs_recheck", "uncertain", "unresolved")]
    nums = [["需求與設計要求", f"有效 UR {len(m['needs'])} 項｜有效 DR {len(m['dr_ids'])} 項｜"
                         f"未完整回應的 UR {len(unmet)} 項（{', '.join(unmet) or '無'}）"],
            ["強制覆核", "、".join(f"{r['requirement_id']}（{_mand(r['mandatory'])}）" for r in m["requirements"]
                                if r["mandatory"]) or "無"]]
    y = _box(p, y, "重點數字", nums)
    top = [[i + 1, _mk(m, rid, _name(m, rid)), rk[rid]["multiplicative_rank"], f"{rk[rid]['qfd_normalized']:.3f}",
            f"{rk[rid]['soc_weighted']:.3f}", rk[rid]["qfd_only_rank"], rk[rid]["weighted_additive_rank"]]
           for i, rid in enumerate(_top(m))]
    y = _T(p, 24, y, [50, p.W - 48 - 50 - 5 * 90, 90, 90, 90, 90, 90],
                ["位置", f"優先設計要求（{order_note}；前 {TOP_N} 名含並列）", "M 名次", "Q_j", "S_j", "QFD-only 名次",
                 "P 名次"], top, p._title) - 10
    pending = list(rs["partial_reasons"])
    pending += [f"{r['requirement_id']} 的{_mand(r['mandatory'])}覆核須另行完成（低名次不得刪除強制要求）"
                for r in m["requirements"] if r["mandatory"]]
    caveats = []
    if m.get("dev_test") or rs["data"] != "formal_evaluation":
        caveats.append("本結果為開發測試，非正式實證評估；不得作為正式研究結論。")
    if any(u.get("k_score_source") == "ai_estimate" for u in m["needs"]):
        caveats.append("部分 UR 重要度 k 為 AI 估計後經人工接受，錨點為未核定候選。")
    if m.get("ur_limit_trial"):
        caveats.append(f"UR 數量依個案試行規則 {m['ur_limit_trial']['policy_id']} 放行（{m['ur_limit_trial']['review_decision_id']}），"
                       "為本案個案決議，不是通用規則。")
    rows = [["仍未完成", "；".join(pending) or "無"], ["使用限制", " ".join(caveats) or "無"]]
    _box(p, y, "需要設計團隊／研究者處理", rows)

    # ---------------------------------------------------------------- 3 top priorities with explanations
    p._title = TITLES[3]
    p.frame(p._title)
    notes = rep["relation_notes"]
    rats = {}
    for x in rep["soc_dimension_rationales"]:
        rats.setdefault(x["requirement_id"], {})[x["dimension"]] = x
    # 0.9.0 (RD-QF-20261119 P2): lower text density - IDs, numbers and one short line each; the full relation
    # reasons and SOC rationales stay in SMPF_Results.xlsx (關係理由 / SOC sheets)
    rows = []
    for rid in _top(m):
        x = rk[rid]
        rels = sorted(((k, v) for k, v in m["relations"].items() if k.endswith(f"|{rid}") and v), key=lambda kv: -kv[1])
        prim = "、".join(f"{k.split('|')[0]}（r={v}）" for k, v in rels[:4]) or "—"
        sr = m["soc"]["ratings"].get(rid) or {}
        soc_txt = "／".join(f"{SOC_ZH[dm][:3]} {sr.get(dm)}" for dm in ("comprehensibility", "manageability", "meaningfulness"))
        why = (f"M 第 {x['multiplicative_rank']} 名｜Q {x['qfd_normalized']:.2f} × S {x['soc_weighted']:.2f}｜"
               f"QFD-only {x['qfd_only_rank']}、P {x['weighted_additive_rank']}")
        dep = next((r for r in rep["dependencies"]["rows"] if r["requirement_id"] == rid), {})
        extra = []
        if dep.get("depends_on"):
            extra.append(f"依賴 {', '.join(dep['depends_on'])}")
        if texts[rid]["mandatory"]:
            extra.append(f"強制覆核：{_mand(texts[rid]['mandatory'])}")
        unconfirmed = [a_ for a_ in dep.get("design_assumptions") or [] if a_.get("status") != "supported"]
        if unconfirmed:
            extra.append(f"未證實設計假設 {len(unconfirmed)} 項")
        iss = _issue_ids(m, rid)
        rows.append([_mk(m, rid, _name(m, rid)), _mk(m, rid, (texts[rid]["text"] or "")[:90] + "…"), why, prim, soc_txt,
                     "；".join(extra) or "—", iss or "—"])
    w = p.W - 48
    _T(p, 24, p.H - 62, [w * 0.13, w * 0.27, w * 0.17, w * 0.14, w * 0.1, w * 0.1, w * 0.09],
            ["設計要求", "說明（節錄）", "為何優先（系統值）", "主要回應的 UR", "SOC（C／M／Me）", "相依／強制覆核", "議題編號"],
            rows, p._title, size=7.5)

    # ---------------------------------------------------------------- 4 unmet needs and risks
    p._title = TITLES[4]
    p.frame(p._title)
    rows = []
    for nid in sorted(cov):
        x = cov[nid]
        if x["recomputed"] in ("full",):
            continue
        rows.append([_mk(m, nid), (needs[nid]["text"] or "")[:90], COV_ZH.get(x["claimed"]), COV_ZH.get(x["recomputed"]),
                     ", ".join(x["active_supporting"]) or "（無）", ", ".join(x["inactive_claimed"]) or "—",
                     x.get("gap") or "—", x.get("disposition_proposal") or "—"])
    w = p.W - 48
    y = _T(p, 24, p.H - 62, [45, w * 0.2, 55, 55, 90, 80, w * 0.25, w - 325 - w * 0.45],
                ["UR", "需求", "代理宣稱", "以有效 DR 重算", "有效支撐 DR", "已不在有效集合的 DR", "缺口", "建議處置（待人決定）"],
                rows or [["—", "所有 UR 都有完整回應", "", "", "", "", "", ""]], p._title, size=7) - 10
    risks = []
    for x in (m.get("v0107") or {}).get("negative_impacts") or []:
        risks.append(["負向影響", x.get("requirement_id"), f"{x.get('affected')}：{x.get('risk')}", x.get("handling_proposal") or "—"])
    for r in rep["roof_states"]["rows"]:
        if r["screen"] in ("conflict", "high_risk") or r["correlation"] in ("weak_negative", "strong_negative"):
            risks.append(["屋頂衝突", r["pair"], f"{ROOF_FLAG_ZH.get(r['screen'])}／{r['correlation'] or '未評'}：{r['note'] or ''}",
                          ROOF_STATE_ZH[r["state"]]])
    for x in rep["invalid_references"]:
        refs = x.get("refs") or {}
        if isinstance(refs, dict):
            where = "；".join(f"{k}（{'、'.join(v) if isinstance(v, list) else ''}）" for k, v in refs.items())
        else:
            where = ", ".join(refs)
        risks.append(["無效相依", _mk(m, x["subject"]), f"引用已不在有效集合（或不在本案）的項目：{where}；所述依賴無法追溯或實作",
                      "修訂 DR 文字或恢復被引用項目（CSI-0.1 不可豁免）"])
    for r in m["requirements"]:
        if r["mandatory"]:
            risks.append(["強制覆核", r["requirement_id"], _mand(r["mandatory"]), "須另行覆核；不因名次刪除"])
    if rep["quotes"]["count"]:
        risks.append(["引文不符", f"{rep['quotes']['count']} 處", "代理理由中引號內文字與所引證據原文不符（見 Excel「引文檢核」）",
                      "改為逐字引文或去掉引號"])
    _T(p, 24, y, [90, 110, w * 0.55, w - 200 - w * 0.55], ["類型", "對象", "內容", "處置／狀態"],
            risks or [["—", "—", "無", "—"]], p._title, size=7)

    # ---------------------------------------------------------------- 5 complete DR list
    p._title = TITLES[5]
    p.frame(p._title)
    y = _T(p, 24, p.H - 62, [p.W - 48], ["說明"],
                [[f"{order_note}。全部有效 DR 都列出；跨功能要求另見第 7 頁。Q_j＝0 或 M_j＝0 是相對值（本案有效集合最低者），"
                  "不代表沒有價值。"]], p._title) - 8
    rows = []
    for x in ranking_rows(m) if m.get("final") else sorted(ranking_rows(m), key=lambda r: (r["multiplicative_rank"],
                                                                                          r["requirement_id"])):
        rid = x["requirement_id"]
        pos = "—" if x["position"] is None else (f"{x['position']}（並列）" if x["tied"] else str(x["position"]))
        zero = "Q＝0（相對最低）" if x["q"] == 0 else ""
        rows.append([pos, _mk(m, rid, _name(m, rid)), csi.DR_TYPE_ZH.get(rep["dr_types"].get(rid)), x["multiplicative_rank"],
                     f"{x['m']:.3f}", f"{x['q']:.3f}", f"{x['s']:.3f}", x["qfd_only_rank"], x["weighted_additive_rank"],
                     _mand(texts[rid]["mandatory"]) or "—", zero])
    _T(p, 24, y, [60, p.W - 48 - 60 - 80 - 7 * 60 - 120, 80, 60, 60, 60, 60, 60, 60, 60, 120],
            ["位置", "設計要求", "類型", "M 名次", "M_j", "Q_j", "S_j", "QFD-only", "P 名次", "強制覆核", "註記"],
            rows, p._title, size=7.5)

    # ---------------------------------------------------------------- 6 rankings and sensitivity
    p._title = TITLES[6]
    p.frame(p._title)
    sv = m.get("supp_sensitivity") or {}
    nm = sv.get("normalization") or {}
    rows = [["計算方法（未變更）", "h_j＝Σk_i×r_ij；Q_j＝Min–Max（有效 DR 集合）；S_j＝Σw_d(x-1)/6；M_j＝Q_j×S_j（主要排序）；"
                          "P_j＝αQ_j＋βS_j（敏感度分析）。計算模組 SHA-256 釘選。"],
            ["正規化錨點", f"h 最小 {nm.get('h_min')}（{', '.join(nm.get('min_anchor') or [])}）→ Q＝0；"
                      f"h 最大 {nm.get('h_max')}（{', '.join(nm.get('max_anchor') or [])}）→ Q＝1"],
            ["相對零的解讀", sv.get("normalization", {}).get("note") or ""]]
    full = sv.get("full_set_qfd")
    if full:
        rows.append(["DR 集合變動（放回被排除的 DR）",
                     f"放回 {', '.join(full['readded'])} 後的 QFD-only 名次："
                     + "、".join(f"{k}:{v}" for k, v in sorted(full["qfd_only_rank"].items(), key=lambda kv: kv[1]))])
    y = _T(p, 24, p.H - 62, [200, p.W - 48 - 200], ["項目", "內容"], rows, p._title) - 10
    loo = (sv.get("dr_set") or {}).get("items") or []
    lrows = [[x["removed"], "是" if x.get("anchor_removed") else "否", len(x.get("q_changed") or []),
              f"{x['tau_b_m']:.3f}" if x.get("tau_b_m") is not None else "—", x.get("max_shift_m", "—"),
              f"{x['tau_b_p']:.3f}" if x.get("tau_b_p") is not None else "—", x.get("max_shift_p", "—")]
             for x in loo if x.get("status") == "ok"]
    y = _T(p, 24, y, [90, 110, 120, 120, 120, 120, 120],
                ["移除的 DR（逐一）", "是否為 Min–Max 錨點", "Q 值改變的 DR 數", "M 名次 τ_b", "M 最大名次變動",
                 "P 名次 τ_b", "P 最大名次變動"], lrows, p._title, size=7) - 10
    wa_ = sv.get("weighted_additive")
    if wa_:
        arows = [[f"α={x['alpha']:g}／β={x['beta']:g}", "是" if x["same_order_as_approved"] else "否",
                  f"{x['tau_b_vs_approved']:.3f}" if x["tau_b_vs_approved"] is not None else "—"] for x in wa_["per_alpha"]]
        y = _T(p, 24, y, [200, 200, 200], ["加權加法設定（明確給定的 α）", "與核准 α 的 P 排序相同", "τ_b"], arows,
                    p._title) - 10
    else:
        y = _T(p, 24, y, [p.W - 48], ["加權加法設定"], [["未提供 α 清單，本次未做 α 設定比較（OD-21：不設預設格點）"]],
                    p._title) - 10
    _T(p, 24, y, [p.W - 48], ["說明"], [[sv.get("statement_zh") or ""]], p._title)

    # ---------------------------------------------------------------- 7 dependencies and cross-functional requirements
    p._title = TITLES[7]
    p.frame(p._title)
    deps = rep["dependencies"]
    rows = []
    for r in deps["rows"]:
        if not (r["depends_on"] or r["dependents"] or r["role"] in ("cross_functional_requirement", "project_constraint")):
            continue
        src = {"dr_type": "DR 類型", "inferred_from_text_references": "推定（其他 DR 文字引用它）"}.get(r["role_source"], "—")
        rows.append([_name(m, r["requirement_id"]), csi.DR_TYPE_ZH.get(r["role"]), src,
                     ", ".join(r["depends_on"]) or "—", ", ".join(r["dependents"]) or "—",
                     {"structured": "結構化欄位", "text_reference": "文字引用", "none": "—"}.get(r["dependency_source"], "—")])
    y = _T(p, 24, p.H - 62, [p.W * 0.25, 110, 160, 140, 220, 100],
                ["設計要求", "角色", "角色來源", "依賴", "被誰依賴", "相依來源"],
                rows or [["—", "—", "—", "—", "—", "—"]], p._title, size=7.5) - 10
    y = _T(p, 24, y, [p.W - 48], ["說明"], [[
        "跨功能要求是其他 DR 必須遵守的條件（例如共用呈現、措辭或依據標示規範），與數值排序分開看：名次低不代表可以不做。"
        f"本案跨功能要求：{', '.join(deps['cross_functional']) or '無'}。"]], p._title) - 10
    rsr = rep["roof_states"]
    rrows = [[r["pair"], ROOF_FLAG_ZH.get(r["screen"]), r["correlation"] or "未評", ROOF_STATE_ZH[r["state"]], (r["note"] or "")[:120]]
             for r in rsr["rows"] if r["screen"] not in (None, "no_flag") or r["correlation"]]
    y = _T(p, 24, y, [110, 80, 110, 100, p.W - 48 - 400],
                ["DR 配對", "初篩旗標", "深審相關", "狀態", "說明"], rrows or [["—", "—", "—", "—", "無旗標配對"]],
                p._title, size=7) - 10
    _T(p, 24, y, [p.W - 48], ["屋頂矩陣狀態"], [[f"共 {rsr['pairs']} 組配對："
                                                   + "、".join(f"{ROOF_STATE_ZH[k]} {v}" for k, v in rsr["counts"].items())
                                                   + "。" + rsr["note"]]], p._title)

    # ---------------------------------------------------------------- 8 evidence and audit references
    p._title = TITLES[8]
    p.frame(p._title)
    es = m["evidence_summary"]
    prov = rep["evidence_by_provenance"]
    rows = [["引用的證據", f"{es['cited_evidence']} 則｜受訪者 {es['participants']} 位｜情境 {es['contexts']} 個｜"
                       + "、".join(f"{csi.PROVENANCE_ZH.get(k, k)} {v}" for k, v in prov.items())],
            ["引文檢核", f"引號內文字與所引證據原文不符 {rep['quotes']['count']} 處（逐筆見 Excel「引文檢核」）"],
            ["UR 分類", "、".join(f"{LEVEL_ZH[l]}／{CATEGORY_ZH[c]} {n}" for (l, c), n in sorted(m["classification_counts"].items()))]]
    reg = m.get("registry")
    for g, x in rep["issue_ledger"].items():
        if reg is not None:  # 0.9.0: one registry, four statuses (no bare "resolved")
            its = [it for it in reg["items"] if it["gate"] == g]
            rows.append([f"{g} 檢核", f"共 {x['attempts']} 次，最後結果 {x['final_decision']}（歷史）｜"
                                    + "、".join(f"{reg['definitions']['statuses'][s]} {sum(1 for it in its if it['status'] == s)}"
                                               for s in reg["definitions"]["statuses"])])
            continue
        rows.append([f"{g} 檢核", f"共 {x['attempts']} 次，最後結果 {x['final_decision']}｜"
                                + "、".join(f"{RESOLUTION_ZH[k]} {v}" for k, v in x["counts"].items())
                                + (f"｜不可豁免卻被豁免：{len(x['non_waivable_accepted'])}" if x["non_waivable_accepted"] else "")])
    for e in m["trace"]["exclusions"]:
        rows.append([f"排除 {', '.join(e['subjects'])}", f"{e.get('gate') or '—'}｜{(e.get('rationale') or '')[:200]}"])
    ids = m["ids"]
    rows.append(["版本", f"case_id {ids['case_id']}｜run_id {ids['run_id']}｜revision_id {ids.get('revision_id')}｜"
                       f"export_id {ids.get('export_id') or '-'}｜引擎 {ids['engine_version']}｜"
                       f"{ids['method_version']}｜決策 {ids['decision_id'] or '未決定'} v{ids['decision_version'] or '-'}"])
    rows.append(["完整紀錄", "證據、評估、Gate 歷程、議題帳、覆蓋重算、屋頂狀態、相依、敏感度與矩陣全文保存在 SMPF_Results.xlsx；"
                         "系統執行紀錄與 JSON 保存在 Run 目錄（非對外交付檔）。"])
    _T(p, 24, p.H - 62, [180, p.W - 48 - 180], ["項目", "內容"], rows, p._title, size=8)
