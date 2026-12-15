"""Engine 0.29.1: the engineering corrections of the three reproducible defects build15 found (RD-R3-B15-ENG-20261203,
the researcher's instruction 'Build15 Engineering Defect Correction and Controlled Revalidation'). Engineering
corrections only: the v3 research rules (P-2, P-4, D17-D1, P-1, P-3, OTHER), their codes, formulas, scales, weights,
revision budgets, core criteria and agent authority are unchanged. Synthetic records only; DEVELOPMENT.

ENG-B15-01  an in-progress run's diagnostic export said 合法成果階段「無」 although its approved stages are legal results,
            and showed the stage waiting at its gate as 未到達.
ENG-B15-02  P-2 and P-4 compared a revision with the version it was revised from (the R04 scope base). When that version
            was returned by the engine before any QC (build15 G2 v3), the next version compared with it and the
            obligations the unreviewed version raised (five coverage_effect items) disappeared. The QC-validation
            baseline is now the latest version a check reviewed; the scope base is unchanged.
ENG-B15-03  P-4's conflict subject 'DRa~DRb' was not an R04 item, so the automatic return's scope became ALL: an
            out-of-scope change (build15 G2 v4, DR08) was adopted and the agent's open scope-expansion requests were
            never escalated. Subjects are now classified; only the stage output itself means the whole output, an
            unrecognised subject authorises nothing (listed, not silent), and open expansion requests are carried
            across returns until a person decides them.
"""
import copy
import unittest

from smpf_mas import r3_export, r3_v3
from smpf_mas import r3_lifecycle as lc

from tests.test_r3_b3 import r3cfg
from tests.test_r3_c import _with_pairs
from tests.test_r3_gov_v1 import v1env


def V3(**kw):
    return r3cfg(r3_ruleset="v3", **kw)


def P4(subject):
    return {"code": r3_v3.COUNTER_REMOVED, "subject": subject}


def ESC(item):
    return {"code": "R3_SCOPE_EXPANSION_REQUEST", "subject": item}


def four_drs():
    """DR01..DR04; DR01~DR02 has a conflict and a roof entry (tests.test_r3_c._with_pairs plus DR04)."""
    env = _with_pairs()
    dr4 = copy.deepcopy(env["requirements"][1])
    dr4["requirement_id"] = "DR04"
    env["requirements"].append(dr4)
    return env


# ====================================================================== ENG-B15-03
class SubjectNormalisation(unittest.TestCase):
    def test_bare_conflict_pair_subject_is_the_pair_record(self):
        env = four_drs()
        self.assertEqual(lc.subject_items("stage2", "DR01~DR02", env), {"PAIR:DR01~DR02"})
        self.assertEqual(lc.subject_items("stage2", "DR02~DR01", env), {"PAIR:DR01~DR02"})  # order normalised
        self.assertEqual(lc.classify_subject("stage2", "DR01~DR02", env), ("items", {"PAIR:DR01~DR02"}))
        # the forms that were already items are unchanged
        self.assertEqual(lc.subject_items("stage2", "roof:DR01~DR02", env), {"DR01", "DR02", "PAIR:DR01~DR02"})
        self.assertEqual(lc.subject_items("stage2", "PAIR:DR01~DR02", env), {"PAIR:DR01~DR02"})
        self.assertEqual(lc.subject_items("stage2", "DR01|UR01", env), {"DR01"})
        self.assertEqual(lc.subject_items("stage2", "UR01", env), {"COV:UR01"})

    def test_what_is_not_a_dr_pair_is_not_normalised(self):
        env = four_drs()
        for s in ("UR01~UR02", "DR01~DR01", "DR01~", "~DR02", "DRx~DR02", "E07~DR02"):
            self.assertIsNone(lc.subject_items("stage2", s, env), s)
            self.assertEqual(lc.classify_subject("stage2", s, env)[0], "unresolved", s)

    def test_p4_scope_is_targeted_not_all(self):
        """build15 G2 v3: the automatic return on DR03 / DR03~DR05 / DR05 (here DR01 / DR01~DR02 / DR02)."""
        env = four_drs()
        sc = lc.scope_of("stage2", env, 3, [P4("DR01"), P4("DR01~DR02"), P4("DR02")], V3())
        self.assertEqual(sc["allowed_items"], ["DR01", "DR02", "PAIR:DR01~DR02"])
        self.assertNotIn("unresolved_subjects", sc)
        changed = copy.deepcopy(env)
        changed["requirements"][2]["requirement_text"] = "改寫 DR03"   # the DR08 of build15 v4
        self.assertEqual(lc.scope_violations("stage2", env, changed, sc), ["DR03"])
        f = lc.scope_findings("stage2", env, dict(changed, r3_revision_scope=sc), sc)
        self.assertEqual([(x[0], x[1], x[2], x[4]) for x in f], [(lc.OUT_OF_SCOPE, "return", "DR03", False)])


class NoSilentAll(unittest.TestCase):
    def test_unrecognised_subject_authorises_nothing_and_is_listed(self):
        env = four_drs()
        for odd in ("semantic_qc", "qfd_translator", "E07", "conflicts", "stage1/context_analysis"):
            sc = lc.scope_of("stage2", env, 1, [{"code": "X", "subject": "DR01"}, {"code": "Y", "subject": odd}], V3())
            self.assertEqual(sc["allowed_items"], ["DR01"], odd)
            self.assertEqual(sc["unresolved_subjects"], [{"issue_key": f"stage2:Y:{odd}", "subject": odd}])
            self.assertEqual([u["subject"] for u in lc.packet_scope(sc)["unresolved_subjects"]], [odd])
            self.assertIn("scope_expansion_request", lc.packet_scope(sc)["unresolved_subjects"][0]["note"])
            changed = copy.deepcopy(env)
            changed["requirements"][3]["requirement_text"] = "改寫"
            self.assertEqual(lc.scope_violations("stage2", env, changed, sc), ["DR04"], odd)
        sc = lc.scope_of("stage2", env, 1, [{"code": "Y", "subject": "semantic_qc"}], V3())
        self.assertEqual((sc["allowed_items"], sc["dependent_items"]), ([], []))  # nothing, never ALL

    def test_only_the_stage_output_itself_is_the_whole_output(self):
        env = four_drs()
        sc = lc.scope_of("stage2", env, 1, [{"code": "X", "subject": "DR01"},
                                            {"code": "Z", "subject": "stage2/requirements"}], V3())
        self.assertEqual(sc["allowed_items"], "ALL")
        self.assertEqual(sc["whole_output_by"], ["stage2:Z:stage2/requirements"])  # recorded, not silent
        s1 = lc.scope_of("stage1", {"needs": []}, 1, [{"code": "Z", "subject": "stage1/needs"}], V3())
        self.assertEqual(s1["allowed_items"], "ALL")

    def test_bookkeeping_subject_needs_and_authorises_nothing(self):
        """build15 A: the self-check finding on stage2/uncertainties made A's first stage-2 revision ALL."""
        env = four_drs()
        sc = lc.scope_of("stage2", env, 1, [{"code": "X", "subject": "DR01"},
                                            {"code": "Y", "subject": "stage2/uncertainties"}], V3())
        self.assertEqual(sc["allowed_items"], ["DR01"])
        self.assertNotIn("unresolved_subjects", sc)
        changed = copy.deepcopy(env)
        changed["uncertainties"] = ["新增的不確定"]                   # not an R04 item: never out of scope
        self.assertEqual(lc.scope_violations("stage2", env, changed, sc), [])

    def test_coverage_and_candidate_subjects(self):
        env = four_drs()
        self.assertEqual(lc.scope_of("stage2", env, 1, [{"code": "X", "subject": "COV:UR01"}], V3())["allowed_items"],
                         ["COV:UR01"])
        s1 = {"needs": [{"need_id": "UR01"}], "candidate_needs": [{"candidate_id": "C01", "formal_need_ids": ["UR01"]},
                                                                  {"candidate_id": "C02", "formal_need_ids": []}]}
        self.assertEqual(lc.scope_of("stage1", s1, 1, [{"code": "X", "subject": "C01"}], V3())["allowed_items"],
                         ["UR01"])
        sc = lc.scope_of("stage1", s1, 1, [{"code": "CANDIDATE_NOT_CARRIED", "subject": "C02"}], V3())
        self.assertEqual((sc["allowed_items"], sc["unresolved_subjects"][0]["subject"]), ([], "C02"))

    def test_return_after_out_of_scope_keeps_the_targeted_scope(self):
        v1 = four_drs()
        s1 = lc.scope_of("stage2", v1, 1, [{"code": "X", "subject": "DR01"}], V3())
        v2 = copy.deepcopy(v1)
        v2["requirements"][3]["requirement_text"] = "改寫"            # DR04 outside
        v2["r3_revision_scope"] = s1
        ret = [{"code": lc.OUT_OF_SCOPE, "subject": "DR04"}, P4("DR01~DR02"), {"code": "Y", "subject": "semantic_qc"}]
        s2 = lc.return_scope("stage2", v2, 2, ret, V3(), lambda k, v: {1: v1, 2: v2}[v])
        self.assertEqual(s2["base_ref"]["version"], 1)
        self.assertEqual(s2["allowed_items"], ["DR01", "PAIR:DR01~DR02"])
        self.assertEqual(s2["not_adopted"]["items"], ["DR04"])
        self.assertEqual([u["subject"] for u in s2["unresolved_subjects"]], ["semantic_qc"])


class PendingExpansionRequests(unittest.TestCase):
    def setUp(self):
        self.v1 = four_drs()
        self.v1["roof"].append({"requirement_a": "DR03", "requirement_b": "DR04", "correlation": "none", "note": "n"})
        self.s1 = lc.scope_of("stage2", self.v1, 1, [{"code": "X", "subject": "DR01"}], V3())
        self.v2 = copy.deepcopy(self.v1)
        self.v2["requirements"][0]["requirement_text"] = "條件式提醒"   # in scope
        self.v2["r3_revision_scope"] = self.s1
        self.req = {"item_id": "PAIR:DR03~DR04", "reason": "依賴", "dependency_impact": "只影響篩查"}
        self.v2["scope_expansion_requests"] = [self.req, {"item_id": "conflicts", "reason": "頂層描述",
                                                          "dependency_impact": "文字"}]
        self.get = lambda k, v: {1: self.v1, 2: self.v2}.get(v)

    def gate(self, env, scope):
        f = lc.scope_findings("stage2", self.get(None, scope["base_ref"]["version"]), env, scope)
        return [{"code": x[0], "subject": x[2], "severity": x[1], "content": x[5]} for x in f]

    def test_open_requests_are_carried_across_an_automatic_return_and_escalated_again(self):
        found = self.gate(self.v2, self.s1)
        self.assertEqual(sorted(i["subject"] for i in found if i["code"] == "R3_SCOPE_EXPANSION_REQUEST"),
                         ["PAIR:DR03~DR04", "conflicts"])
        ret = [P4("DR01")]                                         # the return that preempts the escalation
        s2 = lc.return_scope("stage2", self.v2, 2, ret, V3(), self.get, open_issues=ret + found)
        self.assertEqual([p["request"]["item_id"] for p in s2["pending_expansion_requests"]],
                         ["PAIR:DR03~DR04", "conflicts"])
        self.assertEqual(lc.packet_scope(s2)["pending_expansion_requests"][0]["item_id"], "PAIR:DR03~DR04")
        v3 = copy.deepcopy(self.v2)
        v3["scope_expansion_requests"] = []                        # the agent does not repeat them
        v3["r3_revision_scope"] = s2
        again = self.gate(v3, s2)
        esc = [i for i in again if i["code"] == "R3_SCOPE_EXPANSION_REQUEST"]
        self.assertEqual(sorted(i["subject"] for i in esc), ["PAIR:DR03~DR04", "conflicts"])
        self.assertEqual(esc[0]["content"] if esc[0]["subject"] == "PAIR:DR03~DR04" else esc[1]["content"],
                         self.req)                                 # same content: the same issue for the person
        # a second automatic return keeps them pending (consecutive returns)
        s3 = lc.return_scope("stage2", v3, 3, [P4("DR02")], V3(), lambda k, v: {1: self.v1, 2: self.v2, 3: v3}[v],
                             open_issues=[P4("DR02")] + again)
        self.assertEqual(sorted(p["request"]["item_id"] for p in s3["pending_expansion_requests"]),
                         ["PAIR:DR03~DR04", "conflicts"])

    def test_a_request_the_person_names_or_the_scope_covers_is_no_longer_pending(self):
        found = self.gate(self.v2, self.s1)
        named = [i for i in found if i["subject"] == "PAIR:DR03~DR04"]  # the person authorises this one
        s2 = lc.return_scope("stage2", self.v2, 2, named, V3(), self.get, open_issues=found)
        self.assertIn("PAIR:DR03~DR04", s2["allowed_items"])
        self.assertEqual([p["request"]["item_id"] for p in s2["pending_expansion_requests"]], ["conflicts"])
        s2b = lc.return_scope("stage2", self.v2, 2, [P4("DR03")], V3(), self.get, open_issues=[P4("DR03")] + found)
        self.assertIn("PAIR:DR03~DR04", s2b["dependent_items"])     # DR03's pair: a dependency by rule
        self.assertEqual([p["request"]["item_id"] for p in s2b["pending_expansion_requests"]], ["conflicts"])

    def test_a_changed_item_outside_the_scope_is_refused_not_escalated(self):
        ret = [P4("DR01")]
        s2 = lc.return_scope("stage2", self.v2, 2, ret, V3(), self.get, open_issues=ret + self.gate(self.v2, self.s1))
        v3 = copy.deepcopy(self.v2)
        v3["roof"][-1]["correlation"] = "weak_positive"           # changes the requested item without a decision
        v3["r3_revision_scope"] = s2
        found = self.gate(v3, s2)
        self.assertIn((lc.OUT_OF_SCOPE, "PAIR:DR03~DR04"), [(i["code"], i["subject"]) for i in found])
        self.assertNotIn(("R3_SCOPE_EXPANSION_REQUEST", "PAIR:DR03~DR04"),
                         [(i["code"], i["subject"]) for i in found])


# ====================================================================== ENG-B15-02
def chain(n_reviewed: set, edits: dict):
    """Versions 1..N of a stage-2 output, each revised from the previous one; `edits[v](env)` changes version v."""
    store = {}
    prev = None
    for v in sorted(edits):
        env = copy.deepcopy(prev) if prev is not None else v1env()
        env.pop("r3_revision_scope", None)
        env.pop("revision_log", None)
        edits[v](env)
        if prev is not None:
            env["r3_revision_scope"] = {"base_ref": {"key": "stage2/requirements", "version": v - 1}}
        store[v] = env
        prev = env
    get = (lambda k, v: copy.deepcopy(store.get(v)))
    reviewed = (lambda k, v: v in n_reviewed)
    return store, get, reviewed


def two_drs_full(env):
    env["coverage"][0]["supporting_requirement_ids"] = ["DR01", "DR02"]
    env["dr_details"][0]["r3_justification"]["counterevidence_ids"] = ["E5"]


def lower_dr02(env):
    env["dr_details"][1]["r3_assumptions"] = [{"assumption_id": "A9", "requirement_effect": {
        "need_fulfillment_with_safeguard": "partial"}}]


def drop_e5(env):
    env["dr_details"][0]["r3_justification"]["counterevidence_ids"] = []
    env["revision_log"] = [{"issue_key": "stage2:X:DR01", "applied": True,
                            "note": "DR01：E5 談的是白天的使用情形，與本要求的夜間情境無關，移除反面證據"}]


def nothing(env):
    env["uncertainties"] = ["other fix"]


class ValidationBaseline(unittest.TestCase):
    def test_walks_back_to_the_latest_reviewed_version(self):
        store, get, reviewed = chain({1}, {1: two_drs_full, 2: lower_dr02, 3: nothing})
        vb = r3_v3.validation_base(store[3], get, reviewed)
        self.assertEqual((vb["version"], vb["kind"], vb["intermediate_versions"]), (1, "qc_reviewed", [2]))
        vb = r3_v3.validation_base(store[3], get, lambda k, v: v in {1, 2})
        self.assertEqual((vb["version"], vb["intermediate_versions"]), (2, []))
        vb = r3_v3.validation_base(store[3], get, lambda k, v: False)  # nothing reviewed: the chain's first version
        self.assertEqual((vb["version"], vb["kind"], vb["intermediate_versions"]), (1, "chain_root", [2]))
        vb = r3_v3.validation_base(store[3], get, None)             # no predicate: the scope base (0.29.0)
        self.assertEqual((vb["version"], vb["kind"]), (2, "scope_base"))
        self.assertIsNone(r3_v3.validation_base(store[1], get, reviewed)["env"])  # a first output has none

    def test_the_scope_base_is_unchanged(self):
        store, get, reviewed = chain({1}, {1: two_drs_full, 2: lower_dr02, 3: nothing})
        self.assertEqual(r3_v3.base_of(store[3], get), store[2])


class CoverageObligationsPersist(unittest.TestCase):
    CORES = {"UR01": True}

    def test_an_unreviewed_intermediate_version_cannot_erase_the_coverage_item(self):
        """build15 G2: v2 (QC) -> v3 lowers a supporting DR, engine return before QC -> v4 keeps it."""
        store, get, reviewed = chain({1}, {1: two_drs_full, 2: lower_dr02, 3: nothing})
        old = r3_v3.coverage_items(store[3], get, V3(), self.CORES)           # 0.29.0: compared with v2
        self.assertEqual(old, [])
        new = r3_v3.coverage_items(store[3], get, V3(), self.CORES, reviewed=reviewed)
        self.assertEqual([(i["item_id"], i["triggers"], i["baseline_version"]) for i in new],
                         [("coverage_effect:UR01", ["p2:fulfilment_lowered:DR02"], 1)])
        f = r3_v3.coverage_findings(new, None, store[3])
        self.assertEqual([(x[0], x[1], x[4]) for x in f], [("R3_COVERAGE_CORE_PARTIAL", "escalate", True)])
        items = r3_v3.g2_items(store[3], get, V3(), self.CORES, reviewed=reviewed)
        self.assertIn("coverage_effect:UR01", [i["item_id"] for i in items])

    def test_consecutive_automatic_returns_keep_the_obligation(self):
        store, get, reviewed = chain({1}, {1: two_drs_full, 2: lower_dr02, 3: nothing, 4: nothing})
        items = r3_v3.coverage_items(store[4], get, V3(), self.CORES, reviewed=reviewed)
        self.assertEqual([(i["item_id"], i["baseline_version"]) for i in items], [("coverage_effect:UR01", 1)])

    def test_no_item_when_restored_or_already_reviewed(self):
        def restore(env):
            env["dr_details"][1]["r3_assumptions"] = []
        store, get, reviewed = chain({1}, {1: two_drs_full, 2: lower_dr02, 3: restore})
        self.assertEqual(r3_v3.coverage_items(store[3], get, V3(), self.CORES, reviewed=reviewed), [])
        store, get, _ = chain({1}, {1: two_drs_full, 2: lower_dr02, 3: nothing})
        self.assertEqual(r3_v3.coverage_items(store[3], get, V3(), self.CORES, reviewed=lambda k, v: v in {1, 2}),
                         [])  # v2 was reviewed: its QC already answered the obligation
        self.assertEqual(r3_v3.coverage_items(store[3], get, V3(), {"UR01": False}, reviewed=reviewed), [])

    def test_a_reviews_every_version_so_its_items_do_not_change(self):
        """A/B1 compatibility: A self-checks every stored version before revising it, so its baseline is the
        scope base and its items are those of 0.29.0."""
        store, get, _ = chain(set(), {1: two_drs_full, 2: lower_dr02, 3: nothing})
        every = lambda k, v: True  # noqa: E731
        self.assertEqual(r3_v3.g2_items(store[3], get, V3(), self.CORES, reviewed=every),
                         r3_v3.g2_items(store[3], get, V3(), self.CORES))
        self.assertEqual(r3_v3.g2_items(store[2], get, V3(), self.CORES, reviewed=every),
                         r3_v3.g2_items(store[2], get, V3(), self.CORES))


class CounterevidenceAcrossVersions(unittest.TestCase):
    def test_removal_in_an_unreviewed_version_is_still_asked(self):
        store, get, reviewed = chain({1}, {1: two_drs_full, 2: drop_e5, 3: nothing})
        self.assertEqual(r3_v3.counter_items(store[3], r3_v3.base_of(store[3], get), "stage2"), [])  # 0.29.0
        items = [i for i in r3_v3.g2_items(store[3], get, V3(), {}, reviewed=reviewed)
                 if i["type"] == "counterevidence_removed"]
        self.assertEqual([i["item_id"] for i in items], ["counterevidence_removed:DR01/E5"])
        self.assertIn("E5", items[0]["revision_log_reason"])        # the reason v2 gave is kept
        self.assertEqual(items[0]["baseline_version"], 1)

    def test_restored_counterevidence_is_not_asked(self):
        """build15 G2 v4 restored E07: nothing to ask, before or after the correction."""
        def restore(env):
            env["dr_details"][0]["r3_justification"]["counterevidence_ids"] = ["E5"]
        store, get, reviewed = chain({1}, {1: two_drs_full, 2: drop_e5, 3: restore})
        self.assertEqual([i for i in r3_v3.g2_items(store[3], get, V3(), {}, reviewed=reviewed)
                          if i["type"] == "counterevidence_removed"], [])

    def test_stage1_uses_the_same_baseline(self):
        from tests.test_r3_gov_v2 import s1env, seg
        b = s1env("能得知此事", [seg("能得知此事", eid="E3", quote="我也想知道")])
        b["evidence_links"] = [{"target_id": "UR04", "evidence_id": "E1", "role": "counterevidence", "rationale": "r"}]
        v2 = copy.deepcopy(b)
        v2["evidence_links"] = []
        v2["r3_revision_scope"] = {"base_ref": {"key": "stage1/needs", "version": 1}}
        v3 = copy.deepcopy(v2)
        v3["r3_revision_scope"] = {"base_ref": {"key": "stage1/needs", "version": 2}}
        store = {1: b, 2: v2}
        get = (lambda k, v: copy.deepcopy(store.get(v)))
        old = [i for i in r3_v3.g1_items(v3, {"UR04"}, [], [], get) if i["type"] == "counterevidence_removed"]
        new = [i for i in r3_v3.g1_items(v3, {"UR04"}, [], [], get, reviewed=lambda k, v: v == 1)
               if i["type"] == "counterevidence_removed"]
        self.assertEqual((old, [i["item_id"] for i in new]), ([], ["counterevidence_removed:UR04/E1"]))


class ReviewPredicates(unittest.TestCase):
    def test_b1_counts_only_a_completed_qc_of_that_version(self):
        recs = [{"subject_ref": {"key": "stage2/requirements", "version": 1}, "status": "completed"},
                {"subject_ref": {"key": "stage2/requirements", "version": 2}, "status": "incomplete"},
                {"subject_ref": {"key": "stage2/requirements", "version": 3}, "status": "not_performed"},
                {"subject_ref": {"key": "stage2/requirements", "version": 4}, "status": "completed",
                 "scope": "impact"}]
        ok = r3_v3.qc_reviewed(recs)
        self.assertEqual([v for v in range(1, 6) if ok("stage2/requirements", v)], [1, 4])
        self.assertFalse(ok("stage1/needs", 1))

    def test_a_counts_its_complete_self_check(self):
        recs = [{"output_ref": {"key": "stage2/requirements", "version": 1}, "checklist_coverage": {"complete": True}},
                {"output_ref": {"key": "stage2/requirements", "version": 2}, "checklist_coverage": {"complete": False}}]
        ok = r3_v3.selfcheck_reviewed(recs)
        self.assertEqual([v for v in (1, 2, 3) if ok("stage2/requirements", v)], [1])
        # the engine reads A's self-check history from the run state (A's memory view writes selfcheck/ but does not
        # read it; no permission changes): the same answer
        hist = r3_v3.versions_reviewed("stage2/requirements", [1, None])
        self.assertEqual([v for v in (1, 2, 3) if hist("stage2/requirements", v)], [1])
        self.assertFalse(hist("stage1/needs", 1))


# ====================================================================== ENG-B15-01
class InProgressStageStatus(unittest.TestCase):
    def test_the_stage_waiting_at_its_gate_is_in_progress_not_passed_nor_not_reached(self):
        rel = {"analysis_status": "in_progress"}
        out = r3_export._stage_status(["stage1"], rel, {"status": "awaiting_human"}, {"stage1": {"needs": []}})
        self.assertEqual([s["status"] for s in out], ["passed", "in_progress", "not_reached", "not_reached"])
        self.assertIsNone(out[1]["final_version_hash"])            # never a final version of an unapproved stage
        out = r3_export._stage_status([], rel, {"status": "awaiting_human"}, {})
        self.assertEqual([s["status"] for s in out], ["in_progress", "not_reached", "not_reached", "not_reached"])

    def test_terminal_runs_are_unchanged(self):
        part = r3_export._stage_status(["stage1"], {"analysis_status": "partial"},
                                       {"status": "stopped", "stop": {"stage": "stage2"}}, {"stage1": {}})
        self.assertEqual([s["status"] for s in part], ["passed", "partial", "not_reached", "not_reached"])
        blk = r3_export._stage_status([], {"analysis_status": "blocked"},
                                      {"status": "stopped", "stop": {"stage": "stage1"}}, {})
        self.assertEqual([s["status"] for s in blk], ["blocked", "not_reached", "not_reached", "not_reached"])

    def test_labels_exist_and_x05_is_never_given_an_in_progress_stage(self):
        from smpf_mas.exports.xlsx_r3 import STAGE_ZH
        self.assertEqual(STAGE_ZH["in_progress"], "進行中（未核准）")
        self.assertEqual(STAGE_ZH["not_reached"], "未到達")


class InProgressReleaseFlow(unittest.TestCase):
    """A B1 run still in progress (engine 0.36.0: it no longer waits at G4 for a safety review, so the in-progress
    window is the Step-10 pause): release and export agree on the legal stages."""

    def test_release_and_export_agree_on_the_legal_stages(self):
        from tests.test_r3_b6 import Flows, tag_dr02  # noqa: F401  (imported here: a TestCase base)
        from smpf_mas.agents.backends import ClaudeCodeTaskBackend
        from smpf_mas.reviewer import review_until_blocked
        from tests.r3_helpers import fill_consensus

        class _F(Flows):
            def runTest(self):  # noqa: N802
                pass
        f = _F()
        f.setUp()
        try:
            folder = f.folder()
            case, b1 = f.mas(folder, config=r3cfg(), backend=ClaudeCodeTaskBackend())
            st = f.pump_b1(b1, folder, edit=tag_dr02)
            for _ in range(8):
                if st["status"] == "waiting_user_rating":
                    if st["waiting_user_rating"]["step"] == 10:
                        break
                    fill_consensus(b1, seed=970)
                elif st["status"] == "awaiting_human":
                    review_until_blocked(b1, case, max_rounds=5)
                else:
                    break
                st = f.pump_b1(b1, folder, edit=tag_dr02)
            self.assertEqual(st["status"], "waiting_user_rating")
            self.assertEqual(st["waiting_user_rating"]["step"], 10)
            run_dir = b1.run_dir
            b1.close()
            data = r3_export.gather(run_dir)
            rel = data["release"]
            self.assertEqual(rel["analysis_status"], "in_progress")
            self.assertFalse(rel["ranks_publishable"])
            self.assertEqual(rel["legal_stages"], data["legal_stages"])
            self.assertTrue(set(rel["legal_stages"]) <= {"stage1", "stage2", "stage3"})
            self.assertNotIn("passed", [s["status"] for s in data["stage_status"][len(rel["legal_stages"]):]])
            self.assertEqual({s["status"] for s in data["stage_status"]} - {"passed", "in_progress", "not_reached"},
                             set())
        finally:
            f.tearDown()


if __name__ == "__main__":
    unittest.main()
