# G3 `explicitly_not_evaluate` 排除邏輯修復（引擎 0.5.1）

決議編號：`RD-G3EXCL-20261113`（研究者 2026-11-13 指示：主要排序方法維持 `multiplicative_step12`；授權只修 G3 排除與有效集合判定）。
增補文件；v0.10 資料包未改動。未執行 Git commit（依指示等研究者檢查）。

## 1. 原因

`quality.py:849`（修復前）：

```python
for rid in sorted(excluded):          # excluded = workflow/exclusions 的 G3 清單
    issues.append(make_issue(g, "SOC_EXCLUDED_REQUIRES_G2_REVISION", "escalate", rid, ...))
```

這一行是 OD-4 的設計：M/P 需要每個有效 DR 都有 S，且移除 DR 會改變 Min–Max 有效集合，所以 G3 不放行，要求回 G2 排除。問題在於周邊邏輯沒有把「G3 排除」真正落實：

| # | 缺陷 | 後果 |
|---|---|---|
| 1 | G3 排除只寫入 `workflow/exclusions["G3"]`；`run_stage2_calc` 只讀 `["G2"]`，`run_stage3_calc` 只讀 G2 核准集合 | 被排除 DR 仍在有效集合、仍算 SOC，Q 沒有重新正規化 |
| 2 | 849 行對 G3 清單內**每個** DR 無條件發問題，不看該 DR 是否還在有效集合 | 即使之後回 G2 修訂、DR 已離開有效集合，問題仍永久殘留，Run 無法恢復 |
| 3 | 迴圈對被排除 DR 照常做 SOC 檢核 | 排除後 `SOC_ABSTAIN`、`SOC_RATING_MISSING` 仍對該 DR 觸發 |
| 4 | 回 G2 的唯一路徑是完整 `request_revision`，會重跑 SOC 代理 | 29 筆人工 SOC 評分隨舊 SOC 版本作廢（R51/R52 文件所述） |

實例：`RUN-20261113T025550-4707f6` 在 G3 排除 DR23 後停在 `SOC_EXCLUDED_REQUIRES_G2_REVISION:DR23` ＋ `SOC_ABSTAIN:DR23`，無法前進（該 Run 原樣保留）。

## 2. 修復內容（範圍：G3 排除與有效集合判定）

| 檔案 | 改動 |
|---|---|
| `smpf_mas/workflow.py` | G3 的 `explicitly_not_evaluate`：①主體須為 G2 有效集合內的 DR，否則拒絕；②同時記入 `exclusions["G2"]`（G3 清單保留作紀錄）；③作廢 G2 核准，同一 Gate 重檢 G2（QFD 重算，Min–Max 只算剩餘 DR）；④**不重跑任何代理**；⑤G2 重新通過後直接回 G3（沿用同一份 SOC 輸出，人工 SOC 評分不作廢）；若 DR 文字或 SOC 輸出期間變動，退回原本路徑。新增 `_start_g3_exclusion_return`；Log 事件 `g3_exclusion_returned_to_g2`、`g3_exclusion_resume_g3` |
| `smpf_mas/agents/quality.py` | 849 行改為 `excluded & active`：只有 DR 仍在 G2 有效集合時才發 `SOC_EXCLUDED_REQUIRES_G2_REVISION`（防護，不再永久殘留）；被排除 DR 不再做 SOC 檢核；已離開有效集合者走既有 `SOC_FOR_EXCLUDED_DR_IGNORED`（info） |
| `smpf_mas/decision_package.py` | 說明文字更新 |
| `smpf_mas/exports/{model,pdf,xlsx}.py` | 兩項權重皆為開發測試參數時，PDF 與 XLSX 標示「開發測試結果｜模擬資料，非正式研究證據」 |
| `smpf_mas/__init__.py` | 0.5.0 → 0.5.1 |
| 文件 | `DECISION_REGISTER_SUPPLEMENT.md`（RD-G3EXCL-20261113）、`OPEN_DECISIONS.md`（OD-4 註記）、本檔 |

**未改**：`scoring.py` 與其雜湊、QFD Min–Max、SOC (x−1)/6、Step12 乘法、Step13 加權加法、權重、三種排序、最終方法決策權、G1–G4 門檻、七代理權限。

## 3. 測試

| 項目 | 結果 |
|---|---|
| 修復前基準（`discover -s tests`） | 544 項；3 個測試模組因未帶 `-t .` 匯入失敗（既有的指令用法問題，非程式錯誤） |
| 修復後完整回歸（`discover -s tests -t .`） | **561 項，全部通過**（1 項既有 skip） |
| 修改的既有測試 | `tests/test_gates.py::test_soc_abstain_never_filled`：原斷言「G3 排除後 `SOC_EXCLUDED_REQUIRES_G2_REVISION`」改為新行為（DR02 離開有效集合、Run 完成、不入排序） |
| 新增 `tests/test_g3_exclusion.py`（5 項） | ①G3 排除後 h/Q/M/P/三種排序等於手算值（引用既有手算 literal，非引擎產生）；②**G3 路徑與 G2 路徑結果逐項相同**；③SOC 與 QFD 代理不重跑、Log 雜湊鏈驗證通過、舊核准保留為 superseded；④其他 DR 的 SOC 不變；⑤舊版遺留狀態的防護仍擋住且不再報 `SOC_ABSTAIN` |
| G1～G4 端到端（合成） | 含於上列：完整 B1 流程 G1→G4，三種排序皆算，最終排序不含被排除 DR；既有 G2 排除、UR 退回 G1、單一 LLM 對 MAS 等回歸皆通過 |
| 匯出 | `tests/test_dev_weights.py` 新增 1 項：PDF／XLSX 帶開發測試標示 |

## 4. 修復前後排序

**沒有 G3 排除的 Run：不變。** 以固定計算函式重算 `RUN-20261113T054951-36305f`（22 DR），與該 Run 已記錄的 Q、M、P、三種排序、最終順序逐項相同。

**假設在該 Run 的 G3 排除 DR23（修復前這個動作會使 Run 卡死；唯讀重算，未寫入任何 Run）**：

| | 有效 DR | 乘法式排序 |
|---|---|---|
| 原 Run | 22 | DR03, DR08, DR07, DR19, DR01, DR05, DR12, DR16, DR04, DR11, DR09, DR02, DR20, DR17, DR13, DR15, DR06, DR10, DR22, **DR23**, DR18, DR21 |
| 排除 DR23 | 21 | 同上，去掉 DR23 |

- DR23 的 h=57，不是最小值（18）也不是最大值（160），所以其餘 DR 的 Q、M、P 數值不變。
- 排序變化：DR18 由第 21 名升為第 20 名、DR21 由第 22 名升為第 21 名；其餘名次不變。
- 若被排除的 DR 是 h 的最大或最小，其餘 DR 的 Q 會改變（見測試①，排除 DR01 後新最大值 44、範圍 31）。
- 計算腳本：`C:\Users\YueLiao\AppData\Local\Temp\claude\9905ed52388a956f\ba3fd581-d15f-427c-81c6-9e5f05761806\scratchpad\whatif.py`（唯讀）。

## 5. 新的測試 Run（待研究者送出一項決定）

- 原 Run 全部保留不動：`4707f6`（G3 卡死）、`36305f`（完成）、`fa0f00`。
- 新增沙箱副本：`C:\Users\YueLiao\Downloads\mountain\SP\SMPF MAS\runs\TEST_G_INTERVIEW15\B1\RUN-20261113T025550-4707f6__FIX051_COPY`（由 4707f6 複製，使用引擎 0.5.1 開啟，停在原 G3 請求 `REQ-G3-20261113T054503-976479`）。
- 決定須由研究者在自己的終端機送出（Claude Code 內不代為 `decide`）：

```
python -m smpf_mas decide runs\TEST_G_INTERVIEW15\B1\RUN-20261113T025550-4707f6__FIX051_COPY --request REQ-G3-20261113T054503-976479 --decision explicitly_not_evaluate --subjects DR23 --reviewer-id <代號> --reviewer-role researcher --rationale "SOC 三構面證據不足，代理已棄權；研究者決定 G3 排除 DR23，不補值（開發測試）"
```

  之後 `python -m smpf_mas advance <run_dir>`：預期 G2 重檢 → 回 G3 → 後續請求依前次相同的決定（SOC 權重、G4 方法 `runs\TEST_G_INTERVIEW15\method_decision_B1_R2.json`）完成。此 Run 與 `36305f` 的 UR／DR 排除設定不同（UR34、DR11、DR24 在 G1／G2 已排除），結果不可與 `36305f` 逐項比，只用來驗證修復路徑。

## 6. `needs_review` 與人工接受紀錄（只盤點，未改動任何紀錄）

**數量與您提到的不同，請核對**：

| 項目 | `36305f`（已完成 Run） | `4707f6`（較早、卡在 G3 的 Run） |
|---|---|---|
| 重要度候選 `needs_review` | **15**（另 17 筆為 `proposed`，共 32） | 9（另 24 筆 `proposed`，共 33） |
| G1 需求 `NEED_NEEDS_REVIEW`（已 waive） | 17 | — |
| SOC `needs_review` | **1**（DR21，G3 要求 SOC 代理重評後） | 5（DR07、DR09、DR12、DR14、DR21）＋ 1 筆 abstain（DR23） |

「17」可能指 `36305f` 的 17 筆 `proposed` 重要度、或 17 筆 G1 `NEED_NEEDS_REVIEW`；「5」是 `4707f6` 的 SOC 數字。以下以實際 Run 為準。

`36305f` 的人工接受紀錄與證據限制：

- 重要度：32 筆**全部**是 `ai_candidate_accepted`／`human_accepted`／`score_source=ai_estimate`，一次性「全部接受」（理由「接受 AI 重要度候選，開發測試 run」），15 筆 `needs_review` 逐筆 `review_note` 皆為空。代理自己標的不確定理由（單一受訪者、證據偏薄、非對工具的需求、與其他 UR 有張力等）留在提案紀錄，但人工接受時沒有針對這些理由逐筆回應。
- 15 筆中如 UR10、UR13、UR17、UR18、UR19、UR27、UR31 僅一位受訪者；UR26、UR30、UR32 代理明確寫「是否為工具需求不確定」。
- SOC：22 筆評分來源全為 `candidate`（代理候選），無任何人工評分；DR21 的 `needs_review` 與 21 筆 `SOC_CANDIDATE_APPROVAL` 為批次 waive。
- 評分錨點 `UR-IMPORTANCE-RUBRIC-CANDIDATE-0.1` 與覆核觸發規則仍是未核定候選（OD-24～OD-28）。
- **結論**：這些「接受」只代表研究者在開發測試中放行流程，**不是**評分已獲實證確認；兩份交付檔已標示開發測試結果與模擬資料。真實案例前，需對 `needs_review` 項目逐筆覆核或另行取得證據。

## 7. DR14 風險

- DR14 帶 `safety`、`privacy` 兩項強制覆核標記。`36305f` 因 UR26、UR32 關係值證據不足，在 G2 排除 DR14（`workflow/exclusions` G2 = DR14）。
- 排除後，強制覆核清單（只含有效 DR）不再列 DR14，所以風險紀錄只保存在 G4 人工決定的理由：「DR14 因關係值不足於 G2 排除，其 safety、privacy 風險未審查，重新納入時須補審」，並出現在 XLSX「閘門與人工審查」。
- 本次修復不改該紀錄，也不把任何風險標為已解決；被排除只表示「不進入排序」，風險狀態仍為**未審查**。

## 8. 交付檔（開發測試）

兩檔由 `36305f`（唯一已完成的 Run）以引擎 0.5.1 匯出到新資料夾，舊的 `exports\` 保持原樣：

- `C:\Users\YueLiao\Downloads\mountain\SP\SMPF MAS\runs\TEST_G_INTERVIEW15\B1\RUN-20261113T054951-36305f\exports_devtest_engine051\SMPF_Quality_House.pdf`
- `C:\Users\YueLiao\Downloads\mountain\SP\SMPF MAS\runs\TEST_G_INTERVIEW15\B1\RUN-20261113T054951-36305f\exports_devtest_engine051\SMPF_Results.xlsx`

兩檔標示「開發測試結果｜模擬資料，非正式研究證據」。注意：檔內「引擎版本」顯示 0.5.1（匯出程式版本），該 Run 實際以 0.5.0 產生。新沙箱 Run 完成後可另行匯出。

## 9. 限制

- 修復行為以合成案例與手算值驗證；真實案例中 G3 排除路徑只在 sandbox 副本上待研究者送出決定後才會首次實跑。
- 新規則（G3 排除自動轉 G2 重檢）仍待研究者正式核定 OD-4；目前是依本次授權實作的引擎行為。
- 防護仍保留：DR 若仍在 G2 有效集合，G3 不放行。

## 10. 沙箱 Run 實跑結果（研究者送出三項決定後）

沙箱副本 `RUN-20261113T025550-4707f6__FIX051_COPY` 已完成（G4 方法 `multiplicative_step12`，開發測試）。

- 送出 G3 排除 DR23 後，引擎自動：作廢舊 G2 核准 → G2 重檢 → 回 G3 → 通過；沒有代理重跑，既有 waiver 沿用，沒有新增人工請求。Log 事件 `approval_superseded`、`g3_exclusion_returned_to_g2`、`g3_exclusion_resume_g3`；雜湊鏈驗證通過。
- 有效 DR 21（G2 排除集合 DR11、DR23、DR24）；DR23 不在 G4 排序表、最終排序、XLSX「設計要求DR」與 PDF。
- 最終排序（乘法式）：DR04, DR03, DR05, DR02, DR09, DR06, DR01, DR17, DR10, DR22, DR08, DR19, DR13, DR16, DR12, DR18, DR15, DR21, DR20, DR07, DR14。
- G4 強制覆核確認的理由寫明 DR07、DR10、DR14、DR17、DR20、DR21 的另案審查「尚未執行」。
- 匯出：`runs\TEST_G_INTERVIEW15\B1\RUN-20261113T025550-4707f6__FIX051_COPY\exports_devtest_engine051\`（`SMPF_Quality_House.pdf` 10 頁、`SMPF_Results.xlsx`），兩檔皆標示開發測試結果。檔內 run_id 顯示 `RUN-20261113T025550-4707f6`（複製自該 Run，run.json 未改）。
- 此 Run 的 UR／DR 設定與 `36305f` 不同，兩者排序不可逐項比較。
