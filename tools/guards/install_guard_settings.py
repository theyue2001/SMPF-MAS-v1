#!/usr/bin/env python3
"""R-P1 helper: merge the evidence read guard into a project's `.claude/settings.local.json` (untracked, local).

    python3 tools/guards/install_guard_settings.py --project-dir <dir> [--guard <path to evidence_read_guard.py>]

Never removes or loosens anything: existing keys are kept, the permission deny list and the PreToolUse hook list are
merged (duplicates skipped). The hook uses onFailure=block, so if the guard script is moved or deleted every Read /
Bash call is refused until the path is repaired (fail closed). Re-run this tool after moving the repository.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

DENY = [
    "Read(./data/intake/**/*bundle*.json)",
    "Read(./data/intake/**/*research_intake*.json)",
    "Read(./data/intake/**/superseded/**)",
    "Read(./data/intake/_scenarios/**)",
    "Read(./runs/TEST_G_INTERVIEW15/**)",
    "Read(./pilot_testing/ARCHIVE-V0113P2-INCIDENT-EVIDENCE-*/**)",
    "Read(//Users/adat/SMPF_R3_ISOLATION_DEV/**/cases/*TEST_G*)",
    "Read(**/guard_canary/**)",
    "Read(//private/tmp/claude-501/**/guard_canary/**)",
    "Read(//private/var/folders/**/guard_canary/**)",
]
# G-4 (2026-12-04): NotebookEdit, WebFetch (file://), Skill and Agent are routed through the guard as well; the
# generic string-value check in evidence_read_guard.decide() covers them (tests/test_r3_guard_other_tools.py).
MATCHER = "Read|Grep|Glob|Bash|NotebookEdit|WebFetch|Skill|Agent|mcp__.*"
LEGACY_MATCHERS = ("Read|Grep|Glob|Bash|mcp__.*",)   # earlier installs: migrated in place, never duplicated


def merge(settings: dict, guard: str) -> dict:
    out = json.loads(json.dumps(settings))
    perms = out.setdefault("permissions", {})
    deny = perms.setdefault("deny", [])
    for d in DENY:
        if d not in deny:
            deny.append(d)
    pre = out.setdefault("hooks", {}).setdefault("PreToolUse", [])
    cmd = f"/usr/bin/python3 {guard}"
    for block in pre:
        if block.get("matcher") in LEGACY_MATCHERS:
            block["matcher"] = MATCHER
        if block.get("matcher") == MATCHER:
            hooks = block.setdefault("hooks", [])
            if not any(h.get("command") == cmd for h in hooks):
                hooks.append(_hook(cmd))
            break
    else:
        pre.append({"matcher": MATCHER, "hooks": [_hook(cmd)]})
    return out


def _hook(cmd: str) -> dict:
    return {"type": "command", "command": cmd, "timeout": 15, "onFailure": "block",
            "statusMessage": "R-P1 evidence read guard"}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--project-dir", required=True)
    ap.add_argument("--guard", default=str(Path(__file__).resolve().with_name("evidence_read_guard.py")))
    a = ap.parse_args(argv)
    guard = Path(a.guard)
    if not guard.is_file():
        print("guard script not found: " + str(guard))
        return 1
    target = Path(a.project_dir) / ".claude" / "settings.local.json"
    cur = {}
    if target.exists():
        cur = json.loads(target.read_text(encoding="utf-8"))
    new = merge(cur, str(guard.resolve()))
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(new, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print("updated " + str(target))
    return 0


if __name__ == "__main__":
    sys.exit(main())
