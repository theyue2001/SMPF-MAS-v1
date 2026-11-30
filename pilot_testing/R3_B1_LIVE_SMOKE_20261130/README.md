# R3 B1 現場煙霧測試（真實 Claude Code 子代理，合成案例）

2026-11-30｜DEVELOPMENT｜引擎 0.13.0（分支 `dev/r3-integration`；提交 `3822d52` 前的工作樹與該提交內容相同）

**目的**：用真實的 Claude Code 子代理走一次新的派送協定，確認認領、派送、收集、快照、驗證都能正常運作。這是單一 packet 的煙霧測試，不據此宣稱 B1 已全面可靠。

- **案例**：`07_Pilot_Cases/synthetic_01`（SYN_A_SLEEP，合成資料），條件 B1。
- **原始位置**：session scratchpad 中的 `live_smoke/`，含 runs 與外部鏡像（`SMPF_AUDIT_ROOT`）。這裡是在 `.run.lock` 以外逐檔複製的副本，`SHA256SUMS.txt` 為複製後的雜湊。
- **注意**：這是整包複製的副本，依 C04 為唯讀，無法續跑，只供檢視與 `verify-run`。

| 步驟 | 指令 | 實際結果 |
|---|---|---|
| 建 run | `python -m smpf_mas run --case 07_Pilot_Cases/synthetic_01 --condition B1 --backend claude_code --runs-dir …` | exit 0；`awaiting_agent`；packet `context_analyst__context_analysis__a1__40b14b06`；租約由建立的工作階段持有（generation 1） |
| 認領 | `python -m smpf_mas claim-packet <run> <task_id>` | exit 0，`claimed`，generation 1 |
| 重複認領 | 同上，再執行一次 | exit 3，`PACKET_REFUSED`（a packet is dispatched once） |
| 派送 | Agent 工具，subagent_type `smpf-context-analyst`，prompt：`Task packet: <packet_path>. Read it and write your JSON output to the output_path it names. Do nothing else.` | 子代理回報 tool_uses 2、subagent_tokens 18745、duration_ms 43133（依 harness 顯示原樣轉錄）。packet 目錄內只有 task.json、output.json，沒有雜檔 |
| 收集 | `python -m smpf_mas advance <run>` | exit 0；packet 狀態變為 `consumed`；`consumed/<task_id>/` 的兩個檔案與原 output.json 皆為唯讀（`-r--r--r--`）；下一個 packet（structure_needs）為 `pending` |
| 驗證 | `python -m smpf_mas verify-run <run>` | `ok`，problems 與 warnings 皆為空 |

子代理把 `status` 設為 `needs_review`，理由是合成證據沒有參與者原話、參與者編號與情境資料。這屬語意內容，不在本測試評估範圍內。
