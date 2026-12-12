# 版本索引：現行文件與歷史文件（R3 整合分支，引擎 0.20.0）

2026-11-30｜分支 `dev/r3-integration`｜B8 文件同步

本 repo 只有**一份現行手冊**，也只有**一個入口**。本表沒列為「現行」的文件都是歷史紀錄：可查閱，但不得當作現行指令，也不得讀入正式分析代理（v0.11 CLAUDE.md：「Do not load archived documents … into formal analysis agents」）。

## 1. 現行（依序閱讀）

| 順序 | 文件 | 角色 |
|---|---|---|
| 1 | `README.md` | **入口**：研究者手冊 v0.11（R3 同步版）的總覽與閱讀順序 |
| 2 | `DECISION_REGISTER.md` | 研究者決議 D01–D10、v0.5 範圍、R3 確認 |
| 3 | `02_SMPF_Method_Rules/00_兩組共同分析規則_R3.md` | R3 共同規則 R01–R10（A 與 B1 相同） |
| 4 | `02_SMPF_Method_Rules/R3_02_單一LLM操作規則.md`、`R3_03_多代理系統操作規則.md`、`R3_04_使用者共識評分候選錨點.md` | 兩組各自的操作規則；共識評分候選錨點 |
| 5 | `01`–`08` 各資料夾的 Markdown | 方法 SOP、固定運算、角色、閘門、Schema 與欄位映射、開發案例、實驗控制與評估 |
| 6 | `CLAUDE.md`（Claude Code）／`AGENTS.md`（Codex） | 開發工具指令 |
| 7 | `docs/DECISION_REGISTER_SUPPLEMENT.md` | 手冊之後的研究者決議與工程登錄（只增不改）。第 3 節是 R3 R01–R10 與舊 R01–R14 的對照 |
| 8 | `docs/R3_B1_CONTROL_PLANE.md` … `docs/R3_B8_DOC_SYNC.md` | R3 引擎整合的工作包紀錄：B1 控制面、B2 隔離、B3 條件與排序、B4 共識評分、B5 方法稽核、B6 修訂與生命週期、B7 匯出與交換、B8 文件同步 |
| 9 | `docs/R3_RESEARCHER_DECISIONS_PENDING_20261130.md` | 待研究者決定的項目（已回覆者見增補檔 RD-R3-SHEET-20261130；2026-12-01 的模擬代填見 RD-R3-SIMSHEET-20261201；C-5 已選 C-5b（RD-R3-C5-20261201）；C-6 已選 C-6b（RD-R3-C6-20261201）；C-7 已選 C-7a（RD-R3-C7-20261201）；模擬代填項目已全部由使用者確認（RD-R3-CONFIRM-20261201）或選定（RD-R3-Q-20261201）） |
| 10 | `docs/R3_INTEGRATION_ACCEPTANCE.md` | R3 整合交接報告：基準與最終 commit、R01–R10 與 D01–D10 狀態、驗收摘要、13 項前置檢核的工程證據、待研究者決定 |
| 11 | `docs/R3_C_ACCEPTANCE.md`、`docs/r3_acceptance/acceptance_matrix.json` | C 驗收：T01–T16、RG01–RG10 矩陣（PASS 27、PARTIAL 0；T14 的完整發布用研究者授權的 SIMULATED 強制覆核），驗收中修正的引擎缺陷（0.20.1–0.20.6、0.22.1、0.23.3、0.23.4），交研究者的觀察 C-1～C-7（C-7 已選 C-7a，RD-R3-C7-20261201，0.23.5）；2026-12-01 的 build8 補跑跨階段上游變更（T12、RG04），build9 實跑 C-1b、C-2b、C-5b 與 A 的第一階段（T10），build10 以 0.23.0 確認 C-5b 修正 |
| 12 | `docs/R3_SIMSHEET_IMPLEMENTATION.md` | 2026-12-01 模擬代填決定（C-2b、C-1b、Q1 (a)）在引擎 0.21.0、研究者決定 C-5b 在 0.22.0 的實作與 0.22.1 修正、C-6b 在 0.23.0 的實作；C-1b、C-2b 已由使用者確認，Q1 (a) 由使用者選定 |
| 13 | `docs/R3_NAMED_REVIEW_SHEET_20261201.md` | 給指定審查者的審查單：build5 的 6 項強制覆核（2026-12-01 已依研究者授權以 SIMULATED 值記錄，RD-R3-SIMREVIEW-20261201；真人覆核仍可補記）與 build9／build10 暫停中的 G2 決定；結果欄位留空，由審查者本人記錄 |
| 14 | `pilot_testing/R3_D10_FREEZE_DRAFT_20261201/README.md`、`docs/r3_acceptance/prereq_engineering_evidence.json` | D10 凍結草稿（引擎 0.24.0 `freeze-draft`）的開發套件預演：兩包可重現的 ZIP 雜湊、13 項清單與工程證據；研究者欄位留空，不是凍結也不是簽核 |
| 15 | `docs/R3_DEV_CASE_INVENTORY_20261201.md`、`configs/development_case_registry.v1.json` | D09／前置檢核第 12 項：開發案例盤點（17 筆，含睡眠案例）與指紋排除清單（不存原文）；`dev-case-overlap` 只讀比對，不判定資格（引擎 0.25.0） |
| 16 | `pilot_testing/R3_WEB_LIVE_EXCHANGE_20261201/README.md` | 網站驗收補測：引擎實跑的完整／阻擋 X05 與 build8 修訂回合交給網站（本機測試資料庫）；XT-07、XT-11、XT-25 由 PARTIAL／NOT_TESTED 改為 PASS |
| 17 | `pilot_testing/R3_WEB_LIVE_EXCHANGE_20261201/engine_run_B1/README.md` | 網站評分檔匯入實跑中的 B1 run：新套件 ISO-DEV-20261201T055407Z-1024，run 停在 Step 8 等待時匯入網站匯出的 X02（值來自登記產生器種子 5701），Step 8 計算完成；事前登記 6 項全 PASS。補充原則 1 繼續推進到 Step 10，G2 依原則暫停（DR04、DR06、DR10 重大假設未決），未能到達 |
| 18 | `docs/R3_SIMSHEET2_20261201.md`、`pilot_testing/R3_SIMSHEET2_REHEARSAL_20261201/README.md` | RD-R3-SIMSHEET2-20261201：勾選表第三部分與 M 的模擬代填（維持現況，外部事實不模擬，簽核與凍結只在預演）；正式前置預演 P1（0.25.0 漏洞，0.25.1 修正後 PASS）、P2（替身案例 OVERLAP_FOUND）、P3（模擬簽核不進凍結草稿）；P4 正式 R3 run 的模擬值入口稽核（0.25.1 有 2 個漏洞，0.25.2 修正後全部拒絕；G2 因 RG04 未能到達） |
| 19 | `docs/R3_PRE_FORMAL_ACCEPTANCE_20261201.md`、`docs/R3_NAMED_REVIEW_SHEET_G2_20261201.md` | 正式前驗收（基準 0.25.2，未改引擎）：E1–E12 待完成清單；build9／build10／網站實跑 G2 真人審查介面（腳本、審查單、本機介面，副本實測）；審查後補測計畫（未執行）；P4b G2 以後的正式入口全部拒絕，G3 被舊版參與者評分規則擋住（F-1 待研究者確認）；`tools/r3_run_records.py` 描述性執行紀錄；13 項缺的證據與決策 |

**第 1–5 列的狀態**：
- 第 1–5 列是 v0.11 手冊的檔案，要由研究者或開發者用 `tools/apply_v011_manual.py` 套用。
- 這些路徑受 `.claude/settings.json` 保護，Claude Code 不能寫入。
- 套用前，repo 內仍是 v0.10 的版本。
- `CLAUDE.md` 的合併提案在 `docs/r3_b8_proposed/CLAUDE.md`，說明見 `docs/R3_B8_CLAUDE_MD_PROPOSED.md`。

## 2. 歷史（不可作現行指令）

| 位置 | 內容 |
|---|---|
| `歷史封存_不可作現行指令/` | v0.11 手冊自帶的封存區：v0.9、v0.10 的 CHANGELOG，以及 v0.10 被修訂文件的原版 ZIP（含 Word 手冊）。套用手冊後才會出現 |
| `docs/HANDBOOK_v0.10.8_*`、`docs/HANDBOOK_v0.10.9-dev_*`、`docs/HANDBOOK_v0.10.10-dev_*` | 舊規則集的手冊；只描述 LEGACY run |
| `docs/CLAUDE_MD_SYNC_*.md` | 舊的 CLAUDE.md 同步提案（v0.10.8、v0.10.9-dev、v0.10.10-dev、排序政策）；已由 `docs/R3_B8_CLAUDE_MD_PROPOSED.md` 取代 |
| `docs/OPERATIONS_MANUAL_CSI_20261118.md`、`docs/OPERATIONS_MANUAL_QF_20261119.md`、`docs/RUNBOOK.md` | 舊操作手冊；R3 run 的操作以技能 `smpf-step`、`smpf-test-playbook`（R3 一節）與 B 系列文件為準 |
| `docs/` 其餘有日期的報告與提案（`*_2026111x.md`、`*_2026112x.md`、`SOC_*`、`QC_*`、`QF_*`、`CSI*`、`V01*`、`ROUND9_*`、`R3_CHANGES_20261124.md`、`NEXT_PILOT_PROTOCOL_R3_DRAFT.md` 等） | 各輪開發、稽核與提案的歷史紀錄 |
| `round6/`、`round6b/`、`pilot/`、`pilot_testing/`、`runs/`、`backups/` | 歷史 run、pilot 與備份；R3 下不續跑舊 pilot（A8），不刪除 |

## 3. 引擎如何對應版本

- R3 的 run（`rule_revision: "R3"`）讀現行手冊：角色規格、方法 SOP、`method_rules_v07.json`，以及第四階段 schema。
- 舊規則集（v0.10、v0.10.7、v0.10.8、v0.10.10 覆蓋層）的 run 讀 `smpf_mas/spec_pins/v0.10/` 的釘選副本（雜湊見 `PINS.json`），所以套用新手冊不會改變它們的行為。
- 公式 `03_QFD_SOC_Scoring/smpf_scoring.py`（`c2edfc6a…`）兩版相同，沒有釘選的必要。


## 2026-12-12 增補：獨立評分修訂（引擎 0.31.0）

| 文件 | 角色 |
|---|---|
| `docs/SHARED_RATING_EXCHANGE_CONTRACT_R3-ext-0.4-draft.md` | 引擎與評估網站共用的評分交換契約（草案，未凍結）；範例與 schema 在 `docs/r3_rating_contract_v04/` |
| `docs/FINAL_REVISION_HANDOVER_20261212.md` | 最終修訂與正式實驗前驗收的交接文件（完成項、修改檔、測試、提交、待辦） |
