"""Excel (.xlsx) -> the CSV files that tools/r3_gform_csv_to_aggregate.py reads. Read-only, offline, no scores computed.

The researcher collects each group's five participants' ratings from Google Forms into ONE Excel file per group
(single LLM / multi-agent system). This adapter only re-writes what is in that workbook as the CSVs the converter
expects; every check (missing, duplicate, one-group, question mapping, score range) stays in the converter.

    python tools/r3_xlsx_to_csv.py FILE.xlsx [FILE2.xlsx ...] --out-dir DIR [--a-label X|Y]
                                   [--responses-sheet NAME] [--order-sheet NAME]

Workbook layout (what the researcher hands over):
  * responses sheet - header in row 1 (Google Forms' own sheet works as downloaded): a timestamp column, a column whose
    title contains 評分者代碼 (a title with 代號 and no 代碼 is renamed 評分者代碼 and the rename is reported; values are
    never touched; codes must look like P01), and one column per question whose title carries the join key built by the converter's
    `questions` command, e.g. [UR01#88d18557@14C4C28A]. One row per submission. Do NOT average anything.
  * order sheet (optional, needed for a FORMAL import) - header 評分者代碼 | 先做, one row per rater; 先做 is X or Y, or
    A / B / B1, or 單一 LLM / 多代理系統 (A -> --a-label, B1 -> the other label; default X = A).
  Row numbers in the CSV equal the Excel row numbers (header = row 1), so `--exclude-row A:7` means Excel row 7.

Outputs in DIR, per input file: <stem>_responses.csv (UTF-8 with BOM), <stem>_xlsx_report.json; once: order.csv when any
file has an order sheet (two files with different order sheets are refused).
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import sys
from datetime import date, datetime, time
from pathlib import Path

TOKEN = re.compile(r"\[[A-Za-z][A-Za-z0-9_-]*(?:\.(?:comprehensibility|manageability|meaningfulness))?"
                   r"#[0-9a-f]{8}@[0-9A-F]{8}\]")
ORDER_FIRST = ("先做", "先填", "先評")
RATER_HEAD = "評分者代碼"
ALT_RATER_HEAD = "代號"      # what a form often calls it; renamed (and reported) when no column says 代碼
RATER_CODE = re.compile(r"^P\d{2,3}$")


class Problem(Exception):
    pass


def sha256_file(p: Path) -> str:
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def cell_text(v) -> str:
    """What the converter would see in a CSV exported from the same cell."""
    if v is None:
        return ""
    if isinstance(v, bool):
        return "TRUE" if v else "FALSE"
    if isinstance(v, int):
        return str(v)
    if isinstance(v, float):
        return str(int(v)) if v.is_integer() else repr(v)
    if isinstance(v, datetime):
        return v.strftime("%Y/%m/%d %H:%M:%S")
    if isinstance(v, date):
        return v.strftime("%Y/%m/%d")
    if isinstance(v, time):
        return v.strftime("%H:%M:%S")
    return str(v)


def load(path: Path):
    try:
        from openpyxl import load_workbook
    except ImportError as exc:  # pragma: no cover
        raise Problem("openpyxl is required (the engine's xlsx export already depends on it)") from exc
    try:
        vals = load_workbook(path, data_only=True, read_only=False)
        forms = load_workbook(path, data_only=False, read_only=False)
    except Exception as exc:  # noqa: BLE001 - a broken or encrypted workbook is a plain refusal
        raise Problem(f"{path.name}: cannot open as .xlsx ({type(exc).__name__}: {str(exc)[:120]})") from exc
    return vals, forms


def grid(ws_vals, ws_forms, sheet: str, problems: list) -> list:
    """All rows as lists of text, trailing empty rows / columns trimmed. A formula without a cached value (a workbook
    never calculated by Excel / Sheets) is refused instead of read as an empty answer."""
    rows = []
    for r_v, r_f in zip(ws_vals.iter_rows(), ws_forms.iter_rows()):
        row = []
        for c_v, c_f in zip(r_v, r_f):
            if c_f.data_type == "f" and c_v.value is None:
                problems.append(f"{sheet}!{c_v.coordinate}: a formula with no calculated value; open and save the "
                                "workbook in Excel / Sheets so the values are stored, or paste values")
            row.append(cell_text(c_v.value))
        rows.append(row)
    while rows and not any(x.strip() for x in rows[-1]):
        rows.pop()
    width = max((max((i for i, x in enumerate(r) if x.strip()), default=-1) + 1 for r in rows), default=0)
    return [r[:width] + [""] * (width - len(r[:width])) for r in rows]


def pick_responses(sheets: dict, wanted: str | None) -> str:
    if wanted:
        if wanted not in sheets:
            raise Problem(f"responses sheet {wanted!r} not found; sheets: {list(sheets)}")
        return wanted
    cand = [n for n, g in sheets.items() if any(TOKEN.search(h) for h in (g[0] if g else []))]
    if len(cand) == 1:
        return cand[0]
    if not cand:
        # a header that is not in row 1 is the commonest slip: name it
        for n, g in sheets.items():
            for i, row in enumerate(g[:10], 1):
                if any(TOKEN.search(h) for h in row):
                    raise Problem(f"sheet {n!r}: the question header is in row {i}; move it to row 1 so Excel row "
                                  "numbers match the converter's row numbers")
        raise Problem(f"no sheet has question titles with a join key like [UR01#88d18557@14C4C28A] in row 1; "
                      f"sheets: {list(sheets)} (name it with --responses-sheet)")
    raise Problem(f"several sheets have question titles in row 1: {cand}; name the right one with --responses-sheet")


def pick_order(sheets: dict, wanted: str | None, skip: str):
    if wanted:
        if wanted not in sheets:
            raise Problem(f"order sheet {wanted!r} not found; sheets: {list(sheets)}")
        return wanted
    cand = [n for n, g in sheets.items() if n != skip and g and RATER_HEAD in [h.strip() for h in g[0]]
            and any(h.strip() in ORDER_FIRST for h in g[0])]
    if len(cand) > 1:
        raise Problem(f"several sheets look like an order sheet: {cand}; name it with --order-sheet")
    return cand[0] if cand else None


def norm_first(raw: str, a_label: str) -> str | None:
    other = "Y" if a_label == "X" else "X"
    s = re.sub(r"\s+", "", raw).upper()
    if s in ("X", "Y"):
        return s
    if s in ("A", "單一LLM", "單一"):
        return a_label
    if s in ("B", "B1", "多代理系統", "多代理", "MAS"):
        return other
    return None


def order_rows(g: list, a_label: str, problems: list) -> dict:
    head = [h.strip() for h in g[0]]
    ci = head.index(RATER_HEAD)
    fi = next(i for i, h in enumerate(head) if h in ORDER_FIRST)
    out = {}
    for n, row in enumerate(g[1:], 2):
        row = row + [""] * (max(ci, fi) + 1 - len(row))
        code, first = row[ci].strip().upper(), row[fi]
        if not code and not first.strip():
            continue
        v = norm_first(first, a_label)
        if not RATER_CODE.match(code):
            problems.append(f"order sheet row {n}: rater code {row[ci]!r} is not like P01")
        elif v is None:
            problems.append(f"order sheet row {n}: 先做 {first!r} is not X / Y / A / B1 / 單一 LLM / 多代理系統")
        elif code in out:
            problems.append(f"order sheet row {n}: {code} appears twice")
        else:
            out[code] = v
    return out


def normalise_rater_header(rows: list) -> dict | None:
    """If no header says 代碼 but exactly one says 代號, rename it to 評分者代碼 (the converter finds the rater column by
    that word) and return what was renamed; the cell values are never touched. Several candidates -> refuse."""
    head = rows[0]
    if any("代碼" in h for h in head):
        return None
    cand = [i for i, h in enumerate(head) if ALT_RATER_HEAD in h]
    if not cand:
        return None
    if len(cand) > 1:
        raise Problem("several columns look like the rater code column "
                      f"({[head[i] for i in cand]}); keep one and title it 評分者代碼")
    renamed = {"column": cand[0] + 1, "from": head[cand[0]], "to": RATER_HEAD}
    head[cand[0]] = RATER_HEAD
    return renamed


def write_csv(path: Path, rows: list) -> None:
    with path.open("w", encoding="utf-8-sig", newline="") as fh:
        csv.writer(fh).writerows(rows)


def convert_one(path: Path, out_dir: Path, a_label: str, responses: str | None, order: str | None) -> dict:
    vals, forms = load(path)
    problems: list = []
    sheets = {ws.title: grid(ws, forms[ws.title], ws.title, problems) for ws in vals.worksheets}
    if problems:
        raise Problem("; ".join(problems[:5]))
    rs = pick_responses(sheets, responses)
    rows = sheets[rs]
    renamed = normalise_rater_header(rows)
    stem = re.sub(r"[^\w.\-]+", "_", path.stem)
    csv_path = out_dir / f"{stem}_responses.csv"
    write_csv(csv_path, rows)
    rep = {"xlsx": str(path), "xlsx_sha256": sha256_file(path), "sheets": {n: [len(g), len(g[0]) if g else 0]
                                                                                   for n, g in sheets.items()},
           "responses_sheet": rs, "responses_csv": str(csv_path), "responses_csv_sha256": sha256_file(csv_path),
           "data_rows": max(0, len(rows) - 1), "rater_header_renamed": renamed, "order_sheet": None,
           "order": None}
    osn = pick_order(sheets, order, rs)
    if osn:
        op: list = []
        o = order_rows(sheets[osn], a_label, op)
        if op:
            raise Problem("; ".join(op[:6]))
        rep["order_sheet"], rep["order"] = osn, o
    (out_dir / f"{stem}_xlsx_report.json").write_text(json.dumps(rep, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return rep


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("files", nargs="+")
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--a-label", choices=("X", "Y"), default="X", help="label that means condition A in the order sheet "
                    "(default X); pass the same value to the converter's --a-label")
    ap.add_argument("--responses-sheet")
    ap.add_argument("--order-sheet")
    a = ap.parse_args(argv)
    out_dir = Path(a.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    try:
        reps = [convert_one(Path(f), out_dir, a.a_label, a.responses_sheet, a.order_sheet) for f in a.files]
        orders = [r["order"] for r in reps if r["order"] is not None]
        if any(o != orders[0] for o in orders[1:]):
            diff = sorted({c for o in orders for c in o if len({x.get(c) for x in orders}) > 1})
            raise Problem(f"the order sheets of the files differ (raters {diff}); both groups must carry the same "
                          "researcher-assigned order")
        if orders:
            with (out_dir / "order.csv").open("w", encoding="utf-8-sig", newline="") as fh:
                w = csv.writer(fh)
                w.writerow(["評分者代碼", "先做"])
                w.writerows(sorted(orders[0].items()))
    except Problem as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    print(json.dumps({"files": [{"xlsx": Path(r["xlsx"]).name, "responses_sheet": r["responses_sheet"],
                                 "data_rows": r["data_rows"], "order_sheet": r["order_sheet"]} for r in reps],
                      "order_csv": str(out_dir / "order.csv") if orders else None, "a_label": a.a_label},
                     ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
