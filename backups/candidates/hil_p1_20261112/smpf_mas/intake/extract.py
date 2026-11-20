"""Deterministic evidence segmentation by DECLARED type (no LLM, no inference).

  transcript_turns            speaker-labelled turns (e.g. `P01：…`) -> quote
  observation_paragraphs      one paragraph -> observation
  survey_table                one answer cell (+ question wording) -> survey_response
  researcher_memo_paragraphs  one paragraph -> researcher_inference
  register_only               registered, not extracted

Speakers / respondents resolve only through what the researcher declared:
speaker_map / respondent_map in the attachment manifest, the identity map
(real-name labels), or a label equal to a declared participant ID. Anything
else is `needs_review` and not extracted. Interviewer turns (mapped to null)
are not user evidence. Nothing is created: no quotes, participants, contexts or
importance values; survey numbers stay survey answers.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from .formats import TABLE_FORMATS, TEXTUAL_FORMATS, range_locator, read_tables, read_units, table_locator, \
    units_text

RULE_TYPE = {"transcript_turns": "quote", "observation_paragraphs": "observation",
             "survey_table": "survey_response", "researcher_memo_paragraphs": "researcher_inference"}
RULE_FORMATS = {"transcript_turns": TEXTUAL_FORMATS, "observation_paragraphs": TEXTUAL_FORMATS,
                "researcher_memo_paragraphs": TEXTUAL_FORMATS, "survey_table": TABLE_FORMATS}
TURN_RE = re.compile(r"^\s*(?:[\[(（【]?\d{1,2}:\d{2}(?::\d{2})?[\])）】]?\s*)?\*{0,2}"
                     r"(?P<label>[^\s：:*\[\]（）()【】]{1,24})\*{0,2}\s*[：:]\s*(?P<rest>.*)$")
MD_HEADING = re.compile(r"^\s{0,3}#{1,6}\s")


@dataclass
class Candidate:
    source_id: str
    evidence_type: str
    participant_id: str | None
    context_id: str | None
    source_locator: str
    raw: str        # exact unit text at the locator (for the segment HMAC)
    text: str       # text before redaction


@dataclass
class Review:
    source_id: str
    source_locator: str | None
    reason_codes: list


@dataclass
class Segmented:
    candidates: list = field(default_factory=list)
    reviews: list = field(default_factory=list)
    stats: dict = field(default_factory=dict)


def _clean(text: str) -> str:
    return "\n".join(ln.strip() for ln in text.split("\n") if ln.strip())


def _single_participant(src) -> str | None:
    return src.participant_ids[0] if len(src.participant_ids) == 1 else None


def _resolve(label: str, mapping: dict, src, identity):
    """-> ("participant", pid) | ("non_participant", None) | ("unknown", None)"""
    if label in mapping:
        return ("participant", mapping[label]) if mapping[label] else ("non_participant", None)
    pid = identity.lookup(label) if identity else None
    if pid:
        return "participant", pid
    if label in src.participant_ids:
        return "participant", label
    return "unknown", None


def _structural(u, fmt) -> bool:
    return fmt == "md" and bool(MD_HEADING.match(u.text))


def _turns(src, units, fmt, identity, out: Segmented):
    starts = []
    for i, u in enumerate(units):
        if _structural(u, fmt):
            starts.append((i, None))
            continue
        m = TURN_RE.match(u.text)
        if m and not m.group("label").isdigit():
            starts.append((i, m))
    stats = out.stats
    stats.update(turns=0, non_participant_turns=0, empty_turns=0, preamble_units=starts[0][0] if starts else len(units))
    for k, (i, m) in enumerate(starts):
        if m is None:
            continue
        end = (starts[k + 1][0] if k + 1 < len(starts) else len(units)) - 1
        while end > i and not units[end].text.strip():
            end -= 1
        loc = range_locator(src.source_id, units[i], units[end])
        kind, pid = _resolve(m.group("label"), src.speaker_map, src, identity)
        if kind == "unknown":
            out.reviews.append(Review(src.source_id, loc, ["SPEAKER_LABEL_NOT_DECLARED"]))
            continue
        if kind == "non_participant":
            stats["non_participant_turns"] += 1
            continue
        body = units[i].text[m.start("rest"):]
        text = _clean("\n".join([body] + [u.text for u in units[i + 1:end + 1]]))
        if not text:
            stats["empty_turns"] += 1
            continue
        stats["turns"] += 1
        out.candidates.append(Candidate(src.source_id, "quote", pid, src.context_id, loc,
                                        units_text(units, i, end), text))
    if not starts or all(m is None for _, m in starts):
        out.reviews.append(Review(src.source_id, None, ["NO_SPEAKER_TURNS_FOUND"]))


def _paragraph_ranges(units, fmt):
    if fmt == "docx":
        return [(i, i) for i, u in enumerate(units) if u.text.strip()]
    if fmt == "pdf":
        groups = {}
        for i, u in enumerate(units):
            groups.setdefault(u.pos[:2], []).append(i)
        return [(g[0], g[-1]) for g in groups.values() if any(units[j].text.strip() for j in g)]
    ranges, start = [], None
    for i, u in enumerate(units):
        blank = not u.text.strip() or _structural(u, fmt)
        if blank:
            if start is not None:
                ranges.append((start, i - 1))
                start = None
        elif start is None:
            start = i
    if start is not None:
        ranges.append((start, len(units) - 1))
    return ranges


def _paragraphs(src, units, fmt, out: Segmented, etype: str):
    pid = _single_participant(src)
    for i, j in _paragraph_ranges(units, fmt):
        raw = units_text(units, i, j)
        text = _clean(raw)
        if text:
            out.candidates.append(Candidate(src.source_id, etype, pid, src.context_id,
                                            range_locator(src.source_id, units[i], units[j]), raw, text))
    out.stats["paragraphs"] = len(out.candidates)


def _survey(src, out: Segmented, identity):
    opts = src.survey
    sheets = read_tables(src.path, src.format)
    want = opts.get("sheet")
    if want is None:
        sheet = sheets[0]
    elif isinstance(want, int):
        sheet = next((s for s in sheets if s[0] == want), None)
    else:
        sheet = next((s for s in sheets if s[1] == want), None)
    if sheet is None:
        out.reviews.append(Review(src.source_id, None, ["SURVEY_SHEET_NOT_FOUND"]))
        return
    sidx, _, rows = sheet
    hr = int(opts.get("header_row", 1))
    if hr > len(rows):
        out.reviews.append(Review(src.source_id, None, ["SURVEY_HEADER_ROW_MISSING"]))
        return
    headers = [h.strip() for h in rows[hr - 1]]

    def col(name):
        hits = [i for i, h in enumerate(headers) if h == name.strip()]
        return hits[0] if len(hits) == 1 else (None if not hits else -1)
    rcol = None
    if opts.get("respondent_column"):
        rcol = col(opts["respondent_column"])
        if rcol is None or rcol < 0:
            out.reviews.append(Review(src.source_id, None, ["SURVEY_COLUMN_MISSING" if rcol is None
                                                            else "SURVEY_DUPLICATE_HEADER"]))
            return
    excluded = {h.strip() for h in opts.get("exclude_columns", [])}
    if opts.get("question_columns"):
        qcols = [col(q) for q in opts["question_columns"]]
        if any(c is None or c < 0 for c in qcols):
            out.reviews.append(Review(src.source_id, None, ["SURVEY_COLUMN_MISSING"]))
            return
    else:
        qcols = [i for i, h in enumerate(headers) if h and i != rcol and h not in excluded]
        if len({headers[i] for i in qcols}) != len(qcols):
            out.reviews.append(Review(src.source_id, None, ["SURVEY_DUPLICATE_HEADER"]))
            return
    rmap = opts.get("respondent_map", {})
    out.stats.update(rows=0, non_participant_rows=0)
    for r in range(hr, len(rows)):
        cells = rows[r]
        if not any(c.strip() for c in cells):
            continue
        sheet_row = r + 1
        if rcol is not None:
            val = cells[rcol].strip() if rcol < len(cells) else ""
            kind, pid = _resolve(val, rmap, src, identity) if val else ("unknown", None)
            if kind == "unknown":
                out.reviews.append(Review(src.source_id, f"{src.source_id}/sheet:{sidx}/row:{sheet_row}",
                                          ["RESPONDENT_NOT_MAPPED"]))
                continue
            if kind == "non_participant":
                out.stats["non_participant_rows"] += 1
                continue
        else:
            pid = _single_participant(src)
        out.stats["rows"] += 1
        for c in qcols:
            ans = cells[c] if c < len(cells) else ""
            if not ans.strip():
                continue
            raw = rows[hr - 1][c] + "\x1f" + ans
            text = f"問題：{headers[c]}\n回答：{_clean(ans)}"
            out.candidates.append(Candidate(src.source_id, "survey_response", pid, src.context_id,
                                            table_locator(src.source_id, sidx, sheet_row, c + 1), raw, text))


def segment_source(src, identity=None) -> Segmented:
    """Caller guarantees: file exists, is readable, rule declared and compatible."""
    out = Segmented()
    rule = src.evidence_rule
    if rule == "survey_table":
        _survey(src, out, identity)
        return out
    units = read_units(src.path, src.format)
    if rule == "transcript_turns":
        _turns(src, units, src.format, identity, out)
    else:
        _paragraphs(src, units, src.format, out, RULE_TYPE[rule])
    return out
