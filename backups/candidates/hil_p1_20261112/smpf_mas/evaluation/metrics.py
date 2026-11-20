"""Objective metrics (08/03) with written operational definitions.

Every metric in the output carries its definition and an explicit numerator and
denominator. Variants whose choice is a pre-registration decision (strict vs
lenient traceability, ICC(2,1) vs ICC(3,1), pooled vs per-dimension SOC
agreement) are all reported and labelled; none is marked primary.

Cross-run metrics (Top-k, Spearman, Kendall, kappa, ICC between two runs) need
to know which item of one run corresponds to which item of the other. IDs from
different LLM runs do NOT denote the same item in general, so these metrics are
computed only with a human-provided alignment file, or with an identity
alignment that the caller explicitly declares (fixture runs). There is no
automatic alignment by text similarity.
"""
from __future__ import annotations

from datetime import datetime

from .. import evidence as ev
from ..schema import validate_named
from ..util import read_json, sha256_obj
from . import stats
from .reader import RunReader, run_items

SOC_DIMS = ("comprehensibility", "manageability", "meaningfulness")
RANK_FIELDS = ("qfd_only_rank", "multiplicative_rank", "weighted_additive_rank")

DEFINITIONS = {
    "evidence_traceability": (
        "An evidence link (item -> evidence ID) is valid when the ID exists in the run's input evidence, the "
        "evidence is usable for analysis (case authorised and de-identified, consent approved_for_processing, "
        "status ready, no identifier flag) and it has a non-empty source_locator. Items are the run's delivered "
        "URs, DRs and SOC assessments (B: gate-approved; A: final stage outputs). Variants: strict = items with at "
        "least one link and every link valid / items; lenient = items with at least one valid link / items; "
        "link-level = valid links / all links."),
    "unsupported_items": (
        "Items (UR, DR, SOC assessment) with no valid evidence link (none cited, or every cited ID invalid). "
        "08/03 requires a human verification sample before these counts are reported as findings."),
    "researcher_inference_only": (
        "Items with at least one valid evidence link where every valid link points to evidence of type "
        "researcher_inference (no original user evidence)."),
    "cross_stage_consistency": (
        "Condition B: a UR (G1) or DR (G2) set is changed downstream without a recorded authorisation when its "
        "memory key is rewritten while the gate approval is live (no supersession marker in between), when a "
        "supersession has no matching human decision, or when downstream records reference items outside the "
        "approved set. Condition A (no gates): a UR/DR set rewritten after the next stage consumed it, or "
        "downstream records referencing items outside the handed-off set. Denominator: URs + DRs checked."),
    "abstention": (
        "Counts from the execution log: agent_run events by status (abstain, needs_review, ...), backend calls "
        "without output and blocked external transfers; plus item-level abstentions in the latest outputs. "
        "Whether an abstention was appropriate (and over-abstention, 08/03) needs human annotation; not assessed."),
    "human_intervention": (
        "Counts from the execution log: escalations to a human, human decisions by type and gate, human inputs "
        "recorded, pre-registered human records (before the run), QC gate checks by decision, automatic returns to "
        "the domain agent, gate revalidations. Condition A has no in-run escalation by design (08/04)."),
    "resources": (
        "wall_clock_ms = last minus first execution-log timestamp (includes waiting for people and subagents); "
        "backend_call_ms = sum of recorded backend durations; human_wait_ms = escalation to next human decision; "
        "agent_wait_ms = task packet written to next backend call of that agent; retries from the log. Tokens are "
        "not available under the Claude Code subscription (OD-17) and are never estimated: null unless every "
        "backend call recorded them."),
    "top_k_overlap": (
        "|top-k(left) ∩ aligned top-k(right)| / k, where top-k(run) = DRs with rank <= k in that run's own "
        "ranking; left DRs without an aligned counterpart cannot overlap. k must be pre-registered and passed "
        "explicitly. When ties at the boundary make a top-k set differ from k items the value is not computed."),
    "rank_correlation": (
        "Spearman rho (Pearson correlation of mid-ranks) and Kendall tau-b (tie-corrected) between the rank "
        "values of aligned DRs present in both rankings; n = aligned pairs."),
    "classification_kappa": (
        "Cohen's kappa between the two runs' labels for aligned URs, separately for the first layer "
        "(experience_level) and the second layer (design_category)."),
    "soc_icc": (
        "ICC between the runs' 1-7 SOC ratings of aligned DRs (raters = runs). ICC(2,1) two-way random absolute "
        "agreement and ICC(3,1) two-way mixed consistency, pooled over the three dimensions (targets = DR x "
        "dimension) and per dimension. Unrated values (null / abstain) are dropped, never treated as 0."),
}


def _rate(num, den):
    return None if not den else num / den


# ---------------------------------------------------------------- single-run metrics
def _link_status(eid, evidence, auth):
    e = evidence.get(eid)
    if e is None:
        return False, "unknown evidence ID"
    ok, why = ev.usable_for_analysis(e, auth)
    if not ok:
        return False, f"not usable: {why}"
    if not (e.get("source_locator") or "").strip():
        return False, "no source_locator"
    return True, "ok"


def _items_with_evidence(items: dict) -> list[tuple[str, str, list]]:
    out = [("UR", n["need_id"], list(n.get("evidence_ids") or [])) for n in items["needs"]]
    out += [("DR", x["requirement_id"], list(x.get("evidence_ids") or [])) for x in items["requirements"]]
    out += [("SOC", a["requirement_id"], list(a.get("evidence_ids") or [])) for a in items["soc"]]
    return out


def traceability(r: RunReader, items: dict) -> dict:
    evidence, auth = r.evidence(), r.authorization()
    per = {"UR": [], "DR": [], "SOC": []}
    for kind, iid, eids in _items_with_evidence(items):
        links = [{"evidence_id": e, **dict(zip(("valid", "reason"), _link_status(e, evidence, auth)))} for e in eids]
        valid = [x["evidence_id"] for x in links if x["valid"]]
        types = {evidence[e].get("evidence_type") for e in valid}
        per[kind].append({"item_id": iid, "links": links, "n_links": len(links), "n_valid": len(valid),
                          "strict": bool(links) and len(valid) == len(links), "lenient": bool(valid),
                          "researcher_inference_only": bool(valid) and types == {"researcher_inference"}})

    def summarise(rows):
        n = len(rows)
        nl, nv = sum(x["n_links"] for x in rows), sum(x["n_valid"] for x in rows)
        s, l_ = sum(x["strict"] for x in rows), sum(x["lenient"] for x in rows)
        return {"items": n,
                "strict": {"numerator": s, "denominator": n, "value": _rate(s, n)},
                "lenient": {"numerator": l_, "denominator": n, "value": _rate(l_, n)},
                "link_level": {"numerator": nv, "denominator": nl, "value": _rate(nv, nl)}}

    allrows = per["UR"] + per["DR"] + per["SOC"]
    unsupported = [f"{k}:{x['item_id']}" for k in per for x in per[k] if not x["lenient"]]
    rio = [f"{k}:{x['item_id']}" for k in per for x in per[k] if x["researcher_inference_only"]]
    invalid = sorted({f"{k}:{x['item_id']}->{li['evidence_id']} ({li['reason']})"
                      for k in per for x in per[k] for li in x["links"] if not li["valid"]})
    return {
        "evidence_traceability": {"definition": DEFINITIONS["evidence_traceability"], "scope": items["scope"],
                                  "overall": summarise(allrows), **{k: summarise(v) for k, v in per.items()},
                                  "invalid_links": invalid,
                                  "variant_choice": "pre-registration (strict / lenient / link-level)"},
        "unsupported_items": {"definition": DEFINITIONS["unsupported_items"], "numerator": len(unsupported),
                              "denominator": len(allrows), "value": _rate(len(unsupported), len(allrows)),
                              "items": unsupported, "human_verification": "required (08/03); not performed here"},
        "researcher_inference_only": {"definition": DEFINITIONS["researcher_inference_only"], "numerator": len(rio),
                                      "denominator": len(allrows), "value": _rate(len(rio), len(allrows)),
                                      "items": rio},
    }


def _authorised_supersessions(r: RunReader, gate: str) -> dict:
    """approved/<gate> marker version -> (authorised?, detail)."""
    decided = {(e.get("details") or {}).get("request_id"): e.get("decision") for e in r.events("human_decision")}
    out = {}
    for e in r.events("approval_superseded"):
        if e.get("gate_id") != gate:
            continue
        ref = e.get("corrected_output_ref") or ""
        try:
            ver = int(ref.rsplit("@v", 1)[1])
        except (IndexError, ValueError):
            continue
        d = e.get("details") or {}
        rid, reason = d.get("request_id"), str(d.get("reason") or "")
        if rid and rid in decided:
            out[ver] = (True, f"human decision {decided[rid]} on {rid}")
        elif not rid and reason.startswith("reconciliation"):
            out[ver] = (True, "engine reconciliation of a pre-0.3.0 run")
        else:
            out[ver] = (False, f"no recorded human decision for request {rid!r}")
    return out


def cross_stage_consistency(r: RunReader, items: dict) -> dict:
    rows = r.entries()
    violations, authorised = [], []
    if r.condition == "A":
        first = {k: next((e["row_id"] for e in rows if e["key"] == k), None)
                 for k in ("stage2/requirements", "stage3/soc")}
        for key, consumer in (("stage1/needs", "stage2/requirements"), ("stage2/requirements", "stage3/soc")):
            start = first[consumer]
            for e in rows:
                if e["key"] == key and start is not None and e["row_id"] > start:
                    violations.append({"kind": "rewrite_after_handoff", "key": key, "version": e["version"],
                                       "detail": f"{key} v{e['version']} written after {consumer} consumed it; "
                                                 "condition A has no authorisation channel"})
        mode = "handoff (condition A has no Stage Gates)"
    else:
        for gate, key in (("G1", "stage1/needs"), ("G2", "stage2/requirements")):
            approvals = [e for e in rows if e["key"] == f"approved/{gate}"]
            writes = [e for e in rows if e["key"] == key]
            sup = _authorised_supersessions(r, gate)
            for i, ap in enumerate(approvals):
                payload = r.get(ap["key"], ap["version"]) or {}
                if payload.get("superseded"):
                    ok, why = sup.get(ap["version"], (False, "no approval_superseded log event"))
                    (authorised if ok else violations).append(
                        {"kind": "supersession" if ok else "unauthorised_supersession", "gate": gate,
                         "version": ap["version"], "detail": why})
                    continue
                end = approvals[i + 1]["row_id"] if i + 1 < len(approvals) else float("inf")
                for w in writes:
                    if ap["row_id"] < w["row_id"] < end:
                        violations.append({"kind": "rewrite_while_approved", "gate": gate, "key": key,
                                           "version": w["version"],
                                           "detail": f"{key} v{w['version']} written while approved/{gate} "
                                                     f"v{ap['version']} was live"})
        mode = "gate approval (condition B)"
    ur_ids = {n["need_id"] for n in items["needs"]}
    dr_ids = {x["requirement_id"] for x in items["requirements"]}
    for x in items["requirements"]:
        bad = sorted(set(x.get("linked_need_ids") or []) - ur_ids)
        if bad:
            violations.append({"kind": "dangling_reference", "item": x["requirement_id"],
                               "detail": f"DR links URs outside the approved/handed-off set: {bad}"})
    bad_soc = sorted({a["requirement_id"] for a in items["soc"]} - dr_ids)
    if bad_soc:
        violations.append({"kind": "dangling_reference", "item": "SOC",
                           "detail": f"SOC assessments for DRs outside the set: {bad_soc}"})
    pri = items["prioritization"]
    if pri is not None and {row["requirement_id"] for row in pri["requirements"]} != dr_ids:
        violations.append({"kind": "set_mismatch", "item": "stage4",
                           "detail": "ranked DR set differs from the approved/handed-off DR set"})
    denied = [e for e in r.events("permission_violation")]
    n = len(ur_ids) + len(dr_ids)
    return {"definition": DEFINITIONS["cross_stage_consistency"], "mode": mode,
            "numerator": len(violations), "denominator": n, "value": _rate(len(violations), n),
            "violations": violations, "authorised_changes": authorised,
            "denied_write_or_read_attempts": len(denied)}


def _count(values) -> dict:
    out = {}
    for v in values:
        out[str(v)] = out.get(str(v), 0) + 1
    return dict(sorted(out.items()))


def abstention(r: RunReader) -> dict:
    runs = r.events("agent_run")
    calls = r.events("backend_call")
    env1 = r.get("stage1/needs") or {"needs": []}
    env3 = r.get("stage3/soc") or {"assessments": []}
    soc_null = [a["requirement_id"] for a in env3["assessments"]
                if a.get("status") == "abstain" or any((a.get("ratings") or {}).get(d) is None for d in SOC_DIMS)]
    return {"definition": DEFINITIONS["abstention"],
            "agent_run_status": _count(e.get("status") for e in runs),
            "agent_run_abstain": sum(1 for e in runs if e.get("status") == "abstain"),
            "agent_runs": len(runs),
            "backend_calls_without_output": sum(1 for e in calls if e.get("status") == "no_output"),
            "blocked_external_transfers": sum(1 for e in calls
                                              if str(e.get("error") or "").startswith("external transfer blocked")),
            "item_level_latest_outputs": {
                "ur_status": _count(n.get("status") for n in env1["needs"]),
                "soc_unrated_or_abstained": soc_null},
            "appropriateness": "not assessed (needs human annotation; 08/03 also asks for over-abstention)"}


def human_intervention(r: RunReader) -> dict:
    esc = r.events("escalate_to_human", "adjudication_requested")
    dec = r.events("human_decision")
    gates = r.events("gate_check")
    return {"definition": DEFINITIONS["human_intervention"],
            "escalations": len(esc), "escalations_by_gate": _count(e.get("gate_id") for e in esc),
            "human_decisions": len(dec), "human_decisions_by_type": _count(e.get("decision") for e in dec),
            "human_decisions_by_gate": _count(e.get("gate_id") for e in dec),
            "reviewer_roles": sorted({e.get("reviewer_role") for e in dec if e.get("reviewer_role")}),
            "human_inputs_recorded": len(r.events("human_input_recorded")),
            "preregistered_human_records": len(r.events("preregistered_human_record")),
            "gate_checks": len(gates), "gate_checks_by_decision": _count(e.get("status") for e in gates),
            "returns_to_domain_agent": len(r.events("return_to_domain_agent")),
            "gate_revalidations": len(r.events("gate_revalidation")),
            "note": "condition A: in-run escalation does not exist by design (08/04)" if r.condition == "A" else None}


def _ts(s):
    return datetime.fromisoformat(s)


def resources(r: RunReader) -> dict:
    log = r.log()
    out = {"definition": DEFINITIONS["resources"], "events": len(log), "status": r.status(), "phase": r.phase(),
           "completed": r.status() == "completed"}
    if not log:
        return dict(out, wall_clock_ms=None)
    ts = [_ts(e["ts"]) for e in log]
    calls = [e for e in log if e["event_type"] == "backend_call"]
    human_wait = agent_wait = 0.0
    open_h, open_a = None, {}
    for e, t in zip(log, ts):
        et = e["event_type"]
        if et in ("escalate_to_human", "adjudication_requested") and open_h is None:
            open_h = t
        elif et == "human_decision" and open_h is not None:
            human_wait += (t - open_h).total_seconds() * 1000
            open_h = None
        elif et == "agent_task_pending":
            open_a.setdefault(e.get("agent_id"), t)
        elif et == "backend_call" and e.get("agent_id") in open_a:
            agent_wait += (t - open_a.pop(e.get("agent_id"))).total_seconds() * 1000

    def tok(field):
        vals = [e.get(field) for e in calls]
        return sum(vals) if vals and all(isinstance(v, int) for v in vals) else None

    return dict(out, wall_clock_ms=(max(ts) - min(ts)).total_seconds() * 1000,
                backend_call_ms=sum(e.get("duration_ms") or 0 for e in calls), backend_calls=len(calls),
                human_wait_ms=human_wait, human_wait_open=open_h is not None,
                agent_wait_ms=agent_wait, agent_tasks_pending=len(r.events("agent_task_pending")),
                retried_backend_calls=sum(1 for e in calls if (e.get("retries") or 0) > 0),
                returns_to_domain_agent=len(r.events("return_to_domain_agent")),
                semantic_qc_retries=len(r.events("semantic_qc_retry")),
                tokens_in=tok("tokens_in"), tokens_out=tok("tokens_out"),
                tokens_note="OD-17: tokens are not available under the Claude Code subscription and are never "
                            "estimated")


def run_metrics(run_dir) -> dict:
    with RunReader(run_dir) as r:
        items = run_items(r)
        tr = traceability(r, items)
        return {"run": {"run_id": r.run_id, "run_dir": str(r.run_dir), "case_id": r.case_id,
                        "condition": r.condition, "status": r.status(), "phase": r.phase()},
                "counts": {"UR": len(items["needs"]), "DR": len(items["requirements"]), "SOC": len(items["soc"]),
                           "ranked": len((items["prioritization"] or {}).get("requirements") or []),
                           "final_order": (items["final_selection"] or {}).get("ordered_requirement_ids")},
                **tr,
                "cross_stage_consistency": cross_stage_consistency(r, items),
                "abstention": abstention(r),
                "human_intervention": human_intervention(r),
                "resources": resources(r)}


# ---------------------------------------------------------------- alignment
class AlignmentError(ValueError):
    pass


def load_alignment(path) -> dict:
    data = read_json(path)
    errs = validate_named("eval_alignment", data)
    if errs:
        raise AlignmentError(f"alignment file invalid: {errs[:10]}")
    return dict(data, kind="human_file", source=str(path), sha256=sha256_obj(data))


def identity_alignment(reason: str = "declared by the caller") -> dict:
    return {"kind": "identity_declared", "reason": reason,
            "statement": "IDENTITY ALIGNMENT DECLARED BY THE CALLER: items with the same ID in both runs are "
                         "treated as the same item. Valid only where IDs are known to denote the same item "
                         "(e.g. fixture runs); LLM runs generally do not satisfy this."}


def _pairs_for(alignment: dict, kind: str, left: RunReader, right: RunReader, left_ids, right_ids) -> dict:
    """{left_id: right_id or None} for every left item, validated against both runs."""
    if alignment["kind"] == "identity_declared":
        return {i: (i if i in right_ids else None) for i in left_ids}
    runs = alignment["runs"]
    missing = [r.run_id for r in (left, right) if r.run_id not in runs]
    if missing:
        raise AlignmentError(f"alignment {alignment.get('alignment_id')} does not cover run(s) {missing}")
    if alignment.get("case_id") != left.case_id:
        raise AlignmentError(f"alignment is for case {alignment.get('case_id')}, not {left.case_id}")
    mapping, seen_r = {}, set()
    for row in alignment[kind]:
        unknown = set(row) - set(runs)
        if unknown:
            raise AlignmentError(f"{kind} row names runs not listed in 'runs': {sorted(unknown)}")
        li, ri = row.get(left.run_id), row.get(right.run_id)
        if li is not None and li not in left_ids:
            raise AlignmentError(f"{kind}: {li} is not an item of run {left.run_id}")
        if ri is not None and ri not in right_ids:
            raise AlignmentError(f"{kind}: {ri} is not an item of run {right.run_id}")
        if li is None:
            continue
        if li in mapping or (ri is not None and ri in seen_r):
            raise AlignmentError(f"{kind}: alignment is not one-to-one ({li} <-> {ri})")
        mapping[li] = ri
        if ri is not None:
            seen_r.add(ri)
    return {i: mapping.get(i) for i in left_ids}


NOT_ALIGNED = {"status": "not_computable_without_alignment",
               "reason": "items of different runs are not aligned by ID; provide a human alignment file "
                         "(eval_alignment.schema.json) or explicitly declare identity alignment for fixture runs"}


def _topk_set(rows, field, k):
    return {row["requirement_id"] for row in rows if row[field] <= k}


def pair_metrics(left_dir, right_dir, alignment: dict | None, k: int | None) -> dict:
    """Cross-run metrics between two runs of one case. k is the pre-registered
    Top-k size (no default); None = Top-k not computed."""
    with RunReader(left_dir) as left, RunReader(right_dir) as right:
        li, ri = run_items(left), run_items(right)
        head = {"left": {"run_id": left.run_id, "condition": left.condition},
                "right": {"run_id": right.run_id, "condition": right.condition}}
        if left.case_id != right.case_id:
            raise AlignmentError(f"runs belong to different cases ({left.case_id} / {right.case_id})")
        if alignment is None:
            return dict(head, alignment=None, **{m: dict(NOT_ALIGNED) for m in
                                                 ("top_k_overlap", "rank_correlation", "classification_kappa",
                                                  "soc_icc")})
        ln = {n["need_id"]: n for n in li["needs"]}
        rn = {n["need_id"]: n for n in ri["needs"]}
        ld = {x["requirement_id"]: x for x in li["requirements"]}
        rd = {x["requirement_id"]: x for x in ri["requirements"]}
        ur_map = _pairs_for(alignment, "needs", left, right, list(ln), set(rn))
        dr_map = _pairs_for(alignment, "requirements", left, right, list(ld), set(rd))
        ainfo = {k_: alignment.get(k_) for k_ in ("kind", "alignment_id", "source", "sha256", "aligned_by",
                                                   "statement", "reason") if alignment.get(k_) is not None}
        ainfo.update(ur_aligned=sum(v is not None for v in ur_map.values()), ur_left=len(ln), ur_right=len(rn),
                     dr_aligned=sum(v is not None for v in dr_map.values()), dr_left=len(ld), dr_right=len(rd))
        if alignment["kind"] == "identity_declared" and "synthetic" not in (left.case_type(), right.case_type()):
            ainfo["warning"] = "identity alignment declared on a non-synthetic case"
        out = dict(head, alignment=ainfo)
        # rankings
        lp, rp = li["prioritization"], ri["prioritization"]
        if lp is None or rp is None:
            out["top_k_overlap"] = out["rank_correlation"] = {"status": "not_computable",
                                                              "reason": "a run has no (approved) prioritization"}
        else:
            lrows = {row["requirement_id"]: row for row in lp["requirements"]}
            rrows = {row["requirement_id"]: row for row in rp["requirements"]}
            corr, topk = {}, {}
            pairs = [(a, b) for a, b in dr_map.items() if b is not None and a in lrows and b in rrows]
            for f in RANK_FIELDS:
                x = [lrows[a][f] for a, _ in pairs]
                y = [rrows[b][f] for _, b in pairs]
                corr[f] = {"n": len(pairs), "pairs": [[a, b] for a, b in pairs],
                           "spearman_rho": stats.safe(stats.spearman_rho, x, y) if pairs else
                           {"value": None, "status": "undefined", "reason": "no aligned pairs"},
                           "kendall_tau_b": stats.safe(stats.kendall_tau_b, x, y) if pairs else
                           {"value": None, "status": "undefined", "reason": "no aligned pairs"}}
                if k is None:
                    topk[f] = {"status": "not_computed", "reason": "k not given (must be pre-registered; no default)"}
                    continue
                ta, tb = _topk_set(lp["requirements"], f, k), _topk_set(rp["requirements"], f, k)
                mapped = {dr_map.get(a) for a in ta} - {None}
                entry = {"k": k, "left_top_k": sorted(ta), "right_top_k": sorted(tb),
                         "left_top_k_mapped": sorted(mapped),
                         "left_unaligned_in_top_k": sorted(a for a in ta if dr_map.get(a) is None)}
                if k > min(len(lrows), len(rrows)):
                    entry.update(status="not_computable", value=None, reason=f"k={k} exceeds the number of ranked DRs")
                elif len(ta) != k or len(tb) != k:
                    entry.update(status="not_computable", value=None,
                                 reason="ties at the rank-k boundary: a top-k set does not hold exactly k DRs; "
                                        "tie handling is a pre-registration choice")
                else:
                    inter = len(mapped & tb)
                    entry.update(status="ok", numerator=inter, denominator=k, value=inter / k)
                topk[f] = entry
            lf, rf = li["final_selection"], ri["final_selection"]
            if lf and rf and sha256_obj({x: lf.get(x) for x in ("method", "decision_id")}) == \
                    sha256_obj({x: rf.get(x) for x in ("method", "decision_id")}):
                lo, ro = lf["ordered_requirement_ids"], rf["ordered_requirement_ids"]
                lpos = {d: i + 1 for i, d in enumerate(lo)}
                rpos = {d: i + 1 for i, d in enumerate(ro)}
                fp = [(a, b) for a, b in dr_map.items() if b is not None and a in lpos and b in rpos]
                x, y = [lpos[a] for a, _ in fp], [rpos[b] for _, b in fp]
                corr["final_order"] = {"n": len(fp), "method": lf.get("method"),
                                       "spearman_rho": stats.safe(stats.spearman_rho, x, y),
                                       "kendall_tau_b": stats.safe(stats.kendall_tau_b, x, y)}
                if k is None:
                    topk["final_order"] = {"status": "not_computed", "reason": "k not given (pre-registered; no default)"}
                elif k > min(len(lo), len(ro)):
                    topk["final_order"] = {"k": k, "status": "not_computable", "value": None,
                                           "reason": f"k={k} exceeds the length of a final order"}
                else:
                    mapped = {dr_map.get(a) for a in lo[:k]} - {None}
                    inter = len(mapped & set(ro[:k]))
                    topk["final_order"] = {"k": k, "status": "ok", "numerator": inter, "denominator": k,
                                           "value": inter / k, "left_top_k": lo[:k], "right_top_k": ro[:k]}
            else:
                why = {"status": "not_computable", "reason": "the runs do not share a final order under the same "
                                                             "method decision"}
                corr["final_order"], topk["final_order"] = dict(why), dict(why)
            out["top_k_overlap"] = {"definition": DEFINITIONS["top_k_overlap"], "by_ranking": topk}
            out["rank_correlation"] = {"definition": DEFINITIONS["rank_correlation"], "by_ranking": corr}
        # classification agreement (two layers)
        upairs = [(a, b) for a, b in ur_map.items() if b is not None]
        kap = {}
        for field in ("experience_level", "design_category"):
            a = [ln[x][field] for x, _ in upairs]
            b = [rn[y][field] for _, y in upairs]
            kap[field] = dict(n=len(upairs), **(stats.safe(stats.cohen_kappa, a, b) if upairs else
                                                {"value": None, "status": "undefined", "reason": "no aligned URs"}))
        out["classification_kappa"] = {"definition": DEFINITIONS["classification_kappa"], "by_layer": kap,
                                       "pairs": [[a, b] for a, b in upairs]}
        # SOC ratings ICC (raters = the two runs)
        ls = {a["requirement_id"]: a["ratings"] for a in li["soc"]}
        rs = {a["requirement_id"]: a["ratings"] for a in ri["soc"]}
        spairs = [(a, b) for a, b in dr_map.items() if b is not None and a in ls and b in rs]
        dropped = []

        def matrix(dims):
            m = []
            for a, b in spairs:
                for d in dims:
                    va, vb = ls[a].get(d), rs[b].get(d)
                    if va is None or vb is None:
                        dropped.append(f"{a}|{b}:{d}")
                        continue
                    m.append([va, vb])
            return m

        icc = {}
        for label, dims in [("pooled_three_dimensions", SOC_DIMS)] + [(d, (d,)) for d in SOC_DIMS]:
            m = matrix(dims)
            icc[label] = {"n_targets": len(m), "raters": 2,
                          "icc_2_1_absolute_agreement": stats.safe(stats.icc_2_1, m) if m else
                          {"value": None, "status": "undefined", "reason": "no rated aligned DRs"},
                          "icc_3_1_consistency": stats.safe(stats.icc_3_1, m) if m else
                          {"value": None, "status": "undefined", "reason": "no rated aligned DRs"}}
        out["soc_icc"] = {"definition": DEFINITIONS["soc_icc"], "by_scope": icc,
                          "dropped_unrated": sorted(set(dropped)),
                          "variant_choice": "pre-registration (ICC form; pooled vs per dimension)"}
        return out
