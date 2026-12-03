# R3 候選規則 v3 實作說明（D-17 合併審閱的落實）

2026-12-03｜DEVELOPMENT｜`allow_formal_run=false`｜引擎 0.29.0｜決定紀錄 RD-R3-D17-20261203

**研究者回覆：**「OTHER 選 (a)，D-17 照建議」。逐字見 `pilot_testing/R3_C_SEMANTIC_LIVE_20261130/researcher_g2_revision_20261202/proposal_c8_c10/D17_OTHER_DECISIONS_VERBATIM_20261203.txt`。審閱稿是 `docs/R3_D17_V2_RULES_CONSOLIDATED_REVIEW_20261203.md`。

**沒有改動：** 公式、量表、權重、排序政策、代理權限、D-19 與各項預算。也沒有建新的 build。

---

## 1. 做法：新的規則集 v3，v2 保持原樣

| | 內容 |
|---|---|
| 啟用方式 | 設定 `r3_ruleset: "v3"`。v3 保留 v1、v2 的全部規則，再加上本文件第 2 節的修正與改進 |
| 規則集代號 | `R3-CANDIDATE-RULES-v3`，會寫進 X05、閘門報告與自我檢核紀錄 |
| 封包 | 標籤是 `+GOV1+GOV2+GOV3`；代理規則在 v2 的規則之後附加 `smpf_mas/prompts/rules_r3_gov_v3.md`，A 與 B1 對同一任務收到逐字相同的內容 |
| 為什麼不直接改 v2 | build13～build14 用 v2 跑過。v2 保持原樣，這些 run 的封包、提示與判定才能對照；X05 也能清楚分辨 v2 與 v3 的結果。歷史套件各自帶著引擎副本，原本就能重現 |

v2 的兩個缺陷在 v2 下照舊存在：`tests/test_r3_v2_review_findings.py` 的預期失敗保留，記錄 build13～build14 實際跑的行為。修正版在 v3，相同的案例在 `tests/test_r3_v3.py` 中通過。

## 2. 逐項落實

| 編號 | 審閱稿建議 | v3 的實作 |
|---|---|---|
| **D17-D1**（C3、I-5） | 先前判為沒有證據支持的主張，逐條列進下一次的判讀項目 | • 主張的文字還在：沿用 v2 的檢查，維持未清除。<br>• 文字已經不在：產生判讀項目 `prior_claim:<UR>#<代碼>`，附原主張、原引用與目前的片段。檢核者回答 still_asserted（換了說法也算）、removed 或 now_supported。<br>• still_asserted 或尚未判讀：維持 `R3_UR_CLAIM_UNSUPPORTED`，不可豁免，研究者也不能確認。<br>• now_supported：必須點名目前的片段，而且該片段引用新的授權證據、判讀為 supports；否則不清除。 |
| **P-1** | inferred 片段判讀合理性 | 每個 inferred 片段產生 `inference:<UR>#<i>`，答 reasonable 或 not_reasonable。not_reasonable 記為 `R3_UR_CLAIM_PARTIALLY_SUPPORTED`，也就是要縮窄文字，不可豁免 |
| **D17-D2**（E6、I-8） | 以 `coverage_effect` 判讀取代沒有效果的 need_effect | 重新設計出口中，若需求滿足度下降的 DR 不是該 UR 唯一的支撐，就產生 `coverage_effect:<UR>`（答 full 或 partial）。答 partial 或沒有回答，而覆蓋紀錄仍是 full 時，E6 不成立，出口不給。單一 DR 支撐的規則不變 |
| **P-2** | 跨版本支撐 DR 減少時判讀覆蓋 | 與前一版比較：核心 UR 的覆蓋仍記 full，但支撐 DR 減少，或某個支撐 DR 宣告的滿足度下降時，產生同一種 `coverage_effect:<UR>` 項目。未判讀或判為 partial，記 `R3_COVERAGE_CORE_PARTIAL`，沿用現有代碼與升級方式（B1 交人，A 依 R-A1 屬 T3、會停止） |
| **P-3**（I-9） | 移除能力的檢查擴大到全部 DR 與換了說法的版本 | 確定性檢查改為比對**全部 DR** 的需求文字、系統行為、觸發情境、規格項目與驗證條件，結構化項目也要從全部 DR 消失。檢核者提問改為：只有在沒有任何 DR 以任何說法仍提供該能力時才確認，並說明查了哪裡。強制標籤一律不減少，規定不變 |
| **P-4** | 跨版本保留反面證據 | 比較前一版與這一版，涵蓋 UR 的反面證據連結、DR 的反面證據連結、`r3_justification` 與假設的 `counterevidence_ids`，以及 DR 衝突紀錄。該對象還在、但反面證據不見了：產生 `counterevidence_removed:<對象>/<E>`。<br>修訂紀錄要寫理由，需同時提到對象與 Evidence ID；檢核者答 justified 或 not_justified。<br>沒有理由、尚未判讀或判為 not_justified，記新代碼 `R3_COUNTEREVIDENCE_REMOVED`：退回，屬證據忠實類，不可豁免，研究者也不能確認。反面證據從連結移到同一 DR 的假設裡，不算移除 |
| **OTHER (a)** | OTHER 歸 T6，同時規定 OTHER 不得用於證據、核心、安全或隱私問題 | 代理規則寫在 v3 的 `semantic_qc` 與 `self_check` 兩節。R-A1 的分級中，OTHER 只在 v3 run 歸 T6；v1、v2 的代理沒有看過這條規定，所以照舊阻擋 |

**兩個前一版的來源：** A 與 B1 的修訂版都帶 `r3_revision_scope.base_ref`，P-2 與 P-4 就跟這一版比較。整份重新產生的輸出（例如第一階段被退回後重跑的第二階段）沒有前一版，就不做跨版本比較。

**R-A1 的分級新增一項：** `R3_COUNTEREVIDENCE_REMOVED` 屬 T2（證據忠實）。

## 3. 代理規則（`rules_r3_gov_v3.md`，照審閱稿第 2 節）

| 節 | 補上的內容 |
|---|---|
| common | 沒有證據支持的主張，換了說法仍然不被支持；反面證據不得無聲移除 |
| structure_needs | inferred 片段會被判讀合理性；不合理時要縮窄（P-1） |
| revise_needs | 換句話說也清不掉；移除 UR 的反面證據要在 revision_log 寫理由（P-4） |
| translate_qfd | 「確實移除」指不再有任何 DR 以任何說法描述該能力（P-3）；DR 滿足度下降、且與其他 DR 共同支撐某個 UR 時，要記錄覆蓋 |
| revise_requirements | 移除 DR 或衝突紀錄的反面證據要寫理由（P-4）；不得在沒有記錄覆蓋的情況下減少核心 UR 的支撐 |
| semantic_qc | 四種新判讀項目的回答方式；移除能力的檢查範圍（P-3）；OTHER 的限制 |
| self_check | 與 semantic_qc 相同的判讀，以及 OTHER 的限制 |

## 4. 工程詮釋 I-1～I-13（照審閱稿第 3 節）

| # | v3 的狀態 |
|---|---|
| I-1～I-4 | 保留 |
| **I-5** | **已修改：** 主張先用字串追蹤；文字消失後，改由檢核者用 `prior_claim` 判讀是否仍以其他說法存在（D17-D1） |
| I-6、I-7 | 保留 |
| **I-8** | **已修改：** 多個 DR 支撐時，由 `coverage_effect` 判讀決定 E6；need_effect 只作說明，不再當作 E6 的依據（D17-D2） |
| **I-9** | **已擴大：** 「關鍵片段」仍指 4 字以上的子句，但比對範圍擴大到全部 DR 的所有設計元素（P-3） |
| I-10～I-13 | 保留 |

## 5. 測試

| 檔案 | 內容 |
|---|---|
| `tests/test_r3_v3.py`（19 項） | 規則集與封包（v2 封包不含 v3 文字，v3 的輸出格式多四份清單，A 與 B1 相同）；D17-D1 換句話說；P-1；D17-D2 的 E6；P-2；P-3 能力移到其他 DR；P-4 的理由與判讀；B1 在 G1 收到 v3 判讀項目，not_reasonable 成為不可豁免的議題；A 以 v3 跑完全程 |
| `tests/test_r3_a_handover.py`（10 項） | 加上：OTHER 在 v2 照舊停止，在 v3 帶限制交棒 |
| `tests/test_r3_v2_review_findings.py` | v2 的預期失敗保留（記錄 build13～build14 的行為） |

## 6. 限制（照實說明）

- 新的判讀項目都由檢核者回答：B1 是獨立 QC，A 是自我檢核（P1）。A 的判讀不獨立，這是設計上的差異，照實記錄。
- `prior_claim` 只在原主張的字串消失時才問。字串還在時，確定性檢查已經保持未清除，不必再問。
- P-2、P-4 只和直接的前一版比較，不追溯更早的版本。
- 以上都只在合成案例與單元層級驗證過。真實代理會不會正確回答這些判讀，要等下一個 build 才看得到。
