"""Run control plane (engine 0.13.0, R3 B1; experiment-control C02-C04, C03, C06 and D07 technical retries).

Development integration of the researcher-approved control rules in the v0.5-R3 experiment-control package
(02_實驗控制/02_實驗控制與異常處理.md). It changes no Stage Gate, formula, score or research rule; it controls who may
write a run, how a task packet moves from the engine to a subagent and back, and whether what the engine consumed is
still what it consumed.

Per run (new runs only; a run dir without `control.sqlite` is a legacy run and keeps the pre-0.13 behaviour):

* `control.sqlite` - lease (one owning Claude Code session per run, with a generation number), task-packet state
  machine (pending -> claimed -> submitted -> consumed; technical rejections; quarantine), and a hash-chained event
  table that also records every refusal (conflict events).
* `.run.lock` - an OS file lock (fcntl.flock / msvcrt.locking) held while a command writes the run. The kernel
  releases it when the process ends, so there is no stale-lock deletion and no time-out takeover.
* `consumed/<task_id>/` - read-only byte copies of every consumed task packet and output (C04 snapshot).
* an append-only, hash-chained mirror of the packet ledger OUTSIDE the run dir
  (`$SMPF_AUDIT_ROOT/<run_id>/control_mirror.jsonl`, default `~/.smpf_mas/audit`), so the baseline hashes are not
  only stored next to the files they protect.

`verify_run` recomputes every consumed snapshot and original output hash, compares them with both ledgers, scans the
packet folders for files that are not allowlisted (C02 second line of defence), and checks the execution-log hash
chain, the control-event chain and every Shared Memory payload hash (opened read-only). `guard` runs it before every
command that writes the run (advance / decide / retry / reissue / export, and pilot advance); any problem marks the
run PROVENANCE_COMPROMISED, writes an incident record and stops it for good. The originals are never modified or
deleted; a compromised run is development evidence only and a new run is needed (C04).
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import socket
import sqlite3
import stat
import sys
import time
from contextlib import contextmanager
from pathlib import Path

from .util import canonical_json, now_iso, sha256_text

PROTOCOL = "smpf-run-control/1"
DB_NAME = "control.sqlite"
LOCK_NAME = ".run.lock"
CONSUMED_DIR = "consumed"
QUARANTINE_DIR = "quarantine"
INCIDENT_DIR = "integrity_incidents"
TASKS_DIR = "agent_tasks"
ALLOWED_PACKET_FILES = frozenset({"task.json", "output.json"})
MAX_TECHNICAL_RETRIES = 2          # D07: automatic retries after the initial attempt (initial attempt not counted)
COMPROMISED = "PROVENANCE_COMPROMISED"
GENESIS = "0" * 64
LIVE_STATES = ("pending", "claimed")
STATES = ("pending", "claimed", "consumed", "rejected_technical", "technical_exhausted")


# ------------------------------------------------------------------ errors
class ControlError(RuntimeError):
    """A control-plane refusal. `code` is stable; the CLI prints {"error": code, "detail": str}."""
    code = "CONTROL_REFUSED"


class LeaseRefused(ControlError):
    code = "RUN_OWNED_BY_ANOTHER_SESSION"


class CopyRefused(LeaseRefused):
    code = "RAW_COPY_READ_ONLY"


class PacketRefused(ControlError):
    code = "PACKET_REFUSED"


class TechnicalRetryExhausted(ControlError):
    code = "TECHNICAL_RETRIES_EXHAUSTED"


class ProvenanceCompromised(ControlError):
    code = COMPROMISED


class LockTimeout(ControlError):
    code = "RUN_BUSY"


# ------------------------------------------------------------------ helpers
def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path) -> str:
    return sha256_bytes(Path(path).read_bytes())


def actor() -> dict:
    """Who is acting. Inside Claude Code (CLAUDECODE set) the session id identifies the orchestrator; outside it the
    person at their own terminal / local UI is acting (the person is the authority, as in runguard 0.4.7)."""
    inside = bool(os.environ.get("CLAUDECODE"))
    return {"kind": "claude_code" if inside else "person",
            "session_id": os.environ.get("CLAUDE_CODE_SESSION_ID") or None,
            "pid": os.getpid(), "host": socket.gethostname()}


def _who(act: dict) -> str:
    return f"{act['kind']}:{(act.get('session_id') or 'none')[:12]}@{act.get('host')}/{act.get('pid')}"


def enabled(run_dir) -> bool:
    return (Path(run_dir) / DB_NAME).is_file()


def audit_root() -> Path:
    # 0.14.0 (R3 B2, C01): inside an execution package the mirror goes to that package's own audit directory
    from .isolation.package import audit_root_override
    pkg = audit_root_override()
    if pkg is not None:
        return pkg
    return Path(os.environ.get("SMPF_AUDIT_ROOT") or (Path.home() / ".smpf_mas" / "audit"))


def _set_read_only(path: Path) -> None:
    try:
        path.chmod(stat.S_IRUSR | stat.S_IRGRP | stat.S_IROTH)
    except OSError:
        pass


# ------------------------------------------------------------------ OS file lock
if sys.platform == "win32":  # pragma: no cover - exercised on Windows only
    import msvcrt

    def _try_lock(fd: int) -> None:
        os.lseek(fd, 0, os.SEEK_SET)
        msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)

    def _unlock(fd: int) -> None:
        os.lseek(fd, 0, os.SEEK_SET)
        msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
else:
    import fcntl

    def _try_lock(fd: int) -> None:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)

    def _unlock(fd: int) -> None:
        fcntl.flock(fd, fcntl.LOCK_UN)


@contextmanager
def file_lock(path, timeout: float = 15.0, poll: float = 0.1, describe: dict | None = None):
    """Exclusive OS lock on `path` (created if needed, never deleted). Released by the kernel when the process ends,
    so a crashed holder never leaves a lock that someone must 'steal' (C03: no time-out takeover)."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(str(path), os.O_RDWR | os.O_CREAT, 0o644)
    deadline = time.monotonic() + timeout
    try:
        while True:
            try:
                _try_lock(fd)
                break
            except OSError:
                if time.monotonic() > deadline:
                    holder = ""
                    try:
                        holder = Path(path).read_text(encoding="utf-8", errors="replace")[:300]
                    except OSError:
                        pass
                    raise LockTimeout(f"{path.parent} is busy: another process holds {path.name} ({holder or 'holder unknown'})")
                time.sleep(poll)
        try:
            os.ftruncate(fd, 0)
            os.lseek(fd, 0, os.SEEK_SET)
            os.write(fd, json.dumps({"at": now_iso(), **(describe or {})}, ensure_ascii=False).encode("utf-8"))
        except OSError:
            pass
        yield
    finally:
        try:
            _unlock(fd)
        except OSError:
            pass
        os.close(fd)


# ------------------------------------------------------------------ audit mirror (outside the run dir)
class AuditMirror:
    """Append-only, hash-chained JSONL copy of the packet ledger kept outside the run dir. Keyed by run id AND
    control id, so a sandbox fork (same run id, re-keyed control) never writes into its parent's mirror."""

    def __init__(self, run_id: str, control_id: str | None = None):
        self.path = audit_root() / run_id / f"{control_id or 'control'}_mirror.jsonl"

    def read(self) -> list[dict]:
        if not self.path.is_file():
            return []
        return [json.loads(line) for line in self.path.read_text(encoding="utf-8").splitlines() if line.strip()]

    def append(self, kind: str, data: dict) -> None:
        with file_lock(self.path.with_suffix(".lock"), timeout=30.0):
            recs = self.read()
            prev = recs[-1]["hash"] if recs else GENESIS
            rec = {"seq": len(recs) + 1, "ts": now_iso(), "kind": kind, "data": data, "prev_hash": prev}
            rec["hash"] = sha256_text(prev + canonical_json(rec))
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(rec, ensure_ascii=False) + "\n")

    def verify(self) -> list[str]:
        problems, prev = [], GENESIS
        for i, rec in enumerate(self.read(), 1):
            body = {k: v for k, v in rec.items() if k != "hash"}
            if rec.get("seq") != i or rec.get("prev_hash") != prev or sha256_text(prev + canonical_json(body)) != rec.get("hash"):
                problems.append(f"audit mirror {self.path}: hash chain broken at line {i}")
                break
            prev = rec["hash"]
        return problems


# ------------------------------------------------------------------ the control database
_SCHEMA = """
CREATE TABLE IF NOT EXISTS meta(k TEXT PRIMARY KEY, v TEXT);
CREATE TABLE IF NOT EXISTS lease(generation INTEGER PRIMARY KEY, owner_kind TEXT, owner_session_id TEXT,
    owner_label TEXT, host TEXT, pid INTEGER, acquired_at TEXT, ended_at TEXT, end_reason TEXT, ended_by TEXT);
CREATE TABLE IF NOT EXISTS packets(task_id TEXT PRIMARY KEY, base_id TEXT, tech_index INTEGER, kind TEXT,
    agent_id TEXT, task TEXT, attempt INTEGER, packet_dir TEXT, packet_sha256 TEXT, state TEXT, created_at TEXT,
    created_generation INTEGER, claim_generation INTEGER, claimed_by TEXT, claimed_at TEXT, submitted_at TEXT,
    output_sha256 TEXT, snapshot_dir TEXT, consumed_at TEXT, reason TEXT);
CREATE TABLE IF NOT EXISTS events(seq INTEGER PRIMARY KEY, ts TEXT, kind TEXT, task_id TEXT, actor TEXT,
    details TEXT, prev_hash TEXT, hash TEXT);
CREATE TABLE IF NOT EXISTS grants(id INTEGER PRIMARY KEY AUTOINCREMENT, base_id TEXT, granted_at TEXT, by_actor TEXT,
    reason TEXT);
"""
_PACKET_COLS = ("task_id", "base_id", "tech_index", "kind", "agent_id", "task", "attempt", "packet_dir",
                "packet_sha256", "state", "created_at", "created_generation", "claim_generation", "claimed_by",
                "claimed_at", "submitted_at", "output_sha256", "snapshot_dir", "consumed_at", "reason")


class RunControl:
    """Connection to one run's control.sqlite. Use as a context manager."""

    def __init__(self, run_dir, create: bool = False, read_only: bool = False):
        self.run_dir = Path(run_dir).resolve()
        self.path = self.run_dir / DB_NAME
        if not self.path.is_file() and not create:
            raise ControlError(f"{self.run_dir} has no {DB_NAME} (a legacy run without the 0.13 control plane)")
        if read_only:
            self.db = sqlite3.connect(f"file:{self.path}?mode=ro", uri=True, timeout=30, isolation_level=None)
        else:
            self.run_dir.mkdir(parents=True, exist_ok=True)
            self.db = sqlite3.connect(str(self.path), timeout=30, isolation_level=None)
            self.db.executescript(_SCHEMA)
        self.read_only = read_only

    def close(self) -> None:
        self.db.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    @contextmanager
    def tx(self):
        """BEGIN IMMEDIATE ... COMMIT: one writer at a time across processes (compare-and-swap transitions)."""
        self.db.execute("BEGIN IMMEDIATE")
        try:
            yield
            self.db.execute("COMMIT")
        except BaseException:
            self.db.execute("ROLLBACK")
            raise

    # -------------------------------------------------------------- meta / events
    def meta(self, key: str, default=None):
        row = self.db.execute("SELECT v FROM meta WHERE k=?", (key,)).fetchone()
        return json.loads(row[0]) if row else default

    def _set_meta(self, key: str, value) -> None:
        self.db.execute("INSERT OR REPLACE INTO meta VALUES(?,?)", (key, json.dumps(value, ensure_ascii=False)))

    def mirror(self) -> AuditMirror:
        m = AuditMirror(self.meta("run_id"), self.meta("control_id"))
        recorded = self.meta("audit_mirror")
        if recorded:  # engine 0.20.4 (R3 C): the place recorded at creation, whichever engine copy or caller asks
            m.path = Path(recorded)
        return m

    def _location_problem(self, act: dict | None) -> str | None:
        """Inside a write transaction. A run dir copied elsewhere carries the original's control id: writing in the
        copy would mix its packets into the original's audit mirror. A raw copy is read-only (a sandbox is made with
        `sandbox fork`, which re-keys the control plane). A run dir that was MOVED (the recorded place no longer holds
        this control id) is accepted and the move is recorded."""
        recorded = self.meta("run_dir")
        if not recorded or Path(recorded) == self.run_dir:
            return None
        other = Path(recorded) / DB_NAME
        same = False
        if other.is_file():
            try:
                con = sqlite3.connect(f"file:{other}?mode=ro", uri=True)
                try:
                    row = con.execute("SELECT v FROM meta WHERE k='control_id'").fetchone()
                finally:
                    con.close()
                same = bool(row) and json.loads(row[0]) == self.meta("control_id")
            except sqlite3.Error:
                same = True  # cannot tell: treat as a copy (read-only)
        if same:
            self._event("copy_write_refused", None, act, {"recorded_run_dir": recorded,
                                                          "this_run_dir": str(self.run_dir)})
            return (f"refused: {self.run_dir} is a copy of the run at {recorded} (same control id); a raw copy is "
                    "read-only. Make a sandbox with `python -m smpf_mas pilot-fork` (re-keys the control plane), or "
                    "work in the original run dir.")
        self._set_meta("run_dir", str(self.run_dir))
        self._event("run_dir_moved", None, act, {"from": recorded, "to": str(self.run_dir)})
        return None

    def _event(self, kind: str, task_id: str | None, act: dict | None, details: dict | None = None) -> dict:
        row = self.db.execute("SELECT seq, hash FROM events ORDER BY seq DESC LIMIT 1").fetchone()
        seq, prev = (row[0] + 1, row[1]) if row else (1, GENESIS)
        body = {"seq": seq, "ts": now_iso(), "kind": kind, "task_id": task_id,
                "actor": _who(act) if act else "engine", "details": details or {}, "prev_hash": prev}
        h = sha256_text(prev + canonical_json(body))
        self.db.execute("INSERT INTO events VALUES(?,?,?,?,?,?,?,?)",
                        (seq, body["ts"], kind, task_id, body["actor"], json.dumps(body["details"], ensure_ascii=False),
                         prev, h))
        return {**body, "hash": h}

    def record(self, kind: str, task_id: str | None = None, act: dict | None = None, details: dict | None = None) -> dict:
        """A stand-alone event (its own transaction), e.g. a refusal raised outside any transition."""
        with self.tx():
            return self._event(kind, task_id, act, details)

    def events(self, kind: str | None = None) -> list[dict]:
        q = "SELECT seq, ts, kind, task_id, actor, details, prev_hash, hash FROM events"
        rows = self.db.execute(q + (" WHERE kind=?" if kind else "") + " ORDER BY seq", (kind,) if kind else ()).fetchall()
        return [{"seq": r[0], "ts": r[1], "kind": r[2], "task_id": r[3], "actor": r[4], "details": json.loads(r[5]),
                 "prev_hash": r[6], "hash": r[7]} for r in rows]

    def verify_events(self) -> list[str]:
        prev = GENESIS
        for i, e in enumerate(self.events(), 1):
            body = {k: e[k] for k in ("seq", "ts", "kind", "task_id", "actor", "details", "prev_hash")}
            if e["seq"] != i or e["prev_hash"] != prev or sha256_text(prev + canonical_json(body)) != e["hash"]:
                return [f"control event chain broken at seq {e['seq']}"]
            prev = e["hash"]
        return []

    # -------------------------------------------------------------- lease (C03)
    def current_lease(self) -> dict | None:
        row = self.db.execute("SELECT generation, owner_kind, owner_session_id, owner_label, host, pid, acquired_at "
                              "FROM lease WHERE ended_at IS NULL ORDER BY generation DESC LIMIT 1").fetchone()
        if not row:
            return None
        return dict(zip(("generation", "owner_kind", "owner_session_id", "owner_label", "host", "pid", "acquired_at"), row))

    def generation(self) -> int:
        row = self.db.execute("SELECT MAX(generation) FROM lease").fetchone()
        return int(row[0] or 0)

    def _acquire(self, act: dict, label: str | None, how: str) -> dict:
        gen = self.generation() + 1
        self.db.execute("INSERT INTO lease(generation, owner_kind, owner_session_id, owner_label, host, pid, acquired_at)"
                        " VALUES(?,?,?,?,?,?,?)", (gen, act["kind"], act["session_id"], label, act["host"], act["pid"],
                                                   now_iso()))
        self._event("lease_acquired", None, act, {"generation": gen, "how": how, "label": label})
        return self.current_lease()

    def ensure_writer(self, act: dict | None = None, label: str | None = None) -> dict:
        """Compare-and-swap ownership check before any write. A Claude Code session becomes the owner when the run has
        none (generation + 1); a different session is refused and the refusal is recorded. The person acting outside
        Claude Code is always allowed (and recorded when the run is owned by a session)."""
        act = act or actor()
        with self.tx():
            copy_refusal = self._location_problem(act)
            cur = self.current_lease()
            if copy_refusal:
                refuse = None
            elif act["kind"] == "person":
                return {"generation": cur["generation"] if cur else self.generation(), "writer": "person",
                        "owner": cur}
            elif not act.get("session_id"):
                self._event("lease_refused", None, act, {"reason": "no CLAUDE_CODE_SESSION_ID"})
                refuse = ("refused: this Claude Code process has no CLAUDE_CODE_SESSION_ID, so its ownership of the "
                          "run cannot be established; run the command from the person's own terminal instead")
            elif cur is None:
                return {**self._acquire(act, label, "auto: first writing session"), "writer": "owner"}
            elif cur["owner_session_id"] == act["session_id"]:
                return {**cur, "writer": "owner"}
            else:
                self._event("lease_conflict", None, act, {"owner_session_id": cur["owner_session_id"],
                                                          "owner_generation": cur["generation"]})
                refuse = (f"refused: run {self.run_dir.name} is owned by Claude Code session "
                          f"{cur['owner_label'] or ''} ({(cur['owner_session_id'] or '')[:8]}, generation "
                          f"{cur['generation']}, since {cur['acquired_at']}); this session "
                          f"({(act['session_id'] or '')[:8]}) may only use read-only commands. Ownership never "
                          "expires by time: the person must confirm the owner stopped and run `python -m smpf_mas "
                          "takeover-run <run_dir> --reason ... --old-owner-stopped` in their own terminal.")
        if copy_refusal:
            raise CopyRefused(copy_refusal)
        raise LeaseRefused(refuse)

    def takeover(self, reason: str, old_owner_stopped: bool, act: dict | None = None,
                 to_session: str | None = None, label: str | None = None) -> dict:
        """C03/C06: only the person (outside Claude Code), after confirming the old owner stopped, ends the current
        lease. The next generation starts when a session writes (or immediately for --to-session)."""
        act = act or actor()
        if act["kind"] != "person":
            self.record("takeover_refused", None, act, {"reason": "only the person, in their own terminal"})
            raise LeaseRefused("refused: a takeover is made by the person in their own terminal (outside Claude Code)")
        if not old_owner_stopped or not (reason or "").strip():
            raise LeaseRefused("refused: a takeover needs --reason and --old-owner-stopped (the person confirms the old "
                               "owner session is no longer running)")
        with self.tx():
            cur = self.current_lease()
            if cur:
                self.db.execute("UPDATE lease SET ended_at=?, end_reason=?, ended_by=? WHERE generation=?",
                                (now_iso(), f"takeover: {reason.strip()}", _who(act), cur["generation"]))
            stale = [r[0] for r in self.db.execute("SELECT task_id FROM packets WHERE state='claimed'").fetchall()]
            self._event("lease_takeover", None, act, {"ended_generation": cur["generation"] if cur else None,
                                                      "reason": reason.strip(), "old_owner_stopped": True,
                                                      "claimed_packets_from_older_generation": stale})
            if to_session:
                new = {"kind": "claude_code", "session_id": to_session, "host": act["host"], "pid": None}
                return self._acquire(new, label, f"takeover by the person: {reason.strip()}")
        return {"owner": None, "generation": self.generation(), "claimed_packets_from_older_generation": stale}

    def release(self, reason: str | None, act: dict | None = None) -> dict:
        act = act or actor()
        with self.tx():
            cur = self.current_lease()
            if cur is None:
                return {"owner": None, "generation": self.generation()}
            if act["kind"] != "person" and act.get("session_id") != cur["owner_session_id"]:
                self._event("release_refused", None, act, {"owner_session_id": cur["owner_session_id"]})
                refused = True
            else:
                self.db.execute("UPDATE lease SET ended_at=?, end_reason=?, ended_by=? WHERE generation=?",
                                (now_iso(), f"release: {reason or ''}".strip(), _who(act), cur["generation"]))
                self._event("lease_released", None, act, {"generation": cur["generation"], "reason": reason})
                refused = False
        if refused:
            raise LeaseRefused("refused: only the owning session or the person may release the run")
        return {"owner": None, "generation": self.generation()}

    # -------------------------------------------------------------- packets (C03 state machine)
    def packet(self, task_id: str) -> dict | None:
        row = self.db.execute(f"SELECT {', '.join(_PACKET_COLS)} FROM packets WHERE task_id=?", (task_id,)).fetchone()
        return dict(zip(_PACKET_COLS, row)) if row else None

    def packets(self) -> list[dict]:
        rows = self.db.execute(f"SELECT {', '.join(_PACKET_COLS)} FROM packets ORDER BY created_at, task_id").fetchall()
        return [dict(zip(_PACKET_COLS, r)) for r in rows]

    def chain(self, base_id: str) -> list[dict]:
        rows = self.db.execute(f"SELECT {', '.join(_PACKET_COLS)} FROM packets WHERE base_id=? ORDER BY tech_index",
                               (base_id,)).fetchall()
        return [dict(zip(_PACKET_COLS, r)) for r in rows]

    def technical_allowance(self, base_id: str) -> int:
        """Total attempts allowed for one task: the initial one + MAX_TECHNICAL_RETRIES + person-granted extras."""
        extra = self.db.execute("SELECT COUNT(*) FROM grants WHERE base_id=?", (base_id,)).fetchone()[0]
        return 1 + MAX_TECHNICAL_RETRIES + int(extra)

    def register(self, task_id: str, base_id: str, tech_index: int, kind: str, agent_id: str, task: str,
                 attempt: int, packet_dir: Path, packet_sha256: str) -> dict:
        rel = Path(packet_dir).resolve().relative_to(self.run_dir).as_posix()
        with self.tx():
            have = self.packet(task_id)
            if have:
                if have["packet_sha256"] != packet_sha256:
                    self._event("packet_rewrite_refused", task_id, None, {"recorded": have["packet_sha256"],
                                                                          "new": packet_sha256})
                    raise_it = True
                else:
                    return have
            else:
                raise_it = False
                self.db.execute(f"INSERT INTO packets({', '.join(_PACKET_COLS)}) VALUES({', '.join('?' * len(_PACKET_COLS))})",
                                (task_id, base_id, tech_index, kind, agent_id, task, attempt, rel, packet_sha256,
                                 "pending", now_iso(), self.generation(), None, None, None, None, None, None, None, None))
                self._event("packet_created", task_id, None, {"base_id": base_id, "tech_index": tech_index,
                                                              "kind": kind, "agent_id": agent_id, "task": task,
                                                              "attempt": attempt, "packet_sha256": packet_sha256})
        if raise_it:
            raise PacketRefused(f"refused: packet {task_id} already exists with different content; packets are never "
                                "rewritten (a retry uses a new attempt / technical index)")
        self.mirror().append("packet_created", {"task_id": task_id, "packet_sha256": packet_sha256})
        return self.packet(task_id)

    def claim(self, task_id: str, act: dict | None = None) -> dict:
        """pending -> claimed (atomic). Also re-claims a packet claimed under an older generation when no output was
        written. Every refusal is recorded."""
        act = act or actor()
        lease = self.ensure_writer(act)
        gen = lease["generation"]
        who = act.get("session_id") or act["kind"]
        with self.tx():
            p = self.packet(task_id)
            problem = None
            if p is None:
                problem = "unknown packet (not issued by the engine for this run)"
            else:
                pdir = self.run_dir / p["packet_dir"]
                tp = pdir / "task.json"
                if not tp.is_file() or tp.is_symlink() or sha256_file(tp) != p["packet_sha256"]:
                    problem = "task.json missing or changed since the engine wrote it"
                elif p["state"] == "pending":
                    self.db.execute("UPDATE packets SET state='claimed', claim_generation=?, claimed_by=?, claimed_at=? "
                                    "WHERE task_id=? AND state='pending'", (gen, who, now_iso(), task_id))
                    self._event("packet_claimed", task_id, act, {"generation": gen})
                elif p["state"] == "claimed" and (p["claim_generation"] or 0) < gen and not (pdir / "output.json").exists():
                    self.db.execute("UPDATE packets SET claim_generation=?, claimed_by=?, claimed_at=? WHERE task_id=?",
                                    (gen, who, now_iso(), task_id))
                    self._event("packet_reclaimed", task_id, act, {"generation": gen,
                                                                   "previous_generation": p["claim_generation"]})
                else:
                    problem = (f"state is {p['state']} (claimed by {p['claimed_by']} at {p['claimed_at']}, generation "
                               f"{p['claim_generation']}); a packet is dispatched once")
            if problem:
                self._event("claim_refused", task_id, act, {"problem": problem})
        if problem:
            raise PacketRefused(f"refused: cannot claim {task_id}: {problem}")
        return self.packet(task_id)

    # -------------------------------------------------------------- consume (C02 collector, C04 snapshot)
    def _stray(self, pdir: Path) -> list[dict]:
        out = []
        for child in sorted(pdir.iterdir(), key=lambda c: c.name):
            if child.name in ALLOWED_PACKET_FILES and child.is_file() and not child.is_symlink():
                continue
            entry = {"path": child.relative_to(self.run_dir).as_posix(),
                     "type": "symlink" if child.is_symlink() else ("dir" if child.is_dir() else "file")}
            if entry["type"] == "file":
                entry["sha256"] = sha256_file(child)
            out.append(entry)
        return out

    def _packet_dir_problem(self, p: dict) -> str | None:
        pdir = self.run_dir / p["packet_dir"]
        tasks = (self.run_dir / TASKS_DIR).resolve()
        if pdir.is_symlink() or not pdir.is_dir():
            return "packet folder missing or a symlink"
        try:
            pdir.resolve().relative_to(tasks)
        except ValueError:
            return "packet folder resolves outside this run's agent_tasks"
        return None

    def consume(self, task_id: str) -> dict:
        """Ingest one answered packet. Returns {"status": "consumed"|"reread", "payload", "output_sha256"} or
        {"status": "technical", "reason", "output_sha256"} for an unreadable answer (D07). Refusals raise."""
        p = self.packet(task_id)
        if p is None:
            raise PacketRefused(f"refused: {task_id} was not issued by the engine for this run")
        problem = self._packet_dir_problem(p)
        pdir = self.run_dir / p["packet_dir"]
        out = pdir / "output.json"
        stray = [] if problem else self._stray(pdir)
        if not problem and stray:
            problem = f"files that are not allowlisted in the packet folder: {[s['path'] for s in stray]}"
        if not problem and (not out.is_file() or out.is_symlink()):
            problem = "output.json missing or not a regular file"
        if not problem and sha256_file(pdir / "task.json") != p["packet_sha256"]:
            problem = "task.json changed since the engine wrote it"
        if problem:
            self.record("consume_refused", task_id, actor(), {"problem": problem, "stray": stray})
            raise PacketRefused(f"refused: {task_id} not consumed: {problem}. The stage does not advance; nothing was "
                                "deleted. The person can isolate the files with `python -m smpf_mas quarantine-packet`.")
        raw = out.read_bytes()
        digest = sha256_bytes(raw)
        if p["state"] == "consumed":  # idempotent re-read; never a second consumption
            if digest != p["output_sha256"]:
                self.mark_compromised([f"{task_id}: consumed output.json changed after consumption "
                                       f"({p['output_sha256'][:12]} -> {digest[:12]})"])
                raise ProvenanceCompromised(f"{task_id}: the consumed output was overwritten; run marked {COMPROMISED}")
            return {"status": "reread", "payload": _payload(raw), "output_sha256": digest}
        if p["state"] != "claimed":
            why = ("an output was written for a packet nobody claimed" if p["state"] == "pending"
                   else f"packet state is {p['state']}")
            self.record("consume_refused", task_id, actor(), {"problem": why, "output_sha256": digest})
            raise PacketRefused(f"refused: {task_id} not consumed: {why}. Claim before dispatch "
                                "(`python -m smpf_mas claim-packet`); the person can isolate the file with "
                                "`python -m smpf_mas quarantine-packet`.")
        gen = self.generation()
        if (p["claim_generation"] or 0) != gen:
            self.record("consume_refused", task_id, actor(), {"problem": "older generation",
                                                              "claim_generation": p["claim_generation"],
                                                              "generation": gen})
            raise PacketRefused(f"refused: {task_id} was claimed under generation {p['claim_generation']}, the run is "
                                f"now at generation {gen} (ownership changed); its output is not consumed. The person "
                                "can isolate it with `python -m smpf_mas quarantine-packet` and the packet is claimed again.")
        try:
            payload = _payload(raw)
        except ValueError as exc:
            return {"status": "technical", "reason": str(exc), "output_sha256": digest}
        meta = payload.get("_meta") if isinstance(payload, dict) else None
        if isinstance(meta, dict) and meta.get("task_id") not in (None, task_id):
            self.record("consume_refused", task_id, actor(), {"problem": "output names another packet",
                                                              "output_task_id": meta.get("task_id")})
            raise PacketRefused(f"refused: {task_id}: output.json says it answers {meta.get('task_id')}")
        snap = self.run_dir / CONSUMED_DIR / task_id
        snap.mkdir(parents=True, exist_ok=True)
        for name, data in (("task.json", (pdir / "task.json").read_bytes()), ("output.json", raw)):
            target = snap / name
            if target.exists():  # a crashed earlier consume left a copy: it must be byte-identical
                if target.read_bytes() != data:
                    self.mark_compromised([f"{task_id}: an existing snapshot differs from the packet being consumed"])
                    raise ProvenanceCompromised(f"{task_id}: snapshot conflict; run marked {COMPROMISED}")
                continue
            target.write_bytes(data)
            _set_read_only(target)
        submitted = now_iso()
        with self.tx():
            cur = self.packet(task_id)
            if cur["state"] != "claimed":
                raise PacketRefused(f"refused: {task_id} changed state to {cur['state']} during consumption")
            self.db.execute("UPDATE packets SET state='consumed', submitted_at=?, output_sha256=?, snapshot_dir=?, "
                            "consumed_at=? WHERE task_id=?",
                            (submitted, digest, snap.relative_to(self.run_dir).as_posix(), now_iso(), task_id))
            self._event("packet_submitted", task_id, None, {"output_sha256": digest})
            self._event("packet_consumed", task_id, None, {"output_sha256": digest, "packet_sha256": p["packet_sha256"],
                                                           "snapshot": snap.relative_to(self.run_dir).as_posix()})
        _set_read_only(out)
        _set_read_only(pdir / "task.json")
        self.mirror().append("packet_consumed", {"task_id": task_id, "output_sha256": digest,
                                                                    "packet_sha256": p["packet_sha256"]})
        return {"status": "consumed", "payload": payload, "output_sha256": digest}

    def reject_technical(self, task_id: str, reason: str, output_sha256: str) -> dict:
        """D07: an unreadable answer is a technical failure, not a semantic abstention. The packet is closed (its
        files kept, read-only) and the caller issues the next technical attempt while the allowance lasts."""
        with self.tx():
            p = self.packet(task_id)
            used = len(self.chain(p["base_id"]))
            allowed = self.technical_allowance(p["base_id"])
            state = "rejected_technical" if used < allowed else "technical_exhausted"
            self.db.execute("UPDATE packets SET state=?, output_sha256=?, reason=? WHERE task_id=?",
                            (state, output_sha256, reason[:500], task_id))
            self._event("technical_failure", task_id, None, {"reason": reason[:500], "attempts_used": used,
                                                             "attempts_allowed": allowed, "state": state})
        pdir = self.run_dir / p["packet_dir"]
        for name in ALLOWED_PACKET_FILES:
            if (pdir / name).is_file():
                _set_read_only(pdir / name)
        self.mirror().append("technical_failure", {"task_id": task_id, "output_sha256": output_sha256,
                                                                      "state": state})
        return {"state": state, "attempts_used": used, "attempts_allowed": allowed}

    def grant_technical_retry(self, base_id: str, reason: str, act: dict | None = None) -> dict:
        act = act or actor()
        if act["kind"] != "person":
            self.record("grant_refused", base_id, act, {"reason": "only the person grants a technical retry"})
            raise PacketRefused("refused: after the automatic technical retries the person decides (own terminal)")
        if not (reason or "").strip():
            raise PacketRefused("refused: --reason is required")
        with self.tx():
            if not self.chain(base_id):
                raise PacketRefused(f"refused: no packets for {base_id}")
            self.db.execute("INSERT INTO grants(base_id, granted_at, by_actor, reason) VALUES(?,?,?,?)",
                            (base_id, now_iso(), _who(act), reason.strip()))
            last = self.chain(base_id)[-1]
            if last["state"] == "technical_exhausted":
                self.db.execute("UPDATE packets SET state='rejected_technical' WHERE task_id=?", (last["task_id"],))
            self._event("technical_retry_granted", base_id, act, {"reason": reason.strip(),
                                                                  "allowed_now": self.technical_allowance(base_id)})
        return {"base_id": base_id, "attempts_allowed": self.technical_allowance(base_id)}

    def quarantine(self, task_id: str, reason: str, act: dict | None = None) -> dict:
        """The person isolates the files of an UNconsumed packet that may not be consumed (no claim, stray files,
        older generation). Files are moved (never deleted) to quarantine/<ts>/<task_id>/ with their hashes; the packet
        returns to `pending` and must be claimed again."""
        act = act or actor()
        if act["kind"] != "person":
            self.record("quarantine_refused", task_id, act, {"reason": "only the person isolates files"})
            raise PacketRefused("refused: quarantine is a person's decision (own terminal)")
        if not (reason or "").strip():
            raise PacketRefused("refused: --reason is required")
        p = self.packet(task_id)
        if p is None or p["state"] not in LIVE_STATES:
            raise PacketRefused(f"refused: only a pending or claimed packet can be quarantined ({p and p['state']}); "
                                "consumed outputs are immutable evidence")
        pdir = self.run_dir / p["packet_dir"]
        dest = self.run_dir / QUARANTINE_DIR / now_iso().replace(":", "").replace("-", "") / task_id
        moved = []
        for child in sorted(pdir.iterdir(), key=lambda c: c.name):
            if child.name == "task.json" and child.is_file() and not child.is_symlink():
                continue
            entry = {"from": child.relative_to(self.run_dir).as_posix(),
                     "sha256": sha256_file(child) if child.is_file() and not child.is_symlink() else None}
            dest.mkdir(parents=True, exist_ok=True)
            shutil.move(str(child), str(dest / child.name))
            entry["to"] = (dest / child.name).relative_to(self.run_dir).as_posix()
            moved.append(entry)
        with self.tx():
            self.db.execute("UPDATE packets SET state='pending', claim_generation=NULL, claimed_by=NULL, claimed_at=NULL "
                            "WHERE task_id=?", (task_id,))
            self._event("packet_quarantined", task_id, act, {"reason": reason.strip(), "moved": moved})
        return {"task_id": task_id, "moved": moved, "state": "pending"}

    # -------------------------------------------------------------- provenance status
    def compromised(self) -> dict | None:
        return self.meta("provenance")

    def mark_compromised(self, problems: list[str]) -> dict:
        rec = {"status": COMPROMISED, "at": now_iso(), "problems": problems[:50]}
        with self.tx():
            if not self.meta("provenance"):
                self._set_meta("provenance", rec)
            self._event("provenance_compromised", None, actor(), {"problems": problems[:50]})
        inc = self.run_dir / INCIDENT_DIR
        inc.mkdir(parents=True, exist_ok=True)
        path = inc / f"{rec['at'].replace(':', '').replace('-', '')}_{os.getpid()}.json"
        path.write_text(json.dumps({**rec, "note": "originals were not modified; this run is development evidence "
                                                   "only and is never resumed or compared (C04)"},
                                   ensure_ascii=False, indent=2), encoding="utf-8")
        try:
            self.mirror().append("provenance_compromised", {"problems": problems[:20]})
        except OSError:
            pass
        return rec


def _payload(raw: bytes) -> dict:
    try:
        obj = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"output.json is not valid UTF-8 JSON: {exc}") from exc
    if not isinstance(obj, dict):
        raise ValueError(f"output.json is a JSON {type(obj).__name__}, not the required object envelope")
    return obj


# ------------------------------------------------------------------ run-level API
def init_run(run_dir, run_id: str, condition_id: str) -> dict:
    """Called once when a run is created. Creates control.sqlite; a Claude Code session that creates the run owns it."""
    import uuid
    control_id = uuid.uuid4().hex
    with RunControl(run_dir, create=True) as rc:
        with rc.tx():
            rc._set_meta("protocol", PROTOCOL)
            rc._set_meta("run_id", run_id)
            rc._set_meta("control_id", control_id)
            rc._set_meta("run_dir", str(rc.run_dir))
            rc._set_meta("condition_id", condition_id)
            rc._set_meta("created_at", now_iso())
            rc._set_meta("audit_mirror", str(AuditMirror(run_id, control_id).path))
            rc._event("control_initialised", None, actor(), {"protocol": PROTOCOL, "control_id": control_id,
                                                             "max_technical_retries": MAX_TECHNICAL_RETRIES})
        rc.mirror().append("control_initialised", {"run_dir": str(rc.run_dir), "condition_id": condition_id})
        act = actor()
        if act["kind"] == "claude_code" and act["session_id"]:
            rc.ensure_writer(act, label="creator")
    return {"protocol": PROTOCOL, "control_id": control_id}


def rekey_copy(run_dir, reason: str, act: dict | None = None) -> dict:
    """After `sandbox fork` copied a run dir: give the copy its own control id and audit mirror, end the inherited
    lease (a sandbox is not owned by the parent's session), and replay the consumed-packet ledger into the new mirror
    so the copy verifies on its own. The parent's control.sqlite and mirror are not touched."""
    import uuid
    act = act or actor()
    with RunControl(run_dir) as rc:
        old = {"control_id": rc.meta("control_id"), "run_dir": rc.meta("run_dir")}
        new_id = uuid.uuid4().hex
        with rc.tx():
            cur = rc.current_lease()
            if cur:
                rc.db.execute("UPDATE lease SET ended_at=?, end_reason=?, ended_by=? WHERE generation=?",
                              (now_iso(), "sandbox fork: the parent's lease is not inherited", _who(act),
                               cur["generation"]))
            rc._set_meta("control_id", new_id)
            rc._set_meta("run_dir", str(rc.run_dir))
            rc._set_meta("forked_from", old)
            rc._set_meta("audit_mirror", str(AuditMirror(rc.meta("run_id"), new_id).path))
            rc._event("control_rekeyed", None, act, {"reason": reason, "forked_from": old, "control_id": new_id})
        m = rc.mirror()
        m.append("control_rekeyed", {"forked_from": old, "run_dir": str(rc.run_dir), "reason": reason})
        for p in rc.packets():
            m.append("packet_created", {"task_id": p["task_id"], "packet_sha256": p["packet_sha256"], "replayed": True})
            if p["state"] == "consumed":
                m.append("packet_consumed", {"task_id": p["task_id"], "output_sha256": p["output_sha256"],
                                             "packet_sha256": p["packet_sha256"], "replayed": True})
        if act["kind"] == "claude_code" and act.get("session_id"):
            rc.ensure_writer(act, label="sandbox creator")
    return {"control_id": new_id, "forked_from": old}


def verify_run(run_dir) -> dict:
    """Read-only integrity verification (C04). Never writes the run."""
    run_dir = Path(run_dir).resolve()
    if not enabled(run_dir):
        return {"status": "legacy", "problems": [], "warnings": ["no control plane (run created before engine 0.13)"]}
    problems, warnings = [], []
    with RunControl(run_dir, read_only=True) as rc:
        prov = rc.compromised()
        run_id = rc.meta("run_id")
        problems += rc.verify_events()
        rows = rc.packets()
        for p in rows:
            pdir = run_dir / p["packet_dir"]
            tp = pdir / "task.json"
            if not tp.is_file() or tp.is_symlink():
                problems.append(f"{p['task_id']}: task.json missing or a symlink")
            elif sha256_file(tp) != p["packet_sha256"]:
                problems.append(f"{p['task_id']}: task.json changed after the engine wrote it")
            if p["state"] == "consumed":
                out = pdir / "output.json"
                if not out.is_file() or out.is_symlink():
                    problems.append(f"{p['task_id']}: consumed output.json missing or a symlink")
                elif sha256_file(out) != p["output_sha256"]:
                    problems.append(f"{p['task_id']}: consumed output.json overwritten after consumption")
                snap = run_dir / (p["snapshot_dir"] or "")
                for name, want in (("output.json", p["output_sha256"]), ("task.json", p["packet_sha256"])):
                    f = snap / name
                    if not p["snapshot_dir"] or not f.is_file() or f.is_symlink():
                        problems.append(f"{p['task_id']}: consumed snapshot {name} missing")
                    elif sha256_file(f) != want:
                        problems.append(f"{p['task_id']}: consumed snapshot {name} changed")
        tasks = run_dir / TASKS_DIR
        known = {(run_dir / p["packet_dir"]).name for p in rows}
        if tasks.is_symlink():
            problems.append("agent_tasks is a symlink")
        elif tasks.is_dir():
            for child in sorted(tasks.iterdir(), key=lambda c: c.name):
                if child.is_symlink():
                    problems.append(f"agent_tasks/{child.name}: symlink")
                elif child.is_file():
                    problems.append(f"agent_tasks/{child.name}: file outside any packet folder")
                elif child.is_dir():
                    if child.name not in known:
                        problems.append(f"agent_tasks/{child.name}: packet folder not issued by the engine")
                    for s in rc._stray(child):
                        problems.append(f"{s['path']}: not allowlisted ({s['type']}"
                                        f"{', sha256 ' + s['sha256'][:12] if s.get('sha256') else ''})")
        mirror = rc.mirror()
        if not mirror.path.is_file():
            warnings.append(f"audit mirror not found at {mirror.path} (another machine or SMPF_AUDIT_ROOT?)")
        else:
            problems += mirror.verify()
            m_consumed = {r["data"]["task_id"]: r["data"]["output_sha256"] for r in mirror.read()
                          if r["kind"] == "packet_consumed"}
            db_consumed = {p["task_id"]: p["output_sha256"] for p in rows if p["state"] == "consumed"}
            for tid, h in db_consumed.items():
                if m_consumed.get(tid) != h:
                    problems.append(f"{tid}: control ledger and audit mirror disagree on the consumed output")
            for tid in set(m_consumed) - set(db_consumed):
                problems.append(f"{tid}: audit mirror records a consumption the control ledger does not")
    log = run_dir / "execution_log.jsonl"
    if log.is_file():
        from .execlog import ExecutionLog
        info = json.loads((run_dir / "run.json").read_text(encoding="utf-8"))
        ok, pr = ExecutionLog(log, info["run_id"], info["condition_id"], info["case_id"]).verify()
        if not ok:
            problems += [f"execution log: {x}" for x in pr[:5]]
    mem = run_dir / "memory.sqlite"
    if mem.is_file():
        db = sqlite3.connect(f"file:{mem}?mode=ro", uri=True)
        try:
            for key, ver, payload, h in db.execute("SELECT key, version, payload, payload_hash FROM entries"):
                if sha256_text(payload) != h:
                    problems.append(f"shared memory {key} v{ver}: payload does not match its recorded hash")
        finally:
            db.close()
        from .memory import verify_access_log  # 0.14.0: the access audit sidecar is hash-chained
        problems += verify_access_log(mem)
    status = COMPROMISED if prov else ("fail" if problems else "ok")
    return {"status": status, "problems": problems, "warnings": warnings, "provenance": prov}


def guard(run_dir, act: dict | None = None) -> dict:
    """Before a command writes the run: refuse when compromised; verify; on any problem mark it compromised and stop."""
    if not enabled(run_dir):
        return {"status": "legacy"}
    with RunControl(run_dir) as rc:
        prov = rc.compromised()
        if prov:
            rc.record("write_refused_compromised", None, act or actor(), {})
            raise ProvenanceCompromised(f"refused: {Path(run_dir).name} is {COMPROMISED} since {prov['at']} "
                                        f"({prov['problems'][:3]}); it is never resumed. Start a new run.")
    res = verify_run(run_dir)
    if res["problems"]:
        with RunControl(run_dir) as rc:
            rc.mark_compromised(res["problems"])
        raise ProvenanceCompromised(f"refused: integrity verification failed, run marked {COMPROMISED}: "
                                    f"{res['problems'][:5]}")
    return res


def for_tasks_dir(tasks_dir) -> RunControl | None:
    """The control connection of the run that owns `tasks_dir` (<run_dir>/agent_tasks), or None for a legacy run."""
    if tasks_dir is None:
        return None
    run_dir = Path(tasks_dir).parent
    return RunControl(run_dir) if enabled(run_dir) else None


def packet_bytes(packet: dict) -> bytes:
    return json.dumps(packet, ensure_ascii=False, indent=2).encode("utf-8")


def write_packet(rc: RunControl, packet_dir: Path, packet: dict, *, base_id: str, tech_index: int, kind: str) -> dict:
    """Write task.json atomically (only if absent) and register it; an existing packet is never rewritten."""
    packet_dir.mkdir(parents=True, exist_ok=True)
    tp = packet_dir / "task.json"
    have = rc.packet(packet["task_id"])
    if have and tp.is_file():
        return have
    data = packet_bytes(packet)
    if not tp.exists():
        tmp = packet_dir.parent / f".{packet_dir.name}.task.tmp"
        tmp.write_bytes(data)
        os.replace(tmp, tp)
    return rc.register(packet["task_id"], base_id, tech_index, kind, packet.get("agent_id"), packet.get("task"),
                       int(packet.get("attempt") or 0), packet_dir, sha256_file(tp))


def status(run_dir) -> dict:
    """Read-only view for next-actions / status (never writes)."""
    if not enabled(run_dir):
        return {"protocol": None}
    with RunControl(run_dir, read_only=True) as rc:
        return {"protocol": rc.meta("protocol"), "lease": rc.current_lease(), "generation": rc.generation(),
                "provenance": rc.compromised(),
                "packets": {p["task_id"]: {k: p[k] for k in ("state", "claim_generation", "claimed_by", "tech_index",
                                                            "base_id")} for p in rc.packets()}}


__all__ = ["ControlError", "LeaseRefused", "PacketRefused", "TechnicalRetryExhausted", "ProvenanceCompromised",
           "LockTimeout", "RunControl", "AuditMirror", "file_lock", "init_run", "verify_run", "guard", "status",
           "write_packet", "for_tasks_dir", "actor", "enabled", "COMPROMISED", "MAX_TECHNICAL_RETRIES"]
