"""Round 43 review: traceability tests. They check that the numbers and classes in
docs/SOC_D3B_METHOD_REVIEW_R43_20261112.md equal what the single D3-B record and the case files say, that every
"other reading" level the rater stated is reproducible by the deterministic ladder, and that the review touched nothing
it must not touch. They are software tests of a document, not research validation.

Run:  PYTHONDONTWRITEBYTECODE=1 python -B -m unittest discover -s pilot/soc_method_review_r43/tests -t pilot/soc_method_review_r43
"""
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
sys.path.insert(0, os.path.join(PILOT, "soc_proto_v0.3.1_candidate"))

import review_r43 as R  # noqa: E402
import ladder_v031 as ladder  # noqa: E402

OUTPUT_SHA = "e8bbfb8e60e13a3adcf73479c76d8ed05590d30d46b422c37c563295de6e7ef6"


def find_instruction(name):
    """The researcher's verbatim instruction files live in a session scratchpad (outside the repository); locate them
    without hard-coding a user name. Returns None when they are not available."""
    import glob
    roots = [os.environ.get("TEMP", ""), os.environ.get("TMP", "")]
    for r in roots:
        if r:
            hits = glob.glob(os.path.join(r, "claude", "*", "*", "scratchpad", "acceptance", name))
            if hits:
                return hits[0]
    return None


PROTECTED = ("d3b", "soc_proto_v0.3.1_candidate", "soc_d3b_r42", "soc_d3b_r42_results", "soc_decision_r41",
             "soc_proto_v0.3_candidate", "soc_proto_v0.2_proposal", "soc_proto_v0.1")


def tree_hash(path):
    out = {}
    for base, dirs, files in os.walk(path):
        dirs[:] = [d for d in dirs if d != "__pycache__"]
        for f in files:
            p = os.path.join(base, f)
            with open(p, "rb") as fh:
                out[os.path.relpath(p, path)] = hashlib.sha256(fh.read()).hexdigest()
    return out


def read(path):
    with open(path, encoding="utf-8") as fh:
        return fh.read()


def jload(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = R.load()
        cls.b = R.build(cls.data)
        cls.cells = {c["cell"]: c for c in cls.b["cells"]}
        cls.doc = read(R.DOC)


class TestSafety(unittest.TestCase):
    def test_building_changes_nothing_in_the_protected_directories(self):
        before = {d: tree_hash(os.path.join(PILOT, d)) for d in PROTECTED}
        R.build()
        after = {d: tree_hash(os.path.join(PILOT, d)) for d in PROTECTED}
        self.assertEqual(before, after)

    def test_the_single_d3b_record_is_intact(self):
        d3b = os.path.join(PILOT, "d3b")
        outs = [os.path.join(b, f) for b, _, fs in os.walk(d3b) for f in fs if f == "output.json"]
        self.assertEqual(len(outs), 1)
        with open(outs[0], "rb") as fh:
            self.assertEqual(hashlib.sha256(fh.read()).hexdigest(), OUTPUT_SHA)

    def test_the_script_assigns_no_rating(self):
        # every rating in the classification comes from the D3-B output; the script has no rating-producing code
        out = jload(R.OUTPUT)
        want = {"%s:%s" % (a["requirement_id"], R.DIM_SHORT[d]): v for a in out["assessments"] for d, v in a["ratings"].items()}
        got = {c["cell"]: c["rating"] for c in R.build()["cells"]}
        self.assertEqual(want, got)

    def test_no_pycache_was_written(self):
        for base, dirs, _ in os.walk(PKG):
            self.assertNotIn("__pycache__", dirs)


class TestClassification(Base):
    def test_counts(self):
        c = self.b["counts"]
        self.assertEqual((c["cells"], c["rated"], c["abstained"]), (39, 24, 15))
        self.assertEqual(c["by_primary"], {"1": 2, "2": 22, "3": 4, "4": 10, "5": 1})
        self.assertEqual(c["theory_by_subtype"], {"T": 16, "N": 6})

    def test_the_classes_are_the_expected_cells(self):
        by = {}
        for c in self.b["cells"]:
            by.setdefault(c["primary"], []).append(c["cell"])
        self.assertEqual(sorted(by[1]), ["DR08:Me", "DR11:Me"])
        self.assertEqual(sorted(by[3]), ["DR05:M", "DR11:M", "DR13:C", "DR13:M"])
        self.assertEqual(sorted(by[5]), ["DR09:Me"])
        self.assertEqual(sorted(by[4]), sorted("DR%02d:Me" % n for n in (1, 2, 3, 4, 5, 6, 7, 10, 12, 13)))

    def test_every_abstention_is_in_classes_3_to_5_and_no_such_cell_has_a_number(self):
        for c in self.b["cells"]:
            if c["rating"] is None:
                self.assertIn(c["primary"], (3, 4, 5))
            else:
                self.assertIn(c["primary"], (1, 2))

    def test_class_2_cells_cite_no_user_evidence(self):
        for a in self.data["analysis"]["cells"]:
            c = self.cells[a["cell"]]
            if c["primary"] == 2:
                self.assertEqual(a["ev_ids"], [], a["cell"])
                self.assertTrue(a["evidence_text"].startswith("none"), a["cell"])

    def test_class_1_cells_cite_a_goal_value_item(self):
        gv = set(self.b["me_reach"]["goal_value_ids"])
        for a in self.data["analysis"]["cells"]:
            if self.cells[a["cell"]]["primary"] == 1:
                self.assertTrue(set(a["ev_ids"]) and set(a["ev_ids"]) <= gv, a["cell"])

    def test_class_2_basis_matches_the_level(self):
        for c in self.b["cells"]:
            if c["primary"] == 2:
                self.assertEqual(c["subtype"], "N" if c["rating"] == 2 else "T", c["cell"])

    def test_the_matrix_is_the_cells(self):
        text = R.md_matrix(self.b)
        for c in self.b["cells"]:
            code = "%d%s" % (c["primary"], c["subtype"] or "")
            self.assertIn("%s [%s]" % (c["rating"] if c["rating"] is not None else "棄", code), text)


class TestMeaningfulnessEvidence(Base):
    def setUp(self):
        self.r = self.b["me_reach"]

    def test_only_three_goal_value_items_all_in_one_context(self):
        self.assertEqual(self.r["goal_value_ids"], ["E09", "E10", "E15"])
        self.assertEqual(self.r["goal_value_contexts"], ["CTX-SC3"])

    def test_the_ten_abstained_drs_have_no_goal_value_and_share_no_context_with_it(self):
        self.assertEqual(self.r["drs_without_goal_value_in_reach"],
                         ["DR01", "DR02", "DR03", "DR04", "DR05", "DR06", "DR07", "DR10", "DR12", "DR13"])
        for x in self.r["rows"]:
            if x["dr"] in self.r["drs_without_goal_value_in_reach"]:
                self.assertFalse(x["shares_context_with_goal_value"], x["dr"])
            else:
                self.assertTrue(x["shares_context_with_goal_value"], x["dr"])

    def test_borderline_evidence_reach(self):
        self.assertEqual(self.r["borderline_to_drs"], {"E01": ["DR01", "DR02", "DR13"], "E04": ["DR05", "DR13"],
                                                         "E19": ["DR01", "DR02", "DR03", "DR12", "DR13"]})
        self.assertEqual(self.r["drs_with_wish_evidence_E01_E04"], ["DR01", "DR02", "DR05", "DR13"])
        self.assertEqual(self.r["drs_with_any_borderline"], ["DR01", "DR02", "DR03", "DR05", "DR12", "DR13"])
        self.assertEqual(self.r["drs_without_any_borderline"], ["DR04", "DR06", "DR07", "DR10"])

    def test_the_borderline_items_are_not_goal_value_in_the_analyst_coding(self):
        cls = {k: v["class"] for k, v in self.data["cfg_c"]["evidence"].items()}
        for e in R.BORDERLINE:
            self.assertFalse(self.data["cfg_c"]["evidence"][e]["me_eligible"], e)
        self.assertEqual(cls["E01"], "mechanism_preference")
        self.assertEqual(cls["E19"], "recollection_nonindependent")

    def test_unusable_items_are_not_in_the_packet(self):
        ids = {e["evidence_id"] for e in self.data["task"]["inputs"]["evidence"]}
        for e in ("E16", "E17", "E21"):
            self.assertNotIn(e, ids)
        types = {e["evidence_id"]: (e["evidence_type"], e["consent_status"]) for e in self.data["fixture"]["original_evidence"]}
        self.assertEqual(types["E16"][0], "researcher_inference")
        self.assertEqual(types["E21"][0], "researcher_inference")
        self.assertEqual(types["E17"][1], "restricted")

    def test_context_user_goals_are_context_fields_not_evidence(self):
        ctx = self.data["fixture"]["contexts_behaviors"]
        self.assertEqual([c["user_goal"] for c in ctx], ["準備入睡", "放鬆後就寢", "了解作息是否接近自訂目標"])
        ev_ids = {e["evidence_id"] for e in self.data["fixture"]["original_evidence"]}
        self.assertFalse({c["context_id"] for c in ctx} & ev_ids)

    def test_the_importance_field_is_withheld_from_the_soc_packet(self):
        for n in self.data["task"]["inputs"]["linked_needs"]:
            self.assertIsNone(n["importance"])
        self.assertIsNone(self.data["task"]["inputs"]["approved_soc_weights_readonly"])

    def test_case_d_tier_counts(self):
        d = self.b["d_reach"]
        self.assertEqual((d["drs"], d["evidence_items"]), (12, 17))
        self.assertEqual(d["tier_S"], ["DR02", "DR09", "DR10", "DR11"])
        self.assertEqual(d["tier_L"], ["DR01", "DR03", "DR06", "DR07"])
        self.assertEqual(d["tier_C_only"], ["DR04", "DR05", "DR08", "DR12"])
        self.assertEqual(d["goal_value_ids"], ["E02", "E08", "E09", "E14"])
        self.assertEqual(sum(1 for x in self.b["me_reach"]["rows"] if x["goal_value"]), 3)

    def test_case_d_second_output_follows_the_tier_rules_for_meaningfulness(self):
        # analyst coding (not independent): tier S rated 5-6, tier L rated at most 4, context-only abstained
        sys.path.insert(0, os.path.join(PILOT, "soc_decision_r41"))
        try:
            import analysis_r41 as A41
            runs = A41.load_runs()
        except Exception as exc:  # the live runs live in a session scratchpad
            self.skipTest("live D outputs not readable: %s" % exc)
        me = {a["requirement_id"]: a["ratings"]["meaningfulness"] for a in runs["D_a2"]["output"]["assessments"]}
        d = self.b["d_reach"]
        for dr in d["tier_S"]:
            self.assertIn(me[dr], (5, 6), dr)
        for dr in ("DR01", "DR03"):
            self.assertEqual(me[dr], 4, dr)
        for dr in ("DR06", "DR07") + tuple(d["tier_C_only"]):
            self.assertIsNone(me[dr], dr)


class TestLowCells(Base):
    def test_thirteen_cells_six_n_and_seven_t(self):
        low = self.b["low_cells"]
        self.assertEqual(len(low), 13)
        self.assertEqual(sorted(x["cell"] for x in low),
                         sorted(["DR01:C", "DR02:C", "DR03:C", "DR04:C", "DR05:C", "DR06:M", "DR07:M", "DR08:M", "DR09:C",
                                 "DR10:C", "DR10:M", "DR11:C", "DR12:M"]))
        self.assertEqual(sum(1 for x in low if x["basis"] == "N"), 6)
        self.assertEqual(sum(1 for x in low if x["basis"] == "T"), 7)
        for x in low:
            self.assertLessEqual(x["rating"], 3)
            self.assertFalse(x["uses_user_evidence"], x["cell"])

    def test_every_rated_cell_at_three_or_below_is_in_the_list(self):
        rated_low = {c["cell"] for c in self.b["cells"] if c["rating"] is not None and c["rating"] <= 3}
        self.assertEqual(rated_low, {x["cell"] for x in self.b["low_cells"]})

    def test_seven_low_cells_exclude_labelled_content_and_they_are_the_t_cells(self):
        ex = {x["cell"] for x in self.b["low_cells"] if x["excludes_labelled_content"]}
        t = {x["cell"] for x in self.b["low_cells"] if x["basis"] == "T"}
        self.assertEqual(len(ex), 7)
        self.assertEqual(ex, t)

    def test_levels_two_to_four_do_not_depend_on_user_evidence_in_the_ladder(self):
        a = jload(os.path.join(PILOT, "soc_decision_r41", "analysis_r41.json"))["anchor_paths"]
        self.assertEqual((a["C"]["grid_size"], a["M"]["grid_size"]), (768, 1536))
        for dim in ("C", "M"):
            self.assertFalse(a[dim]["levels_2_to_4_depend_on_user_evidence"])
            self.assertEqual(set(a[dim]["evidence_toggle_changes_level"]), {"5->6", "6->5"})
        self.assertEqual(a["Me"]["levels_reachable"], [4, 5, 6])

    def test_a_bound_alone_stays_at_three_even_when_central_and_verified(self):
        self.assertEqual(ladder.level("comprehensibility", {"e": True, "central": True, "verified": True, "u_ids": ["E01"]})[0], 3)
        self.assertEqual(ladder.level("comprehensibility", {"main": ["a"], "central": False, "verified": False})[0], 4)

    def test_documented_absence_is_two_and_one_and_seven_are_never_returned(self):
        self.assertEqual(ladder.level("manageability", {"core_specific": True})[0], 2)
        self.assertEqual(ladder.RESERVED, (1, 7))
        seen = set()
        for dim in ("comprehensibility", "manageability"):
            for main in ([], ["a"], ["a", "b"]):
                for flag in (False, True):
                    seen.add(ladder.level(dim, {"main": main, "types": main, "e": flag, "auto_d": flag, "narrow": flag,
                                                "central": flag, "verified": flag, "open_dep": not flag,
                                                "u_ids": ["E1"] if flag else [], "core_specific": flag})[0])
        self.assertFalse(seen & {1, 7})


def base_attrs(cell):
    """Attributes the rater declared in the cell's tag, mapped to the ladder's inputs."""
    tag = cell["tag"]
    one = lambda k: str(tag.get(k, "0")) == "1"  # noqa: E731
    lst = lambda k: [] if tag.get(k, "-") in ("-", "", "none") else str(tag[k]).split(",")  # noqa: E731
    dim = cell["dim"]
    if dim == "C":
        return {"main": lst("main"), "e": one("e"), "central": one("central"), "verified": one("verified"),
                "open_dep": one("open"), "hyp_only": False, "core_specific": cell["basis"] == "N"}
    if dim == "M":
        return {"types": lst("types"), "e": one("e"), "auto_d": one("auto"), "narrow": one("narrow"),
                "verified": one("verified"), "open_dep": one("open"), "hyp_only": False,
                "core_specific": cell["basis"] == "N"}
    return {"tier": tag.get("tier"), "link": tag.get("link"), "verified": one("verified"), "open_dep": one("open")}


DIM_LONG = {"C": "comprehensibility", "M": "manageability", "Me": "meaningfulness"}


class TestRaterStatedAlternatives(Base):
    """The levels the rater said another reading would give (uncertainties 2-7) are reproduced by the ladder when the
    one attribute in question is changed; the declared attributes reproduce the actual ratings first."""

    def setUp(self):
        self.an = {a["cell"]: a for a in self.data["analysis"]["cells"]}

    def lv(self, cell, **change):
        a = self.an[cell]
        attrs = base_attrs(a)
        attrs.update(change)
        return ladder.level(DIM_LONG[a["dim"]], attrs)[0]

    def test_declared_attributes_reproduce_the_rated_cells(self):
        for cell in ("DR01:C", "DR01:M", "DR03:M", "DR04:C", "DR04:M", "DR05:C", "DR06:M", "DR08:Me", "DR10:C", "DR11:C",
                     "DR11:Me", "DR12:C", "DR09:M", "DR07:C"):
            a = self.an[cell]
            self.assertEqual(self.lv(cell), a["rating"], cell)

    def test_r1_label_covering_the_whole_cap_would_abstain_dr01_m(self):
        self.assertIsNone(self.lv("DR01:M", hyp_only=True))

    def test_r2_pause_state_display_counted_gives_four_for_dr04_c(self):
        self.assertEqual(self.lv("DR04:C", main=["a"], central=False, verified=False, e=True), 4)

    def test_r3_prohibition_not_a_bound_gives_two_and_tone_rule_as_bound_gives_three(self):
        self.assertEqual(self.lv("DR05:C", e=False, core_specific=True), 2)
        self.assertEqual(self.lv("DR11:C", e=False, core_specific=True), 2)
        self.assertEqual(self.lv("DR10:C", e=True), 3)

    def test_r4_dr03_not_narrow_gives_five(self):
        self.assertEqual(self.lv("DR03:M", narrow=False), 5)

    def test_r5_open_dependency_not_blocking_gives_six(self):
        self.assertEqual(self.lv("DR08:Me", open_dep=False), 6)
        self.assertEqual(self.lv("DR11:Me", open_dep=False), 6)

    def test_r6_information_as_resource_gives_three_at_most(self):
        for cell in ("DR06:M", "DR07:M", "DR08:M", "DR12:M"):
            self.assertEqual(self.lv(cell, e=True), 3, cell)

    def test_the_reading_table_lists_exactly_these_alternatives(self):
        for rid, r in R.READINGS.items():
            for cell, alt in r["alt"].items():
                self.assertIn(cell, self.cells, rid)
                self.assertIsNotNone(self.cells[cell]["rating"], cell)
                if alt != "abstain":
                    self.assertNotEqual(alt, self.cells[cell]["rating"], cell)


class TestReadings(Base):
    def test_nine_readings_in_three_groups(self):
        self.assertEqual(sorted(R.READINGS), ["R-%d" % i for i in range(1, 10)])
        groups = {}
        for rid, r in R.READINGS.items():
            groups.setdefault(r["group"], []).append(rid)
        self.assertEqual(groups, {"A": ["R-1", "R-4", "R-8", "R-9"], "B": ["R-2", "R-5"], "C": ["R-3", "R-6", "R-7"]})

    def test_the_readings_match_the_r42_report_titles(self):
        report = read(os.path.join(ROOT, "docs", "SOC_PILOT_D3B_RESULTS_R42_20261112.md"))
        for rid in R.READINGS:
            self.assertIn("| %s |" % rid, report)

    def test_the_r7_cells_are_the_six_with_borderline_evidence(self):
        r7 = sorted(c["cell"] for c in self.b["cells"] if "R-7" in c["decision_dependencies"])
        self.assertEqual(r7, ["DR01:Me", "DR02:Me", "DR03:Me", "DR05:Me", "DR12:Me", "DR13:Me"])


class TestDocument(Base):
    def test_the_document_is_the_rendered_template(self):
        self.assertEqual(self.doc, R.render_doc(self.b))

    def test_generated_files_are_current(self):
        self.assertEqual(jload(R.OUT_JSON), json.loads(json.dumps(self.b)))
        want = "\n".join(["## matrix", "", R.md_matrix(self.b), "", "## cells", "", R.md_cells(self.b), "", "## me_reach", "",
                          R.md_reach(self.b), "", "## low_cells", "", R.md_low(self.b), "", "## readings", "",
                          R.md_readings(self.b), ""])
        self.assertEqual(read(R.OUT_MD), want)

    def test_the_sop_quotes_exist_in_the_sop_file(self):
        self.assertIn("使用者明確表述的目標、價值、重要性及反思參與", R.sop_line(9))
        self.assertIn("不從「情感分類」直接推定意義感分數", R.sop_line(27))
        self.assertIn("不足以評估時合法 abstain", R.sop_line(29))
        self.assertIn("讀取同一筆 DR、其關聯 UR、來源 Evidence 及情境", R.sop_line(26))
        self.assertIn("缺值不得當作 1 或 0", R.sop_line(12))
        self.assertIn("需要案例證據檢視", R.sop_line(16))
        self.assertIn("需要案例證據檢視", R.sop_line(22))
        self.assertIn("詳細範例仍應於試行階段審核核定", R.sop_line(23))
        for phrase in ("使用者明確表述的目標、價值、重要性及反思參與", "SOP 第 9 行", "SOP 第 26 行"):
            self.assertIn(phrase, self.doc)

    def test_the_document_states_the_computed_lists(self):
        r = self.b["me_reach"]
        self.assertIn("、".join(r["drs_without_any_borderline"]), self.doc)
        self.assertIn("、".join(r["drs_with_wish_evidence_E01_E04"]), self.doc)
        self.assertIn("E09、E10、E15", self.doc)
        self.assertIn("CTX-SC3", self.doc)

    def test_the_document_numbers_match_the_counts(self):
        c = self.b["counts"]
        self.assertIn("直接使用者證據 2；證據為本的理論性設計評估 %d（T %d、N %d）；僅設計假設 %d（棄權）；證據不足 %d（棄權）；"
                      "未決方法學決定 %d" % (c["by_primary"]["2"], c["theory_by_subtype"]["T"], c["theory_by_subtype"]["N"],
                                       c["by_primary"]["3"], c["by_primary"]["4"], c["by_primary"]["5"]), self.doc)

    def test_cross_case_numbers_come_from_the_analysis_files(self):
        an = self.data["analysis"]["cross_case"]["labelled_dr_share"]
        self.assertEqual((an["C"]["with_hypothesis_labels"], an["C"]["drs"], an["D"]["with_hypothesis_labels"], an["D"]["drs"]),
                         (12, 13, 1, 12))
        sens = jload(os.path.join(PILOT, "soc_decision_r41", "analysis_r41.json"))["instruction_sensitivity"]
        self.assertEqual((sens["cells"], sens["changed_both_rated"] + sens["abstain_to_rated"]), (36, 15))
        self.assertEqual((sens["c_a1_abstained_cm_cells"], sens["d_a1_abstained_cm_cells"]), (16, 0))
        for phrase in ("12／13", "1／12", "26 個 C、M 格棄 16", "24 格 0 棄權", "36 格中 15 格"):
            self.assertIn(phrase, self.doc)

    def test_five_decisions_and_the_three_way_split_and_the_tests_are_present(self):
        for d in ("D1", "D2", "D3", "D4", "D5"):
            self.assertIn("**%s " % d, self.doc)
        for t in ("T0", "T1", "T2", "T3", "T4", "T5", "T6"):
            self.assertIn("| %s |" % t, self.doc)
        for head in ("方法學澄清", "暫定試行假設", "擬議新規則"):
            self.assertIn(head, self.doc)

    def test_the_document_keeps_the_standing_constraints(self):
        for phrase in ("沒有指派新評分", "沒有核准任何棄權", "沒有改 SOC 權重", "G3 仍被擋住", "所有棄權維持"):
            self.assertIn(phrase, self.doc)
        for bad in ("G3 已通過", "G3 通過了", "已核准評分", "已凍結規程"):
            self.assertNotIn(bad, self.doc)

    def test_the_d3_b_report_still_states_the_figures_this_review_relies_on(self):
        report = read(os.path.join(ROOT, "docs", "SOC_PILOT_D3B_RESULTS_R42_20261112.md"))
        for phrase in ("21 格不同", "37 段引文", "24 個評分中 21 個等於分析者編碼"):
            self.assertIn(phrase, report)
        self.assertIn("D-16 確認依 SOP 原文", read(os.path.join(ROOT, "docs", "ACCEPTANCE_REPORT_20261111.md")))

    def test_the_researcher_quotes_match_the_instruction_files_when_present(self):
        pairs = (("instr_round5.txt", "Do not require direct user statements for every SOC dimension, but do not invent missing evidence."),
                 ("instr_round5.txt", "Preserve abstention where a justified rating is impossible."),
                 ("instr_round8.txt", "D-16: Reject the proposed strict explicit-user-goal requirement."),
                 ("instr_round9.txt", "Verify D-16 against the approved SOP before proposing"))
        for name, quote in pairs:
            path = find_instruction(name)
            if not path:
                self.skipTest("instruction file not available: " + name)
            text = " ".join(read(path).split())
            self.assertIn(quote, text)
        for q in ("Do not require direct user statements for every SOC dimension, but do not invent missing evidence",
                  "Reject the proposed strict explicit-user-goal requirement",
                  "Keep SOC as theory-informed design appraisal with evidence-grounded scoring anchors"):
            self.assertIn(q, self.doc)


class TestRegistryClaims(Base):
    def test_the_rules_the_review_cites_exist_with_the_stated_layer(self):
        reg = jload(os.path.join(PILOT, "soc_proto_v0.3_candidate", "protocol_v0.3_candidate.json"))["rules"]
        by = {r["id"]: r for r in reg}
        self.assertEqual(len(reg), 52)
        for rid in ("P-01", "P-09", "P-13", "P-14", "P-15", "P-17"):
            self.assertEqual(by[rid]["layer"], "PILOT_CANDIDATE", rid)
        for rid in ("M-01", "M-02"):
            self.assertEqual(by[rid]["layer"], "MAS_MECHANISM", rid)
        for rid in ("X-04", "X-05", "X-06", "X-07", "X-08", "X-09", "X-10", "X-11"):
            self.assertEqual(by[rid]["layer"], "NEEDS_AUTHORIZATION", rid)
        for rid in ("S-04", "S-07", "S-08", "S-09"):
            self.assertEqual(by[rid]["layer"], "SMPF_EXISTING", rid)
        self.assertIn("importance and QFD scores do not", by["M-01"]["text"])
        proto = jload(os.path.join(PILOT, "soc_proto_v0.3_candidate", "protocol_v0.3_candidate.json"))
        self.assertIn("preferences, emotions, difficulties, observations and recollections are not goal_value",
                      proto["items"]["meaningfulness"]["goal_value"])

    def test_the_candidate_protocol_flags_stay_false(self):
        p = jload(os.path.join(PILOT, "soc_proto_v0.3.1_candidate", "protocol_v0.3.1_candidate.json"))
        for k in ("validated", "frozen", "applied_to_live_cases", "g3_declared_passed", "scores_promoted_to_official_records",
                  "dr09_resolved"):
            self.assertFalse(p[k], k)


def md_tables(text):
    lines = text.split("\n")
    i = 0
    while i < len(lines):
        if lines[i].startswith("|"):
            j = i
            while j < len(lines) and lines[j].startswith("|"):
                j += 1
            yield i + 1, lines[i:j]
            i = j
        else:
            i += 1


def n_cells(line):
    # GitHub-flavoured markdown splits on every pipe that is not escaped, also inside code spans
    return len(line.strip().replace("\\|", "\x00").strip("|").split("|"))


class TestBothDocuments(unittest.TestCase):
    DOCS = (R.DOC, R.STATUS_DOC)

    def test_every_table_row_has_the_header_width(self):
        for path in self.DOCS:
            for start, rows in md_tables(read(path)):
                width = n_cells(rows[0])
                for k, row in enumerate(rows):
                    self.assertEqual(n_cells(row), width, "%s line %d: %s" % (os.path.basename(path), start + k, row[:80]))

    def test_no_local_user_name_or_path_in_the_documents(self):
        for path in self.DOCS + (R.TEMPLATE,):
            text = read(path)
            for bad in ("YueLiao", "AppData", "C:/Users", "C:\\Users"):
                self.assertNotIn(bad, text, "%s contains %r" % (os.path.basename(path), bad))
            self.assertIsNone(re.search(r"[\w.+-]+@[\w-]+\.[\w.]+", text), os.path.basename(path))

    def test_no_unfilled_template_marker(self):
        for path in self.DOCS:
            self.assertNotIn("{{", read(path))


class TestStatusAuditDocument(unittest.TestCase):
    def setUp(self):
        self.doc = read(R.STATUS_DOC)

    def test_the_five_requested_distinctions_and_the_checklist_are_present(self):
        for head in ("## 1. 已完成且已測試的系統功能", "## 2. 已實作但仍需整合測試的功能", "## 3. 未決方法學決定",
                     "## 4. 剩餘的端到端驗收工作", "## 5. 開始真實資料評估前的要求", "## 6. 異常與不一致", "## 優先完成清單"):
            self.assertIn(head, self.doc)

    def test_each_requested_status_table_has_evidence_blocker_and_next_action_columns(self):
        for head, idx in (("## 1.", 0), ("## 2.", 0), ("## 3.", 0), ("## 4.", 1)):  # section 4 opens with the gate table
            section = self.doc.split(head, 1)[1].split("\n## ", 1)[0]
            table = list(md_tables(section))[idx][1]
            for col in ("證據", "阻礙", "最小下一步"):
                self.assertIn(col, table[0], head)

    def test_arithmetic_of_the_cited_totals(self):
        self.assertEqual(28 + 54 + 83 + 67 + 85 + 76 + 27, 420)
        self.assertEqual(5 + 3 + 4, 12)
        for phrase in ("362", "420", "59 項", "28／54／83／67／85／76／27", "5 通過、3 進行中", "未到達 4"):
            self.assertIn(phrase, self.doc)

    def test_the_standing_statements_are_kept(self):
        for phrase in ("軟體測試通過不等於研究驗證", "沒有 git 寫入", "沒有案例到 G4", "沒有對 live run 執行任何引擎子命令"):
            self.assertIn(phrase, self.doc)

    def test_the_priority_checklist_covers_p0_to_p4(self):
        for p in ("P0", "P1", "P2", "P3", "P4"):
            self.assertIn(p, self.doc.split("## 優先完成清單", 1)[1])

    def test_the_gate_table_is_twelve_cells(self):
        table = next(rows for _, rows in md_tables(self.doc.split("## 4.", 1)[1]))
        body = [r for r in table[2:]]
        self.assertEqual(len(body), 3)
        self.assertEqual(sum(len(r.strip("|").split("|")) - 1 for r in body), 12)


class TestManifest(unittest.TestCase):
    def test_registered_files_and_inputs_match_the_manifest(self):
        m = jload(R.MANIFEST)
        for rel, h in m["registered"].items():
            self.assertEqual(R.sha256(os.path.join(PKG, rel)), h, rel)
        for rel, h in m["inputs_read_only"].items():
            self.assertEqual(R.sha256(os.path.join(ROOT, rel)), h, rel)
        self.assertEqual(set(m["registered"]), set(R.REGISTERED))


if __name__ == "__main__":
    unittest.main()
