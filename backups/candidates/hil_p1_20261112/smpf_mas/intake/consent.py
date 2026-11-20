"""Consent register and precedence.

Register statuses: approved_for_processing | unverified | restricted | withdrawn.
The bundle schemas allow only approved_for_processing | unverified | restricted,
so `withdrawn` is written as `restricted` (reason code CONSENT_WITHDRAWN keeps
the distinction in the exclusion report).

An entry applies to an evidence item when its source_id is empty or equal to the
item's source and its participant_id is empty or equal to the item's
participant. The item takes the MOST restrictive applicable status; no
applicable entry -> unverified. Only approved_for_processing is usable.
"""
from __future__ import annotations

from .common import IntakeError, canonical_sha256, load_json_or_csv, schema_errors

SEVERITY = {"approved_for_processing": 0, "unverified": 1, "restricted": 2, "withdrawn": 3}
BUNDLE_VALUE = {"approved_for_processing": "approved_for_processing", "unverified": "unverified",
                "restricted": "restricted", "withdrawn": "restricted"}
REASON = {"unverified": "CONSENT_UNVERIFIED", "restricted": "CONSENT_RESTRICTED", "withdrawn": "CONSENT_WITHDRAWN"}
CSV_COLUMNS = ("participant_id", "source_id", "status", "recorded_by_role", "recorded_at")


class ConsentRegister:
    def __init__(self, entries: list, sha256: str, ignored_columns: list | None = None):
        self.entries, self.sha256 = entries, sha256
        self.ignored_columns = ignored_columns or []

    @classmethod
    def load(cls, path) -> "ConsentRegister":
        kind, data = load_json_or_csv(path)
        ignored = []
        if kind == "csv":
            ignored = sorted({k for r in data for k in r if k not in CSV_COLUMNS})
            entries = []
            for r in data:
                e = {"participant_id": r.get("participant_id") or None, "source_id": r.get("source_id") or None,
                     "status": r.get("status", "")}
                for k in ("recorded_by_role", "recorded_at"):
                    if r.get(k):
                        e[k] = r[k]
                entries.append(e)
            data = {"register_type": "smpf_consent_register", "entries": entries}
        errs = schema_errors("intake_consent_register", data)
        if errs:
            raise IntakeError("CONSENT_REGISTER_INVALID", "; ".join(errs))
        for n, e in enumerate(data["entries"], 1):
            if not e.get("participant_id") and not e.get("source_id"):
                raise IntakeError("CONSENT_REGISTER_INVALID", f"entry {n}: needs participant_id and/or source_id")
        entries = [{"participant_id": e.get("participant_id"), "source_id": e.get("source_id"), "status": e["status"]}
                   for e in data["entries"]]
        return cls(entries, canonical_sha256(entries), ignored)

    @staticmethod
    def _most_restrictive(statuses):
        return max(statuses, key=SEVERITY.__getitem__) if statuses else None

    def status_for(self, source_id: str, participant_id: str | None) -> str:
        app = [e["status"] for e in self.entries
               if (e["source_id"] is None or e["source_id"] == source_id)
               and (e["participant_id"] is None or (participant_id is not None and e["participant_id"] == participant_id))]
        return self._most_restrictive(app) or "unverified"

    def source_status(self, source_id: str) -> str:
        """Status of the attachment as a whole (source-level entries only)."""
        app = [e["status"] for e in self.entries if e["source_id"] == source_id and e["participant_id"] is None]
        return self._most_restrictive(app) or "unverified"

    def unknown_source_ids(self, known: set) -> list:
        return sorted({e["source_id"] for e in self.entries if e["source_id"] and e["source_id"] not in known})


def reason_for(status: str) -> str | None:
    return None if status == "approved_for_processing" else REASON[status]
