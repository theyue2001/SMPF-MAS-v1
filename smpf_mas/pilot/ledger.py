"""Append-only, hash-chained JSONL ledgers for the pilot environment (pilot_ledger.jsonl, usage_ledger.jsonl).

Same chaining idea as the engine's Execution Log (execlog.py), kept separate because a pilot ledger spans several
runs and conditions and must never be mistaken for a run's own log.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

from ..util import canonical_json, now_iso, sha256_text

GENESIS = "0" * 64


def session_info(orchestrator_model: str | None = None) -> dict:
    """Who drives this command. The model ID is DECLARED by the orchestrating session (Claude Code does not expose
    it to the process); it is recorded as declared, never as verified."""
    env = os.environ
    return {"claude_code_session_id": env.get("CLAUDE_CODE_SESSION_ID"),
            "ai_agent": env.get("AI_AGENT"),
            "claude_effort": env.get("CLAUDE_EFFORT"),
            "orchestrator_model_declared": orchestrator_model,
            "pid": os.getpid()}


class LedgerError(RuntimeError):
    pass


class Ledger:
    def __init__(self, path):
        self.path = Path(path)

    def read(self) -> list[dict]:
        if not self.path.exists():
            return []
        return [json.loads(line) for line in self.path.read_text(encoding="utf-8").splitlines() if line.strip()]

    def append(self, event_type: str, data: dict | None = None, session: dict | None = None) -> dict:
        from ..control import file_lock  # 0.13.0 (C03): read-chain-append under an OS lock, never two appenders
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with file_lock(self.path.with_name(self.path.name + ".lock"), timeout=30.0):
            records = self.read()
            prev = records[-1]["hash"] if records else GENESIS
            rec = {"seq": (records[-1]["seq"] + 1) if records else 1, "ts": now_iso(), "event_type": event_type,
                   "session": session or session_info(), "data": data or {}, "prev_hash": prev}
            rec["hash"] = sha256_text(prev + canonical_json(rec))
            with self.path.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
        return rec

    def verify(self) -> tuple[bool, list[str]]:
        problems, prev = [], GENESIS
        for i, rec in enumerate(self.read(), 1):
            body = {k: v for k, v in rec.items() if k != "hash"}
            if rec.get("seq") != i:
                problems.append(f"{self.path.name}: seq {rec.get('seq')} at line {i}")
            if rec.get("prev_hash") != prev:
                problems.append(f"{self.path.name}: line {i} prev_hash mismatch")
            if sha256_text(prev + canonical_json(body)) != rec.get("hash"):
                problems.append(f"{self.path.name}: line {i} content hash mismatch")
            prev = rec.get("hash")
        return not problems, problems
