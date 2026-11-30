"""Pilot lifecycle: init -> start (per variant) -> next / advance (loop with subagents and people) -> record-usage
-> collect -> verify. See smpf_mas/pilot/__init__.py for the directory layout.

Isolation rules enforced here:
* a pilot directory is created once and never overwritten; every run of the pilot lives inside it;
* the pilot root may not lie inside the protected research folders (data/, runs/, backups/, pilot/, 07_Pilot_Cases/,
  configs/); those folders are fingerprinted at init and compared by `verify`;
* every variant loads the SAME byte copy of the confirmed case bundle (hash-checked at every start);
* the code that shapes a run is fingerprinted at init; a later start / advance under changed code is refused
  unless the person gives a reason, which is recorded and reported;
* nothing here writes a stage output, a decision or an expert score.
"""
from __future__ import annotations

import csv
import re
import shutil
from pathlib import Path

from .. import CONDITIONS, ENGINE_VERSION, METHOD_VERSION, SCHEMA_VERSION, ranking_policy, scoring
from ..cases import load_case
from ..util import ROOT, now_iso, read_json, sha256_obj, write_json
from . import PILOT_TOOL_VERSION, environment as envmod, mechanisms
from .ledger import Ledger, session_info

DEFAULT_ROOT = ROOT / "pilot_testing"
PILOT_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{2,63}$")
INTAKE_SIBLINGS = ("intake_confirmation", "intake_manifest", "intake_report", "intake_summary", "research_intake")
EXPERT_SLOT = "EXPERT_SCORES_PENDING.json"
TABLES = ("runs", "ur", "dr", "relations", "importance", "soc", "rankings", "gates", "human_decisions", "tasks",
          "errors")

BY_DESIGN_DIFFERENCES = [
    "A 由同一個 smpf-single-llm 子代理依序完成全部任務；B 由六個領域／品質子代理分工（08/04）。",
    "A 的任務封包不含 MAS 角色規格（04_Agent_Roles_and_Permissions），其餘指令、規則段落、輸入與輸出 Schema 相同。",
    "A 沒有獨立 QC、Stage Gate、協調治理與條件式人工升級；交接或計算失敗即記為 failed，不重試（OD-12）。",
    "A 的 k_i 只採用狀態為 valid 的 AI 候選（標示 ai_candidate_unreviewed），B 預設由人逐筆接受（OD-28、OD-25）。",
    "A 不經 G1 核准，交給第二階段的是自身非 abstain 的 UR；B 交的是 G1 核准集合。",
    "B 的 SOC 候選分數在 G3 需人工核准（預設 all_candidates，OD-3）；A 直接使用候選分數。",
    "每個封包都是新的子代理對話；兩條件都只靠 Shared Memory 與結構化交接取得前階段結果。",
    "子代理宣告 model: inherit，實際模型取決於派送子代理的主對話；無法設定 temperature／seed（OD-9、OD-18）。",
]


class PilotError(RuntimeError):
    pass


# ------------------------------------------------------------------ helpers
def _protected_dirs() -> list[Path]:
    return [ROOT / r for r in envmod.PROTECTED_ROOTS]


def _check_root(root: Path) -> None:
    for p in _protected_dirs():
        if envmod.is_inside(root, p):
            raise PilotError(f"the pilot root {root} lies inside the protected folder {p}; choose a separate folder "
                             f"(default {DEFAULT_ROOT})")


def _copy_case(case_path: Path, dest: Path) -> Path:
    case_path = Path(case_path)
    if case_path.is_dir():
        target = dest / case_path.name
        shutil.copytree(case_path, target, ignore=shutil.ignore_patterns("__pycache__", ".DS_Store"))
        return target
    dest.mkdir(parents=True, exist_ok=True)
    target = dest / case_path.name
    shutil.copy2(case_path, target)
    stem = case_path.name[: -len(".bundle.json")] if case_path.name.endswith(".bundle.json") else case_path.stem
    for sib in INTAKE_SIBLINGS:
        src = case_path.parent / f"{stem}.{sib}.json"
        if src.is_file():
            shutil.copy2(src, dest / src.name)
    return target


def _file_hashes(base: Path) -> dict:
    if base.is_file():
        return {base.name: envmod.sha256_file(base)}
    return {p.relative_to(base).as_posix(): envmod.sha256_file(p) for p in sorted(base.rglob("*")) if p.is_file()}


def _intake_ok(case) -> tuple[bool, str | None]:
    from ..intake.common import IntakeError
    from ..intake.pipeline import require_confirmed
    try:
        require_confirmed(case)
        return True, None
    except IntakeError as exc:
        return False, f"{exc.code}: {exc.detail}"


def _archive_info(path: Path, intake_dir: Path | None) -> dict:
    """Hashes of an original source archive (never copied: it may hold identifying raw data). Members are hashed in
    memory and compared with the hashes the intake manifest recorded."""
    import zipfile
    info = {"file_name": path.name, "sha256": envmod.sha256_file(path), "size_bytes": path.stat().st_size,
            "members": [], "hash_linked_to_intake": [], "copied_into_pilot": False}
    recorded = {}
    if intake_dir is not None:
        for mp in intake_dir.glob("*.intake_manifest.json"):
            m = read_json(mp)
            if (m.get("form_export") or {}).get("sha256"):
                recorded[m["form_export"]["sha256"]] = "form_export"
            for s in m.get("sources") or []:
                if s.get("sha256"):
                    recorded[s["sha256"]] = f"source {s.get('source_id')}"
    if zipfile.is_zipfile(path):
        import hashlib
        with zipfile.ZipFile(path) as zf:
            for zi in zf.infolist():
                if zi.is_dir() or zi.filename.startswith("__MACOSX/"):
                    continue
                name = zi.filename
                if not zi.flag_bits & 0x800:
                    try:
                        name = name.encode("cp437").decode("utf-8")
                    except (UnicodeEncodeError, UnicodeDecodeError):
                        pass
                h = hashlib.sha256(zf.read(zi)).hexdigest()
                info["members"].append({"name": name, "sha256": h, "size_bytes": zi.file_size})
                if h in recorded:
                    info["hash_linked_to_intake"].append({"member": name, "matches": recorded[h]})
    info["link_status"] = ("hash_linked" if info["hash_linked_to_intake"] else
                           "not_hash_linked (the intake used converted / re-exported files; equivalence is not "
                           "established by hash)")
    return info


def _preregistration(cfg: dict) -> dict:
    from .. import rules_r3
    if rules_r3.is_r3(cfg):  # engine 0.15.0: R3 derives alpha/beta and the final method from the registration
        reg = bool(cfg.get("ranking_policy_registration"))
        return {"soc_weights_approval": bool(cfg.get("soc_weights_approval")),
                "integration_weights_approval": reg, "method_decision": reg}
    return {"soc_weights_approval": bool(cfg.get("soc_weights_approval")),
            "integration_weights_approval": bool(cfg.get("integration_weights_approval")),
            "method_decision": bool(cfg.get("method_decision"))}


def _manifest_path(pdir: Path) -> Path:
    return pdir / "pilot_manifest.json"


def _ledger(pdir: Path) -> Ledger:
    return Ledger(pdir / "pilot_ledger.jsonl")


def _usage_ledger(pdir: Path) -> Ledger:
    return Ledger(pdir / "usage" / "usage_ledger.jsonl")


def load_manifest(pdir) -> dict:
    pdir = Path(pdir).resolve()  # absolute: run.json stores absolute task-packet paths
    mp = _manifest_path(pdir)
    if not mp.is_file():
        raise PilotError(f"{pdir} is not a pilot directory (pilot_manifest.json missing)")
    man = read_json(mp)
    recorded = (pdir / "pilot_manifest.sha256").read_text(encoding="utf-8").split()[0]
    if envmod.sha256_file(mp) != recorded:
        raise PilotError("pilot_manifest.json was changed after `pilot init` (hash mismatch); the pilot is no longer "
                         "a frozen record")
    return man


def _check_inputs(pdir: Path, man: dict) -> list[str]:
    problems = []
    base = pdir / man["inputs"]["case_copy"]
    now = _file_hashes(base)
    if now != man["inputs"]["case_copy_files"]:
        problems.append("the input case copy changed after init")
    for rel, h in man["inputs"]["config_files"].items():
        p = pdir / rel
        if not p.is_file() or envmod.sha256_file(p) != h:
            problems.append(f"{rel} changed after init")
    return problems


def _code_drift(man: dict) -> dict:
    now = envmod.code_fingerprint()
    diff = envmod.fingerprint_diff(man["environment"]["code_fingerprint"], now)
    return {"drift": now["digest"] != man["environment"]["code_fingerprint"]["digest"], "now_digest": now["digest"],
            **diff}


def _formal(pdir: Path) -> bool:
    p = pdir / "inputs" / "base_config.json"
    try:
        return bool(read_json(p).get("formal_evaluation")) if p.is_file() else False
    except (OSError, ValueError):
        return True  # an unreadable base config is treated as formal: no override is accepted


def _guard_code(pdir: Path, man: dict, reason: str | None, action: str, orchestrator_model: str | None) -> dict:
    drift = _code_drift(man)
    if drift["drift"]:
        if _formal(pdir):  # 0.13.0 (C04/D04 T08): a hash or version mismatch is never overridden by a person
            raise PilotError(f"the engine / prompt / rule files changed since `pilot init` "
                             f"({(drift['changed'] + drift['added'] + drift['removed'])[:5]}); in a formal evaluation "
                             "this stops the run and cannot be acknowledged (--allow-code-drift is refused)")
        if not (reason or "").strip():
            raise PilotError(f"the engine / prompt / rule files changed since `pilot init` ({len(drift['changed'])} "
                             f"changed, {len(drift['added'])} added, {len(drift['removed'])} removed, e.g. "
                             f"{(drift['changed'] + drift['added'] + drift['removed'])[:5]}); conditions run under "
                             "different code are not comparable. Restore the code, start a new pilot, or give "
                             "--allow-code-drift REASON (recorded and reported)")
        _ledger(pdir).append("code_drift_acknowledged", {"action": action, "reason": reason, **drift},
                             session_info(orchestrator_model))
    return drift


def bindings(pdir) -> list[dict]:
    pdir = Path(pdir).resolve()  # absolute: run.json stores absolute task-packet paths
    out = []
    for bp in sorted((pdir / "variants").glob("*/rep*/binding.json")):
        b = read_json(bp)
        b["binding_path"] = bp.relative_to(pdir).as_posix()
        out.append(b)
    return out


def _run_dir(pdir: Path, b: dict) -> Path:
    return pdir / b["run_dir"]


# ------------------------------------------------------------------ init
def init_pilot(pilot_id: str, case_path, config_path, variants=("A", "B1"), root=None,
               exploratory: dict | None = None, orchestrator_model: str | None = None, purpose: str = "",
               initiated_by: str | None = None, source_archives=(), allow_incomplete_preregistration: str | None = None,
               dry_run: bool = False) -> dict:
    from ..workflow import _bind_ur_limit_policy, validate_config
    from ..isolation.package import refuse_in_package
    refuse_in_package("a pilot")  # 0.14.0 (R3 B2, C01): one condition per execution package
    if not PILOT_ID.match(pilot_id or ""):
        raise PilotError("pilot id: 3-64 characters, letters, digits, '_', '-', '.'; must start with a letter or digit")
    root = (Path(root) if root else DEFAULT_ROOT).resolve()
    _check_root(root)
    pdir = root / pilot_id
    if pdir.exists():
        raise PilotError(f"{pdir} already exists; a pilot is never overwritten (choose a new pilot id)")
    case_path = Path(case_path)
    case = load_case(case_path)
    ok, why = _intake_ok(case)
    if not ok:
        raise PilotError(f"the case bundle is not confirmed by the researcher ({why}); Stage 1 may not start")
    raw_cfg = read_json(config_path)
    try:
        cfg = _bind_ur_limit_policy(validate_config(raw_cfg), case.case_id)
    except ValueError as exc:
        raise PilotError(str(exc)) from exc
    intended = cfg.get("intended_case_id")  # engine 0.11.2: a per-case config is used for its own case only
    if intended and intended != case.case_id:
        raise PilotError(f"this config was prepared for case {intended!r}, not {case.case_id!r}; use the config of the "
                         "case being piloted (each case has its own pilot config)")
    if not ranking_policy.applies(cfg):  # engine 0.11.1 (RD-RANKING-STAGE-20261122)
        raise PilotError("a pilot runs under the M-primary rule sets (handbook_rules v0.10.7 / v0.10.8) or a formal "
                         "config: multiplicative M is the primary and final ranking, P the supplementary sensitivity "
                         "analysis, QFD-only the comparison, the same for A, B1 and B2 (RD-RANKING-STAGE-20261122). "
                         "This config uses an earlier rule set.")
    variants = list(variants)
    try:
        specs = mechanisms.build_variants(cfg, variants, exploratory, case.case_type)
    except mechanisms.VariantError as exc:
        raise PilotError(str(exc)) from exc
    from .. import rules_r3  # engine 0.15.0 (R3 B3, T13): B2 refused for R3 / formal before the pilot exists
    for sp in specs:
        why = rules_r3.condition_problem(cfg, sp["engine_condition"])
        if why:
            raise PilotError(f"variant {sp['variant_id']}: {why}")
    prereg = _preregistration(cfg)
    flags = []
    if "A" in variants and not all(prereg.values()):
        missing = [k for k, v in prereg.items() if not v]
        msg = (f"condition A has no in-run human channel: {missing} must be pre-registered in the config (08/04, "
               "OD-13, OD-21); otherwise A fails at Stage 3/4 or the final orders cannot be compared")
        if not (allow_incomplete_preregistration or "").strip():
            raise PilotError(msg + ". Fill them in (real, recorded human decisions) or pass "
                             "--allow-incomplete-preregistration REASON (recorded and reported)")
        flags.append({"code": "PREREGISTRATION_INCOMPLETE", "missing": missing,
                      "reason": allow_incomplete_preregistration, "message": msg})
    auth = case.authorization or {}
    if not auth.get("external_ai_processing_approved"):
        flags.append({"code": "EXTERNAL_AI_NOT_APPROVED", "message": "the claude_code backend writes no packet for "
                      "this case (external AI processing not approved); only file / none backends can run"})
    if case.case_type == "synthetic":
        flags.append({"code": "SYNTHETIC_CASE", "message": "engineering smoke test only, not research evidence"})
    ep = cfg.get("evidence_provenance")
    if ep == "simulated_interview_evidence":
        flags.append({"code": "SIMULATED_EVIDENCE", "message": "the researcher declares this evidence to be simulated "
                      "interviews (TEST ONLY); results are development / engineering results, not authentic research data"})
        if case.case_type == "real":
            flags.append({"code": "CASE_TYPE_LABEL_CONFLICT", "message": "the confirmed intake record labels this case "
                          "'real' / research_data although the evidence is declared simulated; the intake data is "
                          "unchanged and the declaration governs how results are described"})
    elif ep == "synthetic_engineering_case":
        flags.append({"code": "SYNTHETIC_EVIDENCE_DECLARED", "message": "engineering fixture; not research evidence"})
    if not cfg.get("frozen"):
        flags.append({"code": "CONFIG_NOT_FROZEN", "message": "pilot / development comparison, not a formal "
                      "evaluation (08/03)"})
    dm = envmod.declared_models()
    if not dm["identical"]:
        flags.append({"code": "SUBAGENT_MODELS_DIFFER", "message": "the .claude/agents definitions declare different "
                      "models", "models": dm["per_subagent"]})
    if not orchestrator_model:
        flags.append({"code": "ORCHESTRATOR_MODEL_NOT_DECLARED", "message": "no --orchestrator-model given; the model "
                      "behind 'inherit' is not recorded"})
    if cfg.get("formal_evaluation"):  # 0.14.0 (R3 B2, C05 / D06): a formal evaluation needs a registered model
        unknown = sorted(s for s, m in dm["per_subagent"].items() if m in ("inherit", "undeclared"))
        if unknown or not orchestrator_model or not dm["identical"]:
            raise PilotError("refused: a formal evaluation needs one registered model for every LLM agent (D06); "
                             f"'inherit' is not a verified model (C05) - subagents declaring inherit: {unknown}, "
                             f"orchestrator model declared: {orchestrator_model or 'no'}")

    if dry_run:  # engine 0.11.2: every check above, nothing written, nothing copied
        return {"dry_run": True, "pilot_id": pilot_id, "would_create": str(pdir),
                "case": {"case_id": case.case_id, "case_type": case.case_type, "input_hash": case.input_hash,
                         "intake_confirmed": ok, "authorization": case.authorization or {},
                         "evidence_provenance": ep},
                "variants": [{k: s[k] for k in ("variant_id", "engine_condition", "role", "exploratory")} for s in specs],
                "config_sha256": sha256_obj(cfg), "preregistration": prereg,
                "ranking_policy": ranking_policy.describe(cfg), "flags": flags,
                "declared_subagent_models": dm, "orchestrator_model_declared": orchestrator_model}
    protected = envmod.tree_fingerprint()          # before anything is written
    code_fp = envmod.code_fingerprint()
    pdir.mkdir(parents=True)
    try:
        return _init_body(pdir, pilot_id, case_path, case, config_path, cfg, specs, prereg, flags, protected, code_fp,
                          dm, auth, ok, orchestrator_model, purpose, initiated_by, source_archives)
    except BaseException:
        shutil.rmtree(pdir, ignore_errors=True)  # a failed init leaves nothing behind
        raise


def _init_body(pdir, pilot_id, case_path, case, config_path, cfg, specs, prereg, flags, protected, code_fp, dm, auth,
               ok, orchestrator_model, purpose, initiated_by, source_archives) -> dict:
    for sub in ("inputs", "environment", "variants", "usage", "collected", "reports", "expert_evaluation"):
        (pdir / sub).mkdir()
    copy_target = _copy_case(case_path, pdir / "inputs" / "case")
    copy_case = load_case(copy_target)
    if copy_case.input_hash != case.input_hash:
        raise PilotError("the copied case does not reproduce the original input hash; nothing was kept")
    ok_copy, why_copy = _intake_ok(copy_case)
    if not ok_copy:
        raise PilotError(f"the copied bundle fails the intake confirmation check ({why_copy}); nothing was kept")
    case_copy_rel = copy_target.relative_to(pdir).as_posix()
    copy_base = copy_target if copy_target.is_dir() else copy_target.parent
    write_json(pdir / "inputs" / "base_config.json", cfg)
    config_files = {"inputs/base_config.json": envmod.sha256_file(pdir / "inputs" / "base_config.json")}
    vlist = []
    for s in specs:
        vdir = pdir / "variants" / s["variant_id"]
        vdir.mkdir()
        write_json(vdir / "config.json", s["config"])
        rel = f"variants/{s['variant_id']}/config.json"
        config_files[rel] = envmod.sha256_file(vdir / "config.json")
        vlist.append({k: v for k, v in s.items() if k != "config"} | {"config_file": rel,
                                                                       "config_sha256": sha256_obj(s["config"])})
    intake_dir = case_path.parent if case_path.is_file() else None
    archives = [_archive_info(Path(a), intake_dir) for a in source_archives]
    write_json(pdir / "inputs" / "source_archives.json", {"archives": archives, "note": "hashes only; archives are "
                                                          "never copied into the pilot (they may hold raw data)"})
    write_json(pdir / "environment" / "protected_paths_at_init.json", protected)
    write_json(pdir / "environment" / "code_fingerprint.json", code_fp)
    archive = envmod.code_archive(pdir / "environment" / "code_snapshot.tar.gz")
    env = {"captured_at": now_iso(), "git": envmod.git_state(), "runtime": envmod.runtime_info(),
           "declared_subagent_models": dm, "orchestrator_model_declared": orchestrator_model,
           "versions": {"engine_version": ENGINE_VERSION, "method_version": METHOD_VERSION,
                        "schema_version": SCHEMA_VERSION, "scoring_sha256": scoring.PINNED_SHA256,
                        "scoring_file_ok": scoring.scoring_file_digest() == scoring.PINNED_SHA256,
                        "pilot_tool_version": PILOT_TOOL_VERSION}}
    write_json(pdir / "environment" / "environment.json", env)
    _write_expert_slot(pdir, pilot_id)
    manifest = {
        "manifest_type": "smpf_pilot_manifest", "pilot_tool_version": PILOT_TOOL_VERSION, "pilot_id": pilot_id,
        "created_at": now_iso(), "purpose": purpose, "initiated_by": initiated_by,
        "status_note": "pilot / development testing; not a formal evaluation and not empirical validation",
        "case": {"case_id": case.case_id, "case_type": case.case_type, "title": case.title,
                 "source_format": case.source_format, "original_path": str(case_path.resolve()),
                 "input_hash": case.input_hash, "evidence_items": len(case.evidence), "authorization": auth,
                 "intake_confirmed": ok, "evidence_provenance": cfg.get("evidence_provenance")},
        "inputs": {"case_copy": case_copy_rel, "case_copy_files": _file_hashes(copy_target),
                   "case_copy_base": copy_base.relative_to(pdir).as_posix(),
                   "config_source_path": str(Path(config_path).resolve()),
                   "config_source_sha256": envmod.sha256_file(Path(config_path)),
                   "base_config_sha256": sha256_obj(cfg), "config_files": config_files,
                   "source_archives": [{k: a[k] for k in ("file_name", "sha256", "link_status")} for a in archives]},
        "preregistration": prereg,
        "ranking_policy": ranking_policy.describe(cfg),
        "variants": vlist,
        "environment": {"environment_file": "environment/environment.json",
                        "environment_sha256": envmod.sha256_file(pdir / "environment" / "environment.json"),
                        "code_fingerprint": {"digest": code_fp["digest"], "file_count": code_fp["file_count"],
                                             "files": code_fp["files"]},
                        "code_snapshot": archive, "git": env["git"], "versions": env["versions"],
                        "declared_subagent_models": dm, "orchestrator_model_declared": orchestrator_model},
        "protected_paths": {"file": "environment/protected_paths_at_init.json", "digest": protected["digest"],
                            "file_count": protected["file_count"], "roots": protected["roots"],
                            "never_read": protected["never_read"]},
        "expert_evaluation": {"slot": f"expert_evaluation/{EXPERT_SLOT}",
                              "slot_sha256": envmod.sha256_file(pdir / "expert_evaluation" / EXPERT_SLOT),
                              "status": "awaiting_expert_assessment"},
        "flags": flags,
        "condition_differences_by_design": BY_DESIGN_DIFFERENCES,
    }
    write_json(_manifest_path(pdir), manifest)
    (pdir / "pilot_manifest.sha256").write_text(f"{envmod.sha256_file(_manifest_path(pdir))}  pilot_manifest.json\n",
                                                encoding="utf-8")
    _ledger(pdir).append("pilot_created", {"pilot_id": pilot_id, "case_id": case.case_id, "input_hash": case.input_hash,
                                           "variants": [v["variant_id"] for v in vlist], "flags": [f["code"] for f in flags],
                                           "manifest_sha256": envmod.sha256_file(_manifest_path(pdir))},
                         session_info(orchestrator_model))
    _write_readme(pdir, manifest)
    return {"pilot_dir": str(pdir), "pilot_id": pilot_id, "case_id": case.case_id, "input_hash": case.input_hash,
            "variants": [{"variant_id": v["variant_id"], "role": v["role"], "engine_condition": v["engine_condition"]}
                         for v in vlist], "flags": flags,
            "next": [f"python -m smpf_mas pilot start {pdir} --variant {v['variant_id']} --backend claude_code"
                     for v in vlist]}


def _write_expert_slot(pdir: Path, pilot_id: str) -> None:
    write_json(pdir / "expert_evaluation" / EXPERT_SLOT, {
        "schema": "smpf-pilot-expert-evaluation-slot-0.1", "pilot_id": pilot_id,
        "status": "awaiting_expert_assessment", "filled_by_system": False,
        "blind_review_08_02": {"package_dir": None, "blinding_key": None, "ratings_import": None, "scores": None},
        # engine 0.15.0: Experiment 3 (expert operation tasks, ESS) is cancelled (v0.5 scope decision); its empty
        # `interaction_review_ess` slot is no longer created. Slots of earlier pilots stay as they are.
        "note": "Expert scores come only from actual expert assessment (08/02). The engine, the pilot tool and Claude "
                "never fill this file; `pilot collect` never reads it into the objective metrics. When the experts "
                "have rated, use `python -m smpf_mas eval blind-export` / `eval blind-import` and keep their files "
                "here next to this slot."})
    (pdir / "expert_evaluation" / "README.md").write_text(
        "# 專家評估（尚未施測）\n\n"
        "本資料夾只放**實際專家評估**的資料，系統與 Claude 不會填寫任何分數；`pilot collect` 也不會把這裡的內容併入客觀指標。\n\n"
        "1. A 與 B1 都完成且 `pilot collect` 的公平檢查未拒絕後，以 `python -m smpf_mas eval blind-export --a <A run> "
        "--b1 <B1 run> --experts E01,E02 --seed <預註冊種子> --scheme <independent|balanced> --out "
        "expert_evaluation/blind_package` 產生盲評包（08/02）。\n"
        "2. 專家回傳後以 `eval blind-import --key expert_evaluation/blind_package/researcher_only/blinding_key.json "
        "<records>` 匯入並解盲摘要。\n"
        f"3. `{EXPERT_SLOT}` 是空白佔位檔；`pilot verify` 會回報它是否仍維持未填狀態。\n", encoding="utf-8")


def _write_readme(pdir: Path, man: dict) -> None:
    lines = [f"# 試行測試 {man['pilot_id']}", "",
             f"- 案例：`{man['case']['case_id']}`（{man['case']['case_type']}），輸入雜湊 `{man['case']['input_hash'][:16]}…`",
             f"- 建立：{man['created_at']}；引擎 {man['environment']['versions']['engine_version']}；"
             f"程式指紋 `{man['environment']['code_fingerprint']['digest'][:16]}…`",
             f"- 目的：{man.get('purpose') or '（未填）'}", "",
             "## 變體", ""]
    for v in man["variants"]:
        lines.append(f"- **{v['variant_id']}**（引擎條件 {v['engine_condition']}）：{v['label_zh']}")
    lines += ["", "## 操作", "",
              "```", f"python -m smpf_mas pilot start {pdir} --variant <V> --backend claude_code",
              f"python -m smpf_mas pilot next {pdir}        # 待派送的子代理封包與待人工決策",
              f"python -m smpf_mas pilot advance {pdir}     # 子代理回答後推進所有執行",
              f"python -m smpf_mas pilot record-usage {pdir} --packet <task.json> --total-tokens N --tool-uses N --duration-ms N",
              f"python -m smpf_mas pilot collect {pdir}     # 快照、指標、公平／消融檢查與報告",
              f"python -m smpf_mas pilot verify {pdir}      # 完整性與隔離檢查", "```", "",
              "人工決策一律由研究者在本機介面（`python -m smpf_mas ui --runs-dir <variants/V/repNN/runs>`）或自行執行 "
              "`python -m smpf_mas decide` 完成；Claude 不代為決定。", "",
              "## 旗標", ""]
    lines += [f"- `{f['code']}`：{f['message']}" for f in man["flags"]] or ["- （無）"]
    (pdir / "README.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


# ------------------------------------------------------------------ start / next / advance
def start_variant(pdir, variant_id: str, backend_kind: str = "claude_code", fixtures=None, provenance=None,
                  replicate: int = 1, orchestrator_model: str | None = None,
                  allow_code_drift: str | None = None) -> dict:
    from ..runs import make_backend
    pdir = Path(pdir).resolve()  # absolute: run.json stores absolute task-packet paths
    man = load_manifest(pdir)
    spec = next((v for v in man["variants"] if v["variant_id"] == variant_id), None)
    if spec is None:
        raise PilotError(f"variant {variant_id!r} is not part of this pilot: {[v['variant_id'] for v in man['variants']]}")
    problems = _check_inputs(pdir, man)
    if problems:
        raise PilotError("; ".join(problems))
    if replicate < 1 or replicate > 99:
        raise PilotError("replicate must be 1-99")
    rep_dir = pdir / "variants" / variant_id / f"rep{replicate:02d}"
    if rep_dir.exists():
        raise PilotError(f"{rep_dir.relative_to(pdir)} already has a run; a run is never replaced (use another "
                         "--replicate for a repeated run)")
    drift = _guard_code(pdir, man, allow_code_drift, f"start {variant_id} rep{replicate:02d}", orchestrator_model)
    case = load_case(pdir / man["inputs"]["case_copy"])
    if case.input_hash != man["case"]["input_hash"]:
        raise PilotError("the input copy no longer reproduces the pilot's input hash")
    ok, why = _intake_ok(case)
    if not ok:
        raise PilotError(f"intake confirmation check failed on the pilot copy: {why}")
    cfg = read_json(pdir / spec["config_file"])
    try:
        backend = make_backend(backend_kind, case, fixtures, provenance)
    except ValueError as exc:
        raise PilotError(str(exc)) from exc
    runs_dir = rep_dir / "runs"
    cond = spec["engine_condition"]
    if cond not in CONDITIONS:
        raise PilotError(f"engine condition {cond} unknown")
    runs_dir.mkdir(parents=True)
    try:
        res, run_dir = _create_and_advance(case, cond, backend, cfg, runs_dir)
    except BaseException:
        if not any(runs_dir.glob("*/*/*/run.json")):  # the engine refused before creating a run: free the slot
            shutil.rmtree(rep_dir, ignore_errors=True)
        raise
    info = read_json(run_dir / "run.json")
    binding = {"variant_id": variant_id, "replicate": replicate, "engine_condition": cond, "role": spec["role"],
               "mechanism": spec.get("mechanism"), "exploratory": spec.get("exploratory", False),
               "run_id": info["run_id"], "run_dir": run_dir.relative_to(pdir).as_posix(),
               "input_hash": info["input_hash"], "config_sha256": sha256_obj(info["config"]),
               "config_file_sha256": man["inputs"]["config_files"][spec["config_file"]],
               "backend": info["backend"].get("type"), "started_at": now_iso(),
               "code_digest_at_start": drift["now_digest"], "code_drift_at_start": drift["drift"],
               "session": session_info(orchestrator_model)}
    write_json(rep_dir / "binding.json", binding)
    _ledger(pdir).append("run_created", {k: binding[k] for k in ("variant_id", "replicate", "engine_condition", "run_id",
                                                                 "run_dir", "input_hash", "config_sha256", "backend",
                                                                 "code_drift_at_start")},
                         session_info(orchestrator_model))
    from ..runs import next_actions
    return {"binding": binding, "status": res.get("status"), "phase": res.get("phase"),
            "next_actions": next_actions(run_dir)["actions"]}


def _create_and_advance(case, cond: str, backend, cfg: dict, runs_dir: Path):
    from ..baseline import BaselineRun
    from ..runlock import run_lock
    from ..workflow import MASRun
    if cond == "A":
        run = BaselineRun.create(case, backend, cfg, runs_dir)
        try:
            with run_lock(run.run_dir):  # 0.13.0: the first advance holds the run lock like every later write
                res = run.advance()
        finally:
            run.ctx.memory.close()
        return res, Path(res["run_dir"])
    run = MASRun.create(case, cond, backend, cfg, runs_dir)
    try:
        with run_lock(run.run_dir):
            run.advance()
        res = run.summary()
    finally:
        run.close()
    return res, Path(res["run_dir"])


def pilot_next(pdir) -> dict:
    from ..runs import next_actions
    pdir = Path(pdir).resolve()  # absolute: run.json stores absolute task-packet paths
    man = load_manifest(pdir)
    started = {(b["variant_id"], b["replicate"]) for b in bindings(pdir)}
    out = []
    for b in bindings(pdir):
        na = next_actions(_run_dir(pdir, b))
        out.append({"variant_id": b["variant_id"], "replicate": b["replicate"], "engine_condition": b["engine_condition"],
                    "run_dir": str(_run_dir(pdir, b)), "status": na["status"], "phase": na["phase"],
                    "actions": na["actions"]})
    not_started = [v["variant_id"] for v in man["variants"] if (v["variant_id"], 1) not in started]
    return {"pilot_id": man["pilot_id"], "runs": out, "variants_not_started": not_started,
            "dispatch_rule": "one fresh subagent per packet; never pass one condition's output into another's packet; "
                             "after each subagent, transcribe the usage it reported with `pilot record-usage`",
            "human_rule": "human decisions are made by the researcher in the UI or with `python -m smpf_mas decide`; "
                          "Claude Code does not decide for a person"}


def pilot_advance(pdir, variant_id: str | None = None, orchestrator_model: str | None = None,
                  allow_code_drift: str | None = None) -> dict:
    from ..runlock import run_lock
    from ..runs import open_run, summarize
    pdir = Path(pdir).resolve()  # absolute: run.json stores absolute task-packet paths
    man = load_manifest(pdir)
    drift = _guard_code(pdir, man, allow_code_drift, f"advance {variant_id or 'all'}", orchestrator_model)
    out = []
    for b in bindings(pdir):
        if variant_id and b["variant_id"] != variant_id:
            continue
        rd = _run_dir(pdir, b)
        before = summarize(rd)
        if before.get("status") in ("completed", "failed"):
            out.append({"variant_id": b["variant_id"], "replicate": b["replicate"], "status": before["status"],
                        "phase": before.get("phase"), "advanced": False})
            continue
        with run_lock(rd):
            run = open_run(rd)
            try:
                run.advance()
            finally:
                run.ctx.memory.close()
        after = summarize(rd)
        out.append({"variant_id": b["variant_id"], "replicate": b["replicate"], "status": after.get("status"),
                    "phase": after.get("phase"), "advanced": True, "status_before": before.get("status"),
                    "phase_before": before.get("phase")})
        _ledger(pdir).append("run_advanced", {"variant_id": b["variant_id"], "replicate": b["replicate"],
                                              "run_id": b["run_id"], "before": [before.get("status"), before.get("phase")],
                                              "after": [after.get("status"), after.get("phase")],
                                              "code_drift": drift["drift"]}, session_info(orchestrator_model))
    return {"pilot_id": man["pilot_id"], "runs": out}


# ------------------------------------------------------------------ usage
def record_usage(pdir, packet_path, total_tokens: int | None, tool_uses: int | None = None,
                 duration_ms: int | None = None, model_declared: str | None = None,
                 source: str = "claude_code_agent_tool_result", correction_reason: str | None = None,
                 orchestrator_model: str | None = None) -> dict:
    pdir = Path(pdir).resolve()  # absolute: run.json stores absolute task-packet paths
    load_manifest(pdir)
    pp = Path(packet_path).resolve()
    if not envmod.is_inside(pp, pdir) or pp.name != "task.json":
        raise PilotError("give the task.json of a packet inside this pilot")
    pk = read_json(pp)
    if not (pp.parent / "output.json").exists():
        raise PilotError("the packet has no output.json yet; record usage after the subagent answered")
    owner = next((b for b in bindings(pdir) if envmod.is_inside(pp, _run_dir(pdir, b))), None)
    if owner is None:
        raise PilotError("the packet does not belong to a run of this pilot")
    for name, v in (("total_tokens", total_tokens), ("tool_uses", tool_uses), ("duration_ms", duration_ms)):
        if v is not None and (not isinstance(v, int) or v < 0):
            raise PilotError(f"{name} must be a non-negative integer")
    if total_tokens is None and tool_uses is None and duration_ms is None:
        raise PilotError("nothing to record: give at least one reported value")
    ledger = _usage_ledger(pdir)
    # the same packet (same inputs) has the same task_id in B1, B2 and a variant: usage is keyed by (run, task)
    earlier = [r for r in ledger.read() if r["data"].get("task_id") == pk["task_id"]
               and r["data"].get("run_id") == owner["run_id"]]
    if earlier and not (correction_reason or "").strip():
        raise PilotError(f"usage for {pk['task_id']} is already recorded (seq {earlier[-1]['seq']}); a correction "
                         "needs --correction-reason")
    data = {"task_id": pk["task_id"], "variant_id": owner["variant_id"], "replicate": owner["replicate"],
            "run_id": owner["run_id"], "agent_id": pk.get("agent_id"), "subagent": pk.get("subagent"),
            "task": pk.get("task"), "attempt": pk.get("attempt"), "inputs_hash": pk.get("inputs_hash"),
            "total_tokens": total_tokens, "tool_uses": tool_uses, "duration_ms": duration_ms,
            "model_declared": model_declared, "source": source,
            "provenance": "transcribed by the orchestrating session from the value the harness reported for this "
                          "subagent call; not measured by the engine, never estimated (OD-17)",
            "corrects_seq": earlier[-1]["seq"] if earlier else None, "correction_reason": correction_reason}
    rec = ledger.append("usage_recorded", data, session_info(orchestrator_model))
    return {"recorded": True, "seq": rec["seq"], "task_id": pk["task_id"], "variant_id": owner["variant_id"]}


def usage_by_task(pdir) -> dict:
    """{(run_id, task_id): latest record}; a correction (later record) wins."""
    out = {}
    for r in _usage_ledger(Path(pdir)).read():
        out[(r["data"]["run_id"], r["data"]["task_id"])] = r["data"]
    return out


# ------------------------------------------------------------------ collect
def _write_csv(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    cols = []
    for r in rows:
        for k in r:
            if k not in cols:
                cols.append(k)
    with path.open("w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=cols or ["(no rows)"])
        w.writeheader()
        for r in rows:
            w.writerow({k: ("" if v is None else v) for k, v in r.items()})


def _variant_check(pdir: Path, man: dict, ref: dict, var: dict) -> dict:
    """An exploratory variant may differ from B1 only in its declared config keys."""
    from ..evaluation.fairness import run_profile
    from ..evaluation.reader import RunReader
    spec = next(v for v in man["variants"] if v["variant_id"] == var["variant_id"])
    allowed = set(spec.get("config_delta") or {})
    with RunReader(_run_dir(pdir, ref)) as a, RunReader(_run_dir(pdir, var)) as b:
        pa, pb = run_profile(a), run_profile(b)
    checks = []

    def add(cid, ok, detail):
        checks.append({"id": cid, "status": "pass" if ok else "fail", "detail": detail})
    keys = set(pa["config"]) | set(pb["config"])
    diff = sorted(k for k in keys if pa["config"].get(k) != pb["config"].get(k))
    add("config_differs_only_in_mechanism", set(diff) == allowed,
        {"differs": diff, "allowed": sorted(allowed)})
    for cid, k in (("same_input_hash", "input_hash"), ("same_versions", "versions"), ("same_backend", "backend"),
                   ("same_declared_model", "declared_models"), ("same_case", "case_id")):
        add(cid, pa[k] == pb[k], {"B1": pa[k], var["variant_id"]: pb[k]})
    add("both_mas_conditions", pa["condition"] == "B1" and pb["condition"] == "B1",
        {"B1": pa["condition"], var["variant_id"]: pb["condition"]})
    add("log_hash_chains", pa["log_ok"] and pb["log_ok"], {"B1": pa["log_ok"], var["variant_id"]: pb["log_ok"]})
    status = "pass" if all(c["status"] == "pass" for c in checks) else "fail"
    return {"check": "exploratory_variant_integrity", "variant_id": var["variant_id"], "mechanism": spec["mechanism"],
            "researcher_decision_id": spec.get("researcher_decision_id"), "status": status, "checks": checks,
            "note": "exploratory comparison, not the registered ablation (08/03); describes integrity only"}


def collect(pdir, k: int | None = None, alignment_path=None, orchestrator_model: str | None = None) -> dict:
    from ..evaluation.ablation import check_ablation
    from ..evaluation.fairness import check_fairness
    from ..evaluation.metrics import load_alignment, pair_metrics
    from . import report as reportmod
    from .snapshot import snapshot, table_rows
    pdir = Path(pdir).resolve()  # absolute: run.json stores absolute task-packet paths
    man = load_manifest(pdir)
    usage = usage_by_task(pdir)
    bs = bindings(pdir)
    tables = {t: [] for t in TABLES}
    snaps = {}
    for b in bs:
        snap = snapshot(_run_dir(pdir, b), usage, {k_: b[k_] for k_ in ("variant_id", "replicate", "engine_condition",
                                                                       "role", "mechanism", "exploratory", "run_id",
                                                                       "run_dir")})
        out_dir = pdir / "collected" / b["variant_id"] / f"rep{b['replicate']:02d}"
        write_json(out_dir / "snapshot.json", snap)
        write_json(out_dir / "metrics.json", snap["metrics"])
        snaps[(b["variant_id"], b["replicate"])] = snap
        ctx = {"pilot_id": man["pilot_id"], "variant_id": b["variant_id"], "replicate": b["replicate"],
               "engine_condition": b["engine_condition"], "run_id": b["run_id"]}
        for t, rows in table_rows(snap, ctx).items():
            tables[t].extend(rows)
    for t, rows in tables.items():
        _write_csv(pdir / "collected" / "tables" / f"{t}.csv", rows)
    primary = {b["variant_id"]: _run_dir(pdir, b) for b in bs
               if b["replicate"] == 1 and b["variant_id"] in ("A", "B1", "B2")}
    checks = {}
    if len(primary) >= 2:
        checks["fairness"] = check_fairness(primary, formal=bool(read_json(pdir / "inputs" / "base_config.json")
                                                                 .get("formal_evaluation")))
        write_json(pdir / "reports" / "fairness_primary.json", checks["fairness"])
    if "B1" in primary and "B2" in primary:
        checks["ablation_B1_B2"] = check_ablation(primary["B1"], primary["B2"])
        write_json(pdir / "reports" / "ablation_B1_B2.json", checks["ablation_B1_B2"])
    ref = next((b for b in bs if b["variant_id"] == "B1" and b["replicate"] == 1), None)
    var_checks = []
    for b in bs:
        if b.get("exploratory") and b["replicate"] == 1 and ref is not None:
            var_checks.append(_variant_check(pdir, man, ref, b))
    if var_checks:
        checks["exploratory_variants"] = var_checks
        write_json(pdir / "reports" / "exploratory_variant_checks.json", var_checks)
    pairs = {}
    alignment = load_alignment(alignment_path) if alignment_path else None
    for left, right in (("A", "B1"), ("B1", "B2")):
        if left in primary and right in primary:
            if alignment is None:
                pairs[f"{left}_vs_{right}"] = {"status": "not_computed_without_alignment",
                                               "note": "IDs of different LLM runs do not denote the same item; a "
                                                       "human alignment file (eval_alignment.schema.json) is needed"}
            else:
                pairs[f"{left}_vs_{right}"] = pair_metrics(primary[left], primary[right], alignment, k)
    rep = reportmod.build(man, bs, snaps, checks, pairs, k)
    write_json(pdir / "reports" / "pilot_report.json", rep)
    (pdir / "reports" / "pilot_report.md").write_text(reportmod.to_markdown(rep), encoding="utf-8")
    _ledger(pdir).append("collected", {"runs": len(bs), "fairness": (checks.get("fairness") or {}).get("status"),
                                       "ablation": (checks.get("ablation_B1_B2") or {}).get("status"),
                                       "report_sha256": envmod.sha256_file(pdir / "reports" / "pilot_report.json")},
                         session_info(orchestrator_model))
    return {"pilot_id": man["pilot_id"], "runs": len(bs), "tables": sorted(tables),
            "fairness": (checks.get("fairness") or {}).get("status"),
            "ablation_B1_B2": (checks.get("ablation_B1_B2") or {}).get("status"),
            "exploratory_variants": [(c["variant_id"], c["status"]) for c in var_checks],
            "report": str(pdir / "reports" / "pilot_report.md")}


# ------------------------------------------------------------------ verify
def verify(pdir) -> dict:
    from ..evaluation.reader import RunReader
    pdir = Path(pdir).resolve()  # absolute: run.json stores absolute task-packet paths
    problems, info = [], []
    try:
        man = load_manifest(pdir)
    except PilotError as exc:
        return {"status": "fail", "problems": [str(exc)]}
    problems += _check_inputs(pdir, man)
    for name, led in (("pilot_ledger", _ledger(pdir)), ("usage_ledger", _usage_ledger(pdir))):
        ok, pr = led.verify()
        if not ok:
            problems += pr
    env_file = pdir / man["environment"]["environment_file"]
    if envmod.sha256_file(env_file) != man["environment"]["environment_sha256"]:
        problems.append("environment.json changed after init")
    snap = pdir / "environment" / man["environment"]["code_snapshot"]["path"]
    if not snap.is_file() or envmod.sha256_file(snap) != man["environment"]["code_snapshot"]["sha256"]:
        problems.append("code_snapshot.tar.gz missing or changed")
    runs = []
    for b in bindings(pdir):
        rd = _run_dir(pdir, b)
        entry = {"variant_id": b["variant_id"], "replicate": b["replicate"], "run_id": b["run_id"]}
        if not envmod.is_inside(rd, pdir):
            problems.append(f"{b['variant_id']}: run directory outside the pilot")
        try:
            with RunReader(rd) as r:
                ok, pr = r.log_verify()
                entry.update(status=r.status(), log_ok=ok, input_hash_ok=r.info.get("input_hash") == man["case"]["input_hash"],
                             config_ok=sha256_obj(r.info.get("config") or {}) == b["config_sha256"])
                if not ok:
                    problems.append(f"{b['variant_id']}: execution log hash chain broken: {pr[:3]}")
                if not entry["input_hash_ok"]:
                    problems.append(f"{b['variant_id']}: run input hash differs from the pilot input")
                if not entry["config_ok"]:
                    problems.append(f"{b['variant_id']}: run config differs from its binding")
        except Exception as exc:  # noqa: BLE001 - an unreadable run is reported, not fatal for the others
            problems.append(f"{b['variant_id']}: run unreadable: {exc}")
        # 0.13.0 (C04): consumed outputs / snapshots / ledgers / packet folders / memory hashes (read-only)
        from .. import control
        rv = control.verify_run(rd)
        entry["integrity"] = rv["status"]
        if rv["status"] not in ("ok", "legacy"):
            problems += [f"{b['variant_id']}: {x}" for x in (rv["problems"] or [rv["status"]])[:20]]
        info += [f"{b['variant_id']}: {w}" for w in rv["warnings"] if rv["status"] != "legacy"]
        runs.append(entry)
    drift = _code_drift(man)
    if drift["drift"]:
        info.append(f"code changed since init: {len(drift['changed'])} changed, {len(drift['added'])} added, "
                    f"{len(drift['removed'])} removed")
    before = read_json(pdir / man["protected_paths"]["file"])
    now = envmod.tree_fingerprint()
    pdiff = envmod.tree_diff(before, now)
    protected = {"unchanged": now["digest"] == man["protected_paths"]["digest"], **{k: v[:50] for k, v in pdiff.items()},
                 "note": "compared with the fingerprint taken at init; a change may come from other work in the "
                         "repository (the pilot itself writes only inside its own folder)"}
    if not protected["unchanged"]:
        info.append("protected research folders changed since init (see protected_paths)")
    slot = pdir / man["expert_evaluation"]["slot"]
    slot_unchanged = slot.is_file() and envmod.sha256_file(slot) == man["expert_evaluation"]["slot_sha256"]
    extra = sorted(p.relative_to(pdir).as_posix() for p in (pdir / "expert_evaluation").rglob("*")
                   if p.is_file() and p.name not in (EXPERT_SLOT, "README.md"))
    expert = {"slot_unfilled": slot_unchanged, "other_files": extra[:50],
              "status": "awaiting_expert_assessment" if slot_unchanged and not extra else
              ("expert material added after init" if slot_unchanged else "slot file changed")}
    if not slot_unchanged:
        problems.append("the expert-evaluation slot was modified (only real expert material may be added beside it)")
    return {"pilot_id": man["pilot_id"], "status": "fail" if problems else "ok", "problems": problems, "info": info,
            "runs": runs, "code_drift": {k: (v[:50] if isinstance(v, list) else v) for k, v in drift.items()},
            "protected_paths": protected, "expert_evaluation": expert}


def status(pdir) -> dict:
    from ..runs import summarize
    pdir = Path(pdir).resolve()  # absolute: run.json stores absolute task-packet paths
    man = load_manifest(pdir)
    runs = []
    for b in bindings(pdir):
        s = summarize(_run_dir(pdir, b))
        runs.append({"variant_id": b["variant_id"], "replicate": b["replicate"], "engine_condition": b["engine_condition"],
                     "run_id": b["run_id"], "status": s.get("status"), "phase": s.get("phase"),
                     "open_requests": len(s.get("open_requests") or []),
                     "pending_agent_tasks": len(s.get("pending_agent_tasks") or [])})
    return {"pilot_id": man["pilot_id"], "case_id": man["case"]["case_id"], "variants": [v["variant_id"] for v in
                                                                                        man["variants"]],
            "runs": runs, "flags": [f["code"] for f in man["flags"]]}
