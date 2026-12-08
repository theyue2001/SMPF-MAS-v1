"""Engine 0.13.0 control plane (R3 B1): experiment-control C02-C04, C03, C06 and D07 technical retries.

Acceptance scenarios of the v0.5-R3 experiment-control package (02_實驗控制/05_機制補測與驗收.md) that this layer
covers mechanically, through the real engine, the CLI and separate OS processes (no mocked success):
T03 normal consumption, T05 unapproved side files (refusal and verifier fault injection), T06 a second orchestrator
and a busy run, T07 duplicate claims / unclaimed outputs / overwrite after consumption, T08 fault injection on
isolated copies, T09 takeover and resume, D07 technical retries, C05 formal code drift. Synthetic case only.
"""
from __future__ import annotations

import functools
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import time
from contextlib import contextmanager
from pathlib import Path
from unittest import mock

from smpf_mas import cli, control, runlock, sandbox
from smpf_mas.agents.backends import ClaudeCodeTaskBackend
from smpf_mas.cases import load_case
from smpf_mas.pilot import core as pcore
from smpf_mas.runs import next_actions
from smpf_mas.util import ROOT, read_json
from smpf_mas.workflow import MASRun

from tests.helpers import SYN, TmpCase, log_events
from tests.test_phase3_claude_code import Driver, fixture_answer

A, B = "session-aaaaaaaa", "session-bbbbbbbb"


@contextmanager
def as_session(sid: str):
    """A Claude Code orchestrator session."""
    with mock.patch.dict(os.environ, {"CLAUDECODE": "1", "CLAUDE_CODE_SESSION_ID": sid}):
        yield


@contextmanager
def as_person():
    """The person acting in their own terminal (outside Claude Code)."""
    env = {k: v for k, v in os.environ.items() if k not in ("CLAUDECODE", "CLAUDE_CODE_SESSION_ID")}
    with mock.patch.dict(os.environ, env, clear=True):
        yield


def answer(pk: dict) -> str:
    return json.dumps(fixture_answer(SYN[0], pk), ensure_ascii=False)


def events(rd, kind=None, task_id=None):
    with control.RunControl(rd, read_only=True) as rc:
        return [e for e in rc.events(kind) if task_id is None or e["task_id"] == task_id]


def packet(rd, task_id):
    with control.RunControl(rd, read_only=True) as rc:
        return rc.packet(task_id)


def dispatch(rd) -> dict:
    acts = [a for a in next_actions(rd)["actions"] if a["type"] == "dispatch_subagent"]
    assert len(acts) == 1, acts
    return read_json(acts[0]["packet_path"])


def entries_fingerprint(rd) -> list:
    con = sqlite3.connect(f"file:{Path(rd) / 'memory.sqlite'}?mode=ro", uri=True)
    try:
        return con.execute("SELECT key, version, payload_hash FROM entries ORDER BY id").fetchall()
    finally:
        con.close()


class ControlCase(TmpCase):
    def new_run(self, sid: str | None = A):
        """A B1 run on the synthetic case with Claude Code task packets, created by `sid` (None: the person)."""
        ctx = as_session(sid) if sid else as_person()
        with ctx:
            run = MASRun.create(load_case(SYN[0]), "B1", ClaudeCodeTaskBackend(), {}, self.runs)
            st = run.advance()
            run.close()
        self.assertEqual(st["status"], "awaiting_agent")
        rd = Path(run.run_dir)
        return rd, read_json(st["pending_tasks"][0]["packet_path"])

    def consume_first(self, sid=A):
        rd, pk = self.new_run(sid)
        with as_session(sid):
            self.assertEqual(cli.main(["claim-packet", str(rd), pk["task_id"]]), 0)
            Path(pk["output_path"]).write_text(answer(pk), encoding="utf-8")
            self.assertEqual(cli.main(["advance", str(rd)]), 0)
        self.assertEqual(packet(rd, pk["task_id"])["state"], "consumed")
        return rd, pk


class TestPacketProtocol(ControlCase):
    def test_t03_claimed_answer_is_consumed_once_with_read_only_snapshot_and_mirror(self):
        rd, pk = self.consume_first()
        p = packet(rd, pk["task_id"])
        self.assertEqual([e["kind"] for e in events(rd, task_id=pk["task_id"])],
                         ["packet_created", "packet_claimed", "packet_submitted", "packet_consumed"])
        snap = rd / p["snapshot_dir"]
        self.assertEqual(control.sha256_file(snap / "output.json"), p["output_sha256"])
        self.assertEqual(control.sha256_file(snap / "task.json"), p["packet_sha256"])
        for f in (snap / "output.json", snap / "task.json", Path(pk["output_path"])):
            self.assertEqual(f.stat().st_mode & 0o222, 0, f"{f} is read-only after consumption")
        with control.RunControl(rd, read_only=True) as rc:
            mirror = rc.mirror()
        self.assertNotIn(str(rd), str(mirror.path))  # the baseline lives outside the run dir
        consumed = {r["data"]["task_id"]: r["data"]["output_sha256"] for r in mirror.read() if r["kind"] == "packet_consumed"}
        self.assertEqual(consumed, {pk["task_id"]: p["output_sha256"]})
        self.assertEqual(control.verify_run(rd)["status"], "ok")
        nxt = dispatch(rd)  # the next packet is pending and names its claim command
        a = [x for x in next_actions(rd)["actions"] if x["type"] == "dispatch_subagent"][0]
        self.assertEqual((a["packet_state"], a["task_id"]), ("pending", nxt["task_id"]))
        self.assertIn("claim-packet", a["claim_command"])

    def test_t05_unapproved_side_file_stops_the_run_and_is_kept(self):
        rd, pk = self.new_run()
        out = Path(pk["output_path"])
        side = out.with_name("output.json.tmpnote")
        with as_session(A):
            cli.main(["claim-packet", str(rd), pk["task_id"]])
            out.write_text(answer(pk), encoding="utf-8")
            side.write_text("scratch note written by a subagent", encoding="utf-8")
            side_hash = control.sha256_file(side)
            before = entries_fingerprint(rd)
            with self.assertRaises(control.ProvenanceCompromised):
                cli.main(["advance", str(rd)])
            with self.assertRaises(control.ProvenanceCompromised):  # every later write is refused too
                cli.main(["advance", str(rd)])
        self.assertTrue(side.is_file() and control.sha256_file(side) == side_hash, "evidence is never deleted")
        self.assertEqual(entries_fingerprint(rd), before, "the stage did not advance")
        self.assertEqual(packet(rd, pk["task_id"])["state"], "claimed", "never consumed")
        prov = control.status(rd)["provenance"]
        self.assertEqual(prov["status"], control.COMPROMISED)
        self.assertTrue(any("tmpnote" in x for x in prov["problems"]))
        self.assertTrue(list((rd / control.INCIDENT_DIR).glob("*.json")))
        self.assertEqual(next_actions(rd)["status"], control.COMPROMISED)
        self.assertTrue(events(rd, "provenance_compromised") and events(rd, "write_refused_compromised"))

    def test_t05_collector_refuses_a_side_file_and_the_person_can_quarantine_it(self):
        rd, pk = self.new_run()
        out = Path(pk["output_path"])
        with as_session(A):
            cli.main(["claim-packet", str(rd), pk["task_id"]])
            out.write_text(answer(pk), encoding="utf-8")
            side = out.with_name("notes.txt")
            side.write_text("x", encoding="utf-8")
            run = MASRun.open(rd)  # in-process advance: the collector itself is the line being tested
            try:
                with self.assertRaises(control.PacketRefused):
                    run.advance()
            finally:
                run.close()
        ref = events(rd, "consume_refused", pk["task_id"])
        self.assertEqual(ref[-1]["details"]["stray"][0]["sha256"], control.sha256_file(side))
        out_hash, side_hash = control.sha256_file(out), control.sha256_file(side)
        with as_session(A), self.assertRaises(control.PacketRefused):
            cli.main(["quarantine-packet", str(rd), pk["task_id"], "--reason", "test"])  # not the session's call
        with as_person():
            self.assertEqual(cli.main(["quarantine-packet", str(rd), pk["task_id"], "--reason", "side file"]), 0)
        moved = events(rd, "packet_quarantined", pk["task_id"])[0]["details"]["moved"]
        self.assertEqual({m["sha256"] for m in moved}, {out_hash, side_hash})
        for m in moved:
            self.assertTrue((rd / m["to"]).is_file(), "moved, never deleted")
        self.assertEqual(packet(rd, pk["task_id"])["state"], "pending")
        with as_session(A):
            cli.main(["claim-packet", str(rd), pk["task_id"]])
            out.write_text(answer(pk), encoding="utf-8")
            self.assertEqual(cli.main(["advance", str(rd)]), 0)
        self.assertEqual(packet(rd, pk["task_id"])["state"], "consumed")
        self.assertEqual(control.verify_run(rd)["status"], "ok")

    def test_t07_duplicate_claim_unclaimed_output_and_redispatch_are_refused(self):
        rd, pk = self.new_run()
        with as_session(A):
            cli.main(["claim-packet", str(rd), pk["task_id"]])
            with self.assertRaises(control.PacketRefused):
                cli.main(["claim-packet", str(rd), pk["task_id"]])  # dispatched once
            Path(pk["output_path"]).write_text(answer(pk), encoding="utf-8")
            cli.main(["advance", str(rd)])
            with self.assertRaises(control.PacketRefused):
                cli.main(["claim-packet", str(rd), pk["task_id"]])  # consumed: no second dispatch
            nxt = dispatch(rd)
            Path(nxt["output_path"]).write_text(answer(nxt), encoding="utf-8")  # nobody claimed it
            with self.assertRaises(control.PacketRefused):
                cli.main(["advance", str(rd)])
        self.assertEqual(packet(rd, nxt["task_id"])["state"], "pending")
        self.assertEqual(len(events(rd, "claim_refused", pk["task_id"])), 2)
        self.assertTrue(events(rd, "consume_refused", nxt["task_id"]))
        self.assertEqual(len(events(rd, "packet_consumed", pk["task_id"])), 1)

    def test_t07_t08_overwrite_after_consumption_is_detected_and_stops_the_run(self):
        rd, pk = self.consume_first()
        out = Path(pk["output_path"])
        snap = rd / packet(rd, pk["task_id"])["snapshot_dir"] / "output.json"
        snap_hash = control.sha256_file(snap)
        out.chmod(0o644)
        out.write_text(json.dumps({"overwritten": True}), encoding="utf-8")  # a second session's late write
        tampered = control.sha256_file(out)
        with as_session(A), self.assertRaises(control.ProvenanceCompromised):
            cli.main(["advance", str(rd)])
        with as_session(A), self.assertRaises(control.ProvenanceCompromised):
            cli.main(["export", str(rd), "--out", str(self.tmp / "exp"), "--draft"])  # no export of a compromised run
        self.assertEqual(control.sha256_file(snap), snap_hash, "the consumed snapshot is intact")
        self.assertEqual(control.sha256_file(out), tampered, "the engine never rewrites the evidence")
        self.assertTrue(any("overwritten" in x for x in control.status(rd)["provenance"]["problems"]))


class TestFaultInjection(ControlCase):
    def test_t08_isolated_copies_each_fault_is_found_and_the_intact_copy_passes(self):
        rd, pk = self.consume_first()
        p = packet(rd, pk["task_id"])

        def snapshot(d):
            f = d / p["snapshot_dir"] / "output.json"
            f.chmod(0o644)
            f.write_text("{}", encoding="utf-8")

        def output(d):
            f = d / p["packet_dir"] / "output.json"
            f.chmod(0o644)
            f.write_text("{}", encoding="utf-8")

        def memory(d):
            con = sqlite3.connect(str(d / "memory.sqlite"))
            con.execute("UPDATE entries SET payload='{\"tampered\": true}' WHERE id=(SELECT MIN(id) FROM entries)")
            con.commit()
            con.close()

        def task_json(d):
            f = d / p["packet_dir"] / "task.json"
            f.chmod(0o644)
            f.write_text(f.read_text(encoding="utf-8") + "\n", encoding="utf-8")

        def event_chain(d):
            con = sqlite3.connect(str(d / control.DB_NAME))
            con.execute("UPDATE events SET details='{}' WHERE seq=2")
            con.commit()
            con.close()

        def side_file(d):
            (d / p["packet_dir"] / "output.json.tmpnote").write_text("x", encoding="utf-8")

        intact = self.tmp / "copy_intact"
        shutil.copytree(rd, intact)
        self.assertEqual(control.verify_run(intact)["status"], "ok")
        for name, inject, word in (("snapshot", snapshot, "snapshot"), ("output", output, "overwritten"),
                                   ("memory", memory, "shared memory"), ("task", task_json, "task.json"),
                                   ("events", event_chain, "event chain"), ("side", side_file, "not allowlisted")):
            with self.subTest(fault=name):
                cp = self.tmp / f"copy_{name}"
                shutil.copytree(rd, cp)
                inject(cp)
                res = control.verify_run(cp)
                self.assertEqual(res["status"], "fail")
                self.assertTrue(any(word in x for x in res["problems"]), res["problems"])
        self.assertEqual(control.verify_run(rd)["status"], "ok", "the real run was never touched")

    def test_t08_audit_mirror_disagreement_is_found(self):
        rd, pk = self.consume_first()
        with control.RunControl(rd, read_only=True) as rc:
            m = rc.mirror()
        m.append("packet_consumed", {"task_id": "forged__packet", "output_sha256": "0" * 64, "packet_sha256": "0" * 64})
        res = control.verify_run(rd)
        self.assertEqual(res["status"], "fail")
        self.assertTrue(any("forged__packet" in x for x in res["problems"]))


class TestOwnershipAndLocks(ControlCase):
    def test_t06_a_second_orchestrator_session_is_refused_before_writing(self):
        rd, pk = self.new_run(A)
        log_before = (rd / "execution_log.jsonl").read_bytes()
        mem_before = entries_fingerprint(rd)
        with as_session(B):
            for argv in (["advance", str(rd)], ["claim-packet", str(rd), pk["task_id"]]):
                with self.subTest(argv=argv[0]), self.assertRaises(control.LeaseRefused):
                    cli.main(argv)
        self.assertEqual((rd / "execution_log.jsonl").read_bytes(), log_before)
        self.assertEqual(entries_fingerprint(rd), mem_before)
        self.assertEqual(packet(rd, pk["task_id"])["state"], "pending")
        conflicts = events(rd, "lease_conflict")
        self.assertEqual(len(conflicts), 2)
        self.assertTrue(all(B[:12] in e["actor"] for e in conflicts))

    def test_t06_two_processes_started_together_exactly_one_owns_the_run(self):
        rd, _ = self.new_run(None)  # created by the person: no owner yet
        procs = []
        for sid in ("race-xxxxxxxx", "race-yyyyyyyy"):
            env = dict(os.environ, CLAUDECODE="1", CLAUDE_CODE_SESSION_ID=sid)
            procs.append(subprocess.Popen([sys.executable, "-B", "-m", "smpf_mas", "advance", str(rd)], cwd=str(ROOT),
                                          env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True))
        results = [(p.wait(timeout=120), p.stderr.read()) for p in procs]
        codes = sorted(r[0] for r in results)
        self.assertEqual(codes, [0, 3], results)
        refused = next(err for code, err in results if code == 3)
        self.assertIn("RUN_OWNED_BY_ANOTHER_SESSION", refused)
        self.assertEqual(len(events(rd, "lease_acquired")), 1)
        self.assertEqual(len(events(rd, "lease_conflict")), 1)

    def test_t06_a_busy_run_is_refused_and_a_crashed_holder_frees_it_without_time_out_takeover(self):
        rd, _ = self.new_run(A)
        script = ("import sys, time\nfrom smpf_mas.runlock import run_lock\n"
                  "with run_lock(sys.argv[1]):\n    print('locked', flush=True)\n    time.sleep(60)\n")
        env = dict(os.environ, CLAUDECODE="1", CLAUDE_CODE_SESSION_ID=A)
        holder = subprocess.Popen([sys.executable, "-B", "-c", script, str(rd)], cwd=str(ROOT), env=env,
                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        try:
            self.assertEqual(holder.stdout.readline().strip(), "locked")
            old = time.time() - 3600
            os.utime(rd / control.LOCK_NAME, (old, old))  # an 'old' lock file means nothing
            quick = functools.partial(runlock.run_lock, timeout=0.5)
            with as_session(A), mock.patch.object(cli, "run_lock", quick):
                with self.assertRaises(runlock.RunBusy):
                    cli.main(["advance", str(rd)])
            self.assertTrue(events(rd, "lock_busy_refused"))
        finally:
            holder.kill()  # a crash: the kernel releases the lock
            holder.wait(timeout=30)
        with as_session(A):
            self.assertEqual(cli.main(["advance", str(rd)]), 0)  # free at once, nothing to delete or steal

    def test_t09_takeover_by_the_person_and_old_generation_output_is_not_consumed(self):
        rd, pk = self.new_run(A)
        with as_session(A):
            cli.main(["claim-packet", str(rd), pk["task_id"]])  # dispatched under generation 1
        with as_session(B), self.assertRaises(control.LeaseRefused):
            cli.main(["takeover-run", str(rd), "--reason", "B wants it", "--old-owner-stopped"])
        with as_person(), self.assertRaises(control.LeaseRefused):
            cli.main(["takeover-run", str(rd), "--reason", "no confirmation"])
        with as_person():
            self.assertEqual(cli.main(["takeover-run", str(rd), "--reason", "session A ended",
                                       "--old-owner-stopped"]), 0)
        tk = events(rd, "lease_takeover")[0]["details"]
        self.assertEqual(tk["claimed_packets_from_older_generation"], [pk["task_id"]])
        with as_session(B):
            self.assertEqual(cli.main(["advance", str(rd)]), 0)  # B owns generation 2 now
        lease = control.status(rd)["lease"]
        self.assertEqual((lease["owner_session_id"], lease["generation"]), (B, 2))
        with as_session(A), self.assertRaises(control.LeaseRefused):
            cli.main(["advance", str(rd)])
        Path(pk["output_path"]).write_text(answer(pk), encoding="utf-8")  # A's subagent answers late
        with as_session(B):
            with self.assertRaises(control.PacketRefused):
                cli.main(["advance", str(rd)])  # claimed under generation 1: not consumed
            with self.assertRaises(control.PacketRefused):
                cli.main(["claim-packet", str(rd), pk["task_id"]])  # an output exists: no silent re-claim
        with as_person():
            cli.main(["quarantine-packet", str(rd), pk["task_id"], "--reason", "answered under generation 1"])
        with as_session(B):
            cli.main(["claim-packet", str(rd), pk["task_id"]])
            self.assertEqual(packet(rd, pk["task_id"])["claim_generation"], 2)
            Path(pk["output_path"]).write_text(answer(pk), encoding="utf-8")
            self.assertEqual(cli.main(["advance", str(rd)]), 0)
        self.assertEqual(packet(rd, pk["task_id"])["state"], "consumed")
        self.assertEqual(control.verify_run(rd)["status"], "ok")

    def test_t09b_after_a_takeover_next_actions_offers_the_reclaim_of_an_unanswered_packet(self):
        """2026-12-08 (live two-scenario run): a session claimed the packet and ended without an answer or a release;
        after the person's takeover, next-actions must offer the claim command that claim-packet accepts."""
        from smpf_mas.runs import next_actions
        rd, pk = self.new_run(A)
        with as_session(A):
            cli.main(["claim-packet", str(rd), pk["task_id"]])
        act = [a for a in next_actions(rd)["actions"] if a.get("task_id") == pk["task_id"]][0]
        self.assertIsNone(act["claim_command"])  # live claim of the current owner: never offered twice
        with as_person():
            cli.main(["takeover-run", str(rd), "--reason", "session A ended", "--old-owner-stopped"])
        act = [a for a in next_actions(rd)["actions"] if a.get("task_id") == pk["task_id"]][0]
        self.assertEqual((act["packet_state"], act["claim_command"] is not None), ("claimed", True))
        with as_session(B):
            cli.main(["claim-packet", str(rd), pk["task_id"]])
            self.assertEqual(packet(rd, pk["task_id"])["claim_generation"], 2)
            self.assertTrue(events(rd, "packet_reclaimed", pk["task_id"]))
            act = [a for a in next_actions(rd)["actions"] if a.get("task_id") == pk["task_id"]][0]
            self.assertIsNone(act["claim_command"])  # now B's live claim
            Path(pk["output_path"]).write_text(answer(pk), encoding="utf-8")
            self.assertEqual(cli.main(["advance", str(rd)]), 0)
        self.assertEqual(packet(rd, pk["task_id"])["state"], "consumed")
        self.assertEqual(control.verify_run(rd)["status"], "ok")

    def test_raw_copy_is_read_only_and_a_moved_run_is_recorded(self):
        rd, _ = self.consume_first()
        cp = self.tmp / "raw_copy"
        shutil.copytree(rd, cp)
        for ctx in (as_session(A), as_person()):
            with self.subTest(actor=ctx), ctx, self.assertRaises(control.CopyRefused):
                cli.main(["advance", str(cp)])
        self.assertTrue(events(cp, "copy_write_refused"))
        self.assertEqual(control.verify_run(cp)["status"], "ok", "a copy can still be verified")
        shutil.rmtree(cp)
        moved = self.tmp / "moved_run"
        rd.rename(moved)
        with as_session(A):
            self.assertEqual(cli.main(["advance", str(moved)]), 0)
        self.assertEqual(events(moved, "run_dir_moved")[0]["details"]["to"], str(moved.resolve()))

    def test_sandbox_fork_is_refused_while_a_packet_is_open(self):
        """0.14.0 (B1 limitation 2): an open packet's task.json names the parent's absolute output path, so a copy
        would send the subagent's answer into the parent. Refused; nothing is created; the parent is unchanged."""
        rd, pk = self.new_run(A)
        before = control.verify_run(rd)
        with as_session(A):
            with self.assertRaisesRegex(sandbox.SandboxError, "open task packets"):
                sandbox.fork(rd, purpose="t", decision_id="RD-TEST-B1", approved_by="tester")
            cli.main(["claim-packet", str(rd), pk["task_id"]])  # claimed (still open): refused too
            with self.assertRaisesRegex(sandbox.SandboxError, "open task packets"):
                sandbox.fork(rd, purpose="t", decision_id="RD-TEST-B1", approved_by="tester")
        self.assertFalse(sandbox.default_destination(rd, "SBX01").exists())
        self.assertEqual(control.verify_run(rd)["status"], before["status"])

    def test_sandbox_fork_gets_its_own_control_id_and_mirror(self):
        rd, _ = self.new_run(A)
        drv = Driver(SYN[0])
        with as_session(A):
            for _ in range(20):  # through stage 3 to a point without outstanding packets
                acts = [a for a in next_actions(rd)["actions"] if a["type"] == "dispatch_subagent"]
                if not acts:
                    break
                drv.answer_pending([{"packet_path": a["packet_path"]} for a in acts])
                cli.main(["advance", str(rd)])
        self.assertFalse([a for a in next_actions(rd)["actions"] if a["type"] == "dispatch_subagent"])
        with control.RunControl(rd, read_only=True) as rc:
            parent_id, parent_mirror = rc.meta("control_id"), rc.mirror()
        parent_lines = len(parent_mirror.read())
        with as_session(A):
            rec = sandbox.fork(rd, purpose="control-plane test", decision_id="RD-TEST-B1", approved_by="tester")
        sb = Path(rec["sandbox_dir"])
        with control.RunControl(sb, read_only=True) as rc:
            self.assertNotEqual(rc.meta("control_id"), parent_id)
            self.assertEqual(rc.meta("forked_from")["control_id"], parent_id)
            self.assertNotEqual(rc.mirror().path, parent_mirror.path)
        self.assertEqual(len(parent_mirror.read()), parent_lines, "the parent's mirror is not touched")
        self.assertEqual(control.verify_run(sb)["status"], "ok")
        self.assertEqual(control.verify_run(rd)["status"], "ok")
        self.assertEqual(control.status(rd)["lease"]["owner_session_id"], A)  # the parent keeps its owner


class TestTechnicalRetries(ControlCase):
    def test_d07_two_automatic_technical_retries_then_the_person_decides(self):
        rd, pk = self.new_run(A)
        base = pk["task_id"]
        with as_session(A):
            for i in range(1, 4):
                cur = dispatch(rd)
                self.assertEqual(cur["task_id"], base if i == 1 else f"{base}__t{i}")
                cli.main(["claim-packet", str(rd), cur["task_id"]])
                Path(cur["output_path"]).write_text("not json", encoding="utf-8")
                if i < 3:
                    self.assertEqual(cli.main(["advance", str(rd)]), 0)
                else:
                    with self.assertRaises(control.TechnicalRetryExhausted):
                        cli.main(["advance", str(rd)])
            with self.assertRaises(control.PacketRefused):
                cli.main(["packet-retry", str(rd), base, "--reason", "session may not decide"])
        states = [packet(rd, t)["state"] for t in (base, f"{base}__t2", f"{base}__t3")]
        self.assertEqual(states, ["rejected_technical", "rejected_technical", "technical_exhausted"])
        na = next_actions(rd)  # 0.14.0: a dedicated STOP action for the person, no dispatch and no advance
        self.assertEqual(na["status_detail"], "TECHNICAL_RETRIES_EXHAUSTED")
        self.assertEqual(na["actions"][0]["type"], "technical_retries_exhausted")
        self.assertEqual(na["actions"][0]["chain"], [base, f"{base}__t2", f"{base}__t3"])
        self.assertIn(f"packet-retry {rd} {base}", na["actions"][0]["person_command"])
        self.assertFalse([a for a in na["actions"] if a["type"] in ("advance", "dispatch_subagent")])
        with as_person():
            self.assertEqual(cli.main(["packet-retry", str(rd), base, "--reason", "fixed the cause"]), 0)
        with as_session(A):
            cli.main(["advance", str(rd)])
            cur = dispatch(rd)
            self.assertEqual(cur["task_id"], f"{base}__t4")
            cli.main(["claim-packet", str(rd), cur["task_id"]])
            Path(cur["output_path"]).write_text(answer(cur), encoding="utf-8")
            self.assertEqual(cli.main(["advance", str(rd)]), 0)
        self.assertEqual(packet(rd, f"{base}__t4")["state"], "consumed")
        self.assertNotIn("status_detail", next_actions(rd))
        self.assertEqual(len(events(rd, "technical_failure")), 3)
        run = MASRun.open(rd)
        try:
            self.assertEqual(len(log_events(run, "return_to_domain_agent")), 0, "no semantic revision was spent")
        finally:
            run.close()
        self.assertNotEqual(dispatch(rd)["task"], "context_analysis")  # the run moved on


class TestLegacyAndFormal(ControlCase):
    def test_legacy_run_without_control_plane_keeps_the_old_behaviour(self):
        rd, pk = self.new_run(A)
        (rd / control.DB_NAME).unlink()
        Path(pk["output_path"]).write_text(answer(pk), encoding="utf-8")  # no claim on a legacy run
        with as_session(A):
            self.assertEqual(cli.main(["advance", str(rd)]), 0)
        self.assertEqual(control.verify_run(rd)["status"], "legacy")
        self.assertNotIn("control", next_actions(rd))
        self.assertFalse((rd / control.CONSUMED_DIR).exists())

    def test_c05_formal_pilot_refuses_a_code_drift_override(self):
        pdir = self.tmp / "pilot"
        (pdir / "inputs").mkdir(parents=True)
        drift = {"drift": True, "changed": ["smpf_mas/x.py"], "added": [], "removed": [], "now_digest": "x"}
        with mock.patch.object(pcore, "_code_drift", return_value=drift):
            (pdir / "inputs" / "base_config.json").write_text(json.dumps({"formal_evaluation": True}), encoding="utf-8")
            with self.assertRaises(pcore.PilotError):
                pcore._guard_code(pdir, {}, "a stated reason", "advance", None)
            (pdir / "inputs" / "base_config.json").write_text(json.dumps({"formal_evaluation": False}), encoding="utf-8")
            self.assertTrue(pcore._guard_code(pdir, {}, "a stated reason", "advance", None)["drift"])
        self.assertEqual(read_json_lines(pdir / "pilot_ledger.jsonl")[-1]["event_type"], "code_drift_acknowledged")


def read_json_lines(p: Path) -> list:
    return [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines() if x.strip()]
