"""QC consistency and first-pass detection analysis (read-only, engine 0.4.7).

Researcher, round 14: "Analyze QC consistency and first-pass detection." This
module compares the semantic-QC reviews a run already stores; it writes nothing,
decides nothing and changes no gate rule.

- Reader: `ReadOnlyView` opens memory.sqlite with `mode=ro`, so no access rows
  are added (the engine's own views log every read). Safe on a live run.
- Unit of comparison: one checklist item (qc_scope.checklist_items) whose stored
  content (qc_scope.item_content) is byte-identical in both reviewed subjects.
  Only those pairs say something about the reviewer rather than about a revision.
- Full-review agreement (Q-2 ledgers, `scope == "full"` with verdict_by_item):
  agree (ok/ok, finding/finding, n.a./n.a.), raised_on_unchanged (ok -> finding),
  dropped_on_unchanged (finding -> ok), split into accepted_earlier (a person
  accepted that finding identity before the later review, which is told not to
  re-raise accepted findings) and not_accepted (reviewer variance).
- Impact vs full on the same subject version: does the later independent full
  review agree with the impact review on the items the impact review covered?
- Finding persistence (works for pre-0.4.5 records without a ledger too): for
  each finding, the next review whose subject still has that item unchanged -
  was it raised again, accepted, or silently not raised?
- First-pass detection: qc_rounds.track(...)["first_pass"] (definitions there).

Finding identity is the deterministic proxy of qc_rounds: (code, subject, cited
evidence IDs); the free text is not compared.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sqlite3
from itertools import combinations
from pathlib import Path

from . import qc_rounds, qc_scope, scoring, soc_review

SEMANTIC_KEYS = {"G1": "stage1/needs", "G2": "stage2/requirements", "G3": "stage3/soc"}


class ReadOnlyView:
    """get / latest_version over memory.sqlite opened read-only (no access rows)."""

    def __init__(self, run_dir):
        p = Path(run_dir) / "memory.sqlite"
        if not p.exists():
            raise FileNotFoundError(p)
        self.con = sqlite3.connect(f"file:{p.resolve().as_posix()}?mode=ro", uri=True)

    def latest_version(self, key):
        return self.con.execute("SELECT MAX(version) FROM entries WHERE key=?", (key,)).fetchone()[0]

    def get(self, key, version=None):
        version = version or self.latest_version(key)
        if version is None:
            return None
        row = self.con.execute("SELECT payload FROM entries WHERE key=? AND version=?", (key, version)).fetchone()
        return json.loads(row[0]) if row else None

    def close(self):
        self.con.close()


# ---------------------------------------------------------------- helpers
def _sig(obj) -> str:
    return hashlib.sha256(json.dumps(obj, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()[:16]


def _identity(f: dict) -> tuple:
    return (f.get("code"), f.get("subject"), tuple(sorted(f.get("evidence_ids") or [])))


def subject_payload(view, gate: str, sref: dict):
    """The payload as that review saw it (G3: candidates + bound human reviews, as quality._g3_subject)."""
    payload = view.get(sref["key"], sref["version"])
    if gate != "G3" or not sref.get("soc_review") or not isinstance(payload, dict):
        return payload
    upto = sref["soc_review"]["version"]
    entries = [(v, e) for v, e in soc_review.load_entries(view) if v <= upto]
    reviews = soc_review.current_reviews(entries, {"key": sref["key"], "version": sref["version"]})
    eff, _ = soc_review.overlay(payload.get("assessments") or [], reviews)
    for a in eff:
        hr = {d: reviews[(a.get("requirement_id"), d)][0] for d in scoring.SOC_DIMS
              if (a.get("requirement_id"), d) in reviews}
        if hr:
            a["human_reviews"] = hr
    return dict(payload, assessments=eff)


def load_reviews(view, gate: str) -> list[dict]:
    key = f"gate/{gate}/semantic_qc"
    out = []
    for v in range(1, (view.latest_version(key) or 0) + 1):
        q = view.get(key, v) or {}
        sref = q.get("subject_ref")
        cov = q.get("coverage") or {}
        kind = ("full" if q.get("scope") == "full" and cov.get("verdict_by_item") else
                "impact" if q.get("scope") == "impact" and cov.get("verdict_by_item") else
                "legacy" if q.get("status") == "completed" and "coverage" not in q else "other")
        out.append({"version": v, "status": q.get("status"), "scope": q.get("scope"), "kind": kind,
                    "trigger": q.get("trigger"), "subject_ref": sref, "findings": q.get("findings") or [],
                    "verdicts": cov.get("verdict_by_item") or {}, "prompt_version": q.get("prompt_version")})
    return out


def accepted_identities(view, gate: str) -> dict:
    """{(code without SEMANTIC_QC_, subject): first report version where a person accepted it}."""
    key, out = f"gate/{gate}/report", {}
    for v in range(1, (view.latest_version(key) or 0) + 1):
        for i in (view.get(key, v) or {}).get("issues") or []:
            if i.get("resolution") == "waived_by_human" and str(i.get("code", "")).startswith("SEMANTIC_QC_"):
                out.setdefault((i["code"][len("SEMANTIC_QC_"):], i.get("subject")), v)
    return out


def _content(gate, payload, item):
    return _sig(qc_scope.item_content(gate, payload, item))


# ---------------------------------------------------------------- analyses
def full_agreement(view, gate: str, reviews: list[dict], accepted: dict) -> dict:
    fulls = [r for r in reviews if r["kind"] == "full"]
    payloads = {r["version"]: subject_payload(view, gate, r["subject_ref"]) for r in fulls}
    pairs = []
    for a, b in combinations(fulls, 2):
        pa, pb = payloads[a["version"]], payloads[b["version"]]
        counts = {"comparable": 0, "agree_ok": 0, "agree_finding": 0, "agree_na": 0, "raised_on_unchanged": 0,
                  "dropped_accepted_earlier": 0, "dropped_not_accepted": 0, "other": 0, "changed_items": 0}
        events = []
        fb = {f.get("subject"): f for f in b["findings"]}
        fa = {f.get("subject"): f for f in a["findings"]}
        for item in sorted(set(a["verdicts"]) & set(b["verdicts"])):
            if _content(gate, pa, item) != _content(gate, pb, item):
                counts["changed_items"] += 1
                continue
            counts["comparable"] += 1
            va, vb = a["verdicts"][item], b["verdicts"][item]
            if va == vb:
                counts[{"ok": "agree_ok", "finding": "agree_finding"}.get(va, "agree_na")] += 1
            elif va == "ok" and vb == "finding":
                counts["raised_on_unchanged"] += 1
                f = fb.get(item) or {}
                events.append({"item": item, "change": "raised_on_unchanged", "code": f.get("code"),
                               "evidence_ids": f.get("evidence_ids")})
            elif va == "finding" and vb == "ok":
                f = fa.get(item) or {}
                acc = (f.get("code"), item) in accepted
                counts["dropped_accepted_earlier" if acc else "dropped_not_accepted"] += 1
                events.append({"item": item, "change": "dropped_accepted_earlier" if acc else "dropped_not_accepted",
                               "code": f.get("code")})
            else:
                counts["other"] += 1
                events.append({"item": item, "change": f"{va}->{vb}"})
        agree = counts["agree_ok"] + counts["agree_finding"] + counts["agree_na"]
        pairs.append({"a": a["version"], "b": b["version"], "a_subject": a["subject_ref"], "b_subject": b["subject_ref"],
                      "counts": counts, "agreement": round(agree / counts["comparable"], 3) if counts["comparable"] else None,
                      "events": events})
    tot = {k: sum(p["counts"][k] for p in pairs) for k in (pairs[0]["counts"] if pairs else {})}
    return {"full_reviews": [r["version"] for r in fulls], "pairs": pairs, "totals": tot}


def impact_vs_full(view, gate: str, reviews: list[dict]) -> list[dict]:
    out = []
    for imp in (r for r in reviews if r["kind"] == "impact"):
        full = next((r for r in reviews if r["kind"] == "full" and r["version"] > imp["version"]
                     and r["subject_ref"] == imp["subject_ref"]), None)
        if not full:
            continue
        rows = [{"item": i, "impact": imp["verdicts"][i], "full": full["verdicts"].get(i)}
                for i in sorted(imp["verdicts"])]
        out.append({"impact": imp["version"], "full": full["version"], "subject": imp["subject_ref"],
                    "items": len(rows), "agree": sum(r["impact"] == r["full"] for r in rows),
                    "disagree": [r for r in rows if r["impact"] != r["full"]],
                    "full_findings_outside_impact": sorted(f.get("subject") for f in full["findings"]
                                                           if f.get("subject") not in imp["verdicts"])})
    return out


def finding_persistence(view, gate: str, reviews: list[dict], accepted: dict) -> dict:
    """For every finding: the next completed review whose subject has the same item content."""
    done = [r for r in reviews if r["status"] == "completed" and r["subject_ref"]]
    payloads = {r["version"]: subject_payload(view, gate, r["subject_ref"]) for r in done}
    rows = []
    for i, r in enumerate(done):
        for f in r["findings"]:
            item = f.get("subject")
            base = qc_scope.item_content(gate, payloads[r["version"]], item)
            if base is None:
                rows.append({"review": r["version"], "item": item, "code": f.get("code"), "outcome": "item_not_mapped"})
                continue
            nxt, outcome = None, "no_later_review_on_unchanged_item"
            for later in done[i + 1:]:
                if later["kind"] == "impact" and item not in later["verdicts"]:
                    continue  # an impact review that did not cover the item says nothing about it
                if _sig(qc_scope.item_content(gate, payloads[later["version"]], item)) != _sig(base):
                    outcome = "item_changed_before_next_review"
                    break
                nxt = later
                same = [g for g in later["findings"] if g.get("subject") == item]
                if any(_identity(g) == _identity(f) for g in same):
                    outcome = "raised_again_same_identity"
                elif same:
                    outcome = "raised_again_other_identity"
                elif (f.get("code"), item) in accepted:
                    outcome = "not_raised_accepted_earlier"
                else:
                    outcome = "not_raised_not_accepted"
                break
            rows.append({"review": r["version"], "kind": r["kind"], "item": item, "code": f.get("code"),
                         "next_review": nxt["version"] if nxt else None, "outcome": outcome})
    summary = {}
    for row in rows:
        summary[row["outcome"]] = summary.get(row["outcome"], 0) + 1
    return {"rows": rows, "summary": summary}


def analyse(view, gate: str) -> dict:
    reviews = load_reviews(view, gate)
    accepted = accepted_identities(view, gate)
    tracked = qc_rounds.track(view, gate)
    fp = tracked.get("first_pass") or {}
    n_first, latent = fp.get("first_pass_findings") or 0, len(fp.get("latent_later") or [])
    return {
        "gate_id": gate,
        "reviews": [{k: r[k] for k in ("version", "status", "kind", "scope", "trigger", "subject_ref", "prompt_version")}
                    | {"findings": len(r["findings"])} for r in reviews],
        "full_agreement": full_agreement(view, gate, reviews, accepted),
        "impact_vs_full": impact_vs_full(view, gate, reviews),
        "finding_persistence": finding_persistence(view, gate, reviews, accepted),
        "first_pass": {"available": fp.get("available"), "first_pass_findings": n_first, "latent_later": latent,
                       "coverage_proxy": round(n_first / (n_first + latent), 3) if (n_first + latent) else None,
                       "latent": fp.get("latent_later") or []},
        "note": "Read-only analysis; it neither accepts nor waives any finding and changes no Stage Gate rule.",
    }


# ---------------------------------------------------------------- rendering / CLI
def render_markdown(case_label: str, results: list[dict]) -> str:
    L = [f"# QC 一致性與首輪偵測：{case_label}", "",
         "唯讀分析（`smpf_mas/qc_consistency.py`）。只比較「兩次審查看到的項目內容逐位元組相同」的情形；"
         "不接受、不豁免任何 finding，也不改 Stage Gate 規則。", ""]
    for r in results:
        g = r["gate_id"]
        kinds = {}
        for x in r["reviews"]:
            kinds[x["kind"]] = kinds.get(x["kind"], 0) + 1
        L += [f"## {g}", "", f"- QC 紀錄：{len(r['reviews'])} 筆（" +
              "、".join(f"{k} {v}" for k, v in sorted(kinds.items())) + "）"]
        fa = r["full_agreement"]
        if fa["pairs"]:
            t = fa["totals"]
            comp = t.get("comparable") or 0
            agree = t.get("agree_ok", 0) + t.get("agree_finding", 0) + t.get("agree_na", 0)
            L += ["", "### 完整審查之間的一致性（內容未變的項目）", "",
                  "| 配對 | 可比項目 | 一致 | 一致率 | 未變內容新提出 | 未變內容不再提出（已接受） | 未變內容不再提出（未接受） |",
                  "|---|---|---|---|---|---|---|"]
            for p in fa["pairs"]:
                c = p["counts"]
                L.append(f"| QC v{p['a']}（{p['a_subject']['version']}）→ v{p['b']}（{p['b_subject']['version']}） | "
                         f"{c['comparable']} | {c['agree_ok'] + c['agree_finding'] + c['agree_na']} | {p['agreement']} | "
                         f"{c['raised_on_unchanged']} | {c['dropped_accepted_earlier']} | {c['dropped_not_accepted']} |")
            L.append(f"| 合計 | {comp} | {agree} | {round(agree / comp, 3) if comp else '—'} | "
                     f"{t.get('raised_on_unchanged', 0)} | {t.get('dropped_accepted_earlier', 0)} | "
                     f"{t.get('dropped_not_accepted', 0)} |")
            ev = [(p["a"], p["b"], e) for p in fa["pairs"] for e in p["events"]]
            if ev:
                L += ["", "未變內容上的判定變化："]
                L += [f"- QC v{a} → v{b}：`{e['item']}` {e['change']}" + (f"（{e.get('code')}）" if e.get("code") else "")
                      for a, b, e in ev]
        else:
            L += ["- 沒有兩筆以上含逐項清單的完整審查，無法做逐項一致性比較。"]
        if r["impact_vs_full"]:
            L += ["", "### 部分範圍審查與其後完整審查（同一版本）", ""]
            for x in r["impact_vs_full"]:
                L.append(f"- QC v{x['impact']} → v{x['full']}（{x['subject']['key']} v{x['subject']['version']}）："
                         f"{x['agree']}/{x['items']} 項一致；完整審查在部分範圍之外另提："
                         f"{', '.join(x['full_findings_outside_impact']) or '無'}")
        fp = r["finding_persistence"]
        if fp["rows"]:
            L += ["", "### finding 的延續（下一次涵蓋該項目、且內容未變的審查）", ""]
            L += [f"- {k}：{v}" for k, v in sorted(fp["summary"].items())]
        f1 = r["first_pass"]
        if f1.get("available"):
            L += ["", "### 首輪偵測（代理指標，定義見 docs/QC_ROUNDS.md §4）", "",
                  f"- 首輪 finding {f1['first_pass_findings']}、潛伏 finding {f1['latent_later']}、"
                  f"首輪覆蓋率 {f1['coverage_proxy']}"]
        L.append("")
    return "\n".join(L)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m smpf_mas qc-consistency")
    ap.add_argument("run_dir")
    ap.add_argument("--gate", default="all", choices=["G1", "G2", "G3", "all"])
    ap.add_argument("--out")
    args = ap.parse_args(argv)
    view = ReadOnlyView(args.run_dir)
    try:
        gates = ["G1", "G2", "G3"] if args.gate == "all" else [args.gate]
        results = [analyse(view, g) for g in gates]
    finally:
        view.close()
    run_id = json.loads((Path(args.run_dir) / "run.json").read_text(encoding="utf-8")).get("run_id")
    if args.out:
        out = Path(args.out)
        out.mkdir(parents=True, exist_ok=True)
        (out / f"QC_consistency_{run_id}.json").write_text(json.dumps(results, ensure_ascii=False, indent=2) + "\n",
                                                           encoding="utf-8")
        (out / f"QC_consistency_{run_id}.md").write_text(render_markdown(run_id, results) + "\n", encoding="utf-8")
    print(json.dumps([{"gate_id": r["gate_id"], "full_agreement_totals": r["full_agreement"]["totals"],
                       "persistence": r["finding_persistence"]["summary"], "first_pass": {
                           k: r["first_pass"][k] for k in ("first_pass_findings", "latent_later", "coverage_proxy")}}
                      for r in results], ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
