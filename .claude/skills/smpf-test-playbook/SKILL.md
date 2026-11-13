---
name: smpf-test-playbook
description: Fast end-to-end SMPF–MAS test run (G1→G4→export) with the pitfalls already hit - what decision to give at each gate, which commands the user pastes, which choices dead-end a run. Use when the user asks to test-run, trial-run or re-run the whole flow on a case, or when a run is stuck at a gate.
argument-hint: <case bundle path> (optional)
allowed-tools: Bash(python -m smpf_mas *), Agent, Read, Write
---
# SMPF–MAS test-run playbook (lessons from the 2026-11-13 TEST_G_INTERVIEW15 runs)

Use with `smpf-run` (start) and `smpf-step` (dispatch loop). This file only adds the decisions, commands and traps so a test run takes one pass.

## Roles (do not blur)
- Claude: create run, dispatch subagents, `advance`, read state, prepare payload files, give the user the exact command. **Claude never runs `decide`** and never fills a human decision (method, weights, accept/exclude, ratings).
- User (researcher): runs `decide` in their own terminal, then says 「送出了」. After that: `advance`, read the new request, give the next command. Do not wait to be told what happened; `advance` shows it.
- Never edit a subagent's `output.json` (even for an obvious slip such as a wrong `into` in `dedup_review`); mention it and let the gate decide.

## Fast loop (every turn)
```
python -m smpf_mas advance <run_dir>        # prints phase/status, pending_agent_tasks, open_requests
```
- `awaiting_agent` → hand `packet_path` to the named subagent (`smpf-context-analyst`, `smpf-need-structurer`, `smpf-qfd-translator`, `smpf-soc-evaluator`; B-condition only). Prompt = `Task packet: <packet_path>` and nothing else.
- `awaiting_human` → show request id, issue codes (summarise by code, not 50 lines), allowed decisions, and one ready command.
- `completed` → `python -m smpf_mas export <run_dir>`, then give absolute paths of `exports\SMPF_Quality_House.pdf` and `SMPF_Results.xlsx`.
- Pipe `advance` through a small `python -c` that prints only phase, status, task ids, request ids, issue codes. Console prints Chinese as mojibake (cp950); to read non-ASCII JSON, write it to a UTF-8 file and `Read` it.

## Command template (user's terminal)
```
python -m smpf_mas decide <run_dir> --request <REQ id> --decision <accept|provide_input|explicitly_not_evaluate|request_revision> [--subjects DRxx] [--target-stage stageN] [--payload <file.json>] --reviewer-id <code> --reviewer-role researcher --rationale "<text>"
```
Use the run-dir path relative to the project root, the request id from the latest `advance`, and tell the user to replace the reviewer id. A request that was already answered returns `request … is not open`: run `status` before assuming failure.

## Decision map per gate
| Gate | Typical issues | What the user does |
|---|---|---|
| G1 | `NEED_NEEDS_REVIEW`, `AGENT_REPORTED_CONFLICT` | `accept` (waivable). Disputed URs: provide_input adjudication or exclude at G1 (the only place a UR can be removed). |
| G2 | `REQUIREMENT_NEEDS_REVIEW`, `ROOF_NEEDS_REVIEW`, conflicts | `accept` first. |
| G2 | `RELATION_NOT_EVALUATED:DRx|URy` (not waivable) | `explicitly_not_evaluate --subjects DRx` (DR only; a UR needs a return to G1), or targeted revision with researcher-decided values. Missing is never 0. |
| G2 | `IMPORTANCE_AI_CANDIDATE_REVIEW` / `IMPORTANCE_AI_NEEDS_REVIEW` | `provide_input` with `{"importance_review":[{"need_id":"UR01","action":"accept"},…]}` for **every** UR listed (`override` needs `score` 1–5 and `note`). Generate the file from the current UR count; take the template from `configs\examples\importance_review.EXAMPLE.json`. |
| G3 | `SOC_CANDIDATE_APPROVAL`, `SOC_NEEDS_REVIEW`, conflicts | `accept`. |
| G3 | `SOC_WEIGHTS_NOT_APPROVED` (not waivable) | `provide_input --payload configs\examples\dev_test_weights.payload.json` (SOC 1/3 each, α=β=0.5, `development_test`; contains both approvals so G4 is not asked again). User sets `approved_by`. For a non-test case the design team supplies weights. |
| G4 | `METHOD_SELECTION_REQUIRED` | The user chooses `multiplicative_step12` or `weighted_additive_step13`, writes `design_goal`/`reason`. Claude fills `configs\examples\method_decision.EXAMPLE.json` from their words only, with weights equal to the recorded approvals (read them, never overwrite), validates offline with `_validate_method_decision`, saves under `runs\<case>\`. `decision_id` is user-owned: propose one and say so. Sent with `provide_input --payload`. |
| G4 | `MANDATORY_REVIEW_ACK` | Show the tags still on the request (DRs excluded at G2 drop out) with trigger and suggestion; the user confirms; `accept`, with any excluded-DR risk written into `--rationale`. |

Send `accept` before `provide_input` when both are needed: one decision answers one request, each opens the next.

## Traps that cost a whole run
1. **G3 `explicitly_not_evaluate` on a DR (engine ≥ 0.5.1, RD-G3EXCL-20261113):** the engine records the exclusion at G2 too, re-checks G2 without the DR (no agent re-run), then returns to G3 on the same SOC output. Engine < 0.5.1 dead-ended (RUN-20261113T025550-4707f6). Subject must be an active DR; a UR is still removed only at G1. Details: docs/G3_EXCLUSION_FIX_20261113.md.
2. **`SOC_ABSTAIN` at G3** cannot be `accept`ed. Options that work: `request_revision --target-stage stage3` (SOC agent re-evaluates; worked for DR21, one agent run), or a full `request_revision --target-stage stage2` and exclude at G2. Human rating via `soc_rating_review` needs `soc_human_rating_review_decision_id` in the run config, which is fixed at run creation (`--config`); create the run with it if human rating is wanted. Never edit the config of a live run.
3. A targeted G2 revision is only offered from a **G2** request; from G3/G4 only full revisions or the G1 UR-return path exist.
4. A UR can only be removed at G1; a DR only through G2 exclusion.
5. `accept` waives only `waivable` issues; weights, abstains, unevaluated relations and method choice are never waived.
6. `decide` inside Claude Code is blocked (channel rule); do not look for a workaround, and do not read `memory.sqlite` with ad-hoc heredocs (denied). Read state with `status`, `review`, `rankings`, `adjudication-report`, or a `python -I` script in the scratchpad that calls `smpf_mas.workflow.open_context` (needs `sys.path.insert(0, <project root>)` because `-I` ignores `PYTHONPATH`).
7. Tests must run as `python -m unittest discover -s tests -t .` (relative imports). Edit files with the Write/Edit tools (working copies are CRLF); bash heredocs around Python proved fragile.
8. A copied run keeps working: `open_context` rebinds `tasks_dir` to the copy (0.4.7). Probe behaviours on a **synthetic case copy in a temp dir**, never on the live run; delete probe test files afterwards.
9. Run directory depth: keep runs under the project `runs\` (Windows MAX_PATH guard).

## Quality notes to put in every final report
- State plainly: test data only, development-test weights, AI importance accepted by the user without per-item validation, `needs_review` items accepted, excluded DRs and their unreviewed safety/privacy tags, rubric anchors and review rules still unratified (OD-24–28).
- Always give **absolute local paths** of every produced file (user standing request). Nothing goes into the v0.10 package files.
- Explain results for a non-technical reader: what the PDF page 1 shows, what the Excel holds, which DRs rank first and why it is only a test.

## Speed checklist before starting a run
1. Case bundle exists (`data\intake\<case>\<case>.bundle.json`) and authorisation flags are confirmed (`research_use_approved`, `deidentified`, `external_ai_processing_approved`), otherwise stop.
2. Pre-write the payload files (importance accept-all, dev weights) once UR/DR counts are known, not turn by turn.
3. Tell the user the whole decision sequence up front (G1 accept → G2 accept → G2 importance → [G2 exclude DR if a relation is unevaluated] → G3 accept → G3 weights → G4 method → G4 ack), so they can paste commands without waiting for each reply; they still send one per request id.
4. Keep summaries short; one command per message.
