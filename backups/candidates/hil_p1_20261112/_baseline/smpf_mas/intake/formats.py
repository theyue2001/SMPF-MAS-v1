"""Format identification (magic bytes + extension), readers for the readable
formats and source locators.

Readable: txt, md, csv (UTF-8), xlsx, docx (body paragraphs), pdf with a text
layer. Everything else (images, audio, video, scanned PDF, legacy Office,
non-UTF-8 text, unknown) is `unsupported_or_needs_review` and is never read for
content. Originals are only opened for reading.

Locators (1-based):
  text   SRC/line:12-14
  docx   SRC/para:4-6
  pdf    SRC/page:1/block:2/line:1..page:1/block:3/line:2
  table  SRC/sheet:1/row:5/col:3          (csv has one sheet: 1)
"""
from __future__ import annotations

import re
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from xml.etree import ElementTree as ET

from .common import decode_utf8, parse_csv_text, read_xlsx_sheets

READABLE_FORMATS = ("txt", "md", "csv", "xlsx", "docx", "pdf")
TEXTUAL_FORMATS = ("txt", "md", "docx", "pdf")
TABLE_FORMATS = ("csv", "xlsx")
EXTENSIONS = {"txt": {".txt"}, "md": {".md", ".markdown"}, "csv": {".csv"}, "xlsx": {".xlsx"},
              "docx": {".docx"}, "pdf": {".pdf"}}
W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
MAX_TEXT_BYTES = 64 * 1024 * 1024


@dataclass
class FormatInfo:
    format: str
    readable: bool
    reason_codes: list = field(default_factory=list)
    notes: list = field(default_factory=list)  # non-blocking (e.g. PDF pages without text layer)


@dataclass
class Unit:
    kind: str    # "line" | "para" | "pdf"
    pos: tuple   # (n,) | (n,) | (page, block, line)
    text: str

    @property
    def label(self) -> str:
        if self.kind == "line":
            return f"line:{self.pos[0]}"
        if self.kind == "para":
            return f"para:{self.pos[0]}"
        return f"page:{self.pos[0]}/block:{self.pos[1]}/line:{self.pos[2]}"


# ------------------------------------------------------------------ detection
def _magic(head: bytes) -> str | None:
    if head.startswith(b"%PDF-"):
        return "pdf"
    if head.startswith(b"PK\x03\x04"):
        return "zip"
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if head.startswith(b"\xff\xd8\xff"):
        return "jpeg"
    if head[:6] in (b"GIF87a", b"GIF89a"):
        return "gif"
    if head.startswith(b"RIFF") and head[8:12] == b"WEBP":
        return "webp"
    if head.startswith(b"RIFF") and head[8:12] == b"WAVE":
        return "wav"
    if head.startswith(b"RIFF") and head[8:12] == b"AVI ":
        return "avi"
    if head[4:8] == b"ftyp":
        brand = head[8:12]
        if brand in (b"heic", b"heix", b"mif1", b"msf1", b"hevc"):
            return "heic"
        if brand.startswith(b"M4A"):
            return "m4a"
        if brand == b"qt  ":
            return "mov"
        return "mp4"
    if head.startswith(b"ID3") or (len(head) > 1 and head[0] == 0xFF and head[1] & 0xE0 == 0xE0):
        return "mp3"
    if head.startswith(b"OggS"):
        return "ogg"
    if head.startswith(b"fLaC"):
        return "flac"
    if head.startswith(b"\x1aE\xdf\xa3"):
        return "matroska"
    if head.startswith(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"):
        return "ole2_legacy_office"
    if head.startswith(b"{\\rtf"):
        return "rtf"
    if head.startswith((b"\xff\xfe", b"\xfe\xff")):
        return "utf16_text"
    if head.startswith(b"II*\x00") or head.startswith(b"MM\x00*"):
        return "tiff"
    if head.startswith(b"BM"):
        return "bmp"
    return None


def detect_format(path) -> FormatInfo:
    p = Path(path)
    ext = p.suffix.lower()
    with open(p, "rb") as fh:
        head = fh.read(64)
    kind = _magic(head)
    if kind == "zip":
        try:
            with zipfile.ZipFile(p) as z:
                names = set(z.namelist())
        except zipfile.BadZipFile:
            return FormatInfo("zip", False, ["ZIP_UNREADABLE"])
        if "word/document.xml" in names:
            kind = "docx"
        elif "xl/workbook.xml" in names:
            kind = "xlsx"
        elif "ppt/presentation.xml" in names:
            return FormatInfo("pptx", False, ["FORMAT_NOT_SUPPORTED"])
        else:
            return FormatInfo("zip", False, ["FORMAT_NOT_SUPPORTED"])
    if kind is None:
        if p.stat().st_size > MAX_TEXT_BYTES:
            return FormatInfo("unknown_large", False, ["FILE_TOO_LARGE_FOR_TEXT"])
        data = p.read_bytes()
        if b"\x00" in data[:8192]:
            return FormatInfo("unknown_binary", False, ["FORMAT_UNKNOWN"])
        try:
            decode_utf8(data)
        except UnicodeDecodeError:
            return FormatInfo("text_unknown_encoding", False, ["TEXT_ENCODING_NOT_UTF8"])
        kind = {".txt": "txt", ".md": "md", ".markdown": "md", ".csv": "csv"}.get(ext)
        if kind is None:
            return FormatInfo("text_other", False, ["EXTENSION_NOT_SUPPORTED"])
    if kind not in READABLE_FORMATS:
        return FormatInfo(kind, False, ["FORMAT_NOT_SUPPORTED"])
    if ext not in EXTENSIONS[kind]:
        return FormatInfo(kind, False, ["FORMAT_EXTENSION_MISMATCH"])
    return _check_readable(p, kind)


def _check_readable(p: Path, kind: str) -> FormatInfo:
    try:
        if kind in ("txt", "md"):
            read_units(p, kind)
        elif kind in TABLE_FORMATS:
            read_tables(p, kind)
        elif kind == "docx":
            read_units(p, kind)
        elif kind == "pdf":
            return _check_pdf(p)
    except Exception:  # noqa: BLE001 - any parser failure means "do not claim read"
        return FormatInfo(kind, False, [f"{kind.upper()}_PARSE_FAILED"])
    return FormatInfo(kind, True)


def _check_pdf(p: Path) -> FormatInfo:
    import pymupdf
    doc = pymupdf.open(str(p))
    try:
        if doc.needs_pass:
            return FormatInfo("pdf", False, ["PDF_ENCRYPTED"])
        empty, total = [], 0
        for i, page in enumerate(doc, 1):
            n = len(page.get_text("text").strip())
            total += n
            if n == 0:
                empty.append(i)
    finally:
        doc.close()
    if total == 0:
        return FormatInfo("pdf", False, ["PDF_NO_TEXT_LAYER"])
    return FormatInfo("pdf", True, notes=[f"PDF_PAGE_NO_TEXT_LAYER:page:{i}" for i in empty])


# ------------------------------------------------------------------ readers
def read_units(path, fmt: str) -> list[Unit]:
    p = Path(path)
    if fmt in ("txt", "md"):
        text = decode_utf8(p.read_bytes())
        return [Unit("line", (i,), line.rstrip("\r")) for i, line in enumerate(text.split("\n"), 1)]
    if fmt == "docx":
        with zipfile.ZipFile(p) as z:
            root = ET.fromstring(z.read("word/document.xml"))
        body = root.find(f"{W}body")
        return [Unit("para", (i,), _para_text(para))
                for i, para in enumerate(body.iter(f"{W}p") if body is not None else [], 1)]
    if fmt == "pdf":
        import pymupdf
        doc = pymupdf.open(str(p))
        units = []
        try:
            for pn, page in enumerate(doc, 1):
                blocks = [b for b in page.get_text("dict")["blocks"] if b.get("type") == 0]
                for bn, block in enumerate(blocks, 1):
                    for ln, line in enumerate(block.get("lines", []), 1):
                        units.append(Unit("pdf", (pn, bn, ln), "".join(s.get("text", "") for s in line.get("spans", []))))
        finally:
            doc.close()
        return units
    raise ValueError(f"no unit reader for {fmt}")


def _para_text(para) -> str:
    """Visible run text of one w:p (w:t, tabs, breaks). Deleted text, field codes
    and nested paragraphs (text boxes; listed as their own units) are skipped."""
    parts = []

    def walk(el):
        for ch in el:
            if ch.tag == f"{W}p":
                continue
            if ch.tag == f"{W}t":
                parts.append(ch.text or "")
            elif ch.tag == f"{W}tab":
                parts.append("\t")
            elif ch.tag in (f"{W}br", f"{W}cr"):
                parts.append("\n")
            walk(ch)
    walk(para)
    return "".join(parts)


def read_tables(path, fmt: str) -> list[tuple[int, str, list[list[str]]]]:
    if fmt == "csv":
        return [(1, "csv", parse_csv_text(decode_utf8(Path(path).read_bytes())))]
    if fmt == "xlsx":
        return read_xlsx_sheets(path)
    raise ValueError(f"no table reader for {fmt}")


# ------------------------------------------------------------------ locators
def units_text(units: list[Unit], i: int, j: int) -> str:
    return "\n".join(u.text for u in units[i:j + 1])


def range_locator(source_id: str, first: Unit, last: Unit) -> str:
    if first.kind in ("line", "para"):
        a, b = first.pos[0], last.pos[0]
        return f"{source_id}/{first.kind}:{a}" + (f"-{b}" if b != a else "")
    if first.pos == last.pos:
        return f"{source_id}/{first.label}"
    return f"{source_id}/{first.label}..{last.label}"


def table_locator(source_id: str, sheet: int, row: int, col: int) -> str:
    return f"{source_id}/sheet:{sheet}/row:{row}/col:{col}"


_RANGE = re.compile(r"^(line|para):(\d+)(?:-(\d+))?$")
_PDF = re.compile(r"^page:(\d+)/block:(\d+)/line:(\d+)$")
_TABLE = re.compile(r"^sheet:(\d+)/row:(\d+)/col:(\d+)$")


def parse_locator(locator: str):
    """-> (source_id, kind, start, end) ; kind in line|para|pdf|table ; None if malformed."""
    if not isinstance(locator, str) or "/" not in locator:
        return None
    sid, rest = locator.split("/", 1)
    m = _RANGE.match(rest)
    if m:
        a = int(m.group(2))
        b = int(m.group(3) or a)
        return (sid, m.group(1), (a,), (b,)) if b >= a else None
    m = _TABLE.match(rest)
    if m:
        t = tuple(int(x) for x in m.groups())
        return sid, "table", t, t
    parts = rest.split("..")
    if len(parts) in (1, 2):
        ms = [_PDF.match(x) for x in parts]
        if all(ms):
            a = tuple(int(x) for x in ms[0].groups())
            b = tuple(int(x) for x in ms[-1].groups())
            return (sid, "pdf", a, b) if b >= a else None
    return None


def reextract(path, fmt: str, locator: str, extraction: dict | None = None):
    """Raw segment text at `locator`, read again from the file; None if the
    locator cannot be resolved. Uses the same readers as extraction."""
    parsed = parse_locator(locator)
    if parsed is None:
        return None
    _, kind, start, end = parsed
    try:
        if kind == "table":
            sheet, row, col = start
            header_row = int((extraction or {}).get("header_row", 1))
            sheets = {i: rows for i, _, rows in read_tables(path, fmt)}
            rows = sheets.get(sheet)
            if rows is None or row > len(rows) or header_row > len(rows):
                return None
            hdr, data = rows[header_row - 1], rows[row - 1]
            if col > len(hdr) or col > len(data):
                return None
            return hdr[col - 1] + "\x1f" + data[col - 1]
        units = read_units(path, fmt)
    except Exception:  # noqa: BLE001
        return None
    index = {u.pos: n for n, u in enumerate(units)}
    expected = {"line": "line", "para": "para", "pdf": "pdf"}[kind]
    if not units or units[0].kind != expected or start not in index or end not in index:
        return None
    return units_text(units, index[start], index[end])
