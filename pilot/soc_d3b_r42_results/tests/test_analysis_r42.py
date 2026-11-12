"""Tests of analysis_r42.py on SYNTHETIC outputs only (a rater that follows the ladder exactly). No LLM, no run write, no pilot/d3b.

Run:  python -B -m unittest discover -s pilot/soc_d3b_r42_results/tests -t pilot/soc_d3b_r42_results
"""
import ast
import copy
import json
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
PKG = os.path.dirname(HERE)
PILOT = os.path.dirname(PKG)
sys.path.insert(0, PKG)
import analysis_r42 as an  # noqa: E402

chk, ladder = an.chk, an.ladder
DIMS, SHORT = an.DIMS, an.SHORT
try:
    RUNS = an.an41.load_runs()
    LIVE_OK = True
except FileNotFoundError:
    RUNS, LIVE_OK = None, False
CRIT_OK = os.path.exists(an.CRIT)
needs = unittest.skipUnless(LIVE_OK and CRIT_OK, "live run files or the R42 criteria are absent")
NOTES = os.path.join(PILOT, "soc_proto_v0.3.1_candidate", "D3B_revision_notes_v0.3.1.txt")

ABSTAIN_REASON = {"hypothesis_only": "hypothesis_only", "absence_not_documented": "absence_not_documented",
                  "no_goal_value": "no_goal_value", "no_goal_evidence_or_object_mismatch": "no_goal_value",
                  "partial_link_needs_resolution": "needs_resolution", "conflict_needs_resolution": "unresolved_conflict",
                  "context_only_needs_adjudication": "needs_adjudication"}


def ideal_output(packet, with_labels=True):
    coding, cfg, adjs = chk.load_coding("C"), chk.load_cfg("C"), chk.load_adjudications()
    asm = []
    for dr in packet["inputs"]["approved_requirements"]:
        rid = dr["requirement_id"]
        ratings, parts = {}, []
        for dim in DIMS:
            a = chk.attrs_from_coding(coding, cfg, rid, dim, adjs, "C")
            lv, why = ladder.level(dim, a)
            s = SHORT[dim]
            head = f"{s}: EVIDENCE: none. APPRAISAL: synthetic appraisal of {rid}. " if with_labels else ""
            if lv is None:
                ratings[dim] = None
                parts.append(f"{head}[SOC-{s} abstain reason={ABSTAIN_REASON.get(why, 'other')}]")
                continue
            ratings[dim] = lv
            basis = "U" if (lv == 6 or dim == "meaningfulness") else ("N" if lv == 2 else "T")
            if dim == "comprehensibility":
                tag = (f"[SOC-C basis={basis} ev= main={''.join(a['main']) or '-'} central={int(a['central'])} verified={int(a['verified'])} "
                       f"open={int(a['open_dep'])} e={int(a['e'])} hyp={int(a['hyp_only'])}" + (" checked=abcfe]" if basis == "N" else "]"))
            elif dim == "manageability":
                tag = (f"[SOC-M basis={basis} ev= types={''.join(a['types']) or '-'} narrow={int(a['narrow'])} verified={int(a['verified'])} "
                       f"open={int(a['open_dep'])} e={int(a['e'])} efunc={'access' if a['e'] else 'none'} auto={int(a['auto_d'])} hyp={int(a['hyp_only'])}"
                       + (" checked=abcdeA]" if basis == "N" else "]"))
            else:
                goal = cfg["drs"][rid]["own_goal_evidence"] or cfg["drs"][rid]["goal_evidence_own_or_linked"]
                tag = (f"[SOC-Me basis=U ev={','.join(goal)} tier={a['tier']} link={a['link']} verified={int(a['verified'])} "
                       f"open={int(a['open_dep'])} adj=none]")
            parts.append(head + tag)
        asm.append({"case_id": packet["case_id"], "requirement_id": rid, "evidence_ids": list(dr["evidence_ids"]), "ratings": ratings,
                    "status": "abstain" if any(v is None for v in ratings.values()) else "proposed",
                    "system_level_rationale": " ".join(parts)})
    return {"case_id": packet["case_id"], "uncertainties": [], "conflicts": [], "status": "needs_review", "assessments": asm}


class TestHelpers(unittest.TestCase):
    def test_segments_split_text_before_each_tag(self):
        t = "C: EVIDENCE: E01 says x. APPRAISAL: the DR clause y. [SOC-C basis=T ev=E01] M: EVIDENCE: none. APPRAISAL: z. [SOC-M abstain reason=other]"
        s = an.segments(t)
        self.assertEqual([x[0] for x in s], ["C", "M"])
        self.assertIn("E01 says x", s[0][2])
        self.assertNotIn("E01 says x", s[1][2])
        ev, ap = an.split_ea(s[0][2])
        self.assertEqual(ev, "E01 says x.")
        self.assertTrue(ap.startswith("the DR clause y"))
        self.assertEqual(an.split_ea("no labels"), (None, None))

    def test_quote_screen_marks_verbatim_and_not_verbatim(self):
        corpus = [("DR DR01", "使用者自行設定每晚最多提醒次數；系統不得超過"), ("evidence E01", "我希望自己決定一晚最多提醒幾次")]
        r = an.quote_screen("引用「每晚最多提醒次數」與「完全不存在的句子在這裡」", corpus)
        self.assertEqual([x["verbatim"] for x in r], [True, False])
        self.assertEqual(r[0]["found_in"], ["DR DR01"])

    def test_quote_screen_accepts_a_quote_shortened_with_an_ellipsis_when_every_piece_is_verbatim(self):
        corpus = [("DR DR01", "設定頁提供欄位，由使用者自行設定；驗證：設定上限為 N 後，記錄任一晚送出的提醒數 ≤ N。")]
        r = an.quote_screen("引用「設定上限為 N 後…≤ N」與「設定上限為 N 後…不存在的片段在這裡」", corpus)
        self.assertEqual([(x["verbatim"], x["elided"]) for x in r], [(True, True), (False, False)])
        s = an.quotes_summary([{"cell": "X", "quotes": r}])
        self.assertEqual((s["quoted_spans"], s["verbatim_in_packet"], s["of_which_shortened_with_an_ellipsis"]), (2, 1, 1))
        self.assertEqual(s["not_found_verbatim"], [{"cell": "X", "quote": r[1]["quote"]}])

    def test_h1_screen_handles_an_ellipsis_quote_that_spans_labelled_and_plain_text(self):
        text = "系統每晚最多提醒一次（設定頁屬暫定設計假設，待確認）；系統不得超過該上限。"
        packet = {"inputs": {"approved_requirements": [{"requirement_id": "DR01", "requirement_text": text}]}}
        q = an.quote_screen("「系統每晚最多提醒一次…系統不得超過該上限」", [("DR DR01", text)])
        r = an.h1_screen([{"cell": "DR01:C", "dr": "DR01", "dim": "C", "rating": 3, "quotes": q}], packet)[0]
        self.assertEqual((r["dr_quotes_outside_labels"], r["dr_quotes_inside_labels"], r["needs_human_reading"]), (1, [], False))

    def test_vs_legacy_classifies_every_cell_once(self):
        rows = [{"cell": "A:C", "legacy": 5, "rating": 5}, {"cell": "A:M", "legacy": 5, "rating": 4}, {"cell": "A:Me", "legacy": None, "rating": 4},
                {"cell": "B:C", "legacy": 6, "rating": None}, {"cell": "B:M", "legacy": None, "rating": None}]
        v = an.vs_legacy(rows)
        self.assertEqual(v["counts"], {"same": 2, "rated_to_other_level": 1, "abstain_to_rated": 1, "rated_to_abstain": 1})
        self.assertEqual(v["rated_to_other_level"][0]["delta"], -1)

    def test_h1_screen_separates_quotes_inside_and_outside_labelled_assumptions(self):
        text = "系統每晚最多提醒一次（設定頁屬暫定設計假設，待確認）；系統不得超過該上限。"
        packet = {"inputs": {"approved_requirements": [{"requirement_id": "DR01", "requirement_text": text}]}}
        rows = [{"cell": "DR01:M", "dr": "DR01", "dim": "M", "rating": 5,
                 "quotes": [{"quote": "設定頁屬暫定設計假設", "found_in": ["DR DR01"], "verbatim": True},
                            {"quote": "系統不得超過該上限", "found_in": ["DR DR01"], "verbatim": True},
                            {"quote": "不在任何地方的一句話在此", "found_in": [], "verbatim": False}]},
                {"cell": "DR01:C", "dr": "DR01", "dim": "C", "rating": 3,
                 "quotes": [{"quote": "設定頁屬暫定設計假設", "found_in": ["DR DR01"], "verbatim": True}]},
                {"cell": "DR01:Me", "dr": "DR01", "dim": "Me", "rating": 4, "quotes": []},
                {"cell": "DR02:C", "dr": "DR01", "dim": "C", "rating": None, "quotes": []}]
        r = {x["cell"]: x for x in an.h1_screen(rows, packet)}
        self.assertEqual(set(r), {"DR01:M", "DR01:C"})
        self.assertEqual(r["DR01:M"]["dr_quotes_outside_labels"], 1)
        self.assertEqual(r["DR01:M"]["dr_quotes_inside_labels"], ["設定頁屬暫定設計假設"])
        self.assertEqual(r["DR01:M"]["quotes_not_located_in_the_dr_text"], 1)
        self.assertFalse(r["DR01:M"]["needs_human_reading"])
        self.assertTrue(r["DR01:C"]["needs_human_reading"])

    def test_only_main_writes_files(self):
        with open(os.path.join(PKG, "analysis_r42.py"), encoding="utf-8") as fh:
            tree = ast.parse(fh.read())
        for fn in [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)]:
            for node in ast.walk(fn):
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "open":
                    mode = node.args[1].value if len(node.args) > 1 and isinstance(node.args[1], ast.Constant) else "r"
                    if "w" in str(mode):
                        self.assertEqual(fn.name, "main")
        banned = {"anthropic", "openai", "requests", "urllib", "http", "socket", "subprocess", "smpf_mas", "sqlite3"}
        for n in ast.walk(tree):
            if isinstance(n, ast.Import):
                self.assertFalse({a.name.split(".")[0] for a in n.names} & banned)
            if isinstance(n, ast.ImportFrom):
                self.assertNotIn((n.module or "").split(".")[0], banned)


@needs
class TestOnSyntheticOutput(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.d3b = os.path.join(cls.tmp.name, "d3b")
        os.makedirs(os.path.join(cls.d3b, "run1"))
        cls.packet = copy.deepcopy(RUNS["C_a1"]["packet"])
        with open(NOTES, encoding="utf-8") as fh:
            cls.packet["revision_notes"] = [x for x in fh.read().splitlines() if x.strip()]
        cls.out = ideal_output(cls.packet)
        with open(os.path.join(cls.d3b, "run1", "task.json"), "w", encoding="utf-8") as f:
            json.dump(cls.packet, f, ensure_ascii=False)
        with open(os.path.join(cls.d3b, "run1", "output.json"), "w", encoding="utf-8") as f:
            json.dump(cls.out, f, ensure_ascii=False)
        cls.res = an.compute(cls.d3b, an.CRIT, RUNS)
        cls.crit = an.jl(an.CRIT)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_counts_add_up(self):
        c = self.res["counts"]
        self.assertEqual(c["cells"], 39)
        self.assertEqual(c["rated"] + c["abstained"], 39)
        self.assertEqual(sum(v["cells"] for v in c["by_category"].values()), 39)
        self.assertEqual(c["by_category"]["mandatory_abstain"]["cells"], 11)
        self.assertEqual(c["by_category"]["mandatory_abstain"]["rated"], 0)
        self.assertEqual(c["assessable_by_protocol"], 28)
        self.assertEqual(c["assessable_rated"] + c["assessable_abstained"], 28)

    def test_every_rated_cell_has_a_grounding_and_equals_the_analyst_level_for_an_ideal_rater(self):
        for r in self.res["cells"]:
            if r["rating"] is not None:
                self.assertTrue(r["grounding"])
                self.assertEqual(r["rating"], r["declared_level"], r["cell"])
                self.assertFalse(r["differs_from_analyst_level"], r["cell"])

    def test_labelling_and_dr09(self):
        self.assertEqual(self.res["labelling"]["cells_missing_a_label"], [])
        self.assertIsNone(next(r for r in self.res["cells"] if r["cell"] == "DR09:Me")["rating"])
        self.assertIn("DR09", self.res["meaningfulness"]["me_abstained"])

    def test_g3_is_blocked_without_weights_and_with_abstained_drs(self):
        g = self.res["g3"]
        self.assertFalse(g["soc_weights_recorded"])
        self.assertTrue(g["would_g3_be_blocked_under_existing_rules"])
        self.assertGreaterEqual(g["n_drs_with_any_null_dimension"], 11)

    def test_cross_case_groups_include_the_new_run(self):
        ids = {g["id"] for g in self.res["cross_case"]["groups"]}
        self.assertEqual(ids, {f"G{i}" for i in range(1, 8)})
        self.assertTrue(all("C_d3b" in g["cells"] for g in an.an41.seven_groups(
            {"C_d3b": {"case": "C", "output": self.out}}, chk.load_adjudications())))

    def test_tables_cover_every_dr_and_every_rated_cell(self):
        t = an.render_tables(self.res)
        for i in range(1, 14):
            self.assertIn(f"| DR{i:02d} |", t["cells"])
        n_rated = self.res["counts"]["rated"]
        self.assertEqual(len(t["rated_justification"].splitlines()) - 2, n_rated)

    def test_the_provisional_register_is_separate_and_approves_nothing(self):
        reg = an.register(self.res, self.out)
        self.assertEqual(len(reg["cells"]), 39)
        self.assertTrue(all(c["approved"] is False and c["promoted_to_official_record"] is False for c in reg["cells"].values()))
        self.assertEqual(sum(1 for c in reg["cells"].values() if c["state"] == "provisional_candidate"), self.res["counts"]["rated"])
        self.assertIn("Not approved", reg["status"])
        self.assertIn("DR09 meaningfulness is unresolved", reg["status"])
        self.assertIn("rater_vs_analyst_coding_attributes", reg["unresolved_disagreements"])
        self.assertEqual(self.res["checker_summary"], {})

    def test_the_analysis_does_not_change_the_output_and_compute_writes_nothing(self):
        def snap(root):
            out = {}
            for r, _, files in os.walk(root):
                for f in files:
                    p = os.path.join(r, f)
                    with open(p, "rb") as fh:
                        out[os.path.relpath(p, root)] = fh.read()
            return out
        real = os.path.join(PILOT, "d3b")
        before_out, before_tmp, before_real = json.dumps(self.out, sort_keys=True), snap(self.d3b), snap(real) if os.path.isdir(real) else None
        an.compute(self.d3b, an.CRIT, RUNS)
        self.assertEqual(json.dumps(self.out, sort_keys=True), before_out)
        self.assertEqual(snap(self.d3b), before_tmp)
        self.assertEqual(snap(real) if os.path.isdir(real) else None, before_real)


if __name__ == "__main__":
    unittest.main()
