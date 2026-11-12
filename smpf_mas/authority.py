"""T1 (HIL reduction plan P1): read-only authority triage of gate-report issues.

Maps one issue (code + severity) to a workflow-management level:

  L1  mechanical / infrastructure; existing rules already return, re-run or recompute it
  L2  evidence-dependent; a person decides from evidence, can be shown in one batched package
  L3  researcher-only (method, value, approval, exclusion, selection) or unknown
  None  severity 'info': no decision requested, not graded

This is a labelling function only. It never changes a Gate decision, never decides, approves or
waives anything, never calls an agent and never mutates its input. It is not an SMPF methodology
rule. The rule table is configs/decision_authority.v1.json; a code that is not in the table is L3.
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TABLE_PATH = ROOT / "configs" / "decision_authority.v1.json"
LEVELS = ("L1", "L2", "L3")


class AuthorityTableError(ValueError):
    pass


def _validate(table: dict) -> None:
    if not isinstance(table.get("version"), str) or not isinstance(table.get("rules"), list):
        raise AuthorityTableError("table needs 'version' and 'rules'")
    d = table.get("default") or {}
    if d.get("level") != "L3":
        raise AuthorityTableError("the default rule must be L3 (unknown always goes up)")
    seen_ids = {d.get("rule_id")}
    for r in table["rules"]:
        rid = r.get("rule_id")
        if not rid or rid in seen_ids:
            raise AuthorityTableError(f"missing or duplicate rule_id: {rid!r}")
        seen_ids.add(rid)
        if r.get("level") not in LEVELS + (None,):
            raise AuthorityTableError(f"{rid}: bad level {r.get('level')!r}")
        if not r.get("codes") or not r.get("basis"):
            raise AuthorityTableError(f"{rid}: needs codes and basis")
        if r["level"] is None and r.get("severity") != ["info"]:
            raise AuthorityTableError(f"{rid}: an ungraded rule must be limited to severity info")
        if r["level"] == "L1":
            if r.get("scope") not in table["l1_allowed_scopes"] or r.get("auto_action") not in table["l1_allowed_auto_actions"]:
                raise AuthorityTableError(f"{rid}: L1 rule outside the allowed scopes / actions")
            if r.get("modifies") != []:
                raise AuthorityTableError(f"{rid}: an L1 rule may not modify any research content")
            if not r.get("severity"):
                raise AuthorityTableError(f"{rid}: an L1 rule must name its severity")


@lru_cache(maxsize=4)
def _load(path_str: str) -> str:
    table = json.loads(Path(path_str).read_text(encoding="utf-8"))
    _validate(table)
    return json.dumps(table, sort_keys=True)


def load_table(path: str | Path | None = None) -> dict:
    """A fresh copy of the validated table (callers cannot alter the cached one)."""
    return json.loads(_load(str(path or TABLE_PATH)))


def table_version(path: str | Path | None = None) -> str:
    return load_table(path)["version"]


def known_codes(path: str | Path | None = None) -> set[str]:
    return {c for r in load_table(path)["rules"] for c in r["codes"]}


def triage(issue: dict, table: dict | None = None) -> dict:
    """{"level": "L1"|"L2"|"L3"|None, "rule_id": str, "basis": str} for one issue. Pure and deterministic."""
    table = table if table is not None else load_table()
    code, sev = issue.get("code"), issue.get("severity")
    for r in table["rules"]:
        if code in r["codes"] and (r.get("severity") is None or sev in r["severity"]):
            return {"level": r["level"], "rule_id": r["rule_id"], "basis": r["basis"]}
    if sev == "info":
        return {"level": None, "rule_id": "INFO-GENERIC",
                "basis": "informational issue: no decision requested, not graded"}
    d = table["default"]
    return {"level": d["level"], "rule_id": d["rule_id"], "basis": d["basis"]}


def triage_all(issues: list[dict], table: dict | None = None) -> list[dict]:
    """One triage result per issue, same order, keyed by the issue's own id (nothing else is copied)."""
    table = table if table is not None else load_table()
    return [dict(triage(i, table), issue_id=i.get("issue_id")) for i in issues]
