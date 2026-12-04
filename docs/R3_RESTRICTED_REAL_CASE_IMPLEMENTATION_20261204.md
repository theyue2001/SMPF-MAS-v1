# 受限真實案例隔離放行（RC-1～RC-10）實作說明

2026-12-04｜DEVELOPMENT｜`allow_formal_run=false`｜分支 `dev/r3-restricted-real-case`（自 `bf22ff5`；**不合併、不推送**）｜引擎版本號未改（0.29.2；是否升版由研究者決定）

**狀態：工程實作完成，只用合成夾具驗證；核准登錄檔是空的；沒有授權任何真實案例處理、沒有建任何真實案例的隔離套件、沒有啟動 pilot。**

## 1. 依據

- 研究者指示（逐字，2026-12-04，研究者決定指示 §3、§4、§7）：「Approve engineering implementation of RC-1 through RC-10 on the separate protected branch. Use synthetic fixtures only. Keep the real-case approval registry empty until ethical authorization and case-specific approval are verified.」（原文存 `~/Desktop/SMPF_IMPL_20261204/DIRECTIONS_VERBATIM.txt`）；§3：採用 `TEST_G_INTERVIEW15_V2` 與來源鏈選項 V-A，條件是 derived-chain 驗證成功。
- 規格：`T4_受限真實案例隔離放行_最終核准規格.md`、`T3_新案例版本設計與驗證.md`（桌面 `SMPF_DECISION_PREP_20261204/parts/`）。
- 受保護路徑：`smpf_mas/` 屬受保護路徑；依 2026-11-30 授權只在新分支修改。

## 2. 做了什麼

| 項目 | 位置 | 內容 |
|---|---|---|
| 放行閘門（新模組） | `smpf_mas/isolation/real_case_approval.py` | `authorize()`（RC-3～RC-9）、`mislabel_problem()`（RC-10）、`verify_derived_chain()`（V-A 來源鏈）、`load_approvals()`、`entry_problems()`、`committed_state()`、`live_problems()`、`log_refusal()` |
| 建置 | `smpf_mas/isolation/package.py` `build()` | 非合成案例改走 `authorize()`；合成案例走原路徑（逐位元相同，見 §5）；通過後把核准紀錄複製進兩個套件（`configs/isolation/real_case_approval.json`，共同檔，位元相同）、寫入 `smpf_package.json` 與 `BUILD_RECORD.json` 的 `real_case_approval`、在兩個稽核目錄寫 `real_case_package_authorized` 事件 |
| 套件說明 | `_claude_md_section()` | 真實案例套件的 CLAUDE.md 如實寫「restricted development real-case package, approval `<id>`; not a formal run package」，不再寫「synthetic case only」；合成案例文字不變。模組說明同步更新 |
| 驗證 | `verify_package()`、`verify_pair()`、`preflight()` | 真實案例套件新增檢查（見 §4）；合成案例套件完全不受影響 |
| 設定 | `configs/isolation/restricted_real_case_approvals.v1.json` | `"approvals": []`，**空清單** |
| CLI | `smpf_mas/cli.py` | `isolation build --approval-id`（可選） |
| 測試 | `tests/test_isolation_real_case.py` | 31 項（見 §6） |

`build()` 的新參數 `approval_id`、`approvals_path`、`dev_registry_path`、`intake_root` 預設指向 repo 內檔案，其餘供測試傳入暫存檔。

## 3. RC-1～RC-10 對照

| 編號 | 條件 | 實作 | 錯誤碼 |
|---|---|---|---|
| RC-1 | `formal` 一律拒絕 | `build()` 開頭，行為不變；真實案例的拒絕另寫拒絕日誌 | `RC_FORMAL_REFUSED`（日誌） |
| RC-2 | 合成案例走原路徑 | 逐位元相同（§5）；唯一新增：RC-10 的標示檢查 | — |
| RC-3 | 設定檔 `evaluation_mode == "DEVELOPMENT"` 且沒有 `formal_evaluation` | `_need_config()`；沒給設定檔也拒絕 | `RC_NOT_DEVELOPMENT` |
| RC-4 | 案例在 `development_case_registry.v1.json`，kind 為真實／訪談衍生類（`authentic_course_interview_derived`、`interview_derived_intake`） | `registry_entry()` | `RC_NOT_REGISTERED_DEV_CASE` |
| RC-5 | 有效核准：`approver_role == "researcher"`（不收 `simulated_*`、`synthetic_test_reviewer`、空白）、具名、有日期、逐字授權原話與其 SHA-256、scope 為 DEVELOPMENT 且涵蓋要建的條件、`answers_ref`（路徑在核准 repo 內、SHA-256 相符）、案例檔位元組 SHA-256 與證據則數相符、輸入雜湊相符、未過期、未撤銷 | `entry_problems()` ＋ `authorize()` | `RC_NO_VALID_APPROVAL` |
| RC-6 | 來源鏈：衍生版本（`derived_from`）→ `verify_derived_chain`；匯入產物（`intake_provenance`）→ `confirmation_status` 為已確認且核准記載的 manifest 與確認紀錄雜湊相符；兩者皆無 → 拒絕 | `authorize()` | `RC_PROVENANCE_CHAIN` |
| RC-7 | 三個授權旗標皆 true 且 `verified_by` 非空 | `authorize()` | `RC_AUTH_FLAGS` |
| RC-8 | 以「套件載入的方式」（描述覆蓋只在套件佈局含該檔時才套用）載入的輸入雜湊必須等於核准的 `input_hash_expected` | `overlay_in_package()`＋`load_bundle(descriptor_registry=…)` | `RC_DESCRIPTOR_OVERLAY_MISSING` |
| RC-9 | 核准檔已提交進 git、與 HEAD 相同、git 工作樹乾淨 | `committed_state()`（核准檔所在的 git repo） | `RC_APPROVAL_NOT_COMMITTED` |
| RC-10 | 標為 synthetic 的 bundle 若其 case_id 登記為真實 kind，或帶 `derived_from`，視為假冒 | `mislabel_problem()` | `RC_BUNDLE_VERSION_MISLABEL` |

每個拒絕的訊息都保留原句「development isolation packages take synthetic fixtures only」，所以既有的 `test_build_refusals`（用 mock 的 real 案例、無核准）**未修改**即通過。

## 4. 套件內的守門（只對真實案例套件加嚴）

| 位置 | 檢查（真實案例套件） | 等級 |
|---|---|---|
| `verify_package` | 套件內核准紀錄存在且 SHA-256 與建置紀錄相同；`WebFetch`、`WebSearch`、`mcp__*` 在 deny；claude.ai connector 關閉；`read_denied` 每項在 deny；建置資料夾與稽核目錄為 0700 | 問題（ok=false） |
| `preflight` | `real_case_egress_deny`、`real_case_strict_mcp`（啟動器仍帶 `--strict-mcp-config` 與 `--setting-sources project`）、`real_case_read_denied`、`real_case_approval`（套件副本與建置時相同、建置紀錄同一核准、核准檔仍有此核准、**未撤銷、未過期**；核准檔找不到時無法確認撤銷，一律 block）；外部設定的 MCP 伺服器由 warn 升為 **block** | block |
| `verify_pair` | 兩個套件核准紀錄相同；兩邊的 web／MCP deny 規則都在且相同；核准仍有效 | refuse |

**界線（照實）：** 這些守門擋不到模型推論本身——子代理讀到的封包內容仍送到 Anthropic。這由研究者的外部 AI 處理授權原話承擔，不由套件承擔；本模組只確認「授權原話存在、雜湊相符、角色為研究者」，**不判斷內容是否充分**。

## 5. 合成案例不受影響的證據（T4-R1）

以 `git archive bf22ff5` 的基準樹與本分支樹（兩者都不含 git 與大型歷史資料夾）各建一次 `07_Pilot_Cases/synthetic_01` 的 A／B1 套件（相同設定、build id；路徑字串與建置時間正規化後比較）：600 對 602 個檔案；多出的 2 個是兩個套件各一份新模組 `smpf_mas/isolation/real_case_approval.py`；內容不同的只有被修改的引擎檔本身（`smpf_mas/cli.py`、`smpf_mas/isolation/package.py`，各兩份）。`CLAUDE.md`、`.claude/settings.json`、守門政策、`smpf_package.json`、`PACKAGE_MANIFEST.json` 的其餘欄位、範本、規則、案例全部相同。另有單元測試固定合成案例的 CLAUDE.md 文字、`real_case_approval` 欄位不出現、不產生核准檔與拒絕日誌。

## 6. 測試（全部使用合成夾具）

夾具：把合成的 Google 表單匯入夾具（`tests/fixtures/intake/`，虛構資料）的 `data_classification` 改為 `research_data`，經引擎自己的 `run_intake` 與 `confirm_intake` 產生**已確認的匯入包**，使 bundle_version 不含 synthetic，引擎判為 `case_type == "real"`（9 則虛構證據）；`verified_by`（匯入工具不產生）在確認前加入並重新封存 manifest 身分。衍生版本（V-A）由它推導。核准檔放在暫存 git repo。**沒有使用 `data/intake/TEST_G_INTERVIEW15` 或 `DEV2_AC_INTERVIEW8` 的任何檔案**；測試輸出、錯誤訊息與拒絕日誌都以固定檢查確認不含夾具證據文字。

| 類別 | 項目 | 測試 |
|---|---|---|
| 正向（4） | P1：A 與 B1 建出；核准紀錄位元相同；建置紀錄與 `smpf_package.json` 含 `real_case_approval`；兩個稽核目錄有 `real_case_package_authorized`；稽核鏈通過；`verify-pair` 不為 REFUSED | `Positive.test_p1…` |
| | P2：衍生版本通過 `verify_derived_chain` 並放行 | `test_p2…` |
| | P3：套件 CLAUDE.md 如實說明 | `test_p3…` |
| | P4：`preflight` 無 block | `test_p4…` |
| 負向（RC-1～RC-10，涵蓋 T4-N1～N17 的每一項） | N1 空清單／無檔／壞檔；N2 案例檔位元組不符；N3 輸入雜湊；N4 證據則數；N5 過期、撤銷；N6 八種角色；N7 授權原話與雜湊；N7b 範圍與 answers_ref；N8 設定檔與 formal；N9 登記；N10 確認紀錄被改／缺；N11 `derived_from` 缺漏、DRAFT、來源雜湊、證據聲明、不合法 ID、來源被換、保留 `intake_provenance`；N11b 證據被改一則、原確認損壞；N11c 衍生版本只能改所宣告的欄位；N12 描述覆蓋；N13 核准未提交／提交後被改；N14 標示假冒；N14b 授權旗標；N15 web／MCP deny 缺漏與兩邊不同、`--strict-mcp-config`、`read_denied`、外部 MCP 伺服器升 block；N15c 0700；N16 撤銷後 preflight block、套件內核准被改、核准檔不見；N17 拒絕日誌 append-only、雜湊鏈、不含證據文字 | `Refusals`、`AfterTheBuild` |
| 回歸（5） | 版本庫內核准檔為空且不含任何真實案例；沒核准的真實案例仍照原樣拒絕；合成案例建出與以前相同；合成案例 CLAUDE.md 文字不變 | `Regression` |

既有 28 項隔離測試未修改，全部通過。完整回歸結果見實作報告。

## 7. 仍待研究者簽核才能啟用（本分支不替研究者做任何一項）

1. **逐案核准紀錄**：研究者本人在 `configs/isolation/restricted_real_case_approvals.v1.json` 加入一筆（`approver_role: "researcher"`、具名、逐字授權原話與 SHA-256、案例檔位元組 SHA-256、輸入雜湊、證據則數、provenance、scope、answers_ref、保存規則），並提交進 git。
2. **外部 AI 處理的逐字授權**（A2）與 Q1–Q8、B1–B7 的回答紀錄（`answers_ref` 指向它們）。
3. **新案例版本檔 `TEST_G_INTERVIEW15_V2`**：描述更正與核心判準經研究者確認後才能寫入；它必須先提交進 git，且 `derived_from` 的來源鏈通過 `verify_derived_chain`。**本分支沒有產生此檔。**
4. **開發案例登記**要重新產生（`tools/build_dev_case_registry.py`），把新版本加入。
5. **版本號**（0.30.0 或其他）與是否合併：本分支不合併、不推送。

## 8. 已知限制與觀察

- 匯入工具產出的 bundle **沒有 `verified_by`**（標準化器只輸出三個旗標），RC-7 對這類原始匯入包一律拒絕；既有 TEST_G 原檔有該欄位（舊路徑寫入），衍生版本由研究者填寫。
- RC-9 要求 git 工作樹整體乾淨，不只核准檔：同一個 repo 內其他未提交變動也會擋下建置（刻意，與「先提交再建套件」一致）。
- 撤銷只能在下次 `preflight` 或 `verify-pair` 時生效；進行中的 run 必須人工停止（`r3-stop` 需研究者本人指示）。
- 預檢升級：使用者帳號設有外部 MCP 伺服器時，真實案例套件不會啟動（合成案例套件仍只警告）。
- `verify_derived_chain` 的「其餘內容區塊與原 bundle 相同」以欄位路徑比對，`descriptor_changes[*].path` 與 `criteria_registration` 之外的任何差異都算違規；它只輸出代碼與計數。
- 沒有修改：公式、量表、權重、排序政策、代理權限、語意 QC、v3 規則內容、`cases.py`、`intake/`。
