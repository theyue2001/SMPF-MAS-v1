"""Quote-to-Evidence-ID attribution audit (engine 0.10.0, handbook v0.10.8, RD-V0108-20261121). Read-only.

For every QUOTE_SOURCE_MISATTRIBUTED issue a run's gate reports ever raised, this module

  1. keeps the HISTORY: each gate report (attempt) that carried the issue, with its resolution there (open / accepted)
     and the input version the gate checked; nothing is hidden or rewritten;
  2. VERIFIES the quotation against the original interview evidence with its own code path (no call into the gate's
     quote rule): the quoted text is searched verbatim (whitespace-insensitive) in every evidence item, and the evidence
     IDs the author cited in the quotation's own sentence are read;
  3. RE-CHECKS independently with the quality checker's own deterministic quote rule (csi.quote_findings) in the
     evidence-aware attribution that handbook v0.10.8 adopts, on exactly the stored output version the gate checked.

Verdicts:
  engine_false_positive   the quotation is verbatim in an evidence item the author cited in its own sentence; the
                          reported "misattribution" came from the CSI-0.1 24-character proximity window
  confirmed_misattribution the quotation is verbatim only in items the author did not cite: the output must be corrected
  quote_not_in_evidence   the quotation occurs in no evidence item

The attribution is CORRECTED (corrected_source_evidence_ids) only when the verification and the independent re-check
agree. The run, its outputs and its gate reports are never changed; the audit is written next to the run.
"""
from __future__ import annotations

import re
import unicodedata

from . import csi
from .util import now_iso, sha256_obj

SENTENCE_END = "。！？!?；;\n"
_PATH = re.compile(r"\.([A-Za-z_][A-Za-z0-9_]*)|\[(\d+)\]")
_MSG = re.compile(r"^(?P<path>\$[^:]*): 「(?P<quote>.*)」 is attributed to \[(?P<cited>[^\]]*)\] but occurs only in "
                  r"\[(?P<found>[^\]]*)\]", re.S)


def _n(text: str) -> str:
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", text or ""))


def _ids_in(text: str, all_ids) -> list:
    """Evidence IDs written in `text`, full or as a unique dash-tail (e.g. 'INT01-0034')."""
    tails: dict = {}
    for eid in all_ids:
        parts = eid.split("-")
        for k in range(len(parts)):
            t = "-".join(parts[k:])
            if "-" in t:
                tails.setdefault(t, set()).add(eid)
    out = set()
    for t, ids in sorted(tails.items(), key=lambda kv: -len(kv[0])):
        if len(ids) == 1 and re.search(rf"(?<![A-Za-z0-9_-]){re.escape(t)}(?![A-Za-z0-9_])", text):
            out |= ids
    return sorted(out)


def resolve(payload, path: str):
    node = payload
    for name, idx in _PATH.findall(path):
        try:
            node = node[name] if name else node[int(idx)]
        except (KeyError, IndexError, TypeError):
            return None
    return node


def _strings(node) -> list:
    if isinstance(node, str):
        return [node]
    if isinstance(node, dict):
        return [s for v in node.values() for s in _strings(v)]
    if isinstance(node, list):
        return [s for v in node for s in _strings(v)]
    return []


def sentence_of(text: str, quote: str) -> str | None:
    pos = text.find(f"「{quote}」")
    if pos < 0:
        return None
    end = pos + len(quote) + 2
    start = max(text.rfind(c, 0, pos) for c in SENTENCE_END) + 1
    stops = [i for i in (text.find(c, end) for c in SENTENCE_END) if i >= 0]
    return text[start:(min(stops) if stops else len(text))]


def verify_quote(quote: str, node_text: str | None, evidence: dict) -> dict:
    parts = [p for p in (_n(x) for x in re.split(r"…+|\.\.\.+|⋯+", quote)) if p]
    containing = sorted(eid for eid, e in evidence.items() if parts and all(p in _n(e.get("text")) for p in parts))
    sent = sentence_of(node_text, quote) if node_text else None
    cited = _ids_in(sent, list(evidence)) if sent else []
    if not containing:
        verdict = "quote_not_in_evidence"
    elif set(containing) & set(cited):
        verdict = "engine_false_positive"
    else:
        verdict = "confirmed_misattribution"
    return {"containing_evidence_ids": containing, "sentence": sent, "sentence_cited_ids": cited, "verdict": verdict}


def _parse(msg: str) -> dict | None:
    m = _MSG.match(msg or "")
    if not m:
        return None
    lst = lambda s: [x.strip().strip("'\"") for x in s.split(",") if x.strip()]  # noqa: E731
    return {"path": m.group("path"), "quote": m.group("quote"), "engine_cited": lst(m.group("cited")),
            "engine_found": lst(m.group("found"))}


def _superseded(view, g_of: str, issue_id: str, ref: dict | None, quote: str | None) -> dict | None:
    """Evidence that a quote issue raised on an older output version was corrected by a later one (read-only).
    None when it cannot be shown (the item then keeps its original status)."""
    if not ref or not quote:
        return None
    latest_out = view.latest_version(ref["key"]) or 0
    n = view.latest_version(f"gate/{g_of}/report") or 0
    if not latest_out or latest_out <= ref["version"] or not n:
        return None
    latest_rep = view.get(f"gate/{g_of}/report", n)
    still_listed = any(i.get("issue_id") == issue_id for i in latest_rep.get("issues") or [])
    payload = view.get(ref["key"], latest_out)
    still_in_output = any(f"「{quote}」" in t for t in _strings(payload))
    if still_listed or still_in_output:
        return None
    return {"raised_on_version": ref["version"], "latest_output_version": latest_out,
            "latest_gate_report_version": n, "issue_listed_in_latest_report": False,
            "quote_in_latest_output": False}


def audit(view, run_info: dict | None = None) -> dict:
    """Every historical QUOTE_SOURCE_MISATTRIBUTED issue of the run, verified and re-checked. `view` is read-only."""
    evidence = {e["evidence_id"]: e for e in view.get("input/evidence") or []}
    items: dict = {}
    for g in ("G1", "G2", "G3"):
        n = view.latest_version(f"gate/{g}/report") or 0
        for ver in range(1, n + 1):
            rep = view.get(f"gate/{g}/report", ver)
            for i in rep.get("issues") or []:
                if i.get("code") != "QUOTE_SOURCE_MISATTRIBUTED":
                    continue
                it = items.setdefault((g, i["issue_id"]), {
                    "gate": g, "issue_id": i["issue_id"], "subject": i["subject"], "message": i["message"],
                    "history": [], "input_refs": rep.get("input_refs") or {}})
                it["history"].append({"report_version": ver, "attempt": rep.get("attempt"),
                                      "checked_at": rep.get("checked_at"), "resolution": i.get("resolution"),
                                      "gate_decision": rep.get("decision")})
    out = []
    for (g, _), it in sorted(items.items(), key=lambda kv: (kv[0][0], kv[1]["subject"])):
        parsed = _parse(it["message"]) or {}
        rec = {k: it[k] for k in ("gate", "issue_id", "subject", "message", "history")}
        rec.update(parsed)
        # the output version the gate checked when it first raised the issue
        refs = it["input_refs"]
        candidates = [refs.get(k) for k in ("needs", "context_analysis", "importance", "requirements", "soc") if refs.get(k)]
        node_text, src = None, None
        for ref in candidates:
            payload = view.get(ref["key"], ref["version"])
            node = resolve(payload, parsed.get("path", "$")) if payload is not None else None
            texts = [t for t in _strings(node) if f"「{parsed.get('quote')}」" in t]
            if texts:
                node_text, src = texts[0], {"ref": ref, "payload": payload}
                break
        rec["output_ref"] = src["ref"] if src else None
        rec["verification"] = verify_quote(parsed.get("quote", ""), node_text, evidence) if parsed else \
            {"verdict": "unparseable_message"}
        recheck = None
        if src is not None:
            still = [f for f in csi.quote_findings(src["payload"], evidence, attribution=csi.ATTR_EVIDENCE)
                     if f[0] in ("QUOTE_SOURCE_MISATTRIBUTED", "QUOTE_NOT_IN_EVIDENCE")
                     and (f[4] or {}).get("quote") == parsed.get("quote")]
            recheck = {"rule": "csi.quote_findings attribution=evidence_aware (quality checker's quote rule, v0.10.8)",
                       "finding_present": bool(still), "findings": [f[2] for f in still]}
        rec["independent_recheck"] = recheck
        v = rec["verification"].get("verdict")
        agree = v == "engine_false_positive" and recheck is not None and not recheck["finding_present"]
        rec["correction"] = ({"engine_attributed_ids_before": parsed.get("engine_cited"),
                              "corrected_source_evidence_ids": sorted(set(rec["verification"]["containing_evidence_ids"])
                                                                      & set(rec["verification"]["sentence_cited_ids"])),
                              "output_text_changed": False,
                              "what_changed": "the engine's attribution (proximity window -> the citation group of the "
                                              "quotation's own sentence); the agent's text and evidence IDs were right"}
                             if agree else None)
        rec["status"] = ("verified_engine_false_positive" if agree else
                         "confirmed_misattribution_output_must_be_corrected" if v == "confirmed_misattribution" else
                         "unresolved_requires_review")
        rec["historically_waived"] = any(h["resolution"] == "waived_by_human" for h in rec["history"])
        # Round 9 (RD-R9-ROOTCAUSE): a historical issue raised on an OUTPUT VERSION that the gate then returned to its
        # domain agent is superseded when the latest version of that output no longer contains the quote and the gate's
        # latest report no longer lists the issue. The audit used to call such an item "must be corrected" although
        # the correction had already been made; the historical record itself is unchanged.
        rec["superseded"] = _superseded(view, g_of=rec["gate"], issue_id=rec["issue_id"], ref=rec["output_ref"],
                                        quote=parsed.get("quote"))
        if rec["superseded"] and rec["status"] == "confirmed_misattribution_output_must_be_corrected":
            rec["status"] = "superseded_corrected_by_gate_return"
        out.append(rec)
    summary = {}
    for r in out:
        summary[r["status"]] = summary.get(r["status"], 0) + 1
    res = {"schema": "smpf-attribution-audit/1", "audited_at": now_iso(), "run_id": (run_info or {}).get("run_id"),
           "case_id": (run_info or {}).get("case_id"), "items": out, "summary": summary,
           "rules": {"historical": "CSI-0.1 proximity window (24 characters)",
                     "current": "handbook v0.10.8 / CSI-0.2 R-A evidence-aware attribution"},
           "run_changed": False,
           "note": "Gate reports and outputs of the run are unchanged; the historical issues stay in the record. "
                   "A verified item is a corrected engine attribution, re-checked by the quality checker's own quote "
                   "rule; a confirmed misattribution must be corrected in the output by its responsible agent."}
    res["sha256"] = sha256_obj({k: res[k] for k in ("run_id", "items")})
    return res


def to_markdown(res: dict) -> str:
    st_zh = {"verified_engine_false_positive": "已驗證：引擎誤判（輸出正確）",
             "confirmed_misattribution_output_must_be_corrected": "確認錯植：輸出須由原代理更正",
             "superseded_corrected_by_gate_return": "已被取代：該輸出版本經 Gate 退回，後續版本已不含此引文（歷史紀錄保留）",
             "unresolved_requires_review": "未解決：需人工覆核"}
    lines = [f"# 引文出處稽核｜{res.get('case_id')}｜{res.get('run_id')}", "",
             f"- 稽核時間：{res['audited_at']}｜Run 未修改（唯讀）｜歷史規則：{res['rules']['historical']}；"
             f"現行規則：{res['rules']['current']}",
             "- 每筆先以獨立程式在原始訪談證據中逐字比對引文，再讀取作者在同一句標註的證據編號；"
             "之後以品質檢核代理自己的引文規則（證據感知歸屬）在同一份輸出版本上獨立重檢。兩者一致才更正歸屬。", "",
             "| Gate | 對象 | 引文 | 引擎原判 | 實際所在 | 作者同句標註 | 獨立重檢 | 歷史處理 | 結論 |",
             "|---|---|---|---|---|---|---|---|---|"]
    for r in res["items"]:
        v = r["verification"]
        hist = "→".join(f"v{h['report_version']}:{h['resolution']}" for h in r["history"])
        rc = r.get("independent_recheck") or {}
        lines.append(f"| {r['gate']} | {r['subject']} | 「{r.get('quote')}」 | {', '.join(r.get('engine_cited') or [])} | "
                     f"{', '.join(v.get('containing_evidence_ids') or [])} | {', '.join(v.get('sentence_cited_ids') or [])} | "
                     f"{'仍報告' if rc.get('finding_present') else '不再報告'} | {hist} | {st_zh.get(r['status'], r['status'])} |")
    lines += ["", "統計：" + "、".join(f"{st_zh.get(k, k)} {n}" for k, n in res["summary"].items())]
    return "\n".join(lines) + "\n"
