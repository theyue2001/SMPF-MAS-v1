"""SMPF_Quality_House.pdf pages of handbook v0.10.8 (engine 0.10.0, RD-V0108-20261121). Same model as the workbook."""
from __future__ import annotations

from ..rules_v0108 import EVIDENCE_STATUS_ZH, IMPACT_ZH
from .model import CATEGORY_ZH, LEVEL_ZH
from .v0108 import summary_rows


def _j(x) -> str:
    return ", ".join(x) if isinstance(x, list) else ("" if x is None else str(x))


def v0108_pages(p) -> None:
    m = p.m
    gov = m.get("governance") or {}
    title = "附頁 V｜目前有效性、SOC 來源、獨立驗算與穩健性（v0.10.8）"
    p.frame(title)
    ids = m["ids"]
    head = [["版本識別", f"case {ids['case_id']}｜run {ids['run_id']}｜revision {ids.get('revision_id') or '-'}｜export "
                       f"{ids.get('export_id') or '-'}｜手冊 {ids.get('manual_label') or m.get('handbook_rules')}｜引擎 {ids['engine_version']}｜"
                       f"{ids['method_version']}｜計算模組 {ids['scoring_sha256'][:12]}…｜執行 {ids.get('execution_label') or '-'}"]]
    if m.get("not_final_reasons"):
        head.append([{"v": "非正式最終結果", "mark": "red"}, {"v": "；".join(m["not_final_reasons"]), "mark": "red"}])
    head += [[k, ({"v": v, "mark": "red"} if k in ("SOC 模擬值",) or (k == "正式最終結果資格" and v != "符合") else v)]
             for k, v in summary_rows(m)]
    y = p.table(24, p.H - 82, [150, p.W - 198], ["項目", "內容"], head, title)
    y -= 14
    rows = [[r["gate"], "歷史通過" if r["historical_passed"] else "未通過", r.get("approved_ref") or "—",
             {"v": r["state_zh"], "mark": "red"} if r["state"] in ("stale", "invalid_dependency") else r["state_zh"],
             "、".join(r.get("changed_zh") or []) or "—", ", ".join(r.get("recompute") or []) or "—"]
            for r in gov.get("validity") or []]
    y = p.table(24, y, [50, 70, 120, 200, 260, p.W - 48 - 700], ["Gate", "歷史結果", "核准紀錄", "目前狀態", "變更的內容",
                                                                 "需重算"], rows, title)
    rob = gov.get("robustness")
    if rob:
        y -= 14
        ag = rob["agreement"]
        r2 = [["QFD-only vs M", ag["qfd_only_vs_m"]["kendall_tau_b"], ag["qfd_only_vs_m"]["spearman_rho"]],
              ["QFD-only vs P", ag["qfd_only_vs_p"]["kendall_tau_b"], ag["qfd_only_vs_p"]["spearman_rho"]],
              ["M vs P", ag["m_vs_p"]["kendall_tau_b"], ag["m_vs_p"]["spearman_rho"]]]
        r2 += [[f"正規化探測 {a['normalization']}（vs M）", a["kendall_tau_b"], a["spearman_rho"]]
               for a in rob["normalization"]["alternatives"]]
        r2 += [[{"k_sensitivity": "k ±1", "r_sensitivity": "r 相鄰等級", "soc_sensitivity": "SOC ±1"}[k] + " 最大 M 名次變動",
                rob[k]["summary"]["max_rank_shift"], rob[k]["summary"]["min_kendall_tau_b"]]
               for k in ("k_sensitivity", "r_sensitivity", "soc_sensitivity")]
        r2.append(["高 QFD／低 SOC", "；".join(z["requirement_id"] for z in rob["high_qfd_low_soc"]) or "無", ""])
        r2.append(["相對零值", rob["relative_zero"]["note_zh"], ""])
        y = p.table(24, y, [260, 520, p.W - 48 - 780], ["穩健性（描述性，不改變任何核准值）", "τ-b／值", "ρ"], r2, title)
    x = m.get("v0108")
    if x is None:
        return
    title = "附頁 W｜證據稽核、分類理由與需求轉譯鏈（v0.10.8）"
    p.frame(title)
    cov = x["evidence_coverage"]
    y = p.table(24, p.H - 82, [p.W - 48], ["證據覆蓋"],
                [[f"授權證據 {cov['offered']} 筆；被有效 UR 引用 {cov['used_by_active_urs']} 筆（描述性，無門檻）；"
                  + "、".join(f"{EVIDENCE_STATUS_ZH.get(k, k)} {n}" for k, n in cov["counts"].items() if n)
                  + f"；心理支持訊號 {len(cov['psychological_support_items'])} 筆"]], title)
    rows = [[z["evidence_id"], EVIDENCE_STATUS_ZH.get(z["status"], z["status"]), z["reason"]] for z in cov["not_used"]]
    if rows:
        y = p.table(24, y - 10, [130, 110, p.W - 288], ["未產生有效 UR 的證據", "狀態", "原因"], rows, title)
    rows = []
    for u in x["ur_reasons"]:
        uc = u.get("unmet_consequences") or {}
        rows.append([u["need_id"], u["text"], _j(u["evidence_ids"]),
                     f"{LEVEL_ZH.get(u['experience_level'])}：{u['experience_level_reason'] or '（未記錄）'}",
                     f"{CATEGORY_ZH.get(u['design_category'])}：{u['design_category_reason'] or '（未記錄）'}",
                     u["justification"] or "（未記錄）",
                     f"k={u['k'] if u['k'] is not None else '未評估'}；" + ("；".join(f"{IMPACT_ZH[d]}：{uc[d]}" for d in IMPACT_ZH
                                                                              if uc.get(d)) or "—")])
    y = p.table(24, y - 14, [40, 150, 120, 200, 200, 240, p.W - 48 - 950],
                ["UR", "需求", "原始證據", "經驗層次與理由", "設計面向與理由", "證據依據", "k 與未滿足後果"], rows, title, size=6.5)
    rows = [[c["requirement_id"], _j(c["need_ids"]), c["functional_objective"] or "（未記錄）",
             c["principal_requirement"] or "（未記錄）", "；".join(c["verification_criteria"]) or "（未記錄）",
             _j(c["user_evidence_ids"]) or {"v": "無使用者證據", "mark": "yellow"},
             {"v": "；".join(f"{t.get('assumption')}（未驗證）" for t in c["technical_assumptions"]
                            if isinstance(t, dict) and t.get("status") == "unverified"), "mark": "yellow"}
             if any(isinstance(t, dict) and t.get("status") == "unverified" for t in c["technical_assumptions"]) else "—"]
            for c in x["dr_chain"]]
    p.table(24, y - 14, [40, 80, 190, 230, 230, 130, p.W - 48 - 900],
            ["DR", "回應 UR", "功能目標", "主要設計要求", "可觀察驗收條件", "使用者證據", "未驗證技術假設"], rows, title, size=6.5)
