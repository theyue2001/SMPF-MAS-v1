# SOC-PROTO 0.1-pilot：D1、D2 試行規程

- **狀態**：試行校準專用（pilot calibration only）。**不是**正式方法論的凍結；`frozen: false`、`formal_evaluation: false`。D3（C 的實際重跑）**未授權、未執行**。
- **授權**：研究者的指示（2026-11-11，原文摘錄存於 `scratchpad/acceptance/instr_round38_pilot.txt`，sha256 前綴 `9b892f44d52ef64d`）授權 D1、D2 作試行校準。
- **不變**：SOC SOP 文字、1–7 量尺、(x−1)/6、三構面齊全、權重、QFD 計算與正規化、QFD×SOC 公式、Gate 門檻、引擎、提示詞、案例資料、歷史決定。
- 機器可讀版本：`protocol.json`。本文件是人可讀的說明。

## 1. 四種依據的區分（每格必須標明）
| 標記 | 意義 | 可否單獨支持評分 |
|---|---|---|
| **U** | 使用者證據直接支持該構面 | 是 |
| **T** | 理論導向設計評估：依 DR 文字（非暫定設計假設）與構面定義的檢查項 | 是（可理解性、可管理性；意義感不適用） |
| **N** | DR 設計性質缺席（逐項核對 DR 文字，**不是**證據缺席） | 是，但只限 N 類格 |
| **H** | 依賴暫定設計假設 | **否**（H1：必須棄權） |
| 棄權 | 證據或依據不足 | 永遠合法，**不得換算成低分或 0** |

格式：評分 `[SOC-<C|M|Me> basis=<U|T|N|H> ev=<ids>]`；棄權 `[SOC-<C|M|Me> abstain reason=<hypothesis_only|no_goal_value|unresolved_conflict|vague_text|other>]`；寫在 `system_level_rationale` 內，不改 schema。

## 2. D1：可理解性與可管理性的準則
檢查項只取自 SOP 的定義：
- 可理解性：C-a 狀態可見；C-b 理由或來源說明；C-c 預期性（DR 文字明載的界限、排程或預告）；C-d 行為與所述一致且可驗證。
- 可管理性：M-a 選擇；M-b 調整；M-c 拒絕或停用；M-d 復原；M-e 可用資源（資訊型只算低度貢獻）。

規則（【授權】僅限試行）：
1. 兩構面可依 DR 設計性質評估，不需要使用者對該構面的直接陳述。
2. 只計入 DR 核心文字中**非暫定設計假設**的內容（H1）；若唯一候選機制是設計假設 → 棄權。
3. 「證據缺席」與「設計性質缺席」是兩件事：前者不得推定任何分數；後者是對 DR 文字的觀察，須逐項列出缺什麼（basis N）。
4. 低分（≤3）必須有 N、T 或 U 的依據；任何構面為 null 的 DR，狀態一律 abstain（既有提示詞規則）。
5. 1 與 7 試行期不指派；6 至少要引用一則證據。

### 擬議的評分帶（**提案，採用前先記錄**）
| 構面 | 編碼類別 | 說明 | 允許的評分帶 |
|---|---|---|---|
| 可理解性 | none | C-a 到 C-d 皆不存在 | 2 |
| | bound_only | 只有 C-c 的界限或排程 | 3 |
| | narrow | 一項明載於核心，範圍窄 | 4 |
| | core | 一至兩項（或以上）明載於核心並有驗證條款 | 5 至 6 |
| | hypothesis_only | 唯一候選項在設計假設內 | 棄權 |
| 可管理性 | none | 無 M-a 到 M-e | 2 |
| | info_only | 只有 M-e 資訊顯示 | 2 |
| | info_decision | M-e 加單一決策點或窄選擇 | 3 |
| | system_auto | 只有系統自動復原，使用者不操作 | 3 至 4 |
| | control | 使用者可操作的 M-a 到 M-d | 4 至 6 |
| | hypothesis_only | 唯一候選機制在設計假設內 | 棄權 |

這些評分帶**不改量尺**，只把共通強度詞轉成可核對的設計特徵；錨點仍是未驗證候選。評分帶的 2 與 3 的界線部分來自 D 現有輸出的描述（有循環風險），見試行結果文件。

## 3. D2：意義感的證據檢查
- 要評分，須同時有：①證據類別為 **goal_value**（使用者明確表述的目標、價值、重要性或反思參與）的證據在該 DR 的允許集合內（DR 自身證據、連結 UR 的證據、同情境證據）；②DR 文字與該表述有可指認的連結。
- 只有 DR 自身或連結 UR 的證據算「強連結」；僅同情境的證據算「弱連結」，必須經記錄的裁定才可使用。
- 對機制或呈現的偏好、情緒、困難、觀察、回溯與附和**不算** goal_value。
- 沒有可連結的表述 → 棄權，**不轉成低分**；不由情感分類、便利性或 UR 重要度推定。
- DR 層級的邊界案例（例如 C 的 DR09）需有書面裁定才可評分：`adjudications/`。

## 4. 證據類別
goal_value（Me 可用）、mechanism_preference、information_preference、need_statement、difficulty_or_question、emotion、observation、recollection_nonindependent（皆不可用於意義感）。各案例的逐筆分類與理由在 `case_config_C.json`、`case_config_D.json`。

## 5. 檢查器與測試
- `soc_pilot_check.py`：唯讀、確定性，不呼叫 LLM、不寫入任何 run、不產生評分；輸出 fail、warn、info、change 四種等級的結果。
- `build_config.py`：由案例的 SOC 任務封包（唯讀）建出設定；證據分類與 DR 設計特徵編碼是**分析者編碼**，在看過候選輸出之後做，**不是獨立編碼**，需研究者審查。
- `tests/test_soc_pilot.py`：28 項隔離測試（證據分類、棄權、意義感推論、一致性、計算未變）。
- `compare.py`：產生 `comparison.json` 與 `comparison.md`（現況與試行規程的對照）。

## 6. 重跑用的 revision_notes 草稿（**未送出**）
`D3_revision_notes_DRAFT.txt`。只有研究者授權 D3 後，才會經 `request_revision`（target stage3）傳遞。
