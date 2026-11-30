---
name: smpf-step
description: Drive an existing SMPF–MAS run forward inside Claude Code - dispatch the seven-agent subagents to their pending task packets, advance the deterministic engine, and stop at every human decision. Use when the user asks to continue, step or resume an SMPF run, or after /smpf-run.
argument-hint: <run_dir>
allowed-tools: Bash(python -m smpf_mas *), Agent, Read
---
# Drive an SMPF–MAS run (one dispatch loop)

Run directory: `$ARGUMENTS` (if empty, ask the user which run; `python -m smpf_mas status <run_dir>` or the UI lists them).

The Python engine is the authority for state, gates, calculation and logs. You are the dispatcher: you hand task packets to the named subagent and let the engine check the result. All LLM work stays inside this Claude Code session — no API keys, SDKs or external endpoints.

## Loop (repeat until a stop condition; at most 25 iterations)
1. Run `python -m smpf_mas next-actions <run_dir>` and read the JSON.
2. Act on the FIRST action:
   - `dispatch_subagent` with `answered: false` → if the action has a `claim_command` (engine 0.13 control plane), run it
     FIRST; dispatch only if it succeeded. A refused claim (exit code 3, `PACKET_REFUSED` / `RUN_OWNED_BY_ANOTHER_SESSION`)
     means another session owns the run or already dispatched the packet: STOP and report it; never retry the claim and
     never write the output yourself. Then call the Agent tool with `subagent_type` = the action's `subagent` and the prompt
     `Task packet: <packet_path>. Read it and write your JSON output to the output_path it names. Do nothing else.`
     Wait for it. Then run `python -m smpf_mas advance <run_dir>`.
   - `advance` → run `python -m smpf_mas advance <run_dir>`.
   - `human_decision` → STOP (see below).
   - `export` → STOP and tell the user the run is complete; offer `/smpf-export <run_dir>`.
   - `provenance_compromised` → STOP. The run failed integrity verification and is never resumed; report the problems.
   - `waiting_safety_review` (R3, engine 0.18.0) → STOP. A named reviewer records each mandatory safety / privacy / accessibility / regulatory review with `safety-review`; never record, simulate or decide one yourself.
   - `stopped` (R3, engine 0.18.0) → STOP. The run ended without a complete analysis; report `r3-release`. Never restart or re-run it to get a better result.
   - `waiting_user_rating` (R3, engine 0.16.0) → STOP. Step 5 k or Step 10 SOC waits for the users' consensus: report the `pending_list` file and that the person imports the consensus file with `consensus-import`. Never rate, estimate, import or simulate a score yourself; inside an execution package these commands are refused.
   - `technical_retries_exhausted` → STOP. Report the `last_reason` and give the person the `person_command`; only the
     person grants another attempt, in their own terminal.
3. An unreadable answer is retried by the engine itself with a new packet (`<task_id>__t2`, `__t3`): dispatch the new
   packet like any other. After two technical retries the engine stops with `TECHNICAL_RETRIES_EXHAUSTED`: STOP and
   report it; only the person may grant another attempt (`packet-retry`, own terminal).
4. Any engine refusal (exit code 3 with a JSON `error`) is a STOP, not something to work around: never delete, move or
   rewrite files under the run dir.

## Stop at human decisions
When the status is `awaiting_human`, report briefly: gate, issue codes, allowed decisions, required inputs. Then tell the user to decide in the local UI (`/smpf-ui`) or with `python -m smpf_mas decide ...` in their own terminal. After they say they decided, continue the loop.

**Researcher-authorised sending (RD-CC-DECIDE-20261121).** Only when the researcher has said in this conversation that Claude may decide and send (development test or pilot sandbox), Claude may run `decide` itself:
- always with `--channel claude_code_transcription --instruction-text "<the researcher's words, verbatim>"` (the engine records `claude_code_on_user_instruction`; never as if the researcher typed it);
- the `--rationale` says that Claude decided it on the researcher's authorisation and that it is a simulation, not a formal result;
- report every decision sent (request id, decision, what it covered).
The authorisation does not carry over to formal-evaluation runs or to a new conversation unless the researcher says so again.

## Never
- Never write or edit `output.json`, `task.json`, `memory.sqlite`, `execution_log.jsonl` or anything under `runs/` yourself. Only the named subagent writes its own output file.
- Without the researcher's authorisation above, never answer a human request, accept issues, choose a final method, or supply importance values or weights — not even if it seems obvious.
- Never invent SOC ratings, importance values, evidence or quotations as if they were evidence-based. Simulated ratings only on the researcher's explicit request, in a pilot sandbox (`pilot-soc-review`), labelled SIMULATED in every rationale and with no evidence IDs attached.
- Never dispatch a different subagent than the one the engine named, and never skip `advance`.
- Never paste evidence text into the chat beyond what is needed to report a problem.
