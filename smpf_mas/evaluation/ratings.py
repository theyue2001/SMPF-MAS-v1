"""Import of returned expert blind-review records (08/02): validate, unblind with
the researcher-only key, and summarise descriptively (n, median, range per
dimension per condition). No inferential statistics and no claim that one
condition is better (08/01: small sample, formative, descriptive)."""
from __future__ import annotations

import json
import statistics
from pathlib import Path

from ..schema import validate_named
from ..util import now_iso, read_json, sha256_obj
from .blind import CONDS, LABELS


class RatingsImportError(ValueError):
    def __init__(self, problems):
        super().__init__(f"{len(problems)} problem(s) in the returned rating records: {problems[:5]}")
        self.problems = problems


def _record_paths(paths) -> list[Path]:
    out = []
    for p in map(Path, paths):
        out += sorted(p.glob("*.json")) if p.is_dir() else [p]
    return out


def validate_record(rec, key: dict) -> list[str]:
    """Problems with one returned record (empty list = valid)."""
    if not isinstance(rec, dict):
        return ["record is not a JSON object"]
    errs = list(validate_named("eval_blind_rating_record", rec))
    dims = key["template"]["dimensions"]
    if rec.get("case_id") != key["case_id"]:
        errs.append(f"case_id {rec.get('case_id')!r} is not the exported case {key['case_id']!r}")
    if rec.get("expert_id") not in key["experts"]:
        errs.append(f"expert_id {rec.get('expert_id')!r} was not issued a package")
    if rec.get("presentation_order") != list(LABELS):
        errs.append(f"presentation_order must stay {list(LABELS)}")
    if rec.get("scale") != key["template"]["scale"]:
        errs.append("scale text differs from the issued record")
    ratings = rec.get("ratings")
    if not isinstance(ratings, dict) or set(ratings) != set(dims):
        errs.append(f"ratings must hold exactly the dimensions {dims}")
    else:
        for dim in dims:
            cell = ratings[dim]
            if not isinstance(cell, dict) or set(cell) != set(LABELS):
                errs.append(f"ratings.{dim} must hold exactly {list(LABELS)}")
                continue
            for lab in LABELS:
                v = cell[lab]
                if v is not None and (type(v) is not int or not 1 <= v <= 5):
                    errs.append(f"ratings.{dim}.{lab} = {v!r}: must be an integer 1-5 or null")
    if not isinstance(rec.get("completed_before_system_use"), bool):
        errs.append("completed_before_system_use must be true or false")
    return sorted(set(errs))


def import_ratings(key_path, record_paths) -> dict:
    key = read_json(key_path)
    kerr = validate_named("eval_blinding_key", key)
    if kerr:
        raise RatingsImportError([f"blinding key invalid: {e}" for e in kerr])
    paths = _record_paths(record_paths)
    if not paths:
        raise RatingsImportError(["no rating record files given"])
    problems, records = [], {}
    for p in paths:
        try:
            rec = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError, UnicodeDecodeError) as exc:
            problems.append(f"{p.name}: not readable JSON ({exc})")
            continue
        errs = validate_record(rec, key)
        if errs:
            problems += [f"{p.name}: {e}" for e in errs]
            continue
        if rec["expert_id"] in records:
            problems.append(f"{p.name}: second record for expert {rec['expert_id']}")
            continue
        records[rec["expert_id"]] = rec
    if problems:
        raise RatingsImportError(problems)
    dims = key["template"]["dimensions"]
    included, excluded, unblinded = [], [], {}
    for eid in sorted(records):
        rec = records[eid]
        mapping = {lab: key["experts"][eid][lab] for lab in LABELS}
        unblinded[eid] = {"ratings": {d: {mapping[lab]: rec["ratings"][d][lab] for lab in LABELS} for d in dims},
                          "presented_first": mapping[LABELS[0]], "comments": rec["comments"],
                          "completed_before_system_use": rec["completed_before_system_use"]}
        if rec["completed_before_system_use"] is True:
            included.append(eid)
        else:
            excluded.append({"expert_id": eid, "reason": "completed_before_system_use is false (blind review must "
                                                          "precede system use, 08/01); not summarised"})
    summary = {}
    for d in dims:
        summary[d] = {}
        for c in CONDS:
            vals = [unblinded[e]["ratings"][d][c] for e in included]
            got = [v for v in vals if v is not None]
            summary[d][c] = {"n": len(got), "n_missing": len(vals) - len(got),
                             "median": statistics.median(got) if got else None,
                             "min": min(got) if got else None, "max": max(got) if got else None}
    return {"report_type": "expert_blind_review_summary", "case_id": key["case_id"],
            "key_sha256": sha256_obj(key), "records": len(records),
            "experts_issued": len(key["experts"]), "experts_without_record": sorted(set(key["experts"]) - set(records)),
            "included_experts": included, "excluded": excluded, "scale": key["template"]["scale"],
            "by_dimension": summary, "unblinded_records": unblinded, "imported_at": now_iso(),
            "note": "Descriptive only: n, median and range per dimension and condition. Small expert sample; no "
                    "inferential statistics and no claim that a condition is better (08/01). The 1-5 scale is a "
                    "draft and unvalidated (08/02)."}
