"""Every CLI command that writes a run holds the per-run lock (engine 0.4.5).

`decide`, `retry-semantic-qc` and `reissue-request` write human/requests and the
workflow state and then advance; like `advance`, `export` and the local UI they must
refuse to run while another process holds the run. A refused command writes nothing."""
import functools
from unittest import mock

from smpf_mas import cli, runlock
from smpf_mas.reviewer import review_until_blocked

from tests.helpers import SYN, TmpCase


class TestWriteCommandsTakeTheRunLock(TmpCase):
    def _blocked_run(self):
        case, run = self.mas(SYN[0])
        review_until_blocked(run, case)
        req = run.requests()[0]
        run.close()
        return case, run, req

    def test_decide_retry_and_reissue_refuse_while_the_run_is_busy(self):
        case, run, req = self._blocked_run()
        rd = str(run.run_dir)
        commands = [
            ["decide", rd, "--request", req["request_id"], "--decision", "pause", "--reviewer-id", "t1",
             "--reviewer-role", "synthetic_test_reviewer", "--rationale", "lock test", "--channel", "claude_code_transcription", "--instruction-text", "synthetic lock test"],
            ["retry-semantic-qc", rd, "--request", req["request_id"], "--reason", "lock test"],
            ["reissue-request", rd, "--request", req["request_id"], "--reason", "lock test"],
        ]
        before = (run.run_dir / "memory.sqlite").read_bytes(), (run.run_dir / "execution_log.jsonl").read_bytes()
        quick = functools.partial(runlock.run_lock, timeout=0.3)
        with mock.patch.object(cli, "run_lock", quick), runlock.run_lock(run.run_dir):
            for argv in commands:
                with self.subTest(command=argv[0]), self.assertRaises(runlock.RunBusy):
                    cli.main(argv)
        self.assertEqual(((run.run_dir / "memory.sqlite").read_bytes(), (run.run_dir / "execution_log.jsonl").read_bytes()),
                         before)
        self.assertFalse((run.run_dir / ".lock").exists())

    def test_decide_still_works_and_releases_the_lock(self):
        case, run, req = self._blocked_run()
        self.assertEqual(cli.main(["decide", str(run.run_dir), "--request", req["request_id"], "--decision", "pause",
                                   "--reviewer-id", "t1", "--reviewer-role", "synthetic_test_reviewer",
                                   "--rationale", "lock test", "--channel", "claude_code_transcription", "--instruction-text", "synthetic lock test", "--no-advance"]), 0)
        self.assertFalse((run.run_dir / ".lock").exists())
