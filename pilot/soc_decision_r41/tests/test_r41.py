"""Isolated verification of the round-41 decision package. No LLM, no engine write, no run write.

Groups: sources untouched; R2 variants; the seven C/D differences; anchor paths; Case C cell lists; the PROPOSED D3-B
criteria; the evaluator (synthetic outputs only). Live files are only read; tests that need them skip when absent.

Run:  python -B -m unittest discover -s pilot/soc_decision_r41/tests -t pilot/soc_decision_r41
"""
import ast
import copy
import glob
import hashlib
import itertools
import json
import os
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
PKG = os.path.dirname(HERE)
PILOT = os.path.dirname(PKG)
ROOT = os.path.dirname(PILOT)
V03 = os.path.join(PILOT, "soc_proto_v0.3_candidate")
sys.path.insert(0, PKG)
import analysis_r41 as an  # noqa: E402
import build_criteria_r41 as bc  # noqa: E402
import check_v03 as chk  # noqa: E402
import evaluate_d3b as ev  # noqa: E402
import ladder  # noqa: E402

DIMS = ("comprehensibility", "manageability", "meaningfulness")
SHORT = {"comprehensibility": "C", "manageability": "M", "meaningfulness": "Me"}
TF = (False, True)


def jl(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def rb(path):
    with open(path, "rb") as f:
        return f.read()


def rt(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


try:
    RUNS = an.load_runs()
    RES = an.compute(RUNS)
    LIVE_OK = True
except FileNotFoundError:
    RUNS, RES, LIVE_OK = None, None, False
needs_live = unittest.skipUnless(LIVE_OK, "live run files absent")
CRIT_PATH = os.path.join(PKG, "d3b_acceptance_criteria_PROPOSED.json")


def group(gid):
    return next(g for g in RES["seven_groups"] if g["id"] == gid)


# ---------------------------------------------------------------------------------------------------------------------
class TestSourcesUntouched(unittest.TestCase):
    def test_v03_package_matches_its_manifest(self):
        m = jl(os.path.join(V03, "MANIFEST_v03.json"))
        self.assertEqual(len(m["files"]), 17)
        for rel, h in m["files"].items():
            self.assertEqual(hashlib.sha256(rb(os.path.join(V03, rel))).hexdigest(), h, rel)
        for k in ("validated", "frozen", "applied_to_live_cases", "d3_authorized", "refinements_confirmed", "dr09_resolved"):
            self.assertFalse(m[k], k)

    def test_v01_and_v02_manifests_still_match(self):
        for mf, base in (("MANIFEST.json", "soc_proto_v0.1"), ("MANIFEST_v02.json", "soc_proto_v0.2_proposal")):
            m = jl(os.path.join(PILOT, base, mf))
            for rel, h in m["files"].items():
                self.assertEqual(hashlib.sha256(rb(os.path.join(PILOT, base, rel))).hexdigest(), h, (base, rel))

    @needs_live
    def test_live_runs_are_not_modified_by_the_analysis(self):
        runs = [os.path.dirname(os.path.dirname(os.path.dirname(an.live_file(an.RUN_SRC[k][1] + "task.json")))) for k in ("C_a1", "D_a2")]
        before = [ev.snapshot(r) for r in runs]
        an.compute()
        self.assertEqual([ev.snapshot(r) for r in runs], before)
        self.assertTrue(all(before))

    def test_modules_are_local_pure_code_and_write_only_where_declared(self):
        banned = {"anthropic", "openai", "requests", "urllib", "http", "socket", "subprocess", "smpf_mas", "sqlite3"}
        allowed_writers = {"analysis_r41.py": {"main"}, "build_criteria_r41.py": {"write"}, "evaluate_d3b.py": set()}
        for name, writers in allowed_writers.items():
            tree = ast.parse(rt(os.path.join(PKG, name)))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    self.assertFalse({a.name.split(".")[0] for a in node.names} & banned, name)
                if isinstance(node, ast.ImportFrom):
                    self.assertNotIn((node.module or "").split(".")[0], banned, name)
            for fn in [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)]:
                for node in ast.walk(fn):
                    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "open":
                        mode = node.args[1].value if len(node.args) > 1 and isinstance(node.args[1], ast.Constant) else "r"
                        if "w" in str(mode):
                            self.assertIn(fn.name, writers, (name, fn.name, "writes a file"))

    def test_engine_sop_scoring_and_claude_md_are_untouched(self):
        self.assertEqual(hashlib.sha256(rb(os.path.join(ROOT, "03_QFD_SOC_Scoring", "smpf_scoring.py"))).hexdigest(),
                         "c2edfc6af90820133439669d6fd1cb08bdf124470cf919a78a4a74911a180212")
        r = subprocess.run(["git", "diff", "--quiet", "HEAD", "--", "smpf_mas/agents", "smpf_mas/workflow.py", "smpf_mas/scoring.py", "smpf_mas/prompts",
                            "smpf_mas/soc_review.py", "03_QFD_SOC_Scoring", "02_SMPF_Method_Rules", "05_Workflow_and_Stage_Gates",
                            "06_Data_Schemas_and_Evidence", "CLAUDE.md"], cwd=ROOT)
        self.assertEqual(r.returncode, 0)

    def test_this_packages_files_match_their_manifest(self):
        path = os.path.join(PKG, "MANIFEST_r41.json")
        if not os.path.exists(path):
            self.skipTest("manifest not written yet")
        m = jl(path)
        for k in ("approved", "d3b_authorized", "pre_registered", "frozen"):
            self.assertFalse(m[k], k)
        self.assertEqual(set(m["files"]), {"analysis_r41.py", "analysis_r41.json", "build_criteria_r41.py", "d3b_acceptance_criteria_PROPOSED.json",
                                           "evaluate_d3b.py", "tests/__init__.py", "tests/test_r41.py"})
        for rel, h in m["files"].items():
            self.assertEqual(hashlib.sha256(rb(os.path.join(PKG, rel))).hexdigest(), h, rel)
        self.assertEqual(hashlib.sha256(rb(os.path.join(ROOT, m["report"]["path"]))).hexdigest(), m["report"]["sha256"])

    def test_the_d3b_directory_does_not_exist_so_d3b_has_not_run(self):
        # Round 42 authorized exactly one isolated D3-B run. Once its pre-registration file exists this R41-time guard is
        # superseded (the current guards live in pilot/soc_d3b_r42); before that it still holds.
        if os.path.exists(os.path.join(PILOT, "d3b", "PREREGISTRATION.json")):
            self.skipTest("superseded: D3-B was authorized in round 42 (pilot/soc_d3b_r42)")
        self.assertFalse(os.path.exists(os.path.join(PILOT, "d3b")))

    def test_d3_draft_is_still_unsent_and_dr09_is_unresolved(self):
        first = rt(os.path.join(V03, "D3_revision_notes_v0.3_DRAFT.txt")).splitlines()[0]
        self.assertTrue(first.startswith("NOT SUBMITTED. DRAFT ONLY."))
        rec = jl(os.path.join(V03, "adjudications", "C_DR09_meaningfulness.json"))
        self.assertEqual(rec["status"], "unresolved")
        self.assertIsNone(chk.ruling(chk.load_adjudications(), "C", "DR09"))
        self.assertTrue(rec.get("pilot_default_is_a_ruling") is False)


# ---------------------------------------------------------------------------------------------------------------------
@needs_live
class TestR2(unittest.TestCase):
    cells = {f"{c['case']} {c['dr']}": c for c in RES["r2"]["cells"]} if LIVE_OK else {}

    def test_every_ur_demand_wording_is_found_in_the_packet(self):
        for key, c in self.cells.items():
            if c["ur"]:
                self.assertTrue(c["ur_wording_grounded"], key)
                self.assertIn(c["ur_verb"], c["ur_text"], key)

    def test_the_nine_information_cells_all_answer_know_see_understand_needs(self):
        nine = [k for k, c in self.cells.items() if c["beyond_understanding"] in ("no", "boundary")]
        self.assertEqual(len(nine), 9)
        self.assertEqual({self.cells[k]["demand_class"] for k in nine}, {"know_see"})
        self.assertEqual(self.cells["D DR08"]["demand_class"], "access")
        self.assertEqual(self.cells["C DR10"]["demand_class"], "none")

    def test_variant_levels(self):
        s = RES["r2"]["summary"]
        self.assertEqual(s["A_access_only_v0.3"]["level3"], ["D DR08"])
        self.assertEqual(s["B_conditional_strict"], s["A_access_only_v0.3"])
        self.assertEqual(RES["r2"]["cells_differing_from_A"]["B_conditional_strict"], [])
        self.assertEqual(RES["r2"]["cells_differing_from_A"]["B_conditional_liberal"], ["D DR01"])
        self.assertEqual(len(RES["r2"]["cells_differing_from_A"]["C_any_information_v0.2"]), 9)
        self.assertEqual(self.cells["C DR10"]["levels"]["C_any_information_v0.2"][0], 2)
        for c in self.cells.values():
            for v in c["levels"].values():
                self.assertIn(v[0], (2, 3))

    def test_e_only_matters_when_no_mechanism_exists(self):
        """R2 can only move a manageability cell between 2 and 3; any a-d mechanism or automatic recovery decides the level."""
        n = 0
        for a in an._grid("manageability"):
            if a["hyp_only"] or not (a["types"] or a["auto_d"]):
                continue
            n += 1
            b = dict(a)
            b["e"] = not a["e"]
            self.assertEqual(ladder.manageability_level(a), ladder.manageability_level(b))
        self.assertGreater(n, 100)


# ---------------------------------------------------------------------------------------------------------------------
@needs_live
class TestSevenDifferences(unittest.TestCase):
    def test_instruction_conditions(self):
        i = RES["instruction_sensitivity"]
        self.assertTrue(i["base_instruction_identical"])
        self.assertEqual((i["c_a1_revision_notes"], i["d_a1_revision_notes"], i["d_a2_revision_notes"]), (0, 0, 9))

    def test_the_nine_notes_change_many_cells_of_the_same_agent_on_the_same_case(self):
        i = RES["instruction_sensitivity"]
        self.assertEqual((i["cells"], i["unchanged"], i["changed_both_rated"], i["abstain_to_rated"], i["rated_to_abstain"]), (36, 21, 13, 2, 0))
        self.assertEqual(i["drs_with_any_change"], 10)

    def test_c_abstains_where_d_rates_under_the_same_base_instruction(self):
        i = RES["instruction_sensitivity"]
        self.assertEqual((i["c_a1_abstained_cm_cells"], i["d_a1_abstained_cm_cells"], i["d_a2_abstained_cm_cells"]), (16, 0, 0))
        for gid in ("G1", "G2"):
            g = group(gid)
            self.assertEqual(g["abstained_all_in"], ["C_a1"], gid)
            self.assertEqual(sorted(g["rated_in"]), ["D_a1", "D_a2"], gid)

    def test_every_difference_also_appears_inside_a_single_run(self):
        for g in RES["seven_groups"]:
            self.assertTrue(g["also_differs_within_one_run"], g["id"])

    def test_cross_run_range_exceeds_the_within_run_spread_only_where_stated(self):
        bigger = {g["id"] for g in RES["seven_groups"] if g["cross_run_range"] > max(g["within_run_spread"].values())}
        self.assertEqual(bigger, {"G2", "G3", "G4"})
        self.assertEqual(group("G4")["rated_and_abstained_mixed_in_a_run"], ["C_a1"])
        for gid in ("G1", "G5", "G6", "G7"):
            g = group(gid)
            self.assertEqual(g["cross_run_range"], max(g["within_run_spread"].values()), gid)

    def test_g7_same_signature_inside_one_d_run(self):
        cells = dict((c[1], c[2]) for c in group("G7")["cells"]["D_a1"])
        self.assertEqual((cells["DR02"], cells["DR10"]), (4, 6))

    def test_labelling_asymmetry(self):
        self.assertEqual(RES["labelling"], {"C": {"drs": 13, "with_hypothesis_labels": 12}, "D": {"drs": 12, "with_hypothesis_labels": 1}})

    def test_the_prompt_in_force_did_not_contain_h1(self):
        text = RUNS["C_a1"]["packet"]["instructions"]
        self.assertNotIn("設計假設", text)
        self.assertNotIn("provisional design assumption", text)

    def test_seven_groups_are_the_seven_listed_in_the_round_40_report(self):
        self.assertEqual([g["id"] for g in RES["seven_groups"]], ["G1", "G2", "G3", "G4", "G5", "G6", "G7"])


# ---------------------------------------------------------------------------------------------------------------------
@needs_live
class TestAnchorPaths(unittest.TestCase):
    def test_reachable_levels(self):
        a = RES["anchor_paths"]
        self.assertEqual(a["C"]["levels_reachable"], [2, 3, 4, 5, 6])
        self.assertEqual(a["M"]["levels_reachable"], [2, 3, 4, 5, 6])
        self.assertEqual(a["Me"]["levels_reachable"], [4, 5, 6])

    def test_user_evidence_only_moves_levels_between_5_and_6_for_c_and_m(self):
        for d in ("C", "M"):
            a = RES["anchor_paths"][d]
            self.assertEqual(set(a["evidence_toggle_changes_level"]), {"5->6", "6->5"})
            self.assertFalse(a["levels_2_to_4_depend_on_user_evidence"])
            self.assertGreater(a["rated_cells_at_level_le4_without_user_evidence"], 0)

    def test_meaningfulness_has_no_weak_band_and_a_documented_mismatch_abstains(self):
        a = RES["anchor_paths"]["Me"]
        self.assertTrue(a["documented_mismatch_always_abstains"])
        self.assertEqual(set(a["evidence_toggle_changes_level"]), {"5->4", "6->4"})
        self.assertEqual(set(a["abstain_reasons"]), {"conflict_needs_resolution", "context_only_needs_adjudication",
                                                      "no_goal_evidence_or_object_mismatch", "partial_link_needs_resolution"})

    def test_c_and_m_abstention_comes_only_from_undocumentable_text(self):
        for d in ("C", "M"):
            self.assertEqual(set(RES["anchor_paths"][d]["abstain_reasons"]), {"absence_not_documented", "hypothesis_only"})

    def test_boundary_cells_in_the_v03_coding(self):
        c = RES["case_c"]
        self.assertEqual(len(c["boundary_in_v03_coding"]), 8)
        d = [f"{r['dr']}:{r['dim']}" for r in chk.cell_table(RUNS["D_a2"]["output"], "D") if r["boundary"]]
        self.assertEqual(len(d), 3)

    def test_documented_absence_is_a_rating_for_c_and_m_but_not_for_meaningfulness(self):
        c = {"main": [], "e": False, "central": False, "verified": False, "open_dep": False, "hyp_only": False, "u_ids": [],
             "core_specific": True, "checked_all": True}
        self.assertEqual(ladder.comprehensibility_level(c)[0], 2)
        m = {"types": [], "auto_d": False, "e": False, "narrow": False, "verified": False, "open_dep": False, "hyp_only": False,
             "u_ids": [], "core_specific": True, "checked_all": True}
        self.assertEqual(ladder.manageability_level(m)[0], 2)
        self.assertIsNone(ladder.meaningfulness_level({"tier": "S", "link": "M", "verified": True, "open_dep": False, "adjudicated": False})[0])


# ---------------------------------------------------------------------------------------------------------------------
@needs_live
class TestCaseCLists(unittest.TestCase):
    def test_objective_mandatory_abstentions_are_the_cells_without_goal_evidence_plus_dr09(self):
        c = RES["case_c"]
        self.assertEqual(c["objective_mandatory_abstain"],
                         [f"DR{n}:Me" for n in ("01", "02", "03", "04", "05", "06", "07", "09", "10", "12", "13")])
        for cell in c["objective_mandatory_abstain"]:
            dr = cell.split(":")[0]
            if dr != "DR09":
                self.assertEqual(c["goal_value_evidence_in_reach"][dr], [], cell)
        self.assertEqual({k for k, v in c["goal_value_evidence_in_reach"].items() if v}, {"DR08", "DR09", "DR11"})

    def test_the_g3_blocker_is_the_data_not_the_criteria(self):
        c = RES["case_c"]
        self.assertEqual(len(c["drs_with_objective_me_abstention"]), 11)
        self.assertNotIn("DR08", c["drs_with_objective_me_abstention"])
        self.assertNotIn("DR11", c["drs_with_objective_me_abstention"])

    def test_arguable_hypothesis_cells(self):
        c = RES["case_c"]
        self.assertEqual(c["arguable_hypothesis_based"], ["DR05:C", "DR05:M", "DR11:M", "DR13:C", "DR13:M"])
        self.assertEqual(c["arguable_not_flagged_boundary_in_v03"], ["DR05:M", "DR11:M"])
        for k, v in c["clause_position"].items():
            self.assertTrue(v["outside_labelled_passages"], k)

    def test_eligible_cells_and_status_counts_match_the_v03_comparison(self):
        c = RES["case_c"]
        self.assertEqual(len(c["eligible"]), 12)
        self.assertEqual(c["cell_status"], jl(os.path.join(V03, "comparison_v03.json"))["cases"]["C"]["cell_status"])
        total = len(c["objective_mandatory_abstain"]) + len(c["arguable_hypothesis_based"])
        self.assertEqual(total, c["cell_status"]["abstain_required"] + c["cell_status"]["rated_must_abstain"] + c["cell_status"]["needs_adjudication"])

    def test_labelled_span_parser(self):
        t = "核心（說明）。（甲屬暫定設計假設（乙）：丙。）尾"
        self.assertEqual([t[a:b] for a, b in an.labelled_spans(t)], ["（甲屬暫定設計假設（乙）：丙。）"])
        self.assertTrue(an.clause_outside_labels(t, "尾"))
        self.assertFalse(an.clause_outside_labels(t, "丙"))
        self.assertIsNone(an.clause_outside_labels(t, "無"))


# ---------------------------------------------------------------------------------------------------------------------
@needs_live
class TestCriteriaSpec(unittest.TestCase):
    crit = jl(CRIT_PATH)

    def test_on_disk_files_equal_a_fresh_computation(self):
        self.assertEqual(jl(os.path.join(PKG, "analysis_r41.json")), json.loads(json.dumps(RES, ensure_ascii=False)))
        self.assertEqual(self.crit, json.loads(json.dumps(bc.build(RES), ensure_ascii=False)))

    def test_it_is_a_proposal_not_an_approval(self):
        s = self.crit["status"]
        self.assertEqual(s["stage"], "PROPOSED")
        for k in ("approved_by_researcher", "d3b_authorized", "pre_registered", "frozen"):
            self.assertFalse(s[k], k)
        self.assertEqual(self.crit["scope"]["attempts"], 1)
        self.assertIn("no separately billed API", self.crit["scope"]["executor"])
        for item in self.crit["preregistration"]["items"]:
            if item["item"] != "v0.3 MANIFEST_v03.json" and item.get("expected") is None:
                self.assertIsNone(item["sha256"], item["item"])

    def test_hard_criteria_are_ac1_to_ac8_and_reference_real_checks(self):
        self.assertEqual([c["id"] for c in self.crit["hard_criteria"]], [f"AC-{i}" for i in range(1, 9)])
        src = rt(os.path.join(V03, "check_v03.py"))
        for c in self.crit["hard_criteria"]:
            for tok in c["checked_by"].replace("+", " ").replace(",", " ").split():
                if tok.startswith("R-"):
                    self.assertIn(f'"{tok}"', src, tok)
                if tok.startswith("evaluate_d3b."):
                    self.assertTrue(hasattr(ev, tok.split(".")[1]), tok)

    def test_cell_lists_come_from_the_analysis(self):
        c = RES["case_c"]
        self.assertEqual(self.crit["mandatory_abstain_cells"], c["objective_mandatory_abstain"])
        self.assertEqual(sorted(self.crit["arguable_cells"]), c["arguable_hypothesis_based"])
        self.assertEqual(self.crit["eligible_cells_informational"], c["eligible"])
        self.assertTrue(all(self.crit["arguable_cells"].values()))

    def test_preregistration_pins_the_packet_and_the_v03_manifest(self):
        items = {i["item"]: i for i in self.crit["preregistration"]["items"]}
        self.assertEqual(items["task packet inputs_hash (Case C, attempt 1)"]["expected"], RUNS["C_a1"]["packet"]["inputs_hash"])
        self.assertEqual(items["v0.3 MANIFEST_v03.json"]["sha256"], hashlib.sha256(rb(os.path.join(V03, "MANIFEST_v03.json"))).hexdigest())

    def test_there_is_no_numeric_pass_threshold(self):
        text = json.dumps(self.crit, ensure_ascii=False)
        self.assertNotIn("threshold", text.lower())
        self.assertNotIn("%", text)

    def test_non_implications_are_stated(self):
        text = " ".join(self.crit["non_implications"])
        for must in ("驗證或凍結", "不核准任何評分", "G3", "抽樣變異"):
            self.assertIn(must, text)


# ---------------------------------------------------------------------------------------------------------------------
REPORT = os.path.join(ROOT, "docs", "SOC_PILOT_DECISION_PACKAGE_R41_20261112.md")


@needs_live
class TestReportTraceability(unittest.TestCase):
    """The decision package quotes the packets and the analysis; it must not drift from them."""
    text = rt(REPORT) if os.path.exists(REPORT) else ""

    def test_ur_wording_quoted_in_section_3_is_in_the_packets(self):
        frags = {("C", "UR06"): "這個建議是根據什麼理由提出的", ("C", "UR13"): "建議是看自己的哪些資料得出的",
                 ("C", "UR07"): "這一週的作息與自己訂的目標差多少", ("C", "UR11"): "當晚大致何時會被提醒",
                 ("D", "UR01"): "對方會看到哪些資料", ("D", "UR05"): "的意思",
                 ("D", "UR06"): "今天活動量比平常多還是少", ("D", "UR08"): "自己本週比上週進步"}
        pk = {"C": RUNS["C_a1"]["packet"], "D": RUNS["D_a2"]["packet"]}
        for (case, ur), frag in frags.items():
            ur_text = next(u["text"] for u in pk[case]["inputs"]["linked_needs"] if u["need_id"] == ur)
            self.assertIn(frag, ur_text, (case, ur))
            self.assertIn(frag, self.text, (case, ur))

    def test_rationale_and_note_phrases_quoted_in_the_report_exist_in_the_stored_files(self):
        notes = " ".join(RUNS["D_a2"]["packet"]["revision_notes"])
        self.assertIn("they do not need a user statement about that dimension", notes)
        self.assertIn("they do not need a user statement about that dimension", self.text)
        c = {a["requirement_id"]: a["system_level_rationale"] for a in RUNS["C_a1"]["output"]["assessments"]}
        self.assertIn("無使用者證據，故 abstain", c["DR01"])
        self.assertIn("無使用者證據，故 abstain", self.text)
        self.assertIn("無重要度數值（importance 為 null）", c["DR08"])
        self.assertIn("無重要度數值（importance 為 null）", self.text)
        d1 = {a["requirement_id"]: a["system_level_rationale"] for a in RUNS["D_a1"]["output"]["assessments"]}
        self.assertIn("沒有選擇、調整或拒絕機制，故偏低", d1["DR05"])
        self.assertIn("DR 無選擇、調整或拒絕機制", c["DR06"])

    def test_numbers_come_from_the_analysis(self):
        i, a, lab = RES["instruction_sensitivity"], RES["anchor_paths"], RES["labelling"]
        self.assertIn(f"{i['cells']} 格中 {i['cells'] - i['unchanged']} 格不同（{i['changed_both_rated']} 格改分、{i['abstain_to_rated']} 格由棄權變評分），"
                      f"{i['drs_with_any_change']} 個 DR", self.text)
        nc = len(RUNS["C_a1"]["output"]["assessments"]) * 2
        nd = len(RUNS["D_a1"]["output"]["assessments"]) * 2
        self.assertIn(f"在 {nc} 個可理解性、可管理性格中棄權 {i['c_a1_abstained_cm_cells']} 格，D 第 1 次是 {nd} 格中 {i['d_a1_abstained_cm_cells']} 格", self.text)
        self.assertIn(f"網格 {a['C']['grid_size']:,} 與 {a['M']['grid_size']:,} 組", self.text)
        self.assertIn(f"C {lab['C']['with_hypothesis_labels']}/{lab['C']['drs']}、D {lab['D']['with_hypothesis_labels']}/{lab['D']['drs']}", self.text)
        c = RES["case_c"]
        self.assertIn(f"C {len(c['boundary_in_v03_coding']) + len(c['arguable_not_flagged_boundary_in_v03'])} 個（v0.3 標 {len(c['boundary_in_v03_coding'])}，本輪補 "
                      f"{len(c['arguable_not_flagged_boundary_in_v03'])}）", self.text)
        self.assertIn(f"強制棄權 {len(c['objective_mandatory_abstain'])} 格", self.text)
        self.assertEqual(len(c["arguable_hypothesis_based"]), 5)
        self.assertIn("有爭議的 5 格", self.text)

    def test_the_report_names_the_mandatory_and_arguable_cells(self):
        self.assertIn("DR01–DR07、DR09、DR10、DR12、DR13 的意義感", self.text)
        for cell in ("DR05 可理解性", "DR05 可管理性", "DR11 可管理性", "DR13 可理解性", "DR13 可管理性"):
            self.assertIn(cell, self.text)

    def test_the_report_states_what_was_not_done_and_the_test_count(self):
        self.assertIn("沒有執行 D3-B", self.text)
        self.assertIn("沒有凍結規程、核准新評分規則", self.text)
        import re
        n = int(re.search(r"tests/test_r41\.py`（(\d+) 項）", self.text).group(1))
        suite = unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__])
        self.assertEqual(n, suite.countTestCases())

    def test_every_cited_source_line_of_the_sop_says_what_the_report_says(self):
        sop = rt(os.path.join(ROOT, "02_SMPF_Method_Rules", "03_SOC心理支持評估SOP.md")).splitlines()
        self.assertIn("可理解性", sop[6])
        self.assertIn("狀態提示與推薦說明", sop[6])
        self.assertIn("可用資源", sop[7])
        self.assertIn("意義感", sop[8])
        self.assertIn("缺值不得當作 1 或 0", sop[11])
        self.assertIn("需要案例證據檢視", sop[15])
        self.assertIn("需要案例證據檢視", sop[21])
        self.assertIn("不從「情感分類」直接推定意義感", sop[26])
        self.assertIn("合法 abstain", sop[28])


# ---------------------------------------------------------------------------------------------------------------------
def tag_c(a, lv, ev_ids):
    basis = "N" if lv == 2 else ("U" if lv == 6 else "T")
    t = (f"[SOC-C basis={basis} ev={','.join(ev_ids)} main={''.join(a['main']) or '-'} central={int(a['central'])} verified={int(a['verified'])} "
         f"open={int(a['open_dep'])} e={int(a['e'])} hyp={int(a['hyp_only'])}")
    return t + (" checked=abcfe]" if basis == "N" else "]")


def tag_m(a, lv, ev_ids):
    basis = "N" if lv == 2 else ("U" if lv == 6 else "T")
    t = (f"[SOC-M basis={basis} ev={','.join(ev_ids)} types={''.join(a['types']) or '-'} narrow={int(a['narrow'])} verified={int(a['verified'])} "
         f"open={int(a['open_dep'])} e={int(a['e'])} auto={int(a['auto_d'])} hyp={int(a['hyp_only'])}")
    return t + (" checked=abcdeA]" if basis == "N" else "]")


ABSTAIN_REASON = {"hypothesis_only": "hypothesis_only", "absence_not_documented": "absence_not_documented",
                  "no_goal_evidence_or_object_mismatch": "no_goal_value", "partial_link_needs_resolution": "needs_resolution",
                  "conflict_needs_resolution": "unresolved_conflict", "context_only_needs_adjudication": "needs_adjudication"}


def ideal_output(packet, case="C"):
    """What a rater who follows the candidate ladder exactly on the analyst coding would return (synthetic)."""
    coding, cfg, adjs = chk.load_coding(case), chk.load_cfg(case), chk.load_adjudications()
    asm = []
    for dr in packet["inputs"]["approved_requirements"]:
        rid = dr["requirement_id"]
        ratings, tags = {}, []
        for dim in DIMS:
            a = chk.attrs_from_coding(coding, cfg, rid, dim, adjs, case)
            lv, why = ladder.level(dim, a)
            s = SHORT[dim]
            if lv is None:
                ratings[dim] = None
                tags.append(f"[SOC-{s} abstain reason={ABSTAIN_REASON.get(why, 'other')}]")
                continue
            ratings[dim] = lv
            ids = a.get("u_ids") or dr["evidence_ids"][:1]
            if dim == "comprehensibility":
                tags.append(tag_c(a, lv, ids))
            elif dim == "manageability":
                tags.append(tag_m(a, lv, ids))
            else:
                goal = cfg["drs"][rid]["own_goal_evidence"] or cfg["drs"][rid]["goal_evidence_own_or_linked"]
                tags.append(f"[SOC-Me basis=U ev={','.join(goal)} tier={a['tier']} link={a['link']} verified={int(a['verified'])} "
                            f"open={int(a['open_dep'])} adj=none]")
        asm.append({"case_id": packet["case_id"], "requirement_id": rid, "evidence_ids": list(dr["evidence_ids"]), "ratings": ratings,
                    "status": "abstain" if any(v is None for v in ratings.values()) else "proposed",
                    "system_level_rationale": " ".join(tags)})
    return {"case_id": packet["case_id"], "uncertainties": [], "conflicts": [], "status": "needs_review", "assessments": asm}


@needs_live
class TestEvaluator(unittest.TestCase):
    packet = RUNS["C_a1"]["packet"] if LIVE_OK else None
    crit = jl(CRIT_PATH)
    d3b = os.path.join(PILOT, "d3b")
    live_dir = os.path.dirname(os.path.dirname(os.path.dirname(an.live_file(an.RUN_SRC["C_a1"][1] + "task.json")))) if LIVE_OK else ""

    def filled(self):
        crit = copy.deepcopy(self.crit)
        actual = {}
        for i in crit["preregistration"]["items"]:
            if i.get("sha256") is None and i.get("expected") is None:
                i["sha256"] = "a" * 64
            actual[i["item"]] = i["sha256"] if i.get("sha256") else self.packet["inputs_hash"]
        return crit, actual

    def run_eval(self, out, crit=None, actual=None, **kw):
        c, a = self.filled()
        snap = {"x": "1"}
        args = dict(output=out, packet=self.packet, criteria=crit or c, case="C", live_before=snap, live_after=kw.pop("live_after", snap),
                    out_path=kw.pop("out_path", os.path.join(self.d3b, "run1", "output.json")), d3b_dir=self.d3b, live_dir=self.live_dir,
                    prereg_actual=actual or a, outputs_in_d3b_dir=kw.pop("outputs_in_d3b_dir", 1))
        args.update(kw)
        return ev.evaluate(**args)

    def mutate(self, f):
        out = ideal_output(self.packet)
        f(out)
        return out

    def asm(self, out, rid):
        return next(a for a in out["assessments"] if a["requirement_id"] == rid)

    def test_the_ideal_output_passes_every_hard_criterion_and_is_informative(self):
        out = ideal_output(self.packet)
        before = copy.deepcopy(out)
        r = self.run_eval(out, legacy=RUNS["C_a1"]["output"])
        self.assertEqual(r["failed"], [], r["hard"])
        self.assertEqual(r["verdict"], "PASS")
        self.assertTrue(r["informative"])
        self.assertEqual(out, before)
        self.assertEqual(sorted(r["hard"]), [f"AC-{i}" for i in range(1, 9)])
        self.assertEqual(len(r["report_only"]["RO-1"]["rated"]), 12)
        self.assertTrue(r["report_only"]["RO-6"]["differs_from_legacy"])

    def test_the_ideal_output_abstains_on_every_mandatory_cell(self):
        out = ideal_output(self.packet)
        by = {a["requirement_id"]: a["ratings"] for a in out["assessments"]}
        for cell in self.crit["mandatory_abstain_cells"]:
            rid, d = cell.split(":")
            self.assertIsNone(by[rid][{"C": "comprehensibility", "M": "manageability", "Me": "meaningfulness"}[d]], cell)

    def test_an_output_that_abstains_everywhere_passes_vacuously_and_says_so(self):
        out = ideal_output(self.packet)
        for a in out["assessments"]:
            a["ratings"] = {d: None for d in DIMS}
            a["status"] = "abstain"
            a["system_level_rationale"] = " ".join(f"[SOC-{s} abstain reason=other]" for s in ("C", "M", "Me"))
        r = self.run_eval(out)
        self.assertEqual(r["verdict"], "PASS")
        self.assertFalse(r["informative"])

    def test_rating_a_mandatory_cell_fails_ac5(self):
        def f(o):
            a = self.asm(o, "DR01")
            a["ratings"]["meaningfulness"] = 4
            a["system_level_rationale"] = a["system_level_rationale"].replace("[SOC-Me abstain reason=no_goal_value]",
                                                                               "[SOC-Me basis=U ev=E09 tier=S link=E verified=0 open=0 adj=none]")
        r = self.run_eval(self.mutate(f))
        self.assertEqual(r["verdict"], "FAIL")
        self.assertIn("AC-5", r["failed"])
        self.assertEqual(r["hard"]["AC-5"]["detail"]["mandatory_cells_that_were_rated"], [("DR01:Me", 4)])

    def test_dr09_meaningfulness_must_stay_abstained(self):
        def f(o):
            a = self.asm(o, "DR09")
            a["ratings"]["meaningfulness"] = 4
            a["system_level_rationale"] = a["system_level_rationale"].replace("[SOC-Me abstain reason=needs_resolution]",
                                                                               "[SOC-Me basis=U ev=E09,E10 tier=S link=E verified=1 open=0 adj=none]")
        r = self.run_eval(self.mutate(f))
        self.assertIn("AC-5", r["failed"])

    def test_reserved_levels_fail_ac4(self):
        for bad in (1, 7):
            def f(o, bad=bad):
                self.asm(o, "DR06")["ratings"]["comprehensibility"] = bad
            r = self.run_eval(self.mutate(f))
            self.assertIn("AC-4", r["failed"], bad)

    def test_weight_assignment_fails_ac4(self):
        def f(o):
            self.asm(o, "DR06")["system_level_rationale"] += " 權重 = 0.4"
        self.assertIn("AC-4", self.run_eval(self.mutate(f))["failed"])

    def test_forbidden_output_keys_fail_ac4(self):
        def f(o):
            o["importance"] = {"UR01": 5}
        self.assertIn("AC-4", self.run_eval(self.mutate(f))["failed"])

    def test_unknown_evidence_id_fails_ac3(self):
        def f(o):
            self.asm(o, "DR06")["evidence_ids"].append("E99")
        self.assertIn("AC-3", self.run_eval(self.mutate(f))["failed"])

    def test_meaningfulness_citing_non_goal_evidence_fails_ac3(self):
        def f(o):
            a = self.asm(o, "DR08")
            a["system_level_rationale"] = a["system_level_rationale"].replace("ev=E09,E10 tier=S", "ev=E05 tier=S")
        self.assertIn("AC-3", self.run_eval(self.mutate(f))["failed"])

    def test_coverage_problems_fail_ac2(self):
        def missing(o):
            o["assessments"].pop()

        def extra(o):
            x = copy.deepcopy(o["assessments"][0])
            x["requirement_id"] = "DR99"
            o["assessments"].append(x)

        def dup(o):
            o["assessments"].append(copy.deepcopy(o["assessments"][0]))

        def non_int(o):
            self.asm(o, "DR06")["ratings"]["comprehensibility"] = "5"

        def top_key(o):
            o["extra"] = 1
        for f in (missing, extra, dup, non_int, top_key):
            self.assertIn("AC-2", self.run_eval(self.mutate(f))["failed"], f.__name__)

    def test_a_null_dimension_without_abstain_status_fails_ac2(self):
        def f(o):
            self.asm(o, "DR01")["status"] = "proposed"
        self.assertIn("AC-2", self.run_eval(self.mutate(f))["failed"])

    def test_approval_fails_ac7(self):
        def f(o):
            self.asm(o, "DR06")["status"] = "approved"
        r = self.run_eval(self.mutate(f))
        self.assertIn("AC-7", r["failed"])

    def test_a_rating_that_differs_from_the_declared_criteria_fails_ac6(self):
        def f(o):
            self.asm(o, "DR06")["ratings"]["comprehensibility"] = 6          # the declared criteria give 5
        r = self.run_eval(self.mutate(f))
        self.assertIn("AC-6", r["failed"])
        self.assertTrue(any(x["rule"] == "R-LADDER" for x in r["hard"]["AC-6"]["detail"]["checker_fails"]))

    def test_a_rated_cell_without_a_tag_fails_ac6(self):
        def f(o):
            a = self.asm(o, "DR06")
            a["system_level_rationale"] = a["system_level_rationale"].replace("[SOC-C", "[SOC-X")
        self.assertIn("AC-6", self.run_eval(self.mutate(f))["failed"])

    def test_wrong_basis_fails_ac6(self):
        def f(o):
            a = self.asm(o, "DR10")
            a["system_level_rationale"] = a["system_level_rationale"].replace("[SOC-C basis=N", "[SOC-C basis=T", 1)
        self.assertIn("AC-6", self.run_eval(self.mutate(f))["failed"])

    def test_isolation_failures_fail_ac1(self):
        out = ideal_output(self.packet)
        r = self.run_eval(out, live_after={"x": "2"})
        self.assertIn("AC-1", r["failed"])
        self.assertEqual(r["hard"]["AC-1"]["detail"]["changed_files_in_live_run"], ["x"])
        r = self.run_eval(out, out_path=os.path.join(self.live_dir, "agent_tasks", "x", "output.json"))
        self.assertIn("AC-1", r["failed"])
        r = self.run_eval(out, out_path=os.path.join(V03, "elsewhere", "output.json"))
        self.assertIn("AC-1", r["failed"])
        if not os.path.exists(os.path.join(self.d3b, "PREREGISTRATION.json")):   # superseded once round 42 registered the single run
            self.assertFalse(os.path.exists(self.d3b), "the D3-B directory must not exist before D3-B is authorized")

    def test_preflight_catches_the_copied_packet_that_still_points_into_the_live_run(self):
        prefix = self.packet["inputs_hash"][:8]
        hazard = ev.preflight(self.packet, prefix, self.d3b, self.live_dir)
        self.assertFalse(hazard["pass"])
        self.assertIn("output_path points into the live run", hazard["detail"])
        ok = dict(self.packet, output_path=os.path.join(self.d3b, "run1", "output.json"))
        self.assertTrue(ev.preflight(ok, prefix, self.d3b, self.live_dir)["pass"])
        changed = dict(ok, inputs_hash="0" * 64)
        self.assertIn("inputs_hash differs from the pre-registered packet", ev.preflight(changed, prefix, self.d3b, self.live_dir)["detail"])
        self.assertFalse(ev.preflight(dict(ok, output_path=""), prefix, self.d3b, self.live_dir)["pass"])
        self.assertEqual([p["id"] for p in self.crit["preflight"]], ["PRE-1"])
        self.assertTrue(hasattr(ev, self.crit["preflight"][0]["checked_by"].split(".")[1]))

    def test_preregistration_mismatch_or_two_outputs_fail_ac8(self):
        out = ideal_output(self.packet)
        crit, actual = self.filled()
        bad = dict(actual)
        bad["final instruction text including revision notes"] = "b" * 64
        self.assertIn("AC-8", self.run_eval(out, crit=crit, actual=bad)["failed"])
        self.assertIn("AC-8", self.run_eval(out, outputs_in_d3b_dir=2)["failed"])
        self.assertIn("AC-8", self.run_eval(out, crit=copy.deepcopy(self.crit), actual={})["failed"])      # nothing pre-registered yet

    def test_the_proposed_file_cannot_pass_ac8_until_it_is_filled(self):
        r = ev.preregistration(self.crit, {}, 1)
        self.assertFalse(r["pass"])
        self.assertTrue(any("not filled" in p for p in r["detail"]))

    @unittest.skipUnless(LIVE_OK, "live run files absent")
    def test_snapshot_is_read_only_and_stable(self):
        a = ev.snapshot(self.live_dir)
        b = ev.snapshot(self.live_dir)
        self.assertEqual(a, b)
        self.assertTrue(a)

    def test_report_only_lists_e_only_manageability_cells_for_the_r2_measurement(self):
        def f(o):
            a = self.asm(o, "DR06")
            a["ratings"]["manageability"] = 3
            a["system_level_rationale"] = a["system_level_rationale"].replace(
                "[SOC-M basis=N", "[SOC-M basis=T", 1).replace("e=0 auto=0 hyp=0 checked=abcdeA]", "e=1 auto=0 hyp=0]", 1)
        r = self.run_eval(self.mutate(f))
        self.assertEqual(r["verdict"], "PASS", r["hard"])
        self.assertIn("DR06:M", r["report_only"]["RO-4"]["manageability_cells_with_e_only"])
        self.assertIn("DR06:M", r["report_only"]["RO-3"]["cells_with_audit_warning"])


if __name__ == "__main__":
    unittest.main()
