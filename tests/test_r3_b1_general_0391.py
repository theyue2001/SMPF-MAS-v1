"""Engine 0.39.1 (B1-GEN2 terms of an evidence contradiction; researcher instruction of 2026-12-16, DEVELOPMENT).

The change is a prompt section (prompts/rules_r3_gen2.md, packet tag `+GEN2`) and nothing else: no field, check item,
threshold, budget or agent permission is added. These tests check (a) that only a B1-GEN2 config gets the section and
every other packet is byte for byte what it was, (b) that the section carries the definitions the instruction asks for
and no case-specific content, and (c) through the real B1 gate loop (scripted agents) that a preference difference, a
surface contradiction, an agent-reading difference, an evidence-support problem and a real evidence contradiction are
each handled by their nature - and that none of this lets a major issue through. Nothing here counts the number of
human requests as a pass condition.
"""
from __future__ import annotations

import json
import re
import unittest
from pathlib import Path

from smpf_mas import csi
from smpf_mas import r3_b1_general as g
from smpf_mas.agents import backends as bk

from tests import test_r3_b1_general_0380 as t038
from tests.test_r3_b1_general_0390 import cfg1, cfg2, conflict_obj, needs_edit
from tests.test_r3_gov_v2_flows import v2edit
from tests.test_r3_v3 import V3

ROOT = Path(__file__).resolve().parents[1]
PROMPT = ROOT / "smpf_mas" / "prompts" / "rules_r3_gen2.md"
TASKS_B1 = (("context_analyst", "context_analysis"), ("need_structurer", "structure_needs"),
            ("need_structurer", "revise_needs"), ("quality_checker", "semantic_qc"))
OTHER_TASKS = (("qfd_translator", "translate_qfd"), ("qfd_translator", "revise_requirements"),
               ("soc_evaluator", "evaluate_soc"), ("single_llm", "self_check"), ("single_llm", "self_revise_needs"))


def gen2_block(text: str) -> str:
    m = re.search(r"# GEN2: terms of an evidence contradiction.*?(?=\n\n# |\Z)", text, flags=re.S)
    return m.group(0) if m else ""


class PromptScope(unittest.TestCase):
    def test_only_a_gen2_config_gets_the_tag(self):
        self.assertTrue(csi.packet_rules(cfg2()).endswith("+GEN2"))
        for c in (V3(), cfg1()):
            self.assertNotIn("GEN2", csi.packet_rules(c))
        for f in ROOT.glob("configs/*.json"):
            c = json.loads(f.read_text(encoding="utf-8"))
            # 0.40.0: B1-GEN3 includes the GEN2 prompt section (same text; the tag names the section)
            self.assertEqual("GEN2" in csi.packet_rules(c), c.get(g.CONFIG_KEY) in (g.RULE_ID_2, g.RULE_ID_3, g.RULE_ID_4, g.RULE_ID_5, g.RULE_ID_6, g.RULE_ID_7), f.name)

    def test_the_tag_adds_the_section_to_the_three_b1_agents_tasks_and_changes_nothing_else(self):
        base_rules, new_rules = csi.packet_rules(V3()), csi.packet_rules(cfg2())
        for agent, task in TASKS_B1:
            base, _ = bk.compose_prompt(agent, task, base_rules)
            new, ver = bk.compose_prompt(agent, task, new_rules)
            block = gen2_block(new)
            self.assertTrue(block, (agent, task))
            self.assertEqual(new.replace("\n\n" + block, "", 1), base, (agent, task))  # nothing but the section was added
            self.assertIn("+gen2", ver)

    def test_tasks_without_a_gen2_section_and_every_other_packet_are_byte_identical(self):
        base_rules, new_rules = csi.packet_rules(V3()), csi.packet_rules(cfg2())
        for agent, task in OTHER_TASKS:
            self.assertEqual(bk.compose_prompt(agent, task, base_rules)[0], bk.compose_prompt(agent, task, new_rules)[0])
        for agent, task in TASKS_B1 + OTHER_TASKS:  # no config without the key mentions it
            self.assertNotIn("GEN2", bk.compose_prompt(agent, task, base_rules)[0])

    def test_the_shared_text_and_the_a_driver_do_not_know_the_section(self):
        for rel in ("smpf_mas/prompts/common.md", "smpf_mas/prompts/tasks.md", "smpf_mas/baseline.py",
                    "smpf_mas/r3_a_handover.py"):
            self.assertNotIn("GEN2", (ROOT / rel).read_text(encoding="utf-8"), rel)
            self.assertNotIn("rules_r3_gen2", (ROOT / rel).read_text(encoding="utf-8"), rel)
        self.assertEqual(sorted(re.findall(r"^## (\w+)", PROMPT.read_text(encoding="utf-8"), flags=re.M)),
                         sorted(["common", "context_analysis", "structure_needs", "revise_needs", "semantic_qc"]))


class PromptContent(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.text = PROMPT.read_text(encoding="utf-8")

    def test_the_six_situations_are_told_apart(self):
        common = self.text.split("## context_analysis")[0]
        for n in range(1, 7):
            self.assertIn(f"\n{n}. ", common)
        for phrase in ("Differences between users in need, preference, attitude or behaviour", "Differences caused by different use situations, times or conditions",
                       "apparent contradiction", "Different readings of the same evidence", "Evidence that is insufficient to support", "cannot both be true at once"):
            self.assertIn(phrase, common)

    def test_a_different_direction_alone_is_not_a_contradiction_and_sides_are_kept(self):
        self.assertIn("a direction that differs is never enough for `evidence_contradiction`", self.text)
        self.assertIn("Do not merge the sides and do not pick one", self.text)
        self.assertIn("Evidence IDs of each side", self.text)
        self.assertIn("same or comparable object, matter, time and conditions", self.text)

    def test_the_unresolved_case_keeps_the_human_route(self):
        self.assertIn("keep it as `evidence_contradiction` so that a person looks at it", self.text)

    def test_a_confirmed_user_difference_does_not_clear_the_other_problems(self):
        self.assertIn("does NOT clear any other problem on the same item", self.text)
        for word in ("evidence support", "missing necessary need", "safety", "privacy", "accessibility"):
            self.assertIn(word, self.text)

    def test_the_qc_section_uses_only_existing_codes_and_blocks_a_softer_label_from_hiding_a_contradiction(self):
        qc = self.text.split("## semantic_qc")[1]
        codes = set(re.findall(r"`([A-Z_]{4,})`", qc))
        self.assertEqual(codes, {"OTHER", "EVIDENCE_DOES_NOT_SUPPORT"})
        self.assertTrue(codes <= set(bk.SEMANTIC_QC_CODES))
        self.assertIn("do not let a softer label", qc)
        self.assertIn("Add no finding that the checklist and the existing codes do not already cover", qc)

    def test_no_case_or_evidence_specific_content_and_no_new_mechanism(self):
        self.assertIsNone(re.search(r"\bE\d{2,}\b|\bUR\d|\bDR\d", self.text))
        for word in ("冷氣", "air condition", "smart", "threshold of", "new field", "new agent"):
            self.assertNotIn(word, self.text.replace("adds no field, check item, threshold", ""))
        self.assertIn("adds no field, check item, threshold, revision round or agent permission", self.text)


def kind_edit(kinds_by_call, qc_other_first=False, extra_findings=()):
    """The need agent's conflict kind per generation (a list, the last one repeats); the QC of G1 reports `OTHER` on UR07
    in its first review only when asked to."""
    state = {"gen": 0, "qc": 0}

    def inner(task, out):
        if task in ("structure_needs", "revise_needs") and isinstance(out.get("needs"), list):
            k = kinds_by_call[min(state["gen"], len(kinds_by_call) - 1)]
            state["gen"] += 1
            if k:
                ids = ("E001", "E002") if k == "evidence_contradiction" else ("E001",)
                out["conflicts"] = [conflict_obj(["UR07", "UR08"], kind=k, evidence_ids=ids,
                                                 description=f"scripted {k} between two sides")]
        if task == "semantic_qc" and out.get("gate_id") == "G1":
            state["qc"] += 1
            if qc_other_first and state["qc"] == 1:
                out["findings"].append({"subject": "UR07", "code": "OTHER", "evidence_ids": [],
                                        "message": "the conflict label does not fit the content"})
            for subject, code in extra_findings:
                out["findings"].append({"subject": subject, "code": code, "message": f"scripted {code}", "evidence_ids": []})
    return v2edit(inner)


class Handling(t038.Routing):
    """Through the real B1 gate loop (scripted agents). The inherited 0.38.0 tests are not repeated here."""
    test_without_the_key_a_general_finding_opens_a_persons_request = None
    test_with_the_key_a_persistent_general_finding_is_revised_then_carried_and_the_gate_goes_on = None
    test_an_evidence_fidelity_finding_still_opens_a_persons_request_and_the_general_one_is_not_listed = None
    test_the_evidence_finding_alone_is_the_same_with_and_without_the_key = None

    def open_codes(self, b1):
        reqs = b1.ctx.memory.view("human").get("human/requests") or {}
        return set().union(*[{i["code"] for i in r["issues"] if i["resolution"] == "open"}
                             for r in reqs.values() if r.get("gate_id") == "G1" and r.get("status") == "open"])

    def carried(self, b1):
        return [i["code"] for i in self.g1_report(b1)["issues"] if i["resolution"] == "carried_forward"]

    # --- ordinary differences are kept with their sides, not sent to a person ------------------------------
    def test_a_preference_difference_kept_as_an_other_conflict_is_recorded_not_decided(self):
        b1, st, log = self.run_b1("g391_pref", cfg2(), kind_edit(["other"]))
        self.assertNotEqual(st["status"], "awaiting_human", st)
        self.assertEqual(self.carried(b1), ["AGENT_REPORTED_CONFLICT"])
        msg = next(i for i in self.g1_report(b1)["issues"] if i["code"] == "AGENT_REPORTED_CONFLICT")["message"]
        self.assertIn("E001", msg)  # the side's evidence stays in the record
        self.assertEqual(b1.ctx.memory.view("human").get("human/decisions") or [], [])

    def test_a_reading_difference_between_agents_and_a_source_disagreement_follow_the_agent_path(self):
        for k in ("interpretation_dispute", "source_disagreement"):
            b1, st, log = self.run_b1(f"g391_{k}", cfg2(), kind_edit([k]))
            self.assertNotEqual(st["status"], "awaiting_human", (k, st))
            self.assertIn("r3_b1_general_return", self.kinds(log))
            self.assertEqual(self.carried(b1), ["AGENT_REPORTED_CONFLICT"])

    def test_a_surface_contradiction_the_agent_resolved_leaves_no_conflict_to_decide(self):
        b1, st, log = self.run_b1("g391_surface", cfg2(), kind_edit([None]))
        self.assertNotEqual(st["status"], "awaiting_human", st)
        self.assertEqual(self.carried(b1), [])
        self.assertEqual(self.g1_report(b1)["decision"], "pass")

    # --- a real contradiction and missing support still go to a person --------------------------------------
    def test_a_real_evidence_contradiction_still_opens_a_persons_request(self):
        b1, st, log = self.run_b1("g391_real", cfg2(), kind_edit(["evidence_contradiction"]))
        self.assertEqual(st["status"], "awaiting_human", st)
        self.assertIn("AGENT_REPORTED_CONFLICT", self.open_codes(b1))

    def test_missing_evidence_support_is_not_a_conflict_and_still_goes_to_a_person(self):
        b1, st, log = self.run_b1("g391_support", cfg2(), kind_edit([None], extra_findings=[("UR03", "EVIDENCE_DOES_NOT_SUPPORT")]))
        self.assertEqual(st["status"], "awaiting_human", st)
        self.assertIn("SEMANTIC_QC_EVIDENCE_DOES_NOT_SUPPORT", self.open_codes(b1))

    # --- a confirmed user difference does not clear anything else on the item -------------------------------
    def test_a_preference_conflict_on_an_item_with_a_support_problem_stays_with_that_problem_for_a_person(self):
        b1, st, log = self.run_b1("g391_both", cfg2(), kind_edit(["other"], extra_findings=[("UR07", "EVIDENCE_DOES_NOT_SUPPORT")]))
        self.assertEqual(st["status"], "awaiting_human", st)
        codes = self.open_codes(b1)
        self.assertIn("SEMANTIC_QC_EVIDENCE_DOES_NOT_SUPPORT", codes)
        self.assertIn("AGENT_REPORTED_CONFLICT", codes)  # not cleared together with the difference

    def test_a_preference_conflict_carried_forward_does_not_carry_a_support_problem_on_another_item(self):
        b1, st, log = self.run_b1("g391_other_item", cfg2(), kind_edit(["other"], extra_findings=[("UR03", "EVIDENCE_DOES_NOT_SUPPORT")]))
        self.assertEqual(st["status"], "awaiting_human", st)
        self.assertIn("SEMANTIC_QC_EVIDENCE_DOES_NOT_SUPPORT", self.open_codes(b1))
        self.assertIn("AGENT_REPORTED_CONFLICT", self.carried(b1))
        self.assertNotIn("SEMANTIC_QC_EVIDENCE_DOES_NOT_SUPPORT", self.carried(b1))

    # --- the independent QC judges the label by content -----------------------------------------------------
    def test_a_qc_finding_that_the_contradiction_label_does_not_fit_returns_it_to_the_agent_which_relabels_it(self):
        b1, st, log = self.run_b1("g391_relabel", cfg2(), kind_edit(["evidence_contradiction", "other"], qc_other_first=True))
        self.assertNotEqual(st["status"], "awaiting_human", st)  # the person is asked only for what is left after the agent path
        self.assertIn("r3_b1_general_return", self.kinds(log))
        self.assertEqual(self.carried(b1), ["AGENT_REPORTED_CONFLICT"])
        self.assertEqual(self.g1_report(b1)["decision"], "pass")

    def test_a_contradiction_label_the_agent_keeps_after_the_qc_finding_still_goes_to_a_person(self):
        b1, st, log = self.run_b1("g391_keep", cfg2(), kind_edit(["evidence_contradiction"], qc_other_first=True))
        self.assertEqual(st["status"], "awaiting_human", st)
        self.assertIn("AGENT_REPORTED_CONFLICT", self.open_codes(b1))

    def test_a_softer_label_does_not_hide_a_contradiction_the_qc_reports_as_missing_support(self):
        b1, st, log = self.run_b1("g391_soft", cfg2(), kind_edit(["other"], extra_findings=[("UR08", "EVIDENCE_DOES_NOT_SUPPORT")]))
        self.assertEqual(st["status"], "awaiting_human", st)
        self.assertIn("SEMANTIC_QC_EVIDENCE_DOES_NOT_SUPPORT", self.open_codes(b1))
        self.assertIn("AGENT_REPORTED_CONFLICT", self.open_codes(b1))

    # --- budgets, gates and the A group are untouched -------------------------------------------------------
    def test_the_automatic_rounds_stay_within_the_existing_window(self):
        from smpf_mas import r3_audit
        b1, st, log = self.run_b1("g391_budget", cfg2(), kind_edit(["other"]))
        rounds = [e for e in log if e.get("event_type") == "return_to_domain_agent" and e.get("gate_id") == "G1"]
        self.assertLessEqual(len(rounds), r3_audit.params(cfg2())["budget_window_auto"])


def _sha(path: Path) -> str:
    import hashlib
    return hashlib.sha256(path.read_bytes()).hexdigest()


class ManualSync(unittest.TestCase):
    """The B1-GEN2 manual wording: prepared next to the apply script (the live manual folders are the researcher's to
    write), copied verbatim into the B1 package template, and pinned by hash in the three states a live file can be in.
    A live manual in none of these states fails the test: record its new state here, with its commit, instead of skipping."""
    PROP = ROOT / "docs" / "r3_b1_gen2_proposed"
    R3 = "02_SMPF_Method_Rules/R3_03_多代理系統操作規則.md"
    HI = "05_Workflow_and_Stage_Gates/02_人工介入與狀態回復.md"
    STATES = {  # live file -> (state before the apply [engine 0.37.0 manuals, 8deac22], state after, prepared file)
        R3: ("f7aa7f34c69e9c5774789ef8d9b5794d568b9e261e46a7c3652103adf843b67c",
             "4de0bed68559eb3a1289d3ce8d028ac3fe04ca210d4030d232975834fe67a766", "R3_03_多代理系統操作規則.md"),
        HI: ("b562bbc145a16969e0dbea950e558c4b01ddd38d83c2906e2a841aea40de0c25",
             "1a5d023202544eeb47c676ba861f22974944c40234079d7e3727884edc65abb9", "人工介入與狀態回復.md")}

    def test_the_prepared_files_are_the_ones_the_apply_script_pins(self):
        script = (self.PROP / "apply_b1_gen2_manual.sh").read_text(encoding="utf-8")
        for rel, (old, new, name) in self.STATES.items():
            self.assertEqual(_sha(self.PROP / name), new, name)
            self.assertIn(old, script)
            self.assertIn(new, script)

    def test_each_live_manual_is_in_a_recorded_state_and_the_old_state_differs_only_by_the_added_text(self):
        for rel, (old, new, name) in self.STATES.items():
            got = _sha(ROOT / rel)
            later = {self.R3: ("62fe610da061b734b033dd9ec79ba2eadb1e8daadee43031f39414ca31fd34a2",   # B1-GEN3 (0.40.0)
                               "465e42940349e6146f8e1b197dfbc887e7c00cd4082f7313373b5bef020c469d",  # COV1+GEN4 (0.41.0)
                               "1618acbeee940b5f8d2ac971e6a3bf06182dc361db2c6a37f1d468db8621927f",  # QFD1+GEN5+BUD1 (0.42.0)
                               "f0683e11441e83d4dcf79c8816d58652d422fc8b15a43dd85aa1bf80d9862c33",  # + central DR review (0.42.1)
                               "3e5fc6a9bbef74a5590f3510d32c3f6797b6d03bb3b0324dd00440a4cb53c3a7"),  # + GEN6 / RLOG1 (0.43.0, docs/r3_gen6_proposed)
                     self.HI: ("a1dbf170b5aeb4b89773509a2e1e277d1ae9e2f75b0f20376228562484e1588c",
                               "bba6568f2ede6379a4acb27a0b04b484d968c46808a9ecf4e56062aa15ef4020",
                               "01dce4e0cf743a9565059e400c30188734bd3a8f0006f80f5eb501b12dbf46b5",
                               "8961fc38bd48ad38b32693ab34b693705cfbd652c387ef6e79010f2c08db01fe",
                               "975dcdd1827130b06eeab6626bbc4bc9c6497dc383a7912d2c756182878b0e90")}[rel]
            self.assertIn(got, (old, new) + later, f"{rel} is in no recorded state ({got})")
        prepared = (self.PROP / self.STATES[self.R3][2]).read_text(encoding="utf-8")
        block = re.search(r"B1 條件式人類介入（B1-GEN2.*?(?=B1 補充記憶查詢保持啟用)", prepared, flags=re.S).group(0)
        if _sha(ROOT / self.R3) == self.STATES[self.R3][0]:
            self.assertEqual(prepared.replace(block, ""), (ROOT / self.R3).read_text(encoding="utf-8"))
        hi = (self.PROP / self.STATES[self.HI][2]).read_text(encoding="utf-8")
        cut = hi.index("\n\n## B1-GEN2 條件式人工介入")
        if _sha(ROOT / self.HI) == self.STATES[self.HI][0]:
            self.assertEqual(hi[:cut] + "\n", (ROOT / self.HI).read_text(encoding="utf-8"))

    def test_the_b1_package_template_carries_the_revised_text_and_the_shared_texts_are_untouched(self):
        tpl = ROOT / "configs" / "isolation" / "templates"
        gen3 = ROOT / "docs" / "r3_b1_gen3_proposed" / self.STATES[self.R3][2]  # 0.40.0: the template follows the newest text
        self.assertIn((tpl / "B1" / "多代理系統操作規則.md").read_bytes(),
                      ((self.PROP / self.STATES[self.R3][2]).read_bytes(), gen3.read_bytes(),
                       (ROOT / "docs" / "r3_cov1_gen4_proposed" / self.STATES[self.R3][2]).read_bytes(),  # 0.41.0: COV1+GEN4 text
                       (ROOT / "docs" / "r3_qfd1_bud1_proposed" / self.STATES[self.R3][2]).read_bytes(),  # 0.42.0
                       (ROOT / "docs" / "r3_dr_review_0421_proposed" / self.STATES[self.R3][2]).read_bytes(),  # 0.42.1
                       (ROOT / "docs" / "r3_gen6_proposed" / self.STATES[self.R3][2]).read_bytes()))  # 0.43.0 (the researcher-applied GEN6 text)
        self.assertEqual((tpl / "A" / "共同分析規則" / "01_兩組共同分析規則.md").read_bytes(),
                         (tpl / "B1" / "共同分析規則" / "01_兩組共同分析規則.md").read_bytes())
        self.assertFalse(any("GEN2" in p.read_text(encoding="utf-8") for p in (tpl / "A").rglob("*.md")))

    def test_the_manual_wording_keeps_the_unchanged_list_and_the_human_routes(self):
        text = (self.PROP / self.STATES[self.R3][2]).read_text(encoding="utf-8")
        for must in ("不同使用者的偏好方向不同，本身不構成證據矛盾", "維持真人決定", "不得重分類為一般問題", "不得模擬或偽造真人決定",
                     "沒有此 config 鍵的 run 行為不變", "10／20 上限"):
            self.assertIn(must, text)


class PackageBuild(unittest.TestCase):
    """A B1-only package built from a SYNTHETIC case with a B1-GEN2 config (the real case package is built by the
    researcher-run script): the config key, the prompt section and the engine version reach the package unchanged."""

    @classmethod
    def setUpClass(cls):
        import shutil
        import tempfile
        from smpf_mas.isolation import package as iso
        from tests.helpers import SYN, SYN_CONFIG
        cls.tmp = Path(tempfile.mkdtemp(prefix="smpf_gen2_pkg_"))
        cfg = json.loads(Path(SYN_CONFIG).read_text(encoding="utf-8"))
        cfg[g.CONFIG_KEY] = g.RULE_ID_2
        cfg["config_id"] = "SYN-B1-GEN2-PKG-TEST"
        cls.cfg_path = cls.tmp / "gen2_syn_config.json"
        cls.cfg_path.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
        cls.rec = iso.build(SYN[0], out_root=cls.tmp / "pk", config_path=cls.cfg_path, audit_base=cls.tmp / "audit",
                            build_id="ISO-UT-GEN2", conditions=("B1",))
        cls.iso = iso
        cls.shutil = shutil

    @classmethod
    def tearDownClass(cls):
        cls.shutil.rmtree(cls.tmp, ignore_errors=True)

    def pkg(self) -> Path:
        return self.tmp / "pk" / "ISO-UT-GEN2" / "B_SMPF_MAS"

    def test_the_package_is_b1_only_verifies_and_carries_the_key_and_the_prompt_section(self):
        root = self.pkg()
        self.assertTrue(self.iso.verify_package(root)["ok"])
        self.assertTrue((root / "smpf_mas" / "prompts" / "rules_r3_gen2.md").is_file())
        self.assertEqual((root / "smpf_mas" / "prompts" / "rules_r3_gen2.md").read_bytes(), PROMPT.read_bytes())
        self.assertEqual((root / "configs" / self.cfg_path.name).read_bytes(), self.cfg_path.read_bytes())
        self.assertEqual(json.loads((root / "configs" / self.cfg_path.name).read_text(encoding="utf-8"))[g.CONFIG_KEY], g.RULE_ID_2)
        init = (root / "smpf_mas" / "__init__.py").read_text(encoding="utf-8")
        self.assertIn('ENGINE_VERSION = "0.44.1"', init)  # 0.43.0 (GEN6 / RLOG1 for B1, shared out_of_scope / duplicate fixes); 0.42.1 (central DR review presentation; 0.42.0 QFD1 + GEN5 + BUD1) is the current engine; earlier changes remain
        self.assertEqual(sorted(p.name for p in (self.tmp / "pk" / "ISO-UT-GEN2").iterdir() if p.is_dir()), ["B_SMPF_MAS"])  # no A package


class BuildScript(unittest.TestCase):
    """The researcher-run build script must never print the ready line after a failed verification or preflight."""
    TEXT = (ROOT / "docs" / "b1_gen2_prep_20261215" / "build_b1_gen2_package.sh").read_text(encoding="utf-8")

    def test_preflight_and_verify_failures_stop_the_script_before_the_ready_line(self):
        self.assertNotIn("|| true", self.TEXT)
        self.assertIn("set -uo pipefail", self.TEXT)  # no `set -e`: every step reports through fail() instead
        for step in ("isolation build", "isolation verify", "isolation preflight"):
            self.assertIn("|| fail", self.TEXT[self.TEXT.index(step):self.TEXT.index(step) + 600], step)
        self.assertLess(self.TEXT.index("isolation verify"), self.TEXT.index("isolation preflight"))
        self.assertLess(self.TEXT.index("isolation preflight"), self.TEXT.index('echo "PACKAGE READY'))
        self.assertEqual(self.TEXT.count('echo "PACKAGE READY'), 1)
        self.assertIn('fail() { echo "PACKAGE NOT READY', self.TEXT)
        self.assertIn("exit 1", self.TEXT.split("fail()")[1].split("\n")[0])


if __name__ == "__main__":
    unittest.main()
