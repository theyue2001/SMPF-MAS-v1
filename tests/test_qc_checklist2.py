"""QC improvement A (engine 0.4.8, RD-QCA-20261111): qc-checklist-2 / semantic_qc prompt v5.

The researcher approved: the first-round QC checks that named interface details, entry
points and states are evidenced or labelled as design hypotheses; Gate rules and human
decision authority are unchanged. These tests pin exactly that: the same items, the same
codes and output schema, hints that never decide anything, and v4 records that still count.
Synthetic data only."""
import unittest

from smpf_mas import qc_scope
from smpf_mas.agents.backends import SEMANTIC_QC_CODES, compose_prompt, llm_output_schema
from smpf_mas.agents.quality import QualityChecker
from smpf_mas.util import PKG

from tests.test_qc_q2q3 import Base, QCDriver


def dr(rid, text, **kw):
    d = {"requirement_id": rid, "requirement_text": text, "evidence_ids": ["E01"], "status": "proposed",
         "relations": [{"need_id": "UR01", "strength": 9, "direction": "positive"}]}
    d.update(kw)
    return d


G2 = {"status": "proposed", "requirements": [
    dr("DR01", "使用者可設定一晚最多提醒次數。驗證：設定 2 次時當晚最多提醒 2 次。"),
    dr("DR02", "系統在每週回顧畫面引用使用者的理由；未填寫時不顯示。驗證：回顧畫面顯示理由原文。"),
    dr("DR03", "可從通知或設定頁進入暫停功能。（入口屬暫定設計假設，待設計團隊確認。）"),
    dr("DR04", "The home screen shows the paused state. Verify: the banner is visible.")],
    "roof": [{"requirement_a": "DR01", "requirement_b": "DR02", "correlation": "weak_positive",
              "rationale": "兩者共用排程狀態。", "evidence_ids": ["E01"], "status": "proposed"},
             {"requirement_a": "DR01", "requirement_b": "DR03", "correlation": "weak_positive",
              "rationale": "both rely on the user's own limit", "evidence_ids": ["E01"], "status": "proposed"}]}


class TestAttentionHints(unittest.TestCase):
    def setUp(self):
        self.items = {i["item_id"]: i for i in qc_scope.checklist_items("G2", G2)}

    def test_item_ids_and_order_are_unchanged(self):
        stripped = [{k: v for k, v in i.items() if k != "attention"} for i in qc_scope.checklist_items("G2", G2)]
        expected = []
        for r in G2["requirements"]:
            expected += [{"item_id": r["requirement_id"], "type": "requirement"},
                         {"item_id": f"{r['requirement_id']}|UR01", "type": "relation"}]
        expected += [{"item_id": "roof:DR01~DR02", "type": "roof"}, {"item_id": "roof:DR01~DR03", "type": "roof"}]
        self.assertEqual(stripped, expected)

    def test_named_interface_details_get_a_hint(self):
        h = self.items["DR02"]["attention"]
        self.assertFalse(h["hypothesis_label_present"])
        self.assertIn("畫面", h["design_detail_clauses"][0]["terms"])
        self.assertIn("interface", h["design_detail_clauses"][0]["kinds"])

    def test_hypothesis_label_anywhere_in_the_text_is_reported(self):
        h = self.items["DR03"]["attention"]
        self.assertTrue(h["hypothesis_label_present"])
        terms = {t for c in h["design_detail_clauses"] for t in c["terms"]}
        self.assertTrue({"通知", "設定頁"} <= terms)
        self.assertNotIn("頁", terms, "a shorter term inside a longer match is not repeated")

    def test_english_terms_use_word_boundaries(self):
        terms = {t for c in self.items["DR04"]["attention"]["design_detail_clauses"] for t in c["terms"]}
        self.assertTrue({"home screen", "state", "banner"} <= terms)
        self.assertIsNone(qc_scope.design_detail_hints("The statement is reviewed by a stateless pager."))

    def test_items_without_named_details_have_no_hint(self):
        self.assertNotIn("attention", self.items["DR01"])
        self.assertNotIn("attention", self.items["DR01|UR01"], "relation cells carry no text hint")
        self.assertNotIn("attention", self.items["roof:DR01~DR03"])
        self.assertIn("attention", self.items["roof:DR01~DR02"])  # 狀態

    def test_g1_and_g3_texts(self):
        g1 = qc_scope.checklist_items("G1", {"needs": [{"need_id": "UR01", "text": "睡前在首頁看到今晚的提醒"},
                                                       {"need_id": "UR02", "text": "能自己決定提醒次數"}]})
        self.assertIn("attention", g1[0])
        self.assertNotIn("attention", g1[1])
        g3 = qc_scope.checklist_items("G3", {"assessments": [
            {"requirement_id": "DR01", "ratings": {}, "system_level_rationale": "暫停狀態讓使用者覺得可控"}]})
        self.assertEqual(len(g3), 3)
        self.assertTrue(all("attention" in i for i in g3))

    def test_a_hint_never_changes_coverage(self):
        items = qc_scope.checklist_items("G2", G2)
        results = [{"item_id": i["item_id"], "verdict": "ok"} for i in items]
        cov = qc_scope.validate_coverage("G2", G2, results, [], required_ids=[i["item_id"] for i in items])
        self.assertTrue(cov["complete"])
        self.assertEqual(cov["required"], len(items))


class TestPromptV5(unittest.TestCase):
    def test_label_and_text(self):
        text, version = compose_prompt("quality_checker", "semantic_qc")
        self.assertIn("/semantic_qc@v5+", version)
        self.assertIn("Design-detail check", text)
        self.assertIn("qc-checklist-2", text)
        self.assertIn("Checks per item `type`", text, "the v4 checklist text is kept (append-only)")
        self.assertEqual(qc_scope.CHECKLIST_VERSION, "qc-checklist-2")

    def test_tasks_md_is_append_only_crlf(self):
        raw = (PKG / "prompts" / "tasks.md").read_bytes()
        # one line-ending style throughout: git stores LF, Windows (autocrlf) checks out CRLF
        self.assertTrue(b"\n" not in raw.replace(b"\r\n", b"") or b"\r\n" not in raw, "no mixed line endings")
        self.assertLess(raw.index(b"Checklist (prompt v4"), raw.index(b"Checklist v2 (prompt v5"))

    def test_codes_and_schema_are_unchanged(self):
        self.assertIn("EVIDENCE_DOES_NOT_SUPPORT", SEMANTIC_QC_CODES)
        self.assertEqual(len(SEMANTIC_QC_CODES), 12)
        schema = llm_output_schema("semantic_qc")
        self.assertIn("checklist_results", schema["required"])

    def test_v4_records_still_qualify(self):
        rec = {"status": "completed", "scope": "full", "checklist_version": "qc-checklist-1",
               "coverage": {"complete": True, "verdict_by_item": {"DR01": "ok"}}}
        self.assertTrue(QualityChecker.qualifies_for_approval(rec))


class TestPacketCarriesChecklist2(Base):
    def test_first_g2_packet(self):
        drv = QCDriver()
        case, run = self.to_g2(drv)
        pk = drv.qc_packets()[0]
        out = run.ctx.memory.view("human").get("stage2/requirements")
        self.assertEqual(pk["inputs"]["checklist_version"], "qc-checklist-2")
        self.assertEqual(pk["inputs"]["checklist"], qc_scope.checklist_items("G2", out))
        self.assertIn("/semantic_qc@v5+", pk["prompt_version"])
        rec = self.qc(run)
        self.assertEqual(rec["checklist_version"], "qc-checklist-2")
        self.assertTrue(QualityChecker.qualifies_for_approval(rec))
        self.assertEqual(run.state()["phase"], "G2", "nothing passes the gate automatically")
