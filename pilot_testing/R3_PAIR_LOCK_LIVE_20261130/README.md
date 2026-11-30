# 配對鎖真實驗證：T16 未通過時，A 與 B1 不同時執行

2026-11-30｜DEVELOPMENT｜引擎 0.14.0（commit `4a2c6af`）｜Claude Code 2.1.332｜模型 `claude-haiku-5-5`｜合成案例

**規則**（02_實驗控制/05 4.2；C01）：T16 未通過、研究者也未核准時，A 與 B1 只能依序執行。

**做法**：
- `start_claude.sh` 先通過 preflight。
- 接著對建置資料夾中的 `.smpf_pair_session.lock` 取得排他的 OS 檔案鎖（flock）。
- 再以 exec 啟動 Claude Code。exec 後的 pid 不變，Claude Code 會沿用這個鎖到工作階段結束；程式當掉時，OS 也會自動釋放。
- 同一組套件的第二個工作階段，在 Claude Code 啟動前就被拒絕。
- 啟動與拒絕都寫入各套件自己稽核目錄中的 `pair_sessions.jsonl`，以雜湊鏈串接。

**實測**（`tools/isolation_pair_lock_check.py`，套件 `ISO-DEV-20261130T032557Z-7247`）：

| 步驟 | 結果 |
|---|---|
| 1. A 的工作階段（pid 7752，執行引擎 `--help` 後回覆） | exit 0，回覆 `done` |
| 2. A 仍在執行時，啟動 B1 | exit 1，Claude Code 沒有啟動（stdout 為空）。stderr 顯示「a Claude Code session is already running in this package pair (package …-A, pid 7752 …)」 |
| 3. A 結束後，再啟動 B1 | exit 0，回覆 `ok` |
| 稽核紀錄 | A：`pair_session_started`（pid 7752）。B1：`pair_session_refused`（持有者 pid 7752），之後 `pair_session_started`（pid 7802）。兩份雜湊鏈都完整 |

**判定**：PASS（`pair_lock_results.json`）。

**相關說明**：
- 單元測試另外以兩個 OS 行程驗證：持有者結束後，鎖由 OS 釋放（`test_t16_not_passed_one_session_per_pair_at_a_time`）。
- T16 驗收工具刻意同時啟動兩組，所以改以函式庫直接呼叫，不經過這個鎖。
- 繞過啟動器直接執行 `claude`，不受這個鎖限制（已知限制）。
