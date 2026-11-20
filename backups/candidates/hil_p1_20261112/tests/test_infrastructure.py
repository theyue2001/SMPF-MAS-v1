"""Shared Memory, Execution Log, permissions, case isolation, ablation switch."""
import json
import unittest

from smpf_mas.execlog import ExecutionLog
from smpf_mas.memory import CaseIsolationError, PermissionDenied, SharedMemory

from tests.helpers import TmpCase


class TestMemory(TmpCase):
    def mk(self, case="C1", cond="B1", retrieval=True):
        log = ExecutionLog(self.tmp / cond / "log.jsonl", "R1", cond, case)
        return SharedMemory(self.tmp / cond / "m.sqlite", case, cond, "R1", retrieval, log), log

    def test_role_permissions_enforced_and_logged(self):
        mem, log = self.mk()
        mem.put("system_intake", "C1", "input/evidence", None, [])
        cases = [("quality_checker", "stage1/needs"), ("coordinator", "stage2/requirements"),
                 ("soc_evaluator", "stage2/requirements"), ("qfd_translator", "stage3/soc"),
                 ("prioritizer", "stage4/final_selection_x"), ("human", "stage1/needs"),
                 ("need_structurer", "approved/G1")]
        for actor, key in cases:
            with self.assertRaises(PermissionDenied, msg=f"{actor} -> {key}"):
                mem.put(actor, "C1", key, None, {})
        with self.assertRaises(PermissionDenied):
            mem.get("prioritizer", "C1", "input/evidence")  # selective access
        viol = [e for e in log.read() if e["event_type"] == "permission_violation"]
        self.assertEqual(len(viol), len(cases) + 1)
        mem.close()

    def test_entries_are_immutable_versions(self):
        mem, _ = self.mk()
        self.assertEqual(mem.put("need_structurer", "C1", "stage1/needs", None, {"v": 1}), 1)
        self.assertEqual(mem.put("need_structurer", "C1", "stage1/needs", None, {"v": 2}), 2)
        with self.assertRaises(ValueError):
            mem.put("need_structurer", "C1", "stage1/needs", 1, {"v": 9})
        self.assertEqual(mem.get("quality_checker", "C1", "stage1/needs", 1), {"v": 1})
        mem.close()

    def test_case_isolation(self):
        mem, _ = self.mk()
        with self.assertRaises(CaseIsolationError):
            mem.get("human", "OTHER", "input/evidence")
        mem.close()
        with self.assertRaises(CaseIsolationError):
            SharedMemory(self.tmp / "B1" / "m.sqlite", "OTHER", "B1", "R1")

    def test_supplementary_retrieval_ablation_only(self):
        for cond, enabled in (("B1", True), ("B2", False)):
            mem, log = self.mk(cond=cond, retrieval=enabled)
            mem.put("context_analyst", "C1", "stage1/context_analysis", None, {"x": 1}, ["E1"])
            mem.put("coordinator", "C1", "approved/G1", None, {"ok": True})
            res = mem.retrieve_cross_stage("qfd_translator", "C1", {"keys": ["stage1/context_analysis"]})
            self.assertEqual(res["enabled"], enabled)
            self.assertEqual(len(res["results"]), 1 if enabled else 0)
            # essential hand-off unaffected by the ablation
            self.assertEqual(mem.get("qfd_translator", "C1", "approved/G1"), {"ok": True})
            # direct read of the supplementary key stays forbidden in both conditions
            with self.assertRaises(PermissionDenied):
                mem.get("qfd_translator", "C1", "stage1/context_analysis")
            types = [e["event_type"] for e in log.read()]
            self.assertIn("memory_retrieval" if enabled else "memory_retrieval_ablated", types)
            mem.close()


class TestExecutionLog(TmpCase):
    def test_hash_chain_detects_tampering(self):
        log = ExecutionLog(self.tmp / "log.jsonl", "R1", "B1", "C1")
        for i in range(3):
            log.event("stage_started", stage=f"stage{i+1}", status="running")
        self.assertEqual(log.verify(), (True, []))
        lines = (self.tmp / "log.jsonl").read_text(encoding="utf-8").splitlines()
        rec = json.loads(lines[1])
        rec["status"] = "pass"
        lines[1] = json.dumps(rec)
        (self.tmp / "log.jsonl").write_text("\n".join(lines) + "\n", encoding="utf-8")
        ok, problems = ExecutionLog(self.tmp / "log.jsonl", "R1", "B1", "C1").verify()
        self.assertFalse(ok)
        self.assertTrue(problems)

    def test_log_refuses_other_condition(self):
        log = ExecutionLog(self.tmp / "log.jsonl", "R1", "B1", "C1")
        with self.assertRaises(Exception):
            log.append("R1", "A", {"event_type": "x"})


if __name__ == "__main__":
    unittest.main()
