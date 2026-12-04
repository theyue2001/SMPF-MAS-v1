# ENG-S2-01：B1 重跑的受治理 `revision_log` 通道，P-4 說明，S1 測試（RD-R3-ENG-S2-01-20261204）

2026-12-04｜DEVELOPMENT｜`allow_formal_run=false`｜分支 `dev/r3-impl-p4-s201`（基準 `bf22ff5`，引擎 0.29.2）｜引擎版本號由整合時決定（本分支未改 `ENGINE_VERSION`）

依據：研究者 2026-12-04 的逐字指示（`DIRECTIONS_VERBATIM.txt` §6）：整合 S1 回歸測試；保留 P-4 歷史反證要求並加說明；以受治理的 `revision_log` 通道修 ENG-S2-01；保留 v3 研究規則、不做 v4。逐字指示的轉錄由整合步驟寫入 `DECISION_REGISTER_SUPPLEMENT.md`（本分支不碰該檔，以免合併衝突）。

## 1. 缺陷與根因

- **ENG-S2-01**（S2 驗證發現）：v3 的代理規則要求「移除反證要把理由寫在 `revision_log`（點名對象與 Evidence ID），由獨立 QC 判斷」（P-4，`R3_COUNTEREVIDENCE_REMOVED`）；但 B1 的第二階段、第一階段重跑（`translate_qfd`／`structure_needs`，帶 `previous_output` 與 `revision_scope`）的輸出契約沒有 `revision_log`，欄位被丟掉，P-4 永遠只看到「no reason in the revision log」。build16 B1 的 7 份重跑輸出，0 份帶 `revision_log`。A 的自我修訂一直有這個通道。
- **第二個根因（本次修正才浮現）：** 就算理由存在，B1 的流程也走不通。確定性檢查在「理由已給、QC 尚未判斷」時回報 P-4 `not judged yet`（severity `return`），而被退回的輸出不送 QC（`_returns_without_qc`），所以 QC 永遠沒機會判斷。
- **第三個根因（本次修正才浮現）：** 一旦讓 QC 審查這種版本，已審查版本會成為 P-4 的比較基準（`qc_reviewed` → `validation_base`），被判 `not_justified` 的移除會在下一次重跑被「遺忘」。

## 2. 修正（只加性、opt-in；不改任何 v3 規則碼、判定規則、公式、量表、權重或代理權限）

**opt-in 方式（比照 R-A1）：** 設定 `r3_revision_log: "RLOG1"` 並搭配 `r3_ruleset: "v3"`，封包標籤多一個 `+RLOG1`。沒有這個鍵的設定，所有封包、提示、輸出契約與 0.29.2 逐位元組相同（`tests/test_r3_revision_log.py` 以 0.29.2 的雜湊釘住 v1／v2／v3 各任務），歷史 run 重放不變（§5）。

| 項目 | 內容 | 檔案 |
|---|---|---|
| 封包標籤 | `csi.packet_rules`：v3 且 `r3_revision_log == "RLOG1"` → `…+GOV3+RLOG1`；v1／v2 忽略此鍵 | `smpf_mas/csi.py` |
| 輸出契約 | `structure_needs`、`translate_qfd` 多一個**選填**屬性 `revision_log`：`[{subject, field, change_type∈{added,removed,changed,restored,kept,other}, reason}]`（不列入 required；A 的 `self_revise_*` 與 QC 的契約不變） | `smpf_mas/agents/backends.py` |
| 代理規則文字 | 新檔 `prompts/rules_r3_rlog1.md`（`common`、`structure_needs`、`translate_qfd`），附加在 v3 區段之後，標籤 `+rlog1`；`rules_r3_gov_v3.md` 完全不動 | `smpf_mas/prompts/rules_r3_rlog1.md`、`backends.compose_prompt` |
| **P-4 說明（選項 1＋3）** | 重跑封包新增選填欄位 `inputs.excluded_targets`（人方排除的目標；僅在有排除時出現）與規則段落：排除目標的所有紀錄（含反證連結）視為歷史，原樣保留；其 `revision_log` 條目不被接受。P-4 本身的判定不變（排除目標的反證被移除仍會被擋） | `smpf_mas/r3_revlog.py`、`agents/domain.py` |
| 受治理 | `r3_revlog.vet`：條目只有在 (a) 對象是本輸出的項目、(b) 落在修訂範圍內（允許項＋相依項，或範圍為 ALL）、(c) 不是人方排除的目標、(d) 有 `field`、合法 `change_type`、非空 `reason` 時才 `accepted`；其餘一律保留在紀錄中標 `rejected` 並附 `engine_reason`（不靜默丟棄、P-4 不計入）。`engine_status`／`engine_reason` 只由引擎寫（代理自帶的值會被丟棄）；首次輸出（無範圍）的條目一律 rejected；`revision_log` 不是陣列 → 輸出的 `format_errors` | `smpf_mas/r3_revlog.py` |
| 紀錄 | 條目隨第二階段／第一階段輸出入記憶（版本只增不改）；另寫執行日誌事件 `revision_log_recorded`（`stage`、`output_ref`、`accepted`、`rejected`、每條的 `subject/field/change_type/reason/engine_status/engine_reason`）；重跑封包的 `previous_output` 去掉舊 `revision_log`（一次修訂只記自己） | `agents/domain.py`、`r3_revlog.py` |
| 獨立 QC 看得到 | QC 封包的 `stage_output` 本來就含整份輸出，因此含 `revision_log` 與每條的 `engine_status`（測試確認） | — |
| P-4「附理由」路徑 | `r3_v3.revision_log(env)` 只計 `engine_status != "rejected"` 的條目；`_reason_for` 也讀 `reason` 欄；理由仍須同時點名對象與 Evidence ID、QC 仍須判 `justified`（語意未放寬） | `smpf_mas/r3_v3.py` |
| QC 能被問到 | `QualityChecker.p4_judgement_pending`（僅 RLOG1、B1、G1／G2）：當前輸出有「已接受理由、QC 尚未判斷」的反證移除時，QC 照樣執行（比照 `v2_declines_pending`）；QC 的判決照舊決定（`not_justified` 仍退回） | `agents/quality.py`、`workflow.py` |
| 基準不被汙染 | `r3_v3.qc_reviewed`：有任何 `not_justified` 反證移除判決的版本，不算已驗證基準（其移除仍是 P-4 的未解義務）。過去沒有這種紀錄（那種版本以前不會被審查），所以對所有舊紀錄無影響 | `smpf_mas/r3_v3.py` |
| 設定 schema | `r3_revision_log`（enum `RLOG1`） | `smpf_mas/schemas/experiment_config.schema.json` |

## 3. 行為矩陣（S2 的 8 種情境，頻道關／開；`tests/test_r3_p4_exclusion_matrix.py`）

| 情境 | 頻道關（= 0.29.2） | 頻道開（RLOG1） |
|---|---|---|
| ctl：不排除，修訂 DR02，反證全保留 | 完成 | 完成 |
| b：只排除 DR01 | 完成（X05 只有 DR02、DR03） | 完成 |
| a1：排除 DR01，其後重跑刪了 DR01 的反證，無理由 | 卡住（P-4 on DR01，no reason） | 卡住（同） |
| a2：同 a1，附理由 | 卡住（理由被丟掉） | **仍卡住**：DR01 是人方排除的目標，條目 rejected（歷史只恢復，不用理由解釋） |
| a3：排除後的重跑整個移除 DR01 | 卡住（`R3_REVISION_OUT_OF_SCOPE`，不是 P-4） | 卡住（同） |
| a4：重跑刪了作用中 DR03 的反證，無理由 | 卡住（P-4 on DR03） | 卡住（同） |
| a5：同 a4，附理由 | 卡住（理由被丟掉；ENG-S2-01） | **完成**：理由被接受、QC 判 `justified`、P-4 解除（X05 只有 DR02、DR03；匯出 complete／pass） |
| c：P-4 已開在 DR01，之後人方才排除 DR01 | 卡住 | 卡住（排除不能清掉 P-4；還是要恢復） |

另有（`tests/test_r3_revision_log.py`）：QC 判 `not_justified` → P-4 保持開啟（run 停等人，且不被下次重跑遺忘）；範圍外／空理由／不存在的對象／非陣列的 log → 該條 rejected 或格式錯誤，P-4 仍報「no reason」，QC 不被浪費；排除目標的條目永遠 rejected；執行日誌事件、QC 封包可見、舊版本唯讀（append-only）、日誌鏈驗證；沒有排除時封包沒有 `excluded_targets`；頻道關時 log 仍被丟、QC 不被問、無新欄位、無事件。

## 4. S1 測試納入 repo

`tests/test_r3_g1_ur_exclusion.py`（2 項）：G1「明確不評估」UR 端到端，v1／v2／v3；歷史連結保留；第二階段不含被排除 UR；QFD、k、Q、SOC、三種排序、X05（V-08、V-11）、`verify-calc`、匯出以分數獨立重算；指向從未存在的 `UR99` 的連結仍被擋（不可豁免）。前次的 KeyError 是測試夾具的問題（第二階段腳本答案要用只含核准 UR 的案例複本）。

## 5. 驗證

- 新測試：`test_r3_revision_log.py` 22 項、`test_r3_p4_exclusion_matrix.py` 2 項（內含 16 個情境）、`test_r3_g1_ur_exclusion.py` 2 項。全部是腳本化驗證（腳本代理不等於真實代理；B1 決定為腳本化 `synthetic_test_reviewer`；Step 5／10 值為受控合成值）。
- 舊 run 重放不變：build12c B1（16 份 Gate 報告）、build15 B1（8）、build16 B1（10）的**複本**，以 0.29.2 與本分支引擎各重放一次，決定與開啟議題逐份相同（`tools/replay_snapshot.py compare`：16／16、8／8、10／10 identical，0 mismatch）。原 run 未動。
- 完整回歸：見報告。

## 6. 沒有涵蓋、需要知道的事

1. 真實代理是否會寫出合規的 `revision_log`、是否遵守「原樣複製」，沒有驗證（腳本代理）。
2. 第一階段（`structure_needs`）的通道有輸出契約、封包、規則文字與 `vet` 單元測試；**沒有端到端流程測試**（只有第二階段端到端）。
3. 預設仍是關：要在 TEST_G 的 v3 設定檔設 `r3_revision_log: "RLOG1"` 才啟用；是否改為 v3 預設由研究者決定。
4. 「理由被接受」只表示條目在範圍內且格式合規，不表示理由成立；成立與否仍由獨立 QC 判斷。
5. A 的 `self_revise_*` 通道與 A 的 P-4 路徑未改；A 沒有人方排除路徑。
6. UR 排除之後的 UR 反證 P-4（S2 §6 第 2 項）仍未涵蓋；G3 的排除與 P-4 未涵蓋。

## 7. 對整合的衝突風險

- 低：`smpf_mas/csi.py`（packet_rules 一段）、`agents/backends.py`（新函式＋三處加性片段）、`agents/domain.py`（基底 `Agent` 加 4 個方法；兩個 `run()` 加幾行）、`agents/quality.py`（新方法）、`workflow.py`（一個條件）、`r3_v3.py`（兩處）、設定 schema（一個鍵）。
- 與 O-P3-02（強制重審）、O-P3-03（排名驗證）、X05 schema 不重疊；若它們也改 `agents/quality.py` 或 `r3_v3.py`，衝突會是局部的。
- 新檔：`smpf_mas/r3_revlog.py`、`smpf_mas/prompts/rules_r3_rlog1.md`、三個測試檔、本文件。
