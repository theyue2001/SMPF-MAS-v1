#!/bin/bash
# B1 GEN3 development package (engine 0.40.0) - THE RESEARCHER RUNS THIS IN THEIR OWN TERMINAL.
# Why a script for the researcher: building a package copies the real case bundle, and Claude Code's evidence-read
# guard (INC-20261204-01) refuses any command that names the protected bundle path. Nothing is run by Claude Code.
# It builds ONE new B1 package next to the old one (the old package and its run RUN-20261215T142028-d4cc42 stay as they
# are), verifies it and runs the preflight. It does not start any run and reads/prints no evidence text.
# The line "PACKAGE READY" is printed only when EVERY step below succeeded; any failure stops the script with a
# "PACKAGE NOT READY" line and a non-zero exit status.
set -uo pipefail
REPO=/Users/adat/SMPF-MAS-v1-ra2
PY=/opt/miniconda3/bin/python3
BUILD_ID=ISO-DEV3-AC-B1-20261216E
CONFIG=configs/r3_dev_b1_ac_gen3_20261216.json
APPROVAL=APR-DEV-AC-20261215-02
EXPECT_ENGINE=0.40.0
LIVE_MANUAL="02_SMPF_Method_Rules/R3_03_多代理系統操作規則.md"
TEMPLATE="configs/isolation/templates/B1/多代理系統操作規則.md"
fail() { echo "PACKAGE NOT READY: $1"; exit 1; }
cd "$REPO" || fail "repository not found"
test "$(git rev-parse --abbrev-ref HEAD)" = "dev/b1-gen3-root-cause-20261216" || fail "wrong branch"
test -z "$(git status --porcelain)" || fail "working tree is not clean: commit first so BUILD_RECORD names the exact code"
test ! -e "$HOME/SMPF_R3_ISOLATION_DEV/$BUILD_ID" || fail "$BUILD_ID already exists - it is never overwritten"
cmp -s "$LIVE_MANUAL" "$TEMPLATE" || fail "the live B1 manual and the package template differ: apply the manual update (docs/r3_b1_gen3_proposed/apply_b1_gen3_manual.sh) and commit it first"
ENGINE="$($PY -c 'import smpf_mas;print(smpf_mas.ENGINE_VERSION)')" || fail "engine does not import"
COMMIT="$(git rev-parse HEAD)"
echo "engine: $ENGINE  commit: ${COMMIT:0:7}"
test "$ENGINE" = "$EXPECT_ENGINE" || fail "engine is $ENGINE, this package is for $EXPECT_ENGINE"
"$PY" - <<'PYEOF' || fail "the config does not enable B1-GEN3 or differs from the B1-GEN2 config by more than the key / label"
import json
a = json.load(open("configs/r3_dev_b1_ac_gen3_20261216.json", encoding="utf-8"))
b = json.load(open("configs/r3_dev_b1_ac_gen2_20261215.json", encoding="utf-8"))
assert a.get("r3_b1_general_routing") == "B1-GEN3"
diff = {k for k in set(a) | set(b) if a.get(k) != b.get(k)}
assert diff <= {"config_id", "description", "r3_b1_general_routing"}, sorted(diff)
print("config check: B1-GEN3 enabled; differs from the B1-GEN2 config only in", sorted(diff))
PYEOF
"$PY" -m smpf_mas isolation build \
  --case "/Users/adat/SMPF-MAS-v1/data/intake/DEV3_AC_INTERVIEW8_bundle_20261215.json" \
  --config "$CONFIG" \
  --model-id claude-sonnet-5-5 \
  --build-id "$BUILD_ID" \
  --conditions B1 \
  --approval-id "$APPROVAL" || fail "isolation build failed"
PKG="$HOME/SMPF_R3_ISOLATION_DEV/$BUILD_ID/B_SMPF_MAS"
test -d "$PKG" || fail "package folder missing after build"
"$PY" -m smpf_mas isolation verify "$PKG" || fail "isolation verify failed"
"$PY" -m smpf_mas isolation preflight "$PKG" || fail "isolation preflight failed (see its checks above; nothing was started)"
BUILD_ID="$BUILD_ID" PKG="$PKG" COMMIT="$COMMIT" EXPECT_ENGINE="$EXPECT_ENGINE" CONFIG="$CONFIG" "$PY" - <<'PYEOF' || fail "the built package does not match the expected engine, commit, config or prompt"
import hashlib, json, os, pathlib
pkg = pathlib.Path(os.environ["PKG"])
sha = lambda p: hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()
repo = pathlib.Path(".")
rec = json.load(open(pkg.parent / "BUILD_RECORD.json", encoding="utf-8"))
assert rec["engine_version"] == os.environ["EXPECT_ENGINE"], rec["engine_version"]
assert rec["source"]["commit"] == os.environ["COMMIT"] and not rec["source"]["dirty"], rec["source"]
cfg = os.environ["CONFIG"]
assert sha(pkg / cfg) == sha(repo / cfg), "package config differs from the repository config"
assert json.load(open(pkg / cfg, encoding="utf-8"))["r3_b1_general_routing"] == "B1-GEN3"
for rel in ("smpf_mas/prompts/rules_r3_gen2.md", "smpf_mas/r3_b1_general.py", "smpf_mas/agents/backends.py", "smpf_mas/r3_gov_flow.py", "smpf_mas/__init__.py"):
    assert sha(pkg / rel) == sha(repo / rel), rel
assert sha(pkg / "多代理系統操作規則.md") == sha(repo / "configs/isolation/templates/B1/多代理系統操作規則.md"), "manual"
assert sorted(p.name for p in pkg.parent.iterdir() if p.is_dir()) == ["B_SMPF_MAS"], "an A package was built"
print("package check: engine", rec["engine_version"], "commit", rec["source"]["commit"][:7],
      "- config B1-GEN3, prompt section, rule code and B1 manual identical to the repository")
PYEOF
echo "PACKAGE READY: $PKG  (no run started; the full case is run only after the researcher confirms)"
