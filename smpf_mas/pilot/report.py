"""Descriptive pilot report (JSON + Traditional Chinese Markdown). It lists what happened in each run and what the
fairness / ablation / variant checks found. It never says which condition is better, never chooses a primary
outcome, k or metric variant, and has no expert-score section other than the 'not yet assessed' status."""
from __future__ import annotations

from .. import ENGINE_VERSION
from ..util import now_iso


def _v(x, d=3):
    if x is None:
        return "—"
    if isinstance(x, float):
        return f"{x:.{d}f}"
    return str(x)


def _frac(m):
    if not isinstance(m, dict) or m.get("denominator") in (None, 0):
        return "—"
    return f"{m['numerator']}/{m['denominator']} ({_v(m.get('value'))})"


def _check_text(c: dict) -> str:
    return f"{c.get('id')}: {c.get('detail')}"


def _run_row(b: dict, snap: dict) -> dict:
    m = snap["metrics"]
    tr = m.get("evidence_traceability") or {}
    hi, ab, rs = m.get("human_intervention") or {}, m.get("abstention") or {}, m.get("resources") or {}
    gov = snap["governance"]
    return {"variant_id": b["variant_id"], "replicate": b["replicate"], "engine_condition": b["engine_condition"],
            "role": b["role"], "run_id": b["run_id"], "status": snap["run"]["status"], "phase": snap["run"]["phase"],
            "failed_stage": snap["run"].get("failed_stage"), "error": snap["run"].get("error"),
            "counts": m.get("counts"),
            "traceability_strict": (tr.get("overall") or {}).get("strict"),
            "traceability_lenient": (tr.get("overall") or {}).get("lenient"),
            "traceability_link_level": (tr.get("overall") or {}).get("link_level"),
            "unsupported_items": {k: (m.get("unsupported_items") or {}).get(k) for k in ("numerator", "denominator",
                                                                                         "value")},
            "cross_stage_violations": {k: (m.get("cross_stage_consistency") or {}).get(k)
                                       for k in ("numerator", "denominator", "value")},
            "item_abstentions": gov["item_abstentions"],
            "agent_run_status": ab.get("agent_run_status"),
            "gate_checks": hi.get("gate_checks"), "escalations": hi.get("escalations"),
            "human_decisions": hi.get("human_decisions"), "human_decisions_by_gate": hi.get("human_decisions_by_gate"),
            "returns_to_domain_agent": hi.get("returns_to_domain_agent"),
            "preregistered_human_records": hi.get("preregistered_human_records"),
            "simulated_decisions": (snap.get("development_labels") or {}).get("simulated_decisions"),
            "simulated_soc_cells": len((snap.get("development_labels") or {}).get("simulated_soc_cells") or [])
            if snap.get("development_labels") is not None else None,
            "errors": len(snap["errors"]), "wall_clock_ms": rs.get("wall_clock_ms"),
            "backend_calls": rs.get("backend_calls"), "backend_call_ms": rs.get("backend_call_ms"),
            "human_wait_ms": rs.get("human_wait_ms"), "agent_wait_ms": rs.get("agent_wait_ms"),
            "usage": snap["usage"], "conflicts_in_outputs": sorted(gov["conflicts_in_outputs"])}


def build(man: dict, bindings: list, snaps: dict, checks: dict, pairs: dict, k) -> dict:
    rows = [_run_row(b, snaps[(b["variant_id"], b["replicate"])]) for b in bindings]
    started = {b["variant_id"] for b in bindings}
    fair = checks.get("fairness") or {}
    abl = checks.get("ablation_B1_B2") or {}
    return {"report_type": "smpf_pilot_report", "generated_at": now_iso(), "engine_version": ENGINE_VERSION,
            "pilot_id": man["pilot_id"], "case": man["case"], "purpose": man.get("purpose"),
            "status_note": man["status_note"], "variants": man["variants"],
            "variants_not_started": [v["variant_id"] for v in man["variants"] if v["variant_id"] not in started],
            "runs": rows,
            "checks": {"fairness": {k_: fair.get(k_) for k_ in ("status", "refusals", "flags")} if fair else None,
                       "ablation_B1_B2": {"status": abl.get("status"),
                                          "failures": [_check_text(c) for c in abl.get("checks") or []
                                                       if c.get("status") == "fail"],
                                          "flags": [_check_text(c) for c in abl.get("checks") or []
                                                    if c.get("status") == "flag"]} if abl else None,
                       "exploratory_variants": checks.get("exploratory_variants")},
            "cross_run_metrics": pairs, "top_k": k,
            "environment": {"code_digest": man["environment"]["code_fingerprint"]["digest"],
                            "git": man["environment"]["git"], "versions": man["environment"]["versions"],
                            "declared_subagent_models": man["environment"]["declared_subagent_models"],
                            "orchestrator_model_declared": man["environment"]["orchestrator_model_declared"]},
            "preregistration": man["preregistration"], "ranking_policy": man.get("ranking_policy"), "evidence_provenance": (man.get("case") or {}).get("evidence_provenance"),
            "flags": man["flags"],
            "condition_differences_by_design": man["condition_differences_by_design"],
            "expert_evaluation": {"status": "awaiting_expert_assessment", "scores": None,
                                  "note": "kept separate; never filled by the system"},
            "note": "Descriptive only. It does not judge which condition performed better; formal metrics follow the "
                    "08/03 pre-registration."}


def to_markdown(rep: dict) -> str:
    L = [f"# 試行測試報告：{rep['pilot_id']}", "",
         f"- 案例：`{rep['case']['case_id']}`（{rep['case']['case_type']}）；輸入雜湊 `{rep['case']['input_hash'][:16]}…`",
         f"- 產生時間：{rep['generated_at']}；引擎 {rep['engine_version']}；程式指紋 `{rep['environment']['code_digest'][:16]}…`",
         f"- 主對話宣告模型：{rep['environment']['orchestrator_model_declared'] or '（未宣告）'}；子代理宣告："
         f"{', '.join(sorted(set(rep['environment']['declared_subagent_models']['per_subagent'].values())))}",
         f"- 性質：{rep['status_note']}", "",
         "> 本報告只描述各執行的狀態與指標，不判定哪個條件較好；正式指標依 08/03 預先登錄。專家評分另行處理，目前**尚未施測**。", ""]
    L += ["## 1. 變體與執行狀態", "", "| 變體 | 引擎條件 | 角色 | run_id | 狀態 | 階段 | 失敗階段 |", "|---|---|---|---|---|---|---|"]
    for r in rep["runs"]:
        L.append(f"| {r['variant_id']} r{r['replicate']} | {r['engine_condition']} | {r['role']} | `{r['run_id']}` | "
                 f"{r['status']} | {r['phase']} | {r['failed_stage'] or '—'} |")
    if rep["variants_not_started"]:
        L.append(f"\n尚未啟動：{', '.join(rep['variants_not_started'])}")
    L += ["", "## 2. 輸出數量與證據可追溯性", "",
          "| 變體 | UR | DR | SOC | 排序 DR | 可追溯（嚴格） | 可追溯（寬鬆） | 連結層級 | 無有效證據項目 |", "|---|---|---|---|---|---|---|---|---|"]
    for r in rep["runs"]:
        c = r["counts"] or {}
        L.append(f"| {r['variant_id']} r{r['replicate']} | {c.get('UR')} | {c.get('DR')} | {c.get('SOC')} | {c.get('ranked')} | "
                 f"{_frac(r['traceability_strict'])} | {_frac(r['traceability_lenient'])} | "
                 f"{_frac(r['traceability_link_level'])} | {_frac(r['unsupported_items'])} |")
    L += ["", "項目範圍：B＝目前有效的 Gate 核准快照；A＝最終階段輸出（08/03 操作定義見 metrics.json）。", "",
          "## 3. 治理、拒答與人工介入", "",
          "| 變體 | Gate 檢查 | 升級人工 | 人工決策 | 退回代理 | 預先登錄紀錄 | UR abstain | 關係 null | SOC 構面 null | k 候選 abstain | 錯誤事件 |",
          "|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in rep["runs"]:
        a = r["item_abstentions"]
        L.append(f"| {r['variant_id']} r{r['replicate']} | {_v(r['gate_checks'])} | {_v(r['escalations'])} | "
                 f"{_v(r['human_decisions'])} | {_v(r['returns_to_domain_agent'])} | {_v(r['preregistered_human_records'])} | "
                 f"{a['urs_abstain']} | {a['relation_cells_null']} | {a['soc_dimensions_null']} | "
                 f"{a['importance_proposals_abstain']} | {r['errors']} |")
    L += ["", "條件 A 依設計沒有 Gate 與人工升級（08/04），其欄位為 0 不代表缺陷；拒答是否適當需人工標註（08/03）。", "",
          "### 模擬值標示（與訪談證據分開）", "",
          "| 變體 | 人工決策 | 其中模擬決策 | 模擬 SOC 格 |", "|---|---|---|---|"]
    for r in rep["runs"]:
        L.append(f"| {r['variant_id']} r{r['replicate']} | {_v(r['human_decisions'])} | "
                 f"{_v(r.get('simulated_decisions'))} | {_v(r.get('simulated_soc_cells'))} |")
    L += ["", "模擬決策（reviewer_role＝simulated_*）與模擬 SOC 格只為測試技術流程：不是訪談資料、不是研究者核准、"
          "也不是依證據的評分；含模擬格的 S／M／P 排序只是開發固定件。訪談證據本身與此無關。（舊版快照沒有這項紀錄時顯示「—」。）", "",
          "## 4. 執行時間與資源", "",
          "| 變體 | 牆鐘（秒） | 後端呼叫 | 等待子代理（秒） | 等待人工（秒） | 已轉錄 token | 轉錄涵蓋 | 成本 |", "|---|---|---|---|---|---|---|---|"]
    for r in rep["runs"]:
        u = r["usage"]
        sec = (lambda ms: "—" if ms is None else f"{ms / 1000:.1f}")
        L.append(f"| {r['variant_id']} r{r['replicate']} | {sec(r['wall_clock_ms'])} | {_v(r['backend_calls'])} | "
                 f"{sec(r['agent_wait_ms'])} | {sec(r['human_wait_ms'])} | {_v(u['total_tokens_reported'])} | "
                 f"{u['tasks_with_usage']}/{u['tasks']} | 不計算 |")
    L += ["", "Token 只記錄 Claude Code 對每次子代理呼叫回報、由主對話轉錄的數值（`pilot record-usage`），引擎執行日誌的 token "
          "欄位維持 null，任何缺漏都不估算（OD-17）；訂閱方案沒有逐次計價，成本不計算。牆鐘包含等待子代理派送與等待人工的時間。", "",
          "## 5. 公平比較與消融完整性", ""]
    f = rep["checks"]["fairness"]
    if f:
        L.append(f"- **公平比較（A／B1／B2）**：`{f['status']}`")
        L += [f"  - 拒絕：{x}" for x in f.get("refusals") or []]
        L += [f"  - 標記：{x}" for x in f.get("flags") or []]
    else:
        L.append("- 公平比較：少於兩個主要條件已執行，未檢查。")
    a = rep["checks"]["ablation_B1_B2"]
    if a:
        L.append(f"- **機制消融完整性（B1 vs B2，僅補充性記憶查詢不同）**：`{a['status']}`")
        L += [f"  - 未通過：{x}" for x in a.get("failures") or []]
        L += [f"  - 標記：{x}" for x in a.get("flags") or []]
    for c in rep["checks"].get("exploratory_variants") or []:
        L.append(f"- **探索性變體 {c['variant_id']}**（關閉 {c['mechanism']}；研究者決議 {c['researcher_decision_id']}）："
                 f"`{c['status']}`；非預定消融，只供探索")
        L += [f"  - {x['id']}：{x['status']}" for x in c["checks"] if x["status"] != "pass"]
    L += ["", "## 6. 跨執行指標", ""]
    for name, p in (rep["cross_run_metrics"] or {}).items():
        if p.get("status") == "not_computed_without_alignment":
            L.append(f"- {name}：未計算（不同 LLM 執行的 UR/DR 編號不代表同一項目，需人工對齊檔）。")
        else:
            L.append(f"- {name}：見 pilot_report.json（k = {rep['top_k']}）。")
    if not rep["cross_run_metrics"]:
        L.append("- 無可比較的執行配對。")
    L += ["", "## 7. 預先登錄狀態與旗標", "",
          f"- SOC 權重：{'已預先登錄' if rep['preregistration']['soc_weights_approval'] else '未登錄'}；"
          f"α/β：{'已預先登錄' if rep['preregistration']['integration_weights_approval'] else '未登錄'}；"
          f"最終方法決策：{'已預先登錄' if rep['preregistration']['method_decision'] else '未登錄'}",
          f"- {(rep.get('ranking_policy') or {}).get('label_zh') or '排序政策：未記錄（早期建立的試行）'}",
          "- 資料來源標示（研究者宣告）：" + {"simulated_interview_evidence": "**模擬訪談證據（TEST ONLY），不是真實研究資料**",
                                          "synthetic_engineering_case": "合成工程案例，不是研究證據",
                                          "research_data_per_intake": "依已確認的匯入紀錄（未獨立驗證）"}.get(
              rep.get("evidence_provenance"), "未宣告")]
    L += [f"- `{x['code']}`：{x['message']}" for x in rep["flags"]]
    L += ["", "## 8. 條件之間依設計存在的差異", ""] + [f"- {x}" for x in rep["condition_differences_by_design"]]
    L += ["", "## 9. 專家評估", "", "- 狀態：**尚未施測**（`expert_evaluation/` 佔位檔維持空白；系統不填寫、不估計任何專家分數）。", "",
          "## 10. 檔案", "",
          "- 每個執行的完整快照：`collected/<變體>/repNN/snapshot.json`（各階段輸出原文與雜湊、關係矩陣、SOC、h/Q/S/M/P 與三種排序、"
          "證據引用、Gate 報告、人工決策、錯誤、任務時間、token 轉錄）",
          "- 表格（UTF-8，可直接以 Excel 開啟）：`collected/tables/*.csv`",
          "- 檢查結果：`reports/fairness_primary.json`、`reports/ablation_B1_B2.json`、`reports/exploratory_variant_checks.json`",
          "- 凍結紀錄：`pilot_manifest.json`、`environment/`、`pilot_ledger.jsonl`、`usage/usage_ledger.jsonl`", ""]
    return "\n".join(L)
