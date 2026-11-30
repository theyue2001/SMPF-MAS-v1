"""Pilot sandbox: an independent, traceable copy of a run (engine 0.7.0, RD-ULC-20261118 P1).

Purpose: study downstream effects of a G1 situation that the formal run must not pass (e.g. UR>20) without
touching that run. The formal run keeps its Gate rules and stays where it is; nothing a sandbox produces is a
G1 approval or a formal evaluation result.

fork() copies a run dir to  runs/<case>/PILOT_SANDBOX/<parent run id>-SBX01/  and records the lineage:
  - sandbox.json: parent path / run id, SHA-256 of the parent's three core files, parent log head, purpose,
    decision id and approver (researcher only), fork time.
  - the sandbox's execution log gets a `sandbox_forked` event appended to the copied hash chain, so the parent's
    log and the sandbox's log both stay verifiable and the sandbox's history visibly starts at the fork.
The parent is only read. Its core files are hashed before and after the copy and its log is verified; any change
aborts the fork and removes the (incomplete) sandbox folder. A sandbox cannot itself be forked.
"""
from __future__ import annotations

import hashlib
import shutil
from pathlib import Path

from . import ENGINE_VERSION, runguard
from .execlog import ExecutionLog
from .schema import validate_named
from .util import now_iso, read_json, write_json

SANDBOX_FILE = "sandbox.json"
SANDBOX_SCHEMA = "smpf-pilot-sandbox/1"
CORE_FILES = ("run.json", "execution_log.jsonl", "memory.sqlite")
SANDBOX_DIRNAME = "PILOT_SANDBOX"
SANDBOX_BANNER = "PILOT SANDBOX - NOT A G1 APPROVAL / 非 G1 核准結果（試行用途，不是正式評估）"
SKIP_ON_COPY = (".lock", ".run.lock", runguard.OWNER_FILE, SANDBOX_FILE)


class SandboxError(RuntimeError):
    pass


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with Path(path).open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def entries_fingerprint(run_dir) -> str | None:
    """Content identity of a run's shared memory: SHA-256 over the immutable `entries` rows only. The whole-file hash of
    memory.sqlite is NOT a stable identity (every audited read appends to its `access` table), so isolation evidence
    that must survive later read-only commands (status, verify-log, export) uses this instead (Round 6, finding D4)."""
    import json
    import sqlite3
    db = Path(run_dir) / "memory.sqlite"
    if not db.exists():
        return None
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    try:
        rows = con.execute("SELECT key, version, payload_hash, writer, created_at FROM entries ORDER BY key, version").fetchall()
    finally:
        con.close()
    return hashlib.sha256(json.dumps(rows, ensure_ascii=False, default=str).encode("utf-8")).hexdigest()


def core_hashes(run_dir) -> dict:
    """SHA-256 of run.json, execution_log.jsonl, memory.sqlite (None for a file that does not exist)."""
    run_dir = Path(run_dir)
    return {n: (_sha256(run_dir / n) if (run_dir / n).exists() else None) for n in CORE_FILES}


LOCK_FILES = (".lock", ".run.lock")  # coordination files (0.13.0 OS lock), not run content


def tree_hashes(run_dir) -> dict:
    """SHA-256 of every file under run_dir (relative posix path -> hash); used to prove isolation. The run's lock
    files are coordination state, not content, and are left out (they are not copied into a sandbox either)."""
    run_dir = Path(run_dir)
    return {p.relative_to(run_dir).as_posix(): _sha256(p) for p in sorted(run_dir.rglob("*"))
            if p.is_file() and not (p.parent == run_dir and p.name in LOCK_FILES)}


def read(run_dir) -> dict | None:
    """The sandbox record of a run dir, or None for an ordinary run. A malformed record is an error, never 'not a sandbox'."""
    p = Path(run_dir) / SANDBOX_FILE
    if not p.exists():
        return None
    try:
        rec = read_json(p)
    except (OSError, ValueError) as exc:
        raise SandboxError(f"{p} is unreadable ({exc})") from exc
    errs = validate_named("sandbox", rec)
    if errs:
        raise SandboxError(f"{p} is not a valid sandbox record: {errs}")
    return rec


def is_sandbox(run_dir) -> bool:
    return read(run_dir) is not None


def verify_log(run_dir) -> tuple[bool, list[str]]:
    info = read_json(Path(run_dir) / "run.json")
    return ExecutionLog(Path(run_dir) / "execution_log.jsonl", info["run_id"], info["condition_id"], info["case_id"]).verify()


def default_destination(parent_dir, label: str = "SBX01") -> Path:
    parent_dir = Path(parent_dir)
    info = read_json(parent_dir / "run.json")
    return parent_dir.parent.parent / SANDBOX_DIRNAME / f"{info['run_id']}-{label}"


def fork(parent_dir, *, purpose: str, decision_id: str, approved_by: str, approver_role: str = "researcher",
         label: str = "SBX01", destination=None) -> dict:
    """Copy a run into an independent pilot sandbox. Returns the sandbox record. See module doc."""
    parent = Path(parent_dir).resolve()
    if not (parent / "run.json").exists():
        raise SandboxError(f"refused: {parent} is not a run dir")
    if approver_role != "researcher":
        raise SandboxError("refused: a sandbox is opened only on a researcher's decision (approver_role must be 'researcher')")
    for name, val in (("purpose", purpose), ("decision_id", decision_id), ("approved_by", approved_by)):
        if not (val or "").strip():
            raise SandboxError(f"refused: {name} is required (the fork must be traceable to a recorded decision)")
    if read(parent) is not None:
        raise SandboxError("refused: a sandbox cannot be forked again; fork from the formal run")
    if (parent / ".lock").exists():
        raise SandboxError(f"refused: {parent} is being advanced by another process (.lock present)")
    info = read_json(parent / "run.json")
    dest = Path(destination).resolve() if destination else default_destination(parent, label).resolve()
    if dest.exists():
        raise SandboxError(f"refused: {dest} already exists; nothing is overwritten")
    if dest == parent or parent in dest.parents:
        raise SandboxError("refused: the sandbox must not be inside the parent run dir")
    from .workflow import check_path_budget
    check_path_budget(dest)
    ok, problems = verify_log(parent)
    if not ok:
        raise SandboxError(f"refused: the parent's execution log does not verify: {problems[:3]}")
    from . import control as _ctl
    if _ctl.enabled(parent):  # 0.14.0 (B1 limitation 2): open packets name the parent's absolute output paths
        with _ctl.RunControl(parent, read_only=True) as rc:
            live = [p["task_id"] for p in rc.packets() if p["state"] in _ctl.LIVE_STATES]
        if live:
            raise SandboxError(f"refused: the parent has open task packets {live[:5]}; their task.json names the "
                               "parent's output paths, so a copy would send a subagent's answer into the parent run. "
                               "Fork at a checkpoint without open packets (for example while the run waits at a "
                               "Gate), or answer and advance the parent first.")
    # 0.13.0: hold the parent's OS write lock while copying (a writer holds it for every write; `.run.lock` itself
    # always exists, so its presence says nothing - only acquiring it does). The parent is still only read.
    from . import control
    parent_lock = control.file_lock(parent / control.LOCK_NAME, timeout=1.0, describe={"cmd": "sandbox fork (read)"})
    try:
        parent_lock.__enter__()
    except control.LockTimeout as exc:
        raise SandboxError(f"refused: {parent} is being written by another process ({exc})") from exc
    try:
        return _fork_locked(parent, dest, info, purpose, decision_id, approved_by, approver_role, label)
    finally:
        parent_lock.__exit__(None, None, None)


def _fork_locked(parent: Path, dest: Path, info: dict, purpose: str, decision_id: str, approved_by: str,
                 approver_role: str, label: str) -> dict:
    before = core_hashes(parent)
    records = ExecutionLog(parent / "execution_log.jsonl", info["run_id"], info["condition_id"], info["case_id"]).read()
    head = records[-1] if records else {}
    created = False
    try:
        shutil.copytree(parent, dest, ignore=shutil.ignore_patterns(*SKIP_ON_COPY))
        created = True
        if core_hashes(parent) != before:
            raise SandboxError("aborted: the parent run changed while it was being copied; nothing was kept")
        from . import control
        if control.enabled(dest):  # 0.13.0: own control id + audit mirror, parent's lease not inherited
            control.rekey_copy(dest, reason=f"sandbox fork of {info['run_id']} ({decision_id})")
        copied = core_hashes(dest)
        if copied != before:
            raise SandboxError(f"aborted: the copy differs from the parent: {sorted(k for k in before if before[k] != copied[k])}")
        rec = {"schema": SANDBOX_SCHEMA, "kind": "pilot_sandbox", "label": label,
               "sandbox_dir": str(dest), "parent_run_dir": str(parent), "parent_run_id": info["run_id"],
               "case_id": info["case_id"], "condition_id": info["condition_id"],
               "parent_core_sha256": before, "parent_log_seq": head.get("seq", 0),
               "parent_log_head_hash": head.get("hash"), "forked_at": now_iso(), "engine_version": ENGINE_VERSION,
               "purpose": purpose.strip(), "decision_id": decision_id.strip(), "approved_by": approved_by.strip(),
               "approver_role": approver_role, "banner": SANDBOX_BANNER,
               "not_g1_approval": True, "not_formal_evaluation": True}
        errs = validate_named("sandbox", rec)
        if errs:
            raise SandboxError(f"internal: invalid sandbox record: {errs}")
        write_json(dest / SANDBOX_FILE, rec)
        log = ExecutionLog(dest / "execution_log.jsonl", info["run_id"], info["condition_id"], info["case_id"])
        log.event("sandbox_forked", status="forked", reviewer_role=approver_role, decision="fork_sandbox",
                  details={"parent_run_dir": str(parent), "parent_core_sha256": before,
                           "parent_log_seq": rec["parent_log_seq"], "parent_log_head_hash": rec["parent_log_head_hash"],
                           "purpose": rec["purpose"], "decision_id": rec["decision_id"], "approved_by": rec["approved_by"],
                           "sandbox_dir": str(dest), "not_g1_approval": True})
        if core_hashes(parent) != before:
            raise SandboxError("aborted: the parent run changed during the fork; nothing was kept")
        ok1, p1 = verify_log(parent)
        ok2, p2 = verify_log(dest)
        if not (ok1 and ok2):
            raise SandboxError(f"aborted: log verification failed after the fork (parent {p1[:2]}, sandbox {p2[:2]})")
        return rec
    except BaseException:
        if created and dest.exists():  # only a folder this call created
            shutil.rmtree(dest, ignore_errors=True)
        raise


AMENDMENT_FILE = "sandbox_amendment.json"


def apply_rule_amendment(sandbox_dir, *, decision_id: str, approved_by: str, human_review_drs=(),
                         approver_role: str = "researcher") -> dict:
    """Turn the proposed rule amendment CSI-0.2 on in a pilot SANDBOX only (never in a formal run). The sandbox's own
    run.json config gets `rule_amendment` (+ `soc_human_review_drs`); the change is traced in sandbox_amendment.json and
    as a `sandbox_rule_amendment_applied` event appended to the sandbox's hash chain. The parent run is not touched;
    nothing already stored (outputs, gate reports, decisions) is rewritten. Applied once; needs the researcher's decision
    id. The sandbox's open request and approved history stay as they were."""
    from . import csi
    from .workflow import validate_config
    sandbox_dir = Path(sandbox_dir).resolve()
    rec = read(sandbox_dir)
    if rec is None:
        raise SandboxError(f"refused: {sandbox_dir} is not a pilot sandbox; the amendment is never applied to a formal run")
    if approver_role != "researcher":
        raise SandboxError("refused: the amendment is applied on a researcher's decision (approver_role must be 'researcher')")
    for name, val in (("decision_id", decision_id), ("approved_by", approved_by)):
        if not (val or "").strip():
            raise SandboxError(f"refused: {name} is required (traceable to a recorded decision)")
    if (sandbox_dir / ".lock").exists():
        raise SandboxError("refused: the sandbox is being advanced by another process (.lock present)")
    if (sandbox_dir / AMENDMENT_FILE).exists():
        raise SandboxError("refused: the amendment was already applied to this sandbox")
    info = read_json(sandbox_dir / "run.json")
    cfg = dict(info.get("config") or {})
    if not csi.is_csi(cfg):
        raise SandboxError("refused: the amendment amends CSI-0.1; this sandbox's run does not use csi_rules")
    before = {k: cfg.get(k) for k in ("rule_amendment", "soc_human_review_drs")}
    cfg["rule_amendment"] = csi.AMENDMENT_ID
    drs = sorted({str(x).strip() for x in human_review_drs if str(x).strip()})
    if drs:
        cfg["soc_human_review_drs"] = drs
    try:
        validate_config(cfg)
    except ValueError as exc:
        raise SandboxError(f"refused: {exc}") from exc
    core_before = core_hashes(sandbox_dir)
    info["config"] = cfg
    write_json(sandbox_dir / "run.json", info)
    record = {"schema": "smpf-sandbox-rule-amendment/1", "amendment_id": csi.AMENDMENT_ID, "status": csi.AMENDMENT_STATUS,
              "sandbox_dir": str(sandbox_dir), "parent_run_id": rec["parent_run_id"], "decision_id": decision_id.strip(),
              "approved_by": approved_by.strip(), "approver_role": approver_role, "applied_at": now_iso(),
              "engine_version": ENGINE_VERSION, "config_before": before,
              "config_after": {"rule_amendment": cfg["rule_amendment"], "soc_human_review_drs": cfg.get("soc_human_review_drs")},
              "run_json_sha256_before": core_before["run.json"], "run_json_sha256_after": _sha256(sandbox_dir / "run.json"),
              "not_a_g3_approval": True, "not_formal_evaluation": True}
    write_json(sandbox_dir / AMENDMENT_FILE, record)
    log = ExecutionLog(sandbox_dir / "execution_log.jsonl", info["run_id"], info["condition_id"], info["case_id"])
    log.event("sandbox_rule_amendment_applied", reviewer_role=approver_role, status="pilot_only",
              details={"amendment_id": csi.AMENDMENT_ID, "decision_id": record["decision_id"],
                       "approved_by": record["approved_by"], "human_review_drs": drs,
                       "run_json_sha256_after": record["run_json_sha256_after"], "not_a_g3_approval": True})
    ok, problems = verify_log(sandbox_dir)
    if not ok:
        raise SandboxError(f"aborted check: the sandbox log no longer verifies: {problems[:3]}")
    return record


OVERLAY_FILE = "sandbox_rules_overlay.json"


def apply_rules_overlay(sandbox_dir, *, decision_id: str, approved_by: str, approver_role: str = "researcher") -> dict:
    """Turn the v0.10.10 rule overlay (R01-R14) on in a pilot SANDBOX (never in a formal run): the sandbox's run.json
    config gets `rules_overlay`; traced in sandbox_rules_overlay.json and a `sandbox_rules_overlay_applied` event on the
    sandbox's hash chain. Applied once, before the gates the overlay concerns (G3 approval layout). Nothing already
    stored is rewritten; the parent is untouched."""
    from . import rules_v01010
    from .workflow import validate_config
    sandbox_dir = Path(sandbox_dir).resolve()
    rec = read(sandbox_dir)
    if rec is None:
        raise SandboxError(f"refused: {sandbox_dir} is not a pilot sandbox; the overlay is never applied to a formal run here")
    if approver_role != "researcher":
        raise SandboxError("refused: applied on a researcher's decision (approver_role must be 'researcher')")
    for name, val in (("decision_id", decision_id), ("approved_by", approved_by)):
        if not (val or "").strip():
            raise SandboxError(f"refused: {name} is required (traceable to a recorded decision)")
    if (sandbox_dir / ".lock").exists():
        raise SandboxError("refused: the sandbox is being advanced by another process (.lock present)")
    if (sandbox_dir / OVERLAY_FILE).exists():
        raise SandboxError("refused: the overlay was already applied to this sandbox")
    info = read_json(sandbox_dir / "run.json")
    cfg = dict(info.get("config") or {})
    cfg["rules_overlay"] = rules_v01010.RULES_VERSION
    try:
        validate_config(cfg)
    except ValueError as exc:
        raise SandboxError(f"refused: {exc}") from exc
    before = core_hashes(sandbox_dir)["run.json"]
    info["config"] = cfg
    write_json(sandbox_dir / "run.json", info)
    record = {"schema": "smpf-sandbox-rules-overlay/1", "overlay": rules_v01010.RULES_VERSION,
              "rules_decision_id": rules_v01010.DECISION_ID, "status": rules_v01010.STATUS,
              "sandbox_dir": str(sandbox_dir), "parent_run_id": rec["parent_run_id"], "decision_id": decision_id.strip(),
              "approved_by": approved_by.strip(), "approver_role": approver_role, "applied_at": now_iso(),
              "engine_version": ENGINE_VERSION, "run_json_sha256_before": before,
              "run_json_sha256_after": _sha256(sandbox_dir / "run.json"), "not_formal_evaluation": True}
    write_json(sandbox_dir / OVERLAY_FILE, record)
    log = ExecutionLog(sandbox_dir / "execution_log.jsonl", info["run_id"], info["condition_id"], info["case_id"])
    log.event("sandbox_rules_overlay_applied", reviewer_role=approver_role, status="pilot_only",
              details={"overlay": rules_v01010.RULES_VERSION, "decision_id": record["decision_id"],
                       "approved_by": record["approved_by"], "run_json_sha256_after": record["run_json_sha256_after"]})
    ok, problems = verify_log(sandbox_dir)
    if not ok:
        raise SandboxError(f"aborted check: the sandbox log no longer verifies: {problems[:3]}")
    return record


SOC_REVIEW_FILE = "sandbox_soc_human_review.json"


def enable_soc_human_rating_review(sandbox_dir, *, decision_id: str, approved_by: str, purpose: str,
                                   approver_role: str = "researcher") -> dict:
    """Turn the human SOC rating review (P1, RD-P1-20261109) on in a pilot SANDBOX only (engine 0.9.8,
    RD-SIM-SOC-20261121). On a non-synthetic case P1 needs `soc_human_rating_review_decision_id` in the run config,
    which is fixed when a run is created; a sandbox gets it here, traced in sandbox_soc_human_review.json and as a
    `sandbox_soc_human_review_enabled` event on the sandbox's hash chain. Formal runs are refused. Nothing stored is
    rewritten: the agent's SOC output stays as it was, ratings entered afterwards go through the normal G3
    `soc_rating_review` validation (integer 1-7, rationale, usable evidence) and are kept as a human-review layer.
    Applied once; needs the researcher's decision id and a stated purpose."""
    from .workflow import validate_config
    sandbox_dir = Path(sandbox_dir).resolve()
    rec = read(sandbox_dir)
    if rec is None:
        raise SandboxError(f"refused: {sandbox_dir} is not a pilot sandbox; P1 on a real case is never switched on "
                           "in a formal run this way")
    if approver_role != "researcher":
        raise SandboxError("refused: switched on only on a researcher's decision (approver_role must be 'researcher')")
    for name, val in (("decision_id", decision_id), ("approved_by", approved_by), ("purpose", purpose)):
        if not (val or "").strip():
            raise SandboxError(f"refused: {name} is required (traceable to a recorded decision)")
    if (sandbox_dir / ".lock").exists():
        raise SandboxError("refused: the sandbox is being advanced by another process (.lock present)")
    info = read_json(sandbox_dir / "run.json")
    cfg = dict(info.get("config") or {})
    if (sandbox_dir / SOC_REVIEW_FILE).exists() or cfg.get("soc_human_rating_review_decision_id"):
        raise SandboxError("refused: the human SOC rating review is already switched on in this sandbox")
    cfg["soc_human_rating_review_decision_id"] = decision_id.strip()
    try:
        validate_config(cfg)
    except ValueError as exc:
        raise SandboxError(f"refused: {exc}") from exc
    core_before = core_hashes(sandbox_dir)
    info["config"] = cfg
    write_json(sandbox_dir / "run.json", info)
    record = {"schema": "smpf-sandbox-soc-human-review/1", "sandbox_dir": str(sandbox_dir),
              "parent_run_id": rec["parent_run_id"], "decision_id": decision_id.strip(),
              "approved_by": approved_by.strip(), "approver_role": approver_role, "purpose": purpose.strip(),
              "applied_at": now_iso(), "engine_version": ENGINE_VERSION,
              "config_after": {"soc_human_rating_review_decision_id": cfg["soc_human_rating_review_decision_id"]},
              "run_json_sha256_before": core_before["run.json"], "run_json_sha256_after": _sha256(sandbox_dir / "run.json"),
              "not_a_g3_approval": True, "not_formal_evaluation": True}
    write_json(sandbox_dir / SOC_REVIEW_FILE, record)
    log = ExecutionLog(sandbox_dir / "execution_log.jsonl", info["run_id"], info["condition_id"], info["case_id"])
    log.event("sandbox_soc_human_review_enabled", reviewer_role=approver_role, status="pilot_only",
              details={"decision_id": record["decision_id"], "approved_by": record["approved_by"],
                       "purpose": record["purpose"], "run_json_sha256_after": record["run_json_sha256_after"],
                       "not_a_g3_approval": True})
    ok, problems = verify_log(sandbox_dir)
    if not ok:
        raise SandboxError(f"aborted check: the sandbox log no longer verifies: {problems[:3]}")
    return record


def isolation_report(sandbox_dir) -> dict:
    """Read-only: does the sandbox's task-packet folder resolve inside the sandbox, and is the parent still intact?"""
    sandbox_dir = Path(sandbox_dir)
    rec = read(sandbox_dir)
    if rec is None:
        raise SandboxError(f"{sandbox_dir} is not a sandbox")
    info = read_json(sandbox_dir / "run.json")
    binding = runguard.tasks_dir_binding(sandbox_dir, info)
    parent = Path(rec["parent_run_dir"])
    parent_now = core_hashes(parent) if parent.exists() else None
    inside = binding["tasks_dir"] is None or Path(binding["tasks_dir"]).resolve().is_relative_to(sandbox_dir.resolve())
    return {"tasks_dir": binding["tasks_dir"], "tasks_dir_action": binding["action"],
            "tasks_dir_inside_sandbox": inside,
            "parent_core_unchanged": (parent_now == rec["parent_core_sha256"]) if parent_now is not None else None,
            "parent_core_now": parent_now, "parent_core_at_fork": rec["parent_core_sha256"]}
