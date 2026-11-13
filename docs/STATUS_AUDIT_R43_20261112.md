# SMPF–MAS 開發與驗收狀態稽核（第 43 輪）

- 日期：2026-11-12。基準：git HEAD `1ca807d`、引擎 0.4.8；C、D、E 的 live 狀態讀自副本（逐檔 sha256 證明 live 前後不變：135／44／22 檔）；另依第 42 輪 D3-B 報告與第 43 輪方法學審查（`docs/SOC_D3B_METHOD_REVIEW_R43_20261112.md`）。
- **沒有做**：沒有改程式、SOP、公式、權重、Gate 規則、研究資料與已核准決定；沒有對 live run 執行任何引擎子命令；沒有 git 寫入；沒有 LLM 評估。**軟體測試通過不等於研究驗證。**
- 標記：[V]＝本次親自驗證（重跑測試、讀副本、比對檔案）；[D]＝引自文件、未重驗。完整的證據清單（含指令與輸出）在 scratchpad 的 `status_audit/FACTS.md`（暫存目錄，不是專案檔）。

## 0. 總結

| 面向 | 現況 |
|---|---|
| 軟體層 | 專案回歸 362 項、計分 11 項、pilot 420 項、第 43 輪 59 項全過；`validate-spec` 通過；引擎與 schema 等於 HEAD；三條稽核鏈驗證通過；沒有 API 或網路客戶端 [V]。**全部是單元、fixture 或測試替身；整個回歸套件沒有任何真實 LLM 呼叫** [V] |
| 端到端 | 12 道 Gate 中 5 通過、3 進行中（C G3、D G3、E G2）、4 未到達；**沒有案例到 G4**，沒有排序、方法決定與匯出；62 筆人工決定全是轉錄加 `synthetic_test_reviewer`，沒有一筆由研究者本人經 UI 或 CLI 輸入 [V] |
| 方法學 | SOC 權重（C）、意義感證據界線、DR09、錨點驗證與凍結、含 null 構面 DR 的處理路徑都未決；D3-B 的 PASS 只代表協定被遵守 |
| 真實資料評估 | **尚不能開始**：0／3 合成案例走完；沒有凍結的正式 config、預註冊、真實案例分配 |
| 先處理 | 三件保全與一致性問題（§6 第 1–3 列）：push 狀態矛盾、備份過期且 live 在暫存資料夾、一個無擁有者的 E run |

測試證據（[V]，2026-11-12 重跑；皆為 `PYTHONDONTWRITEBYTECODE=1 python -B`）：

| 套件 | 項數 | 結果 |
|---|---|---|
| 專案回歸（`tests/`） | 362 | 全過，178 秒，0 skip |
| 計分模組 | 11 | 全過 |
| `validate-spec` | — | 通過（引擎 0.4.8、`scoring_sha256_ok`、32 個 schema） |
| pilot 套件（v0.1、v0.2、v0.3、R41、v0.3.1、D3-B 執行、R42 結果） | 28／54／83／67／85／76／27 ＝ 420 | 全過；1 項因被第 42 輪授權取代而 skip |
| 第 43 輪（`pilot/soc_method_review_r43/tests`） | 59 | 全過 |

## 1. 已完成且已測試的系統功能（軟體測試層級）

| 項目 | 證據 | 目前阻礙或限制 | 最小下一步 |
|---|---|---|---|
| 固定計算：QFD Min–Max、SOC (x−1)/6、Step 12 乘法、Step 13 加權加法、三種排序同時計算 | `03_QFD_SOC_Scoring/smpf_scoring.py`（雜湊鎖定）；`test_g34_calculations` 13（手算字面值）、計分 11、`test_spec_integrity` 10 [V] | live 只走過 Step 8–9（C v75、D v9）；Step 10–13 沒有在 live 執行 | 見 §2 第 2 列 |
| 四道 Gate 硬檢核、同 Gate 重檢 | `agents/quality.py`、`workflow.py`；`test_gates` 17；live 通過 5 次（C G1、G2；D G1、G2；E G1）[V] | 所有 live gate 報告 `numeric_thresholds: not_calibrated`（OD-7） | 門檻校準屬 §3 |
| 共用記憶、執行日誌雜湊鏈、ACL、案例隔離 | `test_infrastructure` 6；日誌驗證通過：C 653、D 194、E 69 筆 [V] | — | 每輪人工決定後驗證 |
| 七代理角色與權限、子代理派工 | `.claude/agents/` 8 檔；`test_phase3_claude_code` 11；live 任務 C 65、D 19、E 9，5 種 LLM 角色都執行過 [V] | prioritizer（Stage 4）從未在 live 執行 | 與 G4 一起（§2） |
| G1 定向人工裁決、G2 定向修訂、重新發出請求 | `test_g1_adjudication` 15、`test_g2_targeted` 21、`test_reissue_request` 3；live 決定 C 43、D 15、E 4 [V] | — | — |
| 語意 QC（逐項清單 v4／v5、影響範圍、覆蓋帳、放行前完整審查、QC 不可豁免） | `qc_scope.py`、`qc_rounds.py`；相關測試 45 項 [V] | 首輪偵測率低（C G2 約 0.07，每次完整審查都在未變內容上找到新項）[D]；C G1、D G1、D G2 以 `semantic_qc@v3` 通過，未在現行規則下重審 [V] | 你決定 QC 配置（§3 第 9 列） |
| 執行安全：沙盒綁定、claim-run、個資防護、驗證式備份工具 | `test_runguard` 11、`test_cli_locks` 2、`test_backup_runs` 3；C、D、E 皆有 `run_owner.json` [V] | 備份過期（§6） | P0 第 2 項 |
| 無外部 API、無自費服務 | 引擎與工具沒有 anthropic、requests、urllib.request、http.client、openai、API key 的匯入 [V] | — | — |
| v0.10 資料包完整性 | 74 檔中 72 逐位元組相同、0 不同、2 缺（E-22 的 .pyc，專案從未複製）；引擎與 schema 等於 HEAD [V] | — | — |
| SOC 試行工具與報告的可追溯（引擎外） | pilot 420 項；D3-B 判定 PASS，輸出 sha256 `e8bbfb8e…` [V] | 只驗證 pilot 產物，不測引擎；PASS 只代表指令與準則被遵守 | §3 |

## 2. 已實作但仍需整合測試的功能

| 項目 | 證據 | 目前阻礙 | 最小下一步 |
|---|---|---|---|
| G3 人工 SOC 評分審查（P1，0.4.4）與評分來源欄 | `soc_review.py`；`test_soc_review` 5、`test_soc_provenance_exports` 2；D 已有 29 筆人工評分與 TEST ONLY 等權重 [V] | 「人工評分後 G3 通過」的路徑從未走完（D 暫停，6 格棄權不可豁免） | 選一個案例走完 G3（D 最接近，見 §4） |
| G4：Step 12–13、三排序、設計團隊方法決定、α 敏感度 | `test_g34_calculations` 13、`test_sensitivity` 10；live 沒有任何 `stage4/*`；只有引擎 0.1.0 的 file 後端 fixture run 到過 G4 [V] | 沒有 live 案例通過 G3 | 同上，過 G3 後在該 run 走 G4，由設計團隊選方法（Claude 不替選） |
| 兩份正式匯出（`SMPF_Quality_House.pdf`、`SMPF_Results.xlsx`） | `test_g34_exports` 10、`test_phase3_exports_ui` 4（PDF 文字檢查、pycel 重算 XLSX）[V] | live 從未匯出（G4 前不可匯出） | G4 後匯出並人工目視 |
| 本機審查介面（UI） | `ui/server.py`；`test_phase3_exports_ui` 2 [V] | live 決定全是轉錄，沒有研究者本人經 UI 或 CLI 的紀錄 | 你在合成案例以 UI 實際操作一次決定 |
| Stage 4 prioritizer 代理 | `.claude/agents/smpf-prioritizer.md` | 從未在 live 執行 | 與 G4 同時 |
| OD-19（退回 G1 移除 UR）、OD-21（formal_evaluation 凍結守門） | `test_od19_od21` 15 [V] | live 未使用；沒有任何 `frozen: true` 的 config [V] | 合成案例走一次 UR 移除；用凍結的合成 config 驗證守門 |
| A（單一 LLM）／B1／B2 公平比較與消融 | `test_evaluation_runs` 23 [V] | live 沒有 A 或 B2 的真子代理 run；C、D 的 `run.json` 引擎版本 0.3.1 ≠ 現行 0.4.8 | 在合成案例配對跑 A／B1／B2（單一引擎版本） |
| 評估指標（κ、ICC、ρ、τ-b、Top-k）與專家盲評匯出匯入 | `test_evaluation_stats` 15（手算）、`test_evaluation_blind` 14 [V] | 沒有真實專家資料 | 以合成資料演練並核對手算 |
| 離線 Phase 4 匯入（Google 表單、附件、同意、去識別化、追溯） | `smpf_mas/intake/`；測試 56 項 [V] | `data/` 只有合成案例，從未讀過真實資料 | 用假匯出做一次全流程（身分對照表放專案外） |
| QC v6 屋頂關係檢查（0.4.9）、P1（同輪補跑完整 QC）、P7（分組） | `backups/candidates/qc_v6_0.4.9_20261111/`；`docs/QC_CONSISTENCY_20261111.md` §8；`docs/QC_P1_EVALUATION_20261111.md` | 隔離評估；你要求不整合 P1、P7 | 你確認後才決定；整合前需 v5 重播與 E 案測試 |
| SOC 規程 v0.3.1 候選與 D3-B 結果 | `pilot/`；`docs/SOC_PILOT_D3B_RESULTS_R42_20261112.md` | 候選、未驗證、未凍結、未進引擎 | 方法學審查 §10 的 T0–T2 |
| ESS／人機互動評估階段 | 只有範本；引擎與文件內沒有實作 [V] | 未實作；ESS 題文刻意不虛構（08/02） | 取得題文授權後實作 |

## 3. 未決方法學決定

| 項目 | 證據 | 目前阻礙 | 最小下一步 |
|---|---|---|---|
| C 的 SOC 權重（OD-2、X-07） | G3 `SOC_WEIGHTS_NOT_APPROVED`（blocked）；C 沒有 `human/weights/soc` [V] | 擋 C 的 G3 | 你核准權重（D 已有 TEST ONLY 等權重） |
| 整合權重 α／β 與最終方法（OD-1、Step 13） | 任何 live run 都沒有 `human/weights/integration` 或方法決定 [V] | 擋 G4 | G4 時由設計團隊決定 |
| 意義感證據界線（A2 與 D-16(b) 的調和） | 方法學審查 §2、決策 D1 | 10 格棄權的歸類 | 你決定 D1 |
| 評分者讀法分歧 R-1…R-9、R2-B 與 R3.3 的暫定解釋 | 方法學審查 §4、§5、決策 D2 | 5 項待確認 | 你一次確認 D2 |
| DR09 意義感（OPT-0 至 OPT-5） | `pilot/soc_proto_v0.3_candidate/adjudications/C_DR09_OPTIONS.md` | 維持未裁定 | G3 前才需處理 |
| SOC 1–7 詳細錨點（OD-15）；錨點驗證與凍結（X-04、RD-OD21） | `CLAUDE.md`：未核定的錨點不能自行正式化 | 候選、未驗證；A1、A2 僅限試行 | 先做獨立盲編碼（審查 §10 T1） |
| 含 null 構面的 DR 的處理路徑：C 12 個、D 6 個（OD-4 完整退回 G2；Q-b 路徑 A 暫停；Q-a 明確給低分） | C G3 att.1 blocked；D G3 att.6 paused [V] | 完整退回 G2 會使 D 的 29 筆人工評分失效 | 你決定路徑（建議維持暫停並保留棄權） |
| OD-3（SOC 候選是否逐筆人工核准，預設全部）、OD-5（CL→k_i 對映）、OD-6（負向關係）、OD-7（Gate 數值門檻） | `docs/OPEN_DECISIONS.md`；五個 config 的 `soc_human_approval_policy_decision_id` 全為 null [V] | 正式評估前需決 | 研究者決定 |
| 正式評估設定：OD-8（六組案例分配）、OD-9（模型、訂閱資料訓練設定、倫理審查）、OD-13（k_i 預先登錄）、OD-16（語意 QC 是否必開）、OD-18（分類重複作答 k）、RD-OD22a（預註冊數值） | `docs/OPEN_DECISIONS.md`；`docs/DECISION_REGISTER_SUPPLEMENT.md:36` | 全部未決 | 兩個試行案例完成後、正式案例凍結前一次決定 |
| 已接受但未解決的 C G2 限制（DR05×UR05=7、DR04×UR03=5、三組屋頂強度）；D 8 個、E 4 個追溯缺口 | `docs/ACCEPTANCE_REPORT_20261111.md` §4、§10.4 [V] | 只回報，未改值 | 研究者與設計團隊複核 |
| pilot 的暫定決定（A1、A2 條件式；第 42 輪的暫定決定；一次 D3-B）沒有登錄在決策登錄補充檔 | `docs/DECISION_REGISTER_SUPPLEMENT.md` 內查無 [V]；只存在 `protocol_v0.3.1_candidate.json`、`PREREGISTRATION.json` 與對話 | 追溯性缺口 | 你同意後附加登錄（補充檔，不動資料包） |

## 4. 剩餘的端到端驗收工作

| | G1 | G2 | G3 | G4 |
|---|---|---|---|---|
| C | 通過（att.4） | 通過（att.43） | blocked（att.1，32 議題，無權重） | 未到達 |
| D | 通過（att.4） | 通過（att.6） | paused（att.6，16 議題，6 棄權不可豁免） | 未到達 |
| E | 通過（att.2） | blocked（att.3，23 議題） | 未到達 | 未到達 |

通過 5、進行中 3、未到達 4；與 `ACCEPTANCE_REPORT` 的「5 通過、7 待辦」一致 [V]。13 步驟：步驟 1–9 在 C、D 做完（E 做到 1–7）；步驟 10：C 候選 12／39 格、D 30／36 格；步驟 11：D 有 TEST ONLY 等權重但 S_j 不可算、C 無權重；**步驟 12–13 從未在 live 執行** [V]。

| 項目 | 證據 | 目前阻礙 | 最小下一步 |
|---|---|---|---|
| C G3 | 32 議題：評分缺漏 11、候選核准 9、QC 6、棄權 2、needs_review 2、衝突 1、權重未核准 1；沒有 DR 三構面齊全 [V] | 沒有權重；12 個 DR 含 null；11 個意義感格必須棄權 | 你決定 §3 第 1、7 列 |
| D G3 | 29 格人工評分已登錄；6 個意義感棄權不可豁免；DR01 needs_review；9 項新 QC 中 2 項是人工改分後的顯示不一致 [D] | 引擎不能由人工改寫 `system_level_rationale`；退回 G2 會使 29 格失效 | 你決定 Q 原則；要走到 G4 就需對 6 格給明確評分與理由，或接受不評估 |
| E G2 | 23 議題：UR02、06、07、08 缺重要度（blocked，只有研究者能給）、QC 16、needs_review 3 [V] | 重要度未齊，修訂不能執行 | 你提供 4 個重要度與 E-3 值 |
| 首個走到 G4 的案例 | D 最接近（已有人工評分與權重） | 依賴上列 D G3 | 由設計團隊選排序方法；之後匯出並人工目視 |
| 研究者本人的決定管道 | §2 第 4 列 | 目前全是轉錄 | 你經 UI 操作一次 |
| A／B1／B2 配對 | §2 第 7 列 | 沒有真子代理 run | 合成案例配對跑 |
| 更新驗收報告 | `docs/ACCEPTANCE_REPORT_20261111.md`（有過期數字，見 §6） | — | G4 後更新；先修過期處 |

## 5. 開始真實資料評估前的要求

| 要求 | 現況與證據 | 缺什麼 | 最小下一步 |
|---|---|---|---|
| 先以合成案例完成端到端（`CLAUDE.md`） | 0／3 案到 G4；5／12 Gate [V] | 至少一案 G1–G4 加匯出 | §4 |
| 核准的 SOC 錨點、權重、人工核准政策 | 皆未核准（OD-15、OD-2、OD-3） | 研究者核准；規程凍結 | §3 |
| 凍結的正式 config（`formal_evaluation`、`frozen: true`、三項授權旗標、非合成） | 守門已實作；`configs/` 5 個皆 `frozen: false`，沒有 formal config [V] | 填入真實核准並凍結 | 研究者設定 |
| 預註冊（RD-OD22a） | 數值未決 | 主要結果、k、重複次數、對齊程序、盲評隨機化 | 研究者一次決定 |
| 真實案例選定與分配（OD-8） | 專案內沒有真實資料，`data/` 只有 `SYN_*` [V] | 分配與授權 | 研究者決定 |
| 真實資料匯入的前置 | 工具齊備、測試 56 項；實際匯出、附件清單、同意登錄、去識別化、專案外的身分對照表都沒有 | 研究者提供 | 三個授權旗標只由研究者設定 |
| 倫理、同意、訂閱資料訓練設定（OD-9） | 未確認 | 確認帳戶「允許用於訓練」設定與倫理審查範圍 | 研究者確認 |
| 固定模型與環境 | 8 個代理檔皆 `model: inherit`；引擎無法設 temperature 或 seed [V] | 完整模型 ID、Claude Code 版本 | 記錄於 config |
| Prompt 與引擎凍結（不得用正式案例調 prompt） | prompt 仍在演進（v3→v5；v6 候選）[V] | 決定並凍結 QC 配置 | 決定 OD-16 與 v6／P1／P7 |
| A／B1／B2 公平比較 | §2 | 配對 run | §2 |
| 專家盲評與 ESS | 盲評工具已測；ESS 工具與題文沒有 | 專家、隨機化、題文授權 | 研究者提供 |
| 真實審核人與紀錄管道 | `synthetic_test_reviewer` 在真實案例會被拒；UI 無使用者驗證 [D] | 真實審核人角色與經 UI／CLI 的流程 | 研究者定義 |
| 權限防護 | 專案 `.claude/settings.json` 不存在（只有 agents、skills）[V]；使用者層級設定未讀 | deny 規則（禁代為 `decide`、禁讀 `data/restricted`） | 安裝；身分對照表放專案外 |
| run 的持久儲存與備份 | live run 在系統暫存資料夾；E 從無備份 [V] | 持久目錄與每輪驗證備份 | P0 第 2 項 |
| QC 穩定性與人工負擔 | C G2 共 43 次嘗試 [D] | 可接受的 QC 配置與工作量 | 你決定 |
| 計算鎖定、無 API | 已具備 [V] | — | — |

## 6. 異常與不一致

| # | 異常 | 證據 | 建議 |
|---|---|---|---|
| 1 | **push 狀態矛盾**：文件、RD-GIT 與提交訊息寫「未 push」「暫時不要 push」，但本地遠端追蹤紀錄顯示 `1ca807d` 已於 2026-11-12 10:33:56 push（距提交 47 秒），origin/main 與 HEAD 相同。誰 push 無法判斷；已 push 的 16 個檔含本機路徑與使用者名；GitHub 倉庫是否公開未查 | [V] `git branch -vv`、`.git/logs/refs/remotes/origin/main` | 你確認是否你本人所為；若非預期，決定處置（我不做 git 寫入） |
| 2 | **備份缺口**：最新驗證備份是 2026-11-11 09:58，早於 C 的 G2 通過、C 的 G3、D 的 29 筆人工評分、D 暫停；E 從無備份；live run 本體在系統暫存資料夾 | [V] `backups/runs/` 49 個 zip；scratchpad `live/` | P0：新備份並驗證 |
| 3 | **第二個 E run** `runs/SYN_E_SPEAKING_COMPLETE_V3/B1/RUN-20261111T024051-3cebcb`：沒有 `run_owner.json`、G1 att.1 開啟、文件沒有記載、建立者不明 | [V] | 辨識後決定認領或封存；不要 advance |
| 4 | 過期文件：`docs/DEV_PROGRESS.html`（11-10 快照，未追蹤）；`docs/RUN_OWNERSHIP.md`；`ACCEPTANCE_REPORT` 的日誌行數、E 的議題數、「未 push」與 §4 D 的 SOC 列（`scratchpad/trace_check.py` 查錯 key，應為 `human/weights/soc`）；`OPEN_DECISIONS.md` 的 OD-19…23（OD-21 意涵與已核准的 RD-OD21 不同） | [V] | P4 文件整理 |
| 5 | 命名衝突：「P1」（人工 SOC 評分審查 vs QC 同輪完整審查）、「P7」（拆分 vs 分組）、「D3」（OD-3 vs pilot 的 D3-B）。你的「不整合 P1、P7」指 QC 提案的那兩個 | [V][D] | 之後文件加前綴區分 |
| 6 | C、D 的 `run.json` 引擎版本是 0.3.1，現行 0.4.8（一個 run 跨多個版本）；C G1、D G1、D G2 的 QC 是 v3 | [V] | 公平比較與正式評估前決定是否重審 |
| 7 | 兩個 `M` 狀態（`07_Pilot_Cases/` 下 synthetic_01 與 synthetic_02 的 `expected_calculation_output.json`）只是索引 stat 過期，內容與 HEAD、資料包相同 | [V] | `git update-index --refresh` 需你同意 |

## 優先完成清單

| 優先 | # | 項目 | 誰 | 最小動作 |
|---|---|---|---|---|
| **P0 保全**（不改研究內容） | 1 | 確認 push 與倉庫可見性 | 你 | 回覆是否本人所為、倉庫是否公開 |
| | 2 | 新增並驗證 C、D、E 的備份；把 live run 移出暫存或確認備份可還原 | 我可做，等你說可以 | `tools/backup_runs.py`（只寫 git 忽略的 `backups/runs/`）；不碰 live run |
| | 3 | 辨識第二個 E run | 你、我 | 查建立者；決定認領或封存 |
| **P1 研究決定**（解除 G3 的前提） | 4 | 方法學審查的決策 D1（意義感證據界線）、D2（試行解釋表） | 你 | 各一次確認 |
| | 5 | C 的 SOC 權重；含 null DR 的路徑；D 的 Q 原則與 DR01 needs_review | 你 | 逐項決定 |
| | 6 | E 的 UR02、06、07、08 重要度與 E-3 值 | 你（只有研究者能給） | 提供數值 |
| | 7 | 登錄 pilot 的暫定決定 | 你同意後我登錄 | 附加到補充檔 |
| **P2 走通端到端**（需 P1） | 8 | 以 D 走完 G3→G4→方法決定→匯出 | 你、設計團隊、我 | 依第 5 項結果執行 |
| | 9 | 你本人經 UI 操作一次決定 | 你 | 開 `smpf-ui` |
| | 10 | A／B1／B2 在合成案例配對 | 我（需你授權） | 單一引擎版本 |
| | 11 | E 走完 G2–G4；C 走完 G3–G4 | 你、我 | 依第 5、6 項 |
| **P3 真實資料前** | 12 | 獨立盲編碼，再做錨點驗證與凍結 | 你授權 | 審查 §10 T1 |
| | 13 | 凍結 config、預註冊、案例分配、倫理與訓練設定、授權旗標 | 你 | 逐項決定 |
| | 14 | 決定 QC 配置（v6／P1／P7）；固定模型與環境 | 你 | OD-16 等 |
| | 15 | ESS 工具與題文；專家名單與隨機化 | 你 | 提供題文與名單 |
| | 16 | 安裝權限防護；身分對照表放專案外 | 你、我 | 設定 deny 規則 |
| **P4 文件整理** | 17 | 更新 `ACCEPTANCE_REPORT`、`DEV_PROGRESS.html`、`RUN_OWNERSHIP.md`、`OPEN_DECISIONS.md`；修 `trace_check.py`；加 P1／P7／D3 前綴 | 我 | 只改文件與腳本，不動引擎與規則 |

## 限制

- 事實由背景代理重跑測試並讀取 live run 的副本（不是 live 本體）；前後逐檔 sha256 相同。`live_baseline_digest.json` 的彙總演算法無法重現，所以只用檔數與 mtime 與它比較。
- 沒有連網：push 狀態只依本地 ref 與 reflog。
- QC 統計與歷史（首輪偵測率、43 次嘗試）是 [D]，沒有重算。
- 沒有讀使用者層級的 Claude Code 設定，也沒有驗證備份 zip 的內部完整性。
- 軟體測試通過不等於研究驗證；沒有案例進入 G4。
