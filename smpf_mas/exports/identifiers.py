"""Round 6B (E): ONE set of identifiers shown the same way in the PDF and the Excel.

case_id, run_id, execution label, execution kind (fresh execution vs sandbox branch that shares its parent's run_id),
export_id and the export sequence of this execution (a re-export is a new export_id of the SAME execution),
revision_id, method version, manual version, engine version, calculation-module hash, DEVELOPMENT / FORMAL mode.
Read-only: nothing is written to a run.
"""
from __future__ import annotations

import json
from pathlib import Path

from .. import evaluation_mode as em
from .. import sandbox as sbx

KIND_FRESH = "fresh_execution"
KIND_SANDBOX = "sandbox_branch"
KIND_ZH = {KIND_FRESH: "新執行（獨立 run_id）", KIND_SANDBOX: "沙盒分支（與母執行共用 run_id，不是獨立的新執行）"}


def execution_kind(run_dir) -> dict:
    """fresh_execution unless the run directory is a pilot sandbox (sandbox.json): a sandbox shares the parent run_id."""
    try:
        sb = sbx.read(run_dir)
    except Exception:  # noqa: BLE001 - a malformed sandbox record is still a sandbox
        sb = {"parent_run_id": None}
    if sb is None:
        return {"kind": KIND_FRESH, "kind_zh": KIND_ZH[KIND_FRESH], "parent_run_id": None, "sandbox_label": None}
    return {"kind": KIND_SANDBOX, "kind_zh": KIND_ZH[KIND_SANDBOX], "parent_run_id": sb.get("parent_run_id"), "sandbox_label": sb.get("label")}


def export_sequence(run_dir) -> int:
    """How many exports this execution has already recorded (the one being written now is number n+1)."""
    p = Path(run_dir) / "execution_log.jsonl"
    n = 0
    if p.exists():
        for line in p.read_text(encoding="utf-8").splitlines():
            if '"event_type": "export"' in line:
                try:
                    if json.loads(line).get("event_type") == "export":
                        n += 1
                except ValueError:
                    pass
    return n


def enrich(ids: dict, info: dict, run_dir) -> dict:
    """Add the identifier fields every output must show (copy-in-place on the model's ids dict)."""
    k = execution_kind(run_dir)
    mode = em.for_run(dict(info, _run_dir=str(run_dir)))
    ids["execution_kind"], ids["execution_kind_zh"] = k["kind"], k["kind_zh"]
    ids["parent_run_id"] = k["parent_run_id"]
    ids["export_seq"] = export_sequence(run_dir) + 1
    ids["mode"], ids["mode_zh"] = mode["mode"], em.MODE_ZH[mode["mode"]]
    return ids


def rows(ids: dict) -> list:
    """(label, value) in a fixed order; used by every sheet / page so the two files cannot drift apart."""
    return [("case_id", ids.get("case_id")), ("run_id", ids.get("run_id")),
            ("執行標籤（execution label）", ids.get("execution_label") or "—"),
            ("執行性質", ids.get("execution_kind_zh") or "—"),
            ("export_id", ids.get("export_id") or "—"), ("此執行第幾次匯出", ids.get("export_seq") or "—"),
            ("revision_id", ids.get("revision_id") or "—"), ("方法版本", ids.get("method_version")),
            ("手冊版本", ids.get("manual_label") or "—"), ("引擎版本", ids.get("engine_version")),
            ("計算模組 SHA-256", ids.get("scoring_sha256")), ("評估模式", ids.get("mode_zh") or ids.get("mode") or "—")]


def text(ids: dict, short_hash: bool = True) -> str:
    out = []
    for k, v in rows(ids):
        if k.startswith("計算模組") and short_hash and v:
            v = f"{v[:12]}…"
        out.append(f"{k} {v}")
    return "｜".join(out)
