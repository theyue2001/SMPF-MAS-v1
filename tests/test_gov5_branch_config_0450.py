"""Engine 0.45.0 (GOV-05): a recovery branch may be placed in another package's runs folder and may adopt the B1-GEN8
routing rule - nothing else of the config. Synthetic data only; no model calls."""
from __future__ import annotations

import copy
import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from smpf_mas import r3_b1_general as g, r3_rollback as rb
from tests.test_gov5_e2e_0450 import Gov5Base, SUFFIX, setUpModule as _su, tearDownModule as _td  # noqa: F401


def setUpModule():
    _su()


def tearDownModule():
    _td()


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


class AdoptCheck(unittest.TestCase):
    OLD = {"config_id": "A", "description": "x", "r3_b1_general_routing": "B1-GEN7", "count_cap": {"max_ur": 10}}

    def new(self, **kw):
        n = copy.deepcopy(self.OLD)
        n.update(config_id="B", description="y", r3_b1_general_routing="B1-GEN8")
        n.update(kw)
        return n

    def test_only_routing_and_label_may_change(self):
        out = rb.adopt_config_check(self.OLD, self.new())
        self.assertEqual(out["changed_keys"], ["config_id", "description", "r3_b1_general_routing"])
        with self.assertRaises(rb.RollbackError):
            rb.adopt_config_check(self.OLD, self.new(count_cap={"max_ur": 11}))
        with self.assertRaises(rb.RollbackError):
            rb.adopt_config_check(self.OLD, self.new(r3_stage_budget="BUD2"))

    def test_must_be_gen8_and_not_lower(self):
        with self.assertRaises(rb.RollbackError):
            rb.adopt_config_check(self.OLD, self.new(r3_b1_general_routing="B1-GEN7"))
        old8 = dict(self.OLD, r3_b1_general_routing="B1-GEN8")
        self.assertEqual(rb.adopt_config_check(old8, self.new())["old_routing"], "B1-GEN8")


class Relocate(Gov5Base):
    def test_branch_in_another_runs_folder_adopts_gen8_and_leaves_parent_untouched(self):
        folder, edit, parent = self.parent_at_step10()
        old_cfg = json.loads((parent / "run.json").read_text(encoding="utf-8"))["config"]
        new_cfg = copy.deepcopy(old_cfg)
        new_cfg["config_id"] = new_cfg["config_id"] + "-RCV"
        new_cfg["r3_b1_general_routing"] = g.RULE_ID_8
        before = {n: sha(parent / n) for n in ("run.json", "execution_log.jsonl")}
        with tempfile.TemporaryDirectory() as td:
            rec = rb.create_branch(parent, SUFFIX, "tester-researcher", "researcher", "synthetic recovery",
                                   into_runs_dir=td, adopt_config=new_cfg)
            dest = Path(rec["branch_dir"])
            self.assertEqual(dest.parent, Path(td).resolve())
            rj = json.loads((dest / "run.json").read_text(encoding="utf-8"))
            self.assertEqual(rj["config"]["r3_b1_general_routing"], g.RULE_ID_8)
            self.assertEqual(rec["config_adopted"]["old_routing"], old_cfg.get("r3_b1_general_routing"))
            events = [json.loads(l) for l in (dest / "execution_log.jsonl").read_text(encoding="utf-8").splitlines()]
            self.assertIn("recovery_config_adopted", [e.get("event_type") for e in events])
            # the parent (config, log) is byte-identical
            self.assertEqual(before, {n: sha(parent / n) for n in before})
            self.assertEqual(json.loads((parent / "run.json").read_text(encoding="utf-8"))["config"], old_cfg)

    def test_apply_works_on_a_relocated_branch_that_adopted_gen8(self):
        folder, edit, parent = self.parent_at_step10()
        plan = self.plan_for(parent, ["UR01"])
        old_cfg = json.loads((parent / "run.json").read_text(encoding="utf-8"))["config"]
        new_cfg = copy.deepcopy(old_cfg)
        new_cfg["r3_b1_general_routing"] = g.RULE_ID_8
        with tempfile.TemporaryDirectory() as td:
            rec = rb.create_branch(parent, SUFFIX, "tester-researcher", "researcher", "synthetic", plan["plan_sha256"],
                                   into_runs_dir=td, adopt_config=new_cfg)
            bd = Path(rec["branch_dir"])
            res = rb.apply_rollback(bd, plan, "tester-researcher", "researcher", "synthetic", 1)
            self.assertFalse(res.get("gate_budgets_reset", False))
            rj = json.loads((bd / "run.json").read_text(encoding="utf-8"))
            self.assertEqual(g.level(rj["config"]), 8)

    def test_other_config_changes_are_refused_and_nothing_is_written(self):
        folder, edit, parent = self.parent_at_step10()
        old_cfg = json.loads((parent / "run.json").read_text(encoding="utf-8"))["config"]
        bad = copy.deepcopy(old_cfg)
        bad["r3_b1_general_routing"] = g.RULE_ID_8
        bad["count_cap"] = {"max_ur": 99, "max_dr": 99}
        with tempfile.TemporaryDirectory() as td:
            with self.assertRaises(rb.RollbackError):
                rb.create_branch(parent, SUFFIX, "tester-researcher", "researcher", "x", into_runs_dir=td, adopt_config=bad)
            self.assertEqual(list(Path(td).iterdir()), [])


if __name__ == "__main__":
    unittest.main()
