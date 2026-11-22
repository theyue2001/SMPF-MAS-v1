from b6_common import *
MC = J(R6 / "audit/a13_a14.json")["audit14_monte_carlo"]
base = SC["baseline_rank"]
rows = [[n, "、".join(x["top1"]), "、".join(x["top5"]), x["tau_b"], x["top3_overlap"], x["top5_overlap"], x["rank_reversals"], x["max_shift"]] for n, x in SC["scenarios"].items()]
nb = [[n, "、".join(x["top1"]), x["tau_b"], x["top3_overlap"], x["top5_overlap"], x["rank_reversals"]] for n, x in SC["neighbors"].items()]
ir = [[x["cell"], f"{x['from']}→{x['to']}", "、".join(x["top1"]), "是" if x["top1_changed"] else "否", "是" if x["top3_changed"] else "否", x["tau"]] for x in SENS["r_influential"]]
ik = [[x["ur"], f"{x['from']}→{x['to']}", "、".join(x["top1"]), "是" if x["top1_changed"] else "否", "是" if x["top3_changed"] else "否", x["tau"]] for x in SENS["k_influential"]]
ids = sorted(base, key=lambda r: base[r])
iv = SCEN_OLD["rank_interval"]
md = ["# 交付 9｜排名敏感度比較（第六輪B；假設情境，不是核准結果）",
      "> 公式未改（h＝Σk·r、Min–Max Q、(x−1)/6、S＝Σw·norm、M＝Q×S 為主、P＝αQ＋βS 為補充）；用釘選的計算模組。k 為 null 的 UR 以『自 h 移除』處理**只是診斷情境，不是核准規則**（未評估≠0）。所有排名都是**假設情境**，不是核准發現；現行基線只作對照。",
      "## 1. 情境比較（對現行基線的 M 排序）", table(["情境", "第 1 名", "前 5 名", "Kendall τ-b", "前 3 重疊", "前 5 重疊", "名次反轉對數", "最大名次移動"], rows),
      f"蒙地卡羅（第六輪，1500 次，只擾動一個合法相鄰等級）：第 1 名 DR17 出現 {MC['top1_frequency']['DR17']:.1%}、DR18 {MC['top1_frequency']['DR18']:.1%}；τ-b 中位數 {MC['median_tau_b']:.3f}、最小 {MC['min_tau_b']:.3f}。第 1 名不穩定。",
      "## 2. 未解決佔位 k 的影響",
      "- 15 項佔位 k 全不提供：第 1 名仍 DR17，τ-b 0.800；全設 2：τ-b 0.717；全設 3：第 1 名變 DR31、τ-b 0.386。**把缺證據當成任何固定值都會移動排名；缺證據不等於 1。**",
      "- 單獨把任何一項佔位改為不提供，第 1 名都不變——不確定性來自 15 項集體，不是某一項。",
      "- 引擎行為：任何 k 未評分時狀態為 importance_missing，**不產生 Q／M／P 與三排序**；上列情境是引擎外的診斷計算。",
      "## 3. 有影響力的 UR（k 往相鄰一級移動會改變前 3 名組成或第 1 名）", table(["UR", "k 變更", "新第 1 名", "第 1 名改變", "前 3 名組成改變", "τ-b"], ik),
      "## 4. 有影響力的 UR–DR 關係（r 往相鄰一級移動會改變前 3 名組成或第 1 名）", table(["格", "r 變更", "新第 1 名", "第 1 名改變", "前 3 名組成改變", "τ-b"], ir),
      "## 5. 13 格獨立重評的相鄰等級掃描（兩個相鄰等級都站得住腳者，兩邊都列）", table(["格與方向", "第 1 名", "τ-b", "前 3 重疊", "前 5 重疊", "名次反轉對數"], nb),
      f"其中 {sum(1 for x in SC['neighbors'].values() if x['top1'] != SC['scenarios'][list(SC['scenarios'])[0]]['top1'])}／{len(SC['neighbors'])} 個相鄰情境改變第 1 名。",
      "## 6. 名次區間（跨第六輪決定包的 10 個情境）", table(["DR", "現行名次", "最小～最大名次"], [[r, base[r], f"{iv[r][0]}～{iv[r][1]}"] for r in ids[:10]]),
      "## 7. 解讀",
      "- 第 1 名 DR17 對 UR26 的 k（3→2）、DR17×UR26（5→3）、DR17×UR14（9→7）任何一個單獨移動都會改變；但**獨立重評並不支持其中兩個（DR17×UR14 維持 9；DR17×UR26 兩級都站得住腳）**，UR26 的 k 獨立重評為 3。換言之：分歧不在計算，在於證據允許兩種合理詮釋——這正是需要研究者決定的地方。",
      "- 呈現結果時應報告名次區間與情境，不要只報一個名次。"]
write("09_排名敏感度比較.md", "\n".join(md))
