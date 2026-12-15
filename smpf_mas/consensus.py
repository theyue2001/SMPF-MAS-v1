"""R3 B4: user-consensus ratings for Step 5 (UR importance k, 1-5) and Step 10 (SOC per DR x dimension, 1-7).

Engine 0.16.0, development (RD-R3-SHEET-20261130: B4 approved; A7 simulated consensus; A3 Step-5 timing). Rules:
common analysis rules R09 and Step 5 / Step 10 (v0.5-R3), D03, A rule "Step5 UR / Step10 SOC pause for user
consensus", exchange format R3-ext-0.2-draft (DEC-01) X01-X04 and its program-level rules V-01..V-07, V-13, V-18,
V-19, V-23, item hash SMPF-ITEMHASH-1 (DEC-04; frozen 2026-12-09, old runs: -draft).

* The same group of target users discusses each anonymous, version-locked item and reaches ONE consensus integer; the
  researcher only enters and confirms it. No AI candidate, no average of individual scores, no simulated formal
  rating, no adjustment. Missing -> null / WAITING_USER_RATING (not a revision, not a technical retry, not a MAS
  human review). Conditions A and B1 use exactly this path.
* The engine exports the items still to be rated (X01 / X03), the person brings back the consensus file (X02 / X04)
  and imports it into the SAME run; every program-level rule below is checked before anything is stored.
* A score is bound to the item's text hash. When the text changes substantively the old score no longer applies and
  the item is rated again; a format-only change is re-bound to the new hash by the website, never silently.
* DEVELOPMENT only: a registered, seeded generator (`SIMULATED_USER_CONSENSUS`) can write a response file in the same
  format, clearly labelled; it goes through the same import checks; a FORMAL run refuses it.

Pure functions here; the run integration (pause, export / import commands, calculation) lives in workflow /
baseline / cli. Nothing in this module computes k, Q, S or a ranking.
"""
from __future__ import annotations

import hashlib
import json
import random

from . import itemhash, rating_input
from .schema import validate_named

SCHEMA_ID, SCHEMA_VERSION = "smpf-r3-exchange", "R3-ext-0.2-draft"
DIMENSIONS = ("comprehensibility", "manageability", "meaningfulness")
NEUTRAL_TEMPLATE_ID = "R09-NEUTRAL-v1"
NEUTRAL_TEMPLATE_TEXT = "請確認此項目及目前共識分數是否符合討論結果。"
NEUTRAL_TEMPLATE_SHA256 = hashlib.sha256(NEUTRAL_TEMPLATE_TEXT.encode("utf-8")).hexdigest()
GENERATOR_ID = "SIMULATED_USER_CONSENSUS/uniform_int_seeded_v1"
# Registered DEVELOPMENT generators (RD-R3-M2-IMPL-20261204). GENERATOR_ID stays the default and is unchanged.
GENERATOR_M2_ID = "SIMULATED_USER_CONSENSUS/evidence_keyed_mean_v1"
GENERATORS = (GENERATOR_ID, GENERATOR_M2_ID)
SIMULATION_PURPOSE = "workflow_testing_only"
SIMULATION_NOTICE_EN = ("purpose=workflow_testing_only; comparative_use_prohibited=true: simulated scores are for "
                        "workflow testing only and simulated rankings must not be used to infer comparative method "
                        "effectiveness")
SIMULATION_NOTICE_ZH = ("模擬共識值僅限流程測試（purpose=workflow_testing_only，comparative_use_prohibited=true）："
                        "模擬排名不得用於推論方法比較效力")
SIMULATED_CONFIRMER = "SIMULATED_USER_CONSENSUS (development generator; not a person, not a rating)"
WAITING = "WAITING_USER_RATING"
STEPS = {
    5: {"pending": "pending_ur_ratings", "response": "ur_consensus_ratings", "pending_schema": "r3x01_pending_ur_ratings",
        "response_schema": "r3x02_ur_consensus_ratings", "id": "need_id", "low": 1, "high": 5,
        "anchor_set_id": "D03-UR-ANCHOR-CANDIDATE-v0.5R3", "label_zh": "Step 5 UR 重要度 k（1–5）"},
    10: {"pending": "pending_dr_ratings", "response": "soc_consensus_ratings", "pending_schema": "r3x03_pending_dr_ratings",
         "response_schema": "r3x04_soc_consensus_ratings", "id": "requirement_id", "low": 1, "high": 7,
         "anchor_set_id": "D03-SOC-ANCHOR-CANDIDATE-v0.5R3", "label_zh": "Step 10 SOC 三構面（1–7）"},
}
# engine 0.31.0: the independent-participant (arithmetic mean) response types of the same two steps
AGG_STEPS = {
    5: {"response": "ur_aggregate_ratings", "response_schema": "r3x02a_ur_aggregate_ratings"},
    10: {"response": "soc_aggregate_ratings", "response_schema": "r3x04a_soc_aggregate_ratings"},
}
AGG_TYPES = {v["response"]: k for k, v in AGG_STEPS.items()}


class ConsensusError(ValueError):
    pass


def file_sha256(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def dump(obj: dict) -> bytes:
    """The exact bytes written for an exchange file (its file hash is taken over these bytes)."""
    return (json.dumps(obj, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


def keys_of(step: int, items: list[dict]) -> list:
    """Rating cells of a pending list: need IDs (Step 5) or (requirement ID, dimension) (Step 10)."""
    idf = STEPS[step]["id"]
    if step == 5:
        return [it[idf] for it in items]
    return [(it[idf], d) for it in items for d in DIMENSIONS]


def _cell(step: int, rec: dict):
    return rec[STEPS[step]["id"]] if step == 5 else (rec["requirement_id"], rec["dimension"])


# ------------------------------------------------------------------ pending lists (X01 / X03)
def rating_request(current_text: str, prior: dict | None, classes=itemhash.DEFAULT_FORMAT_ONLY_CLASSES) -> dict:
    """What the website is asked for one item. prior = the last confirmed rating's {item_hash, text, item_version}
    for this item ID, or None. Returns {} when the confirmed score still applies (same hash: nothing to rate)."""
    h = itemhash.item_hash(current_text)
    if prior is None:
        return {"rating_request": "new", "supersedes_item_hash": None, "change_evidence": None}
    if prior["item_hash"] == h:
        return {}
    ev = itemhash.classify(prior["text"], current_text, classes, previous_item_version=prior.get("item_version"))
    if ev["classification"] == "unchanged":  # pragma: no cover - same normalised text means the same hash
        return {}
    kind = "format_only_rebind" if ev["classification"] == "format_only" else "re_rating_after_substantive_change"
    return {"rating_request": kind, "supersedes_item_hash": prior["item_hash"], "change_evidence": ev}


def build_pending(step: int, *, exchange_id: str, case_id: str, run_id: str, condition: str,
                  anonymous_version_id: str, evaluation_mode: str, items: list[dict], created_at: str,
                  source_versions: dict, contains_simulated: bool = False, note: str | None = None,
                  independent: dict | None = None) -> dict:
    spec = STEPS[step]
    doc = {"schema_id": SCHEMA_ID,
           "schema_version": rating_input.SCHEMA_VERSION if independent else SCHEMA_VERSION,
           "exchange_type": spec["pending"],
           "exchange_id": exchange_id, "case_id": case_id, "run_id": run_id, "condition": condition,
           "anonymous_version_id": anonymous_version_id, "evaluation_mode": evaluation_mode,
           "contains_simulated": contains_simulated, "source_versions": source_versions,
           "hash_conventions": {"file_hash": "sha256-file-bytes", "item_hash_method": itemhash.METHOD_ID},
           "created_at": created_at, "note": note, "step": step, "anchor_set_id": spec["anchor_set_id"]}
    if independent:  # engine 0.31.0: tells the website the rating design and the release policy it must report against
        doc.update(rating_mode=rating_input.MODE_ID, assessment_stage=rating_input.STAGE_OF_STEP[step],
                   release_policy=independent)
    if step == 10:
        doc["dimensions"] = list(DIMENSIONS)
    doc["items"] = items
    errs = validate_named(spec["pending_schema"], doc)
    if errs:
        raise ConsensusError(f"pending list {exchange_id} does not match {spec['pending_schema']}: {errs[:5]}")
    return doc


# ------------------------------------------------------------------ responses (X02 / X04)
def validate_response(step: int, pending: dict, pending_sha: str, resp: dict, *, run_mode: str,
                      confirmed: dict, neutral_seen: set) -> list[str]:
    """Problems of a consensus file answering `pending` (empty = acceptable). confirmed: {item_hash-cell: score}
    already confirmed in this run (V-19, no re-scoring of a confirmed version); neutral_seen: item-hash cells that
    already had their one neutral confirmation (V-18)."""
    spec = STEPS[step]
    out = [f"schema: {e}" for e in validate_named(spec["response_schema"], resp)[:10]]
    if out:
        return out
    if resp["exchange_type"] != spec["response"] or resp["step"] != step:
        out.append(f"exchange_type / step must be {spec['response']} / {step}")
    rt = resp["responds_to"]
    if (rt["exchange_id"], rt["exchange_type"], rt["file_sha256"]) != (pending["exchange_id"], pending["exchange_type"],
                                                                       pending_sha):
        out.append("V-02: responds_to must name the exported pending list and its exact file hash")
    for k in ("case_id", "run_id", "condition", "anonymous_version_id", "evaluation_mode"):
        if resp[k] != pending[k]:
            out.append(f"V-04: {k} {resp[k]!r} differs from the pending list ({pending[k]!r}); cross-run / cross-"
                       "group imports are refused")
    if resp["evaluation_mode"] != run_mode:
        out.append(f"evaluation_mode {resp['evaluation_mode']} is not this run's mode {run_mode}")
    m = resp["hash_conventions"]["item_hash_method"]
    pm = (pending.get("hash_conventions") or {}).get("item_hash_method")
    if pm and m != pm:  # engine 0.25.2 (RD-R3-SIMSHEET2-20261201 P4-9)
        out.append(f"V-03: hash_conventions.item_hash_method {m!r} differs from the pending list's {pm!r}; item "
                   "hashes are compared under one method only")
    if run_mode == "FORMAL":
        if resp["contains_simulated"]:
            out.append("V-06: a FORMAL run refuses simulated or synthetic ratings")
        # engine 0.25.2 (P4-9): the freeze is the engine's own method status, never what the file claims
        for label, meth in (("this engine's", itemhash.METHOD_ID), ("the file's", m)):
            if meth.endswith("-draft") or meth.startswith("PENDING-"):
                out.append(f"V-06: {label} item hash method {meth} is not frozen (RG04); a FORMAL import is refused")
                break
        pres = resp.get("presentation")
        if not pres:
            out.append("V-23: FORMAL needs the presentation record (DEC-11)")
        elif sorted(pres["item_order"]) != sorted(it[spec["id"]] for it in pending["items"]):
            out.append("V-23: presentation.item_order must list exactly the pending items")
    items = {it[spec["id"]]: it for it in pending["items"]}
    cells = keys_of(step, pending["items"])
    seen = []
    for r in resp["records"]:
        cell = _cell(step, r)
        seen.append(cell)
        it = items.get(r[spec["id"]])
        if it is None:
            out.append(f"V-05: {cell} is not on the pending list")
            continue
        if (r["item_version"], r["item_hash"]) != (it["item_version"], it["item_hash"]):
            out.append(f"V-03: {cell} names version/hash {r['item_version']}/{r['item_hash'][:12]}, the pending list "
                       f"has {it['item_version']}/{it['item_hash'][:12]}")
        s = r["consensus_score"]
        if s is not None and (type(s) is not int or not spec["low"] <= s <= spec["high"]):
            out.append(f"V-07 / V-13: {cell} consensus_score {s!r} must be an integer {spec['low']}-{spec['high']}")
        hc = (r["item_hash"], None if step == 5 else r["dimension"])
        if s is not None and hc in confirmed and confirmed[hc] != s:
            out.append(f"{cell}: version {r['item_hash'][:12]} already has the confirmed consensus {confirmed[hc]}; a "
                       "confirmed score is never changed (R09); a new score needs a new item version")
        nc = r.get("neutral_confirmation")
        if nc:
            if (nc["template_id"], nc["template_sha256"]) != (NEUTRAL_TEMPLATE_ID, NEUTRAL_TEMPLATE_SHA256):
                out.append(f"V-18: {cell} neutral confirmation must use the common template {NEUTRAL_TEMPLATE_ID} "
                           f"(sha256 {NEUTRAL_TEMPLATE_SHA256[:12]}), the same for A and B1")
            if nc["final_score"] != s:
                out.append(f"V-18: {cell} neutral confirmation final_score {nc['final_score']} differs from the "
                           f"consensus_score {s}")
            if (nc["outcome"] == "maintained") != (nc["original_score"] == nc["final_score"]):
                out.append(f"V-18: {cell} outcome {nc['outcome']} does not match original/final score")
            for x in (nc["original_score"], nc["final_score"]):
                if type(x) is not int or not spec["low"] <= x <= spec["high"]:
                    out.append(f"V-07 / V-13: {cell} neutral confirmation score {x!r} out of range")
            if hc in neutral_seen:
                out.append(f"V-18: {cell} already had its one neutral confirmation for this item version")
        rb = r.get("rebound_from_item_hash")
        if rb is not None:
            if it.get("rating_request") != "format_only_rebind" or it.get("supersedes_item_hash") != rb:
                out.append(f"V-19: {cell} is re-bound from {rb[:12]} but the pending list did not announce that "
                           "format-only rebind")
            old = confirmed.get((rb, None if step == 5 else r["dimension"]))
            if old is None or s != old:
                out.append(f"V-19: {cell} rebind must carry the original confirmed score ({old}), got {s}")
        elif it.get("rating_request") == "format_only_rebind" and s is not None:
            out.append(f"V-19: {cell} was announced as a format-only rebind; answer with rebound_from_item_hash")
    if sorted(map(str, seen)) != sorted(map(str, cells)) or len(set(map(str, seen))) != len(seen):
        out.append(f"V-05: the file must cover every pending cell exactly once ({len(cells)} expected, {len(seen)} given)")
    return out


def validate_aggregate_response(step: int, pending: dict, pending_sha: str, resp: dict, *, run_mode: str,
                                config: dict | None, confirmed: dict) -> list[str]:
    """Engine 0.31.0 (independent-participant rating input): problems of an aggregate file (X02A / X04A) answering
    `pending` (empty = acceptable). Same program-level rules as the consensus file where they apply (V-02 responds_to,
    V-03 item version / hash, V-04 case / run / condition / version / mode, V-05 coverage, V-06 simulated / not frozen,
    V-23 presentation, no change of an approved score) plus the aggregation rules V-30..V-36 (rating_input.py).
    confirmed: {(item_hash, dimension): approved score already stored} - an approved score is never changed."""
    spec, agg = STEPS[step], AGG_STEPS[step]
    out = [f"schema: {e}" for e in validate_named(agg["response_schema"], resp)[:10]]
    if out:
        return out
    if resp["exchange_type"] != agg["response"] or resp["step"] != step:
        out.append(f"exchange_type / step must be {agg['response']} / {step}")
    rt = resp["responds_to"]
    if (rt["exchange_id"], rt["exchange_type"], rt["file_sha256"]) != (pending["exchange_id"], pending["exchange_type"],
                                                                       pending_sha):
        out.append("V-02: responds_to must name the exported pending list and its exact file hash")
    for k in ("case_id", "run_id", "condition", "anonymous_version_id", "evaluation_mode"):
        if resp[k] != pending[k]:
            out.append(f"V-04: {k} {resp[k]!r} differs from the pending list ({pending[k]!r}); cross-run / cross-"
                       "condition imports are refused")
    if pending.get("rating_mode") != rating_input.MODE_ID:
        out.append("V-30: the pending list is not an independent-mean list; an aggregate file answers only such a list")
    if resp["evaluation_mode"] != run_mode:
        out.append(f"evaluation_mode {resp['evaluation_mode']} is not this run's mode {run_mode}")
    m = resp["hash_conventions"]["item_hash_method"]
    pm = (pending.get("hash_conventions") or {}).get("item_hash_method")
    if pm and m != pm:
        out.append(f"V-03: hash_conventions.item_hash_method {m!r} differs from the pending list's {pm!r}")
    pol = rating_input.release_policy(config)
    rp, ag = resp["release_policy"], resp["aggregation"]
    if rp["min_valid_responses"] != pol["min_valid_responses"] or rp["status"] != pol["status"]:
        out.append(f"V-35: the file's release_policy ({rp['min_valid_responses']}, {rp['status']}) differs from this "
                   f"run's registered policy ({pol['min_valid_responses']}, {pol['status']}); the website reports "
                   "against the researcher's policy, the engine never adopts the file's own")
    if ag["expected_raters"] < pol["min_valid_responses"]:
        out.append(f"V-35: expected_raters {ag['expected_raters']} is below the release threshold {pol['min_valid_responses']}")
    prob = rating_input.policy_problem(config, run_mode)
    if prob:
        out.append(f"V-35: {prob}")
    ap = resp["approval"]
    has_value = any(r["rating_status"] == "approved" for r in resp["records"])
    # V-36 (0.31.1, researcher decision 2026-12-12, option A): the website does NOT approve. The researcher's act of
    # importing the file is the approval, and the engine stamps it from the import record (who, when, file hash). A file
    # may therefore carry status not_approved with null fields; only a half-filled "approved" block is refused.
    if ap["status"] == "approved" and not (ap["approved_by"] and ap["approved_at"]):
        out.append("V-36: an approval block with status approved must name approved_by and approved_at (or send "
                   "status not_approved with null fields - the researcher's import is the approval)")
    pres = resp.get("presentation")
    if pres is not None and "rater_positions" in pres:
        if "position_in_session" in pres:
            out.append("V-23: presentation must provide either a shared position or rater_positions")
        if set(pres["rater_positions"]) != set(ag["rater_codes"]):
            out.append("V-23: presentation.rater_positions must cover exactly the registered rater codes")
    if run_mode == "FORMAL":
        if resp["contains_simulated"]:
            out.append("V-06: a FORMAL run refuses simulated or synthetic ratings")
        for label, meth in (("this engine's", itemhash.METHOD_ID), ("the file's", m)):
            if meth.endswith("-draft") or meth.startswith("PENDING-"):
                out.append(f"V-06: {label} item hash method {meth} is not frozen (RG04); a FORMAL import is refused")
                break
        if not pres:
            out.append("V-23: FORMAL needs the presentation record (DEC-11)")
        elif sorted(pres["item_order"]) != sorted(it[spec["id"]] for it in pending["items"]):
            out.append("V-23: presentation.item_order must list exactly the pending items")
    items = {it[spec["id"]]: it for it in pending["items"]}
    cells = keys_of(step, pending["items"])
    seen = []
    for r in resp["records"]:
        cell = _cell(step, r)
        seen.append(cell)
        it = items.get(r[spec["id"]])
        if it is None:
            out.append(f"V-05: {cell} is not on the pending list")
            continue
        if (r["item_version"], r["item_hash"]) != (it["item_version"], it["item_hash"]):
            out.append(f"V-03: {cell} names version/hash {r['item_version']}/{r['item_hash'][:12]}, the pending list "
                       f"has {it['item_version']}/{it['item_hash'][:12]}")
        out += rating_input.check_record(step, r, pol, ag["expected_raters"], ag["rater_codes"])
        hc = (r["item_hash"], None if step == 5 else r["dimension"])
        if r["rating_status"] == "approved" and hc in confirmed and abs(confirmed[hc] - r["approved_score"]) > 1e-12:
            out.append(f"{cell}: version {r['item_hash'][:12]} already has the approved score {confirmed[hc]}; an "
                       "approved score is never changed; a new score needs a new item version")
        rb = r.get("rebound_from_item_hash")
        if rb is not None:
            old = confirmed.get((rb, None if step == 5 else r["dimension"]))
            if it.get("rating_request") != "format_only_rebind" or it.get("supersedes_item_hash") != rb:
                out.append(f"V-19: {cell} is re-bound from {rb[:12]} but the pending list did not announce that "
                           "format-only rebind")
            elif old is None or r["approved_score"] is None or abs(r["approved_score"] - old) > 1e-12:
                out.append(f"V-19: {cell} rebind must carry the original approved score ({old})")
        elif it.get("rating_request") == "format_only_rebind" and r["approved_score"] is not None:
            out.append(f"V-19: {cell} was announced as a format-only rebind; answer with rebound_from_item_hash")
    if sorted(map(str, seen)) != sorted(map(str, cells)) or len(set(map(str, seen))) != len(seen):
        out.append(f"V-05: the file must cover every pending cell exactly once ({len(cells)} expected, {len(seen)} given)")
    return out


def neutral_cells(step: int, resp: dict) -> set:
    return {(r["item_hash"], None if step == 5 else r["dimension"]) for r in resp["records"]
            if r.get("neutral_confirmation")}


def confirmed_cells(step: int, resp: dict) -> dict:
    return {(r["item_hash"], None if step == 5 else r["dimension"]): r["consensus_score"] for r in resp["records"]
            if r["rating_status"] == "confirmed"}


# ------------------------------------------------------------------ M-2 helpers (evidence-keyed mean)
def half_up_mean(values: list) -> int:
    """The mean of integers rounded half up, by integer arithmetic only: (2*sum + n) // (2*n)."""
    n = len(values)
    if n == 0:
        raise ConsensusError("an evidence-keyed value needs at least one base value")
    return (2 * sum(values) + n) // (2 * n)


def evidence_base_value(seed: int, step: int, dimension, evidence_id: str) -> int:
    """The base value of ONE evidence item: lo + SHA-256(seed|step|dimension|evidence id) mod (hi-lo+1). The dimension
    is the SOC dimension name at Step 10 and '-' at Step 5. It depends on nothing else: not on the item, its position
    or the list length."""
    spec = STEPS[step]
    digest = hashlib.sha256(f"{seed}|{step}|{dimension or '-'}|{evidence_id}".encode("utf-8")).digest()
    return spec["low"] + int.from_bytes(digest, "big") % (spec["high"] - spec["low"] + 1)


def evidence_keyed_value(seed: int, step: int, dimension, evidence_ids) -> int:
    """M-2: the half-up mean of the base values of the item's OWN distinct evidence IDs."""
    ids = sorted(set(evidence_ids))
    return half_up_mean([evidence_base_value(seed, step, dimension, e) for e in ids])


def generator_of(doc: dict):
    """The registered generator a simulated response names in its note, or None."""
    note = doc.get("note") or ""
    for gid in GENERATORS:
        if f"({gid}, seed " in note:
            return gid
    return None


def simulation_label(doc: dict):
    """The labels every reader of a simulated response must see; None when the response is not simulated."""
    if not doc.get("contains_simulated"):
        return None
    return {"generator_id": generator_of(doc), "purpose": SIMULATION_PURPOSE, "comparative_use_prohibited": True}


# ------------------------------------------------------------------ DEVELOPMENT generator (A7)
def simulate_response(step: int, pending: dict, pending_sha: str, *, seed: int, exchange_id: str, created_at: str,
                      confirmed: dict, source_versions: dict, generator: str = GENERATOR_ID) -> dict:
    """A response file in the exchange format with SIMULATED values (RD-R3-SHEET-20261130 A7): uniform integers from
    random.Random(seed), in pending-list order; a format-only rebind carries the original confirmed score. DEVELOPMENT
    only; labelled in every place a reader looks (contains_simulated, note, confirmed_by, rater_group_id).
    `generator` (RD-R3-M2-IMPL-20261204) picks a registered generator; the default is the original one, unchanged.
    GENERATOR_M2_ID: the value of an item depends only on (seed, step, dimension, the item's OWN Evidence IDs): the
    half-up mean of the evidence items' base values; an item without Evidence IDs is refused, never invented."""
    if generator not in GENERATORS:
        raise ConsensusError(f"{generator!r} is not a registered simulated-consensus generator ({', '.join(GENERATORS)})")
    if pending["evaluation_mode"] != "DEVELOPMENT":
        raise ConsensusError("simulated consensus is for DEVELOPMENT runs only (FORMAL refuses simulated ratings, R09)")
    if isinstance(seed, bool) or not isinstance(seed, int):
        raise ConsensusError("the simulated consensus generator needs an explicit integer seed (no default)")
    spec = STEPS[step]
    rng = random.Random(seed)
    recs = []
    for it in pending["items"]:
        evids = sorted({e["evidence_id"] for e in (it.get("evidence") or []) if e.get("evidence_id")})
        if generator == GENERATOR_M2_ID and not evids and it["rating_request"] != "format_only_rebind":
            raise ConsensusError(f"{it[spec['id']]}: no Evidence ID on the pending item; the evidence-keyed generator "
                                 "refuses to invent a value")
        for dim in ([None] if step == 5 else DIMENSIONS):
            rebind = it["rating_request"] == "format_only_rebind"
            if rebind:
                score = confirmed.get((it["supersedes_item_hash"], dim))
            elif generator == GENERATOR_M2_ID:
                score = evidence_keyed_value(seed, step, dim, evids)
            else:
                score = rng.randint(spec["low"], spec["high"])
            r = {spec["id"]: it[spec["id"]], "item_version": it["item_version"], "item_hash": it["item_hash"]}
            if dim:
                r["dimension"] = dim
            r.update({"consensus_score": score, "score_source": "user_consensus", "rating_status": "confirmed",
                      "confirmed_by": SIMULATED_CONFIRMER, "confirmed_at": created_at, "neutral_confirmation": None,
                      "rebound_from_item_hash": it["supersedes_item_hash"] if rebind else None})
            recs.append(r)
    doc = {"schema_id": SCHEMA_ID, "schema_version": SCHEMA_VERSION, "exchange_type": spec["response"],
           "exchange_id": exchange_id, "case_id": pending["case_id"], "run_id": pending["run_id"],
           "condition": pending["condition"], "anonymous_version_id": pending["anonymous_version_id"],
           "evaluation_mode": "DEVELOPMENT", "contains_simulated": True, "source_versions": source_versions,
           "hash_conventions": dict(pending["hash_conventions"]), "created_at": created_at,
           "note": (f"SIMULATED_USER_CONSENSUS ({generator}, seed {seed}): development test values, not a user "
                    "consensus, not anyone's rating or decision; never for formal cases or external conclusions"
                    + (f"; {SIMULATION_NOTICE_EN}" if generator == GENERATOR_M2_ID else "")),
           "step": step, "responds_to": {"exchange_id": pending["exchange_id"], "exchange_type": pending["exchange_type"],
                                         "file_sha256": pending_sha},
           "rater_group_id": "SIMULATED", "presentation": None, "records": recs}
    errs = validate_named(spec["response_schema"], doc)
    if errs:  # pragma: no cover - the generator writes the schema's own shape
        raise ConsensusError(f"generator output does not match {spec['response_schema']}: {errs[:5]}")
    return doc


# ------------------------------------------------------------------ DEVELOPMENT generator, independent ratings (0.31.0)
GENERATOR_INDEP_ID = "SIMULATED_PARTICIPANT_RATINGS/uniform_int_seeded_v1"
SIMULATED_APPROVER = "SIMULATED_PARTICIPANT_RATINGS (development generator; not a person, not an approval)"


def simulate_aggregate_response(step: int, pending: dict, pending_sha: str, *, seed: int, exchange_id: str,
                                created_at: str, confirmed: dict, source_versions: dict, config: dict | None,
                                n_raters: int | None = None, overrides: dict | None = None,
                                confirmed_full: dict | None = None) -> dict:
    """DEVELOPMENT only: an aggregate file (X02A / X04A) of SYNTHETIC independent participant ratings, labelled in
    every place a reader looks. Each of `n_raters` pseudonymous raters rates every cell with a uniform integer from
    random.Random(seed); the website's aggregation (exact mean, sample SD, counts) is reproduced by rating_input.
    `overrides` ({cell: [state-or-int per rater]}) lets a test inject missing / unable-to-judge entries. A format-only
    rebind carries the original approved score. Never FORMAL; never a person's rating."""
    if pending["evaluation_mode"] != "DEVELOPMENT":
        raise ConsensusError("simulated participant ratings are for DEVELOPMENT runs only")
    if isinstance(seed, bool) or not isinstance(seed, int):
        raise ConsensusError("the simulated participant generator needs an explicit integer seed (no default)")
    if pending.get("rating_mode") != rating_input.MODE_ID:
        raise ConsensusError("the pending list is not an independent-mean list")
    spec, pol = STEPS[step], rating_input.release_policy(config)
    low, high = rating_input.SCALE[step]
    n = n_raters or pol["expected_raters"]
    codes = [f"P{i:02d}" for i in range(1, n + 1)]
    rng = random.Random(seed)
    recs = []
    for it in pending["items"]:
        for dim in ([None] if step == 5 else DIMENSIONS):
            rebind = it["rating_request"] == "format_only_rebind"
            r = {spec["id"]: it[spec["id"]], "item_version": it["item_version"], "item_hash": it["item_hash"]}
            if dim:
                r["dimension"] = dim
            cell = it[spec["id"]] if dim is None else (it[spec["id"]], dim)
            if rebind:  # a format-only rebind carries the original approved score AND its statistics unchanged
                old = (confirmed_full or {}).get((it["supersedes_item_hash"], dim))
                if old is None:
                    raise ConsensusError(f"{cell}: format-only rebind without the original approved record")
                r.update({k: old.get(k) for k in ("rating_status", "approved_score", "sum_valid", "n_valid", "n_missing",
                                                  "n_unable_to_judge", "n_expected", "sd_sample", "min", "max",
                                                  "individual_ratings")},
                         rebound_from_item_hash=it["supersedes_item_hash"], score_source=rating_input.PROVENANCE)
                recs.append(r)
                continue
            drawn = [rng.randint(low, high) for _ in codes]
            entries = []
            for c, v in zip(codes, drawn):
                ov = ((overrides or {}).get(cell) or {}).get(c)
                if ov in ("missing", "unable_to_judge"):
                    entries.append({"rater_code": c, "state": ov, "rating": None, "rated_at": None})
                else:
                    entries.append({"rater_code": c, "state": "rated", "rating": ov if isinstance(ov, int) else v,
                                    "rated_at": created_at})
            st = rating_input.exact_stats(entries, low, high)
            ok = st["n_valid"] >= pol["min_valid_responses"]
            r.update(rating_status="approved" if ok else "insufficient_responses",
                     approved_score=st["mean"] if ok else None, sum_valid=st["sum_valid"], n_valid=st["n_valid"],
                     n_missing=st["n_missing"], n_unable_to_judge=st["n_unable_to_judge"], n_expected=n,
                     sd_sample=st["sd_sample"], min=st["min"], max=st["max"], score_source=rating_input.PROVENANCE,
                     individual_ratings=entries, rebound_from_item_hash=None)
            recs.append(r)
    anyv = any(r["rating_status"] == "approved" for r in recs)
    doc = {"schema_id": SCHEMA_ID, "schema_version": rating_input.SCHEMA_VERSION,
           "exchange_type": AGG_STEPS[step]["response"], "exchange_id": exchange_id, "case_id": pending["case_id"],
           "run_id": pending["run_id"], "condition": pending["condition"],
           "anonymous_version_id": pending["anonymous_version_id"], "evaluation_mode": "DEVELOPMENT",
           "contains_simulated": True, "source_versions": source_versions,
           "hash_conventions": dict(pending["hash_conventions"]), "created_at": created_at,
           "note": (f"SIMULATED_PARTICIPANT_RATINGS ({GENERATOR_INDEP_ID}, seed {seed}): development test values, not "
                    f"anyone's rating, not a consensus; never for formal cases or external conclusions; "
                    f"{SIMULATION_NOTICE_EN}"),
           "step": step, "assessment_stage": rating_input.STAGE_OF_STEP[step], "rating_mode": rating_input.MODE_ID,
           "responds_to": {"exchange_id": pending["exchange_id"], "exchange_type": pending["exchange_type"],
                           "file_sha256": pending_sha},
           "rater_group_id": "SIMULATED",
           "aggregation": {"method": "arithmetic_mean", "sd_method": "sample_n_minus_1", "rounding": "none",
                           "scale_low": low, "scale_high": high, "expected_raters": n, "rater_codes": codes},
           "release_policy": {"min_valid_responses": pol["min_valid_responses"], "status": pol["status"],
                              "approval_ref": pol["approval_ref"]},
           "disagreement_policy": {"status": "NOT_DEFINED", "criteria": None},
           "approval": {"status": "approved" if anyv else "not_approved",
                        "approved_by": SIMULATED_APPROVER if anyv else None,
                        "approved_at": created_at if anyv else None, "approval_ref": None},
           "presentation": None, "records": recs}
    errs = validate_named(AGG_STEPS[step]["response_schema"], doc)
    if errs:  # pragma: no cover
        raise ConsensusError(f"generator output does not match {AGG_STEPS[step]['response_schema']}: {errs[:5]}")
    return doc


# ================================================================== run integration (R3 runs only)
EXCHANGE_KEY = "exchange/consensus"   # the engine's exports (actor consensus_import)
HUMAN_KEY = "human/consensus"         # the person's imports (actor human)
ACTOR = "consensus_import"            # deterministic: the SOC evaluator's R3 import role, the same code for A and B1
EXCHANGE_DIR = "exchange"
PROVENANCE = "user_consensus"


class ConsensusWaiting(Exception):
    """Step 5 / Step 10 values are still missing: the run waits (WAITING_USER_RATING) - not a revision, not a
    technical retry and not a human review."""

    def __init__(self, info: dict):
        super().__init__(f"waiting for user consensus ratings (step {info.get('step')})")
        self.info = info


def _evidence(view, ids) -> list:
    ev = {e["evidence_id"]: e for e in view.get("input/evidence") or []}
    return [{"evidence_id": i, "source_locator": ev[i].get("source_locator"), "text": ev[i]["text"]}
            for i in ids if i in ev and ev[i].get("text")]


def step_items(step: int, needs: list, reqs: list | None = None) -> list[dict]:
    """The items to be rated: the run's active URs (Step 5) or active DRs (Step 10), with their current text."""
    if step == 5:
        return [{"id": n["need_id"], "text": n["text"], "src": n} for n in needs]
    texts = {n["need_id"]: n["text"] for n in needs}
    out = []
    for r in reqs or []:
        linked = list(r.get("linked_need_ids") or [])
        ctx_txt = "；".join(texts[u] for u in linked if u in texts) or r["requirement_text"]
        out.append({"id": r["requirement_id"], "text": r["requirement_text"], "src": r, "linked": linked,
                    "context": f"回應的使用者需求：{ctx_txt}"})
    return out


def _exports(view) -> dict:
    return view.get(EXCHANGE_KEY) or {"anonymous_version_id": None, "exports": []}


def _imports(view) -> list:
    return (view.get(HUMAN_KEY) or {}).get("imports") or []


def score_of(rec: dict):
    """The value of a stored rating record: the consensus score of the historical path, or the approved independent
    mean (a number, possibly a decimal) of the independent-participant path."""
    return rec["approved_score"] if "approved_score" in rec else rec.get("consensus_score")


def is_usable(rec: dict) -> bool:
    return rec.get("rating_status") in ("confirmed", "approved")


def _confirmed(imports: list, step: int) -> dict:
    out = {}
    for imp in imports:
        if imp["step"] == step:
            for r in imp["records"]:
                if is_usable(r):
                    out[(r["item_hash"], r.get("dimension"))] = dict(
                        r, exchange_id=imp["exchange_id"], contains_simulated=imp["contains_simulated"],
                        **({"case_id": imp.get("case_id"), "run_id": imp.get("run_id"), "condition": imp.get("condition"),
                            "exchange_approved_at": (imp.get("approval") or {}).get("approved_at")}
                           if imp.get("rating_mode") else {}))
    return out


def state(view, step: int, items: list[dict]) -> dict:
    conf = _confirmed(_imports(view), step)
    dims = [None] if step == 5 else list(DIMENSIONS)
    values, records, missing = {}, {}, []
    for it in items:
        h = itemhash.item_hash(it["text"])
        got = {d: conf.get((h, d)) for d in dims}
        if all(got.values()):
            for d, rec in got.items():
                values[it["id"] if d is None else (it["id"], d)] = score_of(rec)
                records[it["id"] if d is None else (it["id"], d)] = rec
        else:
            missing.append(it["id"])
    return {"step": step, "complete": not missing, "missing": missing, "values": values, "records": records,
            "simulated": any(r["contains_simulated"] for r in records.values())}


def _prior(view, step: int) -> dict:
    """Per item ID, the last confirmed version {item_hash, text, item_version} (for rating_request)."""
    exp = _exports(view)
    text_of = {(e["step"], i["id"], i["item_hash"]): (i["text"], i["item_version"])
               for e in exp["exports"] for i in e["items_index"]}
    out = {}
    for imp in _imports(view):
        if imp["step"] != step:
            continue
        for r in imp["records"]:
            if is_usable(r):
                iid = r["need_id"] if step == 5 else r["requirement_id"]
                t = text_of.get((step, iid, r["item_hash"]))
                if t:
                    out[iid] = {"item_hash": r["item_hash"], "text": t[0], "item_version": t[1]}
    return out


def _version(exp: dict, step: int, iid: str, h: str) -> str:
    seen = []
    for e in exp["exports"]:
        if e["step"] == step:
            for i in e["items_index"]:
                if i["id"] == iid and i["item_hash"] not in seen:
                    seen.append(i["item_hash"])
    return f"v{(seen.index(h) + 1) if h in seen else len(seen) + 1}"


def ensure_export(ctx, run_dir, step: int, items: list[dict], now: str) -> dict | None:
    """Write the pending list (X01 / X03) for the items without a confirmed consensus for their current text. The
    latest export is reused while it is unanswered and lists exactly these item versions. None when nothing is
    missing."""
    from pathlib import Path

    from . import ENGINE_VERSION, r3_count_cap, scoring
    from .util import sha256_obj
    r3_count_cap.guard_export(ctx.config, step, len(items))  # engine 0.34.0: the shared 10 / 20 cap, A and B1 alike
    v = ctx.memory.view(ACTOR)
    st = state(v, step, items)
    if st["complete"]:
        return None
    exp = _exports(v)
    answered = {imp["responds_to"]["exchange_id"] for imp in _imports(v)}
    missing = [it for it in items if it["id"] in set(st["missing"])]
    want = sorted((it["id"], itemhash.item_hash(it["text"])) for it in missing)
    mine = [e for e in exp["exports"] if e["step"] == step]
    if mine and mine[-1]["exchange_id"] not in answered and \
            sorted((i["id"], i["item_hash"]) for i in mine[-1]["items_index"]) == want:
        return mine[-1]
    prior = _prior(v, step)
    anon = exp.get("anonymous_version_id") or f"AV-{__import__('secrets').token_hex(4).upper()}"
    rows, index = [], []
    for it in missing:
        h = itemhash.item_hash(it["text"])
        ver = _version(exp, step, it["id"], h)
        req = rating_request(it["text"], prior.get(it["id"])) or {"rating_request": "new", "supersedes_item_hash": None,
                                                                   "change_evidence": None}
        src = it["src"]
        ev = _evidence(v, src.get("evidence_ids") or [])
        if not ev:
            raise ConsensusError(f"{it['id']} has no citable evidence text; the pending list needs it for the R09 "
                                 "neutral confirmation")
        if step == 5:
            row = {"need_id": it["id"], "item_version": ver, "item_hash": h, "text": it["text"],
                   "experience_level": src["experience_level"], "design_category": src["design_category"],
                   "secondary_levels": list(src.get("secondary_levels") or []),
                   "secondary_categories": list(src.get("secondary_categories") or [])}
        else:
            row = {"requirement_id": it["id"], "item_version": ver, "item_hash": h, "requirement_text": it["text"],
                   "context": it["context"], "linked_need_ids": it["linked"]}
        row.update(req)
        row["evidence"] = ev
        rows.append(row)
        index.append({"id": it["id"], "item_hash": h, "item_version": ver, "text": it["text"]})
    n = len(exp["exports"]) + 1
    xid = f"X0{1 if step == 5 else 3}-{ctx.run_id}-{n:03d}"
    mode = ctx.config.get("evaluation_mode") or "DEVELOPMENT"
    indep = None
    if rating_input.is_independent(ctx.config):
        pol = rating_input.release_policy(ctx.config)
        indep = {"min_valid_responses": pol["min_valid_responses"], "status": pol["status"],
                 "approval_ref": pol["approval_ref"]}
    doc = build_pending(step, exchange_id=xid, case_id=ctx.case_id, run_id=ctx.run_id, condition=ctx.condition_id,
                        anonymous_version_id=anon, evaluation_mode=mode, items=rows, created_at=now,
                        source_versions={"system": "smpf_mas_engine", "system_version": ENGINE_VERSION,
                                         "commit": None, "config_sha256": sha256_obj(ctx.config),
                                         "calc_module_sha256": scoring.PINNED_SHA256},
                        note=(f"{STEPS[step]['label_zh']}：待每位目標使用者獨立評分（網站彙整為算術平均，不是共識）；"
                              "不含任何 AI 候選分" if indep else
                              f"{STEPS[step]['label_zh']}：待使用者共識評分（R09）；不含任何 AI 候選分"),
                        independent=indep)
    raw = dump(doc)
    d = Path(run_dir) / EXCHANGE_DIR
    d.mkdir(exist_ok=True)
    (d / f"{xid}.json").write_bytes(raw)
    (d / f"{xid}.json.sha256").write_text(f"{file_sha256(raw)}  {xid}.json\n", encoding="utf-8")
    rec = {"exchange_id": xid, "step": step, "file": f"{EXCHANGE_DIR}/{xid}.json", "file_sha256": file_sha256(raw),
           "created_at": now, "items_index": index}
    exp = dict(exp, anonymous_version_id=anon, exports=exp["exports"] + [rec])
    v.put(EXCHANGE_KEY, exp)
    ctx.log.event("user_rating_export", stage=f"step{step}", agent_id=ACTOR, status=WAITING,
                  details={"exchange_id": xid, "file": rec["file"], "file_sha256": rec["file_sha256"],
                           "items": [i["id"] for i in index], "anonymous_version_id": anon,
                           "requests": sorted({r["rating_request"] for r in rows})})
    return rec


def import_file(ctx, run_dir, path, imported_by: str, now: str) -> dict:
    """The person brings back a consensus file (X02 / X04) for this run: checked against its pending list and every
    program-level rule before anything is stored; a refusal is logged and stores nothing."""
    from pathlib import Path
    raw = Path(path).read_bytes()
    try:
        resp = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as exc:
        raise ConsensusError(f"not a JSON exchange file: {exc}") from exc
    step = resp.get("step")
    independent = resp.get("exchange_type") in AGG_TYPES
    if independent:
        if step != AGG_TYPES[resp["exchange_type"]]:
            raise ConsensusError(f"{resp['exchange_type']} belongs to step {AGG_TYPES[resp['exchange_type']]}, not {step!r}")
        if not (imported_by or "").strip():
            raise ConsensusError("the importer must be named (imported_by): importing is the researcher's approval")
        if not rating_input.is_independent(ctx.config):
            raise ConsensusError("this run uses the consensus rating path (config rating_input_mode is not "
                                 f"{rating_input.MODE_ID}); an independent-mean aggregate file is refused")
    elif step not in STEPS or resp.get("exchange_type") != STEPS[step]["response"]:
        raise ConsensusError("not a rating file (ur_consensus_ratings / soc_consensus_ratings, or the independent-mean "
                             "ur_aggregate_ratings / soc_aggregate_ratings)")
    elif rating_input.is_independent(ctx.config):
        raise ConsensusError("this run uses independent participant ratings (rating_input_mode "
                             f"{rating_input.MODE_ID}); a group-consensus file is refused")
    hv = ctx.memory.view("human")
    exp = _exports(hv)
    rt = resp.get("responds_to") or {}
    target = next((e for e in exp["exports"] if e["exchange_id"] == rt.get("exchange_id")), None)
    imports = _imports(hv)
    sha = file_sha256(raw)

    def refuse(problems):
        ctx.log.event("user_rating_import_refused", stage=f"step{step}", agent_id=None, status="refused",
                      details={"exchange_id": resp.get("exchange_id"), "file_sha256": sha, "problems": problems[:20],
                               "imported_by": imported_by})
        raise ConsensusError("consensus file refused:\n- " + "\n- ".join(problems))
    if target is None:
        refuse([f"V-02: responds_to {rt.get('exchange_id')!r} is not a pending list exported by this run"])
    prev = next((i for i in imports if i["exchange_id"] == resp.get("exchange_id")), None)
    if prev is not None:
        if prev["file_sha256"] == sha:
            return {"status": "duplicate_ignored", "exchange_id": prev["exchange_id"]}
        refuse([f"V-01: exchange_id {prev['exchange_id']} was already imported with different content"])
    stored = (Path(run_dir) / target["file"]).read_bytes()
    if file_sha256(stored) != target["file_sha256"]:
        refuse([f"the exported pending list {target['file']} changed after export"])
    pending = json.loads(stored.decode("utf-8"))
    mode = ctx.config.get("evaluation_mode") or "DEVELOPMENT"
    conf = {k: score_of(v) for k, v in _confirmed(imports, step).items()}
    seen = set()
    for imp in imports:
        if imp["step"] == step:
            seen |= {(r["item_hash"], r.get("dimension")) for r in imp["records"] if r.get("neutral_confirmation")}
    if independent:
        problems = validate_aggregate_response(step, pending, target["file_sha256"], resp, run_mode=mode,
                                               config=ctx.config, confirmed=conf)
    else:
        problems = validate_response(step, pending, target["file_sha256"], resp, run_mode=mode, confirmed=conf,
                                     neutral_seen=seen)
    if problems:
        refuse(problems)
    d = Path(run_dir) / EXCHANGE_DIR / "imported"
    d.mkdir(parents=True, exist_ok=True)
    (d / f"{resp['exchange_id']}.json").write_bytes(raw)
    rec = {"exchange_id": resp["exchange_id"], "step": step, "file": f"{EXCHANGE_DIR}/imported/{resp['exchange_id']}.json",
           "file_sha256": sha, "responds_to": rt, "imported_at": now, "imported_by": imported_by,
           "evaluation_mode": resp["evaluation_mode"], "contains_simulated": resp["contains_simulated"],
           "rater_group_id": resp["rater_group_id"], "presentation": resp.get("presentation"),
           "records": resp["records"]}
    if independent:  # the aggregation record travels with the import (statistics, policy, approval)
        rec.update(case_id=resp["case_id"], run_id=resp["run_id"], condition=resp["condition"],
                   rating_mode=rating_input.MODE_ID, aggregation=resp["aggregation"],
                   release_policy=resp["release_policy"], disagreement_policy=resp["disagreement_policy"],
                   approval=resp["approval"], schema_version=resp["schema_version"])
        if resp["approval"]["status"] == "approved":
            rec["approval_basis"] = "approval_block_in_file"
        else:  # the importing researcher's act is the approval (option A); stamped from the import record
            rec["approval"] = {"status": "approved", "approved_by": imported_by, "approved_at": now,
                               "approval_ref": rating_input.release_policy(ctx.config).get("approval_ref")}
            rec["approval_basis"] = "researcher_import_record"
            rec["website_approval_block"] = resp["approval"]
    lab = simulation_label(resp)
    if lab:  # RD-R3-M2-IMPL-20261204: additive, derived from the response; absent for a person's file
        rec["simulation"] = lab
    hv.put(HUMAN_KEY, {"imports": imports + [rec]})
    confirmed = sum(1 for r in resp["records"] if is_usable(r))
    ctx.log.event("user_rating_imported", stage=f"step{step}", agent_id=None, status="recorded",
                  details={"exchange_id": rec["exchange_id"], "responds_to": rt.get("exchange_id"), "file_sha256": sha,
                           "confirmed": confirmed, "waiting": len(resp["records"]) - confirmed,
                           "neutral_confirmations": sum(1 for r in resp["records"] if r.get("neutral_confirmation")),
                           **({"rating_mode": rating_input.MODE_ID, "approved_by": rec["approval"]["approved_by"],
                               "approval_basis": rec["approval_basis"],
                               "release_policy": resp["release_policy"]} if independent else {}),
                           "contains_simulated": resp["contains_simulated"], "rater_group_id": resp["rater_group_id"],
                           "imported_by": imported_by,
                           **({"simulation": lab} if lab else {}),
                           "note": ("independent participant ratings, arithmetic mean approved by the researcher; not a "
                                    "group consensus, not a MAS human review" if independent else
                                    "user consensus entered and confirmed by the researcher (R09); not a MAS human review")})
    return {"status": "imported", "exchange_id": rec["exchange_id"], "step": step, "confirmed": confirmed,
            "waiting": len(resp["records"]) - confirmed, "contains_simulated": resp["contains_simulated"]}


def simulate_file(ctx, run_dir, step: int, seed: int, now: str, generator: str = GENERATOR_ID) -> dict:
    """DEVELOPMENT (A7): write a SIMULATED_USER_CONSENSUS response to this run's latest unanswered pending list."""
    from pathlib import Path

    from . import ENGINE_VERSION
    if ctx.config.get("evaluation_mode") != "DEVELOPMENT":
        raise ConsensusError("simulated consensus is for DEVELOPMENT runs only (FORMAL refuses simulated ratings, R09)")
    hv = ctx.memory.view("human")
    exp = _exports(hv)
    answered = {imp["responds_to"]["exchange_id"] for imp in _imports(hv)}
    open_ = [e for e in exp["exports"] if e["step"] == step and e["exchange_id"] not in answered]
    if not open_:
        raise ConsensusError(f"no unanswered step-{step} pending list in this run")
    target = open_[-1]
    stored = (Path(run_dir) / target["file"]).read_bytes()
    pending = json.loads(stored.decode("utf-8"))
    conf = {k: score_of(v) for k, v in _confirmed(_imports(hv), step).items()}
    xid = f"XSIM-0{2 if step == 5 else 4}-{target['exchange_id']}"
    if rating_input.is_independent(ctx.config):  # 0.31.0: synthetic independent participant ratings
        generator = GENERATOR_INDEP_ID
        doc = simulate_aggregate_response(step, pending, target["file_sha256"], seed=seed, exchange_id=xid,
                                          created_at=now, confirmed=conf, config=ctx.config,
                                          confirmed_full=_confirmed(_imports(hv), step),
                                          source_versions={"system": "smpf_mas_engine", "system_version": ENGINE_VERSION})
    else:
        doc = simulate_response(step, pending, target["file_sha256"], seed=seed, exchange_id=xid, created_at=now,
                                confirmed=conf, source_versions={"system": "smpf_mas_engine",
                                                                 "system_version": ENGINE_VERSION},
                                generator=generator)
    d = Path(run_dir) / EXCHANGE_DIR / "simulated"
    d.mkdir(parents=True, exist_ok=True)
    out = d / f"{xid}.json"
    out.write_bytes(dump(doc))
    ctx.log.event("simulated_user_consensus_written", stage=f"step{step}", agent_id=None, status="written",
                  details={"generator": generator, "seed": seed, "file": str(out.relative_to(run_dir)),
                           "responds_to": target["exchange_id"],
                           "note": "SIMULATED_USER_CONSENSUS: development test values, not a user consensus"
                                   + (f"; {SIMULATION_NOTICE_EN}" if generator == GENERATOR_M2_ID else "")})
    return {"file": str(out), "exchange_id": xid, "responds_to": target["exchange_id"], "generator": generator}


def k_records(view, needs: list) -> list:
    """Step 5 values for the calculation: one importance record per UR whose CURRENT text has a confirmed consensus."""
    st = state(view, 5, step_items(5, needs))
    out = []
    for nid, rec in st["records"].items():
        if "approved_score" in rec:  # independent participant mean (0.31.0): decimal, exact value + statistics kept
            r = {"need_id": nid, "provenance": rating_input.PROVENANCE, "rater_role": "independent_participants",
                 "rated_at": rec.get("approved_at") or rec.get("exchange_approved_at"), "score_source": rating_input.PROVENANCE,
                 "source_or_protocol": (f"independent participant mean {rec['exchange_id']} (item {rec['item_hash'][:12]}; "
                                        "arithmetic mean, not a consensus)"),
                 "item_version": rec["item_version"], "item_hash": rec["item_hash"], "source_exchange": rec["exchange_id"],
                 "case_id": rec["case_id"], "run_id": rec["run_id"], "condition": rec["condition"],
                 **rating_input.approved_record_view(rec)}
            if rec["contains_simulated"]:
                r.update(simulated=True, source_or_protocol="SIMULATED_PARTICIPANT_RATINGS " + r["source_or_protocol"]
                         + " (development only)")
            out.append(r)
            continue
        r = {"need_id": nid, "score": rec["consensus_score"], "provenance": PROVENANCE,
             "source_or_protocol": f"user consensus {rec['exchange_id']} (R09; item {rec['item_hash'][:12]})",
             "rater_role": "user_consensus_group", "rated_at": rec["confirmed_at"], "score_source": PROVENANCE}
        if rec["contains_simulated"]:
            r.update(simulated=True, source_or_protocol=f"SIMULATED_USER_CONSENSUS {rec['exchange_id']} "
                                                         f"(development only; item {rec['item_hash'][:12]})")
        out.append(r)
    return out


def k_ready(ctx, run_dir, needs: list, now: str) -> list:
    """Step 8 waits for every active UR's consensus k (A3: DRs and relations may form before). Raises ConsensusWaiting."""
    items = step_items(5, needs)
    exp = ensure_export(ctx, run_dir, 5, items, now)
    v = ctx.memory.view("deterministic_calculator")
    st = state(v, 5, items)
    if not st["complete"]:
        raise ConsensusWaiting({"step": 5, "missing": st["missing"], "export": exp and exp["file"],
                                "exchange_id": exp and exp["exchange_id"]})
    return k_records(v, needs)


def soc_stage(ctx, run_dir, needs: list, reqs: list, now: str) -> dict:
    """Step 10 (R3): no AI rating. The SOC evaluator's R3 role is the legal import of the users' consensus scores; it
    is done here deterministically (the same code for A and B1). Writes stage3/soc from the confirmed consensus for
    every active DR x dimension, or raises ConsensusWaiting."""
    items = step_items(10, needs, reqs)
    exp = ensure_export(ctx, run_dir, 10, items, now)
    v = ctx.memory.view(ACTOR)
    st = state(v, 10, items)
    if not st["complete"]:
        raise ConsensusWaiting({"step": 10, "missing": st["missing"], "export": exp and exp["file"],
                                "exchange_id": exp and exp["exchange_id"]})
    assessments = []
    for it in items:
        assessments.append({"case_id": ctx.case_id, "requirement_id": it["id"],
                            "ratings": {d: st["values"][(it["id"], d)] for d in DIMENSIONS},
                            "evidence_ids": list(it["src"].get("evidence_ids") or []), "status": "proposed"})
    srcs = sorted({r["exchange_id"] for r in st["records"].values()})
    # engine 0.20.1 (R3 C): the exchange IDs carry hash digits that can read as a long digit sequence in the outbound
    # identifier check, which then blocks the G3 semantic QC packet; they stay in the log event and the rating records
    indep = rating_input.is_independent(ctx.config)
    note = (f"R3 (R09): ratings are the users' consensus scores imported from {len(srcs)} consensus file(s) (exchange "
            "IDs in the execution log), entered and confirmed by the researcher; no AI candidate. Status 'proposed' is "
            "the schema's only non-approved value.")
    if indep:
        note = (f"Ratings are the participants' independent arithmetic means (decimals kept exactly; not a group "
                f"consensus) imported from {len(srcs)} aggregate file(s) and approved by the researcher; no AI "
                "candidate. Status 'proposed' is the schema's only non-approved value.")
    if st["simulated"]:
        note = ("SIMULATED_PARTICIPANT_RATINGS" if indep else "SIMULATED_USER_CONSENSUS") + " (development only): " + note
    env = {"case_id": ctx.case_id, "assessments": assessments, "uncertainties": [note], "conflicts": [],
           "status": "proposed"}
    ver = v.put("stage3/soc", env)
    ctx.log.event("independent_ratings_applied" if indep else "user_consensus_applied", stage="stage3",
                  agent_id=ACTOR, status="ok",
                  details={"step": 10, "ref": f"stage3/soc@v{ver}", "sources": srcs, "simulated": st["simulated"],
                           "implemented_as": "deterministic import (SOC evaluator R3 role), same for A and B1"})
    return env


def soc_used_records(view, needs: list, reqs: list) -> list:
    """Independent-mean Step 10 values as the flat records `rating_input.input_problems` checks and the calculation
    step reads the exact values from: one per DR x dimension whose CURRENT text has an approved rating."""
    items = step_items(10, needs, reqs)
    st = state(view, 10, items)
    out = []
    for key, rec in st["records"].items():
        rid, dim = key
        if "approved_score" not in rec:
            continue
        out.append({"id": rid, "dimension": dim, "provenance": rating_input.PROVENANCE, "item_version": rec["item_version"],
                    "item_hash": rec["item_hash"], "source_exchange": rec["exchange_id"], "case_id": rec["case_id"],
                    "run_id": rec["run_id"], "condition": rec["condition"], **rating_input.approved_record_view(rec)})
    return out


def soc_ratings_exact(view, needs: list, reqs: list) -> dict:
    """{requirement_id: {dimension: 'num/den'}} of the independent-mean Step 10 values (exact, unrounded)."""
    out: dict = {}
    for r in soc_used_records(view, needs, reqs):
        out.setdefault(r["id"], {})[r["dimension"]] = r["score_exact"]
    return out
