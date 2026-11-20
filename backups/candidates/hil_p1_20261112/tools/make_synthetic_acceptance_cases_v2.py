"""Writes the CORRECTED (v2) evidence-complete SYNTHETIC acceptance bundles
SYN_C_SLEEP_COMPLETE_V2 and SYN_D_ACTIVITY_COMPLETE_V2 into data/cases/.

The v1 bundles (tools/make_synthetic_acceptance_cases.py) are kept unchanged as
negative tests. Every correction below answers a G1 finding from the v1 runs
(see data/cases/SYNTHETIC_ACCEPTANCE_V2_CHANGELOG.md). Evidence IDs E01-E18 keep
their v1 meaning where possible; split-off material gets new IDs from E19.
Every participant, quote, observation and rating is fictional.

Usage: python tools/make_synthetic_acceptance_cases_v2.py data/cases
"""
import json
import sys
from pathlib import Path

OUT = Path(sys.argv[1])
VERSION = "v0.10-synthetic-acceptance-2"
NOTE = ("SYNTHETIC ACCEPTANCE FIXTURE v2 (corrected) - fictional participants and fictional research material "
        "written for engineering acceptance tests on 2026-11-09. Not real data; never use as research evidence. "
        "Supersedes v1 for testing only; v1 is kept as a negative test.")
A = "approved_for_processing"


def sources(prefix, fg_members, survey_note):
    return [
        {"source_id": f"SRC-{prefix}-INT", "source_type": "interview", "description": "半結構訪談逐字稿（虛構）"},
        {"source_id": f"SRC-{prefix}-OBS", "source_type": "observation", "description": "情境觀察紀錄（虛構；僅記錄可觀察行為）"},
        {"source_id": f"SRC-{prefix}-SUR", "source_type": "survey",
         "description": f"線上問卷開放題（虛構；{survey_note}）"},
        {"source_id": f"SRC-{prefix}-FG", "source_type": "focus_group",
         "description": f"焦點團體 FG-{prefix}-1 紀錄（虛構；成員 {'、'.join(fg_members)}；個別發言逐筆登錄）",
         "participant_ids": list(fg_members)},
        {"source_id": f"SRC-{prefix}-MEMO", "source_type": "researcher_memo",
         "description": "研究者分析備忘與焦點團體主持人摘要（虛構；非使用者原話）"},
    ]


def bundle(case_id, prefix, topic, target, questions, tasks, participants, contexts, srcs, evidence, clues,
           ratings):
    for s in srcs:
        s["consent_status"] = "approved_for_processing"
    direct = {"interview": True, "observation": True, "survey": True, "focus_group": True, "researcher_memo": False}
    methods = [{"method_type": s["source_type"], "direct_user_method": direct[s["source_type"]],
                "source_id": s["source_id"]} for s in srcs]
    ev = []
    for eid, src, pid, ctx, etype, text, consent in evidence:
        ev.append({"evidence_id": eid, "source_id": f"SRC-{prefix}-{src}",
                   "participant_id": f"{prefix}-{pid}" if pid else None,
                   "context_id": f"CTX-{prefix}{ctx}" if ctx else None, "evidence_type": etype, "text": text,
                   "source_locator": f"SRC-{prefix}-{src}/{pid or 'memo'}/{eid}", "consent_status": consent})
    return {
        "case_id": case_id, "bundle_version": VERSION, "fixture_note": NOTE,
        "supersedes_for_testing": {"case_id": case_id.removesuffix("_V2"),
                                   "bundle_version": "v0.10-synthetic-acceptance-1",
                                   "changelog": "data/cases/SYNTHETIC_ACCEPTANCE_V2_CHANGELOG.md"},
        "background_scope": {"topic": topic, "design_target": target, "research_questions": questions,
                             "main_tasks": tasks},
        "users_samples": {"population": "虛構參與者（合成驗收測試，非真實人物）",
                          "participants": [{"participant_id": f"{prefix}-{p}", **attrs} for p, attrs in participants]},
        "methods_sources": {"methods": methods, "sources": srcs},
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


C = bundle(
    "SYN_C_SLEEP_COMPLETE_V2", "SC",
    "合成驗收案例 v2：睡前 AI 提醒與使用者控制（證據完整、更正版）",
    "虛構的睡前放鬆提醒 App",
    ["使用者如何看待睡前提醒的頻率、時機與控制權？", "使用者需要什麼才會接受系統的睡眠建議？",
     "每週回顧如何支持自訂的作息目標？"],
    ["設定與暫停睡前提醒", "理解系統提出的睡眠建議", "回顧一週作息與目標進度"],
    [("P01", {"age_band": "25-34", "usage": "每日使用，夜貓型"}),
     ("P02", {"age_band": "35-44", "usage": "每週數次，常加班"}),
     ("P03", {"age_band": "18-24", "usage": "每日使用，學生"}),
     ("P04", {"age_band": "35-44", "usage": "每日使用，家有幼兒"}),
     ("P05", {"age_band": "25-34", "usage": "壓力期間才使用"}),
     ("P06", {"age_band": "45-54", "usage": "每日使用，輪班工作"})],
    [("1", {"environment": "一般平日夜晚，居家臥室 22:00–24:00", "task": "躺在床上使用手機、收到睡前提醒、查看睡眠建議",
            "user_goal": "準備入睡"}),
     ("2", {"environment": "加班晚歸或壓力大的夜晚，到家後（23:00 之後）", "task": "盥洗、短暫滑手機、收到睡前提醒",
            "user_goal": "放鬆後就寢"}),
     ("3", {"environment": "週末早晨或每週固定回顧時", "task": "查看一週睡眠與作息紀錄",
            "user_goal": "了解作息是否接近自訂目標"})],
    sources("SC", ["SC-P01", "SC-P04", "SC-P06"], "題目原文逐筆登錄於回覆前；問卷依情境分段"),
    [("E01", "INT", "P01", "1", "quote", "提醒一晚跳出四、五次，我會覺得被催，後來乾脆關掉通知。我希望自己決定一晚最多提醒幾次。", A),
     ("E02", "INT", "P03", "1", "quote", "我想要可以設定只在十一點後提醒一次，不要每半小時一次。", A),
     ("E03", "OBS", "P02", "2", "observation", "受訪者到家後約五分鐘內收到三則提醒，均未點開即滑掉，隨即進入浴室。", A),
     ("E04", "INT", "P05", "2", "quote", "壓力大的那幾天，我反而希望它多提醒我幾次，不然我會一直滑手機到兩點。", A),
     ("E05", "INT", "P04", "1", "quote", "它說我睡眠不足要早點睡，可是沒講根據什麼。我不知道它怎麼判斷的，就不太想照做。", A),
     ("E06", "INT", "P06", "1", "quote", "如果它告訴我是因為我這三天都超過一點才睡，我比較會接受這個建議。", A),
     ("E07", "SUR", "P02", "1", "survey_response",
      "問卷開放題（「睡前查看建議」段落，題目：「睡前查看睡眠建議時，你希望它告訴你什麼？」）：希望知道建議是看哪些資料算出來的。", A),
     ("E08", "OBS", "P04", "1", "observation", "受訪者點開建議詳情頁，找不到說明資料來源的區塊，停留約十秒後返回。", A),
     ("E09", "INT", "P01", "3", "quote", "週末我會想看這一週到底幾點睡，跟我自己定的目標差多少。", A),
     ("E10", "INT", "P03", "3", "quote", "目標是我自己訂的，每週看一次進度，我會比較有動力維持。", A),
     ("E11", "SUR", "P05", "3", "survey_response",
      "問卷開放題（「每週回顧」段落，題目：「你希望多久看一次自己的睡眠表現？為什麼？」）：每天的分數讓我焦慮，一週看一次比較剛好。", A),
     ("E12", "INT", "P06", "2", "quote", "加班到很晚回家的那幾天，我只想今晚先不要提醒；可是我常忘記再打開，最好明天它自己恢復。", A),
     ("E13", "OBS", "P03", "1", "observation", "受訪者在設定頁尋找暫停提醒的功能，最後是關閉整個 App 的通知才達成。", A),
     ("E14", "INT", "P02", "1", "quote", "提醒的文字很像在命令我，如果口氣溫和一點，我比較不會反感。", A),
     ("E15", "INT", "P04", "3", "quote", "早睡對我來說是為了隔天能好好陪小孩，它如果能把這件事連起來，我會更在意。", A),
     ("E16", "MEMO", None, "1", "researcher_inference",
      "研究者推論：一般平日睡前，受訪者對提醒的反感可能與缺乏控制感有關（整理自 E01、E13，皆屬 CTX-SC1；屬研究者推論，非使用者原話）。", A),
     ("E17", "INT", "P05", "2", "quote", "（合成示例：此段受訪者已撤回處理同意，內容不得使用。）", "restricted"),
     ("E18", "FG", "P01", "1", "quote", "（焦點團體 FG-SC-1 發言）如果睡前能先知道今晚大概幾點會提醒，我心裡比較有底，不會一直等它跳出來。", A),
     ("E19", "INT", "P02", "2", "quote", "（訪談中回顧 E03 觀察片段）那時候剛到家只想先洗澡，提醒一直跳出來我就直接滑掉，不是不想睡，是時間不對。", A),
     ("E20", "FG", "P06", "1", "quote", "（焦點團體 FG-SC-1 發言）我同意，先知道接下來會發生什麼，被提醒的時候比較不會嚇一跳。", A),
     ("E21", "MEMO", None, "1", "researcher_inference",
      "主持人摘要（FG-SC-1，成員 SC-P01、SC-P04、SC-P06；研究者整理，非逐字、非使用者原話）：SC-P01 與 SC-P06 表示事先知道當晚的提醒安排會比較安心；SC-P04 未對此發言。", A)],
    [("CL01", "能依自己的狀況決定一晚被提醒的次數", ["E01", "E02"]),
     ("CL02", "提醒的時機配合自己的作息，不在還沒準備好時打斷", ["E02", "E03", "E19"]),
     ("CL03", "能在特定夜晚停止提醒，之後不必自己記得恢復", ["E12", "E13"]),
     ("CL04", "壓力大的夜晚希望多被提醒、協助自己放下手機（與 CL01 方向相反，情境不同）", ["E04"]),
     ("CL05", "理解系統為什麼提出這個睡眠建議", ["E05", "E06"]),
     ("CL06", "知道建議用了哪些個人資料", ["E07", "E08"]),
     ("CL07", "每週回顧作息與自訂目標的差距", ["E09", "E10"]),
     ("CL08", "以不引發焦慮的頻率回顧睡眠表現", ["E11"]),
     ("CL09", "提醒的語氣不讓人覺得被命令", ["E14"]),
     ("CL10", "建議與自己早睡的個人理由連結", ["E15"]),
     ("CL11", "睡前事先知道當晚會被如何提醒", ["E18", "E20"])],
    [("CL01", 5), ("CL02", 4), ("CL03", 4), ("CL04", 3), ("CL05", 4), ("CL06", 3), ("CL07", 3), ("CL08", 3),
     ("CL09", 2), ("CL10", 3), ("CL11", 3)])

D = bundle(
    "SYN_D_ACTIVITY_COMPLETE_V2", "SD",
    "合成驗收案例 v2：健康活動回顧與資料分享權限（證據完整、更正版）",
    "虛構的健康活動紀錄 App",
    ["使用者如何決定分享哪些活動資料？", "使用者需要什麼才能看懂每日活動摘要？", "活動建議如何符合個人目標？"],
    ["設定活動資料的分享範圍", "閱讀每日活動摘要", "依個人目標接收活動建議"],
    [("P01", {"age_band": "25-34", "usage": "每週上健身房三次"}),
     ("P02", {"age_band": "45-54", "usage": "每日散步"}),
     ("P03", {"age_band": "18-24", "usage": "跑步社團成員"}),
     ("P04", {"age_band": "35-44", "usage": "偶爾使用"}),
     ("P05", {"age_band": "55-64", "usage": "膝蓋復健中"}),
     ("P06", {"age_band": "25-34", "usage": "每日使用，重視數據"})],
    [("1", {"environment": "每晚在家", "task": "查看當日活動摘要（含本週與上週比較）",
            "user_goal": "知道今天活動量是否足夠、這週是否進步"}),
     ("2", {"environment": "運動後在健身房或戶外", "task": "查看活動建議、安排下一次運動", "user_goal": "安排下一次運動"}),
     ("3", {"environment": "家人或教練要求分享紀錄時", "task": "決定分享範圍", "user_goal": "分享必要資料並保有隱私"})],
    sources("SD", ["SD-P02", "SD-P04", "SD-P05"], "題目原文逐筆登錄於回覆前；問卷依情境分段"),
    [("E01", "INT", "P01", "3", "quote", "教練叫我分享紀錄，但我不知道他會看到哪些，連睡眠跟心率都會給嗎？", A),
     ("E02", "INT", "P03", "3", "quote", "我想分享步數給家人，但不想讓他們看到我在哪裡運動。", A),
     ("E03", "OBS", "P02", "3", "observation", "受訪者在分享設定頁只看到全部分享或不分享兩個選項，猶豫後選擇不分享。", A),
     ("E04", "SUR", "P05", "3", "survey_response",
      "問卷開放題（「分享紀錄」段落，題目：「分享活動紀錄給家人或教練時，你希望能怎麼控制？」）：希望可以一項一項勾選要分享的資料，而且隨時可以收回。", A),
     ("E05", "INT", "P04", "1", "quote", "每日摘要一堆圖表跟英文縮寫，我看不懂 HRV 是什麼。", A),
     ("E06", "OBS", "P06", "1", "observation", "受訪者晚上在家查看每日摘要時多次放大圖表，詢問研究者這條線代表什麼。", A),
     ("E07", "INT", "P02", "1", "quote", "如果直接用一句話告訴我今天活動量比平常多還是少，我就懂了。", A),
     ("E08", "INT", "P05", "2", "quote", "它建議我每天走一萬步，可是我的目標是膝蓋復健，不能走那麼多。", A),
     ("E09", "INT", "P01", "2", "quote", "我希望建議是根據我自己設定的目標，不是一般人的標準。", A),
     ("E10", "OBS", "P03", "2", "observation", "受訪者在設定目標頁面找不到自訂目標類型，只能選擇預設的步數目標。", A),
     ("E11", "INT", "P06", "2", "quote", "建議太多了，我只想知道下一步該做的一件事就好。", A),
     ("E12", "INT", "P04", "3", "quote", "分享出去的紀錄如果別人一直留言評論，我會有壓力。", A),
     ("E13", "INT", "P03", "1", "quote", "我其實喜歡看詳細的圖表，簡化成一句話對我來說資訊太少。", A),
     ("E14", "SUR", "P06", "1", "survey_response",
      "問卷開放題（「每日摘要」段落，題目：「摘要中的本週與上週比較對你有什麼意義？」）：看到自己這週比上週進步，會覺得運動是有意義的。", A),
     ("E15", "MEMO", None, "3", "researcher_inference",
      "研究者推論：受訪者對分享的猶豫可能來自不確定資料會被如何使用（整理自 E01–E04，皆屬 CTX-SD3；屬研究者推論，非使用者原話）。", A),
     ("E16", "INT", "P02", "3", "quote", "（合成示例：此段受訪者已撤回處理同意，內容不得使用。）", "restricted"),
     ("E17", "FG", "P05", "1", "quote", "（焦點團體 FG-SD-1 發言）數字旁邊如果有一句白話，我就知道它在說什麼。", A),
     ("E18", "INT", "P01", "1", "quote", "看不懂的時候我就直接跳過，久了就不太打開這個 App。", A),
     ("E19", "INT", "P02", "3", "quote", "（訪談中回顧 E03 觀察片段）我不知道『全部分享』到底包含哪些東西，乾脆就不分享了。", A),
     ("E20", "FG", "P04", "1", "quote", "（焦點團體 FG-SD-1 發言）像 HRV 這種縮寫，旁邊寫中文說明就好。", A),
     ("E21", "MEMO", None, "1", "researcher_inference",
      "主持人摘要（FG-SD-1，成員 SD-P02、SD-P04、SD-P05；研究者整理，非逐字、非使用者原話）：SD-P04 與 SD-P05 表示數字旁加一句白話說明有幫助；SD-P02 未對此發言。SD-P03 未參加本場。", A)],
    [("CL01", "分享前知道對方會看到哪些資料", ["E01", "E03", "E19"]),
     ("CL02", "只分享自己選定的資料項目", ["E02", "E04"]),
     ("CL03", "已分享的資料可以隨時收回", ["E04"]),
     ("CL04", "分享後不因他人評論而有壓力", ["E12"]),
     ("CL05", "看得懂每日摘要中的數字、縮寫與圖表", ["E05", "E06", "E17", "E18", "E20"]),
     ("CL06", "快速知道今天活動量比平常多或少", ["E07"]),
     ("CL07", "能看到詳細的活動資料（與 CL06 偏好相反）", ["E13"]),
     ("CL08", "建議符合自己的目標與身體狀況", ["E08", "E09"]),
     ("CL09", "能設定符合自己情況的目標類型", ["E10"]),
     ("CL10", "清楚知道下一步該做什麼", ["E11"]),
     ("CL11", "從看見進步中感到運動有意義", ["E14"])],
    [("CL01", 5), ("CL02", 5), ("CL03", 4), ("CL04", 2), ("CL05", 4), ("CL06", 3), ("CL07", 2), ("CL08", 5),
     ("CL09", 3), ("CL10", 3), ("CL11", 3)])

OUT.mkdir(parents=True, exist_ok=True)
for b in (C, D):
    p = OUT / f"{b['case_id']}.json"
    if p.exists() and json.loads(p.read_text(encoding="utf-8")) != b:
        raise SystemExit(f"refusing to overwrite a different {p.name}; bump the fixture version instead")
    p.write_text(json.dumps(b, ensure_ascii=False, indent=2), encoding="utf-8")
    print(p)
