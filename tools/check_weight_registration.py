#!/usr/bin/env python3
"""Pre-signature check for a DEVELOPMENT-only equal-weights registration (SOC weights, R10 / F5).

Read-only, no engine change. It prints PASS or FAIL lines and exits 0/1. It never signs, fills or edits anything.

Why it exists (final acceptance, 2026-12-04): with `parameter_status: development_test` and a researcher signature the
engine 0.30.0 labels the weights `approved` in X05 (it looks like a formal approval); only
`parameter_status: development_only` gives `approved_development_only`. This check fails such a record before it is signed.

Usage:  python3 tools/check_weight_registration.py <registration.json> [--unsigned]
  --unsigned  allow blank decision_id / approved_by / approved_at / weights_version (pre-signature template);
              the fixed values (weights, status, role, provenance, note) are still checked.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

EQUAL = 0.3333333333333333
DIMS = ("comprehensibility", "manageability", "meaningfulness")
NOTE_MARKERS = ("DEVELOPMENT", "不得用於正式案例", "不代表三構面同等重要")


def check(rec: dict, unsigned: bool = False) -> list[str]:
    """Return a list of failure messages (empty = pass)."""
    from smpf_mas import r3_export  # read-only use of the engine's own status mapping

    bad: list[str] = []
    if rec.get("kind") != "soc_weights":
        bad.append("kind must be 'soc_weights'")
    w = rec.get("weights")
    if not isinstance(w, dict) or set(w) != set(DIMS):
        bad.append("weights must have exactly comprehensibility, manageability, meaningfulness")
    else:
        for d in DIMS:
            v = w[d]
            if isinstance(v, bool) or not isinstance(v, (int, float)):
                bad.append(f"weights.{d} must be a number (not a string or fraction)")
            elif v != EQUAL:
                bad.append(f"weights.{d} must be exactly {EQUAL!r} (full precision), got {v!r}")
        if all(isinstance(w[d], (int, float)) and not isinstance(w[d], bool) for d in DIMS) and sum(w[d] for d in DIMS) != 1.0:
            bad.append("weights do not sum to exactly 1.0")
    if rec.get("parameter_status") != "development_only":
        bad.append("parameter_status must be 'development_only' (development_test + researcher signature shows as 'approved' in X05)")
    if rec.get("approved_by_role") != "researcher":
        bad.append("approved_by_role must be 'researcher'")
    if rec.get("provenance") not in ("human_entry", "preregistered"):
        bad.append("provenance must be 'human_entry' or 'preregistered' (never synthetic_test_reviewer)")
    note = rec.get("note") or ""
    for m in NOTE_MARKERS:
        if m not in note:
            bad.append(f"note must keep the development-only disclaimer (missing: {m})")
    if not unsigned:
        for f in ("decision_id", "approved_by", "approved_at", "weights_version"):
            if not str(rec.get(f) or "").strip():
                bad.append(f"{f} must be filled by the researcher")
    status = r3_export.soc_weights_status(rec, object())
    if rec.get("approved_by_role") == "researcher" and status != "approved_development_only":
        bad.append(f"X05 would show soc_weights_status={status!r}, expected 'approved_development_only'")
    return bad


def main(argv: list[str]) -> int:
    args = [a for a in argv if not a.startswith("--")]
    if len(args) != 1:
        print(__doc__)
        return 2
    rec = json.loads(Path(args[0]).read_text(encoding="utf-8"))
    bad = check(rec, unsigned="--unsigned" in argv)
    if bad:
        for b in bad:
            print("FAIL:", b)
        return 1
    print("PASS: registration is a DEVELOPMENT-only equal-weights record; X05 would show approved_development_only")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
