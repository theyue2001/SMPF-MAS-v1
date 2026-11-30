#!/usr/bin/env python
"""Dispatch SMPF-MAS task packets to Codex (`codex exec`), the Codex counterpart of /smpf-step.

The Python engine stays the only authority for state, gates, calculation and logs.
This script is only the dispatcher: it reads `python -m smpf_mas next-actions`,
hands each pending packet to Codex with the SAME role prompt Claude Code uses
(the body of `.claude/agents/<subagent>.md`, single source of truth, no copy),
then lets the engine validate the result with `advance`.

It never answers a human decision, never edits files other than the packet's
output_path (checked by hashing the run directory and the protected paths
before/after every Codex call), and stops on any violation.

Usage:
  python tools/codex_dispatch.py <run_dir> [--dry-run] [--max-iter 25]
                                 [--codex-bin codex] [--model MODEL]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
AGENT_DIR = ROOT / ".claude" / "agents"
SETTINGS = ROOT / ".claude" / "settings.json"


def agent_prompt(subagent: str) -> str:
    """Role prompt = the agent file without its YAML front matter."""
    path = AGENT_DIR / f"{subagent}.md"
    if not path.is_file():
        raise SystemExit(f"unknown subagent {subagent!r}: {path} not found")
    text = path.read_text(encoding="utf-8")
    m = re.match(r"^---\n.*?\n---\n", text, flags=re.S)
    return text[m.end():].strip() if m else text.strip()


def build_prompt(action: dict) -> str:
    return (
        f"{agent_prompt(action['subagent'])}\n\n"
        "Codex dispatch rules: you may read ONLY the task packet named below and write ONLY the "
        "output file it names. Do not run commands, do not touch any other file.\n\n"
        f"Task packet: {action['packet_path']}. Read it and write your JSON output to the "
        "output_path it names. Do nothing else.\n"
    )


def protected_paths() -> list[str]:
    """Protected files/folders = the Edit()/Write() deny rules in .claude/settings.json (single source)."""
    deny = json.loads(SETTINGS.read_text(encoding="utf-8")).get("permissions", {}).get("deny", [])
    out: set[str] = set()
    for rule in deny:
        m = re.match(r"^(?:Edit|Write|Read)\((.*)\)$", rule)
        if m:
            out.add(m.group(1).removeprefix("./").removesuffix("/**"))
    return sorted(out)


def _hash_tree(path: Path) -> dict[str, str]:
    files = [path] if path.is_file() else sorted(p for p in path.rglob("*") if p.is_file()) if path.is_dir() else []
    return {str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in files}


def snapshot(run_dir: Path, output_path: Path) -> dict[str, str]:
    """Hash of everything Codex must NOT change: protected paths + the run dir except its own output file."""
    snap: dict[str, str] = {}
    for rel in protected_paths():
        snap.update(_hash_tree(ROOT / rel))
    for k, v in _hash_tree(run_dir).items():
        if Path(k).resolve() != output_path.resolve():
            snap[k] = v
    return snap


def changed(before: dict[str, str], after: dict[str, str]) -> list[str]:
    return sorted(k for k in before.keys() | after.keys() if before.get(k) != after.get(k))


def engine(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, "-m", "smpf_mas", *args], cwd=ROOT, capture_output=True, text=True)


def next_action(run_dir: str) -> dict | None:
    r = engine("next-actions", run_dir)
    if r.returncode != 0:
        raise SystemExit(f"next-actions failed:\n{r.stderr or r.stdout}")
    actions = json.loads(r.stdout).get("actions", [])
    return actions[0] if actions else None


def run_codex(prompt: str, codex_bin: str, model: str | None) -> int:
    cmd = [codex_bin, "exec", "--sandbox", "workspace-write", "-C", str(ROOT)]
    if model:
        cmd += ["--model", model]
    cmd.append("-")  # prompt from stdin
    try:
        return subprocess.run(cmd, input=prompt, text=True).returncode
    except FileNotFoundError:
        raise SystemExit(f"codex executable {codex_bin!r} not found; install Codex CLI or pass --codex-bin")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("run_dir")
    ap.add_argument("--dry-run", action="store_true", help="print the next action and prompt; call nothing")
    ap.add_argument("--max-iter", type=int, default=25)
    ap.add_argument("--codex-bin", default="codex")
    ap.add_argument("--model", default=None)
    args = ap.parse_args(argv)
    run_dir = Path(args.run_dir).resolve()
    last_task = None

    for _ in range(args.max_iter):
        act = next_action(args.run_dir)
        if act is None:
            print("no pending action")
            return 0
        kind = act.get("type")
        if kind == "human_decision":
            print(f"STOP: human decision required (gate {act.get('gate')}, issues {act.get('issues')}, "
                  f"allowed {act.get('allowed')}). Decide in the UI or `python -m smpf_mas decide`; "
                  "Codex must not decide for a person.")
            return 0
        if kind == "export":
            print("STOP: run complete; export with `python -m smpf_mas export` / the smpf-export procedure.")
            return 0
        if kind == "advance" or (kind == "dispatch_subagent" and act.get("answered")):
            if args.dry_run:
                print("next: python -m smpf_mas advance", args.run_dir)
                return 0
            r = engine("advance", args.run_dir)
            print(r.stdout or r.stderr)
            if r.returncode != 0:  # engine 0.13: a refusal (exit 3) is a STOP, never worked around
                print(f"STOP: advance refused or failed (exit {r.returncode})", file=sys.stderr)
                return r.returncode
            continue
        if kind == "provenance_compromised":
            print(f"STOP: run failed integrity verification: {act.get('problems')}", file=sys.stderr)
            return 2
        if kind != "dispatch_subagent":
            print(f"STOP: unhandled action {kind!r}: {json.dumps(act, ensure_ascii=False)}")
            return 1

        if last_task == act["task"]:
            print(f"STOP: task {act['task']} still unanswered/invalid after a retry: {act['packet_path']}")
            return 1
        prompt = build_prompt(act)
        if args.dry_run:
            print(f"next: dispatch {act['subagent']} -> {act['output_path']}\n--- prompt ---\n{prompt}")
            return 0

        if act.get("claim_command"):  # engine 0.13 control plane: claim (atomic, once) before dispatching
            r = engine("claim-packet", args.run_dir, act["task_id"])
            if r.returncode != 0:
                print(f"STOP: claim refused, not dispatched:\n{r.stderr or r.stdout}", file=sys.stderr)
                return r.returncode
        out_path = Path(act["output_path"])
        before = snapshot(run_dir, out_path)
        rc = run_codex(prompt, args.codex_bin, args.model)
        bad = changed(before, snapshot(run_dir, out_path))
        if bad:
            print("STOP: Codex changed files it must not touch:\n  " + "\n  ".join(bad), file=sys.stderr)
            return 2
        if rc != 0:
            print(f"STOP: codex exited with {rc}", file=sys.stderr)
            return rc
        last_task = act["task"] if not out_path.exists() else None
        r = engine("advance", args.run_dir)
        print(r.stdout or r.stderr)
        if r.returncode != 0:
            print(f"STOP: advance refused or failed (exit {r.returncode})", file=sys.stderr)
            return r.returncode
    print("STOP: max iterations reached")
    return 0


if __name__ == "__main__":
    sys.exit(main())
