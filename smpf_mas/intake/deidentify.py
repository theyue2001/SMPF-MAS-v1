"""Local de-identification support (not a guarantee of anonymity).

* Identity map: real names / aliases / student IDs -> anonymous participant IDs.
  It must live OUTSIDE the project tree (Claude Code can read the project);
  loading refuses any path inside it. Its content never reaches the bundle,
  manifest, logs or reports; errors name entry numbers only.
* Redaction: known identity terms -> [NAME:P03] / [STUDENT_ID:P03]; patterns
  (URL, e-mail, TW national / resident ID, configurable student-ID pattern,
  phone numbers) -> [URL] [EMAIL] [NATIONAL_ID] [STUDENT_ID] [PHONE].
* Redaction log: counts by type and locators only, never original values.
* After redaction the caller runs evidence.pii_flags; any residual flag puts
  the item in needs_review (excluded). Nothing is auto-cleared.
* This tool never sets integrity_authorization flags.
"""
from __future__ import annotations

import re
from collections import Counter

from ..evidence import PII_PATTERNS
from .common import ID_PATTERN, IntakeError, load_json_or_csv, require_outside_project, schema_errors

URL_RE = re.compile(r"(?i)(?:https?://|www\.)[^\s<>\"'，。、；）)」』】]+")
NATIONAL_ID_RE = re.compile(r"(?<![A-Za-z0-9])[A-Za-z][1289A-Da-d]\d{8}(?![0-9])")
_ASCII_TERM = re.compile(r"^[\x20-\x7e]+$")


class IdentityMap:
    def __init__(self, terms: dict, participant_ids: list):
        self._terms = terms                       # folded term -> (kind, participant_id)
        self.participant_ids = sorted(set(participant_ids))
        ordered = sorted(terms, key=lambda t: (-len(t), t))
        parts = []
        for t in ordered:
            esc = re.escape(t)
            parts.append(f"(?<![A-Za-z0-9]){esc}(?![A-Za-z0-9])" if _ASCII_TERM.match(t) else esc)
        self._rx = re.compile("|".join(parts), re.IGNORECASE) if parts else None

    @property
    def size(self) -> int:
        return len(self._terms)

    @classmethod
    def load(cls, path, min_term_length: int = 2) -> "IdentityMap":
        require_outside_project(path, "identity map")
        kind, data = load_json_or_csv(path)
        if kind == "csv":
            entries: dict = {}
            for n, r in enumerate(data, 1):
                pid, k, v = r.get("participant_id", ""), r.get("kind", ""), r.get("value", "")
                if not pid or k not in ("name", "alias", "student_id") or not v:
                    raise IntakeError("IDENTITY_MAP_INVALID", f"CSV row {n}: needs participant_id, kind "
                                                              "(name|alias|student_id) and value")
                e = entries.setdefault(pid, {"participant_id": pid, "names": [], "aliases": [], "student_ids": []})
                e[{"name": "names", "alias": "aliases", "student_id": "student_ids"}[k]].append(v)
            data = {"map_type": "smpf_identity_map", "entries": list(entries.values())}
        errs = schema_errors("intake_identity_map", data, echo_values=False)
        if errs:
            raise IntakeError("IDENTITY_MAP_INVALID", "schema errors at " + ", ".join(errs))
        terms, owner, pids = {}, {}, []
        for n, e in enumerate(data["entries"], 1):
            pid = e["participant_id"]
            if not re.match(ID_PATTERN, pid):
                raise IntakeError("IDENTITY_MAP_INVALID", f"entry {n}: participant_id is not an anonymous ID")
            pids.append(pid)
            for key, k in (("names", "NAME"), ("aliases", "NAME"), ("student_ids", "STUDENT_ID")):
                for v in e.get(key, []):
                    t = v.strip()
                    if len(t) < min_term_length:
                        raise IntakeError("IDENTITY_MAP_INVALID",
                                          f"entry {n}: a term is shorter than {min_term_length} characters")
                    f = t.casefold()
                    if f in terms and terms[f][1] != pid:
                        raise IntakeError("IDENTITY_MAP_INVALID",
                                          f"entries {owner[f]} and {n}: the same term maps to two participants")
                    terms[f], owner[f] = (k, pid), n
        return cls({t: v for t, v in terms.items()}, pids)

    def lookup(self, label: str) -> str | None:
        hit = self._terms.get((label or "").strip().casefold())
        return hit[1] if hit else None

    def replace(self, text: str, counts: Counter) -> str:
        if not self._rx:
            return text

        def sub(m):
            kind, pid = self._terms[m.group(0).casefold()]
            counts[kind] += 1
            return f"[{kind}:{pid}]"
        return self._rx.sub(sub, text)


class Redactor:
    def __init__(self, identity: IdentityMap | None = None, student_id_pattern: str | None = None):
        self.identity = identity
        try:
            self.student_rx = re.compile(student_id_pattern) if student_id_pattern else None
        except re.error as exc:
            raise IntakeError("DEID_CONFIG_INVALID", "student_id_pattern is not a valid regular expression") from exc

    def redact(self, text: str) -> tuple[str, Counter]:
        counts: Counter = Counter()

        def pat(rx, label, s):
            def sub(_m):
                counts[label] += 1
                return f"[{label}]"
            return rx.sub(sub, s)
        out = pat(URL_RE, "URL", text)
        out = pat(PII_PATTERNS["email"], "EMAIL", out)
        if self.identity:
            out = self.identity.replace(out, counts)
        out = pat(NATIONAL_ID_RE, "NATIONAL_ID", out)
        if self.student_rx:
            out = pat(self.student_rx, "STUDENT_ID", out)
        out = pat(PII_PATTERNS["phone_tw_mobile"], "PHONE", out)
        out = pat(PII_PATTERNS["phone_generic"], "PHONE", out)
        return out, counts
