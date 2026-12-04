"""RD-R3-ENG-S2-01-20261204 (S2 of the decision preparation, ported): P-4 (R3_COUNTEREVIDENCE_REMOVED) after a DR exclusion,
with and without the governed revision_log channel (`r3_revision_log: "RLOG1"`).

The matrix of the S2 verification (8 situations; each also recovered by a person restoring what the agent removed), run twice:
channel OFF = every config of engine 0.29.2 (a revision_log in an answer is dropped, so P-4 can only be cleared by restoring),
channel ON = ENG-S2-01 (an accepted reason reaches the checker). Expectations are written down per situation below.

NATURE OF THE EVIDENCE: scripted engineering verification on SYN_A_SLEEP; the scripted translator applies one variant in every
regeneration (a scripted agent is not a live agent); B1's gate decisions are the scripted SYNTHETIC reviewer; the Step 5 /
Step 10 values are controlled SYNTHETIC test values. No human review, no external service, no participant data.
"""
import json
import shutil
import traceback
import unittest
from pathlib import Path

from smpf_mas.agents.backends import ClaudeCodeTaskBackend
from smpf_mas.exports.runner import export_run
from smpf_mas.util import read_json
from tests.helpers import SYN, submit_output
from tests.r3_helpers import answer
from tests.test_r3_b3 import r3cfg
from tests.test_r3_eng_p3_01 import Plumbing, fill_values, relations_edit
from tests.test_r3_gov_v2_flows import v2edit


class P4Matrix(Plumbing):
    FLAG = False

    # ------------------------------------------------------------------ scripted pieces
    def no_dr_copy(self, folder, drop):
        dst = folder.parent / (folder.name + "_no_" + "_".join(drop))
        shutil.copytree(folder, dst)
        reqs = [r for r in read_json(dst / "qfd_requirements.json") if r["requirement_id"] not in drop]
        (dst / "qfd_requirements.json").write_text(json.dumps(reqs, ensure_ascii=False), encoding="utf-8")
        return dst

    def make_edit(self, st, variant, qc_plan):
        base = v2edit()

        def add_counter(out, drs):
            for rid in drs:
                if rid not in {x["requirement_id"] for x in out["dr_details"]}:
                    continue
                e = {"DR01": "E003", "DR03": "E001"}[rid]
                out["evidence_links"].append({"target_id": rid, "evidence_id": e, "role": "counterevidence",
                                              "rationale": "scripted: this excerpt qualifies the DR"})
                d = next(x for x in out["dr_details"] if x["requirement_id"] == rid)
                d["r3_justification"]["counterevidence_ids"] = [e]

        def drop_counter(out, rid, reason):
            e = {"DR01": "E003", "DR03": "E001"}[rid]
            out["evidence_links"] = [x for x in out["evidence_links"]
                                     if not (x["target_id"] == rid and x["evidence_id"] == e)]
            d = next(x for x in out["dr_details"] if x["requirement_id"] == rid)
            d["r3_justification"]["counterevidence_ids"] = []
            if reason:
                out["revision_log"] = [{"subject": rid, "field": "evidence_links", "change_type": "removed",
                                        "reason": f"{e} removed from the counterevidence of {rid} because {reason}"}]

        def edit(task, out):
            base(task, out)
            if task == "translate_qfd":
                st["n"] += 1
                add_counter(out, ("DR01", "DR03"))
                if 2 <= st["n"] < st.get("restore_from", 10**6):
                    v = variant
                    if v == "drop_excluded_counter_noreason":
                        drop_counter(out, "DR01", None)
                    elif v == "drop_excluded_counter_reason":
                        drop_counter(out, "DR01", "it never opposed DR01")
                    elif v == "drop_other_counter_noreason":
                        drop_counter(out, "DR03", None)
                    elif v == "drop_other_counter_reason":
                        drop_counter(out, "DR03", "it never opposed DR03")
                    elif v == "drop_dr01_noreason_before_exclusion" and st["n"] == 2:
                        drop_counter(out, "DR01", None)
                    elif v == "drop_dr01_noreason_before_exclusion":
                        drop_counter(out, "DR01", None)
            if task == "semantic_qc" and out["gate_id"] == "G2":
                st["qc2"] += 1
                for subj in st["qc"]:
                    out["findings"].append({"subject": subj, "code": "OTHER", "message": "scripted finding",
                                            "evidence_ids": []})
                    for c in out["checklist_results"]:
                        if c["item_id"] == subj:
                            c["verdict"] = "finding"
        return edit

    def snapshot(self, run):
        reqs = run.requests()
        stt = run.state()
        d = {"status": stt["status"], "phase": stt.get("phase"),
             "gate_attempts": stt.get("gate_attempts"), "domain_retries": stt.get("domain_retries"),
             "stage_attempts": stt.get("stage_attempts")}
        try:
            view = run.ctx.memory.view("human")
            env = view.get("stage2/requirements") or {}
            d["stage2_requirements"] = sorted(r["requirement_id"] for r in env.get("requirements") or [])
            d["stage2_counter_links"] = sorted((x["target_id"], x["evidence_id"]) for x in env.get("evidence_links") or []
                                               if x.get("role") == "counterevidence")
            rep = view.get("gate/G2/report") or {}
            d["g2_p4_issues"] = sorted((i["subject"], i["resolution"]) for i in rep.get("issues") or []
                                       if i["code"] == "R3_COUNTEREVIDENCE_REMOVED")
            d["exclusions"] = view.get("workflow/exclusions")
            d["stage2_revision_log"] = [str(x)[:160] for x in (env.get("revision_log") or [])][:3]
            d["stage2_keys_has_targeted"] = "targeted_revision" in env
            d["p4_messages"] = [(i["subject"], i["message"][:230]) for i in rep.get("issues") or []
                                if i["code"] == "R3_COUNTEREVIDENCE_REMOVED" and i["resolution"] == "open"][:2]
        except Exception as ex:
            d["snapshot_error"] = str(ex)[:100]
        try:
            g = (run.coord.load().get("gov") or {}).get("G2") or {}
            d["gov_G2_rounds"] = [(h.get("version"), h.get("origin")) for h in g.get("history") or []]
        except Exception as ex:
            d["gov_error"] = str(ex)[:80]
        if reqs:
            r = reqs[0]
            d["request"] = {"gate": r["gate_id"], "allowed": r["allowed_decisions"],
                            "open": sorted((i["code"], i["subject"], bool(i["waivable"]))
                                           for i in r["issues"] if i["resolution"] == "open")}
        return d

    def decide(self, run, **kw):
        req = run.requests()[0]
        dec = {"request_id": req["request_id"], "reviewer_id": "synthetic-script",
               "reviewer_role": "synthetic_test_reviewer", "channel": "synthetic_script",
               "rationale": "synthetic S2 step", **kw}
        return run.submit_decision(dec)

    def pump(self, run, folders, edit, st, rounds=30):
        out = None
        for _ in range(rounds):
            out = run.advance()
            if out["status"] != "awaiting_agent":
                return out
            for t in out["pending_tasks"]:
                pk = read_json(t["packet_path"])
                fol = folders["full"]
                if (pk["task"] == "translate_qfd" and st["n"] >= 1 and folders.get("drop_after_first")
                        and st["n"] < st.get("restore_from", 10**6)):
                    fol = folders["drop_after_first"]
                submit_output(pk, json.dumps(answer(fol, pk, edit=edit), ensure_ascii=False), encoding="utf-8")
        return run.state()

    def drive(self, name, variant, qc_plan, script, drop_dr_after_first=None):
        folder = self.variant(SYN[0], f"s2_{name}", relations_edit(None))
        folders = {"full": folder}
        if drop_dr_after_first:
            folders["drop_after_first"] = self.no_dr_copy(folder, drop_dr_after_first)
        st = {"n": 0, "qc2": 0, "qc": list(qc_plan)}
        edit = self.make_edit(st, variant, qc_plan)
        cfg = r3cfg(r3_ruleset="v3", **({"r3_revision_log": "RLOG1"} if self.FLAG else {}))
        case, run = self.mas(folder, config=cfg, backend=ClaudeCodeTaskBackend())
        log = []
        stt = self.pump(run, folders, edit, st)
        for step in script:
            for _ in range(12):  # settle: consensus fills / G1 accepts
                if stt["status"] == "waiting_user_rating":
                    f = fill_values(run, {"DR01": 4, "DR02": 5, "DR03": 3})
                    stt = self.pump(run, folders, edit, st)
                elif stt["status"] == "awaiting_human" and run.requests()[0]["gate_id"] == "G1":
                    self.decide(run, decision="accept", issue_ids=[i["issue_id"] for i in run.requests()[0]["issues"]
                                                                  if i["waivable"]])
                    stt = self.pump(run, folders, edit, st)
                else:
                    break
            log.append({"before": step[0], "snapshot": self.snapshot(run)})
            if stt["status"] != "awaiting_human":
                break
            kind = step[1]
            req = run.requests()[0]
            try:
                if kind == "exclude":
                    self.decide(run, decision="explicitly_not_evaluate", subjects=step[2])
                elif kind == "revise_issue":
                    ids = [i["issue_id"] for i in req["issues"] if i["code"] == step[2][0] and i["subject"] == step[2][1]]
                    st["restore_from"] = st["n"] + 1
                    self.decide(run, decision="request_revision", issue_ids=ids, target_stage="stage2")
                elif kind == "revise":
                    ids = [i["issue_id"] for i in req["issues"] if i["code"] == "SEMANTIC_QC_OTHER" and i["subject"] == step[2]]
                    self.decide(run, decision="request_revision", issue_ids=ids, target_stage="stage2")
                st["qc"] = list(step[3])  # QC findings asked of later QC runs
                log[-1]["action"] = [kind, step[2]]
            except Exception as ex:  # a refused decision is a result
                log[-1]["refused"] = str(ex)[:300]
                break
            stt = self.pump(run, folders, edit, st)
        for _ in range(12):
            if stt["status"] == "waiting_user_rating":
                fill_values(run, {"DR01": 4, "DR02": 5, "DR03": 3}); stt = self.pump(run, folders, edit, st)
            elif stt["status"] == "awaiting_human" and not log[-1].get("refused") and len(log) < 14:
                req = run.requests()[0]
                wv = [i["issue_id"] for i in req["issues"] if i["waivable"] and i["resolution"] == "open"]
                if wv and "accept" in req["allowed_decisions"] and req["gate_id"] in ("G2", "G3", "G4"):
                    self.decide(run, decision="accept", issue_ids=wv); stt = self.pump(run, folders, edit, st)
                else:
                    break
            else:
                break
        log.append({"final": self.snapshot(run), "log_chain_ok": run.ctx.log.verify()[0],
                    "translate_attempts": st["n"]})
        try:
            if stt["status"] == "completed":
                res = export_run(run.run_dir)
                log[-1]["export"] = [res["analysis_status"], res["export_check"]["status"]]
                doc = read_json(res["x05"]["path"])
                log[-1]["x05_drs"] = [r["requirement_id"] for r in doc["requirements"]]
        except Exception as ex:
            log[-1]["export_error"] = str(ex)[:200]
        run.close()
        return log

    # ------------------------------------------------------------------ the matrix
    # (name, variant, qc subjects asked of the first QC, script[(label, kind, arg, qc subjects after)], DR dropped after 1st)
    SCENARIOS = [
        ("ctl_keep", "keep", ["DR02"], [("g2_first", "revise", "DR02", [])], None),
        ("b_excl_no_revision", "keep", ["DR01"], [("g2_first", "exclude", ["DR01"], [])], None),
        ("a1_excl_drop_noreason", "drop_excluded_counter_noreason", ["DR01", "DR02"],
         [("g2_first", "exclude", ["DR01"], ["DR02"]), ("g2_second", "revise", "DR02", [])], None),
        ("a2_excl_drop_reason", "drop_excluded_counter_reason", ["DR01", "DR02"],
         [("g2_first", "exclude", ["DR01"], ["DR02"]), ("g2_second", "revise", "DR02", [])], None),
        ("a3_excl_dr_removed", "keep", ["DR01", "DR02"],
         [("g2_first", "exclude", ["DR01"], ["DR02"]), ("g2_second", "revise", "DR02", [])], ["DR01"]),
        ("a4_other_drop_noreason", "drop_other_counter_noreason", ["DR01", "DR02"],
         [("g2_first", "exclude", ["DR01"], ["DR02"]), ("g2_second", "revise", "DR02", [])], None),
        ("a5_other_drop_reason", "drop_other_counter_reason", ["DR01", "DR02"],
         [("g2_first", "exclude", ["DR01"], ["DR02"]), ("g2_second", "revise", "DR02", [])], None),
        ("c_p4_then_exclude", "drop_dr01_noreason_before_exclusion", ["DR02"],
         [("g2_first", "revise", "DR02", []), ("g2_after_p4", "exclude", ["DR01"], [])], None),
    ]

    def summary(self, log):
        fin = log[-1]["final"]
        row = {"status": fin["status"], "p4_open": sorted({s for s, r in fin.get("g2_p4_issues") or [] if r == "open"}),
               "exclusions": fin.get("exclusions"), "export": log[-1].get("export"), "x05_drs": log[-1].get("x05_drs")}
        msgs = fin.get("p4_messages") or []
        row["p4_reason_missing"] = bool(msgs) and all("no reason in the revision log" in m for _, m in msgs)
        return row

    def run_matrix(self):
        out = {}
        for name, variant, qc, script, drop in self.SCENARIOS:
            out[name] = self.summary(self.drive(f"{'on' if self.FLAG else 'off'}_{name}", variant, qc, script, drop))
        return out


STUCK = "awaiting_human"
# situation -> (final status, subjects with an open R3_COUNTEREVIDENCE_REMOVED, 'no reason in the revision log' is its message)
#   ctl / b complete; a3: stuck on R3_REVISION_OUT_OF_SCOPE (the revision scope rule, not P-4: p4_open is empty)
EXPECT_OFF = {
    "ctl_keep": ("completed", [], False), "b_excl_no_revision": ("completed", [], False),
    "a1_excl_drop_noreason": (STUCK, ["DR01"], True), "a2_excl_drop_reason": (STUCK, ["DR01"], True),
    "a3_excl_dr_removed": (STUCK, [], False), "a4_other_drop_noreason": (STUCK, ["DR03"], True),
    "a5_other_drop_reason": (STUCK, ["DR03"], True), "c_p4_then_exclude": (STUCK, ["DR01"], True)}
# channel ON: only a5 changes - an accepted reason for a DR a person did NOT exclude reaches the checker (justified) and the
# run completes. a2 (the same reason for the EXCLUDED DR01) stays stuck: history is restored, never explained.
EXPECT_ON = dict(EXPECT_OFF, a5_other_drop_reason=("completed", [], False))


class P4MatrixChannelOff(P4Matrix):
    """Every config of engine 0.29.2 (and every config that does not set r3_revision_log): the S2 results, unchanged."""
    FLAG = False

    def test_matrix(self):
        got = self.run_matrix()
        for name, (status, p4, missing) in EXPECT_OFF.items():
            with self.subTest(name):
                self.assertEqual((got[name]["status"], got[name]["p4_open"], got[name]["p4_reason_missing"]),
                                 (status, p4, missing), got[name])
        for name in ("b_excl_no_revision", "ctl_keep"):
            self.assertEqual(got[name]["export"], ["complete", "pass"])
        self.assertEqual(got["b_excl_no_revision"]["x05_drs"], ["DR02", "DR03"])  # DR01 is in no calculation


class P4MatrixChannelOn(P4Matrix):
    FLAG = True

    def test_matrix(self):
        got = self.run_matrix()
        for name, (status, p4, missing) in EXPECT_ON.items():
            with self.subTest(name):
                self.assertEqual((got[name]["status"], got[name]["p4_open"], got[name]["p4_reason_missing"]),
                                 (status, p4, missing), got[name])
        self.assertEqual(got["a5_other_drop_reason"]["export"], ["complete", "pass"])
        self.assertEqual(got["a5_other_drop_reason"]["x05_drs"], ["DR02", "DR03"])
        # the historical record of the excluded DR01 is intact in every ON situation: the exclusion stands
        for name in EXPECT_ON:
            self.assertEqual(got[name]["exclusions"]["G2"], [] if name == "ctl_keep" else ["DR01"])


if __name__ == "__main__":
    unittest.main()
