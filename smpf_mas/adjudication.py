"""G1 targeted human adjudication (engine 0.3.2).

05_Workflow_and_Stage_Gates/02 step 4–5: the approver may accept, request a
revision, explicitly not evaluate or pause; "保留原提議與裁決差異"; any change is
made by the ORIGINAL responsible agent and the run returns to the SAME gate.

A targeted revision keeps the context analysis and every undisputed UR as they
are. The person decides each disputed UR / conflict individually; only the need
structurer applies those decisions (task `revise_needs`, no replicates); the
quality checker then verifies, deterministically, that exactly the decisions were
applied and nothing else changed, and G1 is checked again.

Nothing here creates evidence, classifications or text: every value comes from
the stored run or from the person's adjudication.
"""
from __future__ import annotations

import re

from . import evidence as ev
from . import rules_v0107

LEVELS = ("visceral", "behavioral", "reflective")
CATEGORIES = ("form", "function", "use", "emotion")
NEED_ACTIONS = ("keep", "revise", "split", "exclude")
# 0.6.1 (RD-G1C-20261118, handbook v0.10.7 runs only): G1 局部修訂（方案 C）
#  - merge: the UR is integrated into another UR (merge_into); its evidence goes to that UR, its
#    candidates are re-pointed there; it is NOT recorded as an exclusion
#  - exclusion_kind on 'exclude': why the UR leaves the active set (scope / project constraint /
#    kept as context evidence); the UR, its evidence and its records stay stored
#  - candidates: the person's explicit updates of v0.10.7 candidate -> formal UR records
#  - add_conflicts on 'revise': a conflict the person identified, with its resolution
V0107_NEED_ACTIONS = NEED_ACTIONS + ("merge",)
EXCLUSION_KINDS = ("scope", "project_constraint", "context_evidence")
EXCLUSION_KIND_ZH = {"scope": "研究／設計範圍外", "project_constraint": "改列專案使用限制",
                     "context_evidence": "保留為情境證據"}
CANDIDATE_UPDATE_FIELDS = ("formal_need_ids", "disposition", "add_evidence_ids", "remove_evidence_ids")
CONFLICT_KINDS = ("evidence_contradiction", "interpretation_dispute", "source_disagreement", "other")
LIMIT_CODE = "UR_LIMIT_EXCEEDED"  # never waived; the G1 re-check after the revision decides it
# 0.7.1: the tier rule adds UR_LIMIT_REVIEW_REQUIRED (21-25); like UR_LIMIT_EXCEEDED it is never waived and is
# answered only after the other issues close (limit_review), so an adjudication payload need not cover it
LIMIT_CODES = (LIMIT_CODE, "UR_LIMIT_REVIEW_REQUIRED", "UR_LIMIT_PILOT_REVIEW_STALE")
# 0.11.3: SEMANTIC_QC_NOT_PERFORMED is not waivable and no payload can answer it. When the retry limit of the
# deterministic G1 check is reached the engine has deliberately not spent a semantic review on the returned output
# (0.4.9 P2a), so the gate request - and the adjudication request that copies its issues - lists it. A targeted
# adjudication always makes the need structurer produce a NEW output and G1 passes only on a completed full-scope
# semantic review of that output, so the issue is re-checked after the revision (like the limit codes). It is neither
# waived nor completed here.
QC_RECHECK_CODES = ("SEMANTIC_QC_NOT_PERFORMED",)
CONFLICT_RESOLUTIONS = ("real_conflict_keep_both", "context_dependent_difference", "participant_difference",
                        "insufficient_evidence", "not_a_conflict")
CHANGE_FIELDS = ("text", "experience_level", "design_category", "secondary_levels", "secondary_categories",
                 "remove_evidence_ids", "add_evidence_ids", "correct_note", "correct_details")
# correct_details (0.7.0, v0.10.7 runs, 'revise' only): the person's exact values for the UR's ur_details record
# (support_type / support_note / integration_note) when the earlier records are out of date after the decisions
DETAIL_FIELDS = ("support_type", "support_note", "integration_note", "sub_aspects")
# engine 0.9.1 (RD-SUBASPECT-20261119): 'sub_aspects' (structured parts with their own evidence and support type)
# and correct_details on each 'split' part, so a person can set the records of a UR created by a split


def _check_details(where: str, need_id, cd, ur_evidence: list, base_support) -> list[str]:
    """A person's exact ur_details values (correct_details) for one UR or split part."""
    if not isinstance(cd, dict) or not cd or set(cd) - set(DETAIL_FIELDS):
        return [f"{where}: correct_details must be an object with some of {DETAIL_FIELDS}"]
    errs = []
    if "support_type" in cd and cd["support_type"] not in rules_v0107.SUPPORT_TYPES:
        errs.append(f"{where}: correct_details.support_type must be one of {rules_v0107.SUPPORT_TYPES}")
    for k in ("support_note", "integration_note"):
        if k in cd and not (isinstance(cd[k], str) and cd[k].strip()):
            errs.append(f"{where}: correct_details.{k} must be a non-empty text")
    if "sub_aspects" in cd:
        if not need_id:
            errs.append(f"{where}: a split part with correct_details.sub_aspects needs its need_id")
        else:
            errs += [f"{where}: correct_details.{m}" for m in rules_v0107.subaspect_problems(
                need_id, cd["sub_aspects"], ur_evidence, cd.get("support_type") or base_support)]
    return errs


def details_equal(key: str, got, want) -> bool:
    """Whether a revised ur_details value is the person's decided value (sub_aspects compared as data)."""
    if key == "sub_aspects":
        def canon(x):
            return sorted((str(a.get("aspect_id")), str(a.get("text") or "").strip(), a.get("support_type"),
                           tuple(sorted(a.get("evidence_ids") or []))) for a in x or [] if isinstance(a, dict))
        return isinstance(got, list) and canon(got) == canon(want)
    return str(got or "").strip() == str(want).strip()
# correct_note (0.3.6): the person's description of what in the UR's ambiguity_note is out of date
# after their decisions; the need structurer rewrites only that, the note must then differ
COMPARED = ("text", "experience_level", "design_category", "secondary_levels", "secondary_categories", "evidence_ids")
UR_RX = re.compile(r"\bUR\d+\b")


class AdjudicationError(ValueError):
    pass


# ------------------------------------------------------------------ parsing helpers
def parse_conflict(text: str) -> tuple[str, frozenset]:
    """'[kind] subjects | E1,E2 | description' -> (kind, {E1, E2})."""
    m = re.match(r"\[(\w+)\]\s*(.*?)\s*\|\s*(.*?)\s*\|", text or "")
    if not m:
        return "", frozenset()
    return m.group(1), frozenset(x.strip() for x in m.group(3).split(",") if x.strip())


def conflict_object(text: str) -> dict:
    """Stored conflict string -> the structured form agents write (lossless for
    kind, subjects, evidence IDs and description)."""
    m = re.match(r"\[(\w+)\]\s*(.*?)\s*\|\s*(.*?)\s*\|\s*(.*)$", text or "", flags=re.S)
    if not m:
        return {"kind": "other", "description": text, "evidence_ids": [], "subjects": []}
    return {"kind": m.group(1), "description": m.group(4).strip(),
            "evidence_ids": [x.strip() for x in m.group(3).split(",") if x.strip()],
            "subjects": [x.strip() for x in m.group(2).split("+") if x.strip()]}


def subject_urs(subject: str) -> list[str]:
    return UR_RX.findall(subject or "")


def _norm(n: dict) -> dict:
    return {"text": (n.get("text") or "").strip(), "experience_level": n.get("experience_level"),
            "design_category": n.get("design_category"),
            "secondary_levels": sorted(n.get("secondary_levels") or []),
            "secondary_categories": sorted(n.get("secondary_categories") or []),
            "evidence_ids": sorted(set(n.get("evidence_ids") or []))}


def expected_after(base_need: dict, entry: dict) -> dict:
    """The UR the person decided on, starting from the agent's proposal."""
    exp = _norm(base_need)
    for f in ("text", "experience_level", "design_category"):
        if entry.get(f) is not None:
            exp[f] = entry[f].strip() if f == "text" else entry[f]
    for f in ("secondary_levels", "secondary_categories"):
        if entry.get(f) is not None:
            exp[f] = sorted(entry[f])
    ids = (set(exp["evidence_ids"]) - set(entry.get("remove_evidence_ids") or [])) | set(entry.get("add_evidence_ids") or [])
    exp["evidence_ids"] = sorted(ids)
    return exp


def merges_of(adjudication: dict) -> dict:
    """{merged UR: target UR} of the person's 'merge' decisions."""
    return {e["need_id"]: e.get("merge_into") for e in adjudication.get("needs") or [] if e.get("action") == "merge"}


def absorbed_evidence(base_env: dict, adjudication: dict) -> dict:
    """{target UR: evidence IDs of the URs merged into it} (both sides' evidence is kept)."""
    base = {n["need_id"]: n for n in base_env.get("needs", [])}
    out: dict = {}
    for m, t in merges_of(adjudication).items():
        out.setdefault(t, set()).update((base.get(m) or {}).get("evidence_ids") or [])
    return out


def expected_need(base_need: dict, entry: dict | None, absorbed: set | None = None) -> dict:
    """expected_after plus the evidence of URs merged into this one."""
    exp = expected_after(base_need, entry or {})
    if absorbed:
        exp["evidence_ids"] = sorted(set(exp["evidence_ids"]) | set(absorbed))
    return exp


def implied_candidate_updates(base_env: dict, adjudication: dict, explicit_ids=()) -> list[dict]:
    """A merge re-points the candidates of the merged UR to the target (disposition 'merged');
    explicit candidate updates of the person take precedence."""
    merges = merges_of(adjudication)
    out = []
    if not merges:
        return out
    for c in base_env.get("candidate_needs") or []:
        if not isinstance(c, dict) or c.get("candidate_id") in explicit_ids:
            continue
        targets = list(c.get("formal_need_ids") or [])
        if not set(targets) & set(merges):
            continue
        new = []
        for t in targets:
            t = merges.get(t, t)
            if t not in new:
                new.append(t)
        disp = c.get("disposition")
        if disp == "kept" or (disp == "split" and len(new) < 2):
            disp = "merged"
        src = sorted(set(targets) & set(merges))
        out.append({"candidate_id": c.get("candidate_id"), "formal_need_ids": new, "disposition": disp,
                    "reason": f"merge {', '.join(src)} -> {', '.join(merges[s] for s in src)} (human decision)",
                    "implied_by_merge": True})
    return out


def expected_candidate(base_cand: dict, update: dict) -> dict:
    exp = {"formal_need_ids": sorted(base_cand.get("formal_need_ids") or []),
           "disposition": base_cand.get("disposition"),
           "evidence_ids": sorted(set(base_cand.get("evidence_ids") or []))}
    if update.get("formal_need_ids") is not None:
        exp["formal_need_ids"] = sorted(update["formal_need_ids"])
    if update.get("disposition") is not None:
        exp["disposition"] = update["disposition"]
    ids = (set(exp["evidence_ids"]) - set(update.get("remove_evidence_ids") or [])) | set(update.get("add_evidence_ids") or [])
    exp["evidence_ids"] = sorted(ids)
    return exp


def conflict_text(subject: str, c: dict) -> str:
    """Stored form of a person-identified conflict (same format the engine stores for agents)."""
    return f"[{c['kind']}] {subject} | {','.join(c['evidence_ids'])} | {str(c['description']).strip()}"


def projection(base_env: dict, adjudication: dict, prior_excluded=(), ur_limit=rules_v0107.UR_LIMIT) -> dict:
    """How many URs stay active after the person's decisions (UR<=20, handbook v0.10.7 G1-04; ur_limit None under
    handbook v0.10.8: no limit, within_limit is then None). Deterministic count; the G1 re-check decides."""
    decided = {e["need_id"]: e for e in adjudication.get("needs") or []}
    before = [n["need_id"] for n in base_env.get("needs", []) if n["need_id"] not in set(prior_excluded)]
    after, excluded, merged, split = [], [], {}, {}
    for nid in before:
        e = decided.get(nid)
        act = e["action"] if e else "unchanged"
        if act == "exclude":
            excluded.append({"need_id": nid, "kind": e.get("exclusion_kind") or "scope"})
        elif act == "merge":
            merged[nid] = e.get("merge_into")
        elif act == "split":
            parts = [p.get("need_id") or f"{nid}#part{k}" for k, p in enumerate(e.get("split_into") or [], 1)]
            split[nid] = parts
            after += parts
        else:
            after.append(nid)
    return {"before": len(before), "after": len(after), "limit": ur_limit,
            "within_limit": None if ur_limit is None else len(after) <= ur_limit, "active_after": after,
            "excluded": excluded, "merged": merged, "split": split}


# ------------------------------------------------------------------ validation
def merge_payloads(payloads: list[dict]) -> dict:
    """Combine partial adjudications in the order they were recorded; a later
    decision on the same UR / issue replaces the earlier one (both stay in the
    decision log)."""
    out = {"needs": {}, "conflicts": {}, "other_issues": {}, "advisory_responses": {}}
    cands: dict = {}
    for p in payloads:
        for e in p.get("needs") or []:
            out["needs"][e.get("need_id")] = e
        for k in ("conflicts", "other_issues", "advisory_responses"):
            for e in p.get(k) or []:
                out[k][e.get("issue_id")] = e
        for c in p.get("candidates") or []:  # 0.6.1 (v0.10.7 runs); implied entries are recomputed
            if isinstance(c, dict) and not c.get("implied_by_merge"):
                cands[c.get("candidate_id")] = c
    merged = {k: list(v.values()) for k, v in out.items()}
    if cands:
        merged["candidates"] = list(cands.values())
    return merged


def uncovered(request: dict, payload: dict) -> list[dict]:
    """Open issues of the request that no human decision in payload answers yet."""
    decided = {e.get("need_id") for e in payload.get("needs") or []}
    covered = {c.get("issue_id") for c in (payload.get("conflicts") or []) + (payload.get("other_issues") or [])}
    out = []
    for i in request["issues"]:
        if i["resolution"] != "open" or i["issue_id"] in covered:
            continue
        if i["code"] in LIMIT_CODES:  # 0.6.1: answered by the per-UR decisions; never waived, re-checked at G1
            continue
        if i["code"] in QC_RECHECK_CODES:  # 0.11.3: the revised output gets its own semantic review before G1 can pass
            continue
        urs = subject_urs(i["subject"])
        if urs and set(urs) <= decided:
            continue
        out.append(i)
    return out


def validate(payload: dict, base_env: dict, request: dict, evidence: dict, authorization: dict,
             require_coverage: bool = True, v0107: bool = False) -> dict:
    """Checks a g1_adjudication payload against the agent proposal it answers and
    the open issues of the adjudication request. Returns the normalised record
    (with the original conflict text kept for matching); raises on any problem.
    v0107 (0.6.1): also 'merge', exclusion_kind, candidate updates and add_conflicts."""
    if not isinstance(payload, dict):
        raise AdjudicationError("g1_adjudication must be an object")
    keys = {"needs", "conflicts", "other_issues", "advisory_responses"} | ({"candidates"} if v0107 else set())
    unknown = set(payload) - keys
    if unknown:
        raise AdjudicationError(f"unknown g1_adjudication keys {sorted(unknown)}")
    actions = V0107_NEED_ACTIONS if v0107 else NEED_ACTIONS
    base = {n["need_id"]: n for n in base_env.get("needs", [])}
    base_support = {d.get("need_id"): d.get("support_type") for d in base_env.get("ur_details") or []
                    if isinstance(d, dict)}
    issues = {i["issue_id"]: i for i in request["issues"]}
    errs: list[str] = []
    needs, seen = [], set()
    used_ids = set(base)
    for e in payload.get("needs") or []:
        nid, act = e.get("need_id"), e.get("action")
        where = f"needs[{nid}]"
        if nid not in base:
            errs.append(f"{where}: {nid} is not a UR of the proposal under review")
            continue
        if nid in seen:
            errs.append(f"{where}: decided twice")
        seen.add(nid)
        if act not in actions:
            errs.append(f"{where}: action must be one of {actions}")
            continue
        if not (e.get("rationale") or "").strip():
            errs.append(f"{where}: rationale is required")
        # clearing secondary tags ([]) is a change; empty evidence add/remove lists are not
        changes = [f for f in CHANGE_FIELDS if f in e and e[f] is not None
                   and not (f.endswith("_evidence_ids") and not e[f])]
        if v0107 and e.get("add_conflicts"):
            changes.append("add_conflicts")
        if act in ("keep", "exclude", "merge") and (changes or e.get("split_into")):
            errs.append(f"{where}: '{act}' takes no change fields (got {changes or ['split_into']})")
        if e.get("exclusion_kind") is not None and (not v0107 or act != "exclude"
                                                     or e["exclusion_kind"] not in EXCLUSION_KINDS):
            errs.append(f"{where}: exclusion_kind belongs to an 'exclude' decision of a handbook v0.10.7 run and "
                        f"must be one of {EXCLUSION_KINDS}")
        if (e.get("merge_into") is not None) != (act == "merge"):
            errs.append(f"{where}: merge_into goes with action 'merge' (and 'merge' needs merge_into)")
        elif act == "merge" and (e["merge_into"] not in base or e["merge_into"] == nid):
            errs.append(f"{where}: merge_into {e['merge_into']!r} must be another UR of the proposal")
        if e.get("add_conflicts") is not None and (act != "revise" or not v0107):
            errs.append(f"{where}: add_conflicts belongs to a 'revise' decision of a handbook v0.10.7 run")
        if e.get("correct_details") is not None:
            cd = e["correct_details"]
            if act != "revise" or not v0107:
                errs.append(f"{where}: correct_details belongs to a 'revise' decision of a handbook v0.10.7 run")
            else:
                errs += _check_details(where, nid, cd, expected_after(base[nid], e)["evidence_ids"],
                                       base_support.get(nid))
        if act == "revise":
            if not changes:
                errs.append(f"{where}: 'revise' needs at least one of {CHANGE_FIELDS}")
            errs += _check_fields(where, e, evidence, authorization)
            cur = set(base[nid].get("evidence_ids") or [])
            bad = set(e.get("remove_evidence_ids") or []) - cur
            if bad:
                errs.append(f"{where}: cannot remove {sorted(bad)}, not cited by {nid}")
            if not expected_after(base[nid], e)["evidence_ids"]:
                errs.append(f"{where}: a UR needs at least one evidence ID")
        if act == "split":
            parts = e.get("split_into") or []
            if len(parts) < 2:
                errs.append(f"{where}: 'split' needs split_into with at least two parts")
            cur = set(base[nid].get("evidence_ids") or [])
            for k, p in enumerate(parts, 1):
                pw = f"{where}.split_into[{k}]"
                if not (p.get("text") or "").strip():
                    errs.append(f"{pw}: text is required")
                ids = set(p.get("evidence_ids") or [])
                if not ids:
                    errs.append(f"{pw}: evidence_ids required")
                if ids - cur:
                    errs.append(f"{pw}: evidence {sorted(ids - cur)} is not cited by {nid}; a split only divides "
                                "the original evidence")
                if p.get("experience_level") is None or p.get("design_category") is None:
                    errs.append(f"{pw}: experience_level and design_category are required")
                errs += _check_fields(pw, p, evidence, authorization)
                if p.get("correct_details") is not None:  # engine 0.9.1: the person sets the part's records
                    if not v0107:
                        errs.append(f"{pw}: correct_details belongs to a handbook v0.10.7 run")
                    else:
                        errs += _check_details(pw, p.get("need_id"), p["correct_details"],
                                               sorted(ids), base_support.get(nid))
                pid = p.get("need_id")
                if pid is not None:
                    if pid in used_ids and pid != nid:
                        errs.append(f"{pw}: need_id {pid} already used")
                    used_ids.add(pid)
        needs.append({k: v for k, v in e.items() if v is not None})
    candidates = []
    if v0107:
        errs += _validate_v0107(needs, payload, base_env, evidence, authorization, candidates)
    conflicts = []
    for c in payload.get("conflicts") or []:
        iid = c.get("issue_id")
        i = issues.get(iid)
        if i is None or i["code"] != "AGENT_REPORTED_CONFLICT":
            errs.append(f"conflicts[{iid}]: not a reported conflict of this request")
            continue
        if c.get("resolution") not in CONFLICT_RESOLUTIONS:
            errs.append(f"conflicts[{iid}]: resolution must be one of {CONFLICT_RESOLUTIONS}")
        if not (c.get("rationale") or "").strip():
            errs.append(f"conflicts[{iid}]: rationale is required")
        conflicts.append(dict(c, conflict_text=i["message"], reported_by=i["subject"]))
    others = []
    for o in payload.get("other_issues") or []:
        iid = o.get("issue_id")
        i = issues.get(iid)
        if i is None:
            errs.append(f"other_issues[{iid}]: not an issue of this request")
            continue
        if o.get("response") != "accept" or not i["waivable"]:
            errs.append(f"other_issues[{iid}]: only 'accept' of a waivable issue is possible here; "
                        "use a full request_revision for anything else")
        if not (o.get("rationale") or "").strip():
            errs.append(f"other_issues[{iid}]: rationale is required")
        others.append(dict(o, code=i["code"], subject=i["subject"]))
    for a in payload.get("advisory_responses") or []:
        if a.get("issue_id") not in issues or a.get("response") not in ("agree", "disagree", "noted"):
            errs.append(f"advisory_responses[{a.get('issue_id')}]: unknown issue or response not agree/disagree/noted")
    # coverage: every open issue needs an explicit human answer (not for a partial record)
    missing = [f"{i['code']} @ {i['subject']} ({i['issue_id']})" for i in uncovered(request, payload)] \
        if require_coverage else []
    if missing:
        errs.append("no human decision for: " + "; ".join(missing))
    if errs:
        raise AdjudicationError("; ".join(errs))
    out = {"needs": needs, "conflicts": conflicts, "other_issues": others,
           "advisory_responses": list(payload.get("advisory_responses") or [])}
    if v0107:
        out["candidates"] = candidates
        out["added_conflicts"] = [dict(c, conflict_text=conflict_text(e["need_id"], c), reported_by="human",
                                       need_id=e["need_id"])
                                  for e in needs for c in e.get("add_conflicts") or []]
    return out


def _validate_v0107(needs: list, payload: dict, base_env: dict, evidence: dict, authorization: dict,
                    candidates: list) -> list[str]:
    """0.6.1: merges, add_conflicts and candidate updates (fills `candidates`: explicit + implied)."""
    errs: list[str] = []
    base = {n["need_id"]: n for n in base_env.get("needs", [])}
    by_need = {e["need_id"]: e for e in needs}
    record = {"needs": needs}
    merges = merges_of(record)
    for m, t in merges.items():
        te = by_need.get(t)
        if t in merges:
            errs.append(f"needs[{m}]: merge target {t} is itself merged; name the final UR")
        elif te is None or te.get("action") != "revise" or not (te.get("text") or "").strip():
            errs.append(f"needs[{m}]: merging into {t} needs a 'revise' decision on {t} with the merged text "
                        "(both URs' evidence is kept)")
    absorbed = absorbed_evidence(base_env, record)
    for e in needs:
        for k, c in enumerate(e.get("add_conflicts") or [], 1):
            w = f"needs[{e['need_id']}].add_conflicts[{k}]"
            if not isinstance(c, dict):
                errs.append(f"{w}: must be an object")
                continue
            ids = [x for x in c.get("evidence_ids") or [] if isinstance(x, str)]
            have = set(expected_need(base[e["need_id"]], e, absorbed.get(e["need_id"]))["evidence_ids"])
            if c.get("kind") not in CONFLICT_KINDS:
                errs.append(f"{w}: kind must be one of {CONFLICT_KINDS}")
            if not ids or set(ids) - have:
                errs.append(f"{w}: evidence_ids must be evidence of {e['need_id']} after the decision "
                            f"(not: {sorted(set(ids) - have) or 'none given'})")
            if c.get("kind") == "evidence_contradiction" and len(set(ids)) < 2:
                errs.append(f"{w}: an evidence_contradiction cites at least two evidence IDs")
            for f in ("description", "rationale"):
                if not str(c.get(f) or "").strip():
                    errs.append(f"{w}: {f} is required")
            if c.get("resolution") not in CONFLICT_RESOLUTIONS:
                errs.append(f"{w}: resolution must be one of {CONFLICT_RESOLUTIONS}")
    cands = {c.get("candidate_id"): c for c in base_env.get("candidate_needs") or [] if isinstance(c, dict)}
    split_ids = {p.get("need_id") for e in needs if e.get("action") == "split" for p in e.get("split_into") or []}
    remaining = (set(base) - set(merges)) | (split_ids - {None})
    seen = set()
    explicit = payload.get("candidates") or []
    for c in explicit:
        cid = c.get("candidate_id") if isinstance(c, dict) else None
        w = f"candidates[{cid}]"
        if cid not in cands:
            errs.append(f"{w}: not a candidate of the proposal under review")
            continue
        if cid in seen:
            errs.append(f"{w}: decided twice")
        seen.add(cid)
        unknown = set(c) - {"candidate_id", "reason", *CANDIDATE_UPDATE_FIELDS}
        if unknown:
            errs.append(f"{w}: unknown fields {sorted(unknown)}")
        if not str(c.get("reason") or "").strip():
            errs.append(f"{w}: reason is required")
        if not [f for f in CANDIDATE_UPDATE_FIELDS if c.get(f)] and c.get("formal_need_ids") != []:
            errs.append(f"{w}: no change given ({CANDIDATE_UPDATE_FIELDS})")
        exp = expected_candidate(cands[cid], c)
        if exp["disposition"] not in rules_v0107.CANDIDATE_DISPOSITIONS:
            errs.append(f"{w}: disposition must be one of {rules_v0107.CANDIDATE_DISPOSITIONS}")
        bad = [t for t in exp["formal_need_ids"] if t not in remaining]
        if bad:
            errs.append(f"{w}: formal_need_ids {bad} are not URs that remain after the decisions")
        if exp["disposition"] == "not_carried" and exp["formal_need_ids"]:
            errs.append(f"{w}: not_carried takes formal_need_ids []")
        if exp["disposition"] in ("kept", "merged", "split") and not exp["formal_need_ids"]:
            errs.append(f"{w}: {exp['disposition']} needs formal_need_ids")
        if exp["disposition"] == "split" and len(exp["formal_need_ids"]) < 2:
            errs.append(f"{w}: split needs at least two formal URs")
        gone = set(c.get("remove_evidence_ids") or []) - set(cands[cid].get("evidence_ids") or [])
        if gone:
            errs.append(f"{w}: cannot remove {sorted(gone)}, not evidence of {cid}")
        if not exp["evidence_ids"]:
            errs.append(f"{w}: a candidate keeps at least one evidence ID")
        errs += _check_fields(w, {"add_evidence_ids": c.get("add_evidence_ids")}, evidence, authorization)
        candidates.append({k: v for k, v in c.items() if v is not None})
    candidates += implied_candidate_updates(base_env, record, explicit_ids=seen)
    return errs


# ------------------------------------------------------------------ transmission safety (engine 0.9.2)
def agent_human_view(decided: dict, v0107: bool | None = None) -> dict:
    """The part of a recorded adjudication the need structurer receives (`human_adjudication` of revise_needs)."""
    out = {"needs": decided["needs"],
           "conflicts": [{k: c[k] for k in ("conflict_text", "resolution", "rationale")}
                         for c in decided["conflicts"]]}
    if v0107 or (v0107 is None and "candidates" in decided):
        out["candidates"] = decided.get("candidates") or []
    return out


def revision_inputs(base: dict, decided: dict, usable: list, rules: dict | None, v0107: bool) -> dict:
    """Task inputs of the G1 targeted revision (revise_needs). The one builder used by the agent run and by the
    transmission-safety check, so that the check sees exactly what the transfer guard will see."""
    from .views import slim_evidence
    cited = {e for d in decided["needs"] for e in (d.get("add_evidence_ids") or [])}
    base_by_id = {n["need_id"]: n for n in base["needs"]}
    for d in decided["needs"]:
        cited |= set(base_by_id[d["need_id"]].get("evidence_ids") or [])
    cands = {c.get("candidate_id"): c for c in base.get("candidate_needs") or [] if isinstance(c, dict)}
    for u in decided.get("candidates") or []:  # 0.6.1: evidence of the candidates the person updated
        cited |= set((cands.get(u.get("candidate_id")) or {}).get("evidence_ids") or [])
        cited |= set(u.get("add_evidence_ids") or [])
    prev = {k: base.get(k) for k in ("needs", "dedup_review", "uncertainties")}
    prev["conflicts"] = [conflict_object(c) for c in base.get("conflicts") or []]
    human = agent_human_view(decided, v0107)
    if v0107:  # 0.6.1 fix: the v0.10.7 records must reach the agent to be kept
        prev.update({k: base.get(k) for k in rules_v0107.V0107_STAGE1_KEYS + ("evidence_audit", "evidence_links")
                     if k in base})  # 0.17.0: + R3 evidence roles (only an R3 run has them)
    return {"previous_output": prev, "human_adjudication": human,
            "evidence": [slim_evidence(e) for e in usable if e["evidence_id"] in cited],
            "classification_rules": (rules or {}).get("stage1", {})}


def pii_locations(obj, path: str = "$") -> list[dict]:
    """Where the transfer guard's identifier patterns match inside a JSON-like tree."""
    out = []
    if isinstance(obj, str):
        for name in ev.pii_flags(obj):
            m = ev.PII_PATTERNS[name].search(obj)
            out.append({"path": path, "pattern": name, "match": m.group(0),
                        "excerpt": obj[max(0, m.start() - 24):m.end() + 12]})
    elif isinstance(obj, dict):
        for k, v in obj.items():
            out += pii_locations(v, f"{path}.{k}")
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            out += pii_locations(v, f"{path}[{i}]")
    return out


TRANSFER_HINT = ("refer to a QC finding by its code and subject, for example SEMANTIC_QC_SOLUTION_AS_NEED@UR13; "
                 "the issue_id values belong in advisory_responses / conflicts[].issue_id, which are not sent to the agent")


def transfer_check(decided: dict, base_env: dict, evidence_items: list, authorization: dict,
                   rules: dict | None = None, v0107: bool = False) -> dict:
    """Engine 0.9.2: would the transfer guard let the revision task for this adjudication go to the need structurer?
    Builds the same inputs the agent run builds and applies the guard's own check (never a weaker copy)."""
    from .agents.backends import transfer_problems
    from .g2_targeted import review_safe_tree
    def usable_item(it):  # an incomplete record (no status / consent fields) is never sent
        try:
            return ev.usable_for_analysis(it, authorization)[0]
        except (KeyError, TypeError):
            return False

    usable = [it for it in evidence_items if usable_item(it)]
    inputs = review_safe_tree(revision_inputs(base_env, decided, usable, rules, v0107))
    problems = transfer_problems(inputs, evidence_items, authorization)
    locs = pii_locations(inputs["human_adjudication"], "$.human_adjudication")         + pii_locations(inputs["previous_output"], "$.previous_output")
    return {"ok": not problems, "problems": problems, "locations": locs,
            "hint": TRANSFER_HINT if any("identifiers" in p for p in problems) else None}


def _check_fields(where, e, evidence, authorization) -> list[str]:
    errs = []
    if e.get("experience_level") is not None and e["experience_level"] not in LEVELS:
        errs.append(f"{where}: experience_level must be one of {LEVELS}")
    if e.get("design_category") is not None and e["design_category"] not in CATEGORIES:
        errs.append(f"{where}: design_category must be one of {CATEGORIES}")
    for f, allowed, prim in (("secondary_levels", LEVELS, "experience_level"),
                             ("secondary_categories", CATEGORIES, "design_category")):
        vals = e.get(f)
        if vals is None:
            continue
        if not isinstance(vals, list) or any(v not in allowed for v in vals):
            errs.append(f"{where}: {f} must be a list of {allowed}")
        elif e.get(prim) in vals:
            errs.append(f"{where}: {f} repeats the primary {e.get(prim)}")
    if e.get("text") is not None and not str(e["text"]).strip():
        errs.append(f"{where}: text may not be empty")
    if e.get("correct_note") is not None and not str(e["correct_note"]).strip():
        errs.append(f"{where}: correct_note must say what in the note is out of date")
    for eid in e.get("add_evidence_ids") or []:
        item = evidence.get(eid)
        if item is None:
            errs.append(f"{where}: {eid} does not exist in the case evidence")
            continue
        ok, why = ev.usable_for_analysis(item, authorization)
        if not ok:
            errs.append(f"{where}: {eid} is not usable ({why})")
        elif not ev.is_primary_user_evidence(item):
            errs.append(f"{where}: {eid} is researcher inference, not user evidence")
    return errs


# ------------------------------------------------------------------ fidelity
def check_fidelity(base_env: dict, revised_env: dict, adjudication: dict) -> list[tuple[str, str, str]]:
    """(code, subject, message) for every place where the revised output does not
    equal 'agent proposal + the person's decisions'. Deterministic."""
    base = {n["need_id"]: n for n in base_env.get("needs", [])}
    rev = {n["need_id"]: n for n in revised_env.get("needs", [])}
    decided = {e["need_id"]: e for e in adjudication.get("needs", [])}
    absorbed = absorbed_evidence(base_env, adjudication)  # 0.6.1: evidence of URs merged into a target
    kept = {parse_conflict(c) for c in revised_env.get("conflicts") or []}
    out, accounted = [], set()
    for nid, b in base.items():
        e = decided.get(nid)
        if e is not None and e["action"] == "merge":
            if nid in rev:
                out.append(("ADJUDICATION_NOT_APPLIED", nid, f"{nid} is still present; the decision was to merge it "
                            f"into {e.get('merge_into')}"))
                accounted.add(nid)
            continue
        if e is None or e["action"] in ("keep", "exclude"):
            code = "UNADJUDICATED_UR_CHANGED" if e is None else "ADJUDICATION_NOT_APPLIED"
            if nid not in rev:
                out.append(("UNADJUDICATED_UR_REMOVED" if e is None else code, nid,
                            f"{nid} is missing from the revision; it was to be kept unchanged"))
                continue
            accounted.add(nid)
            diff = [f for f in COMPARED if _norm(rev[nid])[f] != _norm(b)[f]]
            if e is None and rev[nid].get("status") != b.get("status"):
                diff.append("status")
            if diff:
                out.append((code, nid, f"{nid} changed {diff} although "
                            + ("no human decision covered it" if e is None else f"the decision was '{e['action']}'")))
        elif e["action"] == "revise":
            if nid not in rev:
                out.append(("ADJUDICATION_NOT_APPLIED", nid, f"{nid} is missing; the decision was to revise it"))
                continue
            accounted.add(nid)
            exp, got = expected_need(b, e, absorbed.get(nid)), _norm(rev[nid])
            diff = [f for f in COMPARED if got[f] != exp[f]]
            if diff:
                out.append(("ADJUDICATION_NOT_APPLIED", nid, f"{nid} differs from the human decision in {diff}"))
            for c in e.get("add_conflicts") or []:
                if (c["kind"], frozenset(c["evidence_ids"])) not in kept:
                    out.append(("ADJUDICATION_NOT_APPLIED", nid, f"the conflict the person added for {nid} "
                                f"([{c['kind']}] {','.join(c['evidence_ids'])}) is not listed in conflicts"))
            if e.get("correct_note") and (rev[nid].get("ambiguity_note") or "").strip() == \
                    (b.get("ambiguity_note") or "").strip():
                out.append(("ADJUDICATION_NOT_APPLIED", nid, f"{nid} ambiguity_note was to be corrected "
                            f"({e['correct_note'][:80]}) but is unchanged"))
            if e.get("correct_details"):  # 0.7.0: the person's exact ur_details values
                det = next((d for d in revised_env.get("ur_details") or [] if d.get("need_id") == nid), None)
                for k, v in e["correct_details"].items():
                    if det is None or not details_equal(k, det.get(k), v):
                        out.append(("ADJUDICATION_NOT_APPLIED", nid, f"{nid} ur_details.{k} differs from the value "
                                    "the person decided"))
        elif e["action"] == "split":
            for k, p in enumerate(e.get("split_into") or [], 1):
                exp = _norm(p)
                hit = [rid for rid, r in rev.items() if rid not in accounted and
                       _norm(r)["text"] == exp["text"] and _norm(r)["evidence_ids"] == exp["evidence_ids"]
                       and r.get("experience_level") == p["experience_level"]
                       and r.get("design_category") == p["design_category"]
                       and _norm(r)["secondary_levels"] == exp["secondary_levels"]
                       and _norm(r)["secondary_categories"] == exp["secondary_categories"]
                       and (p.get("need_id") is None or rid == p["need_id"])]
                if not hit:
                    out.append(("ADJUDICATION_NOT_APPLIED", nid, f"{nid} split part {k} ('{exp['text'][:40]}') "
                                "not found with the decided text, evidence and classification"))
                else:
                    accounted.add(hit[0])
                    if p.get("correct_details"):  # engine 0.9.1: the part's records the person decided
                        det = next((d for d in revised_env.get("ur_details") or [] if d.get("need_id") == hit[0]),
                                   None)
                        for dk, v in p["correct_details"].items():
                            if det is None or not details_equal(dk, det.get(dk), v):
                                out.append(("ADJUDICATION_NOT_APPLIED", hit[0], f"{hit[0]} ur_details.{dk} differs "
                                            "from the value the person decided for this split part"))
            if nid in rev and nid not in accounted:
                out.append(("ADJUDICATION_NOT_APPLIED", nid, f"{nid} still present after the decision to split it"))
                accounted.add(nid)
    for rid in rev:
        if rid not in accounted:
            out.append(("UNADJUDICATED_UR_ADDED", rid, f"{rid} is new and was not created by a human decision"))
    for c in base_env.get("conflicts") or []:
        if parse_conflict(c) not in kept:
            out.append(("CONFLICT_DROPPED", "conflicts", f"reported conflict no longer listed (must be copied): {c[:160]}"))
    return out


def check_candidates(base_env: dict, revised_env: dict, adjudication: dict) -> list[str]:
    """0.6.1 (v0.10.7 runs): every candidate the person updated (or a merge re-pointed) has exactly
    the decided formal URs, disposition and evidence in the revised output."""
    base = {c.get("candidate_id"): c for c in base_env.get("candidate_needs") or [] if isinstance(c, dict)}
    rev = {c.get("candidate_id"): c for c in revised_env.get("candidate_needs") or [] if isinstance(c, dict)}
    out = []
    for u in adjudication.get("candidates") or []:
        cid = u.get("candidate_id")
        if cid not in base:
            continue
        if cid not in rev:
            out.append(f"candidate {cid} is missing from the revision")
            continue
        exp = expected_candidate(base[cid], u)
        got = {"formal_need_ids": sorted(rev[cid].get("formal_need_ids") or []),
               "disposition": rev[cid].get("disposition"),
               "evidence_ids": sorted(set(rev[cid].get("evidence_ids") or []))}
        diff = [f for f in exp if exp[f] != got[f]]
        if diff:
            out.append(f"candidate {cid} differs from the human decision in {diff}")
    return out


def conflict_resolution(conflict_text: str, adjudication: dict):
    """The person's resolution of a reported conflict (matched by kind and
    evidence set, so a reworded but identical conflict is still recognised)."""
    kind, ids = parse_conflict(conflict_text)
    for c in adjudication.get("conflicts") or []:
        if c.get("conflict_text") == conflict_text:
            return c
        k2, ids2 = parse_conflict(c.get("conflict_text", ""))
        if kind and k2 == kind and ids and ids2 == ids:
            return c
    return None


def revision_notes(adjudication: dict) -> list[str]:
    """Readable summary for the packet's revision_notes (structured data goes in inputs)."""
    lines = []
    for e in adjudication.get("needs", []):
        detail = {k: v for k, v in e.items() if k not in ("need_id", "action", "rationale")}
        lines.append(f"human decision {e['need_id']}: {e['action']} {detail if detail else ''} — {e['rationale']}".strip())
    for c in adjudication.get("conflicts", []):
        lines.append(f"human conflict resolution ({c['resolution']}): {c['conflict_text'][:160]} — {c['rationale']}")
    for c in adjudication.get("candidates") or []:  # 0.6.1 (v0.10.7 runs)
        detail = {k: v for k, v in c.items() if k not in ("candidate_id", "reason", "implied_by_merge")}
        lines.append(f"human candidate record {c['candidate_id']}: {detail} — {c.get('reason', '')}")
    return lines


# ------------------------------------------------------------------ pre-check (0.6.1, G1 修訂前預檢)
def precheck(payload: dict, base_env: dict, request: dict, evidence: dict, authorization: dict,
             earlier: dict | None = None, prior_excluded=(), v0107: bool = False,
             ur_limit=rules_v0107.UR_LIMIT, subaspect_extra=()) -> dict:
    """Read-only preview of a draft g1_adjudication: validation errors, issues no decision answers
    yet, the projected UR list and count, candidate-record changes and the deterministic v0.10.7
    G1 findings the revised set would raise. Writes nothing and calls no model; the agent still
    applies the decisions and the gate (incl. semantic QC) still checks the result."""
    draft = payload.get("g1_adjudication", payload) if isinstance(payload, dict) else {}
    merged = merge_payloads([earlier or {}, draft]) if earlier else draft
    out = {"valid": True, "errors": [], "uncovered": [], "projection": None, "preview": [],
           "candidate_changes": [], "added_conflicts": [], "g1_findings_preview": []}
    try:
        record = validate(merged, base_env, request, evidence, authorization, require_coverage=False, v0107=v0107)
    except AdjudicationError as exc:
        out["valid"] = False
        out["errors"] = str(exc).split("; ")
        return out
    out["uncovered"] = [f"{i['code']} @ {i['subject']} ({i['issue_id']})" for i in uncovered(request, merged)]
    if out["uncovered"]:
        out["valid"] = False
    # engine 0.9.2: the same transfer guard the revision task will meet (identifiers, authorization, evidence)
    out["transfer_check"] = transfer_check(record, base_env, list(evidence.values()), authorization, v0107=v0107)
    if not out["transfer_check"]["ok"]:
        out["valid"] = False
        out["errors"] += [f"transmission safety: {p}" for p in out["transfer_check"]["problems"]]
    out["projection"] = projection(base_env, record, prior_excluded, ur_limit=ur_limit)
    decided = {e["need_id"]: e for e in record["needs"]}
    absorbed = absorbed_evidence(base_env, record)
    projected = []
    for n in base_env.get("needs", []):
        nid = n["need_id"]
        e = decided.get(nid)
        act = e["action"] if e else "unchanged"
        row = {"need_id": nid, "action": act, "before": {"text": n.get("text"),
                                                         "classification": _classification(n)}}
        if act == "merge":
            row["merge_into"] = e["merge_into"]
        elif act == "split":
            row["parts"] = [{"need_id": p.get("need_id"), "text": p.get("text"),
                             "classification": _classification(p), "evidence_ids": sorted(p.get("evidence_ids") or []),
                             **({"correct_details": p["correct_details"]} if p.get("correct_details") else {})}
                            for p in e.get("split_into") or []]
            projected += [dict(p, need_id=p.get("need_id") or f"{nid}#part{k}")
                          for k, p in enumerate(e.get("split_into") or [], 1)]
        else:
            exp = expected_need(n, e if act == "revise" else None, absorbed.get(nid))
            after = dict(n, **{k: exp[k] for k in ("text", "experience_level", "design_category", "secondary_levels",
                                                   "secondary_categories", "evidence_ids")})
            row["after"] = {"text": after["text"], "classification": _classification(after),
                            "evidence_ids": exp["evidence_ids"],
                            "evidence_added": sorted(set(exp["evidence_ids"]) - set(n.get("evidence_ids") or [])),
                            "evidence_removed": sorted(set(n.get("evidence_ids") or []) - set(exp["evidence_ids"]))}
            if act == "exclude":
                row["exclusion_kind"] = e.get("exclusion_kind") or "scope"
            if act == "revise" and e.get("correct_details"):
                row["after"]["correct_details"] = e["correct_details"]
            projected.append(after)
        if e and e.get("rationale"):
            row["rationale"] = e["rationale"]
        out["preview"].append(row)
    if v0107:
        cands = {c.get("candidate_id"): c for c in base_env.get("candidate_needs") or [] if isinstance(c, dict)}
        new_cands = dict(cands)
        for u in record.get("candidates") or []:
            b = cands[u["candidate_id"]]
            exp = expected_candidate(b, u)
            new_cands[u["candidate_id"]] = dict(b, **exp)
            out["candidate_changes"].append({"candidate_id": u["candidate_id"], "before": expected_candidate(b, {}),
                                             "after": exp, "reason": u.get("reason"),
                                             "implied_by_merge": bool(u.get("implied_by_merge"))})
        out["added_conflicts"] = [c["conflict_text"] for c in record.get("added_conflicts") or []]
        excluded = set(prior_excluded) | {x["need_id"] for x in out["projection"]["excluded"]}
        details = [d for d in base_env.get("ur_details") or []
                   if isinstance(d, dict) and d.get("need_id") not in merges_of(record)]
        details = _preview_details(details, record, base_env)
        env = dict(base_env, needs=projected, candidate_needs=list(new_cands.values()), ur_details=details)
        active = [n for n in projected if n["need_id"] not in excluded]
        out["g1_findings_preview"] = [
            {"code": code, "severity": sev, "subject": subj, "waivable": waiv,
             **({"message": _m} if code in ("UR_SUBASPECT_INVALID", "UR_SUPPORT_INFERRED", "UR_DETAIL_MISSING") else {})}
            for code, sev, subj, _m, waiv, _c, _e in rules_v0107.g1_findings(
                env, active, {n["need_id"] for n in projected}, subaspect_extra=subaspect_extra)]
        # engine 0.9.1: the ur_details records the person set, as the revised output must hold them
        out["details_preview"] = [d for d in details if d.get("need_id") in
                                  {x.get("need_id") for x in record["needs"]} | _split_part_ids(record)]
    return out


def _split_part_ids(record: dict) -> set:
    return {p.get("need_id") for e in record.get("needs") or [] if e.get("action") == "split"
            for p in e.get("split_into") or [] if p.get("need_id")}


def _preview_details(details: list, record: dict, base_env: dict) -> list:
    """ur_details as the targeted revision must leave them: the person's correct_details applied to the revised URs
    and to split parts (a split part without correct_details keeps no entry: the need structurer writes it)."""
    by_id = {d.get("need_id"): dict(d) for d in details}
    for e in record.get("needs") or []:
        if e.get("action") == "revise" and e.get("correct_details"):
            by_id[e["need_id"]] = dict(by_id.get(e["need_id"]) or {"need_id": e["need_id"], "support_note": None,
                                                                   "integration_note": None},
                                       **e["correct_details"])
        if e.get("action") == "split":
            base = by_id.pop(e["need_id"], None) or {}
            for p in e.get("split_into") or []:
                if p.get("need_id") and p.get("correct_details"):
                    by_id[p["need_id"]] = dict({"need_id": p["need_id"], "support_type": base.get("support_type"),
                                                "support_note": None, "integration_note": None},
                                               **p["correct_details"])
                elif p.get("need_id") == e["need_id"] and base:
                    by_id[p["need_id"]] = base  # the part that keeps the original ID keeps its record
    return list(by_id.values())


# ------------------------------------------------------------------ report
def _cell(s) -> str:
    return str(s if s is not None else "—").replace("|", "／").replace("\n", " ")


def _classification(n: dict) -> str:
    sec = ""
    if n.get("secondary_levels") or n.get("secondary_categories"):
        sec = f"（次：{'、'.join(n.get('secondary_levels') or []) or '—'}／{'、'.join(n.get('secondary_categories') or []) or '—'}）"
    return f"{n.get('experience_level')}／{n.get('design_category')}{sec}"


def conflict_category(ids, evidence: dict) -> str:
    items = [evidence[i] for i in ids if i in evidence]
    ctxs = {x.get("context_id") for x in items}
    parts = {x.get("participant_id") for x in items if x.get("participant_id")}
    if len(ctxs) > 1:
        return "情境差異（證據分屬不同情境：" + "、".join(sorted(c or "無情境" for c in ctxs)) + "）"
    if len(parts) > 1:
        return f"同情境、不同參與者（{next(iter(ctxs)) or '無情境'}；" + "、".join(sorted(parts)) + "）"
    return "同情境、同一參與者"


def render_report(run, request: dict, progress=None) -> tuple[str, dict]:
    """Markdown adjudication report + a JSON decision template for one open G1
    request. Content is copied from the run; categories are derived from evidence
    metadata only and labelled as such."""
    v = run.ctx.memory.view("human")
    evidence = {e["evidence_id"]: e for e in v.get("input/evidence") or []}
    env = v.get("stage1/needs")
    ctx_env = v.get("stage1/context_analysis") or {}
    needs = {n["need_id"]: n for n in env["needs"]}
    alts = {c["need_id"]: c["alternatives"] for c in env.get("classification_review") or []}
    reps = {}
    for d in (env.get("replicate_check") or {}).get("disagreements", []):
        reps.setdefault(d.get("need_id"), []).append(d)
    open_issues = [i for i in request["issues"] if i["resolution"] == "open"]
    by_ur: dict[str, list] = {}
    conflicts, others = [], []
    for i in open_issues:
        urs = subject_urs(i["subject"])
        if i["code"] == "AGENT_REPORTED_CONFLICT":
            conflicts.append(i)
        elif urs:
            for u in urs:
                by_ur.setdefault(u, []).append(i)
        else:
            others.append(i)
    for c in conflicts:  # URs named in a conflict are disputed too
        for u in subject_urs(c["message"].split("|")[0]):
            by_ur.setdefault(u, [])
    disputed = sorted(by_ur, key=lambda x: int(x[2:]))
    uncertain = env.get("uncertainties") or []
    case_id = run.ctx.case_id
    L = [f"# G1 人工裁決報告 — {case_id}", "",
         f"- 執行：`{run.run_dir.name}`；請求：`{request['request_id']}`（G1 第 {request['gate_attempt']} 次檢核）",
         f"- 受審提案：`stage1/needs` v{run.ctx.memory.latest_version('human', 'stage1/needs')}"
         "（需求結構化代理第 1 次作答為提案；第 2 次獨立作答只作比對）",
         "- 本報告只複製執行內已存的證據、代理輸出與檢核結果，不新增證據或結論。"
         "「衝突類型」依證據的情境／參與者標記自動歸類，僅供參考；最終判斷由人工決定。",
         "- 品質檢核（語意 QC，advisory）的內容是**建議**，不是事實。", ""]
    if progress and any(progress[0].values()):
        merged, pending = progress
        L += ["## 0. 已記錄的部分裁決（尚未套用；全部待決項目裁決後才執行修訂與 G1 重驗）", ""]
        for e in merged.get("needs") or []:
            L.append(f"- {e['need_id']}：`{e['action']}` — {e.get('rationale', '')}")
        for c in merged.get("conflicts") or []:
            L.append(f"- 衝突 `{c['issue_id']}`：`{c.get('resolution')}` — {c.get('rationale', '')}")
        for o in merged.get("other_issues") or []:
            L.append(f"- 議題 `{o['issue_id']}`：`{o.get('response')}` — {o.get('rationale', '')}")
        L += ["", "**仍待裁決的議題**：" + ("；".join(f"`{i['code']}` @ {i['subject']}（`{i['issue_id']}`）" for i in pending)
                                         or "無"), ""]
    # ---- overview
    L += ["## 1. 爭議 UR 總覽", "", "| UR | 需求（代理提案） | 提案分類 | 狀態 | 衝突 | 分類爭議 | 證據狀況 | QC 建議 |",
          "|---|---|---|---|---|---|---|---|"]
    conflict_urs = {u for c in conflicts for u in subject_urs(c["message"].split("|")[0])}
    for u in disputed:
        n = needs.get(u, {})
        ids = n.get("evidence_ids") or []
        parts = {evidence[i].get("participant_id") for i in ids if i in evidence and evidence[i].get("participant_id")}
        cls_dispute = bool(alts.get(u)) or any(d["field"] in ("experience_level", "design_category", "status", "structure")
                                               for d in reps.get(u, [])) or \
            any(i["code"] == "SEMANTIC_QC_CLASSIFICATION_DOUBT" for i in by_ur.get(u, []))
        qc = sorted({i["code"].replace("SEMANTIC_QC_", "") for i in by_ur.get(u, []) if i["code"].startswith("SEMANTIC_QC_")})
        L.append(f"| {u} | {_cell(n.get('text'))} | {_classification(n)} | {n.get('status')} | "
                 f"{'是' if u in conflict_urs else '—'} | {'是' if cls_dispute else '—'} | "
                 f"{len(ids)} 筆／{len(parts)} 位參與者 | {'、'.join(qc) or '—'} |")
    L.append("")
    # ---- grouping by kind of question (metadata-derived, for orientation only)
    cat_conf = {"real": [], "context": []}
    for k, c in enumerate(conflicts, 1):
        _, ids = parse_conflict(c["message"])
        cat_conf["context" if conflict_category(sorted(ids), evidence).startswith("情境差異") else "real"].append(f"衝突 {k}")
    single = [u for u in disputed if len({evidence[i].get("participant_id") for i in needs.get(u, {}).get("evidence_ids", [])
                                          if i in evidence and evidence[i].get("participant_id")}) <= 1]
    cls_urs = [u for u in disputed if alts.get(u) or any(d["field"] in ("experience_level", "design_category", "status",
                                                                         "structure") for d in reps.get(u, []))]
    qc_urs = [u for u in disputed if any(i["code"].startswith("SEMANTIC_QC_") for i in by_ur.get(u, []))]
    L += ["**依問題性質分組（依證據標記與檢核代碼自動整理）**", "",
          f"- 同情境內的真實衝突：{'、'.join(cat_conf['real']) or '無'}",
          f"- 情境差異（不同情境方向相反）：{'、'.join(cat_conf['context']) or '無'}",
          f"- 證據不足（僅單一參與者）：{'、'.join(single) or '無'}",
          f"- 分類爭議（代理列替代分類或兩次作答不同）：{'、'.join(cls_urs) or '無'}",
          f"- 品質檢核建議（advisory）：{'、'.join(qc_urs) or '無'}", ""]
    # ---- conflicts
    L += ["## 2. 衝突與情境差異", ""]
    if not conflicts:
        L += ["（無代理回報的衝突）", ""]
    for k, c in enumerate(conflicts, 1):
        kind, ids = parse_conflict(c["message"])
        L += [f"### 衝突 {k}（`{c['issue_id']}`，由 {c['subject']} 回報，類型 `{kind}`）",
              f"- 依證據標記歸類：**{conflict_category(sorted(ids), evidence)}**",
              f"- 代理描述（原文）：{_cell(c['message'].split('|', 2)[-1].strip())}",
              "", "| Evidence | 類型 | 參與者 | 情境 | 原文 |", "|---|---|---|---|---|"]
        for i in sorted(ids):
            e = evidence.get(i, {})
            L.append(f"| {i} | {e.get('evidence_type')} | {_cell(e.get('participant_id'))} | {_cell(e.get('context_id'))} | {_cell(e.get('text'))} |")
        L += ["", "可選裁決：`real_conflict_keep_both`（真實衝突，兩邊都保留）／`context_dependent_difference`（情境差異）／"
              "`participant_difference`（參與者間差異）／`insufficient_evidence`（證據不足以判定）／`not_a_conflict`", ""]
    # ---- per UR
    L += ["## 3. 逐項 UR", ""]
    for u in disputed:
        n = needs.get(u)
        if n is None:
            continue
        L += [f"### {u}：{n['text']}", f"- 代理提案：**{_classification(n)}**，狀態 `{n['status']}`"]
        for a in alts.get(u, []):
            L.append(f"- 代理列出的替代主分類：{a.get('experience_level') or '（層次同提案）'}／"
                     f"{a.get('design_category') or '（面向同提案）'} — 理由：{_cell(a.get('reason'))}")
        for d in reps.get(u, []):
            L.append(f"- 第 2 次獨立作答不同：`{d['field']}` = {_cell(d['replicate_value'])}（提案為 {_cell(d['canonical'])}）")
        L += ["", "| Evidence | 類型 | 參與者 | 情境 | 原文 |", "|---|---|---|---|---|"]
        ids = n.get("evidence_ids") or []
        for i in ids:
            e = evidence.get(i, {})
            L.append(f"| {i} | {e.get('evidence_type')} | {_cell(e.get('participant_id'))} | {_cell(e.get('context_id'))} | {_cell(e.get('text'))} |")
        parts = [evidence[i].get("participant_id") for i in ids if i in evidence and evidence[i].get("participant_id")]
        dup = sorted({p for p in parts if parts.count(p) > 1})
        L += ["", "**證據狀況（依證據標記計算）**",
              f"- {len(ids)} 筆證據、{len(set(parts))} 位參與者"
              + (f"；同一參與者多筆（非獨立來源）：{'、'.join(dup)}" if dup else "")
              + ("；**僅單一參與者**" if len(set(parts)) == 1 else "")]
        if n.get("ambiguity_note"):
            L.append(f"- 代理說明（原文）：{_cell(n['ambiguity_note'])}")
        for x in uncertain:
            if re.search(rf"\b{u}\b", x):
                L.append(f"- 代理不確定事項（原文）：{_cell(x)}")
        qc = [i for i in by_ur.get(u, []) if i["code"].startswith("SEMANTIC_QC_")]
        if qc:
            L.append("")
            L.append("**品質檢核建議（advisory，非事實）**")
            for i in qc:
                L.append(f"- `{i['code'].replace('SEMANTIC_QC_', '')}`（`{i['issue_id']}`）：{_cell(i['message'].replace('[semantic QC, advisory] ', ''))}")
        rest = [i for i in by_ur.get(u, []) if not i["code"].startswith("SEMANTIC_QC_")]
        if rest:
            L.append("")
            L.append("**其他待決議題**：" + "；".join(f"`{i['code']}`（{i['severity']}）" for i in rest))
        L += ["", "可選裁決：`keep`（維持提案）／`revise`（改分類、文字、移除證據，或以 correct_note 更正過時註記）／`split`（拆成多個 UR，只分配原證據）／"
              "`exclude`（明確不評估）"
              + ("／`merge`（v0.10.7：併入另一 UR，`merge_into`；目標 UR 須 revise 寫出合併後文字，雙方證據保留）；"
                 "`exclude` 可加 `exclusion_kind`：scope／project_constraint／context_evidence"
                 if rules_v0107.is_v0107(run.ctx.config) else ""), ""]
    # ---- other issues
    L += ["## 4. 其他議題（非單一 UR）", ""]
    if not others:
        L.append("（無）")
    for i in others:
        L.append(f"- `{i['code']}` @ {i['subject']}（`{i['issue_id']}`，{i['severity']}）：{_cell(i['message'])}")
        if i["code"] in LIMIT_CODES:
            L.append("  - 不可豁免、不能 accept：由逐項裁決（merge／exclude／split）回應，修訂後由 G1 重檢依實際 UR 數判定。"
                     "送出前可用 `python -m smpf_mas adjudication-check <run_dir> --payload <草稿.json>` 預檢數量。")
        if i["code"] in QC_RECHECK_CODES:
            L.append("  - 不可豁免、不能 accept，也不需要人工裁決：上一輪因確定性檢查未通過而尚未送語意 QC；"
                     "修訂產生新輸出後，G1 重檢會對新輸出實際執行完整語意 QC，完成前 G1 不會通過。")
    if ctx_env.get("status"):
        L.append(f"- 情境分析狀態：`{ctx_env['status']}`（targeted 修訂不重跑情境分析）")
    L += ["", "## 5. 回覆方式", "",
          "每個 UR 一行即可，例如：", "```",
          "UR05: revise 分類 behavioral/use；理由 …", "UR09: keep；理由 …", "UR03: revise 移除 E13；理由 …",
          "UR09: split → (1) 文字… 證據 E08 分類 … (2) 文字… 證據 E09 分類 …；理由 …",
          "衝突1: context_dependent_difference；理由 …", "其他議題 <id>: accept；理由 …", "```",
          "我只照你寫的內容轉錄成裁決紀錄（附原文與 SHA-256）；未裁決的爭議項目會被引擎擋下，不會自動通過。", ""]
    template = {"g1_adjudication": {
        "needs": [{"need_id": u, "action": "keep", "rationale": ""} for u in disputed],
        "conflicts": [{"issue_id": c["issue_id"], "resolution": None, "rationale": ""} for c in conflicts],
        "other_issues": [{"issue_id": i["issue_id"], "response": "accept", "rationale": ""} for i in others
                         if i["code"] not in LIMIT_CODES and i["code"] not in QC_RECHECK_CODES]}}
    return "\n".join(L), template
