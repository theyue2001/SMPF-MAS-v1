#!/bin/bash
# R3 真人審查：三個暫停中的 G2 請求（build9、build10、網站串接實跑）｜DEVELOPMENT，合成案例 SYN_R3_LAUNDRY_CC
#
# 兩種用法：
#   bash R3_真人審查_G2.sh show   只讀：列出三個請求目前的狀態與不可豁免議題，不寫入任何東西（任何人都可以執行）
#   bash R3_真人審查_G2.sh        填好下方欄位後，由審查者本人在自己的「終端機」App 執行；確認 (y/N) 後才寫入
#
# 每個請求的內容、證據、選項與後果：同資料夾的 R3_真人審查單_G2.md
# 也可以改用本機審查介面（瀏覽器，127.0.0.1），指令見審查單第 1 節。
#
# 這份檔案由 Claude Code 準備，所有「審查者」「決定」「理由」欄位都是空的，必須由審查者本人判斷後填寫。
# Claude Code 沒有、也不會代填；在 Claude Code 裡執行寫入會被拒絕。模擬值不能代替這裡的任何決定。

REVIEWER_ID=""          # 審查者本人的姓名或代號（指定審查者：廖千岳）
REVIEWER_ROLE="researcher"

# 不想處理某一個請求，就把它的 DO_ 改成 no。
# 決定只能是 accept、request_revision、pause、explicitly_not_evaluate
#   accept：ISSUE_IDS 留空 = 接受這個請求的「全部」議題；不可豁免議題只能點名接受（審查單有說明）
#   request_revision：ISSUE_IDS 留空 = 退回審查單列出的議題；退回第二階段（QFD 轉譯代理）
#   explicitly_not_evaluate：SUBJECTS 要填 DR（例如 "DR06"），這些 DR 不進評估
#   pause：維持暫停
# 理由（RATIONALE）會原樣存進紀錄；退回時，代理會讀到這段文字。

DO_B9=yes
B9_DECISION=""          # build9（2026-12-02 新請求）：roof:DR09~DR10 高風險／高衝突，DR09、DR10 降重大（R3_SELF_DOWNGRADE）
B9_RATIONALE=""
B9_ISSUE_IDS=""
B9_SUBJECTS=""

DO_B10=yes
B10_DECISION=""         # build10（2026-12-02 新請求）：roof:DR09~DR10 高衝突，DR03、DR10 降重大（R3_SELF_DOWNGRADE）
B10_RATIONALE=""
B10_ISSUE_IDS=""
B10_SUBJECTS=""

DO_WEB=yes
WEB_DECISION=""         # 網站串接實跑：DR04、DR06、DR10 重大假設未決＋語意 QC 未執行（accept 無效，見審查單）
WEB_RATIONALE=""
WEB_ISSUE_IDS=""
WEB_SUBJECTS=""

# =====================================================================
# 以下不用改
# =====================================================================
REPO=/Users/adat/SMPF-MAS-v1-r3int
PY=/opt/miniconda3/bin/python
[ -x "$PY" ] || PY=python
RUN_B9=/Users/adat/SMPF_R3_ISOLATION_DEV/ISO-DEV-20261201T020101Z-226f/B_SMPF_MAS/runs/SYN_R3_LAUNDRY_CC/B1/RUN-20261201T022302-463904
RUN_B10=/Users/adat/SMPF_R3_ISOLATION_DEV/ISO-DEV-20261201T031704Z-25eb/B_SMPF_MAS/runs/SYN_R3_LAUNDRY_CC/B1/RUN-20261201T032505-bab1c7
RUN_WEB=/Users/adat/SMPF_R3_ISOLATION_DEV/ISO-DEV-20261201T055407Z-1024/B_SMPF_MAS/runs/SYN_R3_LAUNDRY_CC/B1/RUN-20261201T055501-ad1c01
REQ_B9=REQ-G2-20261202T034025-4cd245   # 2026-12-02；舊請求 REQ-G2-20261201T024624-932d66 已由研究者退回
REQ_B10=REQ-G2-20261202T035005-b05cb5  # 2026-12-02；舊請求 REQ-G2-20261201T034800-c5c984 已由研究者退回
REQ_WEB=REQ-G2-20261201T063759-80a120
REV_B9="28abfe3950663e54 5b4c864fb7007729 40db4f54f0ef5312 c367946a1457f618"
REV_B10="339d95f10d94ee78 989d9f0257683e5c c03bd8168ac27a35"
REV_WEB="d74676ce15002fc3 6599077c851c3521 b4c38056b54cd163"
KEYS=(B9 B10 WEB)
LABEL_B9="build9"; LABEL_B10="build10"; LABEL_WEB="網站串接實跑"

cd "${REPO}" || { echo "找不到 ${REPO}"; exit 1; }

show_one() {  # $1 = run dir, $2 = request id, $3 = label
  "$PY" -m smpf_mas review "$1" 2>/dev/null | "$PY" -c "
import json, sys
from collections import Counter
req, label = sys.argv[1], sys.argv[2]
qs = [q for q in json.load(sys.stdin) if q['request_id'] == req]
if not qs:
    print(f'{label}：請求 {req} 已不在開啟中（可能已有人決定）。'); sys.exit(0)
q = qs[0]
nw = [i for i in q['issues'] if not i['waivable']]
print(f\"{label}：{req}｜{q['gate_id']}｜{q['status']}｜議題 {len(q['issues'])} 項（不可豁免 {len(nw)}）｜可選 {'/'.join(q['allowed_decisions'])}\")
for i in nw:
    print(f\"    不可豁免 {i['issue_id']}  {i['code']}  {i['subject']}\")
print('    可豁免：' + '、'.join(f'{c} {n}' for c, n in Counter(i['code'] for i in q['issues'] if i['waivable']).most_common()))
" "$2" "$3"
  "$PY" -m smpf_mas run-owner "$1" 2>/dev/null | "$PY" -c "
import json, sys
o = json.load(sys.stdin).get('ownership') or {}
print('    目前沒有工作階段持有這個 run' if not o.get('owned') else '    注意：目前有工作階段持有這個 run，請先告訴 Claude Code 釋放')"
}

if [ "${1:-}" = show ]; then
  for k in "${KEYS[@]}"; do eval "show_one \"\$RUN_$k\" \"\$REQ_$k\" \"\$LABEL_$k\""; done
  exit 0
fi

if [ -n "${CLAUDECODE:-}" ]; then
  echo "拒絕：寫入要由審查者本人在自己的終端機執行，不能在 Claude Code 裡執行（只讀的 show 可以）。"; exit 1
fi

errs=()
[ -n "${REVIEWER_ID}" ] || errs+=("REVIEWER_ID：請填審查者本人的姓名或代號")
any=no
for k in "${KEYS[@]}"; do
  eval "do=\$DO_$k d=\$${k}_DECISION r=\$${k}_RATIONALE s=\$${k}_SUBJECTS lab=\$LABEL_$k"
  [ "$do" = yes ] || continue
  any=yes
  case "$d" in accept|request_revision|pause|explicitly_not_evaluate) ;;
    *) errs+=("${lab}：決定要填 accept、request_revision、pause 或 explicitly_not_evaluate（不處理就把 DO_${k} 改成 no）");; esac
  [ -n "${r}" ] || errs+=("${lab}：理由沒填")
  [ "${d}" != explicitly_not_evaluate ] || [ -n "${s}" ] || errs+=("${lab}：explicitly_not_evaluate 要填 SUBJECTS")
  if [ "$k" = WEB ] && [ "$d" = accept ]; then
    errs+=("網站串接實跑：這個請求有不可豁免的重大假設未決與「語意 QC 未執行」，引擎不接受 accept；請改選其他決定（見審查單）")
  fi
done
[ "$any" = yes ] || errs+=("三個 DO_ 都是 no，沒有要寫入的決定")
if [ ${#errs[@]} -gt 0 ]; then
  echo "還有欄位沒填好，什麼都沒有寫入："; printf '  - %s\n' "${errs[@]}"; exit 1
fi

all_ids() {  # 一個請求的全部議題 ID
  "$PY" -m smpf_mas review "$1" | "$PY" -c "
import json,sys
print(' '.join(i['issue_id'] for q in json.load(sys.stdin) if q['request_id']==sys.argv[1] for i in q['issues']))" "$2"
}
ids_for() {  # $1 = B9 | B10 | WEB
  local d ids; eval "d=\$$1_DECISION ids=\$$1_ISSUE_IDS"
  if [ -n "$ids" ]; then echo "$ids"; return; fi
  if [ "$d" = accept ]; then eval "all_ids \"\$RUN_$1\" \"\$REQ_$1\""; return; fi
  if [ "$d" = request_revision ]; then eval "echo \$REV_$1"; return; fi
  echo ""
}

echo "================ 請確認 ================"
echo "審查者：${REVIEWER_ID}（${REVIEWER_ROLE}），管道 cli（本人在終端機輸入）"
for k in "${KEYS[@]}"; do
  eval "do=\$DO_$k d=\$${k}_DECISION r=\$${k}_RATIONALE s=\$${k}_SUBJECTS lab=\$LABEL_$k"
  [ "$do" = yes ] || continue
  ids=$(ids_for $k); cnt=$(echo $ids | wc -w | tr -d ' ')
  echo "${lab}：${d}｜理由：${r}"
  [ -z "${ids}" ] || echo "     點名議題 ${cnt} 項"
  [ -z "${s}" ] || echo "     DR：${s}"
done
echo "========================================"
read -r -p "以上是我本人的判斷，確定寫入？(y/N) " yn
[ "${yn}" = y ] || [ "${yn}" = Y ] || { echo "已取消，什麼都沒有寫入。"; exit 0; }

for k in "${KEYS[@]}"; do
  eval "do=\$DO_$k d=\$${k}_DECISION r=\$${k}_RATIONALE s=\$${k}_SUBJECTS run=\$RUN_$k req=\$REQ_$k lab=\$LABEL_$k"
  [ "$do" = yes ] || continue
  ids=$(ids_for $k)
  args=(--request "$req" --decision "$d" --reviewer-id "$REVIEWER_ID" --reviewer-role "$REVIEWER_ROLE" --rationale "$r")
  [ -z "$ids" ] || args+=(--issue-ids $ids)
  [ "$d" != request_revision ] || args+=(--target-stage stage2)
  [ -z "$s" ] || args+=(--subjects $s)
  echo ">>> ${lab} G2：${d}"
  "$PY" -m smpf_mas decide "$run" "${args[@]}" \
    || { echo "${lab} 被引擎拒絕；請把上面的訊息原樣交給 Claude Code。前面已寫入的決定會保留。"; exit 1; }
done
echo "完成。請回到 Claude Code 說「審查已記錄」，之後的派發與補測由 Claude Code 接手。"
