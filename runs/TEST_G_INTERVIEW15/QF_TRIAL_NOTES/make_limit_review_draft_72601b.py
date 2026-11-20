"""Draft of the researcher's over-limit review (limit_review) for RUN-20261119T014433-72601b.

Read-only: reads stage1/needs (latest version), ur_details and the evidence from the run's memory.sqlite
(opened read-only), validates the draft with the engine's own limit_review.validate, and writes the draft file.
It records nothing in the run. The content is Claude's DRAFT judgement; the researcher decides by submitting it.

Re-run it when the stage-1 version changes (a limit review counts only for the exact UR set and version).
"""
import json
import re
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from smpf_mas import limit_review  # noqa: E402

RUN = ROOT / "runs/TEST_G_INTERVIEW15/B1/RUN-20261119T014433-72601b"
OUT = ROOT / "runs/TEST_G_INTERVIEW15/G1_limit_review_draft_RUN-20261119T014433-72601b.json"
P = "E-SRC-INT-"

con = sqlite3.connect(f"file:{(RUN / 'memory.sqlite').as_posix()}?mode=ro", uri=True)


def latest(key):
    row = con.execute("select version,payload from entries where key=? order by version desc limit 1", (key,)).fetchone()
    return row[0], json.loads(row[1])


ver, env = latest("stage1/needs")
_, excl = latest("workflow/exclusions")
_, evidence = latest("input/evidence")
evidence = evidence if isinstance(evidence, list) else evidence.get("items") or evidence.get("evidence")
excluded = set((excl or {}).get("G1", []))
needs = {n["need_id"]: n for n in env["needs"]}
active = [n for n in env["needs"] if n["need_id"] not in excluded]
det = {d["need_id"]: d for d in env["ur_details"]}
usable = {e["evidence_id"] for e in evidence}

# ---- per-UR content (Claude draft judgements; the researcher confirms by submitting) -----------------------------
# near: nearest active UR | diff: purpose/context/outcome | rep: representative direct evidence (own) | loss: what a merge loses
# scope: why the UR belongs to the case's research scope | gaps: known gaps beyond the computed ones | qnote: optional note
T = {
 "UR01": dict(near="UR03", diff=["purpose", "context"], rep="S01-0016",
   loss="併入 UR03 會失去『設計初期理解產品結構並自行判斷合理』這個只有 S01 提出的情境與結果，只剩泛稱的『知道起點與下一步』。",
   scope="設計初期確認產品結構與方向造成選擇與確認壓力，期待工具協助理解結構（S01-0015、S01-0016）；屬本案作業壓力與輔助工具期待。",
   gaps=[]),
 "UR02": dict(near="UR15", diff=["purpose", "outcome"], rep="S12-0015",
   loss="併入 UR15 會把『發想卡住需要刺激』和『發想太發散需要收斂』兩個方向相反的處境混為一項，Stage 2 無法分別回應。",
   scope="發想卡住並越想越焦慮是受訪者描述的作業壓力，期待工具提供靈感（S12-0015、S14-0015）；屬本案輔助工具期待。",
   gaps=[]),
 "UR03": dict(near="UR23", diff=["purpose", "outcome"], rep="S02-0024",
   loss="併入 UR23 會失去『知道從哪裡開始與下一步』與『早點啟動、減少拖延』的區別；S09-0019 表示知道自己因拖延而卡住、但仍會拖延，兩者可分別滿足。",
   scope="不知道怎麼開始造成反覆思考起點的時間損耗（S02-0024、S12-0016）；屬本案作業壓力與輔助工具期待。",
   gaps=[]),
 "UR04": dict(near="UR17", diff=["purpose", "outcome"], rep="S02-0015",
   loss="併入 UR17 會失去『事前把作業拆解並排成每日可執行進度』與『事後隨時掌握整體進度』的區別，前者是規劃、後者是監看。",
   scope="多個比賽與發表截止日並行時需要把作業排成可執行進度（S02-0015、S03-0015、S15-0015）；屬本案作業壓力與輔助工具期待。",
   gaps=[]),
 "UR05": dict(near="UR04", diff=["purpose", "outcome"], rep="S10-0015",
   loss="併入 UR04 會失去『事情多時決定先做什麼（優先順序與不做的後果）』與『把工作排成每天進度』的區別；且排序由誰決定的受訪者差異會被掩蓋。",
   scope="事情多、思緒亂時決定先做什麼造成心理負擔（S03-0015、S10-0015）；屬本案作業壓力與輔助工具期待。",
   gaps=["S05-0015、S10-0015、S10-0016 對由工具排序或由使用者決定意見不同，已記為受訪者差異衝突，需求文字同時涵蓋兩者。"]),
 "UR06": dict(near="UR07", diff=["purpose", "outcome"], rep="S05-0016",
   loss="UR06 與 UR07 是相反的提醒強度偏好（積極督促與陪伴不催稿），合併會抹掉衝突、使 Stage 2 只能選邊。",
   scope="受訪者期待在適當時間被提醒並促使完成，同時不增加負擔（S05-0015、S13-0015）；屬本案輔助工具期待。",
   gaps=["與 UR07 的提醒強度偏好相反，已記為受訪者差異衝突，G1 不選邊，處理方式屬 Stage 2 的設計決定。"]),
 "UR07": dict(near="UR06", diff=["purpose", "outcome"], rep="S13-0016",
   loss="併入 UR06 會把『被陪伴、情緒被安撫』縮成提醒頻率問題，失去情感面需求，也抹掉與 UR06 的衝突。",
   scope="趕工時情緒被安撫、被陪伴而非被催稿，屬受訪者對工具的情緒面期待（S13-0015、S10-0024、S13-0022）。",
   gaps=["與 UR06 的提醒強度偏好相反，已記為受訪者差異衝突，不選邊。"]),
 "UR08": dict(near="UR04", diff=["context", "outcome"], rep="S03-0016",
   loss="併入 UR04 會失去『做不完時調整份量並回顧、不對自己過度要求』這個發生在計畫落後之後的情境與情緒結果。",
   scope="做不完時調整計畫份量並回顧，是受訪者描述的作業壓力因應方式（S03-0016、S03-0017）。",
   gaps=["S03-0018『可以自由調整』沒有說明調整對象，已從本 UR 移除。"]),
 "UR09": dict(near="UR10", diff=["purpose", "outcome"], rep="S02-0016",
   loss="併入 UR10 會把『看見自己的進展而得到成就感與信心』（外在回饋）與『理解每一步的意義』（內在意義）混為一項。",
   scope="看見完成的小步驟與長期累積而得到成就感與信心（S02-0016、S13-0018）；比較時不陷入自我懷疑的部分是推論，已用〔推論〕標示。",
   gaps=["子面向 C（比較時不陷入自我懷疑）為推論（inferred）；UR 層級的 direct 只涵蓋子面向 A、B。",
         "與 UR11 的同儕可見性有衝突，已記為 real_conflict_keep_both。"],
   qnote="複合需求：研究者要求保留子面向 A、B、C 的各自證據與支持類型，Stage 2 覆蓋檢核須分別判斷。"),
 "UR10": dict(near="UR09", diff=["purpose", "outcome"], rep="S13-0016",
   loss="併入 UR09 會失去『理解每一步在做什麼、有什麼意義、找回投入理由』這個內在意義面向，只剩成就感與信心。",
   scope="理解每一步的意義以找回投入理由，是受訪者提出的動力需求（S13-0016）。",
   gaps=[]),
 "UR11": dict(near="UR09", diff=["purpose", "context"], rep="S07-0017",
   loss="併入 UR09 會把『看見同儕狀態、同在感』與『看見自己的進展』混為一項，並掩蓋兩者之間的真實衝突（同儕可見性可能加重比較焦慮）。",
   scope="看見同學朋友的狀態、分享進度而不覺得孤單（S07-0017）；知道別人也承受壓力的部分是推論，已用〔推論〕標示。",
   gaps=["子面向 B（知道別人也在承受壓力）為推論（inferred）；UR 層級的 direct 只涵蓋子面向 A。",
         "與 UR09 的衝突已記為 real_conflict_keep_both，Stage 2 須評估同儕可見性的負向影響。"],
   qnote="複合需求：子面向 A、B 保留各自證據與支持類型，Stage 2 覆蓋檢核須分別判斷。"),
 "UR12": dict(near="UR15", diff=["purpose", "context"], rep="S02-0022",
   loss="併入 UR15 會把『整理大量課業資料與檔案、節省時間』與『把自己發散的想法收斂成重點』混為一項；前者處理既有資料，後者處理發想。",
   scope="整理大量課業資料、不同格式檔案與提案內容耗時，期待工具協助（S02-0022、S14-0015）；屬本案輔助工具期待。",
   gaps=["候選 C23 同時對應 UR12 與 UR13，其唯一證據 S04-0022 是解法構想；C23 對應是否維持由研究者確認。"]),
 "UR13": dict(near="UR14", diff=["purpose", "context"], rep="S04-0016",
   loss="併入 UR14 會把『找到合適的工具』與『把建模、渲染等製作工作做出來』混為一項；前者是工具選擇，後者是製作結果。",
   scope="製作時間有限，期待工具協助找到匹配當下設計動作的 AI 工具（S04-0015、S04-0016）；屬本案輔助工具期待。",
   gaps=["S04-0022（整合所有設計工具的 app）是解法構想，已列為 Stage 2 構想，不作為需求依據。",
         "候選 C23 同時對應 UR12 與 UR13，其唯一證據 S04-0022 是解法構想；C23 對應是否維持由研究者確認。"]),
 "UR14": dict(near="UR13", diff=["purpose", "outcome"], rep="S09-0018",
   loss="併入 UR13 會失去『建模、實體模型、渲染與展板製作要如預期完成』這個製作結果面向，只剩工具查找。",
   scope="建模、渲染與展板製作占用大量時間、做不出來的挫折是設計系作業的主要壓力來源（S09-0018、S09-0015）。",
   gaps=["子面向 A 中的尺寸／公差／製程問題與做不出來的挫折，是由事件描述推得，沒有受訪者提出需求（語意 QC 發現 RESEARCHER_INFERENCE_AS_USER_VOICE，"
         "以豁免處理並記錄理由，未修訂標示）；UR 層級 direct 只涵蓋直接陳述的部分。",
         "A、B 是否應為獨立需求仍未定論，不以證據是否出現在同一句話或 UR 數量判斷；Stage 2 覆蓋檢核須分別判斷。"],
   qnote="複合需求：研究者 2026-11-19 決定本試行維持一項，子面向與各自證據分開保留。"),
 "UR15": dict(near="UR16", diff=["context", "purpose"], rep="S06-0016",
   loss="併入 UR16 會把『個人把發散想法收斂成重點』與『多方意見分歧時整理共識』混為一項，兩者情境不同（個人發想與多方協調）。",
   scope="發想太發散時把想法收斂成可討論的重點（S06-0016）；屬本案輔助工具期待。",
   gaps=[]),
 "UR16": dict(near="UR15", diff=["context", "purpose"], rep="S06-0024",
   loss="併入 UR15 會失去組員、老師或產學端意見分歧的多方協調情境與『減少無法達成共識的壓力』這個結果。",
   scope="組員、老師或產學端意見分歧時整理共識的壓力（S06-0024、S13-0008）；屬本案作業壓力與輔助工具期待。",
   gaps=[]),
 "UR17": dict(near="UR18", diff=["context", "purpose"], rep="S11-0015",
   loss="併入 UR18 會把個人進度與掌控感，和團隊分工與前置依賴混為一項；兩者情境不同，團隊情境另有他人延誤與不平衡感。",
   scope="隨時掌握整體進度並維持掌控感、不被任務淹沒（S11-0015、S10-0022）；屬本案作業壓力與輔助工具期待。",
   gaps=[]),
 "UR18": dict(near="UR17", diff=["context", "outcome"], rep="S15-0016",
   loss="併入 UR17 會失去團隊合作中『誰還沒完成、前置依賴、分配不均』這些只存在於多人情境的結果。",
   scope="團隊合作的分工與前置依賴造成時間被壓縮與不平衡感（S15-0016、S15-0024）；屬本案作業壓力。",
   gaps=["S05-0008 所指對象無法確定，只列為情境不明的證據，需求文字不寫入該擔心。"]),
 "UR19": dict(near="UR20", diff=["purpose", "outcome"], rep="S08-0017",
   loss="併入 UR20 會失去『資訊、進度與時程一眼看懂』這個形式（呈現）層面與其分類資訊，只剩操作面的簡單。",
   scope="資訊、進度與時程一眼看懂的呈現，是受訪者對輔助工具的期待（S08-0017、S11-0017）。",
   gaps=[]),
 "UR20": dict(near="UR19", diff=["purpose", "outcome"], rep="S04-0018",
   loss="併入 UR19 會失去『操作簡單、不需複雜指令』這個使用層面的需求與分類，只剩呈現面。",
   scope="操作簡單是受訪者持續使用輔助工具的條件（S04-0018、S14-0018）。",
   gaps=["S14-0017 提到一步一步問也可以，屬互動方式構想，留待 Stage 2。"]),
 "UR21": dict(near="UR19", diff=["purpose", "outcome"], rep="S03-0018",
   loss="併入 UR19 會失去本能層『外觀可愛』這個情感偏好，與行為層的資訊清晰分類不同；依整合規則兩者分類不同不合併。",
   scope="介面外觀可愛是受訪者對輔助工具的情感面期待（S03-0018）。",
   gaps=["只有 S03-0018 一則證據，證據薄弱；是否保留為正式 UR 由研究者確認（G1 裁決已決定保留）。"]),
 "UR23": dict(near="UR03", diff=["purpose", "outcome"], rep="S08-0022",
   loss="併入 UR03 會失去『更早進入工作狀態、避免拖到截止前趕工與崩潰』的拖延面向；S09-0019 表示知道自己因拖延而卡住、但仍會拖延。",
   scope="更快進入工作狀態、避免拖到截止前趕工與崩潰（S08-0022、S03-0022）；屬本案作業壓力與因應。",
   gaps=["此 UR 描述使用者自身的行為結果，不是產品能做什麼；主分類 behavioral／emotion 由研究者確認。"],
   cnote="主分類標為待覆核；本草稿維持 behavioral／emotion（與 Run G 同類需求一致），請研究者確認。"),
 "UR24": dict(near="UR26", diff=["purpose", "context", "outcome"], rep="S01-0025",
   loss="併入 UR26 會把睡眠不足與疲累（精神與品質）和手腕痛（身體局部不適）混為一項；研究者已決定拆為兩個 UR 並保留各自證據。",
   scope="睡眠不足與疲累影響精神、效率與品質，是受訪者描述的作業壓力後果（S01-0025、S05-0024、S13-0025）；需求為推論。",
   gaps=["推論：受訪者描述睡眠不足的影響，沒有直接提出需求；證據來自 6 位受訪者，S04-0024、S04-0025 只取睡眠片段。"],
   qnote="推論型需求：UR 層級 support_type 為 inferred，研究者確認這是合理推論而不是受訪者直接陳述。"),
 "UR25": dict(near="UR20", diff=["purpose", "outcome"], rep="S01-0018",
   loss="併入 UR20 會把『內容合理、準確、真的有幫助才會持續使用』（內容品質）與『操作簡單』（使用門檻）混為一項。",
   scope="內容合理準確、真的有助於思考才願意持續使用（S01-0018、S05-0018）；屬本案輔助工具期待。",
   gaps=[]),
 "UR26": dict(near="UR24", diff=["purpose", "context", "outcome"], rep="S04-0024",
   loss="併入 UR24 會失去手腕痛這個身體局部不適與其可能的操作面減負（如語音操作構想），並把單一受訪者的陳述淹沒在睡眠議題中。",
   scope="長時間打字與使用滑鼠造成手腕痛，是受訪者描述的使用負擔（S04-0024、S04-0025）；需求為推論。",
   gaps=["推論：僅 S04 一人的兩則陳述，不可視為兩位受訪者；S04-0025 句尾語意不清，可能是語音操作構想，不當作直接需求。"],
   qnote="推論型需求：UR 層級 support_type 為 inferred，研究者確認這是合理推論。"),
}

PAIRS = {
 ("UR01", "UR03"): "UR01 是設計初期理解並判斷產品結構；UR03 是任何卡住任務的起點與下一步。目的與情境不同，合併會失去 S01 的結構判斷結果。",
 ("UR02", "UR15"): "UR02 是發想卡住需要刺激；UR15 是發想太發散需要收斂。處境方向相反，Stage 2 的回應方式不同。",
 ("UR03", "UR23"): "UR03 是知道從哪裡開始；UR23 是更早進入工作狀態、避免拖延。S09-0019 表示知道自己因拖延而卡住、但仍會拖延，可分別滿足。",
 ("UR04", "UR17"): "UR04 是事前拆解並排成每日可執行進度；UR17 是事後掌握整體進度與剩餘事項，一個是規劃、一個是監看。",
 ("UR04", "UR05"): "UR05 是決定先做什麼（優先順序與不做的後果）；UR04 是把工作排成進度。排序決定權的受訪者差異只屬於 UR05。",
 ("UR04", "UR08"): "UR08 是做不完時調整份量並回顧；UR04 是建立排程。情境（落後之後）與情緒結果（不過度要求自己）不同。",
 ("UR06", "UR07"): "兩者是相反的提醒強度偏好（積極督促與陪伴不催稿），已記為受訪者差異衝突，不得合併，也不在 G1 選邊。",
 ("UR09", "UR10"): "UR09 是看見自己的進展而得到成就感與信心；UR10 是理解每一步的意義、找回投入理由。外在回饋與內在意義分別滿足。",
 ("UR09", "UR11"): "UR11 是同儕可見性與同在感；UR09 是自身進展。兩者有真實衝突（同儕可見性可能加重比較焦慮），已記為 real_conflict_keep_both。",
 ("UR12", "UR15"): "UR12 處理既有課業資料與檔案的整理；UR15 處理自己發散想法的收斂，對象與情境不同。",
 ("UR13", "UR14"): "UR13 是找到合適的 AI 工具；UR14 是建模、渲染與展板製作如預期完成。工具選擇與製作結果可分別滿足。",
 ("UR15", "UR16"): "UR15 是個人發想收斂；UR16 是多方意見分歧時整理共識。情境不同（個人與多方協調）。",
 ("UR17", "UR18"): "UR17 是個人進度與掌控感；UR18 是團隊分工與前置依賴，另有他人延誤與不平衡感，情境不同。",
 ("UR19", "UR20"): "UR19 是呈現（形式）層面的一眼看懂；UR20 是操作（使用）層面的簡單。分類不同，合併會失去分類資訊。",
 ("UR19", "UR21"): "UR21 是本能層外觀可愛；UR19 是行為層資訊清晰。分類不同，依整合規則不合併。",
 ("UR20", "UR25"): "UR25 是內容合理準確才願意持續使用；UR20 是操作簡單。內容品質與使用門檻是不同的持續使用條件。",
 ("UR24", "UR26"): "UR24 是睡眠不足與疲累；UR26 是手腕痛。研究者已決定拆為兩個 UR，各自保留證據，S04 兩則陳述不算兩位受訪者。",
}

# ---- build ---------------------------------------------------------------------------------------------------
def participants(ev_ids):
    return sorted({re.search(r"S\d\d", e).group(0) for e in ev_ids})


def pick(rep, need):
    eid = P + rep
    return eid if eid in set(need["evidence_ids"]) else None


review = {
    "schema": limit_review.SCHEMA,
    "decision_id": "LIMITREV-72601b-1119",
    "reviewer_id": "1119test",
    "reviewer_role": "researcher",
    "prerequisites": {"other_g1_issues_closed": True},
    "needs": [],
    "pairs": [{"a": a, "b": b, "reason": r} for (a, b), r in sorted(PAIRS.items())],
    "downstream_impact": {
        "max_relation_cells": len(active) * 25,
        "k_review_items": len(active),
        "g2_coverage_records": len(active),
        "sensitivity_items": list(limit_review.IMPACT_ITEMS),
        "note": "DR 數尚未知，取規則上限（每案 DR 最多 25）作為關係格上限；實際 DR 數於 Stage 2 產生。",
    },
}
problems = []
for n in active:
    u = n["need_id"]
    t = T[u]
    d = det[u]
    near = needs[t["near"]]
    r1, r2 = pick(t["rep"], n), None
    near_rep = T[t["near"]]["rep"]
    r2 = pick(near_rep, near)
    if not r1:
        problems.append(f"{u}: representative evidence {t['rep']} is not its evidence")
    if not r2:
        problems.append(f"{u}: nearest {t['near']} representative {near_rep} is not its evidence")
    ps = participants(n["evidence_ids"])
    gaps = list(t["gaps"])
    if len(ps) == 1:
        gaps.insert(0, f"證據只來自 1 位受訪者（{ps[0]}）。")
    st = d.get("support_type")
    cls = (f"{n['experience_level']}／{n['design_category']}（次：{'、'.join(n.get('secondary_levels') or []) or '—'}"
           f"／{'、'.join(n.get('secondary_categories') or []) or '—'}）")
    q = {"result": "pass", "atomic": True, "is_user_need_not_solution_or_constraint": True, "conflicts_resolved": True}
    if t.get("qnote"):
        q["note"] = t["qnote"]
    review["needs"].append({
        "need_id": u,
        "E": {"result": "pass", "original_evidence_ids": list(n["evidence_ids"]), "support_type_confirmed": st,
              "researcher_confirmed_inference": st != "direct",
              "duplicate_or_missing_positions_closed": True, "known_gaps": gaps},
        "S": {"result": "pass", "nearest_need_id": t["near"], "differs_in": t["diff"],
              "evidence_ids": [x for x in (r1, r2) if x], "loss_if_merged": t["loss"]},
        "C": {"result": "pass", "classification_confirmed": True,
              "note": t.get("cnote") or f"{cls}，依 G1 逐項裁決維持。"},
        "R": {"result": "pass", "scope_basis": t["scope"]},
        "Q": q,
    })

if problems:
    print("PROBLEMS:\n" + "\n".join(problems))
    sys.exit(1)

errs = limit_review.validate(review, active_needs=active, ur_details=env["ur_details"], usable_evidence_ids=usable,
                             other_open_issues=[], reviewer_role="researcher", max_count=25)
print(f"stage1/needs v{ver}; active {len(active)} (excluded {sorted(excluded)}); validate errors: {len(errs)}")
for e in errs:
    print(" -", e)
if errs:
    sys.exit(2)
with open(OUT, "w", encoding="utf-8", newline="\n") as f:
    json.dump({"limit_review": review}, f, ensure_ascii=False, indent=2)
    f.write("\n")
print("written", OUT)
