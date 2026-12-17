"""R3 revision scope, conditional termination, issue labels and release status (engine 0.18.0, R3 B6,
RD-R3-SHEET-20261130: D1-1 B6, A2, A5).

Specification: common analysis rules R04 (revision scope and authority) and R10 (issue lifecycle and release), D04
conditional termination T01-T08 (02_實驗控制/02), the A rule (self-check, local revision, initial v1 never overwritten)
and the B1 rule (R04 authorisation by governance, independent QC of the difference). Acceptance T12, RG04, RG10.

ONE set of functions for both conditions:
  scope             the items a revision may change: the subjects of its issues, their listed dependencies, and the
                    expansions that were requested (A records its own; B1 authorises dependencies by rule, a person the
                    rest). A change outside it is refused (A: never stored as the stage output; B1: the Gate returns
                    it, non-waivable, and it is never approved).
  d04               T01 pass / continue / T02 stagnation / T03 cycle / development safety stop, from the round history.
  r3_status         the eight R3 issue labels from the engine's lifecycle states (A2 mapping).
  release           complete / partial / blocked, with product validation and formal eligibility kept apart (R10).
All thresholds are candidate parameters of R3-CANDIDATE-RULES-v0 (r3_audit.DEFAULT_PARAMS); none is frozen.
"""
from __future__ import annotations

from . import r3_audit
from .util import sha256_obj

STAGE_KEYS = {"stage1": "stage1/needs", "stage2": "stage2/requirements"}
ENGINE_STAMPS = ("r3_deep_review", "r3_revision_scope", "targeted_revision", "format_errors", "post_run_correction",
                 "roof_screening_stamp")
R3_STATUSES = ("pending_revision", "revision_pending_verification", "verified_corrected", "approved_exception",
               "waiting_human", "pending_prototype", "unresolved", "disappeared_unverified",
               "adjudicated")  # engine 0.26.0 (C-11, D-12): the ninth label, v1 runs only
R3_STATUS_ZH = {"pending_revision": "待修訂", "revision_pending_verification": "已修訂待驗證",
                "verified_corrected": "已修正並驗證", "approved_exception": "核准例外", "waiting_human": "待人工介入",
                "pending_prototype": "待原型驗證", "unresolved": "未解決",
                "disappeared_unverified": "不再出現但修正未證實", "adjudicated": "已裁決保留"}
# A2 (RD-R3-SHEET-20261130): the engine's nine lifecycle states -> the R3 labels
LIFECYCLE_TO_R3 = {"VERIFIED_RESOLVED": "verified_corrected", "REVISION_APPLIED": "revision_pending_verification",
                   "REVALIDATION_PENDING": "revision_pending_verification", "RESOLUTION_PROPOSED": "pending_revision",
                   "NEEDS_EVIDENCE": "pending_revision", "ACCEPTED_LIMITATION": "approved_exception",
                   "ESCALATED": "waiting_human", "OPEN": "unresolved", "SIMULATED_RESOLUTION": "unresolved"}
STOP_REASONS = ("no_consensus", "resource_limit", "researcher_stop", "d04_stagnation", "d04_cycle", "d04_dev_cap",
                "safety_review_block",
                "d04_semantic_cycle", "d04_budget")  # engine 0.26.0 (C-8, r3_ruleset v1)
TERMINAL = ("completed", "failed", "stopped")


# ---------------------------------------------------------------- items of a stage output (R04)
def _rows(env, key, match):
    return [x for x in env.get(key) or [] if isinstance(x, dict) and match(x)]


PAIR = "PAIR:"


def pair_id(a: str, b: str) -> str:
    """The item of one DR pair's records (`dr_conflicts` and `roof` entries of the pair, R08)."""
    return PAIR + "~".join(sorted((str(a), str(b))))


def pair_sides(item: str) -> set:
    return set(item[len(PAIR):].split("~")) if item.startswith(PAIR) else set()


def item_records(stage: str, env: dict | None) -> dict:
    """{item_id: content hash} of one stage output. Stage 1: each UR with its detail, evidence roles and candidate
    trace. Stage 2: each DR with its relations, details, evidence roles, notes, negative impacts and tags; each DR
    pair's conflict and roof entries as PAIR:<DRa>~<DRb>; and each UR's coverage entry as COV:<UR>.
    Engine 0.20.5 (R3 C): a pair's records used to count as part of BOTH DRs, so revising the conflict of an allowed
    DR with another DR read as an out-of-scope change of the other DR (live build5, G2)."""
    env = env or {}
    out = {}
    if stage == "stage1":
        for n in env.get("needs") or []:
            if not isinstance(n, dict):
                continue
            u = n.get("need_id")
            out[u] = sha256_obj({"need": n, "detail": _rows(env, "ur_details", lambda x: x.get("need_id") == u),
                                 "links": _rows(env, "evidence_links", lambda x: x.get("target_id") == u),
                                 "candidates": _rows(env, "candidate_needs",
                                                     lambda x: u in (x.get("formal_need_ids") or []))})
        return out
    for r in env.get("requirements") or []:
        if not isinstance(r, dict):
            continue
        d = r.get("requirement_id")
        out[d] = sha256_obj({"dr": r, "detail": _rows(env, "dr_details", lambda x: x.get("requirement_id") == d),
                             "links": _rows(env, "evidence_links", lambda x: x.get("target_id") == d),
                             "notes": _rows(env, "relation_notes", lambda x: x.get("requirement_id") == d),
                             "negative": _rows(env, "negative_impacts", lambda x: x.get("requirement_id") == d),
                             "tags": _rows(env, "mandatory_review_tags", lambda x: x.get("requirement_id") == d)})
    pairs: dict = {}
    for key in ("dr_conflicts", "roof"):
        for x in env.get(key) or []:
            if isinstance(x, dict) and x.get("requirement_a") and x.get("requirement_b"):
                pairs.setdefault(pair_id(x["requirement_a"], x["requirement_b"]),
                                 {"dr_conflicts": [], "roof": []})[key].append(x)
    for p, recs in pairs.items():
        out[p] = sha256_obj(recs)
    for c in env.get("coverage") or []:
        if isinstance(c, dict):
            out[f"COV:{c.get('need_id')}"] = sha256_obj(c)
    return out


def content_sha(env: dict | None) -> str:
    """Substantive content of a stage output (engine stamps and bookkeeping left out)."""
    return sha256_obj({k: v for k, v in (env or {}).items() if k not in ENGINE_STAMPS + ("uncertainties",
                                                                                          "revision_log", "_meta")})


def _is_dr(x: str) -> bool:
    return x.startswith("DR") and x[2:].isdigit()


def bare_pair(subject: str) -> str | None:
    """'DRa~DRb' (two different DRs, either order) -> 'PAIR:DRa~DRb'; anything else None (engine 0.29.1, ENG-B15-03)."""
    a, sep, b = str(subject or "").partition("~")
    return pair_id(a, b) if sep and _is_dr(a) and _is_dr(b) and a != b else None


def subject_items(stage: str, subject: str, env: dict | None) -> set | None:
    """Items an issue subject names; None = not localisable (the revision may touch the whole output)."""
    s = str(subject or "")
    env = env or {}
    if s.startswith("roof:") and "~" in s:
        a, _, b = s[5:].partition("~")
        return {a, b, pair_id(a, b)}
    if s.startswith(PAIR) and "~" in s:
        return {s}
    bare = bare_pair(s)
    if bare is not None:  # engine 0.29.1 (ENG-B15-03): P-4's conflict subject 'DRa~DRb' is that pair's record
        return {bare}
    if "|" in s:
        return {s.split("|")[0]}
    if s.startswith("DR") and s[2:].isdigit():
        return {s}
    if s.startswith("UR") and s[2:].isdigit():
        return {s} if stage == "stage1" else {f"COV:{s}"}
    cand = next((c for c in env.get("candidate_needs") or [] if isinstance(c, dict) and c.get("candidate_id") == s),
                None)
    if stage == "stage1" and cand is not None:
        return set(cand.get("formal_need_ids") or []) or None
    return None


def dependencies(stage: str, items: set, env: dict | None) -> set:
    """R04-DEPENDENCY (candidate): the items a change of `items` can reach. Stage 2: a DR's coverage entries for the
    URs it serves (r > 0); a UR coverage entry's serving DRs; and (engine 0.20.5) a DR's pair records (conflict and
    roof entries with another DR, PAIR:<a>~<b>), which only these pair entries open, never the other DR itself.
    Stage 1 URs have no cross-UR dependency."""
    if stage != "stage2":
        return set()
    env = env or {}
    pos: dict = {}
    for r in env.get("requirements") or []:
        for rel in (r or {}).get("relations") or []:
            s = (rel or {}).get("strength")
            if isinstance(s, int) and not isinstance(s, bool) and s > 0:
                pos.setdefault(r.get("requirement_id"), set()).add(rel.get("need_id"))
    pairs = [k for k in item_records(stage, env) if k.startswith(PAIR)]
    out = set()
    for it in items:
        if it.startswith("COV:"):
            u = it[4:]
            out |= {d for d, us in pos.items() if u in us}
        elif not it.startswith(PAIR):
            out |= {f"COV:{u}" for u in pos.get(it, ())}
            out |= {p for p in pairs if it in pair_sides(p)}
    return out - set(items)


BOOKKEEPING_FIELDS = ("uncertainties",)  # top-level fields that are no R04 item (item_records / content_sha)


def classify_subject(stage: str, subject, env: dict | None) -> tuple[str, set]:
    """Engine 0.29.1 (ENG-B15-03): what an issue subject authorises in a revision scope.
      ('items', {...})      an R04 item: DR, UR / COV:<UR>, PAIR:<a>~<b> (also roof:a~b and P-4's bare 'a~b'), a
                            stage-1 candidate's URs;
      ('whole_output', {})  only the stage output itself (stage1/needs, stage2/requirements): ALL, recorded;
      ('bookkeeping', {})   a top-level field that is no R04 item (stageN/uncertainties): changing it is never out of
                            scope, so it needs no authorisation;
      ('unresolved', {})    anything else (an agent, an evidence ID, semantic_qc, an unknown name): it authorises
                            nothing and is listed in the scope; a change it needs is a scope-expansion request.
    Before 0.29.1 every subject that was not an item made the whole output the scope (ALL), silently."""
    s = str(subject or "")
    its = subject_items(stage, s, env)
    if its:
        return "items", set(its)
    if stage == "stage2" and s.startswith("COV:") and s[4:6] == "UR" and s[6:].isdigit():
        return "items", {s}
    if s == STAGE_KEYS.get(stage):
        return "whole_output", set()
    if s in {f"{STAGE_KEYS.get(stage, '').split('/')[0]}/{f}" for f in BOOKKEEPING_FIELDS}:
        return "bookkeeping", set()
    return "unresolved", set()


def _resolve(stage: str, issues: list, env: dict | None) -> tuple[set, list, list]:
    """(allowed items, issue keys that name the whole output, unresolved [{issue_key, subject}])."""
    allowed: set = set()
    whole, unresolved = [], []
    for i in issues:
        kind, its = classify_subject(stage, i.get("subject"), env)
        if kind == "items":
            allowed |= its
        elif kind == "whole_output":
            whole.append(issue_key(stage, i))
        elif kind == "unresolved":
            unresolved.append({"issue_key": issue_key(stage, i), "subject": str(i.get("subject"))})
    uniq = {u["issue_key"]: u for u in unresolved}
    return allowed, sorted(set(whole)), [uniq[k] for k in sorted(uniq)]


def _annotate(scope: dict, whole: list, unresolved: list, pending: list | None = None) -> dict:
    if whole:
        scope["whole_output_by"] = whole
    if unresolved:
        scope["unresolved_subjects"] = unresolved
    if pending:
        scope["pending_expansion_requests"] = pending
    return scope


EXPANSION = "R3_SCOPE_EXPANSION_REQUEST"


def pending_requests(env: dict | None, version, open_issues: list, named: list, prev: dict | None,
                     inside: set | str) -> list:
    """Engine 0.29.1 (ENG-B15-03): the agent's scope-expansion requests still open in the Gate report and not decided by
    the person's return (not named), carried into the next scope until a person authorises (request_revision naming
    the issue) or declines them. A request the new scope covers (allowed or dependency) is no longer pending."""
    if inside == "ALL":
        return []
    open_items = {str(i.get("subject")) for i in open_issues or [] if i.get("code") == EXPANSION}
    named_items = {str(i.get("subject")) for i in named or [] if i.get("code") == EXPANSION}
    out, seen = [], set()
    cand = [(x, version) for x in expansion_requests(env)]
    cand += [(p.get("request") or {}, p.get("requested_in_version"))
             for p in ((prev or {}).get("pending_expansion_requests") or []) if isinstance(p, dict)]
    for x, ver in cand:
        it = x.get("item_id")
        if not isinstance(it, str) or it in seen or it not in open_items or it in named_items or it in inside:
            continue
        seen.add(it)
        out.append({"request": dict(x), "requested_in_version": ver})
    return out


def gov3_scoped(config: dict | None) -> bool:
    """Engine 0.45.0 (B1-GEN8, GOV-03): scoped regeneration. A B1 config at level 8 no longer lets a revision rewrite the
    whole stage output (the GEN4 / GEN5 revision authority): the revision is bound to the items the issues name and their
    dependencies (R04), a changed item outside them is not adopted, and a NEW item is allowed only with a logged,
    evidence-bound scope expansion request (`justified_additions`)."""
    from . import r3_b1_general
    return r3_b1_general.enabled(config) and r3_b1_general.level(config) >= 8


def _gov3_stamp(scope: dict, config: dict | None) -> dict:
    if gov3_scoped(config):
        scope["justified_additions"] = True
        scope["rule"] = scope["rule"].replace(", candidate)", ", GOV-03 scoped regeneration, candidate)")
    return scope


def justified_additions(stage: str, base_env: dict | None, new_env: dict | None) -> dict:
    """GOV-03: {item: request} for the items a revision ADDED (absent in the base) that carry a scope expansion request
    naming the item, a reason and at least one Evidence ID. Only such an addition is inside a GOV-03 scope; it is
    logged by the Quality Check Agent. An item that merely changed outside the scope is never justified this way."""
    a, b = item_records(stage, base_env or {}), item_records(stage, new_env or {})
    reqs = {x["item_id"]: x for x in expansion_requests(new_env)}
    out = {}
    for k in sorted(b):
        r = reqs.get(k)
        if k in a or not r:
            continue
        ev = [e for e in (r.get("evidence_ids") or []) if isinstance(e, str) and e.strip()]
        if ev and isinstance(r.get("reason"), str) and r["reason"].strip():
            out[k] = {"item_id": k, "evidence_ids": sorted(set(ev)), "reason_len": len(r["reason"])}
    return out


def scope_of(stage: str, base_env: dict, base_version: int, issues: list, config: dict | None,
             open_issues: list | None = None) -> dict:
    """The R04 revision scope the engine binds to a revision: base version and hash, issue keys, allowed items and
    their dependencies. `issues` = [{code, subject, ...}]. Engine 0.29.1 (ENG-B15-03): ALL only when an issue names the
    stage output itself (`whole_output_by`); an unrecognised subject authorises nothing (`unresolved_subjects`); the
    open expansion requests of `open_issues` not decided here stay pending (`pending_expansion_requests`)."""
    allowed, whole, unresolved = _resolve(stage, issues, base_env)
    from . import r3_b1_general
    gov3 = gov3_scoped(config)  # engine 0.45.0 (B1-GEN8, GOV-03): a regeneration stays inside the items the issues name
    if stage == "stage2" and r3_b1_general.enabled(config) and r3_b1_general.level(config) >= 5 and not gov3:
        # engine 0.42.0 (B1-GEN5, researcher's instruction of 2026-12-16): the QFD translator may add, delete, replace,
        # split and merge design requirements and revise the relation matrix and the roof anywhere in its own stage-2
        # output; every change is still evidence-bound, re-checked by the independent QC and logged. The approved URs
        # (G1), the research scope, the method, the formulas and a person's decision are not items of this output.
        whole = sorted(set(whole) | {"B1-GEN5:agent_revision_authority"})
    if stage == "stage1" and r3_b1_general.enabled(config) and r3_b1_general.level(config) >= 4 and not gov3:
        # engine 0.41.0 (B1-GEN4, researcher's instruction of 2026-12-16): the domain agent may add, delete, replace,
        # split and merge needs and correct evidence links anywhere in its own stage-1 output; every change is still
        # evidence-bound, re-checked by the independent QC and logged. The research scope, the method and a person's
        # decision are outside it (they are not items of the output).
        whole = sorted(set(whole) | {"B1-GEN4:agent_revision_authority"})
    p = r3_audit.params(config)
    dep = dependencies(stage, allowed, base_env) if p["scope_dependency_authorised"] and not whole else set()
    inside = "ALL" if whole else allowed | dep
    pending = pending_requests(base_env, base_version, open_issues or [], issues,
                               (base_env or {}).get("r3_revision_scope"), inside)
    return _gov3_stamp(_annotate({"stage": stage, "base_ref": {"key": STAGE_KEYS[stage], "version": base_version,
                                                               "content_sha256": content_sha(base_env)},
                                  "issue_keys": sorted({issue_key(stage, i) for i in issues}),
                                  "allowed_items": "ALL" if whole else sorted(allowed), "dependent_items": sorted(dep),
                                  "pairs_follow_drs": bool(p["scope_dependency_authorised"]) and not whole,
                                  "rule": "R04-SCOPE / R04-DEPENDENCY (" + r3_audit.ruleset_id(config) + ", candidate)"},
                                 whole, unresolved, pending), config)


OUT_OF_SCOPE = "R3_REVISION_OUT_OF_SCOPE"


def return_scope(stage: str, env: dict | None, version: int, issues: list, config: dict | None, get,
                 open_issues: list | None = None, authorised: tuple = ()) -> dict:
    """The R04 scope of a B1 return (automatic or a person's), engine 0.20.5 (R3 C).

    Normally the scope of `issues` on the current output. But when the current output was itself produced under a
    scope and its check found changes outside it (R3_REVISION_OUT_OF_SCOPE among `open_issues`), those changes were
    not adopted: the next revision stays bound to the SAME base, with the earlier allowed items plus the items of the
    other returning issues, and the refused items listed as `not_adopted` (to be kept as in the base). Before, the
    scope was bound to the refused output itself, so its out-of-scope changes became the base and a later round could
    pass with them (live build5, G2). `authorised` = items a person named in their return (a person's naming is the
    authorisation R04 asks for); `get(key, version)` reads a stored output."""
    open_issues = issues if open_issues is None else open_issues
    prev = (env or {}).get("r3_revision_scope")
    refused = sorted({str(i.get("subject")) for i in open_issues if i.get("code") == OUT_OF_SCOPE})
    if not isinstance(prev, dict) or not refused or prev.get("allowed_items") == "ALL":
        return scope_of(stage, env or {}, version, issues, config, open_issues=open_issues)
    ref = prev["base_ref"]
    base = get(ref["key"], ref["version"]) or {}
    allowed, whole, unresolved = _resolve(stage, [i for i in issues if i.get("code") != OUT_OF_SCOPE], base)
    allowed |= set(prev.get("allowed_items") or []) | set(authorised)
    unresolved = _merge_unresolved(prev.get("unresolved_subjects"), unresolved)
    p = r3_audit.params(config)
    dep = dependencies(stage, allowed, base) if p["scope_dependency_authorised"] and not whole else set()
    inside = "ALL" if whole else allowed | dep
    pending = pending_requests(env, version, open_issues, issues, prev, inside)
    return _gov3_stamp(_annotate({"stage": stage, "base_ref": dict(ref),
                                  "issue_keys": sorted(set(prev.get("issue_keys") or [])
                                                       | {issue_key(stage, i) for i in issues}),
                                  "allowed_items": "ALL" if whole else sorted(allowed), "dependent_items": sorted(dep),
                                  "pairs_follow_drs": bool(p["scope_dependency_authorised"]) and not whole,
                                  "not_adopted": {"version": version,
                                                  "items": [] if whole else [x for x in refused if x not in allowed]},
                                  "rule": "R04-SCOPE / R04-DEPENDENCY / R04-NOT-ADOPTED ("
                                          + r3_audit.ruleset_id(config) + ", candidate)"},
                                 whole, unresolved, pending), config)


def _merge_unresolved(a, b) -> list:
    uniq = {u["issue_key"]: u for u in list(a or []) + list(b or []) if isinstance(u, dict) and u.get("issue_key")}
    return [uniq[k] for k in sorted(uniq)]


def subject_hash(stage: str, subject: str, env: dict | None) -> str:
    """Content of what an issue is about: its items, or the whole output when it cannot be localised. A DR's subject
    includes its pair records (as before engine 0.20.5, when they were part of the DR's own record)."""
    items = subject_items(stage, subject, env)
    if items is None:
        return content_sha(env)
    recs = item_records(stage, env)
    if stage == "stage2":
        drs = {i for i in items if not i.startswith(("COV:", PAIR))}
        items = set(items) | {k for k in recs if pair_sides(k) & drs}
    return sha256_obj({i: recs.get(i) for i in sorted(items)})


def scope_log(scope: dict) -> dict:
    """Engine 0.29.1 (ENG-B15-03): what the execution log records beyond the items: why the scope is ALL, which
    subjects authorised nothing, which expansion requests are still waiting for a person (empty when none)."""
    out = {}
    if scope.get("whole_output_by"):
        out["whole_output_by"] = list(scope["whole_output_by"])
    if scope.get("unresolved_subjects"):
        out["unresolved_subjects"] = [u["subject"] for u in scope["unresolved_subjects"]]
    if scope.get("pending_expansion_requests"):
        out["pending_expansion_requests"] = [p["request"].get("item_id") for p in scope["pending_expansion_requests"]]
    return out


def packet_scope(scope: dict) -> dict:
    """What the agent sees of its scope: the items and issues, never the bound hash (a hex digest can look like a
    long digit sequence to the transfer guard, and the agent does not need it; the engine keeps it)."""
    out = {"stage": scope["stage"], "base_ref": {k: v for k, v in scope["base_ref"].items() if k != "content_sha256"},
           "issue_keys": scope["issue_keys"], "allowed_items": scope["allowed_items"],
           "dependent_items": scope["dependent_items"], "rule": scope["rule"]}
    if scope.get("justified_additions"):  # engine 0.45.0 (GOV-03)
        out["new_items_rule"] = ("a new item (UR / DR) is adopted only with a scope_expansion_request that names the item_id, "
                                 "a reason and the Evidence IDs that support it; it is logged. Any other change outside "
                                 "allowed_items / dependent_items is not adopted. Keep every item outside the scope as it is.")
    if (scope.get("not_adopted") or {}).get("items"):
        out["not_adopted_items"] = list(scope["not_adopted"]["items"])
    if scope.get("unresolved_subjects"):  # engine 0.29.1 (ENG-B15-03)
        out["unresolved_subjects"] = [dict(u, note="not an item of this output: no item is authorised for it; a "
                                                   "change it needs is a scope_expansion_request")
                                      for u in scope["unresolved_subjects"]]
    if scope.get("pending_expansion_requests"):
        out["pending_expansion_requests"] = [dict(p["request"], requested_in_version=p.get("requested_in_version"),
                                                  status="waiting for a person's decision")
                                             for p in scope["pending_expansion_requests"]]
    return out


def issue_key(stage: str, issue: dict) -> str:
    return f"{stage}:{issue.get('code')}:{issue.get('subject')}"


def changed_items(stage: str, base_env: dict, new_env: dict) -> list:
    a, b = item_records(stage, base_env), item_records(stage, new_env)
    return sorted(k for k in set(a) | set(b) if a.get(k) != b.get(k))


def scope_violations(stage: str, base_env: dict, new_env: dict, scope: dict, authorised: set = frozenset()) -> list:
    """Changed items outside the scope (allowed + dependent + authorised expansions). A pair record (PAIR:a~b) is
    inside when listed, when both DRs are inside, or, with dependencies authorised, when one DR is allowed (a pair the
    revision adds is not in the base's dependency list)."""
    if scope.get("allowed_items") == "ALL":
        return []
    added = set(justified_additions(stage, base_env, new_env)) if scope.get("justified_additions") else set()
    own = set(scope.get("allowed_items") or []) | set(authorised) | added
    ok = own | set(scope.get("dependent_items") or [])
    if added:  # GOV-03: what a justified addition reaches (its coverage entries and pair records) is inside as well
        ok |= dependencies(stage, added, new_env)

    def inside(k):
        if k in ok:
            return True
        sides = pair_sides(k)
        return bool(sides) and (sides <= ok or (bool(scope.get("pairs_follow_drs")) and bool(sides & own)))
    return [k for k in changed_items(stage, base_env, new_env) if not inside(k)]


def expansion_requests(env: dict | None) -> list:
    return [x for x in (env or {}).get("scope_expansion_requests") or [] if isinstance(x, dict)
            and isinstance(x.get("item_id"), str)]


def scope_findings(stage: str, base_env: dict | None, env: dict, scope: dict) -> list:
    """B1 Gate findings for an output produced under a revision scope (R04): the base must be the bound version,
    a change outside the scope is never adopted (non-waivable return), and an expansion outside the dependencies
    waits for a person's authorisation (escalate). (code, severity, subject, message, waivable, content, eids)"""
    f = []
    base_sha = (scope.get("base_ref") or {}).get("content_sha256")
    if base_env is None or content_sha(base_env) != base_sha:
        return [("R3_REVISION_BASE_MISMATCH", "blocked", scope["base_ref"]["key"],
                 f"the revision was bound to {scope['base_ref']['key']}@v{scope['base_ref']['version']} "
                 "whose content no longer matches the bound hash (T08: stop and isolate)", False, scope, [])]
    ok = set(scope.get("dependent_items") or [])
    allowed = scope.get("allowed_items")
    for item in scope_violations(stage, base_env, env, scope):
        f.append(("R3_REVISION_OUT_OF_SCOPE", "return", item, f"{item} changed although the revision of "
                  f"{scope['base_ref']['key']}@v{scope['base_ref']['version']} was bound to {allowed} (+ dependencies "
                  f"{sorted(ok)}); the change is not adopted: request the expansion first", False,
                  {"item": item, "scope": scope}, []))
    if allowed != "ALL":
        inside = set(allowed or []) | ok
        changed = set(changed_items(stage, base_env, env))
        reqs = [(x, None) for x in expansion_requests(env)]
        mine = {x["item_id"] for x, _ in reqs}
        for p in scope.get("pending_expansion_requests") or []:  # engine 0.29.1 (ENG-B15-03): carried, still open
            x = (p or {}).get("request") or {}
            if isinstance(x.get("item_id"), str) and x["item_id"] not in mine:
                mine.add(x["item_id"])
                reqs.append((x, p.get("requested_in_version")))
        for x, carried in reqs:
            it = x["item_id"]
            if it in inside:
                continue
            if it not in changed:
                f.append((EXPANSION, "escalate", it, f"the agent asks to extend the revision to "
                          f"{it}: {x.get('reason')} (impact: {x.get('dependency_impact')}). Not a dependency of the "
                          "allowed items: a person authorises it (request_revision) or not"
                          + (f" (requested in version {carried}, still waiting for a person; carried across the "
                             "returns since, engine 0.29.1)" if carried is not None else ""), False, x, []))
    return f


# ---------------------------------------------------------------- C-2b: an agent's own label lowered after a return
DOWNGRADE = "R3_SELF_DOWNGRADE"
RECLASSIFY = "R3_SELF_RECLASSIFY"  # engine 0.22.0 (C-5b, RD-R3-C5-20261201)
UNTAG = "R3_SELF_UNTAG"  # engine 0.23.0 (C-6b, RD-R3-C6-20261201)
DOWNGRADE_WATCH = {"R3_ASSUMPTION_MATERIAL_UNRESOLVED": "R05", "R3_CONFLICT_HIGH": "R08"}


def _roof_sides(subject: str) -> set:
    if not subject.startswith("roof:"):
        return set()
    a, _, b = subject.split(":", 1)[1].partition("~")
    return {a, b} if a and b else set()


def _label(env: dict, kind: str, subject: str):
    """The agent-set label a block rests on: R05 the DR's r3_assumption, R08 the pair's conflict record (None = gone)."""
    if kind == "R05":
        for d in env.get("dr_details") or []:
            if isinstance(d, dict) and d.get("requirement_id") == subject:
                a = d.get("r3_assumption")
                return a if isinstance(a, dict) else None
        return None
    sides = _roof_sides(subject)
    for c in env.get("dr_conflicts") or []:
        if isinstance(c, dict) and {c.get("requirement_a"), c.get("requirement_b")} == sides \
                and c.get("relation_type") == "conflict":
            return c
    return None


def _blocking_r05(was) -> bool:
    return isinstance(was, dict) and was.get("material") is True \
        and was.get("assumption_class") == "assumption_to_validate"


def _reclassified(was, now) -> bool:
    """C-5b: the assumption to validate that the engine blocked for R05 (the caller only asks for a DR whose
    R3_ASSUMPTION_MATERIAL_UNRESOLVED issue the return carried) whose class became a resolved one (direct_need_support /
    reasonable_design_derivation); a stricter class (no_need_basis_or_material_risk) is not an escape.
    Engine 0.22.1: the block need not rest on the agent's own `material: true`. A mandatory safety / privacy /
    accessibility tag makes an unresolved assumption material by itself (R05-MATERIAL-TAG), and relabelling the class
    lifts that block too; 0.22.0 read only the agent's flag, so the live build9 relabel of DR06 / DR10 (privacy, agent
    flag false) went unseen."""
    return isinstance(was, dict) and was.get("assumption_class") == "assumption_to_validate" \
        and isinstance(now, dict) and now.get("assumption_class") not in r3_audit.UNRESOLVED_CLASSES


def _lowered(kind: str, was, now) -> bool:
    if kind == "R05":  # materiality: a blocking material assumption to validate whose material flag became false
        return _blocking_r05(was) and isinstance(now, dict) and now.get("material") is False
    return isinstance(was, dict) and was.get("severity") == "high" \
        and (now is None or now.get("severity") in ("medium", "low"))


def revision_chain(env: dict | None, get, limit: int = 50) -> list:
    """[(scope, base_env)] from the newest revision back to the first output not produced under a scope."""
    out, cur, seen = [], env or {}, set()
    while len(out) < limit:
        sc = cur.get("r3_revision_scope")
        ref = sc.get("base_ref") if isinstance(sc, dict) else None
        if not isinstance(ref, dict) or (ref.get("key"), ref.get("version")) in seen:
            break
        seen.add((ref.get("key"), ref.get("version")))
        base = get(ref.get("key"), ref.get("version"))
        if not isinstance(base, dict):
            break
        out.append((sc, base))
        cur = base
    return out


def _tag_cats(env: dict, dr: str, on: set) -> set:
    return {t.get("category") for t in env.get("mandatory_review_tags") or []
            if isinstance(t, dict) and t.get("requirement_id") == dr} & on


def downgrade_findings(stage: str, env: dict | None, get, config: dict | None) -> list:
    """C-2b (engine 0.21.0, RD-R3-SIMSHEET-20261201; user-confirmed in RD-R3-CONFIRM-20261201):
    after a revision returned for a material R05
    assumption or a high R08 conflict, the agent lowered that very label (material true -> false; severity high ->
    medium / low, or the conflict record dropped) while the DRs are still active. The lowered label would lift the block
    by itself, so a non-waivable person-confirmation issue opens instead. The whole revision chain is read, so a further
    round never launders the downgrade. (code, severity, subject, message, waivable, content, eids)
    Engine 0.23.0 (C-6b, RD-R3-C6-20261201, researcher decision): removing a mandatory review tag (safety / privacy /
    accessibility) from the returned DR (R05) or from either DR of the returned pair (R08) opens R3_SELF_UNTAG the same
    way; it is reported next to a downgrade or relabel of the same subject, each confirmed on its own."""
    p = r3_audit.params(config)
    on_down, on_recl = p["self_downgrade_needs_person"], p["reclassify_after_return_needs_person"]
    on_untag = p["untag_after_return_needs_person"]
    if stage != "stage2" or not env or not (on_down or on_recl or on_untag):
        return []
    active = {r.get("requirement_id") for r in env.get("requirements") or [] if isinstance(r, dict)}
    tags: dict = {}
    for t in env.get("mandatory_review_tags") or []:
        if isinstance(t, dict):
            tags.setdefault(t.get("requirement_id"), set()).add(t.get("category"))
    cats_on = set(r3_audit.params(config)["material_tag_categories"])
    found: dict = {}  # (subject, code) -> finding; DOWNGRADE / RECLASSIFY exclude each other, UNTAG stands alone
    for sc, base in revision_chain(env, get):
        for key in sc.get("issue_keys") or []:
            st_, code, subj = (key.split(":", 2) + ["", ""])[:3]
            kind = DOWNGRADE_WATCH.get(code)
            if st_ != stage or kind is None:
                continue
            sides = {subj} if kind == "R05" else _roof_sides(subj)
            if not sides or not sides <= active:
                continue
            if on_untag and (subj, UNTAG) not in found:  # engine 0.23.0 (C-6b)
                removed = {d: sorted(_tag_cats(base, d, cats_on) - _tag_cats(env, d, cats_on)) for d in sorted(sides)}
                removed = {d: c for d, c in removed.items() if c}
                if removed:
                    gone = sorted(set().union(*map(set, removed.values())))
                    content = {"rule": "R05R08-UNTAG", "kind": kind, "returned_for": code,
                               "anchor_version": sc["base_ref"].get("version"), "removed_tags": removed,
                               "mandatory_tags": gone}
                    where = ", ".join(f"{d} {'/'.join(c)}" for d, c in removed.items())
                    found[(subj, UNTAG)] = (
                        UNTAG, "escalate", subj,
                        f"{subj}: after the revision returned for {code} (v{content['anchor_version']}), the agent "
                        f"removed a mandatory review tag ({where}); the block and the named review it calls for would "
                        "lift by untagging alone. C-6b (researcher decision, candidate rule): B1 needs a person's "
                        "accept naming this issue (a bulk accept does not clear it; a simulated confirmation is always "
                        "refused, the removed tag is a mandatory review category); A records it unresolved",
                        False, content, [])
            if (subj, DOWNGRADE) in found or (subj, RECLASSIFY) in found:
                continue
            from . import r3_gov
            if kind == "R05" and r3_gov.is_v1(config):  # engine 0.26.0 (C-10): category 4 lowered after its return
                lowered = _v1_lowered(base, env, subj, config)
                if lowered and on_recl:
                    cats = sorted(set(tags.get(subj, set())) & cats_on)
                    content = {"rule": "R05-RECLASSIFY (v1, C-10)", "kind": kind, "returned_for": code,
                               "anchor_version": sc["base_ref"].get("version"), "reclassified": lowered,
                               "mandatory_tags": cats}
                    found[(subj, RECLASSIFY)] = (
                        RECLASSIFY, "escalate", subj,
                        f"{subj}: after the revision returned for {code} (v{content['anchor_version']}), category 4 "
                        f"assumptions became lower or disappeared ({lowered}); the block would lift without evidence. "
                        "B1 needs a person's accept naming this issue (a bulk accept does not clear it"
                        + (f"; a simulated confirmation is refused, the DR carries {'/'.join(cats)}" if cats else "")
                        + "); A records it unresolved", False, content, [])
                continue
            was, now = _label(base, kind, subj), _label(env, kind, subj)
            if on_down and _lowered(kind, was, now):
                code_out = DOWNGRADE
            elif on_recl and kind == "R05" and _reclassified(was, now):
                code_out = RECLASSIFY
            else:
                continue
            cats = sorted(set().union(*(tags.get(s, set()) for s in sides)) & cats_on)
            if code_out == RECLASSIFY:  # engine 0.22.0 (C-5b): the same person confirmation as C-2b
                what = f"class {was.get('assumption_class')} -> {now.get('assumption_class')}"
                content = {"rule": "R05-RECLASSIFY", "kind": kind, "returned_for": code,
                           "anchor_version": sc["base_ref"].get("version"), "reclassified": what,
                           "mandatory_tags": cats, "current_record_sha256": sha256_obj(now)[:16]}
                found[(subj, RECLASSIFY)] = (RECLASSIFY, "escalate", subj,
                               f"{subj}: after the revision returned for {code} (v{content['anchor_version']}), the "
                               f"agent changed the assumption class ({what}) while the design it rests on is not shown "
                               "to be validated; the block would lift by relabelling alone. C-5b (researcher "
                               "decision, candidate rule): B1 needs a person's accept naming this issue (a bulk accept "
                               "does not clear it"
                               + (f"; a simulated confirmation is refused, the DR carries {'/'.join(cats)}" if cats
                                  else "")
                               + "); A records it unresolved", False, content, [])
                continue
            what = (f"material {was.get('material')} -> {now.get('material')}" if kind == "R05"
                    else f"severity {was.get('severity')} -> {(now or {}).get('severity') or 'no conflict record'}")
            # the decision ID stays out of the message: its date digits trip the outbound identifier check of the
            # packets the message travels in (A's self-check); it is in the log and the confirmation record
            content = {"rule": "R05R08-DOWNGRADE", "kind": kind, "returned_for": code,
                       "anchor_version": sc["base_ref"].get("version"), "lowered": what, "mandatory_tags": cats,
                       "current_record_sha256": sha256_obj(now)[:16] if now is not None else None}
            found[(subj, DOWNGRADE)] = (DOWNGRADE, "escalate", subj,
                           f"{subj}: after the revision returned for {code} (v{content['anchor_version']}), the agent "
                           f"lowered its own label ({what}); the block would lift by relabelling alone. C-2b "
                           "(user-confirmed, candidate rule): B1 needs a person's accept naming this issue "
                           "(a bulk accept does not clear it"
                           + (f"; a simulated confirmation is refused, the DRs carry {'/'.join(cats)}" if cats else "")
                           + "); A records it unresolved", False, content, [])
    return [found[k] for k in sorted(found)]


def _v1_lowered(base: dict, env: dict, rid: str, config: dict | None) -> list:
    """Engine 0.26.0 (C-10): category-4 assumptions of `rid` in `base` that are lower (or gone) in `env`."""
    from . import r3_gov
    was = r3_gov.categories_of(base, config).get(rid) or {}
    now = r3_gov.categories_of(env, config).get(rid) or {}
    out = []
    for aid, cat in sorted((was.get("assumptions") or {}).items()):
        if cat != 4:
            continue
        new = (now.get("assumptions") or {}).get(aid)
        if new is None:
            out.append(f"{aid}: category 4 -> removed")
        elif new < 4:
            out.append(f"{aid}: category 4 -> {new}")
    return out


def downgrade_tags(stage: str, env: dict | None, subject: str, config: dict | None) -> list:
    """The mandatory review categories (safety / privacy / accessibility) on the DRs of a downgrade subject."""
    if stage != "stage2" or not env:
        return []
    sides = _roof_sides(subject) or {subject}
    on = set(r3_audit.params(config)["material_tag_categories"])
    return sorted({t.get("category") for t in env.get("mandatory_review_tags") or []
                   if isinstance(t, dict) and t.get("requirement_id") in sides} & on)


# ---------------------------------------------------------------- D04 conditional termination
def d04(history: list, config: dict | None) -> dict:
    """history = [{round, content_sha, open: [issue keys]}] oldest first (round 0 = the initial version's check).
    T01 pass when nothing is open; T03 when the content returns to a state older than the previous round; T02 when
    one error stays open over `stagnation_rounds` consecutive revisions and (by default) no other error was resolved;
    the development safety stop after `dev_round_cap` revisions. Otherwise continue."""
    p = r3_audit.params(config)
    last = history[-1]
    if not last["open"]:
        return {"decision": "T01", "keys": [], "reason": "every necessary condition passes"}
    if p["cycle_detection"] and len(history) >= 3 and last["content_sha"] != history[-2]["content_sha"] and \
            last["content_sha"] in {h["content_sha"] for h in history[:-2]}:
        back = next(h["round"] for h in history[:-2] if h["content_sha"] == last["content_sha"])
        return {"decision": "T03", "keys": list(last["open"]),
                "reason": f"round {last['round']} returns to the content of round {back} (version cycle)"}
    n = p["stagnation_rounds"]
    if len(history) >= n + 1:
        window = history[-(n + 1):]
        stuck = set(window[0]["open"])
        for h in window[1:]:
            stuck &= set(h["open"])
        progress = set(window[-1]["open"]) < set(window[0]["open"])
        if stuck and not (p["stagnation_requires_no_other_progress"] and progress):
            return {"decision": "T02", "keys": sorted(stuck),
                    "reason": f"{sorted(stuck)} unresolved over {n} consecutive revision rounds without other progress"}
    if len(history) - 1 >= p["dev_round_cap"]:
        return {"decision": "T07_dev_cap", "keys": list(last["open"]),
                "reason": f"development safety stop after {p['dev_round_cap']} revision rounds (not the R-2 limit)"}
    return {"decision": "continue", "keys": list(last["open"]), "reason": "open issues; the last revision progressed"}


STOP_OF = {"T02": "d04_stagnation", "T03": "d04_cycle", "T07_dev_cap": "d04_dev_cap",
           "S1": "d04_semantic_cycle", "BUDGET": "d04_budget"}  # engine 0.26.0 (C-8, A)


# ---------------------------------------------------------------- A2 labels
def r3_status(item: dict) -> str:
    """The R3 label of one issue-registry item (A2). A disappeared warning is never a verified fix."""
    if item.get("code") == "R3_CONFLICT_ADJUDICATED":  # engine 0.26.0 (C-11): the conflict stays, adjudicated
        return "adjudicated"
    if item.get("status") == "closure_unverified":
        return "disappeared_unverified"
    if item.get("status") == "resolved_verified" and item.get("lifecycle_state") == "VERIFIED_RESOLVED":
        return "verified_corrected"
    if ((item.get("triage") or {}).get("triage")) == "design_assumption" and item.get("status") == "unresolved":
        return "pending_prototype"
    st = LIFECYCLE_TO_R3.get(item.get("lifecycle_state") or "OPEN", "unresolved")
    if st == "unresolved" and item.get("status") == "unresolved":
        return "waiting_human" if item.get("open_request") else ("pending_revision" if item.get("severity") == "return"
                                                                 else "unresolved")
    return st


def ledger_records(ledger: dict, final_state: str) -> list[dict]:
    """X05 issue_records from condition A's self-check ledger {stage: {history, issues}}: an issue fixed by a changed
    subject and absent at the next self-check plus hard validation is verified; one that vanished while its subject
    stayed the same is a disappearance, never a fix (R10). Engine 0.28.0 (R-A1): an issue A handed over with stays
    unresolved, non-blocking, with the handover rule as its exception basis (never a person's acceptance)."""
    rows = []
    for stage, led in sorted((ledger or {}).items()):
        hist = led.get("history") or []
        meta = led.get("issues") or {}
        handed = {x["issue_key"]: x for x in ((led.get("handover") or {}).get("limitations") or [])}
        gone = set((led.get("handover") or {}).get("excluded") or [])  # engine 0.33.0 (R-A2)
        for key in sorted({k for h in hist for k in h["open"]}):
            rounds = [h for h in hist if key in h["open"]]
            first, last_open = rounds[0], rounds[-1]
            later = [h for h in hist if h["round"] > last_open["round"]]
            m = meta.get(key) or {}
            ho = handed.get(key) if not later else None
            if not later:
                status = "unresolved" if final_state in TERMINAL else "pending_revision"
                rv, vref, res = None, None, None
                if ho:
                    res = f"handed over as an unresolved limitation (tier {ho['tier']}); not corrected"
                    if ho.get("subject") in gone and ho["tier"] == "T2":
                        res += "; the item is excluded from the calculations and stays in the record"
            else:
                nxt = later[0]
                subj_before = (last_open.get("subjects") or {}).get(key)
                subj_after = (nxt.get("subjects") or {}).get(key)
                fixed = subj_before is None or subj_before != subj_after or last_open["content_sha"] != nxt["content_sha"]
                status = "verified_corrected" if fixed else "disappeared_unverified"
                rv, vref = f"{STAGE_KEYS[stage]}@v{nxt['version']}", f"self_check round {nxt['round']}"
                res = "not detected by the self-check and the shared validation after the revision" if fixed else \
                    "no longer reported although the subject is unchanged"
            rows.append({"issue_id": sha256_obj(key)[:16], "status": status,
                         "original_version": f"{STAGE_KEYS[stage]}@v{first['version']}", "revised_version": rv,
                         "verification_ref": vref, "blocking": m.get("severity") != "info" and not ho,
                         "reason": (m.get("message") or key)[:500], "original_problem": m.get("message"),
                         "evidence_ids": list(m.get("evidence_ids") or []), "affected_ids": [m.get("subject")] if
                         m.get("subject") else [], "severity": m.get("severity"),
                         "responsible_role": "single_llm", "authorized_scope": "self-check revision (R04, A)",
                         "verified_by": "single_llm self-check + shared validation" if status == "verified_corrected"
                         else None, "verification_result": res, "exception_basis": ho["basis"] if ho else None})
    return rows


def registry_records(registry: dict) -> list[dict]:
    """X05 issue_records from the engine's issue registry of a B1 run (A2 labels)."""
    rows = []
    for it in registry.get("items") or []:
        st = r3_status(it)
        rows.append({"issue_id": str(it.get("issue_id")), "status": st,
                     "original_version": str(it.get("gate") or "?") + ":" + str(it.get("first_seen") or "?"),
                     "revised_version": None, "verification_ref": (it.get("revalidation") or {}).get("ref"),
                     "blocking": bool(it.get("blocking")), "reason": str(it.get("problem") or it.get("message")
                                                                         or it.get("code"))[:500],
                     "original_problem": it.get("problem") or it.get("message"),
                     "evidence_ids": list(it.get("evidence_ids") or []),
                     "affected_ids": list(it.get("affected_ids") or []), "severity": it.get("severity"),
                     "responsible_role": it.get("responsible_role"), "authorized_scope": None,
                     "verified_by": "quality_checker" if st == "verified_corrected" else None,
                     "verification_result": (it.get("lifecycle") or {}).get("reason"),
                     "exception_basis": "human decision" if st == "approved_exception" else None})
    return rows


# ---------------------------------------------------------------- R10 release status
RESEARCH_OUTPUT_ZH = ("研究用輸出：本系統是早期設計決策支援系統，品質屋是供研究者與專家評估的研究產出，不代表產品已通過安全驗證"
                      "或具備部署資格；未解決的安全問題與隔離項目已逐項標記，沒有任何項目被宣稱已通過安全審查")


def safety_open_items(reviews: list, isolated: list | None) -> dict:
    """Engine 0.36.0 (RESEARCH-OUTPUT RULE, researcher direction 2026-12-15): every unresolved safety item of a run.
    They are MARKED in the release record and in every output; they never block the research output."""
    pend = [f"{r['requirement_id']}:{r['category']}" for r in reviews if r["status"] in ("pending", "stale")]
    blk = [f"{r['requirement_id']}:{r['category']}" for r in reviews if r["status"] == "block"]
    iso = [str(x.get("id")) for x in isolated or []]
    inval = [{"review_id": h["review_id"], "requirement_id": r["requirement_id"], "category": r["category"],
              "correction_id": h.get("invalidation_id")}
             for r in reviews for h in r.get("history") or [] if h.get("invalidated")]
    return {"reviews_pending": pend, "reviews_blocked": blk, "isolated": iso, "invalidated_records": inval,
            "any": bool(pend or blk or iso)}


def release(condition: str, state: dict, reviews: list, config: dict | None, simulated: bool,
            calc_verified: bool | None) -> dict:
    """Release record of one run (R10). `state` = the run's status, phase, done steps and stop record; `reviews` =
    safety_review.states(); analysis completeness, product validation and formal eligibility are kept apart.

    Engine 0.36.0 (RESEARCH-OUTPUT RULE, researcher direction 2026-12-15): a mandatory safety review, a `block` outcome
    and an isolated mandatory (T1 / T4) item no longer block the research output. A finished run whose calculation is
    not invalid is `complete`; the unresolved safety items are listed in `safety_open` and `safety_notice`, are marked
    in the PDF, the workbook and X05, and never read as a passed review. The calculation-validity condition (an
    independent verification that failed) is unchanged."""
    status = state.get("status")
    stop = state.get("stop") or {}
    safety_open = safety_open_items(reviews, state.get("a_isolated"))
    reasons = []
    if status == "completed":
        if calc_verified is False:
            analysis = "blocked"
            reasons.append("independent calculation verification failed")
        else:
            analysis = "complete"
    elif status == "stopped":
        legal = bool(state.get("legal_stages"))
        analysis = "partial" if legal and stop.get("reason") != "safety_review_block" else "blocked"
        reasons.append(f"stopped: {stop.get('reason')} ({stop.get('detail') or ''})".strip())
    elif status == "failed":
        analysis = "blocked"
        reasons.append(f"failed: {state.get('error') or state.get('failed_stage')}")
    else:
        analysis = "in_progress"
        reasons.append(f"run is {status}")
    formal = ["evaluation_mode DEVELOPMENT"] if (config or {}).get("evaluation_mode") != "FORMAL" else []
    formal.append(f"candidate rules {r3_audit.ruleset_id(config)} not frozen")  # 0.26.1: the run's own ruleset
    if simulated:
        formal.append("contains SIMULATED_PARTICIPANT_RATINGS values"
                      if (config or {}).get("rating_input_mode") == "independent_mean_v1"
                      else "contains SIMULATED_USER_CONSENSUS values")
    sim_reviews = [r for r in reviews if r.get("simulated")]  # engine 0.23.4 (RD-R3-SIMREVIEW-20261201)
    if sim_reviews:
        formal.append(f"{len(sim_reviews)} mandatory safety review(s) are SIMULATED_SAFETY_REVIEW values, not a named "
                      "reviewer's review")
    # engine 0.30.0 (O-P3-02): counted over EVERY record of the chains, so a test or simulated record that was later
    # superseded still labels the release
    kinds = [h.get("record_kind") for r in reviews for h in r.get("history") or []]
    test_n, sim_n = kinds.count("TEST_FIXTURE"), kinds.count("SIMULATED")
    test_reviews = ["x"] * test_n
    if test_n:
        formal.append(f"{test_n} mandatory review record(s) are ENGINEERING TEST ONLY, not a review by any person")
    summary = {"cleared_blocks": sum(1 for r in reviews if r.get("basis") in ("cleared_by_re_review",
                                                                               "cleared_by_text_change")),
               "confirmed_blocks": sum(1 for r in reviews if r.get("block_confirmed")),
               "test_fixture_records": test_n, "simulated_records": sim_n, "records_total": len(kinds)}
    if safety_open["any"]:
        formal.append("unresolved safety items are marked, not reviewed or cleared (research output; not safety-verified)")
    return {"condition": condition, "analysis_status": analysis, "reasons": reasons,
            "research_output": True, "safety_open": safety_open, "safety_notice": RESEARCH_OUTPUT_ZH,
            "mandatory_review_summary": summary, "contains_review_test_fixture": bool(test_reviews),
            "simulated_mandatory_reviews": len(sim_reviews),
            "a_handover_limitations": list(state.get("a_handover") or []),  # engine 0.28.0 (R-A1); [] for B1
            "a_handover_excluded": list(state.get("a_excluded") or []),  # engine 0.33.0 (R-A2); [] otherwise
            "a_handover_isolated": list(state.get("a_isolated") or []),  # engine 0.34.0 (R-A2); [] otherwise
            "ranks_publishable": analysis == "complete",
            "legal_stages": list(state.get("legal_stages") or []), "stop": stop or None,
            "product_validation": "not_validated",
            "formal_eligibility": {"eligible": False, "reasons": formal},
            "mandatory_reviews": reviews,
            "note": "analysis completeness, product validation and formal eligibility are separate (R10); a "
                    "partial or blocked run shows no ranking as complete"}
