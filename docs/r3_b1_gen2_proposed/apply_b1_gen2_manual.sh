#!/bin/bash
# B1-GEN2 manual update (engine 0.39.1) - THE RESEARCHER RUNS THIS IN THEIR OWN TERMINAL.
# Claude Code is not allowed to write to 02_SMPF_Method_Rules/ and 05_Workflow_and_Stage_Gates/, so the two revised
# manual files are prepared next to this script and this script puts them in place - only if the live files are
# exactly the versions the proposal was written against. It makes a backup first, never edits any other file, and does
# not commit. After it, review the change with:  git diff --stat   and read the two files, then commit them yourself.
set -euo pipefail
REPO=/Users/adat/SMPF-MAS-v1-ra2
HERE="$REPO/docs/r3_b1_gen2_proposed"
R3_REL="02_SMPF_Method_Rules/R3_03_多代理系統操作規則.md"
HI_REL="05_Workflow_and_Stage_Gates/02_人工介入與狀態回復.md"
R3_OLD=f7aa7f34c69e9c5774789ef8d9b5794d568b9e261e46a7c3652103adf843b67c
HI_OLD=b562bbc145a16969e0dbea950e558c4b01ddd38d83c2906e2a841aea40de0c25
R3_NEW=4de0bed68559eb3a1289d3ce8d028ac3fe04ca210d4030d232975834fe67a766
HI_NEW=1a5d023202544eeb47c676ba861f22974944c40234079d7e3727884edc65abb9
sha() { shasum -a 256 "$1" | cut -d' ' -f1; }
cd "$REPO"
test "$(git rev-parse --abbrev-ref HEAD)" = "dev/a-revision-limits-ra2-20261215" || { echo "wrong branch"; exit 1; }
for pair in "$R3_REL|$R3_OLD|$R3_NEW|R3_03_多代理系統操作規則.md" "$HI_REL|$HI_OLD|$HI_NEW|人工介入與狀態回復.md"; do
  IFS='|' read -r rel old new src <<<"$pair"
  test "$(sha "$HERE/$src")" = "$new" || { echo "the prepared file $src changed: stop"; exit 1; }
  cur="$(sha "$rel")"
  if [ "$cur" = "$new" ]; then echo "already applied: $rel"; continue; fi
  test "$cur" = "$old" || { echo "REFUSED: $rel is neither the version this proposal was written against nor the revised one (sha $cur). Nothing was changed."; exit 1; }
done
BK="$REPO/backups/b1_gen2_manual_$(date +%Y%m%d_%H%M%S)"
mkdir -p "$BK/02_SMPF_Method_Rules" "$BK/05_Workflow_and_Stage_Gates"
cp -p "$R3_REL" "$BK/$R3_REL"
cp -p "$HI_REL" "$BK/$HI_REL"
cp "$HERE/R3_03_多代理系統操作規則.md" "$R3_REL"
cp "$HERE/人工介入與狀態回復.md" "$HI_REL"
echo "backup: $BK"
for rel in "$R3_REL" "$HI_REL"; do echo "$(sha "$rel")  $rel"; done
echo "applied. Next: git diff --stat ; read the two files ; commit them ; then tell Claude Code that the manuals are confirmed."
