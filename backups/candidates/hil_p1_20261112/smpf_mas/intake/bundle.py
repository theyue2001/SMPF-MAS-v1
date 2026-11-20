"""Bundle assembly and intake manifest.

Pipeline (deterministic; no network, no LLM, no sufficiency scoring or gate):
  form export -> research_intake (form.py)
  attachment manifest -> registry (hash, magic-byte format, readability)
  consent register -> source / evidence status (most restrictive wins)
  declared-type segmentation -> candidates with locators and deterministic IDs
  consent filter -> redaction -> residual PII check (needs_review, excluded)
  00_Data_Intake/normalize_intake.py :: normalize_six_sections (loaded from the
  spec folder, not copied) -> eight-module bundle -> schema check -> load_bundle
  intake manifest = the single data identity for conditions A and B (08/04 v0.9)
"""
from __future__ import annotations

import importlib.util
import os
import sys
from collections import Counter
from pathlib import Path

from .. import ENGINE_VERSION
from ..cases import CaseLoadError, load_bundle
from ..evidence import pii_flags
from ..schema import SPEC_SCHEMAS
from ..util import SPEC_DIRS, now_iso, sha256_file_normalized
from . import INTAKE_TOOL_VERSION
from .attachments import build_registry, load_attachment_manifest, resolve_refs, vault_copy
from .common import IntakeError, canonical_sha256, json_bytes, read_json_file, safe_name, schema_errors, \
    sha256_bytes, sha256_file, sha256_text, segment_hmac, segment_key, write_json_file
from .consent import BUNDLE_VALUE, ConsentRegister, reason_for
from .deidentify import IdentityMap, Redactor
from .extract import RULE_FORMATS, segment_source
from .form import import_form, load_mapping, read_form_export, select_submission

NORMALIZER = SPEC_DIRS["intake"] / "normalize_intake.py"
AUTH_FLAGS = ("deidentified", "research_use_approved", "external_ai_processing_approved")


def load_normalizer():
    """Imports normalize_intake.py from the spec folder without writing bytecode there."""
    spec = importlib.util.spec_from_file_location("smpf_spec_normalize_intake", NORMALIZER)
    mod = importlib.util.module_from_spec(spec)
    old = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    try:
        spec.loader.exec_module(mod)
    finally:
        sys.dont_write_bytecode = old
    return mod.normalize_six_sections


def _lib_versions(formats: set) -> dict:
    out = {}
    if "pdf" in formats:
        import pymupdf
        out["pymupdf"] = pymupdf.__version__
    if "xlsx" in formats:
        import openpyxl
        out["openpyxl"] = openpyxl.__version__
    return out


def _combine_authorization(form_auth: dict, manifest_auth: dict | None, issues: list) -> tuple[dict, str]:
    """Researcher-confirmed flags only. Both present -> logical AND (more restrictive)."""
    if not manifest_auth:
        return {k: bool(form_auth.get(k)) for k in AUTH_FLAGS}, "form"
    form_given = any(form_auth.get(k) for k in AUTH_FLAGS)
    if not form_given:
        return {k: bool(manifest_auth[k]) for k in AUTH_FLAGS}, "attachment_manifest"
    out = {k: bool(form_auth.get(k)) and bool(manifest_auth[k]) for k in AUTH_FLAGS}
    if any(bool(form_auth.get(k)) != bool(manifest_auth[k]) for k in AUTH_FLAGS):
        issues.append({"code": "AUTHORIZATION_SOURCES_DISAGREE", "resolution": "logical AND (more restrictive)"})
    return out, "form+attachment_manifest"


def _source_gate(rec) -> list[str]:
    """Reason codes that stop extraction for a registered source (empty = extract)."""
    if not rec.exists:
        return ["ATTACHMENT_FILE_MISSING"]
    if not rec.readable:
        return sorted(set(rec.reason_codes)) or ["UNSUPPORTED_OR_NEEDS_REVIEW"]
    if rec.evidence_rule is None:
        return ["EVIDENCE_RULE_NOT_DECLARED"]
    if rec.evidence_rule == "register_only":
        return ["REGISTER_ONLY"]
    if rec.format not in RULE_FORMATS[rec.evidence_rule]:
        return ["RULE_FORMAT_INCOMPATIBLE"]
    if rec.consent_status in ("withdrawn", "restricted"):
        return [reason_for(rec.consent_status)]
    return []


def build_bundle(form_path, mapping_path, attachments_path, consent_path, out_dir, identity_map_path=None,
                 row: int | None = None, case_id: str | None = None, vault_dir=None) -> dict:
    out_dir = Path(out_dir)
    mapping = load_mapping(mapping_path)
    identity = IdentityMap.load(identity_map_path, mapping.min_term_length) if identity_map_path else None
    redactor = Redactor(identity, mapping.student_id_pattern)
    table = read_form_export(form_path, mapping.sheet)
    form_report, subs = import_form(table, mapping, redactor, assign_case_id=case_id)
    sub = select_submission(subs, row, case_id)
    if sub.blocking:
        raise IntakeError("FORM_IMPORT_BLOCKED", ", ".join(sub.blocking))
    manifest_in = load_attachment_manifest(attachments_path)
    if manifest_in.case_id != sub.case_id:
        raise IntakeError("CASE_ID_MISMATCH", "attachment manifest case_id differs from the form submission")
    consent = ConsentRegister.load(consent_path)
    issues = []
    # OD-23 (approved 2026-11-09, docs/PROPOSED_RULES_OD19-23.md): research data is validated before processing
    research = manifest_in.data_classification == "research_data"
    if identity is None:
        if research:
            raise IntakeError("IDENTITY_MAP_REQUIRED", "research data needs --identity-map (outside the project); "
                              "OD-23 allows no exception")
        issues.append({"code": "IDENTITY_MAP_NOT_PROVIDED", "effect": "only pattern redaction was applied; "
                       "names are not detectable by patterns"})

    # ---- attachments
    resolution = resolve_refs(sub.attachment_refs, manifest_in)
    registry = build_registry(manifest_in, set(resolution["matched"]))
    for rec in registry:
        rec.consent_status = consent.source_status(rec.source_id)
    vaulted = vault_copy([r for r in registry if r.consent_status != "withdrawn"], vault_dir) if vault_dir else []
    known = {r.source_id for r in registry}
    for sid in consent.unknown_source_ids(known):
        issues.append({"code": "CONSENT_ENTRY_UNKNOWN_SOURCE", "source_id": sid})
    contexts = {c.get("context_id") for c in sub.intake["use_contexts"]}

    # ---- segmentation, IDs, consent, redaction, residual PII
    included, excluded, reviews, src_stops, redaction_log, index = [], [], [], [], [], []
    totals: Counter = Counter()
    for rec in registry:
        stop = _source_gate(rec)
        if not stop and research and rec.context_id and rec.context_id not in contexts:
            stop = ["CONTEXT_ID_NOT_IN_FORM"]            # OD-23: held for review until the manifest is corrected
        if not stop and research and rec.evidence_rule == "survey_table" and not rec.survey.get("question_columns"):
            stop = ["SURVEY_QUESTION_COLUMNS_REQUIRED"]  # OD-23: question columns must be listed explicitly
        if stop:
            rec.processing_status = "not_parsed" if stop[0] in ("REGISTER_ONLY", "CONSENT_WITHDRAWN",
                                                                "CONSENT_RESTRICTED") else "unsupported_or_needs_review"
            src_stops.append({"source_id": rec.source_id, "reason_codes": stop})
            continue
        seg = segment_source(rec, identity)
        rec.processing_status = "parsed"
        if rec.context_id and rec.context_id not in contexts:
            issues.append({"code": "CONTEXT_ID_NOT_IN_FORM", "source_id": rec.source_id})
        for rv in seg.reviews:
            reviews.append({"source_id": rv.source_id, "source_locator": rv.source_locator,
                            "reason_codes": rv.reason_codes})
        key = segment_key(rec.path)
        for n, c in enumerate(seg.candidates, 1):
            evid = f"E-{rec.source_id}-{n:04d}"
            rec.candidates += 1
            status = consent.status_for(rec.source_id, c.participant_id)
            base = {"evidence_id": evid, "source_id": rec.source_id, "participant_id": c.participant_id}
            if status != "approved_for_processing":
                excluded.append({**base, "reason_codes": [reason_for(status)]})
                continue
            text, counts = redactor.redact(c.text)
            if counts:
                redaction_log.append({"evidence_id": evid, "source_locator": c.source_locator,
                                      "counts": dict(sorted(counts.items()))})
                totals.update(counts)
            flags = pii_flags(text)
            if flags:
                excluded.append({**base, "reason_codes": ["RESIDUAL_PII_NEEDS_REVIEW"], "pii_flag_types": flags})
                continue
            content_sha = sha256_text(text)
            included.append({"evidence_id": evid, "source_id": rec.source_id, "participant_id": c.participant_id,
                             "context_id": c.context_id, "evidence_type": c.evidence_type, "text": text,
                             "source_locator": c.source_locator, "consent_status": BUNDLE_VALUE[status],
                             "content_sha256": content_sha})
            index.append({"evidence_id": evid, "source_id": rec.source_id, "source_locator": c.source_locator,
                          "content_sha256": content_sha, "segment_hmac": segment_hmac(key, c.source_locator, c.raw)})
            rec.included += 1
    for f in sub.redactions:
        totals.update(f["counts"])

    # ---- research_intake with attachments, authorization from the researcher only
    intake = sub.intake
    intake["attachments"] = [{"source_id": r.source_id, "source_type": r.source_type,
                              "filename": f"{r.source_id}{r.ext}", "source_locator": None,
                              "consent_status": BUNDLE_VALUE[r.consent_status],
                              "processing_status": r.processing_status, "content_hash": r.sha256}
                             for r in registry]
    auth, auth_origin = _combine_authorization(intake["authorization"], manifest_in.authorization, issues)
    intake["authorization"].update(auth)
    errs = schema_errors("research_intake", intake)
    if errs:
        raise IntakeError("INTAKE_SCHEMA_INVALID", "; ".join(e.split(":", 1)[0] for e in errs))
    if not (auth["research_use_approved"] and auth["deidentified"]):
        issues.append({"code": "CASE_NOT_AUTHORIZED_FOR_ANALYSIS",
                       "effect": "engine guards exclude all evidence until the researcher confirms authorization"})
    if not auth["external_ai_processing_approved"]:
        issues.append({"code": "EXTERNAL_AI_PROCESSING_NOT_APPROVED",
                       "effect": "no Claude Code task packets may be written for this case"})

    # ---- eight-module bundle via the spec normalizer
    normalize = load_normalizer()
    bundle = normalize(intake, included)
    if len(bundle["original_evidence"]) != len(included):
        raise IntakeError("NORMALIZER_DROPPED_EVIDENCE", "normalize_six_sections did not keep every confirmed item")
    synthetic = manifest_in.data_classification == "synthetic_test_only"
    bundle["bundle_version"] = f"{bundle['bundle_version']}+intake-{INTAKE_TOOL_VERSION}" + \
        ("+synthetic-test-only" if synthetic else "")
    if synthetic:
        bundle["fixture_note"] = ("SYNTHETIC TEST DATA - fictional submission and attachments for engineering "
                                  "tests; not research evidence.")
    by_id = {r.source_id: r for r in registry}
    for s in bundle["methods_sources"]["sources"]:
        r = by_id[s["source_id"]]
        s.update(content_hash=r.sha256, format=r.format, evidence_rule=r.evidence_rule)
    pids = sorted({e["participant_id"] for e in included if e["participant_id"]})
    bundle["users_samples"]["participants"] = [{"participant_id": p} for p in pids]
    bundle["users_samples"]["participant_ids_from"] = (
        "declared speaker / respondent / attachment mappings of included evidence; not inferred from counts")
    bundle["intake_provenance"] = {
        "intake_tool_version": INTAKE_TOOL_VERSION, "mapping_id": mapping.mapping_id,
        "mapping_version": mapping.mapping_version, "mapping_config_sha256": mapping.sha256,
        "form_export_sha256": table.sha256, "authorization_origin": auth_origin,
        "authorization_set_by_intake_tool": False,
        "source_sha256": {r.source_id: r.sha256 for r in registry},
    }
    errs = schema_errors("standardized_research_bundle", bundle)
    if errs:
        raise IntakeError("BUNDLE_SCHEMA_INVALID", "; ".join(e.split(":", 1)[0] for e in errs))
    known_ev = {e["evidence_id"] for e in included}
    for clue in bundle["pain_points_need_clues"]:
        if any(x not in known_ev for x in clue.get("evidence_ids", [])):
            issues.append({"code": "NEED_CLUE_CITES_MISSING_EVIDENCE", "clue_id": clue.get("clue_id")})

    # ---- write bundle (temp name first), confirm the engine loads it
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = safe_name(sub.case_id)
    bundle_path = out_dir / f"{stem}.bundle.json"
    tmp = out_dir / f".{stem}.bundle.tmp.json"
    data = json_bytes(bundle)
    tmp.write_bytes(data)
    try:
        case = load_bundle(tmp)
    except CaseLoadError as exc:
        tmp.unlink()
        raise IntakeError("LOAD_BUNDLE_FAILED", str(exc)[:500]) from exc
    if any(e["pii_flags"] for e in case.evidence) or len(case.evidence) != len(included):
        tmp.unlink()
        raise IntakeError("LOAD_BUNDLE_CHECK_FAILED", "loaded evidence differs from the confirmed set")
    os.replace(tmp, bundle_path)
    bundle_sha = sha256_bytes(data)

    formats = {r.format for r in registry if r.processing_status == "parsed"}
    review_count = len(reviews) + sum(1 for e in excluded if "RESIDUAL_PII_NEEDS_REVIEW" in e["reason_codes"])
    counts = {
        "sources_registered": len(registry),
        "sources_parsed": sum(r.processing_status == "parsed" for r in registry),
        "sources_not_parsed": sum(r.processing_status == "not_parsed" for r in registry),
        "sources_unsupported_or_needs_review": sum(r.processing_status == "unsupported_or_needs_review"
                                                   for r in registry),
        "evidence_candidates": len(included) + len(excluded),
        "evidence_included": len(included),
        "evidence_excluded_consent": sum(1 for e in excluded if e["reason_codes"][0].startswith("CONSENT_")),
        "evidence_needs_review_residual_pii": sum(1 for e in excluded
                                                  if "RESIDUAL_PII_NEEDS_REVIEW" in e["reason_codes"]),
        "segments_needs_review": len(reviews),
        "needs_review_total": review_count,
        "redactions_by_type": dict(sorted(totals.items())),
        "form_attachment_refs": len(sub.attachment_refs),
        "form_attachment_refs_unresolved": len(resolution["unresolved"]) + len(resolution["ambiguous"]),
    }
    manifest = {
        "manifest_type": "smpf_intake_manifest",
        "intake_tool_version": INTAKE_TOOL_VERSION,
        "engine_version": ENGINE_VERSION,
        "case_id": sub.case_id,
        "data_classification": manifest_in.data_classification,
        "form_export": {"format": table.format, "sha256": table.sha256, "sheet": table.sheet,
                        "row": sub.row, "submissions_in_export": len(subs)},
        "mapping_config": {"mapping_id": mapping.mapping_id, "mapping_version": mapping.mapping_version,
                           "sha256": mapping.sha256},
        "attachment_manifest_sha256": manifest_in.sha256,
        "consent_register_sha256": consent.sha256,
        "deidentification": {"identity_map_used": identity is not None,
                             "student_id_pattern_configured": bool(mapping.student_id_pattern),
                             "residual_check": "smpf_mas.evidence.pii_flags"},
        "normalizer": {"path": "00_Data_Intake/normalize_intake.py", "sha256": sha256_file_normalized(NORMALIZER)},
        "schemas": {n: sha256_file_normalized(SPEC_SCHEMAS[n]) for n in ("research_intake",
                                                                          "standardized_research_bundle")},
        "extractor_libraries": _lib_versions(formats),
        "authorization": {**auth, "origin": auth_origin, "set_by_intake_tool": False},
        "sources": [r.public() for r in registry],
        "evidence_index": index,
        "exclusions": {"evidence": excluded, "sources": src_stops, "form_attachment_refs":
                       resolution["unresolved"] + resolution["ambiguous"]},
        "needs_review_segments": reviews,
        "counts": counts,
        "bundle": {"file": bundle_path.name, "sha256": bundle_sha, "bundle_version": bundle["bundle_version"],
                   "engine_input_hash": case.input_hash, "case_type": case.case_type},
        "pre_stage1_gate": None,
    }
    manifest["manifest_sha256"] = canonical_sha256(manifest)
    errs = schema_errors("intake_manifest", manifest)
    if errs:
        raise IntakeError("MANIFEST_SCHEMA_INVALID", "; ".join(errs))
    manifest_path = out_dir / f"{stem}.intake_manifest.json"
    write_json_file(manifest_path, manifest)
    intake_path = out_dir / f"{stem}.research_intake.json"
    write_json_file(intake_path, intake)
    report = {
        "report_type": "smpf_intake_report",
        "generated_at": now_iso(),
        "case_id": sub.case_id,
        "manifest_sha256": manifest["manifest_sha256"],
        "bundle_sha256": bundle_sha,
        "next_step": "load the bundle and start Stage 1 (G1); no pre-intake gate exists (v0.9)",
        "form_import": form_report,
        "issues": issues,
        "exclusions": manifest["exclusions"],
        "needs_review_segments": reviews,
        "redaction_log": {"form_fields": sub.redactions, "evidence": redaction_log,
                          "note": "counts, types and locators only; original values are never logged"},
        "vault": vaulted,
        "load_notes": case.load_notes,
        "counts": counts,
    }
    report_path = out_dir / f"{stem}.intake_report.json"
    write_json_file(report_path, report)
    return {"case_id": sub.case_id, "bundle": str(bundle_path), "manifest": str(manifest_path),
            "report": str(report_path), "research_intake": str(intake_path), "bundle_sha256": bundle_sha,
            "manifest_sha256": manifest["manifest_sha256"], "counts": counts,
            "issues": [i["code"] for i in issues]}


def check_bundle_identity(bundle_path, manifest_path) -> list[str]:
    """For A/B runs: the bundle file must be the one the manifest names (08/04 v0.9)."""
    m = read_json_file(manifest_path)
    problems = []
    body = {k: v for k, v in m.items() if k != "manifest_sha256"}
    if canonical_sha256(body) != m.get("manifest_sha256"):
        problems.append("MANIFEST_SELF_HASH_MISMATCH")
    if sha256_file(bundle_path) != m["bundle"]["sha256"]:
        problems.append("BUNDLE_HASH_MISMATCH")
    return problems


__all__ = ["build_bundle", "check_bundle_identity", "load_normalizer"]
