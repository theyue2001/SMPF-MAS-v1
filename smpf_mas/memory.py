"""Shared Memory (06/02 §1): case-isolated, versioned, role-scoped.

* One SQLite file per (case, condition, run); a handle bound to one case refuses
  any other case_id (case isolation).
* Entries are immutable: put() always adds a new version.
* Access is role-scoped (04/00 "selective" inputs). Essential hand-off reads use
  get(); supplementary cross-stage retrieval uses retrieve_cross_stage(), which
  is the ONLY function the memory ablation (B2) switches off.
* Every read, write, denial and retrieval is recorded in the access table.
"""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from .util import canonical_json, now_iso, sha256_text


class PermissionDenied(PermissionError):
    pass


class CaseIsolationError(RuntimeError):
    pass


# Prefix-based ACL. "read" = essential hand-off; "retrieve" = supplementary,
# ablatable cross-stage lookup; "write" = namespaces the actor may create.
ACL: dict[str, dict[str, tuple[str, ...]]] = {
    "system_intake": {"read": ("input/",), "write": ("input/", "rules/"), "retrieve": ()},
    "context_analyst": {"read": ("input/evidence", "input/contexts", "input/case_meta", "rules/"),
                        "write": ("stage1/context_analysis",), "retrieve": ()},
    "need_structurer": {"read": ("input/evidence", "input/contexts", "input/need_clues", "input/case_meta",
                                 "stage1/context_analysis", "rules/",
                                 # targeted G1 revision (0.3.2): its own proposal + the decision addressed to it
                                 "stage1/needs", "human/G1/adjudication",
                                 # 0.6.0 handbook v0.10.7 G2-01: k candidates for the G1-approved URs (used only by
                                 # runs created with handbook_rules v0.10.7)
                                 "approved/G1", "input/importance_records", "stage2/importance"),
                        "write": ("stage1/needs", "stage2/importance",
                                  # engine 0.11.0: k re-assessment proposal of the G2 audit (proposal only)
                                  "audit/g2/need_structurer"), "retrieve": ()},
    "qfd_translator": {"read": ("approved/G1", "stage1/needs", "input/evidence", "input/importance_records",
                                "human/importance", "input/case_meta", "rules/",
                                # targeted G2 revision (E-1, 0.4.0): its own proposal + the decision addressed to it
                                "stage2/requirements", "human/G2/revision"),
                       "write": ("stage2/requirements", "stage2/importance",
                                 # engine 0.11.0: the translator's G2 audit proposal (proposal only)
                                 "audit/g2/qfd_translator"),
                       "retrieve": ("stage1/context_analysis", "input/contexts", "input/need_clues")},
    "soc_evaluator": {"read": ("approved/G1", "approved/G2", "stage1/needs", "stage2/requirements",
                               "stage2/qfd_calc", "input/evidence", "input/case_meta", "human/weights", "rules/"),
                      "write": ("stage3/soc",),
                      "retrieve": ("stage1/context_analysis", "input/contexts", "input/need_clues")},
    "prioritizer": {"read": ("approved/G2", "approved/G3", "stage2/qfd_calc", "stage3/soc_calc",
                             "human/weights", "human/method_decision", "input/case_meta"),
                    "write": ("stage4/prioritization", "stage4/final_selection"), "retrieve": ()},
    "deterministic_calculator": {"read": ("approved/", "stage1/needs", "stage2/requirements", "stage2/qfd_calc",
                                          "stage3/soc", "stage2/importance", "input/importance_records", "input/evidence",
                                          "input/case_meta", "human/", "workflow/exclusions",
                                          # 0.10.0: G4 robustness / independent verification read the computed steps
                                          "stage3/soc_calc", "stage4/prioritization"),
                                 "write": ("stage2/qfd_calc", "stage3/soc_calc", "stage4/robustness",
                                           "stage4/calc_verification"), "retrieve": ()},
    # engine 0.10.0 (handbook v0.10.8, RD-V0108-20261121): read-only content fingerprints for cross-gate validity;
    # it decides nothing and writes only its own dependency snapshot
    "dependency_tracker": {"read": ("input/", "stage1/", "stage2/", "stage3/", "stage4/", "approved/", "human/",
                                    "workflow/"),
                           "write": ("workflow/dependency",), "retrieve": ()},
    "quality_checker": {"read": ("input/", "stage1/", "stage2/", "stage3/", "stage4/", "approved/", "human/",
                                 "rules/", "gate/", "workflow/exclusions", "workflow/waivers", "workflow/config"),
                        "write": ("gate/", "audit/g2/quality_checker"), "retrieve": ()},
    "coordinator": {"read": ("gate/", "human/", "workflow/", "approved/", "input/case_meta", "audit/"),
                    "write": ("workflow/", "approved/", "human/requests",
                              # engine 0.11.0: the merged G2 audit (deterministic findings + the agents' proposals)
                              "audit/g2/proposals"), "retrieve": ()},
    "human": {"read": ("",), "write": ("human/decisions", "human/importance", "human/weights",
                                       "human/method_decision", "human/G1/adjudication", "human/G2/revision",
                                       # 0.6.2: researcher's over-limit review (pilot sandbox only)
                                       "human/G1/limit_review",
                                       # 0.9.4: researcher's post-run correction of G2 fields (applied on a run copy)
                                       "human/G2/post_run_correction",
                                       # human SOC rating review (P1, 0.4.4)
                                       "human/G3/soc_review",
                                       # engine 0.11.0 (v0.10.9-dev): FORMAL participant ratings, kept as imported,
                                       # and the research team's approved aggregation procedure
                                       "human/G3/participant_ratings", "human/G3/soc_aggregation_approval",
                                       # engine 0.11.0: the decision that re-validates a stale G3 / G4 in order
                                       "human/revalidation"),
              "retrieve": ()},
    "single_llm": {"read": ("input/", "stage1/", "stage2/", "stage3/", "stage4/", "human/weights", "human/method_decision",
                            "human/importance", "rules/"),
                   "write": ("stage1/context_analysis", "stage1/needs", "stage2/requirements",
                             "stage2/qfd_calc", "stage2/importance", "stage3/soc", "stage3/soc_calc", "stage4/prioritization",
                             "stage4/final_selection"),
                   "retrieve": ("stage1/context_analysis", "input/contexts", "input/need_clues")},
}


def _match(key: str, rule: str) -> bool:
    """Path-segment match: 'human/weights' covers 'human/weights/soc' but
    'stage4/final_selection' does not cover 'stage4/final_selection_x'."""
    if rule == "":
        return True
    if rule.endswith("/"):
        return key.startswith(rule)
    return key == rule or key.startswith(rule + "/")


def _allowed(actor: str, key: str, mode: str) -> bool:
    return any(_match(key, p) for p in ACL.get(actor, {}).get(mode, ()))


class SharedMemory:
    def __init__(self, db_path: Path, case_id: str, condition_id: str, run_id: str,
                 supplementary_retrieval_enabled: bool = True, log=None):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.case_id, self.condition_id, self.run_id = case_id, condition_id, run_id
        self.supplementary_retrieval_enabled = supplementary_retrieval_enabled
        self.log = log
        self._db = sqlite3.connect(str(self.db_path))
        self._db.execute("""CREATE TABLE IF NOT EXISTS entries(
            id INTEGER PRIMARY KEY AUTOINCREMENT, case_id TEXT, condition_id TEXT, run_id TEXT,
            key TEXT, version INTEGER, payload TEXT, payload_hash TEXT, evidence_ids TEXT,
            writer TEXT, created_at TEXT, UNIQUE(case_id, condition_id, run_id, key, version))""")
        self._db.execute("""CREATE TABLE IF NOT EXISTS access(
            id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT, actor TEXT, op TEXT, key TEXT,
            version INTEGER, allowed INTEGER, note TEXT)""")
        self._db.execute("""CREATE TABLE IF NOT EXISTS meta(k TEXT PRIMARY KEY, v TEXT)""")
        row = self._db.execute("SELECT v FROM meta WHERE k='binding'").fetchone()
        binding = canonical_json([case_id, condition_id, run_id])
        if row is None:
            self._db.execute("INSERT INTO meta VALUES('binding', ?)", (binding,))
        elif row[0] != binding:
            raise CaseIsolationError(f"{self.db_path} belongs to {row[0]}, not {binding}")
        self._db.commit()

    def close(self):
        self._db.close()

    # ------------------------------------------------------------------ internals
    def _bind(self, case_id: str):
        if case_id != self.case_id:
            self._audit("system", "isolation_violation", f"case:{case_id}", None, False, "cross-case access")
            raise CaseIsolationError(f"memory bound to case {self.case_id}; refused {case_id}")

    def _audit(self, actor, op, key, version, allowed, note=""):
        self._db.execute("INSERT INTO access(ts,actor,op,key,version,allowed,note) VALUES(?,?,?,?,?,?,?)",
                         (now_iso(), actor, op, key, version, int(allowed), note))
        self._db.commit()

    def _deny(self, actor, op, key):
        self._audit(actor, op, key, None, False, "permission denied")
        if self.log is not None:
            self.log.event("permission_violation", agent_id=actor, status="denied",
                           exception_type="permission_denied", details={"op": op, "key": key})
        raise PermissionDenied(f"{actor} may not {op} '{key}'")

    def _latest_version(self, key):
        row = self._db.execute(
            "SELECT MAX(version) FROM entries WHERE case_id=? AND condition_id=? AND run_id=? AND key=?",
            (self.case_id, self.condition_id, self.run_id, key)).fetchone()
        return row[0]

    def _fetch(self, key, version):
        if version is None:
            version = self._latest_version(key)
            if version is None:
                return None
        row = self._db.execute(
            "SELECT key,version,payload,payload_hash,evidence_ids,writer,created_at FROM entries "
            "WHERE case_id=? AND condition_id=? AND run_id=? AND key=? AND version=?",
            (self.case_id, self.condition_id, self.run_id, key, version)).fetchone()
        if row is None:
            return None
        return {"key": row[0], "version": row[1], "payload": json.loads(row[2]), "payload_hash": row[3],
                "evidence_ids": json.loads(row[4]), "writer": row[5], "created_at": row[6]}

    # ------------------------------------------------------------------ spec API
    def put(self, actor: str, case_id: str, stage: str, version, payload, evidence_ids=()) -> int:
        """memory.put(case_id, stage, version, payload, evidence_ids); version None = next."""
        self._bind(case_id)
        if not _allowed(actor, stage, "write"):
            self._deny(actor, "write", stage)
        latest = self._latest_version(stage) or 0
        if version is None:
            version = latest + 1
        elif version <= latest:
            raise ValueError(f"'{stage}' v{version} exists; entries are immutable")
        text = canonical_json(payload)
        self._db.execute(
            "INSERT INTO entries(case_id,condition_id,run_id,key,version,payload,payload_hash,evidence_ids,writer,created_at)"
            " VALUES(?,?,?,?,?,?,?,?,?,?)",
            (self.case_id, self.condition_id, self.run_id, stage, version, text, sha256_text(text),
             json.dumps(sorted(set(evidence_ids))), actor, now_iso()))
        self._db.commit()
        self._audit(actor, "write", stage, version, True)
        return version

    def get(self, actor: str, case_id: str, stage: str, version=None):
        entry = self.get_entry(actor, case_id, stage, version)
        return None if entry is None else entry["payload"]

    def get_entry(self, actor: str, case_id: str, stage: str, version=None):
        self._bind(case_id)
        if not _allowed(actor, stage, "read"):
            self._deny(actor, "read", stage)
        entry = self._fetch(stage, version)
        self._audit(actor, "read", stage, entry["version"] if entry else None, True,
                    "" if entry else "not found")
        return entry

    def latest_version(self, actor: str, stage: str):
        if not _allowed(actor, stage, "read"):
            self._deny(actor, "read", stage)
        return self._latest_version(stage)

    def retrieve_cross_stage(self, actor: str, case_id: str, query: dict) -> dict:
        """Supplementary cross-stage retrieval: the only memory function the
        B2 ablation disables. Essential hand-offs never go through here."""
        self._bind(case_id)
        keys = list(query.get("keys") or ACL.get(actor, {}).get("retrieve", ()))
        if not self.supplementary_retrieval_enabled:
            self._audit(actor, "retrieve", ",".join(keys), None, False, "ablated (B2)")
            if self.log is not None:
                self.log.event("memory_retrieval_ablated", agent_id=actor, status="disabled",
                               details={"query": query})
            return {"enabled": False, "results": []}
        results = []
        for key in keys:
            if not _allowed(actor, key, "retrieve"):
                self._deny(actor, "retrieve", key)
            entry = self._fetch(key, None)
            if entry is None:
                continue
            payload = entry["payload"]
            text = query.get("text")
            if text and text not in canonical_json(payload):
                continue
            ev_filter = set(query.get("evidence_ids") or [])
            if ev_filter and not (ev_filter & set(entry["evidence_ids"])) and entry["evidence_ids"]:
                continue
            results.append({"key": key, "version": entry["version"], "payload": payload})
            self._audit(actor, "retrieve", key, entry["version"], True)
        if self.log is not None:
            self.log.event("memory_retrieval", agent_id=actor, status="ok",
                           details={"query": query, "returned": [(r["key"], r["version"]) for r in results]})
        return {"enabled": True, "results": results}

    def access_log(self) -> list[dict]:
        rows = self._db.execute("SELECT ts,actor,op,key,version,allowed,note FROM access ORDER BY id").fetchall()
        return [dict(zip(("ts", "actor", "op", "key", "version", "allowed", "note"), r)) for r in rows]

    def keys(self) -> list[str]:
        rows = self._db.execute("SELECT DISTINCT key FROM entries WHERE case_id=? ORDER BY key",
                                (self.case_id,)).fetchall()
        return [r[0] for r in rows]

    def view(self, actor: str) -> "MemoryView":
        return MemoryView(self, actor)


class MemoryView:
    """A memory handle bound to one actor; mirrors the spec's minimal interface."""

    def __init__(self, mem: SharedMemory, actor: str):
        self.mem, self.actor = mem, actor
        self.case_id = mem.case_id

    def put(self, stage, payload, evidence_ids=(), version=None):
        return self.mem.put(self.actor, self.case_id, stage, version, payload, evidence_ids)

    def get(self, stage, version=None):
        return self.mem.get(self.actor, self.case_id, stage, version)

    def get_entry(self, stage, version=None):
        return self.mem.get_entry(self.actor, self.case_id, stage, version)

    def latest_version(self, stage):
        return self.mem.latest_version(self.actor, stage)

    def retrieve_cross_stage(self, query: dict) -> dict:
        return self.mem.retrieve_cross_stage(self.actor, self.case_id, query)
