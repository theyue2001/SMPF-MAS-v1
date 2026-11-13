"""SOC-PROTO v0.3.2-candidate tests (software tests of a candidate protocol; not research validation).

They check that the candidate protocol file, the goal_value records, the checker and the two documents agree with each
other and with the registered record (classification_r43.json, the single D3-B record, the v0.3.1 manifest), that the
D2 "other reading" levels are reproduced by ladder_v031.level(), and that building and testing touched no registered file.

Run:  PYTHONDONTWRITEBYTECODE=1 PYTHONIOENCODING=utf-8 python -B -m unittest discover -s pilot/soc_proto_v0.3.2_candidate/tests -t pilot/soc_proto_v0.3.2_candidate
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

import goal_value_check as G  # noqa: E402

OUTPUT_SHA = "e8bbfb8e60e13a3adcf73479c76d8ed05590d30d46b422c37c563295de6e7ef6"
DOC = os.path.join(ROOT, "docs", "SOC_V032_CANDIDATE_R45_20261112.md")
DELTA = os.path.join(PKG, "PROTOCOL_v0.3.2_candidate_DELTA.md")
HANDOFF = os.path.join(ROOT, "docs", "HANDOFF_T2_V032_R45_20261112.md")
SUPPLEMENT = os.path.join(ROOT, "docs", "DECISION_REGISTER_SUPPLEMENT.md")
PROTOCOL = os.path.join(PKG, "protocol_v0.3.2_candidate.json")
MANIFEST = os.path.join(PKG, "MANIFEST_v032.json")
MANIFEST_V031 = os.path.join(PILOT, "soc_proto_v0.3.1_candidate", "MANIFEST_v031.json")
MANIFEST_V03 = os.path.join(PILOT, "soc_proto_v0.3_candidate", "MANIFEST_v03.json")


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
    """Every pilot directory except this one, plus the documents this task must not change."""
    snap = {d: tree_hash(os.path.join(PILOT, d)) for d in sorted(os.listdir(PILOT))
            if os.path.isdir(os.path.join(PILOT, d)) and d != "soc_proto_v0.3.2_candidate"}
    snap["docs/DECISION_REGISTER_SUPPLEMENT.md"] = sha(SUPPLEMENT)
    snap["docs/HANDOFF"] = sha(HANDOFF)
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


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.p = jload(PROTOCOL)
        cls.rec = jload(os.path.join(PKG, "goal_value_records_C.json"))
        cls.cls = jload(G.CLASSIFICATION)


class TestFlags(Base):
    def test_version_and_status(self):
        self.assertEqual(self.p["version"], "0.3.2-candidate")
        for w in ("candidate", "未驗證", "未凍結", "未用於任何 live 案例"):
            self.assertIn(w, self.p["status"])

    def test_every_flag_is_false_and_no_execution_is_authorized(self):
        for k in ("validated", "frozen", "applied_to_live_cases", "g3_declared_passed", "scores_promoted_to_official_records",
                  "dr09_resolved"):
            self.assertIs(self.p[k], False, k)
        self.assertEqual(self.p["executions_authorized"], 0)
        self.assertEqual(self.p["llm_runs_in_building"], 0)

    def test_base_protocol_hashes_equal_the_current_v031_files(self):
        b = self.p["base_protocol"]
        self.assertEqual(b["manifest_sha256"], sha(MANIFEST_V031))
        self.assertEqual(b["protocol_json_sha256"], sha(os.path.join(PILOT, "soc_proto_v0.3.1_candidate", b["protocol_json"])))
        self.assertEqual(b["v0.3_manifest_sha256"], sha(MANIFEST_V03))
        self.assertTrue(os.path.isdir(os.path.join(ROOT, b["directory"])))

    def test_researcher_words_are_verbatim_and_match_the_handoff(self):
        d = self.p["researcher_decisions_round45"]
        h = read(HANDOFF)
        self.assertEqual(d["researcher_statement_1"]["verbatim"], "是我push的，你之後可以自己評估")
        self.assertEqual(d["researcher_statement_2"]["verbatim"], "可以，照你建議執行")
        for s in (d["researcher_statement_1"]["verbatim"], d["researcher_statement_2"]["verbatim"], d["main_session_offer"]):
            self.assertIn(s, h)
        for k in ("D2", "D1", "second_E_run_and_UI"):
            self.assertIn(k, d["main_session_assessment_responded_to"])
        self.assertIn("維持", d["main_session_assessment_responded_to"]["D2"])
        self.assertIn("選項 B", d["main_session_assessment_responded_to"]["D1"])
        self.assertIn("維持現狀", d["main_session_assessment_responded_to"]["second_E_run_and_UI"])
        self.assertIn("只有 T2", d["authorized_scope"])
        self.assertTrue(any("DECISION_REGISTER_SUPPLEMENT" in x for x in d["not_authorized"]))

    def test_changes_and_unchanged_lists_exist(self):
        self.assertEqual([c["id"] for c in self.p["changes_from_v031"]], ["D1-B", "D2-maintain", "records"])
        for c in self.p["changes_from_v031"]:
            self.assertTrue(c["ladder_effect"].startswith("none"))
        self.assertTrue(any("DR09 未裁定" in x for x in self.p["unchanged_from_v031"]))
        self.assertTrue(any("1 與 7 保留" in x for x in self.p["unchanged_from_v031"]))


class TestThreeWay(Base):
    def test_three_groups_with_unique_ids(self):
        t = self.p["three_way_classification"]
        self.assertEqual(set(t), {"a_methodological_clarifications", "b_provisional_trial_hypotheses",
                                  "c_proposed_new_rules_not_adopted"})
        ids = [i["id"] for g in t.values() for i in g["items"]]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual([len(t[k]["items"]) for k in sorted(t)], [11, 8, 8])

    def test_the_d1_rule_is_a_clarification_and_wishes_as_importance_is_not_adopted(self):
        t = self.p["three_way_classification"]
        a = {i["id"]: i["text"] for i in t["a_methodological_clarifications"]["items"]}
        c = {i["id"]: i["text"] for i in t["c_proposed_new_rules_not_adopted"]["items"]}
        self.assertIn("逐則判斷", a["C7"])
        self.assertIn("研究者推論", a["C8"])
        self.assertIn("k_i", a["C9"])
        self.assertIn("願望或暗示意圖", c["N4"])
        self.assertIn("k_i", c["N5"])
        self.assertIn("強制棄權門檻", c["N6"])

    def test_r33_and_r2b_and_the_register_are_provisional_not_clarifications(self):
        b = " ".join(i["text"] for i in self.p["three_way_classification"]["b_provisional_trial_hypotheses"]["items"])
        for w in ("R2-B", "R3.3", "R-3", "R-2", "R-6", "R-5", "1 與 7 保留"):
            self.assertIn(w, b)


class TestRecordsFile(Base):
    def test_the_six_records(self):
        by = {r["evidence_id"]: r for r in self.rec["records"]}
        self.assertEqual(sorted(by), ["E01", "E04", "E09", "E10", "E15", "E19"])
        for e in ("E01", "E04", "E19"):
            self.assertEqual(by[e]["judgement"], "unadjudicated")
            self.assertIsNone(by[e]["adjudication"])
            self.assertEqual(by[e]["explicitly_states"], "none")
            self.assertTrue(by[e]["a2_listed_category"])
            self.assertTrue(by[e]["candidate_reading"].strip())
        for e in ("E09", "E10", "E15"):
            self.assertEqual(by[e]["judgement"], "goal_value")
            self.assertIn(by[e]["explicitly_states"], G.STATES_EXPLICIT)
            self.assertFalse(by[e]["a2_listed_category"])
        self.assertTrue(all(r["proposed_by"] == "analyst" for r in self.rec["records"]))

    def test_marked_as_analyst_coding_not_independent(self):
        self.assertIn("分析者編碼", self.rec["coding_note"])
        self.assertIn("非獨立", self.rec["coding_note"])
        self.assertIn("candidate", self.rec["status"])

    def test_the_file_validates_with_no_finding(self):
        self.assertEqual(G.validate(self.rec, "C"), [])

    def test_quotes_equal_the_case_evidence_text(self):
        fix = G.fixture_evidence("C")
        for r in self.rec["records"]:
            self.assertEqual(r["quote"], fix[r["evidence_id"]]["text"])

    def test_reasons_do_not_invent_user_motives(self):
        # the three unadjudicated reasons cite R43/R44 and say the researcher decides
        for r in self.rec["records"]:
            if r["judgement"] == "unadjudicated":
                self.assertIn("研究者", r["reason"])
                self.assertIn("R43", r["reason"])

    def test_d_records_are_a_documented_todo(self):
        self.assertFalse(os.path.exists(os.path.join(PKG, "goal_value_records_D.json")))
        self.assertIsNone(self.p["goal_value_records"]["D"])
        self.assertIn("T4", self.p["d_records"])
        self.assertIn("新的分析者判斷", self.p["d_records"])


class TestValidation(Base):
    def doc_with(self, mutate):
        d = copy.deepcopy(self.rec)
        mutate(d)
        return d

    def rules(self, d):
        return sorted({f["rule"] for f in G.failures(G.validate(d, "C"))})

    def one(self, doc, ev):
        return next(r for r in doc["records"] if r["evidence_id"] == ev)

    def adj(self, judgement="goal_value"):
        return {"record_id": "ADJ-TEST-1", "date": "2026-11-13", "decided_by": "researcher",
                "verbatim_text": "(test text, not a real ruling)", "judgement": judgement}

    def test_rule_ids_in_the_protocol_equal_the_checker(self):
        self.assertEqual([r["id"] for r in self.p["validation_rules"]], list(G.RULES))
        self.assertEqual({r["id"] for r in self.p["validation_rules"] if r["level"] == "warn"}, {"GV-STATE-MISMATCH"})

    def test_record_fields_and_enums_in_the_protocol_equal_the_checker(self):
        f = self.p["record_fields"]
        self.assertEqual(tuple(f["required"]), G.REQUIRED)
        self.assertEqual(tuple(f["enums"]["explicitly_states"]), G.STATES)
        self.assertEqual(tuple(f["enums"]["judgement"]), G.JUDGEMENTS)
        self.assertEqual(tuple(f["enums"]["proposed_by"]), G.PROPOSERS)
        self.assertEqual(tuple(f["enums"]["statement_type"]), G.STATEMENT_TYPES)

    def test_missing_field_and_bad_enum(self):
        d = self.doc_with(lambda d: self.one(d, "E09").pop("reason"))
        self.assertEqual(self.rules(d), ["GV-FIELDS"])
        d = self.doc_with(lambda d: self.one(d, "E09").update(judgement="maybe"))
        self.assertIn("GV-FIELDS", self.rules(d))
        d = self.doc_with(lambda d: self.one(d, "E09").update(proposed_by="researcher"))
        self.assertIn("GV-FIELDS", self.rules(d))

    def test_quote_must_be_verbatim(self):
        d = self.doc_with(lambda d: self.one(d, "E10").update(quote=self.one(d, "E10")["quote"][:-1]))
        self.assertEqual(self.rules(d), ["GV-QUOTE"])
        d = self.doc_with(lambda d: self.one(d, "E10").update(evidence_id="E99"))
        self.assertIn("GV-QUOTE", self.rules(d))

    def test_a_record_without_a_reason_fails(self):
        for blank in ("", "   "):
            d = self.doc_with(lambda d: self.one(d, "E09").update(reason=blank))
            self.assertIn("GV-REASON", self.rules(d))

    def test_goal_value_needs_an_explicit_statement(self):
        d = self.doc_with(lambda d: self.one(d, "E09").update(explicitly_states="none"))
        self.assertEqual(self.rules(d), ["GV-GOAL-STATES"])

    def test_class_must_match_and_a2_classes_must_be_flagged(self):
        d = self.doc_with(lambda d: self.one(d, "E09").update(source_class="emotion", a2_listed_category=True))
        self.assertIn("GV-CLASS", self.rules(d))
        d = self.doc_with(lambda d: self.one(d, "E01").update(a2_listed_category=False))
        self.assertIn("GV-CLASS", self.rules(d))

    def test_an_a2_listed_item_becomes_goal_value_only_with_a_researcher_ruling(self):
        def no_ruling(d):
            self.one(d, "E01").update(judgement="goal_value", explicitly_states="goal")
        self.assertEqual(self.rules(self.doc_with(no_ruling)), ["GV-A2-ADJ"])

        def with_ruling(d):
            self.one(d, "E01").update(judgement="goal_value", explicitly_states="goal", adjudication=self.adj())
            self.one(d, "E01").pop("candidate_reading")
        d = self.doc_with(with_ruling)
        self.assertEqual(G.failures(G.validate(d, "C")), [])
        self.assertIn("E01", G.effective_goal_value(d, "C"))

    def test_rater_or_analyst_proposal_cannot_change_an_unadjudicated_item(self):
        for who in ("analyst", "rater"):
            def f(d, who=who):
                self.one(d, "E04").update(judgement="goal_value", explicitly_states="goal", proposed_by=who)
            self.assertIn("GV-A2-ADJ", self.rules(self.doc_with(f)))

    def test_adjudication_form(self):
        def base(d, **kw):
            a = self.adj()
            a.update(kw)
            self.one(d, "E01").update(judgement="goal_value", explicitly_states="goal", adjudication=a)
        for kw in ({"decided_by": "analyst"}, {"date": "13/11/2026"}, {"verbatim_text": " "}, {"judgement": "not_goal_value"},
                   {"record_id": ""}):
            d = self.doc_with(lambda d, kw=kw: base(d, **kw))
            self.assertIn("GV-ADJ-FORM", self.rules(d), kw)

    def test_unadjudicated_rules(self):
        d = self.doc_with(lambda d: self.one(d, "E01").pop("candidate_reading"))
        self.assertEqual(self.rules(d), ["GV-UNADJ"])
        d = self.doc_with(lambda d: self.one(d, "E01").update(adjudication=self.adj("not_goal_value")))
        self.assertIn("GV-UNADJ", self.rules(d))

    def test_researcher_inference_context_field_and_withdrawn_consent_are_never_goal_value(self):
        fix = G.fixture_evidence("C")

        def add(ev, stype, cls):
            def f(d):
                d["records"].append({"case": "C", "evidence_id": ev, "quote": fix[ev]["text"], "source_class": cls,
                                     "statement_type": stype, "explicitly_states": "goal", "judgement": "goal_value",
                                     "reason": "test only", "proposed_by": "analyst", "adjudication": self.adj(),
                                     "a2_listed_category": False})
            return f
        for ev, stype, cls in (("E16", "researcher_inference", "researcher_inference"),
                               ("E21", "researcher_inference", "researcher_inference"),
                               ("E17", "withdrawn_consent", "quote")):
            self.assertIn("GV-NONUSER", self.rules(self.doc_with(add(ev, stype, cls))), ev)
        d = self.doc_with(lambda d: self.one(d, "E09").update(statement_type="context_field"))
        self.assertEqual(self.rules(d), ["GV-NONUSER"])

    def test_duplicates_and_coverage(self):
        d = self.doc_with(lambda d: d["records"].append(copy.deepcopy(self.one(d, "E09"))))
        self.assertEqual(self.rules(d), ["GV-DUP"])
        d = self.doc_with(lambda d: d["records"].remove(self.one(d, "E10")))
        self.assertEqual(self.rules(d), ["GV-COVERAGE"])

    def test_state_mismatch_is_only_a_warning(self):
        d = self.doc_with(lambda d: self.one(d, "E04").update(explicitly_states="goal"))
        f = G.validate(d, "C")
        self.assertEqual(G.failures(f), [])
        self.assertEqual([x["rule"] for x in f], ["GV-STATE-MISMATCH"])

    def test_not_goal_value_default_record_is_valid(self):
        def f(d):
            r = self.one(d, "E01")
            r.update(judgement="not_goal_value")
            r.pop("candidate_reading")
        self.assertEqual(G.validate(self.doc_with(f), "C"), [])

    def test_invalid_records_cannot_feed_the_accessibility_computation(self):
        d = self.doc_with(lambda d: self.one(d, "E09").update(explicitly_states="none"))
        with self.assertRaises(ValueError):
            G.effective_goal_value(d, "C")


class TestEffectOnCaseC(Base):
    def test_zero_cells_change_against_the_registered_classification(self):
        r = G.compare_with_r43(self.rec)
        self.assertEqual(r["cells"], 39)
        self.assertEqual(r["cells_changed"], 0)
        self.assertEqual(r["changed"], [])
        self.assertEqual({row["cell"] for row in r["rows"]}, {c["cell"] for c in self.cls["cells"]})

    def test_goal_value_set_and_meaningfulness_cells(self):
        r = G.compare_with_r43(self.rec)
        self.assertEqual(r["goal_value_ids"], ["E09", "E10", "E15"])
        self.assertEqual(r["me_rated_drs_in_record"], ["DR08", "DR11"])
        self.assertEqual(r["me_ratings_in_record"], {"DR08": 5, "DR11": 5})
        self.assertEqual(r["me_assessable_drs_v032"], ["DR08", "DR11"])
        self.assertEqual(r["me_needs_resolution_v032"], ["DR09"])
        self.assertEqual(len(r["me_no_goal_value_v032"]), 10)
        self.assertEqual(r["me_abstained_cells"], 11)       # 10 insufficient evidence + DR09 unresolved
        self.assertEqual(r["all_dimensions_rated_drs"], ["DR08"])

    def test_the_record_totals_are_still_24_rated_and_15_abstained(self):
        self.assertEqual(self.cls["counts"]["rated"], 24)
        self.assertEqual(self.cls["counts"]["abstained"], 15)

    def test_the_effect_block_in_the_protocol_equals_the_computed_effect(self):
        r, e = G.compare_with_r43(self.rec), self.p["effect"]
        self.assertEqual(e["cells_changed"], r["cells_changed"])
        self.assertEqual(e["goal_value_ids"], r["goal_value_ids"])
        self.assertEqual(e["me_rated_drs_in_record"], r["me_rated_drs_in_record"])
        self.assertEqual(e["me_abstained_cells"], r["me_abstained_cells"])
        self.assertEqual(e["me_no_goal_value_drs"], r["me_no_goal_value_v032"])
        self.assertEqual(e["me_needs_resolution_drs"], r["me_needs_resolution_v032"])

    def test_unadjudicated_items_count_as_absent(self):
        ids = G.effective_goal_value(self.rec, "C")
        for e in ("E01", "E04", "E19"):
            self.assertNotIn(e, ids)
        self.assertEqual(sorted(G.accessible_drs(ids)), ["DR08", "DR09", "DR11"])

    def test_dr09_stays_unresolved(self):
        adjs = G.check_v031.load_adjudications()
        self.assertIsNone(G.check_v031.ruling(adjs, "C", "DR09"))
        self.assertEqual(G.me_status(G.effective_goal_value(self.rec, "C"))["DR09"], "needs_resolution")
        self.assertIs(self.p["dr09_resolved"], False)

    def test_what_if_numbers_and_labels(self):
        w = G.what_if(self.rec)
        self.assertEqual(w["E01+E04"]["newly_accessible_drs"], ["DR01", "DR02", "DR05", "DR13"])
        self.assertEqual(w["E01+E04+E19"]["newly_accessible_drs"], ["DR01", "DR02", "DR03", "DR05", "DR12", "DR13"])
        self.assertEqual((w["E01+E04"]["count"], w["E01+E04+E19"]["count"]), (4, 6))
        for v in w.values():
            self.assertIs(v["what_if_not_adopted"], True)
            self.assertIs(v["is_a_rating"], False)
            for dr in ("DR04", "DR06", "DR07", "DR10"):
                self.assertNotIn(dr, v["newly_accessible_drs"])
        self.assertEqual(self.p["what_if_not_adopted"]["E01+E04"], w["E01+E04"]["newly_accessible_drs"])
        self.assertEqual(self.p["what_if_not_adopted"]["E01+E04+E19"], w["E01+E04+E19"]["newly_accessible_drs"])

    def test_what_if_does_not_change_the_stored_records(self):
        before = sha(os.path.join(PKG, "goal_value_records_C.json"))
        G.what_if()
        self.assertEqual(sha(os.path.join(PKG, "goal_value_records_C.json")), before)

    def test_a_real_ruling_would_move_accessibility_the_same_way_as_the_what_if(self):
        d = copy.deepcopy(self.rec)
        for e in ("E01", "E04"):
            r = next(x for x in d["records"] if x["evidence_id"] == e)
            r.update(judgement="goal_value", explicitly_states="goal", adjudication={
                "record_id": "ADJ-TEST-" + e, "date": "2026-11-13", "decided_by": "researcher",
                "verbatim_text": "(test text, not a real ruling)", "judgement": "goal_value"})
            r.pop("candidate_reading")
        acc = set(G.accessible_drs(G.effective_goal_value(d, "C")))
        self.assertEqual(sorted(acc - {"DR08", "DR09", "DR11"}), ["DR01", "DR02", "DR05", "DR13"])


class TestRegister(Base):
    def setUp(self):
        self.imp = G.register_impacts(self.p)
        self.items = {i["id"]: i for i in self.p["interpretation_register"]}

    def test_the_six_items_are_provisional_and_maintained(self):
        self.assertEqual(sorted(self.items), sorted(["R-3", "R-2", "R-6", "R-5", "R2-B", "R3.3"]))
        for i in self.items.values():
            self.assertIn("本試行的暫定解釋", i["status"])
            self.assertIn("未驗證", i["status"])
            self.assertIn("未凍結", i["status"])
            self.assertIn("不入 SOP", i["status"])
            self.assertEqual(i["d2_decision"], "維持")
            self.assertTrue(i["definition"].strip() and i["source"].strip() and i["open_question"].strip())

    def test_declared_attributes_reproduce_the_rated_cells(self):
        for rid, v in self.imp.items():
            for row in v["cells"]:
                self.assertEqual(row["ladder_now"], row["rating_in_record"], (rid, row["cell"]))

    def test_alternative_levels_are_reproduced_by_the_ladder_not_typed(self):
        for item in self.p["interpretation_register"]:
            for alt, row in zip(item["alternatives"], self.imp[item["id"]]["cells"]):
                self.assertEqual(alt["cell"], row["cell"])
                self.assertEqual(alt["alt_level"], row["ladder_alt"], (item["id"], alt["cell"]))

    def test_the_d3b_rater_stated_alternatives(self):
        # R43 section 4, rater uncertainties 2-7: the same numbers, now from the v0.3.2 register
        got = {row["cell"]: row["ladder_alt"] for v in self.imp.values() for row in v["cells"] if row["differs"]}
        self.assertEqual(got, {"DR05:C": 2, "DR11:C": 2, "DR10:C": 3, "DR04:C": 4, "DR06:M": 3, "DR07:M": 3, "DR08:M": 3,
                               "DR12:M": 3, "DR08:Me": 6, "DR11:Me": 6})

    def test_impact_is_one_level_at_most_and_counts(self):
        self.assertEqual({k: v["cells_changed"] for k, v in self.imp.items()},
                         {"R-3": 3, "R-2": 1, "R-6": 4, "R-5": 2, "R2-B": 0, "R3.3": 0})
        for v in self.imp.values():
            self.assertLessEqual(v["max_abs_delta"], 1)

    def test_r33_is_audit_only_no_cell_depends_on_the_checked_list(self):
        rows = self.imp["R3.3"]["cells"]
        self.assertEqual(len(rows), 6)
        for r in rows:
            self.assertEqual(r["ladder_now"], 2)
            self.assertEqual(r["ladder_alt"], 2)
        self.assertIn("不是強制棄權門檻", self.items["R3.3"]["definition"])

    def test_r2b_was_never_used_on_the_current_data(self):
        self.assertEqual(G.informational_e_cells(), [])
        self.assertEqual(self.items["R2-B"]["alternatives"], [])
        self.assertIn("e 單獨最高 3 級", self.items["R2-B"]["definition"])

    def test_r6_stays_open_for_the_researcher_and_r5_waits_for_blind_coding(self):
        self.assertIn("研究者確認", self.items["R-6"]["open_question"])
        self.assertIn("T1", self.items["R-5"]["open_question"])

    def test_r3_and_r2_definitions_follow_r43(self):
        self.assertIn("對系統行為或內容的限制算", self.items["R-3"]["definition"])
        self.assertIn("用語風格不算", self.items["R-3"]["definition"])
        self.assertIn("項目", self.items["R-2"]["definition"])


class TestSafety(Base):
    def test_the_single_d3b_record_is_intact(self):
        outs = [os.path.join(b, f) for b, _, fs in os.walk(os.path.join(PILOT, "d3b")) for f in fs if f == "output.json"]
        self.assertEqual(len(outs), 1)
        self.assertEqual(sha(outs[0]), OUTPUT_SHA)

    def test_registered_v031_files_still_match_their_manifest(self):
        m = jload(MANIFEST_V031)
        for rel, h in m["files"].items():
            self.assertEqual(sha(os.path.join(PILOT, "soc_proto_v0.3.1_candidate", rel)), h, rel)

    def test_functions_change_no_protected_file(self):
        before = protected_snapshot()
        G.compare_with_r43(self.rec)
        G.what_if(self.rec)
        G.register_impacts(self.p)
        G.validate(self.rec, "C")
        self.assertEqual(protected_snapshot(), before)
        self.assertEqual(protected_snapshot(), SNAPSHOT_BEFORE)

    def test_the_supplement_was_not_written_and_the_package_docs_were_not_touched(self):
        s = read(SUPPLEMENT)
        for w in ("v0.3.2", "R45", "第 45 輪"):
            self.assertNotIn(w, s)

    def test_no_pycache_anywhere_under_pilot(self):
        for base, dirs, _ in os.walk(PILOT):
            self.assertNotIn("__pycache__", dirs, base)

    def test_only_new_files_in_this_package(self):
        names = sorted(os.path.relpath(os.path.join(b, f), PKG).replace("\\", "/") for b, _, fs in os.walk(PKG) for f in fs)
        self.assertEqual(names, ["MANIFEST_v032.json", "PROTOCOL_v0.3.2_candidate_DELTA.md", "goal_value_check.py",
                                 "goal_value_records_C.json", "protocol_v0.3.2_candidate.json", "tests/__init__.py",
                                 "tests/test_v032.py"])

    def test_manifest_matches_the_files(self):
        m = jload(MANIFEST)
        self.assertEqual(m["base_manifest"]["sha256"], sha(MANIFEST_V031))
        self.assertEqual(m["base_manifest"]["path"], "pilot/soc_proto_v0.3.1_candidate/MANIFEST_v031.json")
        self.assertEqual(sorted(m["files"]), ["PROTOCOL_v0.3.2_candidate_DELTA.md", "goal_value_check.py",
                                              "goal_value_records_C.json", "protocol_v0.3.2_candidate.json",
                                              "tests/__init__.py", "tests/test_v032.py"])
        for rel, h in m["files"].items():
            self.assertEqual(sha(os.path.join(PKG, rel)), h, rel)
        for k in ("validated", "frozen", "applied_to_live_cases", "dr09_resolved"):
            self.assertIs(m[k], False)
        self.assertEqual(m["executions_authorized"], 0)


class TestCode(unittest.TestCase):
    FILES = ("goal_value_check.py", os.path.join("tests", "test_v032.py"))
    FORBIDDEN_IMPORTS = ("smpf_mas", "subprocess", "socket", "urllib", "http", "requests", "ftplib", "smtplib")

    def imports(self, rel):
        tree = ast.parse(read(os.path.join(PKG, rel)))
        out = set()
        for n in ast.walk(tree):
            if isinstance(n, ast.Import):
                out |= {a.name.split(".")[0] for a in n.names}
            elif isinstance(n, ast.ImportFrom) and n.module:
                out.add(n.module.split(".")[0])
        return out

    def test_no_engine_network_or_process_imports(self):
        for rel in self.FILES:
            self.assertEqual(self.imports(rel) & set(self.FORBIDDEN_IMPORTS), set(), rel)

    def test_the_checker_writes_nothing_and_runs_no_command(self):
        src = read(os.path.join(PKG, "goal_value_check.py"))
        self.assertIsNone(re.search(r"open\([^)]*[\"'][wax+]", src))
        for w in (".write(", "os.system", "popen", "os.remove", "shutil", "os.rename", ".unlink("):
            self.assertNotIn(w, src)

    def test_no_llm_or_api_client_is_referenced(self):
        src = read(os.path.join(PKG, "goal_value_check.py")).lower()
        for w in ("anthropic", "openai", "api_key"):
            self.assertNotIn(w, src)


class TestDocuments(unittest.TestCase):
    def test_tables_have_consistent_columns(self):
        for path in (DOC, DELTA):
            text = read(path)
            blocks = table_blocks(text)
            self.assertTrue(blocks, path)
            for b in blocks:
                n = b[0].count("|")
                for line in b:
                    self.assertEqual(line.count("|"), n, (os.path.basename(path), line[:60]))

    def test_no_personal_data_in_any_new_file(self):
        bad = ("Yue" + "Liao", "mica" + "dat", "C:" + "\\Users", "C:/" + "Users", "App" + "Data")
        email = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
        paths = [DOC, DELTA] + [os.path.join(PKG, f) for f in os.listdir(PKG) if os.path.isfile(os.path.join(PKG, f))]
        paths.append(os.path.join(HERE, "test_v032.py"))
        for p in paths:
            text = read(p)
            for w in bad:
                self.assertNotIn(w, text, (os.path.basename(p), w))
            self.assertIsNone(email.search(text), os.path.basename(p))

    def test_report_states_the_conclusion_and_what_was_not_done(self):
        t = read(DOC)
        for w in ("0 格改變", "候選", "未驗證", "未凍結", "DR01、DR02、DR05、DR13", "DR03、DR12", "what_if_not_adopted",
                  "方法學澄清", "暫定試行假設", "擬議新規則", "T0", "T1", "X-04", "T4", "分析者編碼", "非獨立",
                  "DECISION_REGISTER_SUPPLEMENT", "附錄"):
            self.assertIn(w, t, w)
        self.assertIn("goal_value_records_D", t)
        for w in ("沒有跑 LLM", "沒有任何 git 寫入"):
            self.assertIn(w, t)

    def test_report_register_numbers_equal_the_ladder(self):
        t = read(DOC)
        imp = G.register_impacts()
        for rid, v in imp.items():
            for row in v["cells"]:
                if row["differs"]:
                    self.assertIn(row["cell"], t)
        for pair in ("DR05:C", "DR10:C", "DR04:C", "DR08:Me"):
            self.assertIn(pair, t)

    def test_delta_mentions_both_decisions_and_the_hash(self):
        t = read(DELTA)
        for w in ("D1", "D2", "unadjudicated", "GV-A2-ADJ", "GV-NONUSER", "f75f29e8ae219a5527dced41f701fd634b4e8e183d6c6e692f1b68c73813af22",
                  "是我push的，你之後可以自己評估", "可以，照你建議執行"):
            self.assertIn(w, t, w)


if __name__ == "__main__":
    unittest.main()
