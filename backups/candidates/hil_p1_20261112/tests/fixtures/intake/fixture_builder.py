"""SYNTHETIC fixture helpers for tests/test_intake_*.py (fictional data only).

Binary fixtures (docx, pdf, xlsx, odd encodings) are generated into temporary
directories at test time; identity maps are always written to a temporary
directory outside the project, never into the repository.
"""
from __future__ import annotations

import csv
import io
import json
import shutil
import struct
import tempfile
import zipfile
import zlib
from pathlib import Path

FIXTURES = Path(__file__).resolve().parent
FORM_CSV = FIXTURES / "form_export_synthetic.csv"
ATTACH_MANIFEST = FIXTURES / "attachment_manifest_synthetic.json"
CONSENT_CSV = FIXTURES / "consent_register_synthetic.csv"
MAPPING = FIXTURES.parent.parent.parent / "configs" / "intake" / "google_form_mapping.SYNTHETIC_EXAMPLE.json"
TEMPLATE = FIXTURES.parent.parent.parent / "configs" / "intake" / "google_form_mapping.TEMPLATE.json"

# fake identifiers used in the synthetic material (must never appear in outputs)
IDENTITY_TERMS = ["王小明", "小明", "B11234567", "陳小美"]
FAKE_PII = ["0912-345-678", "test@example.com", "A123456789", "98765432100", "B10999888",
            "drive.google.com", "SYNFAKE"]


def identity_map(dirpath: Path) -> Path:
    p = Path(dirpath) / "identity_map.json"
    p.write_text(json.dumps({"map_type": "smpf_identity_map", "entries": [
        {"participant_id": "P01", "names": ["王小明"], "aliases": ["小明"], "student_ids": ["B11234567"]},
        {"participant_id": "P02", "names": ["陳小美"]}]}, ensure_ascii=False), encoding="utf-8")
    return p


def workspace() -> Path:
    """Temp copy of the committed fixtures (so tests may modify files)."""
    tmp = Path(tempfile.mkdtemp(prefix="smpf_intake_"))
    shutil.copytree(FIXTURES, tmp / "fx", ignore=shutil.ignore_patterns("*.py", "__pycache__"))
    (tmp / "secure").mkdir()
    return tmp


def read_manifest(path: Path) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def write_manifest(path: Path, obj: dict) -> Path:
    Path(path).write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")
    return Path(path)


def csv_rows(path: Path) -> list:
    return list(csv.reader(io.StringIO(Path(path).read_bytes().decode("utf-8-sig"), newline="")))


def bom_copy(src: Path, dst: Path) -> Path:
    dst.write_bytes(b"\xef\xbb\xbf" + Path(src).read_bytes())
    return dst


def xlsx_copy(src_csv: Path, dst: Path, sheet_title="表單回應 1") -> Path:
    from openpyxl import Workbook
    wb = Workbook()
    ws = wb.active
    ws.title = sheet_title
    for r in csv_rows(src_csv):
        ws.append(r)
    wb.save(dst)
    return dst


def docx(path: Path, paragraphs: list) -> Path:
    w = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
    body = "".join(f'<w:p><w:r><w:t xml:space="preserve">{_esc(p)}</w:t></w:r></w:p>' for p in paragraphs)
    doc = f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:document xmlns:w="{w}"><w:body>{body}</w:body></w:document>'
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("[Content_Types].xml", '<?xml version="1.0" encoding="UTF-8"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="xml" ContentType="application/xml"/><Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>')
        z.writestr("word/document.xml", doc)
    return path


def _esc(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def png_bytes() -> bytes:
    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xffffffff)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(b"\x00\xff\x00\x00")) + chunk(b"IEND", b""))


def text_pdf(path: Path, pages: list) -> Path:
    """pages: list of list[str] lines (ASCII; built-in font)."""
    import pymupdf
    doc = pymupdf.open()
    for lines in pages:
        page = doc.new_page()
        y = 72
        for ln in lines:
            if ln:
                page.insert_text((72, y), ln, fontsize=11)
            y += 40
    doc.save(str(path))
    doc.close()
    return path


def scanned_pdf(path: Path) -> Path:
    import pymupdf
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_image(pymupdf.Rect(72, 72, 172, 172), stream=png_bytes())
    doc.save(str(path))
    doc.close()
    return path


def add_attachment(manifest_path: Path, entry: dict) -> None:
    m = read_manifest(manifest_path)
    m["attachments"].append(entry)
    write_manifest(manifest_path, m)
