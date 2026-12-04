# build16 補充登記 1：B1 G2 受控修訂（兩項反證移除）

2026-12-04（**執行前登記**）｜DEVELOPMENT｜`allow_formal_run=false`｜決定紀錄 RD-R3-B16-G2-20261204

研究者回覆逐字見 `researcher_g2_revision_20261202/proposal_c8_c10/BUILD16_G2_DECISIONS_VERBATIM_20261204.txt`。使用者說「照建議處理下一步」；因為前一份報告只列選項、沒有建議，Claude Code 以選項提問，使用者選擇：
1. **B1 G2：** 受控修訂兩項反證。
2. **O-B16-2：** 維持現行規則。build16 不改；記為下一版候選規則的待議事項。
3. **O-B16-1：** 下一版引擎再整理。現在不改。

## 1. 執行步驟

1. **影子檢查：** 先把 B1 run 複製到暫存區，從複本開 `pilot-fork` 沙盒，在沙盒執行同一個決定。確認：
   - 引擎接受決定；
   - 修訂範圍；
   - 封包裡沒有 8 位以上連續數字；
   - verify-run 正常；
   - 原 run 雜湊不變。
2. **轉錄研究者決定：** 對 `REQ-G2-20261204T013623-0b06b4` 執行 `request_revision`（stage2），只點名兩項：
   - `R3_COUNTEREVIDENCE_REMOVED` DR09（E06）；
   - `R3_COUNTEREVIDENCE_REMOVED` DR10（E03）。

   記錄方式：
   - 人方工具 `relay`，角色 `researcher`，reviewer_id `researcher-relayed-in-chat`，管道 `claude_code_transcription`；
   - 指示檔是上述逐字檔，接收時間 2026-12-04T01:51:46Z（逐字檔存檔時間）；
   - 理由檔 `G2_DIRECTIONS_RATIONALE.txt`；
   - 引擎用套件自帶的 0.29.1 副本（`--engine-root`）。

   這不是模擬決定，也不是 C-10c 確認。
3. **驅動 B1：** 照原驅動方式，到下一個人方決定或停止為止。
4. **回到 G2 時：** 照 `DECISION_POLICY.md` 第 5 節：
   - C-10c 仍開啟 → 模擬 `pause`；
   - 新的可豁免 QC 證據忠實發現 → 第 5 節的「點名修訂一次」已在本 G2 用過，所以 `pause`；
   - 範圍擴大 → `pause`；
   - 不可豁免議題在預算用完或 D04 停止後交人 → `pause`；
   - 不接受、不豁免、不延長預算、不執行 `retry-semantic-qc`。
5. **停止後：** 照原則產生 `IN_PROGRESS` 診斷副本、快照、觀察，並寫報告補充。

## 2. 不變的部分

- `DECISION_POLICY.md` 的規則不變；
- O-B16-2：v1 的屋頂配對點名規則照現行；
- O-B16-1：引擎不改，仍是 0.29.1；
- build15 不寫入。

`allow_formal_run=false`。
