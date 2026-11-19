"""Derive the form-only Scenario A intake from a confirmed form + attachments intake (CSI-0.1 Phase 5, 2026-11-18).

Why a derivation: the original Google Form CSV and the attachment files of the simulated case TEST_G_INTERVIEW15 are
no longer on disk; the confirmed intake (bundle + manifest + summary) is. Scenario A must use the SAME form
submission without attachments, so this tool REMOVES everything that came from the attachments and changes nothing
that came from the form:

  removed  original_evidence (all items), methods_sources.sources, users_samples.participants,
           intake_provenance.source_sha256, the attachment / evidence parts of the manifest and summary
  kept     background_scope, users_samples.population / reported count, methods_sources.methods,
           contexts_behaviors, pain_points_need_clues, need_importance, integrity_authorization (verbatim)
  added    nothing to the content; only provenance (derived_from: source bundle / manifest / confirmation hashes)

The derived intake is NOT confirmed: the researcher reviews and confirms it with
`python -m smpf_mas intake confirm --case <case> --workspace <out workspace> ...` (Claude never confirms an intake).
Read-only on the source folder. Usage:
  python -B tools/derive_form_only_scenario.py --source data/intake/TEST_G_INTERVIEW15 \
      --out-workspace data/intake_scenarios/A_FORM_ONLY
"""
from __future__ import annotations

import argparse
import copy
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from smpf_mas.intake.common import canonical_sha256, sha256_file  # noqa: E402
from smpf_mas.schema import validate_named  # noqa: E402
from smpf_mas.util import now_iso  # noqa: E402

NOTE = ("Scenario A (form only): derived from the confirmed form + attachments intake by removing every "
        "attachment-derived item; the form-derived modules are unchanged; nothing was added")


def _read(p: Path) -> dict:
    return json.loads(p.read_text(encoding="utf-8"))


def _write(p: Path, obj) -> None:
    p.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")


def derive(src: Path, out_ws: Path) -> dict:
    case = src.name
    f = {k: src / f"{case}.{k}.json" for k in ("bundle", "intake_manifest", "intake_summary", "research_intake",
                                               "intake_confirmation")}
    for k, p in f.items():
        if not p.is_file():
            raise SystemExit(f"missing {p}")
    b, m, s, ri, conf = (_read(f[k]) for k in ("bundle", "intake_manifest", "intake_summary", "research_intake",
                                               "intake_confirmation"))
    src_hash = {"bundle_sha256": sha256_file(f["bundle"]), "manifest_sha256": m["manifest_sha256"],
                "confirmation_record_sha256": conf.get("record_sha256"), "confirmed_by_role": conf.get("reviewer_role"),
                "confirmed_at": conf.get("confirmed_at")}
    if conf.get("bundle_sha256") != src_hash["bundle_sha256"]:
        raise SystemExit("source bundle differs from its confirmation record; refusing to derive from it")

    # ---- bundle: remove attachment-derived content only
    a = copy.deepcopy(b)
    removed = {"original_evidence": len(a["original_evidence"]), "sources": len(a["methods_sources"]["sources"]),
               "participants": len(a["users_samples"].get("participants") or [])}
    a["original_evidence"] = []
    a["methods_sources"]["sources"] = []
    a["users_samples"]["participants"] = []
    a["bundle_version"] = a["bundle_version"] + "+scenarioA-form-only"
    prov = dict(a["intake_provenance"])
    prov["source_sha256"] = {}
    prov["scenario"] = {"id": "A_form_only", "note": NOTE, "derived_from": src_hash, "removed_counts": removed,
                        "derived_at": now_iso(), "derived_by": "tools/derive_form_only_scenario.py (not a confirmation)"}
    a["intake_provenance"] = prov
    errs = validate_named("standardized_research_bundle", a)
    if errs:
        raise SystemExit(f"derived bundle invalid: {errs}")
    for k in ("background_scope", "contexts_behaviors", "pain_points_need_clues", "need_importance",
              "integrity_authorization"):
        assert a[k] == b[k], k  # the form-derived modules are verbatim
    out = out_ws / case
    out.mkdir(parents=True, exist_ok=True)
    bp = out / f"{case}.bundle.json"
    _write(bp, a)

    # ---- research_intake: the same form answers, no attachment list
    ri2 = copy.deepcopy(ri)
    ri2["attachments"] = []
    _write(out / f"{case}.research_intake.json", ri2)

    # ---- manifest
    m2 = copy.deepcopy(m)
    m2.pop("manifest_sha256", None)
    m2["sources"], m2["evidence_index"] = [], []
    m2["exclusions"], m2["needs_review_segments"] = [], []
    m2["attachment_manifest_sha256"] = None
    m2["counts"] = {k: 0 for k in m2.get("counts", {})}
    m2["bundle"] = dict(m2["bundle"], sha256=sha256_file(bp), path=bp.name) if isinstance(m2.get("bundle"), dict) \
        else {"sha256": sha256_file(bp), "path": bp.name}
    m2["scenario"] = prov["scenario"]
    m2["manifest_sha256"] = canonical_sha256(m2)
    _write(out / f"{case}.intake_manifest.json", m2)

    # ---- summary (what the researcher reviews before confirming)
    s2 = copy.deepcopy(s)
    s2["generated_at"] = now_iso()
    s2["traceability"] = {"status": "pass", "evidence_checked": 0, "broken": []}
    s2["evidence"] = {k: 0 for k in s2.get("evidence", {})}
    s2["participants"] = dict(s2.get("participants", {}), in_evidence=0, ids=[])
    s2["attachments"] = {"registered": 0, "parsed": 0, "form_refs": (s2.get("attachments") or {}).get("form_refs"),
                         "form_refs_unresolved": 0, "received": [],
                         "note": "Scenario A: attachments deliberately left out (form-only input)"}
    findings = [
        {"code": "FORM_ONLY_NO_ATTACHMENTS", "level": "warning", "what": "本情境只使用 Google 表單內容，沒有研究附件",
         "fix": "情境 A 設計如此；附件為選填"},
        {"code": "NO_EVIDENCE_INCLUDED", "level": "warning", "what": "沒有任何受訪者原始證據進入資料包",
         "fix": "Stage 1／G1 依原規則處理證據不足；系統不得補造需求或引文"},
        {"code": "PARTICIPANT_COUNT_MISMATCH", "level": "warning", "where": "表單回報 15 人／證據涵蓋 0 人",
         "what": "表單回報的受訪人數與證據中的人數不同", "fix": "情境 A 不含逐字稿，屬預期差異"},
        {"code": "SCENARIO_DERIVED_INTAKE", "level": "warning",
         "what": "此資料包由已確認的表單＋附件匯入衍生（只移除附件內容，未新增任何內容）",
         "fix": "研究者核對後以 intake confirm 確認"}]
    s2["findings"] = findings
    s2["validation"] = {"status": "pass_with_warnings", "blocking": 0, "warnings": len(findings)}
    s2["ready_to_confirm"] = True
    s2["needs_warning_acknowledgement"] = True
    s2["identity"] = {"bundle_sha256": sha256_file(bp), "manifest_sha256": m2["manifest_sha256"],
                      "engine_input_hash": None}
    s2["scenario"] = prov["scenario"]
    s2["next_step"] = ("研究者核對後確認：python -m smpf_mas intake confirm --case " + case + " --workspace "
                       + str(out_ws) + " --reviewer-id <代號> --reviewer-role <角色> --acknowledge-warnings")
    _write(out / f"{case}.intake_summary.json", s2)
    return {"case_id": case, "out_dir": str(out), "bundle_sha256": sha256_file(bp),
            "manifest_sha256": m2["manifest_sha256"], "removed": removed, "derived_from": src_hash}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", required=True)
    ap.add_argument("--out-workspace", required=True)
    a = ap.parse_args()
    print(json.dumps(derive(Path(a.source), Path(a.out_workspace)), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
