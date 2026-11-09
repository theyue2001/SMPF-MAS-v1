# 平行工作流與檔案所有權（2026-11-09，引擎 0.3.7 → 0.4.0）

非 git 專案，無法用 worktree；四個 Claude Code 子代理在同一工作樹平行開發，以「獨占寫入」避免衝突。
主對話負責整合（CLI 掛載、文件、OPEN_DECISIONS、全套測試）。G2 維持暫停，等待研究者下一則訊息。

## 共同規則
- 規格資料夾 00–08、`.claude/`、`data/`、既有測試檔：所有人唯讀。
- 不改公式、閘門規則、七代理權限；不補造證據、分數或人工決策；不執行 `decide`；不派送 smpf-* 子代理（無 LLM 重跑）。
- 只用合成資料；不讀取、不建立真實參與者資料。
- 引擎內不得出現網路模組、`anthropic`、API key（測試強制）。
- 新 Schema 只用 `smpf_mas/schema.py` 的 SUPPORTED_KEYWORDS。
- 需要改非自己擁有的檔案時：不改，於回報中寫明確切修改，由整合者處理。
- 完成前跑自己的測試與全套 `python -m unittest discover -s tests -t .`。

## 所有權
| 工作流 | 代理 | 獨占寫入 |
|---|---|---|
| A｜G2 人工審查（k_i、UR×DR 關係逐項裁決） | ws-a-g2 | `smpf_mas/workflow.py`、`adjudication.py`、`g2_adjudication.py`（新）、`agents/**`、`prompts/**`、`views.py`、`runs.py`、`cli.py`、`__init__.py`、`ui/**`、`schemas/human_*.schema.json`、`tests/test_g2_*.py`、`docs/G2_ADJUDICATION.md`；兩個 live run 的 `reports/`（只寫報告，不改狀態） |
| B｜G3/G4 計算與匯出測試 | ws-b-g34 | `smpf_mas/sensitivity.py`（新）、`tests/fixtures/g34/**`、`tests/test_g34_*.py`、`tests/test_sensitivity.py`、`docs/G3G4_EXPORT_TESTS.md` |
| C1｜Phase 4 匯入（表單、附件、同意、去識別、追溯） | ws-c1-intake | `smpf_mas/intake/**`、`smpf_mas/schemas/intake_*.schema.json`、`configs/intake/**`、`tests/fixtures/intake/**`、`tests/test_intake_*.py`、`docs/PHASE4_INTAKE.md` |
| C2｜Phase 4 評估（A/B、消融、客觀指標、盲評匯出） | ws-c2-eval | `smpf_mas/evaluation/**`、`smpf_mas/schemas/eval_*.schema.json`、`tests/fixtures/evaluation/**`、`tests/test_evaluation_*.py`、`docs/PHASE4_EVALUATION.md` |
| 整合 | 主對話 | `docs/RUNBOOK.md`、`docs/OPEN_DECISIONS.md`、`docs/ENGINEERING_AUDIT.md`、本檔；A 完成後的 `cli.py` 掛載（B/C1/C2 各提供 `register(subparsers)`） |

## 變更（2026-11-09 16:14）
研究者在另一個 session（smpf-mas-86）指示：「Do not modify research methodology or implement E-1 without separate authorization.」
E-1 就是工作流 A 的 A2（G2 局部修訂機制），因此 A2 停止，所有核心檔案凍結（16:14 時未被修改）。A 只保留 A1：在新檔 `smpf_mas/g2_adjudication.py` 寫唯讀報告產生器，不掛 CLI、不讀 live run。
同一指示授權 smpf-mas-86 走既有 0.3.7 路徑登錄：用 provide_input 填 k_i，用 accept 放行指定 issue。C-1、C-2、C-3、D-7 仍未決。

## 結果（2026-11-09）
- A（唯讀報告）、B、C1、C2 完成；E-1 由 smpf-mas-86 依研究者受限授權實作（引擎 0.4.0）。
- 整合後全套測試 257/257、原計算模組 11/11、`validate-spec` 通過。

## 唯讀依賴
- B、C2 透過 `MASRun`／`run_single_llm`／`exports.collect` 使用引擎；A 必須維持非裁決路徑行為不變。
- `exports/**`：本輪無人修改；B 發現的匯出缺陷由整合者處理。

## 整合順序
1. 四個代理各自完成並回報。
2. 主對話把 B/C1/C2 的 `register()` 掛進 `cli.py`，更新 RUNBOOK、OPEN_DECISIONS。
3. 全套測試＋`validate-spec`。
4. 回報 G2 待決項目，停止。
