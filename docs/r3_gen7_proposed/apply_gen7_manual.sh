#!/bin/bash
# Manual update for engine 0.44.0 (IDS1 UR / DR identifier stability for A and B1; B1-GEN7 conflict levels and the controlled context-analysis rollback for B1)
# THE RESEARCHER RUNS THIS IN THEIR OWN TERMINAL.
# Claude Code is not allowed to write to 02_SMPF_Method_Rules/ and 05_Workflow_and_Stage_Gates/, so the three manual
# files are prepared next to this script and this script puts them in place - only if each live file is exactly one of the
# versions this proposal was written against (the 0.43.0 text = the current live text; 0.41.0 to 0.42.1 also accepted).
# It also copies the same texts into the package templates (B1 manual; common rules for A and B1, identical in both),
# makes a backup first, edits no other file and does NOT commit. This script replaces
# docs/r3_gen6_proposed/apply_gen6_manual.sh (it contains everything that script applied, plus the 0.44.0 text).
set -euo pipefail
REPO=/Users/adat/SMPF-MAS-v1-ra2
HERE="$REPO/docs/r3_gen7_proposed"
R3_REL="02_SMPF_Method_Rules/R3_03_多代理系統操作規則.md"
HI_REL="05_Workflow_and_Stage_Gates/02_人工介入與狀態回復.md"
CM_REL="02_SMPF_Method_Rules/00_兩組共同分析規則_R3.md"
# accepted current states: 0.41.0 (COV1+GEN4), 0.42.0 (QFD1+GEN5+BUD1), 0.42.1 (+ central DR review) or 0.43.0 (+ GEN6 / RLOG1); new = 0.44.0
R3_OLD="465e42940349e6146f8e1b197dfbc887e7c00cd4082f7313373b5bef020c469d 1618acbeee940b5f8d2ac971e6a3bf06182dc361db2c6a37f1d468db8621927f f0683e11441e83d4dcf79c8816d58652d422fc8b15a43dd85aa1bf80d9862c33 3e5fc6a9bbef74a5590f3510d32c3f6797b6d03bb3b0324dd00440a4cb53c3a7"
HI_OLD="bba6568f2ede6379a4acb27a0b04b484d968c46808a9ecf4e56062aa15ef4020 01dce4e0cf743a9565059e400c30188734bd3a8f0006f80f5eb501b12dbf46b5 8961fc38bd48ad38b32693ab34b693705cfbd652c387ef6e79010f2c08db01fe 975dcdd1827130b06eeab6626bbc4bc9c6497dc383a7912d2c756182878b0e90"
CM_OLD="c33d521d48ae80f4364ea62649a0d532d901a02d3efb790f117abad2978da747 15dd47351550829c72ffef7be02458c8a12033fa940f178494c7e664ef6e93e7 8465d6c7c6448dab500b0b5422e927c15275f209e97c133b3a4df42d4af4a0f1"
R3_NEW=41806e474960105596f3fb27668ed94ef2ff999fe6d94ec493d3b1d22ef92393
HI_NEW=8608cab75740974120e1fdd85949ad4e710054bc40cf36b916ad4b5e6255df38
CM_NEW=bf0cc0b8dd4de6b44b91a3042b0eba48a08b94d6fcc3c378e1e9fc272067bdc8
sha() { shasum -a 256 "$1" | cut -d' ' -f1; }
cd "$REPO"
test "$(git rev-parse --abbrev-ref HEAD)" = "dev/gen7-0440-20261217" || { echo "wrong branch (expected dev/gen7-0440-20261217)"; exit 1; }
for pair in "$R3_REL|$R3_OLD|$R3_NEW|R3_03_多代理系統操作規則.md" "$HI_REL|$HI_OLD|$HI_NEW|人工介入與狀態回復.md" "$CM_REL|$CM_OLD|$CM_NEW|兩組共同分析規則_R3.md"; do
  IFS='|' read -r rel old new src <<<"$pair"
  test "$(sha "$HERE/$src")" = "$new" || { echo "the prepared file $src changed: stop"; exit 1; }
  cur="$(sha "$rel")"
  if [ "$cur" = "$new" ]; then echo "already applied: $rel"; continue; fi
  case " $old " in *" $cur "*) ;; *) echo "REFUSED: $rel is none of the versions this proposal was written against (sha $cur). Nothing was changed."; exit 1;; esac
done
BK="$REPO/backups/gen7_manual_$(date +%Y%m%d_%H%M%S)"
mkdir -p "$BK/02_SMPF_Method_Rules" "$BK/05_Workflow_and_Stage_Gates"
cp -p "$R3_REL" "$BK/$R3_REL"
cp -p "$HI_REL" "$BK/$HI_REL"
cp -p "$CM_REL" "$BK/$CM_REL"
cp "$HERE/R3_03_多代理系統操作規則.md" "$R3_REL"
cp "$HERE/人工介入與狀態回復.md" "$HI_REL"
cp "$HERE/兩組共同分析規則_R3.md" "$CM_REL"
cp "$HERE/R3_03_多代理系統操作規則.md" configs/isolation/templates/B1/多代理系統操作規則.md
cp "$HERE/兩組共同分析規則_R3.md" configs/isolation/templates/A/共同分析規則/01_兩組共同分析規則.md
cp "$HERE/兩組共同分析規則_R3.md" configs/isolation/templates/B1/共同分析規則/01_兩組共同分析規則.md
echo "backup: $BK"
for rel in "$R3_REL" "$HI_REL" "$CM_REL"; do echo "$(sha "$rel")  $rel"; done
echo "applied. Next: git diff --stat ; read the files ; commit them ; then run docs/b1_gen7_prep_20261217/build_b1_gen7_package.sh"
