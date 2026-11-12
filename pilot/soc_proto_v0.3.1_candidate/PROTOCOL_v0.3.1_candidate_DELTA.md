# SOC 試行評分規程 v0.3.1（候選）：相對 v0.3 的差異

- **狀態**：候選。第 42 輪研究者的暫定決定，只供**一次**隔離的 D3-B 試行使用；未驗證、未凍結、未套用到任何實際案例（live run）。沒有任何評分因此被核准，DR09 意義感仍未裁定。
- **範圍**：本檔只記相對 `../soc_proto_v0.3_candidate/PROTOCOL_v0.3_candidate.md`（以下稱 v0.3）的差異。錨點表、項目定義、強制棄權、規則登錄與 10 項模糊的對應，一律照 v0.3，不在此重述。
- **不動**：v0.3、v0.2、v0.1 的檔案（只讀取；`MANIFEST_v03.json` 的雜湊由 `protocol_v0.3.1_candidate.json` 釘住）、SOP、1–7 量尺、(x−1)/6、權重、QFD、Gate 規則、引擎、提示詞、案例資料。
- **檔案**：`ladder_v031.py`（階梯）、`check_v031.py`（檢查器）、`protocol_v0.3.1_candidate.json`（旗標、決定、表）、`D3B_revision_notes_v0.3.1.txt`（最終指令；每個非空行是一則 revision note）、`tests/test_v031.py`。

## 1. 研究者第 42 輪暫定決定（逐字）

| 項目 | 決定 |
|---|---|
| R1 | Retain the existing approved rating anchors without introducing new requirements. |
| R2 | Adopt option B as a provisional interpretation for the isolated pilot. Information, instructions, system status, and guidance may support manageability when their functions demonstrably help users access or manage relevant resources. Do not automatically award manageability scores merely because information is presented. |
| R3 | Apply R3.1 and R3.2 where they clarify existing SOP provisions. Treat R3.3 as a pilot audit recommendation, not a new mandatory abstention threshold. |
| DR09 | Keep unresolved. Do not assign an unsupported meaningfulness score. |
| D3-B | Authorize exactly one isolated pilot execution using the candidate protocol. Do not modify live Cases C, D, or E. |

## 2. R2-B：可管理性項目 e（資源）

| | v0.3 | v0.3.1 |
|---|---|---|
| e 的定義 | 存取：DR 明確讓使用者可到達或保留資料、功能或協助 | 存取（`efunc=access`），**或**使用者為執行或決定關聯 UR／證據所點名的任務而需要的資訊、指示、狀態、指引（`efunc=instruction` 或 `efunc=decision`） |
| 說明、狀態、預告 | 一律只算可理解性 | 不依類別排除；通過下列四項功能測試，才可同時算可管理性的資源 |

四項功能測試（都要能在理由中記錄；少一項就不算資源）：

1. 使用者的任務或決定，引自關聯 UR 或證據；
2. DR 中提供該任務或決定所需內容的條款；
3. 需要時使用者可取得（條款寫明在哪裡或如何取得）；
4. 此功能不同於同一段文字已給的可理解性。

- 關聯 UR 或證據只要求使用者「知道、看到、看懂」→ 該文字只算可理解性（SOP 第 7 行）。僅呈現資訊不得自動給可管理性分數。
- 只有 e（沒有 a–d、沒有 A）最高 3 級；已有 a–d 或 A 時，e 不改變級別。
- tag：`e=1` 時必須填 `efunc=<access|instruction|decision>`；`e=0` 時填 `none` 或省略。理由中引用 DR 條款與 UR 或證據字面。
- **對級別的影響：階梯級別不變。** `ladder_v031.py` 與 v0.3 在 e 上逐格相同，只把理由字串 `access_resource_only` 改為 `resource_only`。在 C、D 現有資料的 9 個資訊型格，關聯 UR 的需求都是「知道、看到、看懂」，所以與 v0.3 同級。
- 依據：SOP 第 8 行「可用資源」未限定種類；第 7 行的例子沒有排他；四項測試保留第 7 行的界線。這是暫定解讀，不是驗證過的規則。

## 3. R3.3：N 閘門的清單只供稽核

| | v0.3 | v0.3.1 |
|---|---|---|
| 2 級條件 | 具體的非假設核心文字，**且**所有項目都列為已核對 | 只需具體的非假設核心文字（R3.1 文件化的設計特徵；R3.2 H1 與含糊文字） |
| `checked=` 清單 | 必填；缺漏即棄權 | 建議填；缺漏或不完整只產生稽核警告 `R-CHECKED-AUDIT`，不強制棄權、不判失敗 |

- 核心全是假設（H1）、文字含糊（QC 有開放的 VAGUE_REQUIREMENT）或無法判斷項目是否存在，仍然棄權（`absence_not_documented`）。
- 對級別的影響：在分析者編碼上沒有（所有格的 `checked_all` 皆為真）；只有評分者的 tag 省略清單時才有差。
- 研究者決定：R3.3 是試行的稽核建議，不是新的強制棄權門檻。

## 4. 格式（只涉報告，不改任何級別）

- tag 的 `ev=` 接受 `-`、`none` 為空（等同 `ev=`）。
- 理由依序寫 `EVIDENCE:`（引用的使用者或研究者證據與其內容；沒有就寫 none）、`APPRAISAL:`（依 DR 條款與 SOP 定義做的理論性預期支持評估），再接 tag。目的是把證據為本的解讀與理論為本的評估分開。

## 5. 檢查器規則（`check_v031.py`）

| 規則 | 層級 | 內容 |
|---|---|---|
| R-EFUNC | 失敗 | `e=1` 但 `efunc` 不是 access、instruction、decision；或 `e=0` 卻宣告了 efunc（none 除外） |
| R-R2B-CITE | 警告 | 資訊型（instruction、decision）的 e，理由中少於兩段引文或沒有 UR 編號 |
| R-R2B-DEMAND | 警告 | 資訊型的 e 出現在「關聯 UR 只要求知道、看到、看懂」的格（表在 JSON 的 `r2b_know_see_cells`，9 格） |
| R-CHECKED-AUDIT | 警告 | 2 級（basis N）的 `checked=` 清單缺漏或不完整 |

其餘規則（R-STATUS、R-RANGE、R-TAG、R-BASIS、R-LADDER、R-LADDER-ABST、R-ME-*、R-AUDIT，與舊式輸出的 LADDER-OK、LADDER-DELTA 等）同 v0.3。對 C 第 1 次與 D 第 1、2 次的既有輸出，`check_v031` 與 `check_v03` 的結果逐項相同（測試核對）。分析者編碼與裁定紀錄仍讀自 v0.3 目錄，不複製。

## 6. 不變

- SOP 定義、1–7 量尺、(x−1)/6、三構面完整性、權重、QFD、Gate 規則、引擎、提示詞、案例資料。
- R1（意義感的部分 P 或衝突 X 連結沒有機械級別）與 R4（宣告依據須與級別相符）。
- 1 與 7 保留；棄權永遠合法；H1（暫定設計假設不支持任何評分）。
- 意義感：tier S、L、C，連結 R、E、P、M、X，級別只有 4 至 6，tier L 或 C 上限 4，DR09 未裁定。
- 分析者編碼與裁定紀錄（讀自 `pilot/soc_proto_v0.3_candidate`）。

## 7. 限制

- 分析者編碼不是獨立編碼；v0.3.1 沿用 v0.3 的編碼檔，編碼是分析者在看過候選輸出後做的。
- R2-B 在現有資料上與 v0.3 無差別，無法由現有資料驗證；它是否合理要靠這次試行的輸出與人工審視。
- 「知道、看到、看懂」表是分析者對核准 UR 字面的讀法，不是獨立判斷；`R-R2B-DEMAND` 只是警告。
- 單次試行只能顯示變異存在，不能估計大小；通過檢查不等於準則有效。
- 沒有核准、驗證或凍結；進入任何 run 需另行授權、語意 QC 與逐格人工核准。
