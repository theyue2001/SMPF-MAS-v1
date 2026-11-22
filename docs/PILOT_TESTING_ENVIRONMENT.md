# 試行測試環境（引擎 0.10.1，`python -m smpf_mas pilot`）

2026-11-22。工程實作，**未改動 SMPF 方法論**：公式（QFD Min–Max、SOC (x−1)/6、Step12 乘法、Step13 加權加法）、評分量尺與錨點、G1–G4 規則、未核定的 SOC 規則、七代理角色、13 步驟、三種排序與「由設計團隊選擇最終方法」皆不變；`test_methodology_invariance` 與全部 873 個測試通過。

## 1. 架構檢視結論

| 需求 | 檢視前狀態 | 處理 |
|---|---|---|
| 單一 LLM 基準（A） | 有，但只支援舊版 v0.10 封包；handbook **v0.10.7／v0.10.8 下 `init_run` 直接拒絕 A**（目前 DEV2 正用 v0.10.8），A/B 無法在同一規則集比較 | A 改為依規則集決定步驟（`baseline.steps_for`）：v0.10.7+ 加入 `assess_importance`（與 B 相同的 k 候選任務）、`translate_qfd` 使用 v0.10.7 輸入與輸出鍵、UR 交接帶 sub_aspects；v0.10.8 另加與 B 相同的 Step 12–13 獨立精確驗算與穩健性分析（`stage4_checks`）。舊版 v0.10 執行的步驟清單不變 |
| 完整 SMPF–MAS（B1）G1–G4 | 有 | 不變 |
| 機制消融 | 只有 B2（補充性跨階段記憶查詢），且協議規定這是**唯一**已確立的消融；v0.7 已覆蓋 v0.6「多機制任意移除」 | 建立機制登錄表：B2 為預定消融；引擎**既有**設定開關（語意 QC、QC 自動重試、分類重複作答、追溯檢查人工升級）可作「探索性變體」，一次只關一個、對照 B1、真實案例須填研究者決議編號、正式評估設定一律拒絕；會改變方法本身的機制（Stage Gate、確定性檢核、人工介入、協調治理）列為 `not_available` 並拒絕 |
| 相同證據、定義、量尺、公式、可比較輸出 Schema | 公平性檢查已存在 | 修正兩個會**誤判拒絕**的既有問題（見 §2）；A/B 的封包契約（Prompt 家族、輸出 Schema）在共同任務上已以測試驗證相同 |
| 相同 LLM、記錄差異 | 子代理皆 `model: inherit`；引擎只記宣告模型 | 試行清單記錄主對話宣告的模型 ID、Claude Code 版本、effort、session、8 個子代理宣告值；每個指令寫入雜湊鏈帳本；依設計存在的條件差異逐條列入清單與報告 |
| 自動保存輸入與雜湊 | 執行層有 input_hash | 試行層保存已確認資料包（含 intake 兄弟檔）的位元組副本與逐檔雜湊、設定檔雜湊、原始 zip 的雜湊與成員雜湊（zip 本身不複製） |
| 模型／Prompt／設定／系統版本 | 執行層有部分 | 加上程式指紋（引擎、Prompt、Schema、方法規則、子代理定義逐檔 SHA-256）、可重現的程式快照 tar.gz、git commit／未提交差異雜湊 |
| UR/DR、QFD 關係、SOC、排序計算、證據追溯 | 存於各 run 的 memory.sqlite | `pilot collect` 以唯讀方式匯出快照（各階段輸出原文＋雜湊）與 CSV 表 |
| Gate 決策、拒答、衝突、人工介入、錯誤 | 存於 memory／執行日誌 | 快照與表格整理：Gate 報告逐次、核准版本、人工請求與決策、項目層級拒答、輸出中的衝突、錯誤事件 |
| 執行時間、token、成本 | 牆鐘可算；token 依 OD-17 一律 null | 牆鐘、各階段跨度、封包建立→輸出時間；token 只收 Claude Code **回報值的轉錄**（`pilot record-usage`），不估算；成本不計算（訂閱無逐次計價） |
| 客觀指標與執行狀態 | `eval metrics` 已有 | 每次 collect 自動計算並併入報告 |
| 專家評分分離、未填 | 盲評匯出／匯入工具已有 | 每個試行建立空白佔位檔，系統永不寫入；`verify` 檢查仍未填 |
| 隔離目錄、不覆寫 | 無試行層 | 見 §3 |

## 2. 修正的既有問題（工程錯誤，非方法變更）

1. **A 在 v0.10.7／v0.10.8 被拒**：見上表。
2. **公平性 `prompt_set` 誤判**：`PROMPT_RE` 無法解析 `v3+r0107+r0108+<hash>` 這類規則集標籤；且以「所有任務的 Prompt 家族集合」比較，B 開啟語意 QC（A 依設計沒有）就會被判「不公平」。改為正確解析標籤、**只比較兩邊都有執行的任務**，B 專屬任務列為資訊；drift 檢查改用該執行自己的規則集重組 Prompt。
3. **公平性 `same_backend` 誤判**：任務封包目錄以字串前綴比對，路徑含符號連結（macOS `/var` → `/private/var`）時被誤判為後端不同。改為解析後路徑比較。
4. **相同封包在不同條件的 task_id 相同**（task_id 由代理、任務、嘗試次數與輸入雜湊組成），因此用量帳本以 (run_id, task_id) 為鍵。

## 3. 試行目錄與隔離規則

```
pilot_testing/<PILOT_ID>/
  pilot_manifest.json (+ .sha256)   init 時凍結：案例、輸入雜湊、設定、變體、環境、程式指紋、受保護路徑指紋、旗標
  pilot_ledger.jsonl                每個 pilot 指令的雜湊鏈紀錄（session、宣告模型、時間）
  inputs/case/…                     已確認資料包（含 intake_confirmation 等）的位元組副本；所有變體讀同一份
  inputs/base_config.json           綁定後的基礎設定；source_archives.json（原始 zip 的雜湊，不含檔案本身）
  environment/                      environment.json、code_fingerprint.json、code_snapshot.tar.gz、protected_paths_at_init.json
  variants/<V>/config.json          各變體設定（A、B2 與 B1 相同；探索性變體只差一個開關）
  variants/<V>/repNN/runs/…         引擎執行目錄（memory.sqlite、execution_log.jsonl、agent_tasks/）
  usage/usage_ledger.jsonl          token 等用量轉錄（雜湊鏈）
  collected/<V>/repNN/snapshot.json 唯讀快照；collected/tables/*.csv（UTF-8 BOM，可直接以 Excel 開啟）
  reports/                          pilot_report.md／.json、fairness_primary.json、ablation_B1_B2.json、exploratory_variant_checks.json
  expert_evaluation/                EXPERT_SCORES_PENDING.json（空白）＋README；只放實際專家評估資料
```

- 試行目錄只建立一次，存在即拒絕；同一變體同一 replicate 只會有一次執行，重複執行用 `--replicate N`。
- 根目錄不得位於受保護資料夾（`data/`、`runs/`、`backups/`、`pilot/`、`07_Pilot_Cases/`、`configs/`）；這些資料夾在 init 時逐檔雜湊，`verify` 再比對（`data/restricted` 從不讀取）。
- 每次 `start` 重驗輸入副本與設定雜湊；程式檔在 init 之後有變動時，`start`／`advance` 拒絕，除非研究者以 `--allow-code-drift 理由` 確認（寫入帳本並在報告揭露）。
- `collect` 以 SQLite 唯讀模式讀取，測試確認執行目錄位元組不變。

## 4. 操作流程

```bash
python -m smpf_mas pilot mechanisms                       # 可關閉的機制與其協議地位
python -m smpf_mas pilot init --pilot-id <ID> --case <已確認 bundle> --config <設定> \
    --variants A,B1,B2 [--exploratory semantic_qc=RD-...] --orchestrator-model <模型 ID> \
    [--source-archive <原始 zip>] [--purpose …] [--initiated-by <研究者>]
python -m smpf_mas pilot start <pilot_dir> --variant A --backend claude_code --orchestrator-model <模型 ID>
python -m smpf_mas pilot next <pilot_dir>                 # 各執行待派送封包與待人工決策
#   → Claude Code 以封包指定的子代理逐一作答（每封包一個新子代理）
python -m smpf_mas pilot record-usage <pilot_dir> --packet <task.json> --total-tokens N --tool-uses N --duration-ms N
python -m smpf_mas pilot advance <pilot_dir>
#   → B 的人工決策：研究者用 `python -m smpf_mas ui --runs-dir <pilot_dir>/variants/B1/rep01/runs` 或 `decide`
python -m smpf_mas pilot collect <pilot_dir>              # 快照、表格、公平／消融／變體檢查、報告
python -m smpf_mas pilot verify <pilot_dir>               # 完整性與隔離
```

Claude Code 內可用 `/smpf-pilot` 技能依上述流程派送。設定檔範本：`configs/pilot_v0108_TEMPLATE.json`（方法設定沿用 `dev2_v0108`，預註冊三項留空）。

**含 A 的試行必須先預註冊** `soc_weights_approval`、`integration_weights_approval`、`method_decision`（A 沒有執行中的人工管道；缺權重 A 會在第三／四階段失敗，缺方法決策則公平性檢查會因「只有部分執行有最終方法決策」拒絕比較最終順位）。`init` 預設拒絕；研究者可用 `--allow-incomplete-preregistration 理由` 明示接受（記錄並揭露）。

## 5. 保存項目對照

| 要求 | 位置 |
|---|---|
| 輸入資料與檔案雜湊 | `pilot_manifest.json` → `case`、`inputs`；`inputs/source_archives.json` |
| 模型／Prompt／設定／系統版本 | `environment/`；快照 `models_and_prompts`、`tasks[].prompt_version`；`run.versions` |
| UR／DR、QFD 關係、SOC、排序計算 | 快照 `stage_outputs_latest`（原文＋雜湊）、`delivered`；`ur.csv`、`dr.csv`、`relations.csv`（null 與 0 分開）、`importance.csv`（k 與來源）、`soc.csv`、`rankings.csv`（h、Q、S、M、P、三種名次、團隊最終位置） |
| 證據引用與可追溯性 | 各項目 `evidence_ids`；`metrics.json` 的嚴格／寬鬆／連結層級可追溯率與無效連結 |
| Gate、拒答、衝突、人工介入 | 快照 `governance`；`gates.csv`、`human_decisions.csv` |
| 錯誤、時間、token、成本 | 快照 `errors`、`timing`、`tasks`、`usage`；`errors.csv`、`tasks.csv`；成本固定為不計算 |
| 客觀指標與執行狀態 | `collected/<V>/repNN/metrics.json`；`runs.csv`；`reports/pilot_report.md` |
| 專家評分（分離、未填） | `expert_evaluation/`；報告第 9 節只顯示「尚未施測」 |

## 6. 公平性：相同部分與依設計的差異

相同：同一份資料包副本與輸入雜湊、同一設定檔（B2 只差引擎條件；探索性變體只差宣告開關）、同一規則集與任務封包內容（規則段落、輸入、輸出 Schema）、同一 Shared Memory／Execution Log／Structured I/O 驗證器、同一固定計算程式與 v0.10.8 驗算、同一預註冊權重與方法決策、同一宣告模型。

依設計不同（列入每份清單與報告）：A 單一子代理依序完成；A 封包無 MAS 角色規格；A 無獨立 QC、Gate、協調與人工升級，失敗即 failed 不重試（OD-12）；A 的 k 只用 valid 的 AI 候選（OD-28），B 由人逐筆接受（OD-25）；A 不經 G1，第二階段收到自己的非 abstain UR；B 的 SOC 候選在 G3 經人工核准（OD-3）；每封包皆為新子代理對話；無法設定 temperature／seed。

## 7. 煙霧測試

1. **單元／整合測試** `tests/test_pilot_env.py`（10 項）＋ A 條件新測試（`test_rules_v0107`、`test_v0108` 共 3 項）：機制登錄規則、init 拒絕與失敗清除、預註冊檢查、zip 只記雜湊、A／B1／B2／探索性變體端到端（真實任務封包路徑＋測試替身＋合成審核器）、collect 唯讀、公平性無拒絕、B1/B2 消融完整性通過、變體只差宣告開關、用量帳本、程式漂移守門、輸入竄改與專家佔位檔被填寫的偵測、清單竄改偵測、相對路徑回歸測試、CLI 往返。完整套件 873 項通過。
2. **腳本化試行** `tools/pilot_smoke_test.py` → `pilot_testing/SMOKE-SYN01-SCRIPTED-20261122/`：四個變體全部完成 G1–G4／A 全步驟；公平性 `fair_with_flags`（無拒絕）、消融 `pass`、探索性變體 `pass`、verify `ok`、專家評估「尚未施測」。其用量紀錄是標示 NOT real usage 的佔位值。
3. **真實子代理試跑**（合成案例、只跑 A）→ `pilot_testing/SMOKE-SYN01-LIVE-A-20261122/`：結果見 §9。

## 8. 限制與待研究者決定

- **OD-29（新）**：探索性機制變體是否納入試行或正式評估、納入哪些。目前只作探索、真實案例須研究者決議編號、正式評估設定一律拒絕。
- **OD-30（新，延伸 OD-17）**：token 是否採「Claude Code 回報值的轉錄」作為資源指標。目前：引擎日誌維持 null、不估算；試行帳本只收轉錄值並標示來源；成本不計算。
- **OD-9**：正式評估前是否把 8 個子代理檔的 `model: inherit` 改為同一個完整模型 ID；目前只能記錄主對話宣告的模型。
- **OD-2／OD-21／OD-22**：兩個試行案例的 SOC 權重、α/β、最終方法決策與預註冊項目（k、對齊程序、盲評隨機化）須由研究者／設計團隊提供；系統不代填。
- **OD-8**：哪些真實案例作試行、哪些作正式評估，未分配。
- 第一輪案例（TEST_G_INTERVIEW15）的原始 zip 與已匯入資料包**無法以雜湊直接連結**（匯入時使用 CSV 匯出與逐人 txt 逐字稿）；第二輪（DEV2_AC_INTERVIEW8）的表單 xlsx 雜湊與匯入紀錄一致。試行一律使用研究者已確認的資料包。
- 跨執行指標（Top-k、Spearman、κ、ICC）需人工對齊檔才計算；不以文字相似度自動對齊。

## 9. 真實子代理試跑結果（2026-11-22，合成案例，只跑條件 A）

`pilot_testing/SMOKE-SYN01-LIVE-A-20261122/`；主對話宣告模型 `claude-opus-5-5`，子代理 `smpf-single-llm`（`model: inherit`），handbook v0.10.8。

| 封包 | 子代理結果 | Claude Code 回報 token／工具次數／時間 |
|---|---|---|
| context_analysis | 1 筆情境摘要，needs_review（證據類型未標示） | 16,425／3／36.4 s |
| structure_needs | 3 UR、evidence_audit 3 筆、分類理由齊全；2 個 UR needs_review | 30,347／3／78.9 s |
| assess_importance | 3 個 k 候選全部 abstain：證據只寫期望、沒有未滿足時的後果，依 v0.10.8 規準不給分 | 21,947／3／36.0 s |
| translate_qfd | 3 DR、9 格關係（無 null）、v0.10.8 轉譯鏈與 relation_notes、技術假設分開標示 | 45,370／3／163.1 s |

結果：A 依規則於 Step 8 前結束為 `failed`（`importance_missing`：UR01–UR03），系統沒有補值；evaluate_soc 未派送。這驗證了：
- 新的 A 路徑在真實模型下可走完 v0.10.8 的 context → needs → importance → QFD 封包，輸出全部通過共用交接驗證；
- 缺 k 時 A 失敗並記錄、不補值（OD-28、OD-12）——這是條件本身的結果，不是工程錯誤；
- Claude Code 在每次子代理結束時會回報 `subagent_tokens`、`tool_uses`、`duration_ms`，可轉錄進用量帳本（共 114,089 token，涵蓋 4/4）；只有總量，沒有輸入／輸出拆分；
- 程式漂移守門實際生效：試跑期間另一個 Claude Code 工作階段同時修改 `smpf_mas/post_run_correction.py`、`smpf_mas/memory.py` 等檔案（加上本工作階段事後修改的技能說明），`advance` 被拒絕；本次以「合成煙霧測試、變動不在 A 的執行路徑」為由確認，三次確認皆寫入 `pilot_ledger.jsonl`，`verify` 回報「init 後程式已變動」。
- 試跑也找出一個錯誤並已修正：以相對路徑啟動試行時，run.json 記下相對的封包目錄，快照因此漏掉任務時間與用量；現在試行指令一律先轉為絕對路徑（回歸測試 `TestRelativePaths`）。

注意：合成案例的證據只有三句「使用者希望…」，沒有後果描述，所以 k 全數 abstain 是預期中的合理結果；真實試行案例須由研究團隊確認是否另外提供重要度評分（`need_importance`）或接受 A 在此處失敗的比較設計。
