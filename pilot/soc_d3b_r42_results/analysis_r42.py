"""Round-42 D3-B result analysis (read-only: no LLM, no engine import, no run write).

Every number in docs/SOC_PILOT_D3B_RESULTS_R42_20261112.md comes from here (ANALYSIS_R42.json). It reads the single D3-B
output (pilot/d3b/run1/output.json), the packet copy, EVALUATION.json, the R42 criteria, the v0.3.1 checker, the analyst
coding (v0.3, not independent) and the stored earlier candidates (Case C attempt 1, Case D attempts 1 and 2).

Nothing here approves a score, a rule or a gate; a rating is never produced or changed. ``main`` is the only writer and
writes only pilot/d3b/ANALYSIS_R42.json.
"""
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PILOT = os.path.dirname(HERE)
V031 = os.path.join(PILOT, "soc_proto_v0.3.1_candidate")
R41 = os.path.join(PILOT, "soc_decision_r41")
D3B = os.path.join(PILOT, "d3b")
CRIT = os.path.join(PILOT, "soc_d3b_r42", "d3b_acceptance_criteria_R42_PILOT.json")
for _p in (R41, V031):
    sys.path.insert(0, _p)
import analysis_r41 as an41  # noqa: E402  (imports the v0.3 modules under their own names)
import check_v031 as chk  # noqa: E402

ladder = chk.ladder
DIMS = chk.DIMS
SHORT = chk.SHORT
GROUNDING = {"U": "evidence-grounded: user evidence plus appraisal of the DR text",
             "T": "theory-informed appraisal of the DR text under the SOP definition (the ladder needs no user evidence)",
             "N": "documented absence of the dimension's items in the DR's specific text (not an evidence finding)"}
ME_GROUNDING = "evidence-grounded: user goal_value evidence plus appraisal of the link"


def jl(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def norm(s):
    return re.sub(r"\s+", "", s or "")


def segments(text):
    """[(tag name, regex match, text before the tag since the previous tag)] for every [SOC-..] tag in a rationale."""
    out, pos = [], 0
    for m in chk.TAG_RE.finditer(text or ""):
        out.append((m.group(1), m, (text[pos:m.start()]).strip()))
        pos = m.end()
    return out


def split_ea(seg):
    """(EVIDENCE text, APPRAISAL text) of a segment; None where a label is missing."""
    i, j = seg.find("EVIDENCE:"), seg.find("APPRAISAL:")
    ev = seg[i + len("EVIDENCE:"):j].strip() if i >= 0 and j > i else (seg[i + len("EVIDENCE:"):].strip() if i >= 0 else None)
    ap = seg[j + len("APPRAISAL:"):].strip() if j >= 0 else None
    return ev, ap


ELLIPSIS = re.compile(r"…+|\.{3}")


def fragments(quote):
    """The pieces of a quote that the rater shortened with an ellipsis (a quote without one is one piece)."""
    return [p for p in ELLIPSIS.split(quote) if len(norm(p)) >= 2]


def quote_screen(seg, corpus):
    """Quoted spans of a segment and where each occurs verbatim (whitespace-insensitive). A span shortened with an ellipsis is
    verbatim when every piece occurs verbatim (``elided``). Reporting only: an unmatched span is a paraphrase or an error for a
    human to read, not proof of fabrication."""
    res = []
    for q in chk.QUOTE_RE.findall(seg):
        inner = q[1:-1]
        if len(norm(inner)) < 4:
            continue
        where = [name for name, text in corpus if norm(inner) in norm(text)]
        if where:
            res.append({"quote": inner, "found_in": where[:3], "verbatim": True, "elided": False})
            continue
        parts = fragments(inner)
        hit = [sorted({n for n, t in corpus if norm(p) in norm(t)}) for p in parts]
        if len(parts) >= 2 and all(hit):
            res.append({"quote": inner, "found_in": sorted({n for h in hit for n in h})[:3], "verbatim": True, "elided": True})
        else:
            res.append({"quote": inner, "found_in": [], "verbatim": False, "elided": False})
    return res


def corpus_of(packet, rid):
    inp = packet["inputs"]
    dr = next(r for r in inp["approved_requirements"] if r["requirement_id"] == rid)
    c = [("DR " + rid, dr["requirement_text"])]
    c += [("UR " + u["need_id"], u["text"] + " " + (u.get("ambiguity_note") or "")) for u in inp["linked_needs"]]
    c += [("evidence " + e["evidence_id"], e["text"]) for e in inp["evidence"]]
    return c


def categories(crit):
    mand = set(crit["mandatory_abstain_cells"])
    arg = set(crit["arguable_cells"])
    elig = set(crit["eligible_cells_informational"])
    return mand, arg, elig


def build_cells(output, packet, crit, legacy, case="C"):
    coding, cfg, adjs = chk.load_coding(case), chk.load_cfg(case), chk.load_adjudications()
    mand, arg, elig = categories(crit)
    asm = {a["requirement_id"]: a for a in output.get("assessments", [])}
    old = {a["requirement_id"]: a["ratings"] for a in legacy.get("assessments", [])}
    rows = []
    for dr in packet["inputs"]["approved_requirements"]:
        rid = dr["requirement_id"]
        a = asm.get(rid) or {}
        text = a.get("system_level_rationale") or ""
        tags = chk.parse_tags(text)
        segs = {name: (m, seg) for name, m, seg in segments(text)}
        corpus = corpus_of(packet, rid)
        for dim in DIMS:
            s = SHORT[dim]
            v = (a.get("ratings") or {}).get(dim)
            tag = tags.get(s)
            kv = (tag or {}).get("kv", {})
            coded_attrs = chk.attrs_from_coding(coding, cfg, rid, dim, adjs, case)
            coded_lv, coded_why = ladder.level(dim, coded_attrs)
            declared_lv = declared_why = None
            if tag and not tag["abstain"] and v is not None:
                declared_lv, declared_why = ladder.level(dim, chk.attrs_from_tag(cfg, rid, dim, tag, adjs, case))
            cell = f"{rid}:{s}"
            seg = segs.get(s, (None, ""))[1]
            ev_text, ap_text = split_ea(seg)
            basis = kv.get("basis")
            ids = chk._ids(kv) if kv else []
            row = {
                "cell": cell, "dr": rid, "dim": s, "rating": v, "dr_status": a.get("status"),
                "category": "mandatory_abstain" if cell in mand else ("arguable" if cell in arg else ("eligible" if cell in elig else "other")),
                "tag": ("abstain" if (tag and tag["abstain"]) else (kv if tag else None)),
                "abstain_reason": kv.get("reason") if tag and tag["abstain"] else None,
                "basis": basis, "ev_ids": ids,
                "ev_classes": {e: (cfg["evidence"].get(e) or {}).get("class") for e in ids},
                "declared_level": declared_lv, "coded_level_analyst": coded_lv, "coded_reason": coded_why,
                "legacy": (old.get(rid) or {}).get(dim),
                "labelled": {"EVIDENCE": ev_text is not None, "APPRAISAL": ap_text is not None},
                "evidence_text": ev_text, "appraisal_text": ap_text,
                "quotes": quote_screen(seg, corpus)}
            if v is not None:
                row["grounding"] = ME_GROUNDING if dim == "meaningfulness" else GROUNDING.get(basis, "undeclared")
                row["differs_from_analyst_level"] = None if coded_lv is None else (v != coded_lv)
            rows.append(row)
    return rows


def counts(rows):
    c = {"cells": len(rows), "rated": sum(1 for r in rows if r["rating"] is not None),
         "abstained": sum(1 for r in rows if r["rating"] is None)}
    c["by_dim"] = {d: {"rated": sum(1 for r in rows if r["dim"] == d and r["rating"] is not None),
                       "abstained": sum(1 for r in rows if r["dim"] == d and r["rating"] is None)} for d in ("C", "M", "Me")}
    c["by_category"] = {}
    for cat in ("mandatory_abstain", "arguable", "eligible", "other"):
        sub = [r for r in rows if r["category"] == cat]
        c["by_category"][cat] = {"cells": len(sub), "rated": sum(1 for r in sub if r["rating"] is not None),
                                 "abstained": sum(1 for r in sub if r["rating"] is None)}
    c["assessable_by_protocol"] = c["cells"] - c["by_category"]["mandatory_abstain"]["cells"]
    c["assessable_rated"] = sum(c["by_category"][k]["rated"] for k in ("arguable", "eligible", "other"))
    c["assessable_abstained"] = sum(c["by_category"][k]["abstained"] for k in ("arguable", "eligible", "other"))
    return c


def vs_legacy(rows):
    out = {"same": [], "rated_to_other_level": [], "abstain_to_rated": [], "rated_to_abstain": []}
    for r in rows:
        a, b = r["legacy"], r["rating"]
        if a == b:
            out["same"].append(r["cell"])
        elif a is not None and b is not None:
            out["rated_to_other_level"].append({"cell": r["cell"], "legacy": a, "d3b": b, "delta": b - a})
        elif a is None:
            out["abstain_to_rated"].append({"cell": r["cell"], "d3b": b})
        else:
            out["rated_to_abstain"].append({"cell": r["cell"], "legacy": a})
    out["counts"] = {k: len(v) for k, v in out.items()}
    return out


def meaningfulness_blockers(rows, packet):
    me = [r for r in rows if r["dim"] == "Me"]
    reasons = {}
    for r in me:
        if r["rating"] is None:
            reasons.setdefault(r["abstain_reason"] or "no_tag", []).append(r["dr"])
    complete = []
    for dr in packet["inputs"]["approved_requirements"]:
        rid = dr["requirement_id"]
        if all(r["rating"] is not None for r in rows if r["dr"] == rid):
            complete.append(rid)
    return {"me_rated": [r["dr"] for r in me if r["rating"] is not None], "me_abstained": [r["dr"] for r in me if r["rating"] is None],
            "abstain_reasons": reasons, "drs_with_all_three_dimensions_rated": complete,
            "dr09_me": next((r["rating"] for r in me if r["dr"] == "DR09"), "absent")}


def r2b_usage(rows):
    out = []
    for r in rows:
        if r["dim"] == "M" and isinstance(r["tag"], dict) and r["tag"].get("e") == "1":
            types = [c for c in r["tag"].get("types", "") if c in "abcd"]
            out.append({"cell": r["cell"], "rating": r["rating"], "efunc": r["tag"].get("efunc"), "with_a_to_d": bool(types),
                        "auto": r["tag"].get("auto") == "1"})
    return out


def r33_usage(rows):
    out = []
    for r in rows:
        if r["dim"] in ("C", "M") and isinstance(r["tag"], dict) and r["tag"].get("basis") == "N":
            want = ladder.FULL_CHECK["comprehensibility" if r["dim"] == "C" else "manageability"]
            got = {c for c in r["tag"].get("checked", "") if c in want}
            out.append({"cell": r["cell"], "rating": r["rating"], "checked": r["tag"].get("checked"), "checklist_complete": got >= want})
    return out


def labelling(rows):
    miss = [r["cell"] for r in rows if not (r["labelled"]["EVIDENCE"] and r["labelled"]["APPRAISAL"])]
    return {"cells_with_both_labels": len(rows) - len(miss), "cells_missing_a_label": miss}


def quotes_summary(rows):
    tot = sum(len(r["quotes"]) for r in rows)
    bad = [{"cell": r["cell"], "quote": q["quote"]} for r in rows for q in r["quotes"] if not q["verbatim"]]
    elided = sum(1 for r in rows for q in r["quotes"] if q.get("elided"))
    return {"quoted_spans": tot, "verbatim_in_packet": tot - len(bad), "of_which_shortened_with_an_ellipsis": elided,
            "not_found_verbatim": bad}


def h1_screen(rows, packet):
    """H1 screen of the rated comprehensibility and manageability cells: where the DR clauses quoted in the rationale sit relative
    to the passages the DR labels as provisional design assumptions. Reporting only (string positions; a human reads the cells)."""
    dr_text = {r["requirement_id"]: r["requirement_text"] for r in packet["inputs"]["approved_requirements"]}
    out = []
    for r in rows:
        if r["rating"] is None or r["dim"] == "Me":
            continue
        text = dr_text[r["dr"]]
        spans = an41.labelled_spans(text)
        inside, outside, unmatched = [], [], 0
        for q in r["quotes"]:
            if not any(n.startswith("DR ") for n in q["found_in"]):
                unmatched += 1
                continue
            pos = []
            for piece in fragments(q["quote"]):
                k = text.find(piece)
                if k >= 0:
                    pos.append(not any(a < k + len(piece) and k < b for a, b in spans))   # True: outside the labelled passages
            if not pos:
                unmatched += 1
            elif any(pos):
                outside.append(q["quote"])
            else:
                inside.append(q["quote"])
        out.append({"cell": r["cell"], "dr_quotes_outside_labels": len(outside), "dr_quotes_inside_labels": inside,
                    "quotes_not_located_in_the_dr_text": unmatched,
                    "needs_human_reading": not outside})
    return out


def low_levels(rows):
    return [{"cell": r["cell"], "rating": r["rating"], "basis": r["basis"], "coded_reason": r["coded_reason"],
             "ev_ids": r["ev_ids"]} for r in rows if r["rating"] is not None and r["rating"] <= 3]


def cross_case(output, runs):
    adjs = chk.load_adjudications()
    runs2 = {k: runs[k] for k in ("C_a1", "D_a1", "D_a2")}
    runs2["C_d3b"] = {"case": "C", "output": output}
    groups = an41.seven_groups(runs2, adjs)
    brief = [{"id": g["id"], "label": g["label"], "cells": g["cells"], "within_run_spread": g["within_run_spread"],
              "cross_run_range": g["cross_run_range"], "rated_and_abstained_mixed_in_a_run": g["rated_and_abstained_mixed_in_a_run"]}
             for g in groups]
    d_findings = {k: chk.summarize(chk.check_output(runs[k]["output"], "D")) for k in ("D_a1", "D_a2")}
    return {"groups": brief, "d_legacy_checker_summary": d_findings,
            "labelled_dr_share": an41.labelling_stats()}


def g3_view(rows, packet, evaluation):
    cfg_weights = packet["inputs"].get("approved_soc_weights_readonly")
    abst_drs = sorted({r["dr"] for r in rows if r["rating"] is None})
    return {"soc_weights_recorded": cfg_weights is not None, "drs_with_any_null_dimension": abst_drs,
            "n_drs_with_any_null_dimension": len(abst_drs),
            "engine_rules_read": ["SOC_WEIGHTS_NOT_APPROVED (blocked, needs a recorded case-specific approval)",
                                  "SOC_ABSTAIN (escalate, per abstained DR; revise or explicitly not evaluate; OD-4 needs a full G2 return)",
                                  "SOC_RATING_MISSING (escalate, null dimension with a status other than abstain)",
                                  "SOC_CANDIDATE_APPROVAL (escalate, waivable; every proposed candidate needs a reviewer under policy all_candidates)",
                                  "CALC_STALE (blocked; the fixed SOC calculation needs every dimension of every DR)"],
            "would_g3_be_blocked_under_existing_rules": True if (cfg_weights is None or abst_drs) else None}


def register(res, output):
    """The provisional record, kept apart from every approved research output: ratings as candidates, plus every unresolved
    disagreement (rater vs analyst coding, arguable cells, the agent's own uncertainties, unverified quotes, H1 reading)."""
    cells = {}
    for r in res["cells"]:
        cells[r["cell"]] = {"rating": r["rating"], "state": "provisional_candidate" if r["rating"] is not None else "abstained",
                            "category": r["category"], "basis": r["basis"], "abstain_reason": r["abstain_reason"],
                            "approved": False, "promoted_to_official_record": False}
    f = res["checker_findings"]
    return {
        "status": "PROVISIONAL CANDIDATE RECORD (D3-B, round 42). Not approved; not promoted into any run or case record; not an official research output. "
                  "G3 is not declared passed; the protocol is not frozen; DR09 meaningfulness is unresolved.",
        "cells": cells,
        "unresolved_disagreements": {
            "rater_vs_analyst_coding_attributes": [x for x in f if x["rule"] == "R-AUDIT"],
            "rater_level_differs_from_analyst_level": [r["cell"] for r in res["cells"] if r.get("differs_from_analyst_level")],
            "arguable_cells": {r["cell"]: r["rating"] for r in res["cells"] if r["category"] == "arguable"},
            "agent_uncertainties": output.get("uncertainties", []), "agent_conflicts": output.get("conflicts", []),
            "quotes_not_found_verbatim": res["quote_screen"]["not_found_verbatim"],
            "h1_cells_needing_human_reading": [x["cell"] for x in res["h1_screen"] if x["needs_human_reading"]],
            "r2b_uses_and_warnings": {"uses": res["r2b_usage"], "warnings": [x for x in f if x["rule"] in ("R-R2B-CITE", "R-R2B-DEMAND")]},
            "r33_audit": {"level2_cells": res["r33_usage"], "warnings": [x for x in f if x["rule"] == "R-CHECKED-AUDIT"]}}}


def compute(d3b_dir=D3B, crit_path=CRIT, runs=None):
    output = jl(os.path.join(d3b_dir, "run1", "output.json"))
    packet = jl(os.path.join(d3b_dir, "run1", "task.json"))
    crit = jl(crit_path)
    runs = runs or an41.load_runs()
    ev_path = os.path.join(d3b_dir, "EVALUATION.json")
    evaluation = jl(ev_path) if os.path.exists(ev_path) else None
    rows = build_cells(output, packet, crit, runs["C_a1"]["output"])
    return {
        "status": {"stage": "analysis of ONE isolated D3-B run (provisional; candidate record; nothing approved or promoted)",
                   "g3_declared_passed": False, "frozen": False},
        "verdict": (evaluation or {}).get("verdict"), "failed": (evaluation or {}).get("failed"),
        "output_meta": {"top_status": output.get("status"), "n_uncertainties": len(output.get("uncertainties", [])),
                        "n_conflicts": len(output.get("conflicts", [])), "meta": output.get("_meta")},
        "checker_summary": chk.summarize(chk.check_output(output, "C")), "checker_findings": chk.check_output(output, "C"),
        "counts": counts(rows), "cells": rows, "vs_previous_c_pilot": vs_legacy(rows),
        "meaningfulness": meaningfulness_blockers(rows, packet), "r2b_usage": r2b_usage(rows), "r33_usage": r33_usage(rows),
        "labelling": labelling(rows), "quote_screen": quotes_summary(rows), "h1_screen": h1_screen(rows, packet),
        "low_levels": low_levels(rows),
        "cross_case": cross_case(output, runs), "g3": g3_view(rows, packet, evaluation)}


def _md(s, n=None):
    s = re.sub(r"\s+", " ", str(s if s is not None else "")).replace("|", "／").strip()
    return s if not n or len(s) <= n else s[:n].rstrip() + "…"


def render_tables(res):
    """Markdown tables for the report, generated from the analysis (so the report's numbers cannot drift from it)."""
    rows = res["cells"]
    by = {(r["dr"], r["dim"]): r for r in rows}
    drs = sorted({r["dr"] for r in rows})

    def cellv(r):
        if r["rating"] is not None:
            return str(r["rating"])
        return "棄權" + (f"（{r['abstain_reason']}）" if r["abstain_reason"] else "")
    t1 = ["| DR | 可理解性 | 可管理性 | 意義感 | DR 狀態 | 前次 C 試行（C／M／Me） |", "|---|---|---|---|---|---|"]
    for d in drs:
        leg = "／".join("棄" if by[(d, s)]["legacy"] is None else str(by[(d, s)]["legacy"]) for s in ("C", "M", "Me"))
        t1.append(f"| {d} | {cellv(by[(d, 'C')])} | {cellv(by[(d, 'M')])} | {cellv(by[(d, 'Me')])} | {by[(d, 'C')]['dr_status']} | {leg} |")
    t2 = ["| 格 | 級別 | 依據 | 宣告準則（tag） | 引用證據（類別） | 依據性質 | 理由摘要（APPRAISAL） |", "|---|---|---|---|---|---|---|"]
    for r in rows:
        if r["rating"] is None:
            continue
        tag = " ".join(f"{k}={v}" for k, v in (r["tag"] or {}).items() if k not in ("ev",)) if isinstance(r["tag"], dict) else ""
        evs = "、".join(f"{e}（{r['ev_classes'].get(e)}）" for e in r["ev_ids"]) or "無"
        t2.append(f"| {r['cell']} | {r['rating']} | {r['basis']} | {_md(tag, 120)} | {_md(evs, 80)} | {_md(r['grounding'], 60)} | {_md(r['appraisal_text'], 180)} |")
    t3 = ["| 格 | 前次 C 試行 | D3-B | 差 |", "|---|---|---|---|"]
    v = res["vs_previous_c_pilot"]
    for x in v["rated_to_other_level"]:
        t3.append(f"| {x['cell']} | {x['legacy']} | {x['d3b']} | {x['delta']:+d} |")
    for x in v["abstain_to_rated"]:
        t3.append(f"| {x['cell']} | 棄權 | {x['d3b']} | — |")
    for x in v["rated_to_abstain"]:
        t3.append(f"| {x['cell']} | {x['legacy']} | 棄權 | — |")
    return {"cells": "\n".join(t1), "rated_justification": "\n".join(t2), "vs_legacy": "\n".join(t3)}


def main():
    res = compute()
    with open(os.path.join(D3B, "ANALYSIS_R42.json"), "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=1)
    tabs = render_tables(res)
    with open(os.path.join(D3B, "ANALYSIS_R42_tables.md"), "w", encoding="utf-8") as f:
        for k, v in tabs.items():
            f.write(f"## {k}\n\n{v}\n\n")
    with open(os.path.join(D3B, "PROVISIONAL_REGISTER_R42.json"), "w", encoding="utf-8") as f:
        json.dump(register(res, jl(os.path.join(D3B, "run1", "output.json"))), f, ensure_ascii=False, indent=1)
    print(json.dumps({"verdict": res["verdict"], "counts": res["counts"]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
