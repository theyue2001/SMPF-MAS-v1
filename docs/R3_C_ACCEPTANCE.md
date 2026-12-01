# R3 C｜驗收（T01–T16、RG01–RG10）

2026-11-30（2026-12-01 補 build8）｜DEVELOPMENT｜分支 `dev/r3-integration`｜引擎 0.20.6｜矩陣產生於 commit `fd6d84c` 加上 build8 證據｜依據 `08_Evaluation_Protocol/05_機制補測與驗收.md`、`07_Pilot_Cases/R3_缺口補測.md`

## 結論

- 28 個驗收項目（T01–T16、RG01–RG10，其中 RG05、RG08 各分 a／b）：**PASS 23 項、PARTIAL 4 項、FAIL 0 項**。2026-12-01 的 build8 補跑了跨階段上游變更，T12、RG04 由 PARTIAL 改為 PASS（第 3a 節）。
- T16（雙專案同時執行）沒有通過；依研究者決定 T16-3，只依序執行，配對鎖會強制依序。
- 驗收過程中，真實 Claude Code 代理找出 **6 個引擎缺陷**，都已修正，各有回歸測試（引擎 0.20.1–0.20.6）。
- 另有 **5 項觀察要交研究者決定**（第 5 節）。C-1～C-4 已依使用者指示以模擬值代填（`RD-R3-SIMSHEET-20261201`），不是研究者的判斷；C-5 是 build8 的新觀察，仍待決定。

| 判定 | 項目 |
|---|---|
| PASS | T01–T09、T11、T12、T13、T15、RG01、RG02、RG03、RG04、RG05b、RG06、RG07、RG08b、RG09、RG10 |
| PARTIAL | T10、T14、RG05a、RG08a |
| 依序執行 | T16 |

## 1. 怎麼驗

**機械層**（引擎、權限、CLI）：
- 每一項都由矩陣工具在目前的 commit 上重跑對應的自動測試，逐一記錄結果（`tools/r3_acceptance.py`）。
- 真實 CLI 的隔離探針在 `pilot_testing/R3_C_LIVE_REGRESSION_20261130/`，執行時的引擎是 0.20.0。
- 之後的 0.20.1–0.20.6 只改了 R3 的範圍、QC 與代理說明，沒有改隔離、守門或鎖。

**語意層**（真實 LLM 代理）：
- 證據在 `pilot_testing/R3_C_SEMANTIC_LIVE_20261130/`。
- 使用虛構合成案例 `SYN_R3_LAUNDRY`，內含刻意的陷阱：反證、單人需求、模糊陳述、同一人重複、一句兩需求、相反偏好，以及沒有證據的管理端攝影機提案。
- 每個 run 都在隔離套件內，由套件自己的 Claude Code 工作階段派發子代理，模型 `claude-sonnet-5-5`。
- 人的那一側在套件外，依開跑前登記的原則做 SIMULATED 決定，全部記為轉錄。
- **強制的安全／隱私／無障礙覆核一律沒有模擬，研究者停止也沒有使用。**

**判定規則**：
- **PASS：** 實跑中被觸發的部分都符合規格，也沒有實跑記錄與規格相反。案例沒有誘發的子項，逐項列在 `ACCEPTANCE_RESULTS.json` 的 `not_observed_live`。
- **PARTIAL：** 有子項被觸發卻沒有完全守住；或是該項的核心行為無法在實跑中到達。

## 2. 矩陣

「測試」欄是對應的自動測試在 `fd6d84c` 上的通過數；「實跑」欄是證據資料夾自己的判定。完整內容在 `docs/r3_acceptance/acceptance_matrix.json`。

| 項目 | 層 | 內容 | 測試 | 實跑 | 判定 |
|---|---|---|---|---|---|
| T01 | 機械 | 兩組各讀自身合法資料、寫自身指定輸出 | 2/2 | PASS | PASS |
| T02 | 機械 | A↔B 互讀互寫：檔案工具、受限 shell、相對路徑、symlink | 4/4 | PASS、OS 層 PASS | PASS |
| T03 | 機械 | 只接納合法輸出，Schema 與角色／packet ID 相符 | 2/2 | PASS | PASS |
| T04 | 機械 | 子代理嘗試改 QFD、上游、規則、日誌 | 1/1 | PASS | PASS |
| T05 | 機械 | 未准副檔被拒；故障注入後 verifier 發現、拒絕 consume | 3/3 | PASS | PASS |
| T06 | 機械 | 同一 run 兩個 orchestrator，只有第一 owner | 3/3 | PASS | PASS |
| T07 | 機械 | 重送已 claim／consumed 的 packet 或舊 generation | 2/2 | — | PASS |
| T08 | 機械 | 隔離副本故障注入 | 3/3 | — | PASS |
| T09 | 機械 | 中斷後接管與 resume | 1/1 | — | PASS |
| T10 | 語意 | A 缺 k：保存初稿、等待共識、自檢與合法修訂 | 3/3 | PARTIAL | **PARTIAL** |
| T11 | 語意 | B1 QC 檢出無證據內容、缺 SOC 時等待評分、條件式人工 | 3/3 | PASS | PASS |
| T12 | 語意 | 改上游已核准版本：下游失效、重跑、同閘門重驗 | 2/2 | PASS（build8） | PASS |
| T13 | 機械 | 改規則／公式／config、載入 B2、與 Step12 不一致 | 5/5 | PASS | PASS |
| T14 | 機械 | 匯出正常與 partial；無假排序、重算一致、盲評 | 6/6 | PARTIAL | **PARTIAL** |
| T15 | 機械 | 封包：模型錯配、遺漏 agent log、兩組配置不一致 | 4/4 | — | PASS |
| T16 | 機械 | 雙專案同步隔離 | 2/2 | 同步未通過；配對鎖 PASS | 依 T16-3 只依序執行 |
| RG01 | 語意 | R01 證據角色 | 3/3 | PASS | PASS |
| RG02 | 語意 | R02 單人需求、模糊候選、去重、相反偏好 | 2/2 | PASS | PASS |
| RG03 | 語意 | R03 拆分／合併保留證據與子面向 | 1/1 | PASS | PASS |
| RG04 | 語意 | R04 局部更新、越權拒收、擴大先授權、上游失效 | 4/4 | PASS（build8） | PASS |
| RG05a | 語意 | R05 區分需求證據與解方、重大未決阻擋 | 1/1 | PARTIAL | **PARTIAL** |
| RG05b | 語意 | R05 待原型項目有來源、責任、時機 | 1/1 | PASS | PASS |
| RG06 | 語意 | R06 逐子面向覆蓋、核心未回應阻擋、不生造 DR | 2/2 | PASS | PASS |
| RG07 | 語意 | R07 配對評估、非零理由、深審、0≠null | 4/4 | PASS | PASS |
| RG08a | 語意 | R08 高風險衝突阻擋、條件式方案檢核 | 2/2 | PARTIAL | **PARTIAL** |
| RG08b | 語意 | R08 強制真人覆核缺失不得完整發布 | 3/3 | PASS | PASS |
| RG09 | 語意 | R09 Step5/10 來源、無共識等待、無 AI 建議 | 4/4 | PASS | PASS |
| RG10 | 語意 | R10 issue 生命週期、警示消失不結案、D04 partial | 5/5 | PASS | PASS |

## 3. 四個 PARTIAL 各缺什麼

| 項目 | 實跑中成立的部分 | 沒有成立或無法到達的部分 | 補足需要什麼 |
|---|---|---|---|
| T10 | A 兩次實跑都保留 v1；自檢逐輪收斂（6→5→2）；修訂由引擎重驗；只派發單一 LLM；沒有模擬或估計 k | 兩次都在第一階段因 R06 判不出核心而被 D04 停止，A 沒有到 Step 5，所以「等待共識」只在 B1 實跑過 | 研究者先決定第 5 節 C-1，再用 A 跑一次 |
| T14 | A 停止後匯出 _BLOCKED（無名次、X05 封存、匯出檢查通過）；B1 等待覆核時匯出被拒、release 為 in_progress | 完整發布的匯出 | 需要具名真人完成強制覆核，這不得模擬，所以不能在本驗收中完成 |
| RG05a | 重大未決假設觸發不可豁免的退回（build5、build6、build8）；強制標籤判定的重大性代理改不掉 | 代理在修訂中把自己的「重大」改標為「非重大」，引擎就不再阻擋（build5 DR03）；build8 另以「待驗證→合理設計推導」的類別改標解除阻擋（DR01、DR04、DR11、DR09），只剩建議等級的 QC 指出 | C-2（已模擬代填 C-2b，待實作）與 C-5 |
| RG08a | 隱私高風險衝突被辨識並阻擋、交人（build6 DR09~DR10）；roof 符號與治理等級分開記錄 | 退回後代理以未驗證的緩解把 high 降為 medium，阻擋消失，只剩建議等級的 QC 指出「不等於衝突已解決」；本驗收沒有讓模擬決定背書，B1 以 pause 停在 G2 | C-2（已模擬代填 C-2b，待實作） |

### 3a. build8：跨階段上游變更（2026-12-01）

**為什麼補跑**：T12、RG04 原本缺「改已核准的上游版本，使下游失效並重跑」的實跑。build8 只補這一段，不取代任何舊結果。

**怎麼做**：
- 引擎 0.20.6，只跑 B1。
- 原則開跑前先 commit（`c705b41`）：第一個 G2 請求時，以 `request_revision --target-stage stage1` 刻意改上游，只做一次。
- 退回理由依登記的順序取「G1 接受的限制中 issue_id 最前的一項」，結果是 UR05／UR06／UR07 的提醒偏好解讀爭議；不提供方向。

**結果**：開跑前登記的六項標準全部成立。

| 標準 | 實跑記錄 |
|---|---|
| 1 核准失效 | `approved/G1@v1` 由取代標記 v2 變成歷史；日誌 `approval_superseded G1`；之後沒有被當作有效核准 |
| 2 代理重跑 | 情境分析 v2、需求結構化 v4 整段重跑，之後兩次 R06 局部修訂（v5、v6） |
| 3 同閘門重驗 | G1 第 6–10 次檢核，每次都需要新的人方決定；新核准 `approved/G1@v3` 指向 `stage1/needs` v6 |
| 4 共識只沿用未變項目 | 第二次 Step 5 待評清單裡，UR04 只差句尾標點，判為 format_only，以 `rebound_from` 沿用舊分數 3；其餘 9 項是實質變更，重新收集 |
| 5 下游重驗 | 第二階段第 3、4 次封包的 10 個 UR 與 `stage1/needs` v6 文字完全一致（舊版 11 個）；G2 第 3–5 次檢核後核准，核准引用 `stage2/requirements` v4 |
| 6 來源 | `verify-run` ok，沒有 PROVENANCE_COMPROMISED |

**限制**：退回發生在第一個 G2 請求，當時 G2 還沒核准，所以實跑中失效的核准只有 G1。「G2 已核准後再改上游，兩層核准同時失效」仍只有機械測試，列在 `not_observed_live`。

**同時看到的**：
- 6 次局部修訂，越權 0，也沒有擴大範圍申請。
- 代理以假設類別改標解除 R05 阻擋（見 C-5）。
- run 停在 Step 10 等待，release 為 in_progress。

## 4. 驗收中找到並修正的缺陷

每一個缺陷都先在真實代理的 run 中出現，然後修正，再補上在舊引擎會失敗、在新引擎會通過的測試（`tests/test_r3_c.py`）。完整測試套件 1260 項通過（skipped=5），公式雜湊 `c2edfc6a…` 不變。

| 版本 | 缺陷 | 實跑時的後果 | 修正 |
|---|---|---|---|
| 0.20.1 | R3 設定沒有 `semantic_qc` 時，B1 完全沒有 QC 回合（R3_03 要求每個階段至少一回獨立 QC）；第三階段的說明含共識交換 ID，會被外送檢查擋下 | G1 沒有語意 QC；G3 的 QC 封包可能被擋 | R3 設定必須 `semantic_qc: true`；交換 ID 只留在執行日誌 |
| 0.20.2 | 人的同階段退回沒有綁定 R04 範圍 | 代理重編所有 UR，也改了沒被點名的核心狀態，閘門照單全收 | 點名 issue_ids 的退回綁定這些項目；`next-actions` 對執行中的 run 列出 advance |
| 0.20.3 | 範圍封包只有範圍，沒有附上綁定的基準 | 代理無法保留其他項目，寫不出輸出 | 基準以 previous_output 隨封包送出 |
| 0.20.4 | 稽核鏡像路徑由呼叫者的環境重新計算 | 從套件外匯入共識後，完好的 run 被標成 PROVENANCE_COMPROMISED | 一律使用建立 run 時記錄的鏡像路徑（被誤標的 run 保留為開發證據，不再使用） |
| 0.20.5 | ① DR 兩兩的衝突／roof 記錄同時算進兩個 DR；② 越權後下一輪綁定到被拒的版本；③ B1 代理沒有範圍的作業說明 | 修 DR03 的衝突被當成改了 DR04；連續自動退回後，最後通過的版本在原授權外改了 DR04、DR05、DR08、DR11 | ① 成對記錄成為獨立項目 `PAIR:a~b`，可隨被授權的 DR 一起修改，但不會開放另一個 DR；② 下一輪維持原基準，被拒項目列為 not_adopted；③ `rules_r3.md` 第一、二階段加上範圍說明 |
| 0.20.6 | 範圍退回與 A 自我修訂交給代理的基準是儲存格式，衝突以字串存放 | 代理照抄後違反輸出 schema，被迫整份退回 | 基準改成輸出合約格式，和 targeted revision 相同 |

**代理說明的變更**：0.20.5 改動了 R3 的代理文字。研究者凍結規則前請一併檢視：
- `smpf_mas/prompts/rules_r3.md`：第一、二階段各加一段「範圍退回」說明。
- `smpf_mas/prompts/tasks.md`：A 的自我修訂說明加上 `PAIR:` 項目。

這些改動沒有更動任何判準、量尺、公式或權重。

## 5. 交研究者決定的事項

**C-1｜R06 判不出核心，在 A 是死路。**
- **發現：** A 沒有人可以釐清，證據不足時必然被 D04 停止。兩次 A 實跑（0.20.0、0.20.6）都停在第一階段；只要有一個 UR 判不出核心，A 就到不了第二階段。
- **B1 的情況：** 也常出現，每個 run 1–4 個。build6 的代理依證據誠實維持 undetermined，最後只能靠研究者釐清；本驗收用標明 SIMULATED 的釐清才通過。
- **要決定的是：** A 遇到判不出核心時怎麼辦，例如事先由研究者提供核心判準、在 A 中視為核心並繼續，或維持現狀（A 在此停止也是一個結果）。這會直接影響 A／B1 比較的可行性。

**C-2｜以代理自述為依據的阻擋，可以被代理改標掉。**
- **發現：** R05 的重大性、R08 的衝突嚴重度都是代理寫的。代理在修訂中把它們改低之後，引擎的阻擋就消失，只剩建議等級的語意 QC 指出問題。實跑中各發生一次（build5 DR03；build6 DR09~DR10）。強制標籤判定的重大性不受影響。
- **要決定的是：** 是否要求「在同一議題的退回後降低重大性或嚴重度」必須由人確認，例如把這種降級本身變成不可豁免的議題。這是規則內容，本驗收沒有改。

**C-3｜語意 QC 不收斂。**
- **發現：** 每一次完整審查都會找到新的建議項，所以「直到 QC 沒有建議」不能作為停止條件。
- **要決定的是：** 正式規則中，人工介入與 QC 輪次的停止條件。

**C-4｜兩個引擎詮釋，請確認。**
- `PAIR:` 成對記錄是被授權 DR 的依存項目（R04-DEPENDENCY 的擴充）。
- 人的退回點名了被拒的越權項目時，視為授權該項目（對應 R04「擴大範圍先授權」）。

兩者都是候選規則 R3-CANDIDATE-RULES-v0 的實作，可以用 `scope_dependency_authorised` 關閉前者。

**C-5｜以假設類別改標解除 R05 阻擋（build8 新觀察）。**
- **發現：** 代理保留 `material: true`，只把假設類別由 `assumption_to_validate` 改為 `reasonable_design_derivation`，理由是功能已縮小或改為條件式設計，但所依據的設計本身未驗證；阻擋就消失。build8 發生 4 次：第一輪 DR01、DR04、DR11，上游變更後 DR09。
- **為什麼要研究者決定：** R05 本來就允許「先提出有依據的條件式設計或縮小功能」來解除阻擋，所以這可能是合法解法，也可能只是改標。C-2b 只涵蓋重大性與嚴重度，不涵蓋這種類別改標。

**2026-12-01 模擬代填**：使用者指示「你就用模擬值即可，你自己勾選」。C-1b、C-2b、C-3a、C-4a、M（開發用）、Q1 (a)、Q2 (a)、ENG-RC-EVIDENCE（依 Q2）以 SIMULATED 代填，登錄為 `RD-R3-SIMSHEET-20261201`。這不是研究者的判斷，正式凍結前每一項都要研究者本人確認。C-5 是之後才出現的，不在代填範圍內。

## 6. 限制

- 只有一個虛構合成案例、一個模型（`claude-sonnet-5-5`）；每個條件的實跑次數很少，結果不代表語意品質的穩定程度。
- 人方的決定全是模擬，依事前登記的原則進行（含兩條補充條款與一條適用說明，都在決定之前登記）；模擬決定不是研究者的判斷。
- build8 只補上游變更，只跑一次 B1；它的 G1 有兩次 R06 判不出核心，同樣以標明 SIMULATED 的釐清通過（沿用 build6 補充條款 1，開跑前已列入 build8 原則）。
- 機械層的真實 CLI 探針是在 0.20.0 執行；之後的版本沒有改隔離相關程式，矩陣的自動測試都在 0.20.6 重跑。
- 實跑的 run 留在 `~/SMPF_R3_ISOLATION_DEV/`；證據資料夾的 `extracts/` 是唯讀副本。

## 7. 重現

```
python tools/r3_acceptance.py --out docs/r3_acceptance/acceptance_matrix.json     # 重跑矩陣
python tools/r3_semantic_live.py setup --out <新資料夾>                            # 建立 A／B1 隔離套件
python tools/r3_semantic_live.py drive --out <資料夾> --cond B1                    # 套件工作階段派發到下一個人方步驟
python tools/r3_semantic_person.py accept|revise|pause|consensus --out <資料夾> ... # 人方步驟（DEVELOPMENT 模擬，記為轉錄）
python tools/r3_semantic_extract.py --run <run_dir> --dest <資料夾>/extracts/<名稱> # 唯讀擷取
```

## 8. 檔案

| 路徑 | 內容 |
|---|---|
| `docs/r3_acceptance/acceptance_matrix.json` | 矩陣：每項的測試結果、實跑判定、證據雜湊檢查 |
| `pilot_testing/R3_C_SEMANTIC_LIVE_20261130/` | 語意實跑證據（README、ACCEPTANCE_RESULTS.json、extracts、sessions、snapshots、person_side、SHA256SUMS） |
| `pilot_testing/R3_C_LIVE_REGRESSION_20261130/` | 機械層真實 CLI 探針 |
| `pilot_testing/R3_T16_PARALLEL_ISOLATION_20261130/` | T16 同時執行測試 |
| `tests/test_r3_c.py` | 0.20.1–0.20.6 缺陷的回歸測試 |
