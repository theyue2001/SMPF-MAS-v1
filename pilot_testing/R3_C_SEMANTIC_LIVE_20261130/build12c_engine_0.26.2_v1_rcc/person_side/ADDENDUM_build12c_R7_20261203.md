# 補充登記：build12c B1 依研究者 R-6～R-9 繼續（第一階段證據忠實度修正、G2 控制式修訂）

2026-12-03（**對原 run 做任何寫入之前登記**）｜DEVELOPMENT｜`allow_formal_run=false`｜決定紀錄 RD-R3-B12C-R7-20261203

研究者決定：R-6 選 (c)、R-7 選 (a)、R-8 選 (a)、R-9 選 (b)；C-10c 確認全部延後。逐字見 `researcher_g2_revision_20261202/proposal_c8_c10/BUILD12C_R7_DECISIONS_VERBATIM_20261203.txt`。

本登記只處理 build12c 的 B1 run（`RUN-20261202T085404-669925`）。A 已停止，不動。不建新套件，不改引擎；套件密封的引擎 0.26.2 與 `R3-CANDIDATE-RULES-v1` 不變。D-22／R-8 的規則只寫進 v2 規劃文件，這個 run 不實作。

## 0. 影子檢查（已完成，對原 run 沒有寫入）

方式：
- 把原 run 複製到暫存區。
- 用 `pilot-fork` 從**複本**開出沙盒，控制面重新編號，稽核鏡像放在暫存區。
- 在沙盒上執行與第 1 節相同的決定。

結果：
- **引擎接受。** 階段回到 stage1，G1 核准標示為 superseded，G2 治理紀錄記下這次人方退回，C-8 預算未超過。
- **重跑範圍：** 第一階段整段重跑，先情境分析代理，再需求結構化代理。
- **退回附註有傳到：** 情境分析代理的封包帶有退回附註，共 15 條。
- **舊輸出不會給代理：** 從 G2 退回第一階段時，代理拿不到原本的輸出（引擎只有同階段、有範圍綁定的退回才附 `previous_output`）。
- **verify-run：** ok。
- **原 run 未變：** 34 個檔案的雜湊在影子檢查前後相同。

因為代理拿不到原本的輸出，研究者的「Preserve all unaffected requirements」只能靠附註傳達，做法見第 1 節的 payload。

## 1. 退回第一階段（研究者的決定，轉錄）

| 項目 | 內容 |
|---|---|
| 工具 | `tools/r3_semantic_person.py relay` |
| 記錄方式 | `reviewer_role researcher`、`reviewer_id researcher-relayed-in-chat`、管道 `claude_code_transcription`；不是 SIMULATED，也不用研究者姓名 |
| 決定 | 對 `REQ-G2-20261202T090544-ea4613`（目前暫停）`request_revision`，`--target-stage stage1` |
| 點名議題 | `9b0343a6aaa36161`（R3_COVERAGE_CORE_PARTIAL:UR04）、`42c6d4766a12219f`（DR04 的 EVIDENCE_DOES_NOT_SUPPORT，內容指向 UR04 的「找到衣物」） |
| 理由 | `build12c…/person_side/r7_20261203/RATIONALE_stage1_return.txt`：逐字引用研究者第一優先的五條代理相關指示，另附一句標明為轉錄者的事實說明。不含 8 位以上連續數字（外送防護） |
| payload.notes | `PAYLOAD_stage1_return.json`，每條都標明「Transcriber's attachment (Claude Code), not the researcher's words」，內容見下 |

payload.notes 的內容：
- G1 核准的第一階段輸出（needs v2、context analysis v1），只作參考。
- UR04 以外的 UR：照列 ID、文字、證據、分類、支持類型、核心判定。
- UR04：只列舊文字與證據，**刻意不列舊的核心判定**，以符合「without forcing a predetermined result」。

## 2. 第一階段重跑與 G1 重驗

用 `r3_semantic_live.py drive --cond B1` 派發，套件內的協調工作階段只派發代理，不做任何決定。G1 請求出現後，由轉錄者比較新舊 UR，並照下列原則作模擬決定（`simulated_researcher`，沿用 `DECISION_POLICY.md`）：

1. 不可豁免議題：照 `DECISION_POLICY.md` 處理。
2. **證據忠實度議題不納入整批 accept**（研究者：「Do not … blanket-accept evidence-related issues」）。以下情況先模擬 `request_revision` 一次：
   - UR 的文字或支持類型被語意 QC 指為證據不支持，例如 `SEMANTIC_QC_EVIDENCE_DOES_NOT_SUPPORT`、`SEMANTIC_QC_RESEARCHER_INFERENCE_AS_USER_VOICE`，或其他指出 UR 超出證據的發現；
   - UR04 以外的 UR 有實質變更，又沒有寫出證據上的理由。實質變更指文字變更不屬於 format_only、證據 ID、分類、支持類型或核心判定改變，或 UR 被新增、刪除、重新編號。

   退回方式：
   - 有可點名的議題時，點名這些議題（引擎會綁定範圍，代理會拿到自己的輸出）；
   - 沒有可點名的議題時，不點名退回，並再次附上第 1 節的參考清單。

   退回後仍有這類議題：`pause`，交研究者。
3. 只剩可豁免議題，且沒有第 2 點的情形：模擬 `accept`，理由列出未解決的議題與新舊 UR 的差異。這不是研究者的決定。
4. **UR04 的核心判定**由代理依登錄判準判斷，轉錄者不指定結果：
   - 判不出核心：照原則，先 `request_revision` 一次，仍判不出就 `pause`；
   - 判為核心或非核心：都照實記錄。

## 3. Step 5 重驗

共識分數以 UR 文字的雜湊對應：
- 文字沒變的 UR：沿用原本匯入的模擬共識，引擎不會重問。
- 文字改變的 UR：引擎產生新的待評清單，照原則用 B1 的 Step 5 種子 **5821** 執行 `consensus-simulate`，再 `consensus-import`。產生器只為待評清單上的項目抽值。

這是 SIMULATED_USER_CONSENSUS，不是使用者共識。

## 4. 第二階段重產與 G2 控制式修訂（R-9 (b)）

G1 通過後，代理會重產第二階段。第一次 G2 檢查開出請求後：

1. **研究者的控制式修訂（轉錄，非模擬）：** 用 `relay` 執行 `request_revision`，`--target-stage stage2`。
   - **理由：** 逐字引用研究者第二優先的五段指示。研究者的 DR 編號指 build12c 舊版。轉錄者依內容寫出對應表並標明為轉錄者所寫，研究者已說明 DR 編號可能改變。對應依據：
     - 舊 DR04：衣物被移出的通知與位置說明（UR04）；
     - 舊 DR07：烘衣機按鈕與投幣口的可及性（UR05）；
     - 舊 DR08：洗衣間入口的無障礙進出（UR06）；
     - 舊 DR09：個人洗衣紀錄不讓他人看到（UR09）；
     - 舊 DR10：匿名請取通知（UR10）。
   - **點名範圍：** 對應 DR 上所有非 info 的議題，包括 C-10c、證據忠實度、覆蓋與關聯議題。
     - 點名 C-10c 議題只是要求修訂，**不是確認**。
     - 某個對應 DR 沒有任何議題時，引擎的範圍綁定無法涵蓋它。理由中仍保留研究者對它的指示，並在審查單照實記錄。
   - **不點名的議題：** 對應 DR 以外的議題不由轉錄者加進研究者的決定，下次 G2 重驗會再出現。
   - **轉錄者額外加入的內容：** 不加 C-9 限制，不加其他 payload。研究者沒有要求 C-9 限制，轉錄者不代為形式化。
2. 第一次 G2 檢查若出現第 4 類、R08 高衝突、限制相關議題，或 R3_SELF_RECLASSIFY／UNTAG：
   - 落在對應 DR 上，就在上述點名範圍內；
   - 落在其他 DR 上，**不作模擬決定**，留到重驗後的審查單。
3. **G2 重驗後：** 不作 accept，不作模擬退回，也不作任何 C-10c 確認。以模擬 `pause` 暫停（照原則：C-10c 由具名人員確認），然後製作新的研究者審查單。審查單列出：
   - 所有未解的強制事項（C-10c、強制覆核標籤）；
   - 證據忠實度問題；
   - 核心需求覆蓋缺口；
   - UR04 修正前後的對照。

## 5. 不變項

- 公式、量表、權重、排序政策、密封套件、稽核紀錄都不動。
- 舊版輸出全部保留在記憶的版本歷史中。
- 每次決定後執行 `release-run`。
- 同一時間只有本工作階段驅動這個 pilot；每次派發前重讀 `next-actions`。

## 6. 停止條件

照實記錄，不重建：
- 依第 2 節 `pause`；
- C-8 預算拒絕；
- 外送防護阻擋；
- 協調工作階段異常。
