"""The documented commands work from a clean process."""
import json
import os
import subprocess
import sys
import unittest
from pathlib import Path

from smpf_mas.util import ROOT

from tests.helpers import TmpCase


def cli(*args, inside_claude_code=False):
    """Runs the CLI as a person's terminal would (no CLAUDECODE marker) unless
    inside_claude_code is set."""
    env = {k: v for k, v in os.environ.items() if k != "CLAUDECODE"}
    if inside_claude_code:
        env["CLAUDECODE"] = "1"
    p = subprocess.run([sys.executable, "-m", "smpf_mas", *args], cwd=ROOT, capture_output=True,
                       text=True, encoding="utf-8", env=env)
    return p.returncode, p.stdout, p.stderr


class TestCLI(TmpCase):
    def test_validate_spec(self):
        code, out, err = cli("validate-spec")
        self.assertEqual(code, 0, err)
        self.assertTrue(json.loads(out)["scoring_sha256_ok"])

    def test_demo_and_review_cycle(self):
        code, out, err = cli("demo-synthetic", "--runs-dir", str(self.runs))
        self.assertEqual(code, 0, err)
        res = json.loads(out)
        for case_id, r in res.items():
            self.assertTrue(r["matches_golden"], case_id)
            self.assertEqual(r["phase"], "G4")  # waits for the design team
            self.assertIsNone(r["final_method"])
        run_dir = res["SYN_A_SLEEP"]["run_dir"]
        code, out, _ = cli("review", run_dir)
        req = json.loads(out)[0]
        self.assertEqual(req["kind"], "method_selection")
        payload = self.tmp / "decision.json"
        dec = {"method_decision": {
            "decision_id": "SYN-CLI-1", "decision_version": "1", "method": "weighted_additive_step13",
            "approved_by_role": "synthetic_test_reviewer", "approved_by": "cli-test", "design_goal": "test",
            "reason": "test", "method_version": "0.7",
            "soc_weights": {"comprehensibility": 0.3, "manageability": 0.3, "meaningfulness": 0.4},
            "integration_weights": {"alpha": 0.5, "beta": 0.5}, "decided_at": "test", "preregistered": False,
            "synthetic_test_only": True}}
        payload.write_text(json.dumps(dec), encoding="utf-8")
        args = ("decide", run_dir, "--request", req["request_id"], "--decision", "provide_input",
                "--reviewer-id", "cli", "--reviewer-role", "synthetic_test_reviewer",
                "--rationale", "cli test", "--payload", str(payload))
        # inside Claude Code a plain terminal decision is refused, nothing is recorded
        code, _, err = cli(*args, inside_claude_code=True)
        self.assertNotEqual(code, 0)
        self.assertIn("needs --instruction-text", err)
        code, _, err = cli(*args, "--channel", "cli", inside_claude_code=True)
        self.assertNotEqual(code, 0)
        self.assertIn("inside Claude Code", err)
        code, out, _ = cli("review", run_dir)
        self.assertEqual(json.loads(out)[0]["request_id"], req["request_id"])  # still open
        code, out, err = cli("decide", run_dir, "--request", req["request_id"], "--decision", "provide_input",
                             "--reviewer-id", "cli", "--reviewer-role", "synthetic_test_reviewer",
                             "--rationale", "cli test", "--payload", str(payload))
        self.assertEqual(code, 0, err)
        s = json.loads(out)
        self.assertEqual((s["status"], s["final_method"]), ("completed", "weighted_additive_step13"))
        log = [json.loads(x) for x in (Path(run_dir) / "execution_log.jsonl").read_text(encoding="utf-8").splitlines()]
        last = [e for e in log if e["event_type"] == "human_decision"][-1]
        self.assertEqual(last["details"]["provenance"]["recorded_by"], "human_via_terminal")
        code, out, _ = cli("verify-log", run_dir)
        self.assertEqual(code, 0)
        code, out, _ = cli("trace", run_dir, "DR02")
        self.assertEqual(json.loads(out)["scores_and_ranks"]["weighted_additive_rank"], 1)

    def test_baseline_run(self):
        code, out, err = cli("run", "--case", "07_Pilot_Cases/synthetic_02", "--condition", "A",
                             "--config", "configs/synthetic_engineering_test.json", "--runs-dir", str(self.runs))
        self.assertEqual(code, 0, err)
        self.assertEqual(json.loads(out)["status"], "completed")


if __name__ == "__main__":
    unittest.main()
