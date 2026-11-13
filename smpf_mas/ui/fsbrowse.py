"""Read-only local file browser for the UI's file pickers.

A browser <input type=file> never reveals a real path, and the intake pipeline works on local
paths (it must not copy raw, name-bearing files into the project), so the UI asks this local
server to list folders. Only names, types and sizes are returned - never file contents. The
server binds to 127.0.0.1, checks the Host header and requires the per-process token (POST only).
"""
from __future__ import annotations

import os
import string
from pathlib import Path

MAX_ENTRIES = 1000


class BrowseError(ValueError):
    pass


def roots() -> list[dict]:
    """Top-level places: Windows drives (or '/'), the user's home and Downloads/Documents."""
    out = []
    drives = list(getattr(os, "listdrives", lambda: [])()) or [f"{c}:\\" for c in string.ascii_uppercase
                                                              if os.name == "nt" and os.path.exists(f"{c}:\\")]
    for d in drives:
        out.append({"name": d, "path": d})
    if os.name != "nt":
        out.append({"name": "/", "path": "/"})
    home = Path.home()
    for label, p in (("使用者資料夾", home), ("下載", home / "Downloads"), ("文件", home / "Documents"),
                     ("桌面", home / "Desktop")):
        if p.is_dir():
            out.append({"name": label, "path": str(p)})
    return out


def list_dir(path: str | None, exts: list[str] | None = None, want: str = "file") -> dict:
    """List one folder. `want` = 'file' (files + folders, files filtered by `exts`) or
    'dir' (folders only). An empty/unknown path starts at the user's home."""
    if not path:
        return {"path": "", "parent": None, "entries": [], "roots": roots(), "truncated": False}
    p = Path(path).expanduser()
    if not p.exists():
        p = Path.home()
    if p.is_file():
        p = p.parent
    try:
        p = p.resolve()
        it = list(os.scandir(p))
    except OSError as exc:
        raise BrowseError(f"cannot open folder: {type(exc).__name__}") from exc
    allowed = {e.lower() if e.startswith(".") else f".{e.lower()}" for e in (exts or [])}
    dirs, files = [], []
    for e in it:
        try:
            if e.is_dir():
                dirs.append({"name": e.name, "type": "dir", "path": str(Path(e.path))})
            elif want == "file" and e.is_file() and (not allowed or Path(e.name).suffix.lower() in allowed):
                files.append({"name": e.name, "type": "file", "path": str(Path(e.path)), "size": e.stat().st_size})
        except OSError:
            continue                      # unreadable entry: skip, do not fail the listing
    key = lambda x: x["name"].lower()     # noqa: E731
    entries = sorted(dirs, key=key) + sorted(files, key=key)
    parent = None if p.parent == p else str(p.parent)
    return {"path": str(p), "parent": parent, "entries": entries[:MAX_ENTRIES],
            "truncated": len(entries) > MAX_ENTRIES, "roots": roots()}
