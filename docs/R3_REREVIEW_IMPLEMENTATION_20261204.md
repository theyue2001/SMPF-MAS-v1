# O-P3-02 受治理的強制重審：實作說明（RD-R3-REREVIEW-20261204）

2026-12-04｜DEVELOPMENT｜`allow_formal_run=false`｜分支 `dev/r3-impl-rereview`（自 `bf22ff5`）｜**未改 `ENGINE_VERSION`**（整合者統一升版，規格建議 0.30.0）

依據：研究者 2026-12-04 的指示（逐字檔 `DIRECTIONS_VERBATIM.txt` §6）——「Adopt S3 D-1 through D-9 recommendations, with a candidate re-review limit of N=2 per DR and review category」、「Ensure DR revisions cannot silently clear historical safety blocks」、「Synchronize X05 and website schema upgrades」；規格：S3 `S3_O-P3-02_受治理強制重審_最終核准規格.md`。

沒有改：公式、量表、權重、排序政策、代理權限、v3 規則內容與代碼、預算、核心準則。沒有做 v4。測試只用合成 fixture，沒有受訪者資料。

## 1. 修掉的洞

| 洞（S3 §2） | 現在 |
|---|---|
| block → 普通 pass → 人方 `request_revision` → G4 重檢取「最後一筆」＝pass → run 完成、匯出 complete | 普通 pass 在 block 之後被拒收（RR-03）；G4 與 `states()` 讀**紀錄鏈**，不是最後一筆；就算一筆舊式的普通 pass 被直接寫進記憶庫，它也不具效力（`ineffective`），block 仍在 |
| A stopped（`safety_review_block`）之後仍可新增 pass，發布紀錄「blocked」卻帶「passed」列 | 終態 run（completed／stopped／failed）拒收任何審查紀錄（RR-13）；A 的重審依 D-6(a)：拒收，要解除須新 run |
| X05／匯出只剩最後一筆，被蓋掉的 block 看不到 | X05 `mandatory_reviews[]` 加 `history`（該（DR、類別）**全部**紀錄，含被取代與無效者）；xlsx、PDF 顯示歷程 |
| DR 文字修訂後，新一筆審查靜默蓋掉舊文字的 block | 文字雜湊改變 → `stale`；新文字的首次審查若其前身被 block 且無人解除，須回應 block 的理由（RR-06）、不得 SIMULATED（RR-07）、異人須註明已通知原 blocker（RR-17），引擎自行標 `clears_block_of` 與 `change_basis: [dr_text_changed]`（雜湊比對，不採自填）；舊 block 留在 `history` |

## 2. 紀錄（`human/safety_reviews`，只增不刪）

既有欄位不變；新增（皆選填，舊紀錄沒有）：

| 欄位 | 適用 | 說明 |
|---|---|---|
| `record_type` | 全部 | `review`（首次、變嚴格）｜`re_review`（block 之後）；缺漏視為 `review` |
| `record_kind` | 全部 | `PERSON`｜`SIMULATED`｜`TEST_FIXTURE`；未明示時由角色與 ID 推定（`simulated_*` 角色→SIMULATED；保留測試 ID `TEST-*`／`SYNTHETIC*`→TEST_FIXTURE；其餘 PERSON）；舊紀錄匯出為 `unknown_legacy`（舊的模擬紀錄為 SIMULATED） |
| `supersedes_id` | `re_review`、pass 之後的 block | 被取代的、目前有效的最新紀錄的 `review_id` |
| `blocked_dr_item_hash` | `re_review` | block 當時的 DR 文字雜湊（引擎填） |
| `change_basis` | 解除 | 引擎填 `dr_text_changed`；自填 `new_evidence_refs`、`design_change_ref`、`reviewer_reconsideration` |
| `new_evidence_refs` / `design_change_ref` | 解除 | 依據本身 |
| `addresses_block_reason` | 解除、重審 block | 逐點回應原 block 理由 |
| `clears_block_of` | 文字修訂後的首次審查 | `{review_id, dr_item_hash}`：它回應的、先前文字的 block（引擎填） |
| `original_blocker_notified` | 異人解除（D-1） | 布林 |
| `designation`、`reviewer_designation_ref`、`countersign_ref` | FORMAL（D-2、D-3） | DEVELOPMENT 標 `designation: none` |
| `label` | TEST_FIXTURE | `ENGINEERING TEST ONLY: not a review by any person` |

## 3. 狀態機（以（DR、類別）為單位）

```
PENDING ─ review ─► PASS ─────────────┐
                 ├► CONDITIONAL ──────┤ ── review(block, supersedes_id) ──► BLOCK   （變嚴格，不需重審）
                 └► BLOCK
BLOCK ── re_review(pass|conditional)，§4 條件全成立 ─► CLEARED_BY_RE_REVIEW（status pass／conditional，basis cleared_by_re_review）
BLOCK ── re_review(block)                          ─► BLOCK_CONFIRMED（status block，block_confirmed）
BLOCK ── review(pass|conditional|block)（普通）      ─► 拒收（RR-03），狀態不變
任何狀態 ── DR 文字雜湊改變 ─► STALE ─ 新文字的首次審查（先前文字的 block 未解除者：須回應，basis cleared_by_text_change）
```

`states()` 的列：既有欄位（`status` 仍是 `pass`／`conditional`／`block`／`pending`／`stale`，既有消費者不受影響）加 `basis`（`review`、`cleared_by_re_review`、`block_confirmed`、`cleared_by_text_change`、`none`）、`record_type`、`record_kind`、`block_confirmed`、`cleared_block`、`prior_block_uncleared`、`rereview_count`、`ineffective`、`history`。

## 4. 解除 block 的條件與拒收規則

`re_review`（pass／conditional）須全部成立：目前有效的最新紀錄是 block 且為同一文字（RR-01、RR-02、RR-10）；非 SIMULATED（RR-07）；`record_kind` 與角色相符（RR-16）；非保留測試 ID 冒充 PERSON（RR-09）；TEST_FIXTURE 只在工程測試 run（RR-08）；回應原理由（RR-06）；依據：`new_evidence_refs` 非空或 `design_change_ref` 非空（D-7 預設：`reviewer_reconsideration` 單獨不被接受，RR-18；設定 `safety_rereview_allow_reconsideration: true` 才接受）；原 blocker 本人須有依據（RR-05），異人須 `--original-blocker-notified`（D-1，RR-17）；FORMAL 另需 `designation_ref` 與 `countersign_ref`（RR-04）；次數未達上限（RR-15）。

| 編號 | 實作位置 | 備註 |
|---|---|---|
| RR-01 | `safety_review.check_record` | 沒有 block 可取代 |
| RR-02 | 同上 | `supersedes_id` 必須是目前有效的最新紀錄（鏈） |
| RR-03 | 同上 | block 之後的普通 review（含再一筆 block）拒收 |
| RR-04 | 同上 | FORMAL：缺 `reviewer_designation_ref`；設定有 `designated_reviewers` 清單時 ID 須在清單；解除缺 `countersign_ref` |
| RR-05 | 同上 | 原 blocker 本人、無依據 |
| RR-06 | 同上 | 理由、回應、依據缺任一；文字修訂後的解除也要回應 |
| RR-07 | 同上 | SIMULATED 解除 block（任何模式；0.23.4 的收緊，D-4） |
| RR-08 | 同上 | TEST_FIXTURE 只限 synthetic 案例＋工程測試設定 |
| RR-09 | 同上 | 保留測試 ID 不得為 PERSON |
| RR-10 | 同上 | `re_review` 綁的 block 屬於舊文字：須新的首次審查 |
| RR-11 | 同上 | 標籤不存在（既有行為，加代碼） |
| RR-12 | `cli.refuse_in_package_session` | 既有行為（SystemExit），無代碼字樣 |
| RR-13 | `check_record` | 終態 run；CLI 傳入 A 的狀態檔與 B1 的 `workflow/state` |
| RR-14 | 同上 | pass／conditional 之後的 block 須 `supersedes_id` |
| RR-15 | 同上 | 每（DR、類別）與目前 DR 文字，`re_review` 最多 N 筆，預設 2（`safety_rereview_limit`）；DR 文字修訂後重新起算（那是另一條路：重新審查） |
| RR-16 | 同上 | `record_kind` 與角色／授權不符 |
| RR-17 | 同上 | 擴充（實作 D-1：異人須註明已通知原 blocker） |
| RR-18 | 同上 | 擴充（實作 D-7：單獨的審查者改變判斷不被接受） |

拒收時寫 `safety_review_refused`（`refusal_codes` 為新增欄位），CLI 訊息 `refused [RR-xx, ...]: ...`。

## 5. B1 的 G4、A、預算

- B1：`MASRun.advance()` 先呼叫 `_supersede_g4_safety_requests`：G4 的開啟請求若含已不成立的 `R3_SAFETY_REVIEW_BLOCK`（有效的 re_review 解除了它），該請求標 `withdrawn`（`withdrawn.reason: superseded_by_re_review`、`kind: safety_re_review`、`superseded_by_review_ids`）——不是接受、不是豁免——寫 `safety_re_review_revalidation` 事件，隨即由迴圈重檢 G4（照常記 `gate_revalidation`）。re_review 仍為 block：請求維持，寫 `safety_review_block_confirmed`。
- A：遇 block 即終止（不變）；終止後任何審查被拒（RR-13）。
- 預算：重審不耗用 G2 預算、run 預算、`concern_human`（`domain_retries` 不變，測試驗證）。

## 6. X05 與匯出的加性變動

X05 `release.mandatory_reviews[]` 既有 9 個欄位不變；新增選填欄位：`record_type`、`record_kind`、`basis`、`block_confirmed`、`cleared_block_review_id`、`rereview_count`、`prior_block_review_id`、`history[]`（`review_id, record_type, record_kind, outcome, supersedes_id, reviewer_id, reviewer_role, dr_item_hash, change_basis[], recorded_at`）。`release` 新增選填 `mandatory_review_summary`（`cleared_blocks, confirmed_blocks, test_fixture_records, simulated_records, records_total`）與 `contains_review_test_fixture`。`note` 在含測試紀錄時加「ENGINEERING TEST ONLY」。引擎端 schema（`smpf_mas/schemas/r3x05_sealed_results.schema.json`）已同步加入這些欄位，`schema_version` 字串**未改**（整合者與網站一起升到 `R3-ext-0.3-draft`）。

**給整合與網站線：** 網站 `resources/schemas/x05_sealed_results.schema.json` 對 `release` 與 `mandatory_reviews[]` 都是 `additionalProperties:false`，新欄位必須同步；舊結構（無任何新欄位）仍可通過引擎 schema（測試驗證）。`history[].reviewer_id` 是新揭露的欄位（既有 X05 只有 `reviewer_role`）：這是研究團隊的覆核者代號，不是受訪者資料。

其他 schema：`human_request.schema.json` 的 `withdrawn.kind` 加 `safety_re_review`、加 `superseded_by_review_ids`。

匯出：xlsx「R3發布狀態」表的覆核列加種類／依據標示與「強制覆核歷程」子表、ENGINEERING TEST ONLY 紅字；PDF 加歷程列與標示；舊的「強制設計審查」分頁（v0.10.9 流程）在 R3 run 以 R3 發布紀錄顯示狀態、結果與覆核者，不再顯示與 X05 矛盾的「待審查」（O-S3-03；只改呈現欄位，`state` 與其他欄位不動）。

## 7. 測試

`tests/test_r3_safety_rereview.py`（18 項，其中 `RuleUnits` 7 項為純規則檢查）：

| 測試 | 內容（S3 §5 編號） |
|---|---|
| `test_01` | #1 block→普通 pass／conditional 拒收（RR-03），狀態不變，沒有附加紀錄 |
| `test_02` | #2 **block→普通 pass→request_revision 不能完成**（0.29.2 上會完成） |
| `test_02b` | 紀錄鏈：直接寫入記憶庫的舊式普通 pass 無效，block 仍在 |
| `test_03` | #11 stopped 的 A 拒收普通與重審（RR-13），發布紀錄一致（皆 block） |
| `test_04` | #3 #4 #5 #6 #8：RR-02、RR-06、RR-05、RR-18、RR-17、RR-07、RR-09、RR-16、RR-11；拒收後沒有儲存 |
| `test_05` | #16 變嚴格：pass 之後 block 缺 `supersedes_id` 拒收（RR-14），帶了就成功 |
| `test_06` | #12 #14：re_review 解除 block；舊請求 superseded、G4 重檢、不耗預算、日誌鏈通過；X05 history、`cleared_blocks=1`、schema 通過、舊結構仍通過；xlsx／PDF 顯示歷程；O-S3-03 |
| `test_07` | #13 重審仍 block（BLOCK_CONFIRMED）請求維持；N=2：第三筆 RR-15；取代舊 block 拒收（RR-02） |
| `test_08` | #15 只增不刪：前一版紀錄不變；`verify-run` 偵測被覆寫的紀錄 |
| `test_09` | #17 TEST_FIXTURE 解除：標籤、`contains_review_test_fixture`、X05 note、xlsx、PDF |
| `test_10` | **DR 文字修訂不靜默清除 block**（端到端：改 DR02 文字→stale→先前 block 仍在 history→不回應拒收→回應後 `cleared_by_text_change`→完成→X05 歷程） |
| `RuleUnits` | #7（真實案例的 TEST_FIXTURE，RR-08）、#9（RR-10）、#10（FORMAL RR-04）、RR-01、RR-13、RR-15（設定上限）、文字修訂首次審查規則與狀態 |

既有測試調整：`tests/test_p3_v3_downstream.py::test_v07`——block 之後的普通 pass 現在被拒（RR-03），測試改為斷言拒收且 block 請求仍開。

## 8. 與規格的差異、限制、未涵蓋

1. **工程測試 run 的判定：** 規格寫 `engineering_test: true`；引擎既有的合成工程設定帶的是 `synthetic_test_only: true`，兩者都被視為工程測試設定（且案例須為 synthetic）。
2. **RR-17、RR-18 是 D-1、D-7 的擴充編碼**，不在原 16 條內。
3. **`new_evidence_refs`／`design_change_ref` 只檢查非空**，沒有核對 Evidence ID 是否屬於該 run（限制；不涵蓋）。
4. **`dr_text_changed` 不在 `re_review` 的依據裡：** 文字改變後 `re_review` 依 RR-10 拒收，路徑是新文字的首次審查（引擎自動標記並要求回應）；這是規格 §3.3、§5 #9 與 D-7 的一致讀法。
5. **G4 議題 `content` 現在含該對的 `history`**，所以議題 id 會隨歷程改變（內容綁定的本意）。
6. 規格 §3.5.1 的「`gate_revalidation`（原因 `safety_re_review`）」實作為：新事件 `safety_re_review_revalidation`（含原因）＋ `_run_gate` 照常寫的 `gate_revalidation`。
7. 終態 run 拒收**所有**類型的審查（含 block），不只普通審查；完成後才發現的風險須新 run 或新審查流程（不涵蓋）。
8. **未涵蓋：** 合格審查者名單的內容（引擎只比對 `designated_reviewers`）、正式案例、網站審查畫面、網站 schema 與 `Importer.php`（另一條線）、`request_revision` 在 G1–G3 對強制審查是否有出口（強制審查只在 G4 判定，未測）、真實代理與真人審查。

## 9. 改動的檔案（供整合者估衝突）

`smpf_mas/safety_review.py`（重寫大部分）、`smpf_mas/cli.py`（`cmd_safety_review`、parser）、`smpf_mas/workflow.py`（`advance()` 與新方法 `_supersede_g4_safety_requests`）、`smpf_mas/agents/quality.py`（G4 的強制審查議題文字）、`smpf_mas/r3_lifecycle.py`（`release()` 加欄位）、`smpf_mas/r3_export.py`（X05 欄位、兩個 helper）、`smpf_mas/exports/xlsx_r3.py`、`smpf_mas/exports/pdf_r3.py`、`smpf_mas/exports/v0109.py`、`smpf_mas/schemas/r3x05_sealed_results.schema.json`（**與排名驗證線的 X05 schema 變動最可能衝突：兩邊都加 `release` 下的屬性**）、`smpf_mas/schemas/human_request.schema.json`、`tests/test_r3_safety_rereview.py`（新）、`tests/test_p3_v3_downstream.py`（V07 一處）、本文件。
