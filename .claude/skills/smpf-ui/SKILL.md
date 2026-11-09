---
name: smpf-ui
description: Start the local SMPF–MAS review interface (case management, evidence review, Stage Gates, human decisions, rankings, exports) on 127.0.0.1. Use when the user wants to review a run or record a human decision.
argument-hint: [port]
allowed-tools: Bash(python -m smpf_mas *)
---
# Start the local review interface

1. Port: `$ARGUMENTS` if the user gave one, otherwise 8765. Start it in the background (it keeps running) with the Bash tool's background option: `python -m smpf_mas ui --port <port>`.
2. Give the user the URL `http://127.0.0.1:<port>/`. It only listens on this computer.
3. Remind them: reviewer ID, role and rationale are recorded with every decision; decisions are made by them in the browser, not by Claude Code.
