"""Expert blind-review export (08/02 stage 1).

From completed A and B1 runs of one case: one package per anonymous expert with
a seeded, recorded presentation order. Both outputs are rendered by the same
renderer in the same layout under neutral labels X (presented first) and Y
(presented second). Everything that could reveal the generating condition is
left out (run / condition IDs, agent and role names, gate history, QC findings,
human-decision records, engine trail, item statuses and provenance, file names,
timestamps); a leak scanner checks the finished package and the export fails
if it finds anything. The blinding key is written to a separate researcher-only
directory and never into a package.
"""
from __future__ import annotations

import copy
import hashlib
import json
import os
import random
import re
import shutil
import zipfile
from pathlib import Path

from .. import ENGINE_VERSION
from ..exports.model import CATEGORY_ZH, LEVEL_ZH, METHOD_ZH, collect
from ..util import SPEC_PIN_DIR, now_iso, read_json, sha256_obj, write_json
from . import EVALUATION_VERSION
from .fairness import check_fairness
from .leaks import NEUTRAL_TIME, run_literals, scan_package
from .reader import RunReader

LABELS = ("X", "Y")
CONDS = ("A", "B1")
SCHEMES = ("independent", "balanced")
EXPERT_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,31}$")
# LEGACY (D08: blind review moved to the evaluation website): the v0.10 template, pinned (the v0.11 package drops it)
TEMPLATE_PATH = SPEC_PIN_DIR / "08_Evaluation_Protocol" / "expert_blind_review_record_template.json"
# 08/02 wording of the five draft dimensions (template keys -> protocol text); not validated.
DIMENSION_TEXT = {
    "need_translation": "①需求轉譯合理性",
    "design_requirement_quality": "②設計要求可執行性與合理性",
    "soc_support_appraisal": "③SOC 心理支持價值評估及其系統呈現之支持性證據",
    "prioritization_reasonableness": "④優先排序合理性",
    "design_decision_value": "⑤對實際設計決策的助益",
}
SOC_ZH = {"comprehensibility": "理解性", "manageability": "可管理性", "meaningfulness": "意義性"}
UNRATED = "未評估"


class BlindExportRefused(RuntimeError):
    pass


class LeakDetected(RuntimeError):
    def __init__(self, findings):
        super().__init__(f"{len(findings)} condition-revealing string(s) found; export aborted")
        self.findings = findings


# ---------------------------------------------------------------- randomisation
def assign_orders(expert_ids, seed: str, scheme: str) -> dict:
    """{expert_id: (condition shown as X, condition shown as Y)}.
    independent: each expert's order drawn separately from Random(seed|expert).
    balanced: half the experts see each order (odd n: the extra order is drawn),
    shuffled with Random(seed|balanced) over the expert IDs in the given order."""
    if scheme not in SCHEMES:
        raise ValueError(f"scheme must be one of {SCHEMES} (a pre-registration choice; no default)")
    both = [CONDS, CONDS[::-1]]
    if scheme == "independent":
        return {e: both[0] if random.Random(f"{seed}|{e}").random() < 0.5 else both[1] for e in expert_ids}
    rng = random.Random(f"{seed}|balanced")
    orders = both * (len(expert_ids) // 2)
    if len(expert_ids) % 2:
        orders.append(rng.choice(both))
    rng.shuffle(orders)
    return dict(zip(expert_ids, orders))


# ---------------------------------------------------------------- rendering (same renderer for both outputs)
def _styles():
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    thin = Side(style="thin", color="999999")
    return {"head": PatternFill("solid", fgColor="D9D9D9"), "box": Border(left=thin, right=thin, top=thin, bottom=thin),
            "wrap": Alignment(wrap_text=True, vertical="top"), "bold": Font(bold=True), "title": Font(bold=True, size=13)}


def _table(ws, st, title, header, rows, widths):
    from openpyxl.utils import get_column_letter
    ws.cell(row=1, column=1, value=title).font = st["title"]
    for i, h in enumerate(header, 1):
        c = ws.cell(row=2, column=i, value=h)
        c.font, c.fill, c.border, c.alignment = st["bold"], st["head"], st["box"], st["wrap"]
    for r, values in enumerate(rows, 3):
        for i, v in enumerate(values, 1):
            c = ws.cell(row=r, column=i, value=v)
            c.border, c.alignment = st["box"], st["wrap"]
            if isinstance(v, float):
                c.number_format = "0.0000"
    for i, w in enumerate(widths, 1):
        ws.column_dimensions[get_column_letter(i)].width = w


def _ids(xs):
    return "、".join(xs or [])


def render_output(wb, label: str, m: dict, final_shared: bool) -> None:
    st = _styles()
    name = f"輸出 {label}"
    needs = sorted(m["needs"], key=lambda n: n["need_id"])
    reqs = sorted(m["requirements"], key=lambda r: r["requirement_id"])
    drs = [r["requirement_id"] for r in reqs]
    ws = wb.create_sheet(f"{label}1_使用者需求")
    _table(ws, st, f"{name}｜使用者需求（UR）",
           ["UR", "需求描述", "經驗層次（主）", "設計面向（主）", "次分類", "Evidence ID", "重要度 k（1–5）"],
           [[n["need_id"], n["text"], LEVEL_ZH.get(n["experience_level"], n["experience_level"]),
             CATEGORY_ZH.get(n["design_category"], n["design_category"]),
             _ids([LEVEL_ZH.get(x, x) for x in n["secondary_levels"]] +
                  [CATEGORY_ZH.get(x, x) for x in n["secondary_categories"]]),
             _ids(n["evidence_ids"]), n["k"] if n["k"] is not None else UNRATED] for n in needs],
           [8, 48, 14, 14, 18, 22, 14])
    ws = wb.create_sheet(f"{label}2_設計要求")
    _table(ws, st, f"{name}｜設計要求（DR）", ["DR", "設計要求描述", "對應 UR", "Evidence ID", "必要審查類別"],
           [[r["requirement_id"], r["text"], _ids(r["linked_need_ids"]), _ids(r["evidence_ids"]),
             _ids(r["mandatory"])] for r in reqs], [8, 52, 18, 22, 18])
    ws = wb.create_sheet(f"{label}3_關係矩陣")
    _table(ws, st, f"{name}｜UR × DR 關係矩陣（0/1/3/5/7/9；空白＝未評估）", ["UR ＼ DR"] + drs,
           [[n["need_id"]] + [m["relations"].get(f"{n['need_id']}|{d}", UNRATED) for d in drs] for n in needs],
           [12] + [9] * len(drs))
    ws = wb.create_sheet(f"{label}4_SOC評估")
    soc = m["soc"]
    rows = []
    for d in drs:
        rt = soc["ratings"].get(d) or {}
        a = soc["assessments"].get(d) or {}
        rows.append([d] + [rt.get(x) if rt.get(x) is not None else UNRATED for x in SOC_ZH] +
                    [_ids(a.get("evidence_ids")), a.get("system_level_rationale")])
    _table(ws, st, f"{name}｜SOC 三構面評分（1–7）", ["DR"] + [f"{v}（1–7）" for v in SOC_ZH.values()] +
           ["Evidence ID", "評估理由"], rows, [8, 12, 12, 12, 22, 52])
    ws = wb.create_sheet(f"{label}5_排序")
    rk = {r["requirement_id"]: r for r in m["rankings"]}
    pos = m["final"]["position"] if (final_shared and m["final"]) else {}
    w, ab = soc.get("weights") or {}, m.get("integration_weights") or {}
    rows = [[d, rk[d]["qfd_normalized"], rk[d]["soc_weighted"], rk[d]["qfd_only_rank"],
             rk[d]["step12_multiplicative_joint_strength"], rk[d]["multiplicative_rank"],
             rk[d]["step13_weighted_additive_score"], rk[d]["weighted_additive_rank"],
             pos.get(d, "—")] for d in drs if d in rk]
    _table(ws, st, f"{name}｜三種排序與最終順位",
           ["DR", "Q（QFD 正規化）", "S（SOC 加權）", "QFD-only 排名", "乘法式 M", "M 排名", "加權加法式 P", "P 排名",
            "最終順位"], rows, [8, 14, 14, 12, 12, 9, 14, 9, 10])
    base = len(rows) + 4
    ws.cell(row=base, column=1, value="SOC 權重：" + "／".join(f"{SOC_ZH[k]} {w.get(k)}" for k in SOC_ZH))
    ws.cell(row=base + 1, column=1, value=f"整合權重：α {ab.get('alpha')}／β {ab.get('beta')}")
    ws.cell(row=base + 2, column=1, value=("最終順位依共同方法：" + METHOD_ZH.get(m["final"]["method"], m["final"]["method"]))
            if (final_shared and m["final"]) else "最終順位：兩份輸出沒有共同的最終方法，未列出")


def render_common(wb, case_title: str, dims: list, evidence_rows: list, include_excerpts: bool) -> None:
    st = _styles()
    ws = wb.active
    ws.title = "說明"
    lines = [
        "專家盲評資料（第一階段：匿名輸出盲評）",
        f"案例：{case_title}",
        "本檔含兩份由同一案例輸入產生的分析輸出，標為「輸出 X」（先呈現）與「輸出 Y」（後呈現）。",
        "兩份輸出以相同版面呈現；標籤只代表呈現順序，不代表產生方式。",
        "請先閱讀兩份輸出，再於評分紀錄檔中就以下面向分別給 1–5 分（量尺為草案，尚未驗證；題目措辭待正式施測前審核）：",
    ] + [f"  {DIMENSION_TEXT.get(d, d)}" for d in dims] + [
        "空白或「未評估」表示該值沒有評估，不代表 0。",
        "請在接觸任何系統操作之前完成本評分，並於評分紀錄中確認。",
    ]
    for i, t in enumerate(lines, 1):
        ws.cell(row=i, column=1, value=t)
    ws["A1"].font = st["title"]
    ws.column_dimensions["A"].width = 110
    ws = wb.create_sheet("共同證據")
    _table(ws, st, "兩份輸出引用的證據（同一份案例輸入）", ["Evidence ID", "證據類型", "來源類型", "摘錄"],
           [[e["evidence_id"], e.get("evidence_type"), e.get("source_type"),
             e.get("excerpt") if include_excerpts else "（未附摘錄）"] for e in evidence_rows], [14, 16, 14, 80])


def _normalize_xlsx(path: Path) -> None:
    """Fixed zip member times and document timestamps: identical content gives
    identical bytes, and no export time is left in the file."""
    neutral = NEUTRAL_TIME.strftime("%Y-%m-%dT%H:%M:%SZ")
    with zipfile.ZipFile(path) as z:
        members = [(i.filename, z.read(i.filename)) for i in z.infolist()]
    tmp = path.with_suffix(".tmp")
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in members:
            if name == "docProps/core.xml":
                text = data.decode("utf-8")
                for tag in ("created", "modified"):
                    text = re.sub(rf"(<dcterms:{tag}[^>]*>)[^<]*(</dcterms:{tag}>)", rf"\g<1>{neutral}\g<2>", text)
                data = text.encode("utf-8")
            zi = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            zi.compress_type = zipfile.ZIP_DEFLATED
            zi.external_attr = 0o600 << 16
            z.writestr(zi, data)
    os.replace(tmp, path)


def write_workbook(path: Path, mapping: dict, models: dict, final_shared: bool, dims: list,
                   case_title: str, include_excerpts: bool) -> None:
    from openpyxl import Workbook
    wb = Workbook()
    wb.properties.creator = "research team"
    wb.properties.title = "專家盲評資料"
    wb.properties.lastModifiedBy = None
    wb.properties.created = NEUTRAL_TIME
    ev = {}
    for m in models.values():
        for e in m["evidence"]:
            ev.setdefault(e["evidence_id"], e)
    render_common(wb, case_title, dims, [ev[k] for k in sorted(ev)], include_excerpts)
    for label in LABELS:
        render_output(wb, label, models[mapping[label]], final_shared)
    wb.save(path)
    _normalize_xlsx(path)


def rating_record(template: dict, case_id: str, expert_id: str) -> dict:
    """The 08/02 template with neutral labels X / Y in place of its two labels."""
    old = list(template["presentation_order"])
    if len(old) != 2:
        raise ValueError("the blind-review template must have exactly two presentation labels")
    rec = copy.deepcopy(template)
    rec["case_id"], rec["expert_id"] = case_id, expert_id
    rec["presentation_order"] = list(LABELS)
    rec["blinded_condition_labels"] = {lab: "hidden" for lab in LABELS}
    rec["ratings"] = {dim: {lab: None for lab in LABELS} for dim in template["ratings"]}
    rec["comments"] = None
    rec["completed_before_system_use"] = False
    return rec


def _sha256_file(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def _shared_final(models: dict) -> bool:
    finals = [m["final"] for m in models.values()]
    decs = [m["decision"] for m in models.values()]
    if not all(finals) or not all(decs):
        return False
    pick = [{k: d.get(k) for k in ("decision_id", "decision_version", "method", "soc_weights", "integration_weights")}
            for d in decs]
    return len({sha256_obj(p) for p in pick}) == 1


def blind_export(a_dir, b1_dir, expert_ids, seed, scheme: str, out_dir, include_excerpts: bool = False,
                 formal: bool = False) -> dict:
    expert_ids = list(expert_ids)
    if not expert_ids:
        raise BlindExportRefused("no expert IDs given")
    bad = [e for e in expert_ids if not EXPERT_ID_RE.match(str(e))]
    if bad or len(set(expert_ids)) != len(expert_ids):
        raise BlindExportRefused(f"expert IDs must be unique anonymous codes matching {EXPERT_ID_RE.pattern}: {bad}")
    if seed is None or str(seed) == "":
        raise BlindExportRefused("a randomisation seed is required (it is recorded in the blinding key)")
    seed = str(seed)
    if scheme not in SCHEMES:
        raise BlindExportRefused(f"scheme must be one of {SCHEMES}")
    out = Path(out_dir)
    created_out = not out.exists()
    if out.exists() and any(out.iterdir()):
        raise BlindExportRefused(f"{out} is not empty; blind packages are never overwritten")
    fair = check_fairness({"A": a_dir, "B1": b1_dir}, formal=formal)
    if fair["status"] == "refused":
        raise BlindExportRefused("fair-comparison check refused: " + "; ".join(fair["refusals"]))
    with RunReader(a_dir) as ra, RunReader(b1_dir) as rb:
        not_done = {r.condition: r.status() for r in (ra, rb) if r.status() != "completed"}
        if not_done:
            raise BlindExportRefused(f"blind review needs completed runs; not completed: {not_done}")
        models = {"A": collect(ra, ra.run_dir, draft=True, include_excerpts=include_excerpts),
                  "B1": collect(rb, rb.run_dir, draft=True, include_excerpts=include_excerpts)}
        literals = run_literals(ra, rb)
        runs = {r.condition: {"run_id": r.run_id, "run_dir": str(r.run_dir), "input_hash": r.info.get("input_hash")}
                for r in (ra, rb)}
        case_id = ra.case_id
    template = read_json(TEMPLATE_PATH)
    dims = list(template["ratings"])
    final_shared = _shared_final(models)
    orders = assign_orders(expert_ids, seed, scheme)
    out.mkdir(parents=True, exist_ok=True)
    staging = out / ".staging"
    pkg_root = staging / "packages"
    experts = {}
    try:
        for e in expert_ids:
            mapping = dict(zip(LABELS, orders[e]))
            d = pkg_root / e
            d.mkdir(parents=True)
            wbp, recp = d / f"review_{e}.xlsx", d / f"rating_record_{e}.json"
            write_workbook(wbp, mapping, models, final_shared, dims, models["A"]["case"]["title"], include_excerpts)
            recp.write_text(json.dumps(rating_record(template, case_id, e), ensure_ascii=False, indent=2) + "\n",
                            encoding="utf-8")
            experts[e] = dict(mapping, package_files={f"packages/{e}/{p.name}": _sha256_file(p) for p in (wbp, recp)})
        findings = scan_package(pkg_root, literals)
        if findings:
            raise LeakDetected(findings)
        shutil.move(str(pkg_root), str(out / "packages"))
    except BaseException:
        shutil.rmtree(staging, ignore_errors=True)
        if created_out and out.exists() and not any(out.iterdir()):
            out.rmdir()
        raise
    shutil.rmtree(staging, ignore_errors=True)
    key = {"key_type": "smpf_blind_review_key", "case_id": case_id, "seed": seed, "scheme": scheme,
           "labels": list(LABELS), "runs": runs, "experts": experts,
           "template": {"path": "08_Evaluation_Protocol/expert_blind_review_record_template.json (v0.10, pinned)", "dimensions": dims,
                        "scale": template["scale"], "sha256": sha256_obj(template)},
           "final_order_shown": final_shared, "include_excerpts": include_excerpts,
           "fairness_status": fair["status"],
           "leak_scan": {"status": "clean", "literals_checked": len(literals), "scanned": "packages/"},
           "generated_at": now_iso(), "engine_version": ENGINE_VERSION, "evaluation_version": EVALUATION_VERSION}
    key_path = out / "researcher_only" / "blinding_key.json"
    write_json(key_path, key)
    first = {c: sum(1 for o in orders.values() if o[0] == c) for c in CONDS}
    return {"status": "exported", "packages": str(out / "packages"), "key": str(key_path), "experts": len(expert_ids),
            "scheme": scheme, "first_presented_counts": first, "final_order_shown": final_shared,
            "fairness_status": fair["status"], "fairness_flags": fair["flags"],
            "note": "Distribute only packages/<expert_id>/. researcher_only/ holds the blinding key."}
