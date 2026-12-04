# 對話啟動範本：處理真實案例之前的授權核實檢查（R-P5，INC-20261204-01）

> 流程措施。**每次**準備處理真實案例（TEST_G_INTERVIEW15 或任何真實訪談資料）之前，先在這份紀錄中貼出下列檢查的結果。結果不是 `AUTHORIZATION_VERIFIED` 就停止，不處理、不讀證據文字、不叫子代理。

## 1. 執行（原樣貼出輸出）

```
python3 tools/guards/authorization_check.py --record configs/real_case_authorization_record.json --root <授權原話檔所在資料夾>
```

| 項目 | 結果（貼上） |
|---|---|
| 退出碼 | |
| 輸出行（必須是 `AUTHORIZATION_VERIFIED`） | |
| 日期時間 | |

## 2. 停止條件（任一成立就不得處理真實案例）

- 輸出不是 `AUTHORIZATION_VERIFIED`（含 `SYNTHETIC_ONLY_OK`、`AUTHORIZATION_NOT_VERIFIED`、檔案不存在）。
- 紀錄中的簽署者角色不是 `researcher`，或任何簽署日期為空。
- 本次工作要送出的資料範圍超出 A2 授權原話所載範圍。
- 受限放行核准登錄（若已實作）沒有本案例的有效核准。

## 3. 其他每次必做

- 先確認證據讀取守門（`tools/guards/evidence_read_guard.py`）已在本專案生效（見 `docs/R3_PREVENTIVE_CONTROLS_20261204.md` §3 的自我檢查）。
- 處理過程只輸出計數、雜湊與 Evidence ID；任何會碰到證據檔的驗證腳本，一律以 `tools/guards/output_gate.py -- <指令>` 包裝。
- 不確定時，停止並詢問研究者。這份範本不是授權，也不替研究者判斷授權是否足夠。
