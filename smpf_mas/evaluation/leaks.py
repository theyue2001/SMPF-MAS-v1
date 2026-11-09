"""Leak scanner for expert blind-review packages (08/02).

Fails closed: any string that could reveal the generating condition is a
finding, even if it might be harmless in context. Checked units: file and
directory names, XLSX sheet names, cell values, cell comments, defined names,
document properties (text fields; created / modified must be the neutral
constant), JSON keys and string values, plus a raw scan of every file's bytes
for run-specific literals (run IDs, run paths, request IDs, config IDs).
"""
from __future__ import annotations

import re
import zipfile
from datetime import datetime
from pathlib import Path

from .. import CONDITIONS
from ..agents.roles import ROLES, SINGLE_LLM
from ..memory import ACL

NEUTRAL_TIME = datetime(2000, 1, 1, 0, 0, 0)

_AGENT_IDS = sorted(set(ACL) - {"human"})
_ROLE_NAMES = sorted({r.name_zh for r in ROLES.values()} | {SINGLE_LLM.name_zh})

LEAK_PATTERNS: list[tuple[str, re.Pattern]] = [(name, re.compile(rx)) for name, rx in [
    ("run_id", r"\bRUN-\d{8}T\d{6}-[0-9a-f]{6}\b"),
    ("request_id", r"\bREQ-[A-Za-z0-9]"),
    ("condition_id", r"(?<![A-Za-z0-9])B[12](?![A-Za-z0-9])"),
    ("condition_word", r"(?i)\bconditions?\b|條件\s*[AB]|[AB]\s*條件|實驗條件"),
    ("baseline", r"(?i)\bbaseline\b|基準"),
    ("single_llm", r"(?i)single[\s_-]*llm|單一\s*LLM"),
    ("multi_agent", r"(?i)\bfull[\s_-]*mas\b|\bMAS\b|多代理|multi[\s_-]*agent"),
    ("ablation", r"(?i)ablat|消融|supplementary|補充性|跨階段"),
    ("agent", r"(?i)\b(?:sub)?agents?\b|子代理|smpf-[a-z]"),
    ("agent_id", "|".join(map(re.escape, _AGENT_IDS))),
    ("role_name", "|".join(map(re.escape, _ROLE_NAMES))),
    ("condition_name", "|".join(map(re.escape, CONDITIONS.values()))),
    ("gate", r"(?i)(?<![A-Za-z0-9])G[1-4](?![A-Za-z0-9])|\bgates?\b|閘門"),
    ("qc", r"(?i)(?<![A-Za-z0-9])QC(?![A-Za-z0-9])|quality[\s_-]*check|品質檢核"),
    ("human_review", r"(?i)human[\s_-]*(?:decision|review|input)|人工(?:介入|決策|覆核|審查|升級)|\breviewers?\b|"
                     r"審核人|synthetic[\s_-]*test|\bwaive|豁免|escalat"),
    ("status_word", r"(?i)\b(?:approved|needs_review|abstain(?:ed)?|proposed|superseded)\b"),
    ("engine", r"(?i)smpf_mas|\bengine\b|deterministic|execution[\s_-]*log|執行紀錄|memory\.sqlite|run\.json|"
               r"baseline_state|input_hash|prompt[\s_-]*version|model[\s_-]*version|file-backend|synthetic_fixture|"
               r"claude|anthropic|\brun[\s_-]?ids?\b"),
    ("hash", r"(?<![0-9a-fA-F])[0-9a-f]{32,64}(?![0-9a-fA-F])"),
    ("timestamp", r"\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}"),
    ("path", r"[A-Za-z]:[\\/]|(?:^|[\\/])runs[\\/]|agent_tasks"),
]]
_RAW_PATTERNS = [p for p in LEAK_PATTERNS if p[0] in ("run_id", "request_id")]

XLSX_TEXT_PROPS = ("creator", "title", "subject", "description", "keywords", "category", "lastModifiedBy",
                   "identifier", "language", "revision", "version", "contentStatus")


def scan_text(text, where: dict, literals=()) -> list[dict]:
    if text is None:
        return []
    s = str(text)
    out = []
    for name, rx in LEAK_PATTERNS:
        m = rx.search(s)
        if m:
            out.append(dict(where, pattern=name, match=m.group(0)))
    for lit in literals:
        if lit and lit in s:
            out.append(dict(where, pattern="literal", match=lit))
    return out


def _scan_json(obj, where: dict, literals, path="$") -> list[dict]:
    out = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            out += scan_text(k, dict(where, location=f"{path} key"), literals)
            out += _scan_json(v, where, literals, f"{path}.{k}")
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            out += _scan_json(v, where, literals, f"{path}[{i}]")
    elif isinstance(obj, str):
        out += scan_text(obj, dict(where, location=path), literals)
    return out


def _scan_xlsx(path: Path, rel: str, literals) -> list[dict]:
    from openpyxl import load_workbook
    out = []
    wb = load_workbook(path)
    try:
        props = wb.properties
        for f in XLSX_TEXT_PROPS:
            out += scan_text(getattr(props, f, None), {"file": rel, "location": f"docProps.{f}"}, literals)
        for f in ("created", "modified"):
            v = getattr(props, f, None)
            if v is not None and v.replace(tzinfo=None) != NEUTRAL_TIME:
                out.append({"file": rel, "location": f"docProps.{f}", "pattern": "timestamp", "match": str(v)})
        for p in getattr(wb, "custom_doc_props", None) or []:
            out += scan_text(f"{p.name}={getattr(p, 'value', '')}", {"file": rel, "location": "customDocProps"},
                             literals)
        for name in list(getattr(wb, "defined_names", {}) or {}):
            out += scan_text(name, {"file": rel, "location": "definedNames"}, literals)
        for ws in wb.worksheets:
            out += scan_text(ws.title, {"file": rel, "location": "sheet name"}, literals)
            for row in ws.iter_rows():
                for c in row:
                    if c.value is not None:
                        out += scan_text(c.value, {"file": rel, "location": f"{ws.title}!{c.coordinate}"}, literals)
                    if c.comment is not None:
                        out += scan_text(c.comment.text, {"file": rel, "location": f"{ws.title}!{c.coordinate} comment"},
                                         literals)
    finally:
        wb.close()
    return out


def _raw_scan(path: Path, rel: str, literals) -> list[dict]:
    """Byte-level search for run-specific literals inside every file (and every
    member of a zip container), independent of how the file is parsed."""
    blobs = []
    if zipfile.is_zipfile(path):
        with zipfile.ZipFile(path) as z:
            blobs = [(f"{rel}::{n}", z.read(n)) for n in z.namelist()]
    else:
        blobs = [(rel, path.read_bytes())]
    out = []
    for where, data in blobs:
        text = data.decode("utf-8", errors="ignore")
        for lit in literals:
            if lit and lit in text:
                out.append({"file": where, "location": "raw bytes", "pattern": "literal", "match": lit})
        for name, rx in _RAW_PATTERNS:
            m = rx.search(text)
            if m:
                out.append({"file": where, "location": "raw bytes", "pattern": name, "match": m.group(0)})
    return out


def scan_package(root, literals=()) -> list[dict]:
    """Scan every file below root; returns findings (empty list = clean)."""
    root = Path(root)
    lits = sorted({x for x in literals if isinstance(x, str) and len(x) >= 6})
    out = []
    for p in sorted(root.rglob("*")):
        rel = p.relative_to(root).as_posix()
        out += scan_text(p.name, {"file": rel, "location": "file name"}, lits)
        if p.is_dir():
            continue
        out += _raw_scan(p, rel, lits)
        if p.suffix.lower() == ".xlsx":
            out += _scan_xlsx(p, rel, lits)
        elif p.suffix.lower() == ".json":
            import json
            try:
                obj = json.loads(p.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, UnicodeDecodeError) as exc:
                out.append({"file": rel, "location": "file", "pattern": "unreadable_json", "match": str(exc)[:80]})
                continue
            out += _scan_json(obj, {"file": rel}, lits)
        else:
            out.append({"file": rel, "location": "file", "pattern": "unexpected_file_type", "match": p.suffix})
    return out


def run_literals(*readers) -> list[str]:
    """Run-specific strings that must never appear in a blind package."""
    lits = set()
    for r in readers:
        info = r.info
        lits |= {info.get("run_id"), str(r.run_dir), r.run_dir.as_posix(), info.get("case_source"),
                 info.get("input_hash"), (info.get("config") or {}).get("config_id"),
                 (info.get("backend") or {}).get("dir"), (info.get("backend") or {}).get("tasks_dir"),
                 info.get("scoring_sha256")}
        for e in r.log():
            d = e.get("details") or {}
            lits |= {d.get("request_id"), d.get("reviewer_id"), d.get("decision_id")}
        for k in ("soc", "integration"):
            w = r.get(f"human/weights/{k}") or {}
            lits |= {w.get("decision_id"), w.get("approved_by")}
        dec = r.get("human/method_decision") or {}
        lits |= {dec.get("decision_id"), dec.get("approved_by")}
    return sorted(x for x in lits if isinstance(x, str) and len(x) >= 6)
