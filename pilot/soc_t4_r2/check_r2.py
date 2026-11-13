#!/usr/bin/env python
"""I-2 (candidate): annotations on top of check_v031. Library only: no LLM, no engine, no network, no file writes.

``check_v031.py`` and ``ladder_v031.py`` are not edited and not imported under another behaviour. ``check_output_r2`` returns the
ORIGINAL findings unchanged (same objects, same levels) plus extra findings of level "warn" or "info". It never adds or removes a
"fail" and never changes a rating level, so every hard check keeps its meaning.

Added findings:
  R-C-REPEAT  (warn)  a comprehensibility tag repeats a letter in main= (the ladder counts distinct letters, so f,f is one type)
  R-C-L6-HINT (info)  next to an R-LADDER finding on a comprehensibility cell rated 6 whose main= has fewer than two distinct letters,
                      says how many distinct item types were declared
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PILOT = os.path.dirname(HERE)
_p = os.path.join(PILOT, "soc_proto_v0.3.1_candidate")
if _p not in sys.path:
    sys.path.insert(0, _p)

import check_v031 as chk  # noqa: E402

C_LETTERS = ("a", "b", "c", "f")


def declared_main_letters(kv):
    """Letters of main= in the order written, repeats kept; commas and other characters ignored."""
    return [c for c in (kv.get("main") or "") if c in C_LETTERS]


def annotations(output):
    """Extra findings only (no original findings)."""
    extra = []
    for a in output.get("assessments", []):
        rid = a.get("requirement_id")
        t = chk.parse_tags(a.get("system_level_rationale")).get("C")
        if not t or t["abstain"]:
            continue
        letters = declared_main_letters(t["kv"])
        distinct = sorted(set(letters))
        v = (a.get("ratings") or {}).get("comprehensibility")
        if len(letters) != len(distinct):
            extra.append(chk._f("warn", "R-C-REPEAT", rid, "comprehensibility",
                                "main=%s repeats a letter; the ladder counts distinct item types (%d: %s)" % (t["kv"].get("main"), len(distinct), ",".join(distinct))))
        if v == 6 and len(distinct) < 2:
            extra.append(chk._f("info", "R-C-L6-HINT", rid, "comprehensibility",
                                "rating 6 needs at least two distinct item types in main=; %d declared (%s)" % (len(distinct), ",".join(distinct) or "none")))
    return extra


def check_output_r2(output, case, adjs=None, coding=None, cfg=None):
    base = chk.check_output(output, case, adjs=adjs, coding=coding, cfg=cfg)
    return base + annotations(output)


def original_findings(findings):
    """The findings of check_v031 only (drops the annotations of this module)."""
    return [f for f in findings if f["rule"] not in ("R-C-REPEAT", "R-C-L6-HINT")]
