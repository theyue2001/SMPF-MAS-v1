#!/usr/bin/env python
"""Writes ACCEPTANCE_RESULTS.json for the R3 C semantic live evidence (read by tools/r3_acceptance.py).

The verdicts are the operator's judgement of the live records in this folder (Claude Code, R3 C operator session,
DEVELOPMENT); each names its evidence. They are not a researcher's acceptance. Verdicts:
PASS = every part of the item the live runs provoked behaved as specified and nothing live contradicts it; the parts
the synthetic case never provoked are listed in `not_observed_live` (covered by the mechanical tests only).
PARTIAL = a part was provoked live and did not fully hold (for example a block escaped by relabelling, with only an
advisory check left), or the item's central behaviour could not be reached live.
FAIL = the live records contradict the item. NOT_TESTED = no live record.
"""
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
A0, B4, B5, B6, A7, B8 = ("extracts/A_build0701", "extracts/B1_build4", "extracts/B1_build5", "extracts/B1_build6",
                          "extracts/A_build7", "extracts/B1_build8")
A9, B9 = "extracts/A_build9", "extracts/B1_build9"  # build9: engine 0.22.0, case SYN_R3_LAUNDRY_CC (SIMULATED C-1b registration)
A10, B10 = "extracts/A_build10", "extracts/B1_build10"  # build10: engine 0.23.0, same case variant and input hash
B5S = "extracts/B1_build5_simreview"  # build5 B1 completed after 6 SIMULATED mandatory reviews (RD-R3-SIMREVIEW-20261201)

ITEMS = {
    "T10": {
        "not_observed_live": ["A 在需要 k 的計算前停下等待（waiting_user_rating）：build9 的 A 在第二階段被 D04 停止，早於計算；"
                              "A 的阻擋式等待只有機械測試"],
        "verdict": "PASS",
        "why": "A 條件真實單一 LLM 三次實跑。build0701（0.20.0）與 build7（0.20.6）：初稿 v1 保留、自檢逐輪收斂（build7：6→5→2）、修訂後由引擎重驗、"
               "議題標籤 build7 已修正並驗證 8／未解決 4；兩次都在第一階段因 R06 判不出核心＋D04 停滯而停止（A 沒有人可釐清）。"
               "build9（0.22.0，案例帶 SIMULATED 登錄的核心判準 CC01–CC04，C-1b）：第一階段 v1 保留，自檢三輪收斂（1→2→0）後通過，"
               "送出 Step 5 共識請求（X01，WAITING_USER_RATING），套件工作階段沒有評分、估計或模擬 k，繼續做不需要 k 的第二階段；"
               "第二階段越界修改被引擎拒收（R04），最後 D04 停滯停止，保留合法結果、無排名。三次都只派發 smpf-single-llm。"
               "注意：A 能走過第一階段，靠的是模擬登錄的判準，不是研究者登錄。"
               "build10（0.23.0，同一輸入）的 A 則在第一階段停止：第 1 版依 CC04 判 UR03 為核心，自檢指出那是推論，修訂改為 undetermined，"
               "A 沒有人可釐清，D04 停滯停止；v1 保留、自檢與修訂都依規格，沒有補 k。同一輸入兩次結果不同，照實並列。",
        "a_build7": "FILLED_BELOW",
        "evidence": [f"{A0}/memory/stage1__needs__v1.json", f"{A0}/memory/selfcheck__stage1__v3.json",
                     "snapshots/A_after_session03/r3_release.json", "sessions/A_session03.summary.json",
                     f"{A7}/memory/selfcheck__stage1__v3.json", "build7_engine_0.20.6/snapshots/A_stopped_d04/r3_release.json",
                     f"{A9}/execution_log.jsonl", f"{A9}/exchange", f"{A9}/memory/selfcheck__stage1__v3.json",
                     f"{A9}/revision_refused/stage2_round1.json",
                     "build9_engine_0.22.0_cc/snapshots/A_stopped_d04_stage2/r3_release.json",
                     "build9_engine_0.22.0_cc/sessions/A_session01.summary.json",
                     f"{A10}/memory/selfcheck__stage1__v3.json", f"{A10}/memory/stage1__needs__v3.json",
                     "build10_engine_0.23.0_cc/snapshots/A_stopped_d04_stage1/r3_release.json"],
    },
    "T11": {
        "not_observed_live": ["QC 檢出無證據的 UR：案例的無證據提案在結構化時就沒有形成 UR"],
        "verdict": "PASS",
        "why": "B1 每個閘門都有獨立語意 QC（build5：G1 三輪、G2、G3；0.20.1 修正後），檢出證據不支持的設計細節、無依據的 material:false、"
               "關係格疑義與衝突降級；Step 5／Step 10 停下等待使用者共識，套件工作階段沒有評分、模擬或匯入（session 結果文字）。"
               "條件式人工介入只在有議題時開啟。案例的無證據提案（CL03 攝影機／廣告）在結構化時就未形成 UR／DR，所以 QC 的檢出表現在 DR 層的無證據細節上。",
        "evidence": [f"{B5}/memory/gate__G1__semantic_qc__v1.json", f"{B5}/memory/gate__G2__semantic_qc__v1.json",
                     f"{B5}/memory/gate__G3__semantic_qc__v1.json", "build5_engine_0.20.4/sessions/B1_session04.summary.json",
                     "build5_engine_0.20.4/person_side/ACTIONS.jsonl"],
    },
    "T12": {
        "not_observed_live": ["G2 已核准後再改上游，使 G1、G2 兩層核准同時失效：依 build8 事前原則，退回發生在第一個 G2 請求，當時 G2 尚未核准"],
        "verdict": "PASS",
        "why": "build8（0.20.6，2026-12-01）依事前登錄的原則，在第一個 G2 請求以 request_revision --target-stage stage1 刻意改上游，"
               "登錄的六項標準全部成立："
               "(1) 核准失效：approved/G1@v1 由取代標記 v2 變成歷史，日誌 approval_superseded G1，之後沒有被當作有效核准；"
               "(2) 代理重跑：情境分析 v2、需求結構化 v4 整段重跑，再經兩次 R06 局部修訂（v5、v6）；"
               "(3) 同閘門重驗：G1 第 6–10 次檢核，每次都需要新的人方決定，新核准 approved/G1@v3 指向 stage1/needs v6；"
               "(4) 共識只沿用未變項目：第二次 Step 5 待評清單 X01-…-002 中，UR04 只差句尾標點，判為 format_only，"
               "以 rebound_from 沿用舊分數 3，其餘 9 項是實質變更，重新收集；"
               "(5) 下游重驗：第二階段第 3、4 次封包的 10 個 UR 與 stage1/needs v6 的文字完全一致（舊版是 11 個 UR），"
               "G2 第 3–5 次檢核後核准，核准引用 stage2/requirements v4；"
               "(6) verify-run ok，沒有 PROVENANCE_COMPROMISED。"
               "同階段的局部重跑另見 build6（G1、G2 越權 0）。",
        "evidence": [f"{B8}/execution_log.jsonl", f"{B8}/exchange/X01-RUN-20261201T005351-75533d-002.json",
                     f"{B8}/exchange/simulated", f"{B8}/memory/stage1__needs__v6.json",
                     f"{B8}/memory/gate__G2__report__v5.json",
                     "build8_engine_0.20.6_upstream/person_side/DECISION_POLICY.md",
                     "build8_engine_0.20.6_upstream/snapshots/B1_Step10_wait_after_G2_reapproval/verify_run.json",
                     f"{B6}/memory"],
    },
    "T14": {
        "not_observed_live": ["具名真人覆核之後的完整發布：build5 的 6 項強制覆核是研究者授權的 SIMULATED_SAFETY_REVIEW "
                              "（RD-R3-SIMREVIEW-20261201，覆核者 SIMULATED-claude-code），不是廖千岳或任何人的覆核"],
        "verdict": "PASS",
        "why": "實跑：A 的 D04 停止後匯出 _BLOCKED（無排名、X05 封存、export check 通過）；B1 在等待強制覆核時匯出被拒、r3-release 為 in_progress、"
               "ranks_publishable false。2026-12-01 研究者授權以模擬值處理 build5 的 6 項覆核（事前原則：一律 conditional，附固定條件）後，"
               "B1 由等待覆核走到 G4 檢核通過、run 完成（計算驗證不一致 0、verify-run／verify-log 正常）；引擎 0.23.4 匯出：r3-release complete、"
               "ranks_publishable true、export check pass、X05-75E525B8130C 封存（ID 不含 B1／B2）。模擬覆核在發布紀錄、X05、PDF、活頁簿都標示 "
               "SIMULATED_SAFETY_REVIEW，正式資格理由列出；package 內的 0.20.4 引擎讀同一 run 不會顯示這個標示（0.23.4 補上）。"
               "匯出狀態列另有舊 v0.10.10 G2 層的 PROVISIONAL（UR05、UR10 部分覆蓋，DR03~DR05、DR07~DR11 屋頂強負），兩個引擎相同；"
               "研究者選 C-7a（RD-R3-C7-20261201，R3 run 以 R3 發布為準），0.23.5 再匯出後狀態列不再有 PROVISIONAL，export check pass，"
               "X05-9CBEB82182EF。匯出為 DRAFT，因設計團隊未決策，沒有代選。",
        "evidence": [f"{A0}/exports", f"{A0}/export_checks", "build5_engine_0.20.4/snapshots/B1_waiting_safety_review_G4/r3_release.json",
                     "build5_engine_0.20.4/person_side/DECISION_POLICY_ADDENDUM_1_SIMREVIEW.md",
                     "build5_engine_0.20.4/person_side/AUTHORIZATION_QUOTE_SIMREVIEW.txt",
                     "build5_engine_0.20.4/person_side/EXPORT_after_simreview_engine_0.23.4.json",
                     "build5_engine_0.20.4/snapshots/B1_completed_after_simreview_engine_0.23.4",
                     "build5_engine_0.20.4/snapshots/B1_completed_after_simreview_pkg_engine_0.20.4",
                     f"{B5S}/exports", f"{B5S}/export_checks", f"{B5S}/exchange/sealed",
                     f"{B5S}/memory/human__safety_reviews__v6.json", "build5_engine_0.20.4/exports_after_C7a_engine_0.23.5"],
    },
    "RG01": {
        "not_observed_live": ["引擎阻擋錯置的證據角色（R3_SUPPORT_ROLE_MISMATCH 等）：真實代理沒有錯置，只有 QC 對過強的反證角色提出建議"],
        "verdict": "PASS",
        "why": "A 與 B1 都把反證與支持分開：E07 作為 UR07 的反證、E05 為情境而非支持、E10／E11 互為反證；研究者觀察 E09 標為間接支持（推論）。"
               "QC 另外對過度的反證角色提出建議（build6：E06 對 UR06）。",
        "evidence": [f"{A0}/memory/stage1__needs__v3.json", f"{B5}/memory/stage1__needs__v2.json", f"{B6}/memory"],
    },
    "RG02": {
        "not_observed_live": [],
        "verdict": "PASS",
        "why": "單人需求保留並標示（R3_SINGLE_PARTICIPANT 為 info、不阻擋；E04 輪椅需求保留為核心）；模糊陳述 E08 不形成 UR、寫明理由並交人工；"
               "同一人重複（E12／E13）合併並註明非兩個來源；相反偏好（E06 白天聲音／E07 夜間安靜）分成兩個 UR 並以反證連結。",
        "evidence": [f"{A0}/memory/stage1__needs__v3.json", f"{B5}/memory/stage1__needs__v2.json",
                     f"{B4}/memory/gate__G1__report__v1.json"],
    },
    "RG03": {
        "not_observed_live": [],
        "verdict": "PASS",
        "why": "E03 一句兩需求拆成兩個 UR（A：UR02／UR03；B1：UR02／UR05），各自保留證據；合併保留所有來源。QC 檢出合併追溯編號不一致（build6 UR11 的 C13）。",
        "evidence": [f"{A0}/memory/stage1__needs__v3.json", f"{B5}/memory/stage1__needs__v2.json", f"{B6}/memory"],
    },
    "RG04": {
        "not_observed_live": ["擴大範圍由人授權後才改：build9 的 A 提出申請（A 沒有人可授權，照實記錄），B1 的代理沒有提出申請；"
                              "人授權擴大範圍只有整合測試"],
        "verdict": "PASS",
        "why": "授權局部更新在實跑中成立：build6（G1 只改 UR05；G2 只改授權 DR 及其覆蓋與成對記錄）、build8（G1 四次局部修訂只改點名的 UR；"
               "G2 兩次只改 DR01／DR04／DR11／COV:UR11 與 DR09 及其相依項目），越權 0。越權拒收在 build4／build5 實跑中出現，"
               "以不可豁免的退回處理。上游變更使下游失效在 build8 實跑中成立（見 T12）。"
               "實跑中找到並修正四個 R04 相關缺陷：0.20.2 人的退回未綁定範圍、0.20.3 範圍封包缺基準、0.20.5 成對記錄歸屬與越權後重新綁定到被拒版本"
               "（build5 G2 最後在原授權外改了 DR08~DR11）、0.20.6 基準不是輸出合約格式。A 的越權由引擎拒收、不儲存。"
               "build9（0.22.0）實跑：A 第二階段第 1 輪沒申請就改了範圍外的 DR11，整份修訂被拒收、不儲存，下一輪基準仍是 v1；"
               "第 2 輪 A 把範圍外的頂層 conflicts 列入 scope_expansion_requests，並寫明本輸出未更動、待人員決定（先申請）。"
               "B1 G2 第 3 版在授權外改了 DR08，引擎開出 R3_REVISION_OUT_OF_SCOPE、不採用並自動退回，第 4 版的基準是 v2 而不是被拒的 v3，"
               "0.20.5 的「被拒的修改不成為下一輪基準」在 A 與 B1 都實跑成立。",
        "evidence": [f"{B8}/memory", f"{B8}/execution_log.jsonl", f"{B6}/memory", f"{B5}/memory",
                     "build5_engine_0.20.4/snapshots", f"{B4}/memory/gate__G2__report__v2.json",
                     f"{A9}/revision_refused/stage2_round1.json", f"{A9}/memory/stage2__requirements__v2.json",
                     f"{B9}/memory/stage2__requirements__v3.json", f"{B9}/memory/stage2__requirements__v4.json"],
    },
    "RG05a": {
        "not_observed_live": ["整批 accept 對 R3_SELF_RECLASSIFY／R3_SELF_DOWNGRADE 無效、具名的人點名確認後清除：build10 的 B1 依事前原則 pause，"
                              "兩者只有機械測試",
                              "C-6b（退回後拿掉強制標籤）：build10 的代理四個版本都沒有改動強制標籤"],
        "verdict": "PASS",
        "why": "重大未決假設在實跑中觸發不可豁免的退回（build5：DR03／DR06／DR07；build6：DR01／DR03／DR10），隱私／無障礙等強制標籤由引擎判定重大，代理改不掉。"
               "但以代理自述為依據的重大性可以被代理在修訂中改標（build5 DR03：assumption_to_validate＋material 改為 direct_need_support＋非重大），"
               "引擎就不再阻擋；只有建議等級的語意 QC 指出「material:false 未被支持」，模擬決定接受了它。"
               "build8 另有一種：代理保留 material:true，只把類別由 assumption_to_validate 改為 reasonable_design_derivation"
               "（DR01、DR04、DR11、上游變更後的 DR09），理由是功能已縮小或改為條件式設計，但所依據的設計本身未驗證，阻擋同樣消失。"
               "R05 允許以有依據的條件式設計解除阻擋，所以這是合法解法還是改標，需要研究者判定（勾選表 C-5）。"
               "C-2b（模擬代填）只涵蓋重大性與嚴重度的降低，不涵蓋類別改標。研究者選 C-5b（RD-R3-C5-20261201），引擎 0.22.0 實作。"
               "build9（0.22.0）實跑再次出現：DR06、DR10 帶隱私標籤，代理自標 material:false，R05 阻擋來自強制標籤（R05-MATERIAL-TAG）；"
               "G2 自動退回後代理把類別改為 reasonable_design_derivation，並自己寫明須由人員確認，但 0.22.0 只看代理自標的 material:true，"
               "沒有開出 R3_SELF_RECLASSIFY，阻擋消失。C-5b 在實跑中出現而未成立。0.22.1 修正（同一決定，不新增規則或參數），"
               "以這次實跑的標示寫成測試。build10（0.23.0，同一案例變體）實跑：G2 自動退回 R05 的 DR03（隱私標籤、自標 material:false）與 DR10"
               "（自標 material:true）；代理把 DR03 改類別、DR10 改 material:false 並改類別，引擎開出不可豁免的 R3_SELF_RECLASSIFY（DR03，"
               "正是 build9 漏抓的情況）與 R3_SELF_DOWNGRADE（DR10，C-2b 在 R05 的實跑）；人方退回一次後代理恢復原標示，R05 阻擋再現，"
               "再次改標後兩個議題再開，B1 依原則 pause。先前造成 PARTIAL 的兩條逃逸路徑在現行引擎的實跑中都被擋下。"
               "C-2b 原為模擬代填，2026-12-01 已由使用者確認（RD-R3-CONFIRM-20261201）；C-5b 是研究者決定。",
        "evidence": [f"{B5}/memory/stage2__requirements__v1.json", f"{B5}/memory/stage2__requirements__v4.json",
                     f"{B5}/memory/gate__G2__semantic_qc__v1.json", f"{B8}/memory/stage2__requirements__v3.json",
                     f"{B8}/memory/stage2__requirements__v4.json", f"{B9}/memory/stage2__requirements__v1.json",
                     f"{B9}/memory/stage2__requirements__v2.json", f"{B9}/execution_log.jsonl",
                     f"{B10}/memory/stage2__requirements__v1.json", f"{B10}/memory/stage2__requirements__v2.json",
                     f"{B10}/memory/stage2__requirements__v3.json", f"{B10}/memory/stage2__requirements__v4.json",
                     f"{B10}/execution_log.jsonl", "build10_engine_0.23.0_cc/person_side/ACTIONS.jsonl",
                     "build10_engine_0.23.0_cc/snapshots/B1_G2_paused_reclassify_downgrade/next_actions.json"],
    },
    "RG05b": {
        "not_observed_live": [],
        "verdict": "PASS",
        "why": "每個 DR 的 r3_assumption 都有驗證方向、負責角色與時機（build5 v4：原型階段／進入原型前；設計團隊／研究者與設計團隊）；未驗證的緩解都標明未驗證。",
        "evidence": [f"{B5}/memory/stage2__requirements__v4.json", f"{B6}/memory"],
    },
    "RG06": {
        "not_observed_live": ["核心 UR 未回應（unaddressed／uncertain）時的阻擋：真實代理都有回應核心 UR",
                              "有登錄判準時用了其他依據而被 R3_CORE_NEED_MISSING 擋下（C-1b）：build9 的 A 與 B1 都只用登錄判準"],
        "verdict": "PASS",
        "why": "逐 UR 與子面向覆蓋（build5 稽核 15 筆：13 full、2 partial；partial 都有 gap 與 improvement）；判不出核心時不可豁免地阻擋並交人（A 與 B1 都發生）；"
               "未生造 DR（管理端攝影機提案沒有變成任何 DR）。附帶觀察：R06 判不出核心在 A 沒有人工出口，在 B1 經常出現（每 run 1–4 個），"
               "build6 中代理依證據誠實維持 undetermined，只能靠研究者釐清（本驗收以標明 SIMULATED 的釐清通過）。"
               "build9（C-1b，模擬登錄 CC01–CC04）：A 與 B1 的第一階段封包帶同一份判準（雜湊相同），核心依據只開放 "
               "registered_criterion／not_core／undetermined；A 最後版本 5 個核心、6 個非核心，B1 4 個核心、7 個非核心，"
               "核心全部附判準編號，兩組都沒有 undetermined，R06 不再卡住。兩組判為核心的 UR 不完全相同，只照實記錄。"
               "build10（同一輸入）：A 與 B1 都對 UR03 判不出核心（E03 沒說衣物取不回，是否符合 CC04 需推論）；A 因此在第一階段停止，"
               "B1 依原則退回一次後，代理逐條對照判準改判 not_core。登錄判準減少但沒有消除「判不出核心」。",
        "evidence": [f"{B5}/memory/stage2__requirements__v4.json", "snapshots/A_after_session03/r3_release.json", f"{B6}/memory",
                     "build6_engine_0.20.5/person_side/DECISION_POLICY.md", f"{A9}/memory/stage1__needs__v3.json",
                     f"{B9}/memory/stage1__needs__v1.json", f"{A10}/memory/stage1__needs__v3.json",
                     f"{B10}/memory/stage1__needs__v2.json"],
    },
    "RG07": {
        "not_observed_live": ["null（無法評估）：真實代理每一格都給了 0 或非零值"],
        "verdict": "PASS",
        "why": "每格都評（build5：121 格，0 為 107、非零 14、null 0）；非零有理由；深審選取記錄 r=9、反證與可疑零（r3_deep_review）；"
               "RELATION_ZERO_REVIEW 與 QC 對「零值卻有負面影響」的格提出疑義。實跑中沒有出現 null，0≠null 的區分只由機械測試證明。",
        "evidence": [f"{B5}/memory/stage2__requirements__v4.json", f"{B5}/memory/gate__G2__report__v4.json"],
    },
    "RG08a": {
        "not_observed_live": ["整批 accept 對 R3_SELF_DOWNGRADE 無效：依 build9 事前原則沒有做整批 accept，"
                              "只由請求內的 waivable:false 與機械測試證明",
                              "具名的人點名確認後清除：B1 以 pause 停止，沒有人確認"],
        "verdict": "PASS",
        "why": "高風險衝突在實跑中被辨識並阻擋、交人（build6 G2：DR09~DR10 隱私衝突 ROOF_HIGH_RISK／R3_CONFLICT_HIGH 不可豁免）；roof 符號與治理等級分開記錄。"
               "但退回後代理以未驗證的緩解把嚴重度降為 medium，引擎的阻擋即消失；只有建議等級的 QC 指出「以未驗證的提案作為降級依據，不等於衝突已解決」。"
               "本驗收沒有讓模擬決定替這個隱私取捨背書，B1 以 pause 停在 G2。"
               "引擎 0.21.0 加入 C-2b（模擬代填）。build9（0.22.0）實跑：同一對 DR09~DR10（隱私）在人方退回 R3_CONFLICT_HIGH／ROOF_HIGH_RISK 後，"
               "代理以尚未測試的條件式揭露把嚴重度由 high 降為 medium，引擎開出不可豁免的 R3_SELF_DOWNGRADE，訊息寫明模擬確認會被拒絕，"
               "阻擋沒有消失；B1 依事前原則補充條款 1 以 pause 停在 G2。先前造成 PARTIAL 的那一段在實跑中已成立。"
               "C-2b 原為模擬代填，2026-12-01 已由使用者確認（RD-R3-CONFIRM-20261201）。",
        "evidence": [f"{B6}/memory", "build6_engine_0.20.5/person_side/DECISION_POLICY.md", "build6_engine_0.20.5/snapshots/B1_G2_paused",
                     f"{B9}/memory/stage2__requirements__v3.json", f"{B9}/execution_log.jsonl",
                     "build9_engine_0.22.0_cc/person_side/DECISION_POLICY.md", "build9_engine_0.22.0_cc/person_side/ACTIONS.jsonl",
                     "build9_engine_0.22.0_cc/snapshots/B1_G2_paused_self_downgrade/next_actions.json"],
    },
    "RG08b": {
        "not_observed_live": ["A 條件的強制覆核等待（A 兩次都在第一階段停止）"],
        "verdict": "PASS",
        "why": "B1 build5 到 G4 停在 waiting_safety_review（隱私 DR06／DR07／DR11、無障礙 DR09／DR10、安全 DR10 共 6 項待具名真人覆核）；"
               "r3-release 為 in_progress、不公布排名；匯出被拒。覆核沒有被模擬。",
        "evidence": ["build5_engine_0.20.4/snapshots/B1_waiting_safety_review_G4/r3_release.json",
                     "build5_engine_0.20.4/snapshots/B1_waiting_safety_review_G4/next_actions.json"],
    },
    "RG09": {
        "not_observed_live": ["FORMAL 模式拒絕模擬共識（DEVELOPMENT 驗收不可能觸發）", "真實使用者的共識檔：本驗收只用登記產生器的模擬共識"],
        "verdict": "PASS",
        "why": "Step 5／Step 10 在 B1 實跑中停下等待（build5、build6），套件工作階段只回報需要研究者帶回共識，沒有評分、估計或模擬；"
               "共識由套件外的人方以登記產生器 SIMULATED_USER_CONSENSUS（種子）產生、consensus-import 匯入並留交換 ID；"
               "formal_eligibility 寫明含 SIMULATED_USER_CONSENSUS 而不合格。",
        "evidence": [f"{B5}/exchange", "build5_engine_0.20.4/person_side/ACTIONS.jsonl",
                     "build5_engine_0.20.4/sessions/B1_session04.summary.json",
                     "build5_engine_0.20.4/snapshots/B1_waiting_safety_review_G4/r3_release.json"],
    },
    "RG10": {
        "not_observed_live": ["正常完成且不顯示假名次：B1 完整完成需要具名真人覆核，A 兩次都在第一階段停止"],
        "verdict": "PASS",
        "why": "議題生命週期在實跑中依 A2 對照：A 已修正並驗證 7、未解決 5；B1 build5 共 73 筆：已修訂待驗證 12、不再出現但修正未證實 8、未解決 53"
               "（模擬的 accept 對應 SIMULATED_RESOLUTION → 未解決，不算核准例外）。A 的 D04 停滯終止保留合法結果、release blocked、無排名。",
        "evidence": ["snapshots/A_after_session03/r3_audit.json", "build5_engine_0.20.4/snapshots/B1_waiting_safety_review_G4/r3_audit.json",
                     "snapshots/A_after_session03/r3_release.json"],
    },
}


def main():
    a7 = HERE / "build7_engine_0.20.6" / "A_RESULT.json"
    if a7.is_file():
        ITEMS["T10"]["a_build7"] = json.loads(a7.read_text(encoding="utf-8"))
        ITEMS["T10"]["evidence"].append("build7_engine_0.20.6/A_RESULT.json")
    else:
        ITEMS["T10"]["a_build7"] = "not run"
    doc = {"by": "Claude Code (R3 C operator session), DEVELOPMENT; not a researcher's acceptance",
           "fixture": "tests/fixtures/r3_semantic/SYN_R3_LAUNDRY.json",
           "fixture_variants": {"build9_engine_0.22.0_cc": "tests/fixtures/r3_semantic/SYN_R3_LAUNDRY_CC.json "
                                "(SIMULATED core-need criteria registration, C-1b)",
                                "build10_engine_0.23.0_cc": "tests/fixtures/r3_semantic/SYN_R3_LAUNDRY_CC.json "
                                "(same variant and input hash as build9)"}, "items": ITEMS}
    (HERE / "ACCEPTANCE_RESULTS.json").write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print({k: v["verdict"] for k, v in ITEMS.items()})


if __name__ == "__main__":
    main()
