#!/usr/bin/env python3
"""R44 backup driver (scratch).  Uses tools/backup_runs.py v1.0.0 UNCHANGED.

Read-only on every source.  Writes only new files under backups/runs/ (git-ignored):
one zip + manifest per source (made by the existing tool), one SHA256SUMS file and one ledger.
Refuses to run if any R44 backup for the same source/label already exists (never overwrites).
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import stat
import subprocess
import sys
import zipfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path("C:/Users/YueLiao/Downloads/mountain/SP/SMPF MAS")
SP = Path("C:/Users/YueLiao/AppData/Local/Temp/claude/9905ed52388a956f/1fa9be18-0037-4626-89cb-ee67cea3b9e4/scratchpad")
DEST = ROOT / "backups" / "runs"

SOURCES = [  # (key, path, kind, note)
    ("c-live", SP / "live/SYN_C_SLEEP_COMPLETE_V2/B1/RUN-20261109T053145-8314ab", "run", "case C live run (V2)"),
    ("d-live", SP / "live/SYN_D_ACTIVITY_COMPLETE_V2/B1/RUN-20261109T053147-06b20b", "run", "case D live run (V2)"),
    ("e-live", SP / "live/SYN_E_SPEAKING_COMPLETE_V3/B1/RUN-20261111T021007-3af84e", "run", "case E live run (V3)"),
    ("e-second", ROOT / "runs/SYN_E_SPEAKING_COMPLETE_V3/B1/RUN-20261111T024051-3cebcb", "run",
     "case E second run, created 2026-11-11 10:40:51 by session 0e8a74d9 in project runs/; no run_owner.json"),
    ("case-inputs", ROOT / "data/cases", "records", "synthetic case input JSON (A-E, all versions)"),
    ("configs", ROOT / "configs", "records", "acceptance and experiment configs"),
    ("pilot-records", ROOT / "pilot", "records", "SOC pilot records incl. isolated D3-B run, R41-R43 analyses"),
    ("docs", ROOT / "docs", "records", "decision supplement, reports, audits (tracked and untracked)"),
    ("researcher-instructions", SP / "acceptance", "records",
     "verbatim researcher instruction files and acceptance payloads (only copy; session scratchpad)"),
]


def load_tool():
    spec = importlib.util.spec_from_file_location("backup_runs", ROOT / "tools" / "backup_runs.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def sha_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def state(root: Path) -> dict:
    """Per-file sha256 + size + mtime_ns; read-only."""
    out = {}
    for dp, dn, fn in os.walk(root):
        dn.sort()
        for f in sorted(fn):
            p = Path(dp) / f
            st = p.stat()
            out[p.relative_to(root).as_posix()] = (sha_file(p), st.st_size, st.st_mtime_ns)
    return out


def agg(st: dict) -> str:
    return hashlib.sha256("\n".join(f"{k}\t{v[0]}" for k, v in sorted(st.items())).encode()).hexdigest()


def git(*args) -> str:
    r = subprocess.run(["git", "--no-optional-locks", *args], cwd=ROOT, capture_output=True, text=True, encoding="utf-8")
    return r.stdout.strip()


def main() -> int:
    dry = "--dry-run" in sys.argv
    br = load_tool()
    # ---- preconditions
    chk = subprocess.run(["git", "check-ignore", "-q", "backups/runs/_probe.zip"], cwd=ROOT)
    assert chk.returncode == 0, "backups/runs is not git-ignored"
    for key, path, kind, _ in SOURCES:
        assert path.is_dir(), f"missing source {path}"
        existing = sorted(DEST.glob(f"{path.name}__r44-{key}__*.zip"))
        assert not existing, f"R44 backup already exists for {key}: {existing}"
        if kind == "records":
            assert not list(path.rglob("run.json")), f"run.json inside records dir {path}"
    print("preconditions OK:", len(SOURCES), "sources; dry_run =", dry)
    # ---- before state
    before = {key: state(path) for key, path, _, _ in SOURCES}
    for key, st in before.items():
        print(f"  before {key:24s} files={len(st):4d} agg={agg(st)[:16]}")
    if dry:
        return 0
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    results = {}
    for key, path, kind, note in SOURCES:
        res = br.snapshot(path, DEST, label=f"r44-{key}",
                          note=f"R44 integrity backup; read-only snapshot; {note}")
        results[key] = res
        print(f"  snapshot {key:24s} {Path(res['archive']).name}  files={res['files']}")
    # ---- after state: sources must be byte- and mtime-identical
    after = {key: state(path) for key, path, _, _ in SOURCES}
    unchanged = {key: before[key] == after[key] for key in before}
    print("sources unchanged (hash+size+mtime):", unchanged)
    # ---- verify every archive (restores to a temp dir, then deletes it)
    verified = {}
    for key, path, kind, note in SOURCES:
        zp = Path(results[key]["archive"])
        rep = br.verify(zp)
        man = json.loads(Path(f"{zp}.manifest.json").read_text(encoding="utf-8"))
        with zipfile.ZipFile(zp) as z:
            names = [n for n in z.namelist() if not n.endswith("/")]
            bad = z.testzip()
        independent = {
            "zip_sha256_recomputed_equals_manifest": sha_file(zp) == man["archive_sha256"],
            "zip_member_count_equals_manifest_file_count": len(names) == man["file_count"],
            "zip_crc_test_bad_member": bad,
        }
        verified[key] = {"tool_verify": rep, "independent": independent}
        ok_flag = rep.get("ok") and not bad and all(v is True for k, v in independent.items() if k != "zip_crc_test_bad_member")
        print(f"  verify {key:24s} ok={bool(ok_flag)} files_ok={rep.get('files_ok')} runs={[(r['run_id'][-6:], r['log_chain_ok'], r['integrity_check']) for r in rep.get('runs', [])]}")
    # ---- sums file + ledger (exclusive create)
    sums = DEST / f"R44_SHA256SUMS_{stamp}.txt"
    with open(sums, "x", encoding="utf-8", newline="\n") as fh:
        for key, *_ in SOURCES:
            zp = Path(results[key]["archive"])
            fh.write(f"{sha_file(zp)}  {zp.name}\n")
            mp = Path(f"{zp}.manifest.json")
            fh.write(f"{sha_file(mp)}  {mp.name}\n")
    ledger = {
        "ledger": "R44 backup ledger", "created_utc": stamp, "tool": "tools/backup_runs.py", "tool_version": br.TOOL_VERSION,
        "python": sys.version.split()[0],
        "git": {"HEAD": git("rev-parse", "HEAD"), "tree_smpf_mas": git("rev-parse", "HEAD:smpf_mas"),
                "tree_claude_dir": git("rev-parse", "HEAD:.claude"),
                "status_porcelain": git("status", "--porcelain").splitlines()},
        "sources": {},
    }
    for key, path, kind, note in SOURCES:
        res = results[key]
        ledger["sources"][key] = {
            "kind": kind, "note": note, "source_path": str(path), "files": len(before[key]),
            "source_agg_sha256_before": agg(before[key]), "source_agg_sha256_after": agg(after[key]),
            "source_unchanged_hash_size_mtime": unchanged[key],
            "archive": Path(res["archive"]).name, "archive_sha256": res["archive_sha256"],
            "manifest": Path(res["manifest"]).name, "verify": verified[key],
        }
    led = DEST / f"R44_BACKUP_LEDGER_{stamp}.json"
    with open(led, "x", encoding="utf-8") as fh:
        json.dump(ledger, fh, ensure_ascii=False, indent=2)
    for p in (sums, led):
        os.chmod(p, stat.S_IREAD)
    all_ok = all(unchanged.values()) and all(
        v["tool_verify"].get("ok") and not v["independent"]["zip_crc_test_bad_member"]
        and v["independent"]["zip_sha256_recomputed_equals_manifest"]
        and v["independent"]["zip_member_count_equals_manifest_file_count"] for v in verified.values())
    print("LEDGER:", led.name)
    print("SUMS  :", sums.name)
    print("ALL OK:", all_ok)
    return 0 if all_ok else 1


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())
