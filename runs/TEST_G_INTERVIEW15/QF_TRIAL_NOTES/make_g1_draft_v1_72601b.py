import json
import pathlib
import sys

ROOT = pathlib.Path(sys.argv[1])
P = "E-SRC-INT-"


def e(*ks):
    return [P + k for k in ks]


DRAFT = "（Claude 起草，研究者審閱後才生效）"
needs = [
    {"need_id": "UR01", "action": "revise",
     "text": "在設計初期能得到合理的產品結構與清楚方向，理解結構並由自己判斷是否合理，減少需要做選擇與確認方向時的壓力",
     "correct_note": "『透過圖像、拆件與說明理解結構』是 S01-0016 提出的呈現手段，改列為 Stage 2 構想，不再寫在需求文字；原有的『上傳設計圖自動產生拆解結構』構想保留。",
     "rationale": DRAFT + "語意 QC d784818c：把呈現手段（圖像、拆件、說明）移出需求文字，與 UR15、UR19 的處理一致。語意 QC b9eacd43：S01-0006 陳述『需要做選擇與方向確認，容易產生壓力』，只被本 UR 引用，因此把壓力寫進需求文字，避免情感內容遺失。分類維持 behavioral/function。"},
    {"need_id": "UR05", "action": "revise",
     "text": "事情多、思緒亂時，能得到任務優先順序的建議或比較依據（含各項不做的後果），以決定先做什麼，減輕執行中的心理負擔",
     "correct_note": "『排序決定權在使用者』只有 S10-0016 支持；S05-0015 希望工具找出最優解、S10-0015 希望工具排出優先順序。由工具排序或由使用者決定是受訪者差異，已記為衝突，不再寫成單一結論。",
     "add_conflicts": [{"kind": "other", "evidence_ids": e("S05-0015", "S10-0015", "S10-0016"),
                        "description": "排序由誰決定的偏好不同：S05-0015 希望工具找出最優解；S10-0015 希望工具排出優先順序；S10-0016 希望列出後果後由自己決定。",
                        "rationale": "兩種偏好都有直接陳述，需求文字改為『建議或比較依據＋自己決定先做什麼』，同時涵蓋兩者；如何呈現屬 Stage 2。",
                        "resolution": "participant_difference"}],
     "rationale": DRAFT + "語意 QC 2331353f：整合後的單一結論掩蓋了受訪者差異；改寫需求文字並新增衝突紀錄。"},
    {"need_id": "UR06", "action": "keep",
     "rationale": DRAFT + "待審原因是與 UR07 的提醒強度偏好相反（衝突 4445713c）。兩項都有直接證據，分開保留；不在 G1 選邊。"},
    {"need_id": "UR07", "action": "keep",
     "rationale": DRAFT + "同 UR06。分類維持 reflective/emotion：核心是被陪伴與情緒安撫，不只是提醒頻率；替代分類 behavioral/use 已列在分類覆核。"},
    {"need_id": "UR08", "action": "revise",
     "text": "做不完時能調整計畫份量，並在結束後回顧，不需對自己過度要求",
     "remove_evidence_ids": e("S03-0018"),
     "correct_details": {"integration_note": "C15：依實際狀況調整計畫份量並在結束後回顧（S03-0016、S03-0017）；『不對自己過度要求』見 S03-0010。S03-0018『可以自由調整』沒有說明調整對象，不再引用於本 UR。"},
     "rationale": DRAFT + "語意 QC cbac24b3：S03-0018 的『可以自由調整』緊接在『操作頁面簡單可愛』之後，對象不明，移除；直接依據 S03-0016、S03-0017 已足夠。候選 C38 改為只對應 UR20、UR21。"},
    {"need_id": "UR09", "action": "revise",
     "text": "能看見自己完成的小步驟與長期累積的進展，從中得到成就感、持續動力與對自身能力的信心（含與同儕或過去的自己比較時產生的自我懷疑）",
     "correct_details": {"support_type": "inferred",
                         "support_note": "成就感與累積進展有直接陳述（S13-0018、S02-0016）；自我懷疑部分為推論：S02-0005、S02-0008 陳述同儕比較帶來焦慮並懷疑自己，S03-0014 陳述與過去的自己相比學習能力下降的焦慮，三者都沒有提出需求。依保守原則整項標為 inferred。"},
     "rationale": DRAFT + "語意 QC f8676f36：推論部分不能用 direct 涵蓋，比照 Run G 第三輪 UR01 的處理改標 inferred。語意 QC be3fdb0e：S03-0014 的比較對象是過去的自己，不是同儕，因此把文字改為『與同儕或過去的自己比較』，讓文字與證據一致。【替代方案】把 C18 拆成獨立的推論型 UR：語意上較乾淨，但 UR 數會到 26，觸發阻擋（≥26）。"},
    {"need_id": "UR10", "action": "keep",
     "rationale": DRAFT + "S13-0016 直接陳述；分類維持 reflective/emotion（找回投入理由屬意義感）。替代分類 reflective/function 已列在分類覆核。"},
    {"need_id": "UR11", "action": "revise",
     "correct_details": {"support_type": "inferred",
                         "support_note": "S07-0017 直接提出想看見同學或朋友現在在做什麼；『知道別人也在承受壓力而不孤單』來自 S02-0021、S03-0021 的現行調適經驗，沒有對工具提出需求，屬推論。依保守原則整項標為 inferred。"},
     "rationale": DRAFT + "語意 QC ff4c5f8b：推論部分改為明確標示；需求文字不變。另見衝突 37158e2f：同儕可見性對 S02 可能加重比較焦慮。"},
    {"need_id": "UR13", "action": "revise",
     "text": "能快速找到並取用符合當下設計動作的 AI 生圖／修圖等工具",
     "correct_note": "『把各種設計工具集中在一處使用』（S04-0022『需要一個可以統整所有設計工具的app』）是受訪者提出的解法，只留作 Stage 2 構想，不寫在需求文字。",
     "rationale": DRAFT + "語意 QC 86300727：解法不寫進需求。核心需求依 S04-0016『我更希望它幫我找到適合的工具』。僅 S04 一人提出，證據偏少，已註記。"},
    {"need_id": "UR14", "action": "split",
     "split_into": [
         {"need_id": "UR14",
          "text": "在建模與實體模型製作時得到協助，讓腦中的造型與結構能如預期做出來，減少拆件列印、尺寸、公差與製程問題、重複處理細節的時間與做不出來的挫折",
          "evidence_ids": e("S08-0015", "S09-0015", "S09-0017", "S09-0018", "S07-0014", "S12-0003", "S01-0014", "S03-0008",
                            "S04-0014", "S15-0014", "S07-0022", "S08-0018", "S08-0014", "S14-0003"),
          "experience_level": "behavioral", "design_category": "function", "secondary_levels": ["visceral"],
          "secondary_categories": ["form"]},
         {"need_id": "UR26", "text": "在渲染、場景修圖與展板排版時得到協助，更省時並做出理想效果",
          "evidence_ids": e("S09-0015", "S04-0014", "S14-0003"),
          "experience_level": "behavioral", "design_category": "function", "secondary_levels": ["visceral"],
          "secondary_categories": ["form"]}],
     "rationale": DRAFT + "語意 QC 26745c70：建模／實體模型的『做得出來』與渲染／展板的『省時』，預期結果不同，可分別滿足；這也符合研究者先前『製作類需求屬研究範圍，保留有證據支持的獨立需求』的原則（RD-ULC-TIER-20261118 B10）。C27『提升自己的實體模型製作能力』（S07-0022）留在 UR14，屬達成同一需求的另一種途徑（學習，而非由工具代勞），由 Stage 2 處理，不刪除。UR26 只有 3 則證據，而且三則同時提到建模，證據偏薄。【替代方案】不拆、只改文字：UR 數維持 24，但 G1-02 的複合需求疑慮仍在。"},
    {"need_id": "UR16", "action": "revise",
     "text": "組員、老師或產學端意見分歧時，能把各方想法與待確認事項攤開、看見差異，整理成共識與可往下做的方向，減少無法達成共識的壓力",
     "add_evidence_ids": e("S13-0005"),
     "rationale": DRAFT + "語意 QC d334c1b8：案例證據 S13-0005『與產學端討論意見分歧…彙整大量意見』直接支持產學端，原本只是沒被引用，因此補上證據而不刪字。語意 QC fe316fb8：S05-0023『與組員有無法共識的壓力』寫進需求文字。"},
    {"need_id": "UR17", "action": "keep",
     "rationale": DRAFT + "S11-0015、S10-0022 直接陳述；分類維持 behavioral/function，掌控感寫在文字中。替代分類 reflective/emotion 已列在分類覆核。"},
    {"need_id": "UR18", "action": "revise",
     "text": "團隊合作時能清楚分工，知道誰還沒完成、自己的部分何時能開始，減少被前置延誤壓縮、怕來不及完成自己部分的擔心，以及分配不均的不平衡感",
     "rationale": DRAFT + "語意 QC 02bfbd97：S15-0013『為甚麼自己做特別多，很不平衡』與 S05-0008『怕準備的東西到最後一刻才出現，自己的部分就沒辦法好好完成』的情感內容寫進需求文字。情境分析指出 S05-0008 是否指組員無法確定，研究者審閱時請確認。"},
    {"need_id": "UR19", "action": "revise",
     "text": "資訊、進度與時程的呈現簡潔直覺，一眼就能看懂",
     "correct_note": "條列、分類、時間表／時間軸、視覺化流程等具體格式是受訪者提出的呈現方式，偏好不同（S11-0017 時間表就好、S14-0017 條列式就好、S10-0017 視覺化流程），屬 Stage 2 的設計選項，不寫在需求文字。",
     "rationale": DRAFT + "語意 QC 7c332d1b：需求文字與 ambiguity_note 矛盾；保留各證據共同的需求（直覺、一眼看懂），格式移到 Stage 2。分類維持 behavioral/form。"},
    {"need_id": "UR21", "action": "keep",
     "rationale": DRAFT + "『可愛』是本能層外觀偏好，與 UR19 的資訊清晰（行為層）分類不同，依整合規則不合併。只有 S03-0018 一則證據，證據薄弱，研究者審閱時請確認是否保留。"},
    {"need_id": "UR22", "action": "exclude", "exclusion_kind": "project_constraint",
     "rationale": DRAFT + "比照研究者在 Run G 的決定 D2（RD-G1C-20261118）：『免費使用』是費用條件，屬專案使用限制，不是設計功能；改列專案使用限制，不列入 UR 計數。UR22 原文、證據 S04-0018、S12-0018 與候選 C40 全部保留。"},
    {"need_id": "UR23", "action": "keep",
     "rationale": DRAFT + "S08-0022、S03-0022 直接陳述；分類 behavioral/emotion 與 Run G 同類需求（最終 UR25）一致。它描述使用者自身的行為結果，已在 ambiguity_note 註明，主分類由研究者確認。"},
    {"need_id": "UR24", "action": "revise",
     "text": "減少趕工期間睡眠不足與疲累，以及長時間使用滑鼠鍵盤造成的手腕痛，避免身體狀況拖垮做事效率與品質",
     "rationale": DRAFT + "語意 QC d87202ef：文字改為同時涵蓋 C42（趕工期間的睡眠與疲累）與 C43（不限趕工、因長時間使用滑鼠鍵盤造成的手腕痛本身）。比照研究者在 Run G 把手腕痛併入身體狀況 UR 的決定，維持一項。support_type 維持 inferred。【替代方案】拆成兩項：UR 數會到 26，觸發阻擋。"},
    {"need_id": "UR25", "action": "keep",
     "rationale": DRAFT + "S01-0018、S05-0018 直接陳述持續使用的條件；分類維持 reflective/function。"},
]
draft = {"g1_adjudication": {
    "needs": needs,
    "candidates": [
        {"candidate_id": "C38", "formal_need_ids": ["UR20", "UR21"], "reason": DRAFT + "S03-0018 的『可以自由調整』對象不明，不再對應 UR08。"},
        {"candidate_id": "C32", "add_evidence_ids": e("S13-0005"), "reason": DRAFT + "補上直接提到產學端意見分歧的 S13-0005。"},
        {"candidate_id": "C29", "formal_need_ids": ["UR26"], "reason": DRAFT + "渲染、排展板與圖面製作協助拆成 UR26。"}],
    "conflicts": [
        {"issue_id": "309d852ad1b8f1ae", "resolution": "context_dependent_difference",
         "rationale": DRAFT + "S02-0012 說的是『最困難的』（不知道怎麼開始、沒有動力），S02-0023 說的是『對我影響最大的』（任務量太多），兩句回答的是不同面向，兩者都保留。訪談提問沒有提供，所以這是依文字的判讀；下游引用 S02 時須各依其面向，不可只取一句。"},
        {"issue_id": "4445713ce4e6da63", "resolution": "participant_difference",
         "rationale": DRAFT + "S05 希望被積極督促；S13 不想被一直催稿；S03 不想被責備。屬不同受訪者的偏好差異，UR06 與 UR07 分開保留。G1 不選邊，提醒強度的處理屬 Stage 2 的設計決定。"},
        {"issue_id": "37158e2f6c207798", "resolution": "real_conflict_keep_both",
         "rationale": DRAFT + "看見同儕狀態的效果確實相反：S07 會被帶動，S02 會因比較而焦慮，S02 本人兩面都有。UR11 與 UR09 都保留；Stage 2 處理同儕可見性時必須評估負向影響，不可假設對所有人都是正面（對應 Run G DR21 的教訓）。"}],
    "other_issues": [
        {"issue_id": "051e48e389ee791d", "response": "accept",
         "rationale": DRAFT + "情境分析的資料品質提醒已讀：訪談提問沒有提供；S07、S08、S09、S11、S14 各有 4 筆逐字重複，視為同一則陳述；跨受訪者措辭相似；本案為 TEST ONLY 模擬訪談。這些限制已記錄，不影響本輪 UR 判斷；任何依出現次數的判斷都不採用。"}],
    "advisory_responses": [
        {"issue_id": i, "response": r} for i, r in (
            ("d784818cebd16246", "agree"), ("b9eacd4388f23b70", "agree"), ("2331353f1112749d", "agree"),
            ("cbac24b345cb979e", "agree"), ("f8676f36ddb59925", "agree"), ("be3fdb0e31b4c099", "agree"),
            ("ff4c5f8bd054aa1a", "agree"), ("86300727656c54ea", "agree"), ("26745c70e756fa74", "agree"),
            ("d334c1b8d6405dad", "disagree"), ("fe316fb8e1065136", "agree"), ("02bfbd97df326580", "agree"),
            ("7c332d1bdf975fa6", "agree"), ("d87202efc692a62b", "noted"))]}}
out = ROOT / "runs/TEST_G_INTERVIEW15/G1_adjudication_draft_RUN-20261119T014433-72601b.json"
out.write_text(json.dumps(draft, ensure_ascii=False, indent=2), encoding="utf-8")
(ROOT / "runs/TEST_G_INTERVIEW15/targeted_revision_RUN-20261119T014433-72601b.payload.json").write_text(
    '{"revision_scope": "targeted"}\n', encoding="utf-8")
print("written", out)
