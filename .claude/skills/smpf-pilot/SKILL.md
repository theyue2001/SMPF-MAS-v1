---
name: smpf-pilot
description: Set up and drive an isolated, reproducible SMPF–MAS pilot test of one case - condition A (single LLM) and B1 (full MAS through G1–G4); B2 and exploratory mechanism variants only for pilots of earlier rule sets - with frozen inputs, hashes, versions, usage transcription, snapshots, objective metrics and unfilled expert-score slots. Use when the user asks for a pilot test, pilot run, A/B pilot, or mechanism ablation pilot.
argument-hint: init <case> <config> | drive <pilot_dir> | collect <pilot_dir>
allowed-tools: Bash(python -m smpf_mas *), Agent, Read
---
# SMPF–MAS pilot testing (`python -m smpf_mas pilot ...`)

A pilot lives in its own folder (default `pilot_testing/<PILOT_ID>/`). Every run of the pilot is created inside it; original data (`data/`), historical runs (`runs/`), backups, `pilot/`, `07_Pilot_Cases/` and `configs/` are never written and are fingerprinted at init. The engine is the authority for state, gates, calculation and logs; you only dispatch packets and transcribe what the harness reports.

## 1. Set up (once per pilot)
0. Rule revision R3 (v0.11): variants are A and B1 only (the default; B2 is refused), the config is an R3 config (`rule_revision: "R3"`, `evaluation_mode` declared, `soc_weights_approval`, `ranking_policy_registration`; no `method_decision`, `integration_weights_approval` or `sensitivity_alphas`), and the runs go one after the other (T16 not passed). Steps 1 and 2 below about B2 and `method_decision` apply to pilots of earlier rule sets only.
1. (Earlier rule sets) `python -m smpf_mas pilot mechanisms` — only `supplementary_memory_retrieval` (variant B2) is the registered ablation. Exploratory variants (`--exploratory semantic_qc=RD-...`) need the researcher's decision ID for a real case; `not_available` mechanisms (Gates, deterministic checks, human escalation, coordinator) are refused — do not try to work around that.
2. (Earlier rule sets) The config must carry the researcher's pre-registered `soc_weights_approval`, `integration_weights_approval` and `method_decision` when A is part of the pilot (A has no in-run human channel). Never fill these yourself; if they are missing, tell the researcher (template: `configs/pilot_v0108_TEMPLATE.json`).
3. `python -m smpf_mas pilot init --pilot-id <ID> --case <confirmed bundle> --config <config> --variants A,B1 --orchestrator-model <your exact model ID> [--source-archive <original zip>] [--purpose ...] [--initiated-by <researcher>]`
4. `python -m smpf_mas pilot start <pilot_dir> --variant <V> --backend claude_code --orchestrator-model <model ID>` for each variant.

## 2. Drive (repeat; at most 40 iterations per call)
1. `python -m smpf_mas pilot next <pilot_dir>` and read the JSON.
2. For each `dispatch_subagent` action with `answered: false` (any run): if it has a `claim_command` (engine 0.13 control
   plane), run it FIRST and dispatch only if it succeeded; a refused claim (exit code 3) means another session owns the run
   or already dispatched the packet: STOP and report it. Then call the Agent tool with `subagent_type` = the action's `subagent` and the prompt
   `Task packet: <packet_path>. Read it and write your JSON output to the output_path it names. Do nothing else.`
   One fresh subagent per packet. Never pass anything from one run's packet or output into another's.
   Any engine refusal (`PROVENANCE_COMPROMISED`, `TECHNICAL_RETRIES_EXHAUSTED`, `RUN_BUSY`, ...) is a STOP; never delete,
   move or rewrite files under a run dir.
3. Right after each subagent returns, transcribe the usage the harness reported for that call (total tokens, tool uses, duration in ms) exactly as shown — never estimate or round:
   `python -m smpf_mas pilot record-usage <pilot_dir> --packet <packet_path> --total-tokens N --tool-uses N --duration-ms N --orchestrator-model <model ID>`
   If the harness showed no usage, skip this step and say so in the report (the gap stays visible; OD-17).
4. `python -m smpf_mas pilot advance <pilot_dir> --orchestrator-model <model ID>`.
5. Stop when every run is `completed`, `failed`, `stopped`, `awaiting_human`, `waiting_user_rating` or `waiting_safety_review`.

## 3. Human decisions (B runs)
Report gate, issue codes, allowed decisions and required inputs per run, then tell the researcher to decide in the UI (`python -m smpf_mas ui --runs-dir <pilot_dir>/variants/<V>/repNN/runs`) or with `python -m smpf_mas decide` in their own terminal. Continue the loop after they say they decided. Only when the researcher has explicitly authorised Claude to decide for this pilot (RD-CC-DECIDE-20261121 pattern) may you run `decide` yourself, with `--channel claude_code_transcription --instruction-text "<their words verbatim>"`.
A failed A run is a result: do not retry it with other settings (OD-12).
R3 pauses (both conditions): `waiting_user_rating` — the researcher imports the users' consensus file (`consensus-import`, their own terminal); in a DEVELOPMENT sandbox only, and only as CLAUDE.md authorises, the registered `consensus-simulate` generator may fill it, labelled SIMULATED_USER_CONSENSUS. `waiting_safety_review` — a named reviewer records `safety-review`; never simulated. A run that cannot finish is stopped by the researcher (`r3-stop`); its export is the legal results only, without ranks.

## 4. Collect and verify
- `python -m smpf_mas pilot collect <pilot_dir>` → `collected/` (snapshots, CSV tables) and `reports/pilot_report.md` (descriptive only).
- `python -m smpf_mas pilot verify <pilot_dir>` → integrity of inputs, manifest, ledgers, logs; protected folders; expert slot still unfilled.
- Copy `reports/pilot_report.md` and `collected/tables/` to a Desktop folder for the researcher and give full paths; real-interview-derived files stay local.

## Never
- Never write `output.json`, `task.json`, `memory.sqlite`, `execution_log.jsonl`, `pilot_manifest.json`, the ledgers or anything under `expert_evaluation/`.
- Never fill expert scores, weights, importance values, SOC ratings or a method decision; never say one condition is better.
- Never change engine code, prompts or `.claude/agents` between conditions of one pilot; if it happened, `pilot start/advance` refuses and only the researcher may acknowledge it with `--allow-code-drift REASON`.
- Never use a formal case to tune prompts (08/03).
