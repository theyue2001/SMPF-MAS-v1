"""Writes the SYNTHETIC end-to-end engineering case SYN_F_LIBRARY_COMPLETE_V1 into data/cases/.

Purpose (critical-path task B1 prerequisite): a case whose own data raise NO researcher-only
(L3) blocker, so the whole G1-G4 flow can be exercised without waiting for decisions that only
the researcher may make on C, D and E. It is engineering test data, not research evidence, and it
changes nothing in SMPF:

* every need clue is atomic and has its own evidence, and every clue carries a 1-5 importance
  rating on exactly the same object (no clue-to-need mapping gap like E's UR02/06/07/08, OD-5);
* each clue is backed by statements about understanding (comprehensibility), control
  (manageability) and personal meaning (meaningfulness), so that evidence is not the reason an
  SOC dimension has to abstain;
* no conflicting clues; one researcher-inference item and one withdrawn-consent item are kept as
  negative checks (no clue cites them).

Weights (SOC, alpha/beta), method choice and every other researcher decision are NOT part of the
case; test harnesses supply them as SYNTHETIC TEST ONLY, as for C and D.

Every participant, quote and observation is fictional. Not research evidence.

Usage: python tools/make_synthetic_case_f_v1.py data/cases
"""
import json
import sys
from pathlib import Path

OUT = Path(sys.argv[1])
VERSION = "v0.10-synthetic-engineering-f1"
CASE_ID = "SYN_F_LIBRARY_COMPLETE_V1"
P = "SF"
NOTE = ("SYNTHETIC ENGINEERING FIXTURE F1 - fictional participants and fictional material written on 2026-11-12 "
        "for end-to-end software tests only. Not real data; never use as research evidence.")
A = "approved_for_processing"

SOURCES = [
    ("INT", "interview", "半結構訪談逐字稿（虛構）"),
    ("OBS", "observation", "情境觀察紀錄（虛構；僅記錄可觀察行為）"),
    ("SUR", "survey", "線上問卷開放題（虛構；題目原文登錄於回覆前）"),
    ("MEMO", "researcher_memo", "研究者分析備忘（虛構；非使用者原話）"),
]

# (evidence_id, source, participant, context, type, text, consent)
EVIDENCE = [
    # CL01 到期前提醒：知道哪幾本、何時到期
    ("E01", "INT", "P01", "1", "quote", "有一次我忘了還書被罰款，因為我根本不知道是哪一本、哪一天到期；我希望提醒直接列出書名和到期日。", A),
    ("E02", "INT", "P04", "1", "quote", "光說「有書要到期」我看不懂是哪幾本，我想看到每一本的名字，這樣我才知道要先處理哪一本。", A),
    ("E03", "INT", "P02", "1", "quote", "我借書是為了準備證照考試，書晚一天還都會影響我的讀書計畫，所以到期提醒對我很重要。", A),
    # CL02 自己決定提醒時間與頻率
    ("E04", "INT", "P03", "2", "quote", "早上通勤時我在手機上很容易看漏通知，我想自己選晚上九點提醒，而不是系統固定的時間。", A),
    ("E05", "SUR", "P05", "3", "survey_response",
     "問卷開放題（「提醒設定」段落，題目：「你希望自己能調整提醒的哪些部分？為什麼？」）：希望能選提醒的時間和次數，因為一天被提醒三次會讓我想關掉通知。", A),
    ("E06", "OBS", "P04", "3", "observation",
     "受訪者在設定頁把提醒次數由預設的三次改為一次，並把時間改成晚間，之後關閉設定頁。", A),
    # CL03 一鍵續借並確認結果
    ("E07", "INT", "P06", "1", "quote", "我按了續借卻沒看到有沒有成功，只好再打開網頁確認一次；我希望按完就看到「已續借，新到期日是幾月幾日」。", A),
    ("E08", "OBS", "P01", "1", "observation",
     "受訪者點選續借後停留在原畫面約十秒，隨後切換到圖書館網站重新查詢借閱狀態。", A),
    ("E09", "INT", "P03", "2", "quote", "我在公車上只有兩分鐘，如果續借可以一步完成，我才會真的用它；多幾步我就等回家再說，然後常常忘記。", A),
    # CL04 看懂續借被拒的原因與下一步
    ("E10", "INT", "P02", "1", "quote", "它只跟我說「續借失敗」，我不知道是因為有人預約還是續借次數用完，也不知道接下來該怎麼辦。", A),
    ("E11", "INT", "P05", "1", "quote", "如果告訴我是有人預約，我就會安排時間去還；現在我只能猜，猜錯就被罰款。", A),
    ("E12", "SUR", "P06", "3", "survey_response",
     "問卷開放題（「續借」段落，題目：「續借沒有成功時，你希望看到什麼說明？」）：希望寫明原因（預約或次數上限），並告訴我最晚哪天要還。", A),
    # CL05 出遠門前一次延後所有提醒
    ("E13", "INT", "P04", "2", "quote", "我下週出國十天，我不想回來才發現一堆提醒擠在一起；我希望出發前可以一次把所有提醒延到回國那天。", A),
    ("E14", "INT", "P01", "2", "quote", "出差的時候我人在外地，也還不了書，提醒一直響只會讓我焦慮，我希望可以先暫停。", A),
    ("E15", "OBS", "P03", "3", "observation",
     "受訪者逐一開啟五本書的提醒設定，分別把時間改成同一天，約花費兩分鐘，之後說「要是能一次改就好了」。", A),
    # CL06 看借閱歷史回顧自己的閱讀
    ("E16", "INT", "P02", "3", "quote", "我想看自己今年借過哪些書，因為我給自己訂了一年讀五十本的目標，看清單才知道進度到哪裡。", A),
    ("E17", "INT", "P06", "3", "quote", "借過的書我常常忘記書名，想再借一次卻找不到；有個歷史清單我就能找回來。", A),
    ("E18", "SUR", "P05", "3", "survey_response",
     "問卷開放題（「借閱歷史」段落，題目：「你會怎麼使用自己的借閱歷史？」）：用來回顧自己讀過什麼，也讓我覺得自己有在持續讀書，這對我很有意義。", A),
    # CL07 自己決定是否保存借閱歷史（個人資料）
    ("E19", "INT", "P03", "3", "quote", "借了什麼書算是很私人的事，我希望可以自己決定要不要保存歷史，不想要時能一鍵清掉。", A),
    ("E20", "INT", "P01", "3", "quote", "我不確定我的借閱紀錄會被留多久、誰看得到；我想自己選擇留不留，也想看到說明。", A),
    ("E21", "OBS", "P05", "3", "observation",
     "受訪者在隱私設定頁閱讀說明約二十秒，關閉「保存借閱歷史」選項後確認已更新。", A),
    # 負向檢查：研究者推論與已撤回同意（無任何需求線索引用）
    ("E22", "MEMO", None, "1", "researcher_inference",
     "研究者推論：受訪者對到期提醒的需求可能與過去被罰款的經驗有關（整理自 E01；屬研究者推論，非使用者原話）。", A),
    ("E23", "INT", "P06", "3", "quote", "（合成示例：此段受訪者已撤回處理同意，內容不得使用。）", "restricted"),
]

CLUES = [
    ("CL01", "到期提醒能清楚列出是哪幾本書、各自何時到期", ["E01", "E02", "E03"]),
    ("CL02", "能自己決定提醒的時間與次數", ["E04", "E05", "E06"]),
    ("CL03", "續借一步完成，並立即確認是否成功與新到期日", ["E07", "E08", "E09"]),
    ("CL04", "續借失敗時能看懂原因與下一步該怎麼做", ["E10", "E11", "E12"]),
    ("CL05", "出遠門前能一次延後或暫停所有提醒", ["E13", "E14", "E15"]),
    ("CL06", "能回顧自己的借閱歷史，看見閱讀進度", ["E16", "E17", "E18"]),
    ("CL07", "能自己決定是否保存借閱歷史，並看得到說明", ["E19", "E20", "E21"]),
]
RATINGS = [("CL01", 5), ("CL02", 4), ("CL03", 4), ("CL04", 5), ("CL05", 3), ("CL06", 3), ("CL07", 4)]


def bundle():
    srcs = [{"source_id": f"SRC-{P}-{k}", "source_type": t, "description": d, "consent_status": A}
            for k, t, d in SOURCES]
    direct = {"interview": True, "observation": True, "survey": True, "researcher_memo": False}
    methods = [{"method_type": s["source_type"], "direct_user_method": direct[s["source_type"]],
                "source_id": s["source_id"]} for s in srcs]
    ev = [{"evidence_id": eid, "source_id": f"SRC-{P}-{src}", "participant_id": f"{P}-{pid}" if pid else None,
           "context_id": f"CTX-{P}{ctx}" if ctx else None, "evidence_type": etype, "text": text,
           "source_locator": f"SRC-{P}-{src}/{pid or 'memo'}/{eid}", "consent_status": consent}
          for eid, src, pid, ctx, etype, text, consent in EVIDENCE]
    participants = [("P01", {"age_band": "35-44", "usage": "每週借書，常出差"}),
                    ("P02", {"age_band": "25-34", "usage": "準備證照考試，每月借書"}),
                    ("P03", {"age_band": "25-34", "usage": "通勤族，主要用手機操作"}),
                    ("P04", {"age_band": "45-54", "usage": "常出國旅行"}),
                    ("P05", {"age_band": "35-44", "usage": "每週借書，重視個人資料"}),
                    ("P06", {"age_band": "55-64", "usage": "退休後常到圖書館"})]
    contexts = [("1", {"environment": "居家晚間收到並處理到期提醒", "task": "查看到期書目並續借或安排歸還",
                       "user_goal": "不遺漏到期日、不被罰款"}),
                ("2", {"environment": "通勤或外出（手機、單手、時間零碎）", "task": "在短時間內處理提醒與續借",
                       "user_goal": "用最少步驟完成"}),
                ("3", {"environment": "週末居家，整理設定與借閱紀錄", "task": "調整提醒、查看歷史、管理隱私設定",
                       "user_goal": "掌握自己的借閱與個人資料"})]
    return {
        "case_id": CASE_ID, "bundle_version": VERSION, "fixture_note": NOTE,
        "background_scope": {
            "topic": "合成工程案例 F1：圖書館借閱到期提醒與續借 App（無研究者專屬阻擋、端到端軟體測試用）",
            "design_target": "虛構的圖書館借閱提醒與續借 App",
            "research_questions": ["使用者需要什麼樣的到期提醒，才能看懂並及時處理？",
                                   "續借的操作與結果說明如何降低使用者的不確定感？",
                                   "借閱歷史與提醒設定如何符合個人目標與資料自主？"],
            "main_tasks": ["接收到期提醒", "續借並確認結果", "設定提醒與隱私、查看借閱歷史"]},
        "users_samples": {"population": "虛構參與者（合成工程測試，非真實人物）",
                          "participants": [{"participant_id": f"{P}-{p}", **attrs} for p, attrs in participants]},
        "methods_sources": {"methods": methods, "sources": srcs},
        "contexts_behaviors": [{"context_id": f"CTX-{P}{c}", **d} for c, d in contexts],
        "original_evidence": ev,
        "pain_points_need_clues": [{"clue_id": c, "text": t, "evidence_ids": ids} for c, t, ids in CLUES],
        "need_importance": {
            "assessment_protocol": "虛構 1–5 重要度問卷，6 位虛構參與者的中位數，以需求線索（CL）登錄；"
                                   "僅供工程測試，非真實量測。每個 CL 與其證據為同一對象；CL 不自動對映到 UR（OD-5），"
                                   "對映由審核人在 G2 以 provide_input 登錄（合成測試標示 TEST ONLY）。",
            "records": [{"need_id": c, "score": s, "rater_role": "synthetic survey (fictional n=6)",
                         "rated_at": "synthetic"} for c, s in RATINGS]},
        "integrity_authorization": {
            "deidentified": True, "research_use_approved": True, "external_ai_processing_approved": True,
            "verified_by": "synthetic fixture: fictional data, no real participants (authored for software tests)",
            "verified_at": None},
        "review_status": "not_reviewed",
    }


if __name__ == "__main__":
    b = bundle()
    ids = [e["evidence_id"] for e in b["original_evidence"]]
    assert len(ids) == len(set(ids)) == 23
    cited = [i for _, _, cids in CLUES for i in cids]
    assert all(i in ids for i in cited) and len(cited) == len(set(cited)), "each clue owns its evidence"
    assert "E22" not in cited and "E23" not in cited, "negative checks must stay uncited"
    OUT.mkdir(parents=True, exist_ok=True)
    p = OUT / f"{CASE_ID}.json"
    if p.exists() and json.loads(p.read_text(encoding="utf-8")) != b:
        raise SystemExit(f"refusing to overwrite a different {p.name}; bump the fixture version instead")
    p.write_text(json.dumps(b, ensure_ascii=False, indent=2), encoding="utf-8")
    print(p)
