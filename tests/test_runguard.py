"""Sandbox and run-ownership protection (engine 0.4.7, RD-RG-20261110).

All runs live in temporary directories; no test touches a real run."""
import hashlib
import json
import os
import shutil
from pathlib import Path
from unittest import mock

from smpf_mas import cli, runguard, runlock
from smpf_mas.agents.backends import ClaudeCodeTaskBackend
from smpf_mas.reviewer import review_until_blocked
from smpf_mas.workflow import MASRun

from tests.helpers import SYN, TmpCase

A = "aaaaaaaa-0000-0000-0000-000000000001"
B = "bbbbbbbb-0000-0000-0000-000000000002"


def claude_env(session_id):
    return mock.patch.dict(os.environ, {"CLAUDECODE": "1", "CLAUDE_CODE_SESSION_ID": session_id})


def own_terminal():
    env = {k: v for k, v in os.environ.items() if k not in ("CLAUDECODE", "CLAUDE_CODE_SESSION_ID")}
    return mock.patch.dict(os.environ, env, clear=True)


def tree_digest(root: Path) -> dict:
    if not root.exists():
        return {}
    return {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(root.rglob("*")) if p.is_file()}


class TestSandboxBinding(TmpCase):
    def _fresh_run(self):
        case, run = self.mas(SYN[0], backend=ClaudeCodeTaskBackend())
        rd = Path(run.run_dir)
        run.close()
        return case, rd

    def _copy(self, rd: Path) -> Path:
        dst = self.tmp / "sandbox" / "copy_of_run"
        shutil.copytree(rd, dst)
        return dst

    def test_live_run_binding_is_unchanged(self):
        _, rd = self._fresh_run()
        info = json.loads((rd / "run.json").read_text(encoding="utf-8"))
        b = runguard.tasks_dir_binding(rd, info)
        self.assertEqual(b["action"], "unchanged")
        run = MASRun.open(rd)
        try:
            self.assertEqual(Path(run.ctx.backend.dir), Path(info["backend"]["tasks_dir"]))
        finally:
            run.close()

    def test_advancing_a_copy_writes_packets_only_into_the_copy(self):
        _, rd = self._fresh_run()
        original = {"tasks": tree_digest(rd / "agent_tasks"), "memory": (rd / "memory.sqlite").read_bytes(),
                    "log": (rd / "execution_log.jsonl").read_bytes(), "run_json": (rd / "run.json").read_bytes()}
        cp = self._copy(rd)
        info = json.loads((cp / "run.json").read_text(encoding="utf-8"))
        self.assertEqual(runguard.tasks_dir_binding(cp, info)["action"], "rebound")
        run = MASRun.open(cp)
        try:
            self.assertEqual(Path(run.ctx.backend.dir), cp / "agent_tasks")
            run.advance()  # the first stage needs a subagent: a packet is written
        finally:
            run.close()
        self.assertTrue(any((cp / "agent_tasks").rglob("task.json")), "the copy got its packet")
        self.assertEqual(tree_digest(rd / "agent_tasks"), original["tasks"], "the original's packet folder is untouched")
        self.assertEqual((rd / "memory.sqlite").read_bytes(), original["memory"])
        self.assertEqual((rd / "execution_log.jsonl").read_bytes(), original["log"])
        self.assertEqual((cp / "run.json").read_bytes(), original["run_json"], "run.json is never rewritten")

    def test_external_tasks_dir_is_refused(self):
        _, rd = self._fresh_run()
        cp = self._copy(rd)
        info = json.loads((cp / "run.json").read_text(encoding="utf-8"))
        info["backend"]["tasks_dir"] = str(self.tmp / "someone_else" / "agent_tasks")
        (cp / "run.json").write_text(json.dumps(info), encoding="utf-8")
        with self.assertRaises(runguard.SandboxError):
            MASRun.open(cp)

    def test_windows_path_recorded_on_another_machine_rebinds_to_own_folder(self):
        _, rd = self._fresh_run()
        cp = self._copy(rd)
        info = json.loads((cp / "run.json").read_text(encoding="utf-8"))
        for parent in (info["run_id"], cp.name):  # the run's own id (sandbox) or the copy's folder name
            info["backend"]["tasks_dir"] = "C:\\Users\\someone\\SMPF MAS\\runs\\C\\B1\\" + parent + "\\agent_tasks"
            b = runguard.tasks_dir_binding(cp, info)
            self.assertEqual(b["action"], "rebound")
            self.assertEqual(Path(b["tasks_dir"]), cp / "agent_tasks")

    def test_windows_path_of_another_run_is_still_refused(self):
        _, rd = self._fresh_run()
        cp = self._copy(rd)
        info = json.loads((cp / "run.json").read_text(encoding="utf-8"))
        info["backend"]["tasks_dir"] = "C:\\Users\\someone\\runs\\C\\B1\\RUN-20000101T000000-ffffff\\agent_tasks"
        with self.assertRaises(runguard.SandboxError):
            runguard.tasks_dir_binding(cp, info)

    def test_file_backend_runs_are_not_affected(self):
        case, run = self.mas(SYN[0])
        info = json.loads((Path(run.run_dir) / "run.json").read_text(encoding="utf-8"))
        run.close()
        self.assertEqual(runguard.tasks_dir_binding(run.run_dir, info)["action"], "not_applicable")
        self.assertEqual(runguard.bound_backend_spec(run.run_dir, info), info["backend"])


class TestRunOwnership(TmpCase):
    """The opt-in run_owner.json ownership of engine 0.4.7, kept for LEGACY runs (made before engine 0.13). A run with
    the 0.13 control plane uses the mandatory lease instead (tests/test_control_plane.py); these tests therefore drop
    control.sqlite after creating the run, which is what a pre-0.13 run looks like."""

    def _blocked_run(self):
        from smpf_mas import control
        case, run = self.mas(SYN[0])
        review_until_blocked(run, case)
        req = run.requests()[0]
        rd = Path(run.run_dir)
        run.close()
        (rd / control.DB_NAME).unlink()  # a legacy run (no control plane)
        return rd, req

    def _decide_argv(self, rd, req):
        return ["decide", str(rd), "--request", req["request_id"], "--decision", "pause", "--reviewer-id", "t1",
                "--reviewer-role", "synthetic_test_reviewer", "--rationale", "ownership test", "--channel",
                "claude_code_transcription", "--instruction-text", "synthetic ownership test", "--no-advance"]

    def test_no_owner_file_means_no_check(self):
        rd, _ = self._blocked_run()
        with claude_env(B), runlock.run_lock(rd):
            pass
        self.assertEqual(runguard.ownership(rd)["owned"], False)

    def test_other_session_is_refused_before_anything_is_written(self):
        rd, req = self._blocked_run()
        with claude_env(A):
            runguard.claim(rd, "session-a")
        before = (rd / "memory.sqlite").read_bytes(), (rd / "execution_log.jsonl").read_bytes()
        with claude_env(B):
            for argv in (self._decide_argv(rd, req), ["advance", str(rd)],
                         ["retry-semantic-qc", str(rd), "--request", req["request_id"], "--reason", "x"]):
                with self.subTest(command=argv[0]), self.assertRaises(runguard.RunOwned):
                    cli.main(argv)
        self.assertEqual(((rd / "memory.sqlite").read_bytes(), (rd / "execution_log.jsonl").read_bytes()), before)
        self.assertFalse((rd / ".lock").exists(), "refused before the lock was taken")

    def test_owner_session_and_own_terminal_may_write(self):
        rd, req = self._blocked_run()
        with claude_env(A):
            runguard.claim(rd, "session-a")
            self.assertEqual(cli.main(self._decide_argv(rd, req)), 0)
        with own_terminal(), runlock.run_lock(rd):
            pass  # the person acting in their own terminal / UI

    def test_a_copy_of_an_owned_run_is_a_sandbox(self):
        rd, _ = self._blocked_run()
        with claude_env(A):
            runguard.claim(rd, "session-a")
        cp = self.tmp / "sandbox_copy"
        shutil.copytree(rd, cp)
        self.assertFalse(runguard.ownership(cp)["owned"])
        with claude_env(B), runlock.run_lock(cp):
            pass
        with claude_env(B), self.assertRaises(runguard.RunOwned):
            with runlock.run_lock(rd):
                pass

    def test_transfer_needs_reason_and_owner_or_terminal(self):
        rd, _ = self._blocked_run()
        with claude_env(A):
            runguard.claim(rd, "session-a")
        with claude_env(B), self.assertRaises(runguard.RunOwned):
            runguard.claim(rd, "session-b")  # no reason
        with claude_env(B), self.assertRaises(runguard.RunOwned):
            runguard.claim(rd, "session-b", transfer_reason="I want it")  # not the owner
        with claude_env(A), self.assertRaises(runguard.RunOwned):
            runguard.claim(rd, "session-b", session_id=B)  # owner, but no reason
        with claude_env(A):
            own = runguard.claim(rd, "session-b", session_id=B, transfer_reason="researcher reassigned the run")
        self.assertEqual(own["owner_session_id"], B)
        self.assertEqual([h["event"] for h in own["history"]], ["claim", "transfer"])
        with claude_env(A), self.assertRaises(runguard.RunOwned):
            runguard.release(rd)  # A no longer owns it
        with own_terminal():
            self.assertFalse(runguard.release(rd, "test done")["owned"])
        with claude_env(A), runlock.run_lock(rd):
            pass  # released: anyone again

    def test_cli_claim_owner_release(self):
        rd, _ = self._blocked_run()
        with claude_env(A):
            self.assertEqual(cli.main(["claim-run", str(rd), "--label", "session-a"]), 0)
            self.assertEqual(cli.main(["run-owner", str(rd)]), 0)
        with claude_env(B), self.assertRaises(SystemExit):
            cli.main(["release-run", str(rd)])
        with claude_env(A):
            self.assertEqual(cli.main(["release-run", str(rd), "--reason", "done"]), 0)
        rec = json.loads((rd / runguard.OWNER_FILE).read_text(encoding="utf-8"))
        self.assertIsNone(rec["owner_session_id"])
        self.assertEqual([h["event"] for h in rec["history"]], ["claim", "release"])

    def test_owner_file_is_not_memory_or_log(self):
        rd, _ = self._blocked_run()
        before = (rd / "memory.sqlite").read_bytes(), (rd / "execution_log.jsonl").read_bytes()
        with claude_env(A):
            runguard.claim(rd, "session-a")
        self.assertEqual(((rd / "memory.sqlite").read_bytes(), (rd / "execution_log.jsonl").read_bytes()), before)
