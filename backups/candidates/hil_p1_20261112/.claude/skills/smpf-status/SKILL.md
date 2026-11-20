---
name: smpf-status
description: Explain where an SMPF–MAS run stands - phase, gate attempts, pending subagent tasks, open human decisions, anticipated inputs - using the smpf-coordinator subagent. Use when the user asks about the status of an SMPF run.
argument-hint: <run_dir>
allowed-tools: Bash(python -m smpf_mas *), Agent, Read
---
# SMPF–MAS run status

1. If `$ARGUMENTS` is empty, ask for the run directory (runs live under `runs/<case>/<condition>/<run_id>`).
2. Ask the `smpf-coordinator` subagent for the dispatch plan of `$ARGUMENTS`.
3. Report concisely: status, phase, gate attempts, what is waiting (subagent task or human decision) and who must act. If a human decision is open, point to the local UI (`/smpf-ui`).
4. If the user wants the rankings explained, ask the `smpf-prioritizer` subagent; it describes all three rankings and never recommends a method.
