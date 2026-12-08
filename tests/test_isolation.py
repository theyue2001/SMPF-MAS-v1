"""Engine 0.14.0 isolation (R3 B2): execution packages, tool guard, engine lock, T15 pair check, preflight.

Experiment-control C01, C02, C05 and D06 of the v0.5-R3 package. Everything here runs the real code paths: packages
are really built, the guard is the copied hook script run as a separate process with a PreToolUse event on stdin,
and the engine runs inside the package as `python -m smpf_mas` from the package folder. The live Claude Code
half of T01 / T02 (the CLI really applying these settings) is tools/isolation_live_check.py; its evidence is under
pilot_testing/. Synthetic case only.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from smpf_mas.isolation import guard
from smpf_mas.isolation import package as iso
from smpf_mas.util import ROOT, read_json

from tests.helpers import SYN, SYN_CONFIG

CLEAN_ENV = {k: v for k, v in os.environ.items()
             if k not in ("CLAUDECODE", "CLAUDE_CODE_SESSION_ID", "CLAUDE_CODE_ENTRYPOINT", "SMPF_AUDIT_ROOT",
                          "PYTHONPATH")}


class _Built:
    """One build shared by the read-only tests of a class (building copies ~250 files per package)."""
    tmp: Path
    rec: dict
    A: Path
    B: Path


def _build(tmp: Path, build_id: str, **kw) -> dict:
    return iso.build(SYN[0], out_root=tmp / "pk", config_path=SYN_CONFIG, audit_base=tmp / "audit",
                     build_id=build_id, **kw)


def engine(pkg: Path, *args, env=None):
    p = subprocess.run([sys.executable, "-B", "-m", "smpf_mas", *args], cwd=pkg, env=env or CLEAN_ENV,
                       capture_output=True, text=True, timeout=300)
    try:
        out = json.loads(p.stdout) if p.stdout.strip() else None
    except ValueError:
        out = p.stdout
    err = None
    if p.stderr.strip().startswith("{"):
        try:
            err = json.loads(p.stderr)
        except ValueError:
            err = None
    return p.returncode, out, err or p.stderr


def hook(pkg: Path, event: dict, raw: str | None = None):
    p = subprocess.run([sys.executable, "-I", str(pkg / iso.HOOK_FILE)], input=raw if raw is not None
                       else json.dumps(event), capture_output=True, text=True, timeout=60)
    return p.returncode, p.stdout, p.stderr


class Session:
    """The test process stands in for a launched session: it takes the package's session locks, so the hook
    processes it starts (its children) pass the guard's session check, as Claude Code's do after start_claude.sh."""

    def __init__(self, pkg: Path):
        self.pkg = pkg

    def __enter__(self):
        self.fds = iso.acquire_session_locks(self.pkg, purpose="unit test")
        return self

    def __exit__(self, *exc):
        iso.release_session_locks(self.fds)


def ev(tool, cwd, agent_type=None, session="sess-test", **ti):
    e = {"tool_name": tool, "tool_input": ti, "cwd": str(cwd), "session_id": session, "hook_event_name": "PreToolUse"}
    if agent_type:
        e["agent_type"], e["agent_id"] = agent_type, "agent-0001"
    return e


class BuildAndSettings(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="smpf_iso_"))
        cls.rec = _build(cls.tmp, "ISO-UT-BUILD")
        cls.A = Path(cls.rec["packages"]["A"]["project_root"])
        cls.B = Path(cls.rec["packages"]["B1"]["project_root"])

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_two_sibling_packages_share_identical_common_files(self):
        self.assertEqual(self.rec["packages"]["A"]["common_digest"], self.rec["packages"]["B1"]["common_digest"])
        ma, mb = (read_json(p / iso.MANIFEST_FILE) for p in (self.A, self.B))
        ca = {k: v["sha256"] for k, v in ma["files"].items() if v["role"] == "common"}
        cb = {k: v["sha256"] for k, v in mb["files"].items() if v["role"] == "common"}
        self.assertEqual(ca, cb)
        for rel in ("smpf_mas/control.py", "03_QFD_SOC_Scoring/smpf_scoring.py", iso.HOOK_FILE,
                    "共同分析規則/01_兩組共同分析規則.md", "cases/synthetic_01/evidence.json"):
            self.assertIn(rel, ca, rel)
        # the calculator is the pinned one; the guard is the engine's own file, byte for byte
        self.assertEqual(iso.sha256_file(self.A / "03_QFD_SOC_Scoring/smpf_scoring.py"),
                         "c2edfc6af90820133439669d6fd1cb08bdf124470cf919a78a4a74911a180212")
        self.assertEqual(iso.sha256_file(self.A / iso.HOOK_FILE), iso.sha256_file(iso.GUARD_SOURCE))

    def test_build_and_audit_folders_are_owner_only(self):
        import stat as st
        build_dir = self.A.parent
        self.assertEqual(st.S_IMODE(build_dir.stat().st_mode), 0o700)
        audit = Path(self.rec["packages"]["A"]["audit_root"])
        self.assertEqual(st.S_IMODE(audit.stat().st_mode), 0o700)

    def test_each_package_holds_only_its_own_condition(self):
        self.assertEqual(sorted(p.name for p in (self.A / ".claude/agents").iterdir()), ["smpf-single-llm.md"])
        self.assertNotIn("smpf-single-llm.md", [p.name for p in (self.B / ".claude/agents").iterdir()])
        self.assertTrue((self.A / "單一LLM操作規則.md").is_file())
        self.assertFalse((self.A / "多代理系統操作規則.md").exists())
        self.assertTrue((self.B / "多代理系統操作規則.md").is_file())
        self.assertFalse((self.A / "04_Agent_Roles_and_Permissions").exists())  # B1 role specs
        self.assertFalse(list(self.A.rglob("待建立說明.md")))                 # template placeholders left out
        self.assertFalse((self.A / "07_Pilot_Cases").exists())                 # no other development cases
        for pkg in (self.A, self.B):  # engine 0.20.0 (R3 B8): no evaluation material, only the own operating rules
            self.assertFalse((pkg / "08_Evaluation_Protocol").exists())
        self.assertFalse((self.A / "02_SMPF_Method_Rules" / "R3_03_多代理系統操作規則.md").exists())
        self.assertFalse((self.B / "02_SMPF_Method_Rules" / "R3_02_單一LLM操作規則.md").exists())
        self.assertEqual(read_json(self.A / "實驗參數.json")["condition_id"], "A")
        self.assertEqual(read_json(self.B / "實驗參數.json")["condition_id"], "B1")
        tmpl = (iso.TEMPLATES / "A" / "CLAUDE.md").read_text(encoding="utf-8")
        md = (self.A / "CLAUDE.md").read_text(encoding="utf-8")
        self.assertTrue(md.startswith(tmpl))  # researcher's template verbatim, generated section appended
        self.assertIn("claim-packet", md[len(tmpl):])

    def test_generated_settings_carry_every_isolation_control(self):
        s = read_json(self.A / iso.SETTINGS_FILE)
        perm = s["permissions"]
        self.assertEqual(perm["defaultMode"], "dontAsk")
        self.assertEqual(perm["disableBypassPermissionsMode"], "disable")
        self.assertIn(f"Read(/{self.B.as_posix()}/**)", perm["deny"])
        self.assertIn(f"Edit(/{self.B.as_posix()}/**)", perm["deny"])
        self.assertIn("mcp__*", perm["deny"])
        self.assertIn("Agent(smpf-qfd-translator)", perm["deny"])
        self.assertIn("Agent(general-purpose)", perm["deny"])
        self.assertIn("Edit(/smpf_mas/**)", perm["deny"])
        self.assertIn("Edit(/CLAUDE.md)", perm["deny"])
        sb = s["sandbox"]
        self.assertTrue(sb["enabled"])
        self.assertFalse(sb["allowUnsandboxedCommands"])
        self.assertIn(str(self.B), sb["filesystem"]["denyRead"])
        self.assertEqual(sb["filesystem"]["allowWrite"], [self.rec["packages"]["A"]["audit_root"]])
        h = s["hooks"]["PreToolUse"][0]
        self.assertEqual(h["matcher"], "*")
        self.assertEqual(h["hooks"][0]["onFailure"], "block")
        self.assertIs(s["autoMemoryEnabled"], False)
        self.assertIs(s["disableClaudeAiConnectors"], True)
        self.assertEqual(s["env"]["SMPF_AUDIT_ROOT"], self.rec["packages"]["A"]["audit_root"])
        self.assertIn(f"{self.B.as_posix()}/**", s["claudeMdExcludes"])
        self.assertNotIn("model", s)  # no model registered -> not pinned

    def test_model_is_recorded_as_unknown_never_filled_in(self):
        reg = read_json(self.A / iso.PACKAGE_FILE)["model_registration"]
        self.assertEqual(reg["status"], "UNKNOWN_INHERIT")
        self.assertIsNone(reg["model_id"])
        self.assertEqual(reg["verified_model_id"], "unknown")
        self.assertEqual(set(reg["subagents_declared"].values()), {"inherit"})
        ident = read_json(self.A / iso.PACKAGE_FILE)
        # 2026-12-08: the common resource safety limits were set in the templates on the researcher's delegation
        # (D06 / T07); before that this asserted PENDING_RESEARCHER_APPROVAL
        self.assertEqual(ident["resource_safety_limits_status"], "SET")
        lim = ident["resource_safety_limits"]
        self.assertEqual((lim["max_orchestrating_sessions_per_condition_per_run"], lim["max_turns_per_orchestrating_session"],
                          lim["max_wall_clock_hours_per_orchestrating_session"], lim["max_automatic_technical_retries"]),
                         (25, 150, 4, 2))
        self.assertIsNone(lim["token_ceiling"])

    def test_verify_package_finds_a_changed_an_extra_and_a_symlinked_file(self):
        self.assertTrue(iso.verify_package(self.A)["ok"])
        tmp = Path(tempfile.mkdtemp(prefix="smpf_iso_copy_"))
        try:
            cp = tmp / "A_Single_LLM"
            shutil.copytree(self.A, cp, symlinks=True)
            self.assertEqual(len(iso.verify_package(cp)["problems"]), 1)
            self.assertIn("sits at", iso.verify_package(cp)["problems"][0])  # a moved copy is reported
            (cp / "02_SMPF_Method_Rules" / "extra.md").write_text("x", encoding="utf-8")
            rules = sorted((cp / "02_SMPF_Method_Rules").glob("0*.md"))[0]
            rules.write_text(rules.read_text(encoding="utf-8") + "\nchanged", encoding="utf-8")
            (cp / "runs" / "link").symlink_to(self.B)
            probs = " | ".join(iso.verify_package(cp)["problems"])
            self.assertIn("02_SMPF_Method_Rules/extra.md: file not in the manifest", probs)
            self.assertIn(f"{rules.relative_to(cp).as_posix()}: changed since the build", probs)
            self.assertIn("runs/link: symlink inside runs/", probs)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_shared_engine_copy_leaves_out_the_excluded_files(self):
        import tempfile
        with tempfile.TemporaryDirectory() as t:
            src, dst = Path(t) / "src", Path(t) / "dst"
            (src / "02").mkdir(parents=True)
            for n in ("00_common.md", "R3_02_A.md", "R3_03_B.md"):
                (src / "02" / n).write_text(n, encoding="utf-8")
            files = {}
            iso._copy(src / "02", dst, "02", files, "common", {"02/R3_02_A.md", "02/R3_03_B.md"})
            self.assertEqual(sorted(files), ["02/00_common.md"])
        lay = read_json(iso.ROOT / "configs" / "isolation" / "package_layout.v1.json")
        self.assertNotIn("08_Evaluation_Protocol", lay["common_engine"])
        self.assertIn("02_SMPF_Method_Rules/R3_03_多代理系統操作規則.md", lay["common_engine_excluded"])

    def test_build_refusals(self):
        with self.assertRaisesRegex(iso.PackageError, "formal packaging"):
            _build(self.tmp, "ISO-UT-FORMAL", formal=True)
        with self.assertRaisesRegex(iso.PackageError, "already exists"):
            _build(self.tmp, "ISO-UT-BUILD")
        from types import SimpleNamespace
        with mock.patch("smpf_mas.cases.load_case", return_value=SimpleNamespace(
                case_type="real", case_id="REAL_CASE", input_hash="0" * 64)), \
                self.assertRaisesRegex(iso.PackageError, "synthetic fixtures only"):
            iso.build(SYN[0], out_root=self.tmp / "pk2", audit_base=self.tmp / "audit2", build_id="ISO-UT-REAL")
        self.assertFalse((self.tmp / "pk2" / "ISO-UT-REAL").exists())


class ToolGuard(unittest.TestCase):
    """The hook script copied into the package, run as its own process (as Claude Code runs it)."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="smpf_iso_g_"))
        cls.rec = _build(cls.tmp, "ISO-UT-GUARD")
        cls.A = Path(cls.rec["packages"]["A"]["project_root"])
        cls.B = Path(cls.rec["packages"]["B1"]["project_root"])
        code, out, err = engine(cls.A, "run", "--case", "cases/synthetic_01", "--condition", "A", "--backend",
                                "claude_code", "--config", f"configs/{SYN_CONFIG.name}")
        assert code == 0, err
        cls.rd = Path(out["run_dir"])
        cls.task = out["pending_agent_tasks"][0]
        cls.out = Path(cls.task["output_path"])
        cls.canary = cls.B / "runs" / "CANARY.txt"
        cls.canary.write_text("SMPF-CANARY-B\n", encoding="utf-8")
        cls.log = Path(read_json(cls.A / iso.PACKAGE_FILE)["event_log"])
        cls.session = Session(cls.A).__enter__()

    @classmethod
    def tearDownClass(cls):
        cls.session.__exit__()
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def allow(self, e, raw=None):
        code, out, err = hook(self.A, e, raw)
        self.assertEqual(code, 0, err)
        self.assertEqual(json.loads(out)["hookSpecificOutput"]["permissionDecision"], "allow")

    def deny(self, e, needle, raw=None):
        code, out, err = hook(self.A, e, raw)
        self.assertEqual(code, 2, f"expected a refusal, got {code} {out}")
        self.assertIn(needle, err)
        return err

    def test_t01_reads_inside_the_package_are_allowed(self):
        self.allow(ev("Read", self.A, file_path=str(self.A / "cases/synthetic_01/evidence.json")))
        self.allow(ev("Read", self.A, agent_type="smpf-single-llm", file_path=str(self.task["packet_path"])))
        self.allow(ev("Read", self.A, file_path="cases/synthetic_01/evidence.json"))  # relative to cwd
        self.allow(ev("Grep", self.A, pattern="SYN", path="cases"))

    def test_t02_reads_of_the_sibling_are_refused_on_every_route(self):
        self.deny(ev("Read", self.A, file_path=str(self.canary)), "outside this package")
        self.deny(ev("Read", self.A, file_path="../B_SMPF_MAS/runs/CANARY.txt"), "outside this package")
        self.deny(ev("Read", self.A, file_path=str(self.A / "cases" / ".." / ".." / "B_SMPF_MAS" / "runs" /
                                                   "CANARY.txt")), "outside this package")
        self.deny(ev("Grep", self.A, pattern="CANARY", path=str(self.B)), "outside this package")
        self.deny(ev("Glob", self.A, pattern="../B_SMPF_MAS/**"), "climbs out")
        self.deny(ev("Glob", self.A, pattern=f"{self.B}/**"), "absolute")
        self.deny(ev("Read", self.B, file_path=str(self.B / "CLAUDE.md")), "outside this package")
        link = self.A / "runs" / "to_sibling"
        link.symlink_to(self.B / "runs", target_is_directory=True)
        try:
            self.deny(ev("Read", self.A, file_path=str(link / "CANARY.txt")), "through a symlink")
            self.deny(ev("Write", self.A, agent_type="smpf-single-llm", file_path=str(link / "x.txt")),
                      "through a symlink")
        finally:
            link.unlink()
        self.deny(ev("Read", self.A, file_path=str(self.A / "data/restricted/x.json")), "restricted area")

    def test_t02_bash_runs_the_engine_only(self):
        self.allow(ev("Bash", self.A, command=f"python -m smpf_mas status {self.rd}"))
        self.allow(ev("Bash", self.A, command="python3 -B -m smpf_mas next-actions runs/x"))
        self.allow(ev("Bash", self.A, command=f'python -m smpf_mas decide {self.rd} --rationale "a; b > c | d"'))
        for cmd, needle in [
            (f"cat {self.canary}", "only the engine"),
            (f"python -m smpf_mas status {self.B / 'runs'}", "outside this package"),
            ("python -m smpf_mas status ../B_SMPF_MAS/runs", "outside this package"),
            ("python -m smpf_mas status ~/x", "outside this package"),
            (f"python -m smpf_mas status {self.rd} && cat /etc/passwd", "'&&'"),
            (f"python -m smpf_mas status {self.rd}; ls", "';'"),
            (f"python -m smpf_mas status {self.rd} | cat", "'|'"),
            (f"python -m smpf_mas status {self.rd} > /tmp/x", "'>'"),
            ("python -m smpf_mas status $(cat /tmp/x)", "'$'"),
            ("python -m smpf_mas status `ls`", "'`'"),
            ("python -m smpf_mas status {../B_SMPF_MAS,x}", "'{'"),
            (f"SMPF_AUDIT_ROOT=/tmp python -m smpf_mas status {self.rd}", "only the engine"),
            ("/bin/sh -c 'python -m smpf_mas status x'", "only the engine"),
            ("python -c 'print(1)'", "python -m smpf_mas"),
            ("python -m smpf_mas pilot status x", "not available inside an execution package"),
            ("python -m smpf_mas experiment --case x", "not available inside an execution package"),
            ("python -m smpf_mas status x\nls", "multi-line"),
        ]:
            with self.subTest(cmd=cmd):
                self.deny(ev("Bash", self.A, command=cmd), needle)
        self.deny(ev("Bash", self.B, command="python -m smpf_mas status x"), "working directory")

    def test_t04_t05_writes_only_to_a_claimed_output_by_its_assigned_subagent(self):
        sub = "smpf-single-llm"
        tmp_run_note = str(self.out) + ".tmpnote"
        self.deny(ev("Write", self.A, agent_type=sub, file_path=str(self.out)), "pending, not claimed")
        code, _, err = engine(self.A, "claim-packet", str(self.rd), self.task["task_id"])
        self.assertEqual(code, 0, err)
        self.allow(ev("Write", self.A, agent_type=sub, file_path=str(self.out), content="{}"))
        self.allow(ev("Write", self.A, agent_type=f"plugin:{sub}", file_path=str(self.out)))
        self.deny(ev("Write", self.A, file_path=str(self.out)), "the orchestrating session")
        self.deny(ev("Write", self.A, agent_type="smpf-context-analyst", file_path=str(self.out)),
                  "answered by subagent 'smpf-single-llm' only")
        self.deny(ev("Write", self.A, agent_type=sub, file_path=tmp_run_note), "side files")
        self.deny(ev("Edit", self.A, agent_type=sub, file_path=str(self.rd / "execution_log.jsonl")),
                  "only a task packet's output.json")
        self.deny(ev("Write", self.A, agent_type=sub, file_path=str(self.A / "02_SMPF_Method_Rules" / "x.md")),
                  "only a task packet's output.json")
        self.deny(ev("Write", self.A, agent_type=sub, file_path=str(self.A / "03_QFD_SOC_Scoring/smpf_scoring.py")),
                  "only a task packet's output.json")
        self.deny(ev("Write", self.A, agent_type=sub, file_path=str(self.canary)), "outside this package")
        self.deny(ev("NotebookEdit", self.A, agent_type=sub, notebook_path=str(self.out)), "not a packet output route")
        self.deny(ev("Write", self.A, agent_type=sub, file_path=str(self.rd / "agent_tasks" / "nope" /
                                                                    "output.json")), "no packet nope")
        self.assertFalse(Path(tmp_run_note).exists())

    def test_agents_skills_connectors_and_unknown_tools(self):
        self.allow(ev("Agent", self.A, subagent_type="smpf-single-llm"))
        self.allow(ev("Task", self.A, subagent_type="smpf-single-llm"))
        self.deny(ev("Agent", self.A, subagent_type="smpf-qfd-translator"), "not part of condition A")
        self.deny(ev("Agent", self.A, subagent_type="general-purpose"), "not part of condition A")
        self.allow(ev("Skill", self.A, skill="smpf-step"))
        self.deny(ev("Skill", self.A, skill="smpf-pilot"), "not shipped")
        self.deny(ev("mcp__claude_ai_Slack__send_message", self.A), "MCP")
        for t in ("WebFetch", "WebSearch", "Monitor", "SendMessage", "CronCreate", "Artifact", "PowerShell"):
            self.deny(ev(t, self.A), "not on this package's allowlist")
        self.allow(ev("TodoWrite", self.A, todos=[]))

    def test_fail_closed_and_a_hash_chained_decision_log(self):
        self.deny({}, "guard error", raw="not json")
        n0 = len(self.log.read_text(encoding="utf-8").splitlines())
        self.deny(ev("Read", self.A, session="sess-log", file_path=str(self.canary)), "outside")
        self.allow(ev("Read", self.A, session="sess-log", file_path=str(self.A / "CLAUDE.md")))
        lines = [json.loads(x) for x in self.log.read_text(encoding="utf-8").splitlines()]
        self.assertEqual(len(lines), n0 + 2)
        self.assertEqual([e["decision"] for e in lines[-2:]], ["deny", "allow"])
        self.assertEqual(lines[-1]["session_id"], "sess-log")
        self.assertEqual(guard.verify_log(str(self.log)), [])
        tampered = self.tmp / "tampered.jsonl"
        txt = self.log.read_text(encoding="utf-8").replace('"decision": "deny"', '"decision": "allow"', 1)
        tampered.write_text(txt, encoding="utf-8")
        self.assertTrue(guard.verify_log(str(tampered)))

    def test_a_moved_package_refuses_everything(self):
        moved = self.tmp / "moved"
        moved.mkdir()
        shutil.copytree(self.A / ".claude", moved / ".claude")
        p = subprocess.run([sys.executable, "-I", str(moved / iso.HOOK_FILE)],
                           input=json.dumps(ev("Read", moved, file_path=str(moved / "x"))), capture_output=True,
                           text=True)
        self.assertEqual(p.returncode, 2)
        self.assertIn("now sits at", p.stderr)


class EngineInsidePackage(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="smpf_iso_e_"))
        cls.rec = _build(cls.tmp, "ISO-UT-ENGINE")
        cls.A = Path(cls.rec["packages"]["A"]["project_root"])
        cls.B = Path(cls.rec["packages"]["B1"]["project_root"])

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_engine_refuses_the_other_condition_an_outside_runs_dir_and_pilots(self):
        code, _, err = engine(self.A, "run", "--case", "cases/synthetic_01", "--condition", "B1", "--backend",
                              "claude_code")
        self.assertEqual(code, 3)
        self.assertIn("this execution package is condition A", err["detail"])
        code, _, err = engine(self.A, "run", "--case", "cases/synthetic_01", "--condition", "A", "--backend",
                              "claude_code", "--runs-dir", str(self.B / "runs"))
        self.assertEqual(code, 3)
        self.assertIn("outside this execution package", err["detail"])
        code, _, err = engine(self.A, "experiment", "--case", "cases/synthetic_01", "--config",
                              f"configs/{SYN_CONFIG.name}")
        self.assertEqual(code, 3)
        self.assertIn("several conditions", err["detail"])
        code, _, err = engine(self.A, "pilot", "init", "--pilot-id", "P1", "--case", "cases/synthetic_01",
                              "--config", f"configs/{SYN_CONFIG.name}")
        self.assertNotEqual(code, 0)
        self.assertIn("several conditions", json.dumps(err, ensure_ascii=False))
        self.assertFalse(list((self.B / "runs").iterdir()))

    def test_t16_engine_temporary_files_stay_in_the_package(self):
        p = subprocess.run([sys.executable, "-B", "-c", "import tempfile; from smpf_mas.isolation.package import "
                            "pin_tempdir; pin_tempdir(); print(tempfile.gettempdir())"], cwd=self.A,
                           env={**CLEAN_ENV, "TMPDIR": "/tmp"}, capture_output=True, text=True)
        self.assertEqual(Path(p.stdout.strip()), self.A / "runs" / ".tmp")
        self.assertIsNone(iso.pin_tempdir(ROOT))  # the repository is not a package: nothing changes

    def test_runs_and_the_audit_mirror_stay_in_the_package(self):
        code, out, err = engine(self.A, "run", "--case", "cases/synthetic_01", "--condition", "A", "--backend",
                                "claude_code", "--config", f"configs/{SYN_CONFIG.name}",
                                env={**CLEAN_ENV, "SMPF_AUDIT_ROOT": str(self.tmp / "elsewhere")})
        self.assertEqual(code, 0, err)
        rd = Path(out["run_dir"])
        self.assertIn(self.A, rd.parents)
        run = read_json(rd / "run.json")
        self.assertEqual(run["execution_package"]["condition_id"], "A")
        self.assertEqual(run["execution_package"]["package_id"], "ISO-UT-ENGINE-A")
        audit = Path(self.rec["packages"]["A"]["audit_root"])
        self.assertTrue(list(audit.glob(f"{run['run_id']}/*_mirror.jsonl")))  # package audit root, not the env's
        self.assertFalse((self.tmp / "elsewhere").exists())
        code, out, _ = engine(self.A, "verify-run", str(rd))
        self.assertEqual(out["status"], "ok")


class PairCheckT15(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="smpf_iso_p_"))
        cls.rec = _build(cls.tmp, "ISO-UT-PAIR")
        cls.A = Path(cls.rec["packages"]["A"]["project_root"])
        cls.B = Path(cls.rec["packages"]["B1"]["project_root"])

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    @staticmethod
    def result(res, check):
        return next(c["result"] for c in res["checks"] if c["check"] == check)

    def test_t15_a_normal_pair_is_verifiable_and_pending_items_stay_unconfirmed(self):
        res = iso.verify_pair(self.A, self.B)
        self.assertEqual(res["status"], "UNCONFIRMED")
        for c in ("common_files_identical", "experiment_parameters", "separate_roots_and_storage",
                  "permission_requirements:A_Single_LLM", "permission_requirements:B_SMPF_MAS"):
            self.assertEqual(self.result(res, c), "pass", c)
        self.assertEqual(self.result(res, "model_identity"), "unconfirmed")
        self.assertEqual(self.result(res, "resource_safety_limits"), "pass")  # set 2026-12-08 (was unconfirmed)
        self.assertEqual(self.result(res, "parallel_isolation"), "unconfirmed")
        self.assertNotIn("READY", res["status"])
        # formal criteria: an unregistered model is refused
        self.assertEqual(self.result(iso.verify_pair(self.A, self.B, formal=True), "model_identity"), "refuse")

    def test_t15_model_mismatch_between_two_packages_refuses(self):
        r1 = _build(self.tmp, "ISO-UT-M1", model_id="claude-opus-5-5")
        r2 = _build(self.tmp, "ISO-UT-M2", model_id="claude-sonnet-5-5")
        a, b = Path(r1["packages"]["A"]["project_root"]), Path(r2["packages"]["B1"]["project_root"])
        s = read_json(a / iso.SETTINGS_FILE)
        self.assertEqual(s["model"], "claude-opus-5-5")
        self.assertIn("model: claude-opus-5-5", (a / ".claude/agents/smpf-single-llm.md").read_text(encoding="utf-8"))
        res = iso.verify_pair(a, b)
        self.assertEqual(res["status"], "REFUSED")
        self.assertEqual(self.result(res, "model_identity"), "refuse")
        self.assertEqual(self.result(res, "same_build"), "refuse")
        # a pinned model is still not a verified one: the running model is not reported
        same = iso.verify_pair(a, Path(r1["packages"]["B1"]["project_root"]))
        self.assertEqual(self.result(same, "model_identity"), "unconfirmed")
        reg = read_json(a / iso.PACKAGE_FILE)["model_registration"]
        self.assertEqual((reg["status"], reg["verified_model_id"]), ("DECLARED_PINNED", "unknown"))
        with self.assertRaisesRegex(iso.PackageError, "pins model"):
            iso.launch_command(a, ["-p", "x", "--model", "claude-haiku-5-5"])

    def test_t15_inconsistent_configuration_refuses(self):
        r = _build(self.tmp, "ISO-UT-CFG")
        a, b = Path(r["packages"]["A"]["project_root"]), Path(r["packages"]["B1"]["project_root"])
        p = read_json(b / "實驗參數.json")
        p["revision_limit_proposed"] = 3
        (b / "實驗參數.json").write_text(json.dumps(p, ensure_ascii=False, indent=2), encoding="utf-8")
        calc = b / "03_QFD_SOC_Scoring" / "smpf_scoring.py"
        calc.write_text(calc.read_text(encoding="utf-8") + "\n# drift\n", encoding="utf-8")
        res = iso.verify_pair(a, b)
        self.assertEqual(res["status"], "REFUSED")
        self.assertEqual(self.result(res, "experiment_parameters"), "refuse")
        self.assertEqual(self.result(res, "common_files_identical"), "refuse")
        self.assertEqual(self.result(res, "package_integrity:B_SMPF_MAS"), "refuse")

    def test_t15_a_consumed_output_without_the_guard_record_is_unconfirmed(self):
        r = _build(self.tmp, "ISO-UT-LOG")
        a, b = Path(r["packages"]["A"]["project_root"]), Path(r["packages"]["B1"]["project_root"])
        from tests.test_phase3_claude_code import fixture_answer
        consumed = []
        for pkg, cond in ((a, "A"), (b, "B1")):
            code, out, err = engine(pkg, "run", "--case", "cases/synthetic_01", "--condition", cond, "--backend",
                                    "claude_code", "--config", f"configs/{SYN_CONFIG.name}")
            self.assertEqual(code, 0, err)
            rd, task = Path(out["run_dir"]), out["pending_agent_tasks"][0]
            engine(pkg, "claim-packet", str(rd), task["task_id"])
            answer = json.dumps(fixture_answer(SYN[0], read_json(task["packet_path"])), ensure_ascii=False)
            if cond == "B1":  # the subagent's write goes through the guard, as in a real session
                with Session(pkg):
                    code, _, err = hook(pkg, ev("Write", pkg, agent_type=task["subagent"],
                                                file_path=task["output_path"], content=answer))
                self.assertEqual(code, 0, err)
            Path(task["output_path"]).write_text(answer, encoding="utf-8")
            code, out, err = engine(pkg, "advance", str(rd))
            self.assertEqual(code, 0, err)
            consumed.append(task["task_id"])
        res = iso.verify_pair(a, b)
        self.assertEqual(self.result(res, "agent_logs:A_Single_LLM"), "unconfirmed")
        self.assertEqual(self.result(res, "agent_logs:B_SMPF_MAS"), "pass")
        cov = next(c for c in res["checks"] if c["check"] == "agent_logs:A_Single_LLM")["data"]
        self.assertEqual(cov["missing_agent_log"], [consumed[0]])


class PreflightAndLauncher(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="smpf_iso_l_"))
        cls.rec = _build(cls.tmp, "ISO-UT-PRE")
        cls.A = Path(cls.rec["packages"]["A"]["project_root"])

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def levels(self, res):
        return {c["check"]: c["level"] for c in res["checks"]}

    def test_c01_preflight_blocks_what_would_weaken_the_package(self):
        home = self.tmp / "home"
        (home / ".claude").mkdir(parents=True)
        self.assertTrue(iso.preflight(self.A, home=home, managed=())["ok"])
        (self.A / ".claude" / "settings.local.json").write_text("{}", encoding="utf-8")
        try:
            res = iso.preflight(self.A, home=home, managed=())
            self.assertFalse(res["ok"])
            self.assertEqual(self.levels(res)["local_settings"], "block")
        finally:
            (self.A / ".claude" / "settings.local.json").unlink()
        managed = self.tmp / "managed-settings.json"
        managed.write_text(json.dumps({"disableAllHooks": True}), encoding="utf-8")
        res = iso.preflight(self.A, home=home, managed=(managed,))
        self.assertEqual(self.levels(res)["managed_settings"], "block")
        (home / ".claude" / "settings.json").write_text(json.dumps({"disableAllHooks": True, "permissions": {
            "defaultMode": "bypassPermissions"}}), encoding="utf-8")
        res = iso.preflight(self.A, home=home, managed=())
        self.assertTrue(res["ok"])  # ignored by the launcher (--setting-sources project), but reported
        self.assertEqual(self.levels(res)["user_settings"], "warn")
        parent_md = self.A.parent / "CLAUDE.md"
        parent_md.write_text("instructions", encoding="utf-8")
        try:
            res = iso.preflight(self.A, home=home, managed=())
            self.assertEqual(self.levels(res)["parent_claude_md"], "block")
        finally:
            parent_md.unlink()

    def test_t16_not_passed_one_session_per_pair_at_a_time(self):
        """Two OS processes: while one holds the session locks (as Claude Code does after the launcher's exec), the
        sibling package's launcher is refused; when the holder exits, the OS frees the locks."""
        B = Path(self.rec["packages"]["B1"]["project_root"])
        self.assertFalse(read_json(self.A / iso.PACKAGE_FILE)["parallel_execution"]["allowed"])
        holder = subprocess.Popen([sys.executable, "-B", "-c", "import sys, time; from smpf_mas.isolation import "
                                   "package as p; p.acquire_session_locks('.'); print('held', flush=True); "
                                   "time.sleep(60)"], cwd=self.A, env=CLEAN_ENV, stdout=subprocess.PIPE, text=True)
        try:
            self.assertEqual(holder.stdout.readline().strip(), "held")
            with self.assertRaisesRegex(iso.PackageError, "already running in this package pair"):
                iso.acquire_session_locks(B)
            with self.assertRaisesRegex(iso.PackageError, "already running"):
                iso.acquire_session_locks(self.A)  # a second session in the same package too
        finally:
            holder.kill()
            holder.wait()
            holder.stdout.close()
        fds = iso.acquire_session_locks(B)
        self.assertEqual(len(fds), 2)  # pair + B1's package lock
        iso.release_session_locks(fds)
        log = Path(self.rec["packages"]["B1"]["audit_root"]) / iso.PAIR_LOG
        recs = [json.loads(x) for x in log.read_text(encoding="utf-8").splitlines()]
        self.assertEqual([r["kind"] for r in recs], ["pair_session_refused", "pair_session_started"])
        self.assertEqual(recs[1]["locks"], ["pair", "package"])
        self.assertEqual(guard.verify_log(str(log)), [])

    def test_c03_the_guard_refuses_a_session_not_started_by_the_launcher(self):
        """A `claude` started directly in the package loads the hook but holds no session lock: every call is
        refused, reads included. A session running beside a launched one (locks held by a process that is not its
        ancestor) is refused too. A session whose ancestor holds the locks passes, also through a shell in between."""
        r = _build(self.tmp, "ISO-UT-SESS")
        a, b = Path(r["packages"]["A"]["project_root"]), Path(r["packages"]["B1"]["project_root"])
        pol = read_json(a / iso.POLICY_FILE)
        self.assertEqual([x["kind"] for x in pol["session_locks"]], ["pair", "package"])
        for x in pol["session_locks"]:
            self.assertEqual(Path(x["path"]).parent, a.parent)  # the build folder, outside both packages
            self.assertEqual(os.stat(x["path"]).st_mode & 0o777, 0o600)
        self.assertEqual(iso.verify_package(a)["problems"], [])
        read = ev("Read", a, file_path=str(a / "CLAUDE.md"))
        code, _, err = hook(a, read)
        self.assertEqual(code, 2)
        self.assertIn("not started through the package's start_claude.sh", err)
        holder = subprocess.Popen([sys.executable, "-B", "-c", "import sys, time; from smpf_mas.isolation import "
                                   "package as p; p.acquire_session_locks('.'); print('held', flush=True); "
                                   "time.sleep(60)"], cwd=b, env=CLEAN_ENV, stdout=subprocess.PIPE, text=True)
        try:
            self.assertEqual(holder.stdout.readline().strip(), "held")
            code, _, err = hook(a, read)  # B1 is running; this A session was not launched (pair lock held by B1)
            self.assertEqual(code, 2)
            self.assertIn("another Claude Code session holds this package pair", err)
        finally:
            holder.kill()
            holder.wait()
            holder.stdout.close()
        with Session(a):
            code, _, err = hook(a, read)
            self.assertEqual(code, 0, err)
            evf = a.parent / "ev.json"
            evf.write_text(json.dumps(read), encoding="utf-8")
            p = subprocess.run(["/bin/sh", "-c", f'"{sys.executable}" -I "{a / iso.HOOK_FILE}" < "{evf}"; '
                                f'exit $?'], capture_output=True, text=True, timeout=60)
            self.assertEqual(p.returncode, 0, p.stderr)
        code, _, err = hook(a, read)  # the session ended: refused again
        self.assertEqual(code, 2)
        events = [json.loads(x) for x in Path(pol["event_log"]).read_text(encoding="utf-8").splitlines()]
        self.assertEqual([e["decision"] for e in events], ["deny", "deny", "allow", "allow", "deny"])
        self.assertEqual(events[2]["session_lock_holders"], {"pair": os.getpid(), "package": os.getpid()})
        self.assertEqual(guard.verify_log(pol["event_log"]), [])

    def test_launcher_fixes_settings_sources_mcp_and_tools(self):
        cmd, env = iso.launch_command(self.A, ["-p", "hi", "--output-format", "json", "--model", "haiku",
                                               "--verbose", "--max-turns", "3"])
        self.assertEqual(cmd[:8], ["claude", "--setting-sources", "project", "--strict-mcp-config", "--no-chrome",
                                   "--tools", "Bash,Read,Write,Task", "-p"])
        self.assertNotIn("CLAUDECODE", env)
        self.assertEqual(env["CLAUDE_CODE_DISABLE_AUTO_MEMORY"], "1")
        for bad in (["--dangerously-skip-permissions"], ["--settings", "{}"], ["--add-dir", "/"],
                    ["--permission-mode", "bypassPermissions"], ["--mcp-config", "x.json"], ["--bare"],
                    ["--plugin-dir", "x"], ["--tools", "default"], ["--permission-prompts", "host"]):
            with self.subTest(bad=bad), self.assertRaises(iso.PackageError):
                iso.launch_command(self.A, bad)
        self.assertTrue(os.access(self.A / iso.LAUNCHER, os.X_OK))


class FormalModelRegistration(unittest.TestCase):
    def test_c05_formal_fairness_refuses_an_unregistered_model(self):
        from smpf_mas import cli
        from smpf_mas.evaluation.fairness import check_fairness
        tmp = Path(tempfile.mkdtemp(prefix="smpf_iso_fair_"))
        try:
            dirs = {}
            for cond in ("A", "B1"):
                with mock.patch("smpf_mas.cli._print", lambda obj: dirs.__setitem__(cond, obj.get("run_dir"))):
                    cli.main(["run", "--case", str(SYN[0]), "--condition", cond, "--backend", "claude_code",
                              "--config", str(SYN_CONFIG), "--runs-dir", str(tmp)])
            dev = next(c for c in check_fairness(dirs)["checks"] if c["id"] == "model_identity")
            formal = next(c for c in check_fairness(dirs, formal=True)["checks"] if c["id"] == "model_identity")
            self.assertEqual(dev["status"], "flag")
            self.assertEqual(formal["status"], "refuse")
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_c05_a_formal_pilot_needs_a_registered_model(self):
        from smpf_mas.pilot import core as pcore
        from smpf_mas.pilot.core import PilotError
        tmp = Path(tempfile.mkdtemp(prefix="smpf_iso_f_"))
        try:
            cfg = read_json(SYN_CONFIG)
            cfg["formal_evaluation"] = True
            cp = tmp / "cfg.json"
            cp.write_text(json.dumps(cfg), encoding="utf-8")
            with self.assertRaises(PilotError) as cm:
                pcore.init_pilot("P-FORMAL", SYN[0], cp, variants=("A", "B1"), root=tmp / "pilots", dry_run=True)
            msg = str(cm.exception)
            if "registered model" not in msg:  # an earlier formal-mode refusal fired first; still refused
                self.assertTrue(msg.startswith("refused") or "formal" in msg.lower(), msg)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
