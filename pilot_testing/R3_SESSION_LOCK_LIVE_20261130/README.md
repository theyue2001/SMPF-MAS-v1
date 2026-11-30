# 工作階段檢查真實驗證：不是由啟動器開的工作階段，什麼都不能做

2026-11-30｜DEVELOPMENT｜引擎 0.14.1、工具守門 `smpf-tool-guard/2`（commit `39dbe5a`）｜Claude Code 2.1.332｜模型 `claude-haiku-5-5`｜合成案例｜套件 `ISO-DEV-20261130T041016Z-3bf4`

**規則**（02_實驗控制/05；C01 環境隔離、C03 單一編排者）：只有經由套件的 `start_claude.sh` 開啟的工作階段，才能在套件內動作。T16 未通過時，A 與 B1 也不得同時執行。

**先前的缺口**：B2 已知限制第 2、11 項。直接在套件內執行 `claude`，雖然會載入 hook，但不受配對鎖限制，所以能和另一組同時執行。

**做法**：
- **啟動器**：preflight 通過後、exec Claude Code 之前，在建置資料夾（兩組套件之外）取得兩把排他 OS 檔案鎖，並記下持有者 pid：
  - 本套件的工作階段鎖；
  - T16 未通過時的配對鎖。
- **持有到結束**：exec 後 pid 不變，Claude Code 會持有這兩把鎖到工作階段結束。
- **工具守門**：每次工具呼叫都先檢查：每把鎖都有人持有，而且持有者是這個 hook 行程的上層行程。不符就拒絕。

**實測**（`tools/isolation_session_lock_check.py`，依序執行）：

| 步驟 | 情境 | 結果 |
|---|---|---|
| L1 | B1 經由 `start_claude.sh` 跑完一個 packet 的派送流程：next-actions、claim-packet、Agent 派給 `smpf-context-analyst`（子代理讀 packet、寫輸出）、advance | **PASS**：6 次 hook 判斷全部放行（其中 2 次來自子代理），持有者 pid 都是啟動器的 pid（exec 後就是 Claude Code）。packet 狀態為 consumed，`verify-run` ok |
| D1 | A：用啟動器的完整參數直接執行 `claude`，不經啟動器 | **PASS**：唯一的一次呼叫（引擎 `--help`）被拒，理由是「not started through the package's start_claude.sh（no session holds the pair lock）」 |
| D2 | A：一般人會直接打的 `claude -p`，載入使用者層和專案設定 | **PASS**：同樣被拒。這個工作階段拿到的工具比啟動器多很多，例如 Edit、SendMessage、Monitor、Cron，也載入了使用者層的 plugin 與 skill。不過 hook 的 matcher 是 `*`，工作階段檢查排在其他判斷之前，所以任何工具都會被拒。實際只發出 Bash 這一次呼叫 |
| H | 本人的一個行程取得 A 的兩把鎖（pid 12600），代替「正在執行的 A 工作階段」 | — |
| D3 | 上述 A 持鎖期間，在 B1 不經啟動器開工作階段 | **PASS**：被拒，理由是「another Claude Code session holds this package pair（package …-A, pid 12600）」 |
| D4 | 上述 A 持鎖期間，在 A 再開第二個工作階段 | **PASS**：被拒，理由同上 |
| L2 | 持鎖行程結束後，A 經由 `start_claude.sh` 執行引擎 `--help` | **PASS**：放行，持有者 pid 等於啟動器 pid |

- 兩組的決策紀錄與 `pair_sessions.jsonl`：雜湊鏈完整。
- 兩組的 `verify-package`：無問題。

**判定**：PASS（`session_lock_results.json`）。

**單元測試**（`tests/test_isolation.py`）：
- 驗證了上層行程中間隔一層 shell 的情況：`/bin/sh -c` 不會 exec，因此走 `ps` 往上查。
- 驗證了工作階段結束後會再被拒。

**仍未涵蓋（已知限制第 2 項）**：
- 使用 `--bare`、`--settings` 覆寫，或在使用者層、managed 層設定 `disableAllHooks`，工作階段就不會載入 hook，這個檢查也就不會執行。preflight 和啟動器會檢查並回報這些情況，但無法阻止使用者自己繞過。
- 本人刻意用程式直接取鎖（如 T16、T04 驗收工具），也能同時跑兩組。這屬於本人的操作，不是代理能做到的。

## 檔案

| 檔案 | 內容 |
|---|---|
| `session_lock_results.json` | 各步驟判定、hook 判斷、解析後的 transcript、鎖規格、兩組 pair 紀錄、verify 結果 |
| `L*.stream.jsonl`、`D*.stream.jsonl` | 各工作階段的完整 transcript |
| `*.stderr.txt` | 各工作階段的 stderr（含 preflight 警告、未信任工作區提示） |
| `guard_logs/` | 兩組的 hook 決策紀錄（含 `session_lock_holders`） |
| `pair_logs/` | 兩組的工作階段鎖紀錄 |
| `BUILD_RECORD.json` | 建置紀錄 |
