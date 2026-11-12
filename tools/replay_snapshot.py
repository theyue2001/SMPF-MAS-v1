"""P0: read-only replay of recorded Gate checks (zero LLM).

For every recorded `gate/<G>/report` of an extracted run (a COPY of a backup, never a live run),
rebuilds the Shared Memory state as it was just before that report (entries with id < report id)
in a temporary sqlite file, re-runs the deterministic Gate check of the engine given by
--engine-root, and prints one JSON line per report with the decision and the issue signature.

Compare two engines (baseline vs candidate) with `compare`: decision and open-issue
(code, subject) sets must be identical (acceptance F2). The recorded historical outcome is carried
along for information only (older engine versions legitimately differ).

  python -B tools/replay_snapshot.py run  --engine-root DIR --run-dir RUN --out out.json
  python -B tools/replay_snapshot.py compare A.json B.json
"""
from __future__ import annotations

import argparse
import json
import shutil
import sqlite3
import sys
import tempfile
from pathlib import Path


def _signature(report: dict) -> dict:
    open_ = sorted({(i["code"], i["subject"]) for i in report["issues"] if i["resolution"] == "open"})
    allk = sorted({(i["code"], i["subject"], i["severity"], bool(i["waivable"]), i["resolution"])
                   for i in report["issues"]})
    return {"decision": report["decision"], "attempt": report["attempt"], "open": open_, "all": allk}


def run(engine_root: Path, run_dir: Path) -> list[dict]:
    sys.path.insert(0, str(engine_root))
    for m in [m for m in sys.modules if m == "smpf_mas" or m.startswith("smpf_mas.")]:
        del sys.modules[m]
    from smpf_mas.agents.backends import NullBackend  # noqa: E402
    from smpf_mas.agents.quality import QualityChecker  # noqa: E402
    from smpf_mas.workflow import open_context  # noqa: E402
    src = run_dir / "memory.sqlite"
    ro = sqlite3.connect(f"file:{src}?mode=ro", uri=True)
    reports = ro.execute("select id, key, version, payload from entries where key like 'gate/G_/report' "
                         "order by id").fetchall()
    out = []
    for rid, key, version, payload in reports:
        gate = key.split("/")[1]
        hist = json.loads(payload)
        if gate == "G4":
            continue
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
            tmp = Path(td)
            for name in ("run.json",):
                shutil.copy(run_dir / name, tmp / name)
            snap = sqlite3.connect(tmp / "memory.sqlite")
            ro.backup(snap)
            snap.execute("delete from entries where id >= ?", (rid,))
            snap.commit()
            snap.close()
            (tmp / "execution_log.jsonl").write_text("", encoding="utf-8")
            (tmp / "agent_tasks").mkdir()
            ctx = open_context(tmp, backend=NullBackend())
            qc = QualityChecker(ctx)
            fn = {"G1": qc.check_g1, "G2": qc.check_g2, "G3": qc.check_g3}[gate]
            try:
                rep = fn(hist["attempt"])
                new = _signature(rep)
                err = None
            except Exception as exc:  # replay problems are results, not crashes
                new, err = None, f"{type(exc).__name__}: {exc}"[:300]
            ctx.memory.close() if hasattr(ctx.memory, "close") else None
        out.append({"gate": gate, "report_version": version, "recorded": _signature(hist), "replayed": new,
                    "error": err})
    ro.close()
    return out


def compare(a: list[dict], b: list[dict]) -> dict:
    mism, same = [], 0
    for x, y in zip(a, b):
        key = (x["gate"], x["report_version"])
        if (x["replayed"] is None) != (y["replayed"] is None) or (
                x["replayed"] and (x["replayed"]["decision"] != y["replayed"]["decision"]
                                   or x["replayed"]["open"] != y["replayed"]["open"])):
            mism.append(key)
        else:
            same += 1
    return {"reports": len(a), "identical": same, "mismatch": mism, "length_equal": len(a) == len(b)}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--engine-root", required=True)
    r.add_argument("--run-dir", required=True)
    r.add_argument("--out", required=True)
    c = sub.add_parser("compare")
    c.add_argument("a")
    c.add_argument("b")
    a = ap.parse_args(argv)
    if a.cmd == "run":
        res = run(Path(a.engine_root), Path(a.run_dir))
        Path(a.out).write_text(json.dumps(res, indent=1, ensure_ascii=False), encoding="utf-8")
        errs = sum(1 for x in res if x["error"])
        hist_same = sum(1 for x in res if x["replayed"] and x["replayed"]["decision"] == x["recorded"]["decision"])
        print(f"{len(res)} reports replayed; errors {errs}; same decision as recorded history {hist_same}")
        return 0
    res = compare(json.loads(Path(a.a).read_text(encoding="utf-8")), json.loads(Path(a.b).read_text(encoding="utf-8")))
    print(json.dumps(res, ensure_ascii=False))
    return 0 if not res["mismatch"] and res["length_equal"] else 1


if __name__ == "__main__":
    sys.exit(main())
