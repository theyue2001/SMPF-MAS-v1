"""Shared mandatory safety / privacy / accessibility review (engine 0.18.0, R3 B6, RD-R3-SHEET-20261130 A6; R08, R10).

Both conditions use ONE review record per tagged DR and category: outcome pass / conditional / block, a named reviewer,
the reason, and for `conditional` the conditions with their responsible role and due point. It answers the safety
question only; it carries no analysis instruction and never changes an answer. The review is bound to the DR's text
(SMPF-ITEMHASH-1-draft): a changed DR text makes it stale.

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
"""
from __future__ import annotations

from . import evaluation_mode, itemhash
from .util import new_id, sha256_text

SIMULATED_LABEL = ("SIMULATED_SAFETY_REVIEW: development test value, not a review by any person; never a FORMAL basis "
                   "(RD-R3-SIMREVIEW-20261201)")

REVIEW_KEY = "human/safety_reviews"
CATEGORIES = ("safety", "privacy", "accessibility", "regulatory")
OUTCOMES = ("pass", "conditional", "block")
OUTCOME_ZH = {"pass": "通過", "conditional": "附條件通過", "block": "阻擋"}


class SafetyReviewWaiting(Exception):
    def __init__(self, info: dict):
        super().__init__(f"waiting for {len(info['pending'])} mandatory safety review(s)")
        self.info = info


class SafetyReviewError(ValueError):
    pass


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
    return list((view.get(REVIEW_KEY) or {}).get("reviews") or [])


def states(view, condition: str) -> list[dict]:
    """One row per subject: pending (no review), stale (a review of another DR text), pass / conditional / block."""
    recs = reviews(view)
    out = []
    for s in subjects(view, condition):
        mine = [r for r in recs if (r["requirement_id"], r["category"]) == (s["requirement_id"], s["category"])]
        cur = [r for r in mine if r["dr_item_hash"] == s["dr_item_hash"]]
        last = cur[-1] if cur else None
        st = last["outcome"] if last else ("stale" if mine else "pending")
        out.append(dict(s, status=st, review_id=last["review_id"] if last else None,
                        reviewer_id=last["reviewer_id"] if last else None,
                        reviewer_role=last["reviewer_role"] if last else None,
                        reviewed_at=last["recorded_at"] if last else None,
                        conditions=last.get("conditions") if last else None,
                        simulated=bool(last.get("simulated_review")) if last else False))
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


def submit(ctx, condition: str, requirement_id: str, category: str, outcome: str, reviewer_id: str,
           reviewer_role: str, rationale: str, conditions: list | None, now: str,
           simulated_authorization: str | None = None) -> dict:
    """Validate and store one review (person only; the CLI refuses inside an execution package). A `simulated_*`
    reviewer role is a SIMULATED development review: DEVELOPMENT only, quoting the researcher's authorization."""
    view = ctx.memory.view("human")
    subj = next((s for s in subjects(view, condition) if (s["requirement_id"], s["category"]) ==
                 (requirement_id, category)), None)
    errs = []
    if subj is None:
        errs.append(f"{requirement_id} has no {category!r} mandatory-review tag in the current stage-2 output")
    if outcome not in OUTCOMES:
        errs.append(f"outcome must be one of {'/'.join(OUTCOMES)}")
    if not (reviewer_id or "").strip() or not (reviewer_role or "").strip():
        errs.append("a named reviewer (reviewer id and role) is required")
    if not (rationale or "").strip():
        errs.append("the safety reason is required")
    conds = list(conditions or [])
    if outcome == "conditional":
        if not conds:
            errs.append("a conditional pass lists its conditions")
        for i, c in enumerate(conds):
            if not all((c or {}).get(k) for k in ("condition", "responsible_role", "due")):
                errs.append(f"condition {i + 1} needs condition, responsible_role and due")
    elif conds:
        errs.append("conditions belong to a conditional outcome")
    simulated = (reviewer_role or "").strip().lower().startswith(evaluation_mode.SIMULATED_DECISION_ROLE_PREFIX)
    auth = (simulated_authorization or "").strip()
    if simulated:
        if not evaluation_mode.is_development(ctx.config, getattr(ctx, "sandbox", None) is not None):
            errs.append("a simulated review (reviewer role simulated_*) is accepted only in DEVELOPMENT mode; a FORMAL "
                        "run needs the named reviewer's own review")
        if not auth:
            errs.append("a simulated review quotes the researcher's explicit authorization for it "
                        "(--simulated-authorization-text / -file; RD-R3-SIMREVIEW-20261201)")
    elif auth:
        errs.append("a simulated-review authorization belongs to a simulated_* reviewer role; a person's review "
                    "carries none")
    if errs:
        ctx.log.event("safety_review_refused", agent_id="human", status="refused",
                      details={"requirement_id": requirement_id, "category": category, "errors": errs})
        raise SafetyReviewError("; ".join(errs))
    rec = {"review_id": new_id("SR"), "requirement_id": requirement_id, "category": category,
           "dr_item_hash": subj["dr_item_hash"], "outcome": outcome, "reviewer_id": reviewer_id.strip(),
           "reviewer_role": reviewer_role.strip(), "rationale": rationale.strip(), "conditions": conds,
           "recorded_at": now, "scope": "safety / privacy / accessibility / compliance only; no analysis instruction",
           "evaluation_mode": ctx.config.get("evaluation_mode")}
    if simulated:
        rec.update({"simulated_review": True, "label": SIMULATED_LABEL, "simulated_authorization": auth,
                    "simulated_authorization_sha256": sha256_text(auth)})
    doc = dict(view.get(REVIEW_KEY) or {"reviews": []})
    doc["reviews"] = list(doc.get("reviews") or []) + [rec]
    view.put(REVIEW_KEY, doc)
    ctx.log.event("safety_review_recorded", agent_id="human", status=outcome, reviewer_role=reviewer_role,
                  details={k: rec[k] for k in ("review_id", "requirement_id", "category", "outcome", "reviewer_id",
                                               "dr_item_hash")} | {"conditions": len(conds),
                                                                   "simulated_review": simulated})
    return rec
