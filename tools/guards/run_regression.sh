#!/bin/bash
# Regression entry that runs OUTSIDE the Claude Code Bash sandbox (decision #16).
#
# Why it exists: about seven test files read the real evidence-bundle paths, which the sandbox read restriction
# (os_sandbox_settings.py) denies. The ONLY command line listed in sandbox.excludedCommands for it is an exact
# string (no wildcard), so any other argument or any extra command in the same Bash call stays sandboxed:
#
#   /opt/miniconda3/bin/python3 -B /Users/adat/SMPF-MAS-v1-r3int/tools/guards/output_gate.py --mode length \
#       --max-line 600 --auto-protected -- bash /Users/adat/SMPF-MAS-v1-r3int/tools/guards/run_regression.sh
#
# The R-P2 output gate is the outer process (the read guard hook also requires scripts that touch protected
# files to be run through it); it loads the evidence-bearing files in memory only (--auto-protected) and prints
# nothing if any output line is unsafe.
#
# Safeguards (a hard entry point, not a security boundary -- see docs/R3_OS_LEVEL_CONTROLS_20261204.md):
#   * accepts no arguments; the repository root is fixed;
#   * refuses to run when tests/, smpf_mas/ or tools/ differ from the committed HEAD (tracked changes or
#     untracked files), so test code that could print protected text must first be committed (auditable);
#   * runs one fixed unittest command.
set -u
if [ "$#" -ne 0 ]; then
  echo "run_regression.sh: no arguments accepted" >&2
  exit 64
fi
FIXED_ROOT="/Users/adat/SMPF-MAS-v1-r3int"
ROOT="$(cd "$(dirname "$0")/../.." && pwd -P)"
if [ "$ROOT" != "$FIXED_ROOT" ]; then
  echo "run_regression.sh: unexpected repository root" >&2
  exit 65
fi
cd "$ROOT" || exit 66
DIRTY="$(git status --porcelain --untracked-files=all -- tests smpf_mas tools 2>/dev/null | wc -l | tr -d ' ')"
if [ "$DIRTY" != "0" ]; then
  echo "run_regression.sh: tests/, smpf_mas/ or tools/ differ from HEAD ($DIRTY paths); commit first" >&2
  exit 67
fi
echo "HEAD $(git rev-parse --short HEAD)"
exec /opt/miniconda3/bin/python3 -B -m unittest discover -s tests -t . -v   # -v: one short line per test (the dot stream is one very long line)
