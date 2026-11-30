---
name: smpf-experiment
description: Run the SMPF–MAS fair comparison on one case inside Claude Code - condition A (single LLM) and B1 (full MAS) under rule revision R3 (B2, the memory ablation, only for runs of earlier rule sets) - with one frozen pre-registered config. Use when the user asks for the A/B comparison.
argument-hint: <case_path> <frozen_config.json>
allowed-tools: Bash(python -m smpf_mas *), Agent, Read
---
# A / B1 comparison on one case

Engine 0.10.1: for a pilot test prefer `/smpf-pilot` (`python -m smpf_mas pilot ...`): it isolates every run in `pilot_testing/<ID>/`, freezes the input copy, hashes, versions and code fingerprint, records usage and produces snapshots, fairness / ablation checks and the descriptive report. Condition A now also runs under handbook v0.10.7 / v0.10.8. The steps below remain valid for a bare comparison.

Arguments: `$ARGUMENTS` → case path and a config file. Refuse to continue if the config is missing; recommend `frozen: true` and real pre-registered approvals for formal cases (08/03, 08/04). Formal cases must not be used to tune prompts.

0. Rule revision R3 (v0.11 / Experiment 2 v0.5-R3): the conditions are A and B1 only; the engine refuses B2, and the experiment-3 and memory-ablation work is cancelled (historical runs are kept). The two runs go one after the other (T16 not passed: no parallel execution). Steps 5 and 10 pause both runs for the users' consensus (`waiting_user_rating`); the researcher enters it, and a mandatory safety review (`waiting_safety_review`) is recorded by a named person — never by Claude.
1. For each condition (R3: A, B1; earlier rule sets may add B2): `python -m smpf_mas run --case <case> --condition <cond> --backend claude_code --config <config>` and note each `run_dir`.
2. Drive each run with the `/smpf-step` procedure. Runs are isolated (own memory, log and task packets); never copy one condition's output into another's packet.
3. B1 (and B2 of an earlier rule set) will stop at human decisions; the reviewers decide in the UI. A never escalates; if it fails, report the failure as a result, do not retry with different settings.
4. When all runs are done, run `python -m smpf_mas rankings <run_dir>` for each and report the three rank vectors side by side, descriptively (under R3: M is the final ranking; a partial or blocked run has no published ranks — `python -m smpf_mas r3-release <run_dir>`). Do not claim one condition is better; formal metrics follow 08/03 pre-registration.
5. Note in the report that every subagent ran on the model declared in `.claude/agents/*.md` (currently `inherit`), so the main-session model must be identical across conditions.
