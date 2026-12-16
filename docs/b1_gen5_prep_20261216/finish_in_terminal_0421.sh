#!/bin/bash
# Engine 0.42.1 - ONE command for the researcher's own terminal: apply the manual update, commit it, build the B1 package.
#   1. applies docs/r3_dr_review_0421_proposed (refuses unless each live manual is a recorded version; backs up first)
#   2. commits exactly the six manual / template files and the backup the apply step made, on the branch (nothing is pushed, nothing is merged)
#   3. runs build_b1_gen5_package.sh (builds ISO-DEV3-AC-B1-20261216G, verifies it, runs the preflight; starts NO run)
# Every step stops the script on failure. Claude Code does not run this (protected folders + the evidence-read guard).
set -euo pipefail
REPO=/Users/adat/SMPF-MAS-v1-ra2
cd "$REPO"
test "$(git rev-parse --abbrev-ref HEAD)" = "dev/g2-budget-0420-20261216" || { echo "wrong branch"; exit 1; }
test -z "$(git status --porcelain)" || { echo "working tree is not clean: commit or stash first"; exit 1; }
bash docs/r3_dr_review_0421_proposed/apply_dr_review_manual.sh
git add "02_SMPF_Method_Rules/R3_03_多代理系統操作規則.md" "02_SMPF_Method_Rules/00_兩組共同分析規則_R3.md" \
  "05_Workflow_and_Stage_Gates/02_人工介入與狀態回復.md" \
  "configs/isolation/templates/B1/多代理系統操作規則.md" \
  "configs/isolation/templates/A/共同分析規則/01_兩組共同分析規則.md" \
  "configs/isolation/templates/B1/共同分析規則/01_兩組共同分析規則.md" backups/dr_review_manual_*
git commit -q -m "Manuals for engine 0.42.1: QFD1 common rule, B1-GEN5, BUD1 stage budgets, central DR review presentation (researcher-applied)

Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>"
echo "manuals committed: $(git rev-parse --short HEAD)"
bash docs/b1_gen5_prep_20261216/build_b1_gen5_package.sh
