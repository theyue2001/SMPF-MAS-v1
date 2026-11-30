---
name: smpf-run
description: Start a new SMPF–MAS run on a case using Claude Code subagents (no API), then drive it with the smpf-step loop until it needs a human. Use when the user asks to run, start or test SMPF–MAS on a case.
argument-hint: <case_path> [B1|A] [config.json]
allowed-tools: Bash(python -m smpf_mas *), Agent, Read
---
# Start an SMPF–MAS run

Arguments: `$ARGUMENTS` → case path (pilot folder such as `07_Pilot_Cases/synthetic_01`, or a standardized bundle `.json`), condition (default `B1`), optional config file.

1. If no case was given, run `python -m smpf_mas validate-spec` and list the pilot cases; ask the user to choose.
2. Before starting, check the case authorisation: real cases need `research_use_approved`, `deidentified` and `external_ai_processing_approved` confirmed by the research team, because Claude Code subagents run on Anthropic's service. If the engine reports `external transfer blocked`, stop and explain; never edit the case data to get around it.
3. Create the run:
   `python -m smpf_mas run --case <case_path> --condition <cond> --backend claude_code [--config <config>]`
   Read `run_dir` from the output.
4. Condition `A` uses the `smpf-single-llm` subagent; `B1` uses the seven MAS subagents. Rule revision R3 (`rule_revision: "R3"`, e.g. `configs/synthetic_r3_engineering_test.json`) has only A and B1: the engine refuses B2, and the final method comes from the config's `ranking_policy_registration` (nobody chooses it). `B2` exists only for runs of earlier rule sets (LEGACY, historical comparison). For an A/B comparison, use the same frozen config for every condition; A needs the pre-approved SOC weights because it has no human escalation.
5. Continue with the `/smpf-step <run_dir>` procedure (same rules: never decide for a human, never write task outputs yourself).
6. Tell the user the run directory, and that the local UI (`/smpf-ui`) is where human reviewers record decisions.
