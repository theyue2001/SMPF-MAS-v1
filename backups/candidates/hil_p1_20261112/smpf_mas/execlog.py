"""Execution Log (06/02 §2): append-only JSONL, one file per run, hash-chained.

Same record format for condition A and B; MAS-only fields stay null in A.
"""
from __future__ import annotations

import json
import threading
from pathlib import Path

from . import METHOD_VERSION, SCHEMA_VERSION
from .schema import validate_named
from .util import canonical_json, now_iso, sha256_text

GENESIS = "0" * 64
_FIELDS = ("stage", "gate_id", "agent_id", "status", "exception_type", "reviewer_role", "decision",
           "original_output_ref", "corrected_output_ref", "model_version", "prompt_version",
           "input_hash", "output_hash", "started_at", "ended_at", "duration_ms", "tokens_in",
           "tokens_out", "retries", "error", "details")


class LogIntegrityError(RuntimeError):
    pass


class ExecutionLog:
    def __init__(self, path: Path, run_id: str, condition_id: str, case_id: str):
        self.path = Path(path)
        self.run_id, self.condition_id, self.case_id = run_id, condition_id, case_id
        self._lock = threading.Lock()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        records = self.read()
        self._seq = records[-1]["seq"] if records else 0
        self._prev = records[-1]["hash"] if records else GENESIS

    def append(self, run_id: str, condition_id: str, event: dict) -> dict:
        """Spec interface: log.append(run_id, condition_id, event)."""
        if run_id != self.run_id or condition_id != self.condition_id:
            raise LogIntegrityError("log belongs to another run/condition (case isolation)")
        with self._lock:
            rec = {"seq": self._seq + 1, "ts": now_iso(), "run_id": run_id,
                   "condition_id": condition_id, "case_id": self.case_id,
                   "event_type": event["event_type"],
                   "method_version": event.get("method_version", METHOD_VERSION),
                   "schema_version": event.get("schema_version", SCHEMA_VERSION),
                   "evidence_ids": list(event.get("evidence_ids") or [])}
            for k in _FIELDS:
                rec[k] = event.get(k)
            rec["prev_hash"] = self._prev
            rec["hash"] = sha256_text(self._prev + canonical_json(rec))
            errs = validate_named("execution_log_event", rec)
            if errs:
                raise LogIntegrityError(f"invalid log event: {errs}")
            with self.path.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
            self._seq, self._prev = rec["seq"], rec["hash"]
            return rec

    def event(self, event_type: str, **fields) -> dict:
        return self.append(self.run_id, self.condition_id, {"event_type": event_type, **fields})

    def read(self) -> list[dict]:
        if not self.path.exists():
            return []
        return [json.loads(line) for line in self.path.read_text(encoding="utf-8").splitlines() if line.strip()]

    def verify(self) -> tuple[bool, list[str]]:
        problems, prev = [], GENESIS
        for i, rec in enumerate(self.read(), 1):
            body = {k: v for k, v in rec.items() if k != "hash"}
            if rec.get("seq") != i:
                problems.append(f"seq {rec.get('seq')} at line {i}")
            if rec.get("prev_hash") != prev:
                problems.append(f"line {i}: prev_hash mismatch")
            if sha256_text(prev + canonical_json(body)) != rec.get("hash"):
                problems.append(f"line {i}: content hash mismatch")
            prev = rec.get("hash")
        return (not problems), problems
