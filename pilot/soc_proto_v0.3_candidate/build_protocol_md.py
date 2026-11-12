"""Renders PROTOCOL_v0.3_candidate.md from protocol_v0.3_candidate.json (single source for anchors and registry).

The tests regenerate the text and compare it with the file on disk, so a hand edit that drifts from the JSON is
detected. Chinese rule texts live in ZH below; structural fields (layer, source, approval, readiness, u) come from
the JSON. Run:  python -B build_protocol_md.py
"""
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))

LAYERS = [("SMPF_EXISTING", "A. 原始 SMPF 的既有要求（本規程不得改動）"),
          ("PILOT_CANDIDATE", "B. 試行候選評分規則（條件式核准，僅限試行）"),
          ("MAS_MECHANISM", "C. SMPF–MAS 的證據追蹤與品質控制機制（工程層，不是 SMPF 方法）"),
          ("NEEDS_AUTHORIZATION", "D. 需要研究者另行授權的規則或決定")]

ZH = {
 "S-01": "評估單位是 G2 通過的 DR；分數是「預期的心理支持」，不是使用者實際的 SOC、心理健康或介入成效。",
 "S-02": "可理解性：DR 是否讓 AI 狀態、建議理由、互動與回饋可理解、較可預期；例示為狀態提示與推薦說明。",
 "S-03": "可管理性：DR 是否提供選擇、可用資源、調整、自主控制、拒絕或復原機制。",
 "S-04": "意義感：DR 是否連結使用者明確表述的目標、價值、重要性及反思參與。",
 "S-05": "量尺為 1–7 整數；缺值不得當作 1 或 0。",
 "S-06": "詳細錨點只是候選草案，不宣稱已驗證；詳細範例應於試行階段審核核定。",
 "S-07": "程序 1：讀取同一筆 DR、其關聯 UR、來源 Evidence 及情境。",
 "S-08": "程序 2：各構面分別判斷；不從「情感分類」直接推定意義感。",
 "S-09": "程序 4：不足以評估時合法 abstain，不得任意推估。",
 "S-10": "程序 5：每構面 n=(x−1)/6，以核准的非負權重（總和 1）求 S_j。",
 "S-11": "專案原則：未核定的詳細錨點、數值門檻與人工核准規則不能自行正式化；不得加入無 Evidence ID 支持的心理判斷。",
 "S-12": "固定計算要求三構面都有有效值；缺值不是 0。",
 "M-01": "SOC 任務封包由核准 DR、連結 UR、證據、SOC 規則與唯讀權重組成；評分只能引用封包內的 Evidence ID。每個 DR 記錄含各 UR 的關係強度，不含重要度與 QFD 分數。",
 "M-02": "H1：標示為暫定設計假設的內容不支持任何評分；唯一候選特徵或整個核心都是假設時，該格棄權（標示來自 G2 品質迴圈；H1 已授權試行）。",
 "M-03": "G3 議題碼：缺評分、棄權、權重未核准是引擎的不可豁免議題。",
 "M-04": "宣告準則 tag（寫在 system_level_rationale）與確定性檢查器（R-LADDER、R-BASIS、R-AUDIT）：驗證每個評分與其宣告的準則一致。",
 "M-05": "分析者編碼的雜湊在任何新輸出出現前登錄（預先登錄）；編碼是分析者工作，不是獨立編碼。",
 "M-06": "人工 SOC 評分審查綁定 SOC 版本；G3 語意 QC 只提供意見、可擋關、不改輸出。",
 "M-07": "檢查器對棄權格只顯示是否可提候選，不顯示等級。",
 "M-08": "由題目直接點名構念所引出的證據，只加註（prompted_construct），不設上限、不排除。",
 "P-01": "可理解性項目 a、b、c、f（取自 SOP 用語）；界限 e 只算弱預期性（最高 3 級，使用者證據不能升級）。",
 "P-02": "可理解性逐級準則 2 至 6（見錨點表）。",
 "P-03": "可管理性項目 a 至 d、e（存取）、A（系統自動復原）與「窄」修飾。",
 "P-04": "可管理性逐級準則 2 至 6（見錨點表）。",
 "P-05": "每項功能只計一次：說明、狀態、預告只算可理解性；選擇、調整、拒絕、復原、存取只算可管理性；同一特徵只有在兩個不同功能下才能同時計入（界限：預期性與調整）。",
 "P-06": "N 閘門：2 級需要具體的非假設核心文字，且所有項目都列為已核對。",
 "P-07": "宣告的依據必須與等級相符：2＝N，3 至 5＝T，6＝U；意義感＝U。",
 "P-08": "可理解性與可管理性的 6 級需要 ≥2 項不同要求或機制、≥1 則非重複使用者證據、無開放依賴。",
 "P-09": "試行期不指派 1 與 7（對 SOP 量尺的限制）。",
 "P-10": "意義感證據層級 S、L、C 取自 SOP 程序 1；S、L 可評分，C 需研究者裁定後才可。",
 "P-11": "意義感連結類型：R（實現）、E（支持）；M（對象不符）棄權。",
 "P-12": "部分（P）或衝突（X）連結沒有級別：由研究者紀錄在具名成分上解析成 R 或 E，否則該格棄權；沒有上限也沒有預設級別。",
 "P-13": "意義感級別：E＝4；R＝5，tier S 且有驗證條款、無開放依賴時 6。",
 "P-14": "tier L 或 C 的證據使意義感最高為 4（連結所依賴的結構不在 DR 自身清單內）。",
 "P-15": "意義感的 2、3 級試行期不指派：沒有有根據的例子，也沒有經驗證的低段錨點。",
 "P-16": "DR09 意義感維持未裁定；未裁定期間以棄權為預設，預設不是裁定。",
 "P-17": "「窄」機制（單一開關或二選一）與核心、驗證、開放依賴的界定是操作性讀法，不是 SOP 原文。",
 "P-18": "編碼取決於 SOP 未明定之讀法的格標為邊界格，供 QC 或人工注意；對它們棄權永遠合法。",
 "P-19": "棄權永遠是合法結果，不得換算成數值評分；缺評分不是 0 或 1。",
 "X-01": "D3：任何對 C 的 SOC 評估或語意 QC 重跑（實際、在副本上，或獨立於引擎）。",
 "X-02": "確認修訂 R2 與 R3（它們改動 A1 條件式核准的文字），之後 D3 指示才能定稿。",
 "X-03": "DR09 意義感裁定（選項 OPT-0 至 OPT-5，見 adjudications/C_DR09_meaningfulness.json）。",
 "X-04": "錨點的驗證與凍結；任何試行以外或正式評估的使用（RD-OD21）。",
 "X-05": "指派 1 與 7。",
 "X-06": "由第二位編碼者（LLM 或人工）做獨立盲編碼，並報告一致性統計。",
 "X-07": "C 的 SOC 權重（目前沒有紀錄；G3 通過前必須有）。",
 "X-08": "任何在 SOC 內使用關係強度、重要度或 QFD 分數的規則（未提案）。",
 "X-09": "意義感低段錨點（2、3 級）或部分連結折減規則（未提案；需要驗證資料）。",
 "X-10": "任何改動 H1 的規則，例如對標示為假設的內容評分（未提案）。",
 "X-11": "個別邊界格的裁定（選擇性；QC 會標出）。",
 "X-12": "D 與規程的已知差異如何記錄（D 不動）。",
 "X-13": "把 DR 排除於 G3（OD-4：須完整退回 G2）（未提案）。",
}
ZH_REF = {
 "R1": ("意義感：部分（P）或衝突（X）連結沒有機械級別", "v0.2 把 P 對應 3、X 對應 2（等於替 DR09 預設最高 3）", "階梯不給 P 或 X 任何級別；研究者紀錄把連結在具名成分上解析成 R 或 E，否則棄權；意義感 2、3 級試行期不指派", "研究者指示（沒有獨立依據不得設最高 3）；部分實現核心成分可能與支持整體目標一樣強，所以「部分」本身沒有可辯護的級別；兩案都沒有衝突連結", "否（落實研究者指示）"),
 "R2": ("可管理性：「資源」指存取，不指說明", "v0.2：任何資訊或存取資源都給 3", "3 級需要明確的存取要求（使用者可到達或保留資料、功能或協助）；狀態提示、說明、預告與通知是 SOP 第 7 行自己列舉的可理解性例子，只在可理解性計入；沒有任何可管理性項目者為文件化缺席（2 級，N 閘門）", "每項功能計一次：同一段說明內容否則會同時抬高兩個構面", "是（改動 A1 條件式核准的「資訊型資源＝3」）"),
 "R3": ("2 級需要 N 閘門", "v0.2：核心文字沒有任何項目就給 2", "2 級需要具體的非假設核心文字，且所有項目都列為已核對（checked=…）；核心全是假設、文字含糊或有項目無法核對時棄權（absence_not_documented）", "低分必須是對「所規定的設計」的可辯護評估，不能是文字或證據缺席的結果", "是（新增限制）"),
 "R4": ("依據必須與等級相符；裁定紀錄結構化", "v0.2 只用文字說明各級依據", "檢查器拒絕與等級不符的依據（2＝N、3 至 5＝T、6＝U；意義感＝U），並從 JSON 紀錄讀取研究者裁定", "讓「低分來自文件化缺席、不來自缺證據」可由機器檢查", "否（格式）"),
}
ZH_AB = {
 "AB-1": "唯一候選特徵在標示為暫定設計假設的內容內，或整個核心都是這類假設（H1）",
 "AB-2": "DR 文字含糊，無法判定該特徵（QC 有開放的 VAGUE_REQUIREMENT）",
 "AB-3": "未決的衝突或優先規則決定該特徵",
 "AB-4": "意義感：無 S 或 L 的 goal_value 證據，或陳述的對象與 DR 的功能不符",
 "AB-5": "意義感：tier C 而無書面裁定，或 P、X 連結尚未由研究者紀錄解析",
 "AB-6": "唯一的支持是證據缺席",
 "AB-7": "僅 2 級：N 閘門不成立（核心不具體或有項目無法核對）",
}
ZH_ITEMS = {
 "comprehensibility": [("a", "狀態可見（系統狀態，或使用者自己資料與設定的狀態）"), ("b", "系統輸出的理由或來源（使用者自己的理由不是系統的理由）"),
                       ("c", "預告（事先告知系統將做什麼或顯示什麼）"), ("f", "呈現內容的清晰度（簡化、白話、結構化，使用者能掌握該做什麼）"),
                       ("e", "界限（使用者設定或 DR 明載、系統必須遵守的上限、時段、範圍或排程）：只算弱預期性"),
                       ("核心", "DR 自身的明載要求之一就是該特徵"), ("驗證", "有驗證條款針對該特徵"), ("開放依賴", "有未決的設計決定左右該特徵的內容")],
 "manageability": [("a", "選擇"), ("b", "調整"), ("c", "拒絕或停用"), ("d", "使用者操作的復原"),
                   ("e", "存取資源：DR 明確讓使用者可到達或保留資料、功能或協助（R2）"), ("A", "系統自動復原（使用者無需動作）"),
                   ("窄", "單一開關或二選一，沒有參數或範圍選擇"), ("驗證", "有驗證條款針對該機制"), ("開放依賴", "有未決的設計決定左右該機制的內容")],
 "meaningfulness": [("tier S", "goal_value 證據在 DR 自身核准的證據清單內"), ("tier L", "goal_value 證據只經連結 UR 取得"), ("tier C", "goal_value 證據只在同一情境"),
                    ("連結 R", "DR 實現使用者所表述的目標或價值"), ("連結 E", "DR 支持但不實現"), ("連結 P", "只實現該表述的一部分（未解析：無級別）"),
                    ("連結 M", "對象不符（棄權）"), ("連結 X", "與表述的目標衝突（未解析：無級別）"),
                    ("goal_value", "使用者明確的目標、價值、重要性或反思參與；偏好、情緒、困難、觀察與回溯不是")],
}
DIM_ZH = {"comprehensibility": "可理解性", "manageability": "可管理性", "meaningfulness": "意義感"}
READY_ZH = {"ready_for_pilot": "可試行", "ready_pending_confirmation": "可試行（待確認）", "needs_refinement": "需精進", "blocked_on_researcher": "等研究者"}
APPROVAL_ZH = {"A1": "A1", "A2": "A2", "A1 (clarification)": "A1（釐清）", "A1 (format)": "A1（格式）", "A2 and the round-40 instruction": "A2＋第 40 輪指示",
               "A2 (consequence of R1)": "A2（R1 的後果）", "A2 (researcher instruction)": "A2（研究者指示）", "A1 and A2": "A1、A2",
               "A1 and A2 (restates S-05, S-09)": "A1、A2（重述 S-05、S-09）"}
CHANGE_ZH = {"none": "無", "R1": "R1", "R2": "R2", "R3": "R3", "R4": "R4", "R2, R3": "R2、R3", "R3 (N-gate on level 2)": "R3（2 級的 N 閘門）",
             "R2 (resource means access)": "R2（資源＝存取）"}
STATUS_ZH = {"not authorized (A3)": "未授權（A3）", "open": "待決", "open; not required before D3 (default abstain)": "待決；D3 前不必要（預設棄權）",
             "not authorized": "未授權", "not proposed": "未提案", "optional": "選擇性"}
ZH_NONDEF = {
 "P-02": "DR 文字對該特徵的支持有多牢（設計的可檢驗性），不是測量什麼",
 "P-17": "「自主控制」程度的操作性讀法（單一開關給的控制少於參數或範圍選擇）",
 "P-08": "可用範圍頂端的證據充分性：設計評估加上收斂的使用者陳述",
 "P-06": "低分的可辯護性：具體文字中的文件化缺席，絕不是證據缺席",
 "P-14": "證據結構的限制：連結所依賴的結構不在 DR 自身清單內",
 "P-09": "SOP 要求 1 與 7 需案例證據檢視",
 "P-07": "宣告準則的稽核",
}


def jload():
    with open(os.path.join(HERE, "protocol_v0.3_candidate.json"), encoding="utf-8") as f:
        return json.load(f)


def _ex(e):
    return "—" if not e else f"{e['case']} {e['dr']}：{e['text']}"


def render(P=None):
    P = P or jload()
    L = []
    add = L.append
    add("# SOC 試行評分規程 v0.3（候選）")
    add("")
    add("- **狀態**：候選。研究者第 40 輪**條件式核准**候選的可理解性、可管理性與意義感證據準則，**僅限試行使用**。未驗證、未凍結、未套用到任何實際案例；D3 未授權；DR09 意義感未裁定；修訂 R2、R3 待研究者確認。")
    add("- 來源：`protocol_v0.3_candidate.json`（本檔的錨點、規則登錄、對應表由它產生；測試會比對）。合成資料。")
    add("- 不動：SOP、1–7 量尺、(x−1)/6、三構面完整性、權重、QFD 與乘法公式、Gate 門檻、引擎、提示詞、案例資料、歷史決定、v0.1 與 v0.2 試行檔案。")
    add("")
    add("## 1. 研究者決定（第 40 輪，逐字）")
    for k, v in P["researcher_decisions_round40"].items():
        add(f"- **{k}**：{v}")
    add("")
    add("## 2. 相對 v0.2 的修訂")
    add("| 編號 | 修訂 | v0.2 | 現在 | 理由 | 需要你確認 |")
    add("|---|---|---|---|---|---|")
    for rid, (t, was, now, why, conf) in ZH_REF.items():
        add(f"| {rid} | {t} | {was} | {now} | {why} | {conf} |")
    add("")
    add("## 3. 評分者程序")
    steps = ["讀 DR 核心文字；把標示為暫定設計假設的括號內容全部排除（H1）。",
             "可理解性與可管理性：列出核心文字中明載的項目，判定核心、驗證與開放依賴；若沒有任何項目，套用 N 閘門並列出已核對的項目。",
             "意義感：找 goal_value 證據（先 DR 自身清單，再連結 UR，再同情境），定 tier；說明連結類型，並指出使用者陳述的哪一部分與 DR 的哪一條款；連結是 M、P、X，或 tier C 而無裁定時棄權。",
             "每項功能只計一次：說明、狀態、預告只算可理解性；選擇、調整、拒絕、復原、存取只算可管理性；界限可算可理解性（預期性），它的調整算可管理性。",
             "寫出宣告準則 tag；評分必須等於宣告準則的階梯級別；強制棄權成立或無法說明理由時一律棄權。"]
    for i, s in enumerate(steps, 1):
        add(f"{i}. {s}")
    add("")
    add("## 4. 項目定義")
    for dim in ("comprehensibility", "manageability", "meaningfulness"):
        add(f"**{DIM_ZH[dim]}**")
        for k, v in ZH_ITEMS[dim]:
            add(f"- {k}：{v}")
        add("")
    add("### 4.1 項目與 SOP 定義用語對照（每個項目都要能指到 SOP 原文）")
    add("| 構面 | 項目 | SOP 用語 | SOP 行 |")
    add("|---|---|---|---|")
    for dim, items in P["definition_map"].items():
        for k, words in items.items():
            add(f"| {DIM_ZH[dim]} | {k} | {'、'.join(words)} | 第 {P['sop_lines'][dim]} 行 |")
    add("")
    add(f"R2 的依據：SOP 第 {P['r2_basis_quote']['line']} 行自己把「{P['r2_basis_quote']['quote'][2:]}」列為可理解性的例子，所以說明、狀態與預告只在可理解性計入。")
    add("")
    add("### 4.2 不在 SOP 定義內的元素（操作性修飾，需標示）")
    add("| 元素 | 作用 | 規則 |")
    add("|---|---|---|")
    for x in P["non_definition_elements"]:
        add(f"| {x['element']} | {ZH_NONDEF[x['rule']]} | {x['rule']} |")
    add("")
    add("### 4.3 級別與 SOP 暫定判讀詞")
    add("| 級 | " + " | ".join(P["sop_strength_words"]) + " |")
    add("|---|" + "---|" * len(P["sop_strength_words"]))
    add("| SOP 判讀詞 | " + " | ".join(P["sop_strength_words"].values()) + " |")
    add("")
    add("## 5. 逐級準則（候選 1–7 錨點；未驗證）")
    add("級別用語對照 SOP 的暫定判讀詞：2 低、3 偏低、4 中等、5 偏高、6 高。")
    add("")
    add("<!-- BEGIN:anchors -->")
    for dim in ("comprehensibility", "manageability", "meaningfulness"):
        add(f"### 5.{list(DIM_ZH).index(dim) + 1} {DIM_ZH[dim]}")
        add("| 級 | 操作準則 | 依據 | 足夠的證據 | 不確定與棄權條件 | 特徵例（不構成評分） |")
        add("|---|---|---|---|---|---|")
        for lvl, a in P["anchors"][dim].items():
            add(f"| {lvl} | {a['criteria']} | {a['basis'] or '—'} | {a['sufficient']} | {a['abstain_or_uncertain']} | {_ex(a['example'])} |")
        add("")
    add("<!-- END:anchors -->")
    add("特徵例只表示該 DR 的特徵符合該級準則（分析者編碼）；標「目前棄權」的格沒有被指派候選；D 的例子不是 D 的測試分數，D 的測試分數不被當作參考評分。")
    add("")
    add("## 6. 宣告準則 tag（寫在 system_level_rationale）")
    for k, v in P["tag_syntax_v0.3"].items():
        add(f"- {k}：`{v}`")
    add("")
    add("## 7. 強制棄權")
    for k, v in ZH_AB.items():
        add(f"- **{k}**　{v}")
    add("")
    add("## 8. 規則登錄與分類")
    add("<!-- BEGIN:registry -->")
    for layer, title in LAYERS:
        add(f"### {title}")
        rules = [r for r in P["rules"] if r["layer"] == layer]
        if layer == "SMPF_EXISTING":
            add("| 編號 | 內容 | 出處 | 對應 |")
            add("|---|---|---|---|")
            for r in rules:
                s = r["source"]
                loc = s["file"] + (f" 第 {s['line']} 行" if s.get("line") else "")
                add(f"| {r['id']} | {ZH[r['id']]} | {loc} | {', '.join(r['u']) or '—'} |")
        elif layer == "PILOT_CANDIDATE":
            add("| 編號 | 內容 | 核准 | 相對 v0.2 | 就緒度 | 對應 |")
            add("|---|---|---|---|---|---|")
            for r in rules:
                add(f"| {r['id']} | {ZH[r['id']]} | {APPROVAL_ZH[r['approval']]} | {CHANGE_ZH[r['change_from_v0.2']]} | {READY_ZH[r['readiness']]} | {', '.join(r['u']) or '—'} |")
        elif layer == "MAS_MECHANISM":
            add("| 編號 | 內容 | 出處 | 對應 |")
            add("|---|---|---|---|")
            for r in rules:
                add(f"| {r['id']} | {ZH[r['id']]} | {r['source']['file']} | {', '.join(r['u']) or '—'} |")
        else:
            add("| 編號 | 內容 | 狀態 | 對應 |")
            add("|---|---|---|---|")
            for r in rules:
                add(f"| {r['id']} | {ZH[r['id']]} | {STATUS_ZH[r['status']]} | {', '.join(r['u']) or '—'} |")
        add("")
    add("<!-- END:registry -->")
    add("## 9. 10 項模糊的對應")
    add("| 模糊 | 規則編號 |")
    add("|---|---|")
    for u, ids in P["ambiguity_map"].items():
        add(f"| {u} | {', '.join(ids)} |")
    add("")
    add("## 10. 限制")
    add("- 準則是候選：未驗證、未凍結；5 與 6 的界線最缺驗證；意義感低段（2、3 級）沒有錨點。")
    add("- 編碼是分析者在看過候選輸出後做的，不是獨立編碼；一致性結果有循環風險。")
    add("- 檢查器只能驗規則的必要條件與內部一致性；「DR 文字是否真的連結」與「理由是否足夠」仍需 QC 與人工。")
    add("- 兩案的設計假設標示程度不同（C 12/13 個 DR 有標示，D 1/12）；H1 照標示執行，無法使兩案的標示一致。")
    add("")
    return "\n".join(L)


if __name__ == "__main__":
    text = render()
    with open(os.path.join(HERE, "PROTOCOL_v0.3_candidate.md"), "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    print("written", len(text.splitlines()), "lines")
