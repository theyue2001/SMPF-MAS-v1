"""SMPF_Results.xlsx sheets of handbook v0.10.8 (engine 0.10.0, RD-V0108-20261121). Same model as the PDF."""
from __future__ import annotations

from openpyxl.styles import Font

from ..rules_v0108 import EVIDENCE_STATUS_ZH, IMPACT_ZH
from ..soc_provenance import STATE_ZH as SOC_STATE_ZH
from .model import CATEGORY_ZH, LEVEL_ZH

RED = Font(color="C00000", bold=True)


def _j(x) -> str:
    return ", ".join(x) if isinstance(x, list) else ("" if x is None else str(x))


def v0108_sheets(wb, m, header, row, widths, review_fill) -> None:
    gov = m.get("governance") or {}
    x = m.get("v0108")
    # ------------------------------------------------------------ gate validity (every run with this section)
    ws = wb.create_sheet("Gate有效性")
    ws["A1"] = "歷史 Gate 結果與目前有效性（歷史核准只是紀錄，不能授權已變更的目前版本）"
    ws["A1"].font = Font(bold=True)
    header(ws, 2, ["Gate", "歷史結果", "核准紀錄", "核准時間", "目前狀態", "變更的內容", "需重算", "說明"])
    for i, r in enumerate(gov.get("validity") or [], 3):
        bad = r["state"] in ("stale", "invalid_dependency")
        row(ws, i, [r["gate"], "歷史通過" if r["historical_passed"] else "未通過", r.get("approved_ref") or "—",
                    r.get("approved_at") or "—", r["state_zh"], "、".join(r.get("changed_zh") or []) or "—",
                    ", ".join(r.get("recompute") or []) or "—",
                    "需在同一 Gate 重新驗證" if bad else ("—" if r["state"] == "current" else r["state_zh"])],
            fill=review_fill if bad else None)
        if bad:
            ws.cell(row=i, column=5).font = RED
    fin = gov.get("final") or {}
    r0 = 4 + len(gov.get("validity") or [])
    row(ws, r0, ["正式最終結果資格", "符合" if fin.get("final_eligible") else "不符合"])
    for k, why in enumerate(fin.get("blocking_reasons") or [], r0 + 1):
        row(ws, k, ["阻擋原因", why])
    widths(ws, [10, 12, 22, 26, 26, 30, 22, 30])
    # ------------------------------------------------------------ SOC provenance
    prov = gov.get("soc_provenance") or {}
    ws = wb.create_sheet("SOC來源狀態")
    ws["A1"] = ("每個 DR × 構面的 SOC 分數來源：候選（未核准）／候選（G3 已核准）／人工評分／棄權（未評估，不是 0、不是 4）"
                "／模擬值（SIMULATED，非研究結果）")
    ws["A1"].font = Font(bold=True)
    header(ws, 2, ["DR", "構面", "分數", "來源狀態", "依據", "Evidence ID"])
    i = 3
    for rid, dims in sorted((prov.get("cells") or {}).items()):
        for d, c in dims.items():
            sim = c["state"] == "simulated"
            row(ws, i, [rid, d, c["value"] if c["value"] is not None else "未評估", SOC_STATE_ZH[c["state"]],
                        c.get("basis") or "—", _j(c.get("evidence_ids")) or "—"],
                fill=review_fill if c["state"] in ("simulated", "abstain", "candidate") else None)
            if sim:
                ws.cell(row=i, column=4).font = RED
            i += 1
    widths(ws, [8, 18, 8, 22, 22, 50])
    # ------------------------------------------------------------ independent verification
    ver = gov.get("verification") or {}
    ws = wb.create_sheet("獨立驗算")
    ws["A1"] = ("以獨立的精確分數程式（不呼叫釘選計算模組）重算 h、Q、S、M、P 與 QFD-only／M／P 名次（含並列），"
                "與系統值比對；不改變任何值")
    ws["A1"].font = Font(bold=True)
    row(ws, 2, ["驗算狀態", ver.get("status")])
    row(ws, 3, ["已驗算項目", _j(ver.get("checked"))])
    row(ws, 4, ["數值不一致", len(ver.get("mismatches") or [])])
    row(ws, 5, ["名次不一致", len(ver.get("rank_mismatches") or [])])
    r = 7
    header(ws, r, ["排序", "並列群組（精確相等）"])
    for name, groups in (ver.get("ties") or {}).items():
        r += 1
        row(ws, r, [name, "；".join(", ".join(g) for g in groups) or "無並列"])
    rz = ver.get("relative_zero") or {}
    r += 2
    row(ws, r, ["相對零值", f"Q=0：{_j(rz.get('q_zero')) or '無'}｜S=0：{_j(rz.get('s_zero')) or '無'}｜"
                         f"M=0：{_j(rz.get('m_zero')) or '無'}（相對於本案有效 DR 集合，不代表沒有價值）"])
    for item in (ver.get("mismatches") or []) + (ver.get("rank_mismatches") or []):
        r += 1
        row(ws, r, ["不一致", str(item)], fill=review_fill)
    widths(ws, [16, 120])
    # ------------------------------------------------------------ robustness
    rob = gov.get("robustness")
    ws = wb.create_sheet("穩健性分析")
    ws["A1"] = (rob or {}).get("statement_zh") or "尚無可分析的 G4 結果"
    ws["A1"].font = Font(bold=True)
    if rob:
        r = 3
        header(ws, r, ["比較", "Kendall τ-b", "Spearman ρ", "Top-k 重疊（k：重疊/大小）"])
        for name, a in (("QFD-only vs M", rob["agreement"]["qfd_only_vs_m"]), ("QFD-only vs P", rob["agreement"]["qfd_only_vs_p"]),
                        ("M vs P", rob["agreement"]["m_vs_p"])):
            r += 1
            row(ws, r, [name, a["kendall_tau_b"], a["spearman_rho"],
                        "；".join(f"{t['k']}：{t['overlap']}/{t['a_size']}" for t in a["top_k"])])
        r += 2
        header(ws, r, ["正規化（穩健性探測）", "Kendall τ-b（vs M）", "Spearman ρ", "最大名次變動"])
        for a in rob["normalization"]["alternatives"]:
            r += 1
            row(ws, r, [a["normalization"], a["kendall_tau_b"], a["spearman_rho"], a["max_rank_shift"]])
        r += 2
        header(ws, r, ["擾動", "擾動次數", "最大 M 名次變動", "最小 Kendall τ-b", "改變 top-k 的擾動（前 10）"])
        for name in ("k_sensitivity", "r_sensitivity", "soc_sensitivity"):
            s = rob[name]["summary"]
            r += 1
            mv = s["moving_top_k"][:10]
            desc = "；".join(f"{z.get('need_id') or z.get('requirement_id')}"
                            + (f"×{z['need_id']}" if z.get('requirement_id') and z.get('need_id') else "")
                            + (f".{z['dimension']}" if z.get("dimension") else "")
                            + f" {z.get('k_from', z.get('r_from', z.get('x_from')))}→{z.get('k_to', z.get('r_to', z.get('x_to')))}"
                            for z in mv) or "無"
            row(ws, r, [{"k_sensitivity": "k ±1", "r_sensitivity": "r 相鄰等級", "soc_sensitivity": "SOC ±1"}[name],
                        s["perturbations"], s["max_rank_shift"], s["min_kendall_tau_b"], desc])
        if rob.get("alpha_beta"):
            r += 2
            header(ws, r, ["α", "β", "Kendall τ-b（vs 核准 P）", "Top-k 重疊"])
            for sc in rob["alpha_beta"]["scenarios"]:
                r += 1
                row(ws, r, [sc["alpha"], sc["beta"], sc["kendall_tau_b"],
                            "；".join(f"{t['k']}：{t['overlap']}/{t['a_size']}" for t in sc["top_k"])])
        r += 2
        row(ws, r, ["高 QFD／低 SOC", "；".join(f"{z['requirement_id']}（Q 名次 {z['q_rank']}、S 名次 {z['s_rank']}）"
                                              for z in rob["high_qfd_low_soc"]) or "無"])
        row(ws, r + 1, ["相對零值", rob["relative_zero"]["note_zh"]])
        if rob.get("simulated_drs"):
            row(ws, r + 2, ["模擬值", "S 含 SIMULATED 值的 DR：" + _j(rob["simulated_drs"])])
            ws.cell(row=r + 2, column=2).font = RED
    widths(ws, [24, 18, 18, 18, 70])
    if x is None:
        return
    # ------------------------------------------------------------ evidence audit
    ws = wb.create_sheet("證據稽核")
    cov = x["evidence_coverage"]
    ws["A1"] = (f"G1 證據稽核：授權證據 {cov['offered']} 筆；被有效 UR 引用 {cov['used_by_active_urs']} 筆"
                f"（{(cov['coverage_share'] or 0):.0%}，描述性，無門檻）；"
                + "、".join(f"{EVIDENCE_STATUS_ZH.get(k, k)} {n}" for k, n in cov["counts"].items() if n))
    ws["A1"].font = Font(bold=True)
    header(ws, 2, ["Evidence ID", "分析狀態", "UR", "理由（未產生 UR 者必填）", "心理支持訊號"])
    for i, a in enumerate(sorted(x["evidence_audit"], key=lambda z: z.get("evidence_id") or ""), 3):
        flag = a.get("psychological_support_signal") is True
        row(ws, i, [a.get("evidence_id"), EVIDENCE_STATUS_ZH.get(a.get("status"), a.get("status")), _j(a.get("need_ids")),
                    a.get("reason") or "—", "是" if flag else "否"],
            fill=review_fill if a.get("status") in ("needs_human_review", "out_of_scope") or
            (flag and a.get("status") in ("context_only", "out_of_scope")) else None)
    r = 4 + len(x["evidence_audit"])
    header(ws, r, ["未被有效 UR 引用的證據", "狀態", "原因"])
    for k, z in enumerate(cov["not_used"], r + 1):
        row(ws, k, [z["evidence_id"], EVIDENCE_STATUS_ZH.get(z["status"], z["status"]), z["reason"]])
    widths(ws, [24, 16, 24, 70, 12])
    # ------------------------------------------------------------ UR classification reasons
    ws = wb.create_sheet("UR分類理由")
    header(ws, 1, ["UR", "需求敘述", "原始 Evidence ID", "經驗層次", "層次理由", "設計面向", "面向理由", "證據依據說明",
                   "支持類型", "k", "未滿足的後果（功能／操作／心理支持）", "提及頻率（僅輔助）"])
    for i, u in enumerate(x["ur_reasons"], 2):
        uc = u.get("unmet_consequences") or {}
        cons = "；".join(f"{IMPACT_ZH[d]}：{uc[d]}" for d in IMPACT_ZH if uc.get(d)) or "—"
        missing = not (u["experience_level_reason"] and u["design_category_reason"] and u["justification"])
        row(ws, i, [u["need_id"], u["text"], _j(u["evidence_ids"]), LEVEL_ZH.get(u["experience_level"]),
                    u["experience_level_reason"] or "（未記錄）", CATEGORY_ZH.get(u["design_category"]),
                    u["design_category_reason"] or "（未記錄）", u["justification"] or "（未記錄）", u["support_type"] or "—",
                    u["k"] if u["k"] is not None else "未評估", cons, u.get("frequency_note") or "—"],
            fill=review_fill if missing else None)
    widths(ws, [7, 34, 26, 8, 40, 8, 40, 46, 10, 5, 60, 30])
    # ------------------------------------------------------------ translation chain
    ws = wb.create_sheet("DR轉譯鏈")
    ws["A1"] = "Evidence → UR → 功能目標 → 主要設計要求 → 可觀察驗收條件；使用者證據、設計推論與未驗證技術假設分開記錄"
    ws["A1"].font = Font(bold=True)
    header(ws, 2, ["DR", "回應 UR", "功能目標", "主要設計要求（一項）", "可觀察驗收條件", "使用者證據", "設計推論",
                   "技術假設（狀態）"])
    for i, c in enumerate(x["dr_chain"], 3):
        tech = "；".join(f"{t.get('assumption')}（{'未驗證' if t.get('status') == 'unverified' else '有證據'}）"
                        for t in c["technical_assumptions"] if isinstance(t, dict)) or "—"
        row(ws, i, [c["requirement_id"], _j(c["need_ids"]), c["functional_objective"] or "（未記錄）",
                    c["principal_requirement"] or "（未記錄）", "\n".join(c["verification_criteria"]) or "（未記錄）",
                    _j(c["user_evidence_ids"]) or "（無使用者證據）", c["design_inference"] or "—", tech],
            fill=review_fill if not c["user_evidence_ids"] or "未驗證" in tech else None)
    r = 4 + len(x["dr_chain"])
    header(ws, r, ["未完整回應的 UR", "覆蓋狀態", "缺口"])
    for k, c in enumerate(x["incomplete_coverage"], r + 1):
        row(ws, k, [c.get("need_id"), c.get("status"), c.get("gap") or "—"], fill=review_fill)
    widths(ws, [7, 18, 36, 44, 44, 26, 32, 40])
    # ------------------------------------------------------------ structured relation notes + matrix profile
    ws = wb.create_sheet("關係理由（結構化）")
    mp = x["matrix_profile"]
    ws["A1"] = (f"QFD 主矩陣：{mp['cells']} 格；已評估 {mp['assessed']}（正向 {mp['positive']}、0 = {mp['zero']}）；"
                f"未評估（null，不是 0）{mp['not_assessed_null']}；值分布 "
                + "、".join(f"{k}:{n}" for k, n in mp["values"].items()) + "（描述性；不要求最低非零數）")
    ws["A1"].font = Font(bold=True)
    header(ws, 2, ["DR", "UR", "r", "UR 目標", "DR 機制", "強度理由", "證據", "總理由"])
    for i, nt in enumerate(sorted(x["relation_notes"], key=lambda z: (z.get("requirement_id"), z.get("need_id"))), 3):
        r_ = m["relations"].get(f"{nt.get('need_id')}|{nt.get('requirement_id')}")
        row(ws, i, [nt.get("requirement_id"), nt.get("need_id"), r_, nt.get("ur_objective") or "（未記錄）",
                    nt.get("dr_mechanism") or "（未記錄）", nt.get("strength_rationale") or "（未記錄）",
                    _j(nt.get("evidence_ids")), nt.get("reason")])
    widths(ws, [7, 7, 5, 36, 36, 36, 26, 50])
