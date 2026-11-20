"""Sandbox and run-ownership protection (engine 0.4.7, RD-RG-20261110).

Two guards, neither of which changes a Stage Gate, a formula or a record:

1. Sandbox (tasks_dir binding). `run.json` stores the backend spec with an
   absolute `tasks_dir` (<run_dir>/agent_tasks at creation). A copied or restored
   run dir therefore still pointed at the ORIGINAL run's packet folder, so
   advancing a copy wrote task packets into the live run (2026-11-10 incident).
   `bound_backend_spec` gives the backend the run's own folder:
     - tasks_dir inside the opened run dir          -> unchanged;
     - tasks_dir is <some dir named run_id>/agent_tasks (the default binding of
       this run, created elsewhere and copied here)  -> rebound to
       <opened run dir>/agent_tasks, in memory only (run.json is not rewritten);
     - any other external folder                     -> SandboxError.
   Nothing is written when a run is opened.

2. Run ownership (opt-in). "Never allow two writers to modify the same run."
   The per-run lock (runlock.py) stops two processes at the same moment; it does
   not stop a second Claude Code session from writing a run another session
   drives. A run dir may carry `run_owner.json` naming the owning Claude Code
   session (CLAUDE_CODE_SESSION_ID). When it exists and names THIS run dir:
     - a command run inside Claude Code (CLAUDECODE set) must come from the owner
       session, otherwise RunOwned is raised before the lock is taken;
     - a command run outside Claude Code (the person's own terminal, or the local
       UI they started themselves) is the person acting and is allowed.
   A copy of the run dir is a sandbox: the file's run_dir no longer matches, so
   ownership does not apply there. No file -> no check (all existing runs behave
   exactly as before). Claim / transfer / release are explicit commands; a
   transfer needs a stated reason, may be made only by the owning session or by
   the person in their own terminal, and keeps the history in the file.

The file lives next to memory.sqlite but is not part of the memory or the
hash-chained log; it is never read by any stage agent.
"""
from __future__ import annotations

import json
import os
import re
from pathlib import Path, PurePath, PureWindowsPath

from .util import now_iso

OWNER_FILE = "run_owner.json"
OWNER_SCHEMA = "smpf-run-owner/1"


class SandboxError(RuntimeError):
    pass


class RunOwned(RuntimeError):
    pass


# ---------------------------------------------------------------- sandbox
def _inside(path: Path, root: Path) -> bool:
    try:
        path.resolve().relative_to(root.resolve())
        return True
    except ValueError:
        return False


def tasks_dir_binding(run_dir, info: dict) -> dict:
    """How the backend's packet folder is bound for this opened run dir.
    Returns {"tasks_dir", "action": unchanged|rebound|not_applicable, "recorded"}."""
    run_dir = Path(run_dir)
    spec = info.get("backend") or {}
    recorded = spec.get("tasks_dir")
    if spec.get("type") != "claude_code" or not recorded:
        return {"tasks_dir": recorded, "action": "not_applicable", "recorded": recorded}
    rec = Path(recorded)
    if _inside(rec, run_dir):
        return {"tasks_dir": recorded, "action": "unchanged", "recorded": recorded}
    # A path recorded on another OS (e.g. "C:\\...\\RUN-x\\agent_tasks" opened on macOS/Linux) is read with that
    # OS's separators; only its last two components are compared, so it can still only rebind to this run's own folder.
    named: PurePath = PureWindowsPath(recorded) if ("\\" in recorded or re.match(r"^[A-Za-z]:", recorded)) else rec
    if named.name == "agent_tasks" and named.parent.name in (info.get("run_id"), run_dir.name):
        return {"tasks_dir": str(run_dir / "agent_tasks"), "action": "rebound", "recorded": recorded}
    raise SandboxError(
        f"refused: run.json binds task packets to {recorded}, which is outside this run dir ({run_dir}) and is "
        "not this run's own agent_tasks folder. Opening it could write packets into another run.")


def bound_backend_spec(run_dir, info: dict) -> dict:
    """The backend spec to build for an opened run (a copy, never run.json itself)."""
    spec = dict(info.get("backend") or {})
    b = tasks_dir_binding(run_dir, info)
    if b["action"] == "rebound":
        spec["tasks_dir"] = b["tasks_dir"]
    return spec


# ---------------------------------------------------------------- ownership
def current_writer() -> dict:
    return {"inside_claude_code": bool(os.environ.get("CLAUDECODE")),
            "session_id": os.environ.get("CLAUDE_CODE_SESSION_ID") or None}


def owner_path(run_dir) -> Path:
    return Path(run_dir) / OWNER_FILE


def read_owner(run_dir) -> dict | None:
    p = owner_path(run_dir)
    if not p.exists():
        return None
    try:
        rec = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise RunOwned(f"refused: {p} is unreadable ({exc}); fix or remove it by hand") from exc
    if not isinstance(rec, dict) or rec.get("schema") != OWNER_SCHEMA:
        raise RunOwned(f"refused: {p} is not a {OWNER_SCHEMA} record")
    return rec


def _same_dir(a, b) -> bool:
    try:
        return Path(a).resolve() == Path(b).resolve()
    except OSError:
        return False


def ownership(run_dir) -> dict:
    """Read-only description of who may write this run dir."""
    rec = read_owner(run_dir)
    if rec is None:
        return {"owned": False, "reason": "no run_owner.json"}
    if not _same_dir(rec.get("run_dir"), run_dir):
        return {"owned": False, "reason": "sandbox copy: run_owner.json names another run dir",
                "recorded_run_dir": rec.get("run_dir")}
    if not rec.get("owner_session_id"):
        return {"owned": False, "reason": "released", "history": rec.get("history", [])}
    return {"owned": True, "owner_label": rec.get("owner_label"), "owner_session_id": rec["owner_session_id"],
            "claimed_at": rec.get("claimed_at"), "history": rec.get("history", [])}


def check_writer(run_dir) -> None:
    """Raise RunOwned when this process may not write the run (see module doc)."""
    own = ownership(run_dir)
    if not own["owned"]:
        return
    me = current_writer()
    if not me["inside_claude_code"]:
        return  # the person's own terminal / UI: the person is the authority
    if me["session_id"] and me["session_id"] == own["owner_session_id"]:
        return
    raise RunOwned(
        f"refused: {run_dir} is owned by Claude Code session {own.get('owner_label') or ''} "
        f"({own['owner_session_id'][:8]}); this session ({(me['session_id'] or 'unknown')[:8]}) may only use "
        "read-only commands. Ask the owner, or the researcher, to transfer ownership (claim-run --transfer-reason).")


def _write(run_dir, rec: dict) -> None:
    p = owner_path(run_dir)
    tmp = p.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(rec, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, p)


def claim(run_dir, label: str, session_id: str | None = None, transfer_reason: str | None = None) -> dict:
    """Claim the run for a Claude Code session (default: this session). An existing
    other owner is replaced only with a stated transfer reason; history is kept."""
    run_dir = Path(run_dir)
    if not (run_dir / "run.json").exists():
        raise RunOwned(f"refused: {run_dir} is not a run dir")
    sid = session_id or current_writer()["session_id"]
    if not sid:
        raise RunOwned("refused: no session id (run inside Claude Code, or pass --session-id)")
    if not (label or "").strip():
        raise RunOwned("refused: --label is required")
    old = read_owner(run_dir)
    history = list((old or {}).get("history") or [])
    if old and _same_dir(old.get("run_dir"), run_dir) and old.get("owner_session_id") \
            and old["owner_session_id"] != sid:
        if not (transfer_reason or "").strip():
            raise RunOwned(f"refused: owned by session {old.get('owner_label')} ({old['owner_session_id'][:8]}); "
                           "a transfer needs --transfer-reason")
        me = current_writer()
        if me["inside_claude_code"] and me["session_id"] != old["owner_session_id"]:
            raise RunOwned("refused: only the owning session, or the person in their own terminal, may transfer "
                           "this run; another Claude Code session cannot take it over")
    event = {"at": now_iso(), "event": "claim" if not old or not old.get("owner_session_id") else "transfer",
             "owner_label": label.strip(), "owner_session_id": sid,
             "by_session_id": current_writer()["session_id"]}
    if transfer_reason:
        event["reason"] = transfer_reason.strip()
    history.append(event)
    rec = {"schema": OWNER_SCHEMA, "run_dir": str(run_dir.resolve()), "owner_label": label.strip(),
           "owner_session_id": sid, "claimed_at": event["at"], "history": history}
    _write(run_dir, rec)
    return ownership(run_dir)


def release(run_dir, reason: str | None = None) -> dict:
    """Release ownership (owner session or the person's own terminal only)."""
    check_writer(run_dir)
    rec = read_owner(run_dir)
    if rec is None:
        return {"owned": False, "reason": "no run_owner.json"}
    history = list(rec.get("history") or [])
    history.append({"at": now_iso(), "event": "release", "by_session_id": current_writer()["session_id"],
                    **({"reason": reason.strip()} if reason else {})})
    rec.update(owner_label=None, owner_session_id=None, claimed_at=None, history=history)
    _write(run_dir, rec)
    return ownership(run_dir)
