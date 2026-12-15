#!/usr/bin/env python3
"""Add the researcher's B1 development-test release of the AI smart-AC case to the restricted approval registry.

WHY THIS IS A SCRIPT FOR THE RESEARCHER TO RUN: the registry's own note says an approval entry is added only by the
researcher ("the development side never adds an entry"). The existing entry APR-DEV-AC-20261215-01 covers condition A
only ("no B1"). A B1 package of the same real case needs its own entry. This script writes that one entry, quoting the
researcher's own instruction verbatim; the researcher runs it, so the entry is the researcher's act, not mine.

Dry run by default (prints what would be added and checks the entry with the engine's own validator);
`--apply` writes the file. Idempotent: an existing APR-DEV-AC-20261215-02 is left alone.

The entry copies the case facts (bundle hash, input hash, evidence count, provenance, answers record) from the existing
A entry of the SAME case, so nothing about the data changes; only the scope differs (condition B1, DEVELOPMENT, not formal).
No evidence text is read or printed.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

REG_REL = "configs/isolation/restricted_real_case_approvals.v1.json"
A_ID = "APR-DEV-AC-20261215-01"
B_ID = "APR-DEV-AC-20261215-02"
QUOTE = (
    "使用最新0.37.0開發版本及B組專用設定檔 r3_dev_b1_ac_20261215.json，建立智慧冷氣B組測試套件。\n"
    "使用與A組相同的智慧冷氣原始案例資料及共同計算規則。\n"
    "開發測試的Step 5及Step 10仍採程式自動模擬五位使用者評分，沿用固定隨機種子20261215。\n"
    "完成後提供B組測試環境、版本、規則配置及準備結果，等待研究者確認後再執行完整案例測試。\n"
    "本次不新增研究機制、不修改計算公式、不擴大檢核標準、不重複已通過的測試、不重新執行A組。"
)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--root", required=True, help="repository (worktree) root that holds the registry")
    ap.add_argument("--apply", action="store_true", help="write the entry (default: dry run)")
    a = ap.parse_args(argv)
    root = Path(a.root).resolve()
    sys.path.insert(0, str(root))
    from smpf_mas.isolation import real_case_approval as rca  # the engine's own validator

    path = root / REG_REL
    raw = path.read_text(encoding="utf-8")
    doc = json.loads(raw)
    ents = doc["approvals"]
    if any(e.get("approval_id") == B_ID for e in ents):
        print(f"already registered: {B_ID} (nothing to do)")
        return 0
    src = [e for e in ents if e.get("approval_id") == A_ID]
    if len(src) != 1:
        print(f"ABORT: the A entry {A_ID} must exist exactly once (found {len(src)})")
        return 2
    e = copy.deepcopy(src[0])
    tz = timezone(timedelta(hours=8))
    e["approval_id"] = B_ID
    e["decision_id"] = "RD-R3-DEV3-AC-B1-20261215"
    e["approved_at"] = datetime.now(tz).replace(microsecond=0).isoformat()
    e["authorization_quote"] = QUOTE
    e["authorization_quote_sha256"] = hashlib.sha256(QUOTE.encode("utf-8")).hexdigest()
    e["scope"] = {
        "evaluation_mode": "DEVELOPMENT",
        "purpose": ("development test of condition B1 (B package, then the full-case development test only after the "
                    "researcher confirms; no A rerun, no formal run)"),
        "conditions": ["B1"],
        "external_ai_processing": "claude_code_subagents_only",
        "not_formal": True,
    }
    e["revoked"] = False
    problems = rca.entry_problems(e, conditions=("B1",), base=root)
    print("approval_id        ", e["approval_id"])
    print("case_id            ", e["case_id"])
    print("conditions         ", e["scope"]["conditions"], "| mode", e["scope"]["evaluation_mode"], "| not_formal", e["scope"]["not_formal"])
    print("bundle_sha256      ", e["bundle_sha256"])
    print("input_hash_expected", e["input_hash_expected"])
    print("evidence_count     ", e["evidence_count"])
    print("quote_sha256       ", e["authorization_quote_sha256"])
    print("answers_ref.sha256 ", e["answers_ref"]["sha256"])
    print("engine validator   ", "OK" if not problems else "PROBLEMS: " + "; ".join(problems))
    if problems:
        return 1
    ents.append(e)
    new = json.dumps(doc, ensure_ascii=False, indent=2) + "\n"
    if not a.apply:
        print("dry run only; add --apply to write.")
        return 0
    path.write_text(new, encoding="utf-8")
    print(f"written: {REG_REL} (now {len(ents)} entries). Commit it before building the B package.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
