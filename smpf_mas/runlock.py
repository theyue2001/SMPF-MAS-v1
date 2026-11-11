"""Per-run lock so the local UI and Claude Code / CLI never advance the same run at once."""
from __future__ import annotations

import os
import time
from contextlib import contextmanager
from pathlib import Path


class RunBusy(RuntimeError):
    pass


@contextmanager
def run_lock(run_dir, timeout: float = 15.0, stale_after: float = 300.0):
    from .runguard import check_writer
    check_writer(run_dir)  # 0.4.7: an owned run refuses other Claude Code sessions before the lock is taken
    path = Path(run_dir) / ".lock"
    deadline = time.monotonic() + timeout
    while True:
        try:
            fd = os.open(str(path), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.write(fd, str(os.getpid()).encode())
            os.close(fd)
            break
        except FileExistsError:
            try:
                if time.time() - path.stat().st_mtime > stale_after:
                    path.unlink(missing_ok=True)
                    continue
            except FileNotFoundError:
                continue
            if time.monotonic() > deadline:
                raise RunBusy(f"{run_dir} is busy (another process is advancing it)")
            time.sleep(0.2)
    try:
        yield
    finally:
        path.unlink(missing_ok=True)
