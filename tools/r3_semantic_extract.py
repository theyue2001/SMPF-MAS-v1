#!/usr/bin/env python
"""R3 C: copy the reviewable content of a live run into the evidence folder, read-only.

Opens memory.sqlite with mode=ro (never through the engine, so no lease, no log line, no mirror write) and writes
every version of the stage outputs, gate reports and R3 records as JSON, plus the run's exports and export checks.
The run itself stays where the execution package put it; this is the copy the acceptance verdicts point at.

    python tools/r3_semantic_extract.py --run <run_dir> --dest <evidence>/extracts/<name>
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sqlite3
from pathlib import Path

KEEP = ("stage1/", "stage2/", "stage3/", "stage4/", "gate/", "r3/", "baseline/", "consensus/", "human/", "issues/", "selfcheck/", "rules/")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--run", required=True)
    ap.add_argument("--dest", required=True)
    a = ap.parse_args(argv)
    run, dest = Path(a.run), Path(a.dest)
    dest.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(f"file:{run / 'memory.sqlite'}?mode=ro", uri=True)
    rows = con.execute("SELECT key, version, payload, payload_hash, writer, created_at FROM entries "
                       "ORDER BY key, version").fetchall()
    con.close()
    index = []
    for key, ver, payload, h, writer, at in rows:
        if not key.startswith(KEEP):
            continue
        f = dest / "memory" / f"{key.replace('/', '__')}__v{ver}.json"
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps(json.loads(payload), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        index.append({"key": key, "version": ver, "payload_hash": h, "writer": writer, "created_at": at,
                      "file": str(f.relative_to(dest))})
    for sub in ("exports", "export_checks", "exchange", "revision_refused"):
        if (run / sub).is_dir():
            shutil.copytree(run / sub, dest / sub, dirs_exist_ok=True)
    for name in ("run.json", "result.json", "baseline_state.json"):
        if (run / name).is_file():
            shutil.copy2(run / name, dest / name)
    log = run / "execution_log.jsonl"
    if log.is_file():
        shutil.copy2(log, dest / "execution_log.jsonl")
    (dest / "INDEX.json").write_text(json.dumps(
        {"source_run": str(run), "memory_sha256": hashlib.sha256((run / "memory.sqlite").read_bytes()).hexdigest(),
         "entries": index}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"entries": len(index), "dest": str(dest)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
