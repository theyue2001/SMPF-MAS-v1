"""R3 governance v1 (engine 0.26.0): candidate rule set R3-CANDIDATE-RULES-v1, DEVELOPMENT.

Decisions: RD-R3-GOV-20261202 (the researcher's conditional approval of C-8b / C-9b / C-10c), RD-R3-GOV-SHEET-20261202
(the decision sheet D-1..D-13, D-15..D-17 of docs/R3_GOVERNANCE_SPEC_C8_C11_20261202.md). Opt-in per run: config
`r3_ruleset: "v1"` next to `rule_revision: "R3"`. A run without it (v0) behaves and packs exactly as before; nothing
here is applied to an existing run.

Pure functions, no writes. The callers (quality checker, workflow, baseline A) store what they need.

  C-10  assumption-level classification (spec section 4): two axes (requirement justification on the DR, downstream
        validation status per assumption), four categories per assumption, safeguard adequacy (deterministic layer),
        `harm_if_wrong` handling, the B1 named confirmation R3_TAGGED_ASSUMPTION_CONFIRM.
  C-9   researcher decision constraints (spec section 3): closed kinds, selectors, checks, the rule-conflict lock,
        consistency of later person decisions, legitimate invalidation. Runtime constraints are B1 only.
  C-11  human adjudication of R08 high conflicts (spec section 5): pre-fill, validation, effectiveness, staleness.
  C-8   concerns, semantic states, change classes, revision budgets, S1 / S2 / S3 (spec section 2, limits section 7).

Nothing here changes a formula, a scale, a weight, a ranking policy or an agent permission, and no count, category
or constraint enters k, r, SOC or a ranking.
"""
from __future__ import annotations

import re

from .util import sha256_obj

RULESET_V1 = "R3-CANDIDATE-RULES-v1"
DECISION_IDS = ("RD-R3-GOV-20261202", "RD-R3-GOV-SHEET-20261202")
RULESETS = ("v0", "v1", "v2", "v3")  # 0.27.0: v2 = v1 + r3_v2.py; 0.29.0: v3 = v2 + r3_v3.py (D-17)


_NO_DIGITS = str.maketrans("0123456789", "ghijklmnop")


def safe_id(prefix: str, obj) -> str:
    """A record ID without digits: IDs travel in packets, and the outbound identifier check refuses long digit runs."""
    return prefix + sha256_obj(obj)[:12].translate(_NO_DIGITS)


def is_v1(config: dict | None) -> bool:
    """True for a v1, v2 or v3 run (engine 0.27.0: v2 keeps every v1 rule and adds r3_v2; 0.29.0: v3 adds r3_v3)."""
    return (config or {}).get("r3_ruleset") in ("v1", "v2", "v3")


def ruleset_label(config: dict | None) -> str:
    """The rule set a v1-family run applies: R3-CANDIDATE-RULES-v1, -v2 (`r3_ruleset: v2`) or -v3 (`v3`)."""
    from .r3_v2 import RULESET_V2, is_v2
    from .r3_v3 import RULESET_V3, is_v3
    return RULESET_V3 if is_v3(config) else RULESET_V2 if is_v2(config) else RULESET_V1


# spec section 7 candidate limits and the decision-sheet choices (D-2, D-3, D-5, D-7, D-11, D-13)
V1_PARAMS = {
    "semantic_cycle_detection": True,        # C-8 S1
    "rejected_state_recurrence": True,       # C-8 S2 (B1)
    "label_only_not_progress": True,         # C-8 S3
    "qc_change_classification": True,        # D-3: semantic QC reads text-only changes (progress credit only)
    "budget_window_auto": 2,                 # consecutive automatic rounds per window (reset by a person decision)
    "budget_concern_auto": 3,                # automatic rounds per concern, never reset
    "budget_concern_human": 2,               # person returns naming a concern, never reset (B1)
    "budget_state_entries": 3,               # automatic entries of a concern into one semantic state
    "budget_gate": 6,                        # revision rounds per gate, all origins, never reset
    "budget_gate_max": 8,                    # hard ceiling per gate (6 + one extension of 2)
    "budget_run": 10,                        # revision rounds G1 + G2
    "budget_run_max": 12,                    # hard ceiling of the run, never extended
    "budget_extension_rounds": 2,            # one extension per gate, researcher only
    "adjudication_impl_rounds": 2,           # C-11 implementation rounds per adjudication
    "adjudications_per_pair": 2,             # C-11 adjudications per DR pair
    "residual_max_safety": "low",            # D-7
    "residual_max_other": "medium",          # D-7 (privacy / accessibility)
    "simulated_constraints_allowed": True,   # D-5 (only ever tighten; labelled SIMULATED)
    "simulated_adjudication_untagged": True,  # D-11 (never for a pair with a mandatory tag)
}
V1_PARAM_TYPES = {k: type(v) for k, v in V1_PARAMS.items()}
SEVERITY_RANK = {"low": 1, "medium": 2, "high": 3}


def param_problems(raw: dict) -> list[str]:
    out = []
    for k, v in raw.items():
        if k not in V1_PARAMS:
            continue
        if type(v) is not V1_PARAM_TYPES[k]:  # noqa: E721 - bool is not int here on purpose
            out.append(f"r3_candidate_params.{k} must be {V1_PARAM_TYPES[k].__name__}")
        elif k.startswith("residual_max_") and v not in SEVERITY_RANK:
            out.append(f"r3_candidate_params.{k} must be low / medium / high")
        elif isinstance(v, int) and not isinstance(v, bool) and v < 1:
            out.append(f"r3_candidate_params.{k} must be at least 1")
    return out


# ================================================================== C-10 assumption-level classification
JUSTIFICATION = ("direct_need_support", "reasonable_design_derivation", "no_need_basis")
VALIDATION_TYPES = ("technical_feasibility", "product_effect", "parameter_value", "need_response", "rating_object")
DOWNSTREAM = ("technical_feasibility", "product_effect", "parameter_value")
BLOCKING_TYPES = ("need_response", "rating_object")
VALIDATION_STATUS = ("unverified", "evidence_supported")
FAIL_STATES = ("function_disabled", "data_not_collected", "data_not_disclosed", "default_private",
               "manual_alternative", "human_fallback", "other")
HARM_CATS = ("safety", "privacy", "accessibility")
FULFILMENT = ("full", "partial", "none")
CATEGORY_ZH = {1: "有證據支持", 2: "合理的初步設計假設",
               3: "提出的設計，待下游驗證；未驗證安全性或有效性", 4: "重大未決"}
CAT3_LABEL = "提出的設計，待下游驗證；未驗證安全性或有效性"


def _t(x) -> bool:
    return isinstance(x, str) and x.strip() != ""


def _ids(x) -> list:
    return [e for e in (x or []) if isinstance(e, str)]


def details_of(env: dict) -> dict:
    return {d.get("requirement_id"): d for d in (env or {}).get("dr_details") or [] if isinstance(d, dict)}


def assumptions_of(det: dict) -> list:
    return [a for a in (det or {}).get("r3_assumptions") or [] if isinstance(a, dict)]


def record_problems(det: dict | None, offered: set) -> list[str]:
    """Structural problems of one DR's v1 records (empty = well formed). Evidence IDs must be authorised evidence:
    a researcher decision, a constraint (RC-), an adjudication (ADJ-) or a request ID is never evidence (C-9)."""
    out = []
    if not isinstance(det, dict):
        return ["no dr_details record"]
    j = det.get("r3_justification")
    if not isinstance(j, dict):
        out.append("no r3_justification (requirement justification: basis, rationale, evidence)")
    else:
        if j.get("basis") not in JUSTIFICATION:
            out.append(f"r3_justification.basis {j.get('basis')!r} not one of {'/'.join(JUSTIFICATION)}")
        if not _t(j.get("rationale")):
            out.append("r3_justification.rationale is empty")
        sup = _ids(j.get("supporting_evidence_ids"))
        if j.get("basis") in JUSTIFICATION[:2] and not sup:
            out.append("r3_justification names no supporting evidence")
        bad = sorted(set(sup + _ids(j.get("counterevidence_ids"))) - offered)
        if bad:
            out.append(f"r3_justification cites {bad}: not authorised Evidence IDs (a decision, constraint or "
                       "request ID is never evidence)")
    raw = det.get("r3_assumptions")
    if not isinstance(raw, list):
        out.append("r3_assumptions must be a list (empty when the DR rests on no assumption)")
        return out
    seen = set()
    for i, a in enumerate(raw, 1):
        if not isinstance(a, dict):
            out.append(f"r3_assumptions[{i}] is not an object")
            continue
        aid = a.get("assumption_id")
        tag = f"assumption {aid or i}"
        if not _t(aid):
            out.append(f"r3_assumptions[{i}] has no assumption_id")
        elif aid in seen:
            out.append(f"{tag} is listed twice")
        seen.add(aid)
        if not _t(a.get("statement")):
            out.append(f"{tag} has no statement")
        vt, vs = a.get("validation_type"), a.get("validation_status")
        if vt is not None and vt not in VALIDATION_TYPES:
            out.append(f"{tag} validation_type {vt!r} not one of {'/'.join(VALIDATION_TYPES)} or null")
        if vs not in VALIDATION_STATUS:
            out.append(f"{tag} validation_status {vs!r} not one of {'/'.join(VALIDATION_STATUS)}")
        ev = a.get("evidence") if isinstance(a.get("evidence"), dict) else {}
        sup = _ids(ev.get("supporting_evidence_ids"))
        bad = sorted(set(sup + _ids(ev.get("counterevidence_ids"))) - offered)
        if bad:
            out.append(f"{tag} cites {bad}: not authorised Evidence IDs")
        if vs == "evidence_supported" and not sup:
            out.append(f"{tag} is evidence_supported without supporting evidence")
        harm = a.get("harm_if_wrong")
        if harm is not None:
            if not isinstance(harm, dict) or not _ids(harm.get("categories")) \
                    or not set(_ids(harm.get("categories"))) <= set(HARM_CATS) or not _t(harm.get("description")):
                out.append(f"{tag} harm_if_wrong needs categories (safety / privacy / accessibility) and a description")
            if vt is None and vs == "unverified":
                out.append(f"{tag} has harm_if_wrong but no validation_type (an assumption that can do harm is "
                           "not a settled design inference)")
            rr = a.get("residual_risk")
            if not isinstance(rr, dict) or rr.get("severity") not in SEVERITY_RANK or not _t(rr.get("description")):
                out.append(f"{tag} with harm_if_wrong needs residual_risk {{description, severity low/medium/high}}")
            re_ = a.get("requirement_effect") if isinstance(a.get("requirement_effect"), dict) else {}
            if not isinstance(re_.get("meaningful_if_fails"), bool) or \
                    re_.get("need_fulfillment_with_safeguard") not in FULFILMENT:
                out.append(f"{tag} with harm_if_wrong needs requirement_effect.meaningful_if_fails (true/false) and "
                           "need_fulfillment_with_safeguard (full/partial/none)")
        sg = a.get("safeguard")
        if sg is not None:
            if not isinstance(sg, dict):
                out.append(f"{tag} safeguard is not an object")
            else:
                if sg.get("fail_state") not in FAIL_STATES:
                    out.append(f"{tag} safeguard.fail_state {sg.get('fail_state')!r} not one of {'/'.join(FAIL_STATES)}")
                if not isinstance(sg.get("depends_on", []), list) or \
                        not isinstance(sg.get("undecided_parameters", []), list) or \
                        any(not isinstance(u, dict) or not _t(u.get("name")) or not isinstance(u.get("critical"), bool)
                            for u in sg.get("undecided_parameters") or []):
                    out.append(f"{tag} safeguard.depends_on must be a list and undecided_parameters a list of "
                               "{name, critical}")
        if vs == "unverified" and vt is not None:
            re_ = a.get("requirement_effect") if isinstance(a.get("requirement_effect"), dict) else {}
            if not isinstance(re_.get("evaluable_as_stated"), bool):
                out.append(f"{tag} needs requirement_effect.evaluable_as_stated (can the rating object be rated as "
                           "written)")
        pc = a.get("proposed_category")
        if pc is not None and pc not in (1, 2, 3, 4):
            out.append(f"{tag} proposed_category must be 1-4 or null")
    return out


def plan_missing(a: dict) -> list[str]:
    if a.get("validation_status") != "unverified" or a.get("validation_type") not in DOWNSTREAM:
        return []
    pl = a.get("validation_plan") if isinstance(a.get("validation_plan"), dict) else {}
    return [k for k in ("direction", "responsible_role", "timing") if not _t(pl.get(k))]


def _residual_limit(cats, p) -> str:
    return p["residual_max_safety"] if "safety" in set(cats) else p["residual_max_other"]


def _safeguard_failures(a: dict, first: dict, by_id: dict, p: dict) -> list[str]:
    """The deterministic layer of safeguard adequacy (spec 4.5 layer 1, (a)-(f)); [] = passes. Necessary, not
    sufficient: the semantic QC, the B1 named confirmation and the mandatory review judge adequacy."""
    sg = a.get("safeguard")
    if not isinstance(sg, dict):
        return ["no_safeguard"]
    why = []
    if not (_t(sg.get("mechanism")) and sg.get("fail_state") in FAIL_STATES and _t(sg.get("activation"))):
        why.append("safeguard_incomplete")
    aid = a.get("assumption_id")
    for d in _ids(sg.get("depends_on")):
        if d == aid:
            why.append("safeguard_circular")
        elif d not in by_id:
            why.append(f"safeguard_depends_on_unknown:{d}")
        elif by_id[d].get("harm_if_wrong") is not None and by_id[d].get("validation_status") == "unverified":
            why.append(f"safeguard_depends_on_harmful_assumption:{d}")
        elif first.get(d) == 4:
            why.append(f"safeguard_depends_on_blocking_assumption:{d}")
    crit = [u.get("name") for u in sg.get("undecided_parameters") or [] if isinstance(u, dict) and u.get("critical")]
    if crit:
        why.append("critical_parameter_undecided:" + ",".join(str(c) for c in crit))
    harm = a.get("harm_if_wrong") or {}
    rr = a.get("residual_risk") if isinstance(a.get("residual_risk"), dict) else {}
    lim = _residual_limit(_ids(harm.get("categories")), p)
    if SEVERITY_RANK.get(rr.get("severity"), 3) > SEVERITY_RANK[lim]:
        why.append(f"residual_risk_{rr.get('severity')}_exceeds_{lim}")
    re_ = a.get("requirement_effect") if isinstance(a.get("requirement_effect"), dict) else {}
    if re_.get("meaningful_if_fails") is False:
        why.append("requirement_not_meaningful_with_safeguard")
    if re_.get("need_fulfillment_with_safeguard") == "none":
        why.append("no_need_fulfilment_with_safeguard")
    return why


def categorize(det: dict | None, blocks: set | None, p: dict) -> dict:
    """{assumption_id: {"category", "reasons", "harm", "unverified"}} for one DR (spec 4.4 / 4.6 / 4.8). `blocks` =
    assumption IDs an active constraint `treat_as_material_block` (or a person's C-10c "no") forces into category 4;
    the token "*" blocks every assumption of the DR."""
    det = det or {}
    blocks = set(blocks or ())
    basis = (det.get("r3_justification") or {}).get("basis")
    items = assumptions_of(det)
    by_id = {a.get("assumption_id"): a for a in items}

    def base(a):
        vs, vt = a.get("validation_status"), a.get("validation_type")
        if basis == "no_need_basis":
            return 4, ["no_need_basis"]
        if vs == "evidence_supported":
            return 1, []
        if vt is None:
            return 2, []
        if vt in BLOCKING_TYPES:
            return 4, [vt]
        re_ = a.get("requirement_effect") if isinstance(a.get("requirement_effect"), dict) else {}
        if re_.get("evaluable_as_stated") is False:
            return 4, ["rating_object_not_evaluable_as_stated"]
        return 3, []

    first = {a.get("assumption_id"): base(a)[0] for a in items}
    out = {}
    for a in items:
        aid = a.get("assumption_id")
        cat, why = base(a)
        if cat == 3 and a.get("harm_if_wrong") is not None:
            why = _safeguard_failures(a, first, by_id, p)
            cat = 4 if why else 3
        if aid in blocks or "*" in blocks:
            cat, why = 4, why + ["treat_as_material_block"]
        out[aid] = {"category": cat, "reasons": why, "harm": a.get("harm_if_wrong") is not None,
                    "unverified": a.get("validation_status") == "unverified"}
    return out


def dr_category(det: dict | None, cats: dict) -> int:
    basis = ((det or {}).get("r3_justification") or {}).get("basis")
    if basis == "no_need_basis":
        return 4
    if cats:
        return max(c["category"] for c in cats.values())
    return 1 if basis == "direct_need_support" else 2


def _item_hash(env: dict, rid: str) -> str:
    from .r3_lifecycle import item_records
    return item_records("stage2", env).get(rid) or "-"


def tagged(found: list, config: dict | None = None) -> list:
    """Prefix each v1 finding with its rule and the rule set, as r3_audit._finding does for v0 (engine 0.27.0: a v2
    run's findings name R3-CANDIDATE-RULES-v2)."""
    from .r3_audit import RULE_OF_CODE
    label = ruleset_label(config)
    out = []
    for code, sev, subj, msg, w, ct, e in found:
        rule = RULE_OF_CODE.get(code)
        if rule and not msg.startswith("["):
            msg = f"[{rule} {label} candidate] {msg}"
        out.append((code, sev, subj, msg, w, ct, e))
    return out


def g2_findings(env: dict, act: set, tags: dict, offered: set, config: dict | None, blocks: dict | None,
                condition: str) -> list:
    return tagged(_g2_findings(env, act, tags, offered, config, blocks, condition), config)


def _g2_findings(env: dict, act: set, tags: dict, offered: set, config: dict | None, blocks: dict | None,
                 condition: str) -> list:
    """C-10 findings (code, severity, subject, message, waivable, content, eids) for the active DRs. Replaces the v0
    R05 section of r3_audit.g2_findings in a v1 run. `blocks` = {DR: assumption IDs forced into category 4}."""
    from .r3_audit import params
    p = params(config)
    cats_on = set(p["material_tag_categories"])
    f = []
    details = details_of(env)
    tech_unverified = {}
    for rid, d in details.items():
        basis = d.get("evidence_basis") if isinstance(d.get("evidence_basis"), dict) else {}
        tech_unverified[rid] = [t for t in basis.get("technical_assumptions") or []
                                if isinstance(t, dict) and t.get("status") == "unverified"]
    reqs = {r.get("requirement_id"): r for r in env.get("requirements") or [] if r.get("requirement_id") in act}
    for rid in sorted(reqs):
        det = details.get(rid)
        probs = record_problems(det, offered)
        if probs:
            f.append(("R3_ASSUMPTION_RECORD_INVALID", "return", rid, f"{rid}: " + "; ".join(probs[:6]), False,
                      {"problems": probs}, []))
            continue
        just = det["r3_justification"]
        if just["basis"] == "no_need_basis":
            f.append(("R3_ASSUMPTION_NO_NEED_BASIS", "return", rid, f"{rid} has no need basis: it can stay a "
                      "candidate but not enter the valid matrix; re-base it on authorised evidence, narrow it or drop "
                      "it", False, just, []))
            continue
        items = assumptions_of(det)
        cats = categorize(det, (blocks or {}).get(rid), p)
        own = categorize(det, set(), p)  # without constraint blocks: what the agent can see and fix
        miss = {a["assumption_id"]: plan_missing(a) for a in items if plan_missing(a)}
        if miss:
            f.append(("R3_ASSUMPTION_PLAN_MISSING", "return", rid, f"{rid}: assumptions to validate downstream need a "
                      f"validation plan (direction, responsible role, timing): {miss}", False, miss, []))
        dr_tags = set(tags.get(rid, ())) & cats_on
        untagged = {a["assumption_id"]: sorted(set(_ids((a.get("harm_if_wrong") or {}).get("categories"))) - dr_tags)
                    for a in items if a.get("harm_if_wrong") is not None}
        untagged = {k: v for k, v in untagged.items() if v}
        if untagged:
            f.append(("R3_HARM_TAG_MISSING", "return", rid, f"{rid}: harm_if_wrong names categories the DR does not "
                      f"carry as mandatory review tags {untagged}; add the tags (a harm category always gets the "
                      "named review)", False, untagged, []))
        has_unverified = any(a.get("validation_status") == "unverified" and a.get("validation_type") is not None
                             for a in items)
        if tech_unverified.get(rid) and not has_unverified:
            f.append(("R3_ASSUMPTION_UNMIRRORED", "return", rid, f"{rid}: evidence_basis lists unverified technical "
                      "assumptions but r3_assumptions has no unverified assumption with a validation_type (a proposed "
                      "requirement is never written as a verified capability)", False,
                      {"technical_assumptions": tech_unverified[rid]}, []))
        mism = {a["assumption_id"]: {"proposed": a.get("proposed_category"),
                                     "engine": own[a["assumption_id"]]["category"]}
                for a in items if a.get("proposed_category") is not None
                and a.get("proposed_category") != own[a["assumption_id"]]["category"]}
        if mism:
            f.append(("R3_CATEGORY_MISMATCH", "return", rid, f"{rid}: proposed_category differs from the engine's "
                      f"category {mism}; the engine computes the category from the record (spec 4.4)", False, mism,
                      []))
        four = [{"assumption_id": a["assumption_id"], "statement": a.get("statement"),
                 "reasons": cats[a["assumption_id"]]["reasons"]} for a in items
                if cats[a["assumption_id"]]["category"] == 4]
        if four:
            f.append(("R3_ASSUMPTION_MATERIAL_UNRESOLVED", "return", rid, f"{rid}: category 4 (material, unresolved) "
                      f"assumptions {[(x['assumption_id'], x['reasons']) for x in four]}. Exits: authorised evidence, "
                      "a narrower or conditional design whose assumptions are category 3 with an adequate safeguard, "
                      "or a person (B1). Relabelling alone is never an exit", False,
                      {"category4": four, "rule": "R05-V1-CATEGORY-4"}, []))
            continue
        confirm = [a for a in items if cats[a["assumption_id"]]["category"] == 3
                   and (a.get("harm_if_wrong") is not None or dr_tags)]
        if confirm and not miss and not untagged:
            body = {"requirement_id": rid, "dr_item_hash": _item_hash(env, rid)[:16],
                    "mandatory_tags": sorted(dr_tags),
                    "assumptions": [{k: a.get(k) for k in ("assumption_id", "statement", "validation_type",
                                                          "harm_if_wrong", "safeguard", "residual_risk",
                                                          "requirement_effect", "validation_plan")} for a in confirm]}
            ids = [a["assumption_id"] for a in confirm]
            if condition == "A":
                f.append(("R3_TAGGED_ASSUMPTION_PENDING_REVIEW", "info", rid, f"{rid}: category 3 assumptions {ids} "
                          "(proposed design, downstream validation; safety or effectiveness not verified) go to the "
                          "mandatory named review before A completes", False, body, []))
            else:
                f.append(("R3_TAGGED_ASSUMPTION_CONFIRM", "escalate", rid, f"{rid}: category 3 assumptions {ids} on a "
                          "DR with a mandatory review tag or a harm if wrong. C-10c: a named person confirms, per "
                          "assumption, that the safeguard is adequate, the residual risk acceptable and the DR still "
                          "meaningful and ratable (payload assumption_confirmations); a simulated confirmation is "
                          "refused; a 'no' makes the assumption category 4", False, body, []))
    return f


def categories_of(env: dict, config: dict | None, blocks: dict | None = None) -> dict:
    """{DR: {"dr_category", "assumptions": {aid: cat}}} for well-formed v1 records (states, exports)."""
    from .r3_audit import params
    p = params(config)
    out = {}
    for rid, det in details_of(env).items():
        if not isinstance(det.get("r3_assumptions"), list) or not isinstance(det.get("r3_justification"), dict):
            continue
        cats = categorize(det, (blocks or {}).get(rid), p)
        out[rid] = {"dr_category": dr_category(det, cats),
                    "assumptions": {k: v["category"] for k, v in sorted(cats.items())}}
    return out


def x05_rows(env: dict, rid: str, r: dict, config: dict | None, base_row: dict, exits: list | None = None) -> list:
    """X05 `design_assumptions` rows of a v1 DR, one per assumption, in the exchange draft's existing shape (the
    category is mapped onto assumption_class / material / blocking; the label says it is a proposed design).
    Engine 0.27.0 (v2): a successor of a redesign exit says 「重新設計後列第 3 類（原第 4 類，第 n 版）」 and an
    assumption that replaces others names them (C6 lineage); v1 rows are unchanged."""
    exit_of = {}
    for e in exits or []:
        if isinstance(e, dict) and e.get("requirement_id") == rid:
            for sid in e.get("successors") or []:
                exit_of[sid] = e
    from .r3_audit import params
    det = details_of(env).get(rid) or {}
    p = params(config)
    cats = categorize(det, set(), p)
    j = det.get("r3_justification") or {}
    rows = []
    for a in assumptions_of(det):
        c = cats.get(a.get("assumption_id"), {}).get("category", 4)
        cls = {1: "direct_need_support", 2: "reasonable_design_derivation"}.get(
            c, "no_need_basis_or_material_risk" if j.get("basis") == "no_need_basis" else "assumption_to_validate")
        pl = a.get("validation_plan") if isinstance(a.get("validation_plan"), dict) else {}
        ev = a.get("evidence") if isinstance(a.get("evidence"), dict) else {}
        sg = a.get("safeguard") if isinstance(a.get("safeguard"), dict) else {}
        rr = a.get("residual_risk") if isinstance(a.get("residual_risk"), dict) else {}
        extra = ""
        if a.get("assumption_id") in exit_of:
            extra += f"｜{exit_of[a.get('assumption_id')].get('label')}"
        if _ids(a.get("supersedes")):
            extra += f"｜取代 {'、'.join(_ids(a.get('supersedes')))}"
        rows.append(dict(base_row, assumption_class=cls, material=c == 4,
                         rationale=f"[{a.get('assumption_id')}｜第 {c} 類：{CATEGORY_ZH[c]}{extra}] {a.get('statement')}",
                         supporting_evidence_ids=sorted(set(_ids(ev.get("supporting_evidence_ids")))),
                         counterevidence_ids=sorted(set(_ids(ev.get("counterevidence_ids")))),
                         limitations=(f"safeguard: {sg.get('mechanism')}" if sg else None),
                         risk=(f"residual {rr.get('severity')}: {rr.get('description')}" if rr else None),
                         validation_direction=pl.get("direction"), responsible_role=pl.get("responsible_role"),
                         timing=pl.get("timing"), blocking=c == 4))
    if not rows and isinstance(j, dict) and j.get("basis") in JUSTIFICATION:  # a DR that rests on no assumption
        rows.append(dict(base_row, assumption_class={"no_need_basis": "no_need_basis_or_material_risk"}.get(
            j["basis"], j["basis"]), material=j["basis"] == "no_need_basis",
            rationale=f"[需求依據：{j['basis']}] {j.get('rationale') or ''}".strip(),
            supporting_evidence_ids=sorted(set(_ids(j.get("supporting_evidence_ids")))),
            counterevidence_ids=sorted(set(_ids(j.get("counterevidence_ids")))), limitations=None, risk=None,
            validation_direction=None, responsible_role=None, timing=None, blocking=j["basis"] == "no_need_basis"))
    return rows


# ================================================================== C-9 researcher decision constraints
KINDS = ("keep_assumption_unverified", "no_auto_downgrade", "keep_mandatory_tags", "keep_trace",
         "treat_as_material_block", "require_review", "allow_scope_reduction", "design_direction",
         "wording_distinction")
DETERMINISTIC_KINDS = KINDS[:6]
SEMANTIC_KINDS = ("design_direction", "wording_distinction")
DESIGNATED_KINDS = ("keep_mandatory_tags", "require_review")
DESIGNATED_ROLES = ("designated_reviewer", "privacy_reviewer", "safety_reviewer", "accessibility_reviewer")
INACTIVE = ("amended", "withdrawn")
KEY = "human/constraints"
ADJ_KEY = "human/adjudications"


def rank(role: str | None, simulated: bool) -> int:
    """Authority order (spec section 1): researcher > designated named reviewer (mandatory categories) > simulated.
    `synthetic_test_reviewer` stands for the researcher on synthetic cases only (the engine refuses it elsewhere)."""
    if simulated:
        return 1
    if role in ("researcher", "synthetic_test_reviewer"):
        return 3
    if role in DESIGNATED_ROLES:
        return 2
    return 0


def _subjects_of(sel: dict) -> set:
    """DRs (and the pair item) a selector names."""
    out = set()
    if _t(sel.get("dr")):
        out.add(sel["dr"])
    if _t(sel.get("pair")) and "~" in sel["pair"]:
        a, _, b = sel["pair"].partition("~")
        out |= {a, b, "PAIR:" + "~".join(sorted((a, b)))}
    if _t(sel.get("cov")):
        out.add(f"COV:{sel['cov']}")
    return out


def selector_drs(sel: dict) -> set:
    return {s for s in _subjects_of(sel) if not s.startswith(("PAIR:", "COV:"))}


def selected_assumptions(sel: dict, det: dict | None) -> list:
    flt = sel.get("assumptions", "all")
    items = assumptions_of(det)
    if flt == "all" or flt is None:
        return items
    if isinstance(flt, dict) and _t(flt.get("harm_category")):
        return [a for a in items if flt["harm_category"] in _ids((a.get("harm_if_wrong") or {}).get("categories"))]
    if isinstance(flt, list):
        return [a for a in items if a.get("assumption_id") in flt]
    return []


def validate_constraints(raw, allowed_subjects: set, env: dict, approved_needs: set, offered: set,
                         authority: dict) -> tuple[list, list]:
    """(records, problems) for the `constraints` of a person's decision (T9-REC). `allowed_subjects` = the items of
    the request's issues and their R04 dependents. Kinds are a closed list, so no constraint can express a waiver, a
    downgrade, an untag, an evidence claim or a change of formula, scale, weight, ranking or permission."""
    from .evidence import pii_flags
    recs, probs = [], []
    if raw is None:
        return [], []
    if not isinstance(raw, list):
        return [], ["constraints must be a list"]
    reqs = {r.get("requirement_id") for r in env.get("requirements") or []}
    for i, c in enumerate(raw, 1):
        if not isinstance(c, dict):
            probs.append(f"constraints[{i}] is not an object")
            continue
        sel, kind, text = c.get("selector"), c.get("kind"), c.get("text")
        if kind not in KINDS:
            probs.append(f"constraints[{i}].kind {kind!r} is not one of {list(KINDS)} (a waiver, downgrade, untag, "
                         "evidence claim or formula / weight / ranking change cannot be a constraint)")
            continue
        if not isinstance(sel, dict) or not (_subjects_of(sel)):
            probs.append(f"constraints[{i}].selector needs dr, pair or cov")
            continue
        subs = _subjects_of(sel)
        if not subs <= allowed_subjects:
            probs.append(f"constraints[{i}] selects {sorted(subs - allowed_subjects)} outside the request's issues "
                         "and their R04 dependents")
            continue
        if not selector_drs(sel) <= reqs:
            probs.append(f"constraints[{i}] selects DRs that are not in the current output")
            continue
        if not _t(text):
            probs.append(f"constraints[{i}] needs the decision-maker's verbatim text")
            continue
        if pii_flags(text):
            probs.append(f"constraints[{i}].text trips the outbound identifier check {pii_flags(text)}; it travels in "
                         "packets")
            continue
        v = c.get("value")
        if kind == "keep_trace":
            if not isinstance(v, dict) or not (_ids(v.get("needs")) or _ids(v.get("evidence_ids"))):
                probs.append(f"constraints[{i}] keep_trace needs value {{needs: [UR], evidence_ids: [E]}}")
                continue
            if not set(_ids(v.get("needs"))) <= approved_needs:
                probs.append(f"constraints[{i}] keep_trace names URs that are not approved")
                continue
            if not set(_ids(v.get("evidence_ids"))) <= offered:
                probs.append(f"constraints[{i}] keep_trace names IDs that are not authorised evidence")
                continue
        if kind == "require_review":
            if not isinstance(v, list) or not v or not set(v) <= set(HARM_CATS):
                probs.append(f"constraints[{i}] require_review needs a list of safety / privacy / accessibility")
                continue
        if authority["rank"] < 1 or (authority["rank"] == 2 and kind not in DESIGNATED_KINDS):
            probs.append(f"constraints[{i}]: role {authority.get('reviewer_role')!r} may not set {kind}")
            continue
        snap = _anchor(sel, env)
        body = {"selector": sel, "kind": kind, "value": v, "text": text.strip()}
        recs.append(dict(body, constraint_id=safe_id("RC-", [body, authority.get("decision_ref")]),
                         authority=authority, anchor=snap, status="active", history=[]))
    return recs, probs


def _links(env: dict, rid: str) -> list:
    return sorted({(x.get("evidence_id"), x.get("role")) for x in env.get("evidence_links") or []
                   if isinstance(x, dict) and x.get("target_id") == rid
                   and x.get("role") in ("direct_support", "indirect_support", "counterevidence")})


def _tags(env: dict, rid: str) -> list:
    return sorted({t.get("category") for t in env.get("mandatory_review_tags") or []
                   if isinstance(t, dict) and t.get("requirement_id") == rid})


def _anchor(sel: dict, env: dict) -> dict:
    """Snapshot at recording: tags, evidence links and selected assumption IDs of the selected DRs."""
    det = details_of(env)
    out = {}
    for rid in sorted(selector_drs(sel)):
        out[rid] = {"tags": _tags(env, rid), "evidence_links": [list(x) for x in _links(env, rid)],
                    "assumption_ids": sorted(a.get("assumption_id") for a in selected_assumptions(sel, det.get(rid)))}
    return out


def active(constraints: dict | None, excluded: set = frozenset()) -> list:
    """Active constraints; one whose selected DR left the evaluation is lapsed_by_exclusion (record kept)."""
    out = []
    for c in (constraints or {}).values():
        if c.get("status") in INACTIVE:
            continue
        if selector_drs(c["selector"]) & set(excluded):
            continue
        out.append(c)
    return sorted(out, key=lambda c: c["constraint_id"])


def material_blocks(constraints: list, env: dict) -> dict:
    """{DR: assumption IDs} that `treat_as_material_block` forces into category 4 ("*" = every assumption)."""
    det = details_of(env)
    out: dict = {}
    for c in constraints:
        if c["kind"] != "treat_as_material_block":
            continue
        for rid in selector_drs(c["selector"]):
            flt = c["selector"].get("assumptions", "all")
            if flt in ("all", None):
                out.setdefault(rid, set()).add("*")
            else:
                out.setdefault(rid, set()).update(a.get("assumption_id") for a in
                                                  selected_assumptions(c["selector"], det.get(rid)))
    return out


def _level(env: dict, rid: str, config, blocks) -> dict:
    cats = categories_of(env, config, blocks).get(rid) or {}
    return {"dr_category": cats.get("dr_category"), "assumptions": cats.get("assumptions") or {}}


def _pair_severity(env: dict, pair: str):
    a, _, b = pair.partition("~")
    for c in env.get("dr_conflicts") or []:
        if isinstance(c, dict) and {c.get("requirement_a"), c.get("requirement_b")} == {a, b} \
                and c.get("relation_type") == "conflict":
            return SEVERITY_RANK.get(c.get("severity"), 0)
    return 0


def check(env: dict, constraints: list, config: dict | None, get, key: str, version: int, approved_needs: set,
          offered: set, scope: dict | None, cov: dict) -> list:
    return tagged(_check(env, constraints, config, get, key, version, approved_needs, offered, scope, cov))


def _check(env: dict, constraints: list, config: dict | None, get, key: str, version: int, approved_needs: set,
           offered: set, scope: dict | None, cov: dict) -> list:
    """T9-VIOL / T9-INV findings of the active constraints on stage-2 output `env` (version `version`). `get(key, v)`
    reads stored versions for the no_auto_downgrade ratchet (the highest level reached since the window start)."""
    f = []
    det = details_of(env)
    reqs = {r.get("requirement_id"): r for r in env.get("requirements") or []}
    blocks = material_blocks(constraints, env)
    r01_named = {k.split(":", 2)[2] for k in (scope or {}).get("issue_keys") or []
                 if k.split(":", 2)[1:2] and k.split(":", 2)[1] in ("R3_EVIDENCE_LINK_INVALID", "R3_EVIDENCE_ROLE_MISSING",
                                                                    "R3_EVIDENCE_ROLE_MIXED",
                                                                    "R3_SUPPORT_ROLE_MISMATCH")}
    for c in constraints:
        cid, kind, sel = c["constraint_id"], c["kind"], c["selector"]
        why, premise = [], []
        for rid in sorted(selector_drs(sel)):
            if rid not in reqs:
                why.append(f"{rid} is no longer in the output")
                continue
            anc = (c.get("anchor") or {}).get(rid) or {}
            if kind == "keep_assumption_unverified":
                ids = {a.get("assumption_id"): a for a in assumptions_of(det.get(rid))}
                want = set(anc.get("assumption_ids") or []) | {a.get("assumption_id") for a in
                                                                selected_assumptions(sel, det.get(rid))}
                cats = categorize(det.get(rid), blocks.get(rid), _params(config))
                for aid in sorted(want):
                    a = ids.get(aid)
                    if a is None:
                        why.append(f"{rid}/{aid} was removed")
                    elif a.get("validation_status") == "evidence_supported":
                        premise.append(f"{rid}/{aid} is now evidence_supported")
                    elif cats.get(aid, {}).get("category", 4) < 3:
                        why.append(f"{rid}/{aid} is now category {cats[aid]['category']} (kept unverified, category "
                                   "3 or 4)")
            elif kind == "keep_mandatory_tags":
                gone = sorted(set(anc.get("tags") or []) - set(_tags(env, rid)))
                if gone:
                    why.append(f"{rid} lost mandatory tags {gone}")
            elif kind == "require_review":
                miss = sorted(set(c.get("value") or []) - set(_tags(env, rid)))
                if miss:
                    why.append(f"{rid} lacks required review tags {miss}")
            elif kind == "keep_trace":
                v = c.get("value") or {}
                rels = {x.get("need_id"): x.get("strength") for x in reqs[rid].get("relations") or []
                        if isinstance(x, dict)}
                linked = set(_ids(reqs[rid].get("linked_need_ids")))
                for u in _ids(v.get("needs")):
                    if u not in approved_needs:
                        premise.append(f"needs_remap:{u} is no longer approved")
                    elif u in linked or u in rels:
                        if rels.get(u) in (0, None):
                            why.append(f"{rid}->{u} relation is {rels.get(u)}")
                        if (cov.get(u) or {}).get("status") == "unaddressed":
                            why.append(f"{u} coverage is unaddressed")
            if kind in DETERMINISTIC_KINDS:  # original evidence links of a constrained DR stay (3.5)
                now = {tuple(x) for x in _links(env, rid)}
                lost = sorted(tuple(x) for x in anc.get("evidence_links") or [] if tuple(x) not in now)
                if lost and rid not in r01_named and "evidence_links" not in r01_named:
                    why.append(f"{rid} lost evidence links {lost}")
        if kind == "keep_trace" and _t(sel.get("pair")):
            a, _, b = sel["pair"].partition("~")
            rec = next((x for x in env.get("dr_conflicts") or [] if isinstance(x, dict)
                        and {x.get("requirement_a"), x.get("requirement_b")} == {a, b}), None)
            want = set(_ids((c.get("value") or {}).get("evidence_ids")))
            have = set(_ids((rec or {}).get("evidence_ids"))) | set(_ids((rec or {}).get("counterevidence_ids")))
            if want - have:
                why.append(f"{sel['pair']} conflict record lost {sorted(want - have)}")
        if kind == "no_auto_downgrade":
            why += _ratchet(c, env, config, get, key, version, blocks)
        if any(p.startswith("needs_remap:") for p in premise):
            f.append(("R3_CONSTRAINT_NEEDS_REMAP", "escalate", _subject(sel), f"{cid}: {premise}; the constraint's "
                      "author re-maps or withdraws it (it never lapses silently)", False,
                      {"constraint_id": cid, "problems": premise}, []))
        elif premise:
            f.append(("R3_CONSTRAINT_PREMISE_REVIEW", "escalate", _subject(sel), f"{cid}: {premise}; the constraint's "
                      "author decides whether it stands (amend or withdraw it, or return the output)", False,
                      {"constraint_id": cid, "problems": premise}, []))
        if why:
            f.append(("R3_CONSTRAINT_VIOLATION", "return", _subject(sel), f"{cid} ({kind}) violated: {why[:6]}. "
                      f"Researcher constraint (a decision, not evidence): {c['text'][:300]}", False,
                      {"constraint_id": cid, "kind": kind, "problems": why}, []))
    return f


def _params(config):
    from .r3_audit import params
    return params(config)


def _subject(sel: dict) -> str:
    if _t(sel.get("pair")):
        a, _, b = sel["pair"].partition("~")
        return f"roof:{'~'.join(sorted((a, b)))}"
    return sel.get("dr") or f"COV:{sel.get('cov')}"


def _ratchet(c: dict, env: dict, config, get, key: str, version: int, blocks) -> list:
    """no_auto_downgrade: the level of every selected subject never falls below the highest level it reached in the
    versions since the window start (spec 3.2; a person's confirmed lowering moves the window start)."""
    start = int(c.get("window_start") or 0)
    sel = c["selector"]
    why = []
    prev = [get(key, v) for v in range(start, version) if v >= 1] if start else []
    prev = [e for e in prev if isinstance(e, dict)]
    if not prev:
        return why
    for rid in sorted(selector_drs(sel)):
        now = _level(env, rid, config, blocks)
        for pe in prev:
            was = _level(pe, rid, config, material_blocks([], pe))
            if (was["dr_category"] or 0) > (now["dr_category"] or 0) and now["dr_category"] is not None:
                why.append(f"{rid} category {was['dr_category']} -> {now['dr_category']}")
                break
            low = [a for a, k in was["assumptions"].items() if a in now["assumptions"] and now["assumptions"][a] < k]
            if low:
                why.append(f"{rid} assumptions {low} lowered")
                break
            gone = sorted(set(_tags(pe, rid)) - set(_tags(env, rid)))
            if gone:
                why.append(f"{rid} tags {gone} removed")
                break
    if _t(sel.get("pair")):
        now = _pair_severity(env, sel["pair"])
        top = max([_pair_severity(pe, sel["pair"]) for pe in prev] + [0])
        if now < top:
            why.append(f"{sel['pair']} severity lowered")
    return why


LOCK_R05 = ("no_auto_downgrade", "treat_as_material_block")
R08_HIGH = ("R3_CONFLICT_HIGH", "ROOF_HIGH_RISK", "R3_CONFLICT_SEVERITY_FLOOR")


def lock_of(issue_code: str, subject: str, content, constraints: list, env: dict) -> list:
    """The constraints that reserve every automatic exit of this blocking issue to a person (spec 3.6); [] = not
    locked. R05 category 4: every category-4 assumption is covered by no_auto_downgrade / treat_as_material_block.
    R08 high: no_auto_downgrade on the pair or either DR."""
    if issue_code == "R3_ASSUMPTION_MATERIAL_UNRESOLVED":
        four = {x.get("assumption_id") for x in (content or {}).get("category4") or []}
        if not four:
            return []
        det = details_of(env).get(subject)
        hit, covered = [], set()
        for c in constraints:
            if c["kind"] in LOCK_R05 and subject in selector_drs(c["selector"]):
                ids = {a.get("assumption_id") for a in selected_assumptions(c["selector"], det)}
                if ids & four:
                    hit.append(c["constraint_id"])
                    covered |= ids
        return hit if four <= covered else []
    if issue_code in R08_HIGH and subject.startswith("roof:"):
        a, _, b = subject[5:].partition("~")
        return [c["constraint_id"] for c in constraints if c["kind"] == "no_auto_downgrade"
                and (selector_drs(c["selector"]) & {a, b})]
    return []


# the person decisions a constraint may contradict (spec 3.4): issue code -> constraint kinds
INCONSISTENT = {"R3_SELF_DOWNGRADE": ("keep_assumption_unverified", "treat_as_material_block"),
                "R3_SELF_RECLASSIFY": ("keep_assumption_unverified", "treat_as_material_block"),
                "R3_SELF_UNTAG": ("keep_mandatory_tags", "require_review"),
                "R3_TAGGED_ASSUMPTION_CONFIRM": ("treat_as_material_block",),
                "R3_CONSTRAINT_VIOLATION": KINDS, "R3_CONSTRAINT_PREMISE_REVIEW": KINDS,
                "R3_CONSTRAINT_NEEDS_REMAP": KINDS}


def conflicting(issue: dict, constraints: list) -> list:
    kinds = INCONSISTENT.get(issue["code"])
    if not kinds:
        return []
    if issue["code"].startswith("R3_CONSTRAINT_"):
        d = issue.get("detail") if isinstance(issue.get("detail"), dict) else {}
        cid = d.get("constraint_id") or (d.get("constraint_ids") or [None])[0]
        return [c for c in constraints if c["constraint_id"] == cid] if cid else []
    subj = issue["subject"]
    drs = {subj} if not subj.startswith("roof:") else set(subj[5:].split("~"))
    return [c for c in constraints if c["kind"] in kinds and selector_drs(c["selector"]) & drs]


# ================================================================== C-11 adjudication of R08 high conflicts
QC_ADJ_NOT_REFLECTED = "ADJUDICATION_NOT_REFLECTED"  # semantic QC codes of v1 (backends.SEMANTIC_QC_CODES_V1)
QC_SAFEGUARD = ("SAFEGUARD_INADEQUATE", "SAFEGUARD_UNCLEAR")
ADJ_STATUSES = ("adjudication_pending", "adjudicated", "adjudication_stale", "revoked", "superseded")
NEED_STATUS = ("full", "partial", "unfulfilled")


def pair_key(a: str, b: str) -> str:
    return "~".join(sorted((a, b)))


def conflict_record(env: dict, pair: str):
    a, _, b = pair.partition("~")
    return next((x for x in env.get("dr_conflicts") or [] if isinstance(x, dict)
                 and {x.get("requirement_a"), x.get("requirement_b")} == {a, b}
                 and x.get("relation_type") == "conflict"), None)


def prefill(env: dict, pair: str, needs: dict, cores: dict) -> dict:
    """What the engine fills in for an adjudication (spec 5.3 items 1-4, 8 minimum, 9 standard): never typed by the
    person, read-only for them."""
    a, _, b = pair.partition("~")
    reqs = {r.get("requirement_id"): r for r in env.get("requirements") or []}
    rec = conflict_record(env, pair) or {}
    sides = {}
    for side, rid in (("a", a), ("b", b)):
        r = reqs.get(rid) or {}
        linked = [u for u in _ids(r.get("linked_need_ids")) if u in needs]
        sides[side] = {"requirement_id": rid, "requirement_text": r.get("requirement_text"),
                       "needs": [{"need_id": u, "text": needs[u].get("text"), "is_core": cores.get(u)} for u in linked],
                       "supporting_evidence_ids": sorted(set(_ids(r.get("evidence_ids")))
                                                         | {e for u in linked for e in _ids(needs[u].get("evidence_ids"))}),
                       "dr_item_hash": _item_hash(env, rid)[:16]}
    tags = sorted(set(_tags(env, a)) | set(_tags(env, b)))
    return {"pair": pair, "conflict_record": rec, "original_severity": rec.get("severity"),
            "conflict_evidence_ids": sorted(set(_ids(rec.get("evidence_ids")))),
            "conflict_counterevidence_ids": sorted(set(_ids(rec.get("counterevidence_ids")))),
            "agent_alternatives": rec.get("alternatives"), "agent_residual_risk": rec.get("residual_risk"),
            "sides": sides, "minimum_reviews": [t for t in tags if t in HARM_CATS],
            "standard_revalidation": ["either DR's item hash changes", "the conflict record changes",
                                      "new authorised evidence on the DRs or their URs", "G1 changes a related UR",
                                      "an assumption category of either DR changes",
                                      "a mandatory review blocks or a conditional review's condition is unmet",
                                      "a related constraint is amended or withdrawn"]}


def validate_adjudication(payload, pre: dict, offered: set, constraints: list, simulated: bool, p: dict,
                          earlier: int) -> list[str]:
    """Problems of a person's adjudication (spec 5.3, 5.4); [] = it may be recorded."""
    probs = []
    if not isinstance(payload, dict):
        return ["payload.adjudication must be an object"]
    rec = pre["conflict_record"]
    if not rec or not _t(rec.get("context")) or not (_t(rec.get("alternatives")) or isinstance(rec.get("alternatives"), list)):
        probs.append("the conflict record is incomplete (R08-RECORD: context and at least one alternative)")
    if earlier >= p["adjudications_per_pair"]:
        probs.append(f"{pre['pair']} was adjudicated {earlier} times (limit {p['adjudications_per_pair']})")
    for k in ("selected_alternative", "rationale"):
        if not _t(payload.get(k)):
            probs.append(f"adjudication.{k} is required")
    want = {n["need_id"]: n for s in pre["sides"].values() for n in s["needs"]}
    got = {x.get("need_id"): x for x in payload.get("need_fulfillment") or [] if isinstance(x, dict)}
    if set(want) - set(got):
        probs.append(f"adjudication.need_fulfillment misses {sorted(set(want) - set(got))}")
    for u, x in got.items():
        if x.get("status") not in NEED_STATUS:
            probs.append(f"need_fulfillment {u}: status full / partial / unfulfilled")
        elif x["status"] != "full" and not _t(x.get("unmet")):
            probs.append(f"need_fulfillment {u}: name what stays unmet")
        if x.get("status") == "unfulfilled" and (want.get(u) or {}).get("is_core") is not False:
            probs.append(f"{u} is a core need (or its core status is undetermined): an adjudication never trades it "
                         "away (R06)")
    risks = payload.get("residual_risks")
    if not isinstance(risks, list) or not risks:
        probs.append("adjudication.residual_risks is required (at least one entry, 'none' stated as low)")
    for r in risks or []:
        if not isinstance(r, dict) or r.get("severity") not in SEVERITY_RANK or not _t(r.get("description")):
            probs.append("each residual risk needs description and severity low / medium / high")
        elif r["severity"] == "high" and set(_ids(r.get("categories"))) & set(HARM_CATS):
            probs.append("a high residual risk in a mandatory category is not acceptable: redesign or exclude the DR")
    revs = set(_ids(payload.get("mandatory_reviews")))
    need = set(pre["minimum_reviews"]) | {c for r in risks or [] if isinstance(r, dict)
                                          for c in _ids(r.get("categories")) if c in HARM_CATS}
    if not need <= revs:
        probs.append(f"adjudication.mandatory_reviews must include {sorted(need)}")
    if not isinstance(payload.get("revalidation_conditions", []), list):
        probs.append("adjudication.revalidation_conditions must be a list")
    adds = set(_ids((payload.get("evidence") or {}).get("added_ids")))
    if adds - offered:
        probs.append(f"evidence {sorted(adds - offered)} is not authorised evidence (an adjudication or a decision is "
                     "never evidence)")
    touch = [c for c in constraints if selector_drs(c["selector"]) & {pre["sides"]["a"]["requirement_id"],
                                                                       pre["sides"]["b"]["requirement_id"]}]
    ack = {x.get("constraint_id"): x.get("action") for x in payload.get("constraints_ack") or [] if isinstance(x, dict)}
    miss = [c["constraint_id"] for c in touch if ack.get(c["constraint_id"]) not in ("keep", "amend", "withdraw")]
    if miss:
        probs.append(f"adjudication.constraints_ack must state keep / amend / withdraw for {miss}")
    if payload.get("implementation") not in ("current", "revise"):
        probs.append("adjudication.implementation must be 'current' (the output already embodies the choice) or "
                     "'revise'")
    if simulated and (pre["minimum_reviews"] or need):
        probs.append("a simulated adjudication is refused for a pair with a mandatory tag or a residual risk in a "
                     "mandatory category (D-11)")
    elif simulated and not p["simulated_adjudication_untagged"]:
        probs.append("simulated adjudication is switched off (simulated_adjudication_untagged)")
    return probs


def constraints_from(adj: dict) -> list:
    """The C-9 constraints an adjudication creates (spec 5.6 step 2), authority = the adjudicator."""
    pair = adj["pair"]
    a, _, b = pair.partition("~")
    sides = adj["prefill"]["sides"]
    kept = {x["need_id"] for x in adj["need_fulfillment"] if x["status"] != "unfulfilled"}
    out = [{"selector": {"pair": pair}, "kind": "design_direction",
            "value": None, "text": f"裁決 {adj['adjudication_id']}：{adj['selected_alternative']}"},
           {"selector": {"pair": pair}, "kind": "no_auto_downgrade", "value": None,
            "text": f"裁決 {adj['adjudication_id']}：衝突紀錄保留，嚴重度不由代理降低"}]
    ev = sorted(set(adj["prefill"]["conflict_evidence_ids"]) | set(adj["prefill"]["conflict_counterevidence_ids"]))
    if ev:
        out.append({"selector": {"pair": pair}, "kind": "keep_trace", "value": {"needs": [], "evidence_ids": ev},
                    "text": f"裁決 {adj['adjudication_id']}：衝突紀錄保留雙方證據"})
    for side in ("a", "b"):
        rid = sides[side]["requirement_id"]
        need = sorted(n["need_id"] for n in sides[side]["needs"] if n["need_id"] in kept)
        if need:
            out.append({"selector": {"dr": rid}, "kind": "keep_trace", "value": {"needs": need, "evidence_ids": []},
                        "text": f"裁決 {adj['adjudication_id']}：{rid} 保留對 {need} 的回應"})
        if adj["mandatory_reviews"]:
            out.append({"selector": {"dr": rid}, "kind": "require_review", "value": list(adj["mandatory_reviews"]),
                        "text": f"裁決 {adj['adjudication_id']}：{rid} 需強制覆核 {adj['mandatory_reviews']}"})
    return out


COV_RANK = {"full": 3, "partial": 2, "unaddressed": 1, "uncertain": 1, "out_of_scope": 1}
NEED_RANK = {"full": 3, "partial": 2, "unfulfilled": 1}


def effectiveness(adj: dict, env: dict, cov: dict, violations: list, cat4: set) -> list[str]:
    """Why an adjudication does not (yet) hold on `env` (spec 5.6 step 4); [] = it holds."""
    why = []
    pair = adj["pair"]
    rec = conflict_record(env, pair)
    if rec is None:
        why.append("the conflict record is gone (an adjudicated conflict is kept, never deleted)")
    elif SEVERITY_RANK.get(rec.get("severity"), 0) < SEVERITY_RANK.get(adj["prefill"]["original_severity"], 3):
        why.append("the conflict severity was lowered")
    elif not _t(rec.get("residual_risk")):
        why.append("the conflict record states no residual risk")
    for x in adj["need_fulfillment"]:
        st = (cov.get(x["need_id"]) or {}).get("status")
        if COV_RANK.get(st, 1) < NEED_RANK[x["status"]]:
            why.append(f"{x['need_id']} coverage {st} is below the declared {x['status']}")
        if x["status"] == "partial" and st == "partial" and not _t((cov.get(x["need_id"]) or {}).get("gap")):
            why.append(f"{x['need_id']} partial without the gap documented")
    a, _, b = pair.partition("~")
    tags = set(_tags(env, a)) | set(_tags(env, b))
    if set(adj["mandatory_reviews"]) - tags:
        why.append(f"mandatory review tags {sorted(set(adj['mandatory_reviews']) - tags)} are missing")
    if {a, b} & set(cat4):
        why.append(f"category 4 assumptions remain on {sorted({a, b} & set(cat4))}")
    if violations:
        why.append(f"constraint violations on the pair: {violations}")
    return why


def snapshot(env: dict, pair: str) -> dict:
    a, _, b = pair.partition("~")
    return {"dr_item_hashes": {a: _item_hash(env, a)[:16], b: _item_hash(env, b)[:16]},
            "conflict_sha": sha256_obj(conflict_record(env, pair))[:16]}


def stale_reasons(adj: dict, snap: dict | None, env: dict) -> list[str]:
    if not snap:
        return []
    now = snapshot(env, adj["pair"])
    why = [f"{d} changed since the adjudication took effect" for d, h in snap["dr_item_hashes"].items()
           if now["dr_item_hashes"].get(d) != h]
    if now["conflict_sha"] != snap["conflict_sha"]:
        why.append("the conflict record changed since the adjudication took effect")
    return why


# ================================================================== C-8 concerns, states, changes, budgets
FAMILY = {
    "R05": ("R3_ASSUMPTION_MATERIAL_UNRESOLVED", "R3_ASSUMPTION_NO_NEED_BASIS", "R3_ASSUMPTION_PLAN_MISSING",
            "R3_SELF_DOWNGRADE", "R3_SELF_RECLASSIFY", "R3_SELF_UNTAG", "R3_TAGGED_ASSUMPTION_CONFIRM",
            "R3_HARM_TAG_MISSING", "R3_ASSUMPTION_RECORD_INVALID", "R3_ASSUMPTION_UNMIRRORED", "R3_CATEGORY_MISMATCH",
            "R3_ASSUMPTION_MISSING"),
    "R08": ("R3_CONFLICT_HIGH", "R3_CONFLICT_SEVERITY_FLOOR", "ROOF_HIGH_RISK", "R3_CONFLICT_RECORD_MISSING",
            "R3_CONFLICT_ADJUDICATED", "R3_ADJUDICATION_STALE", "R3_ADJUDICATION_NOT_EFFECTIVE",
            "R3_ADJUDICATION_IMPLEMENTATION_CONFIRM"),
    "R06": ("R3_COVERAGE_CORE_GAP", "R3_COVERAGE_GAP", "R3_COVERAGE_CORE_PARTIAL", "R3_COVERAGE_PARTIAL_UNDOCUMENTED"),
}
FAMILY_OF = {c: fam for fam, codes in FAMILY.items() for c in codes}
CONSTRAINT_CODES = ("R3_CONSTRAINT_VIOLATION", "R3_CONSTRAINT_RULE_CONFLICT", "R3_CONSTRAINT_NEEDS_REMAP",
                    "R3_CONSTRAINT_PREMISE_REVIEW")


def concern(stage: str, code: str, subject: str) -> str:
    """Stable concern identity (spec 2.2): (stage, rule family, subject), no content hash. A constraint issue joins
    its subject's family (R08 for a pair, R05 for a DR); a code outside the families is its own family."""
    s = str(subject)
    if s.startswith("roof:") and "~" in s:
        s = "roof:" + "~".join(sorted(s[5:].split("~")))
    fam = FAMILY_OF.get(code)
    if code in ("R3_SELF_DOWNGRADE", "R3_SELF_UNTAG"):  # R05 on a DR, R08 on a pair
        fam = "R08" if s.startswith("roof:") else "R05"
    if fam is None and code in CONSTRAINT_CODES:
        fam = "R08" if s.startswith("roof:") else ("R06" if s.startswith("COV:") else "R05")
    return f"{stage}|{fam or code}|{s}"


def concern_subject(c: str) -> str:
    return c.split("|", 2)[2]


def open_concerns(stage: str, issues: list) -> list:
    """Concerns with a non-informational, non-waivable open issue (spec 2.2 'unresolved')."""
    return sorted({concern(stage, i["code"], i["subject"]) for i in issues
                   if i.get("resolution", "open") == "open" and i.get("severity") != "info"
                   and not i.get("waivable")})


def _norm(t) -> str:
    return re.sub(r"[\s\W_]+", "", str(t or "").lower())


TEXT_FIELDS = ("requirement_text", "system_behavior", "principal_requirement", "functional_objective",
               "trigger_context", "observable_result", "design_objective", "core_name", "open_points", "verification")


def fingerprints(env: dict, subject: str, cats: dict | None = None, constraints_ok: dict | None = None) -> dict:
    """Label / design / evidence / text fingerprints and the semantic state of one subject (spec 2.3). Text is
    normalised (white space, punctuation) and kept apart from the state: rewording never changes the state."""
    env = env or {}
    cats = cats if cats is not None else {}
    if subject.startswith("roof:"):
        pair = subject[5:]
        rec = conflict_record(env, pair) or {}
        a, _, b = pair.partition("~")
        roof = sorted(r.get("correlation") or "" for r in env.get("roof") or [] if isinstance(r, dict)
                      and {r.get("requirement_a"), r.get("requirement_b")} == {a, b})
        label = {"severity": rec.get("severity"), "roof": roof}
        design = {"relation_type": rec.get("relation_type"), "present": bool(rec)}
        evidence = {"ev": sorted(_ids(rec.get("evidence_ids"))), "ce": sorted(_ids(rec.get("counterevidence_ids")))}
        text = _norm(" ".join(str(rec.get(k) or "") for k in ("context", "mitigation", "alternatives", "residual_risk",
                                                               "severity_rationale")))
    else:
        rid = subject
        r = next((x for x in env.get("requirements") or [] if x.get("requirement_id") == rid), None) or {}
        det = details_of(env).get(rid) or {}
        dc = cats.get(rid) or {}
        items = assumptions_of(det)
        old = det.get("r3_assumption") if isinstance(det.get("r3_assumption"), dict) else {}
        label = {"dr_category": dc.get("dr_category"), "assumptions": sorted((dc.get("assumptions") or {}).items()),
                 "vt": sorted((a.get("assumption_id"), a.get("validation_type"), a.get("validation_status"))
                              for a in items),
                 "v0": [old.get("assumption_class"), old.get("material")] if old else None,
                 "tags": _tags(env, rid)}
        design = {"relations": sorted((x.get("need_id"), x.get("strength")) for x in r.get("relations") or []
                                      if isinstance(x, dict)),
                  "linked": sorted(_ids(r.get("linked_need_ids"))),
                  "primary": sorted(_ids(det.get("primary_need_ids"))),
                  "criteria": sorted(_norm(x) for x in det.get("verification_criteria") or []),
                  "spec_items": sorted((_norm(x.get("item")), str(x.get("value")), x.get("status"))
                                       for x in det.get("specification_items") or [] if isinstance(x, dict)),
                  "assumption_structure": sorted(
                      (a.get("assumption_id"), sorted(_ids((a.get("harm_if_wrong") or {}).get("categories"))),
                       ((a.get("safeguard") or {}).get("fail_state") if isinstance(a.get("safeguard"), dict) else None),
                       sorted(_ids((a.get("safeguard") or {}).get("depends_on")) if isinstance(a.get("safeguard"), dict)
                              else []),
                       sorted((str(u.get("name")), bool(u.get("critical"))) for u in
                              ((a.get("safeguard") or {}).get("undecided_parameters") or [] if
                               isinstance(a.get("safeguard"), dict) else []) if isinstance(u, dict)),
                       (a.get("residual_risk") or {}).get("severity") if isinstance(a.get("residual_risk"), dict)
                       else None,
                       sorted((a.get("requirement_effect") or {}).items()) if isinstance(a.get("requirement_effect"),
                                                                                        dict) else None)
                      for a in items),
                  "coverage": sorted((c.get("need_id"), c.get("status"),
                                      tuple(sorted((x.get("aspect_id"), x.get("status")) for x in
                                                   c.get("aspect_coverage") or [] if isinstance(x, dict))))
                                     for c in env.get("coverage") or [] if isinstance(c, dict)
                                     and c.get("need_id") in set(_ids(r.get("linked_need_ids")))),
                  "negative": sorted((x.get("need_id"), str(x.get("severity"))) for x in env.get("negative_impacts")
                                     or [] if isinstance(x, dict) and x.get("requirement_id") == rid)}
        j = det.get("r3_justification") if isinstance(det.get("r3_justification"), dict) else {}
        evidence = {"dr": sorted(_ids(r.get("evidence_ids"))), "links": [list(x) for x in _links(env, rid)],
                    "just": sorted(set(_ids(j.get("supporting_evidence_ids"))) | set(_ids(j.get("counterevidence_ids")))),
                    "assumptions": sorted((a.get("assumption_id"),
                                           tuple(sorted(_ids((a.get("evidence") or {}).get("supporting_evidence_ids")
                                                             if isinstance(a.get("evidence"), dict) else []))))
                                          for a in items),
                    "v0": sorted(set(_ids(old.get("supporting_evidence_ids"))) | set(_ids(old.get("counterevidence_ids"))))}
        text = _norm(" ".join([str(r.get("requirement_text") or "")] + [str(det.get(k) or "") for k in TEXT_FIELDS]
                              + [str(a.get("statement") or "") for a in items]))
    state = {"label": label, "evidence": evidence, "constraints": sorted((constraints_ok or {}).items())}
    return {"state": sha256_obj(state)[:16], "label": sha256_obj(label)[:16], "design": sha256_obj(design)[:16],
            "evidence": sha256_obj(evidence)[:16], "text": sha256_obj(text)[:16], "state_body": state}


def change_classes(before: dict | None, after: dict, qc_verdict: str | None = None) -> list:
    """L / E / D / W between two fingerprints of one subject (spec 2.3). A text-only change is D only when the
    semantic QC classified it substantive (D-3); otherwise W."""
    if before is None:
        return ["initial"]
    out = []
    if before["label"] != after["label"]:
        out.append("L")
    if before["evidence"] != after["evidence"]:
        out.append("E")
    if before["design"] != after["design"]:
        out.append("D")
    elif before["text"] != after["text"]:
        out.append("D" if qc_verdict == "substantive" else "W")
    return out


AUTO_ORIGINS = ("auto_return", "self_revision")
PERSON_ORIGINS = ("person_return",)
EXEMPT_ORIGINS = ("adjudication_impl", "evidence_round")


def budget(history: list, p: dict, extension: dict | None = None, run_total: int | None = None,
           gate: str | None = None) -> dict:
    """Counters of one gate's version history (spec 2.4; history entries: version, origin, scope_keys,
    named_concerns, concerns, states, changes) and the limits that apply now."""
    entries = [h for h in history if h.get("origin") != "initial"]
    window = 0
    for h in reversed(entries):
        if h["origin"] in AUTO_ORIGINS:
            window += 1
        else:
            break
    c_auto: dict = {}
    c_human: dict = {}
    for h in entries:
        if h["origin"] in AUTO_ORIGINS:
            for c in h.get("scope_concerns") or []:
                c_auto[c] = c_auto.get(c, 0) + 1
        elif h["origin"] in PERSON_ORIGINS:
            for c in h.get("named_concerns") or []:
                c_human[c] = c_human.get(c, 0) + 1
    entries_into: dict = {}
    prev_states: dict = {}
    for h in history:
        for s, st in (h.get("states") or {}).items():
            if prev_states.get(s) != st and h.get("origin") in AUTO_ORIGINS:
                entries_into[(s, st)] = entries_into.get((s, st), 0) + 1
            prev_states[s] = st
    ext = int((extension or {}).get("rounds") or 0)
    gate_cap = min(p["budget_gate"] + ext, p["budget_gate_max"])
    gate_max = p["budget_gate_max"]
    stage_caps = p.get("stage_caps")  # engine 0.42.0 (BUD1): each gate has its own allowance, also its hard ceiling
    if stage_caps and gate in stage_caps:
        gate_cap = gate_max = stage_caps[gate]
    total = run_total if run_total is not None else len(entries)
    return {"gate_total": len(entries), "gate_cap": gate_cap, "gate_max": gate_max,
            "run_total": total, "run_cap": p["budget_run"], "run_max": p["budget_run_max"],
            "window_auto": window, "window_cap": p["budget_window_auto"],
            "concern_auto": c_auto, "concern_auto_cap": p["budget_concern_auto"],
            "concern_human": c_human, "concern_human_cap": p["budget_concern_human"],
            "state_entries": {f"{s}={st}": n for (s, st), n in sorted(entries_into.items())},
            "state_entries_cap": p["budget_state_entries"], "extension": extension or None}


def max_state_entries(b: dict, subject: str) -> int:
    return max([n for k, n in b["state_entries"].items() if k.split("=", 1)[0] == subject] + [0])


def triggers(history: list, p: dict) -> list:
    """S1 / S2 / S3 on the latest history entry (spec 2.5). Entry fields: origin, states {subject: state}, concerns
    (open at that version), rejected {subject: [state]} (B1: the states a person's return named), changes
    {subject: [classes]}, closed (concerns closed since the previous entry)."""
    if len(history) < 2:
        return []
    last, prev = history[-1], history[-2]
    out = []
    if last.get("origin") in AUTO_ORIGINS:
        for s, st in sorted((last.get("states") or {}).items()):
            if (prev.get("states") or {}).get(s) == st:
                continue
            if p["semantic_cycle_detection"]:
                for h in history[:-2]:
                    if (h.get("states") or {}).get(s) == st and any(concern_subject(c) == s
                                                                     for c in h.get("concerns") or []):
                        out.append({"trigger": "S1", "subject": s, "equals_version": h["version"]})
                        break
            if p["rejected_state_recurrence"]:
                rej = [h["version"] for h in history if s in (h.get("rejected") or {})
                       and st in h["rejected"][s]]
                if rej:
                    out.append({"trigger": "S2", "subject": s, "rejected_at": rej})
    return out


def progressed(history: list, p: dict) -> bool:
    """S3 progress of the latest round: a concern closed whose subject had a design (D) or evidence (E) change."""
    if len(history) < 2:
        return True
    last, prev = history[-1], history[-2]
    closed = set(prev.get("concerns") or []) - set(last.get("concerns") or [])
    if not p["label_only_not_progress"]:
        return bool(closed) or set(last.get("concerns") or []) != set(prev.get("concerns") or [])
    for c in closed:
        ch = (last.get("changes") or {}).get(concern_subject(c)) or []
        if "D" in ch or "E" in ch:
            return True
    return False
