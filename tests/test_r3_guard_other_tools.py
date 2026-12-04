"""G-4: tools outside the current hook matcher (NotebookEdit, WebFetch file://, Skill, Agent, TaskOutput-like prose).

SYNTHETIC canary paths only. This tests the decision function `decide()` (the generic string-value fallback); it does
not and cannot test whether the harness actually routes those tools through the hook. That depends on the hook matcher
in .claude/settings.local.json, which is a settings change needing researcher approval (docs gap G-4).
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_r3_preventive_controls import GuardBase  # noqa: E402


class OtherTools(GuardBase):
    def test_notebook_edit(self):
        self.blocked("NotebookEdit", notebook_path=self.repo + "/data/intake/SYN_CANARY/SYN_CANARY.bundle.json",
                     new_source="x")
        self.blocked("NotebookEdit", notebook_path="data/intake/SYN_CANARY/SYN_CANARY.bundle.json", new_source="x")
        self.allowed("NotebookEdit", notebook_path=self.repo + "/docs/readme.ipynb", new_source="print(1)")

    def test_webfetch_file_url(self):
        self.blocked("WebFetch", url="file://" + self.b, prompt="summarise")
        self.blocked("WebFetch", url="file://localhost" + self.b, prompt="summarise")
        self.blocked("WebFetch", url="file://" + self.base + "/guard_canary/CANARY.txt", prompt="x")
        self.allowed("WebFetch", url="https://example.com/page", prompt="summarise")
        self.allowed("WebFetch", url="file://" + self.repo + "/docs/readme.md", prompt="summarise")

    def test_skill_args(self):
        self.blocked("Skill", skill="smpf-status", args=self.b)
        self.blocked("Skill", skill="smpf-status", args="--file " + self.repo + "/data/intake/SYN_CANARY/SYN_CANARY.bundle.json")
        self.allowed("Skill", skill="smpf-status", args="RUN-0001")

    def test_agent_prompt_paths(self):
        self.blocked("Agent", description="read it", subagent_type="general-purpose",
                     prompt="Please open " + self.b + " and summarise")
        self.blocked("Agent", description="read it", subagent_type="general-purpose",
                     prompt="cat data/intake/SYN_CANARY/SYN_CANARY.bundle.json")
        self.allowed("Agent", description="docs", subagent_type="general-purpose",
                     prompt="Summarise " + self.repo + "/docs/readme.md")

    def test_prose_token_without_slash_is_not_caught(self):
        """Known limit, recorded on purpose: a bare token with no '/' (e.g. a file name only) is not matched by the
        generic fallback. The sandbox denyRead is the real boundary for that case."""
        r = self.d("Agent", description="x", subagent_type="general-purpose",
                   prompt="open the file SYN_CANARY.bundle.json in the intake folder")
        self.assertIsNone(r)


class MatcherMigration(unittest.TestCase):
    def test_matcher_covers_the_four_tools_and_legacy_is_migrated_not_duplicated(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location(
            "ig", Path(__file__).resolve().parents[1] / "tools" / "guards" / "install_guard_settings.py")
        ig = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(ig)
        for t in ("Read", "Grep", "Glob", "Bash", "NotebookEdit", "WebFetch", "Skill", "Agent"):
            self.assertIn(t, ig.MATCHER.split("|"))
        self.assertIn("mcp__.*", ig.MATCHER.split("|"))
        legacy = {"hooks": {"PreToolUse": [{"matcher": ig.LEGACY_MATCHERS[0], "hooks": [
            {"type": "command", "command": "/usr/bin/python3 /x/evidence_read_guard.py"}]}]}}
        once = ig.merge(legacy, "/x/evidence_read_guard.py")
        twice = ig.merge(once, "/x/evidence_read_guard.py")
        self.assertEqual(once, twice)
        blocks = once["hooks"]["PreToolUse"]
        self.assertEqual(len(blocks), 1)
        self.assertEqual(blocks[0]["matcher"], ig.MATCHER)
        self.assertEqual(len(blocks[0]["hooks"]), 1)


if __name__ == "__main__":
    unittest.main()
