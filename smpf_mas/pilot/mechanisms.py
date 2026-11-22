"""Registry of system mechanisms that a pilot may switch off, and how pilot variants are derived.

Protocol position (08_Evaluation_Protocol/03, 04; README v0.7): the ONLY established mechanism ablation is
B2 = supplementary cross-stage memory retrieval off, with basic memory, necessary hand-offs, QC, Gates and human
intervention kept. v0.7 superseded the v0.6 "remove several mechanisms at will" design, and the primary ablation
may not also remove QC or human intervention. Therefore:

* preregistered_primary         - B2; part of the registered design.
* exploratory_existing_switch   - a switch the engine ALREADY has in its run config (its formal status is an open
                                  decision). A pilot may turn it off in ONE variant, relative to the B1 config, as an
                                  exploratory comparison: researcher decision ID required for a real case, never in a
                                  formal-evaluation config, always labelled exploratory in every output.
* not_available                 - would change the SMPF method itself (four Stage Gates, deterministic checks, human
                                  escalation, coordinator governance). Refused; needs a researcher-approved
                                  specification before any engineering.
"""
from __future__ import annotations

import copy

PRIMARY = {
    "A": {"engine_condition": "A", "role": "single_llm_baseline", "mechanism": None,
          "label_zh": "條件 A：單一 LLM 基準（無獨立 QC、Gate、協調治理與條件式人工升級）"},
    "B1": {"engine_condition": "B1", "role": "full_mas", "mechanism": None,
           "label_zh": "條件 B1：完整 SMPF–MAS（七代理、獨立 QC、G1–G4、協調治理、條件式人工介入）"},
    "B2": {"engine_condition": "B2", "role": "preregistered_ablation", "mechanism": "supplementary_memory_retrieval",
           "label_zh": "條件 B2：B1 僅關閉補充性跨階段記憶查詢（已預定之機制消融）"},
}


def _trace_escalating(cfg: dict) -> bool:
    return any(v == "escalate" for v in (cfg.get("trace_check_severity") or {}).values())


def _trace_off(cfg: dict) -> dict:
    return {"trace_check_severity": {k: "info" for k in (cfg.get("trace_check_severity") or {})}}


MECHANISMS = {
    "supplementary_memory_retrieval": {
        "status": "preregistered_primary", "variant_id": "B2",
        "label_zh": "補充性跨階段記憶查詢", "protocol_ref": "08_Evaluation_Protocol/03, 04; 06/02 §1",
        "how": "engine condition B2: SharedMemory.retrieve_cross_stage returns nothing; basic memory, necessary "
               "hand-offs, QC, Gates and human intervention unchanged"},
    "semantic_qc": {
        "status": "exploratory_existing_switch", "open_decision": "OD-16",
        "label_zh": "語意品質審查（smpf-quality-checker，G1–G3）", "config_key": "semantic_qc",
        "is_on": lambda c: bool(c.get("semantic_qc")), "off": lambda c: {"semantic_qc": False},
        "how": "config semantic_qc=false; the deterministic Gate checks, Gates and human escalation stay on"},
    "semantic_qc_auto_retry": {
        "status": "exploratory_existing_switch", "open_decision": "P2b (HIL reduction, engineering)",
        "label_zh": "語意 QC 未完成時的自動重試", "config_key": "semantic_qc_auto_retries",
        "is_on": lambda c: int(c.get("semantic_qc_auto_retries") or 0) > 0,
        "off": lambda c: {"semantic_qc_auto_retries": 0},
        "how": "config semantic_qc_auto_retries=0; an incomplete semantic QC then goes to a person"},
    "classification_replicates": {
        "status": "exploratory_existing_switch", "open_decision": "OD-18",
        "label_zh": "需求分類重複作答一致性檢查", "config_key": "classification_replicates",
        "is_on": lambda c: int(c.get("classification_replicates") or 1) > 1,
        "off": lambda c: {"classification_replicates": 1},
        "how": "config classification_replicates=1 (no independent repeat of the stage-1 packet)"},
    "trace_check_escalation": {
        "status": "exploratory_existing_switch", "open_decision": "0.5.2 round-1 review (trace_check_severity)",
        "label_zh": "證據追溯檢查的人工升級", "config_key": "trace_check_severity",
        "is_on": _trace_escalating, "off": _trace_off,
        "how": "config trace_check_severity all 'info': the four traceability checks are still computed and "
               "reported, but no longer escalate to a person"},
    "stage_gates": {
        "status": "not_available", "label_zh": "四個 Stage Gate（G1–G4）",
        "reason": "removing a Gate changes the SMPF method (four stages with G1–G4); v0.7 superseded v0.6 "
                  "multi-mechanism removal"},
    "deterministic_quality_checks": {
        "status": "not_available", "label_zh": "確定性品質檢核（Gate 硬性規則）",
        "reason": "the hard checks enforce the method rules (evidence IDs, 0/1/3/5/7/9, missing is not 0, formulas); "
                  "08/03 forbids removing QC in the primary ablation"},
    "human_escalation": {
        "status": "not_available", "label_zh": "條件式人工介入",
        "reason": "human approval paths (G1 review, k acceptance, SOC approval, method decision) are part of the "
                  "method and of unresolved decisions (OD-3, OD-25); 08/03 forbids removing them in the primary "
                  "ablation"},
    "coordinator_governance": {
        "status": "not_available", "label_zh": "協調治理代理",
        "reason": "routing, state and permission control are what B is; without them B is not a MAS condition"},
}


class VariantError(ValueError):
    pass


def describe() -> list[dict]:
    out = []
    for mid, m in MECHANISMS.items():
        out.append({"mechanism": mid, "status": m["status"], "label_zh": m["label_zh"],
                    **{k: m[k] for k in ("how", "reason", "open_decision", "protocol_ref", "config_key", "variant_id")
                       if k in m}})
    return out


def exploratory_variant_id(mechanism: str) -> str:
    return f"X_{mechanism}_off"


def build_variants(base_config: dict, requested: list[str], exploratory: dict[str, str] | None,
                   case_type: str) -> list[dict]:
    """requested: primary variant IDs (A, B1, B2). exploratory: {mechanism: researcher_decision_id}. Every variant
    gets the base config unchanged except an exploratory variant's single mechanism key (relative to B1)."""
    exploratory = dict(exploratory or {})
    unknown = [v for v in requested if v not in PRIMARY]
    if unknown:
        raise VariantError(f"unknown primary variants {unknown}; use A, B1, B2 (exploratory mechanisms go in "
                           f"--exploratory MECHANISM=DECISION_ID)")
    if len(set(requested)) != len(requested):
        raise VariantError("a variant is listed twice")
    out = []
    for vid in requested:
        p = PRIMARY[vid]
        out.append({"variant_id": vid, **p, "config": copy.deepcopy(base_config), "config_delta": {},
                    "reference_variant": None if vid in ("A", "B1") else "B1", "exploratory": False,
                    "researcher_decision_id": None})
    if exploratory and "B1" not in requested:
        raise VariantError("an exploratory mechanism variant is compared with B1; add B1 to --variants")
    if exploratory and base_config.get("formal_evaluation"):
        raise VariantError("exploratory mechanism variants are refused in a formal-evaluation config (08/03: the "
                           "registered design has only the B2 ablation)")
    for mech, decision in exploratory.items():
        m = MECHANISMS.get(mech)
        if m is None:
            raise VariantError(f"unknown mechanism {mech!r}; see `python -m smpf_mas pilot mechanisms`")
        if m["status"] == "preregistered_primary":
            raise VariantError(f"{mech} is the pre-registered ablation; request it as variant {m['variant_id']}")
        if m["status"] == "not_available":
            raise VariantError(f"{mech} cannot be switched off: {m['reason']}. It needs a researcher-approved "
                               "specification before any implementation.")
        decision = (decision or "").strip()
        if not decision and case_type != "synthetic":
            raise VariantError(f"exploratory variant {mech} on a real case needs the researcher decision ID that "
                               f"authorises it (--exploratory {mech}=RD-...)")
        if not m["is_on"](base_config):
            raise VariantError(f"{mech} is already off in the base config ({m['config_key']}); there is nothing to "
                               "switch off")
        delta = m["off"](base_config)
        cfg = copy.deepcopy(base_config)
        cfg.update(copy.deepcopy(delta))
        out.append({"variant_id": exploratory_variant_id(mech), "engine_condition": "B1",
                    "role": "exploratory_ablation", "mechanism": mech,
                    "label_zh": f"探索性變體：B1 僅關閉「{m['label_zh']}」（非預定消融，結果僅供探索）",
                    "config": cfg, "config_delta": delta, "reference_variant": "B1", "exploratory": True,
                    "researcher_decision_id": decision or "synthetic-case engineering test (no researcher decision needed)",
                    "open_decision": m.get("open_decision")})
    return out


def allowed_config_difference(variant: dict) -> set:
    """Config keys in which the variant may differ from its reference (B1)."""
    return set(variant.get("config_delta") or {})
