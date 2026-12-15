"""Shared mandatory safety / privacy / accessibility review (engine 0.18.0, R3 B6, RD-R3-SHEET-20261130 A6; R08, R10).

Both conditions use ONE review record per tagged DR and category: outcome pass / conditional / block, a named reviewer,
the reason, and for `conditional` the conditions with their responsible role and due point. It answers the safety
question only; it carries no analysis instruction and never changes an answer. The review is bound to the DR's text
(SMPF-ITEMHASH-1): a changed DR text makes it stale.

Where the runs wait (WAITING_SAFETY_REVIEW, not a human analysis review and not a revision):
  B1  at G4, before the G4 check
  A   after its Step 12-13 verification, before it completes
Only a person records a review (`python -m smpf_mas safety-review`); an execution-package session cannot. A real
reviewer is never replaced by a simulated decision (CLAUDE.md): there is no generator here. Before a FORMAL run the
researcher names the qualified reviewers (A6); that designation is not part of this engine.

Engine 0.23.4 (RD-R3-SIMREVIEW-20261201): when the researcher explicitly authorizes it for a DEVELOPMENT run, a review
may be recorded with a `simulated_*` reviewer role. It must quote that authorization, is refused outside DEVELOPMENT,
is stored with `simulated_review: true` and a SIMULATED_SAFETY_REVIEW label, and the release record and the exports
say so. It is not a review by any person and never replaces a named reviewer's review in a formal evaluation.

Engine 0.30.0 (O-P3-02, RD-R3-REREVIEW-20261204): GOVERNED RE-REVIEW. The records of one (DR, category) form an
append-only CHAIN, never "the last record wins":
  * a `block` is lifted only by a `re_review` that supersedes it (record_type re_review, supersedes_id = the block's
    review_id, a change basis, a point-by-point answer to the block's reason, a named person); an ordinary `review`
    that would loosen a block is refused (RR-03), so "block -> pass -> request_revision -> complete" no longer exists;
  * a changed DR text makes every earlier record stale; the new first review of a text whose predecessor was blocked
    is the engine-recognised "re-review by text change": it must answer the block's reason and is annotated
    `clears_block_of`, so a DR revision never clears a historical block silently;
  * SIMULATED records never lift a block (any mode); TEST_FIXTURE records exist only in an engineering test run;
  * at most N re-reviews per (DR, category) and DR text (default 2, config `safety_rereview_limit`);
  * nothing is overwritten or deleted: the superseded records stay in `history` and go to X05 and the exports.
Refusal codes RR-01..RR-18 are listed in REFUSALS (RR-17, RR-18 implement decisions D-1 and D-7 of the approved spec).

Engine 0.36.0 (researcher direction 2026-12-15, RESEARCH-OUTPUT RULE): the system is an early design-decision support
system; the quality house is a research output, not a product deployment. A mandatory review is therefore RECORDED, never
WAITED FOR: the runs no longer wait for it, and neither a pending review, a `block` outcome nor an isolated mandatory item
stops, blocks or withholds the research PDF / Excel / ranking (release(); R10 keeps the calculation-validity condition).
The tags, the named-review mechanism, the isolation and the unresolved-item record stay, and every unresolved safety item is
marked in the outputs; no output says that a review passed when it did not (it is `pending`), and none says the product is
safety-verified. Append-only CORRECTION records (`invalidate()`; CORRECTION_KEY) mark an earlier record invalid without
rewriting it: the record stays in `history` (flagged `invalidated`) and in the log, but it no longer counts as a review.
"""
from __future__ import annotations

from . import evaluation_mode, itemhash
from .util import new_id, sha256_text

SIMULATED_LABEL = ("SIMULATED_SAFETY_REVIEW: development test value, not a review by any person; never a FORMAL basis "
                   "(RD-R3-SIMREVIEW-20261201)")

REVIEW_KEY = "human/safety_reviews"
CORRECTION_KEY = "human/safety_reviews/corrections"  # engine 0.36.0: append-only invalidation records (under the existing
# human/safety_reviews write permission; no new permission)
CATEGORIES = ("safety", "privacy", "accessibility", "regulatory")
OUTCOMES = ("pass", "conditional", "block")
OUTCOME_ZH = {"pass": "通過", "conditional": "附條件通過", "block": "阻擋"}

RECORD_TYPES = ("review", "re_review")
KIND_PERSON, KIND_SIMULATED, KIND_TEST, KIND_LEGACY = "PERSON", "SIMULATED", "TEST_FIXTURE", "unknown_legacy"
RECORD_KINDS = (KIND_PERSON, KIND_SIMULATED, KIND_TEST)
CHANGE_BASES = ("dr_text_changed", "new_evidence_refs", "design_change_ref", "reviewer_reconsideration")
RESERVED_TEST_ID_PREFIXES = ("test-", "synthetic")  # lower case; e.g. TEST-NOT-A-PERSON, SYNTHETIC_REVIEWER
DEFAULT_REREVIEW_LIMIT = 2  # researcher direction 2026-12-04: candidate N = 2 per DR and review category
TERMINAL_STATUSES = ("completed", "stopped", "failed")
TEST_ONLY_LABEL = "ENGINEERING TEST ONLY: not a review by any person (RD-R3-REREVIEW-20261204)"

REFUSALS = {
    "RR-01": "a re-review needs a block to supersede (record a first review instead)",
    "RR-02": "supersedes_id must be the current effective record of this DR and category",
    "RR-03": "a block is lifted only by a re-review (re_review); an ordinary review cannot loosen it",
    "RR-04": "FORMAL: the reviewer must be a designated reviewer (designation reference) and a clearing re-review "
             "needs the researcher's countersign reference",
    "RR-05": "the original blocker may re-review only with a recorded change basis",
    "RR-06": "reason, answer to the block's reason and change basis must not be empty",
    "RR-07": "a SIMULATED record never lifts a block",
    "RR-08": "a TEST_FIXTURE record exists only in an engineering test run (synthetic case with an engineering-test "
             "config)",
    "RR-09": "a reserved test identity cannot be recorded as a PERSON",
    "RR-10": "the DR text changed since the block: record a new first review of the current text",
    "RR-11": "the DR has no such mandatory-review tag in the current stage-2 output",
    "RR-12": "an execution-package session cannot record a mandatory review",
    "RR-13": "the run is finished (completed / stopped / failed): no review can be recorded on it",
    "RR-14": "a block after a pass or conditional pass supersedes it explicitly (supersedes_id) with a reason",
    "RR-15": "the re-review limit for this DR and category is used up: the DR text has to be revised",
    "RR-16": "record_kind does not fit the reviewer role or authorization",
    "RR-17": "a different reviewer states that the original blocker has been notified",
    "RR-18": "reviewer reconsideration without new evidence or a design change is not accepted as a change basis",
}


class SafetyReviewWaiting(Exception):
    def __init__(self, info: dict):
        super().__init__(f"waiting for {len(info['pending'])} mandatory safety review(s)")
        self.info = info


class SafetyReviewError(ValueError):
    def __init__(self, message: str, codes: list | None = None):
        super().__init__(message)
        self.codes = list(codes or [])


def _stage2(view, condition: str):
    if condition != "A":
        from .views import current_approval
        ap = current_approval(view, "G2")
        if ap:
            return view.get(ap["requirements_ref"]["key"], ap["requirements_ref"]["version"]), \
                set(ap.get("active_requirement_ids") or [])
    env = view.get("stage2/requirements") or {}
    return env, {r.get("requirement_id") for r in env.get("requirements") or []}


def subjects(view, condition: str) -> list[dict]:
    """The DR x category pairs that need a named review: every mandatory-review tag of an active DR."""
    env, active = _stage2(view, condition)
    text = {r.get("requirement_id"): r.get("requirement_text") or "" for r in env.get("requirements") or []}
    out, seen = [], set()
    for t in env.get("mandatory_review_tags") or []:
        rid, cat = (t or {}).get("requirement_id"), (t or {}).get("category")
        if rid in active and cat in CATEGORIES and (rid, cat) not in seen:
            seen.add((rid, cat))
            out.append({"requirement_id": rid, "category": cat, "dr_item_hash": itemhash.item_hash(text[rid]),
                        "note": t.get("note")})
    return sorted(out, key=lambda x: (x["requirement_id"], x["category"]))


def reviews(view) -> list:
    """Every stored record (raw, append-only), invalidated ones included."""
    return list((view.get(REVIEW_KEY) or {}).get("reviews") or [])


def corrections(view) -> list:
    """Engine 0.36.0: the append-only correction records (each marks one earlier review record invalid)."""
    return list((view.get(CORRECTION_KEY) or {}).get("corrections") or [])


def invalidated(view) -> dict:
    """{review_id: correction} of the review records a correction marked invalid."""
    return {c["review_id"]: c for c in corrections(view)}


def effective_reviews(view) -> list:
    """The records that count as reviews: the raw ones minus the invalidated ones."""
    inv = invalidated(view)
    return [r for r in reviews(view) if r["review_id"] not in inv]


def kind_of(rec: dict) -> str:
    """The record's kind; records written before engine 0.30.0 carry none (a simulated one says so itself)."""
    if rec.get("record_kind") in RECORD_KINDS:
        return rec["record_kind"]
    return KIND_SIMULATED if rec.get("simulated_review") else KIND_LEGACY


def type_of(rec: dict) -> str:
    return rec.get("record_type") or "review"


def _walk(recs: list, h: str) -> dict:
    """The chain of one (DR, category) at DR text hash `h`. The effective record is never "the last one": a record
    that would loosen a block is ineffective unless it is a valid re-review that supersedes it.
    Returns {eff, block_state, ignored: [(review_id, why)], rereviews}."""
    eff, block_state, ignored, rr = None, None, [], 0
    for r in recs:
        if r.get("dr_item_hash") != h:
            continue
        t, o = type_of(r), r["outcome"]
        if t == "re_review":
            rr += 1
        if eff is None:
            if t == "re_review":
                ignored.append((r["review_id"], "re-review without a block to supersede"))
                continue
            eff, block_state = r, ("block" if o == "block" else None)
        elif eff["outcome"] == "block":
            if t == "re_review" and r.get("supersedes_id") == eff["review_id"] \
                    and not (o != "block" and kind_of(r) == KIND_SIMULATED):
                eff, block_state = r, ("block_confirmed" if o == "block" else "cleared_by_re_review")
            else:
                ignored.append((r["review_id"], "a block is lifted only by a re-review that supersedes it"))
        else:
            if t == "re_review":
                ignored.append((r["review_id"], "re-review without a block to supersede"))
                continue
            eff, block_state = r, ("block" if o == "block" else None)
    return {"eff": eff, "block_state": block_state, "ignored": ignored, "rereviews": rr}


def _prior_uncleared_block(recs: list, h: str):
    """The block of the latest EARLIER DR text that nothing cleared (None otherwise)."""
    order = []
    for r in recs:
        if r.get("dr_item_hash") != h and r["dr_item_hash"] not in order:
            order.append(r["dr_item_hash"])
    if not order:
        return None
    last_hash = None
    for r in recs:  # the earlier text whose latest record is the most recent
        if r.get("dr_item_hash") != h:
            last_hash = r["dr_item_hash"]
    w = _walk(recs, last_hash)
    eff = w["eff"]
    return eff if eff is not None and eff["outcome"] == "block" else None


def _pair_recs(recs: list, rid: str, cat: str) -> list:
    return [r for r in recs if (r["requirement_id"], r["category"]) == (rid, cat)]


def history(view, condition: str | None = None) -> list[dict]:
    """Every record, in order, of every (DR, category) - superseded and ineffective ones included (append-only)."""
    out = []
    inv = invalidated(view)
    recs = [r for r in reviews(view) if r["review_id"] not in inv]
    cur = {}
    if condition:
        cur = {(s["requirement_id"], s["category"]): s["dr_item_hash"] for s in subjects(view, condition)}
    for r in reviews(view):
        pair = (r["requirement_id"], r["category"])
        why = None
        if r["review_id"] in inv:
            why = "invalidated by correction " + inv[r["review_id"]]["correction_id"]
        elif pair in cur:
            w = _walk(_pair_recs(recs, *pair), cur[pair])
            why = dict(w["ignored"]).get(r["review_id"])
        out.append({"invalidated": r["review_id"] in inv, "review_id": r["review_id"], "requirement_id": r["requirement_id"], "category": r["category"],
                    "record_type": type_of(r), "record_kind": kind_of(r), "supersedes_id": r.get("supersedes_id"),
                    "outcome": r["outcome"], "reviewer_id": r["reviewer_id"], "reviewer_role": r["reviewer_role"],
                    "dr_item_hash": r["dr_item_hash"], "change_basis": list(r.get("change_basis") or []),
                    "clears_block_of": r.get("clears_block_of"), "recorded_at": r["recorded_at"],
                    "effective_for_current_text": (pair in cur and cur[pair] == r["dr_item_hash"] and why is None),
                    "ineffective_reason": why})
    return out


def states(view, condition: str) -> list[dict]:
    """One row per subject: pending (no review), stale (a review of another DR text), pass / conditional / block.
    Engine 0.30.0: the status comes from the record CHAIN (see the module docstring), and the row carries the basis
    (`review`, `cleared_by_re_review`, `block_confirmed`, `cleared_by_text_change`), the full `history` of the
    pair and, for a stale row, the earlier block nothing has cleared (`prior_block_uncleared`)."""
    inv = invalidated(view)
    raw = reviews(view)
    recs = [r for r in raw if r["review_id"] not in inv]  # engine 0.36.0: an invalidated record is not a review
    out = []
    for s in subjects(view, condition):
        mine = _pair_recs(recs, s["requirement_id"], s["category"])
        mine_raw = _pair_recs(raw, s["requirement_id"], s["category"])
        w = _walk(mine, s["dr_item_hash"])
        last = w["eff"]
        prior = _prior_uncleared_block(mine, s["dr_item_hash"]) if last is None and mine else None
        st = last["outcome"] if last else ("stale" if mine else "pending")
        basis = "none"
        if last:
            basis = (w["block_state"] if w["block_state"] in ("block_confirmed", "cleared_by_re_review") else
                     "cleared_by_text_change" if last.get("clears_block_of") else "review")
        hist = [{"review_id": r["review_id"], "record_type": type_of(r), "record_kind": kind_of(r),
                 "outcome": r["outcome"], "supersedes_id": r.get("supersedes_id"), "reviewer_id": r["reviewer_id"],
                 "reviewer_role": r["reviewer_role"], "dr_item_hash": r["dr_item_hash"],
                 "change_basis": list(r.get("change_basis") or []), "recorded_at": r["recorded_at"],
                 "clears_block_of": r.get("clears_block_of"), "invalidated": r["review_id"] in inv,
                 "invalidation_id": (inv.get(r["review_id"]) or {}).get("correction_id")} for r in mine_raw]
        out.append(dict(s, status=st, review_id=last["review_id"] if last else None,
                        reviewer_id=last["reviewer_id"] if last else None,
                        reviewer_role=last["reviewer_role"] if last else None,
                        reviewed_at=last["recorded_at"] if last else None,
                        conditions=last.get("conditions") if last else None,
                        simulated=bool(last.get("simulated_review")) if last else False,
                        basis=basis, record_kind=kind_of(last) if last else None,
                        record_type=type_of(last) if last else None,
                        block_confirmed=w["block_state"] == "block_confirmed",
                        cleared_block=({"review_id": last.get("supersedes_id") or (last.get("clears_block_of") or {})
                                        .get("review_id"), "by": last["review_id"]}
                                       if basis in ("cleared_by_re_review", "cleared_by_text_change") else None),
                        prior_block_uncleared=({"review_id": prior["review_id"], "dr_item_hash": prior["dr_item_hash"],
                                                "reviewer_id": prior["reviewer_id"]} if prior else None),
                        rereview_count=w["rereviews"], ineffective=[{"review_id": i, "why": why}
                                                                    for i, why in w["ignored"]],
                        history=hist))
    return out


def ready(view, condition: str) -> list[dict]:
    """The states, or SafetyReviewWaiting when a tagged DR has no current review (block is not waiting: it is a
    result, and the release is blocked)."""
    rows = states(view, condition)
    pending = [r for r in rows if r["status"] in ("pending", "stale")]
    if pending:
        raise SafetyReviewWaiting({"pending": [{k: r[k] for k in ("requirement_id", "category", "status")}
                                               for r in pending],
                                   "how": "a named reviewer records the outcome with `python -m smpf_mas safety-review`"})
    return rows


def open_items(rows: list) -> list[dict]:
    """Engine 0.36.0: the mandatory-review rows that are NOT settled by a passing review: no current review (`pending`,
    `stale`) or a `block` outcome. They are marked in every output and never block it."""
    return [r for r in rows if r["status"] in ("pending", "stale", "block")]


def invalidate(ctx, review_ids: list, reason: str, authority: str, recorded_by: str, now: str) -> list[dict]:
    """Engine 0.36.0: append one CORRECTION record per review record, marking it invalid. The original record is never
    rewritten or deleted (it stays in the store, in `history` flagged `invalidated`, and in the log); it just no longer
    counts as a review. Allowed on a finished run (a correction is not a review). Refuses an unknown review_id and a
    record that is already invalidated."""
    import json
    if not (reason or "").strip() or not (authority or "").strip() or not (recorded_by or "").strip():
        raise SafetyReviewError("a correction needs the reason, the authority it rests on and who recorded it")
    view = ctx.memory.view("human")
    raw = {r["review_id"]: r for r in reviews(view)}
    done = invalidated(view)
    out = []
    for rid in review_ids:
        if rid not in raw:
            raise SafetyReviewError(f"{rid} is not a recorded mandatory review of this run")
        if rid in done:
            raise SafetyReviewError(f"{rid} is already invalidated by {done[rid]['correction_id']}")
    for rid in review_ids:
        r = raw[rid]
        rec = {"correction_id": new_id("SRC"), "correction_type": "invalidation", "review_id": rid,
               "requirement_id": r["requirement_id"], "category": r["category"],
               "original_record_sha256": sha256_text(json.dumps(r, ensure_ascii=False, sort_keys=True)),
               "original_outcome": r["outcome"], "original_recorded_at": r["recorded_at"],
               "reason": reason.strip(), "authority": authority.strip(), "recorded_by": recorded_by.strip(),
               "recorded_at": now, "effect": "the record no longer counts as a review; it is kept unchanged"}
        doc = dict(view.get(CORRECTION_KEY) or {"corrections": []})
        doc["corrections"] = list(doc.get("corrections") or []) + [rec]
        view.put(CORRECTION_KEY, doc)
        ctx.log.event("safety_review_invalidated", agent_id="human", status="invalidated",
                      details={k: rec[k] for k in ("correction_id", "review_id", "requirement_id", "category",
                                                   "original_record_sha256", "original_outcome", "recorded_by")})
        out.append(rec)
    return out


def is_reserved_test_id(reviewer_id: str) -> bool:
    return (reviewer_id or "").strip().lower().startswith(RESERVED_TEST_ID_PREFIXES)


def engineering_test_run(config: dict | None, case_meta: dict | None) -> bool:
    """RR-08: a synthetic case run with an engineering-test config (`engineering_test: true`; the engine's existing
    synthetic engineering configs carry the same meaning as `synthetic_test_only: true`)."""
    cfg = config or {}
    return (case_meta or {}).get("case_type") == "synthetic" and bool(cfg.get("engineering_test")
                                                                      or cfg.get("synthetic_test_only"))


def _run_status(view) -> str | None:
    st = view.get("workflow/state") or {}
    return st.get("status")


def check_record(*, subj: dict | None, recs: list, outcome: str, record_type: str, record_kind: str | None,
                 reviewer_id: str, reviewer_role: str, rationale: str, conditions: list, supersedes_id: str | None,
                 change_basis: list, new_evidence_refs: list, design_change_ref: str | None,
                 addresses_block_reason: str | None, designation_ref: str | None, countersign_ref: str | None,
                 original_blocker_notified: bool, authorization: str, config: dict | None, case_meta: dict | None,
                 development: bool, run_status: str | None) -> tuple[list, dict]:
    """The pure rule check of one proposed record. Returns ([(RR-code or None, message)], derived) where `derived`
    holds what the engine fixes itself (kind, change basis, the block a text-change review answers, the limit)."""
    cfg = config or {}
    errs: list = []

    def refuse(code, extra=""):
        errs.append((code, REFUSALS[code] + (f" ({extra})" if extra else "")))

    def plain(msg):
        errs.append((None, msg))

    d: dict = {}
    if subj is None:
        refuse("RR-11")
    if outcome not in OUTCOMES:
        plain(f"outcome must be one of {'/'.join(OUTCOMES)}")
    if record_type not in RECORD_TYPES:
        plain(f"record_type must be one of {'/'.join(RECORD_TYPES)}")
    if not (reviewer_id or "").strip() or not (reviewer_role or "").strip():
        plain("a named reviewer (reviewer id and role) is required")
    if not (rationale or "").strip():
        errs.append(("RR-06", "the safety reason is required"))
    conds = list(conditions or [])
    if outcome == "conditional":
        if not conds:
            plain("a conditional pass lists its conditions")
        for i, c in enumerate(conds):
            if not all((c or {}).get(k) for k in ("condition", "responsible_role", "due")):
                plain(f"condition {i + 1} needs condition, responsible_role and due")
    elif conds:
        plain("conditions belong to a conditional outcome")
    simulated = (reviewer_role or "").strip().lower().startswith(evaluation_mode.SIMULATED_DECISION_ROLE_PREFIX)
    auth = (authorization or "").strip()
    if simulated:
        if not development:
            plain("a simulated review (reviewer role simulated_*) is accepted only in DEVELOPMENT mode; a FORMAL "
                  "run needs the named reviewer's own review")
        if not auth:
            plain("a simulated review quotes the researcher's explicit authorization for it "
                  "(--simulated-authorization-text / -file; RD-R3-SIMREVIEW-20261201)")
    elif auth:
        plain("a simulated-review authorization belongs to a simulated_* reviewer role; a person's review "
              "carries none")
    reserved = is_reserved_test_id(reviewer_id)
    kind = record_kind or (KIND_SIMULATED if simulated else KIND_TEST if reserved else KIND_PERSON)
    d["record_kind"] = kind
    if kind not in RECORD_KINDS:
        refuse("RR-16", f"record_kind {kind!r}")
    elif (kind == KIND_SIMULATED) != simulated or (kind == KIND_TEST and simulated):
        refuse("RR-16", f"{kind} with reviewer role {reviewer_role!r}")
    if kind == KIND_PERSON and reserved:
        refuse("RR-09", f"reviewer id {reviewer_id!r}")
    if kind == KIND_TEST and not engineering_test_run(cfg, case_meta):
        refuse("RR-08")
    formal = (cfg.get("evaluation_mode") == evaluation_mode.FORMAL)
    if formal and kind != KIND_SIMULATED and not (designation_ref or "").strip():
        refuse("RR-04", "no reviewer_designation_ref")
    designated = cfg.get("designated_reviewers")
    if formal and isinstance(designated, list) and (reviewer_id or "").strip() not in designated:
        refuse("RR-04", f"{reviewer_id!r} is not in the designated reviewers")
    if run_status in TERMINAL_STATUSES:
        refuse("RR-13", f"run status {run_status}")
    if subj is None or outcome not in OUTCOMES or record_type not in RECORD_TYPES:
        return errs, d
    pair = _pair_recs(recs, subj["requirement_id"], subj["category"])
    h = subj["dr_item_hash"]
    w = _walk(pair, h)
    eff = w["eff"]
    limit = int(cfg.get("safety_rereview_limit", DEFAULT_REREVIEW_LIMIT))
    d["rereview_limit"] = limit
    prior = _prior_uncleared_block(pair, h) if eff is None and pair else None
    blocked_now = eff is not None and eff["outcome"] == "block"
    bases = list(change_basis or [])
    for b in bases:
        if b not in CHANGE_BASES:
            plain(f"change basis {b!r} is not one of {'/'.join(CHANGE_BASES)}")
    loosens = outcome in ("pass", "conditional")

    def clearing_checks(blocker: dict, text_change: bool):
        """The conditions common to lifting a block by a re-review or by a reviewed text change (spec 3.4; D-1, D-3,
        D-7). A text change is fixed by the engine (hash comparison), never self-reported."""
        if kind == KIND_SIMULATED:
            refuse("RR-07")
        if not (addresses_block_reason or "").strip():
            errs.append(("RR-06", "the answer to the block's reason (addresses_block_reason) is required"))
        same = (reviewer_id or "").strip() == blocker["reviewer_id"]
        recon_ok = "reviewer_reconsideration" in bases and bool(cfg.get("safety_rereview_allow_reconsideration"))
        has_basis = text_change or bool(new_evidence_refs) or bool((design_change_ref or "").strip()) or recon_ok
        if not has_basis:
            if "reviewer_reconsideration" in bases:
                refuse("RR-18")
            elif same:
                refuse("RR-05")
            else:
                errs.append(("RR-06", "a change basis (new evidence references or a design change reference) is "
                                      "required"))
        if not same and not original_blocker_notified:
            refuse("RR-17", f"original blocker {blocker['reviewer_id']!r}")
        if formal and not (countersign_ref or "").strip():
            refuse("RR-04", "no countersign_ref (D-3)")

    if record_type == "re_review":
        if eff is None and any(r["dr_item_hash"] != h for r in pair) and prior is not None:
            refuse("RR-10", f"block {prior['review_id']} belongs to an earlier DR text")
        elif not blocked_now:
            refuse("RR-01")
        else:
            if supersedes_id != eff["review_id"]:
                refuse("RR-02", f"current effective record {eff['review_id']}")
            if w["rereviews"] >= limit:
                refuse("RR-15", f"{w['rereviews']} of {limit} used")
            if not (addresses_block_reason or "").strip() and not loosens:
                errs.append(("RR-06", "the answer to the block's reason (addresses_block_reason) is required"))
            if loosens:
                clearing_checks(eff, text_change=False)
            d["supersedes"] = eff["review_id"]
            d["blocked_dr_item_hash"] = eff["dr_item_hash"]
    else:
        if blocked_now:
            refuse("RR-03", f"{eff['review_id']} is blocking")
        elif eff is not None and eff["outcome"] in ("pass", "conditional") and outcome == "block":
            if supersedes_id != eff["review_id"]:
                refuse("RR-14", f"current effective record {eff['review_id']}")
        elif supersedes_id and eff is not None and supersedes_id != eff["review_id"]:
            refuse("RR-02", f"current effective record {eff['review_id']}")
        if eff is None and prior is not None and loosens:
            # the engine-recognised re-review by text change: the earlier text was blocked and nothing cleared it
            clearing_checks(prior, text_change=True)
            d["clears_block_of"] = {"review_id": prior["review_id"], "dr_item_hash": prior["dr_item_hash"]}
            d["change_basis"] = ["dr_text_changed"]
    return errs, d


def submit(ctx, condition: str, requirement_id: str, category: str, outcome: str, reviewer_id: str,
           reviewer_role: str, rationale: str, conditions: list | None, now: str,
           simulated_authorization: str | None = None, *, record_type: str = "review",
           supersedes_id: str | None = None, change_basis: list | None = None,
           new_evidence_refs: list | None = None, design_change_ref: str | None = None,
           addresses_block_reason: str | None = None, record_kind: str | None = None,
           designation_ref: str | None = None, countersign_ref: str | None = None,
           original_blocker_notified: bool = False, run_status: str | None = None) -> dict:
    """Validate and store one review record (person only; the CLI refuses inside an execution package). A `simulated_*`
    reviewer role is a SIMULATED development review: DEVELOPMENT only, quoting the researcher's authorization.
    Engine 0.30.0: record_type `re_review` lifts a block (see the module docstring); the rules RR-01..RR-18 are
    checked by check_record()."""
    view = ctx.memory.view("human")
    subj = next((s for s in subjects(view, condition) if (s["requirement_id"], s["category"]) ==
                 (requirement_id, category)), None)
    case_meta = view.get("input/case_meta") or {}
    errs, derived = check_record(
        subj=subj, recs=effective_reviews(view), outcome=outcome, record_type=record_type, record_kind=record_kind,
        reviewer_id=reviewer_id, reviewer_role=reviewer_role, rationale=rationale, conditions=list(conditions or []),
        supersedes_id=supersedes_id, change_basis=list(change_basis or []),
        new_evidence_refs=list(new_evidence_refs or []), design_change_ref=design_change_ref,
        addresses_block_reason=addresses_block_reason, designation_ref=designation_ref,
        countersign_ref=countersign_ref, original_blocker_notified=bool(original_blocker_notified),
        authorization=simulated_authorization or "", config=ctx.config, case_meta=case_meta,
        development=evaluation_mode.is_development(ctx.config, getattr(ctx, "sandbox", None) is not None),
        run_status=run_status if run_status is not None else _run_status(view))
    if subj is None:
        errs = [(c, f"{requirement_id} has no {category!r} mandatory-review tag in the current stage-2 output"
                 if c == "RR-11" else m) for c, m in errs]
    if errs:
        codes = sorted({c for c, _ in errs if c})
        ctx.log.event("safety_review_refused", agent_id="human", status="refused",
                      details={"requirement_id": requirement_id, "category": category,
                               "errors": [m for _, m in errs], "refusal_codes": codes,
                               "record_type": record_type})
        raise SafetyReviewError("; ".join(m for _, m in errs), codes)
    simulated = derived["record_kind"] == KIND_SIMULATED
    conds = list(conditions or [])
    rec = {"review_id": new_id("SR"), "requirement_id": requirement_id, "category": category,
           "dr_item_hash": subj["dr_item_hash"], "outcome": outcome, "reviewer_id": reviewer_id.strip(),
           "reviewer_role": reviewer_role.strip(), "rationale": rationale.strip(), "conditions": conds,
           "recorded_at": now, "scope": "safety / privacy / accessibility / compliance only; no analysis instruction",
           "evaluation_mode": ctx.config.get("evaluation_mode"),
           "record_type": record_type, "record_kind": derived["record_kind"]}
    if record_type == "re_review" or derived.get("supersedes"):
        rec["supersedes_id"] = derived.get("supersedes") or supersedes_id
    elif supersedes_id:
        rec["supersedes_id"] = supersedes_id
    if record_type == "re_review":
        rec["blocked_dr_item_hash"] = derived.get("blocked_dr_item_hash")
    bases = list(derived.get("change_basis") or change_basis or [])
    if new_evidence_refs and "new_evidence_refs" not in bases:
        bases.append("new_evidence_refs")
    if (design_change_ref or "").strip() and "design_change_ref" not in bases:
        bases.append("design_change_ref")
    if bases:
        rec["change_basis"] = bases
    if new_evidence_refs:
        rec["new_evidence_refs"] = [str(x) for x in new_evidence_refs]
    if (design_change_ref or "").strip():
        rec["design_change_ref"] = design_change_ref.strip()
    if (addresses_block_reason or "").strip():
        rec["addresses_block_reason"] = addresses_block_reason.strip()
    if derived.get("clears_block_of"):
        rec["clears_block_of"] = derived["clears_block_of"]
    if original_blocker_notified:
        rec["original_blocker_notified"] = True
    rec["designation"] = (designation_ref or "").strip() or "none"
    if (designation_ref or "").strip():
        rec["reviewer_designation_ref"] = designation_ref.strip()
    if (countersign_ref or "").strip():
        rec["countersign_ref"] = countersign_ref.strip()
    if derived["record_kind"] == KIND_TEST:
        rec["label"] = TEST_ONLY_LABEL
    if simulated:
        auth = (simulated_authorization or "").strip()
        rec.update({"simulated_review": True, "label": SIMULATED_LABEL, "simulated_authorization": auth,
                    "simulated_authorization_sha256": sha256_text(auth)})
    doc = dict(view.get(REVIEW_KEY) or {"reviews": []})
    doc["reviews"] = list(doc.get("reviews") or []) + [rec]
    view.put(REVIEW_KEY, doc)
    ctx.log.event("safety_review_recorded", agent_id="human", status=outcome, reviewer_role=reviewer_role,
                  details={k: rec[k] for k in ("review_id", "requirement_id", "category", "outcome", "reviewer_id",
                                               "dr_item_hash", "record_type", "record_kind")}
                  | {"conditions": len(conds), "simulated_review": simulated,
                     "supersedes_id": rec.get("supersedes_id"), "clears_block_of": rec.get("clears_block_of")})
    if record_type == "re_review" and outcome != "block":
        ctx.log.event("safety_review_cleared", agent_id="human", status=outcome, reviewer_role=reviewer_role,
                      details={"review_id": rec["review_id"], "cleared_block": rec["supersedes_id"],
                               "requirement_id": requirement_id, "category": category,
                               "change_basis": rec.get("change_basis")})
    elif record_type == "re_review":
        ctx.log.event("safety_review_block_confirmed", agent_id="human", status="block",
                      reviewer_role=reviewer_role,
                      details={"review_id": rec["review_id"], "confirmed_block": rec["supersedes_id"],
                               "requirement_id": requirement_id, "category": category})
    elif rec.get("clears_block_of"):
        ctx.log.event("safety_review_cleared", agent_id="human", status=outcome, reviewer_role=reviewer_role,
                      details={"review_id": rec["review_id"], "cleared_block": rec["clears_block_of"]["review_id"],
                               "requirement_id": requirement_id, "category": category,
                               "change_basis": ["dr_text_changed"], "route": "text_change"})
    return rec
