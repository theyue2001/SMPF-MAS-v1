# ENG-B13-01：v2 子面向的 `r3_text_map` 被 G1-01 拒收（引擎 0.27.0）

2026-12-03｜DEVELOPMENT｜`allow_formal_run=false`｜發現於 build13 B1 實跑｜修正於引擎 0.27.1

## 1. 現象

B1（`RUN-20261203T033438-be33e3`）在 G1 停下，請求 `REQ-G1-20261203T034046-85280c`。議題包括：

- `UR_SUBASPECT_INVALID`：UR02、UR10、UR11，訊息都是「sub_aspects[i] must have exactly ('aspect_id', 'text', 'support_type', 'evidence_ids') (missing [], unknown ['r3_text_map'])」。
- `SEMANTIC_QC_NOT_PERFORMED`：語意 QC 從未執行。

需求結構化代理在第 3 次答案中回報了這個矛盾：修訂說明要它拿掉子面向的 `r3_text_map`，封包的輸出結構卻要求它。

## 2. 原因

- **v2 封包的輸出結構**（`backends.gov2_packet`）要求每個子面向都帶 `r3_text_map`（R-8、C1／C2）。
- **v0.10.7 的 G1-01 檢查**（`rules_v0107.subaspect_problems`）只准子面向有四個欄位，0.27.0 沒有替 v2 放寬。
- **結果：**
  - 任何 B1 的 v2 輸出，只要有子面向就一定被退回，代理怎麼答都不行；
  - G1 的兩次自動退回都用在這裡；
  - 確定性檢查會退回時 QC 不跑，所以語意 QC 一直沒有執行。
- **不可豁免：** `UR_SUBASPECT_INVALID` 不可豁免，所以 B1 在 0.27.0 下不可能通過 G1。

**A 不受影響：** A 的檢查走 `r3_audit.g1_findings`（`baseline.py`），不執行這條 G1-01 子面向檢查。A 的 UR11 子面向也帶 `r3_text_map`，沒有被擋。所以這個缺陷只造成 B1 單方面受阻，是 A／B1 之間的不對等。

**測試為什麼沒抓到：** 0.27.0 的 v2 流程測試，合成答案沒有子面向。

## 3. 對 build13 的處理（不回頭修改）

- **B1：** 依事前原則，模擬決定 `pause`。
  - 角色 `simulated_researcher`，逐字引用 `person_side/AUTHORIZATION_QUOTE.txt`，接收時間 2026-12-03T02:41:25Z。
  - 沒有 accept：沒有 v2 證據忠實檢核就不過閘。
  - 沒有 request_revision：退回只會在同一個矛盾上消耗修訂預算。
  - 其餘議題照實保留。
- **匯出：** 引擎規定進行中的 run 不能匯出，只有完成，或由研究者本人 `r3-stop` 後才能匯出。所以 B1 沒有合法匯出，也沒有 X05。研究者沒有指示停止這個 run，本工作階段不代為停止。
- **快照：** `snapshots/B1_B1_G1_paused_ENG-B13-01`。
- **A：** 已在第一階段依規則停止（`d04_budget`），合法匯出與 X05 都已完成。

## 4. 修正（引擎 0.27.1）

- `r3_v2.SUBASPECT_V2_FIELDS = ("r3_text_map",)`，以及 `r3_v2.subaspect_extra(config)`：只有 v2 回傳這個欄位，v0／v1 回傳空值。
- `rules_v0107.subaspect_problems(..., extra_fields=())` 與 `g1_findings(..., subaspect_extra=())`：
  - v2 run 准許子面向多帶 `r3_text_map`，但不要求；有沒有、內容對不對，由 v2 的對應規則（`map_findings`）檢查；
  - 其他未知欄位照樣拒收；
  - v0／v1 的檢查與訊息完全不變。
- **呼叫端：** `agents/quality.py` 的 G1 檢查，以及 G1 裁決預覽（`adjudication.precheck`，由 `workflow.py` 傳入）。
- **沒有改動：** 公式、量表、權重、排序政策、代理權限，以及任何閘門的放行條件。

## 5. 回歸測試

`tests/test_r3_gov_v2_flows.py::SubAspectTextMapENGB1301`：

| 測試 | 內容 | 0.27.0 | 0.27.1 |
|---|---|---|---|
| `test_unit_extra_field_only_where_given` | v1 仍拒收 `r3_text_map`，訊息不變；v2 接受；v2 仍拒收其他欄位 | 錯誤（沒有 `subaspect_extra`） | 通過 |
| `test_b1_sub_aspects_with_text_maps_reach_semantic_qc` | B1 的 v2 輸出帶兩個子面向與各自的 text map，G1 沒有 `UR_SUBASPECT_INVALID`，語意 QC 有執行，且評估項目含子面向片段 | 失敗：`UR_SUBASPECT_INVALID` 與 `SEMANTIC_QC_NOT_PERFORMED`，和實跑相同 | 通過 |
