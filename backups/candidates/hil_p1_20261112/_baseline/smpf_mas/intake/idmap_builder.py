"""Build the identity map (real name -> anonymous participant ID) from a questionnaire
export, so the researcher does not have to type it, and read it back for the local
"who is who" view.

The identity map stays OUTSIDE the project (require_outside_project) and its content is
never printed by the CLI, written to bundles/reports/logs, or returned by anything except
`lookup`, which only the local UI calls (the browser shows it; Claude Code never receives it).

IDs are assigned deterministically in row order (P01, P02, ...) unless the file already has
an ID column. Nothing is guessed: no nickname or given-name derivation, no fuzzy matching;
blank names are skipped and counted; duplicate or too-short names are refused with row numbers.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from .common import (ID_PATTERN, IntakeError, cell_to_str, decode_utf8, load_json_or_csv, parse_csv_text,
                     read_xlsx_sheets, require_outside_project, schema_errors, write_json_file)
from .deidentify import IdentityMap

MIN_TERM = 2


def read_rows(path, sheet: str | None = None) -> list[list[str]]:
    p = Path(path)
    if not p.is_file():
        raise IntakeError("FILE_NOT_FOUND", p.name)
    with open(p, "rb") as fh:
        head = fh.read(4)
    if head.startswith(b"PK\x03\x04"):
        sheets = read_xlsx_sheets(p)
        chosen = sheets[0] if sheet is None else next((s for s in sheets if s[1] == sheet), None)
        if chosen is None:
            raise IntakeError("FORM_SHEET_NOT_FOUND", "sheet is not in the workbook")
        return [[cell_to_str(c) for c in r] for r in chosen[2]]
    try:
        return parse_csv_text(decode_utf8(p.read_bytes()))
    except UnicodeDecodeError as exc:
        raise IntakeError("FORM_EXPORT_NOT_UTF8", "export as CSV (UTF-8) or XLSX") from exc


def headers_of(path, header_row: int = 1, sheet: str | None = None) -> dict:
    rows = read_rows(path, sheet)
    if not 1 <= header_row <= len(rows):
        raise IntakeError("HEADER_ROW_OUT_OF_RANGE", f"file has {len(rows)} rows")
    heads = [h.strip() for h in rows[header_row - 1]]
    return {"headers": heads, "data_rows": max(0, len(rows) - header_row)}


def default_output(source) -> Path:
    stem = re.sub(r"[^A-Za-z0-9_-]+", "_", Path(source).stem).strip("_") or "questionnaire"
    return Path.home() / "SMPF_secure" / f"identity_map_{stem}.json"


def _col(heads: list[str], name: str | None, what: str) -> int | None:
    if not name:
        return None
    hits = [i for i, h in enumerate(heads) if h == name.strip()]
    if len(hits) != 1:
        raise IntakeError("IDMAP_COLUMN_NOT_FOUND" if not hits else "IDMAP_COLUMN_AMBIGUOUS", what)
    return hits[0]


def build_identity_map(source, name_column: str, out=None, *, header_row: int = 1, sheet: str | None = None,
                       alias_columns=(), student_id_column: str | None = None,
                       id_column: str | None = None) -> dict:
    """Write the identity map. Returns counts and participant IDs only (never names)."""
    out = require_outside_project(out or default_output(source), "identity map")
    rows = read_rows(source, sheet)
    if not 1 <= header_row <= len(rows):
        raise IntakeError("HEADER_ROW_OUT_OF_RANGE", f"file has {len(rows)} rows")
    heads = [h.strip() for h in rows[header_row - 1]]
    ci = _col(heads, name_column, "name column")
    if ci is None:
        raise IntakeError("IDMAP_COLUMN_NOT_FOUND", "name column")
    cal = [_col(heads, a, "alias column") for a in alias_columns]
    csid = _col(heads, student_id_column, "student id column")
    cid = _col(heads, id_column, "participant id column")

    def cell(r, i):
        return cell_to_str(r[i]).strip() if i is not None and i < len(r) else ""

    people, seen, skipped = [], {}, 0
    for n, r in enumerate(rows[header_row:], header_row + 1):
        name = cell(r, ci)
        if not name:
            if any(cell_to_str(c).strip() for c in r):
                skipped += 1
            continue
        if len(name) < MIN_TERM:
            raise IntakeError("IDMAP_NAME_TOO_SHORT", f"row {n}: names need at least {MIN_TERM} characters")
        if name in seen:
            raise IntakeError("IDMAP_DUPLICATE_NAME", f"rows {seen[name]} and {n} have the same name; "
                                                      "one row must be one person (fix the file or merge the rows)")
        seen[name] = n
        people.append((n, name, [a for a in (cell(r, i) for i in cal) if a and a != name], cell(r, csid), cell(r, cid)))
    if not people:
        raise IntakeError("IDMAP_NO_PEOPLE", "the name column has no values")
    width = max(2, len(str(len(people))))
    entries, used = [], set()
    for k, (n, name, aliases, sid, pid) in enumerate(people, 1):
        pid = pid or f"P{k:0{width}d}"
        if not re.match(ID_PATTERN, pid):
            raise IntakeError("IDMAP_BAD_PARTICIPANT_ID", f"row {n}: participant id must be letters/digits/_/-")
        if pid in used:
            raise IntakeError("IDMAP_DUPLICATE_PARTICIPANT_ID", f"row {n}")
        used.add(pid)
        e = {"participant_id": pid, "names": [name]}
        if aliases:
            e["aliases"] = sorted(set(aliases))
        if sid:
            e["student_ids"] = [sid]
        entries.append(e)
    data = {"map_type": "smpf_identity_map", "entries": entries}
    errs = schema_errors("intake_identity_map", data, echo_values=False)
    if errs:
        raise IntakeError("IDENTITY_MAP_INVALID", "schema errors at " + ", ".join(errs))
    new_bytes = (json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    if out.exists():                                  # never overwrite an existing map
        if out.read_bytes() != new_bytes:
            raise IntakeError("IDMAP_OUTPUT_EXISTS", f"{out.name} exists with different content; choose another file name")
    else:
        write_json_file(out, data)
    IdentityMap.load(out)                             # round-trip through the real loader
    return {"out": str(out), "participants": len(entries), "participant_ids": [e["participant_id"] for e in entries],
            "skipped_blank_rows": skipped,
            "note": "names are not echoed; a nickname or given-name that is not in the file cannot be detected - "
                    "add an alias column if answers use nicknames"}


def lookup(path) -> dict:
    """participant_id -> [names + aliases] for the local who-is-who view (never student IDs)."""
    require_outside_project(path, "identity map")
    kind, data = load_json_or_csv(path)
    out: dict = {}
    if kind == "csv":
        for r in data:
            if r.get("kind") in ("name", "alias") and r.get("participant_id") and r.get("value"):
                out.setdefault(r["participant_id"], []).append(r["value"])
    else:
        for e in (data or {}).get("entries", []):
            out[e["participant_id"]] = list(e.get("names", [])) + list(e.get("aliases", []))
    return out
