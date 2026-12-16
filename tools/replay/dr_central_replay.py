"""Replay of the central DR review presentation (engine 0.42.1) on the recorded G2 attempts of one run. Read-only, no LLM.

    python tools/replay/dr_central_replay.py <run_dir> <out_dir> [<g2_replay.json> [<variant> [<counterfactual>]]]

For each recorded G2 attempt it takes the open issues of the stored gate report and builds the DR cards of
smpf_mas.dr_review (a) for every recorded open issue (what a person would have been shown under 0.41.0), and (b) when a
g2_bud_replay result is given, for the issues that stay person decisions under the new rules. Mandatory-review pairs are
the stage-2 tags of that attempt's DR output (no review exists yet at G2: status "pending"). Only DR / UR ids, issue codes,
issue ids and counts are written - no evidence text, no DR text, no message text.
The run is opened read-only; nothing in it, and nothing else, is changed.
"""
from __future__ import annotations

import json
import sqlite3
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from smpf_mas import dr_review  # noqa: E402


def summarize(central: dict) -> dict:
    cards = central["dr_cards"]
    with_items = [c for c in cards if c["items"]]
    return {"decision_lines": central["invariants"]["decision_lines"],
            "dr_cards_with_items": len(with_items), "dr_cards_total": len(cards),
            "non_dr_items": len(central["non_dr"]),
            "cards_with_two_or_more_items": sum(1 for c in with_items if len(c["items"]) >= 2),
            "largest_card_items": max([len(c["items"]) for c in with_items] or [0]),
            "see_also_references": central["invariants"]["see_also_references"],
            "mandatory_pairs": central["invariants"]["mandatory_pairs"],
            "cards_with_mandatory_and_items": sum(1 for c in with_items if c["mandatory"]),
            "every_open_issue_once": central["invariants"]["every_open_issue_once"],
            "per_card": [{"dr": c["dr"], "items": len(c["items"]), "see_also": len(c["see_also"]),
                          "mandatory": [m["category"] for m in c["mandatory"]],
                          "codes": dict(sorted(Counter(x["code"] for x in c["items"]).items()))} for c in cards],
            "non_dr_codes": dict(sorted(Counter(x["code"] for x in central["non_dr"]).items()))}


def main(argv):
    run_dir, out_dir = argv[0], Path(argv[1])
    replay = json.load(open(argv[2], encoding="utf-8")) if len(argv) > 2 else None
    variant = argv[3] if len(argv) > 3 else "all"
    cf = argv[4] if len(argv) > 4 else "as_is"
    out_dir.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(f"file:{run_dir}/memory.sqlite?mode=ro", uri=True)
    pre = []
    for rid, ver in db.execute("select id, version from entries where key='gate/G2/report' order by id"):
        pl = json.loads(db.execute("select payload from entries where id=?", (rid,)).fetchone()[0])
        if not (pl.get("summary") or {}).get("r3_b1_general_routing"):
            pre.append((rid, pl))
    result = {"engine_tool": "dr_central_replay", "attempts": []}
    for k, (rid, report) in enumerate(pre, start=1):
        s2v = db.execute("select version from entries where key='stage2/requirements' and id<=? order by id desc limit 1",
                         (rid,)).fetchone()[0]
        env = json.loads(db.execute("select payload from entries where key='stage2/requirements' and version=?",
                                    (s2v,)).fetchone()[0])
        mand = [{"requirement_id": t["requirement_id"], "category": t["category"], "status": "pending", "review_id": None,
                 "reviewer_id": None, "simulated": False, "note": None, "block_confirmed": False,
                 "source": "stage2 tag (no review exists yet at G2)"}
                for t in env.get("mandatory_review_tags") or [] if t.get("requirement_id") and t.get("category")]
        seen, rows = set(), []
        for m in mand:
            if (m["requirement_id"], m["category"]) not in seen:
                seen.add((m["requirement_id"], m["category"]))
                rows.append(m)
        recorded_open = [i for i in report["issues"] if i["resolution"] == "open" and i["severity"] != "info"]
        att = {"attempt": k, "stage2_version": s2v, "recorded": summarize(dr_review.build(recorded_open, None, rows))}
        if replay:
            a = next(x for x in replay["attempts"] if x["attempt"] == k)
            v = a["variants"][variant][cf]
            keep = {r["issue_id"] for r in v["issues"] if r["class"] in ("person_decision", "mandatory_block_person",
                                                                          "held_for_a_person")}
            kept = [i for i in recorded_open if i["issue_id"] in keep]
            att["new_rules"] = summarize(dr_review.build(kept, None, rows))
            att["new_rules"]["variant"], att["new_rules"]["counterfactual"] = variant, cf
        result["attempts"].append(att)
    (out_dir / "dr_central_replay.json").write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    for a in result["attempts"]:
        r = a["recorded"]
        line = (f"attempt {a['attempt']}: recorded {r['decision_lines']} items -> {r['dr_cards_with_items']} DR cards "
                f"(+{r['non_dr_items']} non-DR), once-each={r['every_open_issue_once']}")
        if "new_rules" in a:
            n = a["new_rules"]
            line += f" | new rules {n['decision_lines']} items -> {n['dr_cards_with_items']} cards (+{n['non_dr_items']} non-DR)"
        print(line)


if __name__ == "__main__":
    main(sys.argv[1:])
