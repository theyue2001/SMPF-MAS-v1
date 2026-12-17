#!/bin/bash
# Engine 0.44.0 - ONE command for the researcher's own terminal: apply the manual update, commit it, build the B1 package.
#   1. applies docs/r3_gen7_proposed (refuses unless each live manual is a recorded version; backs up first)
#   2. commits exactly the six manual / template files and the backup the apply step made, on the branch (nothing is pushed, nothing is merged)
#   3. runs build_b1_gen7_package.sh (builds ISO-DEV3-AC-B1-20261217I, verifies it, runs the preflight; starts NO run)
# Every step stops the script on failure. Claude Code does not run this (protected folders + the evidence-read guard).
# Run it only after the researcher has reviewed and approved the engine 0.44.0 report.
set -euo pipefail
REPO=/Users/adat/SMPF-MAS-v1-ra2
cd "$REPO"
test "$(git rev-parse --abbrev-ref HEAD)" = "dev/gen7-0440-20261217" || { echo "wrong branch"; exit 1; }
test -z "$(git status --porcelain)" || { echo "working tree is not clean: commit or stash first"; exit 1; }
bash docs/r3_gen7_proposed/apply_gen7_manual.sh
git add "02_SMPF_Method_Rules/R3_03_多代理系統操作規則.md" "02_SMPF_Method_Rules/00_兩組共同分析規則_R3.md" \
  "05_Workflow_and_Stage_Gates/02_人工介入與狀態回復.md" \
  "configs/isolation/templates/B1/多代理系統操作規則.md" \
  "configs/isolation/templates/A/共同分析規則/01_兩組共同分析規則.md" \
  "configs/isolation/templates/B1/共同分析規則/01_兩組共同分析規則.md" backups/gen7_manual_*
git commit -q -m "Manuals for engine 0.44.0: IDS1 identifier stability (A and B1), B1-GEN7 conflict levels and context-analysis rollback (B1) (researcher-applied)

Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>"
echo "manuals committed: $(git rev-parse --short HEAD)"
bash docs/b1_gen7_prep_20261217/build_b1_gen7_package.sh
