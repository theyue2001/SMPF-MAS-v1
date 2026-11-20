"""G2 importance review draft for RUN-20261119T014433-72601b (read-only; records nothing in the run).

Reads the AI importance candidates (stage2/importance, opened read-only), writes
  runs/TEST_G_INTERVIEW15/G2_importance_review_draft_RUN-20261119T014433-72601b.json   (importance_review payload)
  runs/TEST_G_INTERVIEW15/G2_importance_review_TABLE_RUN-20261119T014433-72601b.md     (what the researcher reviews)
The draft ADOPTS the AI candidates (action 'accept') for every UR that has a usable one. It is a default for the
researcher to edit: change an entry to {"need_id", "action": "override", "score": 1-5, "note": "reason"} to decide
otherwise. UR with no usable candidate (an abstain) is left out: its score is the researcher's own decision.
"""
import json
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
RUN = ROOT / "runs/TEST_G_INTERVIEW15/B1/RUN-20261119T014433-72601b"
OUT_JSON = ROOT / "runs/TEST_G_INTERVIEW15/G2_importance_review_draft_RUN-20261119T014433-72601b.json"
OUT_MD = ROOT / "runs/TEST_G_INTERVIEW15/G2_importance_review_TABLE_RUN-20261119T014433-72601b.md"

con = sqlite3.connect(f"file:{(RUN / 'memory.sqlite').as_posix()}?mode=ro", uri=True)


def latest(key):
    row = con.execute("select version,payload from entries where key=? order by version desc limit 1", (key,)).fetchone()
    return row[0], json.loads(row[1])


iv, imp = latest("stage2/importance")
nv, needs_env = latest("stage1/needs")
needs = {n["need_id"]: n for n in needs_env["needs"]}
props = {p["need_id"]: p for p in imp["proposals"]}

# A UR the AI abstained on. The researcher delegated the judgement to Claude (2026-11-19: "你直接幫我評估就好"); it is
# written as an override whose note says it is Claude's draft judgement that the researcher adopts by submitting.
# The score follows the candidate rubric anchors and the AI's own candidates for similar single-source preferences.
OVERRIDES = {
    "UR21": (2, "代理棄權（只有一句偏好）。研究者委託 Claude 評估（2026-11-19），本分數是 Claude 依 rubric 起草的判斷，"
                "研究者送出即採用：S03-0018 只有一句，把『簡單可愛』當持續使用的條件；僅 S03 一人、屬外觀偏好、"
                "未顯示影響任務或目標，依錨點 2（錦上添花），與 AI 對同為單一受訪者偏好的 UR13、UR19 的候選分數一致。"
                "rubric 尚未核定。"),
}

items, rows, left_out = [], [], []
for nid in sorted(props):
    p = props[nid]
    short = needs[nid]["text"]
    short = short if len(short) <= 46 else short[:46] + "…"
    if nid in OVERRIDES:
        score, note = OVERRIDES[nid]
        items.append({"need_id": nid, "action": "override", "score": score, "note": note})
        rows.append((nid, short, f"{score}（覆寫）", "棄權；Claude 起草", note))
        continue
    if p["status"] == "abstain" or p.get("candidate_score") is None:
        left_out.append(nid)
        rows.append((nid, short, "—", "棄權", p.get("uncertainty_note") or ""))
        continue
    items.append({"need_id": nid, "action": "accept"})
    rows.append((nid, short, str(p["candidate_score"]),
                 "提議" if p["status"] == "proposed" else "待覆核", p.get("uncertainty_note") or ""))

with open(OUT_JSON, "w", encoding="utf-8", newline="\n") as f:
    json.dump({"importance_review": items}, f, ensure_ascii=False, indent=2)
    f.write("\n")

dist = {}
for r in rows:
    dist[r[2]] = dist.get(r[2], 0) + 1
lines = [
    "# G2 重要度候選：審閱表（RUN-20261119T014433-72601b）", "",
    f"來源：`stage2/importance` v{iv}（需求結構化代理的 AI 估計，rubric 為候選、尚未核定）｜對象：`stage1/needs` v{nv}", "",
    "**這些分數是 AI 估計，不是受訪者的重要度。** 採用（accept）後，k 的來源標為 `ai_estimate`、審閱狀態標為 `human_accepted`，",
    "匯出檔會保留這個標示。想改某一筆，把草稿中該筆改成 `{\"need_id\": \"URxx\", \"action\": \"override\", \"score\": 1–5, \"note\": \"理由\"}`。",
    "UR21 代理棄權，依你的委託由 Claude 起草為覆寫 2 分；理由寫在該筆的 note，紀錄中會標明是 Claude 起草、研究者採用。", "",
    f"分數分布：{', '.join(f'{k}：{v} 筆' for k, v in sorted(dist.items()))}。", "",
    "| UR | 需求（節錄） | 候選分數 | 代理狀態 | 代理自述的不確定處 |", "|---|---|---|---|---|",
]
for nid, short, sc, st, note in rows:
    lines.append(f"| {nid} | {short} | {sc} | {st} | {note.replace('|', '／')} |")
lines += ["", "「待覆核」是代理自己標示有疑慮的（多為只有一位受訪者、或分數在兩級之間）；建議先看這幾筆。", ""]
if left_out:
    lines.append(f"**沒有候選、草稿未列入：{', '.join(left_out)}。** 這筆的分數由你自己決定（給 1–5 分與理由，或決定不評估）。")
with open(OUT_MD, "w", encoding="utf-8", newline="\n") as f:
    f.write("\n".join(lines) + "\n")
print("accept entries:", len(items), "| left out:", left_out)
print(OUT_JSON)
print(OUT_MD)
