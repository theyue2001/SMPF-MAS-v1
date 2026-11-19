"""T2: review package assembly and reply expansion (smpf_mas/decision_package.py). Presentation only, no LLM."""
import copy
import glob
import json
import os
import sqlite3
import unittest
from pathlib import Path

from smpf_mas import authority, decision_package as dp

# extracted copies of the R44 run backups (C/D/E); set HIL_R44_DIR to run the replay test, otherwise it is skipped
R44 = os.environ.get("HIL_R44_DIR", "__not_set__")


def mk(iid, code, severity="escalate", subject="DR01", *, waivable=True, evidence=("E01",), resolution="open",
       requires_input=None, message="m"):
    return {"issue_id": iid, "code": code, "severity": severity, "subject": subject, "message": message,
            "waivable": waivable, "requires_input": requires_input, "evidence_ids": list(evidence), "resolution": resolution}


def report():
    return {"gate_id": "G2", "attempt": 7, "decision": "escalate", "summary": {}, "numeric_thresholds": "not_calibrated",
            "issues": [
                mk("a1", "SEMANTIC_QC_VAGUE_REQUIREMENT", subject="DR01", evidence=("E01", "E02")),      # L2
                mk("a2", "REQUIREMENT_NEEDS_REVIEW", subject="DR01", evidence=()),                       # L2, same DR
                mk("a3", "SEMANTIC_QC_RELATION_DOUBT", subject="DR05|UR03", evidence=("E12",)),          # L2, other group
                mk("b1", "IMPORTANCE_MISSING", "blocked", "UR03", waivable=False, evidence=(), requires_input="importance_records"),  # L3
                mk("b2", "SOC_ABSTAIN", "escalate", "DR01", waivable=False, evidence=("E01",)),          # L3, shares DR01/E01
                mk("c1", "SEMANTIC_QC_NOT_PERFORMED", "escalate", "stage2/requirements", waivable=False, evidence=()),  # L1
                mk("c2", "DUPLICATE_ID", "return", "DR09", waivable=False, evidence=()),                  # L1
                mk("i1", "EVIDENCE_EXCLUDED", "info", "E19", resolution="informational"),
                mk("w1", "ROOF_NEEDS_REVIEW", "escalate", "roof:DR02~DR03", resolution="waived_by_human"),
            ]}


def decisions():
    return [{"decision": "accept", "issue_ids": ["a2"], "request_id": "REQ-G2-X", "decided_at": "2026-11-11T00:00:00Z",
             "channel": "claude_code_transcription", "reviewer_role": "synthetic_test_reviewer",
             "rationale": "SYNTHETIC TEST ONLY", "provenance": {"instruction_text": "private words"}}]


def waivers():
    return {"old-hash": {"code": "SEMANTIC_QC_VAGUE_REQUIREMENT", "subject": "DR01", "request_id": "REQ-G2-OLD",
                         "decided_at": "2026-11-10T00:00:00Z", "reviewer_role": "synthetic_test_reviewer"}}


def build(**kw):
    return dp.build_package(report(), [], decisions(), waivers(), **kw)


def group_of(pkg, iid):
    return next(g for g in pkg["groups"] if iid in g["issue_ids"])


class TestBuild(unittest.TestCase):
    def test_no_issue_lost_or_duplicated(self):
        pkg = build()
        ids = dp.package_issue_ids(pkg)
        self.assertEqual(sorted(ids), sorted(i["issue_id"] for i in report()["issues"]))
        self.assertEqual(len(ids), len(set(ids)))

    def test_members_keep_issue_id_evidence_and_text_verbatim(self):
        pkg = build()
        src = {i["issue_id"]: i for i in report()["issues"]}
        for g in pkg["groups"]:
            for m in g["members"]:
                s = src[m["issue_id"]]
                for k in ("code", "severity", "subject", "message", "waivable", "requires_input"):
                    self.assertEqual(m[k], s[k])
                self.assertEqual(m["evidence_ids"], s["evidence_ids"])

    def test_groups_never_mix_levels_and_are_connected_by_dr_ur_evidence(self):
        pkg = build()
        for g in pkg["groups"]:
            self.assertEqual({m["level"] for m in g["members"]}, {g["level"]})
        self.assertEqual(group_of(pkg, "a1")["group_id"], group_of(pkg, "a2")["group_id"])    # same DR01
        self.assertNotEqual(group_of(pkg, "a1")["group_id"], group_of(pkg, "a3")["group_id"])
        # b2 shares DR01 and E01 with a1/a2 but is L3: it must not be dragged into the L2 batch group
        self.assertNotIn("b2", group_of(pkg, "a1")["issue_ids"])

    def test_l3_is_not_in_a_batchable_group(self):
        pkg = build()
        for iid in ("b1", "b2"):
            g = group_of(pkg, iid)
            self.assertEqual(g["level"], "L3")
            self.assertFalse(g["batchable"])
        for iid in ("a1", "a2", "a3"):
            self.assertTrue(group_of(pkg, iid)["batchable"])
        self.assertTrue(all(g["level"] == "L2" for g in pkg["groups"] if g["batchable"]))

    def test_l1_groups_take_no_decision(self):
        pkg = build()
        for iid in ("c1", "c2"):
            g = group_of(pkg, iid)
            self.assertEqual((g["level"], g["needs_human_decision"], g["options"]), ("L1", False, []))

    def test_excluded_buckets(self):
        pkg = build()
        self.assertEqual(pkg["excluded"]["informational"], ["i1"])
        # engine 0.8.0 (CSI-0.1 P0-7): an accepted issue is an approved exception, not a resolved one
        self.assertEqual(pkg["excluded"]["approved_exception"], ["w1"])
        self.assertEqual(pkg["excluded"]["resolved"], [])

    def test_no_option_is_preselected_and_no_default_key(self):
        pkg = build()
        for g in pkg["groups"]:
            for o in g["options"]:
                self.assertIs(o["selected"], False)
                self.assertNotIn("default", o)
            self.assertNotIn("default", g)
        self.assertNotIn("default", json.dumps(pkg).lower())

    def test_options_cover_keep_revise_researcher_only(self):
        g = group_of(build(), "a1")
        self.assertEqual([o["option_id"] for o in g["options"]], ["keep_and_record", "revise", "researcher_only"])
        self.assertIn("E-1", g["options"][1]["effect"])

    def test_keep_and_record_not_available_for_non_waivable(self):
        pkg = build()
        m = next(m for m in group_of(pkg, "b1")["members"] if m["issue_id"] == "b1")
        self.assertFalse(m["options_available"]["keep_and_record"]["available"])
        self.assertEqual(m["options_available"]["researcher_only"]["engine_decisions"][:1], ["provide_input"])

    def test_allowed_decisions_restrict_options(self):
        pkg = build(allowed_decisions=["accept", "pause"])
        m = next(m for m in group_of(pkg, "a1")["members"] if m["issue_id"] == "a1")
        self.assertFalse(m["options_available"]["revise"]["available"])
        self.assertEqual(m["options_available"]["researcher_only"]["engine_decisions"], ["pause"])

    def test_prior_decision_same_issue_is_folded_with_confirmation_and_not_applied(self):
        pkg = build()
        m = next(m for m in group_of(pkg, "a2")["members"] if m["issue_id"] == "a2")
        self.assertTrue(m["folded"])
        self.assertTrue(m["requires_confirmation"])
        self.assertEqual(m["prior_decisions"][0]["decision"], "accept")
        self.assertTrue(m["prior_decisions"][0]["applies"])
        self.assertNotIn("private words", json.dumps(pkg))                  # instruction text is not copied into the package
        self.assertNotIn("resolution", m)                                   # the package never closes an issue

    def test_changed_content_does_not_carry_over(self):
        pkg = build()
        m = next(m for m in group_of(pkg, "a1")["members"] if m["issue_id"] == "a1")
        self.assertFalse(m["folded"])
        self.assertFalse(m["requires_confirmation"])
        ctx = [p for p in m["prior_decisions"] if not p["applies"]]
        self.assertEqual(len(ctx), 1)
        self.assertIn("different issue_id", ctx[0]["basis"])

    def test_group_flags_follow_members(self):
        g = group_of(build(), "a1")
        self.assertTrue(g["requires_confirmation"])
        self.assertFalse(g["folded"])                                       # a1 is not folded

    def test_l3_observations_report_only(self):
        pkg = build()
        obs = {o["code"]: o for o in pkg["l3_observations"]}
        self.assertEqual(set(obs), {"IMPORTANCE_MISSING", "SOC_ABSTAIN"})
        self.assertIn("SOC_EXCLUDED_REQUIRES_G2_REVISION", obs["SOC_ABSTAIN"]["note"])
        self.assertEqual(obs["IMPORTANCE_MISSING"]["requires_input"], ["importance_records"])
        self.assertNotIn("recommend", json.dumps(pkg["l3_observations"]).lower())

    def test_qc_context_filters_by_gate(self):
        recs = [{"gate_id": "G2", "review_run": 1, "scope": "full", "status": "completed", "trigger": "t",
                 "subject_ref": {"key": "stage2/requirements", "version": 3}, "coverage": {"complete": True}, "findings": [1, 2]},
                {"gate_id": "G3", "review_run": 9, "scope": "full", "status": "completed", "findings": []}]
        pkg = dp.build_package(report(), recs, [], {})
        self.assertEqual([q["review_run"] for q in pkg["qc_context"]], [1])
        self.assertEqual(pkg["qc_context"][0]["findings"], 2)

    def test_header(self):
        pkg = build()
        self.assertEqual((pkg["gate"], pkg["attempt"], pkg["package_version"]), ("G2", 7, "decision_package.v1"))
        self.assertEqual(pkg["authority_table_version"], authority.table_version())


class TestPurity(unittest.TestCase):
    def test_inputs_are_not_mutated(self):
        r, d, w = report(), decisions(), waivers()
        qc = [{"gate_id": "G2", "findings": [{"code": "x"}], "coverage": {"complete": False}}]
        snap = copy.deepcopy((r, d, w, qc))
        dp.build_package(r, qc, d, w)
        self.assertEqual((r, d, w, qc), snap)

    def test_deterministic(self):
        self.assertEqual(json.dumps(build(), sort_keys=True), json.dumps(build(), sort_keys=True))

    def test_expand_does_not_mutate_package_or_reply(self):
        pkg = build()
        a1 = group_of(pkg, "a1")["group_id"]
        reply = {"choices": [{"group_id": a1, "option_id": "revise", "issue_ids": ["a1"], "rationale": "r"}]}
        snap = copy.deepcopy((pkg, reply))
        dp.expand_reply(pkg, reply)
        self.assertEqual((pkg, reply), snap)

    def test_no_memory_or_agent_imports(self):
        src = Path(dp.__file__).read_text(encoding="utf-8")
        for bad in ("memory", "workflow", "SharedMemory", "subprocess", "anthropic", "requests", "urllib"):
            self.assertNotIn(f"import {bad}", src)
            self.assertNotIn(f"from .{bad}", src)


class TestExpand(unittest.TestCase):
    def setUp(self):
        self.pkg = build()
        self.g_a = group_of(self.pkg, "a1")["group_id"]
        self.g_b1 = group_of(self.pkg, "b1")["group_id"]
        self.g_b2 = group_of(self.pkg, "b2")["group_id"]
        self.g_c = group_of(self.pkg, "c1")["group_id"]

    def choice(self, **kw):
        return dict({"group_id": self.g_a, "option_id": "keep_and_record", "issue_ids": ["a1"], "rationale": "my words"}, **kw)

    def test_applies_only_to_named_issue_ids(self):
        out = dp.expand_reply(self.pkg, {"choices": [self.choice(issue_ids=["a1"])]})
        self.assertEqual([d["issue_id"] for d in out], ["a1"])         # a2 is in the same group but was not named
        self.assertEqual(out[0]["decision"], "accept")

    def test_unnamed_group_members_get_nothing(self):
        out = dp.expand_reply(self.pkg, {"choices": [self.choice()]})
        self.assertFalse({"a2", "a3", "b1", "b2", "c1", "c2"} & {d["issue_id"] for d in out})

    def test_two_named_ids_expand_to_two_separate_drafts(self):
        out = dp.expand_reply(self.pkg, {"choices": [self.choice(option_id="revise", issue_ids=["a1", "a2"])]})
        self.assertEqual([d["issue_id"] for d in out], ["a1", "a2"])
        self.assertEqual({d["decision"] for d in out}, {"request_revision"})

    def test_drafts_are_never_submitted_and_never_a_waiver(self):
        out = dp.expand_reply(self.pkg, {"choices": [self.choice()]})
        for d in out:
            self.assertEqual((d["status"], d["submitted"], d["auto_waiver"]), ("draft", False, False))

    def test_draft_keeps_issue_identity_and_prior_for_confirmation(self):
        out = dp.expand_reply(self.pkg, {"choices": [self.choice(issue_ids=["a2"])]})
        d = out[0]
        self.assertEqual(d["issue_snapshot"]["code"], "REQUIREMENT_NEEDS_REVIEW")
        self.assertEqual(d["issue_snapshot"]["evidence_ids"], [])
        self.assertEqual(d["confirms_prior_decision"][0]["request_id"], "REQ-G2-X")

    def test_folded_prior_is_not_applied_without_being_named(self):
        out = dp.expand_reply(self.pkg, {"choices": [self.choice(issue_ids=["a1"])]})
        self.assertNotIn("a2", {d["issue_id"] for d in out})            # a2 has a prior accept, still needs its own choice

    def test_l3_cannot_be_ticked_in_a_batch(self):
        with self.assertRaises(dp.ReplyError):
            dp.expand_reply(self.pkg, {"choices": [{"group_id": self.g_b1, "option_id": "researcher_only",
                                                     "engine_decision": "provide_input", "issue_ids": ["b1", "b2"],
                                                     "rationale": "x"}]})

    def test_l3_one_at_a_time_works(self):
        out = dp.expand_reply(self.pkg, {"choices": [{"group_id": self.g_b1, "option_id": "researcher_only",
                                                       "engine_decision": "provide_input", "issue_ids": ["b1"],
                                                       "rationale": "x", "input": {"k": 3}}]})
        self.assertEqual((out[0]["decision"], out[0]["input"]), ("provide_input", {"k": 3}))

    def test_keep_and_record_refused_for_non_waivable(self):
        with self.assertRaises(dp.ReplyError):
            dp.expand_reply(self.pkg, {"choices": [{"group_id": self.g_b2, "option_id": "keep_and_record",
                                                     "issue_ids": ["b2"], "rationale": "x"}]})

    def test_researcher_only_needs_an_explicit_engine_decision(self):
        with self.assertRaises(dp.ReplyError):
            dp.expand_reply(self.pkg, {"choices": [self.choice(option_id="researcher_only")]})
        with self.assertRaises(dp.ReplyError):                           # provide_input is not offered when nothing requires input
            dp.expand_reply(self.pkg, {"choices": [self.choice(option_id="researcher_only", engine_decision="provide_input")]})
        out = dp.expand_reply(self.pkg, {"choices": [self.choice(option_id="researcher_only", engine_decision="pause")]})
        self.assertEqual(out[0]["decision"], "pause")

    def test_issue_not_in_group_or_unknown_group_or_l1_is_refused(self):
        bad = [self.choice(issue_ids=["a3"]),                                                      # a3 is in another group
               self.choice(group_id="P-L2-99"),
               {"group_id": self.g_c, "option_id": "revise", "issue_ids": ["c1"], "rationale": "x"},   # L1: no decision
               self.choice(issue_ids=["zz"]), self.choice(issue_ids=[]), self.choice(option_id="accept_all")]
        for ch in bad:
            with self.assertRaises(dp.ReplyError, msg=str(ch)):
                dp.expand_reply(self.pkg, {"choices": [ch]})

    def test_rationale_is_required(self):
        for r in (None, "", "   "):
            with self.assertRaises(dp.ReplyError):
                dp.expand_reply(self.pkg, {"choices": [self.choice(rationale=r)]})

    def test_same_issue_twice_is_refused(self):
        with self.assertRaises(dp.ReplyError):
            dp.expand_reply(self.pkg, {"choices": [self.choice(), self.choice(option_id="revise")]})
        with self.assertRaises(dp.ReplyError):
            dp.expand_reply(self.pkg, {"choices": [self.choice(issue_ids=["a1", "a1"])]})

    def test_empty_reply_expands_to_nothing(self):
        self.assertEqual(dp.expand_reply(self.pkg, {"choices": []}), [])
        self.assertEqual(dp.expand_reply(self.pkg, {}), [])

    def test_refusal_expands_nothing_even_if_an_earlier_choice_was_valid(self):
        with self.assertRaises(dp.ReplyError):
            dp.expand_reply(self.pkg, {"choices": [self.choice(), self.choice(group_id="nope", issue_ids=["a3"])]})


@unittest.skipUnless(glob.glob(f"{R44}/C/RUN-*/memory.sqlite"), "R44 backup copies not available")
class TestHistoricalReports(unittest.TestCase):
    """Replay of every stored gate report of C, D, E (read-only, mode=ro): nothing lost, L3 never batchable."""

    def test_completeness_over_all_reports(self):
        n = 0
        for case in "CDE":
            db = glob.glob(f"{R44}/{case}/RUN-*/memory.sqlite")[0]
            con = sqlite3.connect("file:" + db.replace("\\", "/") + "?mode=ro", uri=True)
            for key, ver, pl in con.execute("select key,version,payload from entries where key like 'gate/G_/report'"):
                rep = json.loads(pl)
                pkg = dp.build_package(rep, [], [], {})
                self.assertEqual(sorted(dp.package_issue_ids(pkg)), sorted(i["issue_id"] for i in rep["issues"]), f"{case} {key} v{ver}")
                for g in pkg["groups"]:
                    self.assertEqual({m["level"] for m in g["members"]}, {g["level"]})
                    if g["level"] == "L3":
                        self.assertFalse(g["batchable"])
                n += 1
        self.assertEqual(n, 69)


if __name__ == "__main__":
    unittest.main()
