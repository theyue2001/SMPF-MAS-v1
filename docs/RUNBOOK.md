# SMPF–MAS 引擎操作手冊（Phase 1–3）

需求：Python 3.10 以上與 `openpyxl`、`reportlab`（匯出用）。不需要也不使用任何 LLM API；語意工作由 Claude Code 子代理完成，見 [CLAUDE_CODE_WORKFLOW.md](CLAUDE_CODE_WORKFLOW.md)。限制見 [LIMITATIONS_NO_API.md](LIMITATIONS_NO_API.md)。所有指令在專案根目錄執行。

## 1. 檢查與測試
```powershell
python -B -m smpf_mas validate-spec                   # 計算模組雜湊、Schema、兩組合成案例
python -B -m unittest discover -s tests -t .          # 引擎測試（含原 11 項計算單元測試）
cd 03_QFD_SOC_Scoring; python -B -m unittest discover -s tests -p "test_*.py"; cd ..   # 只跑原計算測試
```
一律加 `-B`：不寫 `__pycache__`，避免在 v0.10 資料包資料夾（00–08）內產生非資料包檔案；快取已列入 `.gitignore`。
**不得以 `python 07_Pilot_Cases/run_synthetic_cases.py` 直接執行**——它會覆寫資料包內的 `expected_calculation_output.json`；驗證只 import 其 `run()`（`validate-spec` 與 `tests/test_spec_integrity.py` 即如此）。資料包檔案不得修改，規則見全域 CLAUDE.md。

選用：安裝 `pycel` 後，測試會實際重算 `SMPF_Results.xlsx` 的公式並與系統值比對；未安裝則跳過該項。

## 2. 在 Claude Code 中操作（主要方式）
| 指令 | 作用 |
|---|---|
| `/smpf-run <case> [B1\|B2\|A] [config]` | 建立執行並開始派送子代理 |
| `/smpf-step <run_dir>` | 派送待處理的子代理封包、推進引擎；遇人工決策即停 |
| `/smpf-status <run_dir>` | 由 smpf-coordinator 說明狀態與下一步 |
| `/smpf-ui` | 啟動本機審查介面（人工決策在這裡做） |
| `/smpf-export <run_dir> [--draft]` | 匯出 `SMPF_Quality_House.pdf`、`SMPF_Results.xlsx` |
| `/smpf-experiment <case> <config>` | A／B1／B2 公平比較 |

## 3. 不經 Claude Code 的指令
```powershell
python -m smpf_mas run --case 07_Pilot_Cases/synthetic_01 --condition B1 --backend claude_code
python -m smpf_mas next-actions runs/<case>/<cond>/<run_id>     # 待派送的子代理封包／待決人工請求
python -m smpf_mas advance      runs/<...>                      # 子代理寫完 output.json 或人工決策後
python -m smpf_mas status       runs/<...>
python -m smpf_mas review       runs/<...>                      # 待審請求
python -m smpf_mas decide       runs/<...> --request <REQ-ID> --decision accept `
       --reviewer-id R01 --reviewer-role researcher --rationale "..."   # 人在自己的終端機執行
# 在 Claude Code 內只能轉錄人的明確指示（0.3.0）：加 --channel claude_code_transcription --instruction-text "<原文>"
# G1 逐項裁決（0.3.2）：--decision request_revision --payload targeted.json（{"revision_scope":"targeted"}）
#   → python -m smpf_mas adjudication-report runs/<...>   # 報告＋範本寫入 <run_dir>/reports/
#   → --decision provide_input --payload adjudication.json（{"g1_adjudication":{needs, conflicts, other_issues}}）
#     revise 可帶 correct_note（0.3.6）：說明註記哪裡已與裁決矛盾，由代理只改寫那幾句
python -m smpf_mas retry-semantic-qc runs/<...> --request <REQ-ID> --reason "..."   # 語意 QC 因系統故障未執行時重做（0.3.5）；0.4.5 起逐項清單不完整也走此路
python -B -m smpf_mas qc-rounds runs/<...> [--gate G2|all]     # 唯讀：逐輪 finding 狀態、阻擋／建議性、人工負擔、首輪覆蓋（RD-Q3；docs/QC_ROUNDS.md）
python -B -m smpf_mas issue-groups runs/<...>                 # 唯讀：開啟請求的議題依 DR／UR／Evidence 分組，附決定歷程（RD-Q1）
python -m smpf_mas rankings     runs/<...>                      # 三種排序（唯讀）
python -m smpf_mas trace        runs/<...> DR01                 # DR → UR → Evidence → 來源定位
python -m smpf_mas export       runs/<...> [--draft] [--include-excerpts]
python -m smpf_mas verify-log   runs/<...>
python -m smpf_mas ui --port 8765                               # http://127.0.0.1:8765/
python -m smpf_mas demo-synthetic [--test-decision weighted_additive_step13]   # 合成 fixture，不需子代理
python -m smpf_mas adjudication-report runs/<...>   # 開啟中的 G2 請求：唯讀審查報告＋worksheet（只列引擎目前接受的選項）
# G2 逐項修訂（0.4.0 E-1）：--decision request_revision --target-stage stage2 --payload g2_revision.json
#   （只限關係值與 DR 文字；須涵蓋所有開啟議題；見 docs/G2_ADJUDICATION.md §3）
# 移除 UR（0.4.3，RD-OD19）：G2–G4 不可對 UR 標不評估；改 --decision request_revision --target-stage stage1 --payload {"revision_scope":"targeted"}
#   → adjudication-report（列出可移除 UR）→ provide_input {"g1_adjudication":{"needs":[{…"action":"exclude"…}]}}
#   → G1 重檢 → Stage 2 只刪該 UR 的關係欄（RD-OD19a；見 docs/G2_ADJUDICATION.md §4）
# 正式評估（0.4.3，RD-OD21）：設定檔 formal_evaluation: true 需 frozen: true 與三項核准，否則拒絕建立 run
python -m smpf_mas sensitivity runs/<...> --alphas 0,0.25,0.5,0.75,1   # α 敏感度（描述性；G4 起；不改權重與決策；不進正式交付）
python tools/backup_runs.py snapshot --label <標籤> <case 或 run 資料夾>  # 驗證式備份 → backups/runs/（不進 Git；見 backups/README.md）
```

## 3a. Phase 4：匯入與評估（離線、無 LLM）
一般操作見 [INTAKE_ONE_ENTRY.md](INTAKE_ONE_ENTRY.md)（一站式流程，建議）。詳見 [PHASE4_INTAKE.md](PHASE4_INTAKE.md)、[PHASE4_EVALUATION.md](PHASE4_EVALUATION.md)、[G3G4_EXPORT_TESTS.md](G3G4_EXPORT_TESTS.md)、[G2_ADJUDICATION.md](G2_ADJUDICATION.md)。
```powershell
python -m smpf_mas intake run --job 工作檔.json      # 一站式：驗證 → 資料包 → 追溯檢查 → 摘要（見 INTAKE_ONE_ENTRY.md）
python -m smpf_mas intake confirm --case <案例> --reviewer-id <誰> --reviewer-role <角色> [--acknowledge-warnings]   # 研究者確認；之後才能 run
python -m smpf_mas intake form | attachments | build-bundle | trace-check ...   # 分步指令（保留）：Google 表單匯出＋附件 → 八模組資料包＋manifest
python -m smpf_mas eval check-fairness | compare | ablation-check | metrics | blind-export | blind-import | leak-scan ...
```
- 匯入：不下載連結；身分對照表必須放在專案外；三個授權旗標只來自研究者確認；資料包直接進 Stage 1／G1（無前置閘門）。
- 評估：只做描述；k、主要結果、ICC 形式、對齊程序等由預註冊決定（OD-22），工具不預設。跨條件指標需要人工對齊檔。

## 4. 語意後端
| `--backend` | 用途 |
|---|---|
| `claude_code` | 引擎寫任務封包，由 Claude Code 子代理回覆（無 API、無網路呼叫） |
| `file` | 預先撰寫的結構化輸出（合成 fixture 或人工撰寫），記錄 provenance |
| `none` | 無語意能力；代理一律 abstain，不產生內容 |

`claude_code` 只在案例授權研究用途、已去識別化、允許外部 AI 處理時才寫封包；每筆證據另查同意狀態與疑似個資。

## 5. 設定檔
- `configs/synthetic_engineering_test.json`：合成案例專用的預先核准權重（標記 `synthetic_test_reviewer`，不可用於真實案例）。
- `configs/experiment_config.TEMPLATE.json`：正式實驗範本；填入真實核准紀錄、設 `frozen: true`。`semantic_qc: true` 會在 G1–G3 加入 smpf-quality-checker 的語意審查。
- `configs/examples/`：人工輸入 payload 範本（重要度、權重、最終方法決策；`importance_review.EXAMPLE.json` 為 G2 對 AI 候選分數的接受／自填範本）。
- G2 重要度（0.5.0）：研究團隊不必預先評分；QFD 代理對無評分的 UR 提 AI 候選分數，預設逐筆人工接受（`importance_human_review_policy: all_candidates`）。詳見 `docs/G2_IMPORTANCE_AI_CANDIDATE_20261113.md`；評分錨點與覆核規則為未核定候選。

## 6. 正式交付
- `SMPF_Quality_House.pdf`：主頁依參考圖版型（A3 橫式；內容過多時改 A2／A1 而不截斷），附頁 A 為三種排序比較與設計團隊決策，附頁 B 為需求分類、證據追溯與屋頂相關。最終排序列標示團隊選定的方法；尚無決策時只能匯出浮水印草稿。
- `SMPF_Results.xlsx`：系統值（權威）＋可編輯輸入與公式重算欄、一致性檢查、決策與閘門紀錄。預設不含證據摘錄。
- 兩檔共用 case_id、run_id、method_version、決策編號與版本；內部 JSON 與 Execution Log 不屬交付成果。

## 7. 架構速覽
```
smpf_mas/
  scoring.py      鎖定版本載入 03/smpf_scoring.py（雜湊不符即拒絕）
  calc.py         Step 8–13 輸入組裝與狀態（不含公式）
  agents/         七代理；backends.py：claude_code 任務封包／file／none
  workflow.py     協調治理狀態機（B1/B2）、等待子代理、人工決策、同 Gate 重檢
  baseline.py     A 條件（可續跑）
  runs.py         執行清單、next-actions
  exports/        model.py、pdf.py、xlsx.py、runner.py
  ui/             本機審查介面（server.py＋static/）
  g2_adjudication.py  G2 唯讀審查報告
  sensitivity.py  α 敏感度（描述性）
  intake/         Phase 4 離線匯入（表單、附件、同意、去識別、擷取、資料包、追溯）
  evaluation/     Phase 4 評估（公平性、消融、客觀指標、盲評匯出／匯入）
.claude/agents/   8 個子代理定義（7 個 MAS 角色＋A 條件單一 LLM）
.claude/skills/   /smpf-run、/smpf-step、/smpf-status、/smpf-ui、/smpf-export、/smpf-experiment
runs/<case>/<condition>/<run_id>/  run.json、memory.sqlite、execution_log.jsonl、agent_tasks/、exports/
```

## 8. 引擎 0.4.7：沙箱、run 擁有權與 QC 一致性（RD-RG-20261110）
```powershell
python -B -m smpf_mas run-owner <run_dir>                                    # 誰可寫入、任務封包綁定（唯讀）
python -B -m smpf_mas claim-run <run_dir> --label <工作階段名稱>               # 認領：其他 Claude Code 工作階段的寫入指令被拒
python -B -m smpf_mas claim-run <run_dir> --label <名稱> --session-id <ID> --transfer-reason "<理由>"   # 轉移
python -B -m smpf_mas release-run <run_dir> --reason "<理由>"
python -B -m smpf_mas qc-consistency <run_dir> [--gate G2] [--out DIR]       # 唯讀（sqlite mode=ro）
```
- 複製或還原的 run 可以推進：任務封包寫進副本自己的 `agent_tasks`，不會寫回原 run。
- 轉移擁有權只能由擁有者，或研究者在自己的終端機執行；其他 Claude Code 工作階段不能接手。
- 稽核進行中的 run 時，用 `qc-consistency` 或 sqlite `mode=ro`。`status`、`next-actions` 等會在 access 表新增讀取紀錄，資料庫檔案的雜湊因此會變；比對時改比 entries。

## 9. 引擎 0.4.8：QC 改進 A（qc-checklist-2／prompt v5）
```powershell
# 沙箱首輪評估：讀 run（sqlite 唯讀），封包只寫到 --out；--engine-root 指定用哪個引擎版本的 prompt
python -B tools/qc_firstpass_eval.py packet <run_dir> --version 1 --out <sandbox_dir> [--engine-root <repo>]
#   由 smpf-quality-checker 子代理回答 <sandbox_dir>/agent_tasks/<task_id>/task.json
python -B tools/qc_firstpass_eval.py score  <run_dir> --version 1 --out <sandbox_dir> [--engine-root <repo>]
```
- 0.4.8 之後新產生的語意 QC 封包都是 `semantic_qc@v5`、`qc-checklist-2`。已存在的 v4 紀錄不受影響。
