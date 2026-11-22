from build_common import *
import findings_data as fd, collections
CHECKS = [
 (1, "證據完整性", "G1", "PASS", "69＝69 筆逐筆一致；45 被引用、24 未引用（23 context_only、1 含糊）", ["F-F09", "F-C02", "F-C03"], "—"),
 (2, "UR 完整性", "G1", "NEEDS_REVIEW", "8 項讀偏／過度概括；1 個缺漏候選（覆核不確定）", ["F-D01", "F-D02"], "研究者"),
 (3, "UR 拆分／合併（含 UR13）", "G1", "NEEDS_REVIEW", "5 拆分候選、0 合併；覆核 3 同意、2 不確定（UR13、UR29）", ["F-D03"], "研究者"),
 (4, "兩層分類", "G1", "NEEDS_REVIEW", "32／33 同意；UR32 經驗層兩者皆缺證據（覆核不確定）", ["F-D04"], "研究者"),
 (5, "矛盾需求", "G1", "NEEDS_REVIEW", "10 對皆可共存；新辨識 6 對尚未登記 need_tension", ["F-E06"], "研究者"),
 (6, "k 分數（含 15 項佔位 k=1）", "G2", "FAIL", "「k 皆由證據導出」未達成：15／33 為研究者佔位規則（已誠實標示，非軟體缺陷）；提案改 null，覆核 15／15 同意", ["F-B01", "F-D07", "F-A04"], "研究者"),
 (7, "DR 品質", "G2", "NEEDS_REVIEW", "32 中 7 項有問題；覆核 5 同意、2 不確定", ["F-D08"], "研究者"),
 (8, "UR→DR 覆蓋（四軌分離）", "G2", "NEEDS_REVIEW", "UR07、31→UNCERTAIN；UR23、24→PARTIAL；UR14-B、UR13-B 無 DR", ["F-D09"], "研究者"),
 (9, "完整 33×32=1056 矩陣（含 103 階段B）", "G2", "PASS", "1056／1056 已評估；101 維持、1 下調；無非零配額", ["F-F01"], "—"),
 (10, "關係強度／重複計入", "G2", "NEEDS_REVIEW", "DR17×UR26、DR17×UR14 重複計入風險；r 不應以證據強度調整（B）；第1名對此兩格敏感", ["F-B02", "F-D10", "F-D11"], "研究者"),
 (11, "屋頂矩陣 496 對", "G2", "NEEDS_REVIEW", "24 對已評估（6 對有異議）、4 對 null、10 對建議篩選；4 組衝突維持阻擋", ["F-D12", "F-D13", "F-F02"], "設計團隊／研究者"),
 (12, "SOC 評分（29 AI＋67 模擬）", "G3", "NEEDS_REVIEW", "29 格中 21 一致／3 不一致／5 不確定；67 模擬值不得當研究結果；受測者 SOC＝0（該部分 NOT_TESTABLE）", ["F-D14", "F-C04", "F-A02"], "研究者"),
 (13, "獨立計算驗證", "G3／G4", "PASS", "Fraction 重算全部一致", ["F-F03"], "—"),
 (14, "綜合排序敏感度", "G4", "NEEDS_REVIEW", "第1名不穩定（DR17 僅 39.3%）；佔位 k 是最大單一來源", ["F-D15"], "設計團隊"),
 (15, "QFD×SOC 方法學詮釋", "G4", "PASS", "M 非補償、P 補充、無優越性主張", ["F-F04"], "—"),
 (16, "七代理權限", "全階段", "PASS", "引擎層強制；提示層偏差（稽核子代理多寫檔）已記錄", ["F-F05", "F-C05"], "—"),
 (17, "風險偵測（歷史 8 vs 現行 10）", "G2", "NEEDS_REVIEW", "DR10 有條件成立、DR17 偏弱；偏過度 9、偏不足 0", ["F-D16"], "具名覆核者"),
 (18, "議題生命週期", "G1–G4", "NEEDS_REVIEW", "VERIFIED_RESOLVED=0；153 closure_unverified；229 REVISION_APPLIED", ["F-E01", "F-A09"], "研究者"),
 (19, "階段 Gate 治理", "G1–G4", "NEEDS_REVIEW", "G2 BLOCKED 七項全維持；歷史核准未標模擬已向前修復", ["F-E02", "F-E03", "F-A05", "F-A06"], "研究者／設計團隊"),
 (20, "人工監督與模擬", "G2–G4", "NEEDS_REVIEW", "「33／33 reviewed」已更正為 18＋15；強制審查 0 項由實際具名覆核者完成", ["F-A04", "F-E04", "F-E05"], "具名覆核者"),
 (21, "Schema 與狀態完整性", "全階段", "PASS", "43／43", ["F-F06", "F-A07"], "—"),
 (22, "依賴重算（副本注入）", "全階段", "PASS", "k／r→G4；DR→G3；順序強制", ["F-F07"], "—"),
 (23, "可重複性與異常輸入", "全階段", "PASS", "三次輸出相同；異常輸入全拒絕", ["F-F08"], "—"),
 (24, "回歸測試", "全階段", "PASS", "全數通過、5 略過已解釋；Excel 公式重算 NOT_TESTABLE（無 LibreOffice／pycel）；測試≠方法學有效", ["F-C06", "F-A08"], "—"),
 (25, "PDF／Excel／中繼資料", "輸出", "PASS", "修復 A01、A02、A03、A06、A09、A10 後通過；僅一個整合 Quality House；殘餘：頁面標題起源版本標記（D）", ["F-A01", "F-A02", "F-A03", "F-A09", "F-A10", "F-D17", "F-C07"], "研究者（D17）"),
]
cnt = collections.Counter(c[3] for c in CHECKS)
rows = [[n, name, gate, st, short(ev_, 120), "、".join(fs), auth] for n, name, gate, st, ev_, fs, auth in CHECKS]
md = f"""# 交付 2：25 項稽核矩陣

狀態定義：**PASS**＝準則在稽核對象上達成；**FAIL**＝準則未達成（原因在「證據」欄；FAIL 不一定是軟體缺陷）；**NEEDS_REVIEW**＝需要研究者／設計團隊／具名覆核者的判斷，未預設結果；**NOT_TESTABLE**＝本環境無法檢驗（已寫在該列證據中，目前沒有整項 NOT_TESTABLE，僅有子項：Excel 公式重算、受測者 SOC）。

統計：PASS {cnt['PASS']}、FAIL {cnt['FAIL']}、NEEDS_REVIEW {cnt['NEEDS_REVIEW']}、NOT_TESTABLE {cnt['NOT_TESTABLE']}（共 25）。

**重要**：PASS 只表示該項檢查通過，不代表整個研究結果有效。DEVELOPMENT／SIMULATED 結果永遠不是正式結果。

{table(["#","檢查","階段","狀態","證據摘要","對應發現","剩餘決定權"], rows)}
"""
write("02_25項稽核矩陣.md", md)
json.dump([dict(zip(["n","check","stage","status","evidence","findings","authority"], c)) for c in CHECKS], open(OUT/"02_25項稽核矩陣.json","w"), ensure_ascii=False, indent=1)
# ------------- findings log
by = collections.Counter(x["cls"] for x in fd.F)
sev = collections.Counter(x["severity"] for x in fd.F)
summ = table(["分類","說明","件數"], [[k, fd.CLS[k], by.get(k, 0)] for k in "ABCDEF"])
body = []
for x in fd.F:
    body.append(f"""### {x['id']}｜{x['cls']} {fd.CLS[x['cls']]}｜嚴重度：{x['severity']}
- 階段／代理：{x['stage']}／{x['agent']}（對應檢查 #{x['check']}）
- 證據／程式位置：{x['location']}
- 問題：{x['problem']}
- 建議修正：{x['recommendation']}
- 是否已套用：{x['applied']}
- 獨立驗證結果：{x['verification']}
- 剩餘決定權：{x['authority']}
""")
md = f"""# 交付 3：逐項證據與決策日誌（發現清單）

每一筆含：ID、受影響階段／代理、證據或程式位置、問題、嚴重度、建議修正、是否已套用、獨立驗證結果、剩餘決定權。

分類：A 確認的軟體缺陷｜B 方法學不一致｜C 證據限制｜D 不確定的分析判斷｜E 需研究者決定｜F 行為正確。
**只有 A 類與明確授權的決定性不一致被自動修復；B／C／D／E 類全為提案或揭露，沒有修改任何已核准的研究判斷。**

總數 {len(fd.F)} 筆；嚴重度：{'、'.join(f'{k} {v}' for k,v in sev.items())}。
{summ}

{chr(10).join(body)}
"""
write("03_逐項證據與決策日誌.md", md)
json.dump(fd.F, open(OUT/"03_逐項證據與決策日誌.json","w"), ensure_ascii=False, indent=1)
