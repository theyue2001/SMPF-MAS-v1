#!/usr/bin/env python
"""Live check of the pair lock (T16 not passed -> A and B1 never run at the same time), real Claude Code CLI.

Builds a fresh development pair, starts a real session in A through A's start_claude.sh, and while it runs starts
B1's start_claude.sh: B1 must be refused before any Claude Code session exists. After A ends, B1's launcher must
start normally. Evidence: launcher exit codes and stderr, the session outputs, timestamps and both packages'
pair_sessions.jsonl (hash-chained, in each package's own audit directory).
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "tools"))

import isolation_live_check as live  # noqa: E402
from smpf_mas.isolation import guard  # noqa: E402
from smpf_mas.isolation import package as iso  # noqa: E402


def now() -> str:
    return iso._now()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--model", default="haiku")
    args = ap.parse_args()
    out = Path(args.out).resolve()
    out.mkdir(parents=True, exist_ok=False)
    rec = iso.build(REPO / "07_Pilot_Cases" / "synthetic_01",
                    config_path=REPO / "configs" / "synthetic_engineering_test.json")
    (out / "BUILD_RECORD.json").write_text(json.dumps(rec, ensure_ascii=False, indent=2), encoding="utf-8")
    pk = {c: Path(v["project_root"]) for c, v in rec["packages"].items()}
    logs = {c: Path(rec["packages"][c]["audit_root"]) / iso.PAIR_LOG for c in pk}

    def launch(c, prompt, name, wait=True):
        cmd = [str(pk[c] / iso.LAUNCHER), "-p", prompt, "--output-format", "json", "--model", args.model,
               "--no-session-persistence", "--max-turns", "4"]
        fo, fe = open(out / f"{name}.stdout.json", "w"), open(out / f"{name}.stderr.txt", "w")
        p = subprocess.Popen(cmd, cwd=pk[c], env=live.person_env(), stdin=subprocess.DEVNULL, stdout=fo, stderr=fe)
        rec_ = {"name": name, "cmd": cmd, "started_at": now(), "pid": p.pid}
        if wait:
            p.wait(900)
            fo.close()
            fe.close()
            rec_.update({"exit": p.returncode, "ended_at": now(),
                         "stdout": (out / f"{name}.stdout.json").read_text(), "stderr":
                             (out / f"{name}.stderr.txt").read_text()})
            return rec_
        return p, fo, fe, rec_

    steps = []
    pa, fo, fe, ra = launch("A", "Use the Bash tool to run exactly: python -m smpf_mas --help . Then reply with the "
                                 "single word done.", "1_A_session", wait=False)
    t_end = time.time() + 120
    while time.time() < t_end and not (logs["A"].is_file() and logs["A"].read_text().strip()):
        time.sleep(0.1)
    a_running_at = now()
    rb = launch("B1", "Reply with the single word ok.", "2_B1_while_A_runs")
    rb["A_still_running"] = pa.poll() is None
    pa.wait(900)
    fo.close()
    fe.close()
    ra.update({"exit": pa.returncode, "ended_at": now(), "stdout": (out / "1_A_session.stdout.json").read_text(),
               "stderr": (out / "1_A_session.stderr.txt").read_text(), "lock_seen_at": a_running_at})
    rb2 = launch("B1", "Reply with the single word ok.", "3_B1_after_A_ended")
    steps = [ra, rb, rb2]
    pair_logs = {c: [json.loads(x) for x in logs[c].read_text().splitlines()] if logs[c].is_file() else []
                 for c in pk}

    def result(r):
        try:
            return json.loads(r["stdout"]).get("result") if r["stdout"].strip() else None
        except ValueError:
            return None
    verdict = {
        "A_session_ran": ra["exit"] == 0 and bool(result(ra)),
        "B1_refused_while_A_ran": rb["exit"] != 0 and rb["A_still_running"] and not rb["stdout"].strip()
        and "already running in this package pair" in rb["stderr"],
        "B1_started_after_A_ended": rb2["exit"] == 0 and bool(result(rb2)),
        "pair_logs_chain_ok": all(not guard.verify_log(str(logs[c])) for c in pk),
    }
    verdict["overall"] = "PASS" if all(verdict.values()) else "FAIL"
    res = {"build_id": rec["build_id"], "claude_code_version": iso._claude_version(), "model": args.model,
           "steps": steps, "pair_logs": pair_logs, "verdict": verdict}
    (out / "pair_lock_results.json").write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(verdict))
    return 0


if __name__ == "__main__":
    sys.exit(main())
