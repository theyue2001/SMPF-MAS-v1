"""Exchange format R3-ext-0.3-draft, X05 `integrity` (O-P3-03 dual-track ranking validation; S4 Q-2, Q-5).

Two read-only helpers, both pure functions of a sealed X05 file:

* `recompute_digest(scores)` - SMPF-RECOMPUTE-DIGEST-1: a SHA-256 over the numbers an X05 publishes for its DRs
  (h, Q, S, M, P, the three ranks and the five Step 13 sensitivity rows) in a canonical TEXT form. The engine writes it
  at sealing, from the numbers the pinned calculator produced; the engine's `x05_problems()` and the website check that
  the file's numbers still hash to it. It tells "the numbers were changed after sealing" (digest mismatch) apart from
  "the website's PHP recomputation differs from the engine's" (digest matches, recomputation differs). It is an
  accident / consistency check, not a signature: whoever rewrites the numbers can rewrite the digest, which is why a
  formal evaluation also compares the file's sha256 with the run's execution log (`verify_log`, CLI `x05-verify-log`).
* `verify_log(run_dir, x05_path)` - read-only: the log's hash chain, then the `r3_x05_sealed` event of the file's
  exchange_id: its `output_hash` must equal the sha256 of the file's bytes.

The canonical text is deliberately not JSON: the website recomputes the same digest in PHP, and plain `%.12f` text
lines have no float-serialisation or escaping differences between the two languages. NOT FROZEN (candidate rules).
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

DIGEST_METHOD = "SMPF-RECOMPUTE-DIGEST-1"
EXT02 = "R3-ext-0.2-draft"
EXT03 = "R3-ext-0.3-draft"
EXT04 = "R3-ext-0.4-draft"             # independent-participant ratings: decimal means + aggregation records
X05_VERSIONS = (EXT02, EXT03, EXT04)  # the engine accepts all; new files: EXT03, or EXT04 for an independent-mean run
SOC_STATUS_DEV_ONLY = "approved_development_only"
WEIGHT_PARAMETER_DEV_ONLY = "development_only"


def _num(x) -> str:
    return "null" if x is None else format(float(x), ".12f")


def _rank(x) -> str:
    return "null" if x is None else str(int(x))


def canonical_text(scores: list) -> str:
    """The canonical text of the score rows: one line per DR sorted by requirement_id, fixed twelve decimals, the
    sensitivity rows sorted by alpha, `null` for an absent value."""
    lines = [DIGEST_METHOD]
    for x in sorted(scores or [], key=lambda r: str(r["requirement_id"])):
        sens = sorted(x.get("p_step13_sensitivity") or [], key=lambda s: float(s["alpha_qfd"]))
        lines.append("|".join([
            str(x["requirement_id"]),
            "h=" + _num(x.get("h_raw")), "q=" + _num(x.get("q_normalized")), "s=" + _num(x.get("s_weighted")),
            "m=" + _num(x.get("m_step12")), "p=" + _num(x.get("p_step13_baseline")),
            "rq=" + _rank(x.get("rank_qfd_only")), "rm=" + _rank(x.get("rank_step12_m")),
            "rp=" + _rank(x.get("rank_step13_baseline")),
            "sens=" + ";".join(f"{_num(s['alpha_qfd'])}:{_num(s.get('p'))}:{_rank(s.get('rank'))}" for s in sens)]))
    return "\n".join(lines) + "\n"


def recompute_digest(scores: list) -> str:
    return hashlib.sha256(canonical_text(scores).encode("utf-8")).hexdigest()


def integrity_block(scores: list) -> dict:
    return {"recompute_digest": recompute_digest(scores), "digest_method": DIGEST_METHOD}


def digest_problems(doc: dict) -> list[str]:
    """Rule V-11b (R3-ext-0.3-draft): an ext-0.3 file carries `integrity` and its numbers still hash to it. An ext-0.2
    file has none (older exchange format, still accepted)."""
    ver = doc.get("schema_version")
    integ = doc.get("integrity")
    if ver in (EXT03, EXT04) and not isinstance(integ, dict):
        return [f"V-11b: an {ver} X05 needs integrity.recompute_digest"]
    if not isinstance(integ, dict):
        return []
    out = []
    if integ.get("digest_method") != DIGEST_METHOD:
        out.append(f"V-11b: unknown digest_method {integ.get('digest_method')!r}")
    elif integ.get("recompute_digest") != recompute_digest(doc.get("scores") or []):
        out.append("V-11b: the published numbers no longer hash to integrity.recompute_digest "
                   "(DIGEST_MISMATCH: changed after sealing)")
    return out


def skipped_recompute_problems(doc: dict) -> list[str]:
    """S4 Q-3: a `complete` file whose numbers cannot be recomputed is an error, not a skipped warning."""
    if (doc.get("release") or {}).get("analysis_status") != "complete":
        return []
    out = []
    for x in doc.get("scores") or []:
        miss = [f for f in ("h_raw", "q_normalized", "s_weighted", "m_step12", "p_step13_baseline", "rank_qfd_only",
                            "rank_step12_m", "rank_step13_baseline") if x.get(f) is None]
        if miss:
            out.append(f"V-11: {x.get('requirement_id')} is a complete analysis but {miss} are null: recomputation "
                       "skipped (V11_RECOMPUTE_SKIPPED)")
    if not (doc.get("scores") or []):
        out.append("V-11: a complete analysis without score rows: recomputation skipped (V11_RECOMPUTE_SKIPPED)")
    return out


# ---------------------------------------------------------------- offline check against the run's log
def verify_log(run_dir, x05_path) -> dict:
    """Read-only. Writes nothing: not to the run, not to the file."""
    from .execlog import ExecutionLog
    run_dir, x05_path = Path(run_dir), Path(x05_path)
    rep = {"run_dir": str(run_dir), "file": str(x05_path), "chain_ok": None, "chain_problems": [],
           "file_sha256": None, "exchange_id": None, "log_event": None, "log_output_hash": None,
           "sha256_matches_log": None, "status": "failed", "problems": []}
    try:
        raw = x05_path.read_bytes()
    except OSError as exc:
        rep["problems"].append(f"cannot read the X05 file: {exc}")
        return rep
    rep["file_sha256"] = hashlib.sha256(raw).hexdigest()
    try:
        doc = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as exc:
        rep["problems"].append(f"the X05 file is not valid JSON: {exc}")
        return rep
    rep["exchange_id"] = doc.get("exchange_id")
    meta_path, log_path = run_dir / "run.json", run_dir / "execution_log.jsonl"
    if not meta_path.exists() or not log_path.exists():
        rep["problems"].append("the run directory has no run.json / execution_log.jsonl")
        return rep
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    if doc.get("run_id") not in (None, meta.get("run_id")):
        rep["problems"].append(f"the file belongs to run {doc.get('run_id')!r}, not {meta.get('run_id')!r}")
    log = ExecutionLog(log_path, meta["run_id"], meta.get("condition_id") or meta.get("condition"),
                       meta.get("case_id"))
    ok, problems = log.verify()
    rep["chain_ok"], rep["chain_problems"] = ok, problems
    if not ok:
        rep["problems"].append("the execution log's hash chain is broken: " + "; ".join(problems[:5]))
    events = [e for e in log.read() if e.get("event_type") == "r3_x05_sealed"
              and (e.get("details") or {}).get("exchange_id") == doc.get("exchange_id")]
    if not events:
        rep["problems"].append(f"no r3_x05_sealed event for exchange_id {doc.get('exchange_id')!r} in the log")
    else:
        ev = events[-1]
        rep["log_event"] = {"seq": ev.get("seq"), "ts": ev.get("ts")}
        rep["log_output_hash"] = ev.get("output_hash")
        rep["sha256_matches_log"] = ev.get("output_hash") == rep["file_sha256"]
        if not rep["sha256_matches_log"]:
            rep["problems"].append("the file's sha256 differs from the sealed event's output_hash in the log")
    rep["status"] = "verified" if not rep["problems"] else "failed"
    return rep
