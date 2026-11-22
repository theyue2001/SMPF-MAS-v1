"""Export additions of handbook v0.10.10-dev (engine 0.12.0, RD-V01010-20261122). Read-only; one model feeds both files.

  R01 split candidates and lineage · R02 / R07 coverage tracks and the four evidence concepts · R04 stage A / B ·
  R06 k review · R08 conflict records · R09 nine-state issue lifecycle · R10 one integrated House of Quality ·
  R11 G2 conditional release (DEVELOPMENT: diagnostic and PROVISIONAL) · R12 dynamic risk screen ·
  R13 contradictory needs and selective invalidation · R14 SOC aggregation, dispersion, technical freeze.
"""
from __future__ import annotations

from .. import participant_ratings, rules_v01010 as r10
from ..views import current_approval


def collect(v, info: dict, model: dict, x9: dict | None) -> dict | None:
    if not x9:
        return None
    el = x9["eligibility"]
    r = el.get("rules_v01010")
    audit = x9.get("audit") or {}
    reg = model.get("registry") or {}
    items = reg.get("items") or []
    # R13: the latest post-run recheck's expected invalidation next to what the gates are now
    inval = None
    try:
        n = v.latest_version("gate/G2/post_run_recheck") or 0
        if n:
            rc = v.get("gate/G2/post_run_recheck", n) or {}
            inval = {"version": n, "expected": rc.get("r13_expected_invalidation"), "gates_after": rc.get("r13_gates_after"),
                     "downstream": rc.get("downstream_stale_to_revalidate")}
    except Exception:  # noqa: BLE001
        inval = None
    # R14: participant aggregation (only when participant records exist)
    agg = None
    ap2 = current_approval(v, "G2")
    if ap2:
        recs = participant_ratings.all_records(v)
        if recs:
            cells = participant_ratings.cells_for_view(v, list(ap2.get("active_requirement_ids") or []),
                                                       (info.get("config") or {}).get("soc_disagreement_criteria"))
            agg = {f"{rid}:{d}": {k: c.get(k) for k in ("state", "n", "n_raters_expected", "ratings", "missing", "value",
                                                        "range", "sd", "disagreement")} for (rid, d), c in cells.items()}
    focus = (r or {}).get("focus_urs") or []
    ops = [o for o in model.get("corrections") or []]
    records = {t: [o for o in ops if o.get("type") == t and o.get("verified")]
               for t in ("risk_record", "coverage_track", "split_candidate", "need_tension")}
    return {"rules": r10.RULES_VERSION, "facts": r, "freeze": el.get("technical_freeze"), "provisional": el.get("provisional"),
            "lifecycle_items": [{k: it.get(k) for k in ("issue_id", "gate", "code", "subject", "status", "governance_class",
                                                        "lifecycle_state", "lifecycle_zh")} | {
                                    "reason": (it.get("lifecycle") or {}).get("reason")} for it in items],
            "lifecycle_counts": reg.get("lifecycle_counts") or {},
            "risk_screen": audit.get("risk_screen") or [], "coverage_tracks": audit.get("coverage_tracks") or [],
            "split_review": audit.get("split_review") or [], "need_tension": audit.get("need_tension") or [],
            "verifications": audit.get("verifications") or {}, "recheck_verdicts": audit.get("recheck_verdicts") or {},
            "records": records, "invalidation": inval, "soc_aggregation": agg, "focus_urs": focus,
            "conflict_fields": [{k: c.get(k) for k in ("pair", "state", "cause", "competing_user_objectives",
                                                       "trigger_conditions", "priority_rule", "acceptance_criteria",
                                                       "decision_authority", "revalidation_gate", "r08_proposal_complete",
                                                       "high_impact")} for c in x9.get("conflicts") or []]}


def rule_rows(x: dict) -> list:
    """One row per rule R01-R14: what is implemented, and the current state of this run."""
    f = x.get("facts") or {}
    rel = f.get("release") or {}
    kr = f.get("k_review") or {}
    ab = (f.get("stage_ab") or {}).get("stage_a") or {}
    sb = (f.get("stage_ab") or {}).get("stage_b") or {}
    hq = f.get("hoq_scope") or {}
    lc = x.get("lifecycle_counts") or {}
    return [
        ["R01", "UR 拆分與合併（保留 Evidence、譜系、雙層分類，k 與 r 各自重評）",
         f"拆分候選 {len(x.get('split_review') or [])} 項（只是待審候選，未改 UR／k／r）"],
        ["R02", "UR→DR 轉譯（目標、情境、行為、驗收、證據、假設）；覆蓋 FULL／PARTIAL／UNADDRESSED／UNCERTAIN",
         f"覆蓋四軌 {len(x.get('coverage_tracks') or [])} 項；DR 欄位缺口 {len(f.get('dr_field_gaps') or {})} 項"],
        ["R03", "r ∈ {0,1,3,5,7,9}，依實際支持強度；r=9 不是實測效果", "矩陣值照錨點；DR17×UR26、DR32×UR13 另列覆核"],
        ["R04", "兩階段矩陣審查：A 全部有效配對；B 深入覆核；0≠null；不設非零配額",
         f"A：{ab.get('valid_pairs')} 格，已評估 {ab.get('assessed')}，零 {ab.get('zero')}，未評估 {ab.get('not_assessed_null')}；"
         f"B：選出 {sb.get('selected')} 格"],
        ["R05", "k=1–5 依未滿足後果；頻率只是佐證；不人為分布；拆分後重評", "k 分布另見 k 稽核"],
        ["R06", "k 的人工審查：試行／校準案例逐項由研究者；沙盒模擬標 SIMULATED",
         f"研究者審查 {kr.get('researcher_review')}／{kr.get('n')}；模擬 {kr.get('simulated_review')}；佔位規則 {kr.get('rule_placeholder')}"],
        ["R07", "證據四概念 A 需求／B 機制／C 可行性／D 效果分開", "各議題的 assumption_concept 見議題生命週期"],
        ["R08", "DR 衝突：成因、情境、替代、觸發、優先、驗收、權責；原 Gate 重驗",
         f"衝突 {len(x.get('conflict_fields') or [])} 組；提案完整 {sum(1 for c in x.get('conflict_fields') or [] if c.get('r08_proposal_complete'))} 組"],
        ["R09", "議題九態；提案不是修正、接受限制不是修正、警示消失不是證明",
         "；".join(f"{r10.LIFECYCLE_ZH[k]} {n}" for k, n in lc.items() if n)],
        ["R10", "一案一個整合品質屋，無 UR／DR 數量上限，單一正規化範圍",
         f"UR {hq.get('n_ur')}×DR {hq.get('n_dr')}＝{hq.get('matrix_cells')} 格；上限：無"],
        ["R11", "G2 條件放行；DEVELOPMENT 可跑診斷 G3／G4，但保持 PROVISIONAL",
         f"{rel.get('state')}：阻擋 {rel.get('n_blocking')}、不阻擋 {rel.get('n_nonblocking')}；{rel.get('downstream_label')}"],
        ["R12", "動態風險篩查（隱私、安全、無障礙等）；不只依歷史八項；DR10 重新審視",
         f"篩查 {len(x.get('risk_screen') or [])} 項 DR"],
        ["R13", "矛盾需求保留；變更只讓受影響的下游失效", f"矛盾需求 {len(x.get('need_tension') or [])} 項；失效矩陣見下表"],
        ["R14", "SOC 聚合：算術平均；保存樣本數、缺值、離散度；不補缺值；技術凍結與方法規則分開",
         f"技術版本凍結：{'是' if (x.get('freeze') or {}).get('frozen') else '否'}；受測者評分 "
         f"{'有' if x.get('soc_aggregation') else '無（DEVELOPMENT 使用 SIMULATED 值）'}"],
    ]
