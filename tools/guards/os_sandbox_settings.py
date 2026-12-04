#!/usr/bin/env python3
"""R-P1 / decision #16: operating-system-level read restriction (Claude Code Bash sandbox, macOS Seatbelt).

Builds the `sandbox` block of a project's `.claude/settings.local.json` (untracked, machine specific) from the same
protected path list as the read guard (tools/guards/protected_paths.json), and installs / reverts it with a backup.

    python3 tools/guards/os_sandbox_settings.py --project-dir <dir> --print          # show the block, change nothing
    python3 tools/guards/os_sandbox_settings.py --project-dir <dir> --apply --backup <file>
    python3 tools/guards/os_sandbox_settings.py --project-dir <dir> --revert --backup <file>

What the sandbox covers (official docs, sandboxing.md): Bash commands and the processes they start. It does NOT
cover Claude Code's built-in Read/Edit/Write/Grep/Glob tools (permission deny rules and the PreToolUse hook cover
those), hooks, local MCP servers, or commands matched by `excludedCommands`. Paths here use the sandbox
conventions: absolute `/path`, `~/path`; `*`, `?`, `**` wildcards work on macOS.

The tool never reads any protected file; it only writes the settings file.
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

HOME = str(Path.home())
REPO_ROOTS = ["/Users/adat/SMPF-MAS-v1", "/Users/adat/SMPF-MAS-v1-r3int"]
ISOLATION_DEV_ROOTS = ["/Users/adat/SMPF_R3_ISOLATION_DEV"]
WRAPPER = "/Users/adat/SMPF-MAS-v1-r3int/tools/guards/run_regression.sh"
# The exact command line that is excluded from the sandbox: the R-P2 output gate (outer process, loads the evidence
# files in memory only) around the no-argument wrapper. Any other argument or extra command stays sandboxed.
REGRESSION_CMD = ("/opt/miniconda3/bin/python3 -B /Users/adat/SMPF-MAS-v1-r3int/tools/guards/output_gate.py --mode length "
                  "--max-line 600 --auto-protected -- bash " + WRAPPER)
# Directories the sandboxed shell needs to write (the working directory and the per-user temp dir are default).
DEFAULT_ALLOW_WRITE = [
    "/Users/adat/SMPF-MAS-v1-r3int",
    "/Users/adat/smpf-eval-web",
    "/Users/adat/Desktop",
    "/Users/adat/.claude/projects/-Users-adat-SMPF-MAS-v1/memory",
    "/private/tmp/claude-501",
]
# Commands that run OUTSIDE the sandbox. An entry without a wildcard is an exact match: the regression wrapper
# is matched only when called with no arguments. `docker *` is needed for the local website test harness
# (the Docker daemon is outside the sandbox anyway: documented residual gap G-9).
DEFAULT_EXCLUDED = [REGRESSION_CMD, "docker *"]


def deny_read_paths(roots, isolation_dev_roots):
    p = []
    for r in roots:
        r = r.rstrip("/")
        p += [
            f"{r}/data/intake",
            f"{r}/runs/TEST_G_INTERVIEW15",
            f"{r}/pilot_testing/ARCHIVE-V0113P2-INCIDENT-EVIDENCE-*",
            f"{r}/pilot_testing/**/*TEST_G_INTERVIEW15*",
            f"{r}/guard_canary",
        ]
    for d in isolation_dev_roots:
        d = d.rstrip("/")
        p += [f"{d}/*/cases/*TEST_G*", f"{d}/*/*TEST_G_INTERVIEW15*bundle*"]
    return p


def build_sandbox_block(roots=None, isolation_dev_roots=None, allow_write=None, excluded_commands=None,
                        fail_if_unavailable=False):
    roots = REPO_ROOTS if roots is None else roots
    isolation_dev_roots = ISOLATION_DEV_ROOTS if isolation_dev_roots is None else isolation_dev_roots
    block = {
        "enabled": True,
        # strict mode: Claude cannot retry a blocked command outside the sandbox with dangerouslyDisableSandbox
        "allowUnsandboxedCommands": False,
        "failIfUnavailable": fail_if_unavailable,
        "filesystem": {"denyRead": deny_read_paths(roots, isolation_dev_roots)},
    }
    if allow_write:
        block["filesystem"]["allowWrite"] = list(allow_write)
    if excluded_commands:
        block["excludedCommands"] = list(excluded_commands)
    return block


def live_block():
    return build_sandbox_block(allow_write=DEFAULT_ALLOW_WRITE, excluded_commands=DEFAULT_EXCLUDED)


def apply(project_dir: Path, backup: Path | None) -> Path:
    target = project_dir / ".claude" / "settings.local.json"
    cur = json.loads(target.read_text(encoding="utf-8")) if target.exists() else {}
    if backup and target.exists():
        shutil.copy2(target, backup)
    cur["sandbox"] = live_block()
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(cur, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return target


def revert(project_dir: Path, backup: Path | None) -> Path:
    target = project_dir / ".claude" / "settings.local.json"
    if backup and backup.exists():
        shutil.copy2(backup, target)
        return target
    cur = json.loads(target.read_text(encoding="utf-8"))
    cur.pop("sandbox", None)
    target.write_text(json.dumps(cur, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return target


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--project-dir", required=True)
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--print", action="store_true", dest="show")
    g.add_argument("--apply", action="store_true")
    g.add_argument("--revert", action="store_true")
    ap.add_argument("--backup")
    a = ap.parse_args(argv)
    pd = Path(a.project_dir)
    bk = Path(a.backup) if a.backup else None
    if a.show:
        print(json.dumps({"sandbox": live_block()}, indent=2, ensure_ascii=False))
        return 0
    if a.apply:
        print("updated " + str(apply(pd, bk)))
        return 0
    print("reverted " + str(revert(pd, bk)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
