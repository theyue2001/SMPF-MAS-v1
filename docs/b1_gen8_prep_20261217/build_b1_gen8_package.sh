#!/bin/bash
# B1 GEN8 (GOV-01..05) + IDS1 + RLOG1 + QFD1 + BUD1 development package J (engine 0.45.0) - THE RESEARCHER RUNS THIS IN THEIR OWN TERMINAL.
# Package J supersedes package I (engine 0.44.1; I and its run RUN-20261217T064054-bcfa7f are kept as they are, never overwritten).
# Package J is NOT the recovery run: the recovery is a branch COPY of the run (rollback-branch) and needs the researcher's approval of the recovery plan.
# Why a script for the researcher: building a package copies the real case bundle, and Claude Code's evidence-read
# guard (INC-20261204-01) refuses any command that names the protected bundle path. Nothing is run by Claude Code.
# It builds ONE new B1 package next to the old one (the old packages and their runs stay as they
# are), verifies it and runs the preflight. It does not start any run and reads/prints no evidence text.
# The line "PACKAGE READY" is printed only when EVERY step below succeeded; any failure stops the script with a
# "PACKAGE NOT READY" line and a non-zero exit status.
set -uo pipefail
REPO=/Users/adat/SMPF-MAS-v1-ra2
PY=/opt/miniconda3/bin/python3
BUILD_ID=ISO-DEV3-AC-B1-20261217J
CONFIG=configs/r3_dev_b1_ac_gen8_20261217.json
APPROVAL=APR-DEV-AC-20261215-02
EXPECT_ENGINE=0.45.0
LIVE_MANUAL="02_SMPF_Method_Rules/R3_03_多代理系統操作規則.md"
TEMPLATE="configs/isolation/templates/B1/多代理系統操作規則.md"
LIVE_COMMON="02_SMPF_Method_Rules/00_兩組共同分析規則_R3.md"
TPL_COMMON_A="configs/isolation/templates/A/共同分析規則/01_兩組共同分析規則.md"
TPL_COMMON_B="configs/isolation/templates/B1/共同分析規則/01_兩組共同分析規則.md"
fail() { echo "PACKAGE NOT READY: $1"; exit 1; }
cd "$REPO" || fail "repository not found"
test "$(git rev-parse --abbrev-ref HEAD)" = "dev/gen8-0450-20261217" || fail "wrong branch"
test -z "$(git status --porcelain)" || fail "working tree is not clean: commit first so BUILD_RECORD names the exact code"
test ! -e "$HOME/SMPF_R3_ISOLATION_DEV/$BUILD_ID" || fail "$BUILD_ID already exists - it is never overwritten"
cmp -s "$LIVE_MANUAL" "$TEMPLATE" || fail "the live B1 manual and the package template differ: apply the manual update (docs/r3_gen8_proposed/apply_gen8_manual.sh) and commit it first"
cmp -s "$LIVE_COMMON" "$TPL_COMMON_B" || fail "the live common rules and the B1 package template differ: apply the manual update first"
cmp -s "$TPL_COMMON_A" "$TPL_COMMON_B" || fail "the A and B1 common-rule templates differ"
ENGINE="$($PY -c 'import smpf_mas;print(smpf_mas.ENGINE_VERSION)')" || fail "engine does not import"
COMMIT="$(git rev-parse HEAD)"
echo "engine: $ENGINE  commit: ${COMMIT:0:7}"
test "$ENGINE" = "$EXPECT_ENGINE" || fail "engine is $ENGINE, this package is for $EXPECT_ENGINE"
"$PY" - <<'PYEOF' || fail "the config does not enable COV1 + QFD1 + B1-GEN8 + IDS1 + RLOG1 + BUD1 or differs from the B1-GEN7 config by more than the one key / label"
import json
a = json.load(open("configs/r3_dev_b1_ac_gen8_20261217.json", encoding="utf-8"))
b = json.load(open("configs/r3_dev_b1_ac_gen7_20261217.json", encoding="utf-8"))
assert a.get("r3_b1_general_routing") == "B1-GEN8" and a.get("r3_id_stability") == "IDS1" and a.get("r3_need_rule") == "COV1" and a.get("r3_revision_log") == "RLOG1"
assert a.get("r3_qfd_rule") == "QFD1" and a.get("r3_stage_budget") == "BUD1"
diff = {k for k in set(a) | set(b) if a.get(k) != b.get(k)}
assert diff <= {"config_id", "description", "r3_b1_general_routing"}, sorted(diff)
print("config check: COV1 + QFD1 + B1-GEN8 + IDS1 + RLOG1 + BUD1 enabled; differs from the B1-GEN7 config only in", sorted(diff))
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
BUILD_ID="$BUILD_ID" PKG="$PKG" COMMIT="$COMMIT" EXPECT_ENGINE="$EXPECT_ENGINE" CONFIG="$CONFIG" "$PY" - <<'PYEOF' || fail "the built package does not match the expected engine, commit, input hash, config, rule code or prompts"
import hashlib, json, os, pathlib
pkg = pathlib.Path(os.environ["PKG"])
sha = lambda p: hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()
repo = pathlib.Path(".")
rec = json.load(open(pkg.parent / "BUILD_RECORD.json", encoding="utf-8"))
assert rec["engine_version"] == os.environ["EXPECT_ENGINE"], rec["engine_version"]
assert rec["source"]["commit"] == os.environ["COMMIT"] and not rec["source"]["dirty"], rec["source"]
# the input is the SAME approved case bundle as package F (hash recorded in F's BUILD_RECORD): no input change between runs
assert rec["case"]["case_id"] == "DEV3_AC_INTERVIEW8_ZIPR2", rec["case"]["case_id"]
assert rec["case"]["input_hash"] == "5587272c89c59e1bce79fec542190e00bad26a8d6e5c507bfe8cf7445aff0246", "input hash differs from package F"
_ap = rec["real_case_approval"]
assert _ap["bundle_sha256"] == "8f542eeea631e8a921b539ade16aad0e75b54b294530aa6eb437b4d31b7dcf0c" and _ap["evidence_count"] == 69, "bundle or evidence count differs from package F"
assert _ap["approval_id"] == "APR-DEV-AC-20261215-02" and _ap["formal"] is False
cfg = os.environ["CONFIG"]
assert sha(pkg / cfg) == sha(repo / cfg), "package config differs from the repository config"
_c = json.load(open(pkg / cfg, encoding="utf-8"))
assert _c["r3_b1_general_routing"] == "B1-GEN8" and _c["r3_id_stability"] == "IDS1" and _c["r3_need_rule"] == "COV1" and _c["r3_qfd_rule"] == "QFD1" and _c["r3_stage_budget"] == "BUD1" and _c["r3_revision_log"] == "RLOG1"
for rel in ("smpf_mas/prompts/rules_r3_gen2.md", "smpf_mas/prompts/rules_r3_cov1.md", "smpf_mas/prompts/rules_r3_gen4.md", "smpf_mas/prompts/rules_r3_qfd1.md", "smpf_mas/prompts/rules_r3_gen5.md", "smpf_mas/prompts/rules_r3_gen6.md", "smpf_mas/prompts/rules_r3_gen7.md", "smpf_mas/r3_gov8.py", "smpf_mas/r3_rollback.py", "smpf_mas/prompts/rules_r3_ids1.md", "smpf_mas/r3_idstab.py", "smpf_mas/memory.py", "smpf_mas/baseline.py", "smpf_mas/prompts/rules_v0107.md", "smpf_mas/prompts/rules_r3_rlog1.md", "smpf_mas/r3_revlog.py", "smpf_mas/r3_v2.py", "smpf_mas/rules_v0107.py", "smpf_mas/r3_need_rule.py", "smpf_mas/r3_qfd_rule.py", "smpf_mas/r3_stage_budget.py", "smpf_mas/dr_review.py", "smpf_mas/g2_adjudication.py", "smpf_mas/decision_package.py", "smpf_mas/cli.py", "smpf_mas/workflow.py", "smpf_mas/r3_gov.py", "smpf_mas/r3_b1_general.py", "smpf_mas/r3_audit.py", "smpf_mas/r3_count_cap.py", "smpf_mas/agents/backends.py", "smpf_mas/agents/quality.py", "smpf_mas/agents/domain.py", "smpf_mas/r3_gov_flow.py", "smpf_mas/r3_lifecycle.py", "smpf_mas/__init__.py"):
    assert sha(pkg / rel) == sha(repo / rel), rel
assert sha(pkg / "多代理系統操作規則.md") == sha(repo / "configs/isolation/templates/B1/多代理系統操作規則.md"), "manual"
assert sha(pkg / "共同分析規則/01_兩組共同分析規則.md") == sha(repo / "configs/isolation/templates/B1/共同分析規則/01_兩組共同分析規則.md"), "common rules"
assert sorted(p.name for p in pkg.parent.iterdir() if p.is_dir()) == ["B_SMPF_MAS"], "an A package was built"
print("package check: engine", rec["engine_version"], "commit", rec["source"]["commit"][:7],
      "- config COV1 + QFD1 + B1-GEN8 + IDS1 + RLOG1 + BUD1, prompt sections, rule code, B1 manual and common rules identical to the repository")
PYEOF
echo "PACKAGE READY: $PKG  (no run started; the full case is run only after the researcher confirms)"
