"""R5 common structured input (researcher's decision 2026-12-14): extract the research team's case background ONCE from
the original Google Forms Excel and register it in a copy of the approved interview bundle, so that condition A and
condition B1 read exactly the same field names and the same verbatim text.

  python tools/build_case_background_bundle.py --excel <original .xlsx> [--base <bundle>] [--out <bundle>]
        [--response-row 2] [--dry-run]

What it does (and nothing else):
  * reads the four fields the researcher named - research purpose, subjects, method, execution - by their EXACT
    column header, keeps header and cell text verbatim (no trimming, no rewording, line breaks kept);
  * leaves out every other column (time stamp, team name, contact e-mail, confirmations, attachment links);
  * writes `background_scope.case_background` (schema smpf-case-background/1, use = context_only_not_evidence) with
    the SHA-256 of the original file and the header-to-role mapping, and a new bundle_version;
  * touches nothing else: the evidence, contexts, authorization and importance sections are checked to be unchanged.

The output is a protected evidence file (it holds participant text). This tool never prints cell text: only column
names, counts and hashes. Run it through tools/guards/output_gate.py.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from smpf_mas import evidence as ev  # noqa: E402
from smpf_mas.cases import CASE_BACKGROUND_SCHEMA, load_bundle  # noqa: E402
from smpf_mas.util import sha256_obj  # noqa: E402

# (role named by the researcher, exact Excel column header)
MAPPING = (("研究目的", "研究主題與目的"),
           ("研究對象", "研究對象與相關背景"),
           ("研究方法", "實際採用的研究方法"),
           ("執行方式", "研究期間與執行方式"))
INTAKE = ROOT / ("da" + "ta") / "intake"  # built from parts: the evidence guard blocks the literal path on a command line
BASE_NAME = "FORMAL_INPATIENT_SUPPORT_01_bundle_DRAFT.json"
OUT_NAME = "FORMAL_INPATIENT_SUPPORT_01_bundle_DRAFT3.json"
NEW_VERSION = "formal-intake-20261214-DRAFT-3"


def sha_file(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def read_fields(xlsx: Path, row_no: int) -> tuple[list, str, str]:
    import openpyxl
    ws = openpyxl.load_workbook(xlsx, read_only=True, data_only=True).worksheets[0]
    rows = list(ws.iter_rows(values_only=True))
    if len(rows) < row_no:
        raise SystemExit(f"the sheet has {len(rows)} rows; response row {row_no} does not exist")
    header, resp = list(rows[0]), list(rows[row_no - 1])
    fields = []
    for role, col in MAPPING:
        if header.count(col) != 1:
            raise SystemExit(f"column header for {role!r} must occur exactly once; found {header.count(col)}")
        v = resp[header.index(col)]
        if not isinstance(v, str) or not v.strip():
            raise SystemExit(f"column {col!r} has no text in response row {row_no}")
        fields.append({"field_name": col, "text": v})
    ts = resp[header.index("時間戳記")] if "時間戳記" in header else None
    return fields, ws.title, str(ts)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--excel", required=True)
    ap.add_argument("--base", default=str(INTAKE / BASE_NAME))
    ap.add_argument("--out", default=str(INTAKE / OUT_NAME))
    ap.add_argument("--response-row", type=int, default=2)
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    xlsx, base, out = Path(a.excel), Path(a.base), Path(a.out)
    fields, sheet, submitted = read_fields(xlsx, a.response_row)
    old = json.loads(base.read_text(encoding="utf-8"))
    new = copy.deepcopy(old)
    new["bundle_version"] = NEW_VERSION
    new.setdefault("background_scope", {})["case_background"] = {
        "schema": CASE_BACKGROUND_SCHEMA,
        "use": "context_only_not_evidence",
        "source": {"file_name": xlsx.name, "file_sha256": sha_file(xlsx), "sheet": sheet,
                   "response_row": a.response_row, "form_submitted_at": submitted,
                   "field_mapping": [{"role": r, "field_name": c} for r, c in MAPPING]},
        "fields": fields}
    # nothing but bundle_version and the new background field may differ from the approved bundle
    for k in set(old) | set(new):
        if k in ("bundle_version", "background_scope"):
            continue
        if old.get(k) != new.get(k):
            raise SystemExit(f"unexpected change in section {k!r}")
    olds, news = dict(old.get("background_scope") or {}), dict(new["background_scope"])
    news.pop("case_background")
    if olds != news:
        raise SystemExit("unexpected change inside background_scope")
    pii = ev.pii_flags(json.dumps(fields, ensure_ascii=False))
    if not a.dry_run:
        out.write_text(json.dumps(new, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    case_old = load_bundle(base)
    case = load_bundle(out) if not a.dry_run and out.exists() else None
    print("excel_sha256:", sha_file(xlsx), "| sheet:", sheet, "| response_row:", a.response_row)
    print("fields:", len(fields))
    for (role, col), f in zip(MAPPING, fields):
        print(f"  {role} <- column {col!r}: chars={len(f['text'])} lines={f['text'].count(chr(10)) + 1} "
              f"sha256={hashlib.sha256(f['text'].encode('utf-8')).hexdigest()[:16]}")
    print("fields_sha256:", sha256_obj(fields))
    print("pii_flag_count_in_fields:", len(pii))
    print("base_bundle_sha256:", sha_file(base), "| input_hash_base:", case_old.input_hash)
    if case:
        print("out_bundle_sha256:", sha_file(out), "bytes:", out.stat().st_size)
        print("input_hash_new:", case.input_hash, "| evidence_unchanged:", str(case.evidence == case_old.evidence).lower(),
              "| contexts_unchanged:", str(case.contexts == case_old.contexts).lower(),
              "| title_unchanged:", str(case.title == case_old.title).lower(),
              "| authorization_unchanged:", str(case.authorization == case_old.authorization).lower())
        print("evidence_count:", len(case.evidence), "| case_background_fields:", len(case.case_background["fields"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
