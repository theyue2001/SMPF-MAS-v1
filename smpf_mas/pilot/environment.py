"""Environment, version and integrity capture for a pilot (read-only towards the repository).

* code_fingerprint   - SHA-256 of every engine / prompt / schema / rule / subagent-definition file that shapes a run
* code_archive       - deterministic tar.gz of those files (reproducible even with uncommitted changes)
* git_state          - commit, branch and hashes of the working-tree status and diff
* runtime_info       - Python, platform, export libraries, Claude Code version and session environment
* tree_fingerprint   - per-file hashes of the protected research folders (original data, historical runs,
                       approved outputs), compared again by `pilot verify`
"""
from __future__ import annotations

import gzip
import hashlib
import io
import os
import platform
import subprocess
import sys
import tarfile
from pathlib import Path

from ..util import ROOT, sha256_obj

# Everything that changes what a run does or what an agent is told.
CODE_SCOPE = (
    ("smpf_mas", "**/*"),
    (".claude/agents", "*.md"),
    (".claude/skills", "smpf-*/SKILL.md"),
    ("02_SMPF_Method_Rules", "*"),
    ("03_QFD_SOC_Scoring", "smpf_scoring.py"),
    ("04_Agent_Roles_and_Permissions", "*.md"),
    ("06_Data_Schemas_and_Evidence/schemas", "*"),
    ("00_Data_Intake", "normalize_intake.py"),
    ("CLAUDE.md", None),
    ("DECISION_REGISTER.md", None),
)
SKIP_PARTS = {"__pycache__", ".DS_Store"}
SKIP_SUFFIXES = {".pyc", ".pyo"}

# Original research data, historical runs and approved outputs. data/restricted (identifying material) is never read.
PROTECTED_ROOTS = ("data", "runs", "backups", "pilot", "07_Pilot_Cases", "configs")
NEVER_READ = ("data/restricted",)


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with Path(path).open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def sha256_file(path) -> str:
    return _sha256_file(Path(path))


def _keep(p: Path) -> bool:
    return p.is_file() and not (set(p.parts) & SKIP_PARTS) and p.suffix not in SKIP_SUFFIXES


def code_files(root: Path = ROOT) -> list[Path]:
    out = set()
    for base, pattern in CODE_SCOPE:
        b = root / base
        if pattern is None:
            if b.is_file():
                out.add(b)
            continue
        if b.is_dir():
            out.update(p for p in b.glob(pattern) if _keep(p))
    return sorted(out, key=lambda p: p.relative_to(root).as_posix())


def code_fingerprint(root: Path = ROOT) -> dict:
    files = {p.relative_to(root).as_posix(): _sha256_file(p) for p in code_files(root)}
    return {"scope": [f"{b}/{g}" if g else b for b, g in CODE_SCOPE], "files": files, "file_count": len(files),
            "digest": sha256_obj(files)}


def fingerprint_diff(before: dict, after: dict) -> dict:
    a, b = before.get("files") or {}, after.get("files") or {}
    return {"changed": sorted(k for k in a.keys() & b.keys() if a[k] != b[k]),
            "added": sorted(b.keys() - a.keys()), "removed": sorted(a.keys() - b.keys())}


def code_archive(dest: Path, root: Path = ROOT) -> dict:
    """Deterministic archive: sorted members, zero mtimes / owners, gzip mtime 0 -> same files, same bytes."""
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w", format=tarfile.PAX_FORMAT) as tf:
        for p in code_files(root):
            data = p.read_bytes()
            ti = tarfile.TarInfo(p.relative_to(root).as_posix())
            ti.size, ti.mtime, ti.mode, ti.uid, ti.gid, ti.uname, ti.gname = len(data), 0, 0o644, 0, 0, "", ""
            tf.addfile(ti, io.BytesIO(data))
    dest = Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    with dest.open("wb") as raw, gzip.GzipFile(fileobj=raw, mode="wb", mtime=0, filename="") as gz:
        gz.write(buf.getvalue())
    return {"path": dest.name, "sha256": _sha256_file(dest), "size_bytes": dest.stat().st_size}


def _run(cmd: list[str], cwd: Path = ROOT, timeout: float = 20.0) -> tuple[int, bytes]:
    try:
        cp = subprocess.run(cmd, cwd=str(cwd), capture_output=True, timeout=timeout, check=False)
        return cp.returncode, cp.stdout
    except (OSError, subprocess.SubprocessError):
        return -1, b""


def git_state(root: Path = ROOT) -> dict:
    rc, head = _run(["git", "rev-parse", "HEAD"], root)
    if rc != 0:
        return {"available": False}
    _, branch = _run(["git", "rev-parse", "--abbrev-ref", "HEAD"], root)
    _, status = _run(["git", "status", "--porcelain=v1", "--untracked-files=all"], root)
    _, diff = _run(["git", "diff", "HEAD", "--binary"], root, timeout=60)
    lines = [ln for ln in status.decode("utf-8", "replace").splitlines() if ln.strip()]
    return {"available": True, "commit": head.decode().strip(), "branch": branch.decode().strip(),
            "dirty": bool(lines), "status_entries": len(lines),
            "status_sha256": hashlib.sha256(status).hexdigest(), "diff_head_sha256": hashlib.sha256(diff).hexdigest(),
            "note": "uncommitted changes are captured by code_fingerprint.json and code_snapshot.tar.gz"}


def _pkg_version(name: str) -> str | None:
    try:
        from importlib.metadata import version
        return version(name)
    except Exception:  # noqa: BLE001 - absent package is a recorded fact, not an error
        return None


def claude_code_version() -> str | None:
    for exe in (os.environ.get("CLAUDE_CODE_EXECPATH"), "claude"):
        if not exe:
            continue
        rc, out = _run([exe, "--version"], timeout=10)
        if rc == 0 and out.strip():
            return out.decode("utf-8", "replace").strip()
    return None


def runtime_info() -> dict:
    env = os.environ
    return {"python": sys.version.split()[0], "python_executable": sys.executable,
            "platform": platform.platform(), "machine": platform.machine(),
            "packages": {n: _pkg_version(n) for n in ("openpyxl", "reportlab", "pycel")},
            "claude_code": {"cli_version": claude_code_version(), "ai_agent": env.get("AI_AGENT"),
                            "agent_sdk_version": env.get("CLAUDE_AGENT_SDK_VERSION"),
                            "entrypoint": env.get("CLAUDE_CODE_ENTRYPOINT"), "effort": env.get("CLAUDE_EFFORT"),
                            "session_id": env.get("CLAUDE_CODE_SESSION_ID")},
            "billing_mode": "claude_code_subscription (no per-call API billing; see OD-17)"}


def declared_models() -> dict:
    from ..agents.backends import SUBAGENTS, declared_subagent_model
    per = {sub: declared_subagent_model(sub) for sub in sorted(SUBAGENTS.values())}
    return {"per_subagent": per, "identical": len(set(per.values())) == 1,
            "note": "'inherit' = the model of the Claude Code session that dispatches the subagent; Claude Code does "
                    "not report a subagent's exact model ID (OD-9)"}


def _excluded(rel: str) -> bool:
    return any(rel == n or rel.startswith(n + "/") for n in NEVER_READ)


def tree_fingerprint(roots=None, root: Path = ROOT, skip_under: Path | None = None) -> dict:
    roots = PROTECTED_ROOTS if roots is None else roots
    files = {}
    skip = Path(skip_under).resolve() if skip_under else None
    for r in roots:
        base = root / r
        if not base.exists():
            continue
        for p in sorted(base.rglob("*")):
            rel = p.relative_to(root).as_posix()
            if _excluded(rel) or not p.is_file() or set(p.parts) & SKIP_PARTS or p.suffix in SKIP_SUFFIXES:
                continue
            if skip and skip in p.resolve().parents:
                continue
            files[rel] = [p.stat().st_size, _sha256_file(p)]
    return {"roots": list(roots), "never_read": list(NEVER_READ), "files": files, "file_count": len(files),
            "digest": sha256_obj(files)}


def tree_diff(before: dict, after: dict) -> dict:
    a, b = before.get("files") or {}, after.get("files") or {}
    return {"changed": sorted(k for k in a.keys() & b.keys() if a[k] != b[k]),
            "added": sorted(b.keys() - a.keys()), "removed": sorted(a.keys() - b.keys())}


def is_inside(path: Path, parent: Path) -> bool:
    try:
        Path(path).resolve().relative_to(Path(parent).resolve())
        return True
    except ValueError:
        return False
