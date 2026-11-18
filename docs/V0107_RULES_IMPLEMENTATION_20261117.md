# 手冊 v0.10.7 規則落實紀錄（引擎 0.6.0，RD-V0107-20261117）

來源：研究者 2026-11-17 提供《SMPF-MAS_八類完整內容手冊_v0.10.7_G1G2精簡與G4匯出.docx》，指示以第一輪試運行案例重跑完整流程。
v0.10 資料包未修改（動工前後逐位元組比對 72/72 一致）。研究者決議登錄於 `docs/DECISION_REGISTER_SUPPLEMENT.md`。

## 1. 啟用方式

- 逐 Run 選用：實驗設定加 `"handbook_rules": "v0.10.7"`。值在建立 Run 時寫入 `run.json`，執行中不變。
- 未設定的 Run（含所有舊 Run）維持 v0.10 行為；舊 Run 的提示詞雜湊、輸出 schema 不變（測試 `test_legacy_prompts_and_schemas_unchanged`）。
- 本次重跑設定：`configs/round2_v0107_TEST_G_INTERVIEW15.json`（v0.10.7＋第二輪 R1–R3：語意 QC 開、四項追溯檢核交人工、prompt v6）。
- A 條件（單一 LLM）尚未更新；v0.10.7 設定用於 A 條件會在建立前拒絕，避免 A/B 用不同的 Structured I/O。

## 2. 手冊條目與引擎對照

| 手冊條目 | 引擎落實 | 程式 |
|---|---|---|
| G1 四大項、G2 五大項只呈現是否放行 | Gate 報告 `summary.gate_items`：每大項 pass／open、未結議題數與代碼；放行判定規則不變 | `rules_v0107.gate_item`、`quality._finish` |
| G1-01 直接／推論／不足 | 代理逐 UR 填 `ur_details.support_type`；不足→交人工（可接受），推論→記錄 | `g1_findings` |
| G1-02 候選→正式 UR 追溯、不得因頻率／k／上限刪減 | 代理先列 `candidate_needs`（C01…）再整合；每個正式 UR 必須追溯到候選；整合須寫理由；整合遺失證據→交人工；「未納入」候選→交人工確認 | `g1_findings` |
| G1-04 UR≤20 | 超過→`UR_LIMIT_EXCEEDED`（不可豁免，引擎不刪）；研究者可對任一有效 UR 做 `explicitly_not_evaluate` 調整範圍，或退回 Stage 1 | `g1_findings`、`workflow.submit_decision` |
| G2-01 k 由需求結構化代理提出、合併後重評、試行全數人工 | 新任務 `assess_importance`（需求結構化代理，G1 後與 DR 轉譯同時派送）；v0.10.7 候選錨點 1–5（須試行校準）；人工逐筆接受或改分 | `domain.ImportanceAssessor` |
| G2-02 一 DR 一核心解方、DR≤25、規格來源 | `dr_details`：核心解方名稱（Excel B 欄／品質屋軸）、設計目的、觸發情境、系統行為、可觀察結果、驗收、主次 UR（＝r>0 集合）、規格項目（使用者原文／設計推導／設計團隊決策／外部規範，代理只能標候選）；DR>25→`DR_LIMIT_EXCEEDED` | `g2_findings` |
| G2-03 覆蓋 full／partial／unaddressed／uncertain、關係理由 | 每個 UR 一筆 `coverage`；非 full→交人工決定缺口處置（UR 仍留在矩陣）；每個 r>0 一筆 `relation_notes`（理由＋證據，證據須在該 UR 或 DR 鏈上） | `g2_findings` |
| G2-04 負向分流、屋頂全配對初篩 | 主矩陣不得 `direction: negative`（退回代理）；負面副作用列 `negative_impacts` 交人工；n(n−1)/2 組逐組初篩紀錄（引擎加蓋規則版本與時間），旗標組必須深審，高風險交人工 | `g2_findings`、`stamp_roof_screening` |
| G2-05 人工裁決後 100% 重檢 | 沿用同 Gate 重檢；定向修訂只能改到裁決涵蓋的 v0.10.7 紀錄（`ADJUDICATION_FIDELITY_V0107`） | `quality._v0107_g2_fidelity` |
| G4 乘法 M 為主要排序、P 為敏感度分析 | G4 決策須核准 `multiplicative_step12`；送出加權加法會被拒絕並說明 | `workflow._validate_inputs`、`quality.check_g4` |
| G4 後匯出檢查（非第五道 Gate） | Excel「設計要求DR」A=DR ID、B=核心解方名稱、C=詳細說明；PDF HOWs 軸直排「DR ID＋核心名稱」，另附頁 E 名稱對照；匯出後讀回兩檔核對格式、ID、名次；結果存於 Run 目錄 `export_checks/`（不放進 exports，正式交付仍只有兩份） | `exports/check.py` |

## 3. 未變更

QFD h_j、Min–Max、SOC (x−1)/6、Step 12／13 公式、計算模組（SHA-256 釘選）、四階段 13 步、G1–G4、七代理、三種排序全保留、G3 規則。

## 4. 仍為候選、需試行校準（手冊亦如此標示）

k 錨點、r 錨點、屋頂初篩規則與高風險條件、Excel B 欄長度提醒（30 字，排版用，非研究門檻）。

## 4b. 引擎 0.6.1：G1 局部修訂與批次人工審查（方案 C，RD-G1C-20261118）

| 項目 | 落實 | 程式 |
|---|---|---|
| 只修訂受影響的 UR | 沿用 G1 targeted adjudication；新增 `merge`（`merge_into`，雙方證據保留、候選改指目標、不記為排除） | `adjudication.validate`、`check_fidelity` |
| 排除的類型 | `exclude` 可帶 `exclusion_kind`：scope／project_constraint／context_evidence；UR、證據、候選紀錄都保留 | `adjudication.py`、`exports/model.py` |
| 候選→正式 UR 對照 | 人工可逐筆更新候選（formal_need_ids、disposition、證據）；品質檢核逐欄比對 | `adjudication.check_candidates`、`quality.check_g1` |
| 人工新增的衝突 | `revise` 內 `add_conflicts`（含裁決），代理照列，G1 重檢依裁決結案 | `adjudication.py`、`quality.py` |
| UR≤20 | `UR_LIMIT_EXCEEDED` 不可 accept；由逐項裁決回應，修訂後 G1 重檢依實際數量判定，仍超限就維持阻擋 | `adjudication.uncovered`、`projection` |
| 修訂前預檢 | `python -m smpf_mas adjudication-check <run_dir> --payload <草稿>`：驗證、預估 UR 數、逐項預覽、v0.10.7 規則預檢；不寫入、不呼叫模型 | `workflow.precheck_adjudication`、`cli.py` |
| 修正 | v0.10.7 Run 的 `revise_needs` 封包原本沒帶候選對照與 ur_details，代理無法照抄 | `domain.NeedStructurer.run_targeted` |

只作用於 `handbook_rules: "v0.10.7"` 的 Run；舊 Run 的裁決動作與提示詞不變。測試：`tests/test_g1_partial_revision.py`（20 項）。

## 4c. 引擎 0.6.2：UR 上限校準的試行沙盒（P1，RD-ULC-P1-20261118）

正式 Run 的 UR≤20／DR≤25 與 Gate 判定不變。以下只用於**獨立的試行沙盒**，詳見 `docs/UR_LIMIT_CALIBRATION_PROTOCOL_DRAFT_20261118.md`。

| 項目 | 落實 | 程式 |
|---|---|---|
| 試行沙盒 | `python -m smpf_mas pilot-fork <run_dir> --purpose … --decision-id … --approved-by …`：複製成 `runs/<case>/PILOT_SANDBOX/<父 Run>-SBX01/`；`sandbox.json` 記父 Run、核心檔 SHA-256、決議編號；log 加 `sandbox_forked`；父 Run 只讀 | `sandbox.py` |
| 超限審查 | 沙盒中 `provide_input {"limit_review": …}`：逐 UR 的 E／S／C／Q、近鄰配對理由、下游影響預估；研究者角色與決議編號必填；正式 Run 拒收 | `limit_review.py`、`workflow._validate_limit_review` |
| 沙盒的 G1 | 有效審查 → `UR_LIMIT_PILOT_EXCEPTION`（info，非 G1 核准）；通過紀錄標 `pilot_sandbox` | `agents/quality.py`、`workflow.promote` |
| 沙盒匯出 | 一律 DRAFT；每頁橫幅與浮水印；匯出檢查多 3 項 | `exports/*` |
| 敏感度 | `python -m smpf_mas ur-sensitivity <run_dir> [--scenario NAME=UR01,UR02] --out <檔>`：唯讀、呼叫釘選計算模組 | `ur_sensitivity.py` |

測試：`tests/test_limit_review.py`、`tests/test_pilot_sandbox.py`、`tests/test_ur_sensitivity.py`。

## 4d. 引擎 0.7.0：G1 UR 數量分級規則（開發試行候選，RD-ULC-TIER-20261118）

SOP：`docs/G1_UR_LIMIT_TIER_RULE_TRIAL_20261118.md`。

| 項目 | 落實 | 程式 |
|---|---|---|
| 規則版本 | `strict_20`（UR>20 阻擋）與 `UR-LIMIT-TIER-TRIAL-0.1`（≤20 一般／21–25 人工審查／≥26 阻擋）；預設非正式評估 Run 用分級，正式評估固定 `strict_20` | `limit_policy.py`、`workflow.validate_config`、experiment_config schema |
| Gate 檢核 | 21–25 → `UR_LIMIT_REVIEW_REQUIRED`（不可豁免、requires_input `limit_review`）；有效審查 → `UR_LIMIT_TRIAL_REVIEWED`（info）；≥26 → `UR_LIMIT_EXCEEDED`；報告摘要記規則版本 | `agents/quality.py` |
| 審查標準 | E／S／C／**R（新）**／Q、配對理由、下游預估；層級上限（≤25）；紀錄 schema | `limit_review.py`、`limit_review.schema.json`、`workflow._validate_limit_review` |
| 紀錄 | 執行紀錄事件 `limit_review_recorded`、G1 核准紀錄 `ur_limit_review`、Excel／PDF 標示 | `workflow.py`、`exports/*` |
| 權限 | `UR_LIMIT_REVIEW_REQUIRED` L3；`UR_LIMIT_TRIAL_REVIEWED` 不分級 | `configs/decision_authority.v1.json` |

測試：`tests/test_ur_limit_tier.py`（10）；`tests/test_limit_review.py` 補 R 面向。

## 5. 測試

`tests/test_rules_v0107.py`（21 項：G1／G2 規則單元測試、代碼與權限分級、封包、子代理封包模擬的完整流程含匯出檢查、UR 超限交研究者、A 條件拒絕）。
