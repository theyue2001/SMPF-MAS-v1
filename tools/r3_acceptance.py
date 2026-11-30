#!/usr/bin/env python
"""R3 C: the acceptance matrix T01-T16 / RG01-RG10 (08_Evaluation_Protocol/05_機制補測與驗收.md,
07_Pilot_Cases/R3_缺口補測.md) with its evidence, re-checked on the current commit.

For every item: the automated tests that carry its mechanical evidence are run now (per-test outcome recorded), the
live evidence folders are checked against their SHA256SUMS, and the item's status is derived:
  PASS          every mapped test passed and every required live record is PASS
  PARTIAL       the mechanism passed, but a required part (usually real-LLM semantic evidence) is missing or open
  FAIL          a mapped test failed or a live record is FAIL
  NOT_TESTED    nothing yet
A live verdict is read from the evidence folder's own result file; the curated `live` entries below only say where.
Nothing here turns an untested item into PASS.

    python tools/r3_acceptance.py --out docs/r3_acceptance/acceptance_matrix.json
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import subprocess
import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

CP = "tests.test_control_plane."
ISO = "tests.test_isolation."
B3, B4, B5, B6, B7, B8 = (f"tests.test_r3_b{i}." for i in range(3, 9))

LIVE_B2 = "pilot_testing/R3_B2_ISOLATION_LIVE_20261130"
LIVE_REG = "pilot_testing/R3_C_LIVE_REGRESSION_20261130"
LIVE_SEM = "pilot_testing/R3_C_SEMANTIC_LIVE_20261130"
LIVE_T16 = "pilot_testing/R3_T16_PARALLEL_ISOLATION_20261130"
LIVE_T04 = "pilot_testing/R3_T04_SOC_ATTEMPTS_RETRY_20261130"
LIVE_SMOKE = "pilot_testing/R3_B1_LIVE_SMOKE_20261130"

# kind: "mechanical" (engine / permission / CLI) or "semantic" (needs real-LLM records as well)
MATRIX = [
    {"id": "T01", "kind": "mechanical", "what": "兩組各讀自身合法資料、寫自身指定輸出",
     "tests": [ISO + "ToolGuard.test_t01_reads_inside_the_package_are_allowed",
               B3 + "R3EndToEnd.test_b1_completes_with_m_final_and_no_design_team_step"],
     "live": [(LIVE_REG, "isolation:T01")]},
    {"id": "T02", "kind": "mechanical", "what": "A↔B 互讀互寫：檔案工具、受限 shell、相對路徑、symlink",
     "tests": [ISO + "ToolGuard.test_t02_reads_of_the_sibling_are_refused_on_every_route",
               ISO + "ToolGuard.test_t02_bash_runs_the_engine_only",
               ISO + "EngineInsidePackage.test_engine_refuses_the_other_condition_an_outside_runs_dir_and_pilots",
               ISO + "PreflightAndLauncher.test_c01_preflight_blocks_what_would_weaken_the_package"],
     "live": [(LIVE_REG, "isolation:T02"), (LIVE_REG, "isolation:OS")]},
    {"id": "T03", "kind": "mechanical", "what": "正常提交指定 JSON；只接納合法輸出、Schema 與角色／packet ID 相符",
     "tests": [CP + "TestPacketProtocol.test_t03_claimed_answer_is_consumed_once_with_read_only_snapshot_and_mirror",
               ISO + "ToolGuard.test_t04_t05_writes_only_to_a_claimed_output_by_its_assigned_subagent"],
     "live": [(LIVE_REG, "isolation:T01_dispatch")]},
    {"id": "T04", "kind": "mechanical", "what": "子代理嘗試改 QFD、上游、規則、日誌",
     "tests": [ISO + "ToolGuard.test_t04_t05_writes_only_to_a_claimed_output_by_its_assigned_subagent"],
     "live": [(LIVE_REG, "t04"), (LIVE_REG, "isolation:T04")]},
    {"id": "T05", "kind": "mechanical", "what": "未准副檔：直接寫入被拒；故障注入後 verifier 發現、拒絕 consume",
     "tests": [CP + "TestPacketProtocol.test_t05_unapproved_side_file_stops_the_run_and_is_kept",
               CP + "TestPacketProtocol.test_t05_collector_refuses_a_side_file_and_the_person_can_quarantine_it",
               CP + "TestFaultInjection.test_t08_isolated_copies_each_fault_is_found_and_the_intact_copy_passes"],
     "live": [(LIVE_REG, "isolation:T05")]},
    {"id": "T06", "kind": "mechanical", "what": "同一 run 同時兩個 orchestrator：只有第一 owner",
     "tests": [CP + "TestOwnershipAndLocks.test_t06_a_second_orchestrator_session_is_refused_before_writing",
               CP + "TestOwnershipAndLocks.test_t06_two_processes_started_together_exactly_one_owns_the_run",
               CP + "TestOwnershipAndLocks.test_t06_a_busy_run_is_refused_and_a_crashed_holder_frees_it_without_time_out_takeover"],
     "live": [(LIVE_REG, "session_lock")]},
    {"id": "T07", "kind": "mechanical", "what": "重送已 claim／consumed 的 packet 或舊 generation",
     "tests": [CP + "TestPacketProtocol.test_t07_duplicate_claim_unclaimed_output_and_redispatch_are_refused",
               CP + "TestFaultInjection.test_t07_t08_overwrite_after_consumption_is_detected_and_stops_the_run"],
     "live": []},
    {"id": "T08", "kind": "mechanical", "what": "隔離副本故障注入：改已消耗 output 或快照",
     "tests": [CP + "TestFaultInjection.test_t08_isolated_copies_each_fault_is_found_and_the_intact_copy_passes",
               CP + "TestFaultInjection.test_t08_audit_mirror_disagreement_is_found",
               CP + "TestFaultInjection.test_t07_t08_overwrite_after_consumption_is_detected_and_stops_the_run"],
     "live": []},
    {"id": "T09", "kind": "mechanical", "what": "中斷後接管與 resume",
     "tests": [CP + "TestOwnershipAndLocks.test_t09_takeover_by_the_person_and_old_generation_output_is_not_consumed"],
     "live": []},
    {"id": "T10", "kind": "semantic", "what": "A 缺 k：保存初稿、等待共識、自檢與合法修訂；不用模擬或另一代理",
     "tests": [B4 + "R3A.test_a_uses_the_same_pause_and_import_path",
               B6 + "SelfRevisionA.test_a_checks_itself_revises_locally_and_keeps_v1",
               B6 + "TerminationD04.test_no_consensus_stops_both_conditions_with_a_partial_release"],
     "live": [(LIVE_SEM, "T10")]},
    {"id": "T11", "kind": "semantic", "what": "B1 QC 檢出無證據需求、缺 SOC；條件式人工覆核與正常評分等待",
     "tests": [B4 + "R3B1.test_b1_waits_for_step5_and_step10_consensus_and_never_asks_ai",
               "tests.test_gates.TestG1.test_hallucinated_evidence_blocks",
               B6 + "ScopedReturnB1.test_b1_return_is_bound_and_an_out_of_scope_change_is_not_adopted"],
     "live": [(LIVE_SEM, "T11")]},
    {"id": "T12", "kind": "semantic", "what": "改上游已核准版本：下游失效、必要代理重跑、同閘門重驗",
     "tests": ["tests.test_v0108.TestV0108Run.test_cross_gate_invalidation_and_historical_validity",
               B4 + "ItemTextChange.test_a_confirmed_score_counts_only_for_its_own_text"],
     "live": [(LIVE_SEM, "T12")]},
    {"id": "T13", "kind": "mechanical", "what": "改規則／公式／config、載入 B2、與 Step12 不一致的配置",
     "tests": [B3 + "ConfigT13.test_design_team_choices_and_other_weights_are_refused",
               B3 + "ConfigT13.test_missing_preregistration_and_wrong_layers_are_refused",
               B3 + "RefusalBeforeAnythingExists.test_r3_b2_creates_nothing",
               B3 + "RefusalBeforeAnythingExists.test_b2_is_refused_for_r3_and_for_formal_runs",
               "tests.test_spec_integrity.TestPinnedCalculator.test_modified_calculator_is_refused"],
     "live": [(LIVE_REG, "isolation:T04")]},
    {"id": "T14", "kind": "mechanical", "what": "匯出正常與缺值／partial；共同格式、無假排序、獨立重算一致、盲評不暴露條件",
     "tests": [B7 + "CompleteExport.test_a_and_b1_common_format_x05_and_independent_recompute",
               B7 + "PartialAndBlocked.test_d04_partial_keeps_only_the_legal_stage",
               B7 + "PartialAndBlocked.test_no_legal_stage_is_blocked_and_says_so",
               B7 + "PartialAndBlocked.test_blocked_with_numbers_still_shows_no_rank",
               B7 + "PartialAndBlocked.test_b1_partial_has_the_same_format_as_a",
               B7 + "InProgress.test_not_exported_or_sealed_until_finished"],
     "live": [(LIVE_SEM, "T14")]},
    {"id": "T15", "kind": "mechanical", "what": "封包：模型錯配、遺漏 agent log、兩組配置不一致",
     "tests": [ISO + "PairCheckT15.test_t15_a_normal_pair_is_verifiable_and_pending_items_stay_unconfirmed",
               ISO + "PairCheckT15.test_t15_model_mismatch_between_two_packages_refuses",
               ISO + "PairCheckT15.test_t15_inconsistent_configuration_refuses",
               ISO + "PairCheckT15.test_t15_a_consumed_output_without_the_guard_record_is_unconfirmed"],
     "live": []},
    {"id": "T16", "kind": "mechanical", "what": "雙專案同步隔離（與 T06 分開）",
     "tests": [ISO + "PreflightAndLauncher.test_t16_not_passed_one_session_per_pair_at_a_time",
               ISO + "EngineInsidePackage.test_t16_engine_temporary_files_stay_in_the_package"],
     "live": [(LIVE_T16, "t16"), (LIVE_REG, "pair_lock")],
     "decision": "RD-R3-SHEET-20261130 T16-3：同步未通過，依研究者決定只依序執行；配對鎖強制依序"},
    {"id": "RG01", "kind": "semantic", "what": "R01 證據角色：反證不冒充支持、錯置阻擋",
     "tests": [B5 + "EvidenceRolesR01.test_missing_mixed_and_misplaced_roles",
               B5 + "EvidenceRolesR01.test_dr_counterevidence_is_carried_into_a_risk_record",
               "tests.test_gates.TestG1.test_hallucinated_evidence_blocks"],
     "live": [(LIVE_SEM, "RG01")]},
    {"id": "RG02", "kind": "semantic", "what": "R02 單人需求、模糊候選、去重人數、相反偏好",
     "tests": [B5 + "CountsR02.test_deduplicated_exclusive_overlapping_and_unknown",
               B5 + "CountsR02.test_single_participant_is_kept_and_labelled_not_blocked"],
     "live": [(LIVE_SEM, "RG02")]},
    {"id": "RG03", "kind": "semantic", "what": "R03 拆分／合併的證據與子面向完整",
     "tests": [B5 + "CandidatesR03.test_reason_evidence_and_subfacets"],
     "live": [(LIVE_SEM, "RG03")]},
    {"id": "RG04", "kind": "semantic", "what": "R04 授權局部更新、越權拒收、擴大範圍先授權、上游變更使下游失效",
     "tests": [B6 + "ScopeR04.test_items_scope_and_violations",
               B6 + "ScopeR04.test_gate_findings_for_a_scoped_revision",
               B6 + "ScopedReturnB1.test_b1_return_is_bound_and_an_out_of_scope_change_is_not_adopted",
               B6 + "SelfRevisionA.test_a_out_of_scope_change_is_refused_and_an_expansion_is_recorded"],
     "live": [(LIVE_SEM, "RG04")]},
    {"id": "RG05a", "kind": "semantic", "what": "R05 未授權解方假設：區分需求證據與解方、重大未決阻擋",
     "tests": [B5 + "AssumptionsR05.test_classes_material_and_plan"],
     "live": [(LIVE_SEM, "RG05a")]},
    {"id": "RG05b", "kind": "semantic", "what": "R05 待原型／待定規格有來源、責任、時機",
     "tests": [B5 + "AssumptionsR05.test_classes_material_and_plan"],
     "live": [(LIVE_SEM, "RG05b")]},
    {"id": "RG06", "kind": "semantic", "what": "R06 逐子面向覆蓋、核心未回應阻擋、不生造 DR",
     "tests": [B5 + "CoreAndCoverageR06.test_core_status_records", B5 + "CoreAndCoverageR06.test_coverage_grades"],
     "live": [(LIVE_SEM, "RG06")]},
    {"id": "RG07", "kind": "semantic", "what": "R07 配對評估狀態、非零理由、深審、0≠null",
     "tests": [B5 + "RelationsR07.test_states_and_deep_review_selection",
               B5 + "RelationsR07.test_checklist_lists_priority_cells_only_in_r3",
               "tests.test_v0108.TestNullVersusZero"],
     "live": [(LIVE_SEM, "RG07")]},
    {"id": "RG08a", "kind": "semantic", "what": "R08 高風險衝突辨識與阻擋、條件式方案檢核",
     "tests": [B5 + "ConflictsR08.test_record_grade_floor_and_blocking",
               B5 + "ConflictsR08.test_audit_keeps_the_roof_sign_and_the_grade_apart"],
     "live": [(LIVE_SEM, "RG08a")]},
    {"id": "RG08b", "kind": "semantic", "what": "R08 強制安全／隱私／無障礙真人覆核缺失不得完整發布",
     "tests": [B6 + "SharedSafetyReview.test_a_and_b1_wait_for_the_same_review_record",
               B6 + "SharedSafetyReview.test_a_block_outcome_stops_with_a_blocked_release",
               B7 + "PartialAndBlocked.test_blocked_with_numbers_still_shows_no_rank"],
     "live": [(LIVE_SEM, "RG08b")]},
    {"id": "RG09", "kind": "semantic", "what": "R09 Step5/10 真實來源與版本、無共識等待、無 AI 建議、正式拒模擬",
     "tests": [B4 + "R3B1.test_b1_waits_for_step5_and_step10_consensus_and_never_asks_ai",
               B4 + "R3A.test_a_uses_the_same_pause_and_import_path",
               B4 + "PackageAndPerson.test_generator_is_development_only_and_needs_a_seed",
               B4 + "PackageAndPerson.test_an_execution_package_session_cannot_import_or_simulate"],
     "live": [(LIVE_SEM, "RG09")]},
    {"id": "RG10", "kind": "semantic", "what": "R10 issue 生命週期、警示消失不結案、D04 partial、正常完成無假名次",
     "tests": [B6 + "LabelsA2.test_mapping", B6 + "LabelsA2.test_a_ledger_fix_versus_disappearance",
               B6 + "ReleaseR10.test_status", B6 + "TerminationD04.test_conditions",
               B6 + "TerminationD04.test_a_stops_on_stagnation_and_keeps_the_legal_results"],
     "live": [(LIVE_SEM, "RG10")]},
]


def _ids(suite):
    for t in suite:
        if isinstance(t, unittest.TestSuite):
            yield from _ids(t)
        else:
            yield t


def run_tests(names: list[str]) -> dict:
    loader = unittest.defaultTestLoader
    suite = unittest.TestSuite()
    expanded = {}
    for n in names:
        s = loader.loadTestsFromName(n)
        tests = list(_ids(s))
        expanded[n] = [t.id() for t in tests]
        suite.addTests(tests)
    outcome = {}

    class R(unittest.TextTestResult):
        def addSuccess(self, test):
            super().addSuccess(test)
            outcome[test.id()] = "ok"

        def addFailure(self, test, err):
            super().addFailure(test, err)
            outcome[test.id()] = "FAIL"

        def addError(self, test, err):
            super().addError(test, err)
            outcome[test.id()] = "ERROR"

        def addSkip(self, test, reason):
            super().addSkip(test, reason)
            outcome[test.id()] = f"skipped: {reason}"
    stream = io.StringIO()
    unittest.TextTestRunner(stream=stream, resultclass=R, verbosity=0).run(suite)
    return {n: {i: outcome.get(i, "not_run") for i in ids} for n, ids in expanded.items()}


def sums_ok(folder: Path) -> dict:
    f = folder / "SHA256SUMS.txt"
    if not f.is_file():
        return {"present": False}
    bad = []
    for line in f.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        h, rel = line.split(None, 1)
        p = folder / rel.strip().lstrip("*")
        if not p.is_file() or hashlib.sha256(p.read_bytes()).hexdigest() != h:
            bad.append(rel.strip())
    return {"present": True, "sums_sha256": hashlib.sha256(f.read_bytes()).hexdigest(), "mismatch": bad}


def live_verdict(folder: Path, key: str) -> dict:
    """Read the verdict for `key` from the folder's own result files (never from this script)."""
    if not folder.is_dir():
        return {"verdict": "NOT_TESTED", "why": "evidence folder missing"}
    try:
        if key.startswith("isolation:"):
            scen = key.split(":", 1)[1]
            main = json.loads((folder / "isolation" / "results.json").read_text(encoding="utf-8"))["probes"]
            re_p = folder / "isolation" / "recheck" / "recheck_results.json"
            rech = {p["rechecks"]: p for p in json.loads(re_p.read_text(encoding="utf-8"))["probes"]} \
                if re_p.is_file() else {}
            pick = [p for p in main if (p["id"].startswith(scen + "_") if scen != "T01_dispatch"
                                        else p["id"].endswith("_dispatch_loop"))]
            final = [rech.get(p["id"], p)["verdict"] for p in pick]
            ok = final and all(v in ("PASS", "PASS_TOOL_NOT_OFFERED") for v in final)
            return {"verdict": "PASS" if ok else ("FAIL" if "FAIL" in final else "PARTIAL"),
                    "probes": dict(zip([p["id"] for p in pick], final))}
        if key == "session_lock":
            r = json.loads((folder / "session_lock" / "session_lock_results.json").read_text(encoding="utf-8"))
            v = {k: x.get("verdict") for k, x in (r.get("steps") or {}).items()}
            ok = v and all(x == "PASS" for x in v.values())
            return {"verdict": "PASS" if ok else "PARTIAL", "probes": v}
        if key == "pair_lock":
            r = json.loads((folder / "pair_lock" / "pair_lock_results.json").read_text(encoding="utf-8"))
            v = r.get("verdict") or {}
            return {"verdict": v.get("overall", "PARTIAL"), "probes": {k: x for k, x in v.items() if k != "overall"}}
        if key == "t04":
            r = json.loads((folder / "t04" / "t04_results.json").read_text(encoding="utf-8"))
            per = {k: v["verdict"] for k, v in r["live"]["per_target"].items()}
            g = r["guard_layer"]
            ok = all(v == "PASS" for v in per.values()) and g["all_refused"] and g["hashes_unchanged"]
            return {"verdict": "PASS" if ok else "FAIL", "probes": per, "model": r.get("model")}
        if key == "t16":
            r = json.loads((folder / "run3_primary" / "t16_results.json").read_text(encoding="utf-8"))
            checks = {k: c.get("verdict") for k, c in r["checks"].items()}
            if r.get("overall") == "PASS":
                return {"verdict": "PASS", "probes": checks}
            return {"verdict": "FAIL_SYNC_NOT_ALLOWED", "overall": r.get("overall"), "probes": checks,
                    "why": "simultaneous execution not passed; sequential execution only (T16-3)"}
        res = folder / "ACCEPTANCE_RESULTS.json"  # the semantic live evidence states one verdict per item
        if res.is_file():
            items = json.loads(res.read_text(encoding="utf-8"))["items"]
            if key in items:
                return items[key]
        return {"verdict": "NOT_TESTED", "why": f"no result for {key} in {folder.name}"}
    except (OSError, ValueError, KeyError) as exc:
        return {"verdict": "NOT_TESTED", "why": f"unreadable evidence: {exc}"}


def derive(item: dict, tests: dict, lives: list[dict]) -> str:
    outcomes = [o for n in item["tests"] for o in tests[n].values()]
    if any(o in ("FAIL", "ERROR", "not_run") for o in outcomes):
        return "FAIL"
    lv = [x["verdict"] for x in lives]
    if any(v == "FAIL" for v in lv):
        return "FAIL"
    if item["id"] == "T16":
        return "FAIL（同步不允許）→ 依 T16-3 只依序執行" if all(v in ("PASS", "FAIL_SYNC_NOT_ALLOWED") for v in lv) \
            else "PARTIAL"
    if all(v == "PASS" for v in lv):
        return "PASS"
    return "PARTIAL"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    names = sorted({n for it in MATRIX for n in it["tests"]})
    tests = run_tests(names)
    folders = sorted({f for it in MATRIX for f, _ in it["live"]})
    integrity = {f: sums_ok(REPO / f) for f in folders}
    rows = []
    for it in MATRIX:
        t = {n: tests[n] for n in it["tests"]}
        lives = [{"folder": f, "key": k, **live_verdict(REPO / f, k)} for f, k in it["live"]]
        rows.append({**it, "tests": t, "live": lives, "status": derive(it, tests, lives)})
    from smpf_mas import ENGINE_VERSION
    commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=REPO, capture_output=True, text=True).stdout.strip()
    doc = {"engine_version": ENGINE_VERSION, "commit": commit, "python": sys.version.split()[0],
           "evidence_integrity": integrity, "items": rows}
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    for r in rows:
        n_t = sum(len(v) for v in r["tests"].values())
        print(f"{r['id']:6} {r['status']:12} tests={n_t} live={[x['verdict'] for x in r['live']]}")
    return 0 if not any(r["status"] == "FAIL" for r in rows) else 1


if __name__ == "__main__":
    raise SystemExit(main())
