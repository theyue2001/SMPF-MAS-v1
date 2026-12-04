"""RD-R3-ENG-S2-01-20261204 (S1 of the decision preparation): G1 'explicitly not evaluated' UR, end to end (engine 0.29.2+).

NATURE OF THE EVIDENCE: scripted engineering verification on the synthetic case SYN_A_SLEEP in a sandbox copy. Agent
answers are scripted; B1's gate decisions are the scripted SYNTHETIC reviewer; the Step 5 / Step 10 values are
CONTROLLED SYNTHETIC test values written into a SIMULATED_USER_CONSENSUS file (never anyone's rating). No live agent,
no human review, no participant data.

The first attempt on 0.29.2 raised KeyError 'UR03' inside tests/test_rules_v0107.py:330 (the scripted stage-2 answer
copies the case's qfd_requirements.json, whose relations still name the excluded UR, while the packet's
approved_needs no longer contains it): a FIXTURE limit. This module's stage-2 answers are produced from a copy of the
case whose relations name only the approved URs (what a real translator is told to do).
"""
import json
import shutil
import unittest
from fractions import Fraction as F
from pathlib import Path

from smpf_mas import r3_export as rx, sensitivity
from smpf_mas.agents.backends import ClaudeCodeTaskBackend
from smpf_mas.exports.check import pdf_text, workbook_text
from smpf_mas.exports.runner import export_run
from smpf_mas.reviewer import review_until_blocked
from smpf_mas.util import read_json
from tests.helpers import SYN, submit_output
from tests.r3_helpers import answer
from tests.test_r3_b3 import r3cfg
from tests.test_r3_b6 import cli
from tests.test_r3_eng_p3_01 import Plumbing, fill_values, relations_edit
from tests.test_p3_v3_downstream import check_numbers
from tests.test_r3_gov_v2_flows import v2edit

RULESETS = ("v1", "v2", "v3")
STAGE1_TASKS = {"context_analysis", "structure_needs", "self_check", "semantic_qc", "self_revise_needs"}


class S1(Plumbing):
    def active_copy(self, folder, excluded):
        """Copy of the case whose DR relations name only the URs that are still approved (stage-2 scripted answers)."""
        dst = folder.parent / (folder.name + "_active")
        shutil.copytree(folder, dst)
        reqs = read_json(dst / "qfd_requirements.json")
        for r in reqs:
            r["relations"] = [x for x in r["relations"] if x["need_id"] not in excluded]
            r["linked_need_ids"] = [u for u in r.get("linked_need_ids", []) if u not in excluded]
        (dst / "qfd_requirements.json").write_text(json.dumps(reqs, ensure_ascii=False), encoding="utf-8")
        return dst

    def pump(self, run, folder_all, folder_active, edit, rounds=30):
        st = None
        for _ in range(rounds):
            st = run.advance()
            if st["status"] != "awaiting_agent":
                return st
            for t in st["pending_tasks"]:
                pk = read_json(t["packet_path"])
                fol = folder_all if pk["task"] in STAGE1_TASKS else folder_active
                submit_output(pk, json.dumps(answer(fol, pk, edit=edit), ensure_ascii=False), encoding="utf-8")
        return run.state()

    def ur_run(self, ruleset, label, exclude=("UR03",), extra=None, soc=None):
        folder = self.variant(SYN[0], f"s1_{label}", relations_edit(None))
        active = self.active_copy(folder, set(exclude))
        base = v2edit()

        def qc(task, out):
            base(task, out)
            if extra:
                extra(task, out)
            if task == "semantic_qc" and out["gate_id"] == "G1":
                out["findings"].append({"subject": exclude[0], "code": "OTHER", "message": "scripted finding for the "
                                        "UR exclusion fixture", "evidence_ids": []})
                for c in out["checklist_results"]:
                    if c["item_id"] == exclude[0]:
                        c["verdict"] = "finding"
        case, b1 = self.mas(folder, config=r3cfg(r3_ruleset=ruleset), backend=ClaudeCodeTaskBackend())
        st, trail, steps = self.pump(b1, folder, active, qc), [], {}
        for _ in range(16):
            if st["status"] == "waiting_user_rating":
                f = fill_values(b1, soc or {"DR01": 4, "DR02": 5, "DR03": 3})
                steps[f["step"]] = f["records"]
            elif st["status"] == "awaiting_human":
                r = review_until_blocked(b1, case, max_rounds=6, exclusions={"G1": list(exclude)})
                trail += r["trail"]
                if r["state"]["status"] == "awaiting_human" and not r["trail"]:
                    break
            else:
                break
            st = self.pump(b1, folder, active, qc)
        return folder, b1, st, trail, steps

    def test_s1_g1_ur_exclusion_all_rulesets(self):
        for rs in RULESETS:
            with self.subTest(ruleset=rs):
                folder, b1, st, trail, steps = self.ur_run(rs, rs)
                row = {"ruleset": rs, "trail": [list(map(str, t)) for t in trail], "final_status": st["status"],
                       "phase": st.get("phase")}
                self.assertEqual(trail[0], ("G1", "explicitly_not_evaluate", ["UR03"]))
                self.assertEqual((st["status"], st.get("phase")), ("completed", "completed"), (trail, st))
                self.assertTrue(b1.ctx.log.verify()[0])
                res = export_run(b1.run_dir)
                doc = read_json(res["x05"]["path"])
                row["export"] = [res["analysis_status"], res["ranks_publishable"], res["export_check"]["status"]]
                self.assertEqual((res["analysis_status"], res["ranks_publishable"], res["export_check"]["status"]),
                                 ("complete", True, "pass"))
                self.assertEqual(rx.x05_problems(doc) + rx.recompute_problems(doc), [])
                # active set only
                self.assertEqual([n["need_id"] for n in doc["needs"]], ["UR01", "UR02"])
                self.assertEqual({x["need_id"] for x in doc["relations"]}, {"UR01", "UR02"})
                self.assertEqual({x["target_id"] for x in doc["r3_audit"]["evidence_links"]
                                  if x["target_id"].startswith("UR")}, {"UR01", "UR02"})
                self.assertEqual({r["item_id"] if "item_id" in r else r.get("need_id")
                                  for r in doc["r3_audit"]["rating_records"] if r["step"] == 5}, {"UR01", "UR02"})
                self.assertEqual({r["requirement_id"] for r in steps[10]}, {"DR01", "DR02", "DR03"})
                self.assertEqual({r.get("need_id") or r.get("item_id") for r in steps[5]}, {"UR01", "UR02"})
                # independent recomputation of h / Q (k = 3 for every active UR; relations of the case file without UR03)
                qfd = {r["requirement_id"]: {x["need_id"]: x["strength"] for x in r["relations"]}
                       for r in read_json(folder / "qfd_requirements.json")}
                h = {d: 3 * sum(v for u, v in qfd[d].items() if u != "UR03") for d in qfd}
                self.assertEqual(h, {"DR01": 24, "DR02": 30, "DR03": 3})
                sc = {x["requirement_id"]: x for x in doc["scores"]}
                self.assertEqual({d: sc[d]["h_raw"] for d in sc}, h)
                self.assertEqual({d: F(str(sc[d]["q_normalized"])).limit_denominator(1000) for d in sc},
                                 {"DR01": F(7, 9), "DR02": F(1), "DR03": F(0)})
                ch, _ = check_numbers(self, doc)
                code, out = cli("verify-calc", b1.run_dir)
                self.assertEqual((code, out["verification_status"], out["mismatches"], out["rank_mismatches"]),
                                 (0, "verified", [], []))
                self.assertTrue(sensitivity.analyze(b1.run_dir, [0.1, 0.5, 0.9]))
                # history is kept; stage-2 output does not cite the excluded UR; coverage rows
                view = b1.ctx.memory.view("human")
                self.assertIn("UR03", (view.get("workflow/exclusions") or {}).get("G1") or [])
                env1 = view.get("stage1/needs")
                hist1 = [x for x in (env1 or {}).get("evidence_links", []) if x.get("target_id") == "UR03"]
                row["stage1_history_links_to_UR03"] = len(hist1)
                self.assertTrue(hist1)
                env2 = view.get("stage2/requirements")
                refs2 = json.dumps(env2, ensure_ascii=False)
                row["stage2_mentions_UR03"] = "UR03" in refs2
                self.assertNotIn("UR03", refs2)
                cov = {c["need_id"] for c in env2.get("coverage") or []}
                self.assertEqual(cov, {"UR01", "UR02"})
                row["coverage_needs"] = sorted(cov)
                _, xtext = workbook_text(res["xlsx"])
                row["xlsx_mentions_UR03"] = "UR03" in xtext
                row["pdf_mentions_UR03"] = "UR03" in pdf_text(res["pdf"])
                b1.close()

    def test_s1_negative_link_to_a_ur_that_never_existed(self):
        def bad(task, out):
            if task == "structure_needs":
                out["evidence_links"].append({"target_id": "UR99", "evidence_id": "E001", "role": "direct_support",
                                              "rationale": "scripted link to a UR that does not exist"})
        folder, b1, st, trail, _ = self.ur_run("v3", "neg", extra=bad)
        row = {"final_status": st["status"], "trail": [list(map(str, t)) for t in trail]}
        reqs = b1.requests()
        issues = [(x["code"], x["subject"], x["waivable"], x["message"]) for r in reqs for x in r["issues"]]
        bad_ = [i for i in issues if i[0] == "R3_EVIDENCE_LINK_INVALID" and "'UR99'" in i[3]]
        row["issues_for_UR99"] = len(bad_)
        row["waivable"] = [i[2] for i in bad_]
        self.assertNotEqual(st["status"], "completed")
        self.assertTrue(bad_, issues)
        self.assertFalse(bad_[0][2])
        b1.close()


if __name__ == "__main__":
    unittest.main()
