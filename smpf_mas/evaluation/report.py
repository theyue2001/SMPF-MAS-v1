"""Descriptive A / B report (08/04 '評估與報告'):
(1) A vs B1 - overall MAS added value; (2) B1 vs B2 - supplementary retrieval.

The report places measurements side by side. It does not declare a winner,
does not attribute A/B differences to a single agent, and does not choose
primary outcomes or metric variants (pre-registration, 08/03).
"""
from __future__ import annotations

from pathlib import Path

from .. import ENGINE_VERSION
from ..util import now_iso, write_json
from . import EVALUATION_VERSION
from .ablation import check_ablation
from .fairness import check_fairness
from .metrics import pair_metrics, run_metrics

NOTES = [
    "Descriptive engineering comparison: no winner is declared and no inferential test is run.",
    "Primary / secondary outcomes, k, metric variants (strict / lenient traceability, ICC form, tie handling) and "
    "the randomisation scheme are pre-registration choices (08/03); none is marked primary here.",
    "A vs B1 differences cannot be attributed to a single agent; mechanism evidence is limited to the ablated "
    "function (08/04).",
    "Cross-run metrics are computed only with a human alignment file or an explicitly declared identity alignment.",
]


def compare(run_dirs: dict, alignment: dict | None = None, k: int | None = None, formal: bool = False) -> dict:
    """run_dirs: {'A': dir, 'B1': dir, optional 'B2': dir}."""
    if "A" not in run_dirs or "B1" not in run_dirs:
        raise ValueError("compare needs at least condition A and condition B1 runs")
    fair = check_fairness(run_dirs, formal=formal)
    rep = {"report_type": "ab_descriptive_comparison", "generated_at": now_iso(), "engine_version": ENGINE_VERSION,
           "evaluation_version": EVALUATION_VERSION, "case_id": fair["case_id"], "k": k, "fairness": fair,
           "notes": NOTES}
    if fair["status"] == "refused":
        return dict(rep, status="refused", runs=None, comparisons=None)
    runs = {c: run_metrics(d) for c, d in run_dirs.items()}
    comps = {"A_vs_B1": {"question": "overall MAS added value (08/04 report 1)",
                         "cross_run": pair_metrics(run_dirs["A"], run_dirs["B1"], alignment, k)}}
    if "B2" in run_dirs:
        comps["B1_vs_B2"] = {"question": "effect of supplementary cross-stage retrieval (08/04 report 2)",
                             "ablation_integrity": check_ablation(run_dirs["B1"], run_dirs["B2"]),
                             "cross_run": pair_metrics(run_dirs["B1"], run_dirs["B2"], alignment, k)}
    return dict(rep, status="reported", runs=runs, comparisons=comps)


# ---------------------------------------------------------------- Markdown
def _v(x, digits=3):
    if x is None:
        return "—"
    if isinstance(x, float):
        return f"{x:.{digits}f}"
    return str(x)


def _frac(m):
    return f"{m['numerator']}/{m['denominator']} = {_v(m['value'])}" if m.get("denominator") else \
        f"{m.get('numerator', 0)}/0（無分母）"


def _stat(s):
    if not isinstance(s, dict):
        return "—"
    if s.get("status") == "ok":
        return _v(s["value"])
    return f"未定義（{s.get('reason')}）"


def _cross(lines, cr):
    if cr.get("alignment") is None:
        lines.append(f"- 跨執行指標：不可計算（{cr['top_k_overlap']['reason']}）")
        return
    a = cr["alignment"]
    lines.append(f"- 對齊方式：`{a['kind']}`" + (f"（{a.get('statement')}）" if a.get("statement") else
                                              f"（{a.get('alignment_id')}，{a.get('aligned_by')}）"))
    lines.append(f"- 已對齊：UR {a['ur_aligned']}/{a['ur_left']}；DR {a['dr_aligned']}/{a['dr_left']}")
    rc = cr.get("rank_correlation") or {}
    tk = cr.get("top_k_overlap") or {}
    if "by_ranking" in rc:
        lines.append("")
        lines.append("| 排序 | n | Spearman ρ | Kendall τ-b | Top-k 重疊 |")
        lines.append("|---|---|---|---|---|")
        for f, c in rc["by_ranking"].items():
            t = tk.get("by_ranking", {}).get(f, {})
            tv = f"{t['numerator']}/{t['denominator']} = {_v(t['value'])}" if t.get("status") == "ok" else \
                f"未計算（{t.get('reason')}）"
            if "spearman_rho" not in c:
                lines.append(f"| {f} | — | 不可計算（{c.get('reason')}） | — | {tv} |")
                continue
            lines.append(f"| {f} | {c['n']} | {_stat(c['spearman_rho'])} | {_stat(c['kendall_tau_b'])} | {tv} |")
    else:
        lines.append(f"- 排序指標：{rc.get('reason')}")
    kap = cr["classification_kappa"]["by_layer"]
    lines.append(f"- 分類 Cohen's κ：經驗層次 {_stat(kap['experience_level'])}（n={kap['experience_level']['n']}）；"
                 f"設計面向 {_stat(kap['design_category'])}（n={kap['design_category']['n']}）")
    icc = cr["soc_icc"]["by_scope"]["pooled_three_dimensions"]
    lines.append(f"- SOC ICC（三構面合併，目標數 {icc['n_targets']}）：ICC(2,1) {_stat(icc['icc_2_1_absolute_agreement'])}；"
                 f"ICC(3,1) {_stat(icc['icc_3_1_consistency'])}")


def to_markdown(rep: dict) -> str:
    f = rep["fairness"]
    lines = [f"# A/B 描述性比較報告｜{rep.get('case_id')}", "",
             f"產生時間 {rep['generated_at']}｜引擎 {rep['engine_version']}｜評估模組 {rep['evaluation_version']}"
             f"｜k = {rep['k'] if rep['k'] is not None else '未指定（Top-k 不計算）'}", "",
             "## 公平性檢查", f"- 結果：**{f['status']}**（formal={f['formal']}）"]
    for c, r in f["runs"].items():
        lines.append(f"- {c}：`{r['run_id']}`｜{r['status']}／{r['phase']}")
    for x in f["refusals"]:
        lines.append(f"- 拒絕：{x}")
    for x in f["flags"]:
        lines.append(f"- 標記：{x}")
    if rep["status"] == "refused":
        lines += ["", "公平性檢查未通過，不產生比較指標。"]
        return "\n".join(lines) + "\n"
    runs = rep["runs"]
    conds = list(runs)
    lines += ["", "## 單次執行指標（定義見 docs/PHASE4_EVALUATION.md）", "",
              "| 指標 | " + " | ".join(conds) + " |", "|---|" + "---|" * len(conds)]

    def row(name, fn):
        lines.append(f"| {name} | " + " | ".join(fn(runs[c]) for c in conds) + " |")

    row("UR／DR／SOC 數", lambda m: f"{m['counts']['UR']}／{m['counts']['DR']}／{m['counts']['SOC']}")
    row("證據可追溯率（嚴格）", lambda m: _frac(m["evidence_traceability"]["overall"]["strict"]))
    row("證據可追溯率（寬鬆）", lambda m: _frac(m["evidence_traceability"]["overall"]["lenient"]))
    row("證據連結有效率", lambda m: _frac(m["evidence_traceability"]["overall"]["link_level"]))
    row("無有效證據項目", lambda m: _frac(m["unsupported_items"]))
    row("僅研究者推論支持", lambda m: _frac(m["researcher_inference_only"]))
    row("跨階段一致性違規", lambda m: f"{_frac(m['cross_stage_consistency'])}（{m['cross_stage_consistency']['mode']}）")
    row("代理 abstain 次數", lambda m: str(m["abstention"]["agent_run_abstain"]))
    row("升級人工／人工決策", lambda m: f"{m['human_intervention']['escalations']}／"
                                 f"{m['human_intervention']['human_decisions']}")
    row("QC 退回代理", lambda m: str(m["human_intervention"]["returns_to_domain_agent"]))
    row("完成狀態", lambda m: f"{m['resources']['status']}／{m['resources']['phase']}")
    row("牆鐘時間 ms", lambda m: _v(m["resources"].get("wall_clock_ms"), 0))
    row("Token", lambda m: "null（OD-17，不估算）" if m["resources"].get("tokens_in") is None
        else str(m["resources"]["tokens_in"]))
    for key, title in (("A_vs_B1", "A vs B1：MAS 整體附加價值"), ("B1_vs_B2", "B1 vs B2：補充性跨階段記憶查詢")):
        comp = rep["comparisons"].get(key)
        if not comp:
            continue
        lines += ["", f"## {title}"]
        if "ablation_integrity" in comp:
            ab = comp["ablation_integrity"]
            lines.append(f"- 消融完整性：**{ab['status']}**")
            for c in ab["checks"]:
                if c["status"] != "pass":
                    lines.append(f"  - {c['id']}：{c['status']}｜{c['detail']}")
        _cross(lines, comp["cross_run"])
    lines += ["", "## 注意事項"] + [f"- {n}" for n in rep["notes"]]
    return "\n".join(lines) + "\n"


def write_report(rep: dict, out_dir) -> dict:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    jp, mp = out / "ab_report.json", out / "ab_report.md"
    write_json(jp, rep)
    mp.write_text(to_markdown(rep), encoding="utf-8")
    return {"json": str(jp), "markdown": str(mp), "status": rep["status"]}
