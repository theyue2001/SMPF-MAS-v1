# 補充授權書：採用引擎 0.45.1 作為現有 B1 正式實驗的更正性維護更新

案例：FORMAL_INPATIENT_SUPPORT_01（R6 正式實驗）　對象：B1 run RUN-20261219T083918-b18ed1
本文件是補充授權，不取代、不修改、不回溯原 R6 凍結紀錄。生效時間為研究者簽署的時間（見文末簽署欄），不早於該時間。

## 一、背景

B1 在 G1 對 UR12 先後有兩筆研究者婉拒紀錄（DCL-emfgkkknhn、DCL-mlfckadjee）。引擎 0.45.0 的缺陷是兩筆婉拒的獨立 QC 題目共用同一個代碼，第二筆判定被遺失，導致無法判斷更正後的婉拒是否取代舊的。B1 因此停在 G1（awaiting_human，G1 預算 6/6，run 預算 6/14）。

## 二、研究者的確認

研究者於 2026-12-20 的對話指示中寫道：「The researcher confirms the adoption of engine version 0.45.1 as a corrective maintenance update for the existing B1 formal experiment, subject to completion of the required supplementary authorization.」本文件即該補充授權。

## 三、採用的內容

1. 引擎由 0.45.0 更正性維護為 0.45.1（commit fd3063cab3279f4ddeea528fc5b1a2f829ae3031，標籤 formal-fix-engine-0.45.1-20261220，分支 fix/ur12-decline-id-0451-20261220）。
2. 只有四個檔案改變：smpf_mas/__init__.py、smpf_mas/r3_v2.py、smpf_mas/agents/quality.py、configs/decision_authority.v1.json（雜湊見 00 文件）。
3. 只套用於 B1 套件（ISO-FORMAL-INPATIENT-R6B1）。A 套件維持 0.45.0。
4. 治理規則澄清：被退回的婉拒可更正後重送；同一請求的更正版必須通過全部既定獨立 QC 條件，才取代較舊未通過的婉拒；舊紀錄及其審查結果完整保留，不刪除、不改寫；不解除任何其他不可豁免議題。

## 四、不變的事項

SMPF 方法、QC 判準與題目、修訂額度、UR 上限 10、量表、公式、代理配置、資料隔離、已簽署的 A 與 B1 設定檔。

## 五、保留的原 R6 凍結紀錄（本文件不修改它們）

- 凍結引擎 commit 39eae5cb2dffaeafb2775eee7f2bb9aff38b99f3，標籤 formal-freeze-engine-0.45.0-20261218。
- A 已簽設定檔 experiment_config_FORMAL_INPATIENT_SUPPORT_01_v3_A_SIGNED.json，SHA-256 932dc54aa42a4ef3552c6189542ad037c2701d262292bf59991b464e6216b478。
- B1 已簽設定檔 experiment_config_FORMAL_INPATIENT_SUPPORT_01_v3_B1_SIGNED.json，SHA-256 3eef76c25ba6303e74e2b88a1e9d08e14b00a706125e6a9ffa678a76ccb7f53b。
- 套用修復前的 B1 套件與 run 的完整快照：~/SMPF_R3_SNAPSHOTS/B1_PRE_UR12FIX_20261220，其 SHA256SUMS.txt 的雜湊為 03e5556b152030eccad88efa21b97aaa93168979891ffed2a4d74530f6b79de3。

## 六、資料與紀錄保全

原 run 編號、檢查點、代理輸出、修訂歷史、QC 紀錄、人工介入紀錄與實驗資料全部保留。不重生既有輸出。

## 七、恢復範圍與限制

1. 修訂額度維持現狀：不重開已完成的修訂輪，不新增修訂機會。
2. 兩筆 UR12 婉拒紀錄都保留；只做更正機制要求的新獨立 QC。新 QC 的結果未知，若更正版未通過，UR12 的範圍擴大議題不會被清除，G1 不能通過。
3. G1 其餘人工決定由研究者逐項自己下，先前核准不自動延伸到新議題。
4. 在上述條件滿足後，恢復現有 B1 run，執行到 Step 4 結束，在 Step 5 實際參與者重要度評分之前暫停。
5. 不得模擬參與者評分，不得跳過必要的閘門。

## 八、對 A／B1 可比性的揭露

B1 新事件的引擎版本欄為 0.45.1，A 為 0.45.0。變更只在 B1 的婉拒路徑；A 不含該路徑。報告與論文必須揭露此差異。

## 九、本授權不涵蓋

任何模擬評分、Step 5 評分匯入、Step 10、GOV-05、修訂額度增加、A 組任何變更、新的驗收標準或測試週期、重新設計系統。

## 十、簽署

簽署由研究者本人在終端機執行簽署指令完成，系統時間即為簽署時間。開發端（Claude）不代簽、不回溯。

---
簽署人：吳奕潔（研究者）
簽署方式：研究者本人在終端機執行簽署指令並輸入姓名
簽署時間：2026-12-20 16:10:51 +0800
