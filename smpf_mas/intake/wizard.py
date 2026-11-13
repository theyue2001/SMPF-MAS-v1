"""Guided intake: turn a few plain answers into the four input files the pipeline needs.

The researcher picks the form export and the attachment folder and answers a handful of
plain questions in the UI wizard. This module (deterministic, offline, no LLM):
  * scan_form   - reads the export and SUGGESTS which column holds what (keyword match on the
                  header); the researcher confirms or changes every suggestion;
  * scan_folder - lists attachment files with a suggested type (by file name / extension);
  * compose     - writes the generated mapping config, attachment manifest and consent register
                  under ~/SMPF_secure/jobs/<case>/ (outside the project: file names can carry
                  names) and returns a job for pipeline.run_intake.

Nothing is invented: authorization comes from the answers in the form export (the researcher
sees how each answer was read and can change it); consent comes from the researcher's explicit
choice (or a consent file they supply); an unsure answer records `unverified`, so no evidence is
used. All validation, tracing and confirmation stay in pipeline.py.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from .common import IntakeError, cell_to_str, read_json_file, require_outside_project, safe_name
from .form import read_form_export
from .idmap_builder import lookup

JOBS_ROOT = Path.home() / "SMPF_secure" / "jobs"

SLOTS = {   # slot -> (research_intake target, parse, header keywords)
    "case_id": ("case_id", "text", ("案例代碼", "案例編號", "case id", "case_id", "case")),
    "topic": ("research_background.topic", "text", ("研究主題", "主題", "topic")),
    "design_target": ("research_background.design_target", "text", ("設計對象", "設計標的", "設計目標", "design target")),
    "purpose": ("research_background.purpose", "text", ("研究目的", "目的", "purpose")),
    "population": ("target_users.population", "text", ("目標族群", "族群", "受訪對象", "target users", "population")),
    "participant_count": ("target_users.participant_count", "integer", ("參與人數", "受訪人數", "人數", "participants")),
}
AUTH = {    # slot -> (target, header keywords)
    "deidentified": ("authorization.deidentified", ("去識別", "de-identif", "deidentif", "匿名")),
    "research_use_approved": ("authorization.research_use_approved", ("同意研究", "研究使用", "研究用途")),
    "external_ai_processing_approved": ("authorization.external_ai_processing_approved",
                                        ("外部 ai", "外部ai", "ai 處理", "ai處理", "external ai")),
}
YES = {"是", "是，已確認", "是,已確認", "已確認", "同意", "已同意", "確認", "yes", "y", "true", "已去識別化"}
NO = {"否", "不同意", "未確認", "no", "n", "false", "尚未"}
UPLOAD_WORDS = ("上傳", "upload", "附件")
TYPE_GUESS = (   # keywords in the file name -> (source_type, evidence_rule)
    (("逐字稿", "訪談", "transcript", "interview"), ("interview", "transcript_turns")),
    (("觀察", "observation"), ("observation", "observation_paragraphs")),
    (("備忘", "memo", "筆記"), ("researcher_memo", "researcher_memo_paragraphs")),
    (("問卷", "survey", "questionnaire"), ("survey", "survey_table")),
)
MEDIA = {".png": "photo", ".jpg": "photo", ".jpeg": "photo", ".gif": "photo", ".mp4": "video", ".mov": "video",
         ".mp3": "audio", ".m4a": "audio", ".wav": "audio"}
TEXT_EXTS = {".txt", ".md", ".docx", ".pdf"}
TABLE_EXTS = {".csv", ".xlsx"}
ID_PREFIX = {"interview": "INT", "observation": "OBS", "survey": "SUR", "researcher_memo": "MEMO"}
RULE_FOR_TYPE = {"interview": "transcript_turns", "observation": "observation_paragraphs", "survey": "survey_table",
                 "researcher_memo": "researcher_memo_paragraphs"}


def _find(headers, words, used=()):
    low = [h.lower() for h in headers]
    hits = [h for h, l in zip(headers, low) if any(w in l for w in words) and h not in used]
    return hits


def _read_cells(headers, cells):
    return {h: (cells[i].strip() if i < len(cells) else "") for i, h in enumerate(headers)}


def scan_form(path, row: int | None = None) -> dict:
    t = read_form_export(path, None)
    if not t.rows:
        raise IntakeError("FORM_EXPORT_EMPTY", Path(path).name)
    headers = t.headers
    n = len(t.rows)
    chosen = None
    if row is not None:
        chosen = next((cells for r, cells in t.rows if r - 1 == row), None)
    elif n == 1:
        chosen, row = t.rows[0][1], t.rows[0][0] - 1
    values = _read_cells(headers, chosen) if chosen else {}
    slots, used = {}, set()
    for slot, (_t, _p, words) in SLOTS.items():
        c = _find(headers, words, used if slot != "case_id" else ())
        slots[slot] = {"candidates": c, "column": c[0] if c else None}
        if c:
            used.add(c[0])
    auth = {}
    for slot, (_t, words) in AUTH.items():
        c = _find(headers, words)
        col = c[0] if c else None
        seen = values.get(col, "") if col else ""
        low = seen.strip().lower()
        auth[slot] = {"candidates": c, "column": col, "answer": seen,
                      "reads_as": True if low in {y.lower() for y in YES} else (False if low in {x.lower() for x in NO}
                                                                              else None)}
    uploads = [h for h in headers if any(w in h.lower() for w in UPLOAD_WORDS)]
    refs = []
    for h in uploads:
        v = values.get(h, "")
        for pos, ref in enumerate([x for x in re.split(r"[,\s]+", v) if x], 1):
            refs.append({"column": h, "position": pos, "ref": ref})
    preview = {s: (values.get(slots[s]["column"], "")[:80] if slots[s]["column"] else "") for s in slots}
    summaries = [{"row": r - 1, "label": " / ".join(filter(None, (
        _read_cells(headers, cells).get(slots["case_id"]["column"] or "", ""),
        _read_cells(headers, cells).get(slots["topic"]["column"] or "", "")[:40]))) or f"第 {r - 1} 列"}
        for r, cells in t.rows[:50]]
    return {"headers": headers, "submissions": n, "row": row, "slots": slots, "auth": auth, "uploads": uploads,
            "refs": refs, "preview": preview, "rows": summaries,
            "values": {h: v[:80] for h, v in values.items()}}


def guess_type(name: str) -> tuple[str, str]:
    low, ext = name.lower(), Path(name).suffix.lower()
    if ext in MEDIA:
        return MEDIA[ext], "register_only"
    for words, res in TYPE_GUESS:
        if any(w in low for w in words):
            if res[1] == "survey_table" and ext not in TABLE_EXTS:
                break
            return res
    if ext in TABLE_EXTS:
        return "survey", "survey_table"
    if ext in TEXT_EXTS:
        return "interview", "transcript_turns"
    return "other", "register_only"


def scan_folder(path) -> dict:
    p = Path(path)
    if not p.is_dir():
        raise IntakeError("FILE_NOT_FOUND", "attachment folder")
    files = []
    for f in sorted(p.iterdir(), key=lambda x: x.name.lower()):
        if f.is_file() and not f.name.startswith("."):
            st, rule = guess_type(f.name)
            files.append({"name": f.name, "path": str(f), "size": f.stat().st_size, "source_type": st,
                          "evidence_rule": rule})
    return {"folder": str(p), "files": files}


def _auto_pair(refs: list, files: list) -> dict:
    """form upload ref -> local file path, only where the file name appears in the ref (never guessed otherwise)."""
    out = {}
    for r in refs:
        for f in files:
            if f["name"].lower() == r["ref"].split("/")[-1].lower():
                out[f"{r['column']}#{r['position']}"] = f["path"]
    return out


def column_values(path, header_row: int, column: str, limit: int = 200) -> dict:
    """Distinct non-blank values of one column (for the survey respondent step), first-seen order."""
    from .idmap_builder import read_rows
    rows = read_rows(path)
    if not 1 <= header_row <= len(rows):
        raise IntakeError("HEADER_ROW_OUT_OF_RANGE", f"file has {len(rows)} rows")
    heads = [h.strip() for h in rows[header_row - 1]]
    if heads.count(column) != 1:
        raise IntakeError("IDMAP_COLUMN_NOT_FOUND", "column")
    i, seen = heads.index(column), []
    for r in rows[header_row:]:
        v = cell_to_str(r[i]).strip() if i < len(r) else ""
        if v and v not in seen:
            seen.append(v)
    return {"values": seen[:limit], "truncated": len(seen) > limit}


def pair_refs(refs: list, files: list) -> dict:
    return _auto_pair(refs, files)


def compose(spec: dict, jobs_root=None) -> dict:
    """Write the generated input files and return a normalize_job()-ready dict."""
    def need(k):
        if spec.get(k) in (None, "", [], {}):
            raise IntakeError("WIZARD_SPEC_INVALID", f"missing: {k}")
        return spec[k]
    form = Path(need("form_export"))
    if not form.is_file():
        raise IntakeError("FILE_NOT_FOUND", form.name)
    info = scan_form(form, spec.get("row"))
    case_id = (spec.get("case_id") or "").strip() or None
    cols = spec.get("columns") or {}
    fields = []
    if cols.get("case_id"):       # the form's own value wins (same behaviour as the manual mapping)
        fields.append({"column": cols["case_id"], "target": "case_id", "parse": "text"})
    elif not case_id:
        raise IntakeError("WIZARD_SPEC_INVALID", "case id: pick the column or type one")
    for slot in ("topic", "design_target", "purpose", "population", "participant_count"):
        if cols.get(slot):
            tgt, parse, _w = SLOTS[slot]
            fields.append({"column": cols[slot], "target": tgt, "parse": parse})
    auth = need("auth")
    for slot, (tgt, _w) in AUTH.items():
        a = auth.get(slot) or {}
        if not a.get("column") or a.get("reads_as") not in (True, False) or a.get("answer") in (None, ""):
            raise IntakeError("WIZARD_SPEC_INVALID", f"authorization question not answered: {slot}")
        fields.append({"column": a["column"], "target": tgt, "parse": "boolean_map",
                       "map": {a["answer"].strip(): bool(a["reads_as"])}})
    optional_cols = set(spec.get("optional_uploads") or [])    # the researcher said: this upload column may be empty
    for col in spec.get("uploads") or []:
        f = {"column": col, "target": "attachments", "parse": "file_upload_urls"}
        if col in optional_cols:
            f["optional"] = True
        fields.append(f)
    mapping = {"config_type": "smpf_google_form_mapping", "mapping_id": f"WIZARD-{safe_name(case_id or 'form')}",
               "mapping_version": "1", "description": "Generated by the intake wizard from the researcher's answers.",
               "sheet": None, "fields": fields, "constants": [],
               "deidentification": {"student_id_pattern": None, "min_identity_term_length": 2}}

    ident = Path(need("identity_map"))
    require_outside_project(ident, "identity map")
    pids = sorted(lookup(ident).keys())

    pairs = spec.get("pairs") or {}
    refs = {f"{r['column']}#{r['position']}": r for r in info["refs"]}
    counters, attachments = {}, []
    interviewer = [x.strip() for x in spec.get("interviewer_labels", []) if x.strip()]
    for f in spec.get("files") or []:
        fp = Path(f["path"])
        if not fp.is_file():
            raise IntakeError("FILE_NOT_FOUND", fp.name)
        st = f["source_type"]
        rule = f.get("evidence_rule") or RULE_FOR_TYPE.get(st, "register_only")
        prefix = ID_PREFIX.get(st, "MEDIA")
        counters[prefix] = counters.get(prefix, 0) + 1
        ref = next((refs[k]["ref"] for k, v in pairs.items() if v == f["path"] and k in refs), fp.name)
        a = {"ref": ref, "local_path": str(fp), "source_id": f"SRC-{prefix}{counters[prefix]:02d}", "source_type": st,
             "evidence_rule": rule}
        if st in ("interview", "survey", "focus_group"):
            a["participant_ids"] = pids
        if rule == "transcript_turns":
            a["speaker_map"] = {lab: None for lab in interviewer}
        if rule == "survey_table":
            sv = f.get("survey") or {}
            qcols = [q for q in sv.get("question_columns", []) if q]
            if not qcols:
                raise IntakeError("WIZARD_SPEC_INVALID", f"survey file needs question columns: {fp.name}")
            a["survey"] = {"header_row": int(sv.get("header_row") or 1), "question_columns": qcols}
            if sv.get("respondent_column"):
                a["survey"]["respondent_column"] = sv["respondent_column"]
                if sv.get("respondent_map"):   # value -> participant ID, or null = not a participant
                    a["survey"]["respondent_map"] = {k: (v or None) for k, v in sv["respondent_map"].items()}
        attachments.append(a)
    if not attachments:
        raise IntakeError("WIZARD_SPEC_INVALID", "no attachment files were chosen")
    return _write(spec, mapping, attachments, form, ident, jobs_root)


def _write(spec, mapping, attachments, form, ident, jobs_root):
    # case id for the manifest: the form's value when the form has the column, else the typed one
    t = read_form_export(form, None)
    typed = (spec.get("case_id") or "").strip()
    col = (spec.get("columns") or {}).get("case_id")
    if col:
        i = t.headers.index(col)
        row = spec.get("row")
        cells = next((c for r, c in t.rows if row is None or r - 1 == row), None)
        if cells is None:
            raise IntakeError("SUBMISSION_NOT_SELECTED", "choose which submission to import")
        case_id = (cells[i].strip() if i < len(cells) else "") or typed
    else:
        case_id = typed
    if not case_id:
        raise IntakeError("WIZARD_SPEC_INVALID", "case id is empty")
    folder = Path(jobs_root or JOBS_ROOT) / safe_name(case_id)
    require_outside_project(folder, "generated job folder")
    folder.mkdir(parents=True, exist_ok=True)
    manifest = {"manifest_type": "smpf_attachment_manifest", "manifest_version": "1", "case_id": case_id,
                "data_classification": "research_data",
                "description": "Generated by the intake wizard. Contains local file names: keep outside the project.",
                "attachments": attachments}
    mode = (spec.get("consent") or {}).get("mode")
    if mode == "file":
        cp = Path((spec["consent"]).get("path") or "")
        if not cp.is_file():
            raise IntakeError("FILE_NOT_FOUND", "consent register")
        consent_path = cp
    elif mode in ("all", "unsure"):
        status = "approved_for_processing" if mode == "all" else "unverified"
        entries = [{"participant_id": None, "source_id": a["source_id"], "status": status,
                    "recorded_by_role": "researcher declaration in the intake wizard"} for a in attachments]
        consent_path = folder / "consent_register.json"
        consent_path.write_text(json.dumps({"register_type": "smpf_consent_register", "entries": entries},
                                           ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    else:
        raise IntakeError("WIZARD_SPEC_INVALID", "consent: choose one of the three answers")
    mp, ap = folder / "form_mapping.json", folder / "attachment_manifest.json"
    mp.write_text(json.dumps(mapping, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    ap.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return {"form_export": str(form), "mapping": str(mp), "attachment_manifest": str(ap),
            "consent_register": str(consent_path), "identity_map": str(ident), "case_id": None if col else case_id,
            "row": spec.get("row"), "generated_in": str(folder)}
