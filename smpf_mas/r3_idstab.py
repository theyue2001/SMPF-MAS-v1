"""Engine 0.44.0: rule IDS1 - identifier stability of the user requirements (UR, stage 1) and the design requirements (DR,
stage 2) across the regeneration cycles of a run (researcher's instruction of 2026-12-17, DEVELOPMENT, opt-in; config key
`r3_id_stability: "IDS1"`, with `r3_ruleset: "v3"`). One rule for condition A and condition B1 alike (same packets, same program
checks); a config without the key behaves exactly as engine 0.43.0.

Why (root cause RC2 of the 2026-12-17 G1 record): after a regeneration the agent renumbered the URs, so every check keyed by
(UR id, evidence id) - above all P-4, the removed-counterevidence check - compared different needs under one id and reported
counterevidence as removed that had only moved. The agent rules asked for stable ids, but nothing checked it.

The check is deterministic and reads only structured fields (ids, evidence ids, linked ids, the revision log); it never judges
wording and it never changes a domain output. For every item id (a UR id in stage 1, a DR id in stage 2) it compares the new
version with the version it revises and with the registry of every id any earlier version of the run used:

  R3_ID_DUPLICATE      (return)  the same id names two items of one output.
  R3_ID_REASSIGNED     (return)  an id that an earlier version used for an item with certain evidence (a DR: evidence and linked
                                 URs) now names an item whose evidence has nothing in common with it - the id was given to a
                                 different item - and nothing logs the change.
  R3_ID_RENUMBERED     (return)  an id of the revised version vanished while a never-used id carries at least half of its
                                 evidence, and nothing logs or names the change.
  R3_ID_EVIDENCE_UNKNOWN (return) an item cites an Evidence ID the case does not have (a wrong evidence mapping).
  R3_ID_LINK_BROKEN    (return)  stage 2: a DR or a relation row names a UR that is not an approved UR; stage 3: an assessment
                                 names a DR that is not an approved DR (the trace UR - DR - relation - SOC breaks).
  R3_ID_EVIDENCE_SET_CHANGED (info) the id keeps naming the same item (some evidence in common), but its evidence set changed:
                                 a diagnostic warning with the counts, never a failure.
  R3_ID_DROPPED        (info)    an id of the revised version is gone and nothing took it over, unlogged: a diagnostic.
  R3_ID_REVISION_LOGGED (info)   a reassignment / renumbering / drop that the revision log (or an integration note) explains
                                 with a cited Evidence ID: a legitimate, evidence-supported, logged revision.

A change is LEGITIMATE when the revision log (RLOG1 entry `subject`, `reason`; A's `revision_log` entry `note`) or the item's own
`integration_note` names the id and the log text cites an Evidence ID of the item (old or new). The check never forbids a legitimate
revision; it only makes an unlogged one visible and sends it back to the domain agent inside the existing budgets. The return-severity
findings are not waivable; none of them is a person's confirmation step.

`id_registry()` is also the input the agent gets with a regeneration (`inputs.id_registry`: ids, active / retired, evidence ids;
no wording), so a retired id is never offered again. No formula, scale, weight, ranking, budget, round or gate is added or changed.
"""
from __future__ import annotations

import re

CONFIG_KEY = "r3_id_stability"
RULE_ID = "IDS1"
DUPLICATE = "R3_ID_DUPLICATE"
REASSIGNED = "R3_ID_REASSIGNED"
RENUMBERED = "R3_ID_RENUMBERED"
EVIDENCE_UNKNOWN = "R3_ID_EVIDENCE_UNKNOWN"
LINK_BROKEN = "R3_ID_LINK_BROKEN"
SET_CHANGED = "R3_ID_EVIDENCE_SET_CHANGED"
DROPPED = "R3_ID_DROPPED"
LOGGED = "R3_ID_REVISION_LOGGED"
TRACE_BROKEN = "R3_ID_TRACE_BROKEN"      # engine 0.44.0 (G4): a link of the final trace does not hold
TRACE_CHECKED = "R3_ID_TRACE_CHECKED"    # engine 0.44.0 (G4): the counts of the chain that was checked (info)
RETURN_CODES = (DUPLICATE, REASSIGNED, RENUMBERED, EVIDENCE_UNKNOWN, LINK_BROKEN, TRACE_BROKEN)
INFO_CODES = (SET_CHANGED, DROPPED, LOGGED, TRACE_CHECKED)
CODES = RETURN_CODES + INFO_CODES
CARRY_SHARE = 0.5  # a never-used id that carries at least this share of a vanished id's evidence continues it
_EV = re.compile(r"\bE\d{3,}\b")


def enabled(config: dict | None) -> bool:
    from . import r3_gov, rules_r3
    return bool(config) and config.get(CONFIG_KEY) == RULE_ID and rules_r3.is_r3(config) and r3_gov.is_v1(config)


def enabled_tag(config: dict | None) -> bool:
    """Only an IDS1 config gives its packets the rule tag `+IDS1` (prompts/rules_r3_ids1.md); every other config keeps its
    packets byte for byte."""
    return enabled(config)


def _f(code, sev, subj, msg, content=None, eids=()):
    return (code, sev, subj, f"[IDS1 identifier stability] {msg}", False, content, sorted(set(eids)))


def _ids(x) -> set:
    return {i for i in x if isinstance(i, str)} if isinstance(x, (list, tuple, set)) else set()


def items_of(stage: str, env: dict | None) -> list:
    """[(id, signature set, record)] of an output: stage 1 = needs (signature = evidence ids), stage 2 = requirements
    (signature = evidence ids + linked UR ids). The signature is what an id is anchored to."""
    out = []
    env = env if isinstance(env, dict) else {}
    if stage == "stage1":
        for n in env.get("needs") or []:
            if isinstance(n, dict) and isinstance(n.get("need_id"), str):
                out.append((n["need_id"], _ids(n.get("evidence_ids")), n))
    else:
        for r in env.get("requirements") or []:
            if isinstance(r, dict) and isinstance(r.get("requirement_id"), str):
                out.append((r["requirement_id"], _ids(r.get("evidence_ids")) | _ids(r.get("linked_need_ids")), r))
    return out


def registry(stage: str, versions: list) -> dict:
    """{id: {"first": v, "last": v, "active": bool, "signature": [...], "ever": [...]}} from every earlier version
    ([(version, env)] in order). `signature` is that of the last version that used the id."""
    reg: dict = {}
    last_v = versions[-1][0] if versions else None
    for ver, env in versions:
        seen = set()
        for i, sig, _rec in items_of(stage, env):
            if i in seen:
                continue
            seen.add(i)
            e = reg.setdefault(i, {"first": ver, "last": ver, "ever": set(), "signature": set(), "active": False})
            e["last"], e["signature"] = ver, set(sig)
            e["ever"] |= set(sig)
    for i, e in reg.items():
        e["active"] = e["last"] == last_v
    return reg


def packet_registry(stage: str, versions: list) -> list:
    """The agent's view of the registry (no wording): ids, active / retired, evidence ids."""
    reg = registry(stage, versions)
    return [{"id": i, "status": "active" if e["active"] else "retired", "evidence_ids": sorted(x for x in e["signature"]
             if not x.startswith(("UR", "DR"))), **({"linked_need_ids": sorted(x for x in e["signature"] if x.startswith("UR"))}
             if stage == "stage2" else {}), "first_version": e["first"], "last_version": e["last"]}
            for i, e in sorted(reg.items())]


def _log_texts(env: dict | None) -> list:
    out = []
    for x in (env or {}).get("revision_log") or []:
        if isinstance(x, dict):
            if x.get("engine_status") == "rejected":
                continue  # RLOG1: an entry the engine rejected explains nothing
            out.append(" ".join(str(x.get(k) or "") for k in ("subject", "reason", "note", "issue_key", "field")))
    return out


def _note_texts(stage: str, env: dict | None) -> list:
    if stage != "stage1":
        return []
    return [str(d.get("integration_note") or "") for d in (env or {}).get("ur_details") or [] if isinstance(d, dict)]


def _word(i: str, text: str) -> bool:
    return bool(re.search(rf"(?<![A-Za-z0-9]){re.escape(i)}(?![A-Za-z0-9])", text))


def _explained(stage: str, ids: set, evidence: set, env: dict | None) -> bool:
    """A log entry (or an integration note) names one of `ids` and the log text cites an Evidence ID of `evidence`."""
    for t in _log_texts(env) + _note_texts(stage, env):
        if any(_word(i, t) for i in ids) and (_ev_in(t) & evidence):
            return True
    return False


def _ev_in(text: str) -> set:
    return set(_EV.findall(text))


def _evid(sig: set) -> set:
    return {x for x in sig if _EV.fullmatch(x)}


def check(stage: str, new: dict | None, prev: dict | None, reg: dict, known_evidence: set | None = None,
          active_needs: set | None = None) -> list:
    """The identifier-stability findings of `new` (the stage output under check) against `prev` (the version it revises; None
    for a first version) and `reg` (registry of every earlier version). Each finding is the engine's usual tuple
    (code, severity, subject, message, waivable, content, evidence_ids). `known_evidence` = every Evidence ID of the case;
    `active_needs` (stage 2) = the approved UR ids."""
    out = []
    nitems = items_of(stage, new)
    counts: dict = {}
    for i, _sig, _r in nitems:
        counts[i] = counts.get(i, 0) + 1
    for i, c in sorted(counts.items()):
        if c > 1:
            out.append(_f(DUPLICATE, "return", i, f"{i} names {c} items of the same output: every id names one item", {"id": i}))
    new_sig = {}
    for i, sig, _r in nitems:
        new_sig.setdefault(i, set(sig))
    if known_evidence is not None:
        for i, sig, _r in nitems:
            bad = sorted(e for e in _evid(sig) if e not in known_evidence)
            if bad:
                out.append(_f(EVIDENCE_UNKNOWN, "return", i, f"{i} cites {bad}, which are not Evidence IDs of this case "
                              "(a wrong evidence mapping)", {"id": i, "unknown": bad}, bad))
    if stage == "stage2" and active_needs is not None:
        for i, sig, r in nitems:
            linked = sorted(x for x in sig if x.startswith("UR"))
            rel = sorted({str(x.get("need_id")) for x in (r.get("relations") or []) if isinstance(x, dict)
                          and x.get("need_id") is not None})
            bad = sorted((set(linked) | set(rel)) - set(active_needs))
            if bad:
                out.append(_f(LINK_BROKEN, "return", i, f"{i} is linked to {bad}, which are not approved URs: the trace "
                              "UR - DR - relation is broken", {"id": i, "unknown_urs": bad}))
    prev_sig = {i: set(s) for i, s, _r in items_of(stage, prev)} if isinstance(prev, dict) else {}
    for i, sig in new_sig.items():
        old = prev_sig.get(i)
        retired = False
        if old is None and i in reg and not reg[i]["active"]:
            old, retired = set(reg[i]["signature"]), True  # an id an earlier version retired
        if not old or not sig:
            continue
        common = old & sig
        e_old, e_new = _evid(old), _evid(sig)
        if not common:
            moved = sorted(j for j, s in new_sig.items() if j != i and (old & s))
            if _explained(stage, {i} | set(moved), e_old | e_new, new):
                out.append(_f(LOGGED, "info", i, f"{i}: evidence set replaced; the revision log explains it with cited "
                              "evidence (a legitimate, logged revision)", {"id": i, "moved_to": moved}, e_old | e_new))
            else:
                out.append(_f(REASSIGNED, "return", i, f"{i} named an item with evidence {sorted(e_old)} in an earlier version; "
                              f"it now names an item with evidence {sorted(e_new)} and nothing in common"
                              f"{' (the earlier evidence is now under ' + ', '.join(moved) + ')' if moved else ''}"
                              ". Keep the id with the item it named, give the new item an unused id, or explain the change "
                              "in the revision log with the Evidence IDs",
                              {"id": i, "was": sorted(e_old), "now": sorted(e_new), "moved_to": moved,
                               "reused_retired_id": retired}, e_old | e_new))
        elif old != sig:
            add, rem = sorted(sig - old), sorted(old - sig)
            out.append(_f(SET_CHANGED, "info", i, f"{i}: evidence set changed (+{len(add)} / -{len(rem)}); the id still "
                          "names the same item (diagnostic, not a failure)", {"id": i, "added": add, "removed": rem},
                          _evid(set(add) | set(rem))))
    if isinstance(prev, dict):
        for i, old in sorted(prev_sig.items()):
            if i in new_sig or not old:
                continue
            fresh = sorted(j for j, s in new_sig.items() if j not in reg and old and len(old & s) / len(old) >= CARRY_SHARE)
            if _explained(stage, {i} | set(fresh), _evid(old) | set().union(*[_evid(new_sig[j]) for j in fresh]) if fresh
                          else _evid(old), new):
                out.append(_f(LOGGED, "info", i, f"{i} left the output; the revision log / integration note explains it "
                              "with cited evidence (a legitimate, logged revision)", {"id": i, "continued_by": fresh},
                              _evid(old)))
            elif fresh:
                out.append(_f(RENUMBERED, "return", i, f"{i} of the revised version vanished and the unused id(s) "
                              f"{', '.join(fresh)} carry its evidence: the item was renumbered. Keep {i} for it, or "
                              "explain the change in the revision log with the Evidence IDs",
                              {"id": i, "continued_by": fresh}, _evid(old)))
            else:
                out.append(_f(DROPPED, "info", i, f"{i} of the revised version is gone and nothing took it over; no log "
                              "entry explains it (diagnostic)", {"id": i}, _evid(old)))
    return out


def soc_findings(soc_env: dict | None, active_drs: set) -> list:
    """Stage 3: an assessment that names a DR which is not an approved DR (the DR - SOC trace breaks)."""
    out = []
    for a in (soc_env or {}).get("assessments") or []:
        rid = a.get("requirement_id") if isinstance(a, dict) else None
        if isinstance(rid, str) and active_drs and rid not in active_drs:
            out.append(_f(LINK_BROKEN, "return", rid, f"a SOC assessment names {rid}, which is not an approved DR: the trace "
                          "DR - SOC is broken", {"id": rid}))
    return out


def g4_trace(needs: list, reqs: list, calc2: dict | None, calc3: dict | None, pri: dict | None,
             known_evidence: set | None) -> list:
    """Engine 0.44.0 (G4): the deterministic end-to-end trace Evidence ID - UR - DR - QFD relation - SOC evaluation - final
    prioritization, over the approved URs (`needs`), the approved DRs (`reqs`), the QFD calculation (`calc2`), the SOC calculation
    (`calc3`) and the prioritization (`pri`). It reads ids, evidence ids and the recorded relation strengths only: no wording, no
    recomputation of any formula (the independent calculation verification does that) and no LLM. Every break is a return finding
    (R3_ID_TRACE_BROKEN, or the stage 1 / 2 code that names the same break); the counts of the chain come back as one info finding."""
    out = []
    urs = {n.get("need_id"): _ids(n.get("evidence_ids")) for n in needs or [] if isinstance(n, dict)}
    drs = {r.get("requirement_id"): r for r in reqs or [] if isinstance(r, dict)}
    known = known_evidence if known_evidence else None
    for owner, ev in [(i, e) for i, e in urs.items()] + [(i, _ids(r.get("evidence_ids"))) for i, r in drs.items()]:
        bad = sorted(e for e in ev if known is not None and e not in known)
        if bad:
            out.append(_f(EVIDENCE_UNKNOWN, "return", owner, f"{owner} cites {bad}, which are not Evidence IDs of this case",
                          {"id": owner, "unknown": bad}, bad))
    cells = {}
    for i, r in sorted(drs.items(), key=lambda kv: str(kv[0])):
        linked = _ids(r.get("linked_need_ids"))
        rel = {}
        for x in r.get("relations") or []:
            if isinstance(x, dict) and x.get("need_id") is not None:
                rel[str(x["need_id"])] = x.get("strength")
        bad = sorted((linked | set(rel)) - set(urs))
        if bad:
            out.append(_f(TRACE_BROKEN, "return", i, f"{i} is linked or related to {bad}, which are not approved URs "
                          "(UR - DR trace)", {"id": i, "link": "UR-DR", "unknown_urs": bad}))
        cells[i] = rel
    c2 = calc2 if isinstance(calc2, dict) else {}
    act2 = [x for x in c2.get("active_requirement_ids") or []]
    for i in sorted(set(act2) - set(drs), key=str):
        out.append(_f(TRACE_BROKEN, "return", i, f"the QFD calculation uses {i}, which is not an approved DR "
                      "(DR - QFD trace)", {"id": i, "link": "DR-QFD"}))
    for row in c2.get("relations_used") or []:
        if not isinstance(row, dict):
            continue
        n, d, v = row.get("need_id"), row.get("requirement_id"), row.get("strength")
        if n not in urs or d not in drs:
            out.append(_f(TRACE_BROKEN, "return", str(d), f"the QFD relation {n} x {d} names an id that is not an approved UR / "
                          "DR (UR - DR - QFD trace)", {"id": d, "link": "QFD-relation", "need_id": n}))
        elif cells.get(d, {}).get(n) != v:
            out.append(_f(TRACE_BROKEN, "return", str(d), f"the QFD relation {n} x {d} ({v}) differs from the approved DR's own "
                          f"relation row ({cells.get(d, {}).get(n)})", {"id": d, "link": "QFD-relation", "need_id": n}))
    for n in sorted(set(c2.get("need_ids") or []) - set(urs), key=str):
        out.append(_f(TRACE_BROKEN, "return", str(n), f"the QFD calculation uses {n}, which is not an approved UR",
                      {"id": n, "link": "UR-QFD"}))
    c3 = calc3 if isinstance(calc3, dict) else {}
    soc_ids = set((c3.get("s") or {})) | set((c3.get("ratings") or {}))
    for i in sorted(soc_ids - set(drs), key=str):
        out.append(_f(TRACE_BROKEN, "return", i, f"the SOC calculation evaluates {i}, which is not an approved DR "
                      "(DR - SOC trace)", {"id": i, "link": "DR-SOC"}))
    for i in sorted(set(c3.get("active_requirement_ids") or []) - set(act2), key=str):
        out.append(_f(TRACE_BROKEN, "return", i, f"{i} is evaluated in SOC but is not in the QFD calculation (QFD - SOC trace)",
                      {"id": i, "link": "QFD-SOC"}))
    rows = [r for r in (pri or {}).get("requirements") or [] if isinstance(r, dict)]
    seen: dict = {}
    for r in rows:
        seen[r.get("requirement_id")] = seen.get(r.get("requirement_id"), 0) + 1
    for i, c in sorted(seen.items(), key=lambda kv: str(kv[0])):
        if c > 1:
            out.append(_f(DUPLICATE, "return", str(i), f"{i} appears {c} times in the final prioritization", {"id": i}))
        if i not in drs:
            out.append(_f(TRACE_BROKEN, "return", str(i), f"the prioritization ranks {i}, which is not an approved DR "
                          "(DR - prioritization trace)", {"id": i, "link": "DR-prioritization"}))
        elif soc_ids and i not in soc_ids:
            out.append(_f(TRACE_BROKEN, "return", str(i), f"the prioritization ranks {i}, which has no SOC evaluation "
                          "(SOC - prioritization trace)", {"id": i, "link": "SOC-prioritization"}))
    for i in sorted(set(c2.get("q") or {}) - set(seen), key=str):
        out.append(_f(TRACE_BROKEN, "return", str(i), f"{i} has a QFD value but is missing from the final prioritization",
                      {"id": i, "link": "QFD-prioritization"}))
    n_rel = len(c2.get("relations_used") or [])
    out.append(_f(TRACE_CHECKED, "info", "stage4", f"trace checked: {len(urs)} URs, {len(drs)} DRs, {n_rel} QFD relations, "
                  f"{len(soc_ids)} SOC evaluations, {len(seen)} prioritized DRs", {
                      "urs": len(urs), "drs": len(drs), "relations": n_rel, "soc": len(soc_ids), "ranked": len(seen)}))
    return out


def context_impact(prev: dict | None, new: dict | None, needs: list, evidence: list) -> dict:
    """Engine 0.44.0: after a controlled context-analysis re-execution, is the downstream need output materially affected?
    Deterministic and structural (no wording is read, no threshold): `needs` = the current URs, `evidence` = the case evidence
    (each item's context_id). A UR relies on the contexts of the evidence it cites. The need structurer is re-executed only when
    (a) a context a UR relies on gained / lost evidence or disappeared, (b) an Evidence ID a UR cites is newly excluded, or
    (c) a conflict / data gap that names a cited Evidence ID or a relied-on context was ADDED (a removed one is only
    counted: the revision resolved it), or the context status changed. A reworded summary alone is reported (`reworded`) but does not by itself re-run the needs: the independent
    QC inspects the revised context output against the needs and returns any need it no longer supports through the normal route."""
    prev, new = prev if isinstance(prev, dict) else {}, new if isinstance(new, dict) else {}
    ctx_of = {e.get("evidence_id"): e.get("context_id") or "UNSPECIFIED" for e in evidence or [] if isinstance(e, dict)}
    cited = set()
    for n in needs or []:
        if isinstance(n, dict) and n.get("status") != "abstain":
            cited |= _ids(n.get("evidence_ids"))
    relied = {ctx_of[e] for e in cited if e in ctx_of}

    def groups(env):
        return {c.get("context_id"): (set(c.get("evidence_ids") or []), c.get("summary"))
                for c in env.get("context_summaries") or [] if isinstance(c, dict)}
    a, b = groups(prev), groups(new)
    reasons, reworded = [], []
    for cid in sorted(relied, key=str):
        if cid not in b or cid not in a or a[cid][0] != b[cid][0]:
            reasons.append({"reason": "context_evidence_changed", "context_id": cid})
        elif a[cid][1] != b[cid][1]:
            reworded.append(cid)
    def _excl(env):
        return {x.get("evidence_id") if isinstance(x, dict) else x for x in env.get("excluded_evidence") or []}
    for e in sorted((_excl(new) - _excl(prev)) & cited):
        reasons.append({"reason": "cited_evidence_excluded", "evidence_id": e})
    def _keys(env, field):
        import json
        return {json.dumps(x, sort_keys=True, ensure_ascii=False) for x in env.get(field) or []}
    resolved = 0
    for field in ("conflicts", "data_gaps"):
        resolved += len(_keys(prev, field) - _keys(new, field))   # an entry the revision removed: reported, never a reason
        for t in sorted(_keys(new, field) - _keys(prev, field)):
            hit = (_ev_in(t) & cited) | {c for c in relied if c != "UNSPECIFIED" and c in t}
            if hit:
                reasons.append({"reason": f"{field}_added", "touches": sorted(hit)})
    if prev.get("status") != new.get("status"):
        reasons.append({"reason": "context_status_changed", "from": prev.get("status"), "to": new.get("status")})
    return {"material": bool(reasons), "reasons": reasons, "reworded_contexts": reworded,
            "relied_contexts": sorted(relied, key=str), "removed_entries": resolved}


def registry_input(config: dict | None, mem, key: str, stage: str) -> list | None:
    """`inputs.id_registry` of a revision packet: every earlier version of the stage output, as the agent's view of the
    registry; None when the run does not use IDS1 (the packet stays as before)."""
    if not enabled(config):
        return None
    latest = mem.latest_version(key) or 0
    versions = [(v, mem.get(key, v)) for v in range(1, latest + 1)]
    versions = [(v, e) for v, e in versions if isinstance(e, dict)]
    return packet_registry(stage, versions) if versions else None


def run_check(config: dict | None, stage: str, env: dict, version, get, evidence, active_needs=None) -> list:
    """The IDS1 findings of the stage output `env` (stored as `version`; `get(key, version)` reads the run's memory) - the one
    entry point B1's checker and A's self-check both call. The revised version is the one the output's own
    `r3_revision_scope.base_ref` names, else the version before it; the registry covers every version below `version`."""
    from . import r3_lifecycle
    if not enabled(config) or not isinstance(env, dict) or not version:
        return []
    key = r3_lifecycle.STAGE_KEYS[stage]

    class _M:  # a tiny adapter so versions_before can read through `get`
        @staticmethod
        def get(k, v):
            return get(k, v)

    vers = versions_before(_M, key, version)
    base = ((env.get("r3_revision_scope") or {}).get("base_ref") or {})
    bv = base.get("version") if isinstance(base, dict) and base.get("key") == key else None
    prev = next((e for v, e in vers if v == bv), None) if bv else (vers[-1][1] if vers else None)
    known = {e.get("evidence_id") for e in evidence or [] if isinstance(e, dict)} or None
    return check(stage, env, prev, registry(stage, vers), known, active_needs)


def versions_before(mem, key: str, version: int) -> list:
    """[(version, output)] of every stored version of `key` below `version` (the registry of the output under check)."""
    out = []
    for v in range(1, int(version or 1)):
        e = mem.get(key, v)
        if isinstance(e, dict):
            out.append((v, e))
    return out


def summarize(found: list) -> dict:
    """The record kept in the gate report summary (ids and counts only)."""
    by: dict = {}
    for c, _s, subj, _m, _w, _ct, _e in found:
        by.setdefault(c, []).append(subj)
    return {"rule": RULE_ID, "findings": {c: sorted(set(v)) for c, v in sorted(by.items())},
            "blocking": sum(len(v) for c, v in by.items() if c in RETURN_CODES),
            "diagnostic_warnings": sum(len(v) for c, v in by.items() if c in INFO_CODES)}
