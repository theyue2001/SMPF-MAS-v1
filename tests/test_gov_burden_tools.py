"""Governance-burden measurement tools (S5 M-1..M-6, RD-R3-M2-IMPL-20261204): tools/gov_burden.py.

Synthetic fixtures only: a hand-built run directory (memory.sqlite, execution_log.jsonl, run.json) with invented gate
issues, and a synthetic CLI stream file. The tool is READ-ONLY: every test that runs it also proves that no byte of the
run directory changed. The frozen class table (configs/issue_class_table_v1.json) is pinned by its SHA-256.
"""
import csv
import hashlib
import json
import os
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import gov_burden as gb  # noqa: E402


def issue(code, subject, iid, waivable=True, resolution="open", content_hash=None, evidence=()):
    d = {"issue_id": iid, "code": code, "severity": "escalate", "subject": subject, "message": "m",
         "waivable": waivable, "requires_input": None, "evidence_ids": list(evidence), "resolution": resolution}
    if content_hash:
        d["content_hash"] = content_hash
    return d


def report(gate, attempt, issues, decision="escalate_to_human"):
    return {"gate_id": gate, "attempt": attempt, "decision": decision, "issues": issues,
            "checked_at": f"2026-12-04T0{attempt}:00:00+00:00", "checked_by": "quality_checker",
            "numeric_thresholds": "not_calibrated", "input_refs": {}}


G2 = [
    report("G2", 1, [issue("R3_TAGGED_ASSUMPTION_CONFIRM", "DR01", "i1", waivable=False),
                     issue("DR_TECHNICAL_ASSUMPTION_UNVERIFIED", "DR01@assumption-1", "i2"),
                     issue("SEMANTIC_QC_OTHER", "DR02", "i3"),
                     issue("SEMANTIC_QC_EVIDENCE_DOES_NOT_SUPPORT", "DR02", "i4", content_hash="aaaaaaaaaaaaaaaa")]),
    report("G2", 2, [issue("R3_TAGGED_ASSUMPTION_CONFIRM", "DR01", "i1", waivable=False),       # same id: unchanged
                     issue("DR_TECHNICAL_ASSUMPTION_UNVERIFIED", "DR01@assumption-1", "i2b"),    # other id: changed
                     issue("R3_EVIDENCE_LINK_INVALID", "DR02", "i5", waivable=False),            # DR02: code migrated
                     issue("SEMANTIC_QC_EVIDENCE_DOES_NOT_SUPPORT", "DR02", "i4", content_hash="aaaaaaaaaaaaaaaa"),
                     issue("ROOF_NEEDS_REVIEW", "DR03~DR04", "i6"),                              # new
                     issue("NEGATIVE_IMPACT_REVIEW", "DR05", "i7", resolution="informational")]),
    report("G2", 3, [issue("R3_TAGGED_ASSUMPTION_CONFIRM", "DR01", "i1", waivable=False),
                     issue("SEMANTIC_QC_OTHER", "DR02", "i3"),                                   # i3 had gone: reappeared
                     issue("SEMANTIC_QC_EVIDENCE_DOES_NOT_SUPPORT", "DR02", "i4b", content_hash="bbbbbbbbbbbbbbbb"),
                     issue("ROOF_NEEDS_REVIEW", "DR03~DR04", "i6")], decision="pass"),
]
G1 = [report("G1", 1, [issue("SEMANTIC_QC_NOT_PERFORMED", "stage1", "j1", waivable=False)], "return_to_domain_agent")]


def ev(seq, etype, ts, **kw):
    return {"seq": seq, "ts": ts, "run_id": "RUN-X", "condition_id": "B1", "case_id": "SYN_T", "event_type": etype, **kw}


EVENTS = [
    ev(1, "escalate_to_human", "2026-12-04T01:10:00+00:00", gate_id="G2", status="paused_for_human",
       details={"request_id": "REQ-1", "kind": "x", "issue_codes": ["A"]}),
    ev(2, "human_decision", "2026-12-04T01:20:00+00:00", gate_id="G2", status="request_revision",
       decision="request_revision", reviewer_role="simulated_researcher",
       details={"request_id": "REQ-1", "reviewer_id": "SIM", "issue_ids": ["i1", "i2"], "subjects": ["DR01"]}),
    ev(3, "return_to_domain_agent", "2026-12-04T01:30:00+00:00", gate_id="G2", agent_id="coordinator",
       status="return_to_domain_agent", details={"retry": 1, "rerun_agents": ["qfd_translator"]}),
    ev(4, "escalate_to_human", "2026-12-04T02:10:00+00:00", gate_id="G2", status="paused_for_human",
       details={"request_id": "REQ-2", "kind": "x", "issue_codes": ["A"]}),
    ev(5, "human_decision", "2026-12-04T02:20:00+00:00", gate_id="G2", status="request_revision",
       decision="request_revision", reviewer_role="researcher",
       details={"request_id": "REQ-2", "reviewer_id": "R-anon", "issue_ids": ["i1"]}),
    ev(6, "human_decision", "2026-12-04T03:20:00+00:00", gate_id="G4", status="pause", decision="pause",
       reviewer_role="reviewer", details={"request_id": "REQ-3", "reviewer_id": "TEST-NOT-A-PERSON"}),
    ev(7, "self_check", "2026-12-04T01:00:00+00:00", stage="stage1", agent_id="single_llm", status="findings",
       details={"round": 1, "version": 1, "findings": 3, "engine_findings": 1, "codes": ["X"]}),
    ev(8, "self_check", "2026-12-04T01:05:00+00:00", stage="stage1", agent_id="single_llm", status="ok",
       details={"round": 2, "version": 2, "findings": 0, "engine_findings": 0, "codes": []}),
]


def build_run(root: Path) -> Path:
    run = root / "RUN-X"
    run.mkdir()
    (run / "run.json").write_text(json.dumps({
        "run_id": "RUN-X", "case_id": "SYN_T", "condition_id": "B1", "engine_version": "0.29.2",
        "config": {"r3_ruleset": "R3-CANDIDATE-RULES-v3"}}), encoding="utf-8")
    c = sqlite3.connect(run / "memory.sqlite")
    c.execute("""CREATE TABLE entries(id INTEGER PRIMARY KEY AUTOINCREMENT, case_id TEXT, condition_id TEXT, run_id TEXT,
                 key TEXT, version INTEGER, payload TEXT, payload_hash TEXT, evidence_ids TEXT, writer TEXT,
                 created_at TEXT, UNIQUE(case_id, condition_id, run_id, key, version))""")

    def put(key, ver, obj):
        c.execute("insert into entries(case_id,condition_id,run_id,key,version,payload) values(?,?,?,?,?,?)",
                  ("SYN_T", "B1", "RUN-X", key, ver, json.dumps(obj)))
    for r in G2:
        put("gate/G2/report", r["attempt"], r)
    for r in G1:
        put("gate/G1/report", r["attempt"], r)
    put("stage1/needs", 1, {"needs": [{"need_id": f"UR{i}"} for i in range(1, 4)]})
    put("stage2/requirements", 1, {"requirements": [{"requirement_id": f"DR{i}"} for i in range(1, 6)]})
    put("human/requests", 1, {"REQ-1": {"gate_attempt": 1}, "REQ-2": {"gate_attempt": 2}, "REQ-3": {}})
    c.commit()
    c.close()
    (run / "execution_log.jsonl").write_text("\n".join(json.dumps(e) for e in EVENTS) + "\n", encoding="utf-8")
    return run


def tree_hash(root: Path) -> dict:
    return {str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(root.rglob("*"))
            if p.is_file()}


class Tools(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.tmp = Path(self._td.name)
        self.run_dir = build_run(self.tmp)
        self.before = tree_hash(self.run_dir)
        self.before_list = sorted(os.listdir(self.run_dir))

    def tearDown(self):
        self.assertEqual(tree_hash(self.run_dir), self.before, "the tool must not change any file of a run")
        self.assertEqual(sorted(os.listdir(self.run_dir)), self.before_list, "no file may be created in a run")
        self._td.cleanup()

    # -------------------------------------------------------------- T1 / T2
    def test_two_layer_keys_and_repeat_statuses(self):
        t1, t2 = gb.ledger(self.run_dir)
        g2 = [r for r in t2 if r["gate"] == "G2"]
        self.assertEqual([r["attempt_no"] for r in g2], [1, 2, 3])
        self.assertEqual([(r["open_total"], r["new_vs_prev"], r["reappeared_vs_prev"], r["repeat_unchanged_vs_prev"],
                           r["repeat_changed_vs_prev"], r["gone_vs_prev"]) for r in g2],
                         [(4, 4, 0, 0, 0, 0),
                          # attempt 2: open = i1 (unchanged), i2b (changed), i5 (new code on DR02), i4 (unchanged), i6 (new)
                          (5, 2, 0, 2, 1, 1),
                          # attempt 3: i1 unchanged; i3 reappeared; i4b changed; i6 unchanged; gone: i2b-lineage, i5
                          (4, 0, 1, 2, 1, 2)])
        # classes: A non-waivable, B evidence list, C other SEMANTIC_QC_, D the rest
        self.assertEqual([(r["open_mandatory_nonwaivable"], r["open_class_B"], r["open_class_C"],
                           r["open_class_D_routine"]) for r in g2], [(1, 1, 1, 1), (2, 1, 0, 2), (1, 1, 1, 1)])
        self.assertEqual({r["code_migrated_vs_prev"] for r in g2[:1]}, {0})
        self.assertEqual(g2[1]["code_migrated_vs_prev"], 1)          # DR02 changed code (QC finding -> deterministic)
        self.assertEqual({r["active_dr_count"] for r in g2}, {5})
        self.assertEqual({r["active_ur_count"] for r in g2}, {3})
        self.assertEqual([r["decision_taken"] for r in g2], ["escalate_to_human"] * 2 + ["pass"])
        g1 = [r for r in t2 if r["gate"] == "G1"]
        self.assertEqual(g1[0]["qc_performed"], "no")
        self.assertEqual(g2[0]["qc_performed"], "yes")

    def test_t1_rows_content_hash_when_available_and_lineage_key_rule(self):
        t1, _ = gb.ledger(self.run_dir, gates=("G2",))
        by_id = {(r["attempt_no"], r["issue_id"]): r for r in t1}
        self.assertEqual(by_id[(1, "i4")]["content_hash_if_available"], "aaaaaaaaaaaaaaaa")
        self.assertEqual(by_id[(1, "i1")]["content_hash_if_available"], "")           # older record: no content_hash
        r = by_id[(2, "i2b")]
        self.assertEqual(r["lineage_key"], hashlib.sha256(b"G2|DR_TECHNICAL_ASSUMPTION_UNVERIFIED|DR01").hexdigest()[:16])
        self.assertEqual(r["subject_key"], "DR01")                                    # the part before "@"
        self.assertEqual(r["repeat_status_new_repeat_unchanged_repeat_changed_reappeared"], "repeat_changed")
        self.assertEqual(by_id[(2, "i1")]["repeat_status_new_repeat_unchanged_repeat_changed_reappeared"],
                         "repeat_unchanged")
        self.assertEqual(by_id[(3, "i3")]["repeat_status_new_repeat_unchanged_repeat_changed_reappeared"], "reappeared")
        self.assertEqual(by_id[(2, "i5")]["code_migrated"], "yes")
        self.assertEqual(by_id[(1, "i1")]["first_seen_attempt"], 1)
        self.assertEqual(by_id[(3, "i1")]["seen_count_so_far"], 3)
        # an informational issue is listed but never counted as open or given a repeat status
        info = by_id[(2, "i7")]
        self.assertEqual((info["resolution"], info["issue_class_ABCD"],
                          info["repeat_status_new_repeat_unchanged_repeat_changed_reappeared"]),
                         ("informational", "", ""))
        self.assertEqual({r["class_table_version"] for r in t1}, {"issue-class-table-1"})
        self.assertEqual({(r["rule_set"], r["engine_version"]) for r in t1}, {("R3-CANDIDATE-RULES-v3", "0.29.2")})

    # -------------------------------------------------------------- T3 / T6
    def test_human_interventions_separate_person_simulated_and_test(self):
        t3 = gb.human(self.run_dir)
        self.assertEqual([(r["request_id"], r["decider_kind_PERSON_SIMULATED_TEST"]) for r in t3],
                         [("REQ-1", "SIMULATED"), ("REQ-2", "PERSON"), ("REQ-3", "TEST")])
        self.assertEqual(t3[0]["delivered_at"], "2026-12-04T01:10:00+00:00")
        self.assertEqual((t3[0]["items_in_request"], t3[0]["items_decided_named"]), (4, 2))
        self.assertEqual(t3[1]["items_in_request"], 5)
        for blank in ("reviewer_code_anonymous", "items_bulk", "doc_chars_delivered", "counts_toward_budget",
                      "researcher_time_logged_in_T4_yes_no"):  # need a human transcript: left empty on purpose
            self.assertEqual({r[blank] for r in t3}, {""})

    def test_revision_rounds(self):
        t6 = gb.rounds(self.run_dir)
        kinds = [(r["stage_or_gate"], r["round_kind_auto_return_PERSON_REQUEST_SELF_CHECK"], r["round_no"],
                  r["decider_kind"]) for r in t6]
        self.assertEqual(kinds, [("G2", "PERSON_REQUEST", 1, "SIMULATED"), ("G2", "AUTO_RETURN", 1, "ENGINE"),
                                 ("G2", "PERSON_REQUEST", 2, "PERSON"), ("stage1", "SELF_CHECK", 1, "AGENT")])
        self.assertEqual(t6[0]["scope_items"], 2)

    # -------------------------------------------------------------- T5
    def test_usage_transcription_with_source_hash_and_inconsistency_flag(self):
        f = self.tmp / "session01.stream.jsonl"
        lines = [{"type": "assistant", "message": {"content": [
                    {"type": "tool_use", "name": "Agent", "input": {"subagent_type": "smpf-need-structurer"}},
                    {"type": "tool_use", "name": "Agent", "input": {"subagent_type": "smpf-need-structurer"}},
                    {"type": "tool_use", "name": "Read", "input": {}}]}},
                 {"type": "result", "session_id": "S-1", "duration_ms": 7000, "duration_api_ms": 122000, "num_turns": 12,
                  "total_cost_usd": 1.5, "modelUsage": {"m1": {"inputTokens": 10, "outputTokens": 20,
                                                              "cacheReadInputTokens": 30, "cacheCreationInputTokens": 40},
                                                        "m2": {"inputTokens": 1, "outputTokens": 2}}}]
        f.write_text("\n".join(json.dumps(x) for x in lines) + "\n", encoding="utf-8")
        g = self.tmp / "session02.stream.jsonl"
        g.write_text(json.dumps({"type": "result", "duration_ms": 9000, "duration_api_ms": 4000, "num_turns": 3,
                                 "total_cost_usd": 0.2, "modelUsage": {}}) + "\n", encoding="utf-8")
        h = self.tmp / "session03.stream.jsonl"
        h.write_text("not json\n", encoding="utf-8")
        rows = gb.usage([f, g, h], case_id="SYN_T", condition="B1", run_id="RUN-X")
        self.assertEqual((rows[0]["input_tokens"], rows[0]["output_tokens"], rows[0]["cache_read_tokens"],
                          rows[0]["cache_creation_tokens"]), (11, 22, 30, 40))
        self.assertEqual((rows[0]["subagent_calls_total"], json.loads(rows[0]["subagent_calls_by_type_json"])),
                         (2, {"smpf-need-structurer": 2}))
        self.assertEqual((rows[0]["duration_s"], rows[0]["api_duration_s"], rows[0]["duration_inconsistency_flag"]),
                         (7.0, 122.0, "yes"))
        self.assertEqual(rows[1]["duration_inconsistency_flag"], "no")
        self.assertEqual(rows[0]["source_file_sha256"], hashlib.sha256(f.read_bytes()).hexdigest())
        self.assertEqual(rows[2]["phase"], "no result line")                  # nothing invented

    # -------------------------------------------------------------- CSV, validate, CLI
    def test_cli_writes_templates_columns_and_validate_accepts_them(self):
        out = self.tmp / "out"
        for argv in (["ledger", str(self.run_dir), "--out", str(out)], ["human", str(self.run_dir), "--out", str(out)],
                     ["rounds", str(self.run_dir), "--out", str(out)]):
            self.assertEqual(gb._cli(argv), 0)
        for name in ("T1_attempt_issue_ledger.csv", "T2_attempt_summary.csv", "T3_human_interventions.csv",
                     "T6_revision_rounds.csv"):
            with open(out / name, newline="", encoding="utf-8") as fh:
                self.assertEqual(next(csv.reader(fh)), gb.HEADERS[name])
        self.assertEqual(gb.validate(out), [])
        # the committed templates are exactly the extractors' columns
        for name, header in gb.HEADERS.items():
            self.assertEqual((gb.TEMPLATES / name).read_text(encoding="utf-8").strip().split(","), header, name)

    def test_validate_rejects_bad_decider_kind_digits_and_simulated_time(self):
        d = self.tmp / "bad"
        d.mkdir()
        gb.write_csv(d / "T3_human_interventions.csv", gb.T3, [
            {"case_id": "c", "condition": "B1", "run_id": "r", "gate": "G2", "request_id": "REQ-9",
             "decider_kind_PERSON_SIMULATED_TEST": "SIMULATED", "researcher_time_logged_in_T4_yes_no": "yes",
             "message_ref": "msg 12345678"},
            {"case_id": "c", "condition": "B1", "run_id": "r", "gate": "G2", "request_id": "REQ-8",
             "decider_kind_PERSON_SIMULATED_TEST": ""}])
        gb.write_csv(d / "T4_researcher_review_time_log.csv", gb.T4, [
            {"session_id": "s1", "request_id": "REQ-9", "consent_to_record_yes_no": "yes", "elapsed_minutes": 10},
            {"session_id": "s2", "request_id": "", "consent_to_record_yes_no": "maybe"},
            {"session_id": "s3", "request_id": "", "consent_to_record_yes_no": "no", "active_minutes": 5}])
        text = "\n".join(gb.validate(d))
        for needle in ("digit sequence", "decider_kind must be", "cannot have researcher time",
                       "must not be entered", "consent_to_record_yes_no must be", "without consent"):
            self.assertIn(needle, text)
        (d / "T2_attempt_summary.csv").write_text("wrong,header\n", encoding="utf-8")
        self.assertIn("columns differ", "\n".join(gb.validate(d)))

    def test_hashes_command(self):
        got = gb.hashes([gb.CLASS_TABLE, Path(gb.__file__)])
        self.assertEqual(got[str(gb.CLASS_TABLE)], hashlib.sha256(gb.CLASS_TABLE.read_bytes()).hexdigest())


class FrozenClassTable(unittest.TestCase):
    def test_pinned_by_its_sha256_a_change_needs_a_new_table_version(self):
        pin = (ROOT / "configs" / "issue_class_table_v1.sha256").read_text(encoding="utf-8").split()[0]
        self.assertEqual(hashlib.sha256((ROOT / "configs" / "issue_class_table_v1.json").read_bytes()).hexdigest(), pin)

    def test_classification_order(self):
        t = gb.load_class_table()
        self.assertIn("PREREGISTERED", t["status"])
        c = lambda **kw: gb.classify({"code": "X", "waivable": True, **kw}, t)  # noqa: E731
        self.assertEqual(c(), "D")
        self.assertEqual(c(code="R3_COVERAGE_CORE_PARTIAL"), "B")
        self.assertEqual(c(code="SEMANTIC_QC_SAFEGUARD_UNCLEAR"), "B")
        self.assertEqual(c(code="SEMANTIC_QC_OTHER"), "C")
        self.assertEqual(c(code="R3_COUNTEREVIDENCE_REMOVED", waivable=False), "A")   # non-waivable first
        self.assertEqual(c(code="SEMANTIC_QC_OTHER", waivable=False), "A")


class OnARealSyntheticRun(unittest.TestCase):
    """The extractors on the gate reports of a real scripted B1 run of the synthetic case (engine in this branch)."""

    def test_real_reports_are_read_and_the_run_is_untouched(self):
        from tests.test_p3_v3_downstream import P3Plumbing

        class _T(P3Plumbing):
            def runTest(self):
                pass
        t = _T()
        t.setUp()
        try:
            _, b1, st, _ = t.b1_v3(t.folder(), t.seeds(7101))
            b1.ctx.memory.close()
            before = tree_hash(Path(b1.run_dir))
            t1, t2 = gb.ledger(b1.run_dir)
            rows3, rows6 = gb.human(b1.run_dir), gb.rounds(b1.run_dir)
            self.assertEqual(tree_hash(Path(b1.run_dir)), before)
            self.assertTrue(t2 and {r["gate"] for r in t2} >= {"G1", "G2", "G3", "G4"})
            self.assertTrue(all(r["issue_class_ABCD"] in ("A", "B", "C", "D") for r in t1 if r["resolution"] == "open"))
            self.assertIsInstance(rows3, list)
            self.assertIsInstance(rows6, list)
            self.assertTrue(any(r["content_hash_if_available"] for r in t1) or not t1)
        finally:
            t.tearDown()


if __name__ == "__main__":
    unittest.main()
