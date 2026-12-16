"""Engine 0.20.0, R3 B8 (RD-R3-SHEET-20261130 D1-1 B8; §7-B2): documentation sync without changing LEGACY runs.

- v0.10 pins: the package files the engine reads at run time (role specs, method SOPs, method rules, the stage-4
  schema, the LEGACY blind-review template) are pinned; earlier rule sets read the pins, R3 runs read the live package,
  so applying the v0.11 / R3 manual changes R3 behaviour only.
- A / B1 consistency (hash): the shared tasks get byte-identical rules and prompts apart from the B1 role split.
- the person-run apply script: manifest check, three-way safety check, refusal on any conflict.
- wording: no B2 default and no design-team method choice for R3 in the agents, skills and AGENTS.md.
"""
import hashlib
import io
import json
import shutil
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from smpf_mas import handoff, schema, util
from smpf_mas.agents.roles import role_spec_text
from smpf_mas.util import ROOT, read_json

from tests.helpers import SYN, TmpCase
from tests.test_r3_b3 import r3cfg


def sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


CLAUDE_MD_8DEAC22_SHA = "d8e866afda125824992e9a40ad25efacd90cf3eefa40034b82ec4b8938004e72"


class Pins(unittest.TestCase):
    def test_pins_are_intact_and_cover_every_runtime_read_the_manual_revises(self):
        pins = read_json(util.PKG / "spec_pins" / "PINS.json")
        self.assertEqual(pins["pin_set"], "v0.10")
        for rel, h in pins["files"].items():
            self.assertEqual(sha((util.SPEC_PIN_DIR / rel).read_bytes()), h, rel)
        for rel in ("02_SMPF_Method_Rules/method_rules_v07.json", "02_SMPF_Method_Rules/01_雙層需求分類SOP.md",
                    "02_SMPF_Method_Rules/02_QFD需求轉譯SOP.md", "02_SMPF_Method_Rules/03_SOC心理支持評估SOP.md",
                    "04_Agent_Roles_and_Permissions/need_structurer.md",
                    "06_Data_Schemas_and_Evidence/schemas/prioritization_output.schema.json"):
            self.assertIn(rel, pins["files"])

    def live_root(self, tmp: Path, marker: str) -> Path:
        """A package update simulated in a temporary root: every pinned file revised (marker appended)."""
        for rel in read_json(util.PKG / "spec_pins" / "PINS.json")["files"]:
            dst = tmp / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            src = util.SPEC_PIN_DIR / rel
            if rel.endswith(".json"):
                d = read_json(src)
                d["_b8_marker"] = marker
                dst.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
            else:
                dst.write_text(src.read_text(encoding="utf-8") + f"\n{marker}\n", encoding="utf-8")
        return tmp

    def test_a_package_update_reaches_r3_runs_only(self):
        from smpf_mas.agents.backends import compose_prompt
        with tempfile.TemporaryDirectory() as t, mock.patch.object(util, "ROOT", self.live_root(Path(t), "V011")):
            rel = "04_Agent_Roles_and_Permissions/need_structurer.md"
            self.assertEqual(util.spec_file(rel, False), util.SPEC_PIN_DIR / rel)
            self.assertEqual(util.spec_file(rel, True), Path(t) / rel)
            self.assertIn("V011", role_spec_text("need_structurer", True))
            self.assertNotIn("V011", role_spec_text("need_structurer", False))
            r3, _ = compose_prompt("need_structurer", "structure_needs", "v0.10.8+R-v0.10.10+R3")
            legacy, _ = compose_prompt("need_structurer", "structure_needs", "v0.10.8+R-v0.10.10")
            self.assertEqual(r3.count("V011"), 2)  # the role spec and the method SOP
            self.assertNotIn("V011", legacy)

    def test_method_rules_stored_per_rule_revision(self):
        from smpf_mas.baseline import BaselineRun
        from smpf_mas.agents.backends import ClaudeCodeTaskBackend
        from smpf_mas.cases import load_case
        tc = TmpCase()
        tc.setUp()
        try:
            def unrated(files):
                for n in files["structured_needs.json"]:
                    n["importance"] = None
            folder = tc.variant(SYN[0], "syn_b8", unrated)
            with tempfile.TemporaryDirectory() as t, mock.patch.object(util, "ROOT", self.live_root(Path(t), "V011")):
                r3 = BaselineRun.create(load_case(folder), ClaudeCodeTaskBackend(), r3cfg(), tc.runs)
                legacy = BaselineRun.create(load_case(SYN[0]), ClaudeCodeTaskBackend(),
                                            read_json(ROOT / "configs" / "synthetic_engineering_test.json"), tc.runs)
                got = {name: run.ctx.memory.view("human").get("rules/method_rules").get("_b8_marker")
                       for name, run in (("r3", r3), ("legacy", legacy))}
                for run in (r3, legacy):
                    run.ctx.memory.close()
            self.assertEqual(got, {"r3": "V011", "legacy": None})
        finally:
            tc.tearDown()

    def test_stage4_schema_per_rule_revision(self):
        r3_schema = read_json(util.SPEC_PIN_DIR / "06_Data_Schemas_and_Evidence/schemas/prioritization_output.schema.json")
        r3_schema["properties"]["final_method"]["enum"] = [None, "multiplicative_step12"]  # as in the v0.11 package
        payload = {"case_id": "C", "formula_version": "0.7", "final_method": "weighted_additive_step13",
                   "integration_weights": {"alpha": 0.5, "beta": 0.5}, "requirements": [], "system_status": "x",
                   "method_selection_decision": None}
        with tempfile.TemporaryDirectory() as t:
            p = Path(t) / "prioritization_output.schema.json"
            p.write_text(json.dumps(r3_schema), encoding="utf-8")
            schema._load_cached.cache_clear()
            try:
                with mock.patch.dict(schema.SPEC_SCHEMAS, {"prioritization_output": p}):
                    legacy = handoff.validate("stage4/prioritization", payload)
                    r3 = handoff.validate("stage4/prioritization", payload, r3=True)
            finally:
                schema._load_cached.cache_clear()
        self.assertEqual([e for e in legacy if "final_method" in e], [])  # an earlier rule set may end with P
        self.assertTrue([e for e in r3 if "final_method" in e])           # R3: M is the only final method

    def test_blind_review_template_is_the_pinned_legacy_copy(self):
        from smpf_mas.evaluation import blind
        self.assertEqual(blind.TEMPLATE_PATH, util.SPEC_PIN_DIR / "08_Evaluation_Protocol" /
                         "expert_blind_review_record_template.json")
        self.assertTrue(blind.TEMPLATE_PATH.is_file())


class ABConsistency(unittest.TestCase):
    def test_shared_rules_and_prompts_are_identical_for_a_and_b1(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("r3_ab", ROOT / "tools" / "r3_ab_consistency.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        t = mod.table()
        self.assertTrue(t["consistent"], json.dumps(t, ensure_ascii=False)[:2000])
        self.assertEqual([r["task"] for r in t["prompts"]][:3], ["context_analysis", "structure_needs", "translate_qfd"])


def _load_apply():
    import importlib.util
    spec = importlib.util.spec_from_file_location("apply_v011", ROOT / "tools" / "apply_v011_manual.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class ApplyScript(unittest.TestCase):
    """The person-run script on a synthetic package and a synthetic repository (never the real one)."""

    def make(self, tmp: Path):
        manual, repo = tmp / "manual", tmp / "repo"
        base = {"02_SMPF_Method_Rules/01_SOP.md": b"v010 sop", "08_Evaluation_Protocol/old.md": b"old",
                "README.md": b"v010 readme"}
        new = {"02_SMPF_Method_Rules/01_SOP.md": b"v011 sop", "02_SMPF_Method_Rules/00_R3.md": b"r3 rules",
               "README.md": b"v011 readme", "CLAUDE.md": b"manual claude",
               "歷史封存_不可作現行指令/CHANGELOG_v09.md": b"cl9",
               "歷史封存_不可作現行指令/CHANGELOG_v010.md": b"cl10"}
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            for rel, b in base.items():
                z.writestr(rel, b)
        new["歷史封存_不可作現行指令/v0.10_原版被修訂文件.zip"] = buf.getvalue()
        for rel, b in new.items():
            (manual / rel).parent.mkdir(parents=True, exist_ok=True)
            (manual / rel).write_bytes(b)
        (manual / "MANIFEST_R3_SHA256.json").write_text(json.dumps(
            {"status": "DOCUMENT_PACKAGE_NOT_FROZEN", "files": {r: sha(b) for r, b in new.items()}}), encoding="utf-8")
        for rel, b in {**base, "CHANGELOG_v09.md": b"cl9", "CHANGELOG_v010.md": b"cl10"}.items():
            (repo / rel).parent.mkdir(parents=True, exist_ok=True)
            (repo / rel).write_bytes(b)
        shutil.copytree(util.PKG / "spec_pins", repo / "smpf_mas" / "spec_pins")
        return manual, repo

    def run_tool(self, *argv):
        import contextlib
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = _load_apply().main([str(a) for a in argv])
        return code, json.loads(out.getvalue())

    def test_plan_apply_and_refusals(self):
        with tempfile.TemporaryDirectory() as t:
            manual, repo = self.make(Path(t))
            code, rep = self.run_tool("--manual-dir", manual, "--target", repo, "--dry-run")
            self.assertEqual(code, 0)
            self.assertTrue({"02_SMPF_Method_Rules/00_R3.md", "02_SMPF_Method_Rules/01_SOP.md", "README.md",
                             "MANIFEST_R3_SHA256.json"} <= set(rep["copy"]))
            self.assertNotIn("CLAUDE.md", rep["copy"])
            self.assertEqual(rep["remove"], ["08_Evaluation_Protocol/old.md", "CHANGELOG_v010.md", "CHANGELOG_v09.md"])
            self.assertEqual((repo / "README.md").read_bytes(), b"v010 readme")  # dry run wrote nothing
            # a local edit after v0.10 is never overwritten: the whole run is refused
            (repo / "README.md").write_bytes(b"local edit")
            code, rep = self.run_tool("--manual-dir", manual, "--target", repo)
            self.assertEqual((code, rep["conflicts"]), (2, ["README.md"]))
            self.assertFalse((repo / "02_SMPF_Method_Rules/00_R3.md").exists())
            (repo / "README.md").write_bytes(b"v010 readme")
            # CLAUDE.md only from the proposal, and only over the version it was written against
            (repo / "CLAUDE.md").write_bytes(b"some other claude")
            code, rep = self.run_tool("--manual-dir", manual, "--target", repo, "--claude-md")
            self.assertEqual(code, 2)
            self.assertIn("CLAUDE.md", rep["conflicts"][0])
            code, rep = self.run_tool("--manual-dir", manual, "--target", repo)
            self.assertEqual((code, rep["result"], rep["claude_md"]), (0, "APPLIED", "untouched"))
            self.assertEqual((repo / "02_SMPF_Method_Rules/01_SOP.md").read_bytes(), b"v011 sop")
            self.assertFalse((repo / "CHANGELOG_v09.md").exists())
            self.assertEqual((repo / "CLAUDE.md").read_bytes(), b"some other claude")  # never the package's CLAUDE.md
            # a package that does not match its own manifest is refused before anything else
            (manual / "README.md").write_bytes(b"tampered")
            with self.assertRaises(SystemExit):
                self.run_tool("--manual-dir", manual, "--target", repo, "--dry-run")

    def test_proposed_claude_md_keeps_the_standing_rules(self):
        md = (ROOT / "docs" / "r3_b8_proposed" / "CLAUDE.md").read_text(encoding="utf-8")
        self.assertTrue(md.startswith("# Claude Code developer instructions — v0.11 / R3 (NOT FROZEN)"))
        for keep in ("不得上傳可識別個人或未獲允許的訪談資料至外部 API。", "不得自行更動 QFD Min–Max",
                     "不得把「未評估」當 0", "不得添加無 Evidence ID 支持的需求", "協調治理代理不得改領域資料",
                     "SIMULATED_USER_CONSENSUS", "`safety-review`", "同一時間只能有一個工作階段驅動同一個 pilot"):
            self.assertIn(keep, md)
        for gone in ("由設計團隊選擇最終方法", "補充性記憶查詢消融", "正式四案"):
            self.assertNotIn(gone, md)
        cur = (ROOT / "CLAUDE.md").read_bytes()
        # The states CLAUDE.md legitimately had, in order (history kept; engine 0.39.1 pin repair, researcher instruction
        # of 2026-12-16): the version the proposal replaces, the proposal as applied (02da3f8), and the researcher's
        # later manual alignment to engine 0.37.0 (8deac22), which changed only the first heading line.
        states = {_load_apply().EXPECTED_CLAUDE_SHA: "before the B8 apply (v0.10 + 2026-11-24 development section)",
                  sha(md.encode("utf-8")): "B8 proposal as applied (02da3f8)",
                  CLAUDE_MD_8DEAC22_SHA: "manuals aligned to engine 0.37.0 (8deac22): first heading line only"}
        self.assertIn(sha(cur), states, "CLAUDE.md is in none of its recorded states: record the new state with its commit")
        if sha(cur) == CLAUDE_MD_8DEAC22_SHA:  # the later state must differ from the proposal in the first line only
            self.assertEqual(cur.decode("utf-8").splitlines()[1:], md.splitlines()[1:])
            self.assertIn("R3 rule set frozen 2026-12-09", cur.decode("utf-8").splitlines()[0])


class Wording(unittest.TestCase):
    def test_no_b2_default_and_no_design_team_choice_under_r3(self):
        pilot = (ROOT / ".claude/skills/smpf-pilot/SKILL.md").read_text(encoding="utf-8")
        self.assertNotIn("--variants A,B1,B2", pilot)
        self.assertIn("--variants A,B1", pilot)
        self.assertNotIn("B2|A]", (ROOT / ".claude/skills/smpf-run/SKILL.md").read_text(encoding="utf-8"))
        self.assertNotIn("A / B1 / B2 comparison", (ROOT / ".claude/skills/smpf-experiment/SKILL.md").read_text(
            encoding="utf-8"))
        prio = (ROOT / ".claude/agents/smpf-prioritizer.md").read_text(encoding="utf-8")
        self.assertIn("pre-registered ranking policy", prio)
        self.assertIn("預登錄", (ROOT / "AGENTS.md").read_text(encoding="utf-8"))
        for a in ("smpf-need-structurer", "smpf-soc-evaluator"):
            self.assertIn("Rule revision R3", (ROOT / ".claude/agents" / f"{a}.md").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
