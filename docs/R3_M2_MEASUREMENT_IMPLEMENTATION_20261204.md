# M-2 simulated scoring, issue content_hash and governance-burden tools (RD-R3-M2-IMPL-20261204)

2026-12-04｜DEVELOPMENT｜`allow_formal_run=false`｜`R3-CANDIDATE-RULES-v3` kept; no v4｜branch `dev/r3-impl-m2-meas` (from `bf22ff5`)

Engineering implementation on synthetic fixtures only. No real-case data, no formula, scale, weight, ranking policy,
agent authority or v3 rule content was changed. `ENGINE_VERSION` is NOT changed here (the integrator sets it).

## 1. Researcher directions (verbatim; relayed in chat, 2026-12-04)

The sections that govern this work are 5 (simulated scoring) and 6 (S5 M-1..M-6, classification table). The full text:

```
# SMPF–MAS Researcher Decision Directions  (研究者決定指示，逐字；2026-12-04；以對話轉錄 researcher-relayed-in-chat)

Proceed with the following decisions for engineering implementation and development preparation only.

## 1. Research ethics
- Preserve the incident record INC-20261204-01.
- Recommend R-2 and R-3: consult the responsible research ethics office regarding reporting requirements, document the deviation, and prevent recurrence.
- Adopt the proposed ethical hard-stop conditions.
- Keep A2–A5 pending verification of actual ethics documents, consent scope, account settings, and de-identification procedures.
- Do not infer or fabricate authorization.
- Do not access or transmit participant evidence text.
- Minimize unnecessary evidence copies, subject to incident-preservation and institutional requirements.

## 2. Core-need criteria
- CC01: retain the original research task definition, subject to researcher confirmation.
- CC02: adopt.
- CC03: conditionally adopt, subject to appropriate professional review.
- CC04: adopt.
- CC05: adopt with a narrower scope, requiring evidence that time or cognitive burden prevents the affected student from starting or continuing to use the psychological-support tool.
- Do not adopt CC01-ALT at this stage.
- Adopt B-1 through B-5, while preserving evidence-grounded applicability.
Keep the population definition and original main-task wording pending confirmation.

## 3. SOC and case registration
- Adopt equal SOC weights of 1/3 for DEVELOPMENT only.
- Explicitly distinguish development-only weight approval from formal approval in X05.
- Preserve the existing ranking formulas and sensitivity analysis.
- Adopt TEST_G_INTERVIEW15_V2 and provenance option V-A, conditional on successful derived-chain verification.
- Preserve all 390 original evidence items.
- Correct case descriptions only after researcher confirmation.

## 4. Restricted isolation
Approve engineering implementation of RC-1 through RC-10 on the separate protected branch.
Use synthetic fixtures only.
Keep the real-case approval registry empty until ethical authorization and case-specific approval are verified.

## 5. Simulated scoring
- Adopt M-2 mean aggregation.
- Use the documented integer half-up rounding method.
- Use each DR's own evidence IDs.
- Step 5 seed: 6001.
- Step 10 seed: 6002.
- Use identical seeds and generator rules for A and B1.
- Restrict simulated scores to workflow testing.
- Prohibit using simulated rankings to infer comparative method effectiveness.

## 6. Engineering approvals
- Integrate S1 regression tests into the repository.
- Preserve P-4 historical counterevidence requirements and add clarification.
- Correct ENG-S2-01 by providing a governed revision_log channel for B1 regeneration.
- Adopt S3 D-1 through D-9 recommendations, with a candidate re-review limit of N=2 per DR and review category.
- Ensure DR revisions cannot silently clear historical safety blocks.
- Adopt S4 Q-1 through Q-7 recommendations.
- Synchronize X05 and website schema upgrades.
- Adopt S5 M-1 through M-6 recommendations.
- Preregister the governance burden classification table.
- Preserve v3 research rules. Do not implement v4.

## 7. Execution restrictions
Implement approved engineering changes using synthetic fixtures only.
Run the full regression suite and report all remaining defects.
Do not authorize real-case processing, build a real-case isolation package, or initiate a pilot before ethical and researcher approval.
Maintain DEVELOPMENT mode and allow_formal_run=false.
Provide a Traditional Chinese implementation report and a concise list of remaining researcher decisions.
```

## 2. What was implemented

### 2.1 Registered generator `SIMULATED_USER_CONSENSUS/evidence_keyed_mean_v1` (M-2)

* `smpf_mas/consensus.py`: `GENERATOR_M2_ID`, `GENERATORS`, `half_up_mean`, `evidence_base_value`, `evidence_keyed_value`,
  `generator_of`, `simulation_label`; `simulate_response(..., generator=GENERATOR_ID)` and
  `simulate_file(..., generator=GENERATOR_ID)` take the generator. **The default is still
  `uniform_int_seeded_v1` and its behaviour (values, note bytes, draw order) is unchanged**; pinned values from engine
  `bf22ff5` are in `tests/test_r3_m2_generator.py::OldGeneratorIsLocked`.
* Value rule (Step 5 k, 1-5, and Step 10 SOC, 1-7, per dimension):
  `base(e) = lo + int(SHA-256("<seed>|<step>|<dimension or '-'>|<evidence id>")) mod (hi-lo+1)`;
  `value(item) = (2*sum(base) + n) // (2*n)` over the item's **own distinct Evidence IDs** (integer half-up, no float).
  For a DR the IDs are the DR's own `evidence[].evidence_id` of the pending list (X03), not the evidence of its linked
  URs. The value depends only on (seed, step, dimension, Evidence IDs): not on item id, text, hash, position or list
  length; Evidence IDs must therefore stay bit-identical across case versions (renaming an ID changes its values).
* **No new pending-list field is needed.** Every pending item of the existing format already carries the Evidence
  IDs (`evidence[].evidence_id`; the engine refuses to export an item without citable evidence). The exchange format
  (`R3-ext-0.2-draft`) is unchanged.
* An item without Evidence IDs is **refused** (`ConsensusError ... no Evidence ID on the pending item`), never invented.
  A `format_only_rebind` carries the confirmed score as before.
* FORMAL is refused (unchanged check); a seed is required (unchanged: `None`, `bool`, `str`, `float` are refused; the
  CLI has `--seed` as a required argument, no default). `consensus-import` and its program rules are unchanged and accept
  the new generator's file (tested through the real import path).
* CLI: `python -m smpf_mas consensus-simulate <run> --step 5|10 --seed N [--generator ID]`; the default generator is the
  original one. The preregistered values are **Step 5 seed 6001, Step 10 seed 6002, the same for A and B1** (kept out of
  the code on purpose: no built-in default).

### 2.2 Labels (workflow testing only; comparative use prohibited)

Wherever a reader looks, a simulated run says: *purpose=workflow_testing_only; comparative_use_prohibited=true:
simulated scores are for workflow testing only and simulated rankings must not be used to infer comparative method
effectiveness* (Chinese form in the exports).

| Place | Content |
|---|---|
| exchange response `note` (new generator only) | generator id, seed, `purpose=workflow_testing_only`, `comparative_use_prohibited=true` (the old generator's note is unchanged) |
| import record in the run's memory (additive `simulation`) and `user_rating_imported` log event | `{generator_id, purpose, comparative_use_prohibited}` for any simulated import |
| `rating_summary()["simulation"]` | generators, purpose, `comparative_use_prohibited`, Chinese notice |
| X05 `note` (existing string field; **no X05 schema change**) | the Chinese notice is appended for any run with simulated consensus (old or new generator) |
| PDF R3 pages, workbook R3 sheets | the notice next to the existing SIMULATED statements |

### 2.3 Issue `content_hash` (S5 M-4)

`make_issue` folds `sha256(content)[:16]` into `issue_id` and never wrote it out. It now writes it as `content_hash` (only
when the issue has content). **`issue_id` and its calculation are unchanged**, so every recorded run reproduces (a pinned
value test; an older report simply has no `content_hash`). `smpf_mas/schemas/gate_report.schema.json` gets the optional
property (`^[0-9a-f]{16}$`). No token field (M-4: not required now).

### 2.4 Governance-burden tools (S5 M-1..M-6)

* `tools/gov_burden.py` (read-only; stdlib only; `memory.sqlite` opened `mode=ro&immutable=1`; the engine is not imported):
  `ledger` (T1 + T2), `human` (T3), `rounds` (T6), `usage` (T5), `validate`, `hashes`.
* Templates (empty, headers only): `docs/gov_burden_templates/T1..T6` (T4 is the researcher's self-report sheet and has no
  extractor).
* `configs/issue_class_table_v1.json` + `configs/issue_class_table_v1.sha256`: the **preregistered, frozen** class table
  (A non-waivable; B evidence / safeguard / core coverage list; C other `SEMANTIC_QC_*`; D the rest). SHA-256:
  `6d5d24ee742471bb76a7b6b7f138fe2b12828ddff9e0a2d4e9ed6a9a3d888f24`. A test fails when the file changes: a change needs a new table version (dated annotations only, M-5).
* Keys (M-3): `lineage_key` = first 16 hex of sha256("gate|code|subject_key"), `subject_key` = subject before the first
  "@"; `issue_id` as the engine made it; `content_hash` when present.
* Fields that need a human transcript (`items_bulk`, `doc_chars_delivered`, `counts_toward_budget`, reviewer code, the T4
  link) are left empty on purpose. Budgets in T2 are not derivable from the log and stay empty ("no record").
* The tools never change a rule, prompt, budget or the class table; **results must not be used to adjust a pilot while it
  runs** (preregistration item 7).

## 3. Verification

| Check | Result |
|---|---|
| New tests | `tests/test_r3_m2_generator.py` (15), `tests/test_r3_issue_content_hash.py` (5), `tests/test_gov_burden_tools.py` (11) |
| Baseline reproduced by the tool (build16 B1 G2, historical run read in place, 252-file hash unchanged) | open 39, 38, 36, 40, 39, 57, 63; non-waivable 6, 11, 9, 6, 8, 6, 7; (new + reappeared, persisting, gone) (7,28,8) (0,33,2) (7,30,3) (6,30,7) (20,34,2) (14,43,11); last attempt 13 unchanged / 30 changed; first attempt classes A6 B5 C4 D24: identical to P1 / S5 |
| Historical replay, old vs new engine | `tools/replay_snapshot.py` on a copy of the build16 B1 run: engine `bf22ff5` vs this branch, 10 gate reports, 10 identical decisions and open-issue signatures, 0 errors |

## 4. Limits of M-2 (restated from the feasibility study; they stay in force)

1. **Aggregation compresses toward the middle.** In the study's synthetic fixture the SOC mean-rating standard
   deviation fell from 1.10 to 0.39, so the SOC signal in the ranking is understated.
2. **Noise floor.** Changing only the seed already lowers the Kendall tau of the M ranking to about 0.6-0.7 under M-2 (0.39
   under the old generator). A difference of that size between A and B1 cannot be attributed to method.
3. Simulated values are not anyone's rating and not an evaluation of a psychological-support tool; they create a
   synthetic correlation between items that share evidence.
4. Therefore: **workflow testing only; simulated rankings must not be used to infer comparative method effectiveness.**
5. Equal SOC weights 1/3 make S depend on the sum of the three ratings, so ties are expected (competition ranks 1,1,3).

## 5. Not done here

No engine version change, no decision-register row, no X05 schema field, no website change (those belong to the
integration step); no real-case data was read or processed; no v4.
