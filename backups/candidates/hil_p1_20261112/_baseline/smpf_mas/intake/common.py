"""Shared helpers for the intake package: errors, hashing, deterministic JSON
files, project-boundary checks and simple table/record readers."""
from __future__ import annotations

import csv
import hashlib
import hmac
import io
import json
import os
from datetime import date, datetime, time
from pathlib import Path

from ..schema import validate_named
from ..util import ROOT

ID_PATTERN = r"^[A-Za-z0-9][A-Za-z0-9_-]*$"
SEGMENT_KEY_PREFIX = b"smpf-intake-segment-key-v1\x00"


class IntakeError(ValueError):
    """Blocking intake problem. `code` is a stable reason code; `detail` never
    contains participant text or identity-map content."""

    def __init__(self, code: str, detail: str = ""):
        self.code, self.detail = code, detail
        super().__init__(f"{code}: {detail}" if detail else code)


# ------------------------------------------------------------------ hashing
def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_text(text: str) -> str:
    return sha256_bytes(text.encode("utf-8"))


def sha256_file(path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def segment_key(path) -> bytes:
    """Per-file secret for segment HMACs: SHA-256 over a fixed prefix plus the
    file bytes. Differs from the published file SHA-256, so a short raw segment
    (e.g. a single survey cell) cannot be guessed from the manifest alone."""
    h = hashlib.sha256(SEGMENT_KEY_PREFIX)
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.digest()


def segment_hmac(key: bytes, locator: str, raw: str) -> str:
    return hmac.new(key, locator.encode("utf-8") + b"\x00" + raw.encode("utf-8"), hashlib.sha256).hexdigest()


def canonical_sha256(obj) -> str:
    return sha256_text(json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":")))


# ------------------------------------------------------------------ JSON files
def json_bytes(obj) -> bytes:
    """Deterministic file bytes (LF line ends on every platform)."""
    return (json.dumps(obj, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


def write_json_file(path, obj) -> str:
    data = json_bytes(obj)
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(data)
    return sha256_bytes(data)


def read_json_file(path):
    return json.loads(Path(path).read_bytes().decode("utf-8-sig"))


def schema_errors(name: str, obj, echo_values: bool = True) -> list[str]:
    errs = validate_named(name, obj)
    if echo_values:
        return errs
    # keep only the JSON path of each error (identity maps: never echo values)
    return sorted({e.split(":", 1)[0] for e in errs})


# ------------------------------------------------------------------ paths
def _forms(p) -> set[str]:
    return {os.path.normcase(os.path.abspath(str(p))), os.path.normcase(os.path.realpath(str(p)))}


def is_inside(path, root=ROOT) -> bool:
    for c in _forms(path):
        for r in _forms(root):
            try:
                if os.path.commonpath([c, r]) == r:
                    return True
            except ValueError:  # different drives on Windows
                continue
    return False


def require_outside_project(path, what: str) -> Path:
    if is_inside(path):
        raise IntakeError("PATH_INSIDE_PROJECT",
                          f"{what} must be stored outside the project folder (Claude Code can read the project tree)")
    return Path(path)


def safe_name(text: str) -> str:
    return "".join(ch if ch.isalnum() and ch.isascii() or ch in "-_" else "_" for ch in text) or "case"


# ------------------------------------------------------------------ cells / text
def cell_to_str(v) -> str:
    if v is None:
        return ""
    if isinstance(v, bool):
        return "TRUE" if v else "FALSE"
    if isinstance(v, int):
        return str(v)
    if isinstance(v, float):
        return str(int(v)) if v.is_integer() else repr(v)
    if isinstance(v, datetime):
        return v.isoformat(sep=" ")
    if isinstance(v, (date, time)):
        return v.isoformat()
    return str(v)


def decode_utf8(data: bytes) -> str:
    """Strict UTF-8 (optional BOM). Raises UnicodeDecodeError otherwise."""
    if data.startswith(b"\xef\xbb\xbf"):
        data = data[3:]
    return data.decode("utf-8")


def parse_csv_text(text: str) -> list[list[str]]:
    return [list(r) for r in csv.reader(io.StringIO(text, newline=""))]


def read_csv_rows(path) -> list[list[str]]:
    return parse_csv_text(decode_utf8(Path(path).read_bytes()))


def read_xlsx_sheets(path) -> list[tuple[int, str, list[list[str]]]]:
    from openpyxl import load_workbook  # local import: optional heavy dependency
    wb = load_workbook(str(path), read_only=False, data_only=True)
    try:
        out = []
        for i, ws in enumerate(wb.worksheets, 1):
            rows = [[cell_to_str(v) for v in row] for row in ws.iter_rows(values_only=True)]
            out.append((i, ws.title, rows))
        return out
    finally:
        wb.close()


def load_json_or_csv(path) -> tuple[str, object]:
    """('json', obj) or ('csv', list[dict]) — CSV cells are strings."""
    p = Path(path)
    if not p.exists():
        raise IntakeError("FILE_NOT_FOUND", p.name)
    if p.suffix.lower() == ".csv":
        try:
            rows = read_csv_rows(p)
        except UnicodeDecodeError as exc:
            raise IntakeError("CSV_NOT_UTF8", p.name) from exc
        if not rows:
            return "csv", []
        head = [h.strip() for h in rows[0]]
        recs = []
        for r in rows[1:]:
            if not any(c.strip() for c in r):
                continue
            recs.append({h: (r[i].strip() if i < len(r) else "") for i, h in enumerate(head) if h})
        return "csv", recs
    try:
        return "json", read_json_file(p)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise IntakeError("JSON_INVALID", p.name) from exc


def split_list(value: str, sep: str = ";") -> list[str]:
    return [x.strip() for x in (value or "").split(sep) if x.strip()]
