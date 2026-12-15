"""P3 (consolidation task 3, 2026-12-04): scripted ENGINEERING verification of every stage after G1 under
R3-CANDIDATE-RULES-v3 on engine 0.29.1, on synthetic fixtures only, in a sandbox copy of the repository.

NATURE OF THE EVIDENCE (read this before citing any result)
- scripted engineering verification: agent answers are scripted (tests.r3_helpers.answer), gate decisions of B1 are the
  scripted SYNTHETIC reviewer (synthetic cases only), consensus values come from the registered
  SIMULATED_USER_CONSENSUS generator. Nothing here is a live-agent run and nothing is a genuine human review.
- The mandatory-review records written here are TEST RECORDS (reviewer id TEST-NOT-A-PERSON): they prove the
  wait / record / block mechanism, never anyone's safety review. No simulated_* role is used to accept a mandatory
  review.
- Formulas, scales, weights, ranking policies and authority boundaries are the engine's; nothing is overridden.

Each check records one evidence row through ev(); at the end of the module the rows are written to the JSON file named
by P3_EVIDENCE_OUT. P3_DELIVERABLE_DIR (optional) receives copies of the exported PDF / workbook / X05 of the
fixture runs. The website half needs SMPF_R3_WEB_FIXTURE=1 and SMPF_R3_WEB_FIXTURE_OUT (local container only;
test database smpf_eval_test; NO database reset: every fixture run uses its own fresh case id).
"""
import copy
import hashlib
import json
import os
import shutil
import stat
import subprocess
import unittest
from fractions import Fraction as F
from pathlib import Path

from smpf_mas import consensus, sensitivity
from smpf_mas import r3_export as rx
from smpf_mas.agents.backends import ClaudeCodeTaskBackend
from smpf_mas.cases import load_case
from smpf_mas.exports.model import ExportNotReady
from smpf_mas.exports.runner import export_run
from smpf_mas.reviewer import review_until_blocked
from smpf_mas.util import now_iso, read_json
from smpf_mas.workflow import DecisionError

from tests.helpers import SYN, submit_output
from tests.r3_helpers import answer, fill_consensus, waiting
from tests.test_r3_b6 import cli, tag_dr02
from tests.test_r3_b3 import comp_ranks
from tests.test_r3_b7 import Base, sheet_rows
from smpf_mas.exports.check import pdf_text, workbook_text
from tests.test_r3_gov_v2_flows import v2edit
from tests.test_r3_v2_downstream import Web, _events, web_ready
from tests.test_r3_v3 import V3

EVIDENCE = []
OUT = os.environ.get("P3_DELIVERABLE_DIR")


def ev(check_id, nature, result, **data):
    EVIDENCE.append({"id": check_id, "nature": nature, "result": result, **data})


def tearDownModule():
    p = os.environ.get("P3_EVIDENCE_OUT")
    if p:
        Path(p).write_text(json.dumps(EVIDENCE, ensure_ascii=False, indent=1), encoding="utf-8")


def keep(src, name):
    if OUT:
        Path(OUT).mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, Path(OUT) / name)
        return name
    return None


def file_sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def exact_chain(doc):
    """Independent exact recomputation (fractions) from the X05 inputs only: needs' importance k, the relation cells,
    the SOC consensus records and the SOC weights. Returns per-DR h, Q, S, M, P and the five sensitivity sets."""
    k = {n["need_id"]: F(n["importance"]) for n in doc["needs"]}
    drs = [r["requirement_id"] for r in doc["requirements"]]
    h = {d: sum(k[x["need_id"]] * F(x["strength"]) for x in doc["relations"] if x["requirement_id"] == d
                and x["strength"] is not None) for d in drs}
    lo, hi = min(h.values()), max(h.values())
    q = {d: (h[d] - lo) / (hi - lo) for d in drs}
    w = {k_: F(str(v)) for k_, v in doc["weights"]["soc_weights"].items()}
    cells = {}
    for r in doc["r3_audit"]["rating_records"]:
        if r["step"] == 10:
            cells.setdefault(r["item_id"] if "item_id" in r else r.get("requirement_id"), {})[r["dimension"]] = \
                F(r["consensus_score"])
    s = {d: sum(w[dim] * (cells[d][dim] - 1) / 6 for dim in w) for d in drs}
    m = {d: q[d] * s[d] for d in drs}
    return {"drs": drs, "h": h, "q": q, "s": s, "m": m}


def close(a, b):
    return abs(float(a) - float(b)) < 1e-12


def check_numbers(tc, doc):
    """Exact recomputation of Q, S, M, P, the three ranks and the five sensitivity sets against an X05 document."""
    ch = exact_chain(doc)
    sc = {x["requirement_id"]: x for x in doc["scores"]}
    p = {d: F(1, 2) * ch["q"][d] + F(1, 2) * ch["s"][d] for d in ch["drs"]}
    for d in ch["drs"]:
        tc.assertEqual(sc[d]["h_raw"], ch["h"][d])
        for key, val in (("q_normalized", ch["q"][d]), ("s_weighted", ch["s"][d]), ("m_step12", ch["m"][d]),
                         ("p_step13_baseline", p[d])):
            tc.assertTrue(close(sc[d][key], val), (d, key))
    fl = lambda x: {d: float(v) for d, v in x.items()}  # noqa: E731
    tc.assertEqual({d: sc[d]["rank_step12_m"] for d in sc}, comp_ranks(fl(ch["m"])))
    tc.assertEqual({d: sc[d]["rank_step13_baseline"] for d in sc}, comp_ranks(fl(p)))
    tc.assertEqual({d: sc[d]["rank_qfd_only"] for d in sc}, comp_ranks(fl(ch["q"])))
    for al in (F(1, 10), F(3, 10), F(1, 2), F(7, 10), F(9, 10)):
        pa = {d: al * ch["q"][d] + (1 - al) * ch["s"][d] for d in ch["drs"]}
        got = {d: next(y for y in sc[d]["p_step13_sensitivity"] if close(y["alpha_qfd"], al)) for d in sc}
        tc.assertEqual({d: g["rank"] for d, g in got.items()}, comp_ranks(fl(pa)))
    return ch, sc


class P3Plumbing(Base):
    """Shared plumbing of the P3 downstream checks (also used by tests/test_r3_eng_p3_01.py); runs no test itself."""
    # ------------------------------------------------------------------ plumbing (v3 config)
    def new_a3(self, folder):
        from smpf_mas.baseline import BaselineRun
        return BaselineRun.create(load_case(folder), ClaudeCodeTaskBackend(), V3(), self.runs)

    def drive_a3(self, run, folder, fill=None, edit=None, max_rounds=40):
        edit = edit or v2edit()
        res = None
        for _ in range(max_rounds):
            res = run.advance()
            if res["status"] == "waiting_user_rating":
                if fill is None:
                    return res
                fill(run, res["waiting_user_rating"]["step"])
                continue
            if res["status"] != "awaiting_agent":
                break
            for t in res["pending_agent_tasks"]:
                pk = read_json(t["packet_path"])
                submit_output(pk, json.dumps(answer(folder, pk, edit=edit), ensure_ascii=False), encoding="utf-8")
        return res

    def b1_v3(self, folder, fill=None, edit=None, exclusions=None, folder_case=None):
        edit = edit or v2edit()
        case, b1 = self.mas(folder, config=V3(), backend=ClaudeCodeTaskBackend())
        trail, st = [], self.pump_b1(b1, folder, edit=edit)
        for _ in range(16):
            if st["status"] == "waiting_user_rating":
                if fill is None:
                    break
                fill(b1, st["waiting_user_rating"]["step"])
            elif st["status"] == "awaiting_human":
                r = review_until_blocked(b1, case, max_rounds=6, exclusions=exclusions)
                trail += r["trail"]
                if r["state"]["status"] == "awaiting_human" and not r["trail"]:
                    break
            else:
                break
            st = self.pump_b1(b1, folder, edit=edit)
        return case, b1, st, trail

    @staticmethod
    def seeds(base):
        return lambda run, step: fill_consensus(run, seed=base if step == 5 else base + 1)

    # Engine 0.36.0 (research-output rule): nothing waits for a mandatory safety review any more, so the window in which a
    # voluntary review can still be recorded (the run is not finished; RR-13 refuses it afterwards) is the Step-10 pause.
    def a3_to_step10(self, run, folder, base, edit=None, max_rounds=40):
        edit = edit or v2edit()
        fill = self.seeds(base)
        res = None
        for _ in range(max_rounds):
            res = run.advance()
            if res["status"] == "waiting_user_rating":
                step = res["waiting_user_rating"]["step"]
                if step == 10:
                    return res
                fill(run, step)
                continue
            if res["status"] != "awaiting_agent":
                break
            for t in res["pending_agent_tasks"]:
                pk = read_json(t["packet_path"])
                submit_output(pk, json.dumps(answer(folder, pk, edit=edit), ensure_ascii=False), encoding="utf-8")
        return res

    def b1_v3_to_step10(self, folder, base, edit=None):
        edit = edit or v2edit()
        fill = self.seeds(base)
        case, b1 = self.mas(folder, config=V3(), backend=ClaudeCodeTaskBackend())
        st = self.pump_b1(b1, folder, edit=edit)
        for _ in range(16):
            if st["status"] == "waiting_user_rating":
                step = st["waiting_user_rating"]["step"]
                if step == 10:
                    break
                fill(b1, step)
            elif st["status"] == "awaiting_human":
                r = review_until_blocked(b1, case, max_rounds=6)
                if r["state"]["status"] == "awaiting_human" and not r["trail"]:
                    break
            else:
                break
            st = self.pump_b1(b1, folder, edit=edit)
        return case, b1, st

    def finish_b1_v3(self, b1, case, folder, base, edit=None):
        edit = edit or v2edit()
        fill = self.seeds(base)
        st = self.pump_b1(b1, folder, edit=edit)
        for _ in range(16):
            if st["status"] == "waiting_user_rating":
                fill(b1, st["waiting_user_rating"]["step"])
            elif st["status"] == "awaiting_human":
                r = review_until_blocked(b1, case, max_rounds=6)
                if r["state"]["status"] == "awaiting_human" and not r["trail"]:
                    break
            else:
                break
            st = self.pump_b1(b1, folder, edit=edit)
        return st

    def complete_pair(self, folder, seed_a=7101, seed_b=7111, edit=None):
        a = self.new_a3(folder)
        ra = self.drive_a3(a, folder, self.seeds(seed_a), edit)
        case, b1, st, trail = self.b1_v3(folder, self.seeds(seed_b), edit)
        return a, ra, case, b1, st, trail

    @staticmethod
    def reopen(run):
        """The CLI runs in another process in real use; the in-process object caches the log tail, so reopen it after
        every CLI call that wrote to the run (a fixture matter, not an engine one)."""
        from smpf_mas.runs import open_run
        path = run.run_dir
        try:
            run.close()
        except AttributeError:
            run.ctx.memory.close()
        return open_run(path)

    def fresh(self, name):
        def unrated(files):
            for n in files["structured_needs.json"]:
                n["importance"] = None
        return self.variant(SYN[0], name, unrated)



class P3(P3Plumbing):
    # ------------------------------------------------------------------ V01 / V02 / V03 / V04
    def test_v01_to_v04_full_flow_recompute_verify_calc_sensitivity(self):
        folder = self.folder()
        a, ra, case, b1, st, trail = self.complete_pair(folder)
        self.assertEqual((ra["status"], st["status"]), ("completed", "completed"))
        docs = {}
        for name, run in (("A", a), ("B1", b1)):
            events = _events(run)
            reached = {
                "step5_consensus_imported": any(e["event_type"] == "user_rating_imported" and e.get("stage") == "step5"
                                                for e in events),
                "qfd": any(e["event_type"] == "agent_run" and e.get("stage") == "stage2" for e in events),
                "step10_consensus_imported": any(e["event_type"] == "user_rating_imported"
                                                 and e.get("stage") == "step10" for e in events),
                "soc_from_consensus": any(e["event_type"] == "user_consensus_applied" and e.get("stage") == "stage3"
                                          for e in events)}
            self.assertTrue(all(reached.values()), reached)
            gates = sorted({e.get("gate_id") for e in events if e["event_type"] == "gate_check" and e.get("gate_id")})
            if name == "B1":
                self.assertLessEqual({"G1", "G2", "G3", "G4"}, set(gates))
            res = export_run(run.run_dir)
            doc = read_json(res["x05"]["path"])
            docs[name] = (res, doc)
            self.assertEqual(res["export_check"]["status"], "pass")
            self.assertEqual((res["analysis_status"], res["ranks_publishable"]), ("complete", True))
            self.assertEqual(rx.x05_problems(doc) + rx.recompute_problems(doc), [])
            self.assertIn("R3-CANDIDATE-RULES-v3", json.dumps(doc, ensure_ascii=False))
            self.assertTrue(doc["contains_simulated"])
            self.assertEqual(os.stat(res["x05"]["path"]).st_mode & 0o777, 0o444)
            for d in doc["deliverables"]:
                path = res["pdf"] if d["kind"] == "quality_house_pdf" else res["xlsx"]
                self.assertEqual(file_sha(path), d["sha256"])
            _, xtext = workbook_text(res["xlsx"])
            ptext = pdf_text(res["pdf"])
            self.assertNotIn("團隊決策", xtext + ptext)  # no design-team method choice framing
            self.assertIn("DRAFT", Path(res["pdf"]).name)
            # V02: independent exact recomputation
            ch = exact_chain(doc)
            sc = {x["requirement_id"]: x for x in doc["scores"]}
            p = {d: F(1, 2) * ch["q"][d] + F(1, 2) * ch["s"][d] for d in ch["drs"]}
            for d in ch["drs"]:
                self.assertEqual(sc[d]["h_raw"], ch["h"][d])
                self.assertTrue(close(sc[d]["q_normalized"], ch["q"][d]))
                self.assertTrue(close(sc[d]["s_weighted"], ch["s"][d]))
                self.assertTrue(close(sc[d]["m_step12"], ch["m"][d]))
                self.assertTrue(close(sc[d]["p_step13_baseline"], p[d]))
            self.assertEqual({d: sc[d]["rank_step12_m"] for d in sc}, comp_ranks({d: float(v) for d, v in ch["m"].items()}))
            self.assertEqual({d: sc[d]["rank_step13_baseline"] for d in sc}, comp_ranks({d: float(v) for d, v in p.items()}))
            self.assertEqual({d: sc[d]["rank_qfd_only"] for d in sc}, comp_ranks({d: float(v) for d, v in ch["q"].items()}))
            sets = []
            for al in (F(1, 10), F(3, 10), F(1, 2), F(7, 10), F(9, 10)):
                pa = {d: al * ch["q"][d] + (1 - al) * ch["s"][d] for d in ch["drs"]}
                got = {d: next(y for y in sc[d]["p_step13_sensitivity"] if close(y["alpha_qfd"], al)) for d in sc}
                self.assertEqual({d: g["rank"] for d, g in got.items()}, comp_ranks({d: float(v) for d, v in pa.items()}))
                sets.append(float(al))
            self.assertEqual(sets, [0.1, 0.3, 0.5, 0.7, 0.9])
            for kname in ("rank_step12_m", "rank_step13_baseline", "rank_qfd_only"):
                self.assertTrue(all(kname in x for x in doc["scores"]))
            # the workbook shows the same step-12 ranks as X05
            rows = {r[0]: r for r in sheet_rows(res["xlsx"], "R3排序與敏感度", 3)}
            self.assertEqual({d: rows[d][10] for d in sc}, {d: sc[d]["rank_step12_m"] for d in sc})
            # V03: engine's own independent verifier through its CLI
            code, out = cli("verify-calc", run.run_dir)
            self.assertEqual(code, 0)
            if name == "B1":  # verify-calc reads the G2 / G3 gate approvals; A has none (no gates)
                self.assertEqual(out["verification_status"], "verified", out)
                self.assertEqual((out["mismatches"], out["rank_mismatches"]), ([], []))
            else:
                self.assertEqual(out["verification_status"], "not_computed", out)
            # V04: descriptive sensitivity is read-only
            def snapshot():
                return {str(p_.relative_to(run.run_dir)): hashlib.sha256(p_.read_bytes()).hexdigest()
                        for p_ in sorted(Path(run.run_dir).rglob("*"))
                        if p_.is_file() and "exports" not in p_.parts and p_.suffix not in (".sqlite-wal", ".sqlite-shm")
                        and not p_.name.endswith(("-wal", "-shm"))}
            before, log_n = snapshot(), len((run.run_dir / "execution_log.jsonl").read_text().splitlines())
            an = sensitivity.analyze(run.run_dir, [0.1, 0.3, 0.5, 0.7, 0.9])
            after = snapshot()
            changed = sorted(k for k in set(before) | set(after) if before.get(k) != after.get(k))
            # the memory READ-access audit file records reads by design; nothing else under the run may change
            self.assertEqual([c for c in changed if c != "memory_access.sqlite"], [], changed)
            self.assertEqual(log_n, len((run.run_dir / "execution_log.jsonl").read_text().splitlines()))
            self.assertIn("does not change", sensitivity.STATEMENT)
            for bad in ([-0.1], [1.2], []):
                with self.assertRaises(sensitivity.SensitivityError):
                    sensitivity.analyze(run.run_dir, bad)
            ev(f"V01-V04/{name}", "scripted engineering verification", "pass",
               stage_events=reached, gates_checked=gates, export_check=res["export_check"]["status"],
               analysis_status=res["analysis_status"], x05=res["x05"]["exchange_id"],
               x05_mode="0444", n_dr=len(ch["drs"]), h=ch["h"] and {d: int(v) for d, v in ch["h"].items()},
               ranks_m={d: sc[d]["rank_step12_m"] for d in sc}, ranks_p={d: sc[d]["rank_step13_baseline"] for d in sc},
               ranks_q={d: sc[d]["rank_qfd_only"] for d in sc}, verify_calc=out["verification_status"],
               sensitivity_files_changed_by_read_only_analysis=changed, sensitivity_keys=sorted(an.keys())[:8])
            keep(res["pdf"], f"v3_{name}_{Path(res['pdf']).name}")
            keep(res["xlsx"], f"v3_{name}_{Path(res['xlsx']).name}")
            keep(res["x05"]["path"], f"v3_{name}_{Path(res['x05']['path']).name}")
        # A and B1: same common format, same sheets/headers, X05 structure
        xa, xb = docs["A"][1], docs["B1"][1]
        self.assertEqual(sorted(xa), sorted(xb))
        self.assertEqual(sorted(xa["r3_audit"]), sorted(xb["r3_audit"]))
        # A and B1 on identical input and seeds differ only in the gates: same DR set, same relation matrix
        self.assertEqual([r["requirement_id"] for r in xa["requirements"]], [r["requirement_id"] for r in xb["requirements"]])
        b1.close()

    def test_v10_three_rankings_that_differ_are_each_recomputed(self):
        """The V01 fixture's three rankings coincide; search the generator seeds for a Step 5 / Step 10 consensus whose
        Q-only, Step-12 M and Step-13 P rankings differ, and verify the exact recomputation there (engineering only)."""
        found = None
        for seed in range(7701, 7741, 2):
            folder = self.fresh(f"p3_v10_{seed}")
            a = self.new_a3(folder)
            res = self.drive_a3(a, folder, self.seeds(seed))
            self.assertEqual(res["status"], "completed")
            out = export_run(a.run_dir)
            doc = read_json(out["x05"]["path"])
            sc = doc["scores"]
            kinds = {tuple(x[k] for x in sc) for k in ("rank_qfd_only", "rank_step12_m", "rank_step13_baseline")}
            if len(kinds) >= 2:
                ch, sc_ = check_numbers(self, doc)
                self.assertEqual(rx.x05_problems(doc) + rx.recompute_problems(doc), [])
                found = {"seed": seed, "rank_q": {d: sc_[d]["rank_qfd_only"] for d in sc_},
                         "rank_m": {d: sc_[d]["rank_step12_m"] for d in sc_},
                         "rank_p": {d: sc_[d]["rank_step13_baseline"] for d in sc_},
                         "sensitivity_ranks": {d: [y["rank"] for y in sc_[d]["p_step13_sensitivity"]] for d in sc_}}
                break
        if not found:
            ev("V10", "scripted engineering verification", "not_reached",
               reason="no seed in 7701..7739 gave differing rankings on the 3-DR fixture")
            self.skipTest("no differing-rankings seed found")
        ev("V10", "scripted engineering verification", "pass", **found)

    # ------------------------------------------------------------------ V05 G3 / G2 exclusion (B1) - DEFECT REPRODUCTION
    def _exclusion_run(self, cfg_factory, gate, label):
        folder = self.fresh(f"p3_v05_{label}")
        base = v2edit()

        def qc(task, out):
            base(task, out)
            if task == "semantic_qc" and out["gate_id"] == gate:
                out["findings"].append({"subject": "DR01", "code": "OTHER", "message": "scripted finding for the "
                                        "exclusion fixture", "evidence_ids": []})
                for c in out["checklist_results"]:
                    if c["item_id"] == "DR01":
                        c["verdict"] = "finding"
        case, b1 = self.mas(folder, config=cfg_factory(), backend=ClaudeCodeTaskBackend())
        st, trail = self.pump_b1(b1, folder, edit=qc), []
        for i in range(12):
            if st["status"] == "waiting_user_rating":
                fill_consensus(b1, seed=7200 + i)
            elif st["status"] == "awaiting_human":
                r = review_until_blocked(b1, case, max_rounds=6, exclusions={gate: ["DR01"]})
                trail += r["trail"]
                if r["state"]["status"] == "awaiting_human" and not r["trail"]:
                    break
            else:
                break
            st = self.pump_b1(b1, folder, edit=qc)
        issues = [(x["code"], x["subject"], x["waivable"]) for x in b1.requests()[0]["issues"]] \
            if st["status"] == "awaiting_human" else []
        return b1, st, trail, issues

    def test_v05_exclusion_in_b1_under_r3_completes(self):
        """ENG-P3-01 (found by this module on 0.29.1, corrected in 0.29.2): an explicit 'not evaluated' exclusion of a DR
        at G2 or G3 in a B1 run under any R3 rule set (v1, v2, v3 alike) used to leave the run stuck at G2:
        rules_v0107's link check reported R3_EVIDENCE_LINK_INVALID ('not an active DR', non-waivable) for the stage-2
        output's evidence_links to the excluded DR while the revision scope authorised no item for them. 0.29.2 keeps
        such links as history, so the run now completes. The full post-exclusion verification (renormalised Q, SOC,
        rankings, exports, history kept, links to unknown DRs still refused) is tests/test_r3_eng_p3_01.py. The
        scripted translator repeats its answer; a live agent is not tested."""
        from tests.test_r3_v3 import V2 as V2cfg
        out = {}
        for label, factory, gate in (("v3_g3", V3, "G3"), ("v3_g2", V3, "G2"), ("v2_g3", V2cfg, "G3")):
            b1, st, trail, issues = self._exclusion_run(factory, gate, label)
            out[label] = {"final": f"{st['status']}@{st.get('phase')}", "decision_trail": trail, "open_issues": issues}
            self.assertEqual(trail[0], (gate, "explicitly_not_evaluate", ["DR01"]))
            self.assertEqual(st["status"], "completed", (label, issues))  # 0.29.1: awaiting_human @ G2 (the defect)
            self.assertNotIn(("R3_EVIDENCE_LINK_INVALID", "evidence_links", False), issues)
            self.assertTrue(b1.ctx.log.verify()[0])  # the log chain still holds
            b1.close()
        ev("V05", "scripted engineering verification", "pass", runs=out,
           corrected="ENG-P3-01 (engine 0.29.2)", details="tests/test_r3_eng_p3_01.py")

    # ------------------------------------------------------------------ V06 SOC / consensus negatives
    def test_v06_unrated_is_not_zero_and_bad_consensus_is_refused(self):
        folder = self.folder()
        case, b1, st, _ = self.b1_v3(folder, None)  # stop at the first user-rating pause (Step 5)
        self.assertEqual(st["status"], "waiting_user_rating")
        w = waiting(b1)
        self.assertEqual(w["step"], 5)
        sim = consensus.simulate_file(b1.ctx, b1.run_dir, 5, 7301, now_iso())
        raw = json.loads(Path(sim["file"]).read_text(encoding="utf-8"))

        def refused(doc, label, needle):
            f = Path(sim["file"]).with_name(label + ".json")
            f.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
            with self.assertRaises(consensus.ConsensusError) as cm:
                consensus.import_file(b1.ctx, b1.run_dir, str(f), "p3-negative", now_iso())
            self.assertIn(needle, str(cm.exception))
            self.assertEqual(waiting(b1)["step"], 5)  # still waiting: nothing was stored, nothing filled in
            return str(cm.exception).splitlines()[1][:140]
        out = {}
        d1 = copy.deepcopy(raw)
        d1["records"] = d1["records"][1:]  # a missing cell (an unrated UR)
        out["missing_record"] = refused(d1, "neg_missing", "V-05")
        d2 = copy.deepcopy(raw)
        d2["records"][0]["consensus_score"] = 3.0  # float where an integer is required
        out["float_score"] = refused(d2, "neg_float", "V-07")
        d3 = copy.deepcopy(raw)
        d3["responds_to"]["file_sha256"] = "0" * 64
        out["wrong_pending_hash"] = refused(d3, "neg_hash", "V-02")
        d4 = copy.deepcopy(raw)
        d4["evaluation_mode"] = "FORMAL"
        d4["contains_simulated"] = True
        with self.assertRaises(consensus.ConsensusError):
            f = Path(sim["file"]).with_name("neg_formal.json")
            f.write_text(json.dumps(d4, ensure_ascii=False), encoding="utf-8")
            consensus.import_file(b1.ctx, b1.run_dir, str(f), "p3-negative", now_iso())
        out["formal_with_simulated"] = "refused"
        refusals = [e for e in _events(b1) if e["event_type"] == "user_rating_import_refused"]
        self.assertGreaterEqual(len(refusals), 4)
        # engine-side: with Step 5 unanswered the run has no k, no QFD numbers, no S, no ranks (never 0)
        self.assertFalse(any(e["event_type"] == "user_rating_imported" for e in _events(b1)))
        cli("r3-stop", b1.run_dir, "--reason", "no_consensus", "--by", "researcher-test", "--note", "P3 fixture: stop "
            "while Step 5 is unanswered (test, not a researcher decision)")
        res = export_run(b1.run_dir)
        doc = read_json(res["x05"]["path"])
        self.assertEqual((res["analysis_status"], res["ranks_publishable"]), ("partial", False))
        self.assertEqual({n["importance"] for n in doc["needs"]}, {None})
        self.assertEqual({n["importance_status"] for n in doc["needs"]}, {"waiting_user_rating"})
        self.assertEqual(doc["scores"], [])
        self.assertEqual(rx.x05_problems(doc), [])
        ev("V06", "scripted engineering verification", "pass", refusals=out, refusal_events=len(refusals),
           partial_status=res["analysis_status"], importance_values=sorted({str(n["importance"]) for n in doc["needs"]}),
           scores=len(doc["scores"]), note="r3-stop here is a test call, not a researcher's decision")
        b1.close()

    def test_v06b_step10_unanswered_is_partial_and_shows_no_ranks(self):
        """Step 5 answered, Step 10 never answered: the SOC values are missing (never 0), the stage-2 QFD numbers stay
        labelled, and no rank is published."""
        folder = self.folder()
        a = self.new_a3(folder)
        res = self.drive_a3(a, folder, lambda run, step: fill_consensus(run, seed=7311) if step == 5 else None)
        for _ in range(3):
            if res["status"] == "waiting_user_rating" and res["waiting_user_rating"]["step"] == 5:
                fill_consensus(a, seed=7311)
                res = self.drive_a3(a, folder, None)
        self.assertEqual((res["status"], res["waiting_user_rating"]["step"]), ("waiting_user_rating", 10))
        cli("r3-stop", a.run_dir, "--reason", "no_consensus", "--by", "researcher-test", "--note", "P3 fixture: Step 10 "
            "unanswered (test call, not a researcher decision)")
        out = export_run(a.run_dir)
        doc = read_json(out["x05"]["path"])
        self.assertEqual((out["analysis_status"], out["ranks_publishable"]), ("partial", False))
        for x in doc["scores"]:
            self.assertEqual((x["rank_qfd_only"], x["rank_step12_m"], x["rank_step13_baseline"],
                              x["p_step13_sensitivity"]), (None, None, None, []))
            self.assertIsNone(x.get("s_weighted"))  # an unevaluated SOC value is missing, not 0
        self.assertEqual(rx.x05_problems(doc), [])
        ev("V06b", "scripted engineering verification", "pass", analysis_status=out["analysis_status"],
           n_scores=len(doc["scores"]), s_weighted=[x.get("s_weighted") for x in doc["scores"]],
           ranks_all_none=True)

    # ------------------------------------------------------------------ V07 mandatory review (A and B1, v3)
    def _tagged_pair(self, folder):
        edit = v2edit(tag_dr02)
        a = self.new_a3(folder)
        ra = self.drive_a3(a, folder, self.seeds(7401), edit)
        case, b1, st, _ = self.b1_v3(folder, self.seeds(7411), edit)
        return edit, a, ra, case, b1, st

    def test_v07_mandatory_review_recorded_never_waited_for_refusals_block_and_test_record(self):
        """Engine 0.36.0 (research-output rule): the mandatory safety review is recorded, never waited for. A and B1
        complete without it and export the research output with the pending review MARKED; a review recorded before the
        run ends keeps its refusal rules; a block outcome is marked and never read as a pass; the TEST records here
        are mechanism tests only (reviewer id TEST-NOT-A-PERSON), never anyone's review."""
        folder = self.folder()
        edit = v2edit(tag_dr02)
        # 1. no review at all: both conditions complete and export; the review is pending (marked, not passed)
        a = self.new_a3(folder)
        ra = self.drive_a3(a, folder, self.seeds(7401), edit)
        case, b1, st, _ = self.b1_v3(folder, self.seeds(7411), edit)
        self.assertEqual((ra["status"], st["status"]), ("completed", "completed"))
        pending_export = {}
        for name, run in (("A", a), ("B1", b1)):
            out = export_run(run.run_dir)
            self.assertEqual((out["analysis_status"], out["ranks_publishable"]), ("complete", True))
            doc = read_json(out["x05"]["path"])
            self.assertEqual([m["status"] for m in doc["release"]["mandatory_reviews"]], ["pending"])
            self.assertEqual(rx.x05_problems(doc) + rx.recompute_problems(doc), [])
            self.assertIn("研究用輸出", doc["note"])
            with self.assertRaises(SystemExit):  # a finished run refuses a late review (RR-13)
                cli("safety-review", run.run_dir, "--requirement", "DR02", "--category", "safety", "--outcome",
                    "pass", "--reviewer-id", "TEST-NOT-A-PERSON", "--reviewer-role", "safety_reviewer",
                    "--rationale", "SYNTHETIC TEST RECORD")
            pending_export[name] = doc["release"]["analysis_status"]
        # 2. refusal rules still hold for a review recorded while the run is open (the Step-10 pause)
        refusals = {}
        folder_r = self.fresh("p3_v07_refusals")
        a_r = self.new_a3(folder_r)
        self.a3_to_step10(a_r, folder_r, 7421, edit)
        case_r, b1_r, st_r = self.b1_v3_to_step10(folder_r, 7431, edit)
        self.assertEqual(st_r["status"], "waiting_user_rating")
        for name, run in (("A", a_r), ("B1", b1_r)):
            def attempt(label, *extra, role="safety_reviewer", req="DR02", cat="safety", outcome="pass",
                        rid="TEST-NOT-A-PERSON", rationale="SYNTHETIC TEST RECORD"):
                with self.assertRaises(SystemExit):
                    cli("safety-review", run.run_dir, "--requirement", req, "--category", cat, "--outcome", outcome,
                        "--reviewer-id", rid, "--reviewer-role", role, "--rationale", rationale, *extra)
                refusals.setdefault(name, []).append(label)
            attempt("conditional_without_conditions", outcome="conditional")
            attempt("tag_does_not_exist", req="DR01")
            attempt("empty_rationale", rationale="")
            attempt("simulated_role_without_authorization", role="simulated_safety_reviewer")
            attempt("authorization_on_a_person_role", "--simulated-authorization-text", "x")
            if name == "A":
                a_r = run = self.reopen(a_r)
            else:
                b1_r = run = self.reopen(b1_r)
            self.assertEqual(run.advance()["status"], "waiting_user_rating")  # a refusal changes nothing
            self.assertTrue([e for e in _events(run) if e["event_type"] == "safety_review_refused"])
        # 3. block outcome: marked, never a pass; the run completes and the ranks are published
        blocked = {}
        for name, run in (("A", a_r), ("B1", b1_r)):
            cli("safety-review", run.run_dir, "--requirement", "DR02", "--category", "safety", "--outcome", "block",
                "--reviewer-id", "TEST-NOT-A-PERSON", "--reviewer-role", "safety_reviewer",
                "--rationale", "SYNTHETIC TEST RECORD: block")
            # engine 0.30.0 (O-P3-02): a later ORDINARY pass after the block is refused (RR-03); only a re_review lifts it
            with self.assertRaises(SystemExit) as refused_pass:
                cli("safety-review", run.run_dir, "--requirement", "DR02", "--category", "safety", "--outcome", "pass",
                    "--reviewer-id", "TEST-NOT-A-PERSON", "--reviewer-role", "safety_reviewer",
                    "--rationale", "SYNTHETIC TEST RECORD: pass after block")
            self.assertIn("RR-03", str(refused_pass.exception))
        a_r = self.reopen(a_r)
        b1_r = self.reopen(b1_r)
        ra_r = self.drive_a3(a_r, folder_r, self.seeds(7421), edit)
        st_r = self.finish_b1_v3(b1_r, case_r, folder_r, 7431, edit)
        self.assertEqual((ra_r["status"], st_r["status"]), ("completed", "completed"))
        for name, run in (("A", a_r), ("B1", b1_r)):
            rel = cli("r3-release", run.run_dir)[1]
            self.assertEqual((rel["analysis_status"], rel["safety_open"]["reviews_blocked"]), ("complete", ["DR02:safety"]))
            out = export_run(run.run_dir)
            self.assertTrue(out["ranks_publishable"])
            doc = read_json(out["x05"]["path"])
            self.assertEqual([m["status"] for m in doc["release"]["mandatory_reviews"]], ["blocked"])
            self.assertIn("block（未解決，不是通過）", doc["note"])
            blocked[name] = doc["release"]["analysis_status"]
        # 4. the pass path: a review recorded before the end shows as passed
        fa = self.fresh("p3_v07_pass_a")
        a4 = self.new_a3(fa)
        self.a3_to_step10(a4, fa, 7441, edit)
        cli("safety-review", a4.run_dir, "--requirement", "DR02", "--category", "safety", "--outcome", "pass",
            "--reviewer-id", "TEST-NOT-A-PERSON", "--reviewer-role", "safety_reviewer",
            "--rationale", "SYNTHETIC TEST RECORD: pass")
        a4 = self.reopen(a4)
        self.assertEqual(self.drive_a3(a4, fa, self.seeds(7441), edit)["status"], "completed")
        r4 = export_run(a4.run_dir)
        d4 = read_json(r4["x05"]["path"])
        revs = d4["release"]["mandatory_reviews"]
        self.assertEqual([(r["status"], r["reviewer_role"]) for r in revs], [("passed", "safety_reviewer")])
        self.assertEqual(d4["release"]["analysis_status"], "complete")
        self.assertEqual(rx.x05_problems(d4) + rx.recompute_problems(d4), [])
        ev("V07", "scripted engineering verification (TEST records, not a human review)", "pass",
           no_review_release=pending_export, refusals=refusals, block_release=blocked,
           a_pass_release=d4["release"]["analysis_status"],
           disclosure="reviewer id TEST-NOT-A-PERSON, rationale SYNTHETIC TEST RECORD: mechanism test only")
        for run in (b1, b1_r):
            run.close()

    # ------------------------------------------------------------------ V08 X05 program rules / seal
    def test_v08_x05_program_rules_seal_and_reseal(self):
        folder = self.folder()
        a = self.new_a3(folder)
        self.assertEqual(self.drive_a3(a, folder, self.seeds(7501))["status"], "completed")
        good = rx.sealed_results(rx.gather(a.run_dir), [], "EXP-P3")
        self.assertEqual(rx.x05_problems(good) + rx.recompute_problems(good), [])

        def bad(change):
            doc = json.loads(json.dumps(good))
            change(doc)
            return " | ".join(rx.x05_problems(doc) + rx.recompute_problems(doc))
        cases = {
            "V-12 ranks on a partial status": ("V-12", lambda d: d["release"].update(analysis_status="partial")),
            "V-09 sensitivity set dropped": ("V-09", lambda d: d["scores"][0]["p_step13_sensitivity"].pop()),
            "V-06 FORMAL with simulated": ("V-06", lambda d: d.update(evaluation_mode="FORMAL")),
            "V-10 SOC weights not summing to 1": ("V-10", lambda d: d["weights"]["soc_weights"].update(comprehensibility=0.9)),
            "V-08 unknown evidence id": ("V-08", lambda d: d["needs"][0]["evidence_ids"].append("E999")),
            "V-07 non-integer importance": ("V-07", lambda d: d["needs"][0].update(importance=3.0)),
            "V-13 consensus score out of range": ("V-13", lambda d: d["r3_audit"]["rating_records"][0].update(consensus_score=6)),
            "V-11 rank differs from pinned recompute": ("V-11", lambda d: d["scores"][0].update(rank_step12_m=99)),
            "V-11 M value altered": ("V-11", lambda d: d["scores"][0].update(m_step12=0.123)),
            "schema: unknown condition": ("schema", lambda d: d.update(condition="B2")),
        }
        results = {}
        for label, (needle, change) in cases.items():
            msg = bad(change)
            self.assertIn(needle, msg, label)
            results[label] = needle
        doc = json.loads(json.dumps(good))
        doc["scores"][0]["rank_step12_m"] = 99
        with self.assertRaisesRegex(rx.SealRefused, "V-11"):
            rx.seal(a.ctx, a.run_dir, doc)
        self.assertFalse((a.run_dir / rx.SEALED_DIR).exists())  # nothing was sealed by the refused attempt
        first = export_run(a.run_dir)
        again = export_run(a.run_dir)
        self.assertNotEqual(first["x05"]["exchange_id"], again["x05"]["exchange_id"])
        self.assertTrue(os.path.exists(first["x05"]["path"]))  # the earlier seal is kept
        mode = stat.S_IMODE(os.stat(first["x05"]["path"]).st_mode)
        self.assertEqual(mode, 0o444)
        with self.assertRaises(PermissionError):
            with open(first["x05"]["path"], "ab") as fh:
                fh.write(b" ")
        sealed_n = sum(1 for e in _events(a) if e["event_type"] == "r3_x05_sealed")
        self.assertEqual(sealed_n, 2)
        ev("V08", "scripted engineering verification", "pass", refused_documents=results,
           refused_seal_left_no_file=True, reseal_new_id=True, sealed_mode="0444", write_to_sealed="PermissionError",
           r3_x05_sealed_events=sealed_n)

    # ------------------------------------------------------------------ V09 website exchange (local only)
    @unittest.skipUnless(web_ready(), "set SMPF_R3_WEB_FIXTURE=1 and SMPF_R3_WEB_FIXTURE_OUT, container up")
    def test_v09_website_exchange_step5_step10_x05_and_refusals(self):
        out = Path(os.environ["SMPF_R3_WEB_FIXTURE_OUT"])
        out.mkdir(parents=True, exist_ok=True)

        class WebNoReset(Web):
            def sealed(self, path, tag):  # never reset the test database; a refusal is a result, not a retry
                name = Path(path).name
                subprocess.run(["docker", "cp", path, f"smpf-eval-web-web-1:/tmp/b13/{name}"], check=True)
                res = self._php("sealed", name)
                self.records.append({"tag": tag, "x05": name, "web": res})
                return res
        web = WebNoReset(out)
        stamp = now_iso()[11:19].replace(":", "")
        results = {"scope": "scripted engineering verification of the local website exchange (test database "
                             "smpf_eval_test, no reset, fresh case ids); SIMULATED_USER_CONSENSUS values entered "
                             "unchanged; no person rated anything", "runs": {}, "negatives": {}}
        docs = {}
        for cond, base in (("A", 7601), ("B1", 7611)):
            case_id = f"SYN_P3V3_{cond}_{stamp}"

            def renamed(files, case_id=case_id):
                text = json.dumps(files, ensure_ascii=False).replace("SYN_A_SLEEP", case_id)
                files.clear()
                files.update(json.loads(text))
                for n in files["structured_needs.json"]:
                    n["importance"] = None
            folder = self.variant(SYN[0], f"p3web_{cond}", renamed)
            fill = lambda run, step, cond=cond, base=base: web.consensus(  # noqa: E731
                run, base if step == 5 else base + 1, f"SIMULATED-SEED{base if step == 5 else base + 1}", False,
                f"{cond}_step{step}")
            if cond == "A":
                run = self.new_a3(folder)
                st = self.drive_a3(run, folder, fill)
            else:
                case, run, st, _ = self.b1_v3(folder, fill)
            self.assertEqual(st["status"], "completed", st)
            res = export_run(run.run_dir)
            doc = read_json(res["x05"]["path"])
            self.assertEqual(rx.x05_problems(doc) + rx.recompute_problems(doc), [])
            x05 = out / f"{cond}_{Path(res['x05']['path']).name}"
            x05.write_bytes(Path(res["x05"]["path"]).read_bytes())
            for k in ("pdf", "xlsx"):
                (out / f"{cond}_{Path(res[k]).name}").write_bytes(Path(res[k]).read_bytes())
            sealed = web.sealed(str(x05), f"{cond}_X05")
            docs[cond] = (doc, x05)
            via = [w for w in web.records if "step" in w and w["tag"].startswith(cond)]
            results["runs"][cond] = {
                "case_id": case_id, "status": st["status"], "x05": res["x05"]["exchange_id"],
                "step5_step10_via_website": [(w["tag"], w.get("path"), w.get("import_result")) for w in via],
                "website_outcome": sealed.get("outcome"), "website_errors": sealed.get("errors"),
                "tabs": sealed.get("tabs"), "records": sealed.get("records"),
                "stored_sha256_equals_file": sealed.get("stored_sha256") == file_sha(x05),
                "analysis_status": sealed.get("analysis_status"), "contains_simulated": sealed.get("contains_simulated")}
            self.assertEqual(sealed.get("outcome"), "accepted", sealed)
            self.assertTrue(all(w.get("path") == "website" for w in via), via)
            self.assertTrue(all(t["status"] == 200 for t in (sealed.get("tabs") or {}).values()), sealed.get("tabs"))
            if cond == "B1":
                run.close()
        # negatives against the website (each file is a modified COPY of a sealed X05; nothing here is re-sealed)
        docA, fA = docs["A"]
        docB, _ = docs["B1"]

        def neg(label, change, expect):
            d = json.loads(json.dumps(docA))
            change(d)
            n = int(hashlib.sha256((label + stamp + docA['run_id']).encode()).hexdigest()[:12], 16)
            d["exchange_id"] = f"X05-{n:012X}"
            f = out / f"NEG_{label}.json"
            f.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
            r = web.sealed(str(f), f"NEG_{label}")
            errs = " | ".join(r.get("errors") or [])
            warns = " | ".join(r.get("warnings") or [])
            outcome = r.get("outcome")
            kind = "refused" if outcome != "accepted" else "accepted_with_warning"
            results["negatives"][label] = {"outcome": outcome, "kind": kind, "expected_rule": expect,
                                           "errors": (r.get("errors") or [])[:3],
                                           "rule_in_errors": expect in errs, "rule_in_warnings": expect in warns,
                                           "warnings": [w for w in (r.get("warnings") or []) if expect in w][:2]}
            # the tampered copy is either refused by the rule, or (website-side non-locking checks) stored WITH the
            # rule named in its warnings; a silent acceptance would be a failure
            self.assertTrue(expect in errs or expect in warns or expect in json.dumps(r.get("raw_stdout", ""),
                                                                                      ensure_ascii=False), (label, r))
        neg("rank_changed", lambda d: d["scores"][0].update(rank_step12_m=99), "V-11")
        neg("sensitivity_set_dropped", lambda d: d["scores"][0]["p_step13_sensitivity"].pop(), "V-09")
        neg("formal_with_simulated", lambda d: d.update(evaluation_mode="FORMAL"), "V-06")
        neg("weights_not_one", lambda d: d["weights"]["soc_weights"].update(comprehensibility=0.9), "V-10")
        neg("unknown_evidence_ref", lambda d: d["needs"][0]["evidence_ids"].append("E999"), "V-08")
        neg("ranks_on_partial", lambda d: d["release"].update(analysis_status="partial"), "V-12")
        neg("condition_swapped_same_run", lambda d: d.update(condition="B1"), "V-04")
        neg("anonymous_version_swapped", lambda d: d.update(anonymous_version_id=docB["anonymous_version_id"]), "V-04")
        again = web.sealed(str(docs["A"][1]), "A_X05_again")  # the very same file twice: idempotent, not a duplicate
        results["negatives"]["same_file_twice"] = {"outcome": again.get("outcome"), "errors": (again.get("errors") or [])[:2]}
        (out / "P3_WEB_RESULT.json").write_text(json.dumps({"summary": results, "website_records": web.records},
                                                           ensure_ascii=False, indent=1), encoding="utf-8")
        ev("V09", "scripted engineering verification (local website, test database, no reset)", "pass", **results)


if __name__ == "__main__":
    unittest.main()
