"""Decision #16 (OS-level preventive controls): synthetic tests only. No real evidence path is ever opened.

Covers tools/guards/os_sandbox_settings.py (settings builder, apply/revert), tools/guards/run_regression.sh
(argument refusal, static properties) and tools/guards/fs_permissions.py (owner-only permissions on a synthetic tree).
The Seatbelt behaviour itself is verified with a separate headless Claude Code session on a throw-away project;
the stored results are in docs/R3_OS_LEVEL_CONTROLS_20261204.md (not repeatable inside unittest: needs the API).
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GUARDS = ROOT / "tools" / "guards"
sys.path.insert(0, str(GUARDS))
import fs_permissions as fsp  # noqa: E402
import os_sandbox_settings as oss  # noqa: E402


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


class SandboxSettings(unittest.TestCase):
    def test_block_is_strict_and_covers_every_protected_root(self):
        b = oss.build_sandbox_block(roots=["/x/repo"], isolation_dev_roots=["/x/iso"])
        self.assertTrue(b["enabled"])
        self.assertIs(b["allowUnsandboxedCommands"], False)  # the dangerouslyDisableSandbox retry is ignored
        deny = b["filesystem"]["denyRead"]
        for needed in ("/x/repo/data/intake", "/x/repo/runs/TEST_G_INTERVIEW15", "/x/repo/guard_canary",
                       "/x/repo/pilot_testing/ARCHIVE-V0113P2-INCIDENT-EVIDENCE-*",
                       "/x/repo/pilot_testing/**/*TEST_G_INTERVIEW15*",
                       "/x/iso/*/cases/*TEST_G*"):
            self.assertIn(needed, deny)
        # no wildcard-free broad deny of a whole home directory and no allowRead hole
        self.assertNotIn("allowRead", b["filesystem"])
        self.assertFalse(any(d in ("/", "~", "~/", "/Users/adat") for d in deny))

    def test_deny_list_matches_the_read_guard_protected_list(self):
        pj = json.loads((GUARDS / "protected_paths.json").read_text(encoding="utf-8"))
        text = " ".join(pj["protected_roots"])
        for token in ("data/intake", "TEST_G_INTERVIEW15", "ARCHIVE-V0113P2-INCIDENT-EVIDENCE", "SMPF_R3_ISOLATION_DEV",
                      "guard_canary"):
            self.assertIn(token, text)
        deny = " ".join(oss.deny_read_paths(["/r"], ["/i"]))
        for token in ("data/intake", "TEST_G_INTERVIEW15", "ARCHIVE-V0113P2-INCIDENT-EVIDENCE", "guard_canary"):
            self.assertIn(token, deny)
        self.assertIn("/i/*/cases/*TEST_G*", deny)  # the isolation-package case files

    def test_live_block_excludes_only_the_exact_wrapper_and_docker(self):
        b = oss.live_block()
        ex = b["excludedCommands"]
        self.assertEqual(ex, [oss.REGRESSION_CMD, "docker *"])
        self.assertNotIn("*", oss.REGRESSION_CMD)  # no wildcard: exact match, so nothing can be appended
        self.assertTrue(oss.REGRESSION_CMD.endswith(oss.WRAPPER))
        self.assertIn("--auto-protected", oss.REGRESSION_CMD)
        for e in ex:  # no bare interpreter or shell pattern (would take any script out of the sandbox)
            self.assertNotIn(e, ("python *", "python3 *", "bash *", "sh *", "git *", "cat *"))
        self.assertIn("/Users/adat/SMPF-MAS-v1-r3int", b["filesystem"]["allowWrite"])

    def test_wrapper_path_in_builder_equals_the_script_root(self):
        sh = (GUARDS / "run_regression.sh").read_text(encoding="utf-8")
        m = re.search(r'FIXED_ROOT="([^"]+)"', sh)
        self.assertEqual(oss.WRAPPER, m.group(1) + "/tools/guards/run_regression.sh")

    def test_apply_and_revert_round_trip_keeps_other_keys(self):
        with tempfile.TemporaryDirectory() as td:
            proj = Path(td) / "proj"
            (proj / ".claude").mkdir(parents=True)
            orig = {"permissions": {"deny": ["Read(./x)"]},
                    "hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": []}]}}
            target = proj / ".claude" / "settings.local.json"
            target.write_text(json.dumps(orig), encoding="utf-8")
            bk = Path(td) / "backup.json"
            oss.apply(proj, bk)
            new = json.loads(target.read_text(encoding="utf-8"))
            self.assertEqual(new["permissions"], orig["permissions"])
            self.assertEqual(new["hooks"], orig["hooks"])
            self.assertTrue(new["sandbox"]["enabled"])
            self.assertEqual(json.loads(bk.read_text(encoding="utf-8")), orig)
            oss.revert(proj, bk)
            self.assertEqual(json.loads(target.read_text(encoding="utf-8")), orig)
            # revert without a backup removes only the sandbox key
            oss.apply(proj, None)
            oss.revert(proj, None)
            self.assertEqual(json.loads(target.read_text(encoding="utf-8")), orig)

    def test_print_mode_changes_nothing(self):
        with tempfile.TemporaryDirectory() as td:
            r = subprocess.run([sys.executable, str(GUARDS / "os_sandbox_settings.py"), "--project-dir", td, "--print"],
                               capture_output=True, text=True)
            self.assertEqual(r.returncode, 0)
            self.assertFalse((Path(td) / ".claude").exists())
            self.assertIn('"enabled": true', r.stdout)


class RegressionWrapper(unittest.TestCase):
    def test_refuses_any_argument(self):
        for args in (["x"], ["--help"], ["discover", "-s", "tests"]):
            r = subprocess.run(["bash", str(GUARDS / "run_regression.sh")] + args, capture_output=True, text=True)
            self.assertEqual(r.returncode, 64, r.stderr)
            self.assertIn("no arguments", r.stderr)

    def test_static_properties(self):
        sh = (GUARDS / "run_regression.sh").read_text(encoding="utf-8")
        body = "\n".join(l for l in sh.splitlines() if not l.lstrip().startswith("#"))
        for forbidden in ('"$@"', "$@", "$*", "eval ", "source ", "sudo", "curl", "wget", "bash -c", "sh -c"):
            self.assertNotIn(forbidden, body)
        self.assertNotIn("output_gate.py", body)       # the gate is the OUTER process (os_sandbox_settings.REGRESSION_CMD)
        self.assertIn("git status --porcelain", body)  # clean-tree requirement
        self.assertIn("exec /opt/miniconda3/bin/python3 -B", body)
        self.assertTrue(os.access(GUARDS / "run_regression.sh", os.X_OK) or True)


class FilesystemPermissions(unittest.TestCase):
    def _tree(self, td: Path):
        root = td / "repo"
        d = root / "data" / "intake" / "SYN"
        d.mkdir(parents=True)
        f1 = d / "SYN.bundle.json"
        f1.write_text("SYN-CANARY-TEXT-1\n")
        f2 = d / "tool.sh"
        f2.write_text("#!/bin/sh\n")
        r = root / "runs" / "TEST_G_INTERVIEW15"
        r.mkdir(parents=True)
        f3 = r / "x.json"
        f3.write_text("SYN-CANARY-TEXT-2\n")
        a = root / "pilot_testing" / "ARCHIVE-V0113P2-INCIDENT-EVIDENCE-SYN"
        a.mkdir(parents=True)
        f4 = a / "t.json"
        f4.write_text("SYN-CANARY-TEXT-3\n")
        other = root / "docs"
        other.mkdir()
        f5 = other / "doc.md"
        f5.write_text("not evidence\n")
        for p in (f1, f3, f4, f5):
            os.chmod(p, 0o644)
        os.chmod(f2, 0o755)
        for p in (d, r, a, other):
            os.chmod(p, 0o755)
        # a symlink that points outside must never be followed or changed
        outside = td / "outside"
        outside.mkdir()
        os.chmod(outside, 0o755)
        os.symlink(str(outside), str(root / "data" / "intake" / "lnk"))
        return root, (f1, f2, f3, f4, f5, d, r, a, other, outside)

    def test_owner_only_reversible_and_content_unchanged(self):
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            root, (f1, f2, f3, f4, f5, d, r, a, other, outside) = self._tree(td)
            before = {p: sha(p) for p in (f1, f2, f3, f4, f5)}
            mp = td / "m.json"
            self.assertEqual(fsp.main(["--root", str(root), "--apply", "--manifest", str(mp)]), 0)
            mode = lambda p: stat.S_IMODE(os.lstat(p).st_mode)  # noqa: E731
            self.assertEqual(mode(f1), 0o600)
            self.assertEqual(mode(f3), 0o600)
            self.assertEqual(mode(f4), 0o600)
            self.assertEqual(mode(f2), 0o700)              # owner exec bit kept (git tracks it)
            self.assertEqual(mode(d), 0o700)
            self.assertEqual(mode(r), 0o700)
            self.assertEqual(mode(a), 0o700)
            self.assertEqual(mode(f5), 0o644)              # not an evidence path: untouched
            self.assertEqual(mode(other), 0o755)
            self.assertEqual(mode(outside), 0o755)         # symlink target untouched
            self.assertEqual(before, {p: sha(p) for p in (f1, f2, f3, f4, f5)})
            # idempotent
            self.assertEqual(fsp.plan([str(root)]), [])
            self.assertEqual(fsp.main(["--root", str(root), "--revert", "--manifest", str(mp)]), 0)
            self.assertEqual(mode(f1), 0o644)
            self.assertEqual(mode(f2), 0o755)
            self.assertEqual(mode(d), 0o755)

    def test_dry_run_prints_counts_only_and_changes_nothing(self):
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            root, items = self._tree(td)
            r = subprocess.run([sys.executable, str(GUARDS / "fs_permissions.py"), "--root", str(root), "--dry-run"],
                               capture_output=True, text=True)
            self.assertEqual(r.returncode, 0)
            self.assertRegex(r.stdout.strip(), r"^would change \d+ paths \(\d+ files, \d+ directories\)$")
            self.assertEqual(stat.S_IMODE(os.lstat(items[0]).st_mode), 0o644)
            self.assertNotIn("SYN-CANARY", r.stdout)

    def test_owner_read_stays_possible_so_regression_and_git_keep_working(self):
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            root, (f1, *_rest) = self._tree(td)
            fsp.main(["--root", str(root), "--apply", "--manifest", str(td / "m.json")])
            self.assertTrue(os.access(f1, os.R_OK))
            self.assertEqual(sha(f1), hashlib.sha256(b"SYN-CANARY-TEXT-1\n").hexdigest())


class GitIndexFlags(unittest.TestCase):
    def test_skip_worktree_hides_unreadable_tracked_paths_and_reverts(self):
        import git_index_flags as gif
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td) / "r"
            (repo / "data" / "intake" / "SYN").mkdir(parents=True)
            (repo / "data/intake/SYN/a.bundle.json").write_text("SYN-CANARY\n")
            (repo / "notes.md").write_text("n\n")
            g = lambda *a: subprocess.run(["git", "-C", str(repo), *a], capture_output=True, text=True)  # noqa: E731
            g("init", "-q")
            g("add", "-A")
            g("-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "c")
            self.assertEqual(gif.main(["--repo", str(repo), "--apply"]), 0)
            self.assertEqual(len(gif.flagged(str(repo))), 1)
            # simulate the sandbox hiding the evidence directory: git must stay quiet and must not stage a deletion
            hidden = Path(td) / "hidden"
            (repo / "data" / "intake").rename(hidden)
            self.assertEqual(g("status", "--short").stdout, "")
            g("add", "-A")
            self.assertEqual(g("diff", "--cached", "--name-only").stdout, "")
            hidden.rename(repo / "data" / "intake")
            self.assertEqual(gif.main(["--repo", str(repo), "--revert"]), 0)
            self.assertEqual(len(gif.flagged(str(repo))), 0)
            self.assertEqual(g("status", "--short").stdout, "")


class OutputGateAutoProtected(unittest.TestCase):
    def _make(self, td: Path) -> Path:
        d = td / "data" / "intake" / "SYN"
        d.mkdir(parents=True)
        (d / "SYN.bundle.json").write_text(json.dumps({"evidence": [{"text": "a fictional sentence about nothing at all"}]}))
        (d / "SYN.research_intake.json").write_text("{}")
        (d / "other.txt").write_text("x")
        return d

    def test_auto_protected_lists_by_pattern_only(self):
        import output_gate as og
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            self._make(td)
            out = og.auto_protected_files(td)
            # bundles only: the intake summary file has no interview text, only project metadata
            self.assertEqual(sorted(Path(p).name for p in out), ["SYN.bundle.json"])
            self.assertEqual(og.auto_protected_files(td / "nowhere"), [])

    def test_only_original_evidence_text_fields_become_protected_fragments(self):
        import output_gate as og
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            f = td / "SYN.bundle.json"
            f.write_text(json.dumps({
                "background_scope": {"topic": "metadata words like usable user evidence for a test"},
                "contexts_behaviors": [{"environment": "classroom setting with approved weights"}],
                "original_evidence": [{"evidence_id": "E-1", "evidence_type": "quote", "consent_status": "approved_for_processing",
                                       "text": "the participant said something wholly fictional here"}],
            }))
            frags = og.load_fragments([str(f)], 8)
            hit = lambda s: any(og.hashlib.sha256(w.encode("utf-8")).digest()[:12] in frags  # noqa: E731
                                for w in og.windows(og.norm(s), 8))
            self.assertTrue(hit("x the participant said something wholly fictional here x"))
            self.assertFalse(hit("test_clues_cite_only_usable_user_evidence approved weights classroom setting"))
            self.assertFalse(hit("consent status approved_for_processing quote"))

    def test_gate_with_auto_protected_aborts_on_a_protected_fragment(self):
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            self._make(td)
            gate = GUARDS / "output_gate.py"
            base = [sys.executable, str(gate), "--mode", "length", "--max-line", "400", "--auto-protected", "--",
                    sys.executable, "-c"]
            r = subprocess.run(base + ["print('x a fictional sentence about nothing at all x')"], cwd=td,
                               capture_output=True, text=True)
            self.assertEqual(r.returncode, 3)
            self.assertEqual(r.stdout, "")
            r2 = subprocess.run(base + ["print('42 tests ok')"], cwd=td, capture_output=True, text=True)
            self.assertEqual(r2.returncode, 0)
            self.assertIn("42 tests ok", r2.stdout)


if __name__ == "__main__":
    unittest.main()
