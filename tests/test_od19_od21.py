"""Engine 0.4.3: researcher rules RD-OD19, RD-OD19a and RD-OD21 (approved 2026-11-09).

OD-19: a UR is never 'explicitly not evaluated' at G2–G4; it is removed only through a
targeted return to G1 (exclude decisions only, the need structurer's revise_needs,
the fidelity check, the G1 recheck). G1 is never regenerated.
OD-19a: Stage 2 then gets one revise packet that drops only the removed URs'
relation columns (no translate_qfd); a deterministic check confirms nothing else
changed; a DR left without a linked UR is kept and escalated to a person.
OD-21: a formal_evaluation config must be frozen and carry every approval; such a
run refuses weight and method-decision input.
Synthetic pilot cases in temporary directories only; no LLM runs."""
import copy
import json
from pathlib import Path

from smpf_mas import evidence as ev
from smpf_mas import g2_targeted
from smpf_mas.agents.backends import ClaudeCodeTaskBackend, FileBackend
from smpf_mas.baseline import run_single_llm
from smpf_mas.cases import load_case
from smpf_mas.reviewer import review_until_blocked
from smpf_mas.util import ROOT, read_json
from smpf_mas.views import approved_needs, current_approval
from smpf_mas.workflow import DecisionError, MASRun, validate_config

from tests.helpers import SYN, SYN_CONFIG, TmpCase, decide, log_events, open_codes, test_decision, submit_output
from tests.test_g1_adjudication import apply_decisions
from tests.test_g2_targeted import apply_revision
from tests.test_phase3_claude_code import fixture_answer

RETURN = {"revision_scope": "targeted"}


def remove(*need_ids, action="exclude"):
    return {"g1_adjudication": {"needs": [{"need_id": n, "action": action,
                                           "rationale": "synthetic test: remove this UR at G1"} for n in need_ids]}}


def no_k_ur03_dr03_only_ur03(files):
    """UR03 has no recorded k_i; DR03 is linked to UR03 only."""
    files["structured_needs.json"][2]["importance"] = None
    for r in files["qfd_requirements.json"]:
        if r["requirement_id"] == "DR03":
            r["relations"][1].update(strength=0, direction="none")
            r["linked_need_ids"] = ["UR03"]


def apply_drop(packet: dict) -> dict:
    """A faithful QFD translator for drop_need_columns: removes the listed URs' rows
    and links; drops droppable evidence only where other evidence remains."""
    prev = copy.deepcopy(packet["inputs"]["previous_output"])
    gone = set(packet["inputs"]["human_revision"]["drop_need_columns"])
    may = set(packet["inputs"]["droppable_evidence_ids"])
    for r in prev["requirements"]:
        r["relations"] = [x for x in r["relations"] if x["need_id"] not in gone]
        r["linked_need_ids"] = [x for x in r["linked_need_ids"] if x not in gone]
        keep = [e for e in r["evidence_ids"] if e not in may]
        if keep:
            r["evidence_ids"] = keep
    return {"case_id": packet["case_id"], "requirements": prev["requirements"], "roof": prev["roof"],
            "mandatory_review_tags": prev["mandatory_review_tags"], "conflicts": prev["conflicts"],
            "uncertainties": [], "status": "proposed",
            "revision_log": [{"subject": n, "applied": True, "note": "column dropped"} for n in sorted(gone)]}


class OD19Driver:
    """Subagent stand-in for every task of these runs."""

    def __init__(self, folder):
        self.folder, self.packets, self.tamper = folder, [], None

    def answer(self, pending):
        for t in pending:
            pk = read_json(t["packet_path"])
            self.packets.append(pk)
            if pk["task"] == "revise_needs":
                ans = apply_decisions(pk)
            elif pk["task"] == "revise_requirements":
                drop = pk["inputs"]["human_revision"].get("drop_need_columns")
                ans = apply_drop(pk) if drop else apply_revision(pk)
                if self.tamper:
                    self.tamper(ans)
                    self.tamper = None
            else:
                ans = fixture_answer(Path(self.folder), pk)
                if pk["task"] == "translate_qfd":  # 0.5.0 contract: an answer for every UR without a user rating
                    ans["importance_proposals"] = [
                        {"need_id": n, "candidate_score": None, "evidence_ids": [], "rationale": "",
                         "score_source": "ai_estimate", "status": "abstain",
                         "uncertainty_note": "synthetic stand-in: no importance judgement", "rubric_anchor": None}
                        for n in pk["inputs"]["importance_needed_for"]]
            submit_output(pk, json.dumps(ans, ensure_ascii=False), encoding="utf-8")

    def tasks(self, name):
        return [p for p in self.packets if p["task"] == name]


class Base(TmpCase):
    def settle(self, run, drv, case, stop):
        """Answer agent packets; let the synthetic reviewer handle requests until stop(request)."""
        for _ in range(60):
            st = run.advance()
            if st["status"] == "awaiting_agent":
                drv.answer(st["pending_tasks"])
                continue
            if st["status"] == "awaiting_human":
                req = run.requests()[0]
                if stop(req):
                    return st
                n = len(run.ctx.memory.get("human", case.case_id, "human/decisions") or [])
                review_until_blocked(run, case, max_rounds=1)
                if len(run.ctx.memory.get("human", case.case_id, "human/decisions") or []) == n:
                    return st
                continue
            return st
        raise AssertionError("did not settle")

    def to_g2_without_k(self, config=None):
        folder = self.variant(SYN[0], "nok_ur03", no_k_ur03_dr03_only_ur03)
        case, run = self.mas(folder, config=config or {}, backend=ClaudeCodeTaskBackend())
        drv = OD19Driver(folder)
        st = self.settle(run, drv, case, stop=lambda r: r["gate_id"] == "G2")
        self.assertEqual((st["phase"], st["status"]), ("G2", "awaiting_human"))
        self.assertEqual({(i["code"], i["subject"]) for i in run.requests()[0]["issues"]},
                         {("IMPORTANCE_AI_ABSTAIN", "UR03")})
        return case, run, drv


class TestOD19Refusal(Base):
    def test_ur_not_evaluated_refused_at_g2(self):
        case, run, drv = self.to_g2_without_k()
        n = len(run.ctx.memory.get("human", case.case_id, "human/decisions") or [])
        with self.assertRaises(DecisionError) as cm:
            decide(run, "explicitly_not_evaluate", subjects=["UR03"])
        self.assertIn("RD-OD19", str(cm.exception))
        self.assertIn("stage1", str(cm.exception))
        self.assertEqual(len(run.ctx.memory.get("human", case.case_id, "human/decisions") or []), n)
        self.assertEqual(run.ctx.memory.get("human", case.case_id, "workflow/exclusions")["G2"], [])
        self.assertEqual(run.state()["phase"], "G2")

    def test_ur_not_evaluated_refused_at_g3_and_g4(self):
        case, run = self.mas(SYN[0])
        review_until_blocked(run, case, max_rounds=1)  # G1 only
        run.advance()
        self.assertEqual(run.requests()[0]["gate_id"], "G3")
        with self.assertRaises(DecisionError) as cm:
            decide(run, "explicitly_not_evaluate", subjects=["UR01"])
        self.assertIn("RD-OD19", str(cm.exception))
        review_until_blocked(run, case)
        req = run.requests()[0]
        self.assertEqual((req["gate_id"], req["kind"]), ("G4", "method_selection"))
        with self.assertRaises(DecisionError) as cm:  # checked before the allowed-decision list
            decide(run, "explicitly_not_evaluate", subjects=["UR01"])
        self.assertIn("RD-OD19", str(cm.exception))
        with self.assertRaises(DecisionError):  # the targeted return needs a gate_issues request
            decide(run, "request_revision", target_stage="stage1", payload=RETURN)
        self.assertEqual(run.state()["phase"], "G4")


class TestTargetedReturnToG1(Base):
    def test_return_opens_g1_removal_without_rerun_and_refuses_other_actions(self):
        case, run, drv = self.to_g2_without_k()
        v = run.ctx.memory.view("human")
        g1 = v.get_entry("approved/G1")
        base2 = v.latest_version("stage2/requirements")
        n_packets = len(drv.packets)
        with self.assertRaises(DecisionError):  # the payload says only that the return is targeted
            decide(run, "request_revision", target_stage="stage1", payload=dict(RETURN, notes=["x"]))
        decide(run, "request_revision", target_stage="stage1", payload=RETURN, rationale="remove UR03 at G1")
        st = run.state()
        self.assertEqual((st["phase"], st["status"]), ("G1", "awaiting_human"))
        req = run.requests()[0]
        self.assertEqual((req["gate_id"], req["kind"], req["scope"], req["returned_from"]),
                         ("G1", "adjudication", "ur_removal", "G2"))
        self.assertEqual(req["issues"], [])
        self.assertEqual(req["base_ref"], g1["payload"]["needs_ref"])
        self.assertEqual(req["stage2_base_ref"], {"key": "stage2/requirements", "version": base2})
        self.assertEqual(sorted(req["allowed_decisions"]), ["pause", "provide_input"])
        self.assertEqual(len(drv.packets), n_packets)  # nothing regenerated
        self.assertIsNone(current_approval(v, "G1"))  # superseded by a marker ...
        self.assertEqual(v.get("approved/G1", g1["version"]), g1["payload"])  # ... never overwritten
        self.assertIsNone(current_approval(v, "G2"))
        self.assertTrue(log_events(run, "adjudication_requested"))
        for bad in (remove("UR03", action="revise"), remove("UR03", action="split"), remove("UR03", action="keep"),
                    remove("UR99"), {"g1_adjudication": {"needs": []}},
                    {"g1_adjudication": dict(remove("UR03")["g1_adjudication"], conflicts=[])},
                    dict(remove("UR03"), partial=True)):
            with self.assertRaises(DecisionError):
                decide(run, "provide_input", payload=bad)
        with self.assertRaises(DecisionError) as cm:
            decide(run, "provide_input", payload=remove("UR03", action="split"))
        self.assertIn("RD-OD19a", str(cm.exception))
        self.assertIsNone(v.get("human/G1/adjudication"))
        self.assertEqual(run.requests()[0]["request_id"], req["request_id"])

    def test_removal_rechecks_g1_and_carries_stage2_over(self):
        case, run, drv = self.to_g2_without_k()
        v = run.ctx.memory.view("human")
        base2_version = v.latest_version("stage2/requirements")
        old = {r["requirement_id"]: r for r in copy.deepcopy(v.get("stage2/requirements"))["requirements"]}
        before = {t: len(drv.tasks(t)) for t in ("context_analysis", "structure_needs", "translate_qfd")}
        g1_attempts = run.state()["gate_attempts"]["G1"]
        decide(run, "request_revision", target_stage="stage1", payload=RETURN, rationale="remove UR03 at G1")
        decide(run, "provide_input", payload=remove("UR03"))
        st = self.settle(run, drv, case, stop=lambda r: r["gate_id"] == "G2")
        # Stage 1: only the need structurer's targeted revision, then the G1 recheck
        for t, n in before.items():
            self.assertEqual(len(drv.tasks(t)), n, t)
        self.assertEqual(len(drv.tasks("revise_needs")), 1)
        self.assertEqual(drv.tasks("revise_needs")[0]["inputs"]["human_adjudication"]["needs"][0]["action"], "exclude")
        self.assertGreater(run.state()["gate_attempts"]["G1"], g1_attempts)
        ap = current_approval(v, "G1")
        self.assertEqual((ap["approved_need_ids"], ap["excluded_need_ids"]), (["UR01", "UR02"], ["UR03"]))
        # Stage 2: one revise packet that drops the UR03 column; translate_qfd never ran again
        pk = drv.tasks("revise_requirements")[-1]
        self.assertEqual(len(drv.tasks("revise_requirements")), 1)
        self.assertEqual(pk["subagent"], "smpf-qfd-translator")
        self.assertEqual(pk["inputs"]["human_revision"]["drop_need_columns"], ["UR03"])
        self.assertEqual(pk["inputs"]["droppable_evidence_ids"], ["E003"])
        new = v.get("stage2/requirements")
        tr = new["targeted_revision"]
        self.assertEqual((tr["source"], tr["removed_need_ids"], tr["base_ref"]["version"]),
                         ("ur_removal", ["UR03"], base2_version))
        self.assertEqual(tr["revision_ref"]["key"], "human/G1/adjudication")
        by = {r["requirement_id"]: r for r in new["requirements"]}
        self.assertEqual(set(by), set(old))  # no DR deleted
        for rid, r in by.items():
            self.assertEqual(r["relations"], [x for x in old[rid]["relations"] if x["need_id"] != "UR03"])
            self.assertEqual(r["requirement_text"], old[rid]["requirement_text"])
        self.assertEqual(by["DR03"]["linked_need_ids"], [])
        # G2: k_i no longer missing; only the unlinked DR, for a person to decide
        self.assertEqual((st["phase"], st["status"]), ("G2", "awaiting_human"))
        issues = run.requests()[0]["issues"]
        self.assertEqual({(i["code"], i["subject"], i["severity"]) for i in issues},
                         {("REQUIREMENT_UNLINKED_AFTER_UR_REMOVAL", "DR03", "escalate")})
        self.assertNotIn("SCHEMA_INVALID", {i["code"] for i in v.get("gate/G2/report")["issues"]})
        self.assertEqual(v.get("stage2/qfd_calc")["need_ids"], ["UR01", "UR02"])
        self.assertEqual(v.get("stage2/qfd_calc")["h"], {"DR01": 39, "DR02": 41, "DR03": 0})
        decide(run, "accept", rationale="keep DR03 (synthetic test)")
        st = run.advance()
        self.assertNotIn(st["phase"], ("stage2", "G2"))
        self.assertIn("DR03", current_approval(v, "G2")["active_requirement_ids"])
        self.assertNotIn("targeted_revision", run.state())
        self.assertTrue(run.ctx.log.verify()[0])

    def test_unlinked_dr_may_be_excluded_by_the_person(self):
        case, run, drv = self.to_g2_without_k()
        decide(run, "request_revision", target_stage="stage1", payload=RETURN)
        decide(run, "provide_input", payload=remove("UR03"))
        self.settle(run, drv, case, stop=lambda r: r["gate_id"] == "G2")
        decide(run, "explicitly_not_evaluate", subjects=["DR03"])
        st = run.advance()
        self.assertNotIn(st["phase"], ("stage2", "G2"))
        v = run.ctx.memory.view("human")
        self.assertEqual(current_approval(v, "G2")["active_requirement_ids"], ["DR01", "DR02"])
        self.assertIn("DR03", {r["requirement_id"] for r in v.get("stage2/requirements")["requirements"]})

    def test_semantic_qc_rechecks_g1_and_sees_the_dropped_columns(self):
        case, run, drv = self.to_g2_without_k(config={"semantic_qc": True})
        n_qc = len(drv.tasks("semantic_qc"))
        decide(run, "request_revision", target_stage="stage1", payload=RETURN)
        decide(run, "provide_input", payload=remove("UR03"))
        self.settle(run, drv, case, stop=lambda r: r["gate_id"] == "G2")
        qc = {p["inputs"]["gate_id"]: p for p in drv.tasks("semantic_qc")[n_qc:]}
        self.assertEqual(sorted(qc), ["G1", "G2"])
        self.assertEqual(qc["G1"]["inputs"]["human_adjudication"]["needs"][0]["action"], "exclude")
        ha = qc["G2"]["inputs"]["human_adjudication"]
        self.assertEqual((ha["drop_need_columns"], ha["relations"], ha["earlier_decisions"]), (["UR03"], [], []))
        self.assertNotIn("targeted_revision", qc["G2"]["inputs"]["stage_output"])
        self.assertEqual(ev.pii_flags(json.dumps(qc["G2"]["inputs"], ensure_ascii=False)), [])
        self.assertEqual(open_codes(run), {"REQUIREMENT_UNLINKED_AFTER_UR_REMOVAL"})

    def test_any_other_change_is_returned_to_the_translator(self):
        case, run, drv = self.to_g2_without_k()
        decide(run, "request_revision", target_stage="stage1", payload=RETURN)
        decide(run, "provide_input", payload=remove("UR03"))
        drv.tamper = lambda ans: ans["requirements"][0]["relations"][0].update(strength=9)  # DR01|UR01 7 -> 9
        self.settle(run, drv, case, stop=lambda r: r["gate_id"] == "G2")
        ret = [e for e in log_events(run, "return_to_domain_agent") if e["gate_id"] == "G2"]
        self.assertTrue(any("UNADJUDICATED_RELATION_CHANGED" in n for n in ret[-1]["details"]["notes"]))
        self.assertEqual(len(drv.tasks("revise_requirements")), 2)
        self.assertEqual(len(drv.tasks("translate_qfd")), 1)
        self.assertEqual(open_codes(run), {"REQUIREMENT_UNLINKED_AFTER_UR_REMOVAL"})

    def test_return_from_g3_carries_stage2_and_reruns_stage3(self):
        case, run = self.mas(SYN[0], config=read_json(SYN_CONFIG), backend=ClaudeCodeTaskBackend())
        drv = OD19Driver(SYN[0])
        v = run.ctx.memory.view("human")
        st = self.settle(run, drv, case, stop=lambda r: r["gate_id"] == "G3")
        self.assertEqual((st["phase"], st["status"]), ("G3", "awaiting_human"))
        base2 = current_approval(v, "G2")["requirements_ref"]
        n_soc = len(drv.tasks("evaluate_soc"))
        decide(run, "request_revision", target_stage="stage1", payload=RETURN)
        req = run.requests()[0]
        self.assertEqual((req["returned_from"], req["stage2_base_ref"]), ("G3", base2))
        for g in ("G1", "G2", "G3"):
            self.assertIsNone(current_approval(v, g), g)
        decide(run, "provide_input", payload=remove("UR03"))
        st = self.settle(run, drv, case, stop=lambda r: r["gate_id"] == "G3")
        self.assertEqual(st["phase"], "G3")
        self.assertEqual([n["need_id"] for n in approved_needs(v)], ["UR01", "UR02"])
        self.assertEqual(len(drv.tasks("translate_qfd")), 1)
        self.assertEqual(len(drv.tasks("revise_requirements")), 1)
        self.assertEqual(len(drv.tasks("evaluate_soc")), n_soc + 1)  # Stage 3 onward: existing behaviour

    def test_return_from_g4_gate_issues(self):
        case = load_case(SYN[0])
        cfg = dict(read_json(SYN_CONFIG), method_decision=test_decision(case))
        case, run = self.mas(SYN[0], config=cfg)
        for _ in range(10):
            run.advance()
            if run.requests()[0]["gate_id"] == "G4":
                break
            review_until_blocked(run, case, max_rounds=1)
        req = run.requests()[0]
        self.assertEqual((req["gate_id"], req["kind"]), ("G4", "gate_issues"))
        v = run.ctx.memory.view("human")
        base2 = current_approval(v, "G2")["requirements_ref"]
        decide(run, "request_revision", target_stage="stage1", payload=RETURN)
        req = run.requests()[0]
        self.assertEqual((req["scope"], req["returned_from"], req["stage2_base_ref"]), ("ur_removal", "G4", base2))
        for g in ("G1", "G2", "G3", "G4"):
            self.assertIsNone(current_approval(v, g), g)


class TestColumnDropFidelity(TmpCase):
    NEEDS = [{"need_id": "UR01", "evidence_ids": ["E1"]}, {"need_id": "UR02", "evidence_ids": ["E2"]},
             {"need_id": "UR03", "evidence_ids": ["E2", "E3"]}]
    BASE = {"requirements": [
        {"requirement_id": "DR01", "case_id": "X", "requirement_text": "a", "status": "proposed",
         "linked_need_ids": ["UR01", "UR03"], "evidence_ids": ["E1", "E3"],
         "relations": [{"need_id": "UR01", "strength": 9, "direction": "positive"},
                       {"need_id": "UR02", "strength": 0, "direction": "none"},
                       {"need_id": "UR03", "strength": 3, "direction": "positive"}]},
        {"requirement_id": "DR02", "case_id": "X", "requirement_text": "b", "status": "proposed",
         "linked_need_ids": ["UR03"], "evidence_ids": ["E2", "E3"],
         "relations": [{"need_id": "UR01", "strength": 0, "direction": "none"},
                       {"need_id": "UR02", "strength": None, "direction": "undetermined"},
                       {"need_id": "UR03", "strength": 9, "direction": "positive"}]}],
        "roof": [{"requirement_a": "DR01", "requirement_b": "DR02", "correlation": "weak_positive",
                  "rationale": "r", "evidence_ids": ["E3"], "status": "proposed"}],
        "mandatory_review_tags": [{"requirement_id": "DR02", "category": "privacy"}],
        "conflicts": ["[other] DR01+DR02 | E1,E3 | tension"]}

    def droppable(self):
        return g2_targeted.droppable_evidence(self.NEEDS, {"UR03"}, ["UR01", "UR02"])

    def good(self):
        g = copy.deepcopy(self.BASE)
        d1, d2 = g["requirements"]
        d1["relations"], d1["linked_need_ids"], d1["evidence_ids"] = d1["relations"][:2], ["UR01"], ["E1"]
        d2["relations"], d2["linked_need_ids"] = d2["relations"][:2], []  # unlinked, kept; E3 kept (optional)
        return g

    def codes(self, g):
        return {c for c, _, _ in g2_targeted.check_column_drop(self.BASE, g, {"UR03"}, self.droppable())}

    def test_droppable_evidence_excludes_remaining_urs(self):
        self.assertEqual(self.droppable(), {"E3"})  # E2 is still UR02's evidence

    def test_exact_drop_passes(self):
        self.assertEqual(self.codes(self.good()), set())

    def test_every_other_change_is_caught(self):
        cases = {
            "ADJUDICATION_NOT_APPLIED": [
                lambda g: g["requirements"][0]["relations"].append(copy.deepcopy(self.BASE["requirements"][0]["relations"][2])),
                lambda g: g["requirements"][0].update(linked_need_ids=["UR01", "UR03"])],
            "UNADJUDICATED_RELATION_CHANGED": [
                lambda g: g["requirements"][1]["relations"][1].update(strength=0, direction="none")],
            "UNADJUDICATED_DR_CHANGED": [
                lambda g: g["requirements"][0].update(requirement_text="a2"),
                lambda g: g["requirements"][1].update(status="needs_review"),
                lambda g: g["requirements"][1].update(evidence_ids=["E3"]),  # E2 is not droppable
                lambda g: g["requirements"][0].update(evidence_ids=["E1", "E2"])],  # gained evidence
            "UNADJUDICATED_DR_REMOVED": [lambda g: g["requirements"].pop(1)],
            "UNADJUDICATED_DR_ADDED": [lambda g: g["requirements"].append(dict(g["requirements"][1], requirement_id="DR03"))],
            "ROOF_CHANGED": [lambda g: g["roof"][0].update(evidence_ids=[])],
            "MANDATORY_TAGS_CHANGED": [lambda g: g.update(mandatory_review_tags=[])],
            "CONFLICT_DROPPED": [lambda g: g.update(conflicts=[])],
            "CONFLICT_ADDED": [lambda g: g["conflicts"].append("[other] DR02 | E2 | DR02 has no linked UR")],
        }
        for code, edits in cases.items():
            for edit in edits:
                g = self.good()
                edit(g)
                self.assertIn(code, self.codes(g), code)


class TestOD21FormalFreeze(TmpCase):
    @staticmethod
    def formal(case, **over):
        """Unit-test fixture on a synthetic case (not a research approval): every
        approval present, frozen, marked formal."""
        def rec(name, w):
            return {"weights": w, "decision_id": f"TEST-FORMAL-{name}", "approved_by_role": "automated_test",
                    "approved_by": "unit-test", "approved_at": "test", "provenance": "preregistered",
                    "note": "unit-test fixture; not a research approval"}
        cfg = {"config_id": "TEST-FORMAL", "frozen": True, "formal_evaluation": True, "synthetic_test_only": False,
               "soc_human_approval_policy": "all_candidates", "max_domain_retries": 2,
               "soc_weights_approval": rec("SOC", case.proposed_weights["soc_weights"]),
               "integration_weights_approval": rec("AB", case.proposed_weights["integration_weights"]),
               # engine 0.11.1 (RD-RANKING-STAGE-20261122): a formal config approves the primary multiplicative M
               # engine 0.25.1: a formal config refuses a synthetic_test_reviewer / synthetic_test_only decision, so the
               # fixture uses the same unit-test role as the weight records above
               "method_decision": test_decision(case, "multiplicative_step12", preregistered=True,
                                                approved_by_role="automated_test", approved_by="unit-test",
                                                synthetic_test_only=False)}
        cfg.update(over)
        return cfg

    def test_incomplete_formal_config_is_refused_before_anything_is_created(self):
        case = load_case(SYN[0])
        full = self.formal(case)
        bad_weights = dict(full["soc_weights_approval"],
                           weights={"comprehensibility": 0.5, "manageability": 0.5, "meaningfulness": 0.5})
        variants = [{"frozen": False}, {"synthetic_test_only": True}, {"soc_weights_approval": None},
                    {"integration_weights_approval": None}, {"method_decision": None},
                    {"soc_weights_approval": bad_weights},
                    {"method_decision": {k: v for k, v in full["method_decision"].items() if k != "design_goal"}},
                    # engine 0.25.1 (RD-R3-SIMSHEET2-20261201): synthetic or simulated approvals are not research approvals
                    {"method_decision": test_decision(case, "multiplicative_step12", preregistered=True)},
                    {"soc_weights_approval": dict(full["soc_weights_approval"], approved_by_role="simulated_researcher")},
                    {"integration_weights_approval": dict(full["integration_weights_approval"],
                                                          provenance="synthetic_test_reviewer")}]
        missing_flag = {k: v for k, v in full.items() if k != "synthetic_test_only"}
        for cfg in [dict(full, **over) for over in variants] + [missing_flag]:
            with self.subTest(cfg={k: cfg.get(k) for k in ("frozen", "synthetic_test_only")}):
                with self.assertRaises(ValueError) as cm:
                    validate_config(cfg)
                self.assertIn("RD-OD21", str(cm.exception))
                with self.assertRaises(ValueError):
                    MASRun.create(case, "B1", FileBackend(case.fixture_dir, "synthetic_fixture"), cfg, self.runs)
                with self.assertRaises(ValueError):
                    run_single_llm(case, FileBackend(case.fixture_dir, "synthetic_fixture"), cfg, self.runs)
        self.assertFalse(self.runs.exists() and any(self.runs.iterdir()))

    def test_complete_formal_config_is_accepted(self):
        case = load_case(SYN[0])
        cfg = validate_config(self.formal(case))
        self.assertTrue(cfg["formal_evaluation"])
        run = MASRun.create(case, "B1", FileBackend(case.fixture_dir, "synthetic_fixture"), self.formal(case),
                            self.runs)
        self.assertTrue(read_json(run.run_dir / "run.json")["config"]["formal_evaluation"])
        self.assertIsNotNone(run.ctx.memory.get("human", case.case_id, "human/method_decision"))
        self.assertFalse(validate_config(read_json(ROOT / "configs" / "experiment_config.TEMPLATE.json"))
                         ["formal_evaluation"])
        self.assertNotIn("formal_evaluation", validate_config({}))  # non-formal configs keep their exact shape

    def test_formal_run_refuses_weight_and_method_input(self):
        def edit(f):
            f["structured_needs.json"][2]["importance"] = None
        folder = self.variant(SYN[0], "formal_nok", edit)
        case = load_case(folder)
        run = MASRun.create(case, "B1", FileBackend(case.fixture_dir, "synthetic_fixture"), self.formal(case),
                            self.runs)
        # engine 0.25.2 (RD-R3-SIMSHEET2-20261201 P4-2): a declared FORMAL run refuses synthetic_test_reviewer /
        # synthetic_script decisions even on a synthetic case, so the gates are moved by a unit-test person role
        person = {"reviewer_id": "unit-test-person", "reviewer_role": "automated_test", "channel": "test"}
        st = run.advance()
        while st["status"] == "awaiting_human":
            req = run.requests()[0]
            waivable = [i["issue_id"] for i in req["issues"] if i["waivable"]]
            if not waivable or "accept" not in req["allowed_decisions"]:
                break
            run.submit_decision(dict(person, request_id=req["request_id"], decision="accept", issue_ids=waivable,
                                     rationale="unit-test acceptance (synthetic case)"))
            st = run.advance()
        self.assertEqual(open_codes(run), {"IMPORTANCE_MISSING"})
        cfg = self.formal(case)
        k = {"importance_records": [{"need_id": "UR03", "score": 3, "source_or_protocol": "synthetic test entry"}]}
        with self.assertRaisesRegex(DecisionError, "declared FORMAL run refuses synthetic_test_reviewer"):
            decide(run, "provide_input", payload=k)
        for payload in ({"soc_weights_approval": cfg["soc_weights_approval"]},
                        {"integration_weights_approval": cfg["integration_weights_approval"]},
                        {"method_decision": cfg["method_decision"]},
                        dict(k, soc_weights_approval=cfg["soc_weights_approval"])):
            with self.assertRaises(DecisionError) as cm:
                decide(run, "provide_input", payload=payload, **person)
            self.assertIn("RD-OD21", str(cm.exception))
        self.assertEqual(run.ctx.memory.latest_version("human", "human/weights/soc"), 1)  # the frozen record only
        decide(run, "provide_input", payload=k, **person)  # k_i is still a human input
        st = run.advance()
        self.assertNotEqual(st["phase"], "G2")
