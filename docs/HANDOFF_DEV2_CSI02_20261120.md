# 交接｜第二開發案例 DEV2_AC_INTERVIEW8 與 CSI-0.2 修正案草案

日期：2026-11-20｜寫給：換電腦後接手的研究者與 Claude Code｜引擎 0.9.7（開發版，未核定）

## 1. 一句話現況

第二案例（AI 智慧冷氣，8 位受訪者）跑完 G1、G2，**停在 G3**：23 項設計要求中有 13 項的 SOC 意義感無法評分。已寫好規則修正案草案（CSI-0.2）、驗證通過，並在**分支副本（沙盒）**套用；**只差研究者送一個決策指令**，才能讓 SOC 代理在新規則下重評。

## 2. 已完成

| 項目 | 結果 |
|---|---|
| 匯入 | 表單＋訪談整理圖（Claude 轉錄成 `interview_answers.csv`）→ 69 筆證據、8 人；研究者已確認（`Mmountain`） |
| 執行 `RUN-20261120T055101-834433` | G1：29 條需求，你以範圍排除 9 條 → 20 條；G2：23 項 DR（重要度 20 條、6 格關係局部修訂）；G3：停住 |
| 診斷版匯出 | `runs\DEV2_AC_INTERVIEW8\B1\RUN-20261120T055101-834433\exports\` 的 `SMPF_Quality_House_DIAGNOSTIC.pdf`、`SMPF_Results_DIAGNOSTIC.xlsx`（非完整結果） |
| 稽核 | 6 筆引用錯植全是引擎誤判；13 筆棄權逐項對照證據。`runs\DEV2_AC_INTERVIEW8\AUDIT_G1G3_RUN-20261120T055101-834433_20261120.md` |
| 修正案 CSI-0.2 | `docs/RULE_AMENDMENT_CSI02_20261120.md`；變更計畫與測試報告 `docs/CSI02_CHANGE_PLAN_TEST_REPORT_20261120.md` |
| 測試 | 全套 822 項通過（1 項略過）；真實輸出驗證：DEV2 舊判法 7 筆全清、新增 0；TEST_G 2 筆不變 |
| 沙盒 | `runs\DEV2_AC_INTERVIEW8\PILOT_SANDBOX\RUN-20261120T055101-834433-SBX-CSI02`：修正案已套用，DR01、DR10、DR14、DR22、DR23 標人工覆核；G3 請求未動；母執行逐位元組未變 |
| 補充訪談題 | `runs\DEV2_AC_INTERVIEW8\補充訪談題_給組別_DEV2_AC_INTERVIEW8.md`（尚未送給組別） |

## 3. 下一步（依序）

1. **研究者確認 R-C 到 R-F 的解讀**（`docs/RULE_AMENDMENT_CSI02_20261120.md` 第 0 節）。對話中沒寫明選哪個，是 Claude 依稽核建議方案實作的。同意就回「同意」；要改請說明改哪一項。
2. **研究者在終端機送出沙盒重評指令**（專案根目錄執行；`decide` 在 Claude Code 內被擋，必須由研究者本人送）：

```
python -m smpf_mas decide runs\DEV2_AC_INTERVIEW8\PILOT_SANDBOX\RUN-20261120T055101-834433-SBX-CSI02 --request REQ-G3-20261120T081058-ccc87e --decision request_revision --target-stage stage3 --reviewer-id 1119test --reviewer-role researcher --rationale "G3沙盒試行：套用CSI-0.2草案修正案後請SOC代理重評；R-C到R-F採稽核報告建議解讀，DR10/DR14/DR23/DR01/DR22交人工覆核；僅沙盒試行，不是G3核准。"
```

3. 送出後告訴 Claude「送出了」：它會跑 `advance`，派 SOC 評估代理與 G3 品質檢核，重評後一次回報：哪些 DR 有分數、哪些仍棄權、五項人工覆核 DR 的結果、剩下哪些需求要補訪談。**重評結果永遠不是 G3 核准**，不可當正式結果。
4. 依重評結果更新補充訪談題，交給組別；回收後轉錄、重新匯入（取代已確認版本需加 `--replace`，要重新確認），再開新一輪。
5. 修正案是否核定、是否用在正式新一輪：研究者決定。

## 4. 換電腦：git 帶不走的東西

`git push` 只含程式、測試與文件。下列檔案在 `.gitignore` 或專案外，**要自己複製**（含真實訪談內容，不要放進 git 或雲端公開位置）：

| 要複製 | 位置（這台電腦） | 用途 |
|---|---|---|
| 執行資料夾（含沙盒、匯出） | `C:\Users\YueLiao\Downloads\mountain\SP\SMPF MAS\runs\DEV2_AC_INTERVIEW8\` | 繼續送決策、看稽核與草稿 |
| 匯入資料包 | `C:\Users\YueLiao\Downloads\mountain\SP\SMPF MAS\data\intake\DEV2_AC_INTERVIEW8\` | 重新建立執行或比對 |
| 匯入工作檔（專案外；含暱稱對照表與原始圖） | `C:\Users\YueLiao\SMPF_secure\jobs\DEV2_AC_INTERVIEW8\` | 補充訪談後重新匯入 |
| 研究者全域指示（本機檔，不在 git） | `C:\Users\YueLiao\.claude\CLAUDE.md` | 繁體中文、精簡風格、v0.10 資料包不可修改等規則 |

- v0.10 資料包（原資料夾 `C:\Users\YueLiao\Downloads\SMPF_MAS_Claude__E5_AE_8C_E6_95_B4_E9_96_8B_E7_99_BC_E8_B3_87_E6_96_99_E5_8C_85_v0.10`）專案副本在 git 內；新電腦請用原資料夾逐位元組比對專案副本，再開始工作。
- Claude 的自動記憶（`C:\Users\YueLiao\.claude\projects\…\memory\`）是本機的，不隨 git 走；本檔就是替代。
- 新電腦：`git pull`，裝好 Python 與相依套件，用 `python -m unittest discover -s tests -t .` 確認全部通過再繼續。
- 複製過去的執行資料夾，任務封包路徑會指向舊電腦；引擎開啟時會改指向複本自己的 `agent_tasks`。如果 `advance` 仍拒絕並提到 tasks_dir，把訊息貼給 Claude。
- 路徑長度：Windows 路徑太長會被引擎拒絕，專案請放在較短的資料夾。

## 5. 本專案的固定規則（Claude 接手時要遵守）

- Claude **不執行 `decide`**，不代替研究者做任何人工決策、不確認匯入、不核准候選值。研究者授權代擬時，內容標明是 Claude 草稿。
- v0.10 資料包鐵則：不得修改、刪除、覆寫（含換行與編碼）。動檔案前後比對。
- 全部 LLM 工作用 Claude Code 子代理，不加 API 金鑰或 SDK 呼叫。
- 不得補造來源、訪談原話、重要度或 SOC 分數；「未評估」不是 0；QFD 連結是設計假設，不是受訪者證據。
- 給研究者的指令一律完整可貼上，不留 `XXXX`、`<...>` 之類佔位字。每個產出檔都給完整路徑。
- 一次只處理第一次完整品質檢核的全部發現；修訂一次就會觸發新一輪檢核。
- 傳給代理的文字不要含連續 8 位以上的數字（個資防護會擋）。

## 6. 尚未決定

1. R-C 到 R-F 的解讀（第 3 節步驟 1）。
2. DR14：是否承認 P06 把智慧調溫與節能並提的那句可作意義感證據；DR10 的省電連結是研究者代擬的設計推定，尚未驗證。
3. DR01、DR22：弱連結（強度 1、3）上拿到的意義感分數，在新規則下是否維持。
4. 修正案是否核定；是否要把引擎修訂改為預設（目前必須在設定寫明才生效）。
5. 補充訪談要不要加一題問「知道智慧功能的實際效果，對你為什麼重要」（用來判定 DR23；已列入題檔）。
6. 上一個案例（TEST_G_INTERVIEW15）的收尾仍待：4 項強制覆核由具名獨立覆核者提交；詳見 `docs/MR_REVIEW_PREP_REV017_20261120.md`。
