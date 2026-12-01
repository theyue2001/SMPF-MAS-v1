# 開發案例盤點與排除清單（D09、前置檢核第 12 項）

2026-12-01｜DEVELOPMENT｜分支 `dev/r3-integration`｜引擎 0.25.0

## 為什麼做

D09 對正式案例的規定：
- 睡眠案例已經測過，排除；
- 所有開發與校準案例一律排除；
- 正式案例必須「未曾開發」。

前置檢核第 12 項要求先盤點開發案例的證據。這份盤點與選定哪一個正式案例無關，現在就可以做。

## 做了什麼

| 項目 | 位置 | 內容 |
|---|---|---|
| 排除清單 | `configs/development_case_registry.v1.json` | 每個開發案例的指紋：案例 ID、性質、引擎算出的輸入雜湊、匯入時記錄的原始來源檔與表單匯出雜湊（只限匯入資料包），以及每則證據文字的雜湊。證據文字先做 NFKC 正規化並去掉空白與標點，再算雜湊，所以排版不同的同一句話也比對得到。**不存任何證據原文、參與者資料或檔案內容** |
| 產生程式 | `tools/build_dev_case_registry.py` | 只讀，在本機執行，不送出任何資料，也不讀 `SMPF_secure`。掃描範圍：本 repo 的案例定義、各 SMPF worktree 的匯入資料包（含已取代的版本），以及所有 run 的 `run.json` |
| 比對指令 | `python -m smpf_mas dev-case-overlap --case <候選案例>` | 只讀。列出候選案例和開發案例共有的項目：案例 ID、輸入雜湊、原始來源檔、表單匯出、正規化後相同的證據。**不判定資格** |

## 盤點結果（17 筆）

「run 數」是各 worktree 與隔離套件中找到的 `run.json` 份數；同一個 run 在多個 worktree 各有一份，所以會重複計算。

| 案例 | 性質 | 證據雜湊 | run 數 | 定義位置 |
|---|---|---:|---:|---|
| TEST_G_INTERVIEW15 | 真實課程訪談衍生資料，由研究者整理綜整（RD-PROVENANCE-TESTG15-20261123） | 347（390 則，有逐字重複） | 145 | `data/intake/TEST_G_INTERVIEW15/`（含已取代的版本；原始來源檔雜湊 15 個） |
| DEV2_AC_INTERVIEW8 | 經匯入表單匯入、研究者 2026-11-20 確認的訪談資料（主題：AI 智慧冷氣） | 69 | 113 | `data/intake/DEV2_AC_INTERVIEW8/` |
| SYN_A_SLEEP | 合成工程資料（睡眠） | 3 | 64 | `07_Pilot_Cases/synthetic_01` |
| SYN_C_SLEEP_COMPLETE、_V2 | 合成工程資料（睡眠） | 18、21 | 0 | `data/cases/` |
| SYN_B_ROUTINE | 合成工程資料 | 3 | 0 | `07_Pilot_Cases/synthetic_02` |
| SYN_D_ACTIVITY_COMPLETE、_V2 | 合成工程資料 | 18、21 | 0 | `data/cases/` |
| SYN_E_SPEAKING_COMPLETE_V3 | 合成工程資料 | 28 | 9 | `data/cases/` |
| SYN_F_LIBRARY_COMPLETE_V1 | 合成工程資料 | 23 | 9 | `data/cases/` |
| SYN_G34_GARDEN、SYN_G34_LIBRARY | 合成工程資料（測試用） | 3、4 | 0 | `tests/fixtures/g34/` |
| SYN_INTAKE_01、SYN_INTAKE_02 | 合成工程資料（匯入範例） | 12、3 | 0 | `00_Data_Intake/examples/` |
| SYN_R3_LAUNDRY、SYN_R3_LAUNDRY_CC | 合成工程資料（R3 驗收） | 13、13 | 16、8 | `tests/fixtures/r3_semantic/` |
| COURSE_SIX_GROUPS_HISTORICAL | 六組課程的歷史來源（`07_Pilot_Cases/六組真實課程案例來源清冊.md`） | 無 | 0 | 還沒轉成案例 JSON，所以沒有指紋 |

**睡眠案例**：SYN_A_SLEEP、SYN_C_SLEEP_COMPLETE、SYN_C_SLEEP_COMPLETE_V2 都在清單中。

## 比對實例

`dev-case-overlap --case tests/fixtures/r3_semantic/SYN_R3_LAUNDRY_CC.json`：
- 判定為 OVERLAP_FOUND；
- 與自己相同：案例 ID、輸入雜湊、13 則證據全都一樣；
- 與 SYN_R3_LAUNDRY：13 則證據全部相同，因為兩者是同一份資料的變體。

測試涵蓋三種情況（`tests/test_dev_cases_d09.py`）：
- 改名並重新排版引文的複本，仍然比對得到；
- 證據全新的案例回報 NO_OVERLAP_FOUND，並註明這不是資格判定；
- 清單檔案中找不到任何證據原文。

## 限制

- **指紋看不到的關聯**：例如同一批受訪者重新受訪、同一份訪談改寫過內容。NO_OVERLAP_FOUND 不代表「未曾開發」，最後仍要由研究者確認。
- **六組課程歷史來源**：沒有指紋。若正式候選來自這批資料，要由研究者人工核對。
- **雜湊的風險**：清單存的是證據文字雜湊。很短的句子理論上可以用猜測比對還原，所以清單只留在本機私有 repo，不要公開。
- **何時重新產生**：每次新增開發案例或新的匯入版本後，都要重新執行 `tools/build_dev_case_registry.py`。

## 正式選案時

1. 研究者選定候選案例（D09）。
2. 執行 `python -m smpf_mas dev-case-overlap --case <候選案例>`，把結果附進第 11、12 項的證據。
3. 研究者確認「未曾開發」並簽核。工具不簽核。
