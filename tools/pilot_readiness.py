#!/usr/bin/env python3
"""Development-pilot readiness report (PASS / WARNING / BLOCKED per case). Read-only: starts no run, writes no pilot.

    python tools/pilot_readiness.py --orchestrator-model claude-sonnet-5-5 \\
        [--source-archive TEST_G_INTERVIEW15=/path/a.zip] [--source-archive DEV2_AC_INTERVIEW8=/path/b.zip] \\
        [--model-self-report "..."] [--out report.md] [--snapshot-dir DIR]

Per case it runs: config validation, per-case scope, approved-parameter checks, A/B1/B2 identity, ranking policy,
intake confirmation and authorization flags, evidence provenance, the `pilot init --dry-run` checks, code cleanliness,
pinned calculator, model declaration and versions. BLOCKED = something the engine or the project rules refuse, or code
that is not committed (not reproducible). WARNING = open researcher decisions or unverifiable facts that do not stop
the run. Nothing here assigns a score, an approval or a missing piece of evidence."""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from smpf_mas import ENGINE_VERSION, METHOD_VERSION, ranking_policy, scoring  # noqa: E402
from smpf_mas.cases import load_case  # noqa: E402
from smpf_mas.pilot import core, environment as envmod, mechanisms  # noqa: E402
from smpf_mas.util import read_json, sha256_obj  # noqa: E402
from smpf_mas.workflow import _bind_ur_limit_policy, validate_config  # noqa: E402

CASES = ("TEST_G_INTERVIEW15", "DEV2_AC_INTERVIEW8")
RANK = {"PASS": 0, "WARNING": 1, "BLOCKED": 2}


def _git(*args) -> str:
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True).stdout


def _code_cleanliness(case: str) -> dict:
    files = [p.relative_to(ROOT).as_posix() for p in envmod.code_files(ROOT)]
    extra = [f"configs/pilot_v0108_{case}.json", "configs/pilot_v0108_TEMPLATE.json", "configs/approved",
             "tools/make_devpilot_configs.py"]
    out = _git("status", "--porcelain=v1", "--untracked-files=all", "--", *files, *extra)
    dirty = [ln for ln in out.splitlines() if ln.strip()]
    return {"head": _git("rev-parse", "HEAD").strip(), "dirty": dirty}


def _model_setting() -> str | None:
    """Only the `model` key of the user's Claude Code settings (nothing else is read or printed)."""
    try:
        return json.loads((Path.home() / ".claude" / "settings.json").read_text(encoding="utf-8")).get("model")
    except Exception:  # noqa: BLE001 - absent settings are a fact, not an error
        return None


def check_case(case_id: str, orch_model: str | None, archives: dict) -> dict:
    checks = []

    def add(cid, status, detail, action=None):
        checks.append({"id": cid, "status": status, "detail": detail, "action": action})

    cfg_path = ROOT / "configs" / f"pilot_v0108_{case_id}.json"
    bundle = ROOT / "data" / "intake" / case_id / f"{case_id}.bundle.json"
    raw = read_json(cfg_path)
    # --- configuration
    try:
        cfg = _bind_ur_limit_policy(validate_config(raw), case_id)
        add("config_valid", "PASS", f"validate_config accepted {cfg_path.name}; config sha256 {sha256_obj(cfg)[:16]}")
    except ValueError as exc:
        add("config_valid", "BLOCKED", str(exc)[:300], "fix the config")
        return {"case_id": case_id, "checks": checks}
    add("per_case_scope", "PASS" if raw.get("intended_case_id") == case_id else "BLOCKED",
        f"intended_case_id = {raw.get('intended_case_id')!r}")
    add("evaluation_mode", "PASS" if raw.get("evaluation_mode") == "DEVELOPMENT" and not raw.get("formal_evaluation")
        else "BLOCKED", f"evaluation_mode = {raw.get('evaluation_mode')}, formal_evaluation = {raw.get('formal_evaluation')}")
    soc, ab, md = raw["soc_weights_approval"], raw["integration_weights_approval"], raw["method_decision"]
    exact = all(abs(v - 1 / 3) < 1e-15 for v in soc["weights"].values())
    add("approved_parameters", "PASS" if exact and ab["weights"] == {"alpha": 0.5, "beta": 0.5} and md["method"] ==
        ranking_policy.PRIMARY and soc["decision_id"] == ab["decision_id"] == md["decision_id"] else "BLOCKED",
        f"SOC {soc['weights']} (ratio {soc.get('source_ratio')}); alpha/beta {ab['weights']}; method {md['method']}; "
        f"decision {md['decision_id']}; provenance {soc['provenance']}; {soc.get('parameter_status')}")
    add("not_frozen_not_formal", "PASS", "frozen = false; the settings are development-test parameters, not validated, "
        "not formal-evaluation parameters")
    # --- A / B1 / B2 identity
    specs = mechanisms.build_variants(cfg, ["A", "B1", "B2"], None, "real")
    same = all(s["config"] == specs[0]["config"] and not s["config_delta"] for s in specs)
    add("a_b1_b2_identical_parameters", "PASS" if same else "BLOCKED",
        "A, B1 and B2 receive one identical config (SOC weights, alpha/beta, method decision, mode, rule sets)"
        if same else "the variant configs differ")
    pol = ranking_policy.describe(cfg)
    add("ranking_policy", "PASS" if pol["enforced"] and pol["primary"] == ranking_policy.PRIMARY else "BLOCKED",
        f"{pol['policy_id']}: primary {pol['primary']}, supplementary {pol['supplementary_sensitivity']}, "
        f"comparison {pol['comparison']}")
    # --- case, intake, dry run
    case = load_case(bundle)
    ok, why = core._intake_ok(case)
    add("intake_confirmed", "PASS" if ok else "BLOCKED", f"confirmed by the researcher's intake record ({case.input_hash[:16]})"
        if ok else str(why))
    auth = case.authorization or {}
    flags_ok = all(auth.get(k) for k in ("deidentified", "research_use_approved", "external_ai_processing_approved"))
    add("authorization_flags", "PASS" if flags_ok else "BLOCKED",
        f"recorded in the confirmed intake (origin: researcher's form): {auth}")
    add("ethics_and_training_setting", "WARNING",
        "OD-9 is still open: whether the ethics review covers Claude Code processing of de-identified data and the "
        "subscription's data-training setting. The flags above are the researcher's recorded authorization; the wider "
        "confirmation is not on record.", "researcher confirms OD-9 in writing")
    dry = core.init_pilot(f"READINESS-{case_id}", bundle, cfg_path, ["A", "B1", "B2"],
                          root=ROOT / "pilot_testing", orchestrator_model=orch_model, dry_run=True)
    add("pilot_init_dry_run", "PASS", f"all `pilot init` checks passed (nothing written); flags: "
        f"{[f['code'] for f in dry['flags']]}")
    # --- evidence provenance
    ep = raw.get("evidence_provenance")
    if ep == "simulated_interview_evidence":
        add("evidence_provenance", "WARNING",
            "declared SIMULATED interviews (TEST ONLY) and labelled as such in the manifest, flags, report and exports; "
            f"the confirmed intake still labels the case '{case.case_type}' / research_data (data not altered). Results are "
            "development results, not authentic research data.", "researcher may correct the intake label")
    else:
        add("evidence_provenance", "WARNING",
            "declared research_data_per_intake: taken from the confirmed intake record, not independently verified; "
            "the intake confirmation carries the acknowledged warning FORM_FIELD_BLANK_OR_INVALID; whether this case is "
            "reserved for the formal evaluation is not recorded.", "researcher confirms this is not a formal-evaluation case")
    arc = archives.get(case_id)
    if arc:
        info = core._archive_info(Path(arc), bundle.parent)
        linked = bool(info["hash_linked_to_intake"])
        add("source_archive_link", "PASS" if linked else "WARNING",
            f"archive sha256 {info['sha256'][:16]}; {'hash-linked to the intake record: ' + str(info['hash_linked_to_intake']) if linked else info['link_status']}",
            None if linked else "researcher confirms the imported files equal the archive contents")
    else:
        add("source_archive_link", "WARNING", "no source archive given; hash link not checked")
    add("a_may_fail_by_design", "WARNING",
        "condition A has no human channel: any SOC abstention or missing valid k candidate stops A at Stage 2/3 and is "
        "recorded as `failed` (OD-12, OD-28), without imputation. DEV2's B1 run had 18-22 SOC abstentions "
        "(RD-SIM-SOC-20261121, RD-SIM-V0108-20261121); no record was found for TEST_G. A's failure is a result, not a "
        "defect.", "researcher accepts this, or decides how abstentions are handled")
    return {"case_id": case_id, "config_sha256": sha256_obj(cfg), "input_hash": case.input_hash, "checks": checks,
            "dry_run_flags": [f["code"] for f in dry["flags"]]}


def global_checks(orch_model, self_report) -> list:
    out = []

    def add(cid, status, detail, action=None):
        out.append({"id": cid, "status": status, "detail": detail, "action": action})

    add("calculator_pinned", "PASS" if scoring.scoring_file_digest() == scoring.PINNED_SHA256 else "BLOCKED",
        f"sha256 {scoring.PINNED_SHA256[:16]} (Min-Max, (x-1)/6, Step 12, Step 13 unchanged)")
    dm = envmod.declared_models()
    add("subagent_models_consistent", "PASS" if dm["identical"] else "BLOCKED",
        f"all subagent definitions declare {sorted(set(dm['per_subagent'].values()))} (identical: {dm['identical']})")
    setting = _model_setting()
    add("model_identity", "WARNING",
        f"declared session model: {orch_model or 'NOT DECLARED'}; the Claude Code setting is the alias {setting!r} (not a "
        "pinned ID); subagents use 'inherit', and Claude Code does not report a subagent's exact model ID (OD-9). "
        + (f"One self-report probe of a subagent returned: {self_report!r} (self-report, not verification). " if self_report else "")
        + "Consistency within a case therefore depends on not switching the model (/model) during the pilot.",
        "declare --orchestrator-model at init and do not switch the model; decide whether to pin `model:` in the agents (OD-9)")
    cli = envmod.claude_code_version()
    add("claude_code_cli", "PASS" if cli else "WARNING", f"Claude Code CLI {cli or 'version not reported by the tool'}")
    add("engine_and_rules", "WARNING",
        f"engine {ENGINE_VERSION}; method {METHOD_VERSION}; configs use handbook_rules v0.10.8 + CSI-0.1; "
        "evaluation_mode DEVELOPMENT is a handbook v0.10.9-dev feature. Both handbook versions are development versions "
        "not yet ratified by the researcher (RD-V0108-20261121, RD-V0109-20261122).",
        "researcher names the handbook basis for the pilots")
    return out


def render(res: dict) -> str:
    L = ["# 開發試行就緒報告（TEST_G_INTERVIEW15、DEV2_AC_INTERVIEW8）", "",
         f"- 引擎 {res['engine']}；git HEAD `{res['git_head']}`；程式指紋 `{res['code_fingerprint'][:16]}`；"
         f"確定性程式封存 sha256 `{res['archive_sha256'][:16]}`",
         "- 唯讀檢查：沒有啟動任何 A/B 或消融執行，沒有寫入試行資料夾，沒有補任何分數、核准或證據。", "",
         "## 結論", "", "| 案例 | 狀態 | BLOCKED | WARNING |", "|---|---|---|---|"]
    for c in res["cases"]:
        L.append(f"| {c['case_id']} | **{c['overall']}** | {sum(x['status'] == 'BLOCKED' for x in c['all'])} | "
                 f"{sum(x['status'] == 'WARNING' for x in c['all'])} |")
    L += ["", "## 共通檢查（兩案例相同）", "", "| 檢查 | 狀態 | 說明 | 需要的動作 |", "|---|---|---|---|"]
    for x in res["global"]:
        L.append(f"| {x['id']} | {x['status']} | {x['detail']} | {x['action'] or ''} |")
    for c in res["cases"]:
        L += ["", f"## {c['case_id']}：{c['overall']}", "", "| 檢查 | 狀態 | 說明 | 需要的動作 |", "|---|---|---|---|"]
        for x in c["checks"]:
            L.append(f"| {x['id']} | {x['status']} | {x['detail']} | {x['action'] or ''} |")
        L.append(f"| code_committed | {c['code']['status']} | {c['code']['detail']} | {c['code']['action'] or ''} |")
    return "\n".join(L) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--orchestrator-model")
    ap.add_argument("--source-archive", action="append", default=[], metavar="CASE=PATH")
    ap.add_argument("--model-self-report")
    ap.add_argument("--out")
    ap.add_argument("--snapshot-dir")
    args = ap.parse_args(argv)
    archives = dict(a.split("=", 1) for a in args.source_archive)
    glob = global_checks(args.orchestrator_model, args.model_self_report)
    fp = envmod.code_fingerprint()
    snap = hashlib.sha256()
    if args.snapshot_dir:
        Path(args.snapshot_dir).mkdir(parents=True, exist_ok=True)
        dest = Path(args.snapshot_dir) / "devpilot_code_snapshot.tar.gz"
        envmod.code_archive(dest)
        snap.update(dest.read_bytes())
    cases = []
    for cid in CASES:
        r = check_case(cid, args.orchestrator_model, archives)
        cl = _code_cleanliness(cid)
        r["code"] = ({"status": "PASS", "detail": f"code and configs match git HEAD {cl['head'][:12]}", "action": None}
                     if not cl["dirty"] else
                     {"status": "BLOCKED", "detail": f"{len(cl['dirty'])} uncommitted or untracked code/config files, e.g. "
                      f"{cl['dirty'][:3]}", "action": "commit or revert before `pilot init` (reproducibility)"})
        r["all"] = r["checks"] + [dict(id="code_committed", **r["code"])] + glob
        r["overall"] = max((x["status"] for x in r["all"]), key=RANK.get)
        cases.append(r)
    res = {"engine": ENGINE_VERSION, "git_head": _git("rev-parse", "HEAD").strip(), "code_fingerprint": fp["digest"],
           "archive_sha256": snap.hexdigest() if args.snapshot_dir else "(not written)", "global": glob, "cases": cases}
    text = render(res)
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
    sys.stdout.write(json.dumps({"engine": res["engine"], "git_head": res["git_head"],
                                 "code_fingerprint": fp["digest"], "archive_sha256": res["archive_sha256"],
                                 "overall": {c["case_id"]: c["overall"] for c in cases}}, ensure_ascii=False, indent=2) + "\n")
    return 2 if any(c["overall"] == "BLOCKED" for c in cases) else 0


if __name__ == "__main__":
    raise SystemExit(main())
