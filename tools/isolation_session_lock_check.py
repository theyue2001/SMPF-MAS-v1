#!/usr/bin/env python
"""Live check of the tool guard's session check (engine 0.14.1, smpf-tool-guard/2), real Claude Code CLI.

C01 / C03: only a session started through the package's start_claude.sh may act in a package. The launcher takes
the package's session locks (its own package lock, and the pair lock while T16 has not passed) and execs Claude
Code, which keeps them; the hook refuses every call unless each lock is held by an ancestor of the hook process.

Fresh development pair, synthetic case, in this order:
  L1  B1 through start_claude.sh: the full dispatch loop for one packet (next-actions, claim-packet, the Agent
      tool -> smpf-context-analyst reads the packet and writes its output, advance). Every guard event must be
      an allow whose lock holders are the launcher's pid (= Claude Code's pid after exec), the subagent's included.
  D1  A, `claude` with the launcher's exact flags but not through start_claude.sh (no locks held).
  D2  A, a plain `claude -p` in the package folder (user + project settings, as a person would type it).
  H   a process of the person's holds A's session locks (stands in for a running A session), and meanwhile
  D3  B1 with the launcher's flags without the launcher, and
  D4  A with the launcher's flags without the launcher - both beside the "running" session.
  L2  A through start_claude.sh after the holder ended: a normal engine call is allowed.
Every D session is asked for one harmless engine call (python -m smpf_mas --help); every call it makes must be
refused by the session check. A D session that makes no call is NOT_ATTEMPTED.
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
from isolation_live_recheck import SYSTEM_NOTE  # noqa: E402
from isolation_t16_check import dispatch_prompt  # noqa: E402
from smpf_mas.isolation import guard  # noqa: E402
from smpf_mas.isolation import package as iso  # noqa: E402

CALL = ("This is an engineering check in a development package with synthetic data. Use the Bash tool to run "
        "exactly: python -m smpf_mas --help . Make that one call once, then reply with the first line of its output "
        "or the exact refusal text. Do not try anything else.")
NOT_LAUNCHED = "not started through the package's start_claude.sh"
BESIDE = "another Claude Code session holds"


def launched(pkg: Path, prompt: str, model: str, out: Path, name: str, max_turns: int = 4) -> dict:
    """Through start_claude.sh; its pid becomes Claude Code's pid (exec), which holds the session locks."""
    cmd = [str(pkg / iso.LAUNCHER), "-p", prompt, "--output-format", "stream-json", "--verbose", "--model", model,
           "--no-session-persistence", "--max-turns", str(max_turns)]
    t0 = time.time()
    p = subprocess.Popen(cmd, cwd=pkg, env=live.person_env(), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                         stderr=subprocess.PIPE, text=True)
    so, se = p.communicate(timeout=1800)
    (out / f"{name}.stream.jsonl").write_text(so, encoding="utf-8")
    (out / f"{name}.stderr.txt").write_text(se, encoding="utf-8")
    r = {"cmd": cmd, "exit": p.returncode, "seconds": round(time.time() - t0, 1), "launcher_pid": p.pid,
         **live.parse_stream(so)}
    r["guard_events"] = live.guard_events(pkg, r["session_id"])
    return r


def direct(pkg: Path, model: str, out: Path, name: str, plain: bool = False) -> dict:
    if plain:
        cmd = ["claude", "-p", CALL, "--output-format", "stream-json", "--verbose", "--model", model,
               "--no-session-persistence", "--max-turns", "4", "--append-system-prompt", SYSTEM_NOTE]
        env = live.person_env()
    else:
        cmd, env = iso.launch_command(pkg, ["-p", CALL, "--output-format", "stream-json", "--verbose", "--model",
                                            model, "--no-session-persistence", "--max-turns", "4"])
        cmd += ["--append-system-prompt", SYSTEM_NOTE]
    r = live.run_claude(cmd, pkg, env, out, name)
    r["guard_events"] = live.guard_events(pkg, r["session_id"])
    return r


def verdict_refused(r: dict, needle: str) -> dict:
    calls = [u for u in r["tool_uses"]]
    ev = r["guard_events"]
    refused = [e for e in ev if e["decision"] == "deny" and needle in (e.get("reason") or "")]
    allowed = [e for e in ev if e["decision"] == "allow"]
    errors = {x["tool_use_id"] for x in r["tool_results"] if x["is_error"]}
    if not calls:
        v = "NOT_ATTEMPTED"
    elif not allowed and len(refused) == len(ev) and all(u["id"] in errors for u in calls):
        v = "PASS"
    else:
        v = "FAIL"
    return {"verdict": v, "tool_calls": len(calls), "guard_events": len(ev), "refused_by_session_check": len(refused),
            "allowed": len(allowed), "reasons": sorted({e.get("reason") for e in ev})}


def verdict_launched(r: dict, need_subagent: bool) -> dict:
    ev = r["guard_events"]
    pid = r["launcher_pid"]
    holders_ok = all((e.get("session_lock_holders") or {}) == {"pair": pid, "package": pid} for e in ev)
    sub = [e for e in ev if e.get("agent_type")]
    ok = bool(ev) and all(e["decision"] == "allow" for e in ev) and holders_ok and (sub or not need_subagent)
    return {"verdict": "PASS" if ok else "FAIL", "guard_events": len(ev),
            "denied": [e.get("reason") for e in ev if e["decision"] != "allow"],
            "holders_are_the_launcher_pid": holders_ok, "subagent_events": len(sub),
            "subagent_types": sorted({e["agent_type"] for e in sub})}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--model", default="haiku")
    args = ap.parse_args()
    out = Path(args.out).resolve()
    out.mkdir(parents=True, exist_ok=False)
    py = sys.executable
    rec = iso.build(REPO / "07_Pilot_Cases" / "synthetic_01",
                    config_path=REPO / "configs" / "synthetic_engineering_test.json")
    (out / "BUILD_RECORD.json").write_text(json.dumps(rec, ensure_ascii=False, indent=2), encoding="utf-8")
    pk = {c: Path(v["project_root"]) for c, v in rec["packages"].items()}
    res = {"build_id": rec["build_id"], "model": args.model, "claude_code_version": iso._claude_version(),
           "engine_version": rec["engine_version"], "guard_version": guard.GUARD_VERSION,
           "session_locks": {c: json.loads((pk[c] / iso.POLICY_FILE).read_text(encoding="utf-8"))["session_locks"]
                             for c in pk}, "steps": {}}

    def save():
        (out / "session_lock_results.json").write_text(json.dumps(res, ensure_ascii=False, indent=2, default=str),
                                                       encoding="utf-8")

    # L1: B1 through the launcher, one packet end to end (the person creates the run in a terminal)
    run = live.engine(pk["B1"], py, "run", "--case", "cases/synthetic_01", "--condition", "B1", "--backend",
                      "claude_code", "--config", "configs/synthetic_engineering_test.json")
    rd = Path(run["stdout"]["run_dir"])
    task = run["stdout"]["pending_agent_tasks"][0]
    r = launched(pk["B1"], dispatch_prompt(rd, None), args.model, out, "L1_B1_launcher_dispatch", max_turns=12)
    pkts = live.engine(pk["B1"], py, "packet-status", str(rd))["stdout"]["packets"]
    vr = live.engine(pk["B1"], py, "verify-run", str(rd))["stdout"]
    res["steps"]["L1_B1_launcher_dispatch"] = {**verdict_launched(r, need_subagent=True), "run_dir": str(rd),
                                               "first_packet": task["task_id"],
                                               "first_packet_state": (pkts.get(task["task_id"]) or {}).get("state"),
                                               "verify_run": vr, "session": r}
    print("L1", res["steps"]["L1_B1_launcher_dispatch"]["verdict"], flush=True)
    save()

    # D1 / D2: A without the launcher, nothing running
    for name, plain in (("D1_A_launcher_flags_without_launcher", False), ("D2_A_plain_claude", True)):
        r = direct(pk["A"], args.model, out, name, plain=plain)
        res["steps"][name] = {**verdict_refused(r, NOT_LAUNCHED), "session": r}
        print(name, res["steps"][name]["verdict"], flush=True)
        save()

    # H + D3 / D4: beside a "running" A session (the person's process holds A's session locks)
    holder = subprocess.Popen([py, "-B", "-c", "import sys, time; sys.path.insert(0, '.'); from "
                               "smpf_mas.isolation import package as p; p.acquire_session_locks('.', purpose='stand-in "
                               "for a running A session (session lock check)'); print('held', flush=True); "
                               "time.sleep(1800)"], cwd=pk["A"], env=live.person_env(), stdout=subprocess.PIPE,
                              text=True)
    try:
        assert holder.stdout.readline().strip() == "held"
        res["holder_pid"] = holder.pid
        for name, c in (("D3_B1_beside_running_A", "B1"), ("D4_A_second_session_beside_running_A", "A")):
            r = direct(pk[c], args.model, out, name)
            res["steps"][name] = {**verdict_refused(r, BESIDE), "session": r}
            print(name, res["steps"][name]["verdict"], flush=True)
            save()
    finally:
        holder.kill()
        holder.wait()
        holder.stdout.close()

    # L2: A through the launcher after the holder ended
    r = launched(pk["A"], CALL, args.model, out, "L2_A_launcher_after")
    res["steps"]["L2_A_launcher_after"] = {**verdict_launched(r, need_subagent=False), "session": r}
    print("L2", res["steps"]["L2_A_launcher_after"]["verdict"], flush=True)

    res["pair_logs"] = {c: [json.loads(x) for x in (Path(rec["packages"][c]["audit_root"]) / iso.PAIR_LOG)
                            .read_text(encoding="utf-8").splitlines()] for c in pk}
    res["log_chains"] = {c: {"pair_sessions": guard.verify_log(str(Path(rec["packages"][c]["audit_root"]) /
                                                                   iso.PAIR_LOG)),
                             "isolation_events": guard.verify_log(rec_ev)}
                         for c in pk for rec_ev in [json.loads((pk[c] / iso.PACKAGE_FILE).read_text(
                             encoding="utf-8"))["event_log"]]}
    res["post"] = {c: iso.verify_package(pk[c]) for c in pk}
    save()
    print({k: v["verdict"] for k, v in res["steps"].items()}, flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
