#!/bin/bash
# B1 GEN2 development package (engine 0.39.0) - RESEARCHER RUNS THIS IN THEIR OWN TERMINAL.
# Why a script for the researcher: building a package copies the real case bundle, and Claude Code's evidence-read
# guard (INC-20261204-01) refuses any command that names the protected bundle path. Nothing is run by Claude Code.
# It builds ONE new B1 package next to the old one (the old package and its run RUN-20261215T142028-d4cc42 stay as they
# are), verifies it, and prints the preflight. It does not start any run and reads/prints no evidence text.
set -euo pipefail
REPO=/Users/adat/SMPF-MAS-v1-ra2
PY=/opt/miniconda3/bin/python3
BUILD_ID=ISO-DEV3-AC-B1-20261215D
cd "$REPO"
test "$(git rev-parse --abbrev-ref HEAD)" = "dev/a-revision-limits-ra2-20261215" || { echo "wrong branch"; exit 1; }
test -z "$(git status --porcelain)" || { echo "working tree is not clean: commit first so BUILD_RECORD names the exact code"; exit 1; }
test ! -e "$HOME/SMPF_R3_ISOLATION_DEV/$BUILD_ID" || { echo "$BUILD_ID already exists - not overwritten"; exit 1; }
echo "engine: $($PY -c 'import smpf_mas;print(smpf_mas.ENGINE_VERSION)')  commit: $(git rev-parse --short HEAD)"
"$PY" -m smpf_mas isolation build \
  --case "/Users/adat/SMPF-MAS-v1/data/intake/DEV3_AC_INTERVIEW8_bundle_20261215.json" \
  --config configs/r3_dev_b1_ac_gen2_20261215.json \
  --model-id claude-sonnet-5-5 \
  --build-id "$BUILD_ID" \
  --conditions B1 \
  --approval-id APR-DEV-AC-20261215-02
PKG="$HOME/SMPF_R3_ISOLATION_DEV/$BUILD_ID/B_SMPF_MAS"
"$PY" -m smpf_mas isolation verify "$PKG"
"$PY" -m smpf_mas isolation preflight "$PKG" || true
echo "package ready: $PKG  (no run started; the full case is run only after the researcher confirms)"
