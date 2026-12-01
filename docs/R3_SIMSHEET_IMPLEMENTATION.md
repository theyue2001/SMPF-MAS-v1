# 模擬代填決定的實作（引擎 0.21.0）

2026-12-01｜DEVELOPMENT｜分支 `dev/r3-integration`｜依據 `RD-R3-SIMSHEET-20261201`

**這些規則來自模擬代填，不是研究者的判斷**。使用者 2026-12-01 指示「你就用模擬值即可，你自己勾選」，開發端依此代填，只適用 DEVELOPMENT。正式凍結前，研究者要逐項確認或改選；改選時只要改參數或移除對應程式。三項都依 RD-R3-SHEET-20261130 A5 做成「候選規則＋參數＋事件紀錄」，屬 `R3-CANDIDATE-RULES-v0`，沒有凍結。

不改公式（`smpf_scoring.py` `c2edfc6a…` 不變）、量表、SOC 權重、排序政策與代理權限，也沒有放寬語意 QC。完整測試 1269 項通過（skipped=5），新增 9 項在 `tests/test_r3_simsheet.py`，在 0.20.6 上都會失敗。

## C-2b｜代理在退回後降低自己的標示

**來源**：build5 DR03（R05 重大性 true→false）、build6 DR09~DR10（R08 high→medium）。兩次降級後阻擋都消失，只剩建議等級的 QC 指出問題。

**規則**（`R05R08-DOWNGRADE`，參數 `self_downgrade_needs_person`，預設開）：
- 修訂因「重大未決假設」（R05）或「高度衝突」（R08）被退回後，代理把同一個標示改低，就另開議題 `R3_SELF_DOWNGRADE`。改低的情況：
  - R05：`material` 從 true 改成 false；
  - R08：`severity` 從 high 改成 medium／low，或刪掉衝突紀錄。
- 只看「那個議題的退回」之後的降級，這是 C-2b 的字面範圍。引擎沿著整條修訂鏈往回比對，所以再修訂一輪也洗不掉降級。
- **B1**：這個議題不可整批豁免。人必須在 accept 中點名它（`issue_ids`），議題才會清除，並記錄 `r3_downgrade_confirmed`。DR 帶有安全、隱私或無障礙標籤時，模擬決定點名確認會被拒（CLAUDE.md：強制標籤的真人審查不得以模擬取代）。
- **A**：沒有人可以確認，議題一直保持未解決，直到 A 恢復標示，或被 D04 停止。

**引擎詮釋，請研究者確認**：C-2b 寫的是「不可豁免，B1 由人確認」。兩者要同時成立，所以做成「整批 accept 無效，只有點名的 accept 有效」。請求在只有這種議題時也會提供 accept。

**不涵蓋**：代理保留 `material: true`，只把假設類別由「待驗證」改為「合理設計推導」（build8 新觀察，勾選表 C-5），仍待研究者決定。

## C-1b｜研究者事前登錄核心需求判準

**來源**：R06 判不出核心時，A 沒有人可以釐清，兩次 A 實跑都在第一階段被 D04 停止。

**規則**（`R06-CORE-REGISTERED`，參數 `core_by_registered_criteria`，預設開）：
- **登錄位置**：
  - bundle 案例：`background_scope.core_need_criteria`；
  - pilot 資料夾案例：`run_config.json` 的 `core_need_criteria`。
  - 格式是 `[{criterion_id, statement, ...}]`，`criterion_id` 不可重複。
- **送給代理**：A 與 B1 的第一階段封包都收到同一份清單（`inputs.r3.core_need_criteria`），可用的依據只剩 `registered_criterion`、`not_core`、`undetermined`。
- **檢核**：A 與 B1 共用 `r3_audit.g1_findings`。
  - 核心必須是 `registered_criterion`，並以 `criterion_ids` 指名已登錄的判準。
  - 沒有任何判準適用，就是非核心。
  - 只有無法判斷某判準是否適用時，才是判不出。
- **沒有登錄的案例**：規則不變，`input_hash` 也不變（新欄位為空時不進雜湊）。
- **B1 的研究者釐清**：有登錄時，研究者若要改變核心判定，應修改登錄。修改後兩組適用同一份，不能只在 B1 個別補充。

**還沒做**：合成案例 `SYN_R3_LAUNDRY` 沒有加上登錄判準。要用真實代理驗證 C-1b，需要先登錄一份判準，合成案例的登錄也只能是模擬，然後新建套件實跑。正式案例的判準要由研究者在凍結前登錄。

## Q1 (a)｜「免費、低成本」類需求

**規則**（`R02-PRICE-SCOPE`，參數 `price_terms`）：
- **代理說明**：`rules_r3.md` 第一階段 4b、第二階段 8，A 與 B1 讀同一份。只要求免費、便宜或低成本的陳述屬專案限制：候選記為 `out_of_scope` 並寫原因，不形成 UR，也不衍生 DR。陳述中若另有使用上的問題，保留問題本身作為 UR。
- **引擎**：UR、DR 文字含價格詞時，只以 `R3_PRICE_TERM` 標示（info），不阻擋，也不交人。關鍵字不等於判斷，所以不讓它擋住 A 或 B1。

## 改動的檔案

| 檔案 | 內容 |
|---|---|
| `smpf_mas/r3_audit.py` | 三個候選規則與參數；`R3_SELF_DOWNGRADE` 不可豁免且只能點名確認；`registered_criteria`、`core_problem` 依登錄判定；`price_findings` |
| `smpf_mas/r3_lifecycle.py` | `revision_chain`、`downgrade_findings`、`downgrade_tags` |
| `smpf_mas/agents/quality.py` | B1 的 G2 加上降級檢查；點名確認視為已處理；G1 傳入登錄判準 |
| `smpf_mas/baseline.py` | A 的共用檢核加上降級檢查與登錄判準 |
| `smpf_mas/workflow.py` | 點名確認與模擬確認的拒絕；請求提供 accept；登錄判準寫入 `input/core_need_criteria` |
| `smpf_mas/cases.py`、`smpf_mas/memory.py`、`smpf_mas/agents/domain.py` | 案例欄位、需求結構化代理的讀取權限、第一階段封包 |
| `smpf_mas/schemas/stage1_output.schema.json` | `basis` 加 `registered_criterion`；新增 `criterion_ids` |
| `smpf_mas/prompts/rules_r3.md`、`smpf_mas/prompts/tasks.md` | 代理說明：C-1b（4a）、Q1 (a)（4b、8）、C-2b（7；A 的自我修訂） |

議題訊息不放決定編號，因為其中的日期數字會觸發封包的外送識別碼檢查（A 的自檢封包）。決定編號留在執行日誌與確認紀錄。
