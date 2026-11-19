# CSI-0.1 情境 A／B 比較（TEST_G_INTERVIEW15）

日期：2026-11-18｜引擎 0.8.0｜規則 `v0.10.7+CSI-0.1-20261118`
地位：開發試行；虛構訪談演練（TEST ONLY），**不是實證驗證**。既有 Run G（`RUN-20261117T075203-0e964b`）未覆寫、未修改。

## 1. 情境定義

| | 情境 A：只有表單 | 情境 B：表單＋合法附件 |
|---|---|---|
| 資料包 | `data/intake/_scenarios/A_FORM_ONLY/TEST_G_INTERVIEW15/TEST_G_INTERVIEW15.bundle.json` | `data/intake/TEST_G_INTERVIEW15/TEST_G_INTERVIEW15.bundle.json`（研究者 2026-11-13 已確認） |
| 產生方式 | `tools/derive_form_only_scenario.py` 從 B 的已確認匯入**只移除**附件衍生內容；表單模組原樣保留；沒有新增任何內容 | 既有匯入，未改動（sha256 前後一致） |
| 原因 | 磁碟上找不到原始表單 CSV 與附件檔，無法重跑 `intake run`；以移除法保證 A ⊂ B 且不捏造 | — |
| 設定檔 | `configs/csi_scenarioA_TEST_G_INTERVIEW15.json` | `configs/csi_scenarioB_TEST_G_INTERVIEW15.json` |
| 研究者確認 | **尚未確認**（`NO_CONFIRMATION_RECORD`）→ 不能開 Run | 已確認 |

兩份設定檔除 `config_id`、`description` 外逐鍵相同（已比對）：v0.10.7、CSI-0.1、語意 QC 開、`all_candidates`、`max_domain_retries` 2、`classification_replicates` 1、四項追溯檢核 escalate、UR 分級試行規則（個案決議 RD-ULC-TIER-20261118，只綁 TEST_G_INTERVIEW15）、`sensitivity_alphas` [0, 0.25, 0.5, 0.75, 1]。計算模組相同（釘選雜湊不變）。

## 2. 匯入層比較

| 項目 | A | B |
|---|---|---|
| 受訪者原始證據 | 0 | 390 |
| 證據涵蓋受訪者 | 0（表單回報 15） | 15 |
| 來源（附件） | 0（表單有 15 個上傳欄位，A 刻意不帶） | 15 |
| 表單需求線索（`pain_points_need_clues`） | 0 | 0 |
| 情境／行為模組 | 1（CTX01，無證據編號） | 1（CTX01，無證據編號） |
| 重要度紀錄 | 0 | 0 |
| 背景與範圍（主題、設計標的、目的、研究問題、主要任務） | 有 | 有（相同） |
| 授權（去識別、研究使用、外部 AI 處理） | 是／是／是 | 是／是／是 |
| 匯入驗證 | pass_with_warnings（0 阻擋、4 警告） | 已確認 |
| 引擎 input_hash | `c5e4aa543528ca15` | `84db8d0d9bea79d0` |

A 的 4 項警告：`FORM_ONLY_NO_ATTACHMENTS`、`NO_EVIDENCE_INCLUDED`、`PARTICIPANT_COUNT_MISMATCH`（15 vs 0）、`SCENARIO_DERIVED_INTAKE`。

**關鍵觀察**：本案例的表單沒有填「需求線索」欄。CSI 會把表單需求線索轉成可引用證據 `E-FORM-*`，但 A 沒有線索可轉，所以 A 的證據庫是空的。依 P0-3 與 CLAUDE.md「不得添加無 Evidence ID 支持的需求」，A 的 Stage 1 只能產出情境摘要與不確定性，不能產出有證據支持的 UR；預期 G1 會以證據不足退回或交人工。這是表單內容本身的限制，不是系統錯誤，也不能用補造內容解決。

## 3. Run 層比較（截至 2026-11-18，各自第一個人工決定前）

| 項目 | A | B |
|---|---|---|
| Run | 未建立（等研究者確認匯入） | `runs/TEST_G_INTERVIEW15/B1/RUN-20261118T092830-e0a59d` |
| 規則／提示詞 | — | `v0.10.7+CSI-0.1-20261118`；`…@v3+csi01+…` |
| 情境分析 | — | 1 則情境摘要（CTX01，S01–S15）、8 風險、8 不確定、1 矛盾（S02-0012 與 S02-0023 說法相反）；status `needs_review` |
| 需求結構化 | — | 49 候選 → 28 正式 UR（17 組合併、3 組拆分、1 筆 not_carried：C45）；19 筆 `needs_review`；需求衝突 3 項；重要度全為 null |
| 支持類型 | — | 27 筆 direct、1 筆 inferred（UR26）；全部證據為受訪者原始證據，沒有 `E-FORM-*` |
| 語意 QC | — | 11 項：複合需求 3（UR11、15、19）、推論當受訪者原話 3（UR14、22、23）、其他 2（UR10、16）、解方當需求 1（UR21）、證據不支持 1（UR24）、重複語意 1（UR28 與 UR07） |
| CSI 引文檢核 | — | 0 項（沒有捏造或錯置引文） |
| G1 結果 | — | 第 1 次檢核：未解決 37、資訊 30、核准例外 0、不可豁免且仍開放 0 |
| G1 大項 | — | G1-01 開放 6、G1-02 開放 5、G1-03 通過、G1-04 開放 26 |
| UR 數量 | — | 28 筆；試行分級規則判為 `blocked`（≥26），`UR_LIMIT_EXCEEDED` 不可 accept |
| 目前狀態 | — | `awaiting_human`，請求 `REQ-G1-20261118T101254-dc0d0f`；允許 accept／explicitly_not_evaluate／pause／request_revision |

### 3.1 可以比較與不能比較的部分

- 目前只有 B 有 Run 資料；A 停在匯入確認，因此**還沒有 Run 層的 A/B 差異可以報告**。
- 可預期但尚未驗證：A 沒有任何證據，Stage 1 不可能產出 direct 或 inferred 的 UR。這會在 A 的 G1 以證據不足呈現，屬於表單內容限制。
- 兩個情境的 QFD、SOC 與排序差異要等雙方都過 G2–G4 才能比較；系統不提供推測值。

### 3.2 B 在 G1 需要研究者處理的事

1. **UR 數量 28 筆**：至少要讓有效 UR 降到 25 以下才能離開 `blocked`；建議區間 15–20。方式三選一：
   - 以研究範圍為由 `explicitly_not_evaluate` 部分 UR；
   - `request_revision` 附整合指示，退回 Stage 1；
   - 拆分案例。
2. **語意 QC 的 11 項**：逐項 accept 或退回修正。修正會重新觸發語意 QC。依先前 Run G 的經驗（G1 曾循環 11 次）：先批次決定完整審查，每筆 UR 最多修一次。
3. **資料品質**：5 組完全相同的證據（S07、S08、S09、S11、S14 的 0008／0016／0024／0025），以及 S02 的矛盾說法，需要研究者判斷採用方式。
4. **C45 not_carried**：語意 QC 找不到 E-SRC-INT-S09-0008，因為它不在 QC 的輸入；需要研究者確認。

## 4. 下一步

| 步驟 | 執行者 | 指令 |
|---|---|---|
| A 匯入確認 | 研究者 | `python -m smpf_mas intake confirm --case TEST_G_INTERVIEW15 --workspace data/intake/_scenarios/A_FORM_ONLY --reviewer-id <代號> --reviewer-role <角色> --acknowledge-warnings` |
| 建立 A Run | Claude（確認後） | `python -m smpf_mas run --case data/intake/_scenarios/A_FORM_ONLY/TEST_G_INTERVIEW15/TEST_G_INTERVIEW15.bundle.json --condition B1 --backend claude_code --config configs/csi_scenarioA_TEST_G_INTERVIEW15.json` |
| B 的 G1 決定 | 研究者 | 本機 UI（`python -m smpf_mas ui`）或 `python -m smpf_mas decide …` |
