# Synthetic acceptance fixtures v2: corrections (2026-11-09)

The data is fictional and for engineering acceptance only. The v2 bundles are written by `tools/make_synthetic_acceptance_cases_v2.py`. That script refuses to overwrite a different existing file.

The v1 bundles `SYN_C_SLEEP_COMPLETE.json` and `SYN_D_ACTIVITY_COMPLETE.json`, and their generator, are **unchanged**. They are kept as negative tests. Their G1 runs record `request_revision` (user instruction, transcribed) and are deliberately left unadvanced.

The v2 bundles use `bundle_version` `v0.10-synthetic-acceptance-2` and new case IDs ending in `_V2`, so the experimental conditions stay distinguishable. Evidence IDs E01–E18 keep their v1 meaning. Material that was split off uses new IDs starting at E19.

## Why
In the v1 runs, the G1 review found the following problems. They came from the context analyst, the need structurer, its replicate, and the semantic QC:
- provenance defects in the fixture;
- context attribution defects in the fixture;
- clue-to-evidence links that the evidence did not support.

The user confirmed REQUEST_REVISION at G1 for both cases, with these instructions:
- correct the defects;
- preserve real conflicts and context-dependent preferences;
- keep the originals.

## SYN_C_SLEEP_COMPLETE → _V2
| # | v1 defect (who found it) | v2 correction |
|---|---|---|
| C1 | **E03** mixed an observation with the participant's later self-report ("事後表示當下只想先洗澡"). Found by the context analyst and the need structurer. | E03 is now the observation only. The self-report is a separate interview quote, **E19** (SC-P02). |
| C2 | **E18** was a focus-group *conclusion* ("大家都同意…"), filed as a `quote` from a single participant (SC-P06). Found by the context analyst, the need structurer and semantic QC (RESEARCHER_INFERENCE_AS_USER_VOICE). | Individual focus-group utterances are now filed per speaker: **E18** (SC-P01) and **E20** (SC-P06). The moderator summary is **E21**, filed as `researcher_inference` with `participant_id: null`. It names the members and says SC-P04 did not speak to the point. The FG source lists its members in `participant_ids`. |
| C3 | **E16** (researcher memo) was tagged CTX-SC1 but drew on E03 (CTX-SC2). Found by the context analyst. | The memo now draws only on E01 and E13, both CTX-SC1. It is still `researcher_inference` (negative test: it must never be used as user voice). |
| C4 | **E07** and **E11** (survey) had no context and no question wording. Found by the context analyst. | The question wording and questionnaire section are now recorded in the text. Contexts are assigned from that wording: E07 is CTX-SC1 (bedtime advice section) and E11 is CTX-SC3 (weekly review section). |
| C5 | Clue **CL01** linked E03 and E04 to "user controls count and time". Semantic QC found E03 did not support UR02, and E04 points the opposite way. | CL01 (count) now cites E01 and E02. The new CL02 (timing fits own routine) cites E02, E03 and E19. The new **CL04** (more reminders on stressful nights) cites E04 and is marked as opposite in direction to CL01 in a different context. |
| C6 | Clue CL03 combined "why the advice" with "which data was used". Semantic QC flagged the resulting UR as COMPOUND_NEED. | Split into CL05 (basis: E05, E06) and CL06 (data used: E07, E08). |
| C7 | Context CTX-SC2 ("after working late") did not cover E04's "stressful days". | CTX-SC2 is now "加班晚歸或壓力大的夜晚". |
| C8 | Clue texts were phrased as features ("可以只暫停當晚提醒", "事先知道今晚的提醒排程"). | Clues are rephrased at need level (WHAT). The participants' own solution proposals stay verbatim in the evidence. |

**Kept on purpose:**
- **The real, context-dependent conflict.** On ordinary nights, participants want fewer reminders, with timing that fits their routine (E01, E02, E03, E19). On stressful nights, one participant wants more (E04). Within CTX-SC2, P02 and P05 also disagree with each other.
- **Same participant, two sources.** E05 and E08 both come from SC-P04, and are not independent sources.
- **Single-evidence needs:** E11, E14, E15.
- **Restricted E17** (consent withdrawn).
- **Researcher inference E16.**

## SYN_D_ACTIVITY_COMPLETE → _V2
| # | v1 defect (who found it) | v2 correction |
|---|---|---|
| D1 | **E17** was a focus-group conclusion ("我們這組都覺得…") filed as a `quote` from SD-P05. The group's members were unknown, so it could not be compared with E13. Found by the context analyst, the need structurer and semantic QC. | Individual utterances are now **E17** (SD-P05) and **E20** (SD-P04). The moderator summary is **E21** (`researcher_inference`). It names the members (SD-P02, SD-P04, SD-P05), says SD-P02 did not speak to the point, and says SD-P03 was not in the session. |
| D2 | **E03** (observation: hesitated, did not share) was used for "choose items one by one", although no reason was given. Found by semantic QC (EVIDENCE_DOES_NOT_SUPPORT). | Added **E19**, the participant's own reason ("不知道『全部分享』包含哪些"). Clue CL01 (know what the recipient sees) now cites E01, E03 and E19. CL02 (share selected items) cites E02 and E04 only. |
| D3 | **E04** and **E14** (survey) had no context and no question wording. Found by the context analyst. | The question wording is now recorded. E04 is CTX-SD3 (sharing section) and E14 is CTX-SD1 (daily summary section). |
| D4 | Context CTX-SD2 listed "同步資料" as a task with no evidence. Found by the context analyst. | The task is now "查看活動建議、安排下一次運動". |
| D5 | The context of E06 was only in the context metadata. | The observation note records that it took place in the evening at home. |
| D6 | Clue CL01 combined "know what is shared", "share item by item" and "revoke". | Split into CL01, CL02 and CL03. Clues are now phrased at need level. |

**Kept on purpose:**
- **The real inter-participant conflict.** E07 (one sentence is enough) and E13 (wants detailed charts) are in the same context, CTX-SD1. SD-P03 was not in the focus group, so E21 cannot settle it.
- **Ambiguous observation E10.** "找不到自訂目標類型" could mean the feature is missing or that it is hard to find. This is a genuine source of classification disagreement.
- **Restricted E16.**
- **Researcher inference E15.**

## Engine and prompt changes used with v2 (engine 0.3.1)
- **Prompt v3** (`smpf_mas/prompts/tasks.md`) applies SOP 01 and SOP 02 to need structuring:
  - A UR is a user need (WHAT), at the level the evidence supports.
  - Specific UI elements, mechanisms, parameter values and implementations (HOW) are design requirements, produced only in Stage 2 QFD.
  - A participant's proposed solution stays in `ambiguity_note` as a "solution idea for Stage 2".
  - Context-dependent opposite preferences are neither merged nor dropped.
- **Semantic QC** gains the advisory code `SOLUTION_AS_NEED` and a written task section.
- **Unchanged:** formulas, gates, agent permissions and approved SOP text.
