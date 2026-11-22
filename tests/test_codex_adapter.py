"""Codex adapter: AGENTS.md exists, role prompts come from .claude/agents (no copies),
protected paths come from .claude/settings.json, and the change detector works."""
import importlib.util
import unittest

from smpf_mas.agents.backends import SUBAGENTS
from smpf_mas.util import ROOT

_spec = importlib.util.spec_from_file_location("codex_dispatch", ROOT / "tools" / "codex_dispatch.py")
cd = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(cd)


class CodexAdapterTests(unittest.TestCase):
    def test_agents_md_points_to_claude_md(self):
        text = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
        self.assertIn("CLAUDE.md", text)
        self.assertIn("DECISION_REGISTER.md", text)

    def test_every_dispatchable_subagent_has_a_prompt_without_front_matter(self):
        for name in set(SUBAGENTS.values()):
            body = cd.agent_prompt(name)
            self.assertTrue(body, name)
            self.assertFalse(body.startswith("---"), name)

    def test_prompt_names_packet_and_output_rule(self):
        p = cd.build_prompt({"subagent": "smpf-need-structurer", "packet_path": "/x/task.json"})
        self.assertIn("Task packet: /x/task.json", p)
        self.assertIn("output_path", p)

    def test_protected_paths_follow_settings(self):
        paths = cd.protected_paths()
        for must in ("DECISION_REGISTER.md", "CLAUDE.md", "02_SMPF_Method_Rules", "data/restricted"):
            self.assertIn(must, paths)

    def test_changed_detects_edit_add_delete(self):
        self.assertEqual(cd.changed({"a": "1", "b": "2"}, {"a": "1", "b": "3", "c": "4"}), ["b", "c"])
        self.assertEqual(cd.changed({"a": "1"}, {}), ["a"])
        self.assertEqual(cd.changed({"a": "1"}, {"a": "1"}), [])


if __name__ == "__main__":
    unittest.main()
