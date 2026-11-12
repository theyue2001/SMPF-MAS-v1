"""Analyst coding of design characteristics for the v0.2 PROPOSAL (read-only on case data).

Coding policy (proposal):
- A characteristic counts only if it is an explicit requirement in the DR's non-hypothesis core text;
  UI conventions that are merely implied do not count.
- Text labelled as a provisional design assumption is excluded (H1). If the only candidate characteristic
  lives inside such a label the cell is ``hyp_only`` and must be abstained.
- ``central``: one of the DR's own explicit requirements *is* the characteristic.
- ``u_ids``: non-duplicated user-statement evidence IDs on the construct; researcher observations and
  recollections or echoes of another item never count.
- ``boundary``: the coding depends on a reading that the SOP does not settle; the cell needs a recorded
  human adjudication before a rating is accepted.

LIMITS: this is analyst coding made AFTER the candidate outputs had been seen. It is not independent,
it is not approved, and it is not a rating. Writes coding_v02_C.json and coding_v02_D.json.
"""
import hashlib
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
V01 = os.path.join(os.path.dirname(HERE), "soc_proto_v0.1")


def cc(main=(), e=False, central=False, verified=False, open_dep=False, hyp_only=False, u=(), boundary=False, note=""):
    return {"main": list(main), "e": e, "central": central, "verified": verified, "open_dep": open_dep,
            "hyp_only": hyp_only, "u_ids": list(u), "boundary": boundary, "note": note}


def mm(types=(), auto_d=False, e=False, narrow=False, verified=False, open_dep=False, hyp_only=False, u=(), boundary=False, note=""):
    return {"types": list(types), "auto_d": auto_d, "e": e, "narrow": narrow, "verified": verified,
            "open_dep": open_dep, "hyp_only": hyp_only, "u_ids": list(u), "boundary": boundary, "note": note}


def me(link=None, verified=False, open_dep=False, adjudicated=False, boundary=False, note="no goal_value evidence in own, linked or same-context evidence"):
    return {"link": link, "verified": verified, "open_dep": open_dep, "adjudicated": adjudicated,
            "boundary": boundary, "note": note}


CODE = {
    "C": {
        "DR01": {"C": cc(e=True, verified=True, note="user-set nightly cap bounds reminder volume (a bound, not a notice)"),
                 "M": mm(types="b", verified=True, u=["E01", "E02"], note="user sets the cap, range up to N, minimum 1"),
                 "Me": me(), "hyp": ["settings page and cap field"]},
        "DR02": {"C": cc(e=True, verified=True, note="allowed window start time is core; end time is a hypothesis"),
                 "M": mm(types="b", verified=True, u=["E02"], note="user sets the allowed window start"),
                 "Me": me(), "hyp": ["end time and full window"]},
        "DR03": {"C": cc(e=True, verified=True, boundary=True, note="pause covers the rest of tonight; end point depends on a DR02 or DR04 hypothesis"),
                 "M": mm(types="c", narrow=True, verified=True, u=["E12"], note="one-shot pause toggle; other notifications unaffected"),
                 "Me": me(), "hyp": ["trigger from the notification", "end point of tonight's window"]},
        "DR04": {"C": cc(e=True, verified=True, boundary=True, note="automatic expiry and restore next day is core; exact restore time undecided; status display is a hypothesis"),
                 "M": mm(auto_d=True, verified=True, u=["E12"], note="restoration is done by the system, no user action"),
                 "Me": me(), "hyp": ["pause-state display and expected restore time"]},
        "DR05": {"C": cc(hyp_only=True, boundary=True, note="only candidate (preset boost count) exists inside the hypothesis"),
                 "M": mm(hyp_only=True, note="manual start, preset count and next-day return are all labelled hypotheses"),
                 "Me": me(), "hyp": ["manual start", "preset boost count", "next-day return to normal"]},
        "DR06": {"C": cc(main="b", central=True, verified=True, u=["E05", "E06"], note="concrete reason in terms of the user's own records, every suggestion, verified"),
                 "M": mm(e=True, note="the reason is information; no choice, adjustment or refusal"),
                 "Me": me(), "hyp": ["reason visible on the suggestion card"]},
        "DR07": {"C": cc(main="b", central=True, verified=True, u=["E07"], note="data categories used (source only, depth partial), verified"),
                 "M": mm(e=True, note="data-source block is information"),
                 "Me": me(), "hyp": ["fixed position of the block"]},
        "DR08": {"C": cc(main="a", central=True, verified=True, u=["E09", "E10"], note="shows nightly actual vs the user's own target and the weekly gap, verified"),
                 "M": mm(e=True, note="displays the gap; no adjustment mechanism"),
                 "Me": me(link="R", verified=True, note="uses the user's own target as the basis of the display (E09, E10)"),
                 "hyp": ["weekly review page form"]},
        "DR09": {"C": cc(e=True, boundary=True, note="weekly-only cadence is a schedule; notification and home details are hypotheses; weekly review depends on DR08"),
                 "M": mm(types="a", narrow=True, verified=True, u=["E11", "E10"], note="binary choice daily or weekly-only"),
                 "Me": me(link="P", verified=True, boundary=True, note="realizes only the weekly cadence of E10; the progress-against-target content is DR08's"),
                 "hyp": ["no daily notification and no home display", "weekly review depends on DR08"]},
        "DR10": {"C": cc(note="tone only; no state, reason, notice or bound"),
                 "M": mm(note="no choice, adjustment, refusal, recovery or resource"),
                 "Me": me(), "hyp": []},
        "DR11": {"C": cc(boundary=True, note="quoting the user's own reason is not the system's reason or source (strict C-b); entry flow is a hypothesis"),
                 "M": mm(hyp_only=True, note="optional input and not-shown-when-empty are labelled hypotheses"),
                 "Me": me(link="R", verified=True, open_dep=True, note="quotes the user's own stated reason in advice (E15); the entry flow is a hypothesis"),
                 "hyp": ["weekly review display", "user free-text entry flow"]},
        "DR12": {"C": cc(main="c", central=True, verified=True, u=["E18"], note="announces tonight's planned reminder time and requires it to match what is sent"),
                 "M": mm(e=True, note="announcement is information; no choice or control"),
                 "Me": me(), "hyp": ["display on home and settings page", "no push notification", "update timing and precision"]},
        "DR13": {"C": cc(boundary=True, note="the whole core (one settings page) is labelled a hypothesis; no C item even hypothetically"),
                 "M": mm(hyp_only=True, boundary=True, note="the central-page claim is itself labelled a provisional design assumption"),
                 "Me": me(), "hyp": ["entry from home and notification", "single settings page for all controls"]},
    },
    "D": {
        "DR01": {"C": cc(main="ab", central=True, verified=True, u=["E01"], note="item-by-item preview with recipient identity; verified against sent data and by usability test"),
                 "M": mm(e=True, note="the preview is the decision basis; refusal is implied, not written"),
                 "Me": me(link="E", verified=True, note="preview lets the user check that the location is not shared (E02 via UR02, another participant)"), "hyp": []},
        "DR02": {"C": cc(e=True, verified=True, boundary=True, note="recipient sees only the selected categories; per-category switches inherently show scope but that is not written as a requirement"),
                 "M": mm(types="ab", verified=True, u=["E02", "E04"], note="select categories and combinations"),
                 "Me": me(link="R", verified=True, note="selection of what recipients see realizes E02"), "hyp": []},
        "DR03": {"C": cc(main="ac", central=True, verified=True, open_dep=True, u=["E04", "E01"], note="lists what each recipient can see; revocation effective from next sync; revocation scope undecided"),
                 "M": mm(types="ac", verified=True, open_dep=True, u=["E04", "E01"], note="choose recipient or category and revoke; revocation scope undecided"),
                 "Me": me(link="E", verified=True, open_dep=True, note="after-the-fact revocation supports E02 (via UR02, another participant)"), "hyp": []},
        "DR04": {"C": cc(hyp_only=True, note="the DR text labels the whole control mechanism a design assumption"),
                 "M": mm(hyp_only=True, note="the DR text labels the whole control mechanism a design assumption"),
                 "Me": me(), "hyp": ["comment-control mechanism"]},
        "DR05": {"C": cc(main="b", central=True, verified=True, u=["E05", "E17"], note="plain-language explanation beside every metric, 100% coverage"),
                 "M": mm(e=True, note="explanation is information, not control"),
                 "Me": me(), "hyp": []},
        "DR06": {"C": cc(main="ab", central=True, verified=True, u=["E05"], note="axes, units, legends and tap-to-explain, verified"),
                 "M": mm(e=True, note="explanation is information, not control"),
                 "Me": me(link="M", note="E14 concerns week-over-week progress; DR06 is chart-reading aid (object mismatch)"), "hyp": []},
        "DR07": {"C": cc(main="ab", central=True, verified=True, open_dep=True, u=["E07"], note="one-sentence state with the baseline stated; baseline definition undecided"),
                 "M": mm(e=True, note="additional sentence, no new control"),
                 "Me": me(link="M", note="E14 concerns week-over-week progress; DR07 is today-versus-usual (object mismatch)"), "hyp": []},
        "DR08": {"C": cc(e=True, verified=True, note="details stay reachable and simplified conclusions cannot replace them (a standing rule)"),
                 "M": mm(e=True, note="keeps access to the full data"),
                 "Me": me(), "hyp": []},
        "DR09": {"C": cc(main="ab", central=True, verified=True, open_dep=True, note="two-week values, difference and direction text; direction definitions undecided"),
                 "M": mm(e=True, note="presents a computed comparison only"),
                 "Me": me(link="R", verified=True, open_dep=True, note="displays the progress that E14 says is meaningful; direction definitions undecided"), "hyp": []},
        "DR10": {"C": cc(main="b", central=True, verified=True, u=["E09", "E08"], note="each suggestion names the user goal it rests on"),
                 "M": mm(types="b", verified=True, u=["E09", "E08"], note="suggestions follow the user-set goal"),
                 "Me": me(link="R", verified=True, note="every suggestion rests on and names the user's own goal (E08, E09)"), "hyp": []},
        "DR11": {"C": cc(main="f", central=True, verified=True, boundary=True, note="other goal types directly visible on the settings page (clarity of the interaction)"),
                 "M": mm(types="a", verified=True, open_dep=True, u=["E08", "E09"], note="user can choose another goal type; the type list is undecided"),
                 "Me": me(link="E", verified=True, open_dep=True, note="lets goals such as E08 be expressed; the type list is undecided"), "hyp": []},
        "DR12": {"C": cc(main="f", central=True, verified=True, u=["E11"], note="one explicit next action shown, rest collapsed"),
                 "M": mm(types="a", narrow=True, verified=True, u=["E11"], note="expand or collapse toggle"),
                 "Me": me(), "hyp": []},
    },
}

EVIDENCE_NOTES = {
    "C": {"E07": "prompted_topic (survey question about what the user wants to be told)",
          "E11": "prompted_topic (survey question about how often and why)"},
    "D": {"E14": "prompted_construct (the survey question itself names 'meaning'); disclosure only, no cap proposed"},
}

OPEN_DECISIONS = {
    "C": {"DR01": ["default value"], "DR03": ["end point of tonight's window"], "DR04": ["exact restore time"],
          "DR10": ["content of the tone checklist"], "DR13": ["quantitative thresholds"]},
    "D": {"DR03": ["scope of revocation"], "DR07": ["baseline for 'usual'"], "DR09": ["progress direction per metric"],
          "DR11": ["list of goal types"]},
}


def sha(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def build(case):
    cfg_path = os.path.join(V01, f"case_config_{case}.json")
    with open(cfg_path, encoding="utf-8") as f:
        cfg = json.load(f)
    out = {"case": case, "protocol": "SOC-PROTO v0.2 PROPOSAL (not approved)",
           "coding_note": "analyst coding made after candidate outputs were seen; not independent; not a rating",
           "v0.1_config_sha256": sha(cfg_path), "evidence_notes": EVIDENCE_NOTES[case],
           "open_decisions": OPEN_DECISIONS[case], "drs": {}}
    for rid, d in CODE[case].items():
        assert rid in cfg["drs"], rid
        out["drs"][rid] = {"C": d["C"], "M": d["M"], "Me": d["Me"], "hypothesis_elements": d["hyp"]}
        for key in ("C", "M"):
            for e in d[key]["u_ids"]:
                cls = cfg["evidence"][e]["class"]
                assert cls not in ("observation", "recollection_nonindependent"), (case, rid, key, e, cls)
    missing = set(cfg["drs"]) - set(out["drs"])
    assert not missing, missing
    with open(os.path.join(HERE, f"coding_v02_{case}.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    return out


if __name__ == "__main__":
    for c in "CD":
        build(c)
        print(c, "coded", len(CODE[c]), "DRs")
