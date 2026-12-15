# Case id renamed after the first A run failed (2026-12-15)

The first A run (package ISO-DEV3-AC-RA2-20261215, run RUN-20261215T011504-a4cf3b) ended with status `failed` at
`stage1_selfcheck`: the engine's external-transfer guard blocked the self-check packet ("possible identifiers:
long_digit_sequence"). Cause: the case id `DEV3_AC_INTERVIEW8_ZIP20261120` carried an 8-digit run, and every agent output
repeats `case_id`, so the stage output inside the self-check packet matched the identifier pattern. No evidence text was
involved. The failed run and its package are kept unchanged as evidence and are not continued.

Correction: the case id was renamed to `DEV3_AC_INTERVIEW8_ZIPR2` (no digit run). The evidence content is unchanged (69
items, same normalized-text hashes); the input hash changed because it covers the case id. Case file SHA-256 is now
8f542eeea631e8a921b539ade16aad0e75b54b294530aa6eb437b4d31b7dcf0c, input hash
5587272c89c59e1bce79fec542190e00bad26a8d6e5c507bfe8cf7445aff0246. The approval entry, the development-case registry and
the test were updated accordingly. A second package (build id ISO-DEV3-AC-RA2-20261215B) and a second run follow; this is a
fix of an input defect, not a rerun to obtain a success.

The approval's answers record (DEV_RELEASE_ANSWERS_20261215.md, the verbatim instruction) is unchanged; its SHA-256 is
pinned by the approval entry.
