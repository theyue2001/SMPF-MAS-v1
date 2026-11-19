"""Engine 0.9.1 structured UR sub-aspects (RD-SUBASPECT-20261119, development trial).

Schema compatibility, G1 sub-aspect checks, the person's correct_details (revise and split parts), the Stage 1 ->
Stage 2 handoff, and G2 coverage judged per sub-aspect (a UR is never full while one sub-aspect is not)."""
import json
import unittest
from pathlib import Path

from smpf_mas import adjudication as adj
from smpf_mas import csi, rules_v0107
from smpf_mas.agents.backends import ClaudeCodeTaskBackend, llm_output_schema
from smpf_mas.schema import validate as schema_validate
from smpf_mas.util import read_json
from smpf_mas.views import approved_needs

from tests.test_g1_partial_revision import AUTH, EV, base_env, payload, request
from tests.helpers import TmpCase
from tests.test_rules_v0107 import TestV0107Run, V, answer, codes, g1, g1_env, g2, g2_env

SCHEMAS = Path(rules_v0107.__file__).parent / "schemas"


def aspects(nid="UR01", ev_a=("E1",), ev_b=("E1",), type_a="direct", type_b="inferred"):
    return [{"aspect_id": f"{nid}-A", "text": "directly stated part", "support_type": type_a,
             "evidence_ids": list(ev_a)},
            {"aspect_id": f"{nid}-B", "text": "inferred part", "support_type": type_b, "evidence_ids": list(ev_b)}]


def with_aspects(env, nid="UR01", **kw):
    for d in env["ur_details"]:
        if d["need_id"] == nid:
            d["sub_aspects"] = aspects(nid, **kw)
    return env


# ----------------------------------------------------------------- schema compatibility
class TestSchemaCompatibility(unittest.TestCase):
    def schema(self, name):
        return read_json(SCHEMAS / name)

    def test_stage1_ur_details_without_and_with_sub_aspects(self):
        item = self.schema("stage1_output.schema.json")["properties"]["ur_details"]["items"]
        plain = {"need_id": "UR01", "support_type": "direct", "support_note": None, "integration_note": None}
        self.assertEqual(schema_validate(plain, item), [])  # older records stay valid
        self.assertEqual(schema_validate(dict(plain, sub_aspects=aspects()), item), [])
        self.assertTrue(schema_validate(dict(plain, sub_aspects=aspects()[:1]), item))  # one part is no split
        bad = aspects()
        bad[0]["weight"] = 3  # sub-aspects carry no importance or weight
        self.assertTrue(schema_validate(dict(plain, sub_aspects=bad), item))
        bad = aspects()
        bad[1]["aspect_id"] = "B"
        self.assertTrue(schema_validate(dict(plain, sub_aspects=bad), item))

    def test_stage2_coverage_without_and_with_aspect_coverage(self):
        item = self.schema("stage2_output.schema.json")["properties"]["coverage"]["items"]
        plain = {"need_id": "UR01", "status": "full", "supporting_requirement_ids": ["DR01"], "gap": None,
                 "disposition_proposal": None}
        self.assertEqual(schema_validate(plain, item), [])
        ac = [{"aspect_id": "UR01-A", "status": "full", "supporting_requirement_ids": ["DR01"], "gap": None}]
        self.assertEqual(schema_validate(dict(plain, aspect_coverage=ac), item), [])
        self.assertTrue(schema_validate(dict(plain, aspect_coverage=[dict(ac[0], status="mostly")]), item))

    def test_packets_offer_the_optional_fields_but_do_not_require_them(self):
        s1 = llm_output_schema("structure_needs", V)["properties"]["ur_details"]["items"]
        self.assertIn("sub_aspects", s1["properties"])
        self.assertNotIn("sub_aspects", s1["required"])
        s2 = llm_output_schema("translate_qfd", V)["properties"]["coverage"]["items"]
        self.assertIn("aspect_coverage", s2["properties"])
        self.assertNotIn("aspect_coverage", s2["required"])

    def test_new_codes_have_items_and_authority(self):
        from smpf_mas import authority
        table = authority.known_codes()
        for code, gate, item in (("UR_SUBASPECT_INVALID", "G1", "G1-01"), ("COVERAGE_ASPECT_MISSING", "G2", "G2-03"),
                                 ("COVERAGE_ASPECT_INCONSISTENT", "G2", "G2-03"), ("COVERAGE_ASPECT_GAP", "G2", "G2-03")):
            self.assertIn(code, rules_v0107.ISSUE_CODES)
            self.assertIn(code, table)
            self.assertEqual(rules_v0107.gate_item(gate, code), item)


# ----------------------------------------------------------------- G1 checks
class TestG1SubAspects(unittest.TestCase):
    def test_sound_sub_aspects_pass_and_the_inferred_part_stays_visible(self):
        f = g1(with_aspects(g1_env()))
        self.assertNotIn("UR_SUBASPECT_INVALID", codes(f))
        info = [x for x in f if x[0] == "UR_SUPPORT_INFERRED" and x[2] == "UR01"]
        self.assertEqual(info[0][1], "info")
        self.assertIn("UR01-B", info[0][3])

    def test_no_sub_aspects_no_change(self):
        self.assertEqual(g1(g1_env()), [])

    def test_invalid_sub_aspects_go_back_to_the_agent(self):
        for kw in ({"ev_b": ("E9",)}, {"ev_a": ()}, {"type_a": "inferred"}, {"type_b": "maybe"}):
            f = [x for x in g1(with_aspects(g1_env(), **kw)) if x[0] == "UR_SUBASPECT_INVALID"]
            self.assertEqual(f[0][1], "return", kw)
        env = g1_env()
        env["ur_details"][0]["sub_aspects"] = aspects()[:1]
        self.assertIn("UR_SUBASPECT_INVALID", codes(g1(env)))

    def test_a_direct_ur_cannot_have_only_inferred_parts(self):
        probs = rules_v0107.subaspect_problems("UR01", aspects(type_a="inferred"), ["E1"], "direct")
        self.assertTrue(any("strongest" in p for p in probs))
        self.assertEqual(rules_v0107.subaspect_problems("UR01", aspects(type_a="inferred"), ["E1"], "inferred"), [])


# ----------------------------------------------------------------- the person's decision
class TestAdjudication(unittest.TestCase):
    def check(self, *needs, env=None):
        return adj.validate(payload(*needs), env or base_env(), request([]), EV, AUTH, require_coverage=False,
                            v0107=True)

    def test_revise_may_set_sub_aspects(self):
        rec = self.check({"need_id": "UR01", "action": "revise", "rationale": "parts",
                          "correct_details": {"sub_aspects": aspects()}})
        self.assertEqual(rec["needs"][0]["correct_details"]["sub_aspects"][1]["support_type"], "inferred")
        with self.assertRaises(adj.AdjudicationError):
            self.check({"need_id": "UR01", "action": "revise", "rationale": "parts",
                        "correct_details": {"sub_aspects": aspects(ev_b=("E2",))}})  # not UR01's evidence
        with self.assertRaises(adj.AdjudicationError):
            self.check({"need_id": "UR01", "action": "revise", "rationale": "parts",
                        "correct_details": {"support_type": "inferred",
                                            "sub_aspects": aspects()}})  # a direct part under an inferred UR

    def test_split_parts_may_carry_their_records(self):
        env = base_env()
        env["needs"][0]["evidence_ids"] = ["E1", "E2"]
        part = {"need_id": "UR09", "text": "second part", "evidence_ids": ["E2"], "experience_level": "visceral",
                "design_category": "use", "correct_details": {"support_type": "inferred",
                                                              "support_note": "one participant"}}
        split = {"need_id": "UR01", "action": "split", "rationale": "two needs", "split_into": [
            {"need_id": "UR01", "text": "first part", "evidence_ids": ["E1"], "experience_level": "behavioral",
             "design_category": "use"}, part]}
        self.check(split, env=env)
        bad = json.loads(json.dumps(split))
        bad["split_into"][1]["correct_details"] = {"support_type": "sure"}
        with self.assertRaises(adj.AdjudicationError):
            self.check(bad, env=env)
        # preview: the part's record is shown as the revision must hold it; the kept part keeps the original record
        out = adj.precheck(payload(split), env, request([]), EV, AUTH, v0107=True)
        self.assertTrue(out["valid"], out)
        prev = {d["need_id"]: d for d in out["details_preview"]}
        self.assertEqual((prev["UR09"]["support_type"], prev["UR09"]["support_note"]), ("inferred", "one participant"))
        self.assertEqual(prev["UR01"]["support_type"], "direct")
        self.assertNotIn("UR_DETAIL_MISSING", {f["code"] for f in out["g1_findings_preview"]})

    def test_fidelity_compares_sub_aspects_as_data(self):
        env = base_env()
        rec = self.check({"need_id": "UR01", "action": "revise", "rationale": "parts",
                          "correct_details": {"sub_aspects": aspects()}})
        revised = json.loads(json.dumps(env))
        reordered = list(reversed(aspects()))
        revised["ur_details"][0]["sub_aspects"] = reordered
        self.assertEqual([x for x in adj.check_fidelity(env, revised, rec) if x[1] == "UR01"], [])
        revised["ur_details"][0]["sub_aspects"] = aspects(type_b="direct")  # inferred part shown as direct
        self.assertIn("ADJUDICATION_NOT_APPLIED", {x[0] for x in adj.check_fidelity(env, revised, rec)})
        del revised["ur_details"][0]["sub_aspects"]
        self.assertIn("ADJUDICATION_NOT_APPLIED", {x[0] for x in adj.check_fidelity(env, revised, rec)})


# ----------------------------------------------------------------- G2 coverage per sub-aspect
def g2_with_aspects(ur_status="full", a=("full", ["DR01"]), b=("full", ["DR01"]), with_ac=True):
    env, needs = g2_env()
    needs["UR01"] = dict(needs["UR01"], sub_aspects=aspects())
    cov = env["coverage"][0]
    cov["status"] = ur_status
    if ur_status != "full":
        cov.update(gap="part B not answered", disposition_proposal="add a DR")
    if with_ac:
        cov["aspect_coverage"] = [
            {"aspect_id": "UR01-A", "status": a[0], "supporting_requirement_ids": a[1],
             "gap": None if a[0] == "full" else "A gap"},
            {"aspect_id": "UR01-B", "status": b[0], "supporting_requirement_ids": b[1],
             "gap": None if b[0] == "full" else "B gap"}]
    return env, needs


class TestG2CoveragePerSubAspect(unittest.TestCase):
    def test_both_parts_covered(self):
        env, needs = g2_with_aspects()
        got = codes(g2(env, needs))
        self.assertFalse(got & {"COVERAGE_ASPECT_MISSING", "COVERAGE_ASPECT_INCONSISTENT", "COVERAGE_ASPECT_GAP",
                                "COVERAGE_GAP"})

    def test_one_covered_part_never_makes_the_ur_full(self):
        env, needs = g2_with_aspects(b=("unaddressed", []))
        f = [x for x in g2(env, needs) if x[0] == "COVERAGE_ASPECT_INCONSISTENT"]
        self.assertEqual(f[0][1], "return")
        self.assertIn("UR01-B", f[0][3])

    def test_partial_ur_lists_each_part(self):
        env, needs = g2_with_aspects(ur_status="partial", b=("unaddressed", []))
        f = g2(env, needs)
        self.assertNotIn("COVERAGE_ASPECT_INCONSISTENT", codes(f))
        gap = [x for x in f if x[0] == "COVERAGE_GAP" and x[2] == "UR01"][0]
        self.assertIn("UR01-A [direct] full", gap[3])
        self.assertIn("UR01-B [inferred] unaddressed", gap[3])

    def test_missing_or_unknown_aspect_coverage(self):
        env, needs = g2_with_aspects(with_ac=False)
        self.assertIn("COVERAGE_ASPECT_MISSING", codes(g2(env, needs)))
        env, needs = g2_with_aspects()
        env["coverage"][0]["aspect_coverage"][1]["aspect_id"] = "UR01-C"
        self.assertIn("COVERAGE_ASPECT_MISSING", codes(g2(env, needs)))
        env, needs = g2_env()  # aspect_coverage for a UR without sub-aspects
        env["coverage"][0]["aspect_coverage"] = [{"aspect_id": "UR01-A", "status": "full",
                                                  "supporting_requirement_ids": ["DR01"], "gap": None}]
        self.assertIn("COVERAGE_ASPECT_MISSING", codes(g2(env, needs)))

    def test_a_part_without_a_valid_dr(self):
        env, needs = g2_with_aspects(b=("full", ["DR02"]))  # DR02 has r=0 to UR02 but r=7 to UR01: valid
        self.assertNotIn("COVERAGE_ASPECT_INCONSISTENT", codes(g2(env, needs)))
        env, needs = g2_with_aspects(b=("full", ["DR09"]))  # not a DR with r>0 to UR01
        self.assertIn("COVERAGE_ASPECT_INCONSISTENT", codes(g2(env, needs)))
        env, needs = g2_with_aspects(b=("full", []))
        self.assertIn("COVERAGE_ASPECT_INCONSISTENT", codes(g2(env, needs)))

    def test_exclusion_of_a_parts_only_dr_goes_to_a_person(self):
        env, needs = g2_with_aspects(a=("full", ["DR01"]), b=("full", ["DR02"]))
        env["coverage"][0]["supporting_requirement_ids"] = ["DR01", "DR02"]
        f = [x for x in g2(env, needs, excluded={"DR02"}) if x[0] == "COVERAGE_ASPECT_GAP"]
        self.assertEqual((f[0][1], f[0][4]), ("escalate", True))
        self.assertIn("UR01-B", f[0][3])

    def test_effective_coverage_after_dr_changes(self):
        env, _ = g2_with_aspects(a=("full", ["DR01"]), b=("full", ["DR02"]))
        env["coverage"][0]["supporting_requirement_ids"] = ["DR01", "DR02"]
        eff = csi.effective_coverage(env, {"UR01"}, {"DR01", "DR02", "DR03"})
        self.assertEqual(eff["UR01"]["recomputed"], "full")
        eff = csi.effective_coverage(env, {"UR01"}, {"DR01", "DR03"})  # B's only DR left the active set
        self.assertEqual(eff["UR01"]["aspects"]["UR01-B"]["recomputed"], "unaddressed")
        self.assertNotEqual(eff["UR01"]["recomputed"], "full")
        env, _ = g2_with_aspects(b=("partial", ["DR01"]))  # claimed full with a partial part: never full
        self.assertEqual(csi.effective_coverage(env, {"UR01"}, {"DR01", "DR02", "DR03"})["UR01"]["recomputed"],
                         "partial")
        env, _ = g2_env()  # no sub-aspects: unchanged behaviour
        self.assertNotIn("aspects", csi.effective_coverage(env, {"UR01"}, {"DR01"})["UR01"])

    def test_coverage_impact_sees_a_dr_named_only_for_a_part(self):
        env, _ = g2_with_aspects(a=("full", ["DR01"]), b=("full", ["DR02"]))
        env["coverage"][0]["supporting_requirement_ids"] = ["DR01"]
        out = csi.coverage_impact(env, {"UR01"}, {"DR01", "DR03"}, {"DR02"})
        self.assertIn("COVERAGE_RECHECK_REQUIRED", {x[0] for x in out})


# ----------------------------------------------------------------- Stage 1 -> Stage 2 handoff (run flow)
SUB = [{"aspect_id": "UR01-A", "text": "directly stated part", "support_type": "direct", "evidence_ids": ["E001"]},
       {"aspect_id": "UR01-B", "text": "inferred part", "support_type": "inferred", "evidence_ids": ["E001"]}]


def answer_with_aspects(folder, pk, b_status="full", claim_full=False):
    out = answer(folder, pk)
    if pk["task"] == "translate_qfd" and claim_full and pk.get("attempt", 1) > 1:
        claim_full = False  # the returned translator corrects its claim on the retry
    if pk["task"] == "structure_needs":
        for d in out["ur_details"]:
            if d["need_id"] == "UR01":
                d["sub_aspects"] = SUB
    if pk["task"] == "translate_qfd":
        for c in out["coverage"]:
            if c["need_id"] == "UR01":
                sup = c["supporting_requirement_ids"]
                c["aspect_coverage"] = [
                    {"aspect_id": "UR01-A", "status": "full", "supporting_requirement_ids": sup, "gap": None},
                    {"aspect_id": "UR01-B", "status": b_status, "supporting_requirement_ids": [] if b_status ==
                     "unaddressed" else sup, "gap": None if b_status == "full" else "inferred part not answered"}]
                if b_status != "full" and not claim_full:
                    c.update(status="partial", gap="inferred part not answered", disposition_proposal="add a DR")
    return out


class TestHandoffRun(TmpCase):
    _case, _config = TestV0107Run._case, TestV0107Run._config

    def _run_to_g2(self, b_status="full", claim_full=False):
        folder = self._case()
        case, run = self.mas(folder, config=self._config(), backend=ClaudeCodeTaskBackend())
        packets = []
        for _ in range(30):
            st = run.advance()
            if st["status"] != "awaiting_agent":
                break
            for t in st["pending_tasks"]:
                pk = read_json(t["packet_path"])
                packets.append(pk)
                Path(pk["output_path"]).write_text(json.dumps(
                    answer_with_aspects(folder, pk, b_status, claim_full), ensure_ascii=False), encoding="utf-8")
        return case, run, packets, st

    def test_a_ur_claimed_full_with_one_uncovered_part_is_returned(self):
        case, run, packets, st = self._run_to_g2(b_status="unaddressed", claim_full=True)
        tq = [p for p in packets if p["task"] == "translate_qfd"]
        self.assertEqual(len(tq), 2, [p["task"] for p in packets])  # returned once, then corrected
        log = (run.run_dir / "execution_log.jsonl").read_text(encoding="utf-8")
        self.assertIn("COVERAGE_ASPECT_INCONSISTENT", log)
        req = run.requests()[0]
        self.assertEqual(req["gate_id"], "G2")
        self.assertIn("UR01", {i["subject"] for i in req["issues"] if i["code"] == "COVERAGE_GAP"})

    def test_sub_aspects_travel_from_stage1_to_stage2_and_g2_judges_each(self):
        case, run, packets, st = self._run_to_g2(b_status="unaddressed")
        g1 = run.ctx.memory.get("human", case.case_id, "gate/G1/report", 1)
        self.assertNotIn("UR_SUBASPECT_INVALID", {i["code"] for i in g1["issues"]})
        # handoff: the translator receives UR01 with its parts, other URs exactly as before
        pk = next(p for p in packets if p["task"] == "translate_qfd")
        got = {n["need_id"]: n for n in pk["inputs"]["approved_needs"]}
        self.assertEqual(got["UR01"]["sub_aspects"], SUB)
        self.assertNotIn("sub_aspects", got["UR02"])
        self.assertEqual(approved_needs(run.ctx.memory.view("human"))[0]["sub_aspects"], SUB)
        # G2: the UR is partial because one part has no DR; the gap names each part
        self.assertEqual(st["status"], "awaiting_human")
        req = run.requests()[0]
        self.assertEqual(req["gate_id"], "G2")
        gap = [i for i in req["issues"] if i["code"] == "COVERAGE_GAP" and i["subject"] == "UR01"]
        self.assertEqual(len(gap), 1)
        self.assertIn("UR01-B [inferred] unaddressed", gap[0]["message"])
        self.assertNotIn("COVERAGE_ASPECT_INCONSISTENT", {i["code"] for i in req["issues"]})


if __name__ == "__main__":
    unittest.main()
