"""Targeted G2 revision (E-1, engine 0.4.0; spec 05/02 steps 4–5 applied at G2).

Scope approved by the researcher (2026-11-09) and deliberately narrow: a person
may only
  * set the strength of individual UR×DR cells (0/1/3/5/7/9) — a 0 is recorded as
    that person's assessment, never as a default for missing evidence, and
  * have the wording of individual DRs revised, by instruction, and
  * (0.4.1, researcher decision C-6=B, 2026-11-09) have the rationale text of an
    existing roof pair corrected, by instruction — the correlation, its evidence
    and status stay as they are.
Nothing else (roof correlations, mandatory tags, DR status/exclusion,
importance) is part of this path. The QFD translator applies only those
decisions; this module checks deterministically that every other DR, cell, roof
item, tag and conflict is unchanged, then G2 is checked again (with the advisory
semantic review).

0.4.3 (RD-OD19a-20261109): after URs are removed at G1, the Stage-2 proposal made
before the return is carried over; check_column_drop() confirms that only the
removed URs' relation rows, links and evidence went and nothing else changed.
"""
from __future__ import annotations

import json

from .adjudication import parse_conflict

REL_SCALE = (0, 1, 3, 5, 7, 9)
PAYLOAD_KEYS = {"relations", "requirements", "roof"}
RELATION_KEYS = {"requirement_id", "need_id", "strength", "rationale", "human_assessed"}
REQUIREMENT_KEYS = {"requirement_id", "instruction", "rationale"}
ROOF_KEYS = {"requirement_a", "requirement_b", "instruction", "rationale"}
# the only roof field a decision may change
ROOF_EDITABLE = "rationale"
# DR fields the revision may never touch (relations / links / evidence / text are checked separately)
FROZEN_DR_FIELDS = ("case_id", "status", "qfd_raw")


class G2RevisionError(ValueError):
    pass


def _cell_subject(subject: str):
    if "|" in subject:
        dr, ur = subject.split("|", 1)
        return dr, ur
    return None


def pair(a, b) -> tuple:
    """Roof pairs are unordered."""
    return tuple(sorted((str(a), str(b))))


def _roof_by_pair(items) -> dict:
    out = {}
    for x in items or []:
        if isinstance(x, dict):
            out.setdefault(pair(x.get("requirement_a"), x.get("requirement_b")), []).append(x)
    return out


def covered(issue: dict, record: dict) -> bool:
    """An open G2 issue is answered when the person decided its cell (DR|UR) or,
    for a DR-level finding, decided something about that DR (a relation, its
    wording, or the rationale of a roof pair it belongs to)."""
    cells = {(c["requirement_id"], c["need_id"]) for c in record["relations"]}
    drs = {c["requirement_id"] for c in record["relations"]} | {r["requirement_id"] for r in record["requirements"]}
    roof_pairs = {pair(x["requirement_a"], x["requirement_b"]) for x in record.get("roof", [])}
    drs |= {d for p in roof_pairs for d in p}
    subject = str(issue["subject"])
    if subject.startswith("roof:"):  # 0.4.2: a roof issue is answered by a decision on that same pair
        a, sep, b = subject[len("roof:"):].partition("~")  # (validate() already refuses pairs absent from the proposal)
        return bool(sep) and pair(a, b) in roof_pairs
    cell = _cell_subject(issue["subject"])
    if cell:
        return cell in cells
    return issue["subject"] in drs


def validate(payload: dict, base_env: dict, request: dict, needs: list) -> dict:
    """Checks a g2_revision payload against the DR proposal under review and the
    open issues of the G2 request. Returns the normalised record; raises on any
    problem (nothing is written before this passes)."""
    if not isinstance(payload, dict):
        raise G2RevisionError("g2_revision must be an object")
    unknown = set(payload) - PAYLOAD_KEYS
    if unknown:
        raise G2RevisionError("outside the approved scope (only relation values, DR wording and roof rationale "
                              f"text): {sorted(unknown)}")
    rels, reqs = list(payload.get("relations") or []), list(payload.get("requirements") or [])
    roof = list(payload.get("roof") or [])
    if not rels and not reqs and not roof:
        raise G2RevisionError("g2_revision decides nothing")
    base = {r["requirement_id"]: r for r in base_env.get("requirements", [])}
    need_ids = {n["need_id"] for n in needs}
    errs, seen_cells, seen_drs = [], set(), set()
    for k, c in enumerate(rels):
        where = f"relations[{k}]"
        if not isinstance(c, dict):
            errs.append(f"{where}: must be an object")
            continue
        extra = set(c) - RELATION_KEYS
        if extra:
            errs.append(f"{where}: unknown fields {sorted(extra)}")
        rid, nid, s = c.get("requirement_id"), c.get("need_id"), c.get("strength")
        if rid not in base:
            errs.append(f"{where}: {rid} is not a DR of the proposal under review")
            continue
        if nid not in need_ids:
            errs.append(f"{where}: {nid} is not an approved UR")
            continue
        if (rid, nid) in seen_cells:
            errs.append(f"{where}: {rid}|{nid} decided twice")
        seen_cells.add((rid, nid))
        if isinstance(s, bool) or s not in REL_SCALE:
            errs.append(f"{where}: strength must be one of {REL_SCALE} (null is not a decision)")
        if not (c.get("rationale") or "").strip():
            errs.append(f"{where}: rationale is required")
        old = {x.get("need_id"): x for x in base[rid].get("relations", [])}.get(nid, {}).get("strength")
        if old == s and s in REL_SCALE:
            errs.append(f"{where}: {rid}|{nid} is already {s}; nothing to revise")
    for k, r in enumerate(reqs):
        where = f"requirements[{k}]"
        if not isinstance(r, dict):
            errs.append(f"{where}: must be an object")
            continue
        extra = set(r) - REQUIREMENT_KEYS
        if extra:
            errs.append(f"{where}: unknown fields {sorted(extra)} (only wording, by instruction)")
        rid = r.get("requirement_id")
        if rid not in base:
            errs.append(f"{where}: {rid} is not a DR of the proposal under review")
            continue
        if rid in seen_drs:
            errs.append(f"{where}: {rid} decided twice")
        seen_drs.add(rid)
        if not (r.get("instruction") or "").strip():
            errs.append(f"{where}: instruction (what to change in the wording) is required")
        if not (r.get("rationale") or "").strip():
            errs.append(f"{where}: rationale is required")
    base_roof, seen_pairs = _roof_by_pair(base_env.get("roof")), set()
    for k, x in enumerate(roof):
        where = f"roof[{k}]"
        if not isinstance(x, dict):
            errs.append(f"{where}: must be an object")
            continue
        extra = set(x) - ROOF_KEYS
        if extra:
            errs.append(f"{where}: unknown fields {sorted(extra)} (only the rationale text, by instruction; the "
                        "correlation, its evidence and status are not part of this path)")
        p = pair(x.get("requirement_a"), x.get("requirement_b"))
        if len(base_roof.get(p, [])) != 1:
            errs.append(f"{where}: {p[0]}–{p[1]} is not exactly one roof item of the proposal under review")
            continue
        if p in seen_pairs:
            errs.append(f"{where}: {p[0]}–{p[1]} decided twice")
        seen_pairs.add(p)
        if not (x.get("instruction") or "").strip():
            errs.append(f"{where}: instruction (what to correct in the rationale) is required")
        if not (x.get("rationale") or "").strip():
            errs.append(f"{where}: rationale (why) is required")
    record = {"relations": [{k: v for k, v in c.items() if v is not None} for c in rels if isinstance(c, dict)],
              "requirements": [{k: v for k, v in r.items() if v is not None} for r in reqs if isinstance(r, dict)]}
    if roof:  # only present when decided, so 0.4.0 records keep their exact shape
        record["roof"] = [{k: v for k, v in x.items() if v is not None} for x in roof if isinstance(x, dict)]
    if not errs:
        missing = [f"{i['code']} @ {i['subject']} ({i['issue_id']})" for i in request["issues"]
                   if i["resolution"] == "open" and not covered(i, record)]
        if missing:
            errs.append("open issues not answered by a relation, wording or roof-rationale decision (accept or "
                        "decide them first; this path only revises relation values, DR wording and roof "
                        "rationale text): " + "; ".join(missing))
    if errs:
        raise G2RevisionError("; ".join(errs))
    return record


def _strengths(dr: dict) -> dict:
    return {x.get("need_id"): x.get("strength") for x in dr.get("relations", [])}


def _directions(dr: dict) -> dict:
    return {x.get("need_id"): x.get("direction") for x in dr.get("relations", [])}


def _canon(items) -> list:
    return sorted(json.dumps(x, ensure_ascii=False, sort_keys=True) for x in items or [])


def check_fidelity(base_env: dict, revised_env: dict, record: dict, needs: list) -> list[tuple[str, str, str]]:
    """(code, subject, message) for every place where the revision differs from
    'DR proposal + the person's decisions'. Deterministic."""
    base = {r["requirement_id"]: r for r in base_env.get("requirements", [])}
    rev = {r.get("requirement_id"): r for r in revised_env.get("requirements", [])}
    cells = {(c["requirement_id"], c["need_id"]): c["strength"] for c in record.get("relations", [])}
    worded = {r["requirement_id"] for r in record.get("requirements", [])}
    need_ev = {n["need_id"]: set(n.get("evidence_ids") or []) for n in needs}
    out = []
    for rid in sorted(set(rev) - set(base)):
        out.append(("UNADJUDICATED_DR_ADDED", rid, f"{rid} is new; this revision may not add DRs"))
    for rid, b in base.items():
        r = rev.get(rid)
        if r is None:
            out.append(("UNADJUDICATED_DR_REMOVED", rid, f"{rid} is missing; this revision may not remove DRs"))
            continue
        for f in FROZEN_DR_FIELDS:
            if r.get(f) != b.get(f):
                out.append(("UNADJUDICATED_DR_CHANGED", rid, f"{rid} field '{f}' changed"))
        if rid in worded:
            if (r.get("requirement_text") or "").strip() == (b.get("requirement_text") or "").strip():
                out.append(("ADJUDICATION_NOT_APPLIED", rid, f"{rid} wording was to be revised but is unchanged"))
        elif r.get("requirement_text") != b.get("requirement_text"):
            out.append(("UNADJUDICATED_DR_CHANGED", rid, f"{rid} wording changed without a decision"))
        bs, rs, bd, rd = _strengths(b), _strengths(r), _directions(b), _directions(r)
        if set(rs) != set(bs):
            out.append(("UNADJUDICATED_RELATION_CHANGED", rid, f"{rid} relation rows changed: "
                        f"{sorted(set(rs) ^ set(bs))}"))
        linked = set(b.get("linked_need_ids") or [])
        for nid in sorted(set(bs) | set(rs)):
            want = cells.get((rid, nid), bs.get(nid))
            if rs.get(nid) != want or (rs.get(nid) is not None and isinstance(rs.get(nid), bool)):
                code = "ADJUDICATION_NOT_APPLIED" if (rid, nid) in cells else "UNADJUDICATED_RELATION_CHANGED"
                out.append((code, f"{rid}|{nid}", f"{rid}|{nid} is {rs.get(nid)}, expected {want}"))
            if (rid, nid) in cells:
                exp_dir = "none" if want == 0 else "positive"
                if rd.get(nid) != exp_dir:
                    out.append(("ADJUDICATION_NOT_APPLIED", f"{rid}|{nid}",
                                f"{rid}|{nid} direction {rd.get(nid)}, expected {exp_dir}"))
                linked = (linked | {nid}) if want else (linked - {nid})
            elif rd.get(nid) != bd.get(nid):
                out.append(("UNADJUDICATED_RELATION_CHANGED", f"{rid}|{nid}", f"{rid}|{nid} direction changed"))
        if set(r.get("linked_need_ids") or []) != linked:
            out.append(("ADJUDICATION_NOT_APPLIED" if any(k[0] == rid for k in cells) else "UNADJUDICATED_DR_CHANGED",
                        rid, f"{rid} linked_need_ids {sorted(r.get('linked_need_ids') or [])}, expected {sorted(linked)}"))
        b_ev, r_ev = set(b.get("evidence_ids") or []), set(r.get("evidence_ids") or [])
        if r_ev - b_ev:
            out.append(("UNADJUDICATED_DR_CHANGED", rid, f"{rid} gained evidence {sorted(r_ev - b_ev)}"))
        dropped = b_ev - r_ev
        if dropped:
            # only evidence that no UR still linked to this DR cites may go, and only after a link was set to 0
            still = set().union(*(need_ev.get(n, set()) for n in linked)) if linked else set()
            unlinked_here = any(k[0] == rid and v == 0 for k, v in cells.items())
            if not unlinked_here or dropped & still:
                out.append(("UNADJUDICATED_DR_CHANGED", rid, f"{rid} dropped evidence {sorted(dropped)}"))
    out += _roof_fidelity(base_env.get("roof"), revised_env.get("roof"), record.get("roof", []))
    if _canon(revised_env.get("mandatory_review_tags")) != _canon(base_env.get("mandatory_review_tags")):
        out.append(("MANDATORY_TAGS_CHANGED", "mandatory_review_tags", "mandatory review tags changed"))
    kept = {parse_conflict(c) for c in revised_env.get("conflicts") or []}
    for c in base_env.get("conflicts") or []:
        if parse_conflict(c) not in kept:
            out.append(("CONFLICT_DROPPED", "conflicts", f"reported conflict no longer listed (must be copied): {c[:160]}"))
    return out


def _roof_fidelity(base_items, rev_items, decided) -> list[tuple[str, str, str]]:
    """Every roof item is copied verbatim, except that a decided pair's rationale
    text must change (and nothing else of it)."""
    want = {pair(x["requirement_a"], x["requirement_b"]) for x in decided or []}
    if not want:
        if _canon(rev_items) != _canon(base_items):
            return [("ROOF_CHANGED", "roof", "roof correlations changed; this revision may not touch the roof")]
        return []
    out = []
    b, r = _roof_by_pair(base_items), _roof_by_pair(rev_items)
    if set(b) != set(r) or any(len(b[p]) != len(r[p]) for p in b):
        out.append(("ROOF_CHANGED", "roof", "roof items added, removed or duplicated; this revision may not "
                                            "change which pairs the roof records"))
    for p in sorted(set(b) & set(r)):
        subject = f"roof:{p[0]}~{p[1]}"  # same form as the G2 roof issues
        if p not in want:
            if _canon(r[p]) != _canon(b[p]):
                out.append(("ROOF_CHANGED", subject, f"roof {p[0]}–{p[1]} changed without a decision"))
            continue
        if len(b[p]) != 1 or len(r[p]) != 1:
            continue  # reported above
        bx, rx = b[p][0], r[p][0]
        # the stored orientation of the pair is part of the item and is kept
        fixed = [f for f in sorted(set(bx) | set(rx)) if f != ROOF_EDITABLE and bx.get(f) != rx.get(f)]
        if fixed:
            out.append(("ROOF_CHANGED", subject, f"roof {p[0]}–{p[1]}: only the rationale may change, "
                                                 f"but {fixed} changed"))
        if (rx.get(ROOF_EDITABLE) or "").strip() == (bx.get(ROOF_EDITABLE) or "").strip():
            out.append(("ADJUDICATION_NOT_APPLIED", subject,
                        f"roof {p[0]}–{p[1]} rationale was to be corrected but is unchanged"))
    return out


def revision_notes(record: dict) -> list[str]:
    lines = [f"human decision {c['requirement_id']}|{c['need_id']}: set strength {c['strength']}"
             + (" (human-assessed)" if c.get("human_assessed") else "") + f" — {c['rationale']}"
             for c in record.get("relations", [])]
    lines += [f"human decision {r['requirement_id']}: revise wording — {r['instruction']} — {r['rationale']}"
              for r in record.get("requirements", [])]
    lines += [f"human decision roof {x['requirement_a']}–{x['requirement_b']}: correct the rationale text only — "
              f"{x['instruction']} — {x['rationale']}" for x in record.get("roof", [])]
    return lines


# ---------------------------------------------------------------- RD-OD19a (0.4.3): UR removal carry-over
# DR fields a column drop may change; every other field of a DR is frozen
DROP_EDITABLE = ("relations", "linked_need_ids", "evidence_ids")


def droppable_evidence(needs: list, removed, remaining) -> set:
    """Evidence IDs that belong to a removed UR and to no remaining UR: only these
    may leave a DR's evidence_ids after the removal (RD-OD19a)."""
    by = {n.get("need_id"): n for n in needs}
    gone = {e for nid in removed for e in by.get(nid, {}).get("evidence_ids") or []}
    kept = {e for nid in remaining for e in by.get(nid, {}).get("evidence_ids") or []}
    return gone - kept


def check_column_drop(base_env: dict, revised_env: dict, removed, droppable) -> list[tuple[str, str, str]]:
    """(code, subject, message) for every place where the revision differs from
    'DR proposal minus the relation columns of the removed URs'. Deterministic.
    A DR left without a linked UR is kept (G2 escalates it to a person)."""
    removed, droppable = set(removed), set(droppable)
    base = {r["requirement_id"]: r for r in base_env.get("requirements", [])}
    rev_list = revised_env.get("requirements", [])
    rev = {r.get("requirement_id"): r for r in rev_list}
    out = []
    if len(rev) != len(rev_list):
        out.append(("UNADJUDICATED_DR_ADDED", "stage2/requirements", "a DR is listed twice"))
    for rid in sorted(set(rev) - set(base), key=str):
        out.append(("UNADJUDICATED_DR_ADDED", str(rid), f"{rid} is new; a UR removal may not add DRs"))
    for rid, b in base.items():
        r = rev.get(rid)
        if r is None:
            out.append(("UNADJUDICATED_DR_REMOVED", rid, f"{rid} is missing; a UR removal never deletes a DR, "
                                                        "even one left without a linked UR"))
            continue
        other = sorted(f for f in set(b) | set(r) if f not in DROP_EDITABLE and b.get(f) != r.get(f))
        if other:
            out.append(("UNADJUDICATED_DR_CHANGED", rid, f"{rid} changed {other}; a UR removal only drops the "
                                                         "removed URs' relation rows, links and evidence"))
        left = sorted({str(x.get("need_id")) for x in r.get("relations", []) if x.get("need_id") in removed})
        if left:
            out.append(("ADJUDICATION_NOT_APPLIED", rid, f"{rid} still has relation rows for removed {left}"))
        if _canon([x for x in r.get("relations", []) if x.get("need_id") not in removed]) != \
                _canon([x for x in b.get("relations", []) if x.get("need_id") not in removed]):
            out.append(("UNADJUDICATED_RELATION_CHANGED", rid, f"{rid} relation rows of the remaining URs changed"))
        got = list(r.get("linked_need_ids") or [])
        want = set(b.get("linked_need_ids") or []) - removed
        if set(got) != want or len(got) != len(set(got)):
            out.append(("ADJUDICATION_NOT_APPLIED" if set(got) & removed else "UNADJUDICATED_DR_CHANGED", rid,
                        f"{rid} linked_need_ids {sorted(got)}, expected {sorted(want)}"))
        b_ev, r_ev = set(b.get("evidence_ids") or []), set(r.get("evidence_ids") or [])
        if r_ev - b_ev:
            out.append(("UNADJUDICATED_DR_CHANGED", rid, f"{rid} gained evidence {sorted(r_ev - b_ev)}"))
        bad = (b_ev - r_ev) - droppable
        if bad:
            out.append(("UNADJUDICATED_DR_CHANGED", rid, f"{rid} dropped evidence {sorted(bad)}; only evidence of a "
                                                         "removed UR that no remaining UR cites may go"))
    if _canon(revised_env.get("roof")) != _canon(base_env.get("roof")):
        out.append(("ROOF_CHANGED", "roof", "roof correlations changed; a UR removal may not touch the roof"))
    if _canon(revised_env.get("mandatory_review_tags")) != _canon(base_env.get("mandatory_review_tags")):
        out.append(("MANDATORY_TAGS_CHANGED", "mandatory_review_tags", "mandatory review tags changed"))
    base_c = {parse_conflict(c) for c in base_env.get("conflicts") or []}
    kept = {parse_conflict(c) for c in revised_env.get("conflicts") or []}
    for c in base_env.get("conflicts") or []:
        if parse_conflict(c) not in kept:
            out.append(("CONFLICT_DROPPED", "conflicts", f"reported conflict no longer listed (must be copied): {c[:160]}"))
    for c in revised_env.get("conflicts") or []:
        if parse_conflict(c) not in base_c:
            out.append(("CONFLICT_ADDED", "conflicts", f"new conflict in a UR-removal revision (report it in "
                                                       f"uncertainties instead): {c[:160]}"))
    return out
