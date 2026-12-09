# 正式實驗交接單｜ISO-FORMAL-INPATIENT-R3｜2026-12-09

交接對象：接手執行正式實驗的同伴（對 SMPF-MAS 有基本認識，但不一定看過本對話）。這是**交接文件，不是授權、簽核或放行紀錄**；DEVELOPMENT、`allow_formal_run=false` 旗標未動，本文件沒有改任何規則、核准項、案例、設定或套件，也沒有建立 run。

## 1. 現在的狀態（一句話）
R3 套件已建好並完成研究者簽核搬移（303a313；`formal_start_authorized=true`、`frozen=false`）。**正式 run 還沒開始。** 下一步是用乾淨的 ZIP 啟動 A。

## 2. 要用的檔案（只用這兩個 ZIP）
資料夾：`~/SMPF_R3_ISOLATION_FORMAL/FREEZE_DRAFT_ISO-FORMAL-INPATIENT-R3/`（含真實案例，在專案目錄外，不得複製、提交或外傳）

| 條件 | ZIP | ZIP SHA-256 | manifest SHA-256 | 來源提交 |
|---|---|---|---|---|
| A | `A_ISO-FORMAL-INPATIENT-R3-A.zip` | `5d3450d5d3b3d76c93dba841f72d5611f944cbd1c674d4e3cc2d97786c3c7f35` | `08052a24b37655a32539c699a3d76f388464d96dafc310d1e47380dedc96145c` | `820ef23d…` |
| B1 | `B1_ISO-FORMAL-INPATIENT-R3-B1.zip` | `e022ca9d9f57381d06ce4352b75e1196aa3fb7bb553534ecde5a1255d684b263` | `76fa9b6daf12b8eb40b160938e340bfa8925afcf00c5b01c240061f7211d876b` | `820ef23d…` |

- 解壓前先 `shasum -a 256 *.zip` 核對，必須與上表及同資料夾 `SHA256SUMS.txt` 相符；不符就停止。
- 簽核檔 `FREEZE_DRAFT.json`（同資料夾）；引擎原草稿保留為 `FREEZE_DRAFT.ORIGINAL_UNSIGNED.json`。
- 每個 ZIP 解壓後的根目錄有 `start_claude.sh`（啟動器）、`CLAUDE.md`、`PACKAGE_MANIFEST.json`。

**不得使用**
- `ISO-FORMAL-INPATIENT-R3/A_Single_LLM`（已用過的資料夾）：裡面有一次被中止的 run（RUN-20261209T134312-4c295c），研究者決定它**不算進正式實驗**（RD-R3-ABORTED-A-RUN-NOT-COUNTED-20261209）。不續跑、不匯入、不計入配對、不刪不改。
- R1、R2 的任何套件與草稿：歷史紀錄，不得啟動。
- 不得就地修改套件內任何檔案、核准項、案例或設定（manifest 凍結，改了會拒絕啟動）。

## 3. 執行順序（不可更動）
1. 核對 ZIP 雜湊（見 §2）。
2. 把 A 的 ZIP 解壓到**新的空資料夾**（不要放進本 repo、不要與 B1 同一資料夾）。
3. 在解壓後的資料夾以 `start_claude.sh` 啟動 A。**只由一個 session 驅動 A**；每次派發前先重讀 `pilot next`。
4. A 到 Step 5、Step 10 會暫停等待真人共識（見 §4）；匯入後續跑，直到發布狀態（complete／partial／blocked）。
5. **A 完全結束**（沒有未結束的 run、鎖檔已釋放）後，才解壓並啟動 B1。A 與 B1 **不得同時執行**（T16 平行隔離未通過）。
6. B1 同樣有 Step 5／10 共識，另有 G1–G4 與條件式研究者覆核。

## 4. 真人步驟（AI 不能代做）
| 時機 | 誰 | 做什麼 |
|---|---|---|
| Step 5（A、B1 各一次） | 目標使用者＋研究者 | 對 UR 討論出單一共識分（1–5 整數），研究者填入 X02 並匯入 |
| Step 10（A、B1 各一次） | 目標使用者＋研究者 | 每個 DR 三個 SOC 構面各一個共識分（1–7 整數），研究者填入 X04 並匯入 |
| 觸發時 | 具名真人 | 安全、隱私、無障礙、法規覆核，用 `safety-review` 登錄；不得模擬 |
| B1 的 G1–G4 | 研究者 | 條件式覆核：只核證據、裁決、下修訂指示；原代理修訂後回同一 Gate |
| 停止 run（`r3-stop`） | 研究者本人 | 需研究者本人指示 |

- 共識檔照 `MANUAL_CONSENSUS_FILE_GUIDE_20261209.md` 手工編輯（網站延後；RD-R3-MANUAL-CONSENSUS-FILES-20261209）：從引擎匯出的 X01／X03 逐項照抄 ID 與雜湊；`source_versions.system` 填 `evaluation_website`（schema 佔位值）、`system_version` 填 `manual-by-researcher-no-website-20261209`、`note` 寫明手工編輯、來源非網站。
- 匯入指令（只由研究者本人在**套件外**執行）：`python -m smpf_mas consensus-import <run> <回覆檔> --imported-by <研究者ID>`；被拒時不寫入，依 V-xx 代號改正。
- 正式模式一律拒絕模擬值；不要用 `consensus-simulate`；不要用 AI 候選分或個人平均。

## 5. 停止條件與例外
- 暫時技術錯誤最多自動重試 2 次，仍失敗交研究者排除；用量等待不計；完整性異常立即停止。
- 缺共識時 run 停在 `waiting_user_rating`，不算修訂或人工覆核。
- 資源上限：25 session／150 turns／4 小時／重試 2 次（操作端執行）。
- 任何拒收、錯誤、介入都要記錄，並在同一個 Gate 重檢；不要自行改引擎、規則、公式、核准項或設定。
- 遇到引擎缺陷（像先前缺 `package_layout`、`technical_freeze` 那兩次）：**停下來回報研究者**，不要就地補檔；需要重建為新的套件並重新簽核。

## 6. 不要做
- 不要把真實案例資料、訪談原文或參與者姓名貼到對話、提交或外部服務；只輸出計數、雜湊與 Evidence ID。
- 不要把任何 ZIP、解壓資料夾或回覆檔提交進本 repo。
- 不要在 A 未結束時啟動 B1。
- 不要未經研究者本人指示就「自己跑」：先前一次無人值守啟動就是因為這樣被中止。

## 7. 仍開放的限制（已由研究者接受，不等於已驗證）
- 凍結清單第 13 項 NEEDS_APPROVAL、第 6 項 NOT_TESTED；`frozen=false`；`verify-pair` UNCONFIRMED（19 項 14 pass、無 REFUSED）：模型身分記為 unknown（宣告並釘定 claude-sonnet-5-5）、尚無代理日誌、T16 未過、簽核。
- 倫理書面原件開發端未見；網站驗收延後（DEFERRED）；專家盲評六題與錨點為候選、未核定。

## 8. run 之後（可與執行平行準備）
專家招募 12 位（至少 10 份完整配對）並取得同意；研究者獨立確認並封存共同需求基準（A、B1 不得讀取）；專家盲評與六項客觀指標覆核；B1−A 配對統計與揭盲。空白範本在本資料夾：專家盲評問卷（候選）、盲評回覆表、客觀覆核表、共同需求基準、專家招募紀錄。

## 9. 相關文件（本資料夾與 repo）
`FORMAL_RUN_RUNBOOK_20261209.md`（執行手冊）、`MANUAL_CONSENSUS_FILE_GUIDE_20261209.md`（共識檔指引）、`docs/DECISION_REGISTER_SUPPLEMENT.md`（RD-R3-FORMAL-PACKAGES-R3-SIGNOFF、RD-R3-ABORTED-A-RUN-NOT-COUNTED、RD-R3-CONFIG-SCHEMA-FIX、RD-R3-PACKAGE-LAYOUT-FIX）、`docs/R3_B4_USER_CONSENSUS.md`（匯入檢查 V-01～V-23）。
