"""The governed `revision_log` channel of B1's regeneration (engine after 0.29.2, ENG-S2-01, RD-R3-ENG-S2-01-20261204).

The defect (found by the S2 verification, 2026-12-04): the v3 agent rules tell an agent that removes counterevidence to
give the reason in `revision_log` (name the subject and the Evidence ID) for the independent checker to judge (P-4,
R3_COUNTEREVIDENCE_REMOVED), but B1's regeneration of a stage output (`structure_needs` / `translate_qfd` with
`previous_output` and `revision_scope`) had no `revision_log` in its output contract: the field was dropped, so P-4 always
saw "no reason in the revision log" and its "reason given, checker judges justified" path could not be reached in B1
(build16 B1: none of 7 stage-2 regenerations carried a log). A's self-revision always had the channel.

The channel is opt-in per run, like R-A1: config `r3_revision_log: "RLOG1"` together with `r3_ruleset: "v3"` adds the packet
tag `+RLOG1` (agent rule section prompts/rules_r3_rlog1.md, the optional `revision_log` property of the two regeneration
outputs, and `inputs.excluded_targets` on a scoped regeneration). A config without the key behaves exactly as engine
0.29.2: every packet, prompt and output contract is byte for byte the same, and a `revision_log` in an answer is dropped.

Governed means:
- an entry is ACCEPTED only if it names a subject that is an item of this output AND lies inside the revision scope
  (allowed + dependent items, or the whole output when the scope is ALL), and carries a field, a change type from
  CHANGE_TYPES and a non-empty reason;
- every other entry stays in the log marked REJECTED with the engine's reason (nothing is dropped silently); P-4 and the
  checker count accepted entries only, so a log entry can never widen what a regeneration may touch (R04) or clear
  a historical counterevidence of an item the revision was not allowed to change;
- the engine's `engine_status` / `engine_reason` are written by the engine only (an agent-supplied value is discarded);
- the entries are part of the stage output (append-only versions), are recorded in the execution log
  (`revision_log_recorded`) and reach the independent checker in `stage_output.revision_log`.
Nothing here changes a v3 rule code, a verdict rule, a formula, a scale, a weight or an agent's authority; the reason still
has to name the subject and the Evidence ID (r3_v3._reason_for) and the checker still has to judge it justified.
"""
from __future__ import annotations

from . import r3_lifecycle

CONFIG_KEY = "r3_revision_log"
TAG = "RLOG1"
CHANGE_TYPES = ("added", "removed", "changed", "restored", "kept", "other")
ACCEPTED, REJECTED = "accepted", "rejected"


def enabled(config: dict | None) -> bool:
    """True for a v3 run configured with `r3_revision_log: "RLOG1"`; every other config keeps engine 0.29.2 packets."""
    from .r3_v3 import is_v3
    return bool(config) and config.get(CONFIG_KEY) == TAG and is_v3(config)


def _items(env: dict | None, stage: str) -> set:
    env = env or {}
    if stage == "stage1":
        return {n.get("need_id") for n in env.get("needs") or [] if isinstance(n, dict)}
    return {r.get("requirement_id") for r in env.get("requirements") or [] if isinstance(r, dict)}


def _exists(stage: str, subject: str, ids: set) -> bool:
    if subject in ids:
        return True
    a, sep, b = subject.partition("~")  # a conflict / roof pair 'DRa~DRb' (stage 2)
    return stage == "stage2" and bool(sep) and a in ids and b in ids and a != b


def _inside(scope: dict, item: str) -> bool:
    own = set(scope.get("allowed_items") or [])
    ok = own | set(scope.get("dependent_items") or [])
    if item in ok:
        return True
    sides = r3_lifecycle.pair_sides(item)
    return bool(sides) and (sides <= ok or (bool(scope.get("pairs_follow_drs")) and bool(sides & own)))


def _verdict(x: dict, stage: str, env: dict, scope: dict | None, ids: set, excluded=frozenset()) -> str | None:
    """None = acceptable; else the engine's reason for rejecting the entry."""
    subject = x.get("subject")
    if not isinstance(subject, str) or not subject.strip():
        return "the entry names no subject"
    if not isinstance(x.get("field"), str) or not x["field"].strip():
        return "the entry names no field"
    if x.get("change_type") not in CHANGE_TYPES:
        return f"change_type must be one of {list(CHANGE_TYPES)}"
    if not isinstance(x.get("reason"), str) or not x["reason"].strip():
        return "the reason is empty (a revision log entry always says why)"
    if not scope:
        return "no revision scope: a first output has no revision to log"
    if not _exists(stage, subject.strip(), ids):
        return f"{subject.strip()} is not an item of this output"
    if set(subject.strip().split("~")) & set(excluded):
        return (f"{subject.strip()} was excluded by a person ('explicitly not evaluated'): its records are history, a "
                "removed counterevidence of it is restored, never explained (P-4)")
    if scope.get("allowed_items") == "ALL":
        return None
    items = r3_lifecycle.subject_items(stage, subject.strip(), env)
    if not items:
        return f"{subject.strip()} names no item the revision scope can authorise"
    outside = sorted(i for i in items if not _inside(scope, i))
    if outside:
        return (f"{subject.strip()} is outside the revision scope (allowed {scope.get('allowed_items')}, dependent "
                f"{sorted(scope.get('dependent_items') or [])}): a person widens the scope, an agent's log entry never does")
    return None


def vet(entries, stage: str, env: dict, scope: dict | None, excluded=frozenset()) -> list[dict]:
    """The agent's `revision_log` with the engine's verdict on every entry; nothing is dropped. `excluded` = the targets a
    person excluded: an entry about one is never accepted (P-4 keeps requiring its counterevidence to be restored)."""
    ids = _items(env, stage)
    out = []
    for x in entries if isinstance(entries, list) else []:
        if not isinstance(x, dict):
            out.append({"entry": str(x)[:300], "engine_status": REJECTED, "engine_reason": "the entry is not an object"})
            continue
        e = {k: v for k, v in x.items() if not str(k).startswith("engine_")}  # the engine alone sets its fields
        why = _verdict(e, stage, env, scope, ids, excluded)
        e["engine_status"] = ACCEPTED if why is None else REJECTED
        if why is not None:
            e["engine_reason"] = why
        out.append(e)
    return out


def attach(env: dict, payload, stage: str, scope: dict | None, excluded=frozenset()) -> dict:
    """Put the vetted log into a regenerated stage output (`payload` = the agent's answer)."""
    if not isinstance(payload, dict) or "revision_log" not in payload:
        return env
    raw = payload.get("revision_log")
    if not isinstance(raw, list):
        env.setdefault("format_errors", []).append(f"revision_log must be an array, got {type(raw).__name__}")
        return env
    env["revision_log"] = vet(raw, stage, env, scope, excluded)
    return env


def record(ctx, stage: str, key: str, version: int, env: dict, agent_id: str) -> None:
    """Execution-log event for a regeneration that carried a log (append-only, hash-chained)."""
    log = env.get("revision_log")
    if not isinstance(log, list) or not log:
        return
    acc = sum(1 for x in log if isinstance(x, dict) and x.get("engine_status") == ACCEPTED)
    ctx.log.event("revision_log_recorded", stage=stage, agent_id=agent_id, status="recorded",
                  details={"stage": stage, "output_ref": f"{key}@v{version}", "accepted": acc, "rejected": len(log) - acc,
                           "entries": [{k: (str(v)[:300] if k in ("reason", "engine_reason", "entry") else v)
                                        for k, v in x.items() if k in ("subject", "field", "change_type", "reason",
                                                                       "engine_status", "engine_reason", "entry")}
                                       for x in log if isinstance(x, dict)]})


def excluded_targets(ctx, stage: str) -> list:
    """The targets a person excluded ('explicitly not evaluated') that concern this stage's output (B1 only; A has no gate)."""
    if getattr(ctx, "condition_id", None) != "B1":
        return []
    excl = ctx.memory.view("coordinator").get("workflow/exclusions") or {}
    names = excl.get("G1") if stage == "stage1" else list(excl.get("G2") or []) + list(excl.get("G3") or [])
    return sorted({str(x) for x in names or []})


def excluded_inputs(ctx, stage: str) -> dict | None:
    """`inputs.excluded_targets` of a scoped B1 regeneration: the targets a person excluded, so the agent keeps every
    historical record of them exactly as in previous_output (P-4 keeps requiring a removed counterevidence of them to be
    restored, and a revision_log entry about them is never accepted). None when nothing is excluded."""
    targets = excluded_targets(ctx, stage)
    if not targets:
        return None
    return {"stage": stage, "targets": targets,
            "rule": "a person excluded these targets ('explicitly not evaluated'): they are in no calculation, but their "
                    "records are history. Copy every record of them exactly as in previous_output - every evidence link "
                    "(counterevidence too), assumption, justification and detail - and do not add, remove or reword "
                    "anything of them. A revision_log entry about them is not accepted."}
