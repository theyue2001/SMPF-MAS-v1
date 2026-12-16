#!/usr/bin/env python3
"""LLM usage ledger for an SMPF-MAS run (condition A or B1): calls, tokens, wall time. Read-only, DEVELOPMENT.

Why: the execution log keeps the agent calls and their time stamps but no token counts (the Claude Code subagent backend
has no per-call usage field). The tokens and the model time are in the headless session records (`--output-format
stream-json`) of the sessions that drove the run. This tool puts both side by side so that the two groups can be compared
later with the same method. It prints counts, ids, token numbers and seconds only - never content of any agent output or
evidence text - and writes nothing into a run.

  usage_ledger.py --label B1-F --run-dir <run dir> [--sessions s1.jsonl s2.jsonl ...] [--out ledger.json] [--md ledger.md]

Per run (execution_log.jsonl): events, agent calls by agent (agent_run), calls by task, backend calls, returns to a
domain agent, semantic QC calls, final-QC requests (BUD1), gate checks, human requests, first / last time stamp and the
wall-clock span. Per session record (stream-json): turns, API duration, session duration, cost as reported, tokens by
model (input, output, cache read, cache creation) and the subagent tasks (count, tokens, tool uses, duration; by type).
Wall-clock time of a run that waited for people is the span of the log; the sum of the session durations is the machine
time. Both are reported and neither is guessed from the other.
"""
from __future__ import annotations

import argparse
import collections
import datetime as dt
import json
from pathlib import Path


def _ts(s: str | None):
    try:
        return dt.datetime.fromisoformat(str(s).replace("Z", "+00:00"))
    except Exception:
        return None


def read_log(run_dir: Path) -> list[dict]:
    p = Path(run_dir) / "execution_log.jsonl"
    return [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines() if x.strip()]


def run_ledger(run_dir: Path) -> dict:
    log = read_log(run_dir)
    kinds = collections.Counter(e.get("event_type") for e in log)
    runs = [e for e in log if e.get("event_type") == "agent_run"]
    by_agent = collections.Counter(e.get("agent_id") for e in runs)
    by_task = collections.Counter(str((e.get("details") or {}).get("task") or (e.get("details") or {}).get("task_id", "?")).split("__")[0]
                                  if (e.get("details") or {}) else "?" for e in runs)
    times = [t for t in (_ts(e.get("ts")) for e in log) if t]
    first, last = (min(times), max(times)) if times else (None, None)
    by_gate_returns = collections.Counter(e.get("gate_id") for e in log if e.get("event_type") == "return_to_domain_agent")
    qc_runs = [e for e in runs if "quality" in str(e.get("agent_id"))]
    return {
        "run_id": log[0].get("run_id") if log else None,
        "condition_id": log[0].get("condition_id") if log else None,
        "events": len(log),
        "agent_calls_total": len(runs),
        "agent_calls_by_agent": dict(sorted(by_agent.items(), key=lambda kv: str(kv[0]))),
        "agent_calls_by_task": dict(sorted(by_task.items())),
        "backend_calls": kinds.get("backend_call", 0),
        "semantic_qc_calls": len(qc_runs),
        "returns_to_domain_agent": dict(sorted(by_gate_returns.items(), key=lambda kv: str(kv[0]))),
        "gate_checks": kinds.get("gate_check", 0),
        "final_qc_requested": kinds.get("final_qc_requested", 0),
        "human_requests_opened": kinds.get("human_request_opened", 0),
        "escalations_to_human": kinds.get("escalate_to_human", 0),
        "first_event": first.isoformat() if first else None,
        "last_event": last.isoformat() if last else None,
        "wall_clock_seconds": round((last - first).total_seconds(), 1) if first else None,
        "token_fields_in_log": "none (the log has no token field; see the session records)",
    }


def session_ledger(path: Path) -> dict:
    out = {"file": Path(path).name, "turns": 0, "duration_ms": 0, "duration_api_ms": 0, "cost_usd_reported": 0.0,
           "tokens_by_model": {}, "subagents": {"count": 0, "total_tokens": 0, "tool_uses": 0, "duration_ms": 0, "by_type": {}},
           "results": 0}
    types: dict = {}
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            o = json.loads(line)
        except ValueError:
            continue
        t, st = o.get("type"), o.get("subtype")
        if t == "result":
            out["results"] += 1
            out["turns"] += int(o.get("num_turns") or 0)
            out["duration_ms"] += int(o.get("duration_ms") or 0)
            out["duration_api_ms"] += int(o.get("duration_api_ms") or 0)
            out["cost_usd_reported"] += float(o.get("total_cost_usd") or 0)
            for m, u in (o.get("modelUsage") or {}).items():
                d = out["tokens_by_model"].setdefault(m, {"input": 0, "output": 0, "cache_read": 0, "cache_creation": 0})
                d["input"] += int(u.get("inputTokens") or 0)
                d["output"] += int(u.get("outputTokens") or 0)
                d["cache_read"] += int(u.get("cacheReadInputTokens") or 0)
                d["cache_creation"] += int(u.get("cacheCreationInputTokens") or 0)
            for ty, n in ((o.get("subagent_stats") or {}).get("by_type") or {}).items():
                types[ty] = types.get(ty, 0) + int(n)
        elif t == "system" and st == "task_notification":
            u = o.get("usage") or {}
            s = out["subagents"]
            s["count"] += 1
            s["total_tokens"] += int(u.get("total_tokens") or 0)
            s["tool_uses"] += int(u.get("tool_uses") or 0)
            s["duration_ms"] += int(u.get("duration_ms") or 0)
    out["subagents"]["by_type"] = types
    out["cost_usd_reported"] = round(out["cost_usd_reported"], 4)
    return out


def combine(sessions: list[dict]) -> dict:
    tot = {"sessions": len(sessions), "turns": 0, "duration_s": 0.0, "duration_api_s": 0.0, "cost_usd_reported": 0.0,
           "tokens_by_model": {}, "subagent_tasks": 0, "subagent_total_tokens": 0, "subagent_tool_uses": 0,
           "subagent_duration_s": 0.0, "subagents_by_type": {}}
    for s in sessions:
        tot["turns"] += s["turns"]
        tot["duration_s"] += s["duration_ms"] / 1000
        tot["duration_api_s"] += s["duration_api_ms"] / 1000
        tot["cost_usd_reported"] += s["cost_usd_reported"]
        for m, u in s["tokens_by_model"].items():
            d = tot["tokens_by_model"].setdefault(m, {"input": 0, "output": 0, "cache_read": 0, "cache_creation": 0})
            for k in d:
                d[k] += u[k]
        sa = s["subagents"]
        tot["subagent_tasks"] += sa["count"]
        tot["subagent_total_tokens"] += sa["total_tokens"]
        tot["subagent_tool_uses"] += sa["tool_uses"]
        tot["subagent_duration_s"] += sa["duration_ms"] / 1000
        for ty, n in sa["by_type"].items():
            tot["subagents_by_type"][ty] = tot["subagents_by_type"].get(ty, 0) + n
    for k in ("duration_s", "duration_api_s", "subagent_duration_s", "cost_usd_reported"):
        tot[k] = round(tot[k], 1 if k != "cost_usd_reported" else 4)
    return tot


def markdown(ledger: dict) -> str:
    r, s = ledger.get("run") or {}, ledger.get("sessions_total") or {}
    L = [f"# LLM 使用量紀錄｜{ledger['label']}", "",
         f"- 產生時間：{ledger['generated_at']}（唯讀；只列次數、代號、token 數與秒數，不含任何內容）", ""]
    if r:
        L += ["## 執行紀錄（execution_log）", "",
              f"- run：{r['run_id']}（條件 {r['condition_id']}）；事件 {r['events']}；代理呼叫 {r['agent_calls_total']}（語意 QC {r['semantic_qc_calls']}）；後端呼叫 {r['backend_calls']}",
              f"- 閘門檢查 {r['gate_checks']}；人工請求 {r['human_requests_opened']}；升級真人 {r['escalations_to_human']}；最終 QC 補做 {r['final_qc_requested']}",
              f"- 退回領域代理：{json.dumps(r['returns_to_domain_agent'], ensure_ascii=False)}",
              f"- 各代理呼叫數：{json.dumps(r['agent_calls_by_agent'], ensure_ascii=False)}",
              f"- 首／末事件：{r['first_event']} → {r['last_event']}（牆鐘跨度 {r['wall_clock_seconds']} 秒；含等待真人的時間）", ""]
    if s:
        L += ["## 工作階段紀錄（stream-json）", "",
              f"- 階段數 {s['sessions']}；回合 {s['turns']}；階段時間合計 {s['duration_s']} 秒；API 時間合計 {s['duration_api_s']} 秒；回報費用 {s['cost_usd_reported']} USD",
              f"- 子代理任務 {s['subagent_tasks']}（依類型 {json.dumps(s['subagents_by_type'], ensure_ascii=False)}）；其 token {s['subagent_total_tokens']}；工具呼叫 {s['subagent_tool_uses']}；時間 {s['subagent_duration_s']} 秒",
              "", "| 模型 | 輸入 | 輸出 | 快取讀 | 快取寫 |", "|---|---|---|---|---|"]
        for m, u in sorted(s["tokens_by_model"].items()):
            L.append(f"| {m} | {u['input']} | {u['output']} | {u['cache_read']} | {u['cache_creation']} |")
        L.append("")
    L += ["## 限制", "- execution_log 沒有 token 欄位；token 只來自本次驅動該 run 的 headless 工作階段紀錄，若有其他未列入的工作階段則不含。",
          "- 兩組要比較時請以相同方法（同樣列入驅動該組的全部工作階段）產生此表。"]
    return "\n".join(L) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--label", required=True)
    ap.add_argument("--run-dir", type=Path)
    ap.add_argument("--sessions", nargs="*", type=Path, default=[])
    ap.add_argument("--out", type=Path)
    ap.add_argument("--md", type=Path)
    a = ap.parse_args(argv)
    ledger = {"label": a.label, "generated_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
              "run": run_ledger(a.run_dir) if a.run_dir else None,
              "sessions": [session_ledger(p) for p in a.sessions]}
    ledger["sessions_total"] = combine(ledger["sessions"]) if ledger["sessions"] else None
    if a.out:
        a.out.write_text(json.dumps(ledger, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    if a.md:
        a.md.write_text(markdown(ledger), encoding="utf-8")
    print(f"ledger {a.label}: agent calls {(ledger['run'] or {}).get('agent_calls_total')}, sessions {len(ledger['sessions'])}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
