"""G4 three-ranking summary for RUN-20261119T014433-72601b (read-only, descriptive; no recommendation).

Reads the engine's `rankings` output (a JSON file given as argv[1]) and the DR names from the run's memory.sqlite
(opened read-only), and writes a Markdown table for the design team. It chooses no method and records nothing.
"""
import json
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
RUN = ROOT / "runs/TEST_G_INTERVIEW15/B1/RUN-20261119T014433-72601b"
OUT = ROOT / "runs/TEST_G_INTERVIEW15/G4_rankings_SUMMARY_RUN-20261119T014433-72601b.md"

rank = json.load(open(sys.argv[1], encoding="utf-8"))
rows = rank["rows"]
con = sqlite3.connect(f"file:{(RUN / 'memory.sqlite').as_posix()}?mode=ro", uri=True)
ver, req = con.execute("select version,payload from entries where key='stage2/requirements' "
                       "order by version desc limit 1").fetchone()
req = json.loads(req)
names = {r["requirement_id"]: (r.get("core_name") or r.get("core_solution_name") or r.get("requirement_text", "")[:30])
         for r in req["requirements"]}

by_m = sorted(rows, key=lambda r: r["multiplicative_rank"])


def top(key, n=5):
    return [r["requirement_id"] for r in sorted(rows, key=lambda r: r[key])][:n]


tm, tq, tp = top("multiplicative_rank"), top("qfd_only_rank"), top("weighted_additive_rank")
diffs = [abs(r["rank_difference_M_minus_P"]) for r in rows]
dq = [abs(r["rank_difference_QFDonly_minus_P"]) for r in rows]
L = [
    "# G4 三種排序摘要（RUN-20261119T014433-72601b）", "",
    "**僅供描述，不是推薦。** 最終方法與設計取捨由設計團隊決定；本表不選方法。", "",
    f"- 有效 DR：{len(rows)} 個（stage2/requirements v{ver}）。權重：SOC 三項各 1/3、α=β=0.5（開發測試參數，不是正式案例權重）。",
    "- 重要度 k 為 AI 估計（24 筆採用候選，UR21 為 Claude 起草的 2 分）；SOC 評分為 AI 候選，錨點尚未核定。結果只能當開發試行的測試結果。", "",
    "## 前五名", "",
    "| 排序 | 前五名（由高到低） |", "|---|---|",
    f"| 乘法 M（v0.10.7 主要排序） | {' > '.join(tm)} |",
    f"| 加權相加 P（敏感度參考） | {' > '.join(tp)} |",
    f"| 只看 QFD | {' > '.join(tq)} |", "",
    f"前五名集合相同：M 與 P {'是' if set(tm) == set(tp) else '否'}；M 與只看 QFD {'是' if set(tm) == set(tq) else '否'}。",
    f"名次差（M 減 P）的絕對值：最大 {max(diffs)}，平均 {sum(diffs) / len(diffs):.1f}；"
    f"（只看 QFD 減 P）最大 {max(dq)}，平均 {sum(dq) / len(dq):.1f}。", "",
    "## 全部 DR（依乘法 M 名次）", "",
    "| M 名次 | DR | 核心名稱 | M 聯合強度 | P 名次 | 只看 QFD 名次 | QFD 正規化 q | SOC 加權 s |",
    "|---|---|---|---|---|---|---|---|",
]
for r in by_m:
    rid = r["requirement_id"]
    L.append(f"| {r['multiplicative_rank']} | {rid} | {names.get(rid, '')} | "
             f"{r['step12_multiplicative_joint_strength']:.3f} | {r['weighted_additive_rank']} | {r['qfd_only_rank']} | "
             f"{r['qfd_normalized']:.3f} | {r['soc_weighted']:.3f} |")
L += ["", "強制覆核標記（低名次不會移除強制要求）：DR09 安全與隱私、DR14 隱私、DR21 隱私、DR23 無障礙；尚未另行覆核。", ""]
OUT.write_text("\n".join(L) + "\n", encoding="utf-8", newline="\n")
print(OUT)
print("top5 M:", tm, "| P:", tp, "| QFD-only:", tq)
print("max |M-P|:", max(diffs), "| max |QFD-P|:", max(dq))
