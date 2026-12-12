# 最終修訂與正式實驗前驗收：交接文件

2026-12-12｜引擎 0.31.0（候選版本，**未凍結**）｜DEVELOPMENT｜報告語言：繁體中文

> 本文是持續更新的交接文件。新工作階段從「§9 下一步」接續，不必重做已完成項目。
> **不得宣稱正式驗收**：活網站整合、真實 LLM 端到端、T16 同時執行都尚未通過（§6、§7）。

## 0. 狀態一句話

引擎端的「獨立評分」修訂已實作並通過針對性測試與完整回歸；共用 JSON 契約與合成範例已備妥可交給 Codex；T16 同時執行**未解決**，維持依序執行（並新增依序流程的 OS 暫存清理）；活網站整合與真實 LLM 端到端**尚未執行**。

## 1. 重用的既有功能（沒有重做）

| 既有功能 | 如何重用 |
|---|---|
| `consensus.py` 的暫停（WAITING_USER_RATING）、匯出（X01／X03）、匯入檢查（V-01..V-06、V-19、V-23）、匿名版本 ID、項目雜湊綁定、部分匯入 | 獨立評分沿用同一套，只加一條分支與新的驗證函式 |
| 持久化暫停／續跑（run 狀態存在 run 資料夾；`MASRun.open`／`BaselineRun.open`） | 不改；新增重啟測試 |
| 釘定計算模組 `03_QFD_SOC_Scoring/smpf_scoring.py`（SHA-256 c2edfc6a…） | **位元組不變**；小數版由它機械衍生 |
| `verify_calc.py` 獨立精確分數重算 | 加小數輸入分支 |
| `x05` 封存、`r3_export`、匯出檢查 | 加寬為 R3-ext-0.4-draft |
| 隔離套件、配對鎖、工作階段鎖、守門 hook | 不改；啟動器新增 OS 暫存清理 |
| 合成案例 SYN_R3_SMART_AC 與腳本化代理答案 | 引擎端 A／B1 端到端 |

## 2. 已完成（已測）

| 項目 | 內容 |
|---|---|
| 小數輸入計算 | `scoring.decimal_inputs_calculator()`：由釘定檔替換**恰好兩行**整數驗證而得（範圍驗證仍在；缺值、0、NaN、布林仍拒收）。整數輸入逐一與釘定檔相等（200 組隨機）；小數結果等於各參與者結果平均（精確分數比對）。衍生來源雜湊記在每個計算結果 |
| 精確保存 | 平均以「整數總和＋有效人數」保存（`score_exact`，如 `18/5`），浮點數只在交給計算模組時產生；不四捨五入 |
| 匯入 | `consensus-import` 依 `exchange_type` 分派：`ur_aggregate_ratings`（X02A）、`soc_aggregate_ratings`（X04A）。拒收規則 V-30..V-36（見契約） |
| 缺漏／無法判斷 | 明確狀態；不算 0；未達放行條件的項目留在 `waiting_user_rating`，下一份清單只列尚缺項目 |
| 放行政策 | 最少有效評分數（提案 5）、分歧門檻、追蹤程序都是**研究者政策**：DEVELOPMENT 用提案值並標示；FORMAL 拒收未核准政策；引擎不設分歧旗標除非研究者提供門檻 |
| G2／G3 | `rating_input.input_problems()` 一個函式：B1 的 G2／G3 閘門與 A 的自檢（`_rating_input_stop`）呼叫同一個；檢查來源、有效人數、範圍、小數精度、對應 ID、case／run／condition、項目版本。A 沒有新增 MAS 獨立 QC 或治理，只有同一組硬性檢查 |
| 下游 | 計算、`verify_calc`、堅韌度與補充敏感度分析、完整性重算、X05 與 XLSX／PDF 標示「獨立評分平均（非共識）」；SOC 評估 schema 增小數版 |
| 暫停續跑 | 重啟測試：關閉並重開 run 後仍在同一暫停、同一份清單（不重新產生）、已核准的 Step 5 不再詢問、從 Step 10 續跑 |
| 封包規則 +IND1 | 兩條件相同：k／SOC 來自獨立評分的平均、不稱共識；約 10 個 UR、約 20 個 DR 為**工作量規劃目標、非上限**，不得為湊數刪除有效需求；QC 與自檢不以數量為判準。沒設 `rating_input_mode` 的 run 封包位元組不變 |
| 共用 JSON 契約 | `docs/SHARED_RATING_EXCHANGE_CONTRACT_R3-ext-0.4-draft.md`＋ 5 份 schema＋ A／B1 各一組合成範例＋ 10 份負例（`docs/r3_rating_contract_v04/`） |
| T16 替代 | 啟動器在取得配對鎖與套件鎖後，清除本套件與同伴套件在 `/tmp/claude-<uid>` 下的暫存資料夾並記錄雜湊（`os_tmp_scrub`）；依序流程不留 OS 暫存殘餘 |

## 3. 修改的檔案

**新增**：`smpf_mas/rating_input.py`；`smpf_mas/schemas/{r3x02a_ur_aggregate_ratings,r3x04a_soc_aggregate_ratings,soc_assessment_aggregate}.schema.json`；`smpf_mas/prompts/rules_r3_ind1.md`；`tests/test_rating_input.py`（28 項）、`tests/test_os_tmp_scrub.py`（4 項）；`tools/r3_rating_contract_samples.py`；`docs/SHARED_RATING_EXCHANGE_CONTRACT_R3-ext-0.4-draft.md`、`docs/r3_rating_contract_v04/`、本文件。

**修改（加法式，舊路徑不變）**：`scoring.py`、`calc.py`、`consensus.py`、`workflow.py`、`baseline.py`、`agents/quality.py`、`agents/backends.py`、`csi.py`（封包標籤）、`handoff.py`、`verify_calc.py`、`integrity.py`、`robustness.py`、`supp_sensitivity.py`、`baseline_supplement.py`、`post_run_correction.py`、`evaluation_mode.py`、`soc_provenance.py`、`exports/{model,v0109,xlsx_v0109}.py`、`r3_export.py`、`x05_integrity.py`、`isolation/package.py`、`schemas/{experiment_config,r3x01_pending_ur_ratings,r3x03_pending_dr_ratings,r3x05_sealed_results}.schema.json`、`__init__.py`（版本 0.31.0）、`tests/test_r3_integration_0300.py`（版本斷言）、`docs/DECISION_REGISTER_SUPPLEMENT.md`、`docs/VERSION_INDEX.md`。

**沒動**：公式與釘定計算檔、量表錨點、SOC 權重、七代理角色、四階段十三步驟、QFD 關聯值、M 主要／P 補充排序、歷史共識紀錄與 run、凍結的 02_／03_ 規格檔與 manifest、既有正式套件。

## 4. 目前的設定開關

```json
"rating_input_mode": "independent_mean_v1",
"rating_release_policy": {"min_valid_responses": 5, "expected_raters": 5, "status": "RESEARCHER_APPROVED",
                          "approval_ref": "<研究者決定編號>", "disagreement_criteria": null}
```

沒設 `rating_input_mode`＝歷史共識路徑，行為與 0.30.0 相同。

## 5. 測試結果（實測，見各節日期）

| 測試 | 結果 |
|---|---|
| 基準回歸（修改前，0.30.0，2026-12-12） | 1692 項 OK，跳過 8，預期失敗 3（與 12/9 紀錄相同） |
| 針對性：`tests.test_rating_input` | 28 項 OK（計算衍生、精確平均、缺漏／無法判斷、放行政策、拒收規則、G2／G3 檢核、A 與 B1、重啟續跑、小數到 X05、FORMAL 規則） |
| 針對性：`tests.test_os_tmp_scrub` | 4 項 OK |
| 完整回歸（修改後） | 1724 項 OK：失敗 0、錯誤 0、跳過 8、預期失敗 3（§5.1） |
| 引擎端端到端（A 與 B1，合成 smart-AC，腳本化代理、模擬參與者評分，兩階段） | 通過：兩條件都從需求探索走到 X05 與品質屋匯出，匯出檢查 pass |

### 5.1 完整回歸（修改後）

2026-12-12，指令 `python -m unittest discover -s tests -t .`：**1724 項，通過 1713、失敗 0、錯誤 0、跳過 8、預期失敗 3**（OK）。比基準多 32 項，都是本次新增的針對性測試（test_rating_input 28＋test_os_tmp_scrub 4）；既有 1692 項的結果不變。

### 5.2 這些測試**不是**什麼

自動化測試數字不是 AI 分析正確性。端到端用的是腳本化的代理答案與 `SIMULATED_PARTICIPANT_RATINGS`（標示模擬、不是任何人的評分），證明的是**引擎機制**，不是真實 LLM 的表現，也不是網站整合。

## 6. T16（平行執行隔離）

- 判準**沒有放寬**。2026-11-30 的實測：六項中五項 PASS（互讀、互寫、記憶與工作階段、獨立暫停、續跑），「同名輸出」PARTIAL。
- **根因**：Claude Code 沙盒一律允許 Bash 寫入 `/tmp/claude-<uid>`，同一個 OS 帳號下 A 與 B1 共用；`TMPDIR`、`CLAUDE_CODE_TMPDIR`、denyWrite 都無法移除（封鎖會讓 Bash 失效）。這是外部工具行為，無法在引擎內解決。
- **本次沒有重跑真實 CLI 的 T16**：它需要同時啟動兩個真實 Claude Code 工作階段，且結論由同一個沙盒行為決定，不會因引擎修改而改變。**T16 結論：未通過，不得同時執行。**
- 要同時執行只有兩條路：**兩個 macOS 帳號**（`docs/R3_T16_TWO_ACCOUNT_OPTION.md`，需管理者操作；之後仍須研究者書面核准）；或研究者書面接受工具層管制。
- **已驗證的替代流程**（T16-3）：A 與 B1 **依序**執行，每次只有一個工作階段；各自的 run 可在 Step 5／Step 10 暫停後關機，隔日續跑。兩階段排程因此是：
  1. A 做到 Step 5 暫停 → 工作階段結束 → B1 做到 Step 5 暫停 → 結束；
  2. 研究者把兩份 X01 匯入網站，參與者評分，研究者核准後各自匯入；
  3. A 續跑到 Step 10 暫停 → 結束 → B1 續跑到 Step 10 暫停 → 結束；以此類推。
- 新增：啟動器每次啟動（取得鎖後）清除本套件與同伴套件的 OS 暫存資料夾並記錄雜湊，所以依序流程不留 OS 暫存殘餘。
- **注意**：既有交接文件寫「A 完全結束後才啟動 B1」。暫停中的 run 其工作階段已結束、鎖已釋放，機制上允許 B1 在 A 暫停時啟動；但這與交接文件的字面不同，**需研究者確認**這種「兩個 run 輪流停在評分暫停點」的做法（RD-R3-SHEET-20261130 的 T16-3 已寫明 DEC-11 的平衡呈現改為兩個 run 輪流停在評分暫停點，故與已核准決定一致，此處僅提醒）。

## 7. 尚未完成／阻擋

| 項目 | 狀態 | 原因 |
|---|---|---|
| 活網站整合測試 | **阻擋** | 網站由 Codex 另行開發，尚未提供；契約與範例已備妥 |
| 真實 LLM 端到端（A 一次、B1 一次，smart-AC 開發案例） | **未執行** | 需要網站整合同時驗收（任務書建議合併）；沙盒也擋建立新的實驗套件工作階段（見記憶：B1 只能在研究者啟動的套件工作階段跑） |
| T16 同時執行 | **未解決** | §6 |
| 活手冊（00_／R3_04_ 的共識文字）改寫 | **待研究者** | 改寫會改變套件雜湊，既有正式套件須重建並重簽；本次只以選用的 +IND1 封包規則與契約文件呈現新設計，沒動凍結檔 |
| 正式套件重建 | **待研究者** | 現有 ISO-FORMAL-INPATIENT-R3 含 0.30.0 引擎，不含本次修訂 |
| 契約凍結（去掉 `-draft`） | **待兩端驗收＋研究者核准** | |
| 研究者政策：最少有效評分數終值、分歧門檻、追蹤程序、A／B1 評分者同一性核對方式 | **待研究者** | 引擎不自訂 |
| P4b（舊共識路徑的 FORMAL R3 在 G3 被擋） | 舊路徑仍未決（測試釘住）；獨立評分路徑已不經過該規則 | 需研究者確認 |
| 資料外送／真實資料 | 未動 | 本次只用合成案例；沒有讀取任何證據文字 |

## 8. 正式實驗就緒清單（只列已實測者為 ✔）

| 項目 | 狀態 |
|---|---|
| 公式、量表、權重、七代理、13 步驟未改 | ✔（釘定檔雜湊未變；測試） |
| 獨立評分引擎路徑（A 與 B1）＋小數＋缺漏 | ✔（引擎端，合成） |
| G2／G3 評分輸入檢核（A、B1 同一函式） | ✔ |
| 持久化暫停續跑 | ✔（重啟測試） |
| 共用 JSON 契約與範例 | ✔ 備妥，**待 Codex 網站驗收** |
| 完整回歸 | ✔ 1724 項 OK（跳過 8、預期失敗 3；§5.1） |
| T16 同時執行 | ✘ 未通過（依序可行） |
| 網站整合 | ✘ 阻擋 |
| 真實 LLM 端到端 | ✘ 未執行 |
| 研究者政策（放行條件等） | ✘ 待核准 |
| 版本凍結、啟動正式實驗 | ✘ **不得自動進行；需研究者核准** |

## 9. 下一步

1. 研究者把契約文件與 `docs/r3_rating_contract_v04/` 交給 Codex，網站依契約實作匯入 X01／X03、匯出 X02A／X04A；網站用負例檔自測。
2. 研究者決定 §7 的政策項目，並決定活手冊是否改寫（若改寫：重建正式套件、重簽）。
3. 網站可用後：用 smart-AC 開發案例各跑 A、B1 一次，兩階段都經網站（把「真實 LLM 端到端」與「網站整合驗收」合併）；用明確標示的合成參與者評分。
4. 通過後準備凍結候選：契約去掉 `-draft`、重建正式套件、重簽凍結清單；**由研究者核准後才凍結與啟動**。

## 10. 提交

| 提交 | 內容 |
|---|---|
| `06b0695` | 引擎 0.31.0 獨立評分修訂（程式、schema、契約、範例、測試、決議登錄）；本機 main，**未推送、未凍結** |

（此交接文件的更新另有後續提交；以 `git log` 為準。）


## 11. 追加：政策登錄與整合情境測試（2026-12-12 稍後）

**政策登錄**：研究者對四項建議回覆「全部照你的建议来做」，登錄為 `RD-R3-RATING-POLICY-20261212`（`docs/DECISION_REGISTER_SUPPLEMENT.md`）：每項至少 5 筆有效評分；分歧只回報、不設門檻；只請缺漏者補缺漏項目、設期限、逾期停止並保存部分成果；活手冊改寫（**尚未執行**）。仍待：補評期限天數、聯絡人、核准彙整結果的人與編號規則、契約凍結時點。

**新增工具與模組**：`tools/r3_integration_batch.py`（create／check／import，支援補評回合與只匯入部分條件；引擎拒收時回報而不崩潰）、`tools/r3_integration_scenarios.py`（情境腳本）、`smpf_mas/rating_pair_check.py`（A／B1 評分者比對，唯讀）。

**情境測試結果**（合成、由引擎產生器產生分數檔，**不是網站產的**；批次在桌面 `SMPF_SCENARIO_RUN_20261212`）：

| 項目 | 結果 |
|---|---|
| 有鑑別力的分數（含小數） | A、B1 都完成；S 值各不相同；M 名次 A 為 1、3、4、5、2，B1 為 1、4、2、3、5，無並列；`complete`；匯出檢查 pass |
| 有效人數不足（缺漏、無法判斷） | A 的 UR02、B1 的 UR04／UR05 留在等待，不填補；下一份待評清單只列這些項目，匿名版本 ID 不變；補評後續跑到 Step 10 |
| Step 10 補評 | A 的 DR03 一個構面不足：清單以整個 DR 為單位，補評檔須原樣重送已核准的兩個構面（否則被拒，「核准分數不得更改」）。已寫入契約 §5.4 |
| 拒收 | A／B1 檔案互換、別批次檔案、平均被竄改：全部拒收且什麼都沒寫入（匯入計數為 0）；重複匯入被略過 |
| A／B1 評分者比對 | 真實批次：評分者代碼相同、政策相同、一致；單元測試涵蓋代碼不同、政策不同、一人只評一個條件 |
| 成品檢視（xlsx、PDF） | **發現並修正**：獨立評分模式下十幾處固定文字仍稱「使用者共識」「SIMULATED_USER_CONSENSUS」；已改為依模式顯示「獨立評分平均（非共識）」「SIMULATED_PARTICIPANT_RATINGS」，並加測試（成品不得含 USER_CONSENSUS 或未加否定的「共識」）。PDF 版面已人工目視檢查 |
| 約 10 個 UR、約 20 個 DR 規模 | 小數平均下計算、精確驗證、穩健性分析通過，耗時遠低於上限（單元測試） |
| 完整回歸 | 1728 項 OK，跳過 8，預期失敗 3 |

**注意**：重新匯出成品後，成品 PDF 的「評分紀錄」表會同時顯示補評前的 `insufficient_responses` 列與補評後的 `approved` 列（歷史紀錄都保留），閱讀時以最後一次為準。

**仍待**：活手冊改寫（會改套件雜湊）、正式套件重建重簽、真實 LLM 端到端、網站讀 X05 的驗收、T16 同時執行。

### 11.x 研究者後續決定（2026-12-12）：匯入即核准等
- 網站不需核准按鈕；研究者匯入彙整檔即為核准。引擎 V-36 改為：核准區塊寫 approved 就必須有核准者與時間；匯入必須署名（`--imported-by`），引擎以匯入紀錄蓋章（`approval_basis: researcher_import_record`）。版本號維持 0.31.0。
- 不設補評期限天數；送錯檔案版本不自動改採最新版（人工更正步驟並留紀錄）；文件中的 B＝B1。手冊 00_ 檔與契約 §5.4 已改，`MANIFEST_R3_SHA256.json` 僅更新該檔一筆（研究者明確許可）。
- 回歸：`python -m unittest discover -s tests -t .` 1730 項，OK（跳過 8、預期失敗 3）。契約範例已重產（負例 NEG_no_researcher_approval 改為 NEG_half_filled_approval）。
