"""Independent-participant rating input for Step 5 (UR importance k) and Step 10 (SOC), mode `independent_mean_v1`.

Engine 0.31.0 (researcher revision of D03 / Step 5 / Step 10, 2026-12-12; exchange format R3-ext-0.4-draft, NOT FROZEN).

The revised formal experiment replaces the group-consensus integer rating by independent ratings: each of the same
target users rates every item of BOTH anonymised conditions on a separate evaluation website. The website aggregates
and the researcher approves the aggregate; the engine imports it per condition. Rules implemented here (pure
functions, no run state):

* Step 5: arithmetic mean of the participants' integer 1-5 ratings per UR. Step 10: arithmetic mean of the integer
  1-7 ratings per DR and SOC dimension, separately. A mean may be a decimal; it is carried EXACTLY (integer sum and
  valid count; a Fraction) and never rounded. The calculator receives the float of that exact value.
* A mean is NEVER described as a group consensus, and nothing here generates, recommends or substitutes a rating.
* Missing and unable-to-judge are explicit states; they are excluded from the mean, never 0, never AI-filled.
* Release: an item is usable only with at least `min_valid_responses` valid ratings. The proposed value is five;
  the final threshold, the disagreement threshold and the follow-up procedure are researcher policies, so the engine
  carries the proposal labelled PROPOSED_PENDING_RESEARCHER_APPROVAL and a FORMAL run refuses anything not approved
  (`rating_release_policy.status == RESEARCHER_APPROVED`). The engine invents no disagreement threshold: the sample
  standard deviation, range and counts are recorded and reported, and a flag exists only if the researcher's config
  supplies criteria.
* Both conditions use exactly this code (the same function validates A's and B1's rating input).

Nothing here touches a formula; the pinned calculator is used through `scoring.decimal_inputs_calculator()`.
"""
from __future__ import annotations

import math
import re
from fractions import Fraction

MODE_ID = "independent_mean_v1"
PROVENANCE = "independent_participant_mean"
SCHEMA_VERSION = "R3-ext-0.4-draft"
STAGE_OF_STEP = {5: "step5_ur_importance", 10: "step10_soc"}
SCALE = {5: (1, 5), 10: (1, 7)}
STATES = ("rated", "missing", "unable_to_judge")
RATER_CODE = re.compile(r"^P\d{2,3}$")
POLICY_PROPOSED = "PROPOSED_PENDING_RESEARCHER_APPROVAL"
POLICY_APPROVED = "RESEARCHER_APPROVED"
PROPOSED_MIN_VALID = 5          # the researcher's proposal (task statement §6); not a decision
EXACT_TOL = 1e-9                # a JSON number against its exact fraction (decimal text round trip)
SD_TOL = 1e-9
LABEL_ZH = ("獨立評分的算術平均（不是群體共識）：每位目標使用者獨立評分，網站彙整、研究者核准；缺漏與無法判斷不算 0、"
            "不由 AI 補值。")


class RatingInputError(ValueError):
    pass


def is_independent(config: dict | None) -> bool:
    return (config or {}).get("rating_input_mode") == MODE_ID


def release_policy(config: dict | None) -> dict:
    """The run's release policy: the config's record, or the PROPOSED default (five valid ratings per item) that a
    FORMAL run refuses until the researcher approves it."""
    p = dict((config or {}).get("rating_release_policy") or {})
    return {"min_valid_responses": p.get("min_valid_responses", PROPOSED_MIN_VALID),
            "status": p.get("status", POLICY_PROPOSED), "approval_ref": p.get("approval_ref"),
            "disagreement_criteria": p.get("disagreement_criteria"),
            "expected_raters": p.get("expected_raters", p.get("min_valid_responses", PROPOSED_MIN_VALID))}


def policy_problem(config: dict | None, mode: str) -> str | None:
    p = release_policy(config)
    if isinstance(p["min_valid_responses"], bool) or not isinstance(p["min_valid_responses"], int) \
            or p["min_valid_responses"] < 1:
        return "rating_release_policy.min_valid_responses must be an integer >= 1"
    if mode == "FORMAL" and p["status"] != POLICY_APPROVED:
        return ("FORMAL: the release threshold, disagreement threshold and follow-up procedure are researcher "
                "policies; rating_release_policy.status must be RESEARCHER_APPROVED with an approval_ref "
                "(the engine does not invent or finalise them)")
    if mode == "FORMAL" and not p.get("approval_ref"):
        return "FORMAL: rating_release_policy.approval_ref (the researcher's decision id) is required"
    return None


def exact_stats(ratings: list, low: int, high: int) -> dict:
    """Statistics of one item from the individual entries [{'state', 'rating'}]: exact sum / n / mean, sample SD
    (n - 1), min, max and the three counts. n_valid = rated entries only."""
    valid = []
    n_missing = n_unable = 0
    for e in ratings:
        st = e["state"]
        if st == "rated":
            v = e["rating"]
            if isinstance(v, bool) or not isinstance(v, int) or not low <= v <= high:
                raise RatingInputError(f"rating {v!r} is not an integer {low}-{high}")
            valid.append(v)
        elif st == "missing":
            n_missing += 1
        elif st == "unable_to_judge":
            n_unable += 1
        else:
            raise RatingInputError(f"unknown rating state {st!r}")
    n = len(valid)
    out = {"n_valid": n, "n_missing": n_missing, "n_unable_to_judge": n_unable, "sum_valid": sum(valid) if n else None,
           "mean_exact": Fraction(sum(valid), n) if n else None, "min": min(valid) if n else None,
           "max": max(valid) if n else None, "sd_sample": None}
    if n:
        out["mean"] = float(out["mean_exact"])
    if n >= 2:
        m = out["mean_exact"]
        var = sum((Fraction(v) - m) ** 2 for v in valid) / (n - 1)
        out["sd_sample"] = math.sqrt(float(var))
    return out


def exact_text(frac: Fraction | None) -> str | None:
    return None if frac is None else (str(frac.numerator) if frac.denominator == 1 else f"{frac.numerator}/{frac.denominator}")


def parse_exact(text) -> Fraction | None:
    if text is None:
        return None
    a, _, b = str(text).partition("/")
    return Fraction(int(a), int(b or 1))


def check_record(step: int, rec: dict, policy: dict, expected_raters: int, rater_codes: list | None) -> list[str]:
    """Cross-field rules of ONE aggregate record (schema shape already checked). Empty list = acceptable."""
    low, high = SCALE[step]
    cell = rec.get("need_id") if step == 5 else (rec.get("requirement_id"), rec.get("dimension"))
    out = []
    st = rec["rating_status"]
    nv, nm, nu, ne = rec["n_valid"], rec["n_missing"], rec["n_unable_to_judge"], rec["n_expected"]
    if ne != expected_raters:
        out.append(f"V-33: {cell} n_expected {ne} differs from the file's aggregation.expected_raters {expected_raters}")
    if nv + nm + nu != ne:
        out.append(f"V-33: {cell} n_valid + n_missing + n_unable_to_judge = {nv + nm + nu}, not n_expected {ne}")
    ind = rec.get("individual_ratings")
    if ind is not None:
        if len(ind) != ne:
            out.append(f"V-33: {cell} individual_ratings has {len(ind)} entries, n_expected is {ne}")
        codes = [e["rater_code"] for e in ind]
        if len(set(codes)) != len(codes):
            out.append(f"V-33: {cell} individual_ratings repeats a rater_code")
        if rater_codes is not None and sorted(codes) != sorted(rater_codes):
            out.append(f"V-33: {cell} individual_ratings rater codes differ from aggregation.rater_codes")
        for e in ind:
            if (e["state"] == "rated") != (e["rating"] is not None):
                out.append(f"V-34: {cell} {e['rater_code']}: a rated entry needs a rating and a missing / "
                           "unable-to-judge entry must have none (never 0)")
    if st == "approved":
        if nv < policy["min_valid_responses"]:
            out.append(f"V-32: {cell} is approved with {nv} valid ratings; the release threshold is "
                       f"{policy['min_valid_responses']} ({policy['status']})")
        if nv == 0 or rec.get("approved_score") is None or rec.get("sum_valid") is None:
            out.append(f"V-31: {cell} approved needs approved_score, sum_valid and n_valid >= 1")
            return out
        if not low * nv <= rec["sum_valid"] <= high * nv:
            out.append(f"V-31: {cell} sum_valid {rec['sum_valid']} is impossible for {nv} ratings of {low}-{high}")
        exact = Fraction(rec["sum_valid"], nv)
        if abs(float(exact) - rec["approved_score"]) > EXACT_TOL:
            out.append(f"V-31: {cell} approved_score {rec['approved_score']} is not the arithmetic mean "
                       f"{exact_text(exact)} of sum_valid / n_valid (no rounding, no other aggregation)")
        if not low <= rec["approved_score"] <= high:
            out.append(f"V-31: {cell} approved_score {rec['approved_score']} outside {low}-{high}")
        if rec.get("min") is None or rec.get("max") is None or not (rec["min"] <= exact <= rec["max"]):
            out.append(f"V-31: {cell} min / max do not bracket the mean")
        if nv >= 2 and rec.get("sd_sample") is None:
            out.append(f"V-31: {cell} sample SD is required with {nv} valid ratings")
        if nv == 1 and rec.get("sd_sample") is not None:
            out.append(f"V-31: {cell} sample SD is undefined for one valid rating")
        if rec.get("min") is not None and rec["min"] == rec.get("max") and rec.get("sd_sample") not in (None, 0, 0.0):
            out.append(f"V-31: {cell} SD must be 0 when min equals max")
    else:  # insufficient_responses / waiting_user_rating: nothing may enter a calculation
        if rec.get("approved_score") is not None:
            out.append(f"V-32: {cell} is {st} but carries an approved_score; a value below the release condition "
                       "is never used (and never filled)")
        if st == "insufficient_responses" and nv >= policy["min_valid_responses"]:
            out.append(f"V-32: {cell} is insufficient_responses although {nv} >= {policy['min_valid_responses']} valid")
    if ind is not None and not out:
        try:
            s = exact_stats([{"state": e["state"], "rating": e["rating"]} for e in ind], low, high)
        except RatingInputError as exc:
            out.append(f"V-34: {cell} {exc}")
            return out
        if (s["n_valid"], s["n_missing"], s["n_unable_to_judge"]) != (nv, nm, nu):
            out.append(f"V-33: {cell} counts do not match the individual ratings")
        elif nv:
            if st == "approved" and s["sum_valid"] != rec["sum_valid"]:
                out.append(f"V-33: {cell} sum_valid {rec['sum_valid']} differs from the individual ratings ({s['sum_valid']})")
            if (s["min"], s["max"]) != (rec.get("min"), rec.get("max")):
                out.append(f"V-33: {cell} min / max differ from the individual ratings")
            if s["sd_sample"] is not None and rec.get("sd_sample") is not None \
                    and abs(s["sd_sample"] - rec["sd_sample"]) > SD_TOL:
                out.append(f"V-33: {cell} sample SD {rec['sd_sample']} differs from the individual ratings "
                           f"({s['sd_sample']:.12f})")
    return out


def disagreement_flag(rec_stats: dict, criteria: dict | None):
    """None unless the RESEARCHER's config supplies criteria ({'max_sd': x} and / or {'max_range': y}); the engine
    invents no threshold."""
    if not criteria:
        return None
    sd, rng = rec_stats.get("sd_sample"), None
    if rec_stats.get("max") is not None and rec_stats.get("min") is not None:
        rng = rec_stats["max"] - rec_stats["min"]
    hit = []
    if criteria.get("max_sd") is not None and sd is not None and sd > criteria["max_sd"]:
        hit.append("sd")
    if criteria.get("max_range") is not None and rng is not None and rng > criteria["max_range"]:
        hit.append("range")
    return {"flagged": bool(hit), "by": hit}


def approved_record_view(rec: dict) -> dict:
    """What the run keeps for a usable record: score as float AND exact, with every statistic."""
    ex = Fraction(rec["sum_valid"], rec["n_valid"])
    return {"score": float(ex), "score_exact": exact_text(ex), "n_valid": rec["n_valid"],
            "n_missing": rec["n_missing"], "n_unable_to_judge": rec["n_unable_to_judge"],
            "n_expected": rec["n_expected"], "sd_sample": rec.get("sd_sample"), "min": rec.get("min"),
            "max": rec.get("max"), "sum_valid": rec["sum_valid"]}


def input_problems(step: int, used: list, config: dict | None, *, case_id: str, run_id: str, condition: str,
                   expected_ids: list, mode: str, include_missing: bool = True) -> list[dict]:
    """G2 (step 5) / G3 (step 10) rating-input validation, the SAME function for A's self-check and B1's gate.
    `used` = the stored usable records [{id, dimension|None, score, score_exact, n_valid, provenance, source_exchange,
    item_version, item_hash, case_id, run_id, condition}]. Returns [{code, item, message}] (empty = valid)."""
    low, high = SCALE[step]
    pol = release_policy(config)
    probs = []

    def add(code, item, msg):
        probs.append({"code": code, "item": item, "message": msg})
    pp = policy_problem(config, mode)
    if pp:
        add("RATING_RELEASE_POLICY_NOT_APPROVED", "config", pp)
    dims = [None] if step == 5 else ["comprehensibility", "manageability", "meaningfulness"]
    used = [dict(r, id=r["id"] if "id" in r else r["need_id"]) for r in used]
    have = {(r["id"], r.get("dimension")): r for r in used}
    for iid in expected_ids if include_missing else []:
        for d in dims:
            if (iid, d) not in have:
                add("APPROVED_RATING_MISSING", iid if d is None else f"{iid}.{d}",
                    "no approved independent-mean rating for the current item text; the run waits "
                    "(never zero, an AI estimate or a filled value)")
    for (iid, d), r in have.items():
        item = iid if d is None else f"{iid}.{d}"
        if iid not in expected_ids:
            add("RATING_FOR_UNKNOWN_ITEM", item, "an approved rating names an item that is not in this run's set")
        if r.get("provenance") != PROVENANCE:
            add("RATING_SOURCE_NOT_INDEPENDENT_MEAN", item,
                f"provenance {r.get('provenance')!r}; this run accepts the participants' independent mean only")
        s = r.get("score")
        if isinstance(s, bool) or not isinstance(s, (int, float)) or not math.isfinite(s) or not low <= s <= high:
            add("RATING_OUT_OF_RANGE", item, f"score {s!r} is not a number in {low}-{high}")
        if (r.get("n_valid") or 0) < pol["min_valid_responses"]:
            add("RATING_BELOW_RELEASE_THRESHOLD", item,
                f"{r.get('n_valid')} valid ratings; release threshold {pol['min_valid_responses']}")
        ex = parse_exact(r.get("score_exact")) if r.get("score_exact") is not None else None
        if ex is None or (isinstance(s, (int, float)) and abs(float(ex) - s) > EXACT_TOL):
            add("RATING_PRECISION_LOST", item, "the stored score differs from its exact value (a rounded mean?)")
        for key, want in (("case_id", case_id), ("run_id", run_id), ("condition", condition)):
            if r.get(key) != want:
                add("RATING_PROVENANCE_MISMATCH", item, f"{key} {r.get(key)!r} is not this run's {want!r}")
        if not r.get("item_version") or not r.get("item_hash"):
            add("RATING_VERSION_MISSING", item, "item version / hash missing on the stored rating")
    return probs


# ---- wording of the deliverables (xlsx / pdf / X05 note) for a run with independent participant ratings. A mean is
# never called a consensus (researcher instruction 2026-12-12).
SOURCE_SENTENCE_ZH = ("Step 5 重要度 k 與 Step 10 SOC 為目標使用者各自獨立評分後的算術平均（不是共識），經研究者核准後匯入；"
                      "沒有 AI 候選、代填或跨組值；缺漏與無法判斷不算 0")
SIM_LABEL_ZH = "SIMULATED_PARTICIPANT_RATINGS（開發產生器，不是使用者評分）"
SIM_NOTICE_ZH = ("模擬評分值僅限流程測試（purpose=workflow_testing_only，comparative_use_prohibited=true）："
                 "模擬排名不得用於推論方法比較效力")
WAITING_ZH = "等待評分"
SCORE_COL_ZH = "獨立評分平均"
K_COL_ZH = "k（獨立評分平均）"
RATING_STATUS_ZH = {"approved": "已核准（獨立評分平均）", "insufficient_responses": "有效評分不足（等待補評）"}
