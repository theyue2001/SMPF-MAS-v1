#!/bin/bash
# QFD1 + B1-GEN5 + BUD1 manual update (engine 0.42.0) - THE RESEARCHER RUNS THIS IN THEIR OWN TERMINAL.
# Claude Code is not allowed to write to 02_SMPF_Method_Rules/ and 05_Workflow_and_Stage_Gates/, so the three revised
# manual files are prepared next to this script and this script puts them in place - only if the live files are exactly
# the versions the proposal was written against. It also copies the same texts into the package templates
# (configs/isolation/templates: B1 manual; common rules for A and B1 - identical in both). It makes a backup first,
# never edits any other file, and does not commit. After it: git diff --stat ; read the files ; commit them yourself.
set -euo pipefail
REPO=/Users/adat/SMPF-MAS-v1-ra2
HERE="$REPO/docs/r3_qfd1_bud1_proposed"
R3_REL="02_SMPF_Method_Rules/R3_03_多代理系統操作規則.md"
HI_REL="05_Workflow_and_Stage_Gates/02_人工介入與狀態回復.md"
CM_REL="02_SMPF_Method_Rules/00_兩組共同分析規則_R3.md"
R3_OLD=465e42940349e6146f8e1b197dfbc887e7c00cd4082f7313373b5bef020c469d
HI_OLD=bba6568f2ede6379a4acb27a0b04b484d968c46808a9ecf4e56062aa15ef4020
CM_OLD=c33d521d48ae80f4364ea62649a0d532d901a02d3efb790f117abad2978da747
R3_NEW=1618acbeee940b5f8d2ac971e6a3bf06182dc361db2c6a37f1d468db8621927f
HI_NEW=01dce4e0cf743a9565059e400c30188734bd3a8f0006f80f5eb501b12dbf46b5
CM_NEW=15dd47351550829c72ffef7be02458c8a12033fa940f178494c7e664ef6e93e7
sha() { shasum -a 256 "$1" | cut -d' ' -f1; }
cd "$REPO"
test "$(git rev-parse --abbrev-ref HEAD)" = "dev/g2-budget-0420-20261216" || { echo "wrong branch"; exit 1; }
for pair in "$R3_REL|$R3_OLD|$R3_NEW|R3_03_多代理系統操作規則.md" "$HI_REL|$HI_OLD|$HI_NEW|人工介入與狀態回復.md" "$CM_REL|$CM_OLD|$CM_NEW|兩組共同分析規則_R3.md"; do
  IFS='|' read -r rel old new src <<<"$pair"
  test "$(sha "$HERE/$src")" = "$new" || { echo "the prepared file $src changed: stop"; exit 1; }
  cur="$(sha "$rel")"
  if [ "$cur" = "$new" ]; then echo "already applied: $rel"; continue; fi
  test "$cur" = "$old" || { echo "REFUSED: $rel is neither the version this proposal was written against nor the revised one (sha $cur). Nothing was changed."; exit 1; }
done
BK="$REPO/backups/qfd1_bud1_manual_$(date +%Y%m%d_%H%M%S)"
mkdir -p "$BK/02_SMPF_Method_Rules" "$BK/05_Workflow_and_Stage_Gates"
cp -p "$R3_REL" "$BK/$R3_REL"
cp -p "$HI_REL" "$BK/$HI_REL"
cp -p "$CM_REL" "$BK/$CM_REL"
cp "$HERE/R3_03_多代理系統操作規則.md" "$R3_REL"
cp "$HERE/人工介入與狀態回復.md" "$HI_REL"
cp "$HERE/兩組共同分析規則_R3.md" "$CM_REL"
# package templates follow the live texts (A and B1 common rules stay byte-identical; only B1 has the multi-agent manual)
cp "$HERE/R3_03_多代理系統操作規則.md" configs/isolation/templates/B1/多代理系統操作規則.md
cp "$HERE/兩組共同分析規則_R3.md" configs/isolation/templates/A/共同分析規則/01_兩組共同分析規則.md
cp "$HERE/兩組共同分析規則_R3.md" configs/isolation/templates/B1/共同分析規則/01_兩組共同分析規則.md
echo "backup: $BK"
for rel in "$R3_REL" "$HI_REL" "$CM_REL"; do echo "$(sha "$rel")  $rel"; done
echo "applied. Next: git diff --stat ; read the files ; commit them ; then tell Claude Code that the manuals are confirmed."
