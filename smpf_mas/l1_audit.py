"""L1 correction audit (HIL-reduction P2c): a before/after record of what a return-to-domain-agent retry changed.

Record only. It never decides, waives, blocks or alters a Gate outcome and never reads a threshold: the Gate
check on the corrected output is the unchanged deterministic check. It answers two questions for the person who
later reviews the run:
  * did the retry change anything outside the items the returning issues named (`outside_issue_scope`)?
  * which issue_ids were still open after the retry (`persisting_issue_ids`), with a per-issue try counter?
The counter is bounded by the existing `max_domain_retries` (default 2); this module adds no new limit.
Pure functions over plain dicts (zero LLM)."""
from __future__ import annotations

import re
from typing import Any

_ID_KEYS = ("need_id", "requirement_id")


def _item_id(item: dict) -> str | None:
    for k in _ID_KEYS:
        if isinstance(item.get(k), str):
            return item[k]
    if isinstance(item.get("requirement_a"), str) and isinstance(item.get("requirement_b"), str):
        return "|".join(sorted((item["requirement_a"], item["requirement_b"])))
    if isinstance(item.get("need_id"), str):
        return item["need_id"]
    return None


def _items(payload: Any) -> dict[tuple[str, str], dict]:
    """(list name, item id) -> item for every top-level list of identifiable dicts."""
    out: dict[tuple[str, str], dict] = {}
    if not isinstance(payload, dict):
        return out
    for name, val in payload.items():
        if isinstance(val, list):
            for it in val:
                if isinstance(it, dict) and _item_id(it):
                    out[(name, _item_id(it))] = it
    return out


def diff_stage_output(before: Any, after: Any) -> dict:
    """Which items were added / removed / changed (with the changed field names) between two stage outputs.
    Every field of an item counts as protected: nothing is classified as harmless here."""
    b, a = _items(before), _items(after)
    changed = []
    for key in sorted(set(b) & set(a)):
        fields = sorted(f for f in set(b[key]) | set(a[key]) if b[key].get(f) != a[key].get(f))
        if fields:
            changed.append({"list": key[0], "item_id": key[1], "fields": fields})
    top = []
    if isinstance(before, dict) and isinstance(after, dict):
        top = sorted(f for f in set(before) | set(after)
                     if not isinstance(before.get(f, after.get(f)), list) and before.get(f) != after.get(f))
    return {"added": sorted(f"{k[0]}:{k[1]}" for k in set(a) - set(b)),
            "removed": sorted(f"{k[0]}:{k[1]}" for k in set(b) - set(a)),
            "changed": changed, "top_level_changed": top}


def _named_ids(issues: list[dict]) -> set[str]:
    """Item ids that the returning issues named in their subject (e.g. 'DR03', 'UR02', 'DR01-DR02')."""
    ids: set[str] = set()
    for i in issues:
        ids.update(re.findall(r"[A-Za-z]+\d+", str(i.get("subject", ""))))
    return ids


def audit(before: Any, after: Any, returned_issues: list[dict], after_issues: list[dict], *,
          previous_tries: dict[str, int] | None = None) -> dict:
    """Build the audit record. `returned_issues` = the open `return` issues that caused the retry,
    `after_issues` = the open issues of the Gate check on the corrected output."""
    d = diff_stage_output(before, after)
    named = _named_ids(returned_issues)

    def outside(entry: str) -> bool:
        item = entry.split(":", 1)[1]
        parts = set(item.split("|"))
        return not (parts & named) if named else True

    touched = [f"{c['list']}:{c['item_id']}" for c in d["changed"]] + d["added"] + d["removed"]
    outside_scope = sorted(t for t in touched if outside(t))
    # an issue_id carries a content hash, so a corrected item gets a new id: persistence is judged by (code, subject)
    still = {(i["code"], i["subject"]) for i in after_issues if i.get("resolution") == "open"}
    returned = {(i["code"], i["subject"]): i["issue_id"] for i in returned_issues}
    tries = dict(previous_tries or {})
    for k in returned:
        tries["|".join(k)] = tries.get("|".join(k), 0) + 1
    return {"diff": d, "named_items": sorted(named), "outside_issue_scope": outside_scope,
            "returned_issue_ids": sorted(returned.values()),
            "persisting": sorted("|".join(k) for k in returned if k in still),
            "resolved": sorted("|".join(k) for k in returned if k not in still), "tries": tries,
            "decides_nothing": True}
