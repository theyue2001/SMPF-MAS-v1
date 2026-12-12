# AGENTS.md — SMPF–MAS（Codex 入口；Claude Code 讀 CLAUDE.md）

本專案同時支援 Claude Code 與 Codex。**規範只有一份：`CLAUDE.md` 是專案指令的唯一來源。** 開始任何工作前先完整讀它，再依其指定順序讀 `README.md`、`DECISION_REGISTER.md`、`01_Project_Brief/02_四階段與13步驟對照.md`、`02_SMPF_Method_Rules/` 等。本檔只補 Codex 需要、而 Claude Code 由 `.claude/` 設定自動提供的部分。兩份檔案衝突時，以 `CLAUDE.md` 與 `DECISION_REGISTER.md` 為準。

## 不可違反（摘自 CLAUDE.md，完整版以該檔為準）
- 不改 QFD Min–Max、SOC (x−1)/6、Step12 乘法、Step13 加權加法公式；三種排序必須同時計算。
- R3（手冊 v0.11、實驗二 v0.5-R3）：Step 12 乘法式 M 為主要且最終排序，由研究者預登錄（D01）；Step 13 P 為補充（基準 0.5/0.5 與五組敏感度），QFD-only 為比較；執行中沒有人選擇方法。舊規則集的 run 才有設計團隊選法，而且仍**不替團隊選**。
- R3：條件只有 A 與 B1（B2 正式消融與實驗三已取消，舊資料只作歷史）；Step 5／10 只用目標使用者獨立評分的算術平均（2026-12-12 起），沒有 AI 評分建議；強制安全、隱私、無障礙覆核只能由具名真人登錄。
- 「未評估」不當 0；不用第一組錯誤 SOC 公式當黃金答案。
- 不添加無 Evidence ID 支持的需求、設計要求或心理判斷；不補造來源、訪談原話、重要度數值。
- 協調治理代理不改領域資料；各代理只寫自己的輸出檔。
- 不上傳可識別個人或未獲允許的訪談資料至外部 API。
- 不得用正式案例調整 Prompt（R3 正式案例為一個未用於開發的案例）。預設一律視為模擬／DEVELOPMENT，除非使用者明說用正式。

## 受保護路徑（Claude Code 以 `.claude/settings.json` 強制；Codex 沒有該機制，請自行遵守）
下列路徑一律不得修改，除非使用者明確要求：
`00_Data_Intake/` `01_Project_Brief/` `02_SMPF_Method_Rules/` `03_QFD_SOC_Scoring/` `04_Agent_Roles_and_Permissions/` `05_Workflow_and_Stage_Gates/` `06_Data_Schemas_and_Evidence/` `07_Pilot_Cases/` `08_Evaluation_Protocol/` `DECISION_REGISTER.md` `CLAUDE.md` `README.md` `CHANGELOG_v09.md` `CHANGELOG_v010.md` `PACKAGE_COMPLETENESS.json`；套用 v0.11 手冊後另加 `CHANGELOG_v011.md` `MANIFEST_R3_SHA256.json` `R3_封裝核對紀錄.md` 與 `歷史封存_不可作現行指令/`（歷史封存不得當作現行指令讀入分析代理）；`data/restricted/` 連讀取都不行。
權威清單是 `.claude/settings.json` 的 `permissions.deny`；`tools/codex_dispatch.py` 會讀同一份清單做事後檢查。

## 工程開發（改 `smpf_mas/`、`tests/`、`tools/`）
- 環境：Python 3.12；測試 `python -m pytest tests -q`（或 `python -m unittest`）。
- 改動後要跑相關測試；不要為了讓測試通過而改公式或黃金檔。
- 版本、Prompt、Schema、公式與 Gate 決議要可追溯；每次介入或失敗都記錄並在同一 Gate 重檢。

## 執行七代理語意階段（Codex 的做法）
引擎（`python -m smpf_mas`）是狀態、Gate、計算與紀錄的唯一權威；LLM 只回答任務封包。
- 角色提示詞**不另存副本**：以 `.claude/agents/<subagent>.md`（去掉最上面的 YAML 前置資料）為準。
- 自動派送：`python tools/codex_dispatch.py <run_dir>`（先用 `--dry-run` 看下一步）。它會迴圈執行 `next-actions` → 對 Codex 送出該角色提示詞與封包路徑 → `advance`，遇到人工決策就停止。
- 手動派送：`python -m smpf_mas next-actions <run_dir>`，對每個未回覆的 `dispatch_subagent`，依該角色提示詞讀 `task.json`，只寫 `output_path` 指定的 JSON，然後 `python -m smpf_mas advance <run_dir>`。
- 作為派送者／代理一律不得：寫或改 `task.json`、`memory.sqlite`、`execution_log.jsonl`、`runs/` 下其他檔案；替人類回答決策請求、接受議題、選最終方法、提供重要度或權重；派送引擎沒點名的角色；跳過 `advance`。
- 人工決策由研究者在本機 UI（`python -m smpf_mas ui`）或自己的終端機用 `decide` 下達。Claude Code 流程中的「研究者授權代送」（RD-CC-DECIDE-20261121）不適用於 Codex，除非研究者另行明示。

## 研究設計注意
- A/B 公平比較要求同一模型版本。**Codex 使用的模型與 Claude 不同，不能與既有 Claude 結果混為同一條件**；若要納入比較，須先在 `DECISION_REGISTER.md` 登記決議（需使用者核可，Codex 不得自行修改該檔）。
- 真實案例的 `external_ai_processing_approved` 是針對先前核准的服務；改送 OpenAI 屬不同外部服務，須研究團隊重新確認，否則只在合成案例（`07_Pilot_Cases/synthetic_*`）上使用 Codex。

詳見 `docs/CODEX_WORKFLOW.md`。
