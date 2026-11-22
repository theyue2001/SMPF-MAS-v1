from build_common import *
a13 = J("audit/a13_a14.json"); b = J("audit/a14b_scenarios.json"); a15 = J("audit/a15_interpretation.json")
import collections
sr = D2["soc_review"]; cnt = collections.Counter(x["verdict"] for x in sr)
bad = [x for x in sr if x["verdict"] != "consistent"]
bad_md = table(["DR","構面","AI 值","審查","理由","與其他 DR 的一致性"], [[x["requirement_id"], x["dimension"], x["ai_value"], {"inconsistent": "不一致", "uncertain": "不確定"}[x["verdict"]], short(x["reason"], 190), short(x.get("consistency_with_other_drs") or "—", 90)] for x in bad])
cross = table(["涉及 DR","構面","問題"], [["、".join(x["requirement_ids"]), x["dimension"], short(x["issue"], 200)] for x in D2["cross_dr_inconsistencies"]])
fam = a13["audit14_families"]
fam_md = table(["擾動族群","情境數","最低 τ-b","最低 Spearman","最大名次移動","第1名改變次數","前3最低重疊","前5最低重疊"],
  [[{"k": "k 單一等級（±1…跨級）", "r": "r 鄰近等級（含 0↔1）", "soc": "SOC ±1（僅 AI 候選／模擬格）"}[k], v["n"], f"{v['min_tau_b']:.3f}", f"{v['min_spearman']:.3f}", v["max_shift"], v["top1_changed"], v["top3_min_overlap"], v["top5_min_overlap"]] for k, v in fam.items()])
mc = a13["audit14_monte_carlo"]
mc_md = table(["第1名候選","出現頻率"], [[k, f"{v*100:.1f}%"] for k, v in mc["top1_frequency"].items()])
sc_md = table(["情境","τ-b（對基線 M）","第1名","第1名改變","前3重疊","前5重疊","最大名次移動"], [[k.replace("_"," "), v["tau_b"], "、".join(v["top1"]), "是" if v["top1_changed"] else "否", v["top3_overlap"], v["top5_overlap"], v["max_shift"]] for k, v in b["scenarios"].items()])
w_md = table(["SOC 構面權重","τ-b","第1名","第1名改變","前3重疊","名次反轉對數"], [[k, f"{v['tau_b']:.3f}", "、".join(v["top1"]), "是" if v["top1_changed"] else "否", v["top3_overlap"], v["reversals"]] for k, v in a13["audit14_soc_weights"].items()])
ab = a13["audit14_alpha_beta_P"]
ab_md = table(["α（QFD 權重；β=1−α）","P 排序 τ-b（對 M）","P 第1名","P 與基線 P 的 τ-b"], [[k, f"{v['vs_M_tau_b']:.3f}", "、".join(v["top1"]), f"{v['tau_b']:.3f}"] for k, v in ab.items()])
mp = a13["audit14_M_vs_P_vs_QFD"]
md = f"""# 交付 6：SOC 與排序敏感度報告（AUDIT 12–15）

> DEVELOPMENT / SIMULATED。本報告只說明**計算行為**與**對鄰近評估的敏感度**，不是經驗上的不確定度，也不替設計團隊選擇最終排序方法（M 為主要、P 為補充，皆由固定程式算出）。

## 1. SOC 評分的來源分離（AUDIT 12）
| 類別 | 格數 | 性質 |
|---|---|---|
| 受測者（participant）SOC 評分 | **0** | 尚無真實受測者心理支持資料 |
| SOC 代理的 AI 候選值（有理由與 Evidence ID） | **29** | 候選，不是心理支持結果 |
| SIMULATED 值（開發模擬） | **67** | **不是研究結果**；沒有證據依據，審查**沒有替它們評分、推測或補值** |

合計 96 格有值。SOC 分數的任何解讀都必須限定為「開發用模擬／AI 候選」，不得稱為使用者心理支持（S）的實證結果。

### 1.1 29 格 AI 候選值的一致性審查
一致 {cnt['consistent']}、不一致 {cnt['inconsistent']}、不確定 {cnt['uncertain']}。（審查代理另在 R6-D 因封包缺少理由欄而回報 0 格——那是我方封包缺陷，已用 R6-D2 重做，見 NOTES_process_breaches。）
{bad_md}

### 1.2 跨 DR 一致性問題（7 組）
{cross}

→ 這些是**待研究者確認的評分一致性問題**，沒有任何格被更動。核心模式：同樣的缺口（沒有覆寫機制、只有「想要」沒有目的），在不同 DR 有的被棄權、有的給了中間值 4。

## 2. 獨立計算驗證（AUDIT 13）
用 Python Fraction（精確分數）獨立重算，與系統值比對：h、Q、S、M、P 與三個排序**全部一致**（最大差 ≤1e-16）；權重與 α+β 皆為 1；關係表完整、無 null；k 與 SOC 皆為有效整數；DR06、DR08 的 Q 為 0（M=0，同分並列已記錄）。同分：M 並列 {len(a13['audit13']['ties_M'])} 組（例如 DR02／DR14 並列第5）。→ **計算正確；這不等於方法學有效。**

## 3. 綜合排序敏感度（AUDIT 14）
基線 M 前五名：{'、'.join(b['baseline_top5'])}；第1名 DR17 的 M＝{b['top_margin']['M_top1']:.3f}，第2名 DR18＝{b['top_margin']['M_top2']:.3f}，第3名＝{b['top_margin']['M_top3']:.3f}（差距很小）。

### 3.1 單一擾動族群
{fam_md}

### 3.2 蒙地卡羅（{mc['draws']} 次，種子 {mc['seed']}）
{mc['design']}。τ-b 中位數 {mc['median_tau_b']:.3f}、最小 {mc['min_tau_b']:.3f}。
{mc_md}
→ **DR17 只在約 {mc['top1_frequency']['DR17']*100:.0f}% 的擾動下仍居第1；第1名不穩定。**各 DR 的名次 5／50／95 百分位區間很寬（例如 DR17 為 1／2／7、DR18 為 1／3／10、DR22 為 1／4／10），呈現結果時應報告名次區間，而非單一名次。

### 3.3 針對性情境（k 與 r 提案；不改基線）
{sc_md}

重點：
- **佔位 k 的處理是最大的單一排名來源**：15 項佔位 k 全設為 3 時第1名變 DR31（τ-b 0.386）；設為 2 時 τ-b 0.717；移出計算時 0.800。
- 第1名對 **DR17×UR26（5→3）** 與 **DR17×UR14（9→7）** 各自單獨敏感（皆使 DR18 成為第1名）。
- 29 格審查者替代值全部套用 → 第1名 DR22（τ-b 0.741）。
- 3 個 0→1 的邊際候選合計影響很小（τ-b 0.961，第1名不變）——印證「矩陣稀疏不是主要風險」。
- 說明：k=null 的 UR 以「從 h 移除」處理只是一種情境，**不是核准的規則**（未評估≠0）。

### 3.4 SOC 構面權重與 α／β
{w_md}

基線 α=0.5（β=0.5）。
{ab_md}

M 對 P 的 τ-b＝{mp['M_vs_P']['kendall_tau_b']:.3f}（Spearman {mp['M_vs_P']['spearman_rho']:.3f}）；QFD-only 對 M 的 τ-b＝{mp['M_vs_QFD']['kendall_tau_b']:.3f}。α=0（只看 SOC）時 P 的第1名是 DR29，排序與 M 差異很大。→ **權重與 α／β 是研究者決定的參數，本審查不選擇。**

## 4. QFD×SOC 方法學詮釋（AUDIT 15）
- M＝Q×S：只要 Q=0 或 S=0，則 M=0（**非補償式**）。DR06、DR08（Q=0）因此 M=0，與 S 高低無關。
- P＝αQ+βS（補充）：允許補償。例：DR01（Q=1、S=0.333）在 M 排第4、P 排第2——兩種方法揭露不同面向。
- 解讀界線：Q 是**相對**重要度（Min–Max，最小的 h 被映射為 0 並不表示「無重要性」，報告已含「相對零」註記）；S 是相對的心理支持，且目前 S 皆為 AI 候選／模擬值。
- 文字稽核：沒有「已驗證／最佳／較優」之類的優越性主張；P 標示為補充；與「正式核准」相關的字樣皆為否定語境（我的啟發式曾誤報，已人工確認為偽陽性）。
- 因此：**排名只是在一組假設下的計算結果，不是設計價值的證明。**
"""
write("06_SOC與排序敏感度報告.md", md)
