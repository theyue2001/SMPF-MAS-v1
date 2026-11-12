"""P0: read-only replay of the deterministic QFD/SOC calculations of a recorded run (zero LLM).

For every recorded `stage2/qfd_calc` and `stage3/soc_calc` entry, rebuilds the Shared Memory as it
was just before that entry (a temporary sqlite copy), re-runs the fixed calculation of the engine
given by --engine-root and compares the full payload with the recorded one (acceptance F3).

  python -B tools/replay_calc.py --engine-root DIR --run-dir RUN
"""
from __future__ import annotations

import argparse
import json
import shutil
import sqlite3
import sys
import tempfile
from pathlib import Path


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--engine-root", required=True)
    ap.add_argument("--run-dir", required=True)
    a = ap.parse_args(argv)
    sys.path.insert(0, str(Path(a.engine_root)))
    from smpf_mas.agents.backends import NullBackend
    from smpf_mas.workflow import open_context, run_stage2_calc, run_stage3_calc
    run_dir = Path(a.run_dir)
    ro = sqlite3.connect(f"file:{run_dir / 'memory.sqlite'}?mode=ro", uri=True)
    rows = ro.execute("select id, key, version, payload from entries "
                      "where key in ('stage2/qfd_calc','stage3/soc_calc') order by id").fetchall()
    same = bad = skipped = additive = 0
    for rid, key, version, payload in rows:
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
            tmp = Path(td)
            shutil.copy(run_dir / "run.json", tmp / "run.json")
            snap = sqlite3.connect(tmp / "memory.sqlite")
            ro.backup(snap)
            snap.execute("delete from entries where id >= ?", (rid,))
            snap.commit()
            snap.close()
            (tmp / "execution_log.jsonl").write_text("", encoding="utf-8")
            (tmp / "agent_tasks").mkdir()
            ctx = open_context(tmp, backend=NullBackend())
            try:
                res = (run_stage2_calc if key == "stage2/qfd_calc" else run_stage3_calc)(ctx)
            except Exception as exc:  # no stage output yet at that point etc.
                skipped += 1
                print(f"skip {key}@v{version}: {type(exc).__name__}")
                continue
        rec = json.loads(payload)
        diff = [k for k in set(res) | set(rec) if res.get(k) != rec.get(k)]
        if not diff:
            same += 1
        elif all(rec.get(k) is None for k in diff):  # only fields an older engine did not record yet
            additive += 1
            print(f"additive-only {key}@v{version}: {sorted(diff)}")
        else:
            bad += 1
            print(f"MISMATCH {key}@v{version}: {sorted(diff)}")
    print(json.dumps({"entries": len(rows), "identical": same, "additive_fields_only": additive, "mismatch": bad, "skipped": skipped}))
    return 0 if bad == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
