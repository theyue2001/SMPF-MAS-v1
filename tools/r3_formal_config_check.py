"""Read-only pre-signing check of a FORMAL experiment config (the R4 proposal with the registered rating policy).

Writes nothing, signs nothing, starts nothing. It answers: if the researcher signs this file, does the engine accept
it as a FORMAL config with the registered independent-rating policy?

    python tools/r3_formal_config_check.py CONFIG.json [--base OTHER_CONFIG.json] [--registered-id RD-R3-...]

Checks (exit 0 only if all pass):
  1. the file validates against the run's config schema and the R3 / ranking / limit rules (workflow.validate_config);
  2. rating_input_mode is independent_mean_v1 and rating_release_policy is complete (min_valid_responses, expected_raters,
     status RESEARCHER_APPROVED, approval_ref = the registered decision id, no invented disagreement threshold), and the
     engine's FORMAL policy rule accepts it (rating_input.policy_problem);
  3. the approval_ref exists in docs/DECISION_REGISTER_SUPPLEMENT.md (the registered decision is there to be cited);
  4. "dry signing": an IN-MEMORY copy with only the four signing fields filled with obvious placeholders is accepted as a
     FORMAL config and counted as technically frozen - so signing fields are the only thing left for the researcher;
  5. (--base) the keys that differ from a reference config.

The placeholders exist in memory only; nothing resembling a signature is ever written.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from smpf_mas import evaluation_mode, rating_input, rules_r3, workflow  # noqa: E402

REGISTERED_ID = "RD-R3-RATING-POLICY-20261212"
SUPPLEMENT = ROOT / "docs" / "DECISION_REGISTER_SUPPLEMENT.md"
SIGNING_FIELDS = ("frozen", "formal_evaluation", "evaluation_mode", "technical_freeze")


def check(cfg: dict, registered_id: str = REGISTERED_ID, base: dict | None = None) -> dict:
    rep: dict = {"checks": {}, "ok": True}

    def put(name, ok, detail=None):
        rep["checks"][name] = {"ok": bool(ok), **({"detail": detail} if detail else {})}
        rep["ok"] = rep["ok"] and bool(ok)

    try:
        workflow.validate_config(cfg)
        put("schema_and_rules", True)
    except Exception as exc:  # noqa: BLE001 - report, never raise
        put("schema_and_rules", False, str(exc)[:400])
    pol = cfg.get("rating_release_policy") or {}
    problems = []
    if cfg.get("rating_input_mode") != rating_input.MODE_ID:
        problems.append(f"rating_input_mode must be {rating_input.MODE_ID}")
    for k in ("min_valid_responses", "expected_raters", "status", "approval_ref"):
        if pol.get(k) in (None, ""):
            problems.append(f"rating_release_policy.{k} is missing")
    if pol.get("status") != rating_input.POLICY_APPROVED:
        problems.append("rating_release_policy.status must be RESEARCHER_APPROVED")
    if pol.get("approval_ref") != registered_id:
        problems.append(f"rating_release_policy.approval_ref must be the registered decision {registered_id}")
    if pol.get("disagreement_criteria") is not None:
        problems.append("disagreement_criteria must be null: the registered policy sets no threshold")
    fp = rating_input.policy_problem(cfg, "FORMAL")
    if fp:
        problems.append(f"engine FORMAL policy rule: {fp}")
    put("registered_rating_policy", not problems, "; ".join(problems) or {
        "min_valid_responses": pol.get("min_valid_responses"), "expected_raters": pol.get("expected_raters"),
        "approval_ref": pol.get("approval_ref")})
    reg = SUPPLEMENT.is_file() and registered_id in SUPPLEMENT.read_text(encoding="utf-8")
    put("decision_is_registered", reg, f"{registered_id} {'found' if reg else 'NOT found'} in {SUPPLEMENT.name}")
    signed_like = dict(cfg, frozen=True, formal_evaluation=True, evaluation_mode="FORMAL",
                       technical_freeze={"decision_id": "DRY-SIGN-PLACEHOLDER", "approved_by": "DRY-SIGN-PLACEHOLDER",
                                         "approved_at": "0000-00-00"})
    try:
        workflow.validate_config(signed_like)
        r3p = rules_r3.config_problems(signed_like)
        frozen = evaluation_mode.technical_freeze(signed_like)["frozen"]
        put("dry_signing_is_enough", not r3p and frozen, "; ".join(r3p) or ("technical_freeze not recognised" if not frozen else
            f"signing fields to fill: {list(SIGNING_FIELDS)}"))
    except Exception as exc:  # noqa: BLE001
        put("dry_signing_is_enough", False, str(exc)[:400])
    rep["currently_signed"] = bool(cfg.get("frozen")) and cfg.get("evaluation_mode") == "FORMAL" and \
        evaluation_mode.technical_freeze(cfg)["frozen"]
    if base is not None:
        rep["differs_from_base"] = sorted(k for k in set(cfg) | set(base) if cfg.get(k) != base.get(k))
    return rep


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("config")
    ap.add_argument("--base")
    ap.add_argument("--registered-id", default=REGISTERED_ID)
    a = ap.parse_args(argv)
    cfg = json.loads(Path(a.config).read_text(encoding="utf-8"))
    base = json.loads(Path(a.base).read_text(encoding="utf-8")) if a.base else None
    rep = check(cfg, a.registered_id, base)
    print(json.dumps(rep, ensure_ascii=False, indent=2))
    return 0 if rep["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
