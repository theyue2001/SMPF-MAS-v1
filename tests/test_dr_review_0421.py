"""Engine 0.42.1: central human-review presentation, one card per DR (smpf_mas/dr_review.py).

Presentation only: every open issue stays one decision line with its own issue_id; each mandatory-review pair keeps its own
row and status; the module never writes anything and never lifts a mandatory block."""
import copy
import json
import re
import unittest
from pathlib import Path

from smpf_mas import decision_package as dp, dr_review, rules_r3, safety_review
from smpf_mas.agents.backends import ClaudeCodeTaskBackend
from smpf_mas.cases import load_case
from smpf_mas.util import read_json
from smpf_mas.workflow import MASRun
from smpf_mas import g2_adjudication as g2

from tests.helpers import SYN, TmpCase, submit_output
from tests import manual_states as ms
from tests.test_g2_report import CLUE, CLUE_RATING, G2Driver, state_digest
from tests.test_phase3_claude_code import fixture_answer

ROOT = Path(__file__).resolve().parents[1]


def mk(iid, code, subject, severity="escalate", waivable=True, evidence=(), resolution="open", message="m"):
    return {"issue_id": iid, "code": code, "severity": severity, "subject": subject, "message": message,
            "waivable": waivable, "requires_input": None, "evidence_ids": list(evidence), "resolution": resolution}


def issues():
    return [
        mk("a1", "R3_TAGGED_ASSUMPTION_CONFIRM", "DR03", evidence=("E01",)),
        mk("a2", "DR_TECHNICAL_ASSUMPTION_UNVERIFIED", "DR03"),
        mk("a3", "NEGATIVE_IMPACT_REVIEW", "DR03|UR02", evidence=("E02",)),
        mk("a4", "ROOF_NEEDS_REVIEW", "roof:DR02~DR03"),
        mk("a5", "AGENT_REPORTED_CONFLICT", "need_structurer", message="[design_conflict] DR05+DR03 | E01,E04 | description"),
        mk("a6", "IMPORTANCE_MISSING", "UR01", severity="blocked", waivable=False),
        mk("a7", "SEMANTIC_QC_NOT_PERFORMED", "stage2/requirements", waivable=False),
        mk("a8", "REQUIREMENT_NEEDS_REVIEW", "DR12"),
        mk("z1", "ROOF_NEEDS_REVIEW", "roof:DR01~DR02", resolution="informational"),
        mk("z2", "REQUIREMENT_NEEDS_REVIEW", "DR07", resolution="waived_by_human"),
    ]


PAYLOAD = {"requirements": [{"requirement_id": f"DR{n:02d}", "requirement_text": f"text {n}", "status": "proposed",
                             "linked_need_ids": ["UR01"], "evidence_ids": ["E01"]} for n in range(1, 13)]}


def mandatory():
    return [{"requirement_id": "DR03", "category": "privacy", "status": "pending", "review_id": None, "reviewer_id": None,
             "simulated": False, "note": "privacy note", "block_confirmed": False, "source": "safety_review"},
            {"requirement_id": "DR03", "category": "safety", "status": "block", "review_id": "SR-1", "reviewer_id": "named-1",
             "simulated": False, "note": "safety note", "block_confirmed": True, "source": "safety_review"},
            {"requirement_id": "DR09", "category": "accessibility", "status": "pass", "review_id": "SR-2",
             "reviewer_id": "named-2", "simulated": False, "note": None, "block_confirmed": False,
             "source": "safety_review"}]


class Cards(unittest.TestCase):
    def setUp(self):
        self.iss, self.mand = issues(), mandatory()
        self.c = dr_review.build(self.iss, PAYLOAD, self.mand)

    def card(self, dr):
        return next(c for c in self.c["dr_cards"] if c["dr"] == dr)

    def test_every_open_issue_appears_exactly_once_and_closed_ones_never(self):
        ids = [x["issue_id"] for c in self.c["dr_cards"] for x in c["items"]] + [x["issue_id"] for x in self.c["non_dr"]]
        self.assertEqual(sorted(ids), sorted(i["issue_id"] for i in self.iss if i["resolution"] == "open"))
        self.assertEqual(len(ids), len(set(ids)))
        self.assertTrue(self.c["invariants"]["every_open_issue_once"])
        self.assertNotIn("z1", ids)
        self.assertNotIn("z2", ids)

    def test_the_items_of_one_dr_sit_on_one_card_and_each_keeps_its_own_issue_id_and_decision(self):
        c = self.card("DR03")
        self.assertEqual({x["issue_id"] for x in c["items"]}, {"a1", "a2", "a3", "a5"})
        self.assertTrue(all(x["own_decision"] for x in c["items"]))
        self.assertEqual({x["code"] for x in c["items"]},
                         {"R3_TAGGED_ASSUMPTION_CONFIRM", "DR_TECHNICAL_ASSUMPTION_UNVERIFIED", "NEGATIVE_IMPACT_REVIEW",
                          "AGENT_REPORTED_CONFLICT"})

    def test_a_cross_dr_item_has_one_decision_line_and_only_a_reference_elsewhere(self):
        roof = [x for c in self.c["dr_cards"] for x in c["items"] if x["issue_id"] == "a4"]
        self.assertEqual(len(roof), 1)
        self.assertIn("a4", {x["issue_id"] for x in self.card("DR02")["items"]})  # owner = first DR of the pair
        self.assertEqual([(x["issue_id"], x["decided_on_card"]) for x in self.card("DR03")["see_also"] if x["issue_id"] == "a4"],
                         [("a4", "DR02")])
        conflict_ref = [x for x in self.card("DR05")["see_also"] if x["issue_id"] == "a5"]
        self.assertEqual([x["decided_on_card"] for x in conflict_ref], ["DR03"])
        self.assertEqual(self.card("DR05")["items"], [])

    def test_items_with_no_dr_stay_on_a_separate_list(self):
        self.assertEqual({x["issue_id"] for x in self.c["non_dr"]}, {"a6", "a7"})

    def test_mandatory_pairs_keep_their_own_row_status_and_reviewer(self):
        rows = {m["category"]: m for m in self.card("DR03")["mandatory"]}
        self.assertEqual(set(rows), {"privacy", "safety"})  # two categories, two rows: never merged
        self.assertEqual((rows["privacy"]["status"], rows["privacy"]["settled"]), ("pending", False))
        self.assertEqual((rows["safety"]["status"], rows["safety"]["settled"], rows["safety"]["reviewer_id"]),
                         ("block", False, "named-1"))
        self.assertTrue(rows["safety"]["block_confirmed"])
        ledger = [(m["requirement_id"], m["category"], m["status"]) for m in self.c["mandatory_ledger"]]
        self.assertEqual(ledger, [("DR03", "privacy", "pending"), ("DR03", "safety", "block"), ("DR09", "accessibility", "pass")])

    def test_the_statuses_are_copied_from_the_records_never_changed_by_the_presentation(self):
        before = copy.deepcopy(self.mand)
        iss_before = copy.deepcopy(self.iss)
        c = dr_review.build(self.iss, PAYLOAD, self.mand)
        dr_review.render(c)
        dr_review.worksheet_summary(c)
        self.assertEqual(self.mand, before)
        self.assertEqual(self.iss, iss_before)  # no resolution, severity or waivable flag moved
        for m in self.mand:
            got = next(x for x in c["mandatory_ledger"] if (x["requirement_id"], x["category"]) == (m["requirement_id"], m["category"]))
            self.assertEqual(got["status"], m["status"])
        self.assertEqual(sorted(m["category"] for card in c["dr_cards"] for m in card["mandatory"]),
                         sorted(m["category"] for m in self.mand))

    def test_a_dr_with_a_mandatory_pair_and_no_open_issue_is_still_shown(self):
        c = self.card("DR09")
        self.assertEqual(c["items"], [])
        self.assertEqual([m["status"] for m in c["mandatory"]], ["pass"])
        text = "\n".join(dr_review.render(self.c))
        self.assertIn("DR 卡片：DR09", text)
        self.assertIn("強制覆核總帳", text)
        self.assertIn("否（仍列於此）", text)

    def test_the_text_says_that_nothing_is_lifted_and_never_claims_a_release(self):
        text = "\n".join(dr_review.render(self.c))
        for must in ("不解除任何強制覆核", "每個議題仍保留自己的 issue ID，逐項決定", "具名真人", "各類別獨立"):
            self.assertIn(must, text)
        for never in ("已解除", "視為通過", "一併核准", "全部接受", "同一個決定：是"):
            self.assertNotIn(never, text)

    def test_every_decision_line_of_the_text_has_its_issue_id_and_the_counts_match(self):
        text = "\n".join(dr_review.render(self.c))
        for i in self.iss:
            if i["resolution"] == "open":
                self.assertIn(f"`{i['issue_id']}`", text)
        self.assertIn("待決議題 8 項 → 決定行 8 項", text)
        self.assertEqual(self.c["invariants"]["mandatory_pairs"], 3)

    def test_the_module_cannot_write_anything(self):
        src = (ROOT / "smpf_mas" / "dr_review.py").read_text(encoding="utf-8")
        for forbidden in (".put(", ".event(", "submit_decision", "safety_review.submit", "waivers", "add_waiver", "open(", "write_text",
                          "invalidate(", "resolution\"] ="):
            self.assertNotIn(forbidden, src, forbidden)

    def test_without_mandatory_rows_the_cards_still_cover_every_issue(self):
        c = dr_review.build(self.iss, PAYLOAD, None)
        self.assertTrue(c["invariants"]["every_open_issue_once"])
        self.assertEqual(c["mandatory_ledger"], [])


class MandatoryRows(unittest.TestCase):
    """The rows are copied from the engine's own records (R3: shared safety review; otherwise the older states)."""

    @staticmethod
    def view(records=()):
        text = "The device records the child's voice."
        store = {"stage2/requirements": {"requirements": [{"requirement_id": "DR03", "requirement_text": text}],
                                         "mandatory_review_tags": [
                                             {"requirement_id": "DR03", "category": "privacy", "note": "voice"},
                                             {"requirement_id": "DR03", "category": "safety", "note": "child"}]},
                 "human/safety_reviews": {"reviews": list(records)}}

        class V:
            def get(self, key, version=None):
                return store.get(key)
        return V()

    def test_an_r3_run_copies_one_row_per_dr_and_category_from_the_safety_review(self):
        v = self.view()
        rows = dr_review.mandatory_rows(v, {"rule_revision": rules_r3.RULE_REVISION})
        engine = safety_review.states(v, "B1")
        self.assertEqual([(r["requirement_id"], r["category"], r["status"]) for r in rows],
                         [(r["requirement_id"], r["category"], r["status"]) for r in engine])
        self.assertEqual([r["status"] for r in rows], ["pending", "pending"])
        self.assertTrue(all(r["source"] == "safety_review" for r in rows))

    def test_presenting_the_rows_leaves_the_records_and_the_engine_states_unchanged(self):
        v = self.view()
        before = json.dumps(safety_review.states(v, "B1"), sort_keys=True, default=str)
        central = dr_review.build([mk("a1", "R3_TAGGED_ASSUMPTION_CONFIRM", "DR03")], PAYLOAD,
                                  dr_review.mandatory_rows(v, {"rule_revision": rules_r3.RULE_REVISION}))
        dr_review.render(central)
        self.assertEqual(json.dumps(safety_review.states(v, "B1"), sort_keys=True, default=str), before)
        self.assertEqual({m["status"] for c in central["dr_cards"] for m in c["mandatory"]}, {"pending"})
        # a decision on the issue is not a review: the pair is still unsettled after anything the screen shows
        self.assertFalse(any(m["settled"] for c in central["dr_cards"] for m in c["mandatory"]))

    def test_a_non_r3_run_falls_back_to_the_older_states_with_their_own_names(self):
        class V:
            def get(self, key, version=None):
                return {"stage2/requirements": {"requirements": [], "mandatory_review_tags": [
                    {"requirement_id": "DR03", "category": "regulatory", "note": "law"}]}}.get(key)
        rows = dr_review.mandatory_rows(V(), {})
        self.assertEqual([(r["requirement_id"], r["category"], r["status"], r["source"]) for r in rows],
                         [("DR03", "regulatory", "pending", "mandatory_review")])


class PackageIndex(unittest.TestCase):
    def report(self):
        return {"gate_id": "G2", "attempt": 5, "decision": "escalate", "summary": {}, "numeric_thresholds": "not_calibrated",
                "issues": [i for i in issues() if i["code"] not in ("SEMANTIC_QC_NOT_PERFORMED",)]}

    def test_the_index_lists_each_member_once_and_the_groups_and_options_are_unchanged(self):
        pkg = dp.build_package(self.report(), [], [], {})
        idx = [x["issue_id"] for v in pkg["dr_index"].values() for x in v]
        members = [m["issue_id"] for g in pkg["groups"] for m in g["members"]]
        self.assertEqual(sorted(idx), sorted(members))
        self.assertEqual(len(idx), len(set(idx)))
        self.assertEqual(sorted(dp.package_issue_ids(pkg)), sorted(i["issue_id"] for i in self.report()["issues"]))
        self.assertIn("DR02", pkg["dr_index"])  # the roof pair is indexed under its first DR only
        self.assertNotIn("a4", [x["issue_id"] for x in pkg["dr_index"].get("DR03", [])])

    def test_a_reply_naming_one_issue_decides_only_that_issue_not_the_rest_of_the_dr(self):
        pkg = dp.build_package(self.report(), [], [], {})
        g = next(g for g in pkg["groups"] if g["needs_human_decision"] and "a2" in g["issue_ids"])
        drafts = dp.expand_reply(pkg, {"choices": [{"group_id": g["group_id"], "issue_ids": ["a2"],
                                                    "option_id": "keep_and_record", "rationale": "reason (test)"}]})
        self.assertEqual([d["issue_id"] for d in drafts], ["a2"])
        self.assertTrue(all(d["status"] == "draft" and d["submitted"] is False for d in drafts))


class G2ReportWithTags(TmpCase):
    """Through a real run at an open G2 request that carries two mandatory categories on one DR."""

    class Driver(G2Driver):
        def answer(self, pending):
            for t in pending:
                pk = read_json(t["packet_path"])
                if pk["task"] != "translate_qfd":
                    super().answer([t])
                    continue
                # the parent's answer, then the tags are added to its output
                ans = fixture_answer(self.folder, pk, {"G2": []})
                ans["importance_proposals"] = [
                    {"need_id": n, "candidate_score": None, "evidence_ids": [], "rationale": "", "score_source": "ai_estimate",
                     "status": "abstain", "uncertainty_note": "synthetic", "rubric_anchor": None}
                    for n in pk["inputs"]["importance_needed_for"]]
                reqs = {r["requirement_id"]: r for r in ans["requirements"]}
                reqs["DR01"]["status"] = "needs_review"
                ans["mandatory_review_tags"] = [
                    {"requirement_id": "DR01", "category": "privacy", "note": "synthetic privacy note"},
                    {"requirement_id": "DR01", "category": "safety", "note": "synthetic safety note"},
                    {"requirement_id": "DR03", "category": "accessibility", "note": "synthetic accessibility note"}]
                ans["roof"] = [{"requirement_a": "DR01", "requirement_b": "DR03", "correlation": "weak_negative",
                                "rationale": "synthetic roof rationale", "evidence_ids": ["E001"], "status": "needs_review"}]
                submit_output(pk, json.dumps(ans, ensure_ascii=False), encoding="utf-8")

    def to_g2(self):
        case = load_case(SYN[0])
        case.importance_records = [CLUE_RATING]
        case.need_clues = [CLUE]
        run = MASRun.create(case, "B1", ClaudeCodeTaskBackend(), {"semantic_qc": True}, self.runs)
        drv = self.Driver(SYN[0])
        st = run.advance()
        while st["status"] == "awaiting_agent":
            drv.answer(st["pending_tasks"])
            st = run.advance()
        self.assertEqual((st["phase"], st["status"]), ("G2", "awaiting_human"))
        return run, run.requests()[0]

    def test_the_report_has_the_dr_cards_with_each_mandatory_category_and_the_worksheet_index(self):
        run, req = self.to_g2()
        md, ws = g2.render_report(run, req)
        self.assertIn("## 1B. 以 DR 為單位的集中審查", md)
        sect = md.split("## 1B.")[1].split("\n## 2.")[0]
        dr01 = sect.split("DR 卡片：DR01")[1].split("DR 卡片：")[0]
        self.assertIn("隱私", dr01)
        self.assertIn("安全", dr01)
        self.assertIn("尚無覆核", dr01)
        self.assertIn("DR 卡片：DR03", sect)
        opened = {i["issue_id"] for i in req["issues"] if i["resolution"] == "open"}
        self.assertTrue(ws["dr_central"]["invariants"]["every_open_issue_once"])
        indexed = {x for c in ws["dr_central"]["dr_cards"] for x in c["issue_ids"]} | set(ws["dr_central"]["non_dr_issue_ids"])
        self.assertEqual(indexed, opened)
        mand = {(c["dr"], m["category"], m["status"]) for c in ws["dr_central"]["dr_cards"] for m in c["mandatory"]}
        self.assertEqual(mand, {("DR01", "privacy", "pending"), ("DR01", "safety", "pending"),
                                ("DR03", "accessibility", "pending")})
        self.assertEqual(len(ws["item_decisions"]["requirements"]) >= 1, True)  # the per-item worksheet is still there

    def test_rendering_it_changes_nothing_in_the_run_and_leaves_the_mandatory_pairs_unsettled(self):
        run, req = self.to_g2()
        before_req = copy.deepcopy(req)
        before = state_digest(run.run_dir)
        g2.render_report(run, req)
        from smpf_mas import dr_review as d
        d.render_for_view(run.ctx.memory.view("human"), req, None, run.ctx.config)
        after = state_digest(run.run_dir)
        for k in ("run.json", "log", "tables"):
            self.assertEqual(before[k], after[k], k)
        self.assertEqual({op for _, op in after["access"][len(before["access"]):]}, {"read"})
        self.assertEqual(req, before_req)
        self.assertEqual(run.requests()[0]["issues"], before_req["issues"])  # no issue changed state
        _, central = d.render_for_view(run.ctx.memory.view("human"), req, None, run.ctx.config)
        self.assertFalse(any(m["settled"] for c in central["dr_cards"] for m in c["mandatory"]))
        self.assertEqual(run.ctx.memory.view("human").get("human/decisions") or [], [])

    def test_the_dr_review_command_writes_reports_outside_the_run_and_changes_nothing_in_it(self):
        import argparse
        import tempfile
        from smpf_mas import cli
        run, req = self.to_g2()
        before = state_digest(run.run_dir)
        out = Path(tempfile.mkdtemp(prefix="smpf_drrev_out_"))
        rc = cli.cmd_dr_review(argparse.Namespace(run_dir=str(run.run_dir), out=str(out)))
        self.assertEqual(rc, 0)
        md = next(out.glob("G2_dr_review_*.md")).read_text(encoding="utf-8")
        js = json.loads(next(out.glob("G2_dr_review_*.json")).read_text(encoding="utf-8"))
        self.assertIn("DR 卡片：DR01", md)
        self.assertTrue(js["invariants"]["every_open_issue_once"])
        after = state_digest(run.run_dir)
        for k in ("run.json", "log", "tables"):
            self.assertEqual(before[k], after[k], k)

    def test_a_decision_on_one_issue_does_not_touch_the_others_of_the_same_dr(self):
        run, req = self.to_g2()
        _, central = dr_review.render_for_view(run.ctx.memory.view("human"), req, None, run.ctx.config)
        dr01 = next(c for c in central["dr_cards"] if c["dr"] == "DR01")
        self.assertGreaterEqual(len(dr01["items"]), 1)
        # the engine's accept is per issue: accept the first waivable one and see the others on that DR stay open
        pick = next(x for x in dr01["items"] if x["waivable"])
        run.submit_decision({"request_id": req["request_id"], "decision": "accept", "issue_ids": [pick["issue_id"]],
                             "reviewer_id": "t1", "reviewer_role": "synthetic_test_reviewer", "rationale": "test (synthetic)",
                             "channel": "test"})
        st = run.advance()
        self.assertEqual((st["phase"], st["status"]), ("G2", "awaiting_human"))
        now = run.requests()[0]
        _, central2 = dr_review.render_for_view(run.ctx.memory.view("human"), now, None, run.ctx.config)
        ids2 = {x["issue_id"] for c in central2["dr_cards"] for x in c["items"]}
        self.assertNotIn(pick["issue_id"], ids2)
        for x in dr01["items"]:
            if x["issue_id"] != pick["issue_id"]:
                self.assertIn(x["issue_id"], ids2, x["code"])  # still asked
        rows = {(m["category"], m["status"]) for c in central2["dr_cards"] if c["dr"] == "DR01" for m in c["mandatory"]}
        self.assertEqual(rows, {("privacy", "pending"), ("safety", "pending")})  # an accept is not a review


def _sha(p):
    import hashlib
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


class ManualSync0421(unittest.TestCase):
    PROP = ROOT / "docs" / "r3_dr_review_0421_proposed"
    PREV = ROOT / "docs" / "r3_qfd1_bud1_proposed"
    OLDER = ROOT / "docs" / "r3_cov1_gen4_proposed"
    FILES = {"02_SMPF_Method_Rules/R3_03_多代理系統操作規則.md": "R3_03_多代理系統操作規則.md",
             "05_Workflow_and_Stage_Gates/02_人工介入與狀態回復.md": "人工介入與狀態回復.md",
             "02_SMPF_Method_Rules/00_兩組共同分析規則_R3.md": "兩組共同分析規則_R3.md"}

    def test_the_apply_script_pins_every_accepted_old_state_and_the_prepared_files(self):
        script = (self.PROP / "apply_dr_review_manual.sh").read_text(encoding="utf-8")
        for rel, name in self.FILES.items():
            self.assertIn(_sha(self.PROP / name), script)  # the new text
            self.assertIn(_sha(self.OLDER / name), script)  # 0.41.0 (the live state when this was written)
            if name != "兩組共同分析規則_R3.md":
                self.assertIn(_sha(self.PREV / name), script)  # 0.42.0
        self.assertIn("dev/g2-budget-0420-20261216", script)
        self.assertIn("does NOT commit", script)

    def test_each_live_manual_is_in_a_recorded_state(self):
        # any later recorded state (0.43.0 ... 0.45.0, docs/r3_gen*_proposed) is valid too; a text in none of them still fails
        recorded = ms.recorded_hashes() | {_sha(self.OLDER / n) for n in self.FILES.values()} | {_sha(self.PREV / n) for n in self.FILES.values()} | {_sha(self.PROP / n) for n in self.FILES.values()}
        for rel, name in self.FILES.items():
            self.assertIn(_sha(ROOT / rel), recorded, rel)

    def test_the_new_b1_text_only_adds_the_presentation_rule_and_the_common_text_is_unchanged(self):
        self.assertEqual(_sha(self.PROP / "兩組共同分析規則_R3.md"), _sha(self.PREV / "兩組共同分析規則_R3.md"))
        man = (self.PROP / "R3_03_多代理系統操作規則.md").read_text(encoding="utf-8")
        prev = (self.PREV / "R3_03_多代理系統操作規則.md").read_text(encoding="utf-8")
        block = man[man.index("- 集中人工審查呈現（引擎 0.42.1"):man.index("GEN5／BUD1 與集中呈現不新增")]
        self.assertEqual(man.replace(block, "").replace("GEN5／BUD1 與集中呈現不新增", "GEN5／BUD1 不新增"), prev)
        for must in ("同一張 DR 卡片", "只標「另見」", "每個議題保留自己的議題 ID", "不合併類別", "不視為已審查",
                     "不因集中、預算用完或其他議題被決定而解除", "具名真人登錄的覆核紀錄", "強制覆核總帳"):
            self.assertIn(must, block)
        hi = (self.PROP / "人工介入與狀態回復.md").read_text(encoding="utf-8")
        prev_hi = (self.PREV / "人工介入與狀態回復.md").read_text(encoding="utf-8")
        self.assertEqual(hi[:len(prev_hi)], prev_hi)  # appended only
        for must in ("dr-review", "1B. 以 DR 為單位的集中審查", "不解除任何阻擋", "safety-review", "模擬紀錄不取代具名覆核者"):
            self.assertIn(must, hi[len(prev_hi):])

    def test_a_package_never_gets_the_presentation_text(self):
        tpl = ROOT / "configs" / "isolation" / "templates"
        for p in (tpl / "A").rglob("*.md"):
            t = p.read_text(encoding="utf-8")
            self.assertNotIn("集中人工審查呈現", t, str(p))
        common = (self.PROP / "兩組共同分析規則_R3.md").read_text(encoding="utf-8")
        self.assertNotIn("DR 卡片", common)

    def test_the_apply_script_works_on_a_copy_is_repeatable_and_refuses_an_unknown_state(self):
        import shutil
        import subprocess
        import tempfile
        tmp = Path(tempfile.mkdtemp(prefix="smpf_apply_"))
        try:
            repo = tmp / "repo"
            for rel in (*self.FILES, "configs/isolation/templates/B1/多代理系統操作規則.md",
                        "configs/isolation/templates/A/共同分析規則/01_兩組共同分析規則.md",
                        "configs/isolation/templates/B1/共同分析規則/01_兩組共同分析規則.md"):
                (repo / rel).parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(ROOT / rel, repo / rel)
            shutil.copytree(self.PROP, repo / "docs" / "r3_dr_review_0421_proposed")
            # the live copies start from the 0.41.0 text, as the real repository does today
            for rel, name in self.FILES.items():
                shutil.copyfile(self.OLDER / name, repo / rel)
            shutil.copyfile(self.OLDER / "R3_03_多代理系統操作規則.md", repo / "configs/isolation/templates/B1/多代理系統操作規則.md")
            for t in ("A", "B1"):
                shutil.copyfile(self.OLDER / "兩組共同分析規則_R3.md", repo / f"configs/isolation/templates/{t}/共同分析規則/01_兩組共同分析規則.md")
            script = (self.PROP / "apply_dr_review_manual.sh").read_text(encoding="utf-8").replace(
                "REPO=/Users/adat/SMPF-MAS-v1-ra2", f"REPO={repo}")
            sp = tmp / "apply.sh"
            sp.write_text(script, encoding="utf-8")
            env = dict(__import__("os").environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@x", GIT_COMMITTER_NAME="t",
                       GIT_COMMITTER_EMAIL="t@x")
            subprocess.run(["git", "init", "-q", "-b", "dev/g2-budget-0420-20261216"], cwd=repo, check=True, env=env)
            subprocess.run(["git", "commit", "-q", "--allow-empty", "-m", "base"], cwd=repo, check=True, env=env)
            run = lambda: subprocess.run(["bash", str(sp)], cwd=repo, capture_output=True, text=True, env=env)  # noqa: E731
            r = run()
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            for rel, name in self.FILES.items():
                self.assertEqual(_sha(repo / rel), _sha(self.PROP / name), rel)
            for t in ("A", "B1"):
                self.assertEqual(_sha(repo / f"configs/isolation/templates/{t}/共同分析規則/01_兩組共同分析規則.md"),
                                 _sha(self.PROP / "兩組共同分析規則_R3.md"))
            self.assertEqual(_sha(repo / "configs/isolation/templates/B1/多代理系統操作規則.md"),
                             _sha(self.PROP / "R3_03_多代理系統操作規則.md"))
            self.assertEqual(len(list((repo / "backups").glob("dr_review_manual_*"))), 1)
            r2 = run()  # applying twice changes nothing and makes no second backup
            self.assertEqual(r2.returncode, 0, r2.stdout + r2.stderr)
            self.assertIn("already applied", r2.stdout)
            # an unknown live state is refused and nothing is changed
            (repo / "02_SMPF_Method_Rules/R3_03_多代理系統操作規則.md").write_text("someone edited this", encoding="utf-8")
            before = _sha(repo / "02_SMPF_Method_Rules/R3_03_多代理系統操作規則.md")
            r3 = run()
            self.assertNotEqual(r3.returncode, 0)
            self.assertIn("REFUSED", r3.stdout)
            self.assertEqual(_sha(repo / "02_SMPF_Method_Rules/R3_03_多代理系統操作規則.md"), before)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_the_build_script_expects_this_engine_and_the_new_modules(self):
        text = (ROOT / "docs" / "b1_gen5_prep_20261216" / "build_b1_gen5_package.sh").read_text(encoding="utf-8")
        for must in ("5587272c89c59e1bce79fec542190e00bad26a8d6e5c507bfe8cf7445aff0246",  # the same input as package F
                     "8f542eeea631e8a921b539ade16aad0e75b54b294530aa6eb437b4d31b7dcf0c", 'evidence_count"] == 69',
                     "EXPECT_ENGINE=0.42.1", "smpf_mas/dr_review.py", "apply_dr_review_manual.sh", "ISO-DEV3-AC-B1-20261216G",
                     "an A package was built", "no run started"):
            self.assertIn(must, text)


class PackageBuild0421(unittest.TestCase):
    """A B1-only package built from a SYNTHETIC case (the real package is built by the researcher-run script)."""

    @classmethod
    def setUpClass(cls):
        import shutil
        import tempfile
        from smpf_mas.isolation import package as iso
        from tests.helpers import SYN, SYN_CONFIG
        cls.tmp = Path(tempfile.mkdtemp(prefix="smpf_drrev_pkg_"))
        cfg = json.loads(Path(SYN_CONFIG).read_text(encoding="utf-8"))
        cfg.update({"r3_b1_general_routing": "B1-GEN5", "r3_need_rule": "COV1", "r3_qfd_rule": "QFD1",
                    "r3_stage_budget": "BUD1", "config_id": "SYN-B1-GEN5-DRREV-PKG-TEST"})
        cls.cfg_path = cls.tmp / "cfg.json"
        cls.cfg_path.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
        cls.rec = iso.build(SYN[0], out_root=cls.tmp / "pk", config_path=cls.cfg_path, audit_base=cls.tmp / "audit",
                            build_id="ISO-UT-DRREV", conditions=("B1",))
        cls.iso, cls.shutil = iso, shutil

    @classmethod
    def tearDownClass(cls):
        cls.shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_the_package_verifies_and_carries_the_engine_and_the_presentation_module(self):
        root = self.tmp / "pk" / "ISO-UT-DRREV" / "B_SMPF_MAS"
        self.assertTrue(self.iso.verify_package(root)["ok"])
        self.assertEqual(self.rec["engine_version"], "0.45.1")  # the current engine (0.42.1 added the presentation)
        for rel in ("smpf_mas/dr_review.py", "smpf_mas/g2_adjudication.py", "smpf_mas/decision_package.py", "smpf_mas/cli.py",
                    "smpf_mas/__init__.py"):
            self.assertEqual((root / rel).read_bytes(), (ROOT / rel).read_bytes(), rel)
        self.assertEqual(sorted(p.name for p in (self.tmp / "pk" / "ISO-UT-DRREV").iterdir() if p.is_dir()), ["B_SMPF_MAS"])


class Release(unittest.TestCase):
    def test_version_and_cli(self):
        import smpf_mas
        from smpf_mas import cli
        self.assertEqual(smpf_mas.ENGINE_VERSION, "0.45.1")  # the current engine (0.42.1 added the presentation)
        self.assertTrue(callable(cli.cmd_dr_review))
        self.assertIn("dr-review", (ROOT / "smpf_mas" / "cli.py").read_text(encoding="utf-8"))

    def test_the_a_condition_sources_do_not_use_the_module(self):
        for name in ("baseline.py", "r3_a_handover.py"):
            p = ROOT / "smpf_mas" / name
            if p.exists():
                self.assertNotIn("dr_review", p.read_text(encoding="utf-8"), name)

    def test_nothing_in_the_decision_path_imports_the_module(self):
        for name in ("workflow.py", "r3_gov.py", "r3_gov_flow.py", "r3_stage_budget.py", "r3_b1_general.py",
                     "agents/quality.py", "safety_review.py", "mandatory_review.py"):
            self.assertNotIn("dr_review", (ROOT / "smpf_mas" / name).read_text(encoding="utf-8"), name)  # presentation never feeds a gate


if __name__ == "__main__":
    unittest.main()
