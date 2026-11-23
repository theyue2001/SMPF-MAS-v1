"""SMPF_Quality_House.pdf pages of handbook v0.10.10-dev (engine 0.12.0, RD-V01010-20261122). Same model as the workbook.

The quality house itself stays ONE integrated house (one matrix, one normalisation scope, no UR / DR cap); the
continuation pages Y* show the same matrix in readable column blocks, never separately normalised thematic houses."""
from __future__ import annotations

from .. import rules_v01010 as r10
from .v01010 import rule_rows


def _j(x) -> str:
    if isinstance(x, list):
        return "；".join(str(i) for i in x)
    return "" if x is None else str(x)


def _qc(x, ref) -> str:
    vs = (x.get("recheck_verdicts") or {}).get(ref) or []
    return "、".join(str(v.get("verdict")) for v in vs) or "未覆核"


def v01010_pages(p) -> None:
    m = p.m
    x = m.get("v01010")
    if not x:
        return
    f = x.get("facts") or {}
    rel = f.get("release") or {}
    hq = f.get("hoq_scope") or {}
    title = "附頁 R1｜規則 R01–R14 狀態與 G2 條件放行（v0.10.10-dev）"
    p.frame(title)
    head = [["整合品質屋（R10）", hq.get("note_zh") or "—"],
            ["範圍", f"UR {hq.get('n_ur')} × DR {hq.get('n_dr')} ＝ {hq.get('matrix_cells')} 格；UR／DR 數量上限：無；"
                   "正規化範圍：全部有效 DR（Q 為單一 Min–Max）；續頁 Y* 只是同一矩陣的可讀分塊"],
            ["G2 條件放行（R11）", {"v": f"{rel.get('state')}｜{rel.get('downstream_label')}",
                               "mark": "red" if rel.get("provisional") else None}]]
    y = p.table(24, p.H - 82, [150, p.W - 198], ["項目", "內容"], head, title)
    rows = [[{"v": r[0]}, r[1], r[2]] for r in rule_rows(x)]
    y = p.table(24, y - 10, [34, 330, p.W - 48 - 364], ["規則", "內容", "本 Run 狀態"], rows, title, size=6.5)
    rr = [[r["issue_id"], r["type_zh"], {"v": "阻擋" if r["severity"] == "blocking" else "不阻擋",
                                          "mark": "red" if r["severity"] == "blocking" else None},
           f"{r['code']} {r['subject']}"] for r in (rel.get("blocking") or [])[:14] + (rel.get("nonblocking") or [])[:6]]
    p.table(24, y - 10, [120, 250, 60, p.W - 48 - 430], ["放行分類的議題", "類型", "嚴重度", "對象"],
            rr or [["無開放議題", "", "", ""]], title, size=6.5)
    # ------------------------------------------------------------ lifecycle + risk + tracks
    title = "附頁 R2｜議題生命週期、動態風險篩查、覆蓋四軌、拆分與矛盾需求（v0.10.10-dev）"
    p.frame(title)
    lc = x.get("lifecycle_counts") or {}
    from .v01010 import SOURCE_CAT_ZH as _SC
    ls = x.get("lifecycle_sources") or {}
    rows = [[f"{k}｜{r10.LIFECYCLE_ZH[k]}", n, "；".join(f"{_SC[c]} {ls.get(k, {})[c]}" for c in _SC if ls.get(k, {}).get(c)) or "—"] for k, n in lc.items()]
    y = p.table(24, p.H - 82, [300, 50, p.W - 48 - 350], ["議題生命週期（九態；提案不是修正，警示消失不是證明）", "數量", "決定來源（誰作的決定）"], rows, title, size=6.5)
    risks = [r for r in x.get("risk_screen") or [] if r.get("level") != "none"]
    rows = [[r["requirement_id"], _j([r10.RISK_CATEGORY_ZH.get(c, c) for c in r.get("categories") or []]),
             {"v": r.get("level"), "mark": "red" if r.get("level") in ("material", "serious") else None},
             str(r.get("detail") or "")[:120], _qc(x, f"RISK-{r['requirement_id']}")] for r in risks]
    y = p.table(24, y - 10, [40, 90, 50, p.W - 48 - 280, 100], ["DR", "類別", "等級", "風險", "品質檢核"],
                rows or [["—", "", "", "全部 DR 篩查為無或低風險", ""]], title, size=6.5)
    rows = [[t["need_id"], t["requirement_coverage"], t["technical_feasibility"], t["specification_completeness"],
             t["product_effectiveness"], _qc(x, f"TRACK-{t['need_id']}")] for t in x.get("coverage_tracks") or []]
    y = p.table(24, y - 10, [40, 80, 110, 100, 90, p.W - 48 - 420], ["UR", "需求覆蓋", "技術可行性", "規格完整度", "產品效果", "品質檢核"],
                rows or [["—", "", "", "", "", ""]], title, size=6.5)
    rows = [[s["need_id"], s.get("verdict"), _j([o.get("objective") for o in s.get("independent_objectives") or []])[:150],
             _qc(x, f"SPLIT-{s['need_id']}"), "待審候選，未改 UR／k／r"] for s in x.get("split_review") or []]
    rows += [["~".join(t.get("need_ids") or []), "矛盾需求", str(t.get("nature") or "")[:150],
              _qc(x, "TENSION-" + "~".join(sorted(t.get("need_ids") or []))), "保留，不合併"] for t in x.get("need_tension") or []]
    p.table(24, y - 10, [70, 90, p.W - 48 - 360, 100, 100], ["UR", "判定", "獨立目標／矛盾性質", "品質檢核", "狀態"],
            rows or [["—", "", "", "", ""]], title, size=6.5)
    # ------------------------------------------------------------ Round 6B (F): coverage statuses, four sources kept apart
    title = "附頁 R3｜UR 覆蓋狀態對照（四個來源分開；歧見不被單一狀態取代）"
    p.frame(title)
    rc = x.get("coverage_recon") or []
    flagged = [c for c in rc if c["flags"]]
    y = p.table(24, p.H - 82, [150, p.W - 48 - 150], ["說明", "內容"],
                [["四個來源", "現行核准（有效）｜以有效 DR 的獨立重算｜領域代理的四軌提案｜品質檢核對提案的判定。四者分開呈現，互不覆蓋。"],
                 ["統計", f"UR {len(rc)} 項；四個來源一致 {len(rc) - len(flagged)} 項；有不一致 {len(flagged)} 項，其中未解決的歧見（沒有已記錄處置）"
                        f" {sum(1 for c in rc if c['unresolved'])} 項"]], title, size=6.5)
    rows = [[c["need_id"], c["effective"], c["recomputed"] or "—", c["agent_track"] or "（未提案）", "；".join(c["qc"]) or "（未覆核）",
             {"v": "；".join(c["flags"]), "mark": "red" if c["unresolved"] else None}, "是" if c["unresolved"] else "已有處置"] for c in flagged]
    p.table(24, y - 10, [40, 80, 80, 90, 90, p.W - 48 - 450, 70], ["UR", "現行核准（有效）", "獨立重算", "代理四軌提案", "品質檢核", "不一致原因", "未解決歧見"],
            rows or [["—", "", "", "", "", "四個來源一致", ""]], title, size=6.5)
    # ------------------------------------------------------------ Round 9 (RD-R9-SIM-D5): ranking stability marks
    st = x.get("rank_stability")
    if st:
        title = "附頁 R4｜排名穩定度標示（唯讀；不改任何分數或名次）"
        p.frame(title)
        lead = st.get("lead_rank1_over_rank2") or {}
        share = lead.get("share_of_rank1")
        ties = "；".join("、".join(g) for g in st.get("near_tie_groups_in_top") or []) or "前五名內沒有近似並列"
        y = p.table(24, p.H - 82, [170, p.W - 48 - 170], ["項目", "內容"],
                    [["第一名對第二名的領先幅度", {"v": "—" if share is None else f"{share * 100:.1f}% of 第一名分數（絕對差 {lead.get('absolute'):.4f}）",
                                              "mark": "red" if share is not None and share < 0.2 else None}],
                     ["近似並列（相差 ≤ 2%）", ties],
                     ["佔位 k 的 UR", f"{st.get('n_placeholder_k')} 個：{'、'.join(st.get('placeholder_k_urs') or []) or '無'}（模擬佔位，不是重要度評估）"],
                     ["說明", st.get("note_zh")]], title, size=6.5)
        rows = [[t["requirement_id"], t["rank"], f"{t['score']:.4f}",
                 {"v": "、".join(t["simulated_soc_dimensions"]) or "無", "mark": "red" if t["simulated_soc_dimensions"] else None},
                 "—" if t["placeholder_k_share_of_h"] is None else f"{t['placeholder_k_share_of_h'] * 100:.0f}%",
                 "、".join(t["placeholder_k_urs"]) or "—"] for t in st.get("top") or []]
        p.table(24, y - 10, [50, 40, 70, 130, 120, p.W - 48 - 410], ["前五名 DR", "名次", "分數", "模擬 SOC 維度", "佔位 k 占 h 比例", "含佔位 k 的 UR（r>0）"],
                rows, title, size=6.5)
