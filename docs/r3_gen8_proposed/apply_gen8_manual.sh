#!/bin/bash
# Manual update for engine 0.45.0 (B1-GEN8: GOV-01..GOV-05). THE RESEARCHER RUNS THIS IN THEIR OWN TERMINAL.
# Claude Code is not allowed to write to 02_SMPF_Method_Rules/ and 05_Workflow_and_Stage_Gates/, so the two changed manual
# files are prepared next to this script and this script puts them in place - only if each live file is exactly the
# 0.44.1 text (the version this proposal was written against). The common analysis rules are NOT changed (GEN8 is B1 only).
# It also copies the B1 manual into the package template, makes a backup first, edits no other file and does NOT commit.
set -euo pipefail
REPO=/Users/adat/SMPF-MAS-v1-ra2
HERE="$REPO/docs/r3_gen8_proposed"
R3_REL="02_SMPF_Method_Rules/R3_03_多代理系統操作規則.md"
HI_REL="05_Workflow_and_Stage_Gates/02_人工介入與狀態回復.md"
R3_OLD=41806e474960105596f3fb27668ed94ef2ff999fe6d94ec493d3b1d22ef92393
HI_OLD=8608cab75740974120e1fdd85949ad4e710054bc40cf36b916ad4b5e6255df38
R3_NEW=dc47309e9e5309006fb929400fafa4cb9f595c13248376db152283dd65646689
HI_NEW=282b808239895eae13bcaf04096ae3e757b5e9e813b4e22a6a60914114cfb090
sha() { shasum -a 256 "$1" | cut -d' ' -f1; }
cd "$REPO"
test "$(git rev-parse --abbrev-ref HEAD)" = "dev/gen8-0450-20261217" || { echo "wrong branch (expected dev/gen8-0450-20261217)"; exit 1; }
for pair in "$R3_REL|$R3_OLD|$R3_NEW|R3_03_多代理系統操作規則.md" "$HI_REL|$HI_OLD|$HI_NEW|人工介入與狀態回復.md"; do
  IFS='|' read -r rel old new src <<<"$pair"
  test "$(sha "$HERE/$src")" = "$new" || { echo "the prepared file $src changed: stop"; exit 1; }
  cur="$(sha "$rel")"
  if [ "$cur" = "$new" ]; then echo "already applied: $rel"; continue; fi
  test "$cur" = "$old" || { echo "REFUSED: $rel is not the 0.44.1 text this proposal was written against (sha $cur). Nothing was changed."; exit 1; }
done
BK="$REPO/backups/gen8_manual_$(date +%Y%m%d_%H%M%S)"
mkdir -p "$BK/02_SMPF_Method_Rules" "$BK/05_Workflow_and_Stage_Gates"
cp -p "$R3_REL" "$BK/$R3_REL"
cp -p "$HI_REL" "$BK/$HI_REL"
cp "$HERE/R3_03_多代理系統操作規則.md" "$R3_REL"
cp "$HERE/人工介入與狀態回復.md" "$HI_REL"
cp "$HERE/R3_03_多代理系統操作規則.md" configs/isolation/templates/B1/多代理系統操作規則.md
echo "backup: $BK"
for rel in "$R3_REL" "$HI_REL"; do echo "$(sha "$rel")  $rel"; done
echo "applied. Next: git diff --stat ; read the files ; commit them ; then run docs/b1_gen8_prep_20261217/build_b1_gen8_package.sh"
