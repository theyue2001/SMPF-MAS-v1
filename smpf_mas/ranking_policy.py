"""Stage-specific ranking policy (researcher confirmation 2026-11-22, RD-RANKING-STAGE-20261122).

Three stages, three roles for the same three computed rankings. No formula, normalisation or weight validation changes:
QFD-only, the multiplicative M (Step 12) and the weighted additive P (Step 13) are always all computed and retained by
the pinned calculator.

  historical_formative   six course cases: P is the ORIGINAL primary ranking. Read-only history; never recalculated,
                         overwritten or reinterpreted, and never run by this engine.
  established_smpf       the SMPF framework: M is primary; P is a supplementary sensitivity analysis.
  smpf_mas_evaluation    SMPF-MAS pilot and formal evaluation: M is the primary AND final ranking; P supplementary
                         sensitivity analysis; QFD-only the comparison ranking; the same approved method for
                         conditions A, B1 and B2.

Enforcement (`applies`): runs created with handbook v0.10.7 / v0.10.8 (the M-primary rule sets, RD-V0107-20261117) and
any `formal_evaluation: true` config. A pre-registered or later-recorded method decision that approves anything but M
is refused for A, B1 and B2 alike (config validation, G4 decision, G4 check, pilot init, fairness check). Runs created
under earlier rule sets keep their recorded behaviour (the design team chose between M and P) and are never rewritten;
their reports are labelled as such.

QFD-only is never selectable as the final method (unchanged since OD-1).

Rule revision R3 (engine 0.15.0, D01 / D02): the policy applies, and the method record is the researcher's
pre-registered ranking policy (rules_r3), not a design-team decision; `describe` returns the R3 record.
"""
from __future__ import annotations

from . import rules_v0107

POLICY_ID = "RANKING-POLICY-STAGE-v1-20261122"
DECISION_ID = "RD-RANKING-STAGE-20261122"
PRIMARY = rules_v0107.PRIMARY_METHOD            # multiplicative_step12
SENSITIVITY = rules_v0107.SENSITIVITY_METHOD    # weighted_additive_step13
COMPARISON = "qfd_only"

STAGES = {
    "historical_formative": {
        "label_zh": "歷史形成性評估（六組課程案例）", "primary": SENSITIVITY, "supplementary": [PRIMARY, COMPARISON],
        "note_zh": "P 為原始主要排序；歷史結果不重算、不覆寫、不重新詮釋；引擎不執行。"},
    "established_smpf": {
        "label_zh": "既定 SMPF 方法", "primary": PRIMARY, "supplementary": [SENSITIVITY],
        "note_zh": "乘法式 M 為主要排序；P 為補充敏感度分析。"},
    "smpf_mas_evaluation": {
        "label_zh": "SMPF–MAS 試行與正式評估", "primary": PRIMARY, "supplementary": [SENSITIVITY],
        "comparison": COMPARISON,
        "note_zh": "M 為主要且最終排序；P 為補充敏感度分析；QFD-only 為比較排序；條件 A、B1、B2 採用同一核准方法。"},
}

POLICY_ZH = ("排序政策（RD-RANKING-STAGE-20261122）：本次為 SMPF–MAS 執行，乘法式 M（Step 12）為主要且最終排序；"
             "加權加法式 P（Step 13）為補充敏感度分析；QFD-only 為比較排序。歷史六組課程案例的原始主要排序為 P，"
             "不在此重算或改寫。")
LEGACY_ZH = ("排序政策：本 run 建立於 v0.10.7 之前的規則版本（未強制 M 為主要）；最終方法依當時設計團隊的核准紀錄，"
             "不重寫。")


def applies(config: dict | None) -> bool:
    """True when this run is under the M-primary policy: handbook v0.10.7 / v0.10.8, a formal-evaluation config, or
    rule revision R3 (D01, engine 0.15.0)."""
    from . import rules_r3
    cfg = config or {}
    return bool(rules_v0107.is_v0107(cfg) or cfg.get("formal_evaluation") or rules_r3.is_r3(cfg))


def method_problem(config: dict | None, method) -> str | None:
    """Why `method` may not be the approved final method under the policy; None when it is allowed."""
    if not applies(config) or method == PRIMARY:
        return None
    return (f"ranking policy {DECISION_ID}: in SMPF-MAS pilot and formal evaluation the multiplicative M ({PRIMARY}) is "
            f"the primary and final ranking; the weighted additive P ({SENSITIVITY}) is the supplementary sensitivity "
            f"analysis and QFD-only the comparison ranking, with the same approved method for conditions A, B1 and B2 "
            f"(got {method!r}). Changing the primary method is a research-rule change, not a run decision. The "
            "historical P-primary course-case procedure is unchanged and is not run by the engine.")


def config_problem(config: dict | None) -> str | None:
    """A pre-registered `method_decision` in the run config is checked the same way for A and B (A has no G4)."""
    md = (config or {}).get("method_decision")
    if not isinstance(md, dict) or "method" not in md:
        return None
    return method_problem(config, md.get("method"))


def describe(config: dict | None) -> dict:
    """Policy record carried in logs, manifests and reports (never used to compute anything)."""
    from . import rules_r3
    if rules_r3.is_r3(config):  # engine 0.15.0: the researcher's pre-registered R3 policy (D01 / D02)
        return rules_r3.describe(config)
    if applies(config):
        st = STAGES["smpf_mas_evaluation"]
        return {"policy_id": POLICY_ID, "decision_id": DECISION_ID, "enforced": True, "stage": "smpf_mas_evaluation",
                "primary": st["primary"], "supplementary_sensitivity": SENSITIVITY, "comparison": COMPARISON,
                "label_zh": POLICY_ZH}
    return {"policy_id": POLICY_ID, "decision_id": DECISION_ID, "enforced": False, "stage": "legacy_rule_set",
            "primary": None, "supplementary_sensitivity": None, "comparison": COMPARISON, "label_zh": LEGACY_ZH}
