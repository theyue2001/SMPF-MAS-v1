from b6_common import *
E2 = J(R6 / "agent_tasks/r6_E2_roof_recheck/output.json"); e2 = {v["ref"]: v for v in E2["verdicts"]}
VZ = {"agree": "同意審查者提案", "disagree": "不同意審查者提案（維持現行）", "uncertain": "不確定"}
lc = J(R6 / "audit/a19_g2_release.json")
roof = {r["pair"]: r for r in C6["roof_review"]}
def objs(*drs):
    out = []
    for d in drs:
        for n in (DR[d]["primary_need_ids"] or []) + (DR[d]["secondary_need_ids"] or []):
            out.append(f"{n} {UR[n]['text']}")
    return "；".join(dict.fromkeys(out))
ASSUME = [
 ("QI-G2-EE1795D0", "DR08", "使用者需要居家以外的開放區域降溫", "A 使用者需求證據（未支持）；C 技術可行性（可在非封閉空間降溫，unverified）", ["E-SRC-INT01-0035"],
  "E-0035 語意不連貫（攜帶式冷氣、杜拜、沙漠），沒有任何未滿足後果；UR07 本身是研究者推論。需求面無證據。",
  "維持阻擋（R07：無證據的需求面假設不得靜默接受）。C 類（非封閉空間降溫）單獨成立時不會阻擋；本項阻擋來自 A。",
  "(a) 補訪談 P04 釐清情境與目的；(b) 研究者核准為 ACCEPTED_LIMITATION（標示清楚）；(c) 在 G2 排除 DR08（依規則）。"),
 ("QI-G2-A1D29C10", "DR26", "偏好單純功能的使用者願意以模式切換取代單純產品", "A 需求（偏好單一化功能：有 P04、P07 的直接陳述）已支持；B 設計機制（以模式切換實現單純）接受度無證據", ["E-SRC-INT01-0033", "E-SRC-INT01-0034", "E-SRC-INT01-0059"],
  "E-0033、E-0034、E-0059 支持『有人不要額外智慧功能』；沒有任何證據顯示這些人接受『模式切換』而非單純產品。",
  "我的獨立分類偏 B（機制接受度），而非 A。依 R11 字面：mechanism 且狀態為 needs_evidence → 阻擋；若認定為『部分有證據支持的設計機制』（需求有證據、機制待驗）則不阻擋。這是規則詮釋（D-18），不是我能決定的事。",
  "(a) 研究者裁定本假設屬需求面或機制面；(b) 若屬機制面，且接受『部分有證據支持』，改列 partly_supported（不阻擋）；(c) 補訪談偏好單純者是否接受模式切換；(d) 核准 ACCEPTED_LIMITATION。"),
 ("QI-G2-A84CBC55", "DR32", "使用者想知道智慧功能的實際效用", "A 使用者需求證據（未支持）；C 可量測並呈現效果（unverified）；D 效果未驗證", ["E-SRC-INT01-0065", "E-SRC-INT01-0066"],
  "E-0066 只說『有感覺 但不知道實際效用』，是狀態描述，沒有說想被說明；UR31 本身是研究者推論，僅 P08 一人。",
  "維持阻擋（A 類）。C、D 類單獨成立時不阻擋；本項阻擋來自需求面無證據。",
  "(a) 補訪談 P08 與其他受訪者是否想被說明；(b) 研究者核准 ACCEPTED_LIMITATION；(c) 排除 DR32。"),
]
CONFL = [("DR05~DR17", "預冷時房間必然無人；若無人自動關機沒有例外，預冷會被取消"), ("DR06~DR08", "定點小範圍降溫與整區域降溫範圍方向相反，同機難同時最佳化"),
         ("DR11~DR16", "手動優先與習慣學習自動調整在設定控制權上牽制"), ("DR16~DR26", "單純模式關閉所有額外智慧功能，與習慣學習直接互斥")]
CD = {"DR05~DR17": ("DR05", "DR17"), "DR06~DR08": ("DR06", "DR08"), "DR11~DR16": ("DR11", "DR16"), "DR16~DR26": ("DR16", "DR26")}
md = ["# 交付 8｜G2 七項阻擋的解決報告（第六輪B）",
      "> DEVELOPMENT／SIMULATED 標示維持。**沒有解除任何阻擋、沒有降級、沒有替研究者寫 resolved 紀錄。**G2 放行維持 BLOCKED（7 項阻擋、12 項不阻擋）；任何套用後在**同一個 Gate（G2）**重驗。",
      "## 1. 判定原則（R07、R11）",
      "- 假設依四個概念分開判斷：A 使用者需求證據、B 設計機制理由、C 技術可行性、D 實際效果。**只有 C 或 D（有文件記載、尚未測試）不會單獨阻擋 G2**；A（無證據的需求面假設）、無證據的重大機制、材料性安全／隱私風險與未解決高風險衝突才阻擋。",
      "- 本報告對七項逐一用 A–E 分類（E＝材料性安全或隱私風險），並檢查引擎的分類是否與 R07／R11 一致；不一致處只列為詮釋問題，不自行改規則或改程式。",
      "## 2. 三項設計假設（DR08、DR26、DR32）",
      table(["議題", "DR", "假設", "A–E 分類（獨立判斷）", "原始證據（逐字）", "證據說了什麼", "與 R07／R11 是否一致、結論", "解除的路徑（都需研究者）"],
            [[i, d, a, cls, "；".join(quote(e) for e in ev), what, verdict, paths] for i, d, a, cls, ev, what, verdict, paths in ASSUME]),
      "**E 類（材料性安全／隱私）**：三項都不是；DR 的隱私風險另列於強制設計審查（DR05、06、10、16、17、19、31 等），不是 G2 阻擋的原因。",
      "## 3. 四組高影響 DR 衝突",
      "屋頂不進入 Q／S／M／P；改屋頂只影響 G2 衝突狀態與放行（R11），不使 G3／G4 數值過期。若解決方案改寫 DR 的內容（例如 DR11 的手動優先期間、DR05 的預冷例外），該 DR 的 SOC 依 R13 過期並須重評。"]
for pair, why in CONFL:
    r = roof[pair]; a, b = CD[pair]; v = e2[f"ROOF-{pair}"]
    md += [f"### {pair}（現行 strong_negative；G2 阻擋）",
           table(["項目", "內容"], [["衝突說明", r["cause"]], ["受影響的使用者目標", objs(a, b)], ["相關情境", "；".join(r["applicable_scenarios"])],
                                  ["使用者證據 vs 設計推論", r["evidence_vs_inference"]], ["提案的運作規則（未實施）", "；".join(r["trigger_rules"])],
                                  ["可能的替代方案", "；".join(r["alternative_solutions"])], ["剩餘風險", "；".join(r["remaining_risks"])],
                                  ["審查者的處理建議", r["reason"]], ["獨立覆核（更正封包 R6-E2）", VZ[v["verdict"]]],
                                  ["需要的人工決定", r["decision_authority"] + "；預設行為、trigger_conditions 與 acceptance_criteria 都要寫成 resolved 紀錄"],
                                  ["重驗程序", "以 post-run-correction 的 conflict_state 紀錄（研究者具名）寫入；在同一個 G2 重驗（revalidate）；屋頂變更不使 G3／G4 數值過期；若同時改 DR 內容，該 DR 的 G3 過期。"]])]
nb = lc["nonblocking"]
md += ["## 4. 不阻擋的 12 項（不要求研究者逐項決定）",
       table(["議題", "對象", "類型", "生命週期"], [[x["issue_id"], x["subject"], x["type_zh"], x["lifecycle"]] for x in nb]),
       "這 12 項是部分有證據支持的設計機制、有標示的效果假設或有文件記載的技術可行性；它們留在議題登錄，不需要為了解除 BLOCKED 逐項決定，但也**不是已解決**。",
       "## 5. 結論",
       "- 七項阻擋全部維持。真正需要研究者決定的只有：(1) DR08、DR32 的需求面（補訪談或核准限制）；(2) DR26 假設屬 A 或 B（規則詮釋，D-18）；(3) 四組衝突的預設行為（設計團隊）。",
       "- 沒有任何一項是『未測試的技術實作單獨造成阻擋』；若有，應依 R07／R11 改列不阻擋。本次核對沒有發現這種誤判。"]
write("08_G2阻擋解決報告.md", "\n".join(md))
