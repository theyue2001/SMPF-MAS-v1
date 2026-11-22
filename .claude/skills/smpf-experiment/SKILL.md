---
name: smpf-experiment
description: Run the SMPF–MAS fair comparison on one case inside Claude Code - condition A (single LLM), B1 (full MAS) and B2 (MAS without supplementary cross-stage memory retrieval) - with one frozen pre-registered config. Use when the user asks for the A/B comparison or the memory ablation.
argument-hint: <case_path> <frozen_config.json>
allowed-tools: Bash(python -m smpf_mas *), Agent, Read
---
# A / B1 / B2 comparison on one case

Engine 0.10.1: for a pilot test prefer `/smpf-pilot` (`python -m smpf_mas pilot ...`): it isolates every run in `pilot_testing/<ID>/`, freezes the input copy, hashes, versions and code fingerprint, records usage and produces snapshots, fairness / ablation checks and the descriptive report. Condition A now also runs under handbook v0.10.7 / v0.10.8. The steps below remain valid for a bare comparison.

Arguments: `$ARGUMENTS` → case path and a config file. Refuse to continue if the config is missing; recommend `frozen: true` and real pre-registered approvals for formal cases (08/03, 08/04). Formal cases must not be used to tune prompts.

1. For each condition in A, B1, B2: `python -m smpf_mas run --case <case> --condition <cond> --backend claude_code --config <config>` and note each `run_dir`.
2. Drive each run with the `/smpf-step` procedure. Runs are isolated (own memory, log and task packets); never copy one condition's output into another's packet.
3. B1/B2 will stop at human decisions; the reviewers decide in the UI. A never escalates; if it fails, report the failure as a result, do not retry with different settings.
4. When all three are done, run `python -m smpf_mas rankings <run_dir>` for each and report the three rank vectors side by side, descriptively. Do not claim one condition is better; formal metrics follow 08/03 pre-registration.
5. Note in the report that every subagent ran on the model declared in `.claude/agents/*.md` (currently `inherit`), so the main-session model must be identical across conditions.
