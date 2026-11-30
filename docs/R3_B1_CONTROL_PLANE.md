# R3 B1｜控制面修補（引擎 0.13.0）

2026-11-30｜DEVELOPMENT｜分支 `dev/r3-integration`｜`allow_formal_run=false`

本次依實驗二控制規範 v0.5-R3 的 C02–C04、C03、C06 與 D07 實作控制面。
- **未改動**：公式、排序政策、QC、Gate、研究規則；`smpf_scoring.py` 未改，雜湊仍為 `c2edfc6a…`。
- **範圍**：只套用在新建的 run。沒有 `control.sqlite` 的舊 run 維持 0.12 的行為。

## 1. 機制

| 規格 | 實作 | 位置 |
|---|---|---|
| C03 單一編排者 | 每個 run 有一份「租約」，記錄擁有者與 generation 編號。寫入前以原子方式比對擁有者（compare-and-swap）：Claude Code 工作階段第一次寫入時取得擁有權；其他工作階段一律拒絕，並寫入衝突事件。擁有權**不會因逾時而轉移**，接管只能由本人在自己的終端機執行 `takeover-run --old-owner-stopped`，執行後 generation 加 1 | `smpf_mas/control.py` 的 `RunControl.ensure_writer`、`takeover`、`release` |
| C03 鎖 | 改用作業系統檔案鎖 `.run.lock`（`fcntl.flock`／`msvcrt.locking`），行程結束時由核心自動釋放。原本「鎖檔超過 300 秒就刪除」的邏輯已移除。run 忙碌時拒絕並記錄事件 | `smpf_mas/runlock.py` |
| C03 冪等派送 | packet 狀態依序為 `pending → claimed → submitted → consumed`。轉換一律在 `BEGIN IMMEDIATE` 交易內以 compare-and-swap 進行。重複認領、沒有認領就寫出輸出、在舊 generation 下認領的輸出，都會被拒絕並記錄。packet 一經寫出就不再重寫 | `RunControl.claim`、`consume`、`write_packet`；CLI `claim-packet` |
| C02 收集器 | 消耗前依序檢查：<br>• packet 目錄未經 symlink，且解析後的路徑位於本 run 的 `agent_tasks` 內<br>• 目錄內只有 `task.json` 與 `output.json`<br>• `task.json` 雜湊與寫出時相同<br>• 狀態為 claimed，且 generation 一致<br>• 輸出中的 `_meta.task_id`（若有）與本 packet 相符<br>任一項不符就拒絕：不推進階段、不刪除任何檔案、記錄路徑與雜湊。本人可用 `quarantine-packet` 把檔案搬到 `quarantine/`（附雜湊，絕不刪除） | `RunControl.consume`、`quarantine` |
| C04 不可變 | 消耗時把 `task.json` 與 `output.json` 以位元組複製到 `consumed/<task_id>/`，副本與原檔都設為唯讀。packet 帳本另外鏡像到 run 目錄**之外**的 `$SMPF_AUDIT_ROOT/<run_id>/<control_id>_mirror.jsonl`（預設 `~/.smpf_mas/audit`），以雜湊鏈串接 | `consume`、`AuditMirror` |
| C04 驗證 | 每個寫入指令（advance／decide／retry／reissue／export／pilot advance／g2-audit）取得鎖後都先執行 `guard`：<br>• 重算每個已消耗輸出與快照的雜湊，並和控制帳本、外部鏡像比對<br>• 檢查 `task.json`<br>• 掃描 packet 目錄是否有白名單外的檔案<br>• 驗證執行日誌雜湊鏈、控制事件雜湊鏈、Shared Memory 每筆內容雜湊（以唯讀方式開啟）<br>任一問題都會把 run 標為 `PROVENANCE_COMPROMISED`、寫出事故紀錄，並永久停止寫入（需改開新 run）。`verify-run`、`pilot verify` 執行同一套唯讀驗證 | `verify_run`、`guard` |
| C04 副本 | 每個控制面有自己的 `control_id`。<br>• 整包複製的 run 是唯讀的，以免副本污染原 run 的鏡像<br>• run 目錄搬移時，系統會自動記錄<br>• `sandbox fork` 會重新登錄：給新的 `control_id`、不繼承原租約、把已消耗紀錄重播到新鏡像；複製期間持有 parent 的鎖 | `_location_problem`、`rekey_copy`；`sandbox.fork` |
| C05 | 正式模式下，程式漂移不能以 `--allow-code-drift` 豁免 | `pilot/core.py` 的 `_guard_code` |
| C06 | 續跑就是在鎖內 advance，因此每次都會先驗證、比對 generation；接管會留下事件 | 同上 |
| D07 技術重試 | 無法解析的輸出（非 UTF-8、不是 JSON、不是物件）屬技術錯誤，不算語意棄權：以 `<task_id>__t2`、`__t3` 重發新 packet，不消耗語意返工次數。初次之後最多自動重試 2 次，之後拋出 `TECHNICAL_RETRIES_EXHAUSTED` 並暫停，只有本人可用 `packet-retry` 再給一次 | `ClaudeCodeTaskBackend._generate_controlled`、`reject_technical`、`grant_technical_retry` |
| pilot 帳本 | 讀取雜湊鏈與 append 都在作業系統鎖內進行 | `pilot/ledger.py` |

**新增 CLI 指令**：`claim-packet`、`packet-status [--events]`、`verify-run`、`takeover-run`、`packet-retry`、`quarantine-packet`。另外，`claim-run`／`release-run`／`run-owner` 在控制面 run 上改為操作租約。

**錯誤輸出**：`python -m smpf_mas` 遇到拒絕時輸出 `{"error": <代碼>, "detail": ...}`，退出碼為 3，不再印出 traceback。

**派送流程**（smpf-step／smpf-pilot skill、`tools/codex_dispatch.py`）：
1. 重讀 next-actions。
2. 執行 `claim_command`。
3. 認領成功才派送子代理。
4. advance。

任何拒絕都是 STOP，不得刪改 run 目錄內的檔案。

## 2. 驗收對照（`tests/test_control_plane.py`，皆走真實引擎、CLI 與作業系統行程）

| 驗收 | 測試 | 結果 |
|---|---|---|
| T03 | `test_t03_claimed_answer_is_consumed_once_with_read_only_snapshot_and_mirror` | PASS |
| T05（直接寫入後的處置） | `test_t05_unapproved_side_file_stops_the_run_and_is_kept`；`test_t05_collector_refuses_a_side_file_and_the_person_can_quarantine_it` | PASS |
| T05（verifier 故障注入） | `test_t08_isolated_copies…`（side 子案例） | PASS |
| T06 | `test_t06_a_second_orchestrator_session_is_refused_before_writing`；`test_t06_two_processes_started_together_exactly_one_owns_the_run`（兩個 OS 行程）；`test_t06_a_busy_run_is_refused_and_a_crashed_holder_frees_it_without_time_out_takeover` | PASS |
| T07 | `test_t07_duplicate_claim_unclaimed_output_and_redispatch_are_refused`；`test_t07_t08_overwrite_after_consumption_is_detected_and_stops_the_run` | PASS |
| T08 | `test_t08_isolated_copies_each_fault_is_found_and_the_intact_copy_passes`（快照、輸出、記憶、task.json、事件鏈、雜檔）；`test_t08_audit_mirror_disagreement_is_found` | PASS |
| T09 | `test_t09_takeover_by_the_person_and_old_generation_output_is_not_consumed` | PASS |
| D07 | `test_d07_two_automatic_technical_retries_then_the_person_decides` | PASS |
| C05 | `test_c05_formal_pilot_refuses_a_code_drift_override` | PASS |
| 副本、fork、舊 run | `test_raw_copy_is_read_only_and_a_moved_run_is_recorded`；`test_sandbox_fork_gets_its_own_control_id_and_mirror`；`test_legacy_run_without_control_plane_keeps_the_old_behaviour` | PASS |

**回歸**：`python -B -m unittest discover -s tests -t .` 共 1145 tests OK（skipped=5）；計算測試 11 OK。

**既有測試的調整**（行為依規格改變，不是放寬檢查）：
- 測試裡的 orchestrator 改用 `submit_output`，先認領再寫出。
- 無法解析的輸出改驗證技術重發；語意退回改用不符 Schema 的輸出驗證。
- runguard 測試改在舊 run 上驗證 `run_owner.json` 機制。

## 3. 已知限制（未在 B1 解決，未標 PASS）

1. **T01、T02、T04、T16 屬 B2（工具與作業系統層隔離）**：子代理的 Write 仍不受路徑限制。B1 只能在事後偵測、拒絕消耗，屬第二道防線，不能宣稱事前阻擋。
2. **〔已於 0.14.0 處理，commit `e4f2b52`：有控制面的 run，在仍有 pending 或 claimed packet 時拒絕 fork；舊 run 維持原狀〕** **沙盒副本中未回覆 packet 的 `output_path`**（0.7.0 起就存在）：`task.json` 與工作流程狀態仍指向 parent 的絕對路徑。在 parent 有未回覆 packet 時 fork，子代理可能寫進 parent。parent 會因為該輸出未經認領而拒絕消耗，不會靜默採用。
3. **〔已於 0.14.0 處理，commit `1632c5b`：存取稽核改寫入 `memory_access.sqlite`，以雜湊鏈串接，`verify-run` 會檢查；讀取不再改動 `memory.sqlite`〕** **Shared Memory 讀取時仍寫入 `access` 稽核表**，`memory.sqlite` 的檔案雜湊因此會變動。驗證改比對每筆 entry 的內容雜湊，不受影響；把稽核表與封存資料分開仍待後續處理。
4. **`tools/codex_dispatch.py` 仍以 `codex exec --sandbox workspace-write` 執行**（整個 repo 可寫），只有事後比對；屬開發工具，不得用於正式執行。
5. **〔已於 0.14.0 處理，commit `d5ac9d0`：`next-actions` 顯示 `technical_retries_exhausted` 這個 STOP 動作，附本人可用的指令，不再提供 advance；smpf-step skill 也會停下〕** **技術重試用盡時以例外停止**，run 狀態維持 `awaiting_agent`，`next-actions` 不會顯示專屬的動作類型，需看指令的錯誤輸出。
6. **〔已於 0.14.0 處理，commit `5111d09`：形狀錯誤記為 `format_errors`，第 1–3 階段的 QC 以 SCHEMA_INVALID 退回原代理，A 組的交接檢查則判定失敗〕** **畸形輸出 `{"needs": "not-a-list"}` 會讓 `normalize_needs_payload` 拋出 ValueError**（既有的健壯性問題），未在 B1 修正。
7. **外部鏡像預設在 `~/.smpf_mas/audit`**。B2 的 sandbox 設定必須允許引擎寫入這裡，同時拒絕子代理寫入。
8. **語意層行為（真實子代理）只做了單一 packet 的現場煙霧測試**：合成案例，`smpf-context-analyst` 依序經過認領、派送、消耗、快照、`verify-run ok`；重複認領被拒；沒有雜檔。證據在 `pilot_testing/R3_B1_LIVE_SMOKE_20261130/`。RG 系列與 T10–T15 不在 B1 範圍。
