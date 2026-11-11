# 案例與 run 的專屬負責工作階段

- 依據：研究者指示（2026-11-10）：「Confirm exclusive ownership of Case C and Case D, including their current run IDs. Do not allow concurrent writes to the same case.」
- 研究者在工程端工作階段的指示（2026-11-09，由該工作階段轉述）：「smpf-mas-86 owns Case D exclusively. Keep Case C with its existing live-run owner.」C 的 live run 自建立起就由 smpf-mas-86 推進。

| 案例 | 條件 | run ID | 專屬負責 | 目前位置 |
|---|---|---|---|---|
| C `SYN_C_SLEEP_COMPLETE_V2` | B1 | `RUN-20261109T053145-8314ab` | smpf-mas-86 | G2 第 11 次 |
| D `SYN_D_ACTIVITY_COMPLETE_V2` | B1 | `RUN-20261109T053147-06b20b` | smpf-mas-86 | G3 第 5 次（重發後） |

兩個 run 都放在 smpf-mas-86 的工作階段暫存區（`live/`），驗證過的備份在 `backups/runs/`。

## 規則

- **寫入只限負責人**：只有負責的工作階段能對該 run 執行會寫入的動作。
  - 寫入動作包括 `advance`、`decide`、`retry-semantic-qc`、`reissue-request`、派送子代理任務，以及本機 UI 的決定。
  - 其他工作階段只能用 sqlite `mode=ro` 唯讀查詢，例如備份與稽核。
- **程式層的保護**：`smpf_mas/runlock.py` 會在 run 目錄建立 `.lock`，讓不同行程不會同時推進同一個 run。
  - 目前取得鎖的有 `advance`、`export` 和本機 UI。
  - `decide`、`retry-semantic-qc`、`reissue-request` 尚未納入（2026-11-10 發現，已請工程端補上）。
- **共用的引擎檔案**：同一時間只由一個工作階段修改，交接時以 SHA-256 確認基準。
- **變更負責人**：要由研究者明確指示，並登錄在本檔檔尾。本檔只增不改。

## 紀錄

- 2026-11-10：工程端（smpf-mas-0d）確認上表的歸屬，研究者決議登錄為 `docs/DECISION_REGISTER_SUPPLEMENT.md` 的 RD-OWN-20261110。
- 2026-11-10：引擎 0.4.5 已把 `decide`、`retry-semantic-qc`、`reissue-request` 納入 `run_lock`，結束時一律關閉 run，測試見 `tests/test_cli_locks.py`。上面「尚未納入」的缺口已修正。
- 2026-11-11：引擎 0.4.7 加入選用的程式層擁有權檢查（RD-RG-20261110）。對某個 run 執行 `claim-run` 後，其他 Claude Code 工作階段的寫入指令會在取得 run_lock 前被拒絕。C、D 目前沒有 `run_owner.json`；是否由 smpf-mas-60 認領 C、D，待其與研究者確認。複製或還原的 run 目錄改綁自己的 `agent_tasks`，在副本推進不會再寫進 live run。
