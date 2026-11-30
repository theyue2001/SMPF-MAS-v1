# Condition A in a pilot sandbox: labelled SIMULATED k and SOC fills (DEVELOPMENT only)

Decision id for chat-authorised development runs: `RD-DEV-SIMK-CHAT-AUTH-20261123` (a chat-authorisation id recorded with the
researcher's quote; **not** a ratified decision). Fix branch of engine 0.11.3 (`ENGINE_VERSION` unchanged).

The real A run stays `failed` (OD-12). Everything below happens in a forked copy (`pilot-fork`, never the parent), only for
condition A, only when `evaluation_mode` is DEVELOPMENT. Nothing changes formulas, SOC weights, ranking policy, agent
authority or semantic QC, and A gets no human channel; a fill is an engine-registered, signed, labelled SIMULATED record,
a log event and a fairness flag.

| step | command | what it fills |
|---|---|---|
| k | `pilot-simulate-k` | each UR without k takes the agent's own AI candidate score unchanged (needs a valid scored `needs_review` candidate; an abstained / invalid / absent one refuses the whole operation) |
| SOC | `pilot-simulate-soc --seed N` | only the SOC cells the A evaluator left null, with the existing `uniform_int_1_7_seeded` generator (RD-V0109-20261122); refuses if any DR is blocked for another reason |

```
PY=/opt/miniconda3/bin/python3
$PY -m smpf_mas pilot-fork <copy of the A run dir> --purpose "..." --decision-id RD-DEV-SIMK-CHAT-AUTH-20261123 --approved-by <researcher>
$PY -m smpf_mas pilot-simulate-k   <sandbox_dir> --decision-id RD-DEV-SIMK-CHAT-AUTH-20261123 --approved-by <researcher> --purpose "..."
$PY -m smpf_mas advance <sandbox_dir>        # ... dispatch the evaluate_soc packet; A fails at stage3_calc if a cell was abstained
$PY -m smpf_mas pilot-simulate-soc <sandbox_dir> --decision-id RD-DEV-SIMK-CHAT-AUTH-20261123 --approved-by <researcher> --purpose "..." --seed 20261123
$PY -m smpf_mas advance <sandbox_dir>
```
Labels: `importance_used[].provenance = ai_candidate_simulated_fill`, `stage3/soc_calc.simulated_soc_fill`,
`rating_provenance[...].source = simulated_sandbox_fill`, robustness `simulated_drs`, fairness flags
`simulated_importance_in_A` / `simulated_soc_in_A`. Not evidence, not a person's rating, not a research result.
