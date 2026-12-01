# 模擬代填決定與 C-5b、C-6b 的實作（引擎 0.21.0–0.23.2）

2026-12-01｜DEVELOPMENT｜分支 `dev/r3-integration`｜依據 `RD-R3-SIMSHEET-20261201`（模擬代填）、`RD-R3-C5-20261201`（研究者決定 C-5b）、`RD-R3-C6-20261201`（研究者決定 C-6b）、`RD-R3-CONFIRM-20261201`（使用者確認 C-1b、C-2b）、`RD-R3-Q-20261201`（使用者選定 Q1 (a)）與 `RD-R3-C7-20261201`（研究者決定 C-7a）

**這些規則原本來自模擬代填**。使用者 2026-12-01 指示「你就用模擬值即可，你自己勾選」，開發端依此代填，只適用 DEVELOPMENT。同日使用者回覆「其他都照你建議」（`RD-R3-CONFIRM-20261201`）：**C-1b、C-2b 已由使用者確認**（引擎 0.23.1 的規則文字與議題訊息隨之改標）；**Q1 (a) 已由使用者選定**（`RD-R3-Q-20261201`，引擎 0.23.2 的規則文字、代理說明與 `R3_PRICE_TERM` 訊息隨之改標，行為不變）。改選時只要改參數或移除對應程式。三項都依 RD-R3-SHEET-20261130 A5 做成「候選規則＋參數＋事件紀錄」，屬 `R3-CANDIDATE-RULES-v0`，沒有凍結。

不改公式（`smpf_scoring.py` `c2edfc6a…` 不變）、量表、SOC 權重、排序政策與代理權限，也沒有放寬語意 QC。測試在 `tests/test_r3_simsheet.py`：0.21.0 新增 9 項，在 0.20.6 上都會失敗；0.22.0 再加 C-5b，相關測試在 0.21.0 上會失敗；0.22.1 的 2 項在 0.22.0 上會失敗；0.23.0 的 C-6b 4 項在 0.22.1 上會失敗。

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

代理保留 `material: true`、只改假設類別的情況，由下一節的 C-5b 處理。

## C-5b｜退回後改假設類別（引擎 0.22.0，研究者決定）

**來源**：build8 新觀察。代理保留 `material: true`，只把假設類別由「待驗證」改為「合理設計推導」，阻擋就消失（DR01、DR04、DR11、DR09）。使用者 2026-12-01 選 C-5b，登錄為 `RD-R3-C5-20261201`。

**規則**（`R05-RECLASSIFY`，參數 `reclassify_after_return_needs_person`，預設開）：
- 修訂因重大未決假設被退回後，代理把類別由 `assumption_to_validate` 改為已解決的類別（`direct_need_support`、`reasonable_design_derivation`），就另開議題 `R3_SELF_RECLASSIFY`。
- 改為更嚴的 `no_need_basis_or_material_risk` 不算逃脫。
- 處理方式與 C-2b 相同：B1 只能點名確認，DR 帶強制標籤時拒絕模擬確認；A 保持未解決。
- 同一個 DR 同時把重大性改成 false 時，記為 C-2b 的降級。

**0.22.1 修正（build9 實跑發現）**：
- **缺陷**：0.22.0 只在代理自標 `material: true` 時才檢查改類別。但 R05 的重大也可以來自強制標籤：帶安全／隱私／無障礙標籤的 DR，只要類別仍未解決就視為重大（R05-MATERIAL-TAG）。build9 的 DR06、DR10 正是如此，代理自標 `material: false`，引擎退回後代理改類別，阻擋消失，沒有開出議題。
- **修正**：能走到這段檢查，表示退回範圍已帶著該 DR 的 `R3_ASSUMPTION_MATERIAL_UNRESOLVED`，也就是引擎確實阻擋過它。所以只看類別是否由 `assumption_to_validate` 改為已解決類，不再要求代理自標重大。
- **範圍**：同一研究者決定（`RD-R3-C5-20261201` 的文字是「同一議題（R05 重大未決假設）退回之後」，沒有限定重大的來源），不新增規則或參數。C-2b 的重大性降級仍只看代理自標的 `material`。
- **測試**：`TagMaterialReclassifyC5b`（單元測試＋B1 流程：開出議題、拒絕模擬確認、具名的人點名後清除），照 build9 的實際標示寫成。
- **實跑確認**：build10（0.23.0，同一案例變體）的 DR03 正是同樣情況（隱私標籤推定重大、自標 material:false），代理改類別後引擎開出 `R3_SELF_RECLASSIFY`，兩次。
- **沒有做的**：代理在退回後拿掉自己 DR 的強制標籤，同樣會解除由標籤推定的重大；R3 修訂路徑沒有偵測。這不在 C-5b 的範圍內，列為 C-6 交研究者（研究者已選 C-6b，見下節）。

## C-6b｜退回後拿掉強制標籤（引擎 0.23.0，研究者決定）

**來源**：build9 追查 C-5b 漏抓時看到的缺口，實跑中沒有發生。使用者 2026-12-01 選 C-6b，登錄為 `RD-R3-C6-20261201`。

**規則**（`R05R08-UNTAG`，參數 `untag_after_return_needs_person`，預設開）：
- 修訂因 R05 重大未決（看該 DR）或 R08 高風險衝突（看該對的兩個 DR）被退回後，代理拿掉其中任何一個 DR 的強制覆核標籤（安全／隱私／無障礙，即 `material_tag_categories`），就另開議題 `R3_SELF_UNTAG`。法規等其他類別不算。
- 處理方式與 C-2b 相同：B1 整批 accept 無效，只有點名該議題的 accept 才算；A 保持未解決。
- **模擬確認一律拒絕**：C-2b／C-5b 是看 DR 現在帶的標籤，但這裡標籤已經被拿掉，被拿掉的一定是強制類別，所以不論 DR 現在帶什麼都拒絕（CLAUDE.md：強制審查標籤的真人審查不得以模擬 accept 取代）。
- 同一對象同時降級或改類別時，兩個議題都開，各自要點名確認。
- 沿整條修訂鏈比對，下一輪不會把拿掉的標籤洗掉。
- 代理說明：`rules_r3.md` 第 7 項、`tasks.md` 的 A 自我修訂說明各加一句。

**工程詮釋（請研究者確認）**：C-6b 的文字是「同一議題退回之後」。引擎比照 C-2b 的兩種退回：R05 看該 DR，R08 看該對的兩個 DR（R08 的嚴重度下限也由強制標籤決定）。若研究者只要 R05，關掉 R08 的部分要改程式，不是參數。

**測試**：`TagRemovedC6b`（單元測試：R05、R08、與改類別同時、法規類別不算、其他議題退回不算、參數關閉；B1 流程：開出議題、整批 accept 無效、模擬確認被拒、具名的人點名後清除；A 保持未解決），在 0.22.1 上全部失敗。

**實跑**：build10 的代理在四個版本中都沒有改動強制標籤，C-6b 未觀察，只有機械測試。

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

**合成案例的模擬登錄**：`tests/fixtures/r3_semantic/SYN_R3_LAUNDRY_CC.json` 是原案例加上 4 條判準（CC01–CC04）。判準逐字取自 `background_scope.main_tasks`，寫成「缺少這項需求，住戶就無法自行完成主要任務『…』」，並標明 SIMULATED。研究問題沒有轉成判準，以免開發端自己定研究範圍，所以隱私、鄰里關係類的 UR 在這份登錄下多半判為非核心；這是模擬登錄的後果，不是品質判斷。正式案例的判準要由研究者在凍結前登錄。原案例沒有改，輸入雜湊仍是 `52e71bae…`。

## Q1 (a)｜「免費、低成本」類需求

**規則**（`R02-PRICE-SCOPE`，參數 `price_terms`）：
- **代理說明**：`rules_r3.md` 第一階段 4b、第二階段 8，A 與 B1 讀同一份。只要求免費、便宜或低成本的陳述屬專案限制：候選記為 `out_of_scope` 並寫原因，不形成 UR，也不衍生 DR。陳述中若另有使用上的問題，保留問題本身作為 UR。
- **引擎**：UR、DR 文字含價格詞時，只以 `R3_PRICE_TERM` 標示（info），不阻擋，也不交人。關鍵字不等於判斷，所以不讓它擋住 A 或 B1。

## C-7a｜R3 run 以 R3 發布為準（引擎 0.23.5，研究者決定）

**背景**：build5 完成後，R3 的 r3-release 判定 complete，但舊 v0.10.10 的 R11 G2 條件放行層判定 BLOCKED，匯出狀態列因此同時寫 PROVISIONAL。

**實作**：
- **R3 run 的處理**：`audit_v01010.facts` 遇到 R3 run，就用 `rules_v01010.superseded_by_r3` 把 R11 放行紀錄換成 `NOT_APPLICABLE_R3`，標示「不適用：R3 run 以 R3 發布狀態為準」，provisional 為 false，阻擋清單為空。
- **舊層結果**：原本的結果只留在 `not_applied_v01010`，作為內部稽核資料。
- **不再顯示舊層判定的地方**：
  - 狀態列；
  - 正式資格理由；
  - 閘門有效狀態，G3、G4 不再標「依賴 G2（BLOCKED）」；
  - PDF 與 Excel 的「G2 放行」列；
  - R01–R14 頁。
- **不受影響**：非 R3 的 v0.10.10 run 不變；R3 自己的阻擋（R05、R08、強制覆核、D04）不受影響。
- **不在範圍內**：R09 議題生命週期與 k 審查等其他舊層標示。

**測試**（`tests/test_r3_b7.py` 的 `C7aOldG2LayerNotApplied`，在 0.23.4 上失敗）：讓舊層判定 BLOCKED 的 R3 B1 run，匯出時狀態列、PDF、Excel 都沒有舊層的 PROVISIONAL／BLOCKED，export check 通過。同一個 run 拿掉 `rule_revision` 後，舊層仍判 BLOCKED。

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
| `smpf_mas/rules_v01010.py`、`smpf_mas/audit_v01010.py`、`smpf_mas/exports/v01010.py`、`pdf_v0109.py`、`xlsx_v0109.py` | C-7a：R3 run 的 R11 放行紀錄為 `NOT_APPLICABLE_R3`（0.23.5） |

議題訊息不放決定編號，因為其中的日期數字會觸發封包的外送識別碼檢查（A 的自檢封包）。決定編號留在執行日誌與確認紀錄。
