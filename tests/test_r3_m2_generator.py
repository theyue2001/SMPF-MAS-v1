"""Engine patch (RD-R3-M2-IMPL-20261204): the registered DEVELOPMENT generator
`SIMULATED_USER_CONSENSUS/evidence_keyed_mean_v1` (M-2: evidence-keyed mean, integer half-up).

Researcher direction (verbatim file: docs/R3_M2_MEASUREMENT_IMPLEMENTATION_20261204.md section 1): M-2 mean aggregation,
integer half-up rounding, each DR's OWN evidence IDs, Step 5 seed 6001, Step 10 seed 6002, identical seeds and generator
rules for A and B1; simulated scores are for workflow testing only and simulated rankings must not be used to infer
comparative method effectiveness.

Synthetic fixtures only: evidence IDs are invented (SYN-E###); the exchange fixtures are the engine's own synthetic
files. Nothing here is anyone's rating. The OLD generator (uniform_int_seeded_v1) is locked by pinned values below.
"""
import copy
import hashlib
import json
import random
import unittest
from pathlib import Path

from smpf_mas import consensus, itemhash
from smpf_mas import r3_export as rx
from smpf_mas.exports.check import pdf_text, workbook_text
from smpf_mas.exports.runner import export_run
from smpf_mas.util import now_iso, read_json
from tests.r3_helpers import waiting
from tests.test_p3_v3_downstream import P3Plumbing

FX = Path(__file__).parent / "fixtures" / "r3_exchange"
M2 = "SIMULATED_USER_CONSENSUS/evidence_keyed_mean_v1"
OLD = "SIMULATED_USER_CONSENSUS/uniform_int_seeded_v1"
KW = dict(exchange_id="XSIM-T-0001", created_at="2026-12-04T00:00", confirmed={},
          source_versions={"system": "smpf_mas_engine", "system_version": "t"})


def fx(name):
    raw = (FX / name).read_bytes()
    return json.loads(raw), hashlib.sha256(raw).hexdigest()


def pending_with(step, specs, base=None):
    """A pending list (X01 / X03 shape, as far as the generator reads it) whose items carry the given evidence-ID lists:
    specs = [(item id, [evidence ids])]. Item ids, texts, hashes and order are free; only evidence IDs are shared."""
    src = base or fx("x01_pending_ur_ratings_A.json" if step == 5 else "x03_pending_dr_ratings_A.json")[0]
    doc = copy.deepcopy(src)
    tmpl = doc["items"][0]
    idf = consensus.STEPS[step]["id"]
    tf = "text" if step == 5 else "requirement_text"
    items = []
    for iid, evids in specs:
        it = copy.deepcopy(tmpl)
        text = f"synthetic item {iid}"
        it.update({idf: iid, tf: text, "item_hash": itemhash.item_hash(text), "item_version": "v1",
                   "rating_request": "new", "supersedes_item_hash": None, "change_evidence": None,
                   "evidence": [{"evidence_id": e, "source_locator": f"synthetic:{e}", "text": f"synthetic {e}"}
                                for e in evids]})
        items.append(it)
    doc["items"] = items
    return doc


def sim(step, pending, seed, generator=M2, **over):
    return consensus.simulate_response(step, pending, "0" * 64, seed=seed, generator=generator, **{**KW, **over})


def values(doc, step):
    idf = consensus.STEPS[step]["id"]
    return {(r[idf], r.get("dimension")): r["consensus_score"] for r in doc["records"]}


def synthetic_sets(n, seed=1):
    rng = random.Random(seed)
    ids = [f"SYN-E{i:03d}" for i in range(1, 61)]
    return [(f"UR{i + 1:02d}", sorted(rng.sample(ids, rng.choice([1, 2, 3, 4, 5, 8])))) for i in range(n)]


class HalfUpMean(unittest.TestCase):
    def test_integer_half_up_no_float(self):
        f = consensus.half_up_mean
        self.assertEqual(f([1, 2]), 2)         # 1.5 -> 2 (half up, not banker's rounding)
        self.assertEqual(f([2, 3]), 3)         # 2.5 -> 3
        self.assertEqual(f([3, 4]), 4)         # 3.5 -> 4
        self.assertEqual(f([1, 1, 2]), 1)      # 1.33 -> 1
        self.assertEqual(f([1, 2, 2]), 2)      # 1.67 -> 2
        self.assertEqual(f([1, 1, 1, 2]), 1)   # 1.25 -> 1
        self.assertEqual(f([1, 2, 2, 2]), 2)   # 1.75 -> 2
        self.assertEqual(f([5]), 5)
        with self.assertRaises(consensus.ConsensusError):
            f([])


class EvidenceKeyedMean(unittest.TestCase):
    def test_deterministic_and_in_range(self):
        for step, hi, seed in ((5, 5, 6001), (10, 7, 6002)):
            p = pending_with(step, synthetic_sets(12))
            a, b = sim(step, p, seed), sim(step, p, seed)
            self.assertEqual(a, b)
            self.assertTrue(all(type(r["consensus_score"]) is int and 1 <= r["consensus_score"] <= hi
                                for r in a["records"]))
            self.assertNotEqual(values(sim(step, p, seed), step), values(sim(step, p, seed + 1), step))

    def test_order_and_list_length_do_not_matter(self):
        for step, seed in ((5, 6001), (10, 6002)):
            specs = synthetic_sets(20)
            base = values(sim(step, pending_with(step, specs), seed), step)
            shuffled = specs[:]
            random.Random(9).shuffle(shuffled)
            self.assertEqual(values(sim(step, pending_with(step, shuffled), seed), step), base)
            self.assertEqual(values(sim(step, pending_with(step, specs[1:]), seed), step),
                             {k: v for k, v in base.items() if k[0] != specs[0][0]})
            self.assertEqual(values(sim(step, pending_with(step, specs + [("UR99", ["SYN-E001"])]), seed), step)
                             .items() >= base.items(), True)
            # the order of the evidence inside an item does not matter either
            rev = [(i, list(reversed(e))) for i, e in specs]
            self.assertEqual(values(sim(step, pending_with(step, rev), seed), step), base)

    def test_value_depends_only_on_seed_step_dimension_and_evidence_ids(self):
        # the item id, text, hash and position are irrelevant: renaming the items keeps every value
        step = 10
        specs = synthetic_sets(8)
        base = values(sim(step, pending_with(step, specs), 6002), step)
        renamed = [(f"DR{i + 1:02d}", e) for i, (_, e) in enumerate(specs)]
        got = values(sim(step, pending_with(step, renamed), 6002), step)
        self.assertEqual([v for _, v in sorted(got.items(), key=lambda kv: (kv[0][0], kv[0][1]))],
                         [v for _, v in sorted(((k[0].replace("UR", "DR"), k[1]), v) for k, v in base.items())])
        # an item's own evidence IDs, not its linked URs, decide the SOC values
        p = pending_with(10, [("DR01", ["SYN-E001", "SYN-E002"])])
        q = copy.deepcopy(p)
        q["items"][0]["linked_need_ids"] = ["UR07", "UR08"]
        q["items"][0]["context"] = "other context"
        self.assertEqual(values(sim(10, p, 6002), 10), values(sim(10, q, 6002), 10))
        # the basis is the evidence ID itself: base values vary with the ID (so renaming IDs changes values and the
        # IDs must stay bit-identical across case versions) and are fixed by (seed, step, dimension, ID)
        ids = [f"SYN-E{i:03d}" for i in range(1, 61)]
        base = [consensus.evidence_base_value(6002, 10, "manageability", e) for e in ids]
        self.assertGreater(len(set(base)), 3)
        self.assertEqual(base, [consensus.evidence_base_value(6002, 10, "manageability", e) for e in ids])
        self.assertNotEqual(base, [consensus.evidence_base_value(6002, 10, "meaningfulness", e) for e in ids])

    def test_a_and_b1_get_the_same_values_for_the_same_evidence_ids(self):
        specs = synthetic_sets(15, seed=3)
        a_list = specs[:]
        b_list = [(f"B{i}", e) for i, (_, e) in enumerate(reversed(specs))]  # other ids, other order
        for step, seed in ((5, 6001), (10, 6002)):
            va = values(sim(step, pending_with(step, a_list), seed), step)
            vb = values(sim(step, pending_with(step, b_list), seed), step)
            by_ev_a = {(tuple(dict(a_list)[k[0]]), k[1]): v for k, v in va.items()}
            by_ev_b = {(tuple(dict(b_list)[k[0]]), k[1]): v for k, v in vb.items()}
            self.assertEqual(by_ev_a, by_ev_b)

    def test_step10_dimensions_are_independent_and_aggregate_the_items_own_evidence(self):
        ev = ["SYN-E010", "SYN-E011", "SYN-E012"]
        got = values(sim(10, pending_with(10, [("DR01", ev)]), 6002), 10)
        for dim in consensus.DIMENSIONS:
            base = [consensus.evidence_base_value(6002, 10, dim, e) for e in ev]
            self.assertEqual(got[("DR01", dim)], consensus.half_up_mean(base))
        k = values(sim(5, pending_with(5, [("UR01", ev)]), 6001), 5)
        self.assertEqual(k[("UR01", None)],
                         consensus.half_up_mean([consensus.evidence_base_value(6001, 5, None, e) for e in ev]))

    def test_an_item_without_evidence_ids_is_refused_not_invented(self):
        p = pending_with(5, [("UR01", ["SYN-E001"]), ("UR02", ["SYN-E002"])])
        p["items"][1]["evidence"] = []
        with self.assertRaisesRegex(consensus.ConsensusError, "UR02.*no Evidence ID"):
            sim(5, p, 6001)
        del p["items"][1]["evidence"]
        with self.assertRaisesRegex(consensus.ConsensusError, "UR02.*no Evidence ID"):
            sim(5, p, 6001)

    def test_formal_and_seedless_are_refused(self):
        p = pending_with(5, synthetic_sets(3))
        with self.assertRaisesRegex(consensus.ConsensusError, "DEVELOPMENT runs only"):
            sim(5, dict(p, evaluation_mode="FORMAL"), 6001)
        for bad in (None, True, "6001", 6001.0):
            with self.assertRaisesRegex(consensus.ConsensusError, "explicit integer seed"):
                sim(5, p, bad)
        with self.assertRaisesRegex(consensus.ConsensusError, "not a registered"):
            sim(5, p, 6001, generator="SIMULATED_USER_CONSENSUS/nope")

    def test_labels_everywhere_a_reader_looks(self):
        doc = sim(5, pending_with(5, synthetic_sets(3)), 6001)
        self.assertTrue(doc["contains_simulated"])
        self.assertEqual(doc["rater_group_id"], "SIMULATED")
        self.assertTrue(all(r["confirmed_by"] == consensus.SIMULATED_CONFIRMER for r in doc["records"]))
        for token in ("SIMULATED_USER_CONSENSUS", M2, "seed 6001", "purpose=workflow_testing_only",
                      "comparative_use_prohibited=true"):
            self.assertIn(token, doc["note"])
        self.assertEqual(consensus.generator_of(doc), M2)
        self.assertEqual(consensus.simulation_label(doc),
                         {"generator_id": M2, "purpose": "workflow_testing_only", "comparative_use_prohibited": True})

    def test_the_response_passes_the_unchanged_import_rules(self):
        x01, s01 = fx("x01_pending_ur_ratings_A.json")
        doc = consensus.simulate_response(5, x01, s01, seed=6001, generator=M2, **KW)
        self.assertEqual(consensus.validate_response(5, x01, s01, doc, run_mode="DEVELOPMENT", confirmed={},
                                                     neutral_seen=set()), [])
        self.assertTrue(any("V-06" in p for p in consensus.validate_response(
            5, dict(x01, evaluation_mode="FORMAL"), s01, dict(doc, evaluation_mode="FORMAL"), run_mode="FORMAL",
            confirmed={}, neutral_seen=set())))
        x03, s03 = fx("x03_pending_dr_ratings_A.json")
        doc = consensus.simulate_response(10, x03, s03, seed=6002, generator=M2, **KW)
        self.assertEqual(consensus.validate_response(10, x03, s03, doc, run_mode="DEVELOPMENT", confirmed={},
                                                     neutral_seen=set()), [])

    def test_format_only_rebind_carries_the_confirmed_score(self):
        p = pending_with(5, [("UR01", ["SYN-E001"])])
        it = p["items"][0]
        it["rating_request"], it["supersedes_item_hash"] = "format_only_rebind", "a" * 64
        doc = consensus.simulate_response(5, p, "0" * 64, seed=6001, generator=M2,
                                          **{**KW, "confirmed": {("a" * 64, None): 4}})
        self.assertEqual(doc["records"][0]["consensus_score"], 4)
        self.assertEqual(doc["records"][0]["rebound_from_item_hash"], "a" * 64)


class OldGeneratorIsLocked(unittest.TestCase):
    """uniform_int_seeded_v1 keeps its behaviour: pinned values from engine bf22ff5 (0.29.2) on the engine's own
    synthetic fixtures, and the default of simulate_response / simulate_file is still the old generator."""
    PIN = {(5, 808): [3, 4, 3], (5, 6001): [3, 5, 2], (5, 6002): [2, 1, 5],
           (10, 808): [3, 4, 6, 3, 6, 2, 4, 7, 7], (10, 6001): [3, 6, 5, 6, 2, 1, 6, 6, 5],
           (10, 6002): [7, 2, 1, 5, 6, 5, 7, 1, 6]}

    def test_pinned_values_and_note(self):
        self.assertEqual(consensus.GENERATOR_ID, OLD)
        for (step, seed), want in self.PIN.items():
            p, s = fx("x01_pending_ur_ratings_A.json" if step == 5 else "x03_pending_dr_ratings_A.json")
            doc = consensus.simulate_response(step, p, s, seed=seed, **KW)  # no generator argument: the old one
            self.assertEqual([r["consensus_score"] for r in doc["records"]], want)
            self.assertIn(f"({OLD}, seed {seed})", doc["note"])
            self.assertNotIn("workflow_testing_only", doc["note"])  # the old note is byte-for-byte unchanged
            self.assertEqual(consensus.generator_of(doc), OLD)

    def test_old_generator_is_order_dependent_as_before(self):
        p, s = fx("x01_pending_ur_ratings_A.json")
        q = copy.deepcopy(p)
        q["items"] = q["items"][1:]
        a = consensus.simulate_response(5, p, s, seed=6001, **KW)
        b = consensus.simulate_response(5, q, s, seed=6001, **KW)
        self.assertNotEqual([r["consensus_score"] for r in a["records"]][1:],
                            [r["consensus_score"] for r in b["records"]])


class M2InRuns(P3Plumbing):
    """The generator inside real A and B1 runs of the synthetic case (scripted agents, v3), through the unchanged
    import path; seeds as registered by the researcher: Step 5 = 6001, Step 10 = 6002, the same for A and B1."""

    @staticmethod
    def m2fill(run, step):
        w = waiting(run)
        assert w and w["step"] == step
        sim = consensus.simulate_file(run.ctx, run.run_dir, step, 6001 if step == 5 else 6002, now_iso(),
                                      generator=M2)
        return consensus.import_file(run.ctx, run.run_dir, sim["file"], "test-transcription", now_iso())

    def pending_evidence(self, run, step):
        """{item id: sorted evidence ids} of the pending list exported by the run for this step."""
        v = run.ctx.memory.view(consensus.ACTOR)
        exp = [e for e in consensus._exports(v)["exports"] if e["step"] == step]
        out = {}
        for e in exp:
            doc = json.loads((Path(run.run_dir) / e["file"]).read_text(encoding="utf-8"))
            for it in doc["items"]:
                out[it[consensus.STEPS[step]["id"]]] = sorted(x["evidence_id"] for x in it["evidence"])
        return out

    def test_a_and_b1_complete_with_the_same_values_for_the_same_evidence_and_are_labelled(self):
        folder = self.folder()
        a = self.new_a3(folder)
        ra = self.drive_a3(a, folder, self.m2fill)
        _, b1, st, _ = self.b1_v3(folder, self.m2fill)
        self.assertEqual((ra["status"], st["status"]), ("completed", "completed"))
        k, soc = {}, {}
        for name, run in (("A", a), ("B1", b1)):
            summary = rx.rating_summary(run.ctx.memory.view("human"), [], [])  # imports only; no items needed
            sim = summary["simulation"]
            self.assertEqual(sim["generators"], [M2])
            self.assertEqual((sim["purpose"], sim["comparative_use_prohibited"]), ("workflow_testing_only", True))
            # every import record carries the label; the exchange file note names generator and seed
            for imp in consensus._imports(run.ctx.memory.view("human")):
                self.assertEqual(imp["simulation"]["generator_id"], M2)
                f = json.loads((Path(run.run_dir) / imp["file"]).read_text(encoding="utf-8"))
                self.assertIn(f"seed {6001 if imp['step'] == 5 else 6002}", f["note"])
                self.assertIn("comparative_use_prohibited=true", f["note"])
            ev5, ev10 = self.pending_evidence(run, 5), self.pending_evidence(run, 10)
            k[name], soc[name] = ev5, ev10
            res = export_run(run.run_dir)
            self.assertEqual(res["export_check"]["status"], "pass", res["export_check"])
            doc = read_json(res["x05"]["path"])
            self.assertEqual(rx.x05_problems(doc) + rx.recompute_problems(doc), [])
            self.assertIn(consensus.SIMULATION_NOTICE_ZH, doc["note"])
            self.assertTrue(doc["contains_simulated"])
            _, xtext = workbook_text(res["xlsx"])
            ptext = pdf_text(res["pdf"])
            self.assertIn("comparative_use_prohibited=true", xtext)
            self.assertIn("comparative_use_prohibited=true", ptext)
            # the values equal the independent recomputation from the item's own Evidence IDs (importance k)
            for n in doc["needs"]:
                want = consensus.evidence_keyed_value(6001, 5, None, ev5[n["need_id"]])
                self.assertEqual(n["importance"], want, n["need_id"])
            by = {}
            for r in doc["r3_audit"]["rating_records"]:
                if r["step"] == 10:
                    by.setdefault(r["item_id"], {})[r["dimension"]] = r["consensus_score"]
            for rid, dims in by.items():
                for dim, got in dims.items():
                    self.assertEqual(got, consensus.evidence_keyed_value(6002, 10, dim, ev10[rid]), (rid, dim))
        # A and B1: the same evidence set -> the same simulated value, whatever the item ids or order
        common5 = {tuple(v) for v in k["A"].values()} & {tuple(v) for v in k["B1"].values()}
        self.assertTrue(common5, "the scripted A and B1 share at least one UR evidence set")
        for evset in common5:
            self.assertEqual(consensus.evidence_keyed_value(6001, 5, None, evset),
                             consensus.evidence_keyed_value(6001, 5, None, list(reversed(evset))))

    def test_the_cli_needs_an_explicit_seed_and_knows_the_registered_generators(self):
        from smpf_mas import cli
        parser = cli.build_parser() if hasattr(cli, "build_parser") else None
        if parser is None:
            self.skipTest("no build_parser entry in this CLI layout")
        with self.assertRaises(SystemExit):
            parser.parse_args(["consensus-simulate", "somewhere", "--step", "5"])  # no --seed: refused
        ok = parser.parse_args(["consensus-simulate", "somewhere", "--step", "10", "--seed", "6002",
                                "--generator", M2])
        self.assertEqual((ok.seed, ok.generator), (6002, M2))
        dflt = parser.parse_args(["consensus-simulate", "somewhere", "--step", "5", "--seed", "1"])
        self.assertEqual(dflt.generator, OLD)
        with self.assertRaises(SystemExit):
            parser.parse_args(["consensus-simulate", "somewhere", "--step", "5", "--seed", "1", "--generator", "x"])


if __name__ == "__main__":
    unittest.main()
