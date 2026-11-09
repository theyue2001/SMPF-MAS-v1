"""Google Form response export (CSV UTF-8 / UTF-8-BOM, or XLSX) -> research_intake.

One data row = one research-team submission. A versioned JSON mapping config
maps EXACT column headers (surrounding whitespace ignored) to research_intake
fields. Nothing is mapped from header similarity; unmapped columns are listed.
Typed answers are converted only through values the config declares
(enum_map / boolean_map / integer / unknown_values); anything else is reported
and left at the blank default, never guessed. Free text stays as given apart
from de-identification. File-upload columns become attachment references that
are resolved locally later (never fetched).
"""
from __future__ import annotations

import re
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

from ..evidence import pii_flags
from ..schema import get_schema, validate
from .common import (IntakeError, canonical_sha256, cell_to_str, decode_utf8, parse_csv_text, read_json_file,
                     read_xlsx_sheets, schema_errors, sha256_file, sha256_text)
from .deidentify import Redactor

TOPS = ("case_id", "research_background", "target_users", "research_methods", "use_contexts",
        "preliminary_findings", "authorization", "attachments")
ELEMENT_ARRAYS = ("research_methods", "use_contexts")
NO_REDACT_KEYS = {"case_id", "context_id", "clue_id", "need_id", "needs_status", "evidence_ids", "verified_at",
                  "score", "source_id"}
_TOKEN = re.compile(r"^([a-z_]+)(?:\[(\d+)\])?$")
_UPLOAD_SPLIT = re.compile(r"[,\s]+")


def blank_intake() -> dict:
    return {
        "case_id": "",
        "research_background": {"topic": "", "design_target": "", "purpose": "", "research_questions": []},
        "target_users": {"population": "", "participant_count": None, "characteristics": [], "experience": "",
                         "limitations": []},
        "research_methods": [],
        "use_contexts": [],
        "preliminary_findings": {"needs_status": "unknown", "need_clues": [], "need_importance_records": [],
                                 "importance_assessment_protocol": None},
        "authorization": {"deidentified": False, "research_use_approved": False,
                          "external_ai_processing_approved": False, "verified_by": None, "verified_at": None},
        "attachments": [],
    }


# ------------------------------------------------------------------ mapping config
def _tokens(target: str):
    out = []
    for part in target.split("."):
        m = _TOKEN.match(part)
        if not m:
            return None
        out.append((m.group(1), int(m.group(2)) if m.group(2) is not None else None))
    return out


def _node(tokens):
    node = get_schema("research_intake")
    for name, idx in tokens:
        props = node.get("properties") or {}
        if name not in props:
            return None
        node = props[name]
        if idx is not None:
            if node.get("type") != "array" or not isinstance(node.get("items"), dict):
                return None
            node = node["items"]
    return node


def _types(node) -> set:
    t = node.get("type")
    return set(t if isinstance(t, list) else [t]) if t else ({"string"} if "enum" in node else set())


@dataclass
class FieldMap:
    column: str
    target: str
    parse: str
    tokens: list
    node: dict
    occurrence: int | None = None
    optional: bool = False
    map: dict = field(default_factory=dict)
    unknown_values: list = field(default_factory=list)
    field_delimiter: str = "|"
    list_delimiter: str = ","
    record_fields: list = field(default_factory=list)
    fill_from_targets: dict = field(default_factory=dict)


@dataclass
class MappingConfig:
    raw: dict
    sha256: str
    fields: list
    constants: list

    mapping_id = property(lambda self: self.raw["mapping_id"])
    mapping_version = property(lambda self: self.raw["mapping_version"])
    sheet = property(lambda self: self.raw.get("sheet"))
    student_id_pattern = property(lambda self: (self.raw.get("deidentification") or {}).get("student_id_pattern"))
    min_term_length = property(lambda self: (self.raw.get("deidentification") or {}).get("min_identity_term_length", 2))


def _check_field(f: dict, n: int) -> FieldMap:
    where = f"fields[{n}] ({f['target']})"
    toks = _tokens(f["target"])
    if not toks or toks[0][0] not in TOPS:
        raise IntakeError("MAPPING_TARGET_UNKNOWN", where)
    if any(idx is not None for _, idx in toks[1:]) or (toks[0][1] is not None and (
            toks[0][0] not in ELEMENT_ARRAYS or len(toks) != 2)):
        raise IntakeError("MAPPING_TARGET_UNKNOWN", f"{where}: only research_methods[i].x / use_contexts[i].x may be indexed")
    node = _node(toks)
    if node is None:
        raise IntakeError("MAPPING_TARGET_UNKNOWN", where)
    parse, types = f["parse"], _types(node)
    is_attach = toks[0][0] == "attachments"
    if (parse == "file_upload_urls") != is_attach or (is_attach and len(toks) != 1):
        raise IntakeError("MAPPING_PARSE_INCOMPATIBLE", f"{where}: file_upload_urls <-> attachments only")
    item = node.get("items") if isinstance(node.get("items"), dict) else {}
    ok = {"text": "string" in types and "enum" not in node,
          "lines": "array" in types and _types(item) == {"string"},
          "integer": "integer" in types,
          "enum_map": "string" in types,
          "boolean_map": "boolean" in types,
          "records": "array" in types and _types(item) == {"object"} and not is_attach,
          "file_upload_urls": is_attach}[parse]
    if not ok:
        raise IntakeError("MAPPING_PARSE_INCOMPATIBLE", f"{where}: parse '{parse}' does not fit the schema type")
    fm = FieldMap(column=f["column"], target=f["target"], parse=parse, tokens=toks, node=node,
                  occurrence=f.get("occurrence"), optional=f.get("optional", False), map=f.get("map", {}),
                  unknown_values=f.get("unknown_values", []), field_delimiter=f.get("field_delimiter", "|"),
                  list_delimiter=f.get("list_delimiter", ","), record_fields=f.get("record_fields", []),
                  fill_from_targets=f.get("fill_from_targets", {}))
    if parse in ("enum_map", "boolean_map"):
        if not fm.map:
            raise IntakeError("MAPPING_CONFIG_INVALID", f"{where}: {parse} needs a 'map'")
        want = bool if parse == "boolean_map" else str
        if any(not isinstance(v, want) for v in fm.map.values()):
            raise IntakeError("MAPPING_CONFIG_INVALID", f"{where}: map values must be {want.__name__}")
        if parse == "enum_map" and "enum" in node and any(v not in node["enum"] for v in fm.map.values()):
            raise IntakeError("MAPPING_CONFIG_INVALID", f"{where}: map values must be in {node['enum']}")
    if parse == "records":
        props = item.get("properties") or {}
        if not fm.record_fields or any(r not in props for r in fm.record_fields):
            raise IntakeError("MAPPING_CONFIG_INVALID", f"{where}: record_fields must be fields of the record schema")
        for k, src in fm.fill_from_targets.items():
            st = _tokens(src)
            if k not in props or not st or _node(st) is None or "string" not in _types(_node(st)):
                raise IntakeError("MAPPING_CONFIG_INVALID", f"{where}: fill_from_targets.{k}")
    return fm


def load_mapping(path) -> MappingConfig:
    raw = read_json_file(path)
    errs = schema_errors("intake_form_mapping", raw)
    if errs:
        raise IntakeError("MAPPING_CONFIG_INVALID", "; ".join(errs))
    fields = [_check_field(f, n) for n, f in enumerate(raw["fields"])]
    seen = {}
    for f in fields:
        if f.parse != "file_upload_urls" and f.target in seen:
            raise IntakeError("MAPPING_CONFIG_INVALID", f"target {f.target} is mapped twice")
        seen[f.target] = f
    constants = []
    for c in raw.get("constants", []):
        toks = _tokens(c["target"])
        node = _node(toks) if toks else None
        if node is None or toks[0][0] not in ELEMENT_ARRAYS or len(toks) != 2:
            raise IntakeError("MAPPING_TARGET_UNKNOWN", f"constants: {c['target']}")
        if validate(c["value"], node):
            raise IntakeError("MAPPING_CONFIG_INVALID", f"constants: {c['target']} value does not fit the schema")
        if c["target"] in seen:
            raise IntakeError("MAPPING_CONFIG_INVALID", f"constants: {c['target']} is also mapped from a column")
        constants.append((toks, c["value"]))
    Redactor(None, (raw.get("deidentification") or {}).get("student_id_pattern"))  # compile check
    return MappingConfig(raw, canonical_sha256(raw), fields, constants)


# ------------------------------------------------------------------ export reading
@dataclass
class FormTable:
    format: str
    sha256: str
    sheet: str | None
    headers: list
    rows: list  # [(sheet_row_number, [cells])]


def read_form_export(path, sheet: str | None = None) -> FormTable:
    p = Path(path)
    if not p.exists():
        raise IntakeError("FILE_NOT_FOUND", p.name)
    with open(p, "rb") as fh:
        head = fh.read(4)
    sheet_name = None
    if head.startswith(b"PK\x03\x04"):
        try:
            with zipfile.ZipFile(p) as z:
                if "xl/workbook.xml" not in z.namelist():
                    raise IntakeError("FORM_EXPORT_UNSUPPORTED", "zip file is not an XLSX workbook")
        except zipfile.BadZipFile as exc:
            raise IntakeError("FORM_EXPORT_UNSUPPORTED", "unreadable XLSX") from exc
        sheets = read_xlsx_sheets(p)
        chosen = sheets[0] if sheet is None else next((s for s in sheets if s[1] == sheet), None)
        if chosen is None:
            raise IntakeError("FORM_SHEET_NOT_FOUND", "sheet named in the mapping config is not in the workbook")
        fmt, sheet_name, rows = "xlsx", chosen[1], chosen[2]
    else:
        try:
            rows = parse_csv_text(decode_utf8(p.read_bytes()))
        except UnicodeDecodeError as exc:
            raise IntakeError("FORM_EXPORT_NOT_UTF8", "export the responses as CSV (UTF-8) or XLSX") from exc
        fmt = "csv"
    if not rows:
        raise IntakeError("FORM_EXPORT_EMPTY", p.name)
    headers = [h.strip() for h in rows[0]]
    data = [(i, [cell_to_str(c) for c in r]) for i, r in enumerate(rows[1:], 2) if any(cell_to_str(c).strip() for c in r)]
    return FormTable(fmt, sha256_file(p), sheet_name, headers, data)


# ------------------------------------------------------------------ import
@dataclass
class Submission:
    row: int
    sheet_row: int
    case_id: str
    intake: dict
    attachment_refs: list
    issues: list = field(default_factory=list)
    unknown_as_given: list = field(default_factory=list)
    redactions: list = field(default_factory=list)
    withheld: list = field(default_factory=list)
    blocking: list = field(default_factory=list)

    def report(self) -> dict:
        return {"row": self.row, "sheet_row": self.sheet_row, "case_id": self.case_id, "issues": self.issues,
                "unknown_as_given": self.unknown_as_given,
                "attachment_refs": [{"column": r["column"], "position": r["position"], "ref_kind": ref_kind(r["ref"]),
                                     "ref_sha256": sha256_text(r["ref"])} for r in self.attachment_refs],
                "redactions": self.redactions, "withheld_residual_pii": self.withheld, "blocking": self.blocking}


def ref_kind(ref: str) -> str:
    low = ref.lower()
    if "drive.google.com" in low or "docs.google.com" in low:
        return "google_drive_url"
    if "://" in low:
        return "url"
    return "filename"


def _parse_records(f: FieldMap, value: str, issues: list):
    item = f.node["items"]
    props = item.get("properties", {})
    out = []
    for n, line in enumerate([ln.strip() for ln in value.splitlines() if ln.strip()], 1):
        parts = [x.strip() for x in line.split(f.field_delimiter)]
        if len(parts) > len(f.record_fields):
            issues.append({"code": "RECORD_FIELD_COUNT", "target": f.target, "record": n})
            continue
        rec, bad = {}, False
        for name, val in zip(f.record_fields, parts):
            if val == "":
                continue
            t = _types(props[name])
            if "integer" in t:
                if not re.fullmatch(r"[0-9]+", val):
                    issues.append({"code": "RECORD_VALUE_NOT_INTEGER", "target": f.target, "record": n, "field": name})
                    bad = True
                    break
                rec[name] = int(val)
            elif "array" in t:
                rec[name] = [x.strip() for x in val.split(f.list_delimiter) if x.strip()]
            else:
                rec[name] = val
        if not bad:
            out.append(rec)
    return out


def _set(intake: dict, elements: dict, toks: list, value):
    (top, idx), rest = toks[0], toks[1:]
    if idx is not None:
        elements.setdefault(top, {}).setdefault(idx, {})[rest[0][0]] = value
        return
    if not rest:
        intake[top] = value
        return
    node = intake[top]
    for name, _ in rest[:-1]:
        node = node.setdefault(name, {})
    node[rest[-1][0]] = value


def _get(intake: dict, toks: list):
    node = intake
    for name, _ in toks:
        if not isinstance(node, dict):
            return None
        node = node.get(name)
    return node


def _redact_tree(obj, path: str, redactor: Redactor, sub: Submission):
    if isinstance(obj, dict):
        for k in list(obj):
            if k in NO_REDACT_KEYS:
                continue
            p = f"{path}.{k}" if path else k
            if isinstance(obj[k], str):
                obj[k] = _redact_str(obj[k], p, redactor, sub)
            else:
                _redact_tree(obj[k], p, redactor, sub)
    elif isinstance(obj, list):
        keep = []
        for i, v in enumerate(obj):
            p = f"{path}[{i}]"
            if isinstance(v, str):
                r = _redact_str(v, p, redactor, sub)
                if r or not v:
                    keep.append(r)
            else:
                _redact_tree(v, p, redactor, sub)
                keep.append(v)
        obj[:] = keep


def _redact_str(text: str, path: str, redactor: Redactor, sub: Submission) -> str:
    if not text:
        return text
    out, counts = redactor.redact(text)
    if counts:
        sub.redactions.append({"locator": f"form:{path}", "counts": dict(sorted(counts.items()))})
    if pii_flags(out):
        sub.withheld.append({"locator": f"form:{path}", "pii_flag_types": pii_flags(out)})
        sub.issues.append({"code": "FORM_FIELD_WITHHELD_RESIDUAL_PII", "target": path})
        return ""
    return out


def _resolve_columns(table: FormTable, mapping: MappingConfig):
    cols, missing, dup = {}, [], []
    for f in mapping.fields:
        hits = [i for i, h in enumerate(table.headers) if h == f.column.strip()]
        if f.occurrence:
            hits = hits[f.occurrence - 1:f.occurrence]
        elif len(hits) > 1:
            dup.append({"column": f.column, "target": f.target, "count": len(hits)})
            continue
        if not hits:
            missing.append({"column": f.column, "target": f.target, "optional": f.optional})
            continue
        cols[id(f)] = hits[0]
    used = set(cols.values())
    unmapped = [{"position": i + 1, "header": h} for i, h in enumerate(table.headers) if i not in used]
    return cols, missing, dup, unmapped


def import_form(table: FormTable, mapping: MappingConfig, redactor: Redactor | None = None,
                assign_case_id: str | None = None) -> tuple[dict, list[Submission]]:
    redactor = redactor or Redactor(None, mapping.student_id_pattern)
    cols, missing, dup, unmapped = _resolve_columns(table, mapping)
    blocking = []
    if dup:
        blocking.append("DUPLICATE_HEADER")
    if any(not m["optional"] for m in missing):
        blocking.append("MAPPED_COLUMN_MISSING")
    case_mapped = any(f.target == "case_id" for f in mapping.fields)
    subs = []
    for sheet_row, cells in table.rows:
        sub = Submission(row=sheet_row - 1, sheet_row=sheet_row, case_id="", intake=blank_intake(), attachment_refs=[])
        elements, has_value = {}, set()
        for f in mapping.fields:
            if id(f) not in cols:
                continue
            raw = cells[cols[id(f)]] if cols[id(f)] < len(cells) else ""
            val = raw.strip()
            if not val:
                continue
            parsed, present = None, True
            if f.parse == "text":
                parsed = val
            elif f.parse == "lines":
                parsed = [ln.strip() for ln in val.splitlines() if ln.strip()]
            elif f.parse == "integer":
                if val in f.unknown_values:
                    parsed = None
                    sub.unknown_as_given.append({"target": f.target, "column": f.column})
                elif re.fullmatch(r"[0-9]+", val):
                    parsed = int(val)
                else:
                    sub.issues.append({"code": "VALUE_NOT_INTEGER", "target": f.target, "column": f.column})
                    present = False
            elif f.parse in ("enum_map", "boolean_map"):
                if val in f.map:
                    parsed = f.map[val]
                else:
                    sub.issues.append({"code": "VALUE_NOT_MAPPED", "target": f.target, "column": f.column})
                    present = False
            elif f.parse == "records":
                if val in f.unknown_values:
                    parsed = []
                    sub.unknown_as_given.append({"target": f.target, "column": f.column})
                else:
                    parsed = _parse_records(f, val, sub.issues)
            elif f.parse == "file_upload_urls":
                for pos, ref in enumerate([x for x in _UPLOAD_SPLIT.split(val) if x], 1):
                    sub.attachment_refs.append({"column": f.column, "position": pos, "ref": ref})
                continue
            if not present:
                continue
            _set(sub.intake, elements, f.tokens, parsed)
            if f.tokens[0][1] is not None:
                has_value.add((f.tokens[0][0], f.tokens[0][1]))
        # array elements: only those with at least one answered column; constants never create one
        for toks, value in mapping.constants:
            key = (toks[0][0], toks[0][1])
            if key in has_value:
                elements[key[0]][key[1]].setdefault(toks[1][0], value)
        for top in ELEMENT_ARRAYS:
            items_node = get_schema("research_intake")["properties"][top]["items"]
            for idx in sorted((elements.get(top) or {})):
                if (top, idx) not in has_value:
                    continue
                el = elements[top][idx]
                for req in items_node.get("required", []):
                    if req not in el and "string" in _types(items_node["properties"][req]):
                        el[req] = ""
                        sub.issues.append({"code": "REQUIRED_FIELD_EMPTY", "target": f"{top}[{idx}].{req}"})
                sub.intake[top].append(el)
        # records: fill declared fields from other answered targets, then check each record
        for f in mapping.fields:
            if f.parse != "records":
                continue
            recs = _get(sub.intake, f.tokens) or []
            item = f.node["items"]
            kept = []
            for n, rec in enumerate(recs, 1):
                for k, src in f.fill_from_targets.items():
                    if k not in rec:
                        v = _get(sub.intake, _tokens(src))
                        if isinstance(v, str) and v:
                            rec[k] = v
                if f.target == "preliminary_findings.need_clues":
                    rec.setdefault("evidence_ids", [])
                if validate(rec, item):
                    sub.issues.append({"code": "RECORD_INVALID", "target": f.target, "record": n,
                                       "paths": sorted({e.split(":", 1)[0] for e in validate(rec, item)})})
                    continue
                kept.append(rec)
            if recs:
                _set(sub.intake, {}, f.tokens, kept)
        # case id
        cid = sub.intake.get("case_id") or ""
        if not case_mapped and assign_case_id:
            cid = assign_case_id
        sub.intake["case_id"] = cid
        sub.case_id = cid
        if not cid:
            sub.blocking.append("CASE_ID_MISSING")
        _redact_tree(sub.intake, "", redactor, sub)
        errs = schema_errors("research_intake", sub.intake)
        if errs:
            sub.blocking.append("INTAKE_SCHEMA_INVALID")
            sub.issues.append({"code": "INTAKE_SCHEMA_INVALID", "paths": sorted({e.split(":", 1)[0] for e in errs})})
        sub.blocking = blocking + sub.blocking
        subs.append(sub)
    report = {
        "report_type": "smpf_form_import_report",
        "form_export": {"format": table.format, "sha256": table.sha256, "sheet": table.sheet,
                        "submissions": len(table.rows)},
        "mapping": {"mapping_id": mapping.mapping_id, "mapping_version": mapping.mapping_version,
                    "sha256": mapping.sha256},
        "unmapped_columns": unmapped,
        "missing_columns": missing,
        "duplicate_headers": dup,
        "blocking": blocking,
        "submissions": [s.report() for s in subs],
    }
    return report, subs


def select_submission(subs: list[Submission], row: int | None = None, case_id: str | None = None) -> Submission:
    picked = subs
    if row is not None:
        picked = [s for s in picked if s.row == row]
    if case_id is not None:
        picked = [s for s in picked if s.case_id == case_id] if any(s.case_id for s in picked) else picked
    if len(picked) != 1:
        raise IntakeError("SUBMISSION_NOT_SELECTED",
                          f"{len(picked)} submissions match; select one with --row or --case-id")
    return picked[0]
