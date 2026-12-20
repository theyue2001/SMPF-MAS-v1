"""SMPF–MAS research prototype engine.

Builds on the v0.10 development package in this repository. Research rules
(formulas, four stages / 13 steps, G1–G4, seven agents, three rankings with a
human final-method decision, shared infrastructure, A/B fairness, memory
ablation) come from the specification folders 00–08 and are not redefined here.
"""

ENGINE_VERSION = "0.45.1"  # 0.45.1: UR12 decline-record fix (each scope decline is paired with its independent-QC answer by its own decline_id; a returned decline replaced by a later one that passed the QC stops blocking; no change to QC criteria, budgets, caps or formulas). 0.45.0: B1-GEN8 governance (GOV-01 per-issue limits, GOV-02 blocking / non-blocking release criteria, GOV-03 scoped regeneration + convergence record, GOV-04 risk-based routing) and GOV-05 localized cross-stage rollback with a recovery branch. 0.44.1: IDS1 extended to G4 (deterministic trace), context analyst reads its own preceding output in a rollback, downstream impact of a context revision. 0.44.0: IDS1 UR / DR identifier stability, B1-GEN7 conflict levels, controlled context-analysis rollback
                          # 0.43.0: G1 governance root-cause fixes (GEN6, RLOG1 for B1, out_of_scope, duplicate partial support, COV1 text)
                          # 0.42.1: central human-review presentation per DR (presentation only)
                          # 0.43.0 (researcher's confirmed root-cause fixes of 2026-12-17, DEVELOPMENT; root cause of the
                          # 0.42.1 B1 G1 record: no revision_log channel in B1's regeneration (P-4 could not be answered), need
                          # ids renumbered under revision scope ALL, user differences written as conflicts, duplicate
                          # partial-support findings, a candidate check that rejected out_of_scope, a stale "a person reviews
                          # every not_carried candidate" sentence). (1) B1 only, config values: `r3_revision_log: "RLOG1"` (the
                          # existing governed channel, no code change) and `r3_b1_general_routing: "B1-GEN6"` = GEN5 + prompt
                          # rules (stable need ids, change only what an open issue needs, a difference of users is not a
                          # conflict and the QC returns such an entry to the domain agent; packet tag +GEN6) + one routing item
                          # (a reported conflict linked to an open evidence issue that a person already decides is recorded with
                          # it, not asked twice; nothing is released at a budget stop). (2) Shared by A and B1, no config key:
                          # the R3 candidate check accepts `out_of_scope` (as the packet, schema and prompts always allowed);
                          # identical partial-support findings of one claim (UR text + a sub-aspect that repeats it) are one
                          # finding, the repeat kept in its content and every QC assessment kept; a COV1 packet no longer carries
                          # the handbook sentence that a person reviews every not_carried candidate. No budget, cap, check item,
                          # threshold, formula, scale, weight, gate, role or safety standard changes.
                          # 0.42.0: QFD1 + B1-GEN5 + BUD1 (opt-in)
                          # 0.3.0 acceptance fixes: approval supersession, structured conflicts,
                          # decision provenance, classification-stability check
                          # 0.3.1 prompt v3: UR = user need (WHAT), DR only in Stage 2 (SOP 01/02);
                          # semantic-QC code SOLUTION_AS_NEED
                          # 0.3.2 targeted G1 human adjudication (05/02 step 4-5): per-item decisions,
                          # need structurer applies only those, deterministic fidelity check, same-gate recheck
                          # 0.3.3 partial adjudication records (decisions over several messages; revision
                          # starts only when every open issue is decided)
                          # 0.3.4 fidelity check also compares the secondary tags of split parts
                          # 0.3.5 G1 semantic-QC packet without engine bookkeeping (request IDs tripped the
                          # identifier guard); recorded retry of a semantic QC that did not run
                          # 0.3.6 adjudication 'correct_note': the person can have an out-of-date
                          # ambiguity_note corrected by the need structurer (checked: note must change)
                          # 0.3.7 conflict rulings and decisions of every adjudication round carry into later
                          # G1 checks and the semantic-QC packet (an earlier ruling showed as a waiver)
                          # 0.4.0 E-1 targeted G2 revision (relation values + DR wording only, researcher-
                          # approved with restrictions); integrates the parallel workstreams (docs/PARALLEL_WORKSTREAMS.md)
                          # 0.4.1 E-1 roof item: rationale text of one roof pair corrected by decision
                          # (C-6=B); G2 semantic QC gets every G2 round + accepted findings
                          # 0.4.2 a roof:a~b issue is answered by a roof-rationale decision on that pair
                          # 0.4.3 RD-OD19/19a/21: no UR 'explicitly not evaluated' at G2–G4; targeted return to
                          # 0.4.4 P1 human SOC rating review at G3 (RD-P1-20261109): explicit 1-7 per DR x dimension,
                          # bound to the SOC version, laid over the candidates; nothing filled; formula untouched
                          # G1 (exclude only) + Stage 2 drops only the removed URs' relation columns (unlinked
                          # DR kept, escalated); formal_evaluation config frozen with every approval
                          # 0.4.5 RD-Q2/Q3-20261109: semantic QC prompt v4 with a stage-specific checklist and a
                          # per-item coverage ledger (incomplete = not performed); change-impact QC between
                          # revisions; a gate passes only on a complete full-scope review of the current output
                          # 0.4.5 reissue-request (researcher instruction 2026-11-09 round 9): engine withdraws a stale gate
                          # request that lacks an input path the gate now offers (G3 SOC issues -> soc_rating_review) and
                          # re-checks the same gate; decides/waives nothing, runs no stage agent
                          # 0.4.5 researcher 2026-11-09: SEMANTIC_QC_NOT_PERFORMED cannot be accepted (QC is not bypassable);
                          # the G3 review subject includes the P1 human SOC ratings, so new ratings get a QC before approval
                          # 0.4.6 RD-E1R-20261110 (researcher decision C-25=B): E-1 may set the correlation of an existing
                          # roof pair; the decision stands alone and the engine applies it deterministically (no model or
                          # prompt), rationale/evidence/status/pair order byte-identical; fidelity check enforces it
                          # 0.4.7 RD-RG-20261110 (researcher round 14, workstream C): runguard - a copied run dir
                          # binds task packets to its own agent_tasks (never the original's); opt-in run ownership
                          # (run_owner.json) refuses other Claude Code sessions in run_lock; qc-consistency analysis
                          # (sqlite read-only). No Stage Gate, formula or record changes.
                          # 0.4.8 RD-QCA-20261111 (researcher approved QC improvement A): semantic QC prompt v5 /
                          # qc-checklist-2 - every review checks that named interface details, entry points and
                          # states are evidenced, labelled as design hypotheses, or taken from a stated dependency;
                          # deterministic attention hints per item. Same items, codes, gate rules and approvals.
                          # 0.4.9 HIL-reduction (researcher 2026-11-12; SMPF methodology untouched): P2a deterministic Gate
                          # check before semantic QC (no QC for an output it returns anyway); P2b opt-in config
                          # semantic_qc_auto_retries (<=2) re-runs an incomplete semantic QC, waives nothing; P2c l1_audit
                          # before/after record of return-to-domain retries; authority triage / decision package tooling.
                          # NOTE: docs name a separate 'v6 roof-QC candidate' 0.4.9 (dev copy only); renumber it on integration.
                          # 0.5.0 RD-G2IMP-20261113 (researcher instruction 2026-11-13; G0 was already removed in v0.9): the QFD
                          # translator makes an evidence-bound first importance assessment (k_i, 1-5) at G2 for URs the research
                          # team did not rate; user ratings are kept and win; AI candidates are labelled ai_estimate, QC-checked,
                          # and become k_i only through human acceptance (default) or a researcher-approved policy; formulas,
                          # gates, seven agents, three rankings unchanged. Rubric anchors are an UNRATIFIED candidate.
                          # 0.5.1 RD-G3EXCL-20261113: DR explicitly not evaluated at G3 leaves the effective set (G2 re-check, no agent re-run)
                          # 0.5.2 round-1 test review (2026-11-13, candidate): deterministic evidence-traceability checks
                          # (trace_checks.py; severity per run config, default info), traceability / ranking-summary /
                          # opt-in alpha sheets and PDF pages, domain prompt v6 rules; formulas and Min-Max unchanged
                          # 0.6.0 RD-V0107-20261117 (researcher handbook v0.10.7, 2026-11-17), opt-in per run with config
                          # handbook_rules "v0.10.7" (legacy runs unchanged): UR<=20 / DR<=25, candidate->UR trace, DR detail
                          # records with core names, UR coverage, relation reasons, negative impacts outside the matrix,
                          # all-pair roof screening, k candidates by the need structurer after G1 (candidate anchors),
                          # G1 four / G2 five items in the gate summary, M primary + P sensitivity at G4, export check
                          # after G4. Formulas, Min-Max and the pinned calculator unchanged
                          # 0.6.1 RD-G1C-20261118 (researcher, plan C: G1 partial revision + batch review; v0.10.7 runs):
                          # adjudication 'merge', exclusion_kind, candidate-record updates, person-added conflicts,
                          # UR_LIMIT_EXCEEDED answered by per-UR decisions (never waived; G1 re-check decides),
                          # read-only `adjudication-check` pre-check; fix: v0.10.7 stage-1 records reach revise_needs
                          # 0.6.2 RD-ULC-20261118 P1 (UR-limit calibration, pilot sandbox only): `pilot-fork` (independent,
                          # hash-linked copy of a run), over-limit review standard (limit_review.py, sandbox-only; a
                          # formal run refuses it), watermarked sandbox exports, read-only `ur-sensitivity`.
                          # UR_LIMIT / DR_LIMIT values and every formal Gate rule unchanged
                          # 0.7.0 RD-ULC-TIER-20261118 (development-trial candidate, v0.10.7 runs; formal-evaluation runs keep
                          # strict_20): G1 UR-count tiers <=20 normal / 21-25 only after the researcher's per-UR review
                          # (E/S/C/R/Q) / >=26 blocking; DR<=25; rule version recorded in every G1 report, approval and log
                          # 0.8.0 RD-CSI-20261118 (development trial, opt-in csi_rules on v0.10.7 runs): quotation and
                          # provenance checks, invalid DR references (not waivable), DR-change impact on coverage and
                          # QFD, issue ledger (resolved / approved exception / unresolved), re-check ledger, SOC
                          # mechanism records and abstain diagnoses (no exclusion for SOC insufficiency), DR type and
                          # design assumptions, form-only intake; UR-count trial tier only as a case-specific decision;
                          # decision-oriented PDF and extra Excel sheets; supplementary sensitivity checks
                          # 0.9.0 RD-QF-20261119 (development trial): current integrity validation kept apart from the historical
                          # gate record, one issue registry (stable IDs; resolved_verified / approved_exception / unresolved /
                          # closure_unverified) shared by Excel and PDF (red = confirmed error, yellow = requires review),
                          # run_id / revision_id / export_id, complete / partial / blocked-diagnostic labels, diagnostic export
                          # 0.9.1 RD-SUBASPECT-20261119 (development trial): optional structured UR sub-aspects
                          # (ur_details.sub_aspects: id, text, support type, evidence) handed to stage 2 with the UR;
                          # coverage.aspect_coverage judged per sub-aspect (a UR is never full while a sub-aspect is not);
                          # correct_details may set sub_aspects and the records of a split part
                          # 0.9.2 G1 revision recovery (development trial): the G1 pre-check and the decision validation run the
                          # transfer guard's own check; a blocked / failed / empty stage-1 agent call is an execution failure (no
                          # stage output, no gate, no human request); an adjudication is rebuilt on the last non-empty proposal
                          # 0.9.3 report layer (development, not ratified): one registry item per design assumption (ID
                          # collision fix), field-level red / yellow markers, one exclusion row per removed UR, drafting notes
                          # shown in their effective state, the issue ledger sheet derived from the shared registry, and an
                          # optional post-run review file (classification, pending mandatory review records, decision table)
                          # that is part of the revision identity and never changes stage outputs, numbers or gate decisions
                          # 0.9.4 (development, not ratified): the researcher's post-run correction of G2 fields
                          # (post_run_correction.py; closed list of operations, applied by the engine on a NEW copy of the
                          # run, re-checked and recomputed with the pinned formulas, earlier versions kept), counter-evidence
                          # and unverified mitigation on design assumptions, the design-assumption register with
                          # verification plans, two-part mandatory reviews (design-risk review now / product validation
                          # later), one red/yellow summary shared by both files, and the PROPOSED, non-binding G4 release
                          # criteria G4-RC-0.1 (release_criteria.py; the analysis status rule is unchanged)
                          # 0.9.5 (development, not ratified; report layer and review rules only): a mandatory review
                          # closes only with outcome approved / approved_with_conditions (revise_dr / not_acceptable keep
                          # it and its items open); one category set (researcher decision / mandatory review / prototype
                          # validation / accepted limitation) shared by the analysis reasons and both files; decision-table
                          # status computed from recorded decisions; the researcher's recorded coverage disposition shown
                          # next to the agent's G2 proposal; proposed criteria revised to G4-RC-0.2 (still not binding)
                          # 0.9.6 (development, report layer only): once the researcher's G4-RC-0.2 adoption is
                          # recorded, the "blocks analysis completion" field of the issue registry, decision table and
                          # assumption register follows the criterion each item is held under (an assumption awaiting
                          # prototype validation is not shown as blocking); export check BLOCKS_FOLLOW_RULE
                          # 0.9.7 (development, PROPOSED rule amendment CSI-0.2, not ratified, opt-in through the config key
                          # rule_amendment, sandbox / pilot use; every run without it is unchanged): R-A quotation
                          # attribution by the citation attached to the quote instead of a 24-character window; R-B explicit
                          # SOC 1-7 anchors; R-C..R-F SOC meaningfulness only from a participant-stated goal / value /
                          # importance / reflective engagement, QFD links of strength < 5 are not user evidence; endpoint and
                          # listed-DR human-review flags; `pilot-amend` applies it to a sandbox copy only
                          # 0.9.8 (development, RD-CC-DECIDE-20261121 / RD-SIM-SOC-20261121): `pilot-soc-review` turns the
                          # human SOC rating review (P1) on in a pilot SANDBOX only (sets soc_human_rating_review_decision_id,
                          # traced in sandbox_soc_human_review.json + a log event; formal runs refused); Windows tasks_dir
                          # rebinding on macOS/Linux; STHeiti PDF font fallback. Formulas and gate rules unchanged
                          # 0.10.0 RD-V0108-20261121 (researcher instruction 2026-11-21), opt-in per run with config
                          # handbook_rules "v0.10.8" (a superset of v0.10.7; v0.10.7 / v0.10 runs unchanged): no UR count
                          # limit (UR-NO-LIMIT-v0.10.8); G1 evidence audit per evidence item, coverage report, reasons of
                          # both classification layers, UR justification; k from the consequences of the unmet need;
                          # translation chain (objective, principal DR, verification criteria, user evidence vs design
                          # inference vs unverified technical assumptions); structured relation notes, 0 vs null, zero-cell
                          # review; SOC ratings need evidence, simulated values never formal, meaningfulness consistency;
                          # G4 independent exact verification (verify_calc.py) and robustness (robustness.py); cross-gate
                          # dependency tracking (dependency.py): stale approvals become history, the gate re-validates;
                          # FINAL only when every gate is current and nothing is simulated / pending; exports carry
                          # current validity, SOC provenance, verification and robustness. Every run: current integrity
                          # uses the evidence-aware quote attribution (the six DEV2 window findings were verified false
                          # positives, attribution_audit.py); simulated SOC refused outside a sandbox. Formulas, Min–Max,
                          # the pinned calculator, the four stages, G1–G4, seven agents and three rankings unchanged
                          # 0.10.1 pilot-testing infrastructure (engineering only; SMPF methodology untouched): condition A
                          # runs under handbook v0.10.7 / v0.10.8 with the same Structured I/O as B (assess_importance,
                          # v0.10.7 translate_qfd keys, v0.10.8 Step 12-13 verification + robustness; no Gate in A);
                          # fairness prompt checks parse rule-set labels and compare only shared tasks; isolated pilot
                          # environment `python -m smpf_mas pilot ...` (smpf_mas/pilot/): frozen input copies and hashes,
                          # environment / code fingerprint, condition + mechanism-variant runs, per-run snapshots, usage
                          # ledger (harness-reported only, never estimated), objective metrics, unfilled expert-score slots
                          # 0.11.0 RD-V0109-20261122 (researcher instruction 2026-11-22, handbook v0.10.9-dev, development
                          # version, not ratified): explicit evaluation_mode DEVELOPMENT / FORMAL fixed at run creation
                          # (a sandbox is always DEVELOPMENT); simulated SOC values and simulated development decisions are
                          # permitted and labelled in DEVELOPMENT and refused at entry, gate AND calculation in FORMAL;
                          # declared FORMAL runs take SOC from study participants (participant_ratings.py: kept as imported,
                          # never imputed, aggregated only by an approved procedure); four governance concepts reported
                          # apart (historical approval, current validity, development completion, formal eligibility from
                          # data provenance); five-way issue classes; G2 audit (g2_audit.py: deterministic facts + domain-
                          # agent proposals + independent QC re-check, proposals only); conflict and mandatory-review state
                          # machines (confirmed != resolved; acknowledged != reviewed); post-run correction adds k, DR
                          # translation-chain fields, conflict states, new / removed links with full notes, simulated
                          # development decisions and fresh dependency fingerprints; gate re-validation in dependency order
                          # (revalidation.py); robustness adds anchor removal and relative-zero notes. Formulas unchanged.
                          # 0.11.1 RD-RANKING-STAGE-20261122 (researcher confirmation 2026-11-22, stage-specific ranking policy):
                          # SMPF-MAS pilot and formal evaluation use the multiplicative M as the primary and final ranking, P as
                          # the supplementary sensitivity analysis, QFD-only as the comparison, the same approved method for A, B1
                          # and B2 (ranking_policy.py). Enforced for handbook v0.10.7 / v0.10.8 and formal_evaluation configs:
                          # config validation (A has no G4), G4 decision, G4 check, pilot init, fairness check, report labels.
                          # Historical P-primary course-case results and runs of earlier rule sets are never rewritten.
                          # Formulas, Min-Max, (x-1)/6, the pinned calculator and the three rankings unchanged.
                          # 0.11.2 development-pilot configuration support (no methodology change): optional config keys
                          # evidence_provenance (the researcher's declaration that evidence is simulated / synthetic / per intake;
                          # labels pilot manifest, fairness flag and exports only) and intended_case_id (a per-case pilot config is
                          # refused for any other case); `pilot init --dry-run` runs every check and writes nothing.
                          # 0.12.0 handbook v0.10.10-dev, RD-V01010-20261122 (researcher instruction 2026-11-22, rules R01-R14,
                          # overlay `rules_overlay: v0.10.10`): rules_v01010.py (nine-state issue lifecycle, G2 conditional release
                          # with PROVISIONAL downstream, dynamic risk screen, selective invalidation, k-review policy, coverage
                          # tracks, stage A/B, split lineage, one integrated HoQ without count caps), dependency.LAYOUT (G3 rests on
                          # DR content, not Q), participant SOC arithmetic mean with dispersion (pinned integer calculator per
                          # participant), audit_v01010.py (risk_screen, coverage_tracks, split_review, need_tension, audit_verify),
                          # PRC records split_candidate / risk_record / coverage_track / need_tension, sandbox.apply_rules_overlay,
                          # export sheets / pages. Formulas, Min-Max, (x-1)/6, the pinned calculator and the three rankings unchanged.
                          # 0.12.1 version marker only (D-20, researcher's choice 2026-11-22): runs made after the Round 6 labelling
                          # fixes (SIMULATED provenance, k placeholders, legacy 'verified_resolved' wording, entries_fingerprint) are
                          # distinguishable from earlier 0.12.0 runs. No methodology, formula or calculation change.
                          # 0.11.3 workflow correction (no methodology change): a targeted G1 adjudication request no longer
                          # demands a human answer to SEMANTIC_QC_NOT_PERFORMED when the retry limit was reached before any
                          # semantic review was spent (0.4.9 P2a). The issue stays open and non-waivable; the revised output
                          # is reviewed by a full semantic QC and G1 passes only on that completed review.
                          # 0.11.4 R2-pilot root-cause corrections (development branch; no formula, ranking, QC or Gate rule
                          # changed; see docs/ROOTCAUSE_R2_20261123.md): a G1 return that does not concern the context analysis
                          # re-runs only the need structurer (ENG-RC-RETRY); items one participant repeats word for word are
                          # reported as one statement per UR, info only (ENG-RC-EVIDENCE); condition A's failure record names
                          # why each k is missing (ENG-RC-DIAG); output language follows the evidence, with an escalate-level
                          # G1 check (ENG-RC-LANG); registered hash-bound correction of the two descriptive case fields agents
                          # see (ENG-RC-LABEL); the pilot report counts simulated decisions and SOC cells apart from evidence.
                          # fix-branch addition (no methodology change; pilot SANDBOX of condition A, DEVELOPMENT only): pilot-simulate-k / pilot-simulate-soc,
                          # k fallback RD-SIMK-FALLBACK-20261130 (see docs/DECISION_REGISTER_SUPPLEMENT.md).
                          # 0.13.0 R3 B1 control plane (development; experiment-control C02-C04, C03, C06, D07; no
                          # formula, ranking, QC, Gate or research rule changed; see smpf_mas/control.py): per-run lease
                          # with generation (no time-out takeover), OS file lock, task-packet state machine with atomic
                          # claim, allowlisted collector, read-only consumed snapshots + audit mirror outside the run,
                          # verification before every write / export (PROVENANCE_COMPROMISED stops a run for good),
                          # technical retries (max 2 after the initial attempt) separate from semantic revisions.
                          # 0.14.0 R3 B2 isolation (development; experiment-control C01, C02, C05, D06; no formula, ranking, QC,
                          # Gate or research rule changed; see smpf_mas/isolation/): sibling execution packages for A and B1
                          # from one snapshot, generated Claude Code settings (dontAsk, deny rules, OS sandbox, no bypass / auto
                          # memory / connectors / MCP), a fail-closed PreToolUse tool guard (claimed-output-only writes by the
                          # assigned subagent, engine-only Bash, condition subagents only), engine refuses other conditions,
                          # pilots and outside runs dirs in a package, T15 pair check, formal mode refuses an unregistered model.
                          # 0.14.1 R3 B2 hardening (development; C01, C03; no research rule changed): start_claude.sh takes a
                          # package session lock as well as the pair lock, and the tool guard (smpf-tool-guard/2) refuses every
                          # call of a session whose process ancestry does not hold them (a `claude` started directly in a
                          # package, or a second session beside a launched one, gets nothing done).
                          # 0.15.0 R3 B3 conditions and ranking policy (development; RD-R3-SHEET-20261130; D01, D02, T13; no
                          # formula or weight value changed; see smpf_mas/rules_r3.py): config rule_revision "R3" (layered on
                          # v0.10.8 + v0.10.10 overlay); A and B1 only, B2 refused for R3 and declared formal runs; defaults A,B1;
                          # no Experiment-3 ESS slot; the researcher's pre-registered ranking_policy_registration replaces the
                          # design team's method decision (M final, Step 13 baseline 50/50, fixed sensitivity 10/90..90/10).
                          # 0.16.0 R3 B4 user-consensus ratings (development; RD-R3-SHEET-20261130 B4/A3/A4/A7; R09, D03, T10,
                          # T11; see smpf_mas/consensus.py): no AI k or SOC candidate in R3; A and B1 share WAITING_USER_RATING
                          # (Step 8 waits for k, Step 10 for SOC); pending lists X01/X03 and consensus files X02/X04 of
                          # R3-ext-0.2-draft with the program-level rules; scores bound to SMPF-ITEMHASH-1-draft; person-only
                          # consensus-import; DEVELOPMENT generator SIMULATED_USER_CONSENSUS (seeded), refused in FORMAL.
                          # 0.17.0 R3 B5 method audit fields (development; RD-R3-SHEET-20261130 B5/A5; R01-R03, R05-R08;
                          # see smpf_mas/r3_audit.py): evidence roles, de-duplicated participant counts, candidate trace,
                          # core needs, design assumptions, coverage grades, relation states and deep-review cells, DR
                          # conflicts graded apart from the roof; one function set for A (shared validation) and B1 (G1/G2);
                          # criteria are candidate rules R3-CANDIDATE-RULES-v0 with parameters, FORMAL refused until frozen.
                          # 0.18.0 R3 B6 revision and lifecycle (development; RD-R3-SHEET-20261130 B6/A2/A5/A6; R04, R10,
                          # D04; see smpf_mas/r3_lifecycle.py, safety_review.py): revisions bound to a scope (base
                          # version + hash, issues, allowed items, dependencies; out-of-scope changes not adopted);
                          # D04 stagnation / cycle / development cap instead of a fixed retry count; condition A
                          # self-checks and revises locally (v1 kept); the shared safety review pause (A and B1);
                          # researcher stop; complete / partial / blocked release; the R3 issue labels (A2).
                          # 0.19.0 R3 B7 export and exchange (development; RD-R3-SHEET-20261130 B7/A1; field mapping
                          # 06/04, R09, R10, D01; see smpf_mas/r3_export.py, exports/xlsx_r3.py, pdf_r3.py,
                          # r3_status.py): R3 sheets and pages (release status, ranking policy, UR evidence trace,
                          # assumptions, coverage, relations, conflicts, consensus rating sources, issue ledger, ranks
                          # and the five sets); no design-team method wording; a partial / blocked run exports its
                          # legal results only, without ranks; the X05 sealed-results file (R3-ext-0.2-draft).
                          # 0.20.0 R3 B8 documentation sync (development; RD-R3-SHEET-20261130 B8, §7-B2): v0.10 pins
                          # of the package files read at run time (smpf_mas/spec_pins) so a v0.11 package update
                          # changes R3 runs only; per-condition operating rules and no evaluation material in the
                          # isolation packages; agents / skills / AGENTS.md without B2 default or design-team
                          # method choice for R3; A/B consistency hash tool; person-run apply script for the
                          # protected v0.11 package files and the proposed CLAUDE.md.
                          # 0.20.1 R3 C acceptance fixes found by the live semantic run: an R3 config needs
                          # semantic_qc true (R3_03: an independent QC round per B1 stage); the stage-3 consensus
                          # note no longer lists exchange IDs (their hash digits could block the G3 QC packet in the
                          # outbound identifier check).
                          # 0.20.2 R3 C, found by the live B1 run on 0.20.1: an R3 same-stage request_revision that
                          # names issue_ids is bound to their items (R04; the live need structurer renumbered every
                          # UR and flipped core statuses the person had not named, and the Gate adopted it): the Gate
                          # refuses changes outside them and stage 1 re-runs the need structurer only; next-actions
                          # lists `advance` for a running run with nothing pending.
                          # 0.20.3 R3 C, found by the live B1 run on 0.20.2: a scoped revision packet (a person's or
                          # an automatic R04 return) carries the bound base output as previous_output (stamps
                          # stripped); without it the need structurer could not keep the other items and wrote nothing.
                          # 0.20.4 R3 C, found by the live B1 run on 0.20.3: the audit mirror path recorded at run
                          # creation is used by every later caller (a consensus import run with another engine copy
                          # opened a second mirror and the next check marked an intact run PROVENANCE_COMPROMISED).
                          # 0.20.5 R3 C, found by the live B1 run on 0.20.4 (G2): (a) a DR pair's conflict and roof
                          # entries are their own R04 item PAIR:<a>~<b>, a dependency of either allowed DR (they
                          # counted as part of both DRs, so revising an allowed DR's conflict read as changing the
                          # other DR); (b) after an out-of-scope finding the next return stays bound to the adopted
                          # base and lists the refused items as not adopted (it was bound to the refused output, so
                          # a later round passed with changes nobody authorised); (c) the R3 stage-1/2 rules tell a
                          # B1 agent what a revision scope means (only condition A had that text).
                          # 0.20.6 R3 C, found by the live B1 run on 0.20.5 (G2): the base a scoped return or A's
                          # self-revision gives as previous_output is in the output-contract form (conflict objects,
                          # roof screening without engine fields); the agent copied the stored conflict strings and
                          # its answer failed the output schema, which forced a whole-output return.
                          # 0.21.0 SIMULATED checklist fill RD-R3-SIMSHEET-20261201 (user 2026-12-01, DEVELOPMENT only,
                          # not a researcher judgment), C-2b: after a return on a material R05 assumption or a high R08
                          # conflict, an agent that lowers that label opens R3_SELF_DOWNGRADE (candidate rule
                          # R05R08-DOWNGRADE, parameter self_downgrade_needs_person): non-waivable for a bulk accept,
                          # cleared in B1 only by a person's accept naming it (a simulated one is refused on a
                          # safety / privacy / accessibility tagged DR), open in A; read along the revision chain.
                          # C-1b: a case may carry the researcher's pre-registered core-need criteria; A and B1 get the
                          # same list in the stage-1 packet and R06 accepts a core status only on it (basis
                          # registered_criterion; parameter core_by_registered_criteria); a case without one keeps its
                          # input hash. Q1 (a): price / cost wishes are a project constraint (agent rule text); the
                          # engine flags UR / DR texts naming a price term, info only (parameter price_terms).
                          # 0.22.0 C-5b (RD-R3-C5-20261201, researcher decision 2026-12-01): after a return on a
                          # material R05 assumption, reclassifying it from assumption_to_validate to a resolved class
                          # opens R3_SELF_RECLASSIFY, handled like C-2b (parameter reclassify_after_return_needs_person).
                          # 0.22.1 C-5b fix (live build9): the relabel is caught also when the R05 block came from a
                          # mandatory safety / privacy / accessibility tag (R05-MATERIAL-TAG) and the agent's own
                          # material flag was false; 0.22.0 read only the flag. Same decision, no new rule or parameter.
                          # 0.23.0 C-6b (RD-R3-C6-20261201, researcher decision 2026-12-01): removing a mandatory
                          # review tag from the returned DR (R05) or pair (R08) opens R3_SELF_UNTAG, handled like C-2b;
                          # a simulated confirmation is always refused (parameter untag_after_return_needs_person).
                          # 0.23.1 labels only (RD-R3-CONFIRM-20261201): C-1b and C-2b are now user-confirmed, not a
                          # simulated fill, in the rule texts and the C-2b issue message; Q1 (a) stays a simulated fill.
                          # 0.23.2 labels only (RD-R3-Q-20261201): Q1 (a) is the user's choice in the rule texts, the
                          # agent rule text (rules_r3.md 4b, 8) and the R3_PRICE_TERM message; behaviour unchanged.
                          # 0.23.3 X05 exchange id: a hex tag that carried 'B1' / 'B2' by chance (about 1 export in 25,
                          # an intermittent failure of the T14 export test) is re-hashed with a counter; clean ids unchanged.
                          # 0.23.4 RD-R3-SIMREVIEW-20261201: a mandatory safety review with a simulated_* reviewer role
                          # (researcher-authorized, DEVELOPMENT only, quoting the authorization) is stored as
                          # SIMULATED_SAFETY_REVIEW and labelled in the release record, X05, PDF and workbook; refused
                          # in FORMAL. Before, a simulated_* role was accepted with no label.
                          # 0.23.5 C-7a (RD-R3-C7-20261201): an R3 run is released by its R3 release status; the
                          # v0.10.10 R11 G2 release is recorded as NOT_APPLICABLE_R3 (its result kept as internal audit data)
                          # and no BLOCKED / PROVISIONAL from it reaches the status line, eligibility, gate states or pages.
                          # 0.24.0 D10 freeze draft (`freeze-draft`, smpf_mas/freeze.py): verify-pair, two deterministic
                          # package ZIPs and hashes, engine source, the 13 checklist items with empty researcher fields;
                          # always DRAFT_UNSIGNED or REFUSED - it never freezes or signs (automatic sign-off is forbidden).
                          # 0.25.0 D09 / item 12: development-case exclusion registry (fingerprints only, no evidence text;
                          # configs/development_case_registry.v1.json, tools/build_dev_case_registry.py) and the read-only
                          # `dev-case-overlap` check of a candidate case; it reports overlaps and never decides eligibility.
                          # 0.25.1 RD-R3-SIMSHEET2-20261201 rehearsal: a formal config refuses any SOC-weight / alpha-beta /
                          # method approval whose role or provenance is simulated_* or synthetic_test_reviewer (before, only
                          # the schema was checked; the gap was hidden only because the R3 candidate rules are not frozen).
                          # 0.25.2 rehearsal P4 (a run created as FORMAL R3, rules frozen in the test process only): a declared
                          # FORMAL run refuses synthetic_test_reviewer / synthetic_script decisions whatever the case label
                          # (P4-2); a consensus file's item_hash_method must equal the pending list's, and the FORMAL RG04
                          # freeze check reads the engine's own method, not the file's claim (P4-9).
                          # 0.26.0 R3-CANDIDATE-RULES-v1 (RD-R3-GOV-20261202, RD-R3-GOV-SHEET-20261202), opt-in per run
                          # (`r3_ruleset: v1`; v0 runs and packets unchanged): C-8 concern identity, semantic states,
                          # change classes, revision budgets, S1 / S2 / S3; C-9 researcher decision constraints (B1),
                          # rule-conflict lock, no silent override; C-10 assumption-level four categories with safeguard
                          # checks and the B1 named confirmation; C-11 researcher adjudication of R08 high conflicts
                          # (r3_gov.py, r3_gov_flow.py, prompts/rules_r3_gov_v1.md). The human decision store gains
                          # human/constraints and human/adjudications; no agent permission changes.
                          # 0.26.1 build11 finding (labels only): the release record's formal-eligibility reason, the
                          # R04 revision scope's rule label, the stage-1 packet's inputs.r3.candidate_ruleset and the
                          # FORMAL refusal message name the run's own ruleset (v1 runs said v0); v0 output unchanged.
                          # 0.26.2 build12b finding: stage2_output r3_assumptions declared harm_if_wrong, safeguard,
                          # residual_risk, requirement_effect and validation_plan as bare ["object","null"]; the packet
                          # contract closes every object, so the agents' schema allowed only null or {} and the C-10
                          # harm / safeguard record could not be written. The five objects now list their fields (no
                          # "required": the engine's own checks report what is missing). v0 schemas unchanged.
                          # 0.27.0 R3-CANDIDATE-RULES-v2 (RD-R3-B12C-R7 / -S / -T / -TERM-20261203), opt-in per run
                          # (`r3_ruleset: v2`; v0 / v1 runs and packets unchanged; v2 keeps every v1 rule): R-8 UR text
                          # evidence mapping with the checker's support assessment (C1 / C2), non-waivable unsupported
                          # claims (C3), the researcher's C4 decisions (criterion clarification, design-inference
                          # authorisation), the D-22 substantive redesign exit (E1-E10, C5) with section 3 capability
                          # removal, C6 assumption lineage, and the researcher's scope-expansion decline (B1, QC
                          # revalidated, no revision). r3_v2.py, prompts/rules_r3_gov_v2.md; human store gains
                          # human/criterion_clarifications, human/design_inference_authorizations, human/scope_declines.
                          # 0.27.1 ENG-B13-01: the v2 sub-aspect field r3_text_map passes the G1 sub-aspect check.
                          # 0.28.0 R-A1 (researcher's choice in the build14 review, RD-R3-CC05 2026-12-03), opt-in per
                          # run (`r3_a_handover: "R-A1"` with r3_ruleset v1 / v2; configs without it behave as 0.27.1):
                          # when A's C-8 budget is used up and every open issue is tier T5 (CLASSIFICATION_DOUBT) or T6
                          # (advisory codes, R3_COVERAGE_GAP), A hands over instead of stopping; the issues stay
                          # unresolved non-blocking limitations (A's own judgement, not independently checked, not
                          # accepted by a person) in the release record, X05 issue_records / note and the workbook.
                          # T1-T4, OTHER (choice pending) and unlisted codes stop as before. B1, D-19, budgets unchanged.
                          # 0.29.0 R3-CANDIDATE-RULES-v3 (RD-R3-D17-20261203: 'OTHER 選 (a)，D-17 照建議'), opt-in per
                          # run (`r3_ruleset: v3`; v0 / v1 / v2 runs, packets and prompts unchanged; v3 keeps every v2
                          # rule): D17-D1 prior_claim assessments (a reworded unsupported claim stays open), P-1
                          # inference assessments (not reasonable = partial support), D17-D2 / P-2 coverage_effect
                          # assessments (E6 for multi-DR URs; core UR with fewer / weaker DRs -> R3_COVERAGE_CORE_PARTIAL),
                          # P-3 removed capability across every DR, P-4 counterevidence_removed assessments and the
                          # non-waivable R3_COUNTEREVIDENCE_REMOVED; r3_v3.py, prompts/rules_r3_gov_v3.md, packets
                          # +GOV3. R-A1: OTHER is T6 in a v3 run (option (a), with the v3 agent rule), blocks otherwise.
                          # 0.29.1 engineering corrections of the build15 defects (RD-R3-B15-ENG-20261203; v3 rule
                          # content, codes, formulas, scales, weights, budgets, core criteria, agent authority unchanged):
                          # ENG-B15-01 an in-progress run's release / diagnostic export lists its legal (approved)
                          # stages and labels the stage at its gate 'in_progress' (進行中（未核准）), never passed;
                          # ENG-B15-02 P-2 / P-4 compare with the latest QC-reviewed version of the revision chain
                          # (r3_v3.validation_base; B1 completed QC, A complete self-check), not the R04 scope base, and
                          # read the revision logs in between; ENG-B15-03 R04 subjects are classified
                          # (r3_lifecycle.classify_subject): P-4's 'DRa~DRb' is the pair record, only the stage output
                          # itself is ALL (whole_output_by), an unrecognised subject authorises nothing
                          # (unresolved_subjects), stageN/uncertainties is bookkeeping, and open scope-expansion requests
                          # are carried across returns (pending_expansion_requests) and escalated again until decided.
                          # 0.29.2 engineering correction of ENG-P3-01 (RD-R3-ENG-P3-01-20261204; v3 rule content, codes,
                          # formulas, scales, weights, budgets, core criteria, agent authority unchanged): an accepted
                          # 'explicitly not evaluated' DR (G2 / G3) or UR (G1) left an R3 B1 run stuck, because the stage
                          # output's evidence_links to it were reported as R3_EVIDENCE_LINK_INVALID ('not an active ...',
                          # non-waivable, no authorised revision item). r3_audit.link_findings(historical=...) keeps such
                          # links as history (never reported, never in a calculation; their other fields are still
                          # checked); a link to a target that is neither active nor excluded stays invalid. The exports
                          # list them in the exclusion table as 'historical links of an excluded DR'.
                          # 0.30.0 integration of the approved engineering branches (RD-R3-IMPL-INTEGRATION-20261204;
                          # v3 rule content and codes, formulas, scales, weights, budgets, core criteria and agent
                          # authority unchanged; allow_formal_run=false): additive exchange format R3-ext-0.3-draft
                          # (X05 integrity digest, development-only SOC weight status, review-history fields; ext-0.2
                          # still accepted), O-P3-02 governed mandatory re-review (re_review records, STALE state,
                          # N=2), O-P3-03 dual-track ranking validation (x05-verify-log), ENG-S2-01 governed
                          # revision_log channel (opt-in r3_revision_log RLOG1) with the P-4 clarification, the M-2
                          # simulated-score generator evidence_keyed_mean_v1 (workflow testing only), issue
                          # content_hash, governance burden tools, restricted real-case isolation RC-1..RC-10 (approvals
                          # registry empty), S1 and ENG-P3-01 regression tests
                          # 0.31.0 final revision before the formal experiment (researcher instruction 2026-12-12;
                          # no formula, normalisation, weight, ranking or agent-authority change; allow_formal_run=false):
                          # opt-in `rating_input_mode: independent_mean_v1` - Step 5 / Step 10 values are the target
                          # users' INDEPENDENT arithmetic means (decimals kept exactly, never rounded, missing and
                          # unable-to-judge explicit, never 0), not a consensus; shared exchange contract
                          # R3-ext-0.4-draft (X02A / X04A, X05 widened), decimal-input derivation of the pinned
                          # calculator (the pinned file is byte-identical), one rating-input check for A's self-check
                          # and B1's G2 / G3, packet rules +IND1 (workload planning targets about 10 URs / 20 DRs, not
                          # limits), launcher OS-temp scrub for the sequential workflow (T16 simultaneous execution
                          # stays not accepted). Runs without the option are unchanged.
                          # 0.32.0 R5 common structured input (researcher's decision 2026-12-14; no formula, rule,
                          # weight, ranking or agent-authority change): optional `background_scope.case_background`
                          # (field names + verbatim text of the research team's form) is read by the context analysis
                          # of A and B1 alike as context only, never as evidence; it enters the input hash only when
                          # registered, so cases without it keep their hash.
                          # 0.33.0 condition A handover R-A2 (CANDIDATE, DEVELOPMENT; researcher's instruction of
                          # 2026-12-15; opt-in `r3_a_handover: "R-A2"` with r3_ruleset v1 / v2 / v3; runs without it,
                          # R-A1 runs and every B1 run are unchanged): stopping the self-revision (budget, S1, T02,
                          # T03) hands over instead of ending the run when no T1 (schema) / T4 (safety) issue is open;
                          # T2 / T3 / T5 / T6 issues stay recorded limitations; URs / DRs with an open T2 issue are
                          # excluded from the calculations and listed. Limits are run parameters
                          # (r3_candidate_params: budget_window_auto 4, budget_concern_auto 4, budget_gate 6,
                          # budget_run 10); formulas, scales, weights and agent authority unchanged.
                          # 0.34.0 (researcher's instruction of 2026-12-15, DEVELOPMENT, opt-in): R-A2 isolates a T1 / T4
                          # (mandatory) issue WITH its items instead of stopping the run - a program dependency check
                          # decides whether the remaining steps run on valid data (diagnostic export; the isolated items
                          # stay unresolved mandatory limits, release never complete) or the run stops with a blocking
                          # record; new config key `count_cap` (max_ur 10 / max_dr 20), counted by program before the
                          # Step-5 / Step-10 lists for A and B1 alike. Formulas, scales, weights, check items and
                          # thresholds unchanged.
                          # 0.34.1: the `r3-audit` schema of `rating_records` now accepts the independent-mean fields
                          # (approved_score, score_source, aggregation, rating_status approved / insufficient_responses)
                          # exactly as the sealed-results schema already did; no calculation or release change.
                          # 0.35.0 (researcher's instruction of 2026-12-15, DEVELOPMENT, opt-in): the shared 10 UR / 20 DR
                          # `count_cap` is a HARD limit at the FIRST generation (packet tag +CAP1, A and B1 alike; a
                          # revision merges, edits or replaces), the same count control is a shared G1 / G2 finding
                          # (R3_COUNT_CAP_EXCEEDED, non-waivable, so B1 no longer meets an uncaught export refusal), and
                          # condition A (R-A2 + `r3_a_last_valid_version`) uses, at a stop of its self-revision, the
                          # LATEST stored version that meets the cap and the existing execution conditions. No formula,
                          # scale, weight, check item beyond the cap, threshold or revision count changed.
                          # 0.36.0 (researcher's instruction of 2026-12-15, RESEARCH-OUTPUT RULE, A and B1 alike): the
                          # system is an early design-decision support system and the quality house a research output, so
                          # a mandatory safety review is RECORDED, never waited for: A and B1 no longer wait at it, and a
                          # pending review, a `block` outcome or an isolated mandatory (T1 / T4) item no longer makes the
                          # release `blocked` (release(): a finished run with a valid calculation is `complete`). Safety
                          # identification, the named-review mechanism, self-revision, isolation and the unresolved-item
                          # record stay; every unresolved safety item is marked in the PDF, the workbook and X05 and no
                          # output says a review passed or the product is safety-verified. New append-only CORRECTION
                          # records (`safety-review-invalidate`) mark an earlier review record invalid without rewriting
                          # it. Formulas, scales, weights, check items, thresholds, caps and revision counts unchanged.
                          # 0.38.0 (researcher's instruction of 2026-12-15, DEVELOPMENT, B1 only, opt-in
                          # `r3_b1_general_routing: "B1-GEN1"`): general semantic-QC findings (compound need, duplicate
                          # meaning, solution as need, vague requirement, classification doubt, OTHER in v3) and candidates
                          # left out by the shared UR cap are returned to the domain agent within the existing C-8 budget;
                          # when that budget stops the revision they are carried forward as unresolved limitations
                          # (resolution `carried_forward`, never accepted by a person) instead of opening a person's
                          # request. Evidence-fidelity, core, safety, non-waivable issues, agent flags and conflicts keep
                          # their severity. Budgets, rounds, check items, thresholds, formulas, caps, roles, gates unchanged.
                          # 0.39.0 (researcher's final B1 governance revision of 2026-12-15, DEVELOPMENT, opt-in
                          # `r3_b1_general_routing: "B1-GEN2"` = GEN1 + two items): an agent's needs_review /
                          # EVIDENCE_NEEDS_HUMAN_REVIEW flag is judged by the independent semantic QC on the content
                          # (carried forward when the QC completed its review of the current output and no major issue is
                          # open on the same UR / DR / evidence); a reported conflict goes through the existing agent
                          # path first and is carried forward with its evidence when that path stops, unless a major issue
                          # is open on the same item. The human decision package (presentation only) gains a per-group
                          # brief: items, evidence, reasons, what the agents already did and a non-binding suggested
                          # path, never pre-selected. No budget, round, check item, threshold, formula, role or gate added.
                          # 0.39.1 (researcher's supplement of 2026-12-16, DEVELOPMENT, B1-GEN2 configs only): the packets of
                          # a B1-GEN2 config carry the rule tag +GEN2 (prompts/rules_r3_gen2.md) for the context analyst,
                          # the need structurer and the quality checker: the terms of an "evidence contradiction" (a
                          # difference of users, of situations, an apparent contradiction the evidence resolves, a
                          # difference of readings and missing support are NOT one; a real one is a pair of statements about
                          # a comparable object, matter, time and conditions that cannot both hold). Prompt text only: no
                          # field, check item, threshold, budget, formula or routing code changed; every other config keeps
                          # its packets byte for byte.
                          # 0.40.0 (researcher's root-cause instruction of 2026-12-16, DEVELOPMENT, opt-in
                          # `r3_b1_general_routing: "B1-GEN3"` = GEN2 + five items; replay of the recorded 0.39.1 G1 gate):
                          # a relation between two issues is decided on their own structured items and evidence (a core /
                          # scope question holds back only what its item cites; count-cap blockers still hold back all);
                          # an evidence-support finding goes to the domain agent first and stays a person's blocking issue
                          # when the existing budget stops the revision; a flag / conflict related to an issue being
                          # revised waits for that revision; the QC judgement stands across an impact review whose base is
                          # a complete full review; the consecutive-round window (limit 2) restarts after a round that
                          # closed an actionable issue. No budget, cap, check item, threshold, formula, role, gate, agent
                          # or prompt changed; a config without the value behaves as 0.39.1.
                          # 0.41.0 (researcher's confirmed rules of 2026-12-16, DEVELOPMENT, opt-in; replay of the 25 open items
                          # of the recorded 0.40.0 B1 G1 gate): (1) common method rule `r3_need_rule: "COV1"`, A and B1
                          # alike: the core-need judgement is withdrawn (no core status, no registered criteria applied or
                          # sent, no `core_need` in the agent contract, no R3_CORE_* finding, no stage-1 essential-loss
                          # check of the cap) and a requirement coverage check on the existing records takes its place;
                          # over the UR cap the agent selects at most max_ur by evidence clarity, research relevance,
                          # coverage and independence and keeps every other valid need as a candidate record; a candidate
                          # left out is an info record and never asks a person; the hard cap and every safety control are
                          # unchanged. Packet tag +COV1 (prompts/rules_r3_cov1.md). (2) B1 governance
                          # `r3_b1_general_routing: "B1-GEN4"` = GEN3 + a stalled (T02) concern is isolated, sticky and keeps
                          # its blocking state while unrelated issues continue within the existing budget (budgets, hard
                          # ceilings, T03 and S1 / S2 still stop everything), and the stage-1 revision scope of the domain
                          # agent is the whole output, so a general adjustment is not a scope-expansion request. Packet tag
                          # +GEN4 (prompts/rules_r3_gen4.md). No agent, formula, scale, weight, budget, check item, threshold,
                          # gate or role added or changed; a config without the values behaves as 0.40.0.
                          # 0.42.0 (researcher's confirmed rules of 2026-12-16, DEVELOPMENT, opt-in; root cause of the
                          # 0.41.0 B1 run stopped at G2 with 49 open issues): (1) common method rule `r3_qfd_rule: "QFD1"`,
                          # A and B1 alike: an uncertain roof correlation, a zero rating, an ordinary negative effect and an
                          # unverified general technical assumption are records, not questions for a person (a DR under a
                          # mandatory review tag keeps every review); over the DR cap the agent selects at most max_dr and
                          # records every other valid DR (NOT_CARRIED_DR). Packet tag +QFD1 (prompts/rules_r3_qfd1.md).
                          # (2) B1 only: `r3_b1_general_routing: "B1-GEN5"` = GEN4 + the QFD translator's revision authority
                          # in stage 2 (revision scope ALL; approved URs, scope, formulas and a person's decision stay out
                          # of it), packet tag +GEN5; `r3_stage_budget: "BUD1"` = independent revision allowance per gate
                          # (G1 6, G2 6, G3 2, G4 0; run 14; no transfer, no extension) and the last version of a stage
                          # always gets its semantic quality check once, outside the revision budget (the 0.41.0 gate skipped
                          # the check of a version it was about to return and then stopped on budget without it). No agent,
                          # formula, scale, weight, check item, threshold, gate or role added; a config without the values
                          # behaves as 0.41.0.
SPEC_PACKAGE_VERSION = "v0.10"
FORMULA_VERSION = "0.7"  # prioritization_output.schema.json const
METHOD_VERSION = "SMPF-MAS spec v0.10 / formula 0.7"
SCHEMA_VERSION = "spec-v0.10+eng-0.2"

# B2 stays for runs of earlier rule sets (LEGACY); R3 and declared formal runs use A and B1 only (rules_r3.CONDITIONS)
CONDITIONS = {
    "A": "single_llm_baseline",
    "B1": "full_mas",
    "B2": "full_mas_no_supplementary_retrieval",
}
