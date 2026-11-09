"""Writes two evidence-complete SYNTHETIC acceptance bundles (00 eight-module
format) into data/cases/. Every participant, quote, observation and rating is
fictional and authored for engineering acceptance tests only."""
import json
import sys
from pathlib import Path

OUT = Path(sys.argv[1])
NOTE = ("SYNTHETIC ACCEPTANCE FIXTURE - fictional participants and fictional research material written for "
        "engineering acceptance tests on 2026-11-09. Not real data; never use as research evidence.")
SOURCE_TYPES = {"INT": ("interview", "半結構訪談逐字稿（虛構）", True),
                "OBS": ("observation", "情境觀察紀錄（虛構）", True),
                "SUR": ("survey", "線上問卷開放題與 1–5 重要度評分（虛構）", True),
                "FG": ("focus_group", "焦點團體紀錄（虛構）", True),
                "MEMO": ("researcher_memo", "研究者分析備忘（虛構）", False)}


def bundle(case_id, prefix, topic, target, questions, tasks, participants, contexts, evidence, clues, ratings):
    sources = [{"source_id": f"SRC-{prefix}-{k}", "source_type": t, "description": d,
                "consent_status": "approved_for_processing"} for k, (t, d, _) in SOURCE_TYPES.items()]
    methods = [{"method_type": t, "direct_user_method": direct, "source_id": f"SRC-{prefix}-{k}"}
               for k, (t, _, direct) in SOURCE_TYPES.items()]
    ev = []
    for i, (src, pid, ctx, etype, text, consent) in enumerate(evidence, 1):
        eid = f"E{i:02d}"
        ev.append({"evidence_id": eid, "source_id": f"SRC-{prefix}-{src}",
                   "participant_id": f"{prefix}-{pid}" if pid else None,
                   "context_id": f"CTX-{prefix}{ctx}" if ctx else None, "evidence_type": etype, "text": text,
                   "source_locator": f"SRC-{prefix}-{src}/{pid or 'memo'}/seg-{i:02d}", "consent_status": consent})
    return {
        "case_id": case_id, "bundle_version": "v0.10-synthetic-acceptance-1", "fixture_note": NOTE,
        "background_scope": {"topic": topic, "design_target": target, "research_questions": questions,
                             "main_tasks": tasks},
        "users_samples": {"population": "虛構參與者（合成驗收測試，非真實人物）",
                          "participants": [{"participant_id": f"{prefix}-{p}", **attrs} for p, attrs in participants]},
        "methods_sources": {"methods": methods, "sources": sources},
        "contexts_behaviors": [{"context_id": f"CTX-{prefix}{c}", **d} for c, d in contexts],
        "original_evidence": ev,
        "pain_points_need_clues": [{"clue_id": c, "text": t, "evidence_ids": ids} for c, t, ids in clues],
        "need_importance": {
            "assessment_protocol": "虛構 1–5 重要度問卷，6 位虛構參與者的中位數，以需求線索（CL）登錄；"
                                   "僅供工程驗收測試，非真實量測。CL 不自動對映到 UR（OD-5）。",
            "records": [{"need_id": c, "score": s, "rater_role": "synthetic survey (fictional n=6)",
                         "rated_at": "synthetic"} for c, s in ratings]},
        "integrity_authorization": {
            "deidentified": True, "research_use_approved": True, "external_ai_processing_approved": True,
            "verified_by": "synthetic fixture: fictional data, no real participants (authored for acceptance tests)",
            "verified_at": None},
        "review_status": "not_reviewed",
    }


A = "approved_for_processing"
C = bundle(
    "SYN_C_SLEEP_COMPLETE", "SC",
    "合成驗收案例：睡前 AI 提醒與使用者控制（證據完整版）",
    "虛構的睡前放鬆提醒 App",
    ["使用者如何看待睡前提醒的頻率與控制權？", "使用者需要什麼才會接受系統的睡眠建議？", "每週回顧如何支持自訂的作息目標？"],
    ["設定與暫停睡前提醒", "理解系統提出的睡眠建議", "回顧一週作息與目標進度"],
    [("P01", {"age_band": "25-34", "usage": "每日使用，夜貓型"}),
     ("P02", {"age_band": "35-44", "usage": "每週數次，常加班"}),
     ("P03", {"age_band": "18-24", "usage": "每日使用，學生"}),
     ("P04", {"age_band": "35-44", "usage": "每日使用，家有幼兒"}),
     ("P05", {"age_band": "25-34", "usage": "壓力期間才使用"}),
     ("P06", {"age_band": "45-54", "usage": "每日使用，輪班工作"})],
    [("1", {"environment": "居家臥室，睡前 22:00–24:00", "task": "躺在床上使用手機、收到提醒", "user_goal": "準備入睡"}),
     ("2", {"environment": "加班晚歸到家後（23:00 之後）", "task": "盥洗、短暫滑手機", "user_goal": "快速放鬆後就寢"}),
     ("3", {"environment": "週末早晨客廳", "task": "查看一週睡眠與作息紀錄", "user_goal": "了解自己的作息是否接近目標"})],
    [("INT", "P01", "1", "quote", "提醒一晚跳出四、五次，我會覺得被催，後來乾脆關掉通知。我希望自己決定一晚最多提醒幾次。", A),
     ("INT", "P03", "1", "quote", "我想要可以設定只在十一點後提醒一次，不要每半小時一次。", A),
     ("OBS", "P02", "2", "observation", "觀察到受訪者回家後連續滑掉三則提醒，沒有點開內容；事後表示當下只想先洗澡。", A),
     ("INT", "P05", "2", "quote", "壓力大的那幾天，我反而希望它多提醒我幾次，不然我會一直滑手機到兩點。", A),
     ("INT", "P04", "1", "quote", "它說我睡眠不足要早點睡，可是沒講根據什麼。我不知道它怎麼判斷的，就不太想照做。", A),
     ("INT", "P06", "1", "quote", "如果它告訴我是因為我這三天都超過一點才睡，我比較會接受這個建議。", A),
     ("SUR", "P02", None, "survey_response", "問卷開放題：希望知道建議是看哪些資料算出來的。", A),
     ("OBS", "P04", "1", "observation", "受訪者點開建議詳情頁，找不到說明資料來源的區塊，停留約十秒後返回。", A),
     ("INT", "P01", "3", "quote", "週末我會想看這一週到底幾點睡，跟我自己定的目標差多少。", A),
     ("INT", "P03", "3", "quote", "目標是我自己訂的，每週看一次進度，我會比較有動力維持。", A),
     ("SUR", "P05", None, "survey_response", "問卷開放題：每天的分數讓我焦慮，一週看一次比較剛好。", A),
     ("INT", "P06", "2", "quote", "我想要一個按鈕直接說今晚先不要提醒，明天再自動恢復。", A),
     ("OBS", "P03", "1", "observation", "受訪者在設定頁尋找暫停提醒的功能，最後是關閉整個 App 的通知才達成。", A),
     ("INT", "P02", "1", "quote", "提醒的文字很像在命令我，如果口氣溫和一點，我比較不會反感。", A),
     ("INT", "P04", "3", "quote", "早睡對我來說是為了隔天能好好陪小孩，它如果能把這件事連起來，我會更在意。", A),
     ("MEMO", None, "1", "researcher_inference", "研究者推論：多位受訪者對提醒的反感可能與缺乏控制感有關（整理自 E01、E03、E13；屬研究者推論，非使用者原話）。", A),
     ("INT", "P05", "2", "quote", "（合成示例：此段受訪者已撤回處理同意，內容不得使用。）", "restricted"),
     ("FG", "P06", "1", "quote", "焦點團體結論：大家都同意，如果睡前可以先看到今晚會提醒幾次、幾點提醒，心裡比較有底。", A)],
    [("CL01", "提醒次數與時段由使用者控制", ["E01", "E02", "E03", "E04"]),
     ("CL02", "可以只暫停當晚提醒", ["E12", "E13"]),
     ("CL03", "建議需說明依據的資料", ["E05", "E06", "E07", "E08"]),
     ("CL04", "每週回顧自訂目標的進度", ["E09", "E10", "E11"]),
     ("CL05", "提醒語氣溫和", ["E14"]),
     ("CL06", "建議與個人生活意義連結", ["E15"]),
     ("CL07", "事先知道今晚的提醒排程", ["E18"])],
    [("CL01", 5), ("CL02", 4), ("CL03", 4), ("CL04", 3), ("CL05", 2), ("CL06", 3), ("CL07", 3)])

D = bundle(
    "SYN_D_ACTIVITY_COMPLETE", "SD",
    "合成驗收案例：健康活動回顧與資料分享權限（證據完整版）",
    "虛構的健康活動紀錄 App",
    ["使用者如何決定分享哪些活動資料？", "使用者需要什麼才能看懂每日活動摘要？", "活動建議如何符合個人目標？"],
    ["設定活動資料的分享範圍", "閱讀每日活動摘要", "依個人目標接收活動建議"],
    [("P01", {"age_band": "25-34", "usage": "每週上健身房三次"}),
     ("P02", {"age_band": "45-54", "usage": "每日散步"}),
     ("P03", {"age_band": "18-24", "usage": "跑步社團成員"}),
     ("P04", {"age_band": "35-44", "usage": "偶爾使用"}),
     ("P05", {"age_band": "55-64", "usage": "膝蓋復健中"}),
     ("P06", {"age_band": "25-34", "usage": "每日使用，重視數據"})],
    [("1", {"environment": "每晚在家", "task": "查看當日活動摘要", "user_goal": "知道今天活動量是否足夠"}),
     ("2", {"environment": "運動後在健身房或戶外", "task": "同步資料、查看建議", "user_goal": "安排下一次運動"}),
     ("3", {"environment": "家人或教練要求分享紀錄時", "task": "決定分享範圍", "user_goal": "分享必要資料並保有隱私"})],
    [("INT", "P01", "3", "quote", "教練叫我分享紀錄，但我不知道他會看到哪些，連睡眠跟心率都會給嗎？", A),
     ("INT", "P03", "3", "quote", "我想分享步數給家人，但不想讓他們看到我在哪裡運動。", A),
     ("OBS", "P02", "3", "observation", "受訪者在分享設定頁只看到全部分享或不分享兩個選項，猶豫後選擇不分享。", A),
     ("SUR", "P05", None, "survey_response", "問卷開放題：希望可以一項一項勾選要分享的資料，而且隨時可以收回。", A),
     ("INT", "P04", "1", "quote", "每日摘要一堆圖表跟英文縮寫，我看不懂 HRV 是什麼。", A),
     ("OBS", "P06", "1", "observation", "受訪者查看每日摘要時多次放大圖表，詢問研究者這條線代表什麼。", A),
     ("INT", "P02", "1", "quote", "如果直接用一句話告訴我今天活動量比平常多還是少，我就懂了。", A),
     ("INT", "P05", "2", "quote", "它建議我每天走一萬步，可是我的目標是膝蓋復健，不能走那麼多。", A),
     ("INT", "P01", "2", "quote", "我希望建議是根據我自己設定的目標，不是一般人的標準。", A),
     ("OBS", "P03", "2", "observation", "受訪者在設定目標頁面找不到自訂目標類型，只能選擇預設的步數目標。", A),
     ("INT", "P06", "2", "quote", "建議太多了，我只想知道下一步該做的一件事就好。", A),
     ("INT", "P04", "3", "quote", "分享出去的紀錄如果別人一直留言評論，我會有壓力。", A),
     ("INT", "P03", "1", "quote", "我其實喜歡看詳細的圖表，簡化成一句話對我來說資訊太少。", A),
     ("SUR", "P06", None, "survey_response", "問卷開放題：看到自己這週比上週進步，會覺得運動是有意義的。", A),
     ("MEMO", None, "3", "researcher_inference", "研究者推論：受訪者對分享的猶豫可能來自不確定資料會被如何使用（整理自 E01–E04；屬研究者推論，非使用者原話）。", A),
     ("INT", "P02", "3", "quote", "（合成示例：此段受訪者已撤回處理同意，內容不得使用。）", "restricted"),
     ("FG", "P05", "1", "quote", "焦點團體結論：我們這組都覺得，數字旁邊加一句白話說明最有幫助。", A),
     ("INT", "P01", "1", "quote", "看不懂的時候我就直接跳過，久了就不太打開這個 App。", A)],
    [("CL01", "逐項選擇要分享的資料並可隨時撤回", ["E01", "E02", "E03", "E04"]),
     ("CL02", "每日摘要用白話說明", ["E05", "E06", "E07", "E17", "E18"]),
     ("CL03", "建議依照個人自訂目標", ["E08", "E09", "E10"]),
     ("CL04", "建議精簡到下一步", ["E11"]),
     ("CL05", "分享後他人互動帶來壓力", ["E12"]),
     ("CL06", "看見進步帶來意義感", ["E14"]),
     ("CL07", "偏好詳細圖表", ["E13"])],
    [("CL01", 5), ("CL02", 4), ("CL03", 5), ("CL04", 3), ("CL05", 2), ("CL06", 3), ("CL07", 2)])

OUT.mkdir(parents=True, exist_ok=True)
for b in (C, D):
    p = OUT / f"{b['case_id']}.json"
    p.write_text(json.dumps(b, ensure_ascii=False, indent=2), encoding="utf-8")
    print(p)
