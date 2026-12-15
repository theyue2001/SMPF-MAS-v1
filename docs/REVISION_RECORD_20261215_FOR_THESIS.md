# 2026-12-15 規則修訂完整紀錄（供博士論文撰寫）

範圍：智慧冷氣 A 組開發測試階段（DEVELOPMENT、SIMULATED 評分、DRAFT）。所有修訂在開發分支 `dev/a-revision-limits-ra2-20261215`（工作區 SMPF-MAS-v1-ra2），**本機提交、未推送**；main 仍為 0.32.0（8f30a8b），R5 正式套件未動。**沒有版本凍結，沒有正式實驗。**
QFD 正規化公式：研究者已確認與博士論文一致，本日全部修訂未改動、本階段不再核對。

## 一、版本沿革（時間為本機提交時間）

| 引擎版本 | 提交（時間） | 研究者指示／修改原因 | 規則內容 | 適用範圍 |
|---|---|---|---|---|
| 0.33.0 | 819182d（09:14）、11cf45b、9f57a21（09:23） | 智慧冷氣 A 組開發測試：A 在自我修訂停止時不應整案終止 | 選用規則 R-A2（config `r3_a_handover: "R-A2"`）：自我修訂的每種停止（輪數用盡、語意循環、停滯、內容循環）都改為交接並**繼續**分析，只有證據不支持的 T2 項目被排除於有效計算；單一條件套件建置；DEVELOPMENT 限定的轉錄來源紀錄；DEV3 智慧冷氣開發釋出登錄 | **A 專屬** |
| 0.34.0 | 346c616（12:41） | 必要安全項目（T1／T4）原本會讓 A 停止 | R-A2 改為「隔離」T1／T4 項目並做相依檢查，其餘分析繼續；新增共用的 10／20 題目數上限（選用 config `count_cap`） | R-A2 隔離：**A 專屬**；`count_cap`：**A、B 共同** |
| 0.34.1 | 03484db（13:15） | 稽核交換檔 schema 漏收獨立評分平均欄位 | r3-audit `rating_records` schema 接受 independent-mean 欄位（與封存結果 schema 一致） | 共同（資料格式，不改規則） |
| 0.35.0 | a6838f5（14:25） | 研究者：UR ≤ 10、DR ≤ 20 為硬限制；A 自我修訂停止時用最後一個合格版本 | CAP1 規則段（首次生成就須在上限內；修訂以修改／合併／取代處理，保留證據、記錄合併）；packet 帶 `count_cap`；G1／G2 共用發現 `R3_COUNT_CAP_EXCEEDED`（不可豁免）；A 專屬旗標 `r3_a_last_valid_version`（停止時還原最近一個符合上限與既有執行條件的版本，事件 `r3_a_version_fallback`）；新 config R3-DEV-RA3（A：每階段 4 輪、總計 8 輪） | 上限、CAP1、共用發現：**A、B 共同**；最後有效版本、4 輪預算：**A 專屬** |
| 0.36.0 | 17aefaa（17:25） | 研究者：品質屋為早期設計決策支援的研究產出，取消強制真人發布審查 | **研究用輸出規則**：強制安全覆核「只記錄、不等待」；待覆核／阻擋／隔離項目不阻擋研究用 PDF／Excel／排序，只標示；唯一保留的阻擋＝獨立驗算失敗；新指令 `safety-review-invalidate`（追加式更正，不覆寫原紀錄）；原 12 筆佔位文字審查以更正紀錄標為無效、回到待覆核 | 指示明文「同步適用 A、B 兩組」：**A、B 共同** |
| 0.37.0 | 9dd9f30（20:41）；本階段收尾另有後續提交 | 研究者：UR／DR 文字寫法；品質屋 PDF／Excel 的呈現修訂 | 共同提示詞加 UR／DR 文字寫法段（一 UR＝一需求意義、一 DR＝一具體設計目標、UR 約 20–30 字僅引導、只合併語意相同者、原始證據留分析紀錄；無新檢核／公式／門檻／迴圈）；PDF／Excel：灰色隔離項＋理由、1 位小數顯示、五人平均標示、雙層分類、原始 vs 有效項目數、SOC 1/3、最終排序顯示 QFD×SOC 乘法式分數、M 主要／P 敏感度、Excel 新增「整合式SMPF品質屋」 | 文字段：**A、B 共同**（A、B1 同文，隨 `count_cap` 的 +CAP1 載入）；匯出：共同（只對 R3 run） |

## 二、A、B 共同、A 專屬、B 專屬規則與實際位置

### A、B 共同

| 規則 | Prompt | 程式 | 設定／Schema |
|---|---|---|---|
| 10／20 硬上限（CAP1） | `smpf_mas/prompts/rules_r3_cap1.md`（`## common`、`## structure_needs`、`## translate_qfd`、`## semantic_qc`、`## self_check`）；`.claude/agents/smpf-need-structurer.md`、`smpf-qfd-translator.md`、`smpf-single-llm.md` 各 1 行 | `smpf_mas/r3_count_cap.py`、`smpf_mas/agents/backends.py`（`compose_prompt`）、`smpf_mas/csi.py`（+CAP1 標記）、`smpf_mas/agents/domain.py`（packet 帶 `count_cap`）、`smpf_mas/consensus.py`（匯出前守門）、`smpf_mas/r3_audit.py`（`R3_COUNT_CAP_EXCEEDED`，不可豁免） | config `count_cap`；`smpf_mas/schemas/experiment_config.schema.json` |
| UR／DR 文字寫法（TXT） | 同上 `rules_r3_cap1.md` `## common` 的 Wording 段（A 與 B1 同文）及各階段一句 | 同上（隨 +CAP1 載入，**無 `count_cap` 則不載入**） | 同上 |
| 研究用輸出規則（覆核只記錄不等待） | — | `smpf_mas/safety_review.py`、`smpf_mas/r3_lifecycle.py`（release）、`smpf_mas/workflow.py`（B1 G4 不再等待）、`smpf_mas/baseline.py`（A）、`smpf_mas/agents/quality.py`（發現嚴重度改 info）、`smpf_mas/cli.py`（`safety-review-invalidate`） | `configs/decision_authority.v1.json` |
| 品質屋 PDF／Excel 呈現 | — | `smpf_mas/exports/pdf.py`、`qh_view.py`（新）、`xlsx.py`、`xlsx_qh.py`（新）、`pdf_r3.py`、`xlsx_r3.py`、`smpf_mas/r3_export.py` | 無（只對 R3 run） |

### A 專屬

| 規則 | Prompt | 程式 | 設定 |
|---|---|---|---|
| R-A2：停止後交接並繼續、只排除 T2、隔離 T1／T4＋相依檢查 | `single_llm` 的 self_revise／self_check 任務（僅 A 的 agent） | `smpf_mas/r3_a_handover.py`、`smpf_mas/baseline.py`（A 的驅動器 `BaselineRun`） | config `r3_a_handover: "R-A2"` |
| 最後有效版本還原（停止時用最近一個合格版本） | — | `r3_a_handover.version_rule`、`baseline.py` | config `r3_a_last_valid_version: true` |
| 每階段最多 4 輪自我修訂、連續 2 輪無實質改善即停 | — | 修訂預算由 `smpf_mas/r3_gov.py`／`r3_audit.params` 讀取（停滯輪數 `stagnation_rounds` 預設 2） | **config `r3_candidate_params`**（`budget_window_auto` 4、`budget_concern_auto` 4、`budget_gate` 4、`budget_run` 8）；僅出現在 A 的 config |
| A 配置檔 | — | — | `configs/r3_dev_ac_ra2_20261215.json`、`r3_dev_ac_ra2b_20261215.json`、`r3_dev_ra3_20261215.json` |

### B 專屬

本日**沒有新增或修改任何 B 專屬規則**（B1 的七個代理、獨立 QC、G1–G4 關卡、協調治理、條件式人類介入、D04／D05 規則皆未動）。為避免 A 專屬鍵誤入 B，另新增 B1 設定檔 `configs/r3_dev_b1_ac_20261215.json`（見第三節）。

## 三、「A 專屬規則未誤套用到 B」的核對結果

1. **程式層**：`smpf_mas/workflow.py`（B1 驅動器）與 `smpf_mas/agents/quality.py` 完全不引用 `r3_a_handover`、`r3_a_last_valid_version`、`r3_a_version_fallback`、`BaselineRun`；`r3_a_last_valid_version` 只出現在 `__init__.py`（版本註記）、`baseline.py`（A 驅動器）、`r3_a_handover.py`。
2. **行為層**：把 A 專屬鍵（R-A2、最後有效版本）放進 B1 設定、並用 `count_cap` 逼出 G1 停止，B1 的狀態（停在關卡等人）、開啟的發現碼、執行紀錄事件序列與沒有這些鍵時**完全相同**，且沒有 `r3_a_handover`／`r3_a_version_fallback` 事件。（測試：`tests/test_r3_scope_a_only_0370.py`）
3. **提示詞層**：B1 的 need_structurer／qfd_translator 提示詞不含 self_revise；自我修訂與自我檢查任務只屬於 A 的 single_llm。
4. **發現的一個風險並已處理**：A 的「每階段 4 輪」寫在 config 的 `r3_candidate_params`，而這個區塊是 A、B 共用的治理參數區（B1 的修訂預算也從這裡讀）。若把 A 的設定檔 `r3_dev_ra3_20261215.json` 直接拿去建 B 套件，B1 的修訂預算會被改成 4／4／4／8（引擎原值 2／3／6／10）。因此新增 `configs/r3_dev_b1_ac_20261215.json`：由 RA3 移除全部 A 專屬鍵（`r3_a_handover`、`r3_a_last_valid_version`、`r3_candidate_params`），保留共同鍵（`count_cap`、`independent_mean_v1`、評分釋出政策等）。測試證明 B1 設定下的預算等於引擎預設、與 A 設定不同。
5. **B 組唯一受今日修訂影響的行為**：0.36.0 研究用輸出規則使 B1 的 G4 不再因強制安全覆核未完成而等待（指示明文「同步適用 A、B」）；覆核狀態、隔離與未解決項目仍逐項記錄與標示，B1 的其他關卡、QC 與人類介入條件不變。

## 四、後續 B 組全案測試與正式實驗候選版本是否載入最新規則

| 對象 | 狀態 | 需要的動作 |
|---|---|---|
| 現有 A 套件 ISO-DEV3-AC-RA3-20261215D | 建於引擎 0.35.0（提交 a6838f5）；A 的分析由 0.35.0 產生；0.36.0／0.37.0 只用於**重新匯出** | 不重跑。分析版本與匯出版本在報告中分開標示 |
| A 的真實分析是否受 0.37.0 文字寫法規則影響 | **否**：該規則在 0.37.0 才加入，A 的生成使用 0.35.0 提示詞；本階段未重呼叫 LLM | 文字規則的實際生成效果，要等下一次生成（B 組測試或日後 A 重跑）才有證據 |
| B 組全案測試套件 | **尚未建置** | 須在套件建置時：①從本開發工作區最新提交建置（不要從 main，main 是 0.32.0）；②使用 `configs/r3_dev_b1_ac_20261215.json`（不是 RA3）；③手冊更新（見第五節）已套用並提交後再建置，因套件建置時複製手冊；④建置後執行 `docs/manual_patch_20261215/check_package_is_latest.py <建置資料夾> B1`，必須顯示 READY。套件會複製建置當下的 `smpf_mas`、`configs`、`03_QFD_SOC_Scoring`、手冊，之後主工作區的修改不會進入既有套件 |
| 正式實驗候選（R5 A／B1 套件，建於 0.32.0） | **不含**今日任何規則（R-A2、CAP1／文字寫法、研究用輸出規則、品質屋修訂） | 這是研究者決策：是否合併開發分支、是否修改已簽核的正式設定（今日的選用規則需 config 鍵啟用，例如 CAP1 需 `count_cap`；簽核過的正式設定不含這些鍵）、是否重建套件並重簽 13 項清單。我沒有動 R5 套件、沒有簽核、沒有凍結 |

## 五、操作手冊更新

手冊與 README／CLAUDE.md 的編輯權限被禁止（自動模式規則，我不得以其他方式繞過）。已備妥可直接執行的更新腳本與操作步驟：`docs/manual_patch_20261215/apply_manual_update.py`（預設只預覽，`--apply` 才寫入並自動備份）；更新內容含：真人發布審查敘述（第 76、77、86、87 行、R3_02 第 11 行、R3_03 第 7、13 行）與版本凍結敘述（第 34 行、README 第 8 行、CLAUDE.md 第 1 行）。

## 六、測試證據

| 修訂功能 | 測試檔 | 證據 |
|---|---|---|
| R-A2 交接／隔離（0.33.0、0.34.0）、schema（0.34.1） | `tests/test_r3_a_ra2.py`、`tests/test_r3_a_handover.py` | 0.36.0 全套 1886 OK；0.37.0 再跑含這些檔的受影響回歸，通過 |
| DEVELOPMENT 轉錄來源（0.33.0） | `tests/test_dev_transcription_provenance.py`、`tests/test_isolation_real_case.py` | 0.36.0 全套 1886 OK；0.37.0 未涉及，沿用 |
| 10／20 上限、CAP1、共用發現、最後有效版本（0.34.0／0.35.0） | `tests/test_r3_count_cap.py`、`tests/test_r3_cap_generation.py` | 0.35.0 全套 1878 OK；0.37.0 受影響回歸再跑，通過 |
| 研究用輸出規則、覆核無效更正（0.36.0） | `tests/test_r3_safety_invalidation.py`、`test_r3_b6.py`、`test_r3_b7.py`、`test_p3_v3_downstream.py`、`test_r3_safety_rereview.py`、`test_r3_build15_eng_fixes.py`、`test_r3_v2_downstream.py` | 0.36.0 全套 1886 OK；0.37.0 受影響回歸再跑（b6 未受影響，沿用） |
| 文字寫法段與品質屋輸出（0.37.0） | `tests/test_r3_output_revision_0370.py`（33 個）＋`test_g34_exports.py`、`test_sensitivity.py`、`test_phase3_exports_ui.py`、`test_soc_provenance_exports.py` | 全部通過 |
| A 專屬規則不入 B、B1 設定檔（收尾） | `tests/test_r3_scope_a_only_0370.py`（8 個） | 全部通過 |
| 0.37.0 受影響範圍回歸 | 42 個舊模組＋新測試＋CAP 生成／計數上限／權限分流 | 678 個：671 通過、6 略過、1 個版本釘值失敗（已修並重跑該模組通過） |
| 真實 AC run 重新匯出 | 結構檢查、雜湊快照比對、數值重算 | 分析資料、評分、計算值、18 個 DR 的 Q／S／M／P／名次匯出前後完全相同 |

## 七、Git 提交紀錄（開發分支，皆未推送）

819182d 0.33.0 → 11cf45b → 9f57a21 → 346c616 0.34.0 → 03484db 0.34.1 → a6838f5 0.35.0 → 17aefaa 0.36.0 → 9dd9f30 0.37.0 →（本階段收尾提交，見驗收報告）。基準 main：8f30a8b（0.32.0）。相對 main 共 53 個檔案、+3445／−410 行（截至 9dd9f30）。每個提交訊息結尾均有 Co-Authored-By: Claude Sonnet 5.5。

## 八、論文寫作時需要注意的限制

- 本階段全部為 DEVELOPMENT、SIMULATED 評分的開發測試，結果不是正式實驗證據，不得作為對外結論。
- A 組原始分析由 0.35.0 產生；0.37.0 的文字規則與品質屋呈現尚未經真實生成驗證（品質屋呈現以封存資料重新匯出驗證）。
- 12 筆強制安全覆核仍為「待覆核」；UR04（證據不支持，已排除）與 DR10（防護措施不清楚，已隔離）原樣保留，作為 A 組自我修訂與隔離機制的實際紀錄。
- 引擎版本尚未凍結；R3 判準規則集已於 2026-12-09 凍結（RD-R3-RULESET-FREEZE-20261209）。
