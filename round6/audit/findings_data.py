# Round 6 findings. class: A software defect · B methodological inconsistency · C evidence limitation · D uncertain analytical
# judgment · E researcher decision required · F correct behavior.  applied: yes / no (proposal only) / n.a.
CLS = {"A": "確認的軟體缺陷", "B": "方法學不一致", "C": "證據限制", "D": "不確定的分析判斷", "E": "需研究者決定", "F": "行為正確"}
F = []
def add(id, stage, agent, check, cls, loc, problem, sev, rec, applied, verif, auth):
    F.append(dict(id=id, stage=stage, agent=agent, check=check, cls=cls, location=loc, problem=problem, severity=sev,
                  recommendation=rec, applied=applied, verification=verif, authority=auth))
# ---------------- software defects
add("F-A01", "匯出（全階段）", "引擎／匯出", 25, "A", "exports/model.py execution_label；pdf*.py 頁尾", "所有沙盒副本共用母執行 run_id，匯出無法分辨輪次與沙盒", "中", "匯出識別列與頁尾改用執行標籤（目錄名）", "是", "test_every_sandbox_copy_has_its_own_execution_label；a25 重驗頁尾含標籤", "無（軟體）")
add("F-A02", "G3 匯出", "引擎／匯出", 12, "A", "exports/model.py mark_simulated_provenance；xlsx.py；pdf.py", "67 格 SIMULATED SOC 值在 Excel 的 SOC 來源被標為「人工審查」", "高", "來源為模擬者一律標「模擬 SIMULATED（非研究結果）」並加圖例", "是", "test_simulated_cell_is_never_a_human_review；R5 重匯出 0 格誤標；export_check pass", "無（軟體）")
add("F-A03", "匯出", "引擎／匯出", 25, "A", "exports/pdf_v0108.py（第9頁頁尾）", "頁尾寫手冊 v0.10.8（建立時規則集），非現行手冊 v0.10.10-dev", "低", "顯示現行手冊標籤並保留規則集名稱", "是", "test_manual_label_names_the_governing_manual；a25", "無（軟體）")
add("F-A04", "G2 人工監督", "引擎／評估資格", 20, "A", "rules_v01010.k_review_status；evaluation_mode.eligibility", "「33/33 k 已審查」把 15 項研究者佔位 k=1 計為證據審查", "高", "分開計數：18 項證據導出已審查＋15 項佔位；佔位不計入 researcher_review", "是", "test_placeholder_is_not_counted_as_an_evidence_review", "無（軟體）")
add("F-A05", "G3／G4 核准", "協調治理（引擎）", 19, "A", "workflow.Coordinator._gate_decided_by_simulation", "依模擬決定通過的 G3／G4 核准沒有 simulated 旗標，可能被誤讀為真實核准", "高", "核准 payload 加 simulated_decision 與說明（向前有效）；歷史記錄不改寫", "是（向前）", "test_simulated_decision_on_this_gate_marks_the_approval；test_simulated_waiver_marks_the_approval", "歷史核准的處理由研究者決定（見 F-E03）")
add("F-A06", "G2 放行／匯出", "引擎／匯出", 19, "A", "exports/xlsx_v0109.py；pdf_v0109.py", "「Gate 歷史有效、依賴 current」與「G2 放行 BLOCKED」並存卻未並排說明", "中", "加入「G2 放行（R11）」列", "是", "a25 重驗；匯出檢查通過", "無（軟體）")
add("F-A07", "全階段（基線保護）", "引擎／sandbox", 21, "A", "sandbox.entries_fingerprint；memory.sqlite access 表", "母執行 memory.sqlite 整檔雜湊因稽核式讀取而漂移，無法證明資料未變", "中", "新增只比對 entries 內容的指紋", "是", "test_reads_change_the_file_hash_but_not_the_entries；234 筆 entries 指紋前後相同", "無（軟體）")
add("F-A08", "匯出", "引擎／匯出", 24, "A", "exports/model.py _soc_reviews", "（我修 F-A02 時自造）條件 A 路徑 UnboundLocalError，使 11 個測試出錯", "中", "提前初始化", "是", "全套測試由 11 個錯誤回到全數通過", "無（軟體）")
add("F-A09", "G1–G4 議題治理／匯出", "引擎／issue_registry", 25, "A", "issue_registry.relabel_unverified；Excel「評估模式與資格」議題治理分類", "匯出顯示「已驗證解決 228」，嚴格 R09 的 VERIFIED_RESOLVED 為 0（228 項只是 REVISION_APPLIED）", "高", "標籤改為「已修訂且不再被偵測（舊稱已驗證解決；依 R09 尚未達 VERIFIED_RESOLVED）」；計數與鍵不變", "是", "test_unverified_closure_is_not_labelled_verified；R5 重匯出已更正", "無（軟體）；是否把這 228 項核定為 VERIFIED_RESOLVED 屬研究者（F-E01）")
add("F-A10", "G2 事後更正／匯出", "引擎／annotate", 25, "A", "exports/annotate.corrections_text", "匯出寫「研究者決定 46 項操作，已驗證 46」，但 46 項全是模擬覆核者決定；「已驗證」為操作層，易與議題驗證混淆", "高", "改為「0 項研究者決定、46 項模擬覆核者決定（SIMULATED）；操作已套用並通過重驗 46（不等於議題 VERIFIED_RESOLVED）」", "是", "test_simulated_correction_is_not_a_researcher_decision；R5 重匯出已更正", "無（軟體）")
# ---------------- Stage G1: evidence / needs
add("F-F09", "G1", "需求結構化／情境分析", 1, "F", "a01_evidence.json", "證據完整性：69 則原始證據＝執行紀錄 69 則（文字／受訪者／位置／雜湊逐筆一致），無重複；45 則被 UR 引用，24 則未引用", "資訊", "無須修正；「45 則被引用」≠「訪談只有 45 則」——完整授權資料是 69 則、8 位受訪者", "不適用", "確定性比對（a01）", "—")
add("F-C02", "G1", "需求結構化", 1, "C", "E-SRC-INT01-0054（P07「空氣調節」）", "24 則未引用證據中 23 則確為 context_only；1 則（E-0054）含糊：被列為最大優點、已移出 UR01 且無其他 UR 承接", "低", "研究者決定是否補訪談或建立承接 UR（見 F-D02）", "否（提案）", "審查代理＋獨立覆核（MISSING-1：不確定）", "研究者")
add("F-C03", "G1→G2", "需求結構化／QFD 轉譯", 1, "C", "a01：15 則證據被多個 UR 引用", "同一則複合回答被多個 UR／DR 引用（如 E-0004 於 UR04／16／20；E-0013 於 UR04／08／16／20）；DR 的 user_evidence_ids 含主要支持其他 UR 的證據（證據墊高疑慮）", "中", "區分直接證據與次要關聯證據；確認每個 UR 只取自己的子句", "否（提案）", "審查代理（B 覆蓋審查）", "研究者／QFD 轉譯代理修訂")
add("F-D01", "G1", "需求結構化", 2, "D", "r6_A completeness.misread_or_overgeneralized", "8 項 UR 有讀偏、過度概括或無支持的推論（UR01、04、07、14、27、28、29、31），例如 UR14-B 以「聽說」作需求支持（E-0014）", "中", "逐項由研究者核定修訂文字或證據（不新增 UR）", "否（提案）", "獨立覆核：8／8 同意", "研究者")
add("F-D02", "G1", "需求結構化", 2, "D", "MISSING-1", "缺漏需求候選：保留既有空氣調節與空氣循環效果（E-0054、E-0063，少數）", "低", "僅候選；不得無證據新增 UR；若建立，k 為 null 或補訪談後重判", "否（提案）", "獨立覆核：不確定（兩人用詞不同，是否同一目的證據不足）", "研究者")
add("F-D03", "G1", "需求結構化", 3, "D", "r6_A split_merge", "5 個拆分候選（UR01、UR06、UR13、UR14、UR29），0 個合併建議；UR13-B 與 UR12 是否重複、UR29 的 E-0059 含兩個陳述", "中", "由研究者以 R01 程序決定；拆分後各子需求 k 必須自證據重判，不得複製或平均", "否（提案）", "獨立覆核：UR01／06／14 同意，UR13／29 不確定", "研究者")
add("F-D04", "G1", "需求結構化", 4, "D", "UR32 分類", "UR32 經驗層 visceral→behavioral 的提案：形體類別同意，但兩種經驗層都缺證據（E-0060 只有三個字）", "低", "補訪談確認用途後再判；不應現在改", "否（提案）", "獨立覆核：不確定", "研究者")
add("F-E06", "G1", "需求結構化", 5, "E", "r6_A contradictions", "辨識 10 對矛盾需求（含已登記 4 對），皆可共存、須保留少數偏好；新辨識的 6 對尚未登記為 need_tension 記錄", "中", "研究者在 G1 以 R08 流程登記（UR29~UR30、UR05~UR14、UR08~UR09、UR20~UR21、UR15~UR28、UR01~UR10）", "否（提案）", "審查代理（未獨立覆核）", "研究者")
add("F-D06", "G1", "品質檢核（歷史）", 1, "D", "a01 quote_findings", "3 筆歷史 G1 引號用法不嚴謹（候選 C41、dedup_review 註記、UR13 整合註記），未把非受訪者原話歸為受訪者", "低", "措辭修訂即可", "否", "決定性引文檢查", "研究者（G1 修訂）")
# ---------------- Stage G2: k, DR, coverage, matrix, roof
add("F-B01", "G2", "需求結構化／研究者", 6, "B", "human/importance；k_audit", "15 項 k=1 是研究者佔位規則（代理棄權後的最低錨點），不是證據導出的重要度；它們仍參與 h=Σk·r 計算", "高", "提案：15 項改為 null（未評估≠0）；補訪談後以證據重判；在此之前排名須標註此限制", "否（提案）", "獨立覆核：15／15 同意改 null", "研究者")
add("F-D07", "G2", "需求結構化", 6, "D", "UR26（3→2）、UR08（3→2）、UR13（2→null）", "UR26 的 k：證據全是現有優點、後果為反推且大半含在 UR01，卻仍提 2；與只有優點者改 null 的處理不一致", "中", "研究者決定 UR26 為 2 或 null；UR08 3→2 與 UR13→null 覆核同意", "否（提案）", "獨立覆核：UR26 不確定；UR08、UR13 同意", "研究者")
add("F-D08", "G2", "QFD 轉譯", 7, "D", "r6_B dr_quality", "7 項 DR 有品質問題：DR08／11／15／16／23／24 偏籠統（vague）、DR04／15 標 redundant、DR23 技術性過高；DR25 的搬運推論未標示", "中", "改為釐清邊界／補具體系統行為；由 QFD 轉譯代理在研究者授權下修訂", "否（提案）", "獨立覆核：5 同意、2 不確定（DR04、DR15 的 redundant 標籤比描述強）", "研究者")
add("F-D09", "G2", "QFD 轉譯", 8, "D", "r6_B coverage", "覆蓋四軌審查：UR07、UR31 PARTIAL→UNCERTAIN（需求本身不明）；UR23、UR24 FULL→PARTIAL（DR 無具體系統行為）；UR14-B、UR13-B 沒有任何 DR", "中", "研究者決定新增 DR 或明確排除；UR07／UR31 補訪談", "否（提案）", "獨立覆核：9 同意、UR14 不確定", "研究者")
add("F-F01", "G2", "QFD 轉譯", 9, "F", "stage_ab：1056 格", "完整 33×32=1056 矩陣已評估（非零 47、零 1009、null 0）；階段B 103 格逐格審查：101 維持、1 下調；沒有非零配額；稀疏本身不是缺陷", "資訊", "不為加密矩陣而加分", "不適用", "確定性＋語意審查＋覆核", "—")
add("F-D10", "G2", "QFD 轉譯", 10, "D", "DR14×UR17；3 項新增 0→1 候選", "DR14×UR17 3→1（覆核同意）；新增候選 DR06×UR04（覆核不同意，有加密矩陣之嫌）、DR10×UR10（不確定）、DR15×UR13（同意）", "低", "僅作情境分析；是否採用由研究者", "否（提案）", "獨立覆核（見交付 4）", "研究者")
add("F-B02", "G2", "QFD 轉譯（審查代理）", 10, "B", "DR08×UR07 7→5、DR32×UR31 7→5", "審查提案以「需求證據不足」降低 r——混用了證據強度與設計對應；r 衡量設計對應", "中", "不要以降 r 處理證據限制；證據限制應在 UR 層（UNCERTAIN／補訪談）與覆蓋軌道處理", "否", "獨立覆核指出此不一致（兩項皆「不確定」）", "研究者（確認方法學）")
add("F-D11", "G2→G4", "QFD 轉譯／優先排序", 10, "D", "DR17×UR26（5→3）、DR17×UR14（9→7）、DR01×UR26、DR32×UR13", "共同結果的重複計入風險：UR26（心情）是涼爽的結果；DR17×UR26=3 或 DR17×UR14=7 各自單獨就使第1名由 DR17 變 DR18", "高", "研究者裁定這兩格後再討論「第一名」；報告名次區間", "否（提案）", "獨立覆核：DR17×UR14 同意、DR17×UR26 不確定、DR01×UR26 同意", "研究者")
add("F-D12", "G2", "QFD 轉譯", 11, "D", "屋頂 24 對已評估", "6 對審查者不同意現行（4 對現行 null、2 對現行強負相關：DR06~DR08、DR11~DR16）；覆核（更正封包 R6-E2）：4 項 null 賦值全部不同意（無證據、感測方式未定；DR09~DR30 提案自承為占位）、DR06~DR08 不同意降級、DR11~DR16 不確定（降級依賴未核定的手動優先期間）", "中", "維持強負相關與 BLOCKED；由設計團隊決定手動優先期間與模式互斥規則", "否（提案）", "獨立覆核 R6-E2（原 R6-E 封包欄位錯誤已更正，見 NOTES）", "設計團隊／研究者")
add("F-D13", "G2", "QFD 轉譯", 11, "D", "10 對未篩選的屋頂對", "DR17~DR26、DR19~DR31、DR10~DR31、DR12~DR15、DR11~DR15、DR04~DR16、DR16~DR17、DR05~DR12、DR08~DR04、DR22~DR24 值得篩選", "中", "由設計團隊篩選（不預設相關性）", "否（提案）", "獨立覆核：10／10 同意", "設計團隊")
add("F-F02", "G2", "引擎", 11, "F", "屋頂 4 列 null", "DR05~DR31、DR06~DR31、DR07~DR31、DR09~DR30 為 null（needs_review）；未評估≠0，行為正確", "資訊", "維持未評估", "不適用", "a21 檢查", "—")
# ---------------- G3/G4
add("F-D14", "G3", "SOC 評估", 12, "D", "r6_D2 soc_review", "29 格 AI 候選：21 一致、3 不一致（DR10、DR11、DR26 意義感：研究者推論卻給中間序位 4）、5 不確定；7 組跨 DR 不一致（同樣缺口，有的棄權有的給 4）", "中", "由研究者確認評分一致性；不更動任何格", "否（提案）", "審查代理（未獨立覆核）", "研究者")
add("F-C04", "G3", "SOC／研究者", 12, "C", "SOC 來源計數", "受測者 SOC 為 0；96 格有值＝67 SIMULATED＋29 AI 候選；所有 S 與 M／P 只能解讀為開發計算行為", "高", "取得真實受測者 SOC 評分前，不得把 S 稱為心理支持實證結果", "不適用", "確定性計數", "研究者")
add("F-F03", "G3", "引擎", 13, "F", "a13", "Fraction 獨立重算與系統值一致（h、Q、S、M、P、三排序；差 ≤1e-16）；權重、α+β 為 1；計算正確", "資訊", "無；注意計算正確≠方法學有效", "不適用", "獨立計算", "—")
add("F-D15", "G4", "優先排序", 14, "D", "a13_a14／a14b", "排名對鄰近評估敏感：蒙地卡羅下 DR17 只在 39.3% 居第1（DR18 18.9%）；M 差距 0.409 vs 0.370；k 單級變動 49 次改變第1名；佔位 k=3 → DR31（τ-b 0.386）", "高", "報告名次區間；先處理佔位 k 與 DR17×UR26／UR14；不把第1名當穩定結論", "否", "確定性敏感度分析", "設計團隊（選最終方法）")
add("F-F04", "G4", "引擎", 15, "F", "a15", "M=Q×S 非補償（Q=0 或 S=0 則 M=0）；P 為補充；無優越性或「已驗證」主張；Q 為相對值", "資訊", "維持措辭紀律", "不適用", "確定性＋文字稽核", "—")
# ---------------- governance
add("F-F05", "全階段", "七代理", 16, "F", "tests/test_round6.py；a22", "權限邊界由引擎強制：品質檢核／協調／領域代理越權、未知角色、跨案例、Claude 角色核准 Gate 皆被拒並記錄", "資訊", "保留決定性驗證作為第二道防線", "不適用", "13 項情境測試＋a22", "—")
add("F-C05", "稽核程序", "稽核子代理（非七代理）", 16, "C", "NOTES_process_breaches.md", "稽核子代理 R6-D2 多寫了 /tmp/placeholder_unused（1 位元組）；Write 工具無法限定單一路徑，只靠提示約束；引號內非逐字文字曾被決定性檢查擋下；我方封包兩處缺陷（缺 SOC 理由、屋頂 current_correlation 欄位誤填）", "中", "已檢視、刪除、記錄；結果解讀已揭露", "是（程序）", "我方檢視", "無")
add("F-D16", "G2", "品質檢核／QFD 轉譯", 17, "D", "風險篩查", "強制審查歷史 8→現行 10（新增 DR10、DR17）；DR10 有條件成立；DR17 正當性偏弱；偏過度 9 項、偏不足 0；DR27 現行低卻仍在清單", "中", "由具名覆核者決定是否保留各項；不自動移出", "否（提案）", "審查代理（未獨立覆核）", "具名覆核者／研究者")
add("F-E01", "G1–G4", "協調治理", 18, "E", "a18", "VERIFIED_RESOLVED=0；229 REVISION_APPLIED（228 有變更紀錄、1 項 DR04 仍被偵測）；153 OPEN 全為 closure_unverified（多為補入模擬值後消失的 SOC 項）", "中", "提案：因補入 SIMULATED 值而消失者歸為 SIMULATED_RESOLUTION；是否核定為 VERIFIED_RESOLVED 須有肯定 QC 驗證紀錄；不強迫歸零", "否（提案）", "確定性（a18）", "研究者")
add("F-E02", "G2", "協調治理", 19, "E", "g2_release", "G2 放行 BLOCKED（7 阻擋：DR08／DR26／DR32 的 need 類未授權假設＋4 組高影響衝突）；重新評估後全數維持，無靜默降級；DR26 的假設屬需求面或可行性面是詮釋問題", "高", "研究者提供證據／決定，或核准把標示清楚的假設列為 ACCEPTED_LIMITATION", "否", "確定性＋語意審查", "研究者／設計團隊")
add("F-E03", "G1–G4", "協調治理", 19, "E", "approvals", "歷史 G3 v1、G4 v1 在沙盒內依模擬決定通過卻未標示（F-A05 為向前修復）", "中", "報告與匯出揭露；不改寫歷史", "部分（向前）", "確定性（a19）", "研究者")
add("F-E04", "G2", "研究者／品質檢核", 20, "E", "強制審查 10 項", "8 項為模擬覆核、2 項（DR16、DR31）analysis_proposed；沒有任何一項由實際具名覆核者完成", "高", "正式前需實際具名覆核", "否", "確定性（a19）", "具名覆核者")
add("F-E05", "G2", "研究者", 20, "E", "分析規則", "規則詮釋待確認：need 類但 partly_supported 的假設是否阻擋；證據欄位更正是否使 SOC 過期；FULL 的「具體 DR」判準由誰核定；G3 指紋是否涵蓋假設證據欄位", "中", "研究者核定規則（補入 DECISION_REGISTER_SUPPLEMENT）", "否", "—", "研究者")
# ---------------- software
add("F-F06", "全階段", "引擎", 21, "F", "a21", "43／43 完整性檢查通過（外鍵、唯一性、1056 對完整、屋頂 496 唯一、核准可解析、往返序列化、JSON Schema、計算器拒絕非法輸入）", "資訊", "無", "不適用", "a21", "—")
add("F-F07", "全階段", "引擎／依賴", 22, "F", "a22", "依賴重算正確：k／r 變更只使 G4 過期（G3 保留）；DR 內容變更使 G3（僅該 DR）過期、G4 無效；重驗須依序", "資訊", "無", "不適用", "副本注入", "—")
add("F-F08", "全階段", "引擎", 23, "F", "a22／a23", "可重複：三次 verify-calc 輸出雜湊相同；60,000 格 0.03 秒；異常輸入全拒絕；篡改紀錄被偵測", "資訊", "無", "不適用", "a22／a23", "—")
add("F-C06", "全階段", "測試", 24, "C", "全套測試", "測試通過只證明軟體行為；3 項 Excel 公式重算測試因 pycel 未安裝而略過，本機無 LibreOffice，Excel 公式重算為 NOT_TESTABLE（改以快取值比對）", "低", "有 LibreOffice 的環境重跑", "否", "略過原因已逐項說明", "無")
add("F-D17", "匯出", "匯出", 25, "D", "PDF 各頁標題", "頁面標題仍標示功能起源版本（v0.10.8、v0.10.9-dev）", "低", "是否統一為現行手冊版本由研究者決定", "否", "a25", "研究者")
add("F-C07", "Phase 0", "協調治理", 21, "C", "第5輪重用", "第五輪沙盒重用母執行 G1／G2 歷史（未重跑 G1／G2）、同一模擬 SOC（簽章 f277c96fb3088581、seed 11211）；只有 G3／G4 重放與稽核是獨立的 → 第4輪與第5輪排名相同（τ-b 1.0）不是獨立重現", "中", "比較時須揭露；下一案例應重跑 G1／G2", "是（揭露）", "確定性（a00）", "研究者")
