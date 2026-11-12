"""Build per-case pilot configs (read-only on live runs).

Reads each case's SOC task packet (inputs only) and writes case_config_<X>.json:
evidence classes, DR design-characteristic coding, allowed Me evidence sets and
source hashes. The classification and coding below are ANALYST CODING for the
pilot; they were made after the candidate outputs had been seen and are NOT an
independent coding. A researcher review (ideally blind second coding) is needed
before any formal use.
"""
import glob
import hashlib
import json
import os

SCRATCH = "C:/Users/YueLiao/AppData/Local/Temp/claude/9905ed52388a956f/1fa9be18-0037-4626-89cb-ee67cea3b9e4/scratchpad/live/"
RUNS = {
    "C": ("SYN_C_SLEEP_COMPLETE_V2", "RUN-20261109T053145-8314ab", "a1"),
    "D": ("SYN_D_ACTIVITY_COMPLETE_V2", "RUN-20261109T053147-06b20b", "a2"),
}
HERE = os.path.dirname(os.path.abspath(__file__))

# ---- evidence classes (class, short reason) -------------------------------
EVID = {
    "C": {
        "E01": ("mechanism_preference", "wish to decide the reminder count; discomfort at being pushed"),
        "E02": ("mechanism_preference", "wish to set reminders only after 23:00"),
        "E03": ("observation", "researcher observation"),
        "E04": ("need_statement", "stress nights: wants more reminders; no explicit goal or value stated"),
        "E05": ("difficulty_or_question", "cannot tell how the advice was derived"),
        "E06": ("mechanism_preference", "would accept advice if told the reason"),
        "E07": ("information_preference", "wants to know which data the advice used"),
        "E08": ("observation", "researcher observation"),
        "E09": ("goal_value", "wants to see the gap to the user's own sleep target"),
        "E10": ("goal_value", "own target; weekly progress motivates keeping it"),
        "E11": ("emotion", "daily score causes anxiety"),
        "E12": ("need_statement", "skip tonight; forgets to turn back on"),
        "E13": ("observation", "researcher observation"),
        "E14": ("emotion", "reacts against command tone"),
        "E15": ("goal_value", "early sleep is for caring for a child; connection would raise concern"),
        "E18": ("information_preference", "wants to know tonight's approximate reminder time"),
        "E19": ("recollection_nonindependent", "recollection of the E03 episode"),
        "E20": ("recollection_nonindependent", "echo of E18 in the same focus group"),
    },
    "D": {
        "E01": ("difficulty_or_question", "does not know what the coach will see"),
        "E02": ("goal_value", "wants to share steps with family but not exercise location (goal and privacy value)"),
        "E03": ("observation", "researcher observation"),
        "E04": ("mechanism_preference", "survey: wants item-by-item sharing and revocation"),
        "E05": ("difficulty_or_question", "cannot read HRV or abbreviations"),
        "E06": ("observation", "researcher observation"),
        "E07": ("information_preference", "wants a one-sentence statement"),
        "E08": ("goal_value", "own goal is knee rehabilitation"),
        "E09": ("goal_value", "wants advice based on the user's own goal"),
        "E10": ("observation", "researcher observation"),
        "E11": ("information_preference", "wants only one next step"),
        "E12": ("emotion", "pressure from comments"),
        "E13": ("information_preference", "likes detailed charts"),
        "E14": ("goal_value", "survey on meaning: progress makes exercise feel meaningful (question framing caveat)"),
        "E17": ("information_preference", "plain-language note beside numbers"),
        "E19": ("recollection_nonindependent", "recollection of the E03 episode"),
        "E20": ("recollection_nonindependent", "echo of E05"),
    },
}

# ---- DR design-characteristic coding: ((class, items, note) C, (class, items, note) M)
# comprehensibility: none|bound_only|narrow|core|hypothesis_only
# manageability: none|info_only|info_decision|system_auto|control|hypothesis_only
CODE = {
    "C": {
        "DR01": (("bound_only", ["C-c"], "user-set nightly cap bounds reminder volume"), ("control", ["M-b"], "user sets the cap; system may not exceed it")),
        "DR02": (("bound_only", ["C-c"], "allowed window bounds reminder time; end time is a hypothesis, excluded"), ("control", ["M-b"], "user sets the allowed window")),
        "DR03": (("bound_only", ["C-c"], "pause stops the rest of tonight; end point depends on a DR02 hypothesis, excluded"), ("control", ["M-c"], "user pauses tonight; other notifications unaffected")),
        "DR04": (("bound_only", ["C-c"], "automatic expiry and restore of settings; status display is a hypothesis, excluded"), ("system_auto", ["M-d"], "restoration is done by the system, no user action")),
        "DR05": (("none", [], "no state, reason or bound in core text"), ("hypothesis_only", [], "manual start, preset count, next-day restore are all labeled hypotheses")),
        "DR06": (("core", ["C-b", "C-d"], "each suggestion carries a concrete reason matching actual conditions"), ("info_only", ["M-e"], "reason is information; no choice, adjustment or refusal")),
        "DR07": (("core", ["C-b", "C-d"], "lists the data categories used and requires agreement with actual use"), ("info_only", ["M-e"], "data-source block is information; fixed position is a hypothesis, excluded")),
        "DR08": (("core", ["C-a", "C-d"], "shows nightly actual vs target and weekly gap; verified against data"), ("info_only", ["M-e"], "displays the gap; no adjustment mechanism")),
        "DR09": (("bound_only", ["C-c"], "weekly-only cadence is a schedule; notification and home-screen details are hypotheses (boundary)"), ("control", ["M-a"], "user chooses daily or weekly-only presentation")),
        "DR10": (("none", [], "tone does not change state, reason or predictability"), ("none", [], "no choice, adjustment, refusal or recovery")),
        "DR11": (("narrow", ["C-b"], "quotes the user's own stated reason in advice; input flow is a hypothesis (boundary)"), ("hypothesis_only", [], "optional input and not-shown-when-empty are labeled hypotheses")),
        "DR12": (("core", ["C-c", "C-d"], "announces tonight's planned reminder time and requires it to match what is sent"), ("info_only", ["M-e"], "announcement is information; no choice or control")),
        "DR13": (("none", [], "centralised settings page does not state state, reason or bound; entry form is a hypothesis"), ("control", ["M-b"], "gathers existing controls in one page (boundary: entry points are hypotheses)")),
    },
    "D": {
        "DR01": (("core", ["C-a", "C-b", "C-d"], "item-by-item preview with recipient identity; verified against sent data"), ("info_decision", ["M-e"], "preview is the decision basis before sending; refusal is implied, not written")),
        "DR02": (("core", ["C-a", "C-d"], "independent switch per data category; verified at the recipient side"), ("control", ["M-a", "M-b"], "per-category selection")),
        "DR03": (("core", ["C-a", "C-c", "C-d"], "lists what each recipient can see; revocation effective from next sync"), ("control", ["M-c", "M-d"], "revoke any time without consent")),
        "DR04": (("narrow", ["C-a"], "comment setting state per record or recipient"), ("hypothesis_only", [], "the DR text itself labels the control mechanism a design assumption")),
        "DR05": (("core", ["C-b", "C-d"], "plain-language explanation beside every metric, 100% coverage"), ("info_only", ["M-e"], "explanation is information, not control")),
        "DR06": (("core", ["C-a", "C-b", "C-d"], "axes, legends and tap-to-explain"), ("info_only", ["M-e"], "explanation is information, not control")),
        "DR07": (("core", ["C-a", "C-b", "C-d"], "one-sentence state with the baseline stated"), ("info_only", ["M-e"], "additional sentence, no new control")),
        "DR08": (("narrow", ["C-d"], "details stay reachable; simplified conclusions can be checked against them"), ("info_decision", ["M-e"], "keeps the user's option to view detail")),
        "DR09": (("core", ["C-a", "C-b", "C-d"], "two-week values, difference and direction text"), ("info_only", ["M-e"], "presents a computed comparison only")),
        "DR10": (("core", ["C-b", "C-d"], "each suggestion names the user goal it rests on"), ("control", ["M-b"], "suggestions follow the user-set goal")),
        "DR11": (("narrow", ["C-a"], "other goal types are visible on the settings page"), ("control", ["M-a"], "user can choose another goal type; the type list is undecided")),
        "DR12": (("core", ["C-a", "C-c"], "one explicit next action shown, rest collapsed"), ("control", ["M-a"], "user can expand the other suggestions")),
    },
}
BOUNDARY = {("C", "DR09", "comprehensibility"), ("C", "DR11", "comprehensibility"), ("C", "DR13", "manageability")}
ADJ = {
    "C": {"DR09": "pilot adjudication: abstain retained (see adjudications/C_DR09_meaningfulness.md)"},
    "D": {
        "DR01": "linked-UR goal evidence from another participant (E02); not applied, D unchanged",
        "DR03": "linked-UR goal evidence from another participant (E02); not applied, D unchanged",
    },
}


def sha(path):
    return hashlib.sha256(open(path, "rb").read()).hexdigest()


def build(key):
    case, run, att = RUNS[key]
    base = f"{SCRATCH}{case}/B1/{run}/agent_tasks/"
    pkt = glob.glob(base + f"soc_evaluator__evaluate_soc__{att}__*/task.json")[0]
    t = json.load(open(pkt, encoding="utf-8"))
    inp = t["inputs"]
    ev = {e["evidence_id"]: e for e in inp["evidence"]}
    ctx = {}
    if key == "C":
        ca = [s for s in inp["supplementary_context"] if s["key"] == "stage1/context_analysis"][0]["payload"]
        for c in ca["context_summaries"]:
            for e in c["evidence_ids"]:
                ctx[e] = c["context_id"]
    else:
        for e in inp["evidence"]:
            ctx[e["evidence_id"]] = e.get("context_id")
    urs = {n["need_id"]: n for n in inp["linked_needs"]}
    out = {
        "case": key, "case_id": case, "run": run,
        "source_packet": os.path.basename(os.path.dirname(pkt)),
        "source_packet_sha256": sha(pkt), "protocol": "SOC-PROTO 0.1-pilot",
        "coding_note": "analyst coding made after candidate outputs were seen; not independent; researcher review required",
        "evidence": {}, "drs": {},
    }
    missing = [e for e in ev if e not in EVID[key]]
    assert not missing, missing
    for eid, e in sorted(ev.items()):
        cls, why = EVID[key][eid]
        out["evidence"][eid] = {"class": cls, "me_eligible": cls == "goal_value", "reason": why,
                                "participant": e.get("participant_id"), "context": ctx.get(eid),
                                "source_type": e.get("source_type")}
    for r in inp["approved_requirements"]:
        rid = r["requirement_id"]
        own = set(r["evidence_ids"])
        linked = set()
        for nid in r["linked_need_ids"]:
            linked |= set(urs[nid]["evidence_ids"])
        ctxs = {ctx.get(o) for o in own | linked if ctx.get(o)}
        same_ctx = {e for e in ev if ctx.get(e) in ctxs}
        goal = lambda ids: sorted(e for e in ids if EVID[key][e][0] == "goal_value")
        strong = goal(own | linked)
        context_only = [e for e in goal(same_ctx) if e not in strong]
        allowed = sorted(strong + context_only)
        (cc, ci, cn), (mc, mi, mn) = CODE[key][rid]
        out["drs"][rid] = {
            "evidence_ids": sorted(own), "linked_needs": r["linked_need_ids"],
            "allowed_goal_evidence": allowed,
            "goal_evidence_own_or_linked": strong,
            "goal_evidence_context_only": context_only,
            "own_goal_evidence": sorted(e for e in own if EVID[key][e][0] == "goal_value"),
            "adjudication": ADJ.get(key, {}).get(rid),
            "coding": {
                "comprehensibility": {"class": cc, "items": ci, "note": cn, "boundary": (key, rid, "comprehensibility") in BOUNDARY},
                "manageability": {"class": mc, "items": mi, "note": mn, "boundary": (key, rid, "manageability") in BOUNDARY},
            },
        }
    with open(os.path.join(HERE, f"case_config_{key}.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    return out


if __name__ == "__main__":
    for k in RUNS:
        o = build(k)
        print(k, len(o["evidence"]), "evidence", len(o["drs"]), "DRs")
