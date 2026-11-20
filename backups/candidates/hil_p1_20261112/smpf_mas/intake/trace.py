"""Traceability check: every bundle evidence item -> existing source_id -> the
source file still has the registered SHA-256 -> its locator re-extracts the same
segment (HMAC) and the bundle text still has the registered content hash.

Source files are located through the read-only vault (vault_name) or the
attachment manifest used for the build. Reports carry IDs and codes only.
"""
from __future__ import annotations

from pathlib import Path

from .attachments import assign_source_ids, load_attachment_manifest
from .common import IntakeError, read_json_file, segment_hmac, segment_key, sha256_bytes, sha256_file, sha256_text
from .formats import reextract


def _locate(manifest: dict, attachments_path=None, vault_dir=None) -> dict:
    if not attachments_path and not vault_dir:
        raise IntakeError("SOURCE_LOCATION_NEEDED", "pass --attachments (manifest used for the build) or --vault")
    paths = {}
    if vault_dir:
        for s in manifest["sources"]:
            if s.get("vault_name"):
                paths[s["source_id"]] = Path(vault_dir) / s["vault_name"]
    if attachments_path:
        am = load_attachment_manifest(attachments_path)
        for a, sid in zip(am.entries, assign_source_ids(am)):
            p = Path(a["local_path"])
            paths.setdefault(sid, p if p.is_absolute() else am.base_dir / p)
    return paths


def trace_check(bundle_path, manifest_path, attachments_path=None, vault_dir=None) -> dict:
    manifest = read_json_file(manifest_path)
    if manifest.get("manifest_type") != "smpf_intake_manifest":
        raise IntakeError("NOT_AN_INTAKE_MANIFEST", Path(manifest_path).name)
    data = Path(bundle_path).read_bytes()
    bundle = read_json_file(bundle_path)
    broken = []
    bundle_ok = sha256_bytes(data) == manifest["bundle"]["sha256"]
    if not bundle_ok:
        broken.append({"code": "BUNDLE_HASH_MISMATCH"})
    paths = _locate(manifest, attachments_path, vault_dir)
    msrc = {s["source_id"]: s for s in manifest["sources"]}
    bsrc = {s.get("source_id") for s in (bundle.get("methods_sources") or {}).get("sources", [])}
    index = {e["evidence_id"]: e for e in manifest["evidence_index"]}
    file_ok, keys, sources = {}, {}, []
    for sid, s in msrc.items():
        p = paths.get(sid)
        if s.get("sha256") is None:
            continue
        if p is None or not p.is_file():
            file_ok[sid] = None
        else:
            file_ok[sid] = sha256_file(p) == s["sha256"]
            keys[sid] = segment_key(p)
        sources.append({"source_id": sid, "file_found": file_ok[sid] is not None, "hash_ok": bool(file_ok[sid])})
    seen = set()
    for ev in bundle.get("original_evidence", []):
        evid, sid = ev.get("evidence_id"), ev.get("source_id")
        seen.add(evid)

        def bad(code, _evid=evid, _sid=sid):
            broken.append({"evidence_id": _evid, "source_id": _sid, "code": code})
        if sid not in msrc or sid not in bsrc:
            bad("SOURCE_ID_UNKNOWN")
            continue
        idx = index.get(evid)
        if idx is None:
            bad("EVIDENCE_NOT_IN_MANIFEST")
            continue
        if idx["source_id"] != sid or idx["source_locator"] != ev.get("source_locator"):
            bad("LOCATOR_CHANGED")
            continue
        text_sha = sha256_text(ev.get("text", ""))
        if text_sha != idx["content_sha256"] or ev.get("content_sha256") not in (None, idx["content_sha256"]):
            bad("TEXT_HASH_MISMATCH")
        if file_ok.get(sid) is None:
            bad("SOURCE_FILE_MISSING")
            continue
        if not file_ok[sid]:
            bad("SOURCE_HASH_MISMATCH")  # segment HMAC keys are file-bound: no segment check on a changed file
            continue
        raw = reextract(paths[sid], msrc[sid]["format"], idx["source_locator"], msrc[sid].get("extraction"))
        if raw is None:
            bad("LOCATOR_UNRESOLVABLE")
        elif segment_hmac(keys[sid], idx["source_locator"], raw) != idx["segment_hmac"]:
            bad("SEGMENT_MISMATCH")
    for evid in index:
        if evid not in seen:
            broken.append({"evidence_id": evid, "source_id": index[evid]["source_id"],
                           "code": "EVIDENCE_MISSING_FROM_BUNDLE"})
    return {"report_type": "smpf_intake_trace_check", "case_id": manifest.get("case_id"),
            "ok": not broken, "bundle_sha256_ok": bundle_ok,
            "evidence_checked": len(bundle.get("original_evidence", [])), "sources": sources, "broken": broken}
