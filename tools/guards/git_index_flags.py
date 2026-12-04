#!/usr/bin/env python3
"""Decision #16 companion: keep git quiet and safe when the sandbox hides the evidence files.

Inside the Claude Code Bash sandbox the protected evidence paths are unreadable, so `git status` there reports the
tracked evidence files as deleted and `git add -A` / `git commit -a` would stage those "deletions". Marking the
tracked evidence paths `skip-worktree` makes git ignore their working-tree state (no noise, nothing to stage). The
files, their content and the repository history are untouched; the flag lives in the local index only.

    python3 tools/guards/git_index_flags.py --repo <dir> --status          # counts only
    python3 tools/guards/git_index_flags.py --repo <dir> --apply
    python3 tools/guards/git_index_flags.py --repo <dir> --revert

Side effect to know: while the flag is set, `git checkout`/`merge`/`stash` will not update those paths silently
(git refuses instead); run --revert first if a branch really changes an evidence file. Output: counts only.
"""
from __future__ import annotations

import argparse
import subprocess
import sys

TREES = ["data/intake", "runs/TEST_G_INTERVIEW15"]


def _git(repo, *args, data=None):
    return subprocess.run(["git", "-C", repo, *args], input=data, capture_output=True)


def tracked(repo):
    out = _git(repo, "ls-files", "-z", "--", *TREES).stdout
    return [p for p in out.split(b"\0") if p]


def flagged(repo):
    out = _git(repo, "ls-files", "-v", "-z", "--", *TREES).stdout
    return [e for e in out.split(b"\0") if e.startswith(b"S ")]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", required=True)
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--status", action="store_true")
    g.add_argument("--apply", action="store_true")
    g.add_argument("--revert", action="store_true")
    a = ap.parse_args(argv)
    paths = tracked(a.repo)
    if a.apply or a.revert:
        flag = "--skip-worktree" if a.apply else "--no-skip-worktree"
        if paths:
            r = _git(a.repo, "update-index", flag, "-z", "--stdin", data=b"\0".join(paths) + b"\0")
            if r.returncode != 0:
                print("update-index failed (rc %d)" % r.returncode)
                return 1
    print("tracked %d, skip-worktree %d" % (len(paths), len(flagged(a.repo))))
    return 0


if __name__ == "__main__":
    sys.exit(main())
