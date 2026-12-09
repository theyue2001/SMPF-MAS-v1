# SMPF–MAS 工程結案報告（2026-12-08）

模式：DEVELOPMENT｜`allow_formal_run=false`｜引擎 0.30.0｜工程結案候選：提交 `868d12c`，標籤 `closeout-rc-20261208`（本機，未推送）

本報告只含實際執行結果。它不是凍結、不是簽核、不是任何人的核准。

## 1. 結案候選

| 項目 | 內容 |
|---|---|
| 分支／提交 | `dev/r3-integration`／`868d12c`（工作樹乾淨） |
| 標籤 | `closeout-rc-20261208`（註記標籤，說明「NOT a freeze, NOT signed」） |
| 設定 | `configs/synthetic_r3_engineering_test_v3_ra1.json`，宣告模型 `claude-sonnet-5-5` |
| 範圍 | 只有兩個情境：Industrial Design Student Stress（SYN_R3_DESIGN_STRESS）、AI Smart Air Conditioner（SYN_R3_SMART_AC）；只比較 A 與 B1 |
| 套件 | R3 建置：`~/SMPF_R3_ISOLATION_DEV/ISO-DEV-SYN-DESIGNSTRESS-R3`、`…-SMARTAC-R3`（凍結草稿的 ZIP 與雜湊在 `freeze_drafts/`） |

本輪修正（只有兩項關鍵缺陷／過時項）：
1. 人方替身工具從 run 路徑自動使用該套件自己的引擎。原先漏加 `--engine-root` 時，B1 在替身步驟之後產生的封包 `declared_model` 會記成 `inherit`。已加單元測試。
2. `test_repo_has_no_filled_record` 已確認過時（研究者已提交 A2、A4、A5 簽署紀錄），改為檢查：已提交的紀錄不是合成紀錄，且 A3 空白時檢查工具不回報 `AUTHORIZATION_VERIFIED`。

## 2. 機器可驗證的驗收檢查（已自動完成）

細節：`checks/machine_checks.json`。

| 檢查 | R3 結果 |
|---|---|
| 完整回歸 | 1671 項 OK（跳過 8、預期失敗 3），無失敗（`checks/regression_full_868d12c.log`） |
| 合成 E2E、控制平面、預防控制 | 63 項 OK（`checks/synthetic_e2e_tests.log`）。其中 6 項是兩情境 E2E：A 含一次自我修訂、B1 G1→G4 完成、匯出為 complete、X05 重算 0 問題，Gate 議題分支依預算終止，開啟修訂紀錄通道後完成，套件 verify／preflight 通過 |
| 套件完整性與預檢查 | 四個 R3 套件（兩情境 × A／B1）verify 與 preflight 皆通過，無阻擋項 |
| 輸入等價 | 兩情境的 A 與 B1 輸入雜湊相同 |
| 模型一致性 | R3 所有封包都宣告 `claude-sonnet-5-5`（A 7；B1 DESIGN_STRESS 9、SMART_AC 7），代理檔案全是同一模型；沒有 `inherit` |
| 實驗隔離 | verify-pair：完整性、共同檔案、實驗參數、獨立根目錄與儲存、權限需求、代理紀錄皆 pass；守門事件 0 次拒絕；A 與 B1 只依序執行（T16-3），沒有同時執行 |
| 資源限制 | 兩組的資源限制設定一致，但數值尚未設定，狀態為 `PENDING_RESEARCHER_APPROVAL`；我不能自行設定或核准 |
| 計算正確性 | 由回歸與 E2E 測試涵蓋：原始計算器公式未改動，X05 重算 0 問題；活跑沒有走到計算階段 |

## 3. 活代理實跑結果（與合成測試分開）

所有 run 的 `verify-run` 都是 ok，沒有名次，沒有任何強制審查被標成通過。

| 建置 | 條件 | 結果 |
|---|---|---|
| R3 DESIGN_STRESS／SMART_AC | A | 都是 **blocked**：Stage 1 自我修訂預算 2/2 用完（D04 C-8），無名次 |
| R3 DESIGN_STRESS | B1 | 停在 G1，剩研究者專屬議題 `R3_CORE_UNDETERMINED:UR02`，引擎不允許 accept；依登記原則 pause |
| R3 SMART_AC | B1 | 停在 G1，剩研究者專屬議題 `R3_SCOPE_EXPANSION_REQUEST:UR10`；同上 |
| R2（較早建置） | A | 同樣 blocked |
| R2 DESIGN_STRESS | B1 | 到 G2；只剩 DR05、DR06、DR07 的 `R3_TAGGED_ASSUMPTION_CONFIRM`，一般 accept 無法關閉，續跑到 12 輪上限停止 |
| R2 SMART_AC | B1 | 到 G2；續跑第 2 輪由我中途終止，run 停在 G2 |

**A 的失敗是實驗觀察，不是軟體缺陷。** A 的自我檢核正確指出 UR03、UR04 沒有證據支持（只是狀況或感受，沒有說要什麼），UR09 核心與否無法判定，UR02、UR07 的核心理由超出證據。兩輪修訂沒解決，只標了 needs_review。這就是單一 LLM 基線的真實表現，我沒有為了讓它通過而調整。

## 4. 未解決的強制審查（明確限制，沒有標成通過）

- G2 上帶安全、隱私、無障礙標籤的 DR（DESIGN_STRESS：DR05、DR06、DR07；SMART_AC：DR01、DR02、DR07、DR09），引擎依研究者已登記的規則（C-2b、C-5b、C-6b）拒絕模擬確認。要通過必須由具名真人處理。
- 因此引擎的 `SIMULATED_SAFETY_REVIEW` 路徑（只在 G2 通過、進入 `waiting_safety_review` 之後才開放）在這兩個情境的活跑中沒有被觸及。它由引擎測試涵蓋，沒有活代理的實跑證據。
- 我沒有繞過規則，也沒有為了避開標籤而改情境內容。

## 5. 已知限制

1. B1 活跑沒有走完 G4。引擎的完整路徑只由合成 E2E（腳本化代理）證明。
2. G1 的研究者專屬議題超出我登記的測試替身能力（只會 accept、request_revision、pause）。要涵蓋它得擴充替身工具，屬新功能，不做。
3. R2 建置的 B1 有 5 個封包宣告 `inherit`（已由 R3 的修正取代）。R2 的 verify-pair 因此是 REFUSED，R2 只作歷史紀錄，不作模型一致性證據。
4. R2 DESIGN_STRESS 有一個遺留的 B1 run（`RUN-20261208T030529-491b04`），1 個封包未回答，是啟動時的重複，沒有清理，也沒有被使用。
5. 修訂紀錄通道（RLOG1）預設關閉：B1 修正反證必在 G1 終止。研究者的決定 #13 留待預登記。
6. verify-pair 仍為 UNCONFIRMED：實際執行的模型 Claude Code 不回報（維持 unknown，不填）；資源限制待研究者核准；T16（同時執行）依決定 T16-3 不允許。
7. 沙盒已由使用者關閉；R-P1 讀取守門 hook 仍然生效。
8. 活跑期間，驅動腳本曾因使用 `--model sonnet` 被套件 D06 拒絕而空轉 25 次，沒有產生任何 run；已改用完整模型代號。
9. **桌面證據資料夾不見了。** 結案報告寫作時，先前的桌面資料夾 `SMPF_SYN_E2E_20261208`（人方決定紀錄 `ACTIONS.jsonl`、session 串流、快照、匯出、第一輪凍結草稿）以及 `~/Desktop` 其他內容都不在了。我不知道是誰移動或刪除，垃圾桶我讀不到，我沒有還原它。套件內的 run 證據（執行紀錄、封包、輸出、控制資料庫）都在，人方決定也記在各 run 的執行紀錄裡；本報告的檢查結果都從套件與 git 重新產生。

## 6. 狀態

| 項目 | 狀態 |
|---|---|
| 開發驗收 | 機器可驗證項目通過；B1 活跑不完整（見 §3、§4）；已知限制已列出 |
| 版本凍結準備度 | 凍結草稿：`DRAFT_UNSIGNED`，無拒絕項，`frozen=false`；仍待研究者本人：13 項檢核簽核、資源限制核准、verify-pair UNCONFIRMED 項目的處置、是否接受 B1 活跑停在人工審查 |
| 正式實驗準備度 | 未就緒：版本未凍結、R3 候選規則未凍結、DEVELOPMENT 模式；真實案例 V2 的 A3 倫理回覆與 CC03 專業審查仍暫停，保護機制未動 |

## 7. 檔案

- `checks/machine_checks.json`、`checks/regression_full_868d12c.log`、`checks/synthetic_e2e_tests.log`
- `freeze_drafts/DESIGNSTRESS/`、`freeze_drafts/SMARTAC/`（草稿、雜湊、兩個套件 ZIP）
- 套件與 run：`~/SMPF_R3_ISOLATION_DEV/ISO-DEV-SYN-*-R3`（R2 為歷史紀錄）

## 8. 補記（2026-12-08 晚）：DESIGN_STRESS 的 B1 在具名覆核後完成

在研究者本人以 `廖千岳`（角色 `designated_named_reviewer`）登錄決定後，R2 的 DESIGN_STRESS B1 從暫停的 G2 續跑到 G4 完成。覆核者身分由終端機輸入，系統無法核實；理由欄與 QC 回應只寫了「看過都通過」「通過」，已原樣留在稽核紀錄。

| 步驟 | 紀錄（執行紀錄序號） |
|---|---|
| G2 標籤假設確認（DR05、DR06、DR07，逐項 true 的確認檔，DR05／DR06 附 qc_response） | 195，`human_decision accept`，非模擬角色 |
| G2 通過 | 201 `gate_pass` |
| Step 10 評分 | 登記產生器 `SIMULATED_USER_CONSENSUS`（種子 7202）匯入 30 筆，**是測試值，不是使用者共識** |
| G3 通過 | 216 `gate_pass` |
| 強制審查 DR05（安全）、DR06、DR07（隱私） | 220–222，`pass`，非模擬角色 |
| 完成 | status `completed`；`verify-run` ok；`verify-log` True；`r3-release`：**complete**，名次可公開（`ranks_publishable=True`），模擬強制審查 0 筆 |

匯出：`live_B1_DESIGNSTRESS_R2/export_B1_complete/` 的 `SMPF_Quality_House_DRAFT.pdf`、`SMPF_Results_DRAFT.xlsx`（浮水印草稿）。

限制：
- 發布狀態 complete 不等於正式資格：`formal_eligibility=false`（DEVELOPMENT 模式、R3 候選規則未凍結、含 SIMULATED_USER_CONSENSUS 值），產品驗證 `not_validated`。名次只是合成測試輸出，不得作任何對外結論。
- 這個 run 在 R2 建置，有 5 個封包宣告 `inherit`，只能當流程證據，不是模型一致性證據。
- 這是 B1 活跑第一次走完 G4，證明在具名覆核介入後，引擎的完整路徑可由真實代理跑通。SMART_AC 的 B1 仍停在 G2。

## 9. 收尾決定與最終狀態（以本節為準，取代 §3、§6 中與之不符的敘述）

2026-12-08，研究者決定「現在收尾」：以現有證據結束開發驗證，不再補跑。

**最終證據狀態**
- 工程：`868d12c`（標籤 `closeout-rc-20261208`），完整回歸 1671 項全過，無已知關鍵缺陷。
- A：兩個情境都是合法的 blocked（實驗觀察）。
- B1：DESIGN_STRESS（R2 建置）在具名覆核後走完 G1–G4，發布 complete（§8）。其餘 B1（R3 兩情境停在 G1、SMART_AC R2 停在 G2）維持原狀，不再續跑。
- **明寫的限制：沒有任何一組「A 與 B1 都完整跑完、且模型記錄乾淨」的證據。** 唯一完整的 B1 在 R2 建置，有 5 個封包宣告 `inherit`；R3 建置的模型記錄正確，但兩個情境的 B1 都停在 G1。完整路徑在 R3 設定下只由合成 E2E 測試（腳本化代理）證明。
- 未完成的強制審查（SMART_AC：DR01、DR02、DR07、DR09）維持未解決，沒有標成通過。

**凍結與正式實驗：仍待研究者本人**
1. 凍結草稿 `freeze_drafts/DESIGNSTRESS/FREEZE_DRAFT.json`、`freeze_drafts/SMARTAC/FREEZE_DRAFT.json` 的 13 項研究者欄位簽核。
2. 資源限制數值核准（目前 `PENDING_RESEARCHER_APPROVAL`）。
3. verify-pair 的 UNCONFIRMED 項目：實際執行模型、平行隔離（依決定只允許依序執行）。
4. R3 候選規則凍結（RG）。
5. 真實案例 V2 的倫理回覆（A3）與專業審查（CC03）仍暫停。

在以上完成之前，版本未凍結，`frozen=false`、`formal_start_authorized=false`，模式為 DEVELOPMENT，`allow_formal_run=false`。

## 10. 版本凍結決定（2026-12-08，以本節為準，取代 §9 中與之不符的敘述）

研究者決定今天凍結系統版本，並授權開發端處理項目 12 的接受與資源上限。以下是實際做的事與其範圍。

**凍結的內容**
- 標籤 `version-freeze-20261208` → 提交 `25ce224`（引擎 0.30.0）。範圍：引擎程式、manifest、兩個套件 ZIP 的 hash。本機標籤，未推送。
- 套件：`ISO-DEV-SYN-DESIGNSTRESS-R4`、`ISO-DEV-SYN-SMARTAC-R4`；凍結草稿與 ZIP 雜湊在桌面 `freeze_drafts_R4/<情境>/`（`FREEZE_DRAFT.json`、`SHA256SUMS.txt`、兩個 ZIP）。
- 完整回歸：1671 項 OK（跳過 8、預期失敗 3）。

**本次定下的事**
- **項目 12：** 研究者接受「開發試行用了標示過的模擬值」這項偏離。
- **共同資源上限（D06／T07）：** 寫入 A、B1 兩個範本，兩組相同：每 run 每條件最多 25 個協調 session、每 session 150 turns 與 4 小時、自動技術重試 2 次；token 上限未設（引擎不計量）。數值取自開發活跑已在使用的操作上限，不是量測得來的預算。引擎只檢查兩組一致，不強制執行；達到上限時由操作端保存並停止。verify-pair 的 `resource_safety_limits` 為 pass。
- 兩處斷言隨之更新（原本斷言上限仍待核准）。

**研究者欄位（13 項，由開發端依研究者的明確指示轉錄）**
- PASS 8：項目 1、3、4、5、7、8、9、12。
- NEEDS_APPROVAL 4：項目 2（R3 候選規則未凍結）、10（評估規則）、11（正式案例倫理範圍）、13。
- NOT_TESTED 1：項目 6（真實使用者共識評分，只用過模擬值）。
- 沒有任何一項為了凍結而填成 PASS。

**這個凍結不是什麼**
- 不是正式執行的授權：`formal_start_authorized=false`、`frozen=false`（引擎欄位，未動）、DEVELOPMENT 模式、`allow_formal_run=false` 都維持。正式執行需要單獨授權。
- 項目 2、6、10、11 作為待決事項帶入正式啟動授權（研究者決定，見草稿的 `researcher_freeze_decision`）。這四項屬研究設計內容（規則、SOC 權重與錨點、評估指標、招募與倫理）或需真實人員，開發端沒有代訂。
- verify-pair 仍為 UNCONFIRMED：實際執行模型（依規範記為 unknown）、平行隔離（只依序執行）、正式狀態。
- 項目 1、4 的實際模型 unknown、B1 完整活跑只有 R2 建置一例（5 個封包宣告 inherit）等限制，沿用 §5 與 §9。

**正式案例啟動前仍須**
R3 候選規則凍結（RG）、評估規則核准、真實使用者 Step 5／Step 10 共識評分、正式案例倫理範圍、具名真人強制審查，以及一份單獨的正式啟動授權。

## 11. 研究者委派的剩餘決定（2026-12-09，「尚未完成的你也一併幫我決定並完成」）

依研究者 2026-12-09 的明確委派，開發端對 2、6、10、11 四項逐一處理。原則：能由決定完成的就決定並記錄；需要真人、倫理單位或實測才成立的，不假裝完成。

| 項目 | 處理 | 結果 |
|---|---|---|
| 2 規則與參數 | 決定：(a) 引擎候選規則 R3-CANDIDATE-RULES-v3 內容不改，隨版本凍結（tag version-freeze-20261208）；(b) D03 使用者共識評分錨點（`R3_04`）原樣採用，一字不改；(c) D02 SOC 三構面權重暫定各 1/3（和為 1），Step13 基準 50/50，五組敏感度 10/90、30/70、50/50、70/30、90/10 不變。權重為研究者委派的暫定值，正式啟動前可由研究者改，並須與 A、B1 相同。 | 決定已記錄。更正：先前寫「RG01–RG10 未測」是引用 2026-11-27 的舊決議文字；驗收文件（`docs/R3_C_ACCEPTANCE.md`、`docs/R3_INTEGRATION_ACCEPTANCE.md`）記載 RG 12 項全部 PASS。研究者欄位改為 PASS，但權重 1/3 是暫定值，正式登錄仍須研究者簽名 |
| 6 真實使用者共識 | 不能代決。Step 5／Step 10 須真實目標使用者逐項討論出單一整數共識；CLAUDE.md 與 R3 都禁止以模擬或 AI 取代正式值。 | NOT_TESTED，須在正式案例由真人完成 |
| 10 評估規則 | 不能代決。六指標的盲評者、12 位受試者招募、網站資料串接要有真人與實測；開發端編造這些會成為未經核准的研究設計。 | NEEDS_APPROVAL |
| 11 倫理範圍 | 不能代決。A3 已依研究者聲明轉錄（倫理單位回覆「完全 ok」），但開發端未見該回覆；正式案例的授權範圍與不重疊須有倫理單位書面範圍。 | NEEDS_APPROVAL；建議把該回覆文件附進授權紀錄 |

沒有改動：公式、量表、權重以外的研究設計、DEVELOPMENT 模式、`allow_formal_run=false`、引擎的 `frozen` 與 `formal_start_authorized` 欄位。
權重 1/3 只是未經驗證的中性暫定值（不代表三構面同等重要）；若研究者要改，改的是正式案例的登錄，不需改引擎。

## 12. 研究者委派：評估規則中可由決定完成的部分（2026-12-09，「你全部一次做完 我全部授權」）

依研究者全權授權，開發端決定 `08_Evaluation_Protocol/03、07` 中標明「正式前核定」的**技術性**規則。協定文件本身不改，決定記錄於此與決議登錄補充；正式啟動前研究者可改，改了要在看到正式輸出前完成。

| 項目 | 決定 |
|---|---|
| 描述統計 | 有效 n、缺漏數、平均、中位數、樣本標準差（n<2 為 N/A）、IQR、1–5 分次數與百分比；分母為該題有效評分數 |
| IQR 算法 | 線性內插（Q1＝25 百分位、Q3＝75 百分位，等同 numpy 預設與 Excel QUARTILE.INC），並在輸出註明 |
| 顯示精度 | 平均、標準差、IQR 取 2 位小數；百分比取 1 位小數；中位數與次數不補小數 |
| 配對差異 | 同專家同題 A 減 B 與 B1 減 A 的符號固定為「B1 − A」；呈現高／同／低人數；不做顯著性檢定 |
| 客觀指標計數 | 同一指標同一單位只計一次，跨指標可重疊；無法判定與未完成另列，不計入分母，也不當作通過；不同分母不合併成單一品質百分比 |
| 同分與爭議 | 不設同分排序政策；爭議項由研究者最終確認，AI 建議與人工判定分存 |
| 完整配對 | 12 位為目標、至少 10 位完整配對才分析；不足 10 位只描述，不推論 |

**仍未完成、不能代做的部分（第 10 項因此維持 NEEDS_APPROVAL）**：六題的原題文與 1–5 分錨點（協定明寫「不在此捏造」，開發端沒有原稿）、專家資格與實際招募、招募倫理程序、共同需求基準（須由研究者在看到正式輸出前確認並獨立保存）、網站匯入與權限實測。

**第 6、11 項**：仍須真實使用者共識與倫理單位書面範圍，沒有可代決的部分。
