"""P1 candidate (researcher round 19): an impact QC that raised findings is followed, in the same
round, by the full QC; one consolidated open list. Isolated test; opt-in config `qc_same_round_full`.

Pins: off by default (the 0.4.8 behaviour is unchanged); the full review stays independent (no
earlier QC output); a full review with findings still blocks the gate; nothing is merged or waived by
the engine; same-cause issues are listed together for presentation only, each with its own issue ID."""
import json
from pathlib import Path

from smpf_mas import issue_groups
from smpf_mas.agents.backends import ClaudeCodeTaskBackend
from smpf_mas.agents.quality import QualityChecker
from smpf_mas.util import read_json

from tests import test_g2_targeted as e1
from tests.helpers import SYN, decide
from tests.test_phase3_claude_code import fixture_answer
from tests.test_qc_q2q3 import IMPACT_FINDING, Base, QCDriver

FULL_FINDING = {"subject": "DR02", "code": "VAGUE_REQUIREMENT", "evidence_ids": [],
                "message": "the full review raises the same DR02 problem in its own words (synthetic finding)"}
OTHER_FINDING = {"subject": "DR01", "code": "EVIDENCE_DOES_NOT_SUPPORT", "evidence_ids": [],
                 "message": "the full review also finds a separate DR01 problem (synthetic finding)"}


class P1Driver(QCDriver):
    full_findings = None

    def answer(self, pending):
        rest = []
        for t in pending:
            pk = read_json(t["packet_path"])
            if pk["task"] == "semantic_qc" and pk["inputs"].get("review_scope") == "full" and self.full_findings \
                    and pk["inputs"].get("human_adjudication"):
                self.packets.append(pk)
                ans = fixture_answer(SYN[0], pk, {"G2": self.full_findings})
                self.full_findings = None
                Path(pk["output_path"]).write_text(json.dumps(ans, ensure_ascii=False), encoding="utf-8")
            else:
                rest.append(t)
        super().answer(rest)


class P1Base(Base):
    P1 = True

    def to_g2(self, drv):
        t = e1.TestG2TargetedRevision()
        t.tmp, t.runs = self.tmp, self.runs
        case, run = self.mas(SYN[0], config={"semantic_qc": True, "qc_same_round_full": self.P1},
                             backend=ClaudeCodeTaskBackend())
        st = run.advance()
        for _ in range(30):
            if st["status"] == "awaiting_agent":
                drv.answer(st["pending_tasks"])
                st = run.advance()
            elif st["phase"] == "G1":
                decide(run, "accept")
                st = run.advance()
            else:
                break
        self.assertEqual((st["phase"], st["status"]), ("G2", "awaiting_human"))
        return case, run


class TestOffByDefault(P1Base):
    P1 = False

    def test_flag_off_keeps_the_0_4_8_behaviour(self):
        drv = P1Driver(impact_findings=[IMPACT_FINDING])
        case, run = self.to_g2(drv)
        n0 = len(drv.qc_packets())
        decide(run, "request_revision", target_stage="stage2", payload=e1.revision())
        self.settle(run, drv)
        self.assertEqual([p["inputs"]["review_scope"] for p in drv.qc_packets()[n0:]], ["impact"])


class TestSameRoundFull(P1Base):
    def revise(self, drv):
        case, run = self.to_g2(drv)
        n0 = len(drv.qc_packets())
        decide(run, "request_revision", target_stage="stage2", payload=e1.revision())
        st = self.settle(run, drv)
        return run, n0, st

    def test_impact_findings_are_followed_by_the_full_review_in_the_same_round(self):
        drv = P1Driver(impact_findings=[IMPACT_FINDING])
        run, n0, st = self.revise(drv)
        self.assertEqual((st["phase"], st["status"]), ("G2", "awaiting_human"))
        pks = drv.qc_packets()[n0:]
        self.assertEqual([p["inputs"]["review_scope"] for p in pks], ["impact", "full"])
        full = pks[1]
        # independence: the full review sees no earlier QC output and no accepted finding
        self.assertEqual(full["inputs"]["human_adjudication"]["accepted_findings"], [])
        for k in ("checklist_results", "coverage", "findings", "verdict_by_item", "change_impact"):
            self.assertNotIn(f'"{k}"', json.dumps(full["inputs"]))
        self.assertNotIn(IMPACT_FINDING["message"], json.dumps(full["inputs"], ensure_ascii=False))
        rec = self.qc(run)
        self.assertTrue(QualityChecker.qualifies_for_approval(rec))
        self.assertEqual(rec["trigger"], "same_round_full_review")

    def test_the_impact_finding_stays_an_open_issue_and_the_gate_is_blocked(self):
        drv = P1Driver(impact_findings=[IMPACT_FINDING])
        run, n0, st = self.revise(drv)
        rep = run.ctx.memory.view("human").get("gate/G2/report")
        self.assertEqual(rep["decision"], "escalate_to_human")
        open_ = [i for i in run.requests()[0]["issues"] if i["resolution"] == "open"]
        self.assertIn(("SEMANTIC_QC_VAGUE_REQUIREMENT", "DR02"), {(i["code"], i["subject"]) for i in open_})
        self.assertEqual(dict(run.ctx.memory.view("human").get("workflow/waivers") or {}), {})

    def test_full_findings_join_the_list_each_with_its_own_issue_id_and_nothing_is_merged(self):
        drv = P1Driver(impact_findings=[IMPACT_FINDING])
        case, run = self.to_g2(drv)
        drv.full_findings = [FULL_FINDING, OTHER_FINDING]
        n0 = len(drv.qc_packets())
        decide(run, "request_revision", target_stage="stage2", payload=e1.revision())
        self.settle(run, drv)
        self.assertEqual([p["inputs"]["review_scope"] for p in drv.qc_packets()[n0:]], ["impact", "full"])
        open_ = [i for i in run.requests()[0]["issues"] if i["resolution"] == "open"]
        sem = [i for i in open_ if i["code"].startswith("SEMANTIC_QC_")]
        self.assertEqual(len(sem), 3)                           # 1 impact + 2 full, none dropped
        self.assertEqual(len({i["issue_id"] for i in sem}), 3)  # distinct issue IDs
        self.assertTrue(all(i["waivable"] for i in sem))
        groups = issue_groups.group_issues(open_)
        sets = [s for g in groups for s in g["same_cause"]]
        dr02 = sorted(i["issue_id"] for i in sem if i["subject"] == "DR02")
        self.assertEqual(len(dr02), 2)
        self.assertIn(dr02, sets)                               # same code + subject: listed together

    def test_deciding_every_issue_lets_the_gate_pass_only_after_the_full_review_that_exists(self):
        drv = P1Driver(impact_findings=[IMPACT_FINDING])
        run, n0, st = self.revise(drv)
        decide(run, "accept")  # explicit acceptance by the person
        st = self.settle(run, drv)
        scopes = [p["inputs"]["review_scope"] for p in drv.qc_packets()[n0:]]
        self.assertEqual(scopes, ["impact", "full"])  # no third review: the full one already exists
        self.assertNotIn(st["phase"], ("stage2", "G2"))

    def test_a_clean_impact_review_costs_the_same_as_before(self):
        drv = P1Driver()
        run, n0, st = self.revise(drv)
        self.assertEqual([p["inputs"]["review_scope"] for p in drv.qc_packets()[n0:]], ["impact", "full"])


class TestSameCauseSets(P1Base):
    def test_sets_need_two_issues_with_the_same_code_and_subject(self):
        def mk(i, c, s):
            return {"issue_id": i, "code": c, "subject": s}
        sets = issue_groups.same_cause_sets([mk("a", "X", "DR1"), mk("b", "X", "DR1"), mk("c", "Y", "DR1"),
                                             mk("d", "X", "DR2")])
        self.assertEqual(sets, [["a", "b"]])
