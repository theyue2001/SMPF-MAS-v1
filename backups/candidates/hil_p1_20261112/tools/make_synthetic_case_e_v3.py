"""Writes the evidence-complete SYNTHETIC end-to-end acceptance bundle
SYN_E_SPEAKING_COMPLETE_V3 into data/cases/.

Purpose: a NEW case for testing the whole G1-G4 flow. It is built with the lessons of the
v2 corrections already applied (observation and self-report are separate items; focus-group
utterances are filed per speaker with the moderator summary as researcher inference; survey
items carry their question wording and context; clues are phrased at need level and kept
atomic; researcher inference and a withdrawn-consent record are included as negative checks).
It also carries explicit goal / value / importance statements so that the three SOC
dimensions can be judged from user statements, and a 1-5 importance rating per clue for the
QFD step. One real, context-dependent conflict is kept on purpose (when feedback should appear).

Every participant, quote, observation and rating is fictional. Not research evidence.

Usage: python tools/make_synthetic_case_e_v3.py data/cases
"""
import json
import sys
from pathlib import Path

OUT = Path(sys.argv[1])
VERSION = "v0.10-synthetic-acceptance-3"
CASE_ID = "SYN_E_SPEAKING_COMPLETE_V3"
P = "SE"
NOTE = ("SYNTHETIC ACCEPTANCE FIXTURE v3 - fictional participants and fictional research material written for "
        "engineering end-to-end acceptance tests on 2026-11-11. Not real data; never use as research evidence.")
A = "approved_for_processing"
FG_MEMBERS = ["SE-P04", "SE-P07", "SE-P08"]


def sources():
    return [
        {"source_id": f"SRC-{P}-INT", "source_type": "interview", "description": "半結構訪談逐字稿（虛構）"},
        {"source_id": f"SRC-{P}-OBS", "source_type": "observation", "description": "情境觀察紀錄（虛構；僅記錄可觀察行為）"},
        {"source_id": f"SRC-{P}-SUR", "source_type": "survey",
         "description": "線上問卷開放題（虛構；題目原文登錄於回覆前；問卷依情境分段）"},
        {"source_id": f"SRC-{P}-FG", "source_type": "focus_group",
         "description": f"焦點團體 FG-{P}-1 紀錄（虛構；成員 {'、'.join(FG_MEMBERS)}；個別發言逐筆登錄）",
         "participant_ids": list(FG_MEMBERS)},
        {"source_id": f"SRC-{P}-MEMO", "source_type": "researcher_memo",
         "description": "研究者分析備忘與焦點團體主持人摘要（虛構；非使用者原話）"},
    ]


# (evidence_id, source, participant, context, type, text, consent)
EVIDENCE = [
    # 糾正回饋：知道哪裡不對、怎麼改（可理解性）
    ("E01", "INT", "P01", "1", "quote", "它只跟我說「發音不正確」，沒說是哪個音、該怎麼改，我不知道下一次要練什麼。", A),
    ("E02", "INT", "P06", "1", "quote", "如果它能告訴我是舌頭放在哪裡不對，我就知道怎麼調整，不然我只會一直重複同一句。", A),
    ("E03", "OBS", "P03", "1", "observation",
     "受訪者收到「發音不正確」的回饋後，連續重講同一個句子四次，每次得到相同回饋；第五次後結束練習。", A),
    # 評分依據
    ("E04", "SUR", "P08", "3", "survey_response",
     "問卷開放題（「評分與回饋」段落，題目：「看到口說評分時，你希望它告訴你什麼？」）：希望知道分數是依發音、文法還是流暢度算出來的。", A),
    ("E05", "INT", "P02", "3", "quote", "它給我七十八分，可是我不知道這是好還是不好，也不知道是怎麼算的。", A),
    # 糾正時機（可管理性；一項真實的情境差異衝突見 E25）
    ("E06", "INT", "P02", "1", "quote", "我講到一半它就跳出來糾正，我整個思緒就斷掉了。我想講完再一次看回饋。", A),
    ("E07", "INT", "P07", "2", "quote", "在路上我用耳機講，被它突然插話會嚇一跳；我希望可以選擇練習結束後再聽糾正。", A),
    ("E08", "OBS", "P01", "1", "observation",
     "受訪者在口說練習中被即時糾正打斷三次；每次打斷後停頓約五秒，並改用較簡短的句子繼續。", A),
    # 練習主題與個人目標（意義感）
    ("E09", "INT", "P01", "1", "quote", "我下個月要出差跟客戶簡報，所以我想練的是會議和簡報用語，不是日常閒聊。", A),
    ("E10", "INT", "P02", "1", "quote", "我下週有英文面試，我想要練自我介紹和回答常見問題，其他主題我現在沒時間。", A),
    ("E11", "SUR", "P03", "3", "survey_response",
     "問卷開放題（「練習主題」段落，題目：「什麼樣的練習主題會讓你願意每天練習？為什麼？」）：跟我申請留學有關的主題，因為這是我現在最重要的目標。", A),
    # 錄音與隱私
    ("E12", "INT", "P05", "3", "quote", "我不想讓我的錄音被留著，練完我想自己決定要不要刪掉。", A),
    ("E13", "INT", "P04", "3", "quote", "我不確定我的錄音會不會被拿去訓練 AI，我希望可以自己選。", A),
    ("E14", "OBS", "P06", "3", "observation",
     "受訪者在隱私設定頁停留約半分鐘，閱讀說明後選擇不開啟「使用錄音改善服務」，然後返回上一頁。", A),
    # 每週進度
    ("E15", "INT", "P03", "3", "quote", "我想每週看一次自己的進步曲線，知道自己真的在進步，我才有動力繼續。", A),
    ("E16", "SUR", "P08", "3", "survey_response",
     "問卷開放題（「進度回顧」段落，題目：「你希望多久看一次自己的口說進度？為什麼？」）：每次練完就看分數會讓我緊張，一週看一次比較能看出趨勢。", A),
    # 語氣
    ("E17", "INT", "P06", "1", "quote", "它每次都說「不正確」，我會很挫折，如果能先說我做對的地方，我比較願意再試一次。", A),
    ("E18", "INT", "P04", "2", "quote", "我怕講錯，語氣冷冰冰的我就不想開口；希望它像朋友在鼓勵我。", A),
    # 事先知道練習長度與內容（焦點團體逐人發言）
    ("E19", "FG", "P07", "2", "quote",
     "（焦點團體 FG-SE-1 發言）開始之前如果先知道今天要練多久、練哪些內容，我比較能安排零碎時間。", A),
    ("E20", "FG", "P08", "2", "quote",
     "（焦點團體 FG-SE-1 發言）我同意，知道會練多久我才敢開始，不然怕被拖很久。", A),
    ("E21", "MEMO", None, "2", "researcher_inference",
     "主持人摘要（FG-SE-1，成員 SE-P04、SE-P07、SE-P08；研究者整理，非逐字、非使用者原話）：SE-P07 與 SE-P08 表示事先知道練習長度與內容比較能安排時間；SE-P04 未對此發言。", A),
    ("E22", "MEMO", None, "1", "researcher_inference",
     "研究者推論：受訪者對糾正的負面反應可能與缺乏控制感及回饋不明確有關（整理自 E03、E06、E08，皆屬 CTX-SE1；屬研究者推論，非使用者原話）。", A),
    ("E23", "INT", "P05", "3", "quote", "（合成示例：此段受訪者已撤回處理同意，內容不得使用。）", "restricted"),
    # 價值與重要性表述（供意義感判斷）與一項情境衝突
    ("E24", "INT", "P04", "1", "quote", "我學口說是想跟國外的親友聊天，所以我在意的是聽得懂它的解釋，不是分數。", A),
    ("E25", "INT", "P03", "1", "quote", "我練發音的時候希望它馬上糾正，不然我會一直重複錯的唸法，而且我又不記得是哪一個音。", A),
    ("E26", "INT", "P05", "3", "quote", "我的聲音是我的個人資料，我很在意它被怎麼使用、被誰聽到。", A),
    ("E27", "INT", "P08", "3", "quote", "用數據看自己的進度對我有意義，因為我就是用數據在管理自己的學習。", A),
    ("E28", "INT", "P07", "2", "quote", "我一天只有通勤的二十分鐘可以練，所以我在意的是練的內容要真的對我的工作有用。", A),
]

CLUES = [
    ("CL01", "糾正回饋能讓自己知道問題出在哪裡、下次要怎麼改", ["E01", "E02", "E03", "E24"]),
    ("CL02", "能知道口說分數是依哪些面向算出來的", ["E04", "E05"]),
    ("CL03", "能自己決定糾正出現的時機，不在說到一半時被打斷", ["E06", "E07", "E08"]),
    ("CL04", "練習發音時希望立即得到糾正（與 CL03 方向相反，情境與參與者不同）", ["E25"]),
    ("CL05", "練習內容與自己眼前的具體目標有關", ["E09", "E10", "E11", "E28"]),
    ("CL06", "能自己決定錄音是否保留或刪除", ["E12", "E26"]),
    ("CL07", "能自己決定錄音是否用於改善服務", ["E13", "E14"]),
    ("CL08", "每週看一次進度，從趨勢看見自己的進步", ["E15", "E16", "E27"]),
    ("CL09", "回饋的語氣讓人願意再試一次，不感到挫折", ["E17", "E18"]),
    ("CL10", "開始練習前能知道這次練習的長度與內容", ["E19", "E20"]),
]
RATINGS = [("CL01", 5), ("CL02", 3), ("CL03", 4), ("CL04", 3), ("CL05", 5), ("CL06", 4), ("CL07", 3),
           ("CL08", 3), ("CL09", 4), ("CL10", 3)]


def bundle():
    srcs = sources()
    for s in srcs:
        s["consent_status"] = A
    direct = {"interview": True, "observation": True, "survey": True, "focus_group": True, "researcher_memo": False}
    methods = [{"method_type": s["source_type"], "direct_user_method": direct[s["source_type"]],
                "source_id": s["source_id"]} for s in srcs]
    ev = [{"evidence_id": eid, "source_id": f"SRC-{P}-{src}", "participant_id": f"{P}-{pid}" if pid else None,
           "context_id": f"CTX-{P}{ctx}" if ctx else None, "evidence_type": etype, "text": text,
           "source_locator": f"SRC-{P}-{src}/{pid or 'memo'}/{eid}", "consent_status": consent}
          for eid, src, pid, ctx, etype, text, consent in EVIDENCE]
    participants = [("P01", {"age_band": "25-34", "usage": "每日使用，準備商務出差簡報"}),
                    ("P02", {"age_band": "35-44", "usage": "每週數次，準備英文面試"}),
                    ("P03", {"age_band": "18-24", "usage": "每日使用，準備留學申請"}),
                    ("P04", {"age_band": "45-54", "usage": "偶爾使用，想與國外親友聊天"}),
                    ("P05", {"age_band": "25-34", "usage": "每日使用，重視個人資料保護"}),
                    ("P06", {"age_band": "55-64", "usage": "初學者，退休後學習"}),
                    ("P07", {"age_band": "35-44", "usage": "每日使用，家有幼兒，只有通勤時間可練習"}),
                    ("P08", {"age_band": "25-34", "usage": "每日使用，工程師，重視數據"})]
    contexts = [("1", {"environment": "居家安靜環境的晚間練習時段", "task": "對 AI 口說並接收糾正回饋",
                       "user_goal": "改善發音與表達"}),
                ("2", {"environment": "通勤或零碎時間（使用耳機，環境有雜音）", "task": "利用短時間練習口說",
                       "user_goal": "在有限時間內完成練習"}),
                ("3", {"environment": "週末居家，查看進度與管理個人資料", "task": "查看進度、設定隱私與練習主題",
                       "user_goal": "掌握自己的進步並管理個人資料"})]
    return {
        "case_id": CASE_ID, "bundle_version": VERSION, "fixture_note": NOTE,
        "background_scope": {
            "topic": "合成驗收案例 v3：AI 口說練習夥伴的回饋、控制與個人資料（證據完整、端到端驗收用）",
            "design_target": "虛構的 AI 口說練習 App",
            "research_questions": ["使用者如何看待練習中糾正回饋的內容與時機？",
                                   "使用者需要什麼才能看懂並接受 AI 的評分與糾正？",
                                   "練習內容、進度回顧與錄音資料如何符合個人目標與隱私？"],
            "main_tasks": ["進行口說練習並接收回饋", "設定練習主題、回饋方式與錄音隱私", "查看每週進度"]},
        "users_samples": {"population": "虛構參與者（合成驗收測試，非真實人物）",
                          "participants": [{"participant_id": f"{P}-{p}", **attrs} for p, attrs in participants]},
        "methods_sources": {"methods": methods, "sources": srcs},
        "contexts_behaviors": [{"context_id": f"CTX-{P}{c}", **d} for c, d in contexts],
        "original_evidence": ev,
        "pain_points_need_clues": [{"clue_id": c, "text": t, "evidence_ids": ids} for c, t, ids in CLUES],
        "need_importance": {
            "assessment_protocol": "虛構 1–5 重要度問卷，8 位虛構參與者的中位數，以需求線索（CL）登錄；"
                                   "僅供工程驗收測試，非真實量測。CL 不自動對映到 UR（OD-5）。",
            "records": [{"need_id": c, "score": s, "rater_role": "synthetic survey (fictional n=8)",
                         "rated_at": "synthetic"} for c, s in RATINGS]},
        "integrity_authorization": {
            "deidentified": True, "research_use_approved": True, "external_ai_processing_approved": True,
            "verified_by": "synthetic fixture: fictional data, no real participants (authored for acceptance tests)",
            "verified_at": None},
        "review_status": "not_reviewed",
    }


if __name__ == "__main__":
    b = bundle()
    ids = [e["evidence_id"] for e in b["original_evidence"]]
    assert len(ids) == len(set(ids)) == 28
    for _, _, cids in CLUES:
        assert all(i in ids for i in cids), cids
    OUT.mkdir(parents=True, exist_ok=True)
    p = OUT / f"{CASE_ID}.json"
    if p.exists() and json.loads(p.read_text(encoding="utf-8")) != b:
        raise SystemExit(f"refusing to overwrite a different {p.name}; bump the fixture version instead")
    p.write_text(json.dumps(b, ensure_ascii=False, indent=2), encoding="utf-8")
    print(p)
