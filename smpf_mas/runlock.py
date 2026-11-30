"""Per-run write lock (engine 0.13.0, R3 B1 / experiment-control C03-C04).

Every command that writes a run holds this lock. Until 0.12 it was an O_EXCL lock file that another process deleted
after 300 s ("stale"), which let a second writer in while the first was still running. Now:

1. legacy run ownership (run_owner.json, runguard 0.4.7) is still honoured;
2. on a run with the 0.13 control plane, the lease is checked compare-and-swap first: a Claude Code session that
   does not own the run is refused before anything else happens, and the refusal is recorded (control.py);
3. an OS file lock (`.run.lock`, fcntl.flock / msvcrt.locking) is taken; the kernel releases it when the holder
   exits, so nothing is ever deleted or taken over by time-out - a busy run is refused (RunBusy) and, on a control
   run, the refusal is recorded;
4. with the lock held, `control.guard` refuses a PROVENANCE_COMPROMISED run and re-verifies every consumed output,
   snapshot, ledger, log chain and memory hash before the command writes anything (C04).

A legacy run (no control.sqlite) gets 1 and 3 only.
"""
from __future__ import annotations

import os
from contextlib import contextmanager
from pathlib import Path

from . import control


class RunBusy(control.LockTimeout):
    pass


@contextmanager
def run_lock(run_dir, timeout: float = 15.0, stale_after: float | None = None):
    """`stale_after` is accepted for compatibility and ignored: a held lock is never removed by time-out."""
    from .runguard import check_writer
    check_writer(run_dir)  # 0.4.7: an owned run refuses other Claude Code sessions before the lock is taken
    act = control.actor()
    if control.enabled(run_dir):
        with control.RunControl(run_dir) as rc:
            rc.ensure_writer(act)
    lock = control.file_lock(Path(run_dir) / control.LOCK_NAME, timeout=timeout,
                             describe={"pid": os.getpid(), "host": act["host"], "kind": act["kind"],
                                       "session": (act.get("session_id") or "")[:12]})
    try:
        lock.__enter__()
    except control.LockTimeout as exc:
        if control.enabled(run_dir):
            with control.RunControl(run_dir) as rc:
                rc.record("lock_busy_refused", None, act, {"detail": str(exc)[:300]})
        raise RunBusy(f"{run_dir} is busy (another process is writing it); refused, nothing was written") from exc
    try:
        control.guard(run_dir, act)
        yield
    finally:
        lock.__exit__(None, None, None)
