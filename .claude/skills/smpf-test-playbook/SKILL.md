---
name: smpf-test-playbook
description: Fast end-to-end SMPF–MAS test run (G1→G4→export) with the pitfalls already hit - what decision to give at each gate, which commands the user pastes, which choices dead-end a run. Use when the user asks to test-run, trial-run or re-run the whole flow on a case, or when a run is stuck at a gate.
argument-hint: <case bundle path> (optional)
allowed-tools: Bash(python -m smpf_mas *), Agent, Read, Write
---
# SMPF–MAS test-run playbook (lessons from the 2026-11-13 TEST_G_INTERVIEW15 runs)

Use with `smpf-run` (start) and `smpf-step` (dispatch loop). This file only adds the decisions, commands and traps so a test run takes one pass.

## Rule revision R3 (engine 0.15–0.20; read this first for an R3 run)
The gate tables below were written for the earlier rule sets (v0.10.x, LEGACY). Under R3:
- Conditions A and B1 only; runs one after the other. No method decision (G4 never asks; M is final from the config's `ranking_policy_registration`); `METHOD_SELECTION_REQUIRED`, `METHOD_DECISION_STALE`, the importance / SOC candidate reviews and `SOC_WEIGHTS_NOT_APPROVED` payloads below do not occur.
- `waiting_user_rating` (Step 5 / Step 10, both conditions): the researcher imports the users' consensus (`python -m smpf_mas consensus-import <run_dir> <file> --imported-by <id>`). DEVELOPMENT sandbox only, as CLAUDE.md authorises: `consensus-simulate <run_dir> --step 5|10 --seed N`, then import it; the values are SIMULATED_USER_CONSENSUS, never a rating.
- `waiting_safety_review`: a named reviewer runs `safety-review` in their own terminal; never Claude, never simulated.
- A's self-check loop and B1's scoped returns end by D04 (stagnation / cycle / development cap) — a `stopped` run is a result; `r3-release` shows complete / partial / blocked, and `export` writes the legal results only (`*_PARTIAL` / `*_BLOCKED`, no ranks) plus the X05 seal.

## Roles (do not blur)
- Claude: create run, dispatch subagents, `advance`, read state, prepare payload files, give the user the exact command. By default **Claude does not run `decide`** and never fills a human decision (method, weights, accept/exclude, ratings).
- User (researcher): runs `decide` in their own terminal, then says 「送出了」. After that: `advance`, read the new request, give the next command. Do not wait to be told what happened; `advance` shows it.
- Exception (RD-CC-DECIDE-20261121): when the researcher says in the conversation that Claude may decide and send for a test simulation, Claude runs `decide` itself with `--channel claude_code_transcription --instruction-text "<researcher's words, verbatim>"`, states in `--rationale` that Claude decided it on that authorisation (simulation, not a formal result), and reports each decision. Not for formal-evaluation runs; not carried into a new conversation.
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

### Handbook v0.10.7 runs (engine ≥ 0.6.0, config `handbook_rules: "v0.10.7"`, RD-V0107-20261117)
Gate reports carry `summary.gate_items` (G1 four items, G2 five items: pass/open). Extra decisions:
| Gate | Issue | What the user does |
|---|---|---|
| G1 | `UR_LIMIT_EXCEEDED` (not waivable) | researcher narrows scope: `explicitly_not_evaluate --subjects URxx …` (any active UR is allowed while this issue is open), or `request_revision --target-stage stage1` with integration instructions |
| G1 | `CANDIDATE_NOT_CARRIED`, `UR_SUPPORT_INSUFFICIENT`, `CANDIDATE_EVIDENCE_DROPPED` | `accept` (waivable) after reading the candidate / evidence, or return stage 1 |
| G1 | partial revision (方案 C, engine ≥ 0.6.1, RD-G1C-20261118) | write the per-UR draft (`keep`/`revise`/`split`/`exclude`+`exclusion_kind`/`merge`+`merge_into`, `candidates`, `add_conflicts`), pre-check it read-only with `python -m smpf_mas adjudication-check <run_dir> --payload <draft>` (on a run copy if you want zero access rows), then the user sends `request_revision --target-stage stage1 --payload runs\<case>\targeted_revision.payload.json` and `provide_input --payload <draft>` on the REQ-G1ADJ request. Only the decided URs are re-worked; `UR_LIMIT_EXCEEDED` is never accepted, the G1 re-check decides it |
| G1 | UR-count tier rule (engine ≥ 0.7.0, RD-ULC-TIER-20261118, development-trial candidate) | UR ≤20 normal; 21–25 `UR_LIMIT_REVIEW_REQUIRED` (not waivable, never `accept`): only the researcher's per-UR E/S/C/R/Q review answers it, `provide_input --payload` `{"limit_review": …}` (template: `smpf_mas/limit_review.py`; all other G1 issues must be closed first); ≥26 stays `UR_LIMIT_EXCEEDED`. Default for non-formal v0.10.7 runs; `ur_limit_policy: strict_20` keeps the old rule; formal-evaluation runs are always strict_20. Every G1 report carries `summary.ur_limit_policy`. SOP: docs/G1_UR_LIMIT_TIER_RULE_TRIAL_20261118.md. Never fill the review for the researcher |
| G1 | pilot sandbox (engine ≥ 0.6.2, RD-ULC-P1-20261118) | a run that stays over the UR limit is **never** passed. Downstream study only in a sandbox the researcher approves: `python -m smpf_mas pilot-fork <run_dir> --purpose … --decision-id RD-… --approved-by …` (parent only read; nothing written back). In the sandbox: `reissue-request` for the open G1 request, then the researcher sends `provide_input --payload` `{"limit_review": …}` (every UR: E/S/C/Q; template in `smpf_mas/limit_review.py`). Result is `UR_LIMIT_PILOT_EXCEPTION` (info), exports are DRAFT with PILOT SANDBOX on every page. Never present sandbox output as a G1 approval or formal result. `ur-sensitivity <run_dir> --out <file outside the run>` is read-only |
| G2 | k: the **need structurer** proposes (`assess_importance` packet dispatched together with `translate_qfd`) | same `importance_review` payload as before (every UR, accept/override) |
| G2 | `DR_LIMIT_EXCEEDED` (not waivable) | `explicitly_not_evaluate --subjects DRxx …` (any active DR) or return stage 2 |
| G2 | `COVERAGE_GAP`, `NEGATIVE_IMPACT_REVIEW`, `ROOF_HIGH_RISK`, `RELATION_EVIDENCE_OFF_CHAIN` | `accept` with the disposition in `--rationale` (UR stays in the matrix), or targeted / full revision |
| G4 | `METHOD_SELECTION_REQUIRED` | method must be `multiplicative_step12` (M primary, P sensitivity); a weighted-additive decision is refused |
| after export | `export_check` in the export result (`runs\…\export_checks\*.json`) | not a gate: `fail` on format → fix and re-export; content mismatch → researcher decides |
Return-severity v0.10.7 codes (missing detail records, roof screening incomplete, …) go back to the agent automatically (max 2 retries).

## Traps that cost a whole run
1. **G3 `explicitly_not_evaluate` on a DR (engine ≥ 0.5.1, RD-G3EXCL-20261113):** the engine records the exclusion at G2 too, re-checks G2 without the DR (no agent re-run), then returns to G3 on the same SOC output. Engine < 0.5.1 dead-ended (RUN-20261113T025550-4707f6). Subject must be an active DR; a UR is still removed only at G1. Details: docs/G3_EXCLUSION_FIX_20261113.md.
2. **`SOC_ABSTAIN` at G3** cannot be `accept`ed. Options that work: `request_revision --target-stage stage3` (SOC agent re-evaluates; worked for DR21, one agent run), or a full `request_revision --target-stage stage2` and exclude at G2. Human rating via `soc_rating_review` needs `soc_human_rating_review_decision_id` in the run config, which is fixed at run creation (`--config`); create the run with it if human rating is wanted. Never edit the config of a live run. In a **pilot sandbox** (engine ≥ 0.9.8) `python -m smpf_mas pilot-soc-review <sandbox_dir> --decision-id RD-… --approved-by … --purpose …` switches it on (traced; formal runs refused); ratings then go in with `provide_input --payload` `{"soc_rating_review": [{"requirement_id","dimension","rating","rationale","evidence_ids"}]}`. Researcher-requested simulated ratings: rationale starts with `SIMULATED`, `evidence_ids: []` (RD-SIM-SOC-20261121).
3. A targeted G2 revision is only offered from a **G2** request; from G3/G4 only full revisions or the G1 UR-return path exist.
4. A UR can only be removed at G1; a DR only through G2 exclusion.
5. `accept` waives only `waivable` issues; weights, abstains, unevaluated relations and method choice are never waived.
6. `decide` inside Claude Code must use `--channel claude_code_transcription` with the researcher's verbatim instruction (the engine refuses the plain `cli` channel there), and only with the researcher's authorisation (see Roles). Do not read `memory.sqlite` with ad-hoc heredocs (denied). Read state with `status`, `review`, `rankings`, `adjudication-report`, or a `python -I` script in the scratchpad that calls `smpf_mas.workflow.open_context` (needs `sys.path.insert(0, <project root>)` because `-I` ignores `PYTHONPATH`).
7. Tests must run as `python -m unittest discover -s tests -t .` (relative imports). Edit files with the Write/Edit tools (working copies are CRLF); bash heredocs around Python proved fragile.
8. A copied run keeps working: `open_context` rebinds `tasks_dir` to the copy (0.4.7). Probe behaviours on a **synthetic case copy in a temp dir**, never on the live run; delete probe test files afterwards.
9. Run directory depth: keep runs under the project `runs\` (Windows MAX_PATH guard).
10. **CSI-0.1 runs (engine ≥ 0.8.0, `csi_rules` in the config; docs/OPERATIONS_MANUAL_CSI_20261118.md):** trap 1 changes: at G3 `explicitly_not_evaluate` needs `--payload` with `{"exclusion_basis": "design_scope" | "project_constraint" | "duplicate_or_invalid"}`; SOC insufficiency is not a basis (re-evaluate with `request_revision --target-stage stage3` instead). `DR_REFERENCE_INVALID`, `QUOTE_NOT_IN_EVIDENCE` and the other CSI non-waivable codes cannot be accepted: use a targeted G2 revision to reword the DR, or a revision. An `accept` of a coverage issue is recorded as an approved exception, never as resolved. New runs default to `strict_20`; the trial UR tier needs `ur_limit_policy_decision_id` + `ur_limit_policy_case_ids` in the config.

## Quality notes to put in every final report
- State plainly: test data only, development-test weights, AI importance accepted by the user without per-item validation, `needs_review` items accepted, excluded DRs and their unreviewed safety/privacy tags, rubric anchors and review rules still unratified (OD-24–28).
- Always give **absolute local paths** of every produced file (user standing request). Nothing goes into the v0.10 package files.
- Explain results for a non-technical reader: what the PDF page 1 shows, what the Excel holds, which DRs rank first and why it is only a test.

## Speed checklist before starting a run
1. Case bundle exists (`data\intake\<case>\<case>.bundle.json`) and the de-identification flag is true (research authorisation, ethics approval and third-party AI usage are researcher-managed outside the system; do not ask about them).
2. Pre-write the payload files (importance accept-all, dev weights) once UR/DR counts are known, not turn by turn.
3. Tell the user the whole decision sequence up front (G1 accept → G2 accept → G2 importance → [G2 exclude DR if a relation is unevaluated] → G3 accept → G3 weights → G4 method → G4 ack), so they can paste commands without waiting for each reply; they still send one per request id.
4. Keep summaries short; one command per message.

### Handbook v0.10.8 runs (engine ≥ 0.10.0, config `handbook_rules: "v0.10.8"`, RD-V0108-20261121)
A superset of the v0.10.7 table above, with these differences. There is **no UR count limit** (`ur_limit_policy` is `UR-NO-LIMIT-v0.10.8`; `UR_LIMIT_*` never appears).
| Gate | Issue | What the user does |
|---|---|---|
| G1 | `EVIDENCE_OUT_OF_SCOPE`, `EVIDENCE_NEEDS_HUMAN_REVIEW`, `EVIDENCE_PSYCH_SIGNAL_NOT_CARRIED` (waivable) | read the excerpt; `accept` when nothing is lost, or return stage 1 so the need structurer keeps the (psychological-support) need |
| G1 | `EVIDENCE_AUDIT_*`, `UR_CLASSIFICATION_REASON_MISSING`, `UR_JUSTIFICATION_MISSING` (return) | nothing: the engine returns stage 1 to the need structurer |
| G2 | `DR_USER_EVIDENCE_MISSING`, `RELATION_ZERO_REVIEW` (waivable) | confirm the design-only DR / each legitimate zero, or return stage 2 |
| G2 | `DR_TECHNICAL_ASSUMPTION_UNVERIFIED` (waivable, L3) | the design team confirms the assumption is acceptable for now, or the DR is revised |
| G3 | `SOC_MEANINGFULNESS_INCONSISTENT` (waivable) | decide whether both DRs are rated or both abstain (re-evaluation via `request_revision --target-stage stage3`) |
| G3 | `SOC_SCORE_WITHOUT_EVIDENCE` / `SOC_SIMULATED_VALUE` (never waivable outside a sandbox) | correct the input; a simulated value is refused outside a pilot sandbox |
| G4 | `CALC_VERIFICATION_MISMATCH` (blocked) | stop and report: the independent exact recomputation disagrees with the stored numbers |
| G4 | `METHOD_DECISION_STALE` (blocked) | after a dependency change re-opened G4, the design team re-confirms the method (`provide_input` `method_decision`) |
Change propagation: when an approved input changes (k, r, DR, SOC rating, weights, method decision …) `advance` supersedes the affected approvals (kept as history), recomputes and re-validates the same gate. `python -m smpf_mas validity <run_dir>` shows the historical pass next to the current validity; `verify-calc` and `attribution-audit` are read-only.



## Round 9 lessons (DEV2_AC_INTERVIEW8 matched A/B1/B2 rerun, 2026-11-23/24; engine 0.12.1, handbook v0.10.10-dev)
Everything here is DEVELOPMENT / simulated. Nothing below is a researcher decision.

### Filling missing values with SIMULATED values (standing authorisation, CLAUDE.md "開發測試中的缺資料處理")
The researcher said: when a value is missing, fill it with a simulated one and record that. Allowed fills, always labelled SIMULATED, reviewer role `simulated_development_reviewer`, `--channel claude_code_transcription --instruction-source chat_message --instruction-text "<researcher's words, verbatim>"`, rationale starting `SIMULATION (DEVELOPMENT, not a researcher approval): ...`:
| Missing | How to fill | Never |
|---|---|---|
| k of a UR the AI abstained on (`IMPORTANCE_AI_ABSTAIN`) | `provide_input` `importance_review`: `override`, score 3, note "SIMULATED PLACEHOLDER ... NOT an importance assessment; missing evidence is not importance 1" (uniform provisional value, needs sensitivity analysis); every other listed UR `accept` the AI candidate | change an AI number; use 1 for missing evidence; use a different value per UR |
| SOC cells the SOC agent abstained on (`SOC_ABSTAIN`, `SOC_RATING_MISSING`) | `python -m smpf_mas simulate-soc <run_dir> --seed 808 --out <f> --meta-out <f.meta>` then `provide_input --payload <f>` | hand-typed ratings; any seed other than the registered generator's |
| Gate approvals (G1–G4 `accept`) | simulated accept; QC findings are recorded as "accepted limitations / simulated exceptions", never as corrections | say a finding was fixed when it was only accepted |
| G4 `MANDATORY_REVIEW_ACK` | simulated `accept`, rationale says no person reviewed the safety/privacy/accessibility tags | present it as a real review |
| Relation cell left null by the QFD agent (`RELATION_NOT_EVALUATED`, e.g. DR14\|UR16) | do NOT fill and never read as 0; `explicitly_not_evaluate --subjects DRxx` (simulated), say what is lost (the UR may then have no DR) | invent an r value; set 0 |
| Anything that needs evidence (UR, DR text, quotes, approvals of OD-xx) | not fillable; leave open and list it for the researcher | fabricate |
Every filled value must be counted in the final report (placeholder k count, simulated SOC cells, simulated decisions) and shown with its stability consequence (`rank_stability`: share of h from placeholder k, simulated SOC dimensions of the top five).

### Errors met and what to do (so the next run takes one pass)
1. **Orchestrator discipline**: only one session drives a pilot; the pilot records a program fingerprint, so do not change code, switch branches or merge in the pilot's worktree during a run (a peer asked about branch cleanup: answer with what is running and ask it to wait). Re-read `pilot next` (`round6b/audit/nxt9.py`) before every dispatch; do not re-dispatch a packet that already has `output.json`.
2. **Never `pilot advance` while an agent that may still be writing has a half-written `output.json`** (the QFD translator rewrites its whole file several times). Wait for its completion notification, then advance.
3. **Agent prompt is exactly `Task packet: <path>`**; never edit an agent's `output.json`. If the engine refuses it: copy it to `output_attempt<N>_REFUSED.json`, put the error list in a file in the scratchpad, `SendMessage` the SAME agent to rewrite WORDING ONLY (and to do a full pass over every field, not just the listed ones, because the guard reports a new batch each time: B2 audit outputs were refused 4 times, ~66 phrases). Typical refusal causes: 「」 around a paraphrase (`QUOTE_UNATTRIBUTED_NOT_FOUND`), a quote attributed to the wrong evidence id (`QUOTE_SOURCE_MISATTRIBUTED`), an audit entry for a DR that is excluded (`unknown DR`), `need_tension` with one UR.
4. **The QFD translator has only Read and Write and writes one file per response.** More than ~28 DRs (matrix + 630 roof pairs for 36 DRs) does not fit: B1 needed 6 attempts. A revision note that says "keep the previous output unchanged except X" cannot work, because the agent reads only `task.json` and cannot see its previous output; it rebuilds everything (B1 went from 36 to 13 DRs). Keep the revision notes small and self-contained, and do not relay QC findings that push the DR count up (splitting compound DRs).
5. **Retry limit** (`agent retry limit reached`): a return-severity issue that stays open becomes non-waivable at G2 (`COVERAGE_ASPECT_INCONSISTENT`). Only a further gate return (`request_revision --target-stage stage2`) clears it, and that makes the variants unequal: report it as a deviation.
6. `SEMANTIC_QC_NOT_PERFORMED` (the QC on file belongs to an older QFD version): `retry-semantic-qc` is refused while other issues are open; a stage-2 return re-runs the QC on the new output.
7. **Matched protocol** (what one run of A/B1/B2 must receive): G1 one return to stage 1 (relay QC findings) then simulated accept; G2 one return to stage 2 then importance review then accept; G3 `simulate-soc` seed 808 then accept; G4 accept (M primary, P supplementary). Count and report every extra return.
8. **Order at G2**: `explicitly_not_evaluate` / `provide_input` / `accept` each answer ONE request and open the next; `g2-audit` needs a current G1 and G2 approval, so run it after G2 is accepted; three agents in this order: need_structurer + qfd_translator (together), ingest, then quality_checker re-check (packets `--agents quality_checker`), ingest again. Run it on a run that has finished advancing (the ingest and `pilot advance` must not overlap).
9. **Condition A** fails by design at `stage2_calc` when any UR has no valid AI k (OD-12/OD-28: nothing filled). Report it as a designed outcome; use `baseline-supplement` (rule A-SUPP-1, QFD-only, labelled diagnostic) the same way on A, B1 and B2.
10. **Where the numbers are**: G2 blockers = sheet "G2放行與議題生命週期" of the DRAFT xlsx (`g2-audit show` has no release); stability = sheet "排名穩定度標示" / `rank_stability.analyse(model)`; `verify-calc` must say `verification_status: verified`; `attribution-audit` summary (a quote only in a gate-returned version shows as `superseded_corrected_by_gate_return`).
11. **Do not compare** blocker counts across rule versions (round 8 old rule 6/7 vs round 9 rule 11/11 on the same run) or between a run that was audited and one that was not. If a step is skipped to save time, the report must say why ("time trade-off", not "failed") and that the counts are not comparable.
12. Rate limits can end a background agent after it has written a complete file: check the file (the engine validates it) instead of re-dispatching.
13. Final report in Traditional Chinese, five-part table (result / problems / fixed-and-verified / residual limits / researcher decisions), G1–G4 table, previous-round comparison, deviations and every simulated value counted; copy to `~/Desktop/<folder>` and give absolute paths.
