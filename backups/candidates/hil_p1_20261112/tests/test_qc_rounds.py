"""Q-1 grouping and per-round finding tracking (RD-Q1/RD-Q3-20261109). Read-only modules.

Unit tests use a hand-built view with explicit synthetic values; the integration
test drives a synthetic pilot case to an open G2 request and checks the CLI
commands and the G2 report section change nothing but access rows."""
from __future__ import annotations

import json
import unittest

from smpf_mas import issue_groups as ig
from smpf_mas import qc_rounds as q

from .helpers import TmpCase


class FakeView:
    """get(key, version=None) / latest_version(key) over {key: [v1, v2, ...]}."""

    def __init__(self, data: dict):
        self.data = data

    def latest_version(self, key):
        return len(self.data.get(key) or []) or None

    def get(self, key, version=None):
        vs = self.data.get(key) or []
        if not vs:
            return None
        return vs[(version or len(vs)) - 1]


def issue(iid, code, subject, *, res="open", waivable=True, ev=()):
    return {"issue_id": iid, "code": code, "subject": subject, "resolution": res, "waivable": waivable,
            "severity": "escalate", "evidence_ids": list(ev), "message": f"synthetic {code} on {subject}"}


def dr(rid, rels, text="t"):
    return {"requirement_id": rid, "requirement_text": text, "evidence_ids": ["E1"],
            "relations": [{"need_id": u, "strength": s} for u, s in rels.items()]}


REQS_V1 = {"requirements": [dr("DR01", {"UR01": 3, "UR02": 1}), dr("DR02", {"UR01": 9}), dr("DR03", {"UR02": 0})],
           "roof": []}
REQS_V2 = {"requirements": [dr("DR01", {"UR01": 3, "UR02": 0}), dr("DR02", {"UR01": 9}), dr("DR03", {"UR02": 0})],
           "roof": []}


def report(attempt, ver, issues):
    return {"attempt": attempt, "decision": "escalate_to_human", "issues": issues,
            "input_refs": {"requirements": {"key": "stage2/requirements", "version": ver}}}


def scenario():
    """Four G2 rounds:
    r1 (v1): REQUIREMENT_NEEDS_REVIEW DR02 (k1), QC doubt DR01×UR02 [E1], IMPORTANCE_MISSING UR01 (blocking).
       person: provide k, accept k1, revise DR01×UR02 -> 0 (v2).
    r2 (v2): k1 kept accepted; QC raises a NEW finding on DR02 [E2] whose content is unchanged since v1 (latent).
       person: revise DR02 text (v3) -> the content-bound acceptance of DR02 no longer applies.
    r3 (v3): REQUIREMENT_NEEDS_REVIEW DR02 again with a new content-bound id (reopened); QC raises the
       DR01×UR02 doubt again with the same evidence (repeated). person: accept both.
    r4 (v3): both accepted (kept); nothing open."""
    v3 = {"requirements": [dr("DR01", {"UR01": 3, "UR02": 0}), dr("DR02", {"UR01": 9}, text="t2"),
                           dr("DR03", {"UR02": 0})], "roof": []}
    reports = [
        report(1, 1, [issue("k1", "REQUIREMENT_NEEDS_REVIEW", "DR02"),
                      issue("s1", "SEMANTIC_QC_RELATION_DOUBT", "DR01", ev=["E1"]),
                      issue("m1", "IMPORTANCE_MISSING", "UR01", waivable=False)]),
        report(2, 2, [issue("k1", "REQUIREMENT_NEEDS_REVIEW", "DR02", res="waived_by_human"),
                      issue("s2", "SEMANTIC_QC_VAGUE_REQUIREMENT", "DR02", ev=["E2"])]),
        report(3, 3, [issue("k2", "REQUIREMENT_NEEDS_REVIEW", "DR02"),
                      issue("s3", "SEMANTIC_QC_RELATION_DOUBT", "DR01", ev=["E1"])]),
        report(4, 3, [issue("k2", "REQUIREMENT_NEEDS_REVIEW", "DR02", res="waived_by_human"),
                      issue("s3", "SEMANTIC_QC_RELATION_DOUBT", "DR01", ev=["E1"], res="waived_by_human")]),
    ]
    reqs = {f"REQ-{n}": {"request_id": f"REQ-{n}", "gate_id": "G2", "gate_attempt": n, "kind": "gate_issues",
                         "issues": r["issues"], "status": "resolved" if n < 4 else "open"}
            for n, r in enumerate(reports, 1)}
    decisions = [{"request_id": "REQ-1", "decision": "provide_input"},
                 {"request_id": "REQ-1", "decision": "accept", "issue_ids": ["k1"]},
                 {"request_id": "REQ-1", "decision": "request_revision"},
                 {"request_id": "REQ-2", "decision": "request_revision"},
                 {"request_id": "REQ-3", "decision": "accept", "issue_ids": ["k2", "s3"]}]
    qc = [{"subject_ref": {"key": "stage2/requirements", "version": n}, "status": "completed", "findings": []}
          for n in (1, 2, 3)]
    waivers = {"k1": {"code": "REQUIREMENT_NEEDS_REVIEW", "subject": "DR02", "request_id": "REQ-1"},
               "k2": {"code": "REQUIREMENT_NEEDS_REVIEW", "subject": "DR02", "request_id": "REQ-3"},
               "s3": {"code": "SEMANTIC_QC_RELATION_DOUBT", "subject": "DR01", "request_id": "REQ-3"}}
    return FakeView({"gate/G2/report": reports, "human/requests": [reqs], "human/decisions": [decisions],
                     "gate/G2/semantic_qc": qc, "stage2/requirements": [REQS_V1, REQS_V2, v3],
                     "workflow/waivers": [waivers]})


class TestRoundTracking(unittest.TestCase):
    def setUp(self):
        self.t = q.track(scenario(), "G2")
        self.r = self.t["rounds"]

    def status(self, n, iid):
        return next(it["status"] for it in self.r[n - 1]["items"] if it["issue_id"] == iid)

    def outcome(self, n, iid):
        return next(it["outcome"] for it in self.r[n - 1]["items"] if it["issue_id"] == iid)

    def test_statuses_per_round(self):
        self.assertEqual([self.status(1, x) for x in ("k1", "s1", "m1")], ["new"] * 3)
        self.assertEqual(self.status(2, "k1"), "accepted_kept")
        self.assertEqual(self.status(2, "s2"), "new")
        self.assertEqual(self.status(3, "k2"), "reopened")   # accepted before, content-bound id changed
        self.assertEqual(self.status(3, "s3"), "repeated")   # resolved by revision, raised again
        self.assertEqual(self.r[3]["status_counts"]["accepted_kept"], 2)
        self.assertEqual(self.t["totals"]["reopened"], 1)
        self.assertEqual(self.t["totals"]["repeated"], 1)

    def test_resolutions_and_categories(self):
        self.assertEqual(self.outcome(1, "k1"), "accepted")
        self.assertEqual(self.outcome(1, "s1"), "revised")
        self.assertEqual(self.outcome(1, "m1"), "input_provided")  # blocking + provide_input in that round
        self.assertEqual(self.r[0]["category_counts_open"], {"blocking": 1, "advisory": 1, "review": 1})
        self.assertEqual(self.outcome(3, "k2"), "accepted")
        self.assertEqual(self.r[3]["resolved_by_next_round"]["pending"], 0)
        self.assertEqual(self.r[0]["workload"]["human_decision_records"], 3)
        self.assertEqual(self.t["totals"]["rounds_with_human_decisions"], 3)

    def test_first_pass_coverage_counts_latent_findings(self):
        fp = self.t["first_pass"]
        self.assertEqual(fp["first_pass_findings"], 1)
        self.assertEqual([x["issue_id"] for x in fp["latent_later"]], ["s2"])  # DR02 unchanged v1 -> v2
        self.assertEqual(fp["coverage_proxy"], 0.5)
        self.assertIsNone(fp["coverage_ledger"])

    def test_markdown_lists_every_round_and_issue(self):
        md = q.render_markdown(self.t, "SYN")
        for iid in ("k1", "s1", "m1", "s2", "k2", "s3"):
            self.assertIn(f"`{iid}`", md)
        self.assertIn("重新開啟", md)
        self.assertIn("潛伏", md)


class TestGrouping(unittest.TestCase):
    def test_groups_link_by_dr_ur_and_evidence_and_keep_ids(self):
        issues = [issue("a", "SEMANTIC_QC_RELATION_DOUBT", "DR01", ev=["E1"]),
                  issue("b", "RELATION_NOT_EVALUATED", "DR02|UR05", waivable=False),
                  issue("c", "ROOF_NEEDS_REVIEW", "roof:DR01~DR03"),
                  issue("d", "SEMANTIC_QC_OTHER", "DR04", ev=["E1"]),
                  issue("e", "IMPORTANCE_MISSING", "UR05", waivable=False),
                  issue("f", "SEMANTIC_QC_OTHER", "DR09", ev=["E9"]),
                  issue("x", "SEMANTIC_QC_OTHER", "DR01", res="waived_by_human")]
        groups = ig.group_issues(issues)
        sets = sorted(sorted(g["issue_ids"]) for g in groups)
        self.assertEqual(sets, [["a", "c", "d"], ["b", "e"], ["f"]])
        ids = [x for g in groups for x in g["issue_ids"]]
        self.assertEqual(sorted(ids), ["a", "b", "c", "d", "e", "f"])  # every open issue once; accepted one left out
        g1 = next(g for g in groups if "a" in g["issue_ids"])
        self.assertIn("Evidence E1", g1["shared"])
        self.assertIn("DR DR01", g1["shared"])

    def test_reopen_preview_and_principle_sweep(self):
        v = scenario()
        pre = ig.reopen_preview(v, "G2", ["DR02"])
        self.assertEqual(sorted(p["issue_id"] for p in pre), ["k1", "k2"])
        doubt = issue("s9", "SEMANTIC_QC_RELATION_DOUBT", "DR01", ev=["E1"])
        doubt["message"] = "DR01 x UR01 looks too strong (synthetic)"
        sweep = ig.principle_sweep(REQS_V1, doubt)
        self.assertEqual(sweep, [{"need_id": "UR01", "nonzero_cells": [
            {"requirement_id": "DR01", "strength": 3, "evidence_ids": ["E1"]},
            {"requirement_id": "DR02", "strength": 9, "evidence_ids": ["E1"]}]}])

    def test_rendered_section_has_history_and_no_decision(self):
        v = scenario()
        req = v.get("human/requests")["REQ-3"]
        lines, groups = ig.render_groups(v, req, REQS_V2)
        md = "\n".join(lines)
        self.assertIn("`k2`", md)
        self.assertIn("`s3`", md)
        self.assertIn("先前 issue ID `s1`", md)  # decision history keeps the earlier ID
        self.assertIn("逐項決定", md)
        self.assertEqual([g["issue_ids"] for g in groups], [["s3"], ["k2"]])
        self.assertEqual(groups[1]["reopen_if_revised"], ["k1", "k2"])


class TestCLIIntegration(TmpCase):
    def test_commands_and_g2_section_change_nothing_but_access_rows(self):
        from smpf_mas import g2_adjudication as g2
        from smpf_mas.cli import main
        from tests import test_g2_report as g2t
        t = g2t.TestG2Report()
        t.tmp, t.runs = self.tmp, self.runs
        case, run, req = t._to_g2()
        md, ws = g2.render_report(run, req)
        self.assertIn("## 1A. 相關議題分組", md)
        listed = {x for g in ws["item_groups"] for x in g["issue_ids"]}
        self.assertEqual(listed, {i["issue_id"] for i in req["issues"] if i["resolution"] == "open"})
        run.close()
        before = g2t.state_digest(run.run_dir)
        out = self.tmp / "rep"
        self.assertEqual(main(["qc-rounds", str(run.run_dir), "--out", str(out)]), 0)
        self.assertEqual(main(["issue-groups", str(run.run_dir), "--out", str(out)]), 0)
        after = g2t.state_digest(run.run_dir)
        self.assertEqual({k: before[k] for k in ("run.json", "log", "tables")},
                         {k: after[k] for k in ("run.json", "log", "tables")})
        self.assertEqual({op for _, op in after["access"][len(before["access"]):]}, {"read"})
        tr = json.loads((out / "QC_rounds_G2.json").read_text(encoding="utf-8"))
        self.assertEqual(tr["rounds"][-1]["resolved_by_next_round"]["pending"],
                         tr["rounds"][-1]["workload"]["open_items"])
        grp = json.loads((out / f"G2_groups_{req['request_id']}.json").read_text(encoding="utf-8"))
        self.assertEqual({x for g in grp["groups"] for x in g["issue_ids"]}, listed)


if __name__ == "__main__":
    unittest.main()
