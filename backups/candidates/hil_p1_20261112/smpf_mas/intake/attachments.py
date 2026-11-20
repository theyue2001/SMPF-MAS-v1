"""Attachment manifest, local resolution of form file-upload references,
attachment registry and optional read-only vault.

Form file-upload cells hold Google Drive URLs. They are NEVER fetched: each
reference is matched to a manifest entry by exact string, Drive file id, or
file name. Unresolved references are reported (column, position, SHA-256 of the
reference) and nothing is downloaded.
"""
from __future__ import annotations

import os
import re
import shutil
import stat
from dataclasses import dataclass, field
from pathlib import Path

from .common import IntakeError, canonical_sha256, load_json_or_csv, require_outside_project, schema_errors, \
    sha256_file, sha256_text, split_list
from .formats import detect_format

_DRIVE_ID = [re.compile(r"/d/([A-Za-z0-9_-]{6,})"), re.compile(r"[?&]id=([A-Za-z0-9_-]{6,})")]


def drive_file_id(ref: str) -> str | None:
    if "drive.google.com" not in ref and "docs.google.com" not in ref:
        return None
    for rx in _DRIVE_ID:
        m = rx.search(ref)
        if m:
            return m.group(1)
    return None


def _basename(ref: str) -> str:
    return ref.replace("\\", "/").rstrip("/").rsplit("/", 1)[-1]


@dataclass
class AttachmentManifest:
    raw: dict
    sha256: str
    base_dir: Path

    case_id = property(lambda self: self.raw["case_id"])
    data_classification = property(lambda self: self.raw["data_classification"])
    entries = property(lambda self: self.raw["attachments"])
    authorization = property(lambda self: self.raw.get("authorization"))


def _csv_to_manifest(rows: list) -> dict:
    if not rows:
        raise IntakeError("ATTACHMENT_MANIFEST_INVALID", "empty CSV manifest")
    for key in ("case_id", "data_classification"):
        vals = {r.get(key, "") for r in rows}
        if len(vals) != 1 or not next(iter(vals)):
            raise IntakeError("ATTACHMENT_MANIFEST_INVALID", f"CSV column '{key}' must hold one value on every row")
    atts = []
    for r in rows:
        a = {k: r[k] for k in ("ref", "local_path", "source_id", "source_type", "evidence_rule", "context_id")
             if r.get(k)}
        if r.get("participant_ids"):
            a["participant_ids"] = split_list(r["participant_ids"])
        if r.get("speaker_map"):
            a["speaker_map"] = {k.strip(): (v.strip() or None) for k, _, v in
                                (x.partition("=") for x in split_list(r["speaker_map"]))}
        survey = {}
        if r.get("respondent_column"):
            survey["respondent_column"] = r["respondent_column"]
        if r.get("respondent_map"):
            survey["respondent_map"] = {k.strip(): (v.strip() or None) for k, _, v in
                                        (x.partition("=") for x in split_list(r["respondent_map"]))}
        for k in ("question_columns", "exclude_columns"):
            if r.get(k):
                survey[k] = split_list(r[k])
        if r.get("header_row"):
            if not r["header_row"].isdigit():
                raise IntakeError("ATTACHMENT_MANIFEST_INVALID", "header_row must be an integer")
            survey["header_row"] = int(r["header_row"])
        if r.get("sheet"):
            survey["sheet"] = int(r["sheet"]) if r["sheet"].isdigit() else r["sheet"]
        if survey:
            a["survey"] = survey
        atts.append(a)
    return {"manifest_type": "smpf_attachment_manifest", "case_id": rows[0]["case_id"],
            "data_classification": rows[0]["data_classification"], "attachments": atts}


def load_attachment_manifest(path) -> AttachmentManifest:
    kind, data = load_json_or_csv(path)
    if kind == "csv":
        data = _csv_to_manifest(data)
    errs = schema_errors("intake_attachment_manifest", data)
    if errs:
        raise IntakeError("ATTACHMENT_MANIFEST_INVALID", "; ".join(errs))
    for n, a in enumerate(data["attachments"], 1):
        if "://" in a["local_path"]:
            raise IntakeError("LOCAL_PATH_IS_URL", f"attachment {n}: local_path must be a local file, not a URL "
                                                   "(nothing is downloaded)")
    ids = [a["source_id"] for a in data["attachments"] if a.get("source_id")]
    if len(ids) != len(set(ids)):
        raise IntakeError("ATTACHMENT_MANIFEST_INVALID", "duplicate source_id")
    base = Path(path).resolve().parent
    if data.get("base_dir"):
        b = Path(data["base_dir"])
        base = b if b.is_absolute() else (base / b)
    return AttachmentManifest(data, canonical_sha256(data), base)


def assign_source_ids(manifest: AttachmentManifest) -> list[str]:
    """Explicit source_id, else SRC001, SRC002 ... by manifest row order (skipping IDs in use)."""
    used = {a["source_id"] for a in manifest.entries if a.get("source_id")}
    out, n = [], 0
    for a in manifest.entries:
        if a.get("source_id"):
            out.append(a["source_id"])
            continue
        while True:
            n += 1
            sid = f"SRC{n:03d}"
            if sid not in used:
                break
        used.add(sid)
        out.append(sid)
    return out


def resolve_refs(refs: list, manifest: AttachmentManifest) -> dict:
    """-> {"matched": {row_index: [ref positions]}, "unresolved": [...], "ambiguous": [...]} (no URL text)."""
    keys = []
    for i, a in enumerate(manifest.entries):
        keys.append((i, a["ref"], drive_file_id(a["ref"]), _basename(a["ref"]), _basename(a["local_path"])))
    matched, unresolved, ambiguous = {}, [], []
    for r in refs:
        ref = r["ref"]
        hits = [i for i, k, *_ in keys if k == ref]
        if not hits and drive_file_id(ref):
            hits = [i for i, _, did, *_ in keys if did and did == drive_file_id(ref)]
        if not hits and not drive_file_id(ref):
            hits = [i for i, _, _, b1, b2 in keys if _basename(ref) in (b1, b2)]
        info = {"column": r["column"], "position": r["position"], "ref_sha256": sha256_text(ref)}
        if len(hits) == 1:
            matched.setdefault(hits[0], []).append(info)
        elif not hits:
            unresolved.append({**info, "reason_codes": ["FORM_ATTACHMENT_NOT_IN_MANIFEST"]})
        else:
            ambiguous.append({**info, "reason_codes": ["FORM_ATTACHMENT_AMBIGUOUS"]})
    return {"matched": matched, "unresolved": unresolved, "ambiguous": ambiguous}


@dataclass
class SourceRecord:
    row: int
    source_id: str
    path: Path
    ext: str
    source_type: str
    evidence_rule: str | None
    participant_ids: list
    context_id: str | None
    speaker_map: dict
    survey: dict
    referenced_by_form: bool
    exists: bool = True
    sha256: str | None = None
    size_bytes: int | None = None
    format: str = "missing"
    readable: bool = False
    reason_codes: list = field(default_factory=list)
    notes: list = field(default_factory=list)
    processing_status: str = "unsupported_or_needs_review"
    consent_status: str = "unverified"
    vault_name: str | None = None
    candidates: int = 0
    included: int = 0

    def public(self) -> dict:
        """Registry view without paths (file names may carry names)."""
        d = {"source_id": self.source_id, "manifest_row": self.row, "exists": self.exists, "sha256": self.sha256,
             "size_bytes": self.size_bytes, "format": self.format, "readable": self.readable,
             "processing_status": self.processing_status, "reason_codes": sorted(self.reason_codes),
             "notes": self.notes, "source_type": self.source_type, "evidence_rule": self.evidence_rule,
             "context_id": self.context_id, "consent_status": self.consent_status,
             "referenced_by_form": self.referenced_by_form, "evidence_candidates": self.candidates,
             "evidence_included": self.included}
        if self.evidence_rule == "survey_table":
            d["extraction"] = {"header_row": int(self.survey.get("header_row", 1))}
        if self.vault_name:
            d["vault_name"] = self.vault_name
        return d


def build_registry(manifest: AttachmentManifest, referenced_rows: set | None = None) -> list[SourceRecord]:
    ids = assign_source_ids(manifest)
    out = []
    for i, (a, sid) in enumerate(zip(manifest.entries, ids)):
        p = Path(a["local_path"])
        p = p if p.is_absolute() else manifest.base_dir / p
        rec = SourceRecord(row=i + 1, source_id=sid, path=p, ext=p.suffix.lower(), source_type=a["source_type"],
                           evidence_rule=a.get("evidence_rule"), participant_ids=list(a.get("participant_ids", [])),
                           context_id=a.get("context_id"), speaker_map=dict(a.get("speaker_map", {})),
                           survey=dict(a.get("survey", {})),
                           referenced_by_form=referenced_rows is None or i in referenced_rows)
        if not p.is_file():
            rec.exists = False
            rec.reason_codes.append("ATTACHMENT_FILE_MISSING")
            out.append(rec)
            continue
        rec.sha256, rec.size_bytes = sha256_file(p), p.stat().st_size
        info = detect_format(p)
        rec.format, rec.readable, rec.notes = info.format, info.readable, list(info.notes)
        rec.reason_codes += info.reason_codes
        if not rec.referenced_by_form:
            rec.notes.append("NOT_REFERENCED_BY_FORM")
        out.append(rec)
    return out


def vault_copy(registry: list[SourceRecord], vault_dir) -> list[dict]:
    """Copy each registered file to <vault>/<source_id><ext>, make it read-only
    and verify the hash. The vault must be outside the project (raw data)."""
    vault = require_outside_project(vault_dir, "vault directory")
    vault.mkdir(parents=True, exist_ok=True)
    done = []
    for rec in registry:
        if not rec.exists:
            continue
        name = f"{rec.source_id}{rec.ext}"
        dst = vault / name
        if dst.exists():
            if sha256_file(dst) != rec.sha256:
                raise IntakeError("VAULT_HASH_CONFLICT", f"{name} already exists with different content")
        else:
            shutil.copyfile(rec.path, dst)
            os.chmod(dst, stat.S_IREAD)
            if sha256_file(dst) != rec.sha256:
                raise IntakeError("VAULT_COPY_HASH_MISMATCH", name)
        rec.vault_name = name
        done.append({"source_id": rec.source_id, "vault_name": name, "sha256": rec.sha256})
    return done
