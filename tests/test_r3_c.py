"""Engine 0.20.1, R3 C (acceptance): defects the live semantic acceptance run found, kept fixed.

1. An R3 config without `semantic_qc` created a B1 run with no quality-checker round at all (R3_03 多代理系統操作規則:
   at least one independent QC round per stage, semantic QC recorded apart from the hard rules). The R3 test helper
   never answered a semantic_qc packet, so B3-B7 never exercised it.
2. With semantic QC on, the G3 QC packet could be blocked by the outbound identifier check: the stage-3 note listed the
   consensus exchange IDs, whose hash digits can read as a long digit sequence (it depends on the hash).
Everything runs the real engine on the synthetic case with the R3 engineering config.
"""
import json
import unittest

from smpf_mas.evidence import pii_flags
from smpf_mas.workflow import validate_config

from tests.test_r3_b3 import _DROP, r3cfg
from tests.test_r3_b7 import Base


class SemanticQcRequired(unittest.TestCase):
    def test_r3_config_without_semantic_qc_is_refused(self):
        for value in (_DROP, False):
            with self.assertRaises(ValueError) as cm:
                validate_config(r3cfg(semantic_qc=value))
            self.assertIn("R3 needs semantic_qc true", str(cm.exception))
        for value in (None, "yes"):  # the config schema already refuses a non-boolean
            with self.assertRaises(ValueError):
                validate_config(r3cfg(semantic_qc=value))
        validate_config(r3cfg())  # the engineering config carries it


class LiveDefectsStayFixed(Base):
    def test_b1_has_a_qc_round_at_g1_g2_g3_and_no_packet_is_blocked(self):
        folder = self.folder()
        b1, st = self.complete_b1(folder)
        self.assertEqual(st["status"], "completed", st)
        ev = self.events(b1)
        qc_gates = {e.get("gate_id") or (e.get("details") or {}).get("gate_id") for e in ev
                    if e["event_type"] == "agent_task_pending" and (e.get("details") or {}).get("task") == "semantic_qc"}
        qc_gates |= {json.loads(p.read_text(encoding="utf-8"))["inputs"]["gate_id"]
                     for p in (b1.run_dir / "agent_tasks").glob("quality_checker__semantic_qc__*/task.json")}
        self.assertLessEqual({"G1", "G2", "G3"}, qc_gates)
        blocked = [e for e in ev if e["event_type"] == "backend_call"
                   and (e.get("details") or {}).get("provenance") == "blocked"]
        self.assertEqual(blocked, [])
        soc = b1.ctx.memory.view("human").get("stage3/soc")
        note = " ".join(soc["uncertainties"])
        self.assertNotIn("XSIM-", note)
        self.assertEqual(pii_flags(note), [])
        self.assertTrue(any(e["event_type"] == "user_consensus_applied" and (e.get("details") or {}).get("sources")
                            for e in ev))  # the exchange IDs stay in the log
        b1.close()

    def test_a_no_packet_is_blocked(self):
        folder = self.folder()
        a = self.new_a(folder)
        res = self.drive_a(a, folder)
        self.assertEqual(res["status"], "completed", res)
        blocked = [e for e in self.events(a) if e["event_type"] == "backend_call"
                   and (e.get("details") or {}).get("provenance") == "blocked"]
        self.assertEqual(blocked, [])


if __name__ == "__main__":
    unittest.main()
