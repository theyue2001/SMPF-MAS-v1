"""Round 46 tests: traceability of docs/SOC_V032_REVIEW_R46_20261112.md and the D candidate records (software tests of an
analysis; not methodological validation). Tests that need the D packet read it from the verified R44 backup and are skipped
when the backup is not on this disk.

Run:  PYTHONDONTWRITEBYTECODE=1 PYTHONIOENCODING=utf-8 python -B -m unittest discover -s pilot/soc_review_r46/tests -t pilot/soc_review_r46
"""
import ast
import copy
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

import review_r46 as R  # noqa: E402

G = R.G
DOC = os.path.join(ROOT, "docs", "SOC_V032_REVIEW_R46_20261112.md")
SUPPLEMENT = os.path.join(ROOT, "docs", "DECISION_REGISTER_SUPPLEMENT.md")
HAVE_BACKUP = R.d_packet_bytes() is not None
need_backup = unittest.skipUnless(HAVE_BACKUP, "D packet backup not on this disk")
OUTPUT_SHA = "e8bbfb8e60e13a3adcf73479c76d8ed05590d30d46b422c37c563295de6e7ef6"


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
            if os.path.isdir(os.path.join(PILOT, d)) and d != "soc_review_r46"}
    snap["docs/DECISION_REGISTER_SUPPLEMENT.md"] = sha(SUPPLEMENT)
    snap["docs/R45"] = sha(os.path.join(ROOT, "docs", "SOC_V032_CANDIDATE_R45_20261112.md"))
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


class TestRubric(unittest.TestCase):
    def test_rubric_rule(self):
        f = dict(a2=True, control=False, intent=False, explicit="none")
        self.assertEqual(R.rubric_judgement(f), "not_goal_value")
        self.assertEqual(R.rubric_judgement(dict(f, control=True)), "unadjudicated")
        self.assertEqual(R.rubric_judgement(dict(f, intent=True)), "unadjudicated")
        self.assertEqual(R.rubric_judgement(dict(f, explicit="goal")), "goal_value")
        self.assertEqual(R.rubric_judgement(dict(f, a2=False, control=True)), "not_goal_value")

    def test_rubric_reproduces_the_v032_c_records_and_the_case_config_goal_value_set(self):
        doc = G.load_records("C")
        recorded = {r["evidence_id"]: r["judgement"] for r in doc["records"]}
        cfg = R.CV.load_cfg("C")["evidence"]
        rb = R.rubric_table("C")
        self.assertEqual(sorted(rb), sorted(cfg))
        for e, j in recorded.items():
            self.assertEqual(rb[e], j, e)
        self.assertEqual(sorted(e for e, j in rb.items() if j == "goal_value"), sorted(k for k, v in cfg.items() if v["me_eligible"]))

    def test_finding_f1_the_rubric_adds_e02_and_e12_to_cases_boundary(self):
        self.assertEqual(R.boundary_set("C"), ["E01", "E02", "E04", "E12", "E19"])
        rec = {r["evidence_id"] for r in G.load_records("C")["records"] if r["judgement"] == "unadjudicated"}
        self.assertEqual(rec, {"E01", "E04", "E19"})

    def test_the_c_and_d_rubric_tables_are_independent_dicts(self):
        self.assertIsNot(R.RUBRIC["C"], R.RUBRIC["D"])
        self.assertEqual(sorted(R.RUBRIC["D"]), sorted(R.D_RECORDS))


class TestCBoundaryReview(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.r = R.c_boundary_review()

    def test_differences_are_exactly_e02_and_e12(self):
        self.assertEqual(sorted(self.r["differences_from_v032_records"]), ["E02", "E12"])
        self.assertEqual(self.r["v032_unadjudicated"], ["E01", "E04", "E19"])

    def test_per_item_accessibility(self):
        p = self.r["per_item_newly_accessible"]
        self.assertEqual(p["E01"], ["DR01", "DR02", "DR13"])
        self.assertEqual(p["E04"], ["DR05", "DR13"])
        self.assertEqual(p["E19"], ["DR01", "DR02", "DR03", "DR12", "DR13"])
        self.assertEqual(p["E02"], ["DR01", "DR02", "DR03", "DR12", "DR13"])
        self.assertEqual(p["E12"], ["DR03", "DR04", "DR13"])

    def test_scenarios_match_r45_and_extend_it(self):
        s = self.r["scenarios"]
        self.assertEqual(s["v032_set_E01_E04_E19"], ["DR01", "DR02", "DR03", "DR05", "DR12", "DR13"])
        self.assertEqual(s["wishes_only_E01_E04"], ["DR01", "DR02", "DR05", "DR13"])
        self.assertEqual(s["rubric_set_all"], ["DR01", "DR02", "DR03", "DR04", "DR05", "DR12", "DR13"])
        self.assertEqual(len(s["rubric_set_all"]), 7)
        for dr in ("DR06", "DR07", "DR10"):
            self.assertNotIn(dr, s["rubric_set_all"])

    def test_the_zero_cell_result_still_holds_with_the_rubric_set(self):
        # every unadjudicated item is absent from the anchors, so no cell changes whichever boundary set is used
        doc = G.load_records("C")
        self.assertEqual(G.compare_with_r43(doc)["cells_changed"], 0)
        self.assertEqual(G.effective_goal_value(doc, "C"), ["E09", "E10", "E15"])

    def test_edge_items(self):
        self.assertEqual(self.r["edge_items"], ["E06", "E09", "E11", "E14"])


@need_backup
class TestDSourceAndProcedure(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.a = R.d_source_audit()

    def test_counts_and_hash(self):
        self.assertEqual((self.a["fixture_evidence"], self.a["case_config_evidence"], self.a["packet_evidence"]), (21, 17, 17))
        self.assertTrue(self.a["packet_matches_case_config"])
        self.assertTrue(self.a["case_config_ids_equal_packet_ids"])
        self.assertTrue(self.a["packet_consent_all_approved"])
        self.assertTrue(self.a["every_packet_item_has_a_record"])

    def test_the_four_items_outside_the_packet(self):
        self.assertEqual(self.a["absent_from_packet"], ["E15", "E16", "E18", "E21"])
        self.assertIn("researcher_inference", self.a["absent_reason"]["E15"])
        self.assertIn("researcher_inference", self.a["absent_reason"]["E21"])
        self.assertIn("restricted", self.a["absent_reason"]["E16"])
        self.assertIn("not in any UR or DR", self.a["absent_reason"]["E18"])
        self.assertEqual(self.a["clues_citing_absent_evidence"], ["CL05"])
        self.assertNotIn("E18", self.a["linked_need_evidence_ids"])

    def test_d_has_no_adjudication_record(self):
        self.assertEqual(self.a["d_adjudication_records"], [])

    def test_tiers_recomputed_from_the_packets_equal_both_case_configs(self):
        p = R.procedure_check()
        self.assertTrue(p["C"]["equal"])
        self.assertTrue(p["D"]["equal"])


@need_backup
class TestDRecords(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = R.build_d_records()
        cls.file = jload(R.OUT_RECORDS_D)

    def test_the_file_equals_the_generated_records(self):
        self.assertEqual(self.file, self.doc)

    def test_seventeen_records_with_the_expected_judgements(self):
        by = {r["evidence_id"]: r["judgement"] for r in self.doc["records"]}
        self.assertEqual(len(by), 17)
        self.assertEqual(sorted(e for e, j in by.items() if j == "goal_value"), ["E08", "E09", "E14"])
        self.assertEqual(sorted(e for e, j in by.items() if j == "unadjudicated"), ["E02", "E04"])
        self.assertEqual(sum(1 for j in by.values() if j == "not_goal_value"), 12)
        self.assertEqual(by.keys(), R.D_RECORDS.keys())

    def test_judgements_come_from_the_d_rubric_not_from_case_c(self):
        for r in self.doc["records"]:
            self.assertEqual(r["judgement"], R.rubric_judgement(R.RUBRIC["D"][r["evidence_id"]]), r["evidence_id"])
        c_quotes = {x["quote"] for x in G.load_records("C")["records"]}
        self.assertFalse(c_quotes & {r["quote"] for r in self.doc["records"]})

    def test_only_the_expected_validation_finding(self):
        f = R.validate_d()
        self.assertEqual([(x["rule"], x["level"], x["evidence_id"]) for x in f], [("GV-COVERAGE", "fail", "E02")])
        no_cov = [x for x in f if x["rule"] != "GV-COVERAGE"]
        self.assertEqual(no_cov, [])

    def test_quotes_are_verbatim_and_classes_match_the_case_config(self):
        fx, cfg = G.fixture_evidence("D"), R.CV.load_cfg("D")["evidence"]
        for r in self.doc["records"]:
            self.assertEqual(r["quote"], fx[r["evidence_id"]]["text"])
            self.assertEqual(r["source_class"], cfg[r["evidence_id"]]["class"])
            self.assertEqual(r["proposed_by"], "analyst")
            self.assertIsNone(r["adjudication"])

    def test_labelled_as_analyst_coding_and_not_part_of_the_package(self):
        self.assertIn("分析者編碼", self.doc["coding_note"])
        self.assertIn("非獨立", self.doc["coding_note"])
        self.assertIn("not part of the v0.3.2 package", self.doc["status"])
        self.assertFalse(os.path.exists(os.path.join(PILOT, "soc_proto_v0.3.2_candidate", "goal_value_records_D.json")))

    def test_unadjudicated_records_carry_a_candidate_reading_and_edges_are_noted(self):
        for r in self.doc["records"]:
            if r["judgement"] == "unadjudicated":
                self.assertTrue(r["candidate_reading"].strip())
                self.assertIn("研究者", r["reason"])
        for e in ("E02", "E04", "E07", "E09", "E11", "E14", "E19"):
            self.assertIn("edge_note", next(r for r in self.doc["records"] if r["evidence_id"] == e))

    def test_nonuser_items_would_still_be_refused(self):
        bad = copy.deepcopy(self.doc)
        fx = G.fixture_evidence("D")
        bad["records"].append({"case": "D", "evidence_id": "E15", "quote": fx["E15"]["text"], "source_class": "researcher_inference",
                               "statement_type": "researcher_inference", "explicitly_states": "goal", "judgement": "goal_value",
                               "reason": "test only", "proposed_by": "analyst", "a2_listed_category": False,
                               "adjudication": {"record_id": "T", "date": "2026-11-13", "decided_by": "researcher",
                                                "verbatim_text": "(test)", "judgement": "goal_value"}})
        self.assertIn("GV-NONUSER", {x["rule"] for x in G.failures(G.validate(bad, "D"))})


@need_backup
class TestDEffect(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.e = R.d_effect()

    def test_sets_and_accessibility(self):
        e = self.e
        self.assertEqual(e["existing_goal_value"], ["E02", "E08", "E09", "E14"])
        self.assertEqual(e["candidate_goal_value"], ["E08", "E09", "E14"])
        self.assertEqual(e["candidate_unadjudicated"], ["E02", "E04"])
        self.assertEqual(e["accessible_existing"], ["DR01", "DR02", "DR03", "DR06", "DR07", "DR09", "DR10", "DR11"])
        self.assertEqual(e["accessible_candidate"], ["DR06", "DR07", "DR09", "DR10", "DR11"])
        self.assertEqual(e["lose_access"], ["DR01", "DR02", "DR03"])
        self.assertEqual(e["gain_access"], [])
        self.assertEqual(e["what_if_unadjudicated_ruled_goal_value"], ["DR01", "DR02", "DR03"])

    def test_mandatory_abstentions_for_meaningfulness(self):
        t = self.e["tiers_candidate"]
        none_or_c = sorted(d for d, v in t.items() if v in (None, "C"))
        self.assertEqual(none_or_c, ["DR01", "DR02", "DR03", "DR04", "DR05", "DR08", "DR12"])
        told = self.e["tiers_existing"]
        self.assertEqual(sorted(d for d, v in told.items() if v in (None, "C")), ["DR04", "DR05", "DR08", "DR12"])

    def test_existing_d_outputs_do_rely_on_e02(self):
        o = R.d_outputs()
        a2 = {a["requirement_id"]: a for a in o["D_a2"]["assessments"]}
        self.assertEqual([a2[d]["ratings"]["meaningfulness"] for d in ("DR01", "DR02", "DR03")], [4, 6, 4])
        for d in ("DR01", "DR02", "DR03"):
            self.assertIn("E02", a2[d]["system_level_rationale"])
        a1 = {a["requirement_id"]: a for a in o["D_a1"]["assessments"]}
        self.assertEqual(a1["DR02"]["ratings"]["meaningfulness"], 4)

    def test_no_dr_gains_access_and_c_is_untouched(self):
        self.assertEqual(G.compare_with_r43()["cells_changed"], 0)


@need_backup
class TestPlanAndBaselines(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = jload(R.OUT_PLAN)

    def test_plan_file_equals_generated_plan(self):
        self.assertEqual(self.plan, R.t4_plan())

    def test_plan_is_not_authorized_or_run(self):
        self.assertIn("PLAN ONLY", self.plan["status"])
        self.assertIn("Not registered, not authorized, not run", self.plan["status"])
        self.assertIn("exactly one", self.plan["design"]["executions"])
        self.assertTrue(any("T0" in x for x in self.plan["authorization_required"]))
        self.assertTrue(any("PRE-1" in x for x in self.plan["design"]["isolation"]))

    def test_five_indicators(self):
        self.assertEqual(list(self.plan["indicators"]), ["I1_evidence_support", "I2_abstention_rate", "I3_rating_distribution",
                                                          "I4_cross_case_rule_consistency", "I5_difference_from_existing_candidate_outputs"])
        self.assertTrue(any("kappa" in x for x in self.plan["not_used"]))

    def test_baselines(self):
        b = self.plan["baselines_existing_outputs"]
        self.assertEqual((b["C_D3B"]["cells"], b["C_D3B"]["rated"], b["C_D3B"]["abstained"]), (39, 24, 15))
        self.assertEqual(b["C_D3B"]["distribution"], {"2": 6, "3": 7, "4": 3, "5": 8})
        self.assertEqual(b["C_D3B"]["abstained_by_dim"], {"C": 1, "M": 3, "Me": 11})
        self.assertEqual((b["D_a1"]["rated"], b["D_a1"]["abstained"]), (28, 8))
        self.assertEqual(b["D_a1"]["distribution"], {"2": 2, "3": 6, "4": 4, "5": 11, "6": 5})
        self.assertEqual((b["D_a2"]["rated"], b["D_a2"]["abstained"]), (30, 6))
        self.assertEqual(b["D_a2"]["distribution"], {"2": 4, "3": 2, "4": 6, "5": 9, "6": 9})
        for k in ("D_a1", "D_a2"):
            self.assertEqual(b[k]["abstained_by_dim"]["Me"], b[k]["abstained"])
            for v in (1, 7):
                self.assertNotIn(str(v), b[k]["distribution"])
        self.assertNotIn("1", b["C_D3B"]["distribution"])
        self.assertNotIn("7", b["C_D3B"]["distribution"])

    def test_the_v031_instruction_still_encodes_the_a2_exclusion(self):
        t = read(os.path.join(PILOT, "soc_proto_v0.3.1_candidate", "D3B_revision_notes_v0.3.1.txt"))
        self.assertIn("preferences, emotions, difficulties, observations and recollections are not goal_value", t)


class TestSafety(unittest.TestCase):
    def test_the_single_d3b_record_is_intact(self):
        outs = [os.path.join(b, f) for b, _, fs in os.walk(os.path.join(PILOT, "d3b")) for f in fs if f == "output.json"]
        self.assertEqual(len(outs), 1)
        self.assertEqual(sha(outs[0]), OUTPUT_SHA)

    def test_v032_package_is_unchanged_and_still_matches_its_manifest(self):
        m = jload(os.path.join(PILOT, "soc_proto_v0.3.2_candidate", "MANIFEST_v032.json"))
        for rel, h in m["files"].items():
            self.assertEqual(sha(os.path.join(PILOT, "soc_proto_v0.3.2_candidate", rel)), h, rel)
        for k in ("validated", "frozen", "applied_to_live_cases", "dr09_resolved"):
            self.assertIs(m[k], False)

    def test_functions_change_no_protected_file(self):
        before = protected_snapshot()
        R.c_boundary_review()
        R.rubric_table("C")
        R.build_d_records()
        if HAVE_BACKUP:
            R.build()
            R.t4_plan()
        self.assertEqual(protected_snapshot(), before)
        self.assertEqual(protected_snapshot(), SNAPSHOT_BEFORE)

    def test_no_pycache_and_only_expected_files(self):
        for base, dirs, _ in os.walk(PILOT):
            self.assertNotIn("__pycache__", dirs, base)
        names = sorted(os.path.relpath(os.path.join(b, f), PKG).replace("\\", "/") for b, _, fs in os.walk(PKG) for f in fs)
        self.assertEqual(names, ["MANIFEST_r46.json", "goal_value_records_D_candidate.json", "review_r46.json", "review_r46.py",
                                 "t4_plan_r46.json", "tests/__init__.py", "tests/test_review_r46.py"])

    def test_manifest(self):
        m = jload(R.MANIFEST)
        self.assertEqual(sorted(m["registered"]), sorted(R.REGISTERED))
        for rel, h in m["registered"].items():
            self.assertEqual(sha(os.path.join(PKG, rel)), h, rel)
        for rel, h in m["inputs_read_only"].items():
            self.assertEqual(sha(os.path.join(ROOT, rel)), h, rel)
        for k in ("validated", "frozen", "applied_to_live_cases"):
            self.assertIs(m[k], False)
        self.assertEqual(m["executions_authorized"], 0)

    def test_supplement_not_written_and_no_live_path_is_read(self):
        s = read(SUPPLEMENT)
        for w in ("R46", "第 46 輪", "v0.3.2"):
            self.assertNotIn(w, s)
        src = read(os.path.join(PKG, "review_r46.py"))
        for w in ("scratchpad", "agent_tasks", "/live/", "runs/"):
            self.assertNotIn(w, src)
        self.assertIn("backups", src)


class TestCode(unittest.TestCase):
    FILES = ("review_r46.py", os.path.join("tests", "test_review_r46.py"))
    FORBIDDEN = ("smpf_mas", "subprocess", "socket", "urllib", "http", "requests", "anthropic", "openai")

    def test_imports(self):
        for rel in self.FILES:
            tree = ast.parse(read(os.path.join(PKG, rel)))
            mods = set()
            for n in ast.walk(tree):
                if isinstance(n, ast.Import):
                    mods |= {a.name.split(".")[0] for a in n.names}
                elif isinstance(n, ast.ImportFrom) and n.module:
                    mods.add(n.module.split(".")[0])
            self.assertEqual(mods & set(self.FORBIDDEN), set(), rel)

    def test_writes_only_with_flags_and_never_to_protected_files(self):
        src = read(os.path.join(PKG, "review_r46.py"))
        for w in ("os.system", "popen", "shutil", "os.remove", ".unlink(", "os.rename"):
            self.assertNotIn(w, src)
        for w in ("OUT_RECORDS_D", "OUT_REVIEW", "OUT_PLAN", "MANIFEST"):
            self.assertIn(w, src)
        self.assertEqual(src.count("write_json("), 5)  # def, 3 outputs, 1 manifest


class TestDocument(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.t = read(DOC)

    def test_tables_have_consistent_columns(self):
        blocks = table_blocks(self.t)
        self.assertGreaterEqual(len(blocks), 10)
        for b in blocks:
            n = b[0].count("|")
            for line in b:
                self.assertEqual(line.count("|"), n, line[:60])

    def test_no_personal_data(self):
        bad = ("Yue" + "Liao", "mica" + "dat", "C:" + "\\Users", "C:/" + "Users", "App" + "Data")
        email = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
        paths = [DOC] + [os.path.join(PKG, f) for f in os.listdir(PKG) if os.path.isfile(os.path.join(PKG, f))]
        paths.append(os.path.join(HERE, "test_review_r46.py"))
        for p in paths:
            text = read(p)
            for w in bad:
                self.assertNotIn(w, text, (os.path.basename(p), w))
            self.assertIsNone(email.search(text), os.path.basename(p))

    def test_states_scope_and_what_was_not_done(self):
        for w in ("沒有跑 LLM", "沒有任何 git 寫入", "沒有核准任何證據", "沒有執行 T4", "候選", "非獨立", "不等於方法學驗證"):
            self.assertIn(w, self.t, w)

    def test_numbers_in_the_document_equal_the_computed_values(self):
        for w in ("DR01、DR02、DR13", "DR05、DR13", "DR01、DR02、DR03、DR12、DR13", "DR03、DR04、DR13", "7 個 DR", "E02", "E12",
                  "21 則中 17 則", "17 則", "8 個", "5 個", "DR01、DR02、DR03", "7 個：DR01–DR05、DR08、DR12",
                  "6、7、3、8、0", "2、6、4、11、5", "4、2、6、9、9", "2／11", "4／8", "6／6"):
            self.assertIn(w, self.t, w)

    def test_all_indicators_and_checklist_items_are_present(self):
        for w in ("I1", "I2", "I3", "I4", "I5", "A1", "A2", "A3", "A4", "A5", "A6", "A7", "A8", "Q1", "Q2", "Q3", "R-D1", "F1", "F2", "F3", "F4",
                  "方法學澄清", "新假設", "需研究者核准", "最低核准清單", "unadjudicated"):
            self.assertIn(w, self.t, w)

    def test_quotes_of_the_three_items_are_verbatim(self):
        fx = G.fixture_evidence("C")
        for e in ("E01", "E04", "E19"):
            self.assertIn(fx[e]["text"], self.t, e)


if __name__ == "__main__":
    unittest.main()
