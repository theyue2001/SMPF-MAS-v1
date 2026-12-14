"""Google Forms CSV -> R3-ext-0.4-draft aggregate file (X02A at Step 5, X04A at Step 10). One program for both rounds.

Local, offline, stdlib + the engine's own helpers (rating_input / consensus / schema). It collects nothing and
generates, recommends or fills no rating. Missing / duplicate / one-condition raters, wrong question mapping and
out-of-scale values are reported, never repaired silently. The researcher approves; importing the emitted file
(`consensus-import --imported-by <researcher>`) is the engine's approval record (V-36, option A).

    questions  PENDING.json --out-dir DIR
        -> the form-building list for one pending list (X01 / X03): question title (the join key), item id, text,
           scale. Paste each title exactly as the Google Form question title.
    convert    --input PENDING_A.json CSV_A --input PENDING_B1.json CSV_B1 --raters P01,..,P05 --out-dir DIR
               [--plan PLAN.csv|PLAN.json] [--exclude-row COND:ROW --exclude-reason TEXT] [--emit] [--simulated]
               [--approved-by NAME --approved-at ISO --approval-ref REF]
        -> without --emit: report + per-condition summary CSV only (for the researcher to check and approve).
           with --emit: also the two aggregate files, only when there is no blocking problem.

Question-title join key (built by `questions`):  [UR01#88d18557@14C4C28A] text            (Step 5)
                                                 [DR01.manageability#ff0c7642@14C4C28A] text | 構面   (Step 10)
#hex = item hash prefix, @hex = anonymous version id of the pending list the form was built from; a form built from
another list (an older X01, the other condition, the other run) is refused (question mapping check).

Presentation plan (required in FORMAL, researcher supplied):
  CSV columns: 評分者代碼,先做. Each row contains a pseudonym and X or Y.
  In CSV, X denotes A by default. Use --a-label Y if Y denotes A.
  Existing JSON format:
  {"order_scheme_id": "...", "form_labels": {"A": "X", "B1": "Y"},
   "rater_order": {"P01": ["X", "Y"], "P02": ["Y", "X"], ...}}
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import re
import sys
from datetime import datetime, timedelta, timezone
from fractions import Fraction
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from smpf_mas import consensus, rating_input  # noqa: E402
from smpf_mas.schema import validate_named  # noqa: E402

TOOL_ID = "GFORM-CSV-CONVERTER-1"
DIMS = ("comprehensibility", "manageability", "meaningfulness")
DIM_ZH = {"comprehensibility": "可理解性", "manageability": "可管理性", "meaningfulness": "意義感"}
STEP_OF_TYPE = {"pending_ur_ratings": 5, "pending_dr_ratings": 10}
ID_KEY = {5: "need_id", 10: "requirement_id"}
OUT_SCHEMA = {5: "r3x02a_ur_aggregate_ratings", 10: "r3x04a_soc_aggregate_ratings"}
OUT_TYPE = {5: "ur_aggregate_ratings", 10: "soc_aggregate_ratings"}
OUT_PREFIX = {5: "X02A", 10: "X04A"}
TOKEN = re.compile(r"\[([A-Za-z][A-Za-z0-9_-]*)(?:\.(comprehensibility|manageability|meaningfulness))?"
                   r"#([0-9a-f]{8})@([0-9A-F]{8})\]")
RATER_HEADER = re.compile(r"評分者代碼|受測者代碼|參與者代碼|代碼|rater|code", re.I)
TS_HEADER = re.compile(r"^(timestamp|時間戳記|時間戳)$", re.I)
INT_TEXT = re.compile(r"^\d+$")
RATER_CODE = re.compile(r"^P\d{2,3}$")


class Problem(Exception):
    pass


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


# ----------------------------------------------------------------------------- pending list
def load_pending(path: Path) -> dict:
    raw = Path(path).read_bytes()
    doc = json.loads(raw.decode("utf-8"))
    et = doc.get("exchange_type")
    if et not in STEP_OF_TYPE:
        raise Problem(f"{path}: exchange_type {et!r} is not a pending list (pending_ur_ratings / pending_dr_ratings)")
    step = STEP_OF_TYPE[et]
    if doc.get("rating_mode") != rating_input.MODE_ID:
        raise Problem(f"{path}: not an {rating_input.MODE_ID} list")
    schema = "r3x01_pending_ur_ratings" if step == 5 else "r3x03_pending_dr_ratings"
    errs = validate_named(schema, doc)
    if errs:
        raise Problem(f"{path}: not a valid {schema}: {errs[:3]}")
    return {"doc": doc, "sha256": sha256_bytes(raw), "path": str(path), "step": step}


def cells_of(p: dict) -> list:
    """[(cell_key, item, dimension|None)] in list order; cell_key is the id for Step 5, id.dimension for Step 10."""
    out = []
    for it in p["doc"]["items"]:
        iid = it[ID_KEY[p["step"]]]
        if p["step"] == 5:
            out.append((iid, it, None))
        else:
            out += [(f"{iid}.{d}", it, d) for d in DIMS]
    return out


def item_text(p: dict, it: dict) -> str:
    return it["text"] if p["step"] == 5 else it["requirement_text"]


def av_suffix(p: dict) -> str:
    """8 hex digits of the anonymous version id (AV-XXXXXXXX): ties a form to ONE run's pending list even when the two
    conditions happen to share item hashes."""
    return p["doc"]["anonymous_version_id"].rsplit("-", 1)[-1].upper()[:8]


def question_title(p: dict, key: str, it: dict, dim: str | None) -> str:
    base = f"[{key}#{it['item_hash'][:8]}@{av_suffix(p)}] {item_text(p, it)}"
    return base if dim is None else f"{base} | {DIM_ZH[dim]}"


# ----------------------------------------------------------------------------- `questions`
def cmd_questions(a) -> int:
    p = load_pending(Path(a.pending))
    d = p["doc"]
    low, high = rating_input.SCALE[p["step"]]
    out_dir = Path(a.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    name = f"form_questions_{d['condition']}_step{p['step']}.csv"
    with (out_dir / name).open("w", encoding="utf-8-sig", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["question_title", "item_id", "dimension", "item_version", "item_hash", "scale_low", "scale_high",
                    "required", "unable_to_judge_option", "rating_request", "description"])
        for key, it, dim in cells_of(p):
            desc = "" if p["step"] == 5 else it.get("context", "")
            w.writerow([question_title(p, key, it, dim), it[ID_KEY[p["step"]]], dim or "", it["item_version"],
                        it["item_hash"], low, high, "yes", "none", it.get("rating_request"), desc])
    meta = {"exchange_id": d["exchange_id"], "pending_file_sha256": p["sha256"], "condition": d["condition"],
            "anonymous_version_id": d["anonymous_version_id"], "step": p["step"], "anchor_set_id": d.get("anchor_set_id"),
            "scale": [low, high], "questions": len(cells_of(p)),
            "rater_code_question": "評分者代碼（下拉選單 P01…；必填；單選）",
            "note": "量尺錨點文字沿用 anchor_set_id 所指的既有錨點；本工具不另訂。標題需逐字貼入 Google 表單題目。"}
    (out_dir / name.replace(".csv", ".meta.json")).write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n",
                                                              encoding="utf-8")
    print(json.dumps({"written": name, **meta}, ensure_ascii=False, indent=2))
    return 0


# ----------------------------------------------------------------------------- CSV reading
def parse_ts(value: str) -> datetime | None:
    value = (value or "").strip()
    offset = None
    # Native Google Forms CSV can end with a zone such as "上午 GMT+8".
    zone = re.search(r"\s+GMT([+-])(\d{1,2})(?::(\d{2}))?$", value)
    if zone:
        sign, hours, minutes = zone.groups()
        hours, minutes = int(hours), int(minutes or 0)
        if hours > 23 or minutes > 59:
            return None
        delta = timedelta(hours=hours, minutes=minutes)
        offset = timezone(-delta if sign == "-" else delta)
        value = value[:zone.start()]

    value = value.replace("上午", " AM ").replace("下午", " PM ").strip()
    for fmt in ("%Y/%m/%d %p %I:%M:%S", "%Y/%m/%d %I:%M:%S %p", "%m/%d/%Y %I:%M:%S %p",
                "%Y/%m/%d %H:%M:%S", "%m/%d/%Y %H:%M:%S", "%Y-%m-%d %H:%M:%S",
                "%Y-%m-%dT%H:%M:%S", "%Y-%m-%dT%H:%M:%S%z"):
        try:
            stamp = datetime.strptime(value, fmt)
        except ValueError:
            continue
        if offset is None:
            return stamp
        return stamp.replace(tzinfo=offset) if stamp.tzinfo is None else None
    return None


def read_csv(path: Path) -> tuple:
    raw = Path(path).read_bytes()
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise Problem(f"{path}: not UTF-8 ({exc}); export the Google Forms responses as CSV (UTF-8)") from exc
    rows = list(csv.reader(io.StringIO(text, newline="")))
    if not rows:
        raise Problem(f"{path}: empty CSV")
    return sha256_bytes(raw), [h.strip() for h in rows[0]], rows[1:]


def map_columns(p: dict, header: list, rater_column, errors: list) -> dict:
    """Question mapping: every pending cell has exactly one column, every token column is a pending cell, and the
    hash prefix in the title matches this pending list. Returns {cell_key: column_index, '_rater': i, '_ts': j|None}."""
    cells = {k: (it, dim) for k, it, dim in cells_of(p)}
    found: dict = {}
    for i, h in enumerate(header):
        tm = TOKEN.search(h)
        if not tm:
            continue
        iid, dim, hp, av = tm.groups()
        if av != av_suffix(p):
            errors.append(f"題目對應：欄位 {i + 1} 的匿名版本碼 {av} 不是這份待評檔的 {av_suffix(p)}"
                          f"（condition {p['doc']['condition']}；表單／CSV 配錯條件或 run？）")
            continue
        key = iid if dim is None else f"{iid}.{dim}"
        if key not in cells:
            errors.append(f"題目對應：欄位 {i + 1}「{h[:40]}」的 {key} 不在待評檔（condition {p['doc']['condition']}）")
            continue
        it = cells[key][0]
        if hp != it["item_hash"][:8]:
            errors.append(f"題目對應：{key} 的雜湊前綴 {hp} 與待評檔 {it['item_hash'][:8]} 不同（表單由另一份待評檔建立？）")
            continue
        if p["step"] == 10 and dim is None:
            errors.append(f"題目對應：欄位 {i + 1} 缺構面（{key}）")
            continue
        found.setdefault(key, []).append(i)
    for key, cols in found.items():
        if len(cols) > 1:
            errors.append(f"題目對應：{key} 出現在多個欄位 {[c + 1 for c in cols]}")
    for key in cells:
        if key not in found:
            errors.append(f"題目對應：待評檔的 {key} 在 CSV 中沒有對應欄位")
    token_cols = {c for cols in found.values() for c in cols}
    rc = None
    if rater_column is not None:
        if str(rater_column).isdigit() and 1 <= int(rater_column) <= len(header):
            rc = int(rater_column) - 1
        elif rater_column in header:
            rc = header.index(rater_column)
    else:
        cand = [i for i, h in enumerate(header) if i not in token_cols and RATER_HEADER.search(h)]
        rc = cand[0] if len(cand) == 1 else None
        if len(cand) > 1:
            errors.append(f"評分者代碼欄位不唯一：{[header[i] for i in cand]}（請用 --rater-column 指定）")
    if rc is None and not any("評分者代碼欄位不唯一" in e for e in errors):
        errors.append("找不到評分者代碼欄位（標題需含「評分者代碼」；或用 --rater-column 指定）")
    ts = next((i for i, h in enumerate(header) if TS_HEADER.match(h)), None)
    cols = {k: v[0] for k, v in found.items() if len(v) == 1}
    cols["_rater"], cols["_ts"] = rc, ts
    return cols


def read_condition(p: dict, csv_path: Path, roster: list, rater_column, excluded: dict, errors: list, warns: list) -> dict:
    cond = p["doc"]["condition"]
    csha, header, rows = read_csv(csv_path)
    cols = map_columns(p, header, rater_column, errors)
    cells = [k for k, _, _ in cells_of(p)]
    low, high = rating_input.SCALE[p["step"]]
    out = {"condition": cond, "csv_path": str(csv_path), "csv_sha256": csha, "data_rows": len(rows), "responses": [],
           "excluded_rows": []}
    if cols["_rater"] is None or any(k not in cols for k in cells):
        return out
    for n, row in enumerate(rows, start=2):  # spreadsheet row number (header = 1)
        if not any(c.strip() for c in row):
            continue
        row = row + [""] * (len(header) - len(row))
        if n in excluded.get(cond, {}):
            out["excluded_rows"].append({"row": n, "reason": excluded[cond][n]})
            continue
        code = row[cols["_rater"]].strip().upper()
        bad = False
        if not RATER_CODE.match(code):
            errors.append(f"{cond} 第 {n} 列：評分者代碼 {row[cols['_rater']]!r} 格式不是 P01…")
            continue
        if code not in roster:
            errors.append(f"{cond} 第 {n} 列：評分者代碼 {code} 不在名單 {roster}")
            continue
        vals = {}
        for k in cells:
            raw = row[cols[k]].strip()
            if raw == "":
                vals[k] = None
                warns.append(f"{cond} 第 {n} 列 {code}：{k} 空白（必填題未答，記為 missing）")
            elif not INT_TEXT.match(raw) or not low <= int(raw) <= high:
                errors.append(f"{cond} 第 {n} 列 {code}：{k} 的值 {raw!r} 不是 {low}–{high} 的整數")
                bad = True
            else:
                vals[k] = int(raw)
        ts = row[cols["_ts"]] if cols["_ts"] is not None else ""
        timestamp = parse_ts(ts)
        out["responses"].append({"row": n, "rater": code, "ts_raw": ts, "ts": timestamp, "values": vals, "bad": bad})
        if cols["_ts"] is not None and timestamp is None:
            warns.append(f"{cond} 第 {n} 列：無法解析時間戳記 {ts!r}（rated_at 留 null）")
    # duplicates: the same rater twice in one condition is never resolved automatically (no newest-wins)
    by: dict = {}
    for r in out["responses"]:
        by.setdefault(r["rater"], []).append(r["row"])
    for code, rws in by.items():
        if len(rws) > 1:
            errors.append(f"{cond}：{code} 重複提交（第 {rws} 列）；不自動取最新。請研究者決定保留哪一列，"
                          f"另以 --exclude-row {cond}:列號 --exclude-reason 排除其餘列")
    return out


# ----------------------------------------------------------------------------- aggregation
def aggregate(p: dict, resp_by_rater: dict, roster: list, excluded_both: set, ptime: dict) -> tuple:
    """-> (records, summary rows). A rater with no submission, or excluded by the one-condition rule, is `missing`
    in every cell (never 0). Exactness: integer sum and valid count, sd with n - 1; nothing is rounded."""
    low, high = rating_input.SCALE[p["step"]]
    pol = p["doc"]["release_policy"]
    records, summary = [], []
    for key, it, dim in cells_of(p):
        entries = []
        for code in roster:
            r = None if code in excluded_both else resp_by_rater.get(code)
            v = None if r is None else r["values"].get(key)
            ts = None if r is None or r["ts"] is None else r["ts"].replace(microsecond=0).isoformat()
            entries.append({"rater_code": code, "state": "rated" if v is not None else "missing", "rating": v,
                            "rated_at": ts if v is not None else None})
        st = rating_input.exact_stats(entries, low, high)
        ok = st["n_valid"] >= pol["min_valid_responses"]
        rec = {ID_KEY[p["step"]]: it[ID_KEY[p["step"]]], "item_version": it["item_version"], "item_hash": it["item_hash"],
               "rating_status": "approved" if ok else "insufficient_responses",
               "approved_score": st["mean"] if ok else None, "sum_valid": st["sum_valid"], "n_valid": st["n_valid"],
               "n_missing": st["n_missing"], "n_unable_to_judge": 0, "n_expected": len(roster),
               "sd_sample": st["sd_sample"], "min": st["min"], "max": st["max"],
               "score_source": rating_input.PROVENANCE, "individual_ratings": entries, "rebound_from_item_hash": None}
        if p["step"] == 10:
            rec["dimension"] = dim
        records.append(rec)
        summary.append({"cell": key, "item_id": it[ID_KEY[p["step"]]], "dimension": dim or "", "text": item_text(p, it),
                        "item_hash": it["item_hash"], "status": rec["rating_status"], "n_valid": st["n_valid"],
                        "n_missing": st["n_missing"], "n_expected": len(roster), "sum_valid": st["sum_valid"],
                        "mean_exact": rating_input.exact_text(st["mean_exact"]),
                        "mean_decimal": None if st["mean_exact"] is None else repr(float(st["mean_exact"])),
                        "sd_sample": st["sd_sample"], "min": st["min"], "max": st["max"],
                        **{c: e["rating"] if e["rating"] is not None else "" for c, e in zip(roster, entries)}})
    return records, summary


def presentation_record(plan: dict | None, roster: list, per_cond: dict, version_label: dict) -> dict:
    """The researcher's planned order, and the order the timestamps show, per rater."""
    if not plan:
        return {"plan_given": False}
    rec = {"plan_given": True, "order_scheme_id": plan.get("order_scheme_id"), "rater_planned_order": {},
           "observed_first": {}, "mismatches": []}
    for code in roster:
        order = (plan.get("rater_order") or {}).get(code)
        rec["rater_planned_order"][code] = order
        times = {}
        for cond, c in per_cond.items():
            rs = [r["ts"] for r in c["responses"] if r["rater"] == code and r["ts"]]
            if rs and len({stamp.tzinfo is None for stamp in rs}) == 1:
                times[version_label[cond]] = min(rs)
        if len(times) != 2:
            continue
        first_time, second_time = times.values()
        # Without comparable timestamps, the CSV does not establish an order.
        if (first_time.tzinfo is None) != (second_time.tzinfo is None) or first_time == second_time:
            continue
        first = min(times, key=times.get)
        rec["observed_first"][code] = first
        if order and order[0] != first:
            rec["mismatches"].append({"rater": code, "planned_first": order[0], "observed_first": first})
    return rec


def load_plan(path: Path, a_label: str) -> dict:
    if path.suffix.lower() != ".csv":
        try:
            plan = json.loads(path.read_text(encoding="utf-8-sig"))
        except (ValueError, OSError) as exc:
            raise Problem(f"無法讀取呈現順序表 {path}: {exc}") from exc
        if not isinstance(plan, dict):
            raise Problem("呈現順序 JSON 必須是物件")
        return plan

    _, header, rows = read_csv(path)
    if header != ["評分者代碼", "先做"]:
        raise Problem("呈現順序 CSV 欄位應為「評分者代碼,先做」")
    order = {}
    other_label = "Y" if a_label == "X" else "X"
    for row_number, row in enumerate(rows, 2):
        if not row or not any(cell.strip() for cell in row):
            continue
        if len(row) != 2:
            raise Problem(f"呈現順序 CSV 第 {row_number} 列必須有兩欄")
        code, first = (cell.strip().upper() for cell in row)
        if not RATER_CODE.fullmatch(code) or first not in {"X", "Y"}:
            raise Problem(f"呈現順序 CSV 第 {row_number} 列請填假名代碼及 X 或 Y")
        if code in order:
            raise Problem(f"呈現順序 CSV 第 {row_number} 列：{code} 重複出現")
        order[code] = [first, "Y" if first == "X" else "X"]
    return {"order_scheme_id": "RESEARCHER_ASSIGNED_ROTATION",
            "form_labels": {"A": a_label, "B1": other_label}, "rater_order": order}


def check_plan(plan: dict, roster: list, conds: list, errors: list) -> dict | None:
    labels = plan.get("form_labels")
    if (not isinstance(labels, dict) or set(labels) != set(conds)
            or any(not isinstance(label, str) or not label for label in labels.values())
            or len(set(labels.values())) != len(conds)):
        errors.append(f"呈現計畫：form_labels 需涵蓋 {conds} 且標籤不同，現為 {labels}")
        return None
    order = plan.get("rater_order")
    if not isinstance(order, dict) or set(order) != set(roster):
        errors.append(f"呈現計畫：評分者代碼須與名單完全一致 {roster}")
        return None
    expected = sorted(labels.values())
    for code, positions in order.items():
        if (not isinstance(positions, list) or not all(isinstance(label, str) for label in positions)
                or sorted(positions) != expected):
            errors.append(f"呈現計畫：{code} 的順序 {positions!r} 需各含 {expected} 一次")
            return None
    return labels


# ----------------------------------------------------------------------------- `convert`
def cmd_convert(a) -> int:
    errors: list = []
    warns: list = []
    infos: list = []
    pends = [load_pending(Path(x[0])) for x in a.input]
    if len(pends) != 2:
        raise Problem("two --input PENDING CSV pairs are needed (condition A and condition B1 of the same round)")
    step = pends[0]["step"]
    conds = [p["doc"]["condition"] for p in pends]
    if pends[1]["step"] != step:
        errors.append("兩份待評檔不是同一個步驟")
    if sorted(conds) != ["A", "B1"]:
        errors.append(f"兩份待評檔的條件需為 A 與 B1，現為 {conds}")
    for k in ("case_id", "evaluation_mode"):
        if pends[0]["doc"][k] != pends[1]["doc"][k]:
            errors.append(f"兩份待評檔的 {k} 不同")
    if pends[0]["doc"]["release_policy"] != pends[1]["doc"]["release_policy"]:
        errors.append("兩份待評檔的 release_policy 不同")
    for p in pends:  # a format-only rebind must carry the ORIGINAL approved record, which a CSV cannot supply
        rb = [it[ID_KEY[step]] for it in p["doc"]["items"] if it.get("rating_request") == "format_only_rebind"]
        if rb:
            errors.append(f"{p['doc']['condition']}：待評檔含 format_only_rebind 項目 {rb}；需沿用引擎已核准的原值，"
                          "本轉檔程式不支援（不向參與者重問，也不由 CSV 重算）")
    mode = pends[0]["doc"]["evaluation_mode"]
    if a.simulated and mode == "FORMAL":
        errors.append("--simulated 不得用於 FORMAL")
    roster = sorted(x.strip().upper() for x in a.raters.split(",") if x.strip())
    if len(set(roster)) != len(roster) or not roster or not all(RATER_CODE.match(c) for c in roster):
        raise Problem(f"--raters 需為不重複的 P01… 假名代碼：{roster}")
    pol = pends[0]["doc"]["release_policy"]
    if len(roster) < pol["min_valid_responses"]:
        errors.append(f"V-35：應評人數 {len(roster)} 低於放行門檻 {pol['min_valid_responses']}")
    excluded: dict = {}
    for spec in a.exclude_row or []:
        cond, _, row = spec.partition(":")
        if cond not in ("A", "B1") or not row.isdigit():
            raise Problem(f"--exclude-row 格式為 A:列號 或 B1:列號：{spec!r}")
        if not a.exclude_reason:
            raise Problem("--exclude-row 需附 --exclude-reason（研究者排除該列的理由，會記入報告）")
        excluded.setdefault(cond, {})[int(row)] = a.exclude_reason
    per_cond = {}
    for p, x in zip(pends, a.input):
        per_cond[p["doc"]["condition"]] = read_condition(p, Path(x[1]), roster, a.rater_column, excluded, errors, warns)
    plan = load_plan(Path(a.plan), a.a_label) if a.plan else None
    labels = check_plan(plan, roster, conds, errors) if plan is not None else None
    if mode == "FORMAL" and plan is None:
        errors.append("V-23：FORMAL 需要研究者提供每位評分者的順序表（--plan）")

    # one-condition raters (registered policy 2026-12-12: excluded from BOTH; nothing is filled), and no-shows
    have = {c: {r["rater"] for r in per_cond[c]["responses"] if any(v is not None for v in r["values"].values())}
            for c in per_cond}
    only_one = sorted((have["A"] ^ have["B1"]) & set(roster)) if set(per_cond) == {"A", "B1"} else []
    no_show = {c: sorted(set(roster) - {r["rater"] for r in per_cond[c]["responses"]}) for c in per_cond}
    for code in only_one:
        warns.append(f"只評一組：{code} 只有一個條件有作答，依 2026-12-12 登記的政策從兩個條件都排除（改記 missing，不補值）")
    for c, miss in no_show.items():
        if miss:
            warns.append(f"缺交：{c} 缺 {miss}")

    blocking = bool(errors)
    out_dir = Path(a.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    created = now_iso()
    report = {"tool": TOOL_ID, "created_at": created, "step": step, "mode": mode, "roster": roster,
              "n_expected": len(roster), "release_policy": pol, "exclusions_by_one_condition_rule": only_one,
              "no_submission": no_show, "researcher_row_exclusions": {c: [{"row": r, "reason": t}
                                                                         for r, t in d.items()] for c, d in excluded.items()},
              "errors": errors, "warnings": warns, "info": infos, "conditions": {}, "emitted": []}
    summaries = {}
    for p in pends:
        cond = p["doc"]["condition"]
        c = per_cond[cond]
        by = {r["rater"]: r for r in c["responses"] if not r["bad"]}
        info = {"pending_file": p["path"], "pending_file_sha256": p["sha256"], "pending_exchange_id": p["doc"]["exchange_id"],
                "run_id": p["doc"]["run_id"], "anonymous_version_id": p["doc"]["anonymous_version_id"],
                "csv_file": c["csv_path"], "csv_sha256": c["csv_sha256"], "csv_data_rows": c["data_rows"],
                "responses_used": sorted(by), "excluded_rows": c["excluded_rows"]}
        if blocking and ("題目對應" in " ".join(errors)):
            report["conditions"][cond] = info
            continue
        records, summary = aggregate(p, by, roster, set(only_one), None)
        info.update(n_valid_per_cell={s["cell"]: s["n_valid"] for s in summary},
                    cells_approved=sum(r["rating_status"] == "approved" for r in records),
                    cells_insufficient=sum(r["rating_status"] == "insufficient_responses" for r in records),
                    cells=len(records))
        report["conditions"][cond] = info
        summaries[cond] = (p, records, summary)
        sname = f"summary_{cond}_step{step}.csv"
        with (out_dir / sname).open("w", encoding="utf-8-sig", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=list(summary[0].keys()))
            w.writeheader()
            w.writerows(summary)
        info["summary_file"] = sname
    if labels:
        report["presentation_record"] = presentation_record(plan, roster, per_cond, labels)
        for m in report["presentation_record"]["mismatches"]:
            warns.append(f"呈現順序：{m['rater']} 計畫先填 {m['planned_first']}，時間戳記顯示先填 {m['observed_first']}")

    # ---- emission (only with --emit and no blocking problem)
    if a.emit and not blocking:
        for cond, (p, records, summary) in summaries.items():
            d = p["doc"]
            low, high = rating_input.SCALE[step]
            ap = ({"status": "approved", "approved_by": a.approved_by, "approved_at": a.approved_at or created,
                   "approval_ref": a.approval_ref} if a.approved_by else
                  {"status": "not_approved", "approved_by": None, "approved_at": None, "approval_ref": None})
            pres = None
            if labels:
                pres = {
                    "session_id": f"GFORM-{d['run_id']}-step{step}",
                    "rater_positions": {code: plan["rater_order"][code].index(labels[cond]) + 1 for code in roster},
                    "order_scheme_id": plan.get("order_scheme_id") or "RESEARCHER_ASSIGNED_ROTATION",
                    "version_order_draw": "researcher_assigned:" + sha256_bytes(
                        json.dumps(plan, sort_keys=True, ensure_ascii=False).encode())[:16],
                    "item_order": [it[ID_KEY[step]] for it in d["items"]],
                    "item_order_seed": "FIXED_FORM_ORDER",
                }
            doc = {"schema_id": "smpf-r3-exchange", "schema_version": rating_input.SCHEMA_VERSION,
                   "exchange_type": OUT_TYPE[step],
                   "exchange_id": f"GFORM-S{step}-{cond}-{p['sha256'][:8]}-{per_cond[cond]['csv_sha256'][:8]}",
                   "case_id": d["case_id"], "run_id": d["run_id"], "condition": cond,
                   "anonymous_version_id": d["anonymous_version_id"], "evaluation_mode": mode,
                   "contains_simulated": bool(a.simulated),
                   "source_versions": {"system": "evaluation_website", "system_version": TOOL_ID, "commit": None,
                                       "config_sha256": None, "rules_sha256": None, "calc_module_sha256": None,
                                       "schema_bundle_sha256": None},
                   "hash_conventions": dict(d["hash_conventions"]), "created_at": created,
                   "note": (f"Google Forms CSV (sha256 {per_cond[cond]['csv_sha256']}) converted by {TOOL_ID}; arithmetic "
                            "mean of independent participant ratings, not a consensus; no AI rating; missing is never 0"
                            + ("; SIMULATED REHEARSAL DATA - not a research result" if a.simulated else "")),
                   "step": step, "assessment_stage": rating_input.STAGE_OF_STEP[step], "rating_mode": rating_input.MODE_ID,
                   "responds_to": {"exchange_id": d["exchange_id"], "exchange_type": d["exchange_type"],
                                   "file_sha256": p["sha256"]},
                   "rater_group_id": "GFORM-" + sha256_bytes(",".join(roster).encode())[:12],
                   "aggregation": {"method": "arithmetic_mean", "sd_method": "sample_n_minus_1", "rounding": "none",
                                   "scale_low": low, "scale_high": high, "expected_raters": len(roster),
                                   "rater_codes": roster},
                   "release_policy": dict(d["release_policy"]),
                   "disagreement_policy": {"status": "NOT_DEFINED", "criteria": None},
                   "approval": ap, "presentation": pres, "records": records}
            errs = validate_named(OUT_SCHEMA[step], doc)
            for r in records:  # the engine's own cross-field rules, so a refusal at import is caught here first
                errs += rating_input.check_record(step, r, doc["release_policy"], len(roster), roster)
            if errs:
                report["errors"].append(f"{cond}：輸出檔未通過 schema／V-31–V-34：{errs[:5]}")
                continue
            fname = f"{OUT_PREFIX[step]}_{d['run_id']}.json"
            data = consensus.dump(doc)
            (out_dir / fname).write_bytes(data)
            report["emitted"].append({"condition": cond, "file": fname, "file_sha256": sha256_bytes(data),
                                      "approval": ap["status"], "presentation_in_file": pres is not None})
    elif a.emit and blocking:
        warns.append("有阻擋性問題，未輸出 X02A／X04A")
    report["blocking"] = bool(report["errors"])
    report["status"] = ("BLOCKED" if report["blocking"] else
                        ("EMITTED" if report["emitted"] else "CHECKED_NOT_EMITTED"))
    (out_dir / f"conversion_report_step{step}.json").write_text(json.dumps(report, ensure_ascii=False, indent=2,
                                                                          default=str) + "\n", encoding="utf-8")
    print(json.dumps({"status": report["status"], "errors": report["errors"], "warnings": report["warnings"],
                      "emitted": report["emitted"],
                      "per_condition": {c: {k: v for k, v in i.items() if k in ("cells", "cells_approved", "cells_insufficient",
                                                                                "pending_file_sha256", "csv_sha256")}
                                        for c, i in report["conditions"].items()}}, ensure_ascii=False, indent=2))
    return 2 if report["blocking"] else 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    q = sub.add_parser("questions", help="form-building list from one pending list")
    q.add_argument("pending")
    q.add_argument("--out-dir", required=True)
    c = sub.add_parser("convert", help="two Google Forms CSVs (A and B1 of one round) -> aggregate files")
    c.add_argument("--input", nargs=2, action="append", metavar=("PENDING", "CSV"), required=True)
    c.add_argument("--raters", required=True, help="the expected pseudonymous codes, e.g. P01,P02,P03,P04,P05")
    c.add_argument("--out-dir", required=True)
    c.add_argument("--plan", help="researcher order table (CSV or JSON), required in FORMAL")
    c.add_argument("--a-label", choices=("X", "Y"), default="X", help="label for A in a CSV order table (default: X)")
    c.add_argument("--rater-column")
    c.add_argument("--exclude-row", action="append", help="COND:ROW (spreadsheet row number); needs --exclude-reason")
    c.add_argument("--exclude-reason")
    c.add_argument("--emit", action="store_true")
    c.add_argument("--simulated", action="store_true", help="label the output as synthetic rehearsal data")
    c.add_argument("--approved-by")
    c.add_argument("--approved-at")
    c.add_argument("--approval-ref")
    a = ap.parse_args(argv)
    try:
        return cmd_questions(a) if a.cmd == "questions" else cmd_convert(a)
    except Problem as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
