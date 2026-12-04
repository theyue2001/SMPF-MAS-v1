"""Engine 0.27.1, RD-R3-B14-REVIEW-20261203 section 4: controlled ENGINEERING fixtures for the stages after G1 under
R3-CANDIDATE-RULES-v2 (Step 5, QFD, G2, Step 10, SOC, G3, G4, X05, website exchange, Quality House export).

What these fixtures are and are not:
- They run the real engine, with its real gates, on the synthetic engineering case of the test suite (not the R3
  laundry case of the A / B1 development builds). Agent answers are scripted (tests.r3_helpers.answer), every B1 gate
  decision is the scripted SYNTHETIC reviewer (reviewer_role synthetic_test_reviewer, synthetic cases only), every
  consensus value comes from the registered SIMULATED_USER_CONSENSUS generator.
- They are engineering evidence that the downstream pipeline works under v2. They are NOT end-to-end experimental
  evidence, are never compared with A / B1 build results, and do not bypass any gate of an A / B1 run.
- Formulas, scales, weights, ranking policies and authority boundaries are the engine's own; nothing is overridden.

The website half (Step 5 / Step 10 through the local smpf-eval-web, X05 into its test database) runs only when
SMPF_R3_WEB_FIXTURE=1 and the container is reachable; it writes its records to SMPF_R3_WEB_FIXTURE_OUT.
"""
import json
import os
import subprocess
import unittest
from pathlib import Path

from smpf_mas import consensus
from smpf_mas import r3_export as rx
from smpf_mas.agents.backends import ClaudeCodeTaskBackend
from smpf_mas.cases import load_case
from smpf_mas.exports.runner import export_run
from smpf_mas.reviewer import review_until_blocked
from smpf_mas.util import now_iso, read_json

from tests.r3_helpers import answer, fill_consensus, waiting
from tests.helpers import submit_output
from tests.test_r3_b7 import Base
from tests.test_r3_gov_v2_flows import V2, v2edit

WEB = "smpf-eval-web-web-1"
WEB_HELPER = Path(__file__).resolve().parents[1] / "pilot_testing" / "R3_C_SEMANTIC_LIVE_20261130" / \
    "build13_engine_0.27.0_v2_rcc2" / "web" / "b13_web.php"
STAGE_EVENTS = {
    "Step 5 consensus imported": lambda e: e["event_type"] == "user_rating_imported" and e.get("stage") == "step5",
    "QFD (stage 2 output)": lambda e: e["event_type"] == "agent_run" and e.get("stage") == "stage2",
    "Step 10 consensus imported": lambda e: e["event_type"] == "user_rating_imported" and e.get("stage") == "step10",
    "SOC from the users' consensus (stage 3)": lambda e: e["event_type"] == "user_consensus_applied"
    and e.get("stage") == "stage3",
}


def _events(run) -> list:
    return [json.loads(x) for x in (run.run_dir / "execution_log.jsonl").read_text(encoding="utf-8").splitlines()]


class Web:
    """The local website half (engineering): pending list in, generator values entered unchanged, X02 / X04 out."""

    def __init__(self, out: Path):
        self.out = out
        self.records = []
        subprocess.run(["docker", "exec", WEB, "mkdir", "-p", "/tmp/b13"], check=True)
        helper = WEB_HELPER
        db = os.environ.get("SMPF_R3_WEB_DB")
        if db:  # run against a newly created isolated test database instead of the smpf_eval_test fixture database
            if not db.endswith("_test") or db == "smpf_eval_test":
                raise RuntimeError("SMPF_R3_WEB_DB must be a new database whose name ends with _test (not smpf_eval_test)")
            import tempfile
            tmp = Path(tempfile.mkdtemp()) / "b13_web.php"
            tmp.write_text(WEB_HELPER.read_text(encoding="utf-8").replace("smpf_eval_test", db), encoding="utf-8")
            helper = tmp
        subprocess.run(["docker", "cp", str(helper), f"{WEB}:/tmp/b13/b13_web.php"], check=True)

    def _php(self, *args) -> dict:
        p = subprocess.run(["docker", "exec", WEB, "php", "/tmp/b13/b13_web.php", *args], capture_output=True,
                           text=True)
        try:
            doc = json.loads(p.stdout)
        except json.JSONDecodeError:
            doc = {"raw_stdout": p.stdout[-2000:], "stderr": p.stderr[-2000:]}
        doc["exit"] = p.returncode
        return doc

    def consensus(self, run, seed: int, group: str, reset: bool, tag: str) -> dict:
        w = waiting(run)
        step = w["step"]
        sim = consensus.simulate_file(run.ctx, run.run_dir, step, seed, now_iso())
        pending = run.run_dir / consensus.EXCHANGE_DIR / f"{sim['responds_to']}.json"
        gen = Path(sim["file"])
        for f in (pending, gen):
            subprocess.run(["docker", "cp", str(f), f"{WEB}:/tmp/b13/{f.name}"], check=True)
        res = self._php("pending", pending.name, gen.name, group, "1" if reset else "0")
        rec = {"tag": tag, "step": step, "seed": seed, "pending": pending.name, "generator": gen.name, "web": res}
        if res.get("exit") == 0 and (res.get("export") or {}).get("file"):
            name = res["export"]["file"]
            local = self.out / f"{tag}_{name}"
            subprocess.run(["docker", "cp", f"{WEB}:/tmp/b13/{name}", str(local)], check=True)
            imp = consensus.import_file(run.ctx, run.run_dir, str(local), "engineering-fixture (website export)",
                                        now_iso())
            rec.update(path="website", imported=local.name, import_result={k: imp.get(k) for k in
                                                                            ("status", "exchange_id", "step")})
        else:  # the registered fallback: the generator file itself, labelled
            imp = consensus.import_file(run.ctx, run.run_dir, str(gen), "engineering-fixture (website refused)",
                                        now_iso())
            rec.update(path="fallback_generator_file", import_result={k: imp.get(k) for k in
                                                                       ("status", "exchange_id", "step")})
        self.records.append(rec)
        return rec

    def sealed(self, path: str, tag: str) -> dict:
        name = Path(path).name
        subprocess.run(["docker", "cp", path, f"{WEB}:/tmp/b13/{name}"], check=True)
        res = self._php("sealed", name)
        if res.get("outcome") != "accepted" and any("V-04" in e for e in res.get("errors") or []):
            first = res
            subprocess.run(["docker", "exec", WEB, "php", "-r", "require '/var/www/app/src/bootstrap.php'; "
                            "require APP_ROOT . '/tests/lib.php'; reset_db();"], check=True)
            res = self._php("sealed", name)
            res["first_try"] = {k: first.get(k) for k in ("outcome", "errors")}
            res["test_database_reset"] = True
        self.records.append({"tag": tag, "x05": name, "web": res})
        return res


def web_ready() -> bool:
    if os.environ.get("SMPF_R3_WEB_FIXTURE") != "1" or not os.environ.get("SMPF_R3_WEB_FIXTURE_OUT"):
        return False
    try:
        p = subprocess.run(["docker", "exec", WEB, "true"], capture_output=True, timeout=20)
    except (OSError, subprocess.TimeoutExpired):
        return False
    return p.returncode == 0 and WEB_HELPER.exists()


class DownstreamV2(Base):
    def new_a_v2(self, folder):
        from smpf_mas.baseline import BaselineRun
        return BaselineRun.create(load_case(folder), ClaudeCodeTaskBackend(), V2(), self.runs)

    def drive_a_v2(self, run, folder, fill, max_rounds=40):
        res = None
        for _ in range(max_rounds):
            res = run.advance()
            if res["status"] == "waiting_user_rating":
                fill(run, res["waiting_user_rating"]["step"])
                continue
            if res["status"] != "awaiting_agent":
                break
            for t in res["pending_agent_tasks"]:
                pk = read_json(t["packet_path"])
                submit_output(pk, json.dumps(answer(folder, pk, edit=v2edit()), ensure_ascii=False), encoding="utf-8")
        return res

    def complete_b1_v2(self, folder, fill):
        case, b1 = self.mas(folder, config=V2(), backend=ClaudeCodeTaskBackend())
        trail = []
        st = self.pump_b1(b1, folder, edit=v2edit())
        for _ in range(14):
            if st["status"] == "waiting_user_rating":
                fill(b1, st["waiting_user_rating"]["step"])
            elif st["status"] == "awaiting_human":
                trail += review_until_blocked(b1, case, max_rounds=5)["trail"]
            else:
                break
            st = self.pump_b1(b1, folder, edit=v2edit())
        return b1, st, trail

    def check_run(self, name, run):
        ev = _events(run)
        reached = {k: any(f(e) for e in ev) for k, f in STAGE_EVENTS.items()}
        gates = sorted({e.get("gate_id") for e in ev if e["event_type"] == "gate_check" and e.get("gate_id")})
        res = export_run(run.run_dir)
        doc = read_json(res["x05"]["path"])
        rec = {"condition": name, "status": run.state()["status"] if hasattr(run, "pump") else None,
               "reached": reached, "gates_checked": gates, "export_check": res["export_check"]["status"],
               "analysis_status": res["analysis_status"], "ranks_publishable": res["ranks_publishable"],
               "x05": res["x05"]["exchange_id"], "x05_problems": rx.x05_problems(doc) + rx.recompute_problems(doc),
               "ruleset_v2_in_x05": "R3-CANDIDATE-RULES-v2" in json.dumps(doc, ensure_ascii=False),
               "pdf": res["pdf"], "xlsx": res["xlsx"], "x05_path": res["x05"]["path"]}
        return rec, res, doc


class DownstreamEngineering(DownstreamV2):
    def test_v2_a_and_b1_reach_g4_export_and_x05(self):
        folder = self.folder()
        a = self.new_a_v2(folder)
        res_a = self.drive_a_v2(a, folder, lambda run, step: fill_consensus(run, seed=5901 if step == 5 else 5902))
        self.assertEqual(res_a["status"], "completed", res_a)
        b1, st, trail = self.complete_b1_v2(folder, lambda run, step: fill_consensus(
            run, seed=5911 if step == 5 else 5912))
        self.assertEqual(st["status"], "completed", st)
        self.assertTrue(all(t[1] in ("accept", "provide_input", "explicitly_not_evaluate") for t in trail), trail)
        for name, run in (("A", a), ("B1", b1)):
            rec, res, doc = self.check_run(name, run)
            self.assertTrue(all(rec["reached"].values()), rec["reached"])
            if name == "B1":
                self.assertLessEqual({"G1", "G2", "G3", "G4"}, set(rec["gates_checked"]))
            self.assertEqual(rec["export_check"], "pass")
            self.assertEqual((rec["analysis_status"], rec["ranks_publishable"]), ("complete", True))
            self.assertEqual(rec["x05_problems"], [])
            self.assertTrue(rec["ruleset_v2_in_x05"])
            self.assertEqual(doc["condition"], name)
            self.assertTrue(doc["contains_simulated"])
            for k in ("rank_step12_m", "rank_step13_baseline", "rank_qfd_only"):  # all three rankings, none chosen
                self.assertTrue(all(k in x for x in doc["scores"]), k)
            self.assertTrue(Path(rec["pdf"]).exists() and Path(rec["xlsx"]).exists())
        b1.close()

    def test_v2_g4_mandatory_review_wait_and_record(self):
        """G4 under v2: a mandatory (safety) tag makes A and B1 wait for the same named review record; the run
        completes only after it. The record here is a TEST record on the synthetic engineering case (the test suite's
        convention, as test_r3_b6), never anyone's review and never used on a development or formal case."""
        from tests.test_r3_b6 import cli, tag_dr02
        folder = self.folder()
        edit = v2edit(tag_dr02)
        a = self.new_a_v2(folder)
        res = None
        for _ in range(40):
            res = a.advance()
            if res["status"] == "waiting_user_rating":
                fill_consensus(a, seed=5901 if res["waiting_user_rating"]["step"] == 5 else 5902)
                continue
            if res["status"] != "awaiting_agent":
                break
            for t in res["pending_agent_tasks"]:
                pk = read_json(t["packet_path"])
                submit_output(pk, json.dumps(answer(folder, pk, edit=edit), ensure_ascii=False), encoding="utf-8")
        case, b1 = self.mas(folder, config=V2(), backend=ClaudeCodeTaskBackend())
        st = self.pump_b1(b1, folder, edit=edit)
        for _ in range(14):
            if st["status"] == "waiting_user_rating":
                fill_consensus(b1, seed=5911 if st["waiting_user_rating"]["step"] == 5 else 5912)
            elif st["status"] == "awaiting_human":
                review_until_blocked(b1, case, max_rounds=5)
            else:
                break
            st = self.pump_b1(b1, folder, edit=edit)
        want = [{"requirement_id": "DR02", "category": "safety", "status": "pending"}]
        self.assertEqual((res["status"], res["waiting_safety_review"]["pending"]), ("waiting_safety_review", want))
        self.assertEqual((st["status"], st["phase"], st["waiting_safety_review"]["pending"]),
                         ("waiting_safety_review", "G4", want))
        for run in (a, b1):
            from smpf_mas.exports.model import ExportNotReady
            with self.assertRaises(ExportNotReady):  # no deliverable and no X05 seal while the review is pending
                export_run(run.run_dir)
            cli("safety-review", run.run_dir, "--requirement", "DR02", "--category", "safety", "--outcome", "pass",
                "--reviewer-id", "R-01", "--reviewer-role", "safety_reviewer", "--rationale", "synthetic test record")
            self.assertEqual(run.advance()["status"], "completed")
            doc = read_json(export_run(run.run_dir)["x05"]["path"])
            revs = doc["release"]["mandatory_reviews"]
            self.assertEqual([(r["status"], r["reviewer_role"]) for r in revs], [("passed", "safety_reviewer")], revs)
            self.assertEqual(doc["release"]["analysis_status"], "complete")
        b1.close()

    @unittest.skipUnless(web_ready(), "website engineering fixture: set SMPF_R3_WEB_FIXTURE=1 and "
                                      "SMPF_R3_WEB_FIXTURE_OUT, with the smpf-eval-web container up")
    def test_v2_website_exchange_engineering_fixture(self):
        out = Path(os.environ["SMPF_R3_WEB_FIXTURE_OUT"])
        out.mkdir(parents=True, exist_ok=True)
        web = Web(out)
        folder = self.folder()
        summary = {"kind": "ENGINEERING FIXTURE (RD-R3-B14-REVIEW-20261203 section 4): synthetic engineering case, "
                           "scripted agent answers, scripted SYNTHETIC reviewer, SIMULATED_USER_CONSENSUS values "
                           "entered unchanged in the local website; not experimental evidence, not compared with "
                           "A / B1 builds", "case": None, "runs": []}
        a = self.new_a_v2(folder)
        summary["case"] = a.ctx.case_id
        res_a = self.drive_a_v2(a, folder, lambda run, step: web.consensus(
            run, 5901 if step == 5 else 5902, "SIMULATED-SEED%d" % (5901 if step == 5 else 5902), step == 5,
            f"A_step{step}"))
        b1, st, trail = self.complete_b1_v2(folder, lambda run, step: web.consensus(
            run, 5911 if step == 5 else 5912, "SIMULATED-SEED%d" % (5911 if step == 5 else 5912), step == 5,
            f"B1_step{step}"))
        for name, run, status in (("A", a, res_a["status"]), ("B1", b1, st["status"])):
            rec, res, doc = self.check_run(name, run)
            rec["status"] = status
            for k in ("pdf", "xlsx"):
                dst = out / f"{name}_{Path(rec[k]).name}"
                dst.write_bytes(Path(rec[k]).read_bytes())
                rec[k] = dst.name
            x05 = out / f"{name}_{Path(rec['x05_path']).name}"
            x05.write_bytes(Path(rec["x05_path"]).read_bytes())
            rec["x05_path"] = x05.name
            rec["website_sealed"] = web.sealed(str(x05), f"{name}_X05")
            summary["runs"].append(rec)
        summary["b1_synthetic_reviewer_trail"] = trail
        summary["website"] = web.records
        (out / "ENGINEERING_FIXTURE_RESULT.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1),
                                                             encoding="utf-8")
        for r in summary["runs"]:
            self.assertEqual(r["status"], "completed", r)
            self.assertEqual(r["export_check"], "pass")
            self.assertEqual(r["x05_problems"], [])
            self.assertEqual(r["website_sealed"].get("outcome"), "accepted", r["website_sealed"])
        self.assertTrue(all(w.get("path") == "website" for w in web.records if "step" in w), web.records)
        b1.close()


if __name__ == "__main__":
    unittest.main()
