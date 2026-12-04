"""R3 rule revision (handbook v0.11 R3 / Experiment 2 control v0.5-R3), B3: conditions and ranking policy.

Engine 0.15.0, development (RD-R3-SHEET-20261130 approved the B3-B8 scope). Opt-in per run: experiment config
`rule_revision: "R3"`; the value is stored in run.json with the config and never changes during a run. Runs created
under earlier rule sets keep their recorded behaviour (LEGACY) and are never rewritten.

What R3 changes here (02_實驗控制/06 D01, D02; v0.5 scope decision; 05 T13):
* Conditions: A (single LLM) and B1 (full MAS) only. B2 is refused for an R3 run and for any declared formal run;
  Experiment 3 is cancelled (no expert operation tasks, no ESS slots).
* D01: Step 12 M = Q x S is the primary AND final ranking; Step 13 P is supplementary; QFD-only is the comparison.
* D02: the SOC weights are approved by the researcher per case before the run, identical for A and B1; the Step 13
  baseline is alpha/beta = 50/50 and the five fixed sensitivity sets are 10/90, 30/70, 50/50, 70/30, 90/10
  (alpha = the QFD weight, beta = the SOC weight, as in the pinned calculator: P = alpha*Q + beta*S).
* The design team's method decision is replaced by the researcher's pre-registered ranking policy record
  (`ranking_policy_registration` in the config). The engine derives from it, at run creation, the Step 13 baseline
  weight record and the final-method record (M) - both labelled as the researcher's pre-registration - so the
  calculation path, the G4 checks and condition A are unchanged. Nobody chooses a method or changes a weight during
  an R3 run.

No formula, normalisation, scale or SOC weight value is set or changed here (pinned scoring SHA unchanged); the SOC
weight values stay the researcher's per-case approval.
"""
from __future__ import annotations

RULE_REVISION = "R3"
POLICY_ID = "R3-RANKING-D01-D02-v1"
SOURCE = "Experiment 2 control v0.5-R3, 02_實驗控制/06 D01 and D02; handbook v0.11 R3"
DECISION_ID = "RD-R3-SHEET-20261130"
CONDITIONS = ("A", "B1")
PRIMARY = "multiplicative_step12"
SUPPLEMENTARY = "weighted_additive_step13"
COMPARISON = "qfd_only"
STEP13_BASELINE = {"alpha": 0.5, "beta": 0.5}
SENSITIVITY_ALPHAS = (0.1, 0.3, 0.5, 0.7, 0.9)   # 10/90, 30/70, 50/50, 70/30, 90/10 (alpha = QFD share)
BASE_RULES = {"handbook_rules": "v0.10.8", "rules_overlay": "v0.10.10"}  # R3 is layered on the latest rule sets
REGISTRATION_ROLES = ("researcher", "synthetic_test_reviewer")
REGISTRATION_FIELDS = ("registration_id", "policy_id", "registered_by_role", "registered_by", "registered_at")
DERIVED_KINDS = ("integration_weights_approval", "method_decision")
LABEL_ZH = ("排序政策（R3，D01／D02；研究者預登錄）：Step 12 乘法式 M 為主要且最終排序；Step 13 加權加法式 P 為補充，"
            "基準 α/β＝50/50，另固定產生五組敏感度 10/90、30/70、50/50、70/30、90/10（α 為 QFD 權重）；QFD-only 為比較排序；"
            "SOC 權重由研究者依案例事前核定，A 與 B1 相同。執行中無人選擇方法或更改權重。")


def is_r3(config: dict | None) -> bool:
    return (config or {}).get("rule_revision") == RULE_REVISION


def declared_formal(config: dict | None) -> bool:
    cfg = config or {}
    return bool(cfg.get("formal_evaluation")) or cfg.get("evaluation_mode") == "FORMAL"


def condition_problem(config: dict | None, condition_id: str) -> str | None:
    """B2 is refused for R3 and for every declared formal run; R3 also refuses anything but A and B1."""
    if is_r3(config) and condition_id not in CONDITIONS:
        return (f"rule revision R3: only conditions {list(CONDITIONS)} exist (Experiment 2 v0.5-R3: one formal case, "
                f"A and B1 once each; B2 and Experiment 3 are cancelled); got {condition_id!r}")
    if declared_formal(config) and condition_id == "B2":
        return ("a formal run never uses condition B2 (Experiment 2 v0.5-R3: no B2 formal condition; the memory "
                "ablation is not part of the formal evaluation)")
    return None


def sensitivity_alphas(config: dict | None):
    """The alpha list of the descriptive Step 13 sensitivity: fixed for R3, the config's explicit list otherwise."""
    if is_r3(config):
        return list(SENSITIVITY_ALPHAS)
    return (config or {}).get("sensitivity_alphas")


def config_problems(config: dict | None) -> list[str]:
    """Why an R3 config may not create a run (empty when it may, or when it is not an R3 config)."""
    cfg = config or {}
    if not is_r3(cfg):
        if cfg.get("ranking_policy_registration") is not None:
            return ["ranking_policy_registration belongs to rule_revision R3"]
        if cfg.get("r3_candidate_params") is not None:
            return ["r3_candidate_params belongs to rule_revision R3"]
        if cfg.get("r3_ruleset") is not None:  # engine 0.26.0
            return ["r3_ruleset belongs to rule_revision R3"]
        return []
    out = []
    for k, v in BASE_RULES.items():
        if cfg.get(k) != v:
            out.append(f"R3 is layered on {k} {v!r} (got {cfg.get(k)!r})")
    if cfg.get("evaluation_mode") not in ("DEVELOPMENT", "FORMAL"):
        out.append("R3 needs evaluation_mode DEVELOPMENT or FORMAL declared at creation")
    for k in DERIVED_KINDS:
        if cfg.get(k) is not None:
            out.append(f"{k} is not given in an R3 config: the engine derives it from ranking_policy_registration "
                       "(D01 / D02: M final, Step 13 baseline 50/50); a design-team method decision is not part of R3")
    if cfg.get("sensitivity_alphas") is not None:
        out.append("sensitivity_alphas is fixed by D02 in R3 (10/90, 30/70, 50/50, 70/30, 90/10) and is not configurable")
    if cfg.get("semantic_qc") is not True:  # engine 0.20.1 (R3 C): found by the live acceptance run
        out.append("R3 needs semantic_qc true: B1 has at least one independent QC round per stage by the quality "
                   "checker agent, recorded apart from the hard rules (R3_03 多代理系統操作規則; condition A uses its "
                   "own self-check and ignores the flag, so one config still serves both conditions)")
    from . import r3_audit  # engine 0.17.0 (R3 B5, A5): candidate rules of the method audit fields
    from . import r3_gov  # engine 0.26.0: R3-CANDIDATE-RULES-v1 is opt-in per run (RD-R3-GOV-SHEET-20261202)
    if cfg.get("r3_ruleset") is not None and cfg.get("r3_ruleset") not in r3_gov.RULESETS:
        out.append(f"r3_ruleset must be one of {list(r3_gov.RULESETS)}")
    out += r3_audit.param_problems(cfg.get("r3_candidate_params"), v1=r3_gov.is_v1(cfg))
    if declared_formal(cfg) and r3_audit.RULESET_STATUS != "frozen":
        out.append(f"the R3 judgement criteria are candidate rules ({r3_audit.ruleset_id(cfg)}, {r3_audit.RULESET_STATUS}): "
                   "a FORMAL run waits until RG01-RG08 acceptance and the researcher freezes them (A5)")
    if not cfg.get("soc_weights_approval"):
        out.append("soc_weights_approval is missing: D02 has the researcher approve the SOC weights per case before "
                   "the run, identical for A and B1")
    elif (cfg.get("soc_weights_approval") or {}).get("parameter_status") == "development_only" and declared_formal(cfg):
        out.append("soc_weights_approval is marked parameter_status development_only: the researcher's approval for "
                   "DEVELOPMENT runs only, a FORMAL run needs the weights approved for formal use")
    reg = cfg.get("ranking_policy_registration")
    if not isinstance(reg, dict):
        out.append("ranking_policy_registration is missing (the researcher's pre-registered ranking policy record)")
        return out
    for f in REGISTRATION_FIELDS:
        if not isinstance(reg.get(f), str) or not reg[f].strip():
            out.append(f"ranking_policy_registration.{f} is missing")
    if reg.get("policy_id") not in (None, POLICY_ID) and isinstance(reg.get("policy_id"), str):
        out.append(f"ranking_policy_registration.policy_id must be {POLICY_ID!r} (got {reg.get('policy_id')!r})")
    role = reg.get("registered_by_role")
    if role not in REGISTRATION_ROLES:
        out.append(f"ranking_policy_registration.registered_by_role must be one of {list(REGISTRATION_ROLES)}")
    elif role == "synthetic_test_reviewer" and cfg.get("synthetic_test_only") is not True:
        out.append("a synthetic_test_reviewer registration is for synthetic_test_only configs")
    elif role != "researcher" and declared_formal(cfg):
        out.append("a formal R3 run needs the researcher's registration")
    extra = set(reg) - set(REGISTRATION_FIELDS) - {"note"}
    if extra:
        out.append(f"ranking_policy_registration has fields R3 does not define: {sorted(extra)} (the method, the "
                   "Step 13 baseline and the sensitivity sets are fixed by D01 / D02, not registered per run)")
    return out


def _provenance(reg: dict) -> str:
    return "synthetic_test_reviewer" if reg["registered_by_role"] == "synthetic_test_reviewer" else "preregistered"


def derived_records(config: dict, method_version: str) -> dict:
    """The Step 13 baseline weight record and the final-method record an R3 run carries from creation: both are the
    researcher's pre-registration, worded as such, never a design-team decision."""
    reg = config["ranking_policy_registration"]
    soc = (config.get("soc_weights_approval") or {}).get("weights")
    dev = config.get("evaluation_mode") != "FORMAL"
    weights = {"kind": "integration_weights", "weights": dict(STEP13_BASELINE), "decision_id": reg["registration_id"],
               "approved_by_role": reg["registered_by_role"], "approved_by": reg["registered_by"],
               "approved_at": reg["registered_at"], "provenance": _provenance(reg),
               "parameter_status": "development_test" if dev else "formal",
               "note": f"{POLICY_ID}: Step 13 baseline alpha/beta 50/50 fixed by D02 (pre-registered ranking policy; "
                       "not a run decision)"}
    method = {"decision_id": reg["registration_id"], "decision_version": "1", "method": PRIMARY,
              "approved_by_role": reg["registered_by_role"], "approved_by": reg["registered_by"],
              "design_goal": f"{POLICY_ID}: the researcher's pre-registered ranking policy (D01): Step 12 M is the "
                             "primary and final ranking for conditions A and B1",
              "reason": "D01 / D02 (Experiment 2 v0.5-R3): M final; Step 13 P supplementary with baseline 50/50 and "
                        "five fixed sensitivity sets; QFD-only comparison. Replaces the design team's method "
                        "decision; not chosen during the run.",
              "method_version": method_version, "soc_weights": dict(soc or {}),
              "integration_weights": dict(STEP13_BASELINE), "decided_at": reg["registered_at"], "preregistered": True}
    if config.get("synthetic_test_only"):
        method["synthetic_test_only"] = True
    return {"integration_weights": weights, "method_decision": method}


def is_registration_record(config: dict | None, decision: dict | None) -> bool:
    """True when `decision` is the final-method record derived from this R3 run's registration."""
    if not is_r3(config) or not isinstance(decision, dict):
        return False
    reg = (config or {}).get("ranking_policy_registration") or {}
    return decision.get("preregistered") is True and decision.get("decision_id") == reg.get("registration_id")


def is_policy_record(decision: dict | None) -> bool:
    """True for a final-method record derived from an R3 registration (recognisable without the config)."""
    return isinstance(decision, dict) and decision.get("preregistered") is True and \
        str(decision.get("design_goal") or "").startswith(POLICY_ID + ":")


def input_problem(config: dict | None, key: str) -> str | None:
    """A human decision may not supply these in an R3 run: they are pre-registered (D01 / D02)."""
    if not is_r3(config):
        return None
    if key in ("method_decision", "integration_weights_approval"):
        return (f"{key} is refused in an R3 run: the ranking policy is the researcher's pre-registration "
                f"({POLICY_ID}; D01 M final, D02 Step 13 baseline 50/50 and fixed sensitivity sets); nobody selects a "
                "method or changes alpha/beta during the run")
    if key in ("importance_records", "importance_review", "soc_rating_review", "participant_soc_ratings",
               "soc_aggregation_approval"):
        return (f"{key} is refused in an R3 run: k (Step 5) and SOC (Step 10) come only from the users' consensus "
                "scores, imported with `python -m smpf_mas consensus-import` (R09; no AI candidate, no individual "
                "average, no reviewer score)")
    if key == "soc_weights_approval":
        return ("soc_weights_approval is refused in an R3 run: D02 has the researcher approve the SOC weights per case "
                "before the run, identical for A and B1 (pre-registered in the config)")
    return None


def describe(config: dict | None) -> dict:
    reg = (config or {}).get("ranking_policy_registration") or {}
    return {"policy_id": POLICY_ID, "decision_id": reg.get("registration_id"), "source": SOURCE, "enforced": True,
            "stage": "smpf_mas_evaluation_r3", "primary": PRIMARY, "final": PRIMARY,
            "supplementary_sensitivity": SUPPLEMENTARY, "comparison": COMPARISON,
            "step13_baseline": dict(STEP13_BASELINE),
            "step13_sensitivity_sets": [{"alpha": a, "beta": round(1 - a, 10)} for a in SENSITIVITY_ALPHAS],
            "registered_by_role": reg.get("registered_by_role"), "conditions": list(CONDITIONS), "label_zh": LABEL_ZH}
