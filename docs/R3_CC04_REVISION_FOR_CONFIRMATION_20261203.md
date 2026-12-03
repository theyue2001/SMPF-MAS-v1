# 洗衣合成案例：CC04 修訂稿（送研究者確認）

2026-12-03｜DEVELOPMENT｜`allow_formal_run=false`｜依據：研究者〈R3 Build12c Termination and v2 Implementation〉第 4 節（RD-R3-B12C-TERM-20261203）

研究者指示：
- 「Submit the revised CC04 criterion for researcher confirmation.」
- 「Include explicit scope examples and exclusions.」
- 「Provide identical preregistered case criteria to A and B1.」

**研究者確認之前，不建新套件，也不改案例檔。**

---

## 1. 修訂的來源

修訂稿只合併研究者自己寫過的文字，開發端沒有新增判準內容：

| 來源 | 研究者原文 |
|---|---|
| Q-C2（2026-12-02） | 選「甲」：「……無法自行完成『取回衣物』，包括衣物被他人移動後找到它」 |
| S-1（2026-12-03） | 「being informed that one's laundry has been removed or relocated by another person falls within the scope of CC04 as a core informational requirement associated with the laundry retrieval task.」 |
| S-1 | 「Do not add unsupported claims about locating laundry, identifying the person who moved it, or being unable to retrieve laundry without notification.」 |
| S-1 | 「Treat this clarification as a researcher-defined classification criterion, not empirical evidence.」 |
| S-4 | 「Record the semantic ambiguity of CC04 as a development-case limitation.」 |

build12c 的問題在於，Q-C2 問的是「得知」，登錄的文字卻寫成「找到它」。這份修訂稿把兩者都寫進判準本文，再用例子劃出界線（v2 規劃 V2-8、10.1）。

## 2. 修訂稿

**CC04 判準本文：**

> 缺少這項需求，住戶就無法自行完成主要任務「取回衣物」，包括衣物被他人移動後找到它；住戶得知自己的衣物已被他人從機器取出或移到別處，也屬於與取回衣物相關的核心資訊需求。

**涵蓋（includes）：**

| # | 一般性情境 | 出處 |
|---|---|---|
| I1 | 住戶要能自行把自己的衣物從機器或洗衣間取走 | 原 CC04 |
| I2 | 衣物被他人移動後，住戶要能找到它 | Q-C2（甲） |
| I3 | 住戶得知自己的衣物已被他人從機器取出，或移到別處 | S-1 |

**不涵蓋（excludes）：開發端擬稿，待研究者確認**

| # | 一般性情境 | 理由 |
|---|---|---|
| X1 | 得知是誰移動了衣物 | S-1 點名不得無據加入。擬列為不涵蓋，因為它不是取回本身所需的資訊 |
| X2 | 與取回無關的衣物或機器狀態，例如洗程剩餘時間、洗好或烘好的通知 | 與 CC03（接收洗好或烘好的通知）劃界 |
| X3 | 對移動他人衣物者的提醒、規範或處罰 | 屬鄰里關係或管理規範，不是住戶取回自己衣物的條件 |

**使用說明（隨判準一起送給 A 與 B1，不是判準範圍）：**
- 判準與例子只用來判定一個需求是否為核心。它們是研究者定義的分類依據，不是使用者證據。
- 判準或例子的用語，不得因此寫進需求文字，除非原始證據本身支持（R-8）。例如證據只說「想知道」時，需求不得寫成「找到衣物」「知道是誰移動」或「沒有通知就取不回」（S-1）。

**CC01～CC03：** 原文不變，不加例子。研究者若要加例子，請在確認時寫明。

## 3. 怎麼送給 A 與 B1

- 新案例版本：`SYN_R3_LAUNDRY_RCC2`，只改 CC04 與註記，其他輸入逐字不變。
- CC04 的 `statement`、`includes`、`excludes`、使用說明，以同一份清單送進兩組的封包（`inputs.r3.core_need_criteria`），雜湊相同。
- 登錄者記為「researcher（經 Claude Code 對話轉錄）」。
- 案例文字不得含 8 位以上的連續數字（外送防護）。

**A／B1 權限差異保留：**
- B1 在閘門上可以由研究者中途釐清判準（v2 的 `criterion_clarification`），A 沒有閘門，收不到。
- 中途釐清會記為 A／B1 差異。下一個案例版本建套件前，應把釐清併入判準（v2 規劃 10.1）。

## 4. 已知限制

- CC04 仍是合成開發案例的判準，不是正式研究資料。
- 「核心資訊需求」與「缺少就無法完成主要任務」是兩種不同的核心理由。修訂稿把兩者並列在同一條判準下，這是研究者 S-1 的決定。代理判定時要說明是依哪一部分。
