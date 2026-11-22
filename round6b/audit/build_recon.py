from b6_common import *
from openpyxl import load_workbook
RC = J(R6 / "decision_prep/recon.json"); LC = J(AUD / "labels_check.json"); A18 = J(R6 / "audit/a18_lifecycle.json")
wb = load_workbook(AUD / "r5_export_for_recon.xlsx", read_only=True, data_only=True)
cov = {r[0]: r for r in wb["UR覆蓋狀態對照"].iter_rows(min_row=4, values_only=True) if r[0]}
CATZH = {"researcher": "研究者決定", "simulated_development_reviewer": "模擬決定", "researcher,simulated_development_reviewer": "研究者＋模擬", "(none)": "無人工決定"}
src = [[k, "；".join(f"{CATZH.get(r, r)} {n}" for r, n in v.items())] for k, v in LC["by_status_and_role"].items()]
FOCUS = ("UR07", "UR13", "UR14", "UR26", "UR27", "UR28", "UR30", "UR31")
cr = [[u, cov[u][1], cov[u][2], cov[u][3], cov[u][4], cov[u][8], cov[u][10], cov[u][11]] for u in FOCUS]
ZH = {"UR07": "需求本身不明（唯一證據語意不連貫）；代理四軌提案 UNCERTAIN（品質檢核同意）而現行核准仍為 PARTIAL——是『精確度』差異，需研究者決定是否改為 UNCERTAIN",
      "UR13": "子面向 13-B 沒有專屬 DR；四軌提案與現行同為 PARTIAL，但品質檢核『不確定』（缺口型態 new_dr 與需求面理由有爭議）",
      "UR14": "代理四軌提案 FULL（核心目標由 DR17 具體回應），品質檢核**不同意**；現行 PARTIAL（子面向 14-B 無 DR）。真實歧見：FULL 對核心、PARTIAL 對子面向——UR 拆分（D-07）後可能自然消解",
      "UR26": "四個來源一致 PARTIAL（情緒是結果，沒有 DR 以心情為驗收）；無歧見",
      "UR27": "代理四軌提案 FULL（A 面向由 DR31 具體回應），品質檢核『不確定』；現行 PARTIAL（B 面向品牌信賴不是設計行為）。歧見：是否以子面向 A 或整個 UR 評覆蓋",
      "UR28": "四個來源一致 PARTIAL；無歧見", "UR30": "四個來源一致 PARTIAL（模式切換不等於產品單純）；無歧見",
      "UR31": "與 UR07 相同：需求本身為推論；四軌提案 UNCERTAIN（品質檢核同意），現行 PARTIAL"}
md = ["# 交付 6｜現行 vs 歷史狀態對帳（第六輪B；以第五輪最終沙盒為對象）",
      "> 歷史紀錄一律保留、不改寫；本表只把『歷史』與『目前有效』分開寫清楚。DEVELOPMENT／SIMULATED 標示維持。",
      "## 1. 議題計數：舊分類 vs 嚴格生命週期（A）",
      f"- 舊治理分類『已驗證解決』＝resolved_verified＝**228**；嚴格生命週期 VERIFIED_RESOLVED＝**0**。兩者定義不同：舊類只代表『已修訂且不再被偵測』；嚴格狀態需要授權更正＋重算＋**肯定的 QC 驗證紀錄**＋版本一致。228 項在嚴格生命週期中是 REVISION_APPLIED（尚待驗證）。",
      "- 兩個數字在所有輸出中分開標示：『歷史舊類（已修訂且不再被偵測）228』／『目前嚴格 VERIFIED_RESOLVED 0』。舊稱不得當作目前的已驗證解決。",
      "### 舊類 × 嚴格狀態 × 決定來源（D）", table(["舊治理分類／嚴格狀態", "決定來源（誰作的決定）"], src),
      "- ACCEPTED_LIMITATION 142 項：逐項核對，決定者**全是研究者**，『實際人工決定』的標示成立。",
      "- SIMULATED_RESOLUTION 30 項：解決決定皆為模擬覆核者（15 項先前另有研究者決定，例如 request_revision）；不是研究者授權。",
      "- 『已修訂且不再被偵測 228』含：研究者 173、無人工決定（代理自動修訂）48、模擬 2、研究者＋模擬 5；OPEN 153 含模擬 9、研究者＋模擬 34。舊計數看不出這些，現已在生命週期表加『決定來源』。",
      "## 2. REVISION_APPLIED 的獨立再驗證（第 7 節）",
      f"- 229 項：228 項有變更紀錄、內容確實改變（前後雜湊不同）、前後參照都存在、目前不再被偵測（重新執行確定性檢核）；1 項（QI-G2-F52D77E4，DR04 假設）無變更紀錄且**目前仍被偵測**。",
      "- **沒有任何一項被指派 VERIFIED_RESOLVED**：登錄中沒有肯定的 QC 驗證紀錄（R09），也沒有批次轉換。無法重建原更正的那一項維持明確的『未驗證』狀態。本輪沒有對 228 項重做語意層的 QC 驗證（未執行，不宣稱已驗證）。",
      "## 3. Gate：歷史核准 vs 目前有效狀態（B）",
      "- 歷史核准保留：G1 v1、G2 v3、G3 v2、G4 v3。內容指紋 4/4 為 current。",
      "- 目前有效狀態（綜合）：G1 有效；**G2 BLOCKED（7 項阻擋）**；G3、G4 PROVISIONAL（依賴 G2 BLOCKED，僅診斷）。歷史核准不覆蓋目前的阻擋。",
      "- 核准旗標：已標模擬 4（G2 v2、v3、G3 v2、G4 v3）、未標示但屬模擬 3（G3 v1、G4 v1、G4 v2；歷史不改寫，只揭露）、真實研究者 2（G1 v1、G2 v1）。",
      "## 4. 強制設計審查（C）",
      "- 歷史清單 8 項（DR05、06、07、16、19、23、27、31）＋R12 動態篩查新增 2 項（DR10、DR17）＝**現行 10 項**（權威清單：mandatory_review.states）。DR10、DR17 的風險判準仍適用，未移除。",
      "- 實際審查狀態：8 項模擬審查（非實際覆核）、DR16、DR31 為代理提案（未審查）；**實際具名覆核完成 0 項**。風險類別與決定權責見 PDF 附頁 Z／Excel『強制設計審查』。",
      "## 5. 識別碼（E）",
      "- PDF（每頁頁尾與版本列）與 Excel（說明頁）都顯示：case_id、run_id、執行標籤、執行性質、export_id、此執行第幾次匯出、revision_id、方法版本、手冊版本、引擎版本、計算模組雜湊、評估模式；一致性由匯出檢查 IDENTIFIERS_BOTH_FILES 把關。",
      "- 第五輪沙盒與母執行**共用 run_id RUN-20261121T080323-802c96**，輸出標為『沙盒分支（與母執行共用 run_id，不是獨立的新執行）』；本輪的新執行 run_id 為 RUN-20261122T114006-7637d7。再匯出只增加 export_id 與匯出序號，不產生新的執行。",
      "## 6. UR 覆蓋狀態：四個來源分開（F）",
      "四個來源：現行核准（有效）／以有效 DR 的獨立重算／領域代理的四軌提案／品質檢核對提案的判定。**不以單一狀態取代；有不一致且沒有已記錄處置者標為未解決的歧見。**",
      table(["UR", "現行核准", "獨立重算", "代理宣稱", "代理四軌提案", "品質檢核", "不一致原因", "未解決歧見"], cr),
      table(["UR", "說明"], [[u, ZH[u]] for u in FOCUS]),
      "- 全部 33 個 UR 中，四個來源一致 28 項；有真實歧見 5 項：**UR07、UR13、UR14、UR27、UR31**（皆無已記錄處置）。UR26、UR28、UR30 並無矛盾。"]
write("06_現行與歷史狀態對帳.md", "\n".join(md))
