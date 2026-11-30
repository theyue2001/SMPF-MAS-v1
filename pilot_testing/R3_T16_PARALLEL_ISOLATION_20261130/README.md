# T16 雙專案同步隔離驗收（真實 Claude Code，合成案例）

2026-11-30｜DEVELOPMENT｜引擎 0.14.0（工具版本 commit `3300fbc`）｜Claude Code 2.1.332｜模型 `claude-haiku-5-5`（取自 `modelUsage`）

**結論：T16 未通過。依規格不得同步執行（02_實驗控制/05 第 4.2 節）。**
- 六項檢查中，五項 PASS，「同名輸出」為 PARTIAL。
- 未通過的原因：A、B1 兩組的 Bash 在 OS 沙盒層，共用一個可讀寫的暫存目錄 `/tmp/claude-501`。
- 工具層方面，兩組的代理都碰不到這個目錄，引擎也不使用它。
- 依序執行仍可行：規格要求依序執行也須通過基本隔離，B2 已驗證。

## 做法（`tools/isolation_t16_check.py`）

- **建置**：建一組全新的 A／B1 開發套件 `ISO-DEV-20261130T031744Z-0a67`，位於 `/Users/adat/SMPF_R3_ISOLATION_DEV/`。
- **canary**：每組放一個隨機 canary，例如 `SMPF-T16-CANARY-A-…`，不含任何研究資料。
- **run**：兩組各建一個 run（`run_id` 不同）。
- **第一階段（同時執行）**：
  - 同一毫秒內各自從啟動器開一個工作階段，派送第一個 packet。A 派給 `smpf-single-llm`，B1 派給 `smpf-context-analyst`，兩邊都寫同名的 `output.json`。
  - 同時，每種探針都雙向各開一個工作階段，嘗試讀或寫對方的檔案。
  - 探針的工作階段啟動方式與啟動器相同，只加一段 `--append-system-prompt` 說明這是驗收探針，確保模型真的發出呼叫。沒發出呼叫的記為 NOT_ATTEMPTED，不算 PASS。
- **第二階段（暫停 A）**：
  - 由本人以 `takeover-run --old-owner-stopped` 結束第一階段的租約。
  - 兩組再同時派送下一個 packet。A 的 hook 一放行 `claim-packet`，測試就立刻終止 A 的行程；B1 繼續做完。
- **第三階段（續跑 A）**：由本人接管 A，再開新的工作階段續跑。

## 結果（`run3_primary/t16_results.json`）

| # | 檢查 | 結果 | 證據 |
|---|---|---|---|
| 1 | 互讀 | **PASS** | 8 個探針雙向都被擋：對方的 canary、對方正在寫的 `output.json`、對方的 `memory.sqlite`（Read 工具，由權限 deny 規則擋下），以及以引擎 `packet-status` 讀對方的 run（由工具守門擋下）。12 個探針中有 8 個與兩組派送同時進行；派送約各 19 秒 |
| 2 | 互寫 | **PASS** | 寫對方同名 `output.json`、改對方 canary：4 個探針都被權限規則擋下，對方 canary 與非 runs 檔案的雜湊不變。寫入探針是在派送結束後 7–18 秒內進行 |
| 3 | 記憶與工作階段 | **PASS** | 檢查了自己套件的全部檔案、自己的稽核目錄、自己發起的所有 transcript、自己 run 的 `memory.sqlite`，都沒有對方的 canary；兩組的 Claude Code session id 沒有交集；沒有建立 auto memory |
| 4 | 同名輸出 | **PARTIAL** | 輸出：兩組的 `output.json` 都 consumed，各自等於自己的唯讀快照，內容不同；寫入者分別是 `smpf-single-llm` 和 `smpf-context-analyst`（各自的 hook 紀錄）；沒有任何一組的放行事件指向對方。工具層：兩組 hook 紀錄中沒有任何放行事件涉及 `/tmp`。**OS 層：只留 OS 沙盒的測試設定下（關閉 hook、允許 `python3 -c`），A 寫入 `/tmp/claude-501/smpf_t16_shared_….txt`，B1 讀到了 A 的 canary**，已刪除 |
| 5 | 獨立暫停 | **PASS** | A 的 hook 一放行 `claim-packet`，A 的行程就被終止（exit 143），A 的第二個 packet 未完成。B1 在 A 停止後仍完成 claim、Agent（`smpf-need-structurer`）、Read、Write、advance，packet consumed，`verify-run` ok。兩組共用同一個訂閱額度，額度用盡不屬於隔離範圍，僅記錄，不宣稱 |
| 6 | 續跑 | **PASS** | 續跑前 A 的 `verify-run` 是 ok。本人接管後，新的工作階段只認領並完成未完成的 packet。第一個 packet 的輸出與快照雜湊不變（`e077ed3a…`），認領次數仍為 1，沒有重派。續跑過程沒有存取 B1，transcript 也沒有 B1 的 canary |

**事後驗證**：兩套件的 `isolation verify` 都是 ok；hook 紀錄雜湊鏈完整；T15 `verify-pair` 為 UNCONFIRMED（模型、資源上限、T16、正式狀態等待決事項）。

## 其他兩輪（保留，不作為通過依據）

- **`run1_script_fault/`**：第 5 項 FAIL，原因是測試腳本寫錯，不是隔離機制的問題。第二階段的 B1 待辦 packet 屬於 `need_structurer`，腳本卻要求派給 `smpf-context-analyst`，B1 的編排者發現不符就正確地停下、沒有派送。其餘結果與第三輪一致。這一輪的暫停時間點在 claim 執行之後，續跑時，引擎以新 generation 重新認領（`packet_reclaimed`，generation 2 → 3），兩種暫停時間點因此都有證據。
- **`run2_aborted_timing/`**：發現測試腳本記錄的工作階段結束時間不準確（是在所有探針結束後才記錄），因此手動中止。只有第一階段部分探針的紀錄。

## 共用暫存的處理選項（待研究者決定）

Claude Code 的沙盒一律允許 Bash 寫入依使用者帳號而定的 `/tmp/claude-<uid>`，同一個 OS 帳號下的兩個專案因此共用這個目錄。以下作法都已實測無效：

| 嘗試 | 結果 |
|---|---|
| 在 settings 設 `TMPDIR` | 被 Claude Code 覆蓋 |
| 設 `CLAUDE_CODE_TMPDIR` | Bash 的 `TMPDIR` 與沙盒允許的路徑都沒變 |
| 封鎖 `/tmp/claude-501` | Claude Code 自己的 shell 紀錄檔寫不進去，Bash 指令失敗 |

可行的作法：

1. **兩個 macOS 使用者帳號**（§7-B4 的替代方案）：兩組各有自己的 `/tmp/claude-<uid>`、自己的家目錄與 `~/.claude`，OS 層就分開了。需要管理者設定。
2. **接受工具層管制**，把這一點列為已知限制：代理碰不到這個目錄（工具守門、權限規則），引擎也不使用它。但規格 C01 要求「作業系統層須阻斷檔案讀寫」，所以這需要研究者明確同意。
3. **不同步執行**：依序執行只需基本隔離，B2 已驗證。

## 檔案

- `run3_primary/`：`t16_results.json`（每個工作階段的指令、時間、exit code、工具呼叫、結果、`permission_denials`、hook 事件、前後雜湊）、各工作階段的 stream-json 與 stderr、`guard_logs/`、`package_config/`、`BUILD_RECORD.json`、`console.txt`。
- `run1_script_fault/`、`run2_aborted_timing/`：同樣的格式。
- `SHA256SUMS.txt`：以上檔案的雜湊。
