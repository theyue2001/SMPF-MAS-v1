"""Roof QC v6 candidate (qc-checklist-3 / prompt v6): isolated test only, not integrated.

Researcher 2026-11-11: roof rationale consistency with the DRs, the evidence and the
correlation; Stage Gate rules unchanged. Pins: every roof item carries deterministic
context (never a finding), item IDs / codes / schema are unchanged."""
import unittest

from smpf_mas import qc_scope
from smpf_mas.agents.backends import SEMANTIC_QC_CODES, compose_prompt, llm_output_schema


def payload():
    def dr(rid, ev, text="t"):
        return {"requirement_id": rid, "requirement_text": text, "evidence_ids": ev, "status": "proposed",
                "relations": [{"need_id": "UR01", "strength": 3, "direction": "positive"}]}
    return {"requirements": [dr("DR01", ["E01"]), dr("DR02", ["E02"]), dr("DR03", ["E03"])],
            "roof": [{"requirement_a": "DR01", "requirement_b": "DR02", "correlation": "strong_positive",
                      "rationale": "DR01 是 DR02 的必要前提。兩者共用排程狀態。", "evidence_ids": ["E01", "E09"]},
                     {"requirement_a": "DR01", "requirement_b": "DR03", "correlation": "weak_positive",
                      "rationale": "可沿用同一份清單（暫定設計假設）。", "evidence_ids": ["E01"]},
                     {"requirement_a": "DR02", "requirement_b": "DR03", "correlation": "weak_negative",
                      "rationale": "the two compete for the same screen space", "evidence_ids": ["E02"]}]}


class TestRoofContext(unittest.TestCase):
    def setUp(self):
        self.items = {i["item_id"]: i for i in qc_scope.checklist_items("G2", payload())}

    def test_every_roof_item_carries_context(self):
        roofs = [i for i in self.items.values() if i["type"] == "roof"]
        self.assertEqual(len(roofs), 3)
        self.assertTrue(all("roof_consistency" in i["attention"] for i in roofs))

    def test_relationship_claims_related_pairs_and_uncited_evidence(self):
        ctx = self.items["roof:DR01~DR02"]["attention"]["roof_consistency"]
        self.assertEqual(ctx["correlation"], "strong_positive")
        terms = {t for c in ctx["relationship_claims"] for t in c["terms"]}
        self.assertTrue({"必要", "前提", "共用"} <= terms)
        self.assertEqual(sorted(p["pair"] for p in ctx["related_pairs"]), ["roof:DR01~DR03", "roof:DR02~DR03"])
        self.assertEqual(ctx["roof_evidence_not_cited_by_either_dr"], ["E09"])
        self.assertFalse(ctx["hypothesis_label_present"])

    def test_hypothesis_label_and_english_terms(self):
        self.assertTrue(self.items["roof:DR01~DR03"]["attention"]["roof_consistency"]["hypothesis_label_present"])
        terms = {t for c in self.items["roof:DR02~DR03"]["attention"]["roof_consistency"]["relationship_claims"]
                 for t in c["terms"]}
        self.assertIn("compete", terms)

    def test_ids_unchanged_and_coverage_unaffected(self):
        items = qc_scope.checklist_items("G2", payload())
        self.assertEqual([i["item_id"] for i in items],
                         ["DR01", "DR01|UR01", "DR02", "DR02|UR01", "DR03", "DR03|UR01",
                          "roof:DR01~DR02", "roof:DR01~DR03", "roof:DR02~DR03"])
        res = [{"item_id": i["item_id"], "verdict": "ok"} for i in items]
        self.assertTrue(qc_scope.validate_coverage("G2", payload(), res, [],
                                                   required_ids=[i["item_id"] for i in items])["complete"])

    def test_context_is_deterministic(self):
        self.assertEqual(qc_scope.checklist_items("G2", payload()), qc_scope.checklist_items("G2", payload()))


class TestPromptV6(unittest.TestCase):
    def test_label_text_and_unchanged_contract(self):
        text, version = compose_prompt("quality_checker", "semantic_qc")
        self.assertIn("/semantic_qc@v6+", version)
        self.assertIn("Roof consistency check", text)
        self.assertIn("Design-detail check", text, "v5 text kept (append-only)")
        self.assertEqual(qc_scope.CHECKLIST_VERSION, "qc-checklist-3")
        self.assertEqual(len(SEMANTIC_QC_CODES), 12)
        self.assertIn("checklist_results", llm_output_schema("semantic_qc")["required"])
