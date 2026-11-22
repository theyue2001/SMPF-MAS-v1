"""Pilot-testing environment (engine 0.10.1): reproducible, isolated pilot runs of one case under

* condition A  - single-LLM baseline (08/04),
* condition B1 - full SMPF–MAS through G1–G4,
* condition B2 - the pre-registered mechanism ablation (supplementary cross-stage memory retrieval off), and
* optional exploratory mechanism variants that switch ONE existing engine mechanism off (researcher decision
  required for a real case; never the registered ablation, never a formal evaluation).

Engineering only. It records, isolates and measures; it never changes a formula, a rubric, a Gate rule, an
unresolved SOC rule or a human decision, never declares a winner, and never fills expert-evaluation scores.

Layout of one pilot (default root: <repo>/pilot_testing/<PILOT_ID>/):

    pilot_manifest.json (+ .sha256)  frozen at `pilot init`: inputs, hashes, versions, variants, environment
    pilot_ledger.jsonl               hash-chained record of every pilot command (who / which session / when)
    inputs/                          byte copy of the confirmed case bundle (+ intake siblings), base config,
                                     source-archive hashes (archives themselves are never copied)
    environment/                     environment.json, code_fingerprint.json, code_snapshot.tar.gz,
                                     protected_paths_at_init.json
    variants/<V>/config.json         the config each variant runs with
    variants/<V>/repNN/runs/...      the engine run directory (memory, execution log, task packets)
    usage/usage_ledger.jsonl         harness-reported subagent usage (transcribed; never estimated)
    collected/                       read-only per-run snapshots, metrics and CSV tables
    reports/                         fairness / ablation / variant checks and the descriptive pilot report
    expert_evaluation/               empty slots for real expert assessment (never written by the system)
"""

PILOT_TOOL_VERSION = "0.1.0"

__all__ = ["PILOT_TOOL_VERSION"]
