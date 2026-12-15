"""Engine 0.19.0, R3 B7 (RD-R3-SHEET-20261130: D1-1 B7, A1 / DEC-01): export and exchange.

Spec: field mapping 06_共同串接及驗收/04 (R3 sheets, no third deliverable, legal results only, no fake ranks), common
analysis rules R09 (rating source), R10 (release status, "D04 終止則 partial/blocked，僅匯出合法已有成果，不能顯示未完成
排序為完整"), D01 (no design-team method choice), R3-ext-0.2-draft X05 with the program rules V-06..V-13, acceptance T14
("匯出正常與缺值/partial 結果，核對兩組資料：共同格式，無假排序，三排序與獨立重算一致；無資料明示；不暴露條件於盲評").
Everything runs the real engine, CLI and export on the synthetic case.
"""
import hashlib
import json
import os
import unittest

from openpyxl import load_workbook

from smpf_mas import r3_export as rx
from smpf_mas.agents.backends import ClaudeCodeTaskBackend
from smpf_mas.exports.check import TEAM_FRAMING, pdf_text, workbook_text
from smpf_mas.exports.model import ExportNotReady
from smpf_mas.exports.runner import export_run
from smpf_mas.exports.xlsx_r3 import SHEETS
from smpf_mas.reviewer import review_until_blocked
from smpf_mas.util import read_json

from tests.r3_helpers import fill_consensus
from tests.test_r3_b3 import comp_ranks, r3cfg
from tests.test_r3_b6 import Flows, cli


def stagnate_stage2(task, out):
    """A DR assumption left without a validation plan, never fixed by A's own revisions (D04 T02 at stage 2)."""
    if task == "translate_qfd":
        out["dr_details"][0]["r3_assumption"]["assumption_class"] = "assumption_to_validate"


def stagnate_stage1(task, out):
    """UR02's support labelled counterevidence and never restored (D04 T02 at stage 1: no legal stage)."""
    if task == "structure_needs":
        for x in out["evidence_links"]:
            if x["target_id"] == "UR02":
                x["role"] = "counterevidence"


def headers(xlsx, sheet) -> list:
    ws = load_workbook(xlsx, read_only=True)[sheet]
    rows = list(ws.iter_rows(min_row=1, max_row=12, values_only=True))
    return [r for r in rows if r and sum(1 for c in r if c) > 3][0]


def sheet_rows(xlsx, sheet, first: int) -> list:
    ws = load_workbook(xlsx, read_only=True, data_only=True)[sheet]
    return [r for r in ws.iter_rows(min_row=first, values_only=True) if r and r[0] not in (None, "—")]


class Base(Flows):
    def complete_b1(self, folder, edit=None):
        case, b1 = self.mas(folder, config=r3cfg(), backend=ClaudeCodeTaskBackend())
        st = self.pump_b1(b1, folder, edit=edit)
        for _ in range(10):
            if st["status"] == "waiting_user_rating":
                fill_consensus(b1, seed=971)
            elif st["status"] == "awaiting_human":
                review_until_blocked(b1, case, max_rounds=5)
            else:
                break
            st = self.pump_b1(b1, folder, edit=edit)
        return b1, st

    def x05(self, res) -> dict:
        return read_json(res["x05"]["path"])


class CompleteExport(Base):
    def test_a_and_b1_common_format_x05_and_independent_recompute(self):
        folder = self.folder()
        a = self.new_a(folder)
        self.assertEqual(self.drive_a(a, folder)["status"], "completed")
        b1, st = self.complete_b1(folder)
        self.assertEqual(st["status"], "completed")
        out = {}
        for name, run in (("A", a), ("B1", b1)):
            res = export_run(run.run_dir)
            self.assertEqual(res["export_check"]["status"], "pass", res["export_check"])
            self.assertEqual((res["analysis_status"], res["analysis_status_r3"], res["ranks_publishable"]),
                             ("complete", "complete", True))
            out[name] = res
            sheets, xtext = workbook_text(res["xlsx"])
            ptext = pdf_text(res["pdf"])
            # R3 sheets present; no design-team method choice anywhere; the policy is stated
            self.assertTrue(set(SHEETS) <= set(sheets))
            self.assertNotIn("團隊決策", sheets)
            self.assertEqual([t for t in TEAM_FRAMING if t in xtext or t in ptext], [])
            self.assertIn("預登錄排序政策", ptext)
            # rating source: the users' consensus (here SIMULATED_USER_CONSENSUS), never an AI candidate
            self.assertNotIn("AI 候選（G3 已核准）", xtext)
            src = {r[3] for r in sheet_rows(res["xlsx"], "SOC評分來源（模式）", 3)}
            self.assertEqual(src, {"SIMULATED（模擬）"})
            self.assertIn("SIMULATED_USER_CONSENSUS", xtext)
            # X05: schema + program rules + pinned recomputation; sealed read-only; deliverable hashes match
            doc = self.x05(res)
            self.assertEqual(rx.x05_problems(doc) + rx.recompute_problems(doc), [])
            self.assertEqual((doc["condition"], doc["release"]["analysis_status"], doc["evaluation_mode"],
                              doc["contains_simulated"]), (name, "complete", "DEVELOPMENT", True))
            self.assertEqual(os.stat(res["x05"]["path"]).st_mode & 0o777, 0o444)
            for d in doc["deliverables"]:
                path = res["pdf"] if d["kind"] == "quality_house_pdf" else res["xlsx"]
                with open(path, "rb") as fh:
                    self.assertEqual(hashlib.sha256(fh.read()).hexdigest(), d["sha256"])
            # independent recomputation (plain arithmetic, not the engine) of Q, M, P, the five sets and the ranks
            sc = {x["requirement_id"]: x for x in doc["scores"]}
            h = {k: x["h_raw"] for k, x in sc.items()}
            lo, hi = min(h.values()), max(h.values())
            q = {k: (v - lo) / (hi - lo) for k, v in h.items()}
            s = {k: x["s_weighted"] for k, x in sc.items()}
            m = {k: q[k] * s[k] for k in sc}
            p = {k: 0.5 * q[k] + 0.5 * s[k] for k in sc}
            for k, x in sc.items():
                self.assertAlmostEqual(x["q_normalized"], q[k], places=12)
                self.assertAlmostEqual(x["m_step12"], m[k], places=12)
                self.assertAlmostEqual(x["p_step13_baseline"], p[k], places=12)
            self.assertEqual({k: x["rank_step12_m"] for k, x in sc.items()}, comp_ranks(m))
            self.assertEqual({k: x["rank_step13_baseline"] for k, x in sc.items()}, comp_ranks(p))
            self.assertEqual({k: x["rank_qfd_only"] for k, x in sc.items()}, comp_ranks(q))
            for a_ in (0.1, 0.3, 0.5, 0.7, 0.9):
                pa = {k: a_ * q[k] + (1 - a_) * s[k] for k in sc}
                got = {k: next(y for y in x["p_step13_sensitivity"] if y["alpha_qfd"] == a_) for k, x in sc.items()}
                self.assertEqual({k: g["rank"] for k, g in got.items()}, comp_ranks(pa))
                for k in sc:
                    self.assertAlmostEqual(got[k]["p"], pa[k], places=12)
            # readback: the workbook shows the same records as X05
            rows = {r[0]: r for r in sheet_rows(res["xlsx"], "R3排序與敏感度", 3)}
            self.assertEqual({k: rows[k][10] for k in sc}, {k: x["rank_step12_m"] for k, x in sc.items()})
            ev = {r[0]: r for r in sheet_rows(res["xlsx"], "UR需求證據追溯", 3)}
            self.assertEqual(sorted(ev), sorted(x["ur_id"] for x in doc["r3_audit"]["ur_evidence_counts"]))
            ratings = sheet_rows(res["xlsx"], "R3評分來源", 9)  # five summary rows, the header on row 8
            self.assertEqual(len(ratings), len(doc["r3_audit"]["rating_records"]))
            self.assertEqual({r["step"] for r in doc["r3_audit"]["rating_records"]}, {5, 10})
            # blind evaluation: nothing outside the restricted fields reveals the condition
            open_part = {k: v for k, v in doc.items() if k not in ("condition", "log_index_restricted")}
            self.assertNotIn(f'"{name}"', json.dumps(open_part, ensure_ascii=False))
            self.assertNotIn("B1", doc["exchange_id"])
            self.assertTrue(all(x["locator"].startswith("restricted://") for x in doc["log_index_restricted"]))
        # one common format for A and B1: the same R3 sheets with the same headers, the same X05 structure
        for sh in SHEETS[2:]:
            self.assertEqual(headers(out["A"]["xlsx"], sh), headers(out["B1"]["xlsx"], sh), sh)
        xa, xb = self.x05(out["A"]), self.x05(out["B1"])
        self.assertEqual(sorted(xa), sorted(xb))
        self.assertEqual(sorted(xa["r3_audit"]), sorted(xb["r3_audit"]))
        # a re-export is a new sealed file; the earlier one is kept
        again = export_run(b1.run_dir)
        self.assertNotEqual(again["x05"]["exchange_id"], out["B1"]["x05"]["exchange_id"])
        self.assertTrue(os.path.exists(out["B1"]["x05"]["path"]))
        ev = [json.loads(x) for x in (b1.run_dir / "execution_log.jsonl").read_text(encoding="utf-8").splitlines()]
        self.assertEqual(sum(1 for e in ev if e["event_type"] == "r3_x05_sealed"), 2)


class PartialAndBlocked(Base):
    def check_no_ranks(self, res, status):
        self.assertEqual((res["status"], res["analysis_status"], res["ranks_publishable"]), (f"R3_{status.upper()}",
                                                                                              status, False))
        self.assertTrue(res["xlsx"].endswith(f"SMPF_Results_{status.upper()}.xlsx"))
        self.assertEqual(res["export_check"]["status"], "pass", res["export_check"])
        sheets, xtext = workbook_text(res["xlsx"])
        ptext = pdf_text(res["pdf"])
        self.assertTrue(set(SHEETS) <= set(sheets))
        for legacy in ("排序摘要", "三種排序", "團隊決策"):
            self.assertNotIn(legacy, sheets)
        self.assertIn(rx.NO_RANK_ZH, xtext)
        self.assertIn("名次不公開", ptext)
        for r in sheet_rows(res["xlsx"], "R3排序與敏感度", 3):
            self.assertEqual(set(r[9:12]), {"不公開"})
        doc = self.x05(res)
        self.assertEqual(rx.x05_problems(doc), [])
        self.assertEqual(doc["release"]["analysis_status"], status)
        for x in doc["scores"]:
            self.assertEqual((x["rank_qfd_only"], x["rank_step12_m"], x["rank_step13_baseline"],
                              x["p_step13_sensitivity"]), (None, None, None, []))
        return doc, sheets

    def test_d04_partial_keeps_only_the_legal_stage(self):
        folder = self.folder()
        run = self.new_a(folder)
        res = self.drive_a(run, folder, edit=stagnate_stage2)
        self.assertEqual((res["status"], res["stop"]["reason"], res["legal_stages"]), ("stopped", "d04_stagnation",
                                                                                      ["stage1"]))
        doc, sheets = self.check_no_ranks(export_run(run.run_dir), "partial")
        self.assertTrue(doc["needs"])  # stage 1 is legal
        # A3: the run asks for Step 5 only at the stage-2 calculation, which was never reached: k is missing, not filled
        self.assertEqual({(n["importance"], n["importance_status"]) for n in doc["needs"]},
                         {(None, "waiting_user_rating")})
        self.assertEqual((doc["requirements"], doc["relations"], doc["scores"]), ([], [], []))  # stage 2 is not
        self.assertEqual([s["status"] for s in doc["stage_status"]], ["passed", "partial", "not_reached",
                                                                      "not_reached"])
        self.assertIsNotNone(doc["stage_status"][0]["final_version_hash"])
        self.assertNotIn("設計要求DR", sheets)
        self.assertIn("未產生：第二階段沒有合法成果", workbook_text(run.run_dir / "exports" / "SMPF_Results_PARTIAL.xlsx")[1])

    def test_no_legal_stage_is_blocked_and_says_so(self):
        folder = self.folder()
        run = self.new_a(folder)
        res = self.drive_a(run, folder, edit=stagnate_stage1)
        self.assertEqual((res["status"], res["stop"]["stage"], res["legal_stages"]), ("stopped", "stage1", []))
        out = export_run(run.run_dir)
        doc, sheets = self.check_no_ranks(out, "blocked")
        self.assertEqual((doc["needs"], doc["requirements"]), ([], []))
        self.assertEqual(doc["stage_status"][0]["status"], "blocked")
        self.assertIn("未產生：第一階段沒有合法成果", workbook_text(out["xlsx"])[1])

    def test_a_block_outcome_is_marked_in_the_complete_research_output(self):
        """Engine 0.36.0 (research-output rule): a block outcome no longer withholds the ranks. The run completes, the
        complete quality house is exported, and the unresolved safety item is marked everywhere (never read as passed)."""
        from tests.test_r3_b6 import tag_dr02
        folder = self.folder()
        run = self.new_a(folder)
        self.drive_a_to_step10(run, folder, edit=tag_dr02)
        cli("safety-review", run.run_dir, "--requirement", "DR02", "--category", "safety", "--outcome", "block",
            "--reviewer-id", "R-01", "--reviewer-role", "safety_reviewer", "--rationale", "未處置")
        run = self.reopen(run)
        self.assertEqual(self.drive_a(run, folder, edit=tag_dr02)["status"], "completed")
        res = export_run(run.run_dir)
        self.assertEqual((res["status"], res["analysis_status"], res["ranks_publishable"]),
                         ("DRAFT", "complete", True))  # a DEVELOPMENT run: the draft file names
        self.assertEqual(res["export_check"]["status"], "pass", res["export_check"])
        doc = self.x05(res)
        self.assertEqual(rx.x05_problems(doc) + rx.recompute_problems(doc), [])
        self.assertTrue(all(x["m_step12"] is not None and x["rank_step12_m"] is not None for x in doc["scores"]))
        self.assertEqual([r["status"] for r in doc["release"]["mandatory_reviews"]], ["blocked"])  # not a pass
        self.assertEqual(doc["release"]["analysis_status"], "complete")
        self.assertIn("研究用輸出", doc["note"])
        self.assertIn("不代表已通過安全審查", doc["note"])
        _, xtext = workbook_text(res["xlsx"])
        ptext = pdf_text(res["pdf"])
        for text in (xtext, ptext):
            self.assertIn("研究用輸出", text)
            self.assertIn("未解決安全項目", text)
            self.assertIn("DR02", text)

    def test_a_pending_review_does_not_withhold_the_ranks_and_is_marked(self):
        from tests.test_r3_b6 import tag_dr02
        folder = self.folder()
        run = self.new_a(folder)
        self.assertEqual(self.drive_a(run, folder, edit=tag_dr02)["status"], "completed")
        res = export_run(run.run_dir)
        self.assertEqual((res["analysis_status"], res["ranks_publishable"]), ("complete", True))
        doc = self.x05(res)
        self.assertEqual([r["status"] for r in doc["release"]["mandatory_reviews"]], ["pending"])
        self.assertIn("研究用輸出", doc["note"])
        self.assertIn("未解決安全項目", pdf_text(res["pdf"]))

    def test_b1_partial_has_the_same_format_as_a(self):
        folder = self.folder()
        a = self.new_a(folder)
        self.drive_a(a, folder, consensus=False)
        cli("r3-stop", a.run_dir, "--reason", "no_consensus", "--by", "researcher-01", "--note", "無共識")
        ra = export_run(a.run_dir)
        case, b1 = self.mas(folder, config=r3cfg(), backend=ClaudeCodeTaskBackend())
        st = self.pump_b1(b1, folder)
        while st["status"] == "awaiting_human":
            review_until_blocked(b1, case, max_rounds=5)
            st = self.pump_b1(b1, folder)
        self.assertEqual(st["status"], "waiting_user_rating")
        cli("r3-stop", b1.run_dir, "--reason", "no_consensus", "--by", "researcher-01", "--note", "無共識")
        rb = export_run(b1.run_dir)
        da, _ = self.check_no_ranks(ra, "partial")
        db, _ = self.check_no_ranks(rb, "partial")
        self.assertEqual(workbook_text(ra["xlsx"])[0], workbook_text(rb["xlsx"])[0])
        for sh in SHEETS[2:]:
            self.assertEqual(headers(ra["xlsx"], sh), headers(rb["xlsx"], sh), sh)
        self.assertEqual(sorted(da), sorted(db))
        for d in (da, db):  # Step 5 was never answered: the URs say so, no value is invented
            self.assertTrue(d["needs"])
            self.assertEqual({n["importance_status"] for n in d["needs"]}, {"waiting_user_rating"})
            self.assertEqual({n["importance"] for n in d["needs"]}, {None})
            self.assertEqual(d["r3_audit"]["rating_records"], [])
            self.assertTrue(d["release"]["blocking_reasons"][0].startswith("stopped: no_consensus"))


class InProgress(Base):
    def test_not_exported_or_sealed_until_finished(self):
        folder = self.folder()
        run = self.new_a(folder)
        self.assertEqual(self.drive_a(run, folder, consensus=False)["status"], "waiting_user_rating")
        with self.assertRaisesRegex(ExportNotReady, "in progress"):
            export_run(run.run_dir)
        res = export_run(run.run_dir, diagnostic=True)
        self.assertEqual((res["status"], res["x05"]), ("R3_IN_PROGRESS", None))
        self.assertTrue(res["xlsx"].endswith("SMPF_Results_IN_PROGRESS.xlsx"))
        self.assertFalse((run.run_dir / rx.SEALED_DIR).exists())
        with self.assertRaises(rx.SealRefused):
            rx.sealed_results(rx.gather(run.run_dir))


class ProgramRules(Base):
    def test_engine_side_rules_refuse_a_bad_document(self):
        folder = self.folder()
        a = self.new_a(folder)
        self.drive_a(a, folder)
        good = rx.sealed_results(rx.gather(a.run_dir), [], "EXP-T")
        self.assertEqual(rx.x05_problems(good) + rx.recompute_problems(good), [])

        def bad(change):
            doc = json.loads(json.dumps(good))
            change(doc)
            return " | ".join(rx.x05_problems(doc) + rx.recompute_problems(doc))
        self.assertIn("V-12", bad(lambda d: d["release"].update(analysis_status="partial")))
        self.assertIn("V-09", bad(lambda d: d["scores"][0]["p_step13_sensitivity"].pop()))
        self.assertIn("V-06", bad(lambda d: d.update(evaluation_mode="FORMAL")))
        self.assertIn("V-10", bad(lambda d: d["weights"]["soc_weights"].update(comprehensibility=0.9)))
        self.assertIn("V-08", bad(lambda d: d["needs"][0]["evidence_ids"].append("E999")))
        self.assertIn("V-07", bad(lambda d: d["needs"][0].update(importance=3.0)))
        self.assertIn("V-13", bad(lambda d: d["r3_audit"]["rating_records"][0].update(consensus_score=6)))
        self.assertIn("V-11", bad(lambda d: d["scores"][0].update(rank_step12_m=99)))
        self.assertIn("schema", bad(lambda d: d.update(condition="B2")))
        doc = json.loads(json.dumps(good))
        doc["scores"][0]["rank_step12_m"] = 99
        with self.assertRaisesRegex(rx.SealRefused, "V-11"):
            rx.seal(a.ctx, a.run_dir, doc)
        self.assertFalse((a.run_dir / rx.SEALED_DIR).exists())

    def test_r3_audit_cli_carries_rating_records(self):
        folder = self.folder()
        a = self.new_a(folder)
        self.drive_a(a, folder)
        code, out = cli("r3-audit", a.run_dir)
        self.assertEqual(out["schema_errors"], [])
        self.assertEqual(len(out["r3_audit"]["rating_records"]), 3 + 3 * 3)


if __name__ == "__main__":
    unittest.main()


class ExchangeIdNoConditionLabel(unittest.TestCase):
    """Engine 0.23.3: the X05 exchange id is a hex digest, so about one export in 25 used to carry 'B1' or 'B2' by
    chance (CompleteExport failed intermittently on it; a blind reader could take it for a leak). The tag is re-hashed
    with a counter until it carries neither; an id that never had one is unchanged."""

    def test_no_tag_carries_b1_or_b2_and_clean_ids_are_unchanged(self):
        hit = 0
        for i in range(3000):
            data, eid = {"run_id": f"RUN-T-{i:05d}"}, f"EXP-{i}"
            got = rx.exchange_id_for(data, eid)
            self.assertRegex(got, r"^X05-[0-9A-F]{12}$")
            self.assertNotIn("B1", got)
            self.assertNotIn("B2", got)
            old = "X05-" + hashlib.sha256(f"{data['run_id']}|{eid}".encode()).hexdigest()[:12].upper()
            if "B1" in old or "B2" in old:
                hit += 1
                self.assertNotEqual(got, old)
            else:
                self.assertEqual(got, old)
            self.assertEqual(got, rx.exchange_id_for(data, eid))  # deterministic
        self.assertGreater(hit, 0)  # the old formula did produce such ids in this range


class C7aOldG2LayerNotApplied(Base):
    """Engine 0.23.5, C-7a (RD-R3-C7-20261201): an R3 run is released by its R3 release status; the v0.10.10 R11 G2
    release is NOT_APPLICABLE_R3 and its BLOCKED / PROVISIONAL never reaches the status line, eligibility or pages."""

    def test_superseded_record_keeps_the_old_result_only_as_audit_data(self):
        from smpf_mas import rules_v01010 as r10
        old = r10.g2_release([], ["DR05~DR17"], {}, True)
        self.assertEqual((old["state"], old["provisional"]), ("BLOCKED", True))
        new = r10.superseded_by_r3(old)
        self.assertEqual((new["state"], new["provisional"], new["n_blocking"], new["blocking"]),
                         (r10.R3_NOT_APPLICABLE, False, 0, []))
        self.assertEqual(new["not_applied_v01010"]["state"], "BLOCKED")
        self.assertEqual(new["not_applied_v01010"]["blocking"][0]["subject"], "DR05~DR17")

    def test_a_blocked_old_layer_does_not_mark_an_r3_export_provisional(self):
        from unittest import mock
        from smpf_mas import evaluation_mode, g2_audit, rules_v01010 as r10
        from smpf_mas.runs import open_run
        folder = self.folder()
        b1, st = self.complete_b1(folder)
        self.assertEqual(st["status"], "completed")
        orig = r10.g2_release

        def blocked(items, pairs, ctx, development):  # the old layer finds an open high-risk conflict
            return orig(items, list(pairs) + ["DR01~DR02"], ctx, development)

        with mock.patch.object(r10, "g2_release", blocked):
            run = open_run(b1.run_dir)
            try:
                v = run.ctx.memory.view("human")
                info = read_json(b1.run_dir / "run.json")
                rel = g2_audit.deterministic(v, info)["rules_v01010"]["release"]
                self.assertEqual((rel["state"], rel["not_applied_v01010"]["state"]), (r10.R3_NOT_APPLICABLE, "BLOCKED"))
                legacy = dict(info, config={k: x for k, x in info["config"].items() if k != "rule_revision"})
                self.assertEqual(g2_audit.deterministic(v, legacy)["rules_v01010"]["release"]["state"], "BLOCKED")
                el = evaluation_mode.eligibility(v, info)
                self.assertFalse(el["provisional"])
                self.assertFalse(any("G2 條件放行為 BLOCKED" in r for r in el["formal_eligibility"]["reasons"]))
            finally:
                run.ctx.memory.close()
            res = export_run(b1.run_dir)
        self.assertEqual(res["export_check"]["status"], "pass", res["export_check"])
        self.assertNotIn("PROVISIONAL", res["result_status"])
        _, xtext = workbook_text(res["xlsx"])
        ptext = pdf_text(res["pdf"])
        for t in ("PROVISIONAL（G2", "G2 條件放行為 BLOCKED", "依賴 G2（BLOCKED）", "BLOCKED：有"):
            self.assertNotIn(t, xtext + ptext, t)
        self.assertIn("RD-R3-C7-20261201", ptext)
        self.assertIn("RD-R3-C7-20261201", xtext)

