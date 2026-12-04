#!/usr/bin/env python3
"""R-P5 (INC-20261204-01): authorization verification check before ANY real-case processing.

    python3 tools/guards/authorization_check.py --record configs/real_case_authorization_record.json [--root DIR]

Exit codes: 0 = AUTHORIZATION_VERIFIED, 1 = record missing / unreadable, 2 = a required field is blank or invalid,
3 = a signature is not role `researcher`, 4 = the record is marked SYNTHETIC (never a real authorization).
A SYNTHETIC record may only be used to test this tool, with --allow-synthetic; it then exits 0 but prints
SYNTHETIC_ONLY_OK, never AUTHORIZATION_VERIFIED, and the caller must treat it as NOT authorized.

The check proves that a researcher-signed record exists and is complete. It cannot judge whether the quoted
authorization is sufficient (that is the researcher's / the ethics office's decision) and it cannot stop a model from
reading data it can reach; see evidence_read_guard.py for the technical control.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
SHA_RE = re.compile(r"^[0-9a-f]{64}$")

SIGNED = ("signed_by", "role", "date")
REQUIRED = {
    "A2_external_ai_authorization": ["quote_file", "quote_file_sha256", "scope", "covers_development_pilot_only",
                                     "covers_new_case_versions_and_reruns"],
    "A3_deviation_handling": ["incident_id", "decision", "ethics_office_response_ref"],
    "A4_ethics_consent": ["ethics_document_ref", "consent_document_ref", "consent_scope_covers_ai_processing",
                          "account_plan", "training_use_setting_confirmed_by_researcher", "retention_rule_ref",
                          "report_quotation_rule_ref"],
    "A5_deidentification": ["procedure_ref", "performed_by", "rule_ref", "indirect_identification_assessed",
                            "original_and_identity_map_location_ref"],
}
BOOLS_TRUE = {"covers_development_pilot_only", "covers_new_case_versions_and_reruns",
              "consent_scope_covers_ai_processing", "training_use_setting_confirmed_by_researcher",
              "indirect_identification_assessed"}


def blank(v) -> bool:
    return v is None or (isinstance(v, str) and not v.strip())


def verify(rec: dict, root: Path | None, allow_synthetic: bool):
    if rec.get("schema") != "smpf-authorization-record/1":
        return 2, "schema is not smpf-authorization-record/1"
    if rec.get("synthetic_test_record") is True:
        if not allow_synthetic:
            return 4, "record is marked SYNTHETIC_TEST_RECORD: not a real authorization"
    if blank(rec.get("case_id")):
        return 2, "case_id is blank"
    if rec.get("evaluation_mode") != "DEVELOPMENT":
        return 2, "evaluation_mode must be DEVELOPMENT (allow_formal_run=false)"
    items = rec.get("items") or {}
    for name, fields in REQUIRED.items():
        it = items.get(name)
        if not isinstance(it, dict):
            return 2, f"{name}: missing"
        for f in list(fields) + list(SIGNED):
            if blank(it.get(f)):
                return 2, f"{name}.{f}: blank"
        for f in BOOLS_TRUE:
            if f in it and it[f] is not True:
                return 2, f"{name}.{f}: must be true (a researcher confirmation)"
        if it.get("role") != "researcher":
            return 3, f"{name}.role must be exactly 'researcher' (got a different role)"
        if not DATE_RE.match(str(it.get("date"))):
            return 2, f"{name}.date: not YYYY-MM-DD"
    a2 = items["A2_external_ai_authorization"]
    if not SHA_RE.match(str(a2["quote_file_sha256"])):
        return 2, "A2.quote_file_sha256 is not a sha256"
    if root is not None:
        q = Path(root) / a2["quote_file"]
        if not q.is_file():
            return 1, "A2.quote_file not found under --root"
        if hashlib.sha256(q.read_bytes()).hexdigest() != a2["quote_file_sha256"]:
            return 2, "A2.quote_file_sha256 does not match the quote file"
    if rec.get("synthetic_test_record") is True:
        return 0, "SYNTHETIC_ONLY_OK (NOT an authorization)"
    return 0, "AUTHORIZATION_VERIFIED"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--record", required=True)
    ap.add_argument("--root", help="directory the quote_file path is relative to")
    ap.add_argument("--allow-synthetic", action="store_true", help="tool tests only")
    a = ap.parse_args(argv)
    p = Path(a.record)
    if not p.is_file():
        print("AUTHORIZATION_NOT_VERIFIED: record file not found")
        return 1
    try:
        rec = json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        print("AUTHORIZATION_NOT_VERIFIED: record is not valid JSON")
        return 1
    code, msg = verify(rec, Path(a.root) if a.root else None, a.allow_synthetic)
    print(msg if code == 0 else "AUTHORIZATION_NOT_VERIFIED: " + msg)
    return code


if __name__ == "__main__":
    sys.exit(main())
