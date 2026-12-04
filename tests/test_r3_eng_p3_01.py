"""Engine 0.29.2, RD-R3-ENG-P3-01-20261204.

(1) ENG-P3-01: an accepted 'explicitly not evaluated' DR exclusion at G2 or G3 left an R3 B1 run stuck at G2 (the stage-2
    output's evidence_links to the excluded DR were reported as R3_EVIDENCE_LINK_INVALID, non-waivable, and the revision
    scope authorised nothing that could remove them). 0.29.2 keeps those links as history (never reported, never in a
    calculation) and still refuses a link to a DR that was never active or never existed.
(2) R3 tie-ranking tests: ties in QFD-only, Step 12 M and Step 13 P through A, B1, X05, the exports and the sensitivity
    analysis. The ranking rule is the engine's (competition ranks, ties by isclose 1e-12, listed by id); nothing here
    changes it.

NATURE OF THE EVIDENCE: scripted engineering verification on the synthetic case SYN_A_SLEEP. Agent answers are scripted
(tests.r3_helpers.answer); B1's gate decisions are the scripted SYNTHETIC reviewer; the Step 5 / Step 10 values are
CONTROLLED SYNTHETIC test values written into a SIMULATED_USER_CONSENSUS file so that an exact outcome (an exclusion
renormalisation, a tie) is known in advance. They are not anyone's rating, never a user consensus and not for any
formal case. No live agent, no human review, no external service.
"""
import json
import unittest
from fractions import Fraction as F
from pathlib import Path

from smpf_mas import consensus, r3_audit, sensitivity
from smpf_mas import r3_export as rx
from smpf_mas.agents.backends import ClaudeCodeTaskBackend
from smpf_mas.exports.check import pdf_text, workbook_text
from smpf_mas.exports.runner import export_run
from smpf_mas.reviewer import review_until_blocked
from smpf_mas.util import now_iso, read_json

from tests.helpers import SYN
from tests.r3_helpers import waiting
from tests.test_p3_v3_downstream import P3Plumbing, check_numbers
from tests.test_r3_b3 import comp_ranks, r3cfg
from tests.test_r3_b6 import cli
from tests.test_r3_b7 import headers, sheet_rows
from tests.test_r3_gov_v2_flows import v2edit

RULESETS = ("v1", "v2", "v3")
GATES = ("G2", "G3")


def fill_values(run, soc: dict | None = None, k: int = 3) -> dict:
    """Answer the open pending list with CONTROLLED SYNTHETIC values (see the module docstring): every UR gets importance
    `k`; `soc` = {DR: x} gives all three SOC dimensions of that DR the value x. The file is the generator's own, imported
    the normal way (all V-rules apply)."""
    w = waiting(run)
    sim = consensus.simulate_file(run.ctx, run.run_dir, w["step"], 1, now_iso())
    raw = json.loads(Path(sim["file"]).read_text(encoding="utf-8"))
    for r in raw["records"]:
        r["consensus_score"] = k if w["step"] == 5 else soc[r["requirement_id"]]
    Path(sim["file"]).write_text(json.dumps(raw, ensure_ascii=False), encoding="utf-8")
    return {"step": w["step"], "records": raw["records"],
            "result": consensus.import_file(run.ctx, run.run_dir, sim["file"], "test-fixture", now_iso())}


def relations_edit(strengths: dict | None):
    """Case edit: importance unrated (R3: Step 5 supplies it); optional relation strengths {DR: (UR01, UR02, UR03)}."""
    def edit(files):
        for n in files["structured_needs.json"]:
            n["importance"] = None
        if strengths:
            for r in files["qfd_requirements.json"]:
                r["relations"] = [{"need_id": f"UR0{i + 1}", "strength": s, "direction": "positive"}
                                  for i, s in enumerate(strengths[r["requirement_id"]])]
    return edit


class Plumbing(P3Plumbing):
    def excl_run(self, ruleset, gate, label, soc=None, exclude=("DR01",), extra=None):
        """B1 under `ruleset` with a scripted QC finding on DR01 at `gate`, the synthetic reviewer excluding DR01 there
        ('explicitly not evaluated'), controlled consensus values (k = 3; SOC `soc`); returns (folder, b1, state, trail,
        step-10 records)."""
        folder = self.variant(SYN[0], f"p3_eng_{label}", relations_edit(None))
        base = v2edit()

        def qc(task, out):
            base(task, out)
            if extra:
                extra(task, out)
            if task == "semantic_qc" and out["gate_id"] == gate:
                out["findings"].append({"subject": exclude[0], "code": "OTHER", "message": "scripted finding for the "
                                        "exclusion fixture", "evidence_ids": []})
                for c in out["checklist_results"]:
                    if c["item_id"] == exclude[0]:
                        c["verdict"] = "finding"
        case, b1 = self.mas(folder, config=r3cfg(r3_ruleset=ruleset), backend=ClaudeCodeTaskBackend())
        st, trail, step10 = self.pump_b1(b1, folder, edit=qc), [], []
        for _ in range(14):
            if st["status"] == "waiting_user_rating":
                f = fill_values(b1, soc or {"DR02": 5, "DR03": 3, "DR01": 4})
                if f["step"] == 10:
                    step10 = f["records"]
            elif st["status"] == "awaiting_human":
                r = review_until_blocked(b1, case, max_rounds=6, exclusions={gate: list(exclude)})
                trail += r["trail"]
                if r["state"]["status"] == "awaiting_human" and not r["trail"]:
                    break
            else:
                break
            st = self.pump_b1(b1, folder, edit=qc)
        return folder, b1, st, trail, step10


class ExclusionAfterAcceptance(Plumbing):
    """ENG-P3-01. B1, G2 and G3 paths, rule sets v1 / v2 / v3."""

    def test_exclusion_completes_and_every_downstream_number_follows_the_active_set(self):
        for ruleset in RULESETS:
            for gate in GATES:
                with self.subTest(ruleset=ruleset, gate=gate):
                    self._one(ruleset, gate)

    def _one(self, ruleset, gate):
        folder, b1, st, trail, step10 = self.excl_run(ruleset, gate, f"{ruleset}_{gate}")
        # the exclusion was accepted at the named gate and the run FINISHED (on 0.29.1: awaiting_human @ G2, forever)
        self.assertEqual(trail[0], (gate, "explicitly_not_evaluate", ["DR01"]))
        self.assertEqual((st["status"], st.get("phase")), ("completed", "completed"), trail)
        self.assertTrue(b1.ctx.log.verify()[0])
        # SOC. G2: the Step 10 list asked for later never contained DR01 (6 cells). G3: SOC is stage 3, so the 9 cells
        # (incl. DR01's 3) had been imported before the exclusion; they stay in the record as history (checked in the
        # file below: X05 holds DR02 / DR03 only). Nothing is 0 or filled in for DR01 either way.
        if gate == "G2":
            self.assertEqual({r["requirement_id"] for r in step10}, {"DR02", "DR03"})
            self.assertEqual(len(step10), 6)
        else:
            self.assertEqual({r["requirement_id"] for r in step10}, {"DR01", "DR02", "DR03"})
            self.assertEqual(len(step10), 9)
        res = export_run(b1.run_dir)
        doc = read_json(res["x05"]["path"])
        self.assertEqual((res["analysis_status"], res["ranks_publishable"], res["export_check"]["status"]),
                         ("complete", True, "pass"))
        self.assertEqual(rx.x05_problems(doc) + rx.recompute_problems(doc), [])  # incl. V-08 and the V-11 recompute
        # active set only
        self.assertEqual([r["requirement_id"] for r in doc["requirements"]], ["DR02", "DR03"])
        self.assertEqual(sorted(x["requirement_id"] for x in doc["scores"]), ["DR02", "DR03"])
        self.assertEqual({x["requirement_id"] for x in doc["relations"]}, {"DR02", "DR03"})
        self.assertEqual({x["target_id"] for x in doc["r3_audit"]["evidence_links"]
                          if x["target_id"].startswith("DR")}, {"DR02", "DR03"})
        self.assertEqual({x.get("requirement_id") or x.get("item_id")
                          for x in doc["r3_audit"]["rating_records"] if x["step"] == 10}, {"DR02", "DR03"})
        # QFD renormalisation: h and Min-Max over DR02 / DR03 only. Independent from the case file (k = 3 for every
        # UR): DR02 (1, 9, 1) -> 33; DR03 (0, 1, 9) -> 30; Q = (h - 30) / (33 - 30) = 1 and 0. (With DR01, which is
        # (7, 1, 0) -> 24, the range would be 24..33 and DR03's Q 2/3: the exclusion changed the normalisation.)
        qfd = {r["requirement_id"]: {x["need_id"]: x["strength"] for x in r["relations"]}
               for r in read_json(folder / "qfd_requirements.json")}
        h = {d: 3 * sum(qfd[d].values()) for d in ("DR02", "DR03")}
        self.assertEqual(h, {"DR02": 33, "DR03": 30})
        sc = {x["requirement_id"]: x for x in doc["scores"]}
        self.assertEqual({d: sc[d]["h_raw"] for d in sc}, h)
        self.assertEqual((sc["DR02"]["q_normalized"], sc["DR03"]["q_normalized"]), (1.0, 0.0))
        # the exact recomputation from the file's own inputs (Q, S, M, P, the three ranks, five sensitivity sets)
        ch, _ = check_numbers(self, doc)
        self.assertEqual(ch["drs"], ["DR02", "DR03"])
        self.assertEqual(ch["s"], {"DR02": F(2, 3), "DR03": F(1, 3)})  # x = 5 and 3 in all three dimensions
        for kname in ("rank_qfd_only", "rank_step12_m", "rank_step13_baseline"):
            self.assertEqual({d: sc[d][kname] for d in sc}, {"DR02": 1, "DR03": 2})
        # the engine's own independent verifier and the read-only sensitivity analysis agree
        code, out = cli("verify-calc", b1.run_dir)
        self.assertEqual((code, out["verification_status"], out["mismatches"], out["rank_mismatches"]),
                         (0, "verified", [], []))
        an = sensitivity.analyze(b1.run_dir, [0.1, 0.5, 0.9])
        self.assertNotIn("DR01", json.dumps(an, ensure_ascii=False, default=str))
        # HISTORY IS KEPT: the stored stage-2 output still carries DR01 and its evidence links (never edited or
        # deleted), the decision and the exclusion are recorded
        view = b1.ctx.memory.view("human")
        env2 = view.get("stage2/requirements")
        self.assertIn("DR01", {r["requirement_id"] for r in env2["requirements"]})
        hist = [x for x in env2["evidence_links"] if x["target_id"] == "DR01"]
        self.assertGreaterEqual(len(hist), 2)
        self.assertIn("DR01", (view.get("workflow/exclusions") or {}).get(gate) or [])
        self.assertTrue(any(d.get("decision") == "explicitly_not_evaluate" and "DR01" in (d.get("subjects") or [])
                            for d in view.get("human/decisions") or []))
        # the exports present the exclusion record and mark the links as historical (not part of any calculation)
        _, xtext = workbook_text(res["xlsx"])
        self.assertIn("已排除 DR 的歷史連結", xtext)
        self.assertIn("DR01←E001", xtext)
        ptext = pdf_text(res["pdf"])  # the table cell wraps, so the marker is checked by its later part
        self.assertIn("（保留為紀錄，不進入任何計算）：DR01←E001", ptext)
        self.assertEqual([r[0] for r in sheet_rows(res["xlsx"], "R3排序與敏感度", 3)], ["DR02", "DR03"])
        b1.close()

    def test_a_has_no_exclusion_path_and_the_fix_does_not_relax_it(self):
        """A runs without human gates, so no DR is ever 'explicitly not evaluated' (not applicable): its link check is
        called with an empty exclusion set, and a link to a DR that is not active is still refused for A."""
        folder = self.variant(SYN[0], "p3_eng_a", relations_edit(None))
        a = self.new_a3(folder)
        res = self.drive_a3(a, folder, lambda run, step: fill_values(run, {"DR01": 4, "DR02": 5, "DR03": 3}))
        self.assertEqual(res["status"], "completed")
        decisions = [e for e in (json.loads(x) for x in (a.run_dir / "execution_log.jsonl").read_text().splitlines())
                     if e["event_type"] == "human_decision"]
        self.assertEqual(decisions, [])
        doc = read_json(export_run(a.run_dir)["x05"]["path"])
        self.assertEqual([r["requirement_id"] for r in doc["requirements"]], ["DR01", "DR02", "DR03"])
        env = {"evidence_links": [{"target_id": "DR01", "evidence_id": "E001", "role": "direct_support",
                                   "rationale": "r"}]}
        found = r3_audit.link_findings(env, {}, {"E001"}, "DR", historical=frozenset())  # what A passes
        self.assertEqual([x[0] for x in found], ["R3_EVIDENCE_LINK_INVALID"])

    def test_a_link_to_a_dr_that_never_existed_is_still_refused_in_a_b1_run(self):
        def bad_link(task, out):
            if task == "translate_qfd":
                out["evidence_links"].append({"target_id": "DR99", "evidence_id": "E001", "role": "direct_support",
                                              "rationale": "scripted link to a DR that does not exist"})
        _, b1, st, trail, _ = self.excl_run("v3", "G2", "bad_link", extra=bad_link)
        self.assertEqual(st["status"], "awaiting_human")  # never completes
        issues = [(x["code"], x["subject"], x["waivable"], x["message"]) for x in b1.requests()[0]["issues"]]
        bad = [i for i in issues if i[0] == "R3_EVIDENCE_LINK_INVALID"]
        self.assertTrue(bad, issues)
        self.assertFalse(bad[0][2])  # still not waivable
        self.assertIn("'DR99'", bad[0][3])
        self.assertTrue(b1.ctx.log.verify()[0])
        b1.close()


class LinkCheckUnit(unittest.TestCase):
    """r3_audit.link_findings: the three kinds of link target."""
    ENV = {"evidence_links": [
        {"target_id": "DR01", "evidence_id": "E001", "role": "direct_support", "rationale": "r"},   # excluded (history)
        {"target_id": "DR99", "evidence_id": "E001", "role": "direct_support", "rationale": "r"},   # never existed
        {"target_id": "DR02", "evidence_id": "E001", "role": "direct_support", "rationale": "r"}]}  # active

    def codes_and_text(self, historical):
        found = r3_audit.link_findings(self.ENV, {"DR02": ["E001"]}, {"E001"}, "DR", historical=historical)
        return [x[0] for x in found], " ".join(x[3] for x in found)

    def test_excluded_target_is_history_unknown_target_is_invalid(self):
        codes, text = self.codes_and_text({"DR01"})
        self.assertEqual(codes, ["R3_EVIDENCE_LINK_INVALID"])
        self.assertIn("'DR99'", text)
        self.assertNotIn("'DR01'", text)

    def test_without_the_exclusion_both_are_invalid_as_on_0_29_1(self):
        codes, text = self.codes_and_text(frozenset())
        self.assertEqual(codes, ["R3_EVIDENCE_LINK_INVALID"])
        self.assertIn("'DR99'", text)
        self.assertIn("'DR01'", text)

    def test_a_historical_link_is_still_checked_for_its_other_fields(self):
        env = {"evidence_links": [{"target_id": "DR01", "evidence_id": "E404", "role": "nonsense", "rationale": ""}]}
        found = r3_audit.link_findings(env, {}, {"E001"}, "DR", historical={"DR01"})
        self.assertEqual([x[0] for x in found], ["R3_EVIDENCE_LINK_INVALID"])
        for part in ("E404", "nonsense", "no rationale"):
            self.assertIn(part, found[0][3])
        self.assertNotIn("not an active", found[0][3])

    def test_ur_variant_g1_excluded_ur_link_is_history(self):
        env = {"evidence_links": [{"target_id": "UR03", "evidence_id": "E001", "role": "direct_support",
                                   "rationale": "r"}]}
        self.assertEqual([x[0] for x in r3_audit.link_findings(env, {}, {"E001"}, "UR", historical={"UR03"})], [])
        self.assertEqual([x[0] for x in r3_audit.link_findings(env, {}, {"E001"}, "UR")], ["R3_EVIDENCE_LINK_INVALID"])


# ---------------------------------------------------------------------------------------------------- ties
# DR relation strengths (UR01, UR02, UR03), SOC value x (all three dimensions) per DR, and the EXPECTED competition
# ranks. k = 3 for every UR, so h = 3 * sum(strengths); Min-Max Q; S = w . (x - 1) / 6 with weights summing to 1.
TIES = {
    # DR02 = DR03 at the bottom: Q = 0 for both (M = 0 for both), same S -> a tie in all three rankings
    "bottom_tie_all": dict(rel={"DR01": (9, 9, 9), "DR02": (5, 5, 5), "DR03": (5, 5, 5)},
                           soc={"DR01": 7, "DR02": 4, "DR03": 4},
                           q={"DR01": 1, "DR02": 2, "DR03": 2}, m={"DR01": 1, "DR02": 2, "DR03": 2},
                           p={"DR01": 1, "DR02": 2, "DR03": 2}),
    # DR01 = DR02 at the top (competition ranks 1, 1, 3 - not 1, 1, 2)
    "top_tie_all": dict(rel={"DR01": (9, 9, 9), "DR02": (9, 9, 9), "DR03": (1, 1, 1)},
                        soc={"DR01": 5, "DR02": 5, "DR03": 3},
                        q={"DR01": 1, "DR02": 1, "DR03": 3}, m={"DR01": 1, "DR02": 1, "DR03": 3},
                        p={"DR01": 1, "DR02": 1, "DR03": 3}),
    # QFD-only and P distinct, M tied: Q = 1, 1/2, 0 and S = 1/3, 2/3, 1 -> M = 1/3, 1/3, 0
    "m_tie_only": dict(rel={"DR01": (9, 9, 9), "DR02": (5, 5, 5), "DR03": (1, 1, 1)},
                       soc={"DR01": 3, "DR02": 5, "DR03": 7},
                       q={"DR01": 1, "DR02": 2, "DR03": 3}, m={"DR01": 1, "DR02": 1, "DR03": 3},
                       p={"DR01": 1, "DR02": 2, "DR03": 3}),
    # P tied at the baseline alpha = 1/2 only: Q = 1, 1/2, 0 and S = 1/6, 2/3, 1 -> P = 7/12, 7/12, 1/2; M = 1/6, 1/3, 0
    "p_tie_at_baseline": dict(rel={"DR01": (9, 9, 9), "DR02": (5, 5, 5), "DR03": (1, 1, 1)},
                              soc={"DR01": 2, "DR02": 5, "DR03": 7},
                              q={"DR01": 1, "DR02": 2, "DR03": 3}, m={"DR01": 2, "DR02": 1, "DR03": 3},
                              p={"DR01": 1, "DR02": 1, "DR03": 3}),
}


class TieRanking(Plumbing):
    """Ties in the R3 flow: A, B1, X05, workbook, PDF, sensitivity. Verifies the engine's existing rule only."""

    def run_both(self, name, spec):
        folder = self.variant(SYN[0], f"p3_tie_{name}", relations_edit(spec["rel"]))

        def fill(run, step):
            return fill_values(run, spec["soc"])
        a = self.new_a3(folder)
        self.assertEqual(self.drive_a3(a, folder, fill)["status"], "completed")
        case, b1, st, _ = self.b1_v3(folder, fill)
        self.assertEqual(st["status"], "completed")
        return a, b1

    def test_ties_are_kept_as_equal_competition_ranks_everywhere(self):
        for name, spec in TIES.items():
            with self.subTest(case=name):
                a, b1 = self.run_both(name, spec)
                docs = {}
                for cond, run in (("A", a), ("B1", b1)):
                    res = export_run(run.run_dir)
                    doc = read_json(res["x05"]["path"])
                    docs[cond] = doc
                    self.assertEqual((res["analysis_status"], res["ranks_publishable"], res["export_check"]["status"]),
                                     ("complete", True, "pass"))
                    self.assertEqual(rx.x05_problems(doc) + rx.recompute_problems(doc), [])  # V-11 with ties
                    sc = {x["requirement_id"]: x for x in doc["scores"]}
                    ch, _ = check_numbers(self, doc)  # exact Q, S, M, P, ranks (comp_ranks) and 5 sensitivity sets
                    # the EXPECTED tie pattern, fixed in advance (documents the engine's behaviour)
                    self.assertEqual({d: sc[d]["rank_qfd_only"] for d in sc}, spec["q"])
                    self.assertEqual({d: sc[d]["rank_step12_m"] for d in sc}, spec["m"])
                    self.assertEqual({d: sc[d]["rank_step13_baseline"] for d in sc}, spec["p"])
                    p = {d: F(1, 2) * ch["q"][d] + F(1, 2) * ch["s"][d] for d in ch["drs"]}
                    self.assertEqual(spec["p"], comp_ranks({d: float(v) for d, v in p.items()}))
                    # the sensitivity rows keep ties as ties at every alpha
                    for al in (F(1, 10), F(3, 10), F(1, 2), F(7, 10), F(9, 10)):
                        pa = {d: al * ch["q"][d] + (1 - al) * ch["s"][d] for d in ch["drs"]}
                        got = {d: next(y["rank"] for y in sc[d]["p_step13_sensitivity"]
                                       if abs(y["alpha_qfd"] - float(al)) < 1e-12) for d in sc}
                        self.assertEqual(got, comp_ranks({d: float(v) for d, v in pa.items()}))
                    # workbook: the same step-12 ranks, the tie shown as equal numbers
                    rows = {r[0]: r for r in sheet_rows(res["xlsx"], "R3排序與敏感度", 3)}
                    self.assertEqual({d: rows[d][10] for d in sc}, spec["m"])
                    self.assertIn("DRAFT", Path(res["pdf"]).name)
                    self.assertTrue(pdf_text(res["pdf"]))
                    code, v = cli("verify-calc", run.run_dir)
                    self.assertEqual(code, 0)
                    if cond == "B1":
                        self.assertEqual((v["verification_status"], v["mismatches"], v["rank_mismatches"]),
                                         ("verified", [], []))
                    self.assertTrue(sensitivity.analyze(run.run_dir, [0.1, 0.3, 0.5, 0.7, 0.9]))
                # A and B1 on identical inputs: identical numbers and ranks (they differ in governance only)
                self.assertEqual(docs["A"]["scores"], docs["B1"]["scores"])
                b1.close()

    def test_tied_rows_keep_competition_ranks_never_dense_ranks(self):
        a, b1 = self.run_both("top_tie_ids", TIES["top_tie_all"])
        doc = read_json(export_run(b1.run_dir)["x05"]["path"])
        sc = {x["requirement_id"]: x for x in doc["scores"]}
        self.assertEqual([sc[d]["rank_step12_m"] for d in ("DR01", "DR02", "DR03")], [1, 1, 3])  # never 1, 1, 2
        self.assertEqual(sc["DR01"]["m_step12"], sc["DR02"]["m_step12"])
        b1.close()


if __name__ == "__main__":
    unittest.main()
