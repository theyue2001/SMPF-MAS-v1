"""ENG-R3-COLLECT: tasks.csv rows keep the pilot replicate (the packet's engine-level replicate is always 1)."""
import unittest

from smpf_mas.pilot.snapshot import table_rows


def _snap(task_replicate=1):
    return {
        "delivered": {"needs": [], "requirements": [], "soc": [], "prioritization": None, "final_selection": None,
                      "needs_basis": "x", "requirements_basis": "x", "soc_basis": "x", "prioritization_basis": "x"},
        "run": {"run_id": "RUN-X", "condition": "A", "status": "failed", "phase": "stage2_calc",
                "handbook_rules": "v0.10.8", "versions": {"engine_version": "t"}, "input_hash": "h",
                "config_sha256": "c"},
        "metrics": {"counts": {"UR": 0, "DR": 0, "SOC": 0, "ranked": 0}, "resources": {}},
        "timing": {}, "governance": {"human_decisions": [], "gate_reports": []},
        "errors": [], "usage": {"total_tokens_reported": 0, "complete": True},
        "stage_outputs_latest": {},
        "tasks": [{"task_id": "t1", "agent_id": "single_llm", "task": "context_analysis", "attempt": 1,
                   "replicate": task_replicate, "usage_total_tokens": 10}],
    }


class CollectReplicateColumn(unittest.TestCase):
    def test_pilot_replicate_is_not_overwritten_by_packet_replicate(self):
        for rep in (1, 2, 3):
            ctx = {"pilot_id": "P", "variant_id": "A", "replicate": rep, "engine_condition": "A", "run_id": "RUN-X"}
            row = table_rows(_snap(task_replicate=1), ctx)["tasks"][0]
            self.assertEqual(row["replicate"], rep)
            self.assertEqual(row["packet_replicate"], 1)
            self.assertEqual(row["usage_total_tokens"], 10)


if __name__ == "__main__":
    unittest.main()
