"""Read-only access to a finished (or paused) run directory.

The engine's SharedMemory API records an audit row for every read, which would
modify the run. Evaluation therefore opens memory.sqlite in SQLite read-only
mode and never calls the engine's write paths. RunReader is also a duck-typed
memory view (get / get_entry / latest_version / view), so the engine's own
read helpers (smpf_mas.views, smpf_mas.exports.model.collect) work unchanged.
"""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from ..execlog import ExecutionLog
from ..util import read_json
from ..views import approved_needs, approved_requirements, approved_soc, current_approval


class RunReadError(RuntimeError):
    pass


class RunReader:
    def __init__(self, run_dir):
        self.run_dir = Path(run_dir).resolve()
        info_path = self.run_dir / "run.json"
        db_path = self.run_dir / "memory.sqlite"
        if not info_path.exists() or not db_path.exists():
            raise RunReadError(f"{self.run_dir} is not a run directory (run.json / memory.sqlite missing)")
        self.info = read_json(info_path)
        self._db = sqlite3.connect(db_path.as_uri() + "?mode=ro", uri=True)
        self._log = None

    # ------------------------------------------------------------ lifecycle
    def close(self) -> None:
        if self._db is not None:
            self._db.close()
            self._db = None

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    # ------------------------------------------------------------ identity
    @property
    def run_id(self) -> str:
        return self.info["run_id"]

    @property
    def case_id(self) -> str:
        return self.info["case_id"]

    @property
    def condition(self) -> str:
        return self.info["condition_id"]

    @property
    def is_baseline(self) -> bool:
        return (self.run_dir / "baseline_state.json").exists()

    # ------------------------------------------------------------ memory (duck-typed view)
    @property
    def memory(self):
        return self

    def view(self, actor=None):
        return self

    def _scope(self):
        return (self.case_id, self.condition, self.run_id)

    def latest_version(self, key):
        row = self._db.execute("SELECT MAX(version) FROM entries WHERE case_id=? AND condition_id=? AND run_id=? "
                               "AND key=?", (*self._scope(), key)).fetchone()
        return row[0]

    def get_entry(self, key, version=None):
        if version is None:
            version = self.latest_version(key)
            if version is None:
                return None
        row = self._db.execute(
            "SELECT id,key,version,payload,payload_hash,evidence_ids,writer,created_at FROM entries "
            "WHERE case_id=? AND condition_id=? AND run_id=? AND key=? AND version=?",
            (*self._scope(), key, version)).fetchone()
        if row is None:
            return None
        return {"row_id": row[0], "key": row[1], "version": row[2], "payload": json.loads(row[3]),
                "payload_hash": row[4], "evidence_ids": json.loads(row[5]), "writer": row[6], "created_at": row[7]}

    def get(self, key, version=None):
        e = self.get_entry(key, version)
        return None if e is None else e["payload"]

    def entries(self) -> list[dict]:
        """Every stored version in write order (row id), without payloads."""
        rows = self._db.execute("SELECT id,key,version,writer,created_at,case_id,condition_id,run_id FROM entries "
                                "ORDER BY id").fetchall()
        return [dict(zip(("row_id", "key", "version", "writer", "created_at", "case_id", "condition_id", "run_id"), r))
                for r in rows]

    def keys(self) -> list[str]:
        return sorted({e["key"] for e in self.entries()})

    def access_log(self) -> list[dict]:
        from ..memory import read_access_log  # 0.14.0: legacy access table + the memory_access.sqlite sidecar
        return [{k: r[k] for k in ("id", "ts", "actor", "op", "key", "version", "allowed", "note")}
                for r in read_access_log(self.run_dir / "memory.sqlite")]

    def binding(self):
        row = self._db.execute("SELECT v FROM meta WHERE k='binding'").fetchone()
        return json.loads(row[0]) if row else None

    # ------------------------------------------------------------ log
    def _execlog(self) -> ExecutionLog:
        return ExecutionLog(self.run_dir / "execution_log.jsonl", self.run_id, self.condition, self.case_id)

    def log(self) -> list[dict]:
        if self._log is None:
            p = self.run_dir / "execution_log.jsonl"
            self._log = self._execlog().read() if p.exists() else []
        return self._log

    def log_verify(self) -> tuple[bool, list[str]]:
        if not (self.run_dir / "execution_log.jsonl").exists():
            return False, ["execution_log.jsonl missing"]
        return self._execlog().verify()

    def events(self, *types) -> list[dict]:
        return [e for e in self.log() if not types or e["event_type"] in types]

    # ------------------------------------------------------------ state
    def state(self) -> dict:
        if self.is_baseline:
            return read_json(self.run_dir / "baseline_state.json")
        return self.get("workflow/state") or {}

    def status(self) -> str | None:
        return self.state().get("status")

    def phase(self) -> str | None:
        if self.is_baseline:
            st = self.state()
            if st.get("status") == "completed":
                return "completed"
            from ..baseline import steps_for  # 0.10.1: the step list depends on the run's rule set
            return next((s for s in steps_for(self.info.get("config")) if s not in st.get("done", [])), "completed")
        return self.state().get("phase")

    def authorization(self) -> dict:
        return (self.get("input/case_meta") or {}).get("authorization") or {}

    def case_type(self) -> str | None:
        return (self.get("input/case_meta") or {}).get("case_type")

    def evidence(self) -> dict:
        return {e["evidence_id"]: e for e in self.get("input/evidence") or []}


def run_items(r: RunReader) -> dict:
    """The run's delivered items. Condition B: gate-approved snapshots (current
    approvals only). Condition A (no gates): its own final stage outputs, i.e.
    non-abstained URs, DRs in the calculator's active set (all proposed DRs when
    no calculation ran) and SOC assessments of those DRs."""
    if r.condition == "A":
        env1 = r.get("stage1/needs") or {"needs": []}
        needs = [n for n in env1["needs"] if n.get("status") != "abstain"]
        env2 = r.get("stage2/requirements") or {"requirements": []}
        calc2 = r.get("stage2/qfd_calc")
        if calc2 and calc2.get("active_requirement_ids") is not None:
            active = set(calc2["active_requirement_ids"])
            reqs = [x for x in env2["requirements"] if x["requirement_id"] in active]
        else:
            reqs = [x for x in env2["requirements"] if x.get("status") != "abstain"]
        ids = {x["requirement_id"] for x in reqs}
        soc = [a for a in (r.get("stage3/soc") or {"assessments": []})["assessments"] if a["requirement_id"] in ids]
        pri = r.get("stage4/prioritization")
        final = r.get("stage4/final_selection") if pri else None
        scope = "condition A: final stage outputs (no Stage Gates exist in A)"
    else:
        needs = approved_needs(r)
        reqs, calc2 = approved_requirements(r)
        soc, _ = approved_soc(r)
        ap4 = current_approval(r, "G4")
        pri = final = None
        if ap4:
            ref = ap4.get("prioritization_ref")
            pri = r.get(ref["key"], ref["version"]) if ref else None
            fref = ap4.get("final_selection_ref")
            final = r.get(fref["key"], fref["version"]) if fref else None
        scope = "condition B: gate-approved items (current G1/G2/G3/G4 approvals)"
    return {"needs": needs, "requirements": reqs, "soc": soc, "prioritization": pri, "final_selection": final,
            "scope": scope}
