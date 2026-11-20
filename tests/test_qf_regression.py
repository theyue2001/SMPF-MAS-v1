"""Engine 0.9.0 regression set (RD-QF-20261119 Phase 6): the twelve checks required before a new development trial.
No model is called; the synthetic case runs with the v0.10.7 test doubles plus the CSI-0.1 records."""
import hashlib
import json
import sqlite3
import unittest
from pathlib import Path

import openpyxl
import pymupdf

from smpf_mas import calc, integrity as integ, issue_registry as ir, scoring, versioning
from smpf_mas.agents.backends import ClaudeCodeTaskBackend
from smpf_mas.exports.runner import ExportNotReady, export_run
from smpf_mas.util import read_json, sha256_obj
from smpf_mas.workflow import DecisionError

from tests.test_csi_p0 import CSIFlow
from tests.test_csi_p2 import TestDecisionExport

EVID = [{"evidence_id": "E1", "evidence_type": "quote", "text": "我晚上不想被一直提醒打斷，次數可以自己調就好。"},
        {"evidence_id": "E2", "evidence_type": "quote", "text": "想知道它為什麼這樣建議我。"}]


class FakeView:
    """Versioned key -> payload store with the MemoryView read interface."""

    def __init__(self, data: dict):
        self.data = {k: (v if isinstance(v, list) else [v]) for k, v in data.items()}

    def latest_version(self, key):
        return len(self.data[key]) if self.data.get(key) else None

    def get(self, key, version=None):
        vs = self.data.get(key)
        if not vs:
            return None
        return vs[(version or len(vs)) - 1]

    def get_entry(self, key, version=None):
        p = self.get(key, version)
        return None if p is None else {"payload": p, "version": version or len(self.data[key])}


def issue(code, subject, *, sev="escalate", waivable=True, res="open", iid=None, msg="m"):
    return {"issue_id": iid or sha256_obj([code, subject, msg])[:16], "code": code, "subject": subject, "severity": sev,
            "waivable": waivable, "resolution": res, "message": msg, "requires_input": None, "evidence_ids": []}


def report(gate, attempt, issues, refs, decision="escalate_to_human", at="2026-11-19T00:00:0{}"):
    return {"gate_id": gate, "attempt": attempt, "decision": decision, "issues": issues, "input_refs": refs,
            "checked_at": at.format(attempt), "summary": {}}


def needs_env(text="UR01 text"):
    return {"needs": [{"need_id": "UR01", "text": text, "evidence_ids": ["E1"], "status": "proposed"}],
            "ur_details": [{"need_id": "UR01", "support_type": "direct", "support_note": "E1"}], "candidate_needs": []}


def stage2_env(dr1_text="提醒次數可自訂", excluded_dr_text=None):
    reqs = [{"requirement_id": "DR01", "requirement_text": dr1_text, "evidence_ids": ["E1"], "linked_need_ids": ["UR01"],
             "relations": [{"need_id": "UR01", "strength": 9}]},
            {"requirement_id": "DR02", "requirement_text": excluded_dr_text or "說明建議理由", "evidence_ids": ["E2"],
             "linked_need_ids": ["UR01"], "relations": [{"need_id": "UR01", "strength": 3}]}]
    return {"requirements": reqs, "dr_details": [], "coverage": [
        {"need_id": "UR01", "status": "full", "supporting_requirement_ids": ["DR01", "DR02"]}]}


def completed_view(dr1_text="提醒次數可自訂", g3_excluded=()):
    """A completed run's memory with G2 passed (history) and DR02 possibly excluded at G3 afterwards."""
    env1, env2 = needs_env(), stage2_env(dr1_text)
    refs1 = {"needs": {"key": "stage1/needs", "version": 1}}
    refs2 = {"requirements": {"key": "stage2/requirements", "version": 1}}
    return FakeView({
        "input/evidence": [EVID], "stage1/needs": [env1], "stage2/requirements": [env2],
        "gate/G1/report": [report("G1", 1, [], refs1, "pass")],
        "gate/G2/report": [report("G2", 1, [], refs2, "pass")],
        "approved/G1": [{"needs_ref": refs1["needs"], "approved_need_ids": ["UR01"], "excluded_need_ids": []}],
        "approved/G2": [{"requirements_ref": refs2["requirements"], "calc_ref": None, "active_requirement_ids": ["DR01", "DR02"],
                         "excluded_requirement_ids": []}],
        "workflow/exclusions": [{"G1": [], "G2": [], "G3": list(g3_excluded)}],
        "workflow/state": [{"phase": "completed", "status": "completed"}],
    })


# ----------------------------------------------------------------- 1 invalid DR references cannot be waived
class T01InvalidReferenceNotWaivable(unittest.TestCase):
    def test_waived_reference_error_stays_unresolved_and_red(self):
        v = completed_view("提醒次數可自訂，並沿用 DR02 的說明格式", g3_excluded=["DR02"])
        rep = report("G2", 1, [issue("TRACE_TEXT_REFERENCES_INACTIVE_ID", "DR01", res="waived_by_human", waivable=True)],
                     {"requirements": {"key": "stage2/requirements", "version": 1}}, "pass")
        v.data["gate/G2/report"] = [rep]
        ic = integ.current_integrity(v)
        reg = ir.build_registry(v, ic)
        it = next(i for i in reg["items"] if i["subject"] == "DR01" and i["code"] == "TRACE_TEXT_REFERENCES_INACTIVE_ID")
        self.assertEqual((it["status"], it["class"], it["blocking"]), ("unresolved", "red", True))
        self.assertEqual(it["current_integrity"]["code"], "IC_DR_REFERENCE_INVALID")
        self.assertNotIn(it["status"], ("approved_exception", "resolved_verified"))


class T01GateLevel(CSIFlow):
    def test_reference_to_excluded_dr_has_no_accept(self):
        def mutate(task, out, pk):
            if task == "translate_qfd":
                out["requirements"][0]["requirement_text"] += "（顯示方式沿用 DR77）"
        self.mutate = mutate
        case, run, folder = self.start()
        for _ in range(8):
            st = self._drain(run, folder)
            req = run.requests()[0]
            if req["gate_id"] == "G1":
                self.decide(run, "accept")
                continue
            if "importance_review" in req["required_inputs"]:
                self.decide(run, "provide_input", payload={"importance_review": [
                    {"need_id": u, "action": "accept"} for u in ("UR01", "UR02", "UR03")]})
                continue
            break
        req = run.requests()[0]
        bad = [i for i in req["issues"] if i["code"] == "DR_REFERENCE_INVALID"]
        self.assertTrue(bad)
        self.assertFalse(any(i["waivable"] for i in bad))
        if "accept" in req["allowed_decisions"]:
            self.decide(run, "accept")
            rep = self.report(run, case, "G2")
            self.assertTrue(any(i["code"] == "DR_REFERENCE_INVALID" and i["resolution"] == "open" for i in rep["issues"]))
        run.close()


# ----------------------------------------------------------------- 2 historical PASS vs current BLOCKED
class T02HistoricalVsCurrent(unittest.TestCase):
    def test_pass_record_kept_current_blocked(self):
        v = completed_view("提醒次數可自訂，並沿用 DR02 的說明格式", g3_excluded=["DR02"])
        ic = integ.current_integrity(v)
        g2 = next(h for h in ic["historical_gates"] if h["gate"] == "G2")
        self.assertTrue(g2["passed"])
        self.assertEqual(g2["last_decision"], "pass")                         # history is not rewritten
        self.assertEqual(ic["status"], "blocked")                             # but the current state is blocked
        an = integ.analysis_status(v, ic, ir.build_registry(v, ic))
        self.assertEqual(an["analysis_status"], "blocked_diagnostic")
        self.assertNotEqual(an["label_zh"], "完整結果")


# ----------------------------------------------------------------- 3 no documented repair -> never resolved_verified
class T03ResolutionNeedsDocumentedRepair(unittest.TestCase):
    def _view(self, texts, decisions=(), agent_return=False):
        refs = [{"needs": {"key": "stage1/needs", "version": i + 1}} for i in range(len(texts))]
        envs = [needs_env(t) for t in texts]
        i1 = issue("SEMANTIC_QC_COMPOUND_NEED", "UR01", iid="aaaa")
        reps = [report("G1", 1, [i1], refs[0], "return_to_domain_agent" if agent_return else "escalate_to_human"),
                report("G1", 2, [], refs[-1], "pass")]
        reqs = {"REQ-G1-1": {"request_id": "REQ-G1-1", "gate_id": "G1", "issues": [i1], "status": "resolved"}}
        return FakeView({"stage1/needs": envs, "gate/G1/report": reps, "human/requests": [reqs],
                         "human/decisions": [list(decisions)], "input/evidence": [EVID]})

    def status(self, v):
        return next(i for i in ir.build_registry(v)["items"] if i["subject"] == "UR01")["status"]

    def test_unchanged_content_is_closure_unverified(self):
        dec = [{"request_id": "REQ-G1-1", "decision": "request_revision", "decided_at": "2026-11-19T00:00:01.5"}]
        self.assertEqual(self.status(self._view(["A", "A"], dec)), "closure_unverified")

    def test_changed_content_without_request_is_closure_unverified(self):
        self.assertEqual(self.status(self._view(["A", "B"])), "closure_unverified")

    def test_changed_content_after_request_is_resolved_verified(self):
        dec = [{"request_id": "REQ-G1-1", "decision": "request_revision", "decided_at": "2026-11-19T00:00:01.5"}]
        it = next(i for i in ir.build_registry(self._view(["A", "B"], dec))["items"] if i["subject"] == "UR01")
        self.assertEqual(it["status"], "resolved_verified")
        self.assertTrue(it["change_record"]["changed"])
        self.assertEqual((it["change_record"]["before_excerpt"], it["change_record"]["after_excerpt"]), ("A", "B"))
        self.assertEqual(it["revalidation"]["result"], "not_detected")

    def test_accept_is_an_exception_not_a_repair(self):
        i1 = issue("COVERAGE_GAP", "UR01", res="waived_by_human")
        v = FakeView({"gate/G2/report": [report("G2", 1, [i1], {}, "pass")], "input/evidence": [EVID]})
        it = ir.build_registry(v)["items"][0]
        self.assertEqual(it["status"], "approved_exception")


# ----------------------------------------------------------------- 4 SOC abstention never removes or scores a DR
class T04SOCAbstention(unittest.TestCase):
    def test_unassessed_dr_stays_and_is_never_ranked(self):
        v = completed_view()
        v.data["approved/G3"] = [{"soc_ref": {"key": "stage3/soc", "version": 1}, "calc_ref": {"key": "stage3/soc_calc", "version": 1}}]
        v.data["stage3/soc"] = [{"assessments": [{"requirement_id": "DR02", "status": "abstain", "ratings": {},
                                                  "evidence_ids": []}]}]
        v.data["stage3/soc_calc"] = [{"missing": ["DR02"], "s": None, "ratings": {}, "weights": None}]
        ic = integ.current_integrity(v)
        f = [x for x in ic["findings"] if x["code"] == "IC_SOC_UNASSESSED"]
        self.assertEqual([x["subject"] for x in f], ["DR02"])                   # still in the active set, unassessed
        self.assertEqual(f[0]["class"], "yellow")
        b = integ.state_basis(v)
        self.assertIn("DR02", b["active_drs"])                                   # not removed automatically

    def test_ranked_dr_without_s_is_a_confirmed_error(self):
        b = {"calc2": None, "calc3": {"s": {"DR01": 0.5}, "ratings": {"DR01": {d: 4 for d in scoring.SOC_DIMS}},
                                      "weights": {"comprehensibility": 1 / 3, "manageability": 1 / 3, "meaningfulness": 1 / 3}},
             "pri": None}
        self.assertEqual(integ.calculation_findings(b), [])
        b["calc2"] = {"q": {"DR01": 1.0, "DR02": 0.0}, "h": None}
        b["pri"] = {"requirements": [{"requirement_id": "DR01"}, {"requirement_id": "DR02"}],
                    "integration_weights": {"alpha": 0.5, "beta": 0.5}}
        codes = {f["code"] for f in integ.calculation_findings(b)}
        self.assertIn("IC_UNASSESSED_DR_RANKED", codes)


# ----------------------------------------------------------------- 5 DR exclusion -> coverage and dependency recheck
class T05ExclusionImpact(unittest.TestCase):
    def test_excluding_a_dr_rechecks_coverage_and_references(self):
        v = completed_view("提醒次數可自訂，並沿用 DR02 的說明格式", g3_excluded=["DR02"])
        ic = integ.current_integrity(v)
        codes = {(f["code"], f["subject"]) for f in ic["findings"]}
        self.assertIn(("IC_DR_REFERENCE_INVALID", "DR01"), codes)
        self.assertIn(("IC_COVERAGE_RECHECK", "UR01"), codes)                   # claimed full through DR01+DR02
        self.assertEqual(ic["coverage"]["UR01"]["active_supporting"], ["DR01"])
        self.assertEqual(ic["coverage"]["UR01"]["inactive_claimed"], ["DR02"])


# ----------------------------------------------------------------- 6 incorrect quotations
class T06Quotations(unittest.TestCase):
    def _codes(self, note):
        v = completed_view()
        env = needs_env()
        env["ur_details"][0]["support_note"] = note
        v.data["stage1/needs"] = [env]
        return [(f["code"], f["class"]) for f in integ.current_integrity(v)["findings"] if "QUOTE" in f["code"]]

    def test_verbatim_quote_passes(self):
        self.assertEqual(self._codes("E1「次數可以自己調」"), [])

    def test_fabricated_quote_is_red(self):
        self.assertEqual(self._codes("E1「希望每天自動排好所有任務」"), [("IC_QUOTE_NOT_IN_EVIDENCE", "red")])

    def test_misattributed_quote_is_red(self):
        self.assertEqual(self._codes("E1「為什麼這樣建議我」"), [("IC_QUOTE_SOURCE_MISATTRIBUTED", "red")])


# ----------------------------------------------------------------- 7 / 9 / 10 / 11 / 12 on a completed synthetic run
class TCompletedRun(TestDecisionExport):
    def _tamper(self, run_dir: Path, text: str) -> None:
        """Simulate a historical defect: the approved DR01 wording names a DR that is not in the case."""
        db = sqlite3.connect(Path(run_dir) / "memory.sqlite")
        ver = json.loads(db.execute("select payload from entries where key='approved/G2' order by version desc limit 1")
                         .fetchone()[0])["requirements_ref"]["version"]
        row = db.execute("select id, payload from entries where key='stage2/requirements' and version=?", (ver,)).fetchone()
        p = json.loads(row[1])
        p["requirements"][0]["requirement_text"] += text
        db.execute("update entries set payload=? where id=?", (json.dumps(p, ensure_ascii=False), row[0]))
        db.commit()
        db.close()

    def test_07_calculations_deterministic_and_unchanged(self):
        case, run, folder = self.complete()
        run.close()
        v = integ.ReadOnlyView(run.run_dir)
        try:
            b = integ.state_basis(v)
            self.assertEqual(integ.calculation_findings(b), [])
            c2 = dict(b["calc2"], q=dict(b["calc2"]["q"]))
            rid = next(iter(c2["q"]))
            c2["q"][rid] = c2["q"][rid] + 0.01
            self.assertIn("IC_CALC_MISMATCH", {f["code"] for f in integ.calculation_findings(dict(b, calc2=c2))})
        finally:
            v.close()
        self.assertEqual(scoring.scoring_file_digest(), scoring.PINNED_SHA256)
        a = calc.compute_prioritization({"DR01": 1.0, "DR02": 0.0}, {"DR01": 0.4, "DR02": 0.8}, {"alpha": 0.5, "beta": 0.5})
        b2 = calc.compute_prioritization({"DR01": 1.0, "DR02": 0.0}, {"DR01": 0.4, "DR02": 0.8}, {"alpha": 0.5, "beta": 0.5})
        self.assertEqual(a, b2)

    def test_09_10_11_markers_ids_and_labels(self):
        def mutate(task, out, pk):
            if task == "translate_qfd":
                out["dr_details"][0]["design_assumptions"] = [
                    {"assumption": "使用者會每天開啟", "evidence_ids": [], "status": "needs_evidence"}]
        case, run, folder = self.complete(mutate)
        run.close()
        rid = run.run_dir
        r1 = export_run(rid)
        r2 = export_run(rid, out_dir=Path(rid) / "again")
        # 10: re-export = same run and revision, new export
        self.assertEqual((r1["run_id"], r1["revision_id"]), (r2["run_id"], r2["revision_id"]))
        self.assertNotEqual(r1["export_id"], r2["export_id"])
        rec = read_json(Path(rid) / "export_checks" / f"export_record_{r1['export_id']}.json")
        self.assertIn("not a new analysis", rec["kind"])
        # 11: an unconfirmed design assumption is unresolved review work -> partial, never complete
        self.assertEqual(r1["analysis_status"], "partial")
        self.assertIn("部分結果", r1["result_status"])
        self.assertNotIn("完整結果", r1["result_status"])
        self.assertTrue(r1["pdf"].endswith("SMPF_Quality_House.pdf"))          # all gates passed: standard name
        # 9: the same issue IDs and statuses in both files
        wb = openpyxl.load_workbook(r1["xlsx"])
        reg_rows = {row[0]: row for row in wb["議題登錄"].iter_rows(min_row=5, values_only=True) if row and row[0]}
        v = integ.ReadOnlyView(rid)
        try:
            ic = integ.current_integrity(v, read_json(Path(rid) / "run.json"))
            reg = ir.build_registry(v, ic)
        finally:
            v.close()
        self.assertEqual(set(reg_rows), {i["issue_id"] for i in reg["items"]})
        da = next(i for i in reg["items"] if i["code"] == "IC_DESIGN_ASSUMPTION_UNCONFIRMED")
        self.assertEqual(reg_rows[da["issue_id"]][6], "未解決")
        # 0.9.3: an assumption issue marks the assumption's own cells, not the whole DR; the DR ID cell keeps a
        # pointer comment without fill
        dr_sheet = wb["設計要求DR"]
        cell = next(c for c in dr_sheet["A"] if c.value == da["subject"])
        self.assertNotEqual(cell.fill.fgColor.rgb[-6:], "FFFF00")
        self.assertIn(da["issue_id"], cell.comment.text)
        asm = wb["設計假設與規格"]
        arow = next(r for r in range(2, asm.max_row + 1) if asm.cell(row=r, column=1).value == da["subject"]
                    and asm.cell(row=r, column=2).value == "設計假設")
        self.assertEqual(asm.cell(row=arow, column=3).fill.fgColor.rgb[-6:], "FFFF00")  # yellow = requires review
        self.assertIn(da["issue_id"], asm.cell(row=arow, column=3).comment.text)
        self.assertNotEqual(asm.cell(row=arow, column=1).fill.fgColor.rgb[-6:], "FFFF00")
        with pymupdf.open(r1["pdf"]) as doc:
            flat = "\n".join(pg.get_text() for pg in doc)
        self.assertIn(r1["revision_id"], flat)
        self.assertIn(r1["export_id"], flat)
        self.assertIn("部分結果", flat)
        self.assertNotIn("FINAL", flat)

    def test_02_11_12_blocked_run_is_diagnostic_and_history_untouched(self):
        case, run, folder = self.complete()
        run.close()
        rid = Path(run.run_dir)
        self._tamper(rid, "（顯示方式沿用 DR77）")
        before = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in rid.iterdir() if p.is_file()}
        v = integ.ReadOnlyView(rid)
        try:
            ic = integ.current_integrity(v)
            ir.build_registry(v, ic)
            with self.assertRaises(sqlite3.OperationalError):                   # read-only: nothing can be written
                v.con.execute("insert into entries (key) values ('x')")
        finally:
            v.close()
        after = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in rid.iterdir() if p.is_file()}
        self.assertEqual(before, after)                                         # 12: integrity check writes nothing
        self.assertTrue(all(h["passed"] for h in ic["historical_gates"]))        # 2: history still says pass
        self.assertEqual(ic["status"], "blocked")
        gate_reports = self._gate_hashes(rid)
        r = export_run(rid)
        self.assertEqual(self._gate_hashes(rid), gate_reports)                   # 12: export never rewrites gate records
        self.assertEqual(r["analysis_status"], "blocked_diagnostic")             # 11
        self.assertTrue(r["pdf"].endswith("_DIAGNOSTIC.pdf"))
        wb = openpyxl.load_workbook(r["xlsx"])
        red = [row for row in wb["議題登錄"].iter_rows(min_row=5, values_only=True) if row and row[7] == "是"]
        self.assertTrue(red)
        with pymupdf.open(r["pdf"]) as doc:
            flat = "\n".join(pg.get_text() for pg in doc)
        for row in red:                                                          # 9: red IDs on the summary page
            self.assertIn(row[0], flat)
        self.assertIn("封鎖／診斷結果", flat)

    @staticmethod
    def _gate_hashes(rid):
        db = sqlite3.connect(f"file:{(Path(rid) / 'memory.sqlite').as_posix()}?mode=ro", uri=True)
        try:
            return {(k, v): h for k, v, h in db.execute(
                "select key, version, payload_hash from entries where key like 'gate/%' or key like 'approved/%' "
                "or key like 'human/%'")}
        finally:
            db.close()


# ----------------------------------------------------------------- 8 human-reviewed items return for revalidation
class T08Revalidation(CSIFlow):
    def test_revision_rechecks_every_disputed_item_at_the_same_gate(self):
        def mutate(task, out, pk):
            if task == "translate_qfd":
                out["negative_impacts"] = [{"requirement_id": "DR03", "affected": "UR03", "risk": "test risk",
                                            "evidence_ids": [], "handling_proposal": "test"}]  # opens a G2 request
        self.mutate = mutate
        case, run, folder = self.to_g2()
        req = run.requests()[0]
        self.assertEqual(req["gate_id"], "G2")
        before = versioning.revision_info(run.ctx.memory.view("human"), run.ctx.run_id)["revision_id"]
        self.decide(run, "request_revision")
        self._drain(run, folder)
        rep = self.report(run, case, "G2")
        led = rep["summary"]["csi"]["recheck_ledger"]
        self.assertEqual(led["request_id"], req["request_id"])
        self.assertTrue(led["complete"])
        self.assertEqual(led["rechecked"], len(req["issues"]))
        allowed = {"still_open", "approved_exception", "resolved_verified", "closure_unverified",
                   "changed_still_open", "changed_approved_exception", "changed_informational", "informational"}
        self.assertTrue({x["state"] for x in led["items"]} <= allowed)
        self.assertNotIn("resolved", {x["state"] for x in led["items"]})        # no bare "resolved"
        after = versioning.revision_info(run.ctx.memory.view("human"), run.ctx.run_id)["revision_id"]
        self.assertNotEqual(before, after)                                      # 10: a revision is a new revision_id
        self.assertEqual(before.split("-")[0], "REV")
        run.close()


# ----------------------------------------------------------------- 10 run IDs; 11 diagnostic export of a gated run
class T10RunIdsAndDiagnostic(CSIFlow):
    def test_new_runs_never_reuse_an_id_and_gated_runs_export_as_diagnostic(self):
        case, run1, folder = self.start()
        case2, run2 = self.mas(folder, config=self._config(), backend=ClaudeCodeTaskBackend())
        self.assertNotEqual(run1.ctx.run_id, run2.ctx.run_id)
        self._drain(run1, folder)
        self.assertEqual(run1.state()["status"], "awaiting_human")
        run1.close()
        run2.close()
        with self.assertRaises(ExportNotReady):
            export_run(run1.run_dir)
        r = export_run(run1.run_dir, diagnostic=True)
        self.assertEqual(r["analysis_status"], "blocked_diagnostic")
        self.assertTrue(r["pdf"].endswith("SMPF_Quality_House_DIAGNOSTIC.pdf"))
        with pymupdf.open(r["pdf"]) as doc:
            first = doc[0].get_text()
        self.assertIn("診斷結果", first)
        self.assertIn(r["export_id"], first)
        wb = openpyxl.load_workbook(r["xlsx"])
        self.assertIn("議題登錄", wb.sheetnames)
        self.assertIn("待人工決定", wb.sheetnames)


if __name__ == "__main__":
    unittest.main()
