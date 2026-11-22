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
    """engine 0.9.0: the shared registry marker of a UR / DR (red text = confirmed error, yellow = requires review).
    0.9.3: only issues about the whole UR / DR mark its ID or name; a field-level issue marks its own cell (_mkf)."""
    mk = (m.get("markers") or {}).get(subject)
    v = subject if value is None else value
    return {"v": v, "mark": mk["class"]} if mk else v


def _field(m, subject, prefix):
    """The strongest field-level marker of `subject` among field keys equal to prefix or starting with 'prefix:'."""
    fm = (m.get("field_markers") or {}).get(subject) or {}
    hits = [x for k, x in fm.items() if k == prefix or k.startswith(prefix + ":")]
    if not hits:
        return None
    return {"class": "red" if any(h["class"] == "red" for h in hits) else "yellow",
            "issues": [i for h in hits for i in h["issues"]]}


def _mkf(m, subject, prefix, value):
    mk = _field(m, subject, prefix)
    return {"v": value, "mark": mk["class"]} if mk else value


def _mkt(m, subject, value):
    """A UR / DR wording cell: marked by an issue about the whole item or about its wording."""
    mk = (m.get("markers") or {}).get(subject) or _field(m, subject, "text")
    return {"v": value, "mark": mk["class"]} if mk else value


def _issue_ids(m, subject) -> str:
    mk = (m.get("markers") or {}).get(subject)
    ids = list(mk["issues"]) if mk else []
    for x in ((m.get("field_markers") or {}).get(subject) or {}).values():
        ids += [i for i in x["issues"] if i not in ids]
    return "、".join(ids[:3]) + ("…" if len(ids) > 3 else "")


def _reassessed(m) -> dict:
    return {u["need_id"]: u for u in ((m.get("review") or {}).get("ur_reassessment") or [])}


def _missing_aspects(m, nid) -> str:
    u = _reassessed(m).get(nid)
    if not u:
        return "—"
    parts = [f"{a['id']} {a['text']}：{a['missing']}" for a in u.get("sub_aspects") or [] if a.get("missing")]
    return "；".join(parts) or "—"


def approved_disposition(m, nid) -> str | None:
    """0.9.5: the researcher's recorded disposition of a UR's coverage gap (post-run correction operations with a
    disposition), in words; None when nothing is recorded for the UR."""
    ops = [c for c in (m.get("corrections") or []) if c.get("need_id") == nid and c.get("disposition")]
    if not ops:
        return None
    kind = {"accepted_limitation": "已核准限制"}
    return "；".join(f"{kind.get(c['disposition'], c['disposition'])}"
                    + (f"（{c['aspect_id']}）" if c.get("aspect_id") else "")
                    + f"，{c['op_id']}，{c.get('reviewer_role')} {c.get('reviewer_id')} {str(c.get('decided_at'))[:10]}"
                    + ("" if c.get("verified") else "，未驗證") + f"：{c.get('disposition_basis')}" for c in ops)


def _mr_rows(m) -> dict:
    return {r["requirement_id"]: r for r in ((m.get("review") or {}).get("mandatory_reviews") or [])}


def issue_mark_summary(ic, reg) -> tuple[str, str | None]:
    """0.9.4: the one sentence both files use for the current red / yellow marks (the export check compares them).
    The confirmed-error count is the registry's, so a confirmed error found by a post-run review is counted once and
    shown red everywhere, next to the deterministic check's own count."""
    red_items = [i for i in reg["items"] if i["blocking"]]
    det = ic["counts"]["red"]
    extra = max(0, len(red_items) - det)
    live_ae = sum(1 for i in reg["items"] if i["status"] == "approved_exception" and i["marker"])
    text = (f"確認錯誤（紅字）{len(red_items)} 項" + (f"（確定性檢核 {det}、事後審查 {extra}）" if extra else "")
            + (f"：{'、'.join(i['issue_id'] for i in red_items[:6])}" if red_items else "")
            + f"｜需覆核未解決（黃底）{reg['open_yellow']} 項" + _open_split(reg)
            + f"｜核准例外但條件仍在（黃底）{live_ae} 項" + _accepted_split(reg))
    return text, ("red" if red_items else "yellow" if reg["open_yellow"] else None)


def _open_split(reg) -> str:
    """0.9.5: what the open yellow items are, in the categories of the shared registry (same words as the analysis
    status reasons)."""
    parts = _split(reg, "unresolved", ("researcher_decision", "mandatory_review", "design_assumption",
                                       "pending_specification", "unclassified"))
    return f"（{'、'.join(parts)}）" if parts and reg["open_yellow"] else ""


def _accepted_split(reg) -> str:
    parts = _split(reg, "approved_exception", ("accepted_limitation", "accepted_linked", "pending_specification"))
    return f"（{'、'.join(parts)}）" if len(parts) > 1 else ""


def _split(reg, status: str, keys) -> list:
    from ..issue_registry import CATEGORY_ZH, category_of
    n = {}
    for it in reg["items"]:
        if it["status"] == status and it.get("marker") != "red":
            k = category_of(it)
            n[k] = n.get(k, 0) + 1
    return [f"{CATEGORY_ZH[k]} {n[k]}" for k in keys if n.get(k)]


def detection_text(ic, reg) -> str:
    """0.9.5: the deterministic check counts conditions, the registry counts issues; say how they relate instead of
    showing two unexplained numbers."""
    from ..integrity import CODES as IC_CODES
    by = {}
    for f in ic["findings"]:
        by[f["code"]] = by.get(f["code"], 0) + 1
    parts = "、".join(f"{IC_CODES[c][2] if c in IC_CODES else c} {n}" for c, n in sorted(by.items(), key=lambda kv: -kv[1]))
    return (f"確定性檢核偵測到的條件：紅字 {ic['counts']['red']}、黃底 {ic['counts']['yellow']}"
            + (f"（{parts}）" if parts else "") + "；同一條件依處置可能是未解決議題或已核准限制，分類以議題登錄為準")


def _assumption_cell(m, rid, base: str = "", spec: bool = False):
    """0.9.4: one cell naming a DR's assumption issues: unconfirmed ones on yellow, a confirmed error in red, each its
    own segment (never one colour for both)."""
    fm = (m.get("field_markers") or {}).get(rid) or {}
    idx = lambda cls: sorted(int(k.split(":")[1]) for k, x in fm.items()  # noqa: E731
                             if k.startswith("assumption:") and x["class"] == cls)
    yel, red = idx("yellow"), idx("red")
    segs = [{"v": base, "mark": None}] if base else []
    if yel:
        segs.append({"v": "未證實假設 " + "、".join(f"#{i}" for i in yel), "mark": "yellow"})
    if red:
        segs.append({"v": "確認錯誤：假設 " + "、".join(f"#{i}" for i in red), "mark": "red"})
    if spec and _field(m, rid, "spec"):
        segs.append({"v": "規格項待設計團隊確認", "mark": _field(m, rid, "spec")["class"]})
    if not any(s["mark"] for s in segs):
        return base
    return {"segments": segs}


def registry_counts_text(reg) -> str:
    """The one wording of the registry counts used in both files (the export check compares them)."""
    cnt = reg["counts"]
    return (f"已修正並驗證 {cnt['resolved_verified']}｜核准例外 {cnt['approved_exception']}｜未解決 {cnt['unresolved']}｜"
            f"不再出現但修正未證實 {cnt['closure_unverified']}（不算已修正）")


def quality_summary(p, y) -> float:
    """Decision summary block: historical gates next to the current integrity status, then the confirmed errors."""
    m = p.m
    ic, reg, an = m.get("integrity"), m.get("registry"), m.get("analysis")
    if not ic:
        return y
    from ..integrity import STATUS_ZH
    hist = "；".join(f"{h['gate']} {'通過' if h['passed'] else ('已取代' if h['superseded'] else '未通過')}"
                    f"（{h['attempts']} 次）" for h in ic["historical_gates"])
    summary, scls = issue_mark_summary(ic, reg)
    rows = [["歷史 Gate（照原紀錄）", hist],
            ["目前完整性（今日以確定性規則重新檢核）",
             {"v": f"{STATUS_ZH[ic['status']]}｜{detection_text(ic, reg)}（歷史通過不覆蓋目前的確認錯誤）",
              "mark": "red" if ic["status"] == "blocked" else ("yellow" if ic["status"] == "review_required" else None)}],
            ["議題標記（PDF 與 Excel 共用）", {"v": summary, "mark": scls} if scls else summary],
            ["議題狀態（Excel 同一份登錄）", registry_counts_text(reg)],
            ["版本", f"run_id {m['ids']['run_id']}｜revision_id {m['ids'].get('revision_id')}｜export_id {m['ids'].get('export_id') or '-'}"
                   + (f"｜事後審查 {m['review']['review_id']}（基準 {m['review']['base'].get('revision_id')}）"
                      if m.get("review") else "")]]
    if reg.get("triage_counts"):
        # 0.9.5: the classification is now part of the shared marking sentence above (same categories and numbers as
        # the analysis status reasons and the workbook); this row only says who classified
        rows.insert(3, ["事後分類", "上列分類由 Claude 起草，不是人工決定；決定與處置見第 9 頁"])
    y = _T(p, 24, y, [200, p.W - 48 - 200], ["分析狀態：" + an["label_zh"], "內容"], rows, p._title) - 8
    red = [it for it in reg["items"] if it["blocking"]]
    if red:
        rr = [[{"v": it["issue_id"], "mark": "red"}, {"v": it["subject"], "mark": "red"},
               (it.get("current_integrity") or {}).get("code") or it["code"],
               ((it.get("triage") or {}).get("finding") or it["problem"])[:150]] for it in red[:12]]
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
                                           "　（部分結果原因見本頁「仍未完成」）" if rs["completeness"] == "partial" else
                                           "　（封鎖與未完成原因見本頁「仍未完成」）")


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
    # 0.9.3: URs the agent labelled full although an accepted exception records a gap (post-run review)
    flagged = sorted(u for u, f in (m.get("field_markers") or {}).items() if "coverage" in f and u not in unmet
                     and u in needs)
    mrs = _mr_rows(m)
    nums = [["需求與設計要求", f"有效 UR {len(m['needs'])} 項｜有效 DR {len(m['dr_ids'])} 項｜"
                         f"未完整回應的 UR {len(unmet)} 項（{', '.join(unmet) or '無'}）"
                         + (f"｜另 {len(flagged)} 項標完整但已核准例外記載缺口（{', '.join(flagged)}）" if flagged else "")],
            ["強制覆核", "、".join(f"{r['requirement_id']}（{_mand(r['mandatory'])}"
                                + (f"；{mrs[r['requirement_id']]['review_id']} 待覆核，未核准" if r["requirement_id"] in mrs
                                   and mrs[r["requirement_id"]]["status"] == "pending" else "") + "）"
                                for r in m["requirements"] if r["mandatory"]) or "無"]]
    y = _box(p, y, "重點數字", nums)
    top = [[i + 1, _mk(m, rid, _name(m, rid)), rk[rid]["multiplicative_rank"], f"{rk[rid]['qfd_normalized']:.3f}",
            f"{rk[rid]['soc_weighted']:.3f}", rk[rid]["qfd_only_rank"], rk[rid]["weighted_additive_rank"]]
           for i, rid in enumerate(_top(m))]
    y = _T(p, 24, y, [50, p.W - 48 - 50 - 5 * 90, 90, 90, 90, 90, 90],
                ["位置", f"優先設計要求（{order_note}；前 {TOP_N} 名含並列）", "M 名次", "Q_j", "S_j", "QFD-only 名次",
                 "P 名次"], top, p._title) - 10
    pending = list(rs["partial_reasons"])
    pending += [f"{r['requirement_id']} 的{_mand(r['mandatory'])}覆核須另行完成（低名次不得刪除強制要求）"
                + (f"；紀錄 {mrs[r['requirement_id']]['review_id']} 已備妥，待覆核" if r["requirement_id"] in mrs else "")
                for r in m["requirements"] if r["mandatory"]]
    if m.get("review"):
        from ..post_run_review import decision_rows, decision_status_text
        pending.append(decision_status_text(decision_rows(m["review"], m["registry"], m.get("corrections")))
                       + "，見第 9 頁")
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
        if unconfirmed and not _field(m, rid, "assumption"):
            extra.append(f"未證實設計假設 {len(unconfirmed)} 項")
        iss = _issue_ids(m, rid)
        # 0.9.3: a pending assumption or specification item marks only this cell, not the DR's name and wording;
        # 0.9.4: an unconfirmed assumption (yellow) and a confirmed error (red) are separate parts of the cell
        ext = _assumption_cell(m, rid, "；".join(extra), spec=True) or "—"
        rows.append([_mk(m, rid, _name(m, rid)), _mkt(m, rid, (texts[rid]["text"] or "")[:90] + "…"), why, prim,
                     soc_txt, ext, iss or "—"])
    w = p.W - 48
    _T(p, 24, p.H - 62, [w * 0.13, w * 0.27, w * 0.17, w * 0.14, w * 0.1, w * 0.1, w * 0.09],
            ["設計要求", "說明（節錄）", "為何優先（系統值）", "主要回應的 UR", "SOC（C／M／Me）", "相依／強制覆核", "議題編號"],
            rows, p._title, size=7.5)

    # ---------------------------------------------------------------- 4 unmet needs and risks
    p._title = TITLES[4]
    p.frame(p._title)
    rows = []
    reviewed = bool(m.get("review"))
    for nid in sorted(cov):
        x = cov[nid]
        cmk = _field(m, nid, "coverage")
        if x["recomputed"] in ("full",) and not cmk:
            continue
        # 0.9.3: the coverage marker sits on the UR, the recomputed status and the gap (not on the UR elsewhere); a
        # UR labelled full whose accepted exception records a gap is listed too
        gap = x.get("gap")
        if not gap and cmk:
            gap = "；".join(i["triage"]["finding"] for i in m["registry"]["items"]
                           if i["issue_id"] in cmk["issues"] and (i.get("triage") or {}).get("finding"))
        mark = (lambda v: {"v": v, "mark": cmk["class"]}) if cmk else (lambda v: v)
        # 0.9.5: the disposition in effect is the researcher's recorded one; the agent's G2 proposal is shown only
        # when no disposition is recorded (it is a proposal, not a decision)
        appr = approved_disposition(m, nid)
        row = [mark(nid), (needs[nid]["text"] or "")[:90], COV_ZH.get(x["claimed"]), mark(COV_ZH.get(x["recomputed"])),
               ", ".join(x["active_supporting"]) or "（無）", ", ".join(x["inactive_claimed"]) or "—",
               mark(gap or "—"), appr or ("代理建議（待人決定）：" + (x.get("disposition_proposal") or "—"))]
        if reviewed:
            row.insert(7, _missing_aspects(m, nid))
        rows.append(row)
    w = p.W - 48
    if reviewed:
        y = _T(p, 24, p.H - 62, [45, w * 0.15, 50, 55, 80, 70, w * 0.2, w * 0.2, w - 300 - w * 0.55],
               ["UR", "需求", "代理宣稱", "以有效 DR 重算", "有效支撐 DR", "已不在有效集合的 DR", "缺口",
                "缺少的子面向（事後重評）", "處置（已核准者列研究者決定）"],
               rows or [["—", "所有 UR 都有完整回應", "", "", "", "", "", "", ""]], p._title, size=7) - 10
    else:
        y = _T(p, 24, p.H - 62, [45, w * 0.2, 55, 55, 90, 80, w * 0.25, w - 325 - w * 0.45],
               ["UR", "需求", "代理宣稱", "以有效 DR 重算", "有效支撐 DR", "已不在有效集合的 DR", "缺口",
                "處置（已核准者列研究者決定）"],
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
    for it in m["registry"]["items"]:  # 0.9.3: confirmed errors on one field (e.g. found by the post-run review)
        if it["blocking"] and it.get("field_key", "entity") != "entity":
            tri = it.get("triage") or {}
            risks.append([{"v": "確認錯誤", "mark": "red"}, {"v": f"{it['subject']}（{it['issue_id']}）", "mark": "red"},
                          {"v": f"{tri.get('field') or it['field_key']}：{tri.get('finding') or it['problem']}", "mark": "red"},
                          tri.get("proposed_action") or "—"])
    mrs = _mr_rows(m)
    for r in m["requirements"]:
        if r["mandatory"]:
            mr = mrs.get(r["requirement_id"])
            if mr:
                from ..post_run_review import MR_STATUS_ZH
                st = f"{mr['review_id']}：{MR_STATUS_ZH[mr['status']]}；不因名次刪除"
                risks.append(["強制覆核", r["requirement_id"], _mand(r["mandatory"]),
                              {"v": st, "mark": "yellow"} if mr["status"] == "pending" else st])
            else:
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
        notes_ = ["Q＝0（相對最低）"] if x["q"] == 0 else []
        fm = _field(m, rid, "mandatory_review")
        mand = _mand(texts[rid]["mandatory"]) or "—"
        # 0.9.3: field-level issues are named in the note cell, which alone is marked; 0.9.4: yellow and red parts apart
        note = _assumption_cell(m, rid, "；".join(notes_))
        rows.append([pos, _mk(m, rid, _name(m, rid)), csi.DR_TYPE_ZH.get(rep["dr_types"].get(rid)), x["multiplicative_rank"],
                     f"{x['m']:.3f}", f"{x['q']:.3f}", f"{x['s']:.3f}", x["qfd_only_rank"], x["weighted_additive_rank"],
                     {"v": mand + "（待覆核）", "mark": fm["class"]} if fm else mand, note])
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
        sup = e.get("superseded") or []
        rows.append([f"排除 {', '.join(e['subjects'])}", f"{e.get('gate') or '—'}｜{e.get('request_id') or ''}｜"
                     f"{(e.get('rationale') or '')[:200]}"
                     + (f"（同一排除較早提交於 {', '.join(sup)}，已由本紀錄取代）" if sup else "")])
    au = m.get("audit")
    if au and m.get("registry") is not None:
        rows.append(["核准例外與未證實結案（稽核）",
                     f"核准的非阻擋例外 {au['approved_exception']['count']} 項（條件仍在並標黃 "
                     f"{sum(1 for i in m['registry']['items'] if i['status'] == 'approved_exception' and i['marker'])}）："
                     + au["approved_exception"]["statement"]
                     + f"｜不再出現但修正未證實 {au['closure_unverified']['count']} 項：" + au["closure_unverified"]["statement"]])
    ids = m["ids"]
    rows.append(["版本", f"case_id {ids['case_id']}｜run_id {ids['run_id']}｜revision_id {ids.get('revision_id')}｜"
                       f"export_id {ids.get('export_id') or '-'}｜手冊 {ids.get('manual_label') or '-'}｜引擎 {ids['engine_version']}｜"
                       f"執行 {ids.get('execution_label') or '-'}｜"
                       f"{ids['method_version']}｜決策 {ids['decision_id'] or '未決定'} v{ids['decision_version'] or '-'}"
                 + (f"｜事後審查 {m['review']['review_id']}（基準 revision {m['review']['base'].get('revision_id')}、"
                    f"export {m['review']['base'].get('export_id')}）" if m.get("review") else "")])
    rows.append(["完整紀錄", "證據、評估、Gate 歷程、議題帳、覆蓋重算、屋頂狀態、相依、敏感度與矩陣全文保存在 SMPF_Results.xlsx；"
                         "系統執行紀錄與 JSON 保存在 Run 目錄（非對外交付檔）。"])
    _T(p, 24, p.H - 62, [180, p.W - 48 - 180], ["項目", "內容"], rows, p._title, size=8)
    if m.get("review"):
        review_page(p)


REVIEW_TITLE = "9｜待研究者決定事項與強制覆核紀錄"


def _correction_text(c: dict) -> str:
    """One applied post-run correction in words (0.9.4)."""
    from ..post_run_correction import _describe
    keep = "" if c.get("changed_value", True) else "（研究者維持原值）"
    return _describe(c) + keep + (f"｜處置：已知限制（{c['disposition_basis']}）" if c.get("disposition") else "")


def review_page(p) -> None:
    """0.9.3: the post-run review's decision table, mandatory review records and UR re-assessment (same content as
    the workbook sheets 研究者決策表 / 強制覆核紀錄 / UR缺口重評). Nothing here is decided or approved."""
    from ..post_run_review import (MANDATORY_ZH, MR_OUTCOME_ZH, MR_STATUS_ZH, blocks_header, blocks_note,
                                   conditions_text, decision_rows)
    m = p.m
    rv = m["review"]
    rc = m.get("release_criteria")
    p._title = REVIEW_TITLE
    p.frame(p._title)
    y = _T(p, 24, p.H - 62, [p.W - 48], ["說明"], [[
        f"事後審查 {rv['review_id']}：{rv['prepared_by'].get('note')}。{rv.get('scope_note') or ''}"
        + blocks_note(rc)]], p._title) - 8
    w = p.W - 48
    rows = []
    for d in decision_rows(rv, m["registry"], m.get("corrections"), rc):
        blk = d["blocks"]
        st = d["status_zh"] + ("：" + "；".join(d["recorded"]) if d["recorded"] else "") \
            + (f"｜仍待：{'、'.join(d['still_open_ids'][:4])}" + ("…" if len(d["still_open_ids"]) > 4 else "")
               if d["status"] == "partly_decided" else "")
        rows.append([d["decision_id"], st if d["status"] == "decided" else {"v": st, "mark": "yellow"}, d["issue"],
                     d["proposed_action"], d["ur_dr_impact"],
                     {"v": blk, "mark": "red"} if blk.startswith("是（確認錯誤") else blk])
    y = _T(p, 24, y, [60, w * 0.16, w * 0.2, w * 0.3, w * 0.12, w - 60 - w * 0.78],
           ["決策編號", "決定狀態（依已記錄的決定）", "議題", "建議處置（尚未決定的部分由研究者決定）", "對 UR／DR 覆蓋的影響",
            blocks_header(rc)],
           rows, p._title, size=7) - 10
    corr = m.get("corrections") or []
    if corr:  # 0.9.4: the researcher's recorded post-run corrections (applied by the engine on this copy)
        crow = [[c["op_id"], c["decision_id"], _correction_text(c), f"{c['reviewer_role']} {c['reviewer_id']}｜"
                 f"{str(c['decided_at'])[:19]}", _verify_cell(c),
                 f"{c['correction_id']}｜{c['decision_ref']}｜{c.get('recheck_ref') or '—'}"]
                for c in corr]
        y = _T(p, 24, y, [50, 60, w * 0.38, 140, w * 0.2, w - 250 - w * 0.58],
               ["操作", "決策編號", "更正內容（研究者決定；引擎直接套用，未跑模型）", "決定者／時間", "驗證", "紀錄"],
               crow, p._title, size=7) - 10
    from ..post_run_review import PV_STATUS_ZH, plan_text
    mrows = []
    for r in rv.get("mandatory_reviews") or []:
        st = MR_STATUS_ZH[r["status"]] + (
            f"：{MR_OUTCOME_ZH.get(r.get('outcome'), r.get('outcome'))}（{r.get('reviewer_role')} {r.get('reviewer_id')}，"
            f"{str(r.get('reviewed_at'))[:10]}）" + (f"；條件：{conditions_text(r.get('conditions'))}" if r.get("conditions") else "")
            if r["status"] == "completed" else "（審查檔標示完成但未經提交，不算覆核）" if r.get("unsubmitted_completion") else "")
        drr, pv = r.get("design_risk_review") or {}, r.get("product_validation") or {}
        mrows.append([r["review_id"], _name(m, r["requirement_id"]), "、".join(MANDATORY_ZH.get(c, c) for c in r["categories"]),
                      {"v": st, "mark": "yellow"} if r["status"] == "pending" or r.get("outcome") not in (
                          "approved", "approved_with_conditions") else st,
                      (drr.get("scope") or "—") + ("；問題：" + "；".join(r.get("review_questions") or [])
                                                   if r.get("review_questions") else ""),
                      (f"{PV_STATUS_ZH.get(pv.get('status'), pv.get('status'))}：{pv.get('plan')}" if pv else "—"),
                      "；".join(r.get("open_items") or []) + ("｜風險相關規格（須在本覆核內決定）：" + "、".join(
                          r["bound_spec_items"]) if r.get("bound_spec_items") else "") or "—"])
    y = _T(p, 24, y, [70, 120, 60, 110, w * 0.3, w * 0.2, w - 360 - w * 0.5],
           ["覆核紀錄", "設計要求", "類別", "設計風險覆核狀態", "設計風險覆核（分析階段，現在）：範圍與問題",
            "實作產品驗證（原型階段，之後）", "待設計團隊決定的規格"],
           mrows or [["—", "—", "—", "—", "—", "—", "—"]], p._title, size=7) - 10
    hyp = m.get("hypotheses") or []
    if hyp:  # 0.9.4: every unconfirmed design assumption stays listed with its provenance and verification plan
        hrows = []
        for h in hyp:
            mk = h["marker"]
            ev = ("支持 " + ", ".join(e.replace("E-SRC-INT-", "") for e in h["evidence_ids"]) if h["evidence_ids"] else "支持：無")
            if h["counter_evidence_ids"]:
                ev += "｜反證 " + ", ".join(e.replace("E-SRC-INT-", "") for e in h["counter_evidence_ids"])
            if h["mitigation_effectiveness"]:
                ev += f"｜緩解成效 {h['mitigation_effectiveness']}"
            hrows.append([{"v": h["issue_id"], "mark": mk} if mk else h["issue_id"], f"{h['requirement_id']} #{h['index']}",
                          {"v": h["assumption"], "mark": mk} if mk else h["assumption"], f"{h['status']}｜{ev}",
                          h["triage_zh"] + (f"｜{h['decision_id']}" if h["decision_id"] else ""),
                          plan_text(h["verification_plan"]), h["provenance"], h["blocks"]])
        y = _T(p, 24, y, [80, 50, w * 0.17, w * 0.15, 90, w * 0.25, w * 0.1, w - 220 - w * 0.67],
               [f"設計假設（{len(hyp)} 項未證實，不自動關閉）", "DR／#", "假設", "狀態與證據", "分類",
                "驗證計畫（Claude 起草，研究者可改）", "來源", blocks_header(rc)], hrows, p._title, size=6.5) - 10
    urows = []
    for u in rv.get("ur_reassessment") or []:
        urows.append([("★ " if u.get("priority") else "") + u["need_id"], _missing_aspects(m, u["need_id"]),
                      u.get("existing_dr_improvement") or "—", u.get("recommendation") or "—", u.get("decision_id") or "—"])
    _T(p, 24, y, [60, w * 0.33, w * 0.3, w * 0.2, w - 60 - w * 0.83],
       ["UR（★優先）", "缺少的子面向", "既有 DR 能否合理改進", "建議", "決策編號"], urows, p._title, size=7)
    criteria_page(p)


def _verify_cell(c: dict):
    if c["verified"]:
        return (("已記錄（覆核結果；不改 G2 欄位；重檢通過）" if c["type"] == "mandatory_review_result" else "已記錄（決定；不改 G2 欄位；重檢通過）") if c["type"] in ("decision_record", "mandatory_review_result")
                else "已驗證（目前核准的 G2 輸出含更正值；重檢通過）")
    if c.get("superseded_by"):
        return f"已由 {c['superseded_by']} 取代（紀錄保留）"
    return {"v": "未驗證：目前狀態未見更正值", "mark": "red"}


CRITERIA_TITLE = "10｜三層狀態、發布準則、待定規格與覆核條件"


def criteria_page(p) -> None:
    """0.9.5: the three layers (analysis completeness / prototype validation / formal evaluation), the release criteria,
    every design-team specification item (L4) and every condition of a passed mandatory review (L5). Everything open
    stays listed; nothing here is closed."""
    m = p.m
    rc = m.get("release_criteria")
    if not rc:
        return
    an = m.get("analysis") or {}
    p._title = CRITERIA_TITLE
    p.frame(p._title)
    w = p.W - 48
    rows = [["判定規則", an.get("rule_zh") or "現行規則"]] + [[lay["label_zh"], lay.get("status_zh")]
                                                             for lay in rc["layers"].values()]
    y = _T(p, 24, p.H - 62, [w * 0.3, w * 0.7], ["層次", "狀態"], rows, p._title, size=8) - 8
    zh = {"pass": "通過", "fail": "未通過", "visible": "可見（不阻擋）"}
    crows = [[c["id"], c["group_zh"], c["text_zh"],
              {"v": zh[c["status"]], "mark": "yellow"} if c["status"] == "fail" else zh[c["status"]], c["open_count"],
              "、".join(c["open_items"][:8]) + ("…" if len(c["open_items"]) > 8 else "")] for c in rc["criteria"]]
    y = _T(p, 24, y, [50, w * 0.2, w * 0.33, 80, 60, w - 190 - w * 0.53],
           [f"{rc['version']}" + ("（已採用）" if rc["binding"] else "（尚未經提交機制採用）"), "層次", "準則", "結果",
            "未決數", "未決項目"], crows, p._title, size=7) - 8
    srows = []
    for s in rc["spec_register"]:
        res = s.get("resolution") or {}
        st = s["state_zh"] + (f"：{res.get('text')}" if res else "")
        srows.append([s["requirement_id"], s["item"], s["value"] if s["value"] is not None else "（空白，待決定）",
                      s["decision_maker"] or "（未登錄）", s["timing_zh"] or "（未登錄）", s["resolve_in"] or "—",
                      st if s["state"] == "resolved_in_review" else {"v": st, "mark": "yellow"}])
    y = _T(p, 24, y, [50, w * 0.2, w * 0.2, w * 0.15, w * 0.12, 70, w - 120 - w * 0.67],
           [f"待定規格（設計團隊，{len(srows)} 項；不進 r、k、SOC）", "規格項", "目前值", "決定者", "時機", "負責覆核", "狀態"],
           srows or [["—", "無", "", "", "", "", ""]], p._title, size=7) - 8
    krows = [[c["id"], c["text"], c["owner"], c["due_zh"], "是" if c["safety"] else "否",
              {"v": c["status_zh"], "mark": "yellow"}, c["reviewer"]] for c in rc["conditions"]]
    _T(p, 24, y, [90, w * 0.35, w * 0.12, w * 0.15, 50, w * 0.15, w - 140 - w * 0.77],
       ["強制覆核條件（L5）", "條件內容", "負責人", "期限", "安全相關", "狀態", "覆核者"],
       krows or [["—", "目前沒有已提交且通過的強制覆核，所以沒有條件", "", "", "", "", ""]], p._title, size=7)
