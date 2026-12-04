#!/usr/bin/env python3
"""Decision #16: minimal, reversible filesystem permission hardening for protected evidence trees.

    python3 tools/guards/fs_permissions.py --root <repo root> [--root ...] --dry-run
    python3 tools/guards/fs_permissions.py --root <repo root> --apply  --manifest <file>
    python3 tools/guards/fs_permissions.py --root <repo root> --revert --manifest <file>

Effect: files under the protected trees become owner-only (0600) and their directories 0700, so other local
accounts and group/other processes cannot read them. Same-user processes (the regression suite, git) are
unaffected, which is why this is only a partial control: a read DENY for the owner itself (ACL deny, chmod 000)
would also stop the regression and git, and is deliberately NOT applied (tested on synthetic files only).

The tool never opens a file; it only stats and chmods. Symbolic links are never followed or changed. File content,
git-tracked mode (only the executable bit is tracked) and hashes are unchanged. Output: counts only.
"""
from __future__ import annotations

import argparse
import fnmatch
import json
import os
import stat
import sys
from pathlib import Path

TREES = [
    ("data/intake", False),
    ("runs/TEST_G_INTERVIEW15", False),
    ("pilot_testing/ARCHIVE-V0113P2-INCIDENT-EVIDENCE-*", True),  # glob in the last component
]


def _targets(root: Path):
    out = []
    for rel, is_glob in TREES:
        if is_glob:
            parent, pat = os.path.split(rel)
            base = root / parent
            if base.is_dir() and not base.is_symlink():
                for e in sorted(os.listdir(base)):
                    if fnmatch.fnmatch(e, pat):
                        out.append(base / e)
        else:
            p = root / rel
            if p.exists() and not p.is_symlink():
                out.append(p)
    return out


def _walk(top: Path):
    """Yield (path, is_dir) for top and everything below it, never following symlinks."""
    st = os.lstat(top)
    if stat.S_ISLNK(st.st_mode):
        return
    if stat.S_ISDIR(st.st_mode):
        yield top, True
        for name in sorted(os.listdir(top)):
            yield from _walk(top / name)
    else:
        yield top, False


def plan(roots):
    items = []
    for r in roots:
        for t in _targets(Path(r)):
            for p, is_dir in _walk(t):
                cur = stat.S_IMODE(os.lstat(p).st_mode)
                want = 0o700 if is_dir else 0o600
                # never add bits: only remove group/other access (keep the owner bits as they are, e.g. exec)
                new = cur & 0o700 if cur & 0o077 else cur
                if is_dir:
                    new |= 0o700
                if new != cur:
                    items.append((str(p), is_dir, cur, new))
    return items


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", action="append", required=True)
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--dry-run", action="store_true")
    g.add_argument("--apply", action="store_true")
    g.add_argument("--revert", action="store_true")
    ap.add_argument("--manifest")
    a = ap.parse_args(argv)
    if a.revert:
        if not a.manifest or not Path(a.manifest).exists():
            print("manifest required for --revert")
            return 2
        m = json.loads(Path(a.manifest).read_text(encoding="utf-8"))
        n = 0
        for path, mode in m["items"].items():
            if os.path.lexists(path) and not os.path.islink(path):
                os.chmod(path, mode)
                n += 1
        print(f"reverted {n} paths")
        return 0
    items = plan(a.root)
    nf = sum(1 for i in items if not i[1])
    nd = sum(1 for i in items if i[1])
    if a.dry_run:
        print(f"would change {len(items)} paths ({nf} files, {nd} directories)")
        return 0
    if not a.manifest:
        print("--manifest required for --apply")
        return 2
    mp = Path(a.manifest)
    mp.parent.mkdir(parents=True, exist_ok=True)
    mp.write_text(json.dumps({"purpose": "restore with --revert; original modes", "items": {p: c for p, _d, c, _n in items}},
                             indent=1), encoding="utf-8")
    for p, _d, _c, new in items:
        os.chmod(p, new)
    print(f"changed {len(items)} paths ({nf} files, {nd} directories); manifest written")
    return 0


if __name__ == "__main__":
    sys.exit(main())
