# 執行備份（不進 Git）

本資料夾已列入專案根目錄 `.gitignore`（`/backups/`），只存在本機。內容包括案例資料、人工決策、執行紀錄與稽核日誌。

## 內容
`runs/` 底下每個來源資料夾對應一份備份，檔名為 `<來源>__<標籤>__<UTC 時間>.zip`，並附同名 `.zip.manifest.json`，內容如下：
- 每個檔案的 SHA-256、zip 本身的 SHA-256；
- 每個 run 的唯讀摘要：phase／status／gate 次數／開啟中的請求、memory 列數與 entries 摘要雜湊、執行日誌雜湊鏈是否完整；
- 快照一致性：引擎打包完會重新計算來源雜湊，有任何變動就重試，因此 `memory.sqlite`、`execution_log.jsonl` 與來源逐位元相同。

zip 與 manifest 會設為唯讀。要刪除時，必須先手動取消唯讀。

## 指令
```powershell
python tools/backup_runs.py verify  backups/runs/<檔名>.zip                 # 還原到暫存資料夾驗證後刪除
python tools/backup_runs.py restore backups/runs/<檔名>.zip --to <資料夾>    # 唯讀檢視用
python tools/backup_runs.py restore backups/runs/<檔名>.zip --to-original   # 要繼續執行時用（還原到原本的絕對路徑）
```
`run.json` 記錄的是任務封包資料夾的絕對路徑，所以 run 必須還原到原本的路徑才能繼續推進；還原到其他位置只供驗證與閱讀。`restore` 不會覆蓋任何既有內容。
