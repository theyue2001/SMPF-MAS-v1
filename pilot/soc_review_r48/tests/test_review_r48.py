"""Round 48 tests: traceability of docs/SOC_V032_H6_REVIEW_R48_20261112.md to the T4 record and the backups, plus safety checks.
Software tests of an analysis; not methodological validation. Tests that need the R44 backup are skipped when it is absent.

Run:  PYTHONDONTWRITEBYTECODE=1 PYTHONIOENCODING=utf-8 python -B -m unittest discover -s pilot/soc_review_r48/tests -t pilot/soc_review_r48
"""
import ast
import hashlib
import json
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
PKG = os.path.dirname(HERE)
PILOT = os.path.dirname(PKG)
ROOT = os.path.dirname(PILOT)
sys.path.insert(0, PKG)

import review_r48 as R  # noqa: E402

T = R.T
DOC = os.path.join(ROOT, "docs", "SOC_V032_H6_REVIEW_R48_20261112.md")
SUPPLEMENT = os.path.join(ROOT, "docs", "DECISION_REGISTER_SUPPLEMENT.md")
HAVE_BACKUP = R.R46.d_packet_bytes() is not None
need_backup = unittest.skipUnless(HAVE_BACKUP, "R44 backup not on this disk")


def sha(path):
    with open(path, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def read(path):
    with open(path, encoding="utf-8") as fh:
        return fh.read()


def jload(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def tree_hash(path):
    out = {}
    for base, dirs, files in os.walk(path):
        dirs[:] = [d for d in dirs if d != "__pycache__"]
        for f in files:
            p = os.path.join(base, f)
            out[os.path.relpath(p, path)] = sha(p)
    return out


def protected_snapshot():
    snap = {d: tree_hash(os.path.join(PILOT, d)) for d in sorted(os.listdir(PILOT))
            if os.path.isdir(os.path.join(PILOT, d)) and d != "soc_review_r48"}
    snap["docs/DECISION_REGISTER_SUPPLEMENT.md"] = sha(SUPPLEMENT)
    for n in ("SOC_V032_CANDIDATE_R45_20261112.md", "SOC_V032_REVIEW_R46_20261112.md", "SOC_T4_D_COMPARISON_R47_20261112.md"):
        snap["docs/" + n] = sha(os.path.join(ROOT, "docs", n))
    return snap


SNAPSHOT_BEFORE = protected_snapshot()


def tearDownModule():
    assert protected_snapshot() == SNAPSHOT_BEFORE, "a protected file changed while the tests ran"


def table_blocks(text):
    blocks, cur = [], []
    for line in text.splitlines():
        if line.startswith("|"):
            cur.append(line)
        elif cur:
            blocks.append(cur)
            cur = []
    if cur:
        blocks.append(cur)
    return blocks


@need_backup
class TestH6(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.h = R.h6_investigation()
        cls.t4 = jload(os.path.join(PILOT, "t4_r47", "EVALUATION.json"))

    def test_the_failing_cell_and_its_declared_attributes(self):
        h = self.h
        self.assertEqual((h["cell"], h["recorded_rating"], h["ladder_level_of_declared_attributes"]), ("DR12:C", 6, 5))
        self.assertEqual(h["expected_basis_at_declared_level"], "T")
        self.assertEqual(h["declared_basis"], "U")
        self.assertEqual(h["declared_tag"]["main"], "f")
        self.assertEqual(sorted(h["checker_fail_findings"]), [("R-BASIS", "DR12", "comprehensibility"), ("R-LADDER", "DR12", "comprehensibility")])

    def test_the_t4_record_still_says_fail_on_h6_and_is_unchanged(self):
        self.assertEqual(self.t4["verdict"], "FAIL")
        self.assertEqual(self.t4["failed"], ["H6"])
        self.assertEqual(self.t4["context"]["output_sha256"], sha(R.T4_OUTPUT))
        self.assertEqual(T.cells_of(jload(R.T4_OUTPUT))["DR12:C"], 6)

    def test_all_prior_values_of_the_cell_are_five(self):
        p = self.h["prior_values"]
        self.assertEqual(p, {"D_a1": 5, "D_a2": 5, "human_registered_review": 5, "analyst_coding_ladder": 5})
        self.assertTrue(self.h["all_prior_values_equal_5"])

    def test_other_level_six_cells_declared_two_or_more_item_letters(self):
        s = self.h["other_level6_cells_in_t4"]
        self.assertEqual(sorted(s), ["DR01", "DR06", "DR12"])
        self.assertEqual({k: v["distinct_letters"] for k, v in s.items()}, {"DR01": 3, "DR06": 2, "DR12": 1})

    def test_the_ladder_counts_item_types_and_collapses_repeated_letters(self):
        c = self.h["ladder_counts_item_types_not_requirements"]
        self.assertEqual(c["main_f"][0], 5)
        self.assertEqual(c["main_ff"][0], 5)
        self.assertEqual(c["main_af"][0], 6)
        self.assertEqual(c["tag_main_ff_parsed_as"], ["f", "f"])      # accepted silently by the checker

    def test_instruction_wording_is_asymmetric(self):
        w = self.h["instruction_wording"]
        self.assertIn("distinct explicit requirements", w["comprehensibility_level_6"])
        self.assertIn("mechanism types", w["manageability_level_6"])

    def test_a_ladder_consistent_record_would_pass_in_memory(self):
        self.assertEqual(self.h["hypothetical_rating5_basisT_checker_fails"], [])

    def test_classification_labels(self):
        c = self.h["classification"]
        self.assertIn("evaluator deviation", c["proximate_cause"])
        self.assertIn("documentation ambiguity", c["contributing_cause"])
        self.assertTrue(c["schema_defect"].startswith("no"))
        self.assertTrue(c["genuine_methodological_problem"].startswith("not evidenced"))
        self.assertIn("R47", c["correction_to_r47"])


@need_backup
class TestMeDifferences(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.m = R.me_differences()

    def test_values_per_cell(self):
        c = self.m["cells"]
        self.assertEqual([c[d]["D_a1"] for d in ("DR01", "DR02", "DR03")], [None, 4, None])
        self.assertEqual([c[d]["D_a2"] for d in ("DR01", "DR02", "DR03")], [4, 6, 4])
        self.assertEqual([c[d]["human_registered"] for d in ("DR01", "DR02", "DR03")], [None, 6, 4])
        self.assertEqual([c[d]["T4"] for d in ("DR01", "DR02", "DR03")], [None, None, None])
        self.assertTrue(all(c[d]["abstain_reason"] == "no_goal_value" for d in c))

    def test_tiers_and_reach(self):
        c = self.m["cells"]
        self.assertEqual([c[d]["tier_with_E02_as_anchor"] for d in ("DR01", "DR02", "DR03")], ["L", "S", "L"])
        self.assertEqual([c[d]["tier_candidate"] for d in ("DR01", "DR02", "DR03")], [None, None, None])
        self.assertTrue(all(c[d]["reach_has_E02"] and c[d]["reach_has_E04"] for d in c))

    def test_ruling_e02_or_e04_would_restore_the_same_three_drs(self):
        r = self.m["restored_if_ruled_goal_value"]
        for k in ("E02_ruled", "E04_ruled", "both_ruled"):
            self.assertEqual(r[k], ["DR01", "DR02", "DR03"])

    def test_registered_review_is_a_synthetic_test_and_not_a_research_approval(self):
        self.assertEqual(self.m["registered_review_provenance"], "synthetic_test_reviewer")
        self.assertEqual(self.m["registered_review_me_cells"], ["DR02:Me", "DR03:Me", "DR09:Me", "DR10:Me", "DR11:Me"])
        self.assertIn("E02", self.m["registered_review_rationales"]["DR02:Me"])
        self.assertIn("E04", self.m["registered_review_rationales"]["DR03:Me"])

    def test_attribution_text(self):
        a = self.m["attribution"]
        self.assertEqual(a["directly_by_v032"], ["DR01:Me", "DR02:Me", "DR03:Me"])
        self.assertIn("pre-dates v0.3.2", a["legacy_v031_and_coding"])
        self.assertIn("not research approvals", a["prior_human_decisions"])
        self.assertIn("none of them is changed", a["prior_human_decisions"])
        self.assertEqual(self.m["existing_d_goal_value"], ["E02", "E08", "E09", "E14"])
        self.assertEqual(self.m["candidate_goal_value"], ["E08", "E09", "E14"])


@need_backup
class TestCrossCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.c = R.cross_case()

    def test_metrics(self):
        mc, md = self.c["metrics"]["C_D3B"], self.c["metrics"]["D_T4"]
        self.assertEqual((mc["rated"], mc["abstained"], md["rated"], md["abstained"]), (24, 15, 23, 13))
        self.assertEqual((mc["level6"]["C"], md["level6"]["C"]), (0, 3))
        self.assertEqual(mc["open_flag_among_rated_C_M"], [13, 22])
        self.assertEqual(md["open_flag_among_rated_C_M"], [4, 20])
        self.assertEqual((mc["bound_only_e_in_C"], md["bound_only_e_in_C"]), (7, 3))
        self.assertEqual((mc["N_cells"], md["N_cells"]), (6, 5))
        self.assertEqual(mc["abstain_reasons"], {"no_goal_value": 10, "hypothesis_only": 4, "needs_resolution": 1})
        self.assertEqual(md["abstain_reasons"], {"no_goal_value": 7, "hypothesis_only": 2, "object_mismatch": 2, "absence_not_documented": 2})

    def test_signature_coverage(self):
        s = self.c["signature_coverage"]
        self.assertEqual((s["signature_groups"], s["groups_with_both_cases"]), (20, 4))
        self.assertEqual((s["rated_cells_in_a_shared_group"], s["rated_cells_in_any_group"]), (17, 47))
        self.assertAlmostEqual(s["share_with_a_cross_case_comparator"], 0.362, places=3)
        self.assertTrue(all(len(lv) == 1 for lv in s["levels_in_shared_groups"]))     # same level inside every shared group

    def test_alternative_readings_in_d(self):
        a = self.c["d_alternative_reading_levels"]
        self.assertEqual({r["cell"]: (r["now"], r["other_reading"]) for r in a["R-6"]},
                         {"DR01:M": (2, 3), "DR05:M": (2, 3), "DR06:M": (2, 3), "DR09:M": (2, 3)})
        self.assertEqual({r["cell"]: (r["now"], r["other_reading"]) for r in a["R-5"]},
                         {"DR09:Me": (5, 6), "DR10:Me": (5, 6), "DR11:Me": (4, 4)})

    def test_operational_differences_are_stated(self):
        o = self.c["operational_differences"]
        self.assertIn("A2", o["goal_value_decided_by"]["C_D3B"])
        self.assertIn("record table", o["goal_value_decided_by"]["D_T4"])
        self.assertEqual(o["pre_registered_mandatory_abstain_cells"], {"C_D3B": 11, "D_T4": 7})
        self.assertIn("not evidence of consistency", self.c["reading"])


class TestDecisionsProposalRetest(unittest.TestCase):
    def test_decision_classes(self):
        ids = {d["id"]: d["class"] for d in R.DECISIONS}
        self.assertEqual(sorted(k for k, v in ids.items() if v == "essential"), ["E-1", "E-2", "E-3", "E-4", "E-5"])
        self.assertEqual(sorted(k for k, v in ids.items() if v == "optional"), ["O-1", "O-2", "O-3", "O-4", "O-5", "O-6", "O-7"])

    def test_proposal_keeps_methodology_apart_from_implementation(self):
        p = R.PROPOSAL
        for i in p["implementation_and_documentation_defects"]:
            self.assertIs(i["ladder_change"], False, i["id"])
        m = {i["id"]: i for i in p["methodology_changes_needing_approval"]}
        self.assertIs(m["M-1"]["ladder_change"], True)
        self.assertIs(m["M-2"]["ladder_change"], False)
        self.assertIn("6", p["no_score_change"])
        for w in ("SOP", "scoring formulas", "SOC weights", "QFD", "Gate thresholds"):
            self.assertIn(w, p["unchanged"])

    def test_retest_plan_keeps_every_hard_check_and_is_not_authorized(self):
        r = R.RETEST
        self.assertIn("PLAN ONLY", r["status"])
        self.assertIn("Not registered, not authorized, not run", r["status"])
        self.assertEqual([c.split(" ")[0] for c in r["hard_checks_unchanged"]], ["H%d" % i for i in range(1, 9)])
        crit = jload(T.CRITERIA)
        self.assertEqual([c.split(" ")[0] for c in crit["hard_checks"]], [c.split(" ")[0] for c in r["hard_checks_unchanged"]])
        self.assertEqual(len(crit["mandatory_abstain_cells"]), 7)
        self.assertIn("exactly one", r["scope"])
        self.assertIn("no C rerun", r["scope"])
        self.assertIn("does_not_show", r)


@need_backup
class TestFileAndSafety(unittest.TestCase):
    def test_stored_json_equals_a_fresh_computation(self):
        self.assertEqual(jload(R.OUT), json.loads(json.dumps(R.build(), ensure_ascii=False)))

    def test_t4_record_and_live_files_unchanged(self):
        ev = jload(os.path.join(PILOT, "t4_r47", "EVALUATION.json"))
        self.assertEqual(ev["context"]["output_sha256"], sha(R.T4_OUTPUT))
        reg = jload(os.path.join(PILOT, "t4_r47", "PREREGISTRATION.json"))
        for k, p in T.REGISTERED_CODE.items():
            self.assertEqual(sha(os.path.join(ROOT, p)), reg["items"][k], k)

    def test_no_memory_database_was_written_to_disk(self):
        src = read(os.path.join(PKG, "review_r48.py"))
        self.assertIn("deserialize", src)
        self.assertNotIn("extractall", src)
        self.assertNotIn("write_bytes", src)


class TestSafety(unittest.TestCase):
    def test_protected_files_unchanged(self):
        before = protected_snapshot()
        self.assertEqual(before, SNAPSHOT_BEFORE)

    def test_supplement_not_written(self):
        s = read(SUPPLEMENT)
        for w in ("R48", "第 48 輪", "v0.3.2", "H6"):
            self.assertNotIn(w, s)

    def test_no_pycache_and_expected_files_only(self):
        for base, dirs, _ in os.walk(PILOT):
            self.assertNotIn("__pycache__", dirs, base)
        names = sorted(os.path.relpath(os.path.join(b, f), PKG).replace("\\", "/") for b, _, fs in os.walk(PKG) for f in fs)
        self.assertEqual(names, ["MANIFEST_r48.json", "review_r48.json", "review_r48.py", "tests/__init__.py", "tests/test_review_r48.py"])

    def test_manifest(self):
        m = jload(R.MANIFEST)
        self.assertEqual(sorted(m["registered"]), sorted(R.REGISTERED))
        for rel, h in m["registered"].items():
            self.assertEqual(sha(os.path.join(PKG, rel)), h, rel)
        for rel, h in m["inputs_read_only"].items():
            self.assertEqual(sha(os.path.join(ROOT, rel)), h, rel)
        self.assertEqual(m["executions_authorized"], 0)
        for k in ("validated", "frozen", "applied_to_live_cases"):
            self.assertIs(m[k], False)

    def test_imports_and_writers(self):
        for rel in ("review_r48.py", os.path.join("tests", "test_review_r48.py")):
            tree = ast.parse(read(os.path.join(PKG, rel)))
            mods = set()
            for n in ast.walk(tree):
                if isinstance(n, ast.Import):
                    mods |= {a.name.split(".")[0] for a in n.names}
                elif isinstance(n, ast.ImportFrom) and n.module:
                    mods.add(n.module.split(".")[0])
            self.assertEqual(mods & {"smpf_mas", "subprocess", "socket", "urllib", "http", "requests", "anthropic", "openai"}, set(), rel)
        src = read(os.path.join(PKG, "review_r48.py"))
        for w in ("os.system", "popen", "shutil", "os.remove", ".unlink(", "os.rename", "/live/"):
            self.assertNotIn(w, src)


@need_backup
class TestDocument(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.t = read(DOC)

    def test_tables_consistent_and_no_personal_data(self):
        blocks = table_blocks(self.t)
        self.assertGreaterEqual(len(blocks), 8)
        for b in blocks:
            n = b[0].count("|")
            for line in b:
                self.assertEqual(line.count("|"), n, line[:60])
        bad = ("Yue" + "Liao", "mica" + "dat", "C:" + "\\Users", "C:/" + "Users", "App" + "Data")
        paths = [DOC] + [os.path.join(PKG, f) for f in os.listdir(PKG) if os.path.isfile(os.path.join(PKG, f))] + [os.path.join(HERE, "test_review_r48.py")]
        for p in paths:
            text = read(p)
            for w in bad:
                self.assertNotIn(w, text, (os.path.basename(p), w))
            self.assertIsNone(re.search(r"[\w.+-]+@[\w-]+\.[\w.-]+", text), os.path.basename(p))

    def test_scope_statements(self):
        for w in ("沒有 LLM 評估", "沒有任何 git 寫入", "沒有實作任何方法學變更", "沒有改或核准任何 SOC 分數", "維持候選", "不等於方法學驗證", "原樣保留"):
            self.assertIn(w, self.t, w)

    def test_numbers_equal_the_computation(self):
        c = R.cross_case()
        for w in ("17 格（36%）", "17／47", "13／22（59%）", "4／20（20%）", "24／15", "23／13", "4 組", "64%"):
            self.assertIn(w, self.t, w)
        self.assertEqual(c["signature_coverage"]["rated_cells_in_a_shared_group"], 17)
        h = R.h6_investigation()
        self.assertIn("`main=f`", self.t)
        self.assertIn("階梯 5", self.t)
        for d in ("DR01", "DR02", "DR03"):
            self.assertIn(d + ":Me", self.t)
        self.assertEqual(h["prior_values"]["human_registered_review"], 5)

    def test_decisions_and_plan_are_present(self):
        for w in ("E-1", "E-2", "E-3", "E-4", "E-5", "O-1", "O-7", "I-1", "I-2", "I-3", "I-4", "M-1", "M-2", "M-3", "R-D1", "Q1",
                  "更正 R47", "H1–H8", "不重跑 C", "INCONCLUSIVE", "不能證明", "SYNTHETIC TEST ONLY"):
            self.assertIn(w, self.t, w)


if __name__ == "__main__":
    unittest.main()
