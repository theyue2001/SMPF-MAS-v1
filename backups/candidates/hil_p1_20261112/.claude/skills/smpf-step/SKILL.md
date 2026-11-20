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
   - `dispatch_subagent` with `answered: false` → call the Agent tool with `subagent_type` = the action's `subagent` and the prompt
     `Task packet: <packet_path>. Read it and write your JSON output to the output_path it names. Do nothing else.`
     Wait for it. Then run `python -m smpf_mas advance <run_dir>`.
   - `advance` → run `python -m smpf_mas advance <run_dir>`.
   - `human_decision` → STOP (see below).
   - `export` → STOP and tell the user the run is complete; offer `/smpf-export <run_dir>`.
3. If the engine reports the same pending task twice in a row (the subagent wrote nothing or invalid JSON), dispatch it once more; if it fails again, stop and report the packet path.

## Stop at human decisions
When the status is `awaiting_human`, report briefly: gate, issue codes, allowed decisions, required inputs. Then tell the user to decide in the local UI (`/smpf-ui`) or with `python -m smpf_mas decide ...` in their own terminal. After they say they decided, continue the loop.

## Never
- Never write or edit `output.json`, `task.json`, `memory.sqlite`, `execution_log.jsonl` or anything under `runs/` yourself. Only the named subagent writes its own output file.
- Never answer a human request, accept issues, choose a final method, or supply importance values or weights — not even if it seems obvious. `python -m smpf_mas decide` is denied to Claude Code on purpose.
- Never dispatch a different subagent than the one the engine named, and never skip `advance`.
- Never paste evidence text into the chat beyond what is needed to report a problem.
