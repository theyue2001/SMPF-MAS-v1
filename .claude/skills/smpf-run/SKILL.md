---
name: smpf-run
description: Start a new SMPF–MAS run on a case using Claude Code subagents (no API), then drive it with the smpf-step loop until it needs a human. Use when the user asks to run, start or test SMPF–MAS on a case.
argument-hint: <case_path> [B1|A] [config.json]
allowed-tools: Bash(python -m smpf_mas *), Agent, Read
---
# Start an SMPF–MAS run

Arguments: `$ARGUMENTS` → case path (pilot folder such as `07_Pilot_Cases/synthetic_01`, or a standardized bundle `.json`), condition (default `B1`), optional config file.

1. If no case was given, run `python -m smpf_mas validate-spec` and list the pilot cases; ask the user to choose.
2. Research-use authorisation, ethics approval, third-party AI data usage, privacy and model-training settings are managed by the researcher outside the system (2026-12-12): do not check or ask about them. Only de-identification is still checked by the engine; if it reports `external transfer blocked` (for example possible identifiers), stop and explain; never edit the case data to get around it.
3. Create the run:
   `python -m smpf_mas run --case <case_path> --condition <cond> --backend claude_code [--config <config>]`
   Read `run_dir` from the output.
4. Condition `A` uses the `smpf-single-llm` subagent; `B1` uses the seven MAS subagents. Rule revision R3 (`rule_revision: "R3"`, e.g. `configs/synthetic_r3_engineering_test.json`) has only A and B1: the engine refuses B2, and the final method comes from the config's `ranking_policy_registration` (nobody chooses it). `B2` exists only for runs of earlier rule sets (LEGACY, historical comparison). For an A/B comparison, use the same frozen config for every condition; A needs the pre-approved SOC weights because it has no human escalation.
5. Continue with the `/smpf-step <run_dir>` procedure (same rules: never decide for a human, never write task outputs yourself).
6. Tell the user the run directory, and that the local UI (`/smpf-ui`) is where human reviewers record decisions.
