"""run_id / revision_id / export_id (engine 0.9.0, RD-QF-20261119 Phase 5).

run_id       one end-to-end analysis execution (created by `run`; never reused)
revision_id  the analysis state of that run: REV-<n>-<hash>. n counts the revalidations (gate re-checks after the
             first check of each gate); hash identifies the stored analysis state (stage outputs, gate reports,
             approvals, human decisions, exclusions, waivers). Re-exporting an unchanged run gives the same
             revision_id; any revision or new decision gives a new one.
export_id    one Excel/PDF export: EXP-<UTC time>-<random>. A re-export is a new export_id of the same run and
             revision, never a new analysis.
"""
from __future__ import annotations

import json
import secrets
from datetime import datetime, timezone

from .util import sha256_obj

GATES = ("G1", "G2", "G3", "G4")
STATE_KEYS = (("input/evidence", "input/case_meta", "input/importance_records", "stage1/context_analysis",
               "stage1/needs", "stage2/requirements", "stage2/qfd_calc", "stage2/importance", "stage3/soc",
               "stage3/soc_calc", "stage4/prioritization", "stage4/final_selection", "human/requests",
               "human/decisions", "human/method_decision", "human/importance", "human/G1/adjudication",
               "human/weights/soc", "human/weights/integration", "workflow/exclusions", "workflow/waivers")
              + tuple(f"gate/{g}/report" for g in GATES) + tuple(f"approved/{g}" for g in GATES))


def revision_info(view, run_id: str) -> dict:
    """Same keys for every view type (memory view, read-only view, test double); a missing key counts as absent."""
    state = {}
    for k in STATE_KEYS:
        try:
            ver = view.latest_version(k)
        except Exception:  # noqa: BLE001 - a view without this key / permission: the key is simply absent
            ver = None
        if ver:
            state[k] = [ver, sha256_obj(view.get(k, ver))]
    seq = 0
    for g in ("G1", "G2", "G3", "G4"):
        n = view.latest_version(f"gate/{g}/report") or 0
        seq += max(0, n - 1)
    h = sha256_obj(state)
    return {"run_id": run_id, "revision_id": f"REV-{seq:03d}-{h[:8].upper()}", "revalidations": seq,
            "state_sha256": h}


def new_export_id() -> str:
    return f"EXP-{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S')}-{secrets.token_hex(3).upper()}"


def export_record(path, record: dict) -> None:
    path.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
