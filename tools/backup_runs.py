#!/usr/bin/env python3
"""Verified backups of SMPF–MAS run directories (and related audit folders).

    python tools/backup_runs.py snapshot --label post-g2 --dest backups/runs SRC [SRC ...]
    python tools/backup_runs.py verify  backups/runs/<...>.zip [--restore-to DIR]
    python tools/backup_runs.py restore backups/runs/<...>.zip (--to DIR | --to-original)

One zip per source directory, plus `<zip>.manifest.json` with the SHA-256 of every
file, of the zip itself, and a read-only summary of every run found inside
(workflow state, memory row counts, execution-log chain). A snapshot is accepted
only if no source file changed while it was being taken (sources are hashed again
afterwards and the snapshot is retried otherwise), so the archived memory.sqlite /
execution_log.jsonl are a consistent, byte-identical copy.

Nothing here modifies a source run: SQLite is opened with mode=ro, and the engine
(MASRun) is only opened on a restored copy. Note: run.json stores the absolute
agent-task directory, so a run can be *continued* only after restoring it to its
original path (`--to-original`); a copy restored elsewhere is for verification and
reading.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sqlite3
import stat
import sys
import tempfile
import zipfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TOOL_VERSION = "1.0.0"
TRANSIENT_SUFFIXES = ("-journal", "-wal", "-shm", ".tmp")


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _sha_file(p: Path) -> str:
    return _sha(p.read_bytes())


def _files(src: Path) -> list[Path]:
    return sorted(p for p in src.rglob("*") if p.is_file())


def _hashes(src: Path) -> dict[str, str]:
    return {p.relative_to(src).as_posix(): _sha_file(p) for p in _files(src)}


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


# ---------------------------------------------------------------- read-only run summary
def _ro(db: Path) -> sqlite3.Connection:
    return sqlite3.connect(f"file:{db.as_posix()}?mode=ro", uri=True)


def _log_chain(log_path: Path) -> dict:
    """Recompute the execution-log hash chain without importing the engine."""
    sys.path.insert(0, str(ROOT))
    from smpf_mas.execlog import GENESIS  # noqa: E402
    from smpf_mas.util import canonical_json, sha256_text  # noqa: E402
    prev, problems, n = GENESIS, [], 0
    for line in log_path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        rec = json.loads(line)
        n += 1
        body = {k: v for k, v in rec.items() if k != "hash"}
        if rec.get("seq") != n or rec.get("prev_hash") != prev or sha256_text(prev + canonical_json(body)) != rec.get("hash"):
            problems.append(n)
        prev = rec.get("hash")
    return {"events": n, "last_hash": prev, "chain_ok": not problems, "bad_lines": problems[:10]}


def run_summary(run_dir: Path) -> dict:
    info = json.loads((run_dir / "run.json").read_text(encoding="utf-8"))
    out = {"run_id": info["run_id"], "case_id": info["case_id"], "condition_id": info["condition_id"],
           "created_engine_version": info.get("engine_version"), "input_hash": info.get("input_hash")}
    db = run_dir / "memory.sqlite"
    if db.exists():
        con = _ro(db)
        try:
            out["integrity_check"] = con.execute("PRAGMA integrity_check").fetchone()[0]
            out["entries"] = con.execute("SELECT COUNT(*) FROM entries").fetchone()[0]
            out["access_rows"] = con.execute("SELECT COUNT(*) FROM access").fetchone()[0]
            out["entries_digest"] = _sha("\n".join(
                f"{k}|{v}|{h}" for k, v, h in con.execute(
                    "SELECT key, version, payload_hash FROM entries ORDER BY key, version")).encode())
            row = con.execute("SELECT payload FROM entries WHERE key='workflow/state' "
                              "ORDER BY version DESC LIMIT 1").fetchone()
            if row:
                st = json.loads(row[0])
                out["state"] = {k: st.get(k) for k in ("phase", "status", "gate_attempts", "open_requests")}
        finally:
            con.close()
    log = run_dir / "execution_log.jsonl"
    if log.exists():
        out["execution_log"] = _log_chain(log)
    return out


def _runs_in(base: Path) -> list[Path]:
    return sorted(p.parent for p in base.rglob("run.json"))


# ---------------------------------------------------------------- snapshot
def snapshot(src: Path, dest: Path, label: str, note: str = "", retries: int = 5) -> dict:
    src = Path(src).resolve()
    if not src.is_dir():
        raise SystemExit(f"not a directory: {src}")
    dest.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    zip_path = dest / f"{src.name}__{label}__{stamp}.zip"
    for attempt in range(1, retries + 1):
        transient = [p.name for p in _files(src) if p.name.endswith(TRANSIENT_SUFFIXES)]
        before, files = {}, []
        if not transient:
            with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as z:
                for p in _files(src):
                    rel = p.relative_to(src).as_posix()
                    data = p.read_bytes()
                    before[rel] = _sha(data)
                    files.append({"path": rel, "size": len(data), "sha256": before[rel]})
                    z.writestr(f"{src.name}/{rel}", data)
            after = _hashes(src)
            if after == before:
                break
        zip_path.unlink(missing_ok=True)
        if attempt == retries:
            raise SystemExit(f"{src}: sources kept changing (or transient files {transient}); not quiescent")
    runs = [run_summary(r) for r in _runs_in(src)]
    manifest = {"tool": "tools/backup_runs.py", "tool_version": TOOL_VERSION, "created_at": _now(),
                "label": label, "note": note, "source": str(src), "source_name": src.name,
                "archive": zip_path.name, "archive_sha256": _sha_file(zip_path), "file_count": len(files),
                "files": files, "runs": runs, "quiescence_attempts": attempt,
                "restore_note": "run.json stores the absolute agent-task directory; continue a run only after "
                                "restoring it to its original path (--to-original)."}
    man_path = zip_path.with_suffix(".zip.manifest.json")
    man_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    for p in (zip_path, man_path):
        os.chmod(p, stat.S_IREAD)  # read-only flag; delete requires clearing it on purpose
    return {"archive": str(zip_path), "manifest": str(man_path), "archive_sha256": manifest["archive_sha256"],
            "files": len(files), "runs": [{k: r.get(k) for k in ("run_id", "state")} for r in runs]}


# ---------------------------------------------------------------- restore / verify
def _manifest(zip_path: Path) -> dict:
    return json.loads(Path(f"{zip_path}.manifest.json").read_text(encoding="utf-8"))


def restore(zip_path: Path, target_parent: Path) -> Path:
    """Extract into target_parent/<source_name>; refuses to overwrite anything."""
    zip_path = Path(zip_path)
    man = _manifest(zip_path)
    if _sha_file(zip_path) != man["archive_sha256"]:
        raise SystemExit("archive SHA-256 does not match its manifest; refusing to restore")
    out = Path(target_parent) / man["source_name"]
    if out.exists() and any(out.iterdir()):
        raise SystemExit(f"{out} exists and is not empty; refusing to overwrite")
    with zipfile.ZipFile(zip_path) as z:
        z.extractall(target_parent)
    return out


def verify(zip_path: Path, restore_to: Path | None = None, open_engine: bool = True) -> dict:
    zip_path = Path(zip_path)
    man = _manifest(zip_path)
    rep = {"archive": zip_path.name, "archive_sha256_ok": _sha_file(zip_path) == man["archive_sha256"]}
    tmp = None
    if restore_to is None:
        tmp = Path(tempfile.mkdtemp(prefix="smpf_restore_"))
        restore_to = tmp
    try:
        out = restore(zip_path, Path(restore_to))
        got = _hashes(out)
        exp = {f["path"]: f["sha256"] for f in man["files"]}
        rep["files_ok"] = got == exp
        rep["file_mismatches"] = sorted(k for k in set(got) | set(exp) if got.get(k) != exp.get(k))[:20]
        rep["runs"] = []
        for rd in _runs_in(out):
            s = run_summary(rd)
            ref = next((r for r in man["runs"] if r["run_id"] == s["run_id"]), None)
            item = {"run_id": s["run_id"], "integrity_check": s.get("integrity_check"),
                    "log_chain_ok": (s.get("execution_log") or {}).get("chain_ok"),
                    "matches_manifest": ref is not None and all(
                        s.get(k) == ref.get(k) for k in ("entries", "entries_digest", "state", "execution_log"))}
            if open_engine:
                sys.path.insert(0, str(ROOT))
                from smpf_mas.runs import open_run  # noqa: E402
                try:
                    run = open_run(rd)
                    st = run.state()
                    item["engine_open"] = {"phase": st.get("phase"), "status": st.get("status")}
                    if hasattr(run, "close"):
                        run.close()
                except Exception as exc:  # report, never hide
                    item["engine_open"] = f"FAILED: {exc!r}"
            rep["runs"].append(item)
        rep["ok"] = bool(rep["archive_sha256_ok"] and rep["files_ok"] and all(
            r["integrity_check"] == "ok" and r["log_chain_ok"] and r["matches_manifest"]
            and isinstance(r.get("engine_open", {}), dict) for r in rep["runs"]))
        return rep
    finally:
        if tmp is not None:
            shutil.rmtree(tmp, ignore_errors=True)


def main(argv=None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("snapshot")
    s.add_argument("sources", nargs="+")
    s.add_argument("--dest", default=str(ROOT / "backups" / "runs"))
    s.add_argument("--label", required=True)
    s.add_argument("--note", default="")
    v = sub.add_parser("verify")
    v.add_argument("archive")
    v.add_argument("--restore-to")
    r = sub.add_parser("restore")
    r.add_argument("archive")
    g = r.add_mutually_exclusive_group(required=True)
    g.add_argument("--to")
    g.add_argument("--to-original", action="store_true")
    a = ap.parse_args(argv)
    if a.cmd == "snapshot":
        res = [snapshot(Path(x), Path(a.dest), a.label, a.note) for x in a.sources]
    elif a.cmd == "verify":
        res = verify(Path(a.archive), Path(a.restore_to) if a.restore_to else None)
    else:
        man = _manifest(Path(a.archive))
        parent = Path(man["source"]).parent if a.to_original else Path(a.to)
        parent.mkdir(parents=True, exist_ok=True)
        res = {"restored_to": str(restore(Path(a.archive), parent))}
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0 if (a.cmd != "verify" or res["ok"]) else 1


if __name__ == "__main__":
    raise SystemExit(main())
