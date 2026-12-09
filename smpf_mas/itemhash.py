"""SMPF-ITEMHASH-1: item text hashes and substantive-change classification (engine 0.15.x, R3 B4).

Engine copy of the reference algorithm of exchange format R3-ext-0.2-draft (`item_hash/smpf_itemhash_ref.py`, kept
byte-compatible in behaviour and checked against the same 22 test vectors in tests/test_r3_itemhash.py).
DEC-04 / Phase A 7-A4, applied to the engine by RD-R3-SHEET-20261130 (A1/A4). METHOD VERSION FROZEN 2026-12-09
(RD-R3-ITEMHASH-FREEZE-20261209): normalisation, SHA-256 and the explicit whitespace/punctuation classes are unchanged
from the draft, so every item hash value is identical; only the method identifier lost its `-draft` suffix. V-06 is
untouched: a FORMAL exchange still refuses any `*-draft` method, in the engine or in a file; the old identifier
`SMPF-ITEMHASH-1-draft` stays recognised only as LEGACY_DRAFT_METHOD_ID (old runs and ZIPs keep their hashes).

SMPF-ITEMHASH-1 — reference algorithm for item text hashes and substantive-change classification.

Specification annex of exchange format R3-ext-0.2-draft (the exchange format itself keeps its draft name). Method
version frozen 2026-12-09; the algorithm is identical to the former `-draft` method.
Basis: DEC-04, approved by the researcher on 2026-11-30 (= engine Phase A §7-A4): a change is substantive when the
normalised text hash differs, unless verbatim diff evidence shows that only whitespace or punctuation changed.
The format-only classes are the DEC-04 defaults, frozen with the method version. Pure standard library; no engine dependency.

  normalize(t)   NFC -> CRLF/CR to LF -> trim leading/trailing whitespace (definition below)
  item_hash(t)   SHA-256 hex of UTF-8 bytes of normalize(t)
  classify(a,b)  unchanged     item_hash equal
                 format_only   hashes differ, but the texts are equal after removing the enabled classes
                 substantive   anything else -> ratings, relations and downstream approvals of the item are
                               invalidated and new user consensus ratings are needed (R04, D03)

whitespace   Unicode general category Zs, Zl, Zp, plus U+0009-U+000D and U+0085 (stable across Unicode versions)
punctuation  the explicit allow-list PUNCTUATION below — deliberately NOT all Unicode P* characters: % # & @ * / \\
             - (hyphen-minus) ~ ～ – (en dash) and their full-width forms carry meaning (50%, 3-5, 3～5, and/or)
             and therefore count as substantive. Digits, letters (also full-width) and symbols are always substantive.
"""
from __future__ import annotations

import difflib
import hashlib
import unicodedata

METHOD_ID = "SMPF-ITEMHASH-1"
LEGACY_DRAFT_METHOD_ID = "SMPF-ITEMHASH-1-draft"  # identifier of runs, exchanges and ZIPs made before the freeze
CLASSES = ("whitespace", "punctuation")
DEFAULT_FORMAT_ONLY_CLASSES = ("whitespace", "punctuation")  # DEC-04 as approved; narrow only by researcher decision

_WS_CATEGORIES = ("Zs", "Zl", "Zp")
_WS_EXTRA = frozenset("\t\n\x0b\x0c\r\x85")
PUNCTUATION = frozenset(
    ",.;:?!'\"()[]{}"                      # ASCII sentence punctuation (no - / % # & @ * \\ ~)
    "，。、；：？！"                         # CJK / full-width sentence punctuation
    "「」『』（）《》〈〉【】〔〕［］｛｝"        # brackets and title marks
    "‘’“”＂＇"                              # quotation marks
    "…‥—·・"                               # ellipsis, em dash, middle dots
)


def is_whitespace(c: str) -> bool:
    return unicodedata.category(c) in _WS_CATEGORIES or c in _WS_EXTRA


def is_punctuation(c: str) -> bool:
    return c in PUNCTUATION


def normalize(text: str) -> str:
    if not isinstance(text, str):
        raise TypeError("item text must be a string")
    t = unicodedata.normalize("NFC", text).replace("\r\n", "\n").replace("\r", "\n")
    i, j = 0, len(t)
    while i < j and is_whitespace(t[i]):
        i += 1
    while j > i and is_whitespace(t[j - 1]):
        j -= 1
    t = t[i:j]
    if not t:
        raise ValueError("item text is empty after normalisation")
    return t


def item_hash(text: str) -> str:
    return hashlib.sha256(normalize(text).encode("utf-8")).hexdigest()


def _check_classes(classes) -> tuple:
    classes = tuple(classes)
    bad = [c for c in classes if c not in CLASSES]
    if bad:
        raise ValueError(f"unknown format-only classes {bad}; allowed {list(CLASSES)}")
    return classes


def skeleton(text: str, classes=DEFAULT_FORMAT_ONLY_CLASSES) -> str:
    classes = _check_classes(classes)
    drop_ws, drop_p = "whitespace" in classes, "punctuation" in classes
    return "".join(c for c in normalize(text)
                   if not ((drop_ws and is_whitespace(c)) or (drop_p and is_punctuation(c))))


def classify(old_text: str, new_text: str, classes=DEFAULT_FORMAT_ONLY_CLASSES,
             previous_item_version: str | None = None) -> dict:
    """Change evidence for the exchange record (X01/X03 `change_evidence`). diff_ops are evidence only; the
    classification depends solely on hash and skeleton equality, so two implementations agree on it."""
    classes = _check_classes(classes)
    a, b = normalize(old_text), normalize(new_text)
    ha, hb = item_hash(a), item_hash(b)
    if ha == hb:
        cls = "unchanged"
    elif skeleton(a, classes) == skeleton(b, classes):
        cls = "format_only"
    else:
        cls = "substantive"
    ops = [{"op": tag, "old": a[i1:i2], "new": b[j1:j2]}
           for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes()
           if tag != "equal"]
    return {"method_id": METHOD_ID, "format_only_classes": list(classes),
            "unicode_version": unicodedata.unidata_version, "previous_item_version": previous_item_version,
            "previous_item_hash": ha, "item_hash": hb, "classification": cls, "diff_ops": ops}
