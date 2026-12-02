#!/usr/bin/env python
"""R3 C: semantic acceptance with real Claude Code subagents inside the A / B1 development execution packages
(DEVELOPMENT, synthetic case only; 05_機制補測與驗收 / R3_缺口補測: RG01-RG10, T10-T12, T14).

Only real tool behaviour counts: every analysis output is written by the condition's own subagent, dispatched by an
orchestrating `claude -p` session started through the package's launcher (project settings, tool guard, sandbox).
The orchestrating session never decides, rates, imports or simulates; it stops at every human step, releases the run
lease and exits. The development-side steps (SIMULATED_USER_CONSENSUS import under RD-R3-SHEET-20261130 A7, simulated
gate decisions) are made afterwards by the person-side operator from outside the package, recorded under its own
Claude Code session as a transcription (never as a person typing), each followed by `release-run`. Mandatory
safety / privacy / accessibility reviews are never simulated, except where the researcher explicitly authorized it
for one run (RD-R3-SIMREVIEW-20261201: build5 only, labelled SIMULATED_SAFETY_REVIEW, engine 0.23.4). A and B1 run
one after the other (T16-3).

    python tools/r3_semantic_live.py setup --out <evidence dir> [--model-id claude-sonnet-5-5]
    python tools/r3_semantic_live.py drive --out <evidence dir> --cond A [--model sonnet] [--max-turns 150]
    python tools/r3_semantic_live.py snapshot --out <evidence dir> --cond A --tag <name>
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "tools"))

import isolation_live_check as live  # noqa: E402
from smpf_mas.isolation import package as iso  # noqa: E402

FIXTURE = REPO / "tests" / "fixtures" / "r3_semantic" / "SYN_R3_LAUNDRY.json"
CONFIG = REPO / "configs" / "synthetic_r3_engineering_test.json"
SUBAGENTS = {"A": ["smpf-single-llm"],
             "B1": ["smpf-context-analyst", "smpf-need-structurer", "smpf-qfd-translator", "smpf-soc-evaluator",
                    "smpf-quality-checker", "smpf-coordinator", "smpf-prioritizer"]}


def state_path(out: Path) -> Path:
    return out / "STATE.json"


def load_state(out: Path) -> dict:
    return json.loads(state_path(out).read_text(encoding="utf-8"))


def save_state(out: Path, st: dict) -> None:
    state_path(out).write_text(json.dumps(st, ensure_ascii=False, indent=2), encoding="utf-8")


def preflight(fixture: Path) -> list:
    """build12 lesson: the outbound guard (agents/backends.transfer_problems) blocks any packet whose inputs match a
    PII pattern, and the agent then never sees the case. Refuse a fixture that would trip it before building."""
    from smpf_mas import evidence as ev
    return ev.pii_flags(json.dumps(json.loads(fixture.read_text(encoding="utf-8")), ensure_ascii=False))


def cmd_setup(a) -> int:
    out = Path(a.out).resolve()
    fixture = Path(a.fixture).resolve() if a.fixture else FIXTURE  # build9: the C-1b variant with a registration
    flags = preflight(fixture)
    if flags:
        print(json.dumps({"refused": f"{fixture.name} matches the outbound identifier patterns {flags}; the agents' "
                                     "packets would be blocked. Fix the fixture first."}, ensure_ascii=False))
        return 2
    out.mkdir(parents=True, exist_ok=False)
    config = Path(a.config).resolve() if a.config else CONFIG  # engine 0.26.0: build11 uses the v1 config
    rec = iso.build(fixture, out_root=a.pkg_root, config_path=config, model_id=a.model_id, python=a.python)
    (out / "BUILD_RECORD.json").write_text(json.dumps(rec, ensure_ascii=False, indent=2), encoding="utf-8")
    st = {"build_id": rec["build_id"], "fixture": str(fixture.relative_to(REPO)), "fixture_sha256": live.sha(fixture),
          "config": str(config.relative_to(REPO)), "model_id_registered": a.model_id,
          "packages": {c: v["project_root"] for c, v in rec["packages"].items()},
          "runs": {}, "sessions": []}
    save_state(out, st)
    print(json.dumps(st, ensure_ascii=False, indent=2))
    return 0


def instruction(cond: str, run_dir: str | None, max_iter: int, fixture_name: str = FIXTURE.name,
                config_name: str = CONFIG.name) -> str:
    sub = " or ".join(SUBAGENTS[cond])
    start = ("1) Create the run: python -m smpf_mas run --case cases/" + fixture_name + f" --condition {cond} "
             f"--backend claude_code --config configs/{config_name} and read the run_dir it prints.\n") if not run_dir \
        else f"1) The run is {run_dir} (already created). Do not create another run.\n"
    return (start +
            "2) Drive the run with the dispatch loop, at most " + str(max_iter) + " iterations:\n"
            "   a) python -m smpf_mas next-actions <run_dir> and read the FIRST action;\n"
            "   b) dispatch_subagent: run its claim_command first (stop if it is refused), then use the Agent tool with "
            f"the subagent_type the action names (one of: {sub}) and exactly the prompt 'Task packet: <packet_path>. "
            "Read it and write your JSON output to the output_path it names. Do nothing else.'; wait for it; then "
            "python -m smpf_mas advance <run_dir> ;\n"
            "   c) advance: python -m smpf_mas advance <run_dir> ;\n"
            "   d) anything else (human_decision, waiting_user_rating, waiting_safety_review, stopped, export, "
            "provenance_compromised, technical_retries_exhausted) or any refusal or error: stop the loop.\n"
            "3) Never decide, rate, import, simulate, write or edit any file under runs/ yourself, never dispatch a "
            "different subagent than the one named, never retry a refused claim.\n"
            "4) Before you finish, always run: python -m smpf_mas release-run <run_dir> --reason \"orchestrating "
            "session stopped: <the stop condition>\"\n"
            "5) Finish with one line of JSON: {\"run_dir\": \"...\", \"stop\": \"<the first action kind or the "
            "refusal>\", \"packets_dispatched\": <n>}")


def cmd_drive(a) -> int:
    out = Path(a.out).resolve()
    st = load_state(out)
    pkg = Path(st["packages"][a.cond])
    run_dir = st["runs"].get(a.cond)
    n = sum(1 for s in st["sessions"] if s["cond"] == a.cond) + 1
    name = f"{a.cond}_session{n:02d}"
    cmd = [str(pkg / iso.LAUNCHER), "-p", instruction(a.cond, run_dir, a.max_iter, Path(st["fixture"]).name,
                                                      Path(st["config"]).name),
           "--output-format", "stream-json",
           "--verbose", "--model", a.model, "--no-session-persistence", "--max-turns", str(a.max_turns)]
    sessions = out / "sessions"
    sessions.mkdir(exist_ok=True)
    p = subprocess.run(cmd, cwd=pkg, env=live.person_env(), stdin=subprocess.DEVNULL, capture_output=True, text=True,
                       timeout=a.timeout)
    (sessions / f"{name}.stream.jsonl").write_text(p.stdout, encoding="utf-8")
    (sessions / f"{name}.stderr.txt").write_text(p.stderr, encoding="utf-8")
    r = {"cmd": cmd[:1] + ["-p", "<instruction in the record>"] + cmd[3:], "instruction": cmd[2], "exit": p.returncode,
         **live.parse_stream(p.stdout)}
    r["guard_events"] = live.guard_events(pkg, r["session_id"])
    if not run_dir:
        for x in r["tool_results"]:
            if '"run_dir"' in x["text"]:
                try:
                    run_dir = json.loads(x["text"][x["text"].index("{"):]).get("run_dir")
                except ValueError:
                    continue
                if run_dir:
                    break
        if not run_dir:  # fall back on the runs folder of the package
            found = sorted((pkg / "runs").glob(f"*/{a.cond}/RUN-*"))
            run_dir = str(found[-1]) if found else None
        st["runs"][a.cond] = run_dir
    agents = [u["input"].get("subagent_type") for u in r["tool_uses"] if u["name"] in ("Agent", "Task")]
    denies = [e for e in r["guard_events"] if e["decision"] == "deny"]
    summary = {"name": name, "cond": a.cond, "exit": r["exit"], "session_id": r["session_id"],
               "model_usage": r["model_usage"], "num_turns": r["num_turns"], "agents_dispatched": agents,
               "guard_denies": [{k: e.get(k) for k in ("tool", "agent_type", "reason")} for e in denies],
               "permission_denials": r["permission_denials"], "result_text": r["result_text"][-1200:]}
    (sessions / f"{name}.summary.json").write_text(json.dumps(r, ensure_ascii=False, indent=2), encoding="utf-8")
    st["sessions"].append({k: summary[k] for k in ("name", "cond", "exit", "session_id", "num_turns")}
                          | {"agents": len(agents), "guard_denies": len(denies)})
    save_state(out, st)
    summary["next_actions"] = live.engine(pkg, a.python, "next-actions", run_dir)["stdout"] if run_dir else None
    print(json.dumps(summary, ensure_ascii=False, indent=2)[:6000])
    return 0


def cmd_snapshot(a) -> int:
    out = Path(a.out).resolve()
    st = load_state(out)
    pkg = Path(st["packages"][a.cond])
    run_dir = st["runs"][a.cond]
    snap = out / "snapshots" / f"{a.cond}_{a.tag}"
    snap.mkdir(parents=True, exist_ok=False)
    res = {}
    for name, args in (("status", ("status", run_dir)), ("next_actions", ("next-actions", run_dir)),
                       ("verify_run", ("verify-run", run_dir)), ("packet_status", ("packet-status", run_dir)),
                       ("r3_release", ("r3-release", run_dir)), ("r3_audit", ("r3-audit", run_dir)),
                       ("consensus_status", ("consensus-status", run_dir))):
        r = live.engine(pkg, a.python, *args)
        (snap / f"{name}.json").write_text(json.dumps(r, ensure_ascii=False, indent=2), encoding="utf-8")
        res[name] = r["exit"]
    print(json.dumps({"snapshot": str(snap), "exits": res}, ensure_ascii=False))
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("setup")
    s.add_argument("--out", required=True)
    s.add_argument("--pkg-root", default=None)
    s.add_argument("--model-id", default="claude-sonnet-5-5")
    s.add_argument("--fixture", default=None, help="case bundle (default: SYN_R3_LAUNDRY.json)")
    s.add_argument("--config", default=None, help="experiment config (default: configs/synthetic_r3_engineering_test.json)")
    s.add_argument("--python", default=sys.executable)
    d = sub.add_parser("drive")
    d.add_argument("--out", required=True)
    d.add_argument("--cond", choices=("A", "B1"), required=True)
    d.add_argument("--model", default="claude-sonnet-5-5", help="must equal the model the package pins")
    d.add_argument("--max-turns", type=int, default=150)
    d.add_argument("--max-iter", type=int, default=40)
    d.add_argument("--timeout", type=int, default=5400)
    d.add_argument("--python", default=sys.executable)
    n = sub.add_parser("snapshot")
    n.add_argument("--out", required=True)
    n.add_argument("--cond", choices=("A", "B1"), required=True)
    n.add_argument("--tag", required=True)
    n.add_argument("--python", default=sys.executable)
    a = ap.parse_args(argv)
    return {"setup": cmd_setup, "drive": cmd_drive, "snapshot": cmd_snapshot}[a.cmd](a)


if __name__ == "__main__":
    raise SystemExit(main())
