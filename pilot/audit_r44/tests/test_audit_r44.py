"""Round 44 audit follow-up: traceability tests for docs/AUDIT_FOLLOWUP_R44_20261112.md.

They recompute the facts the report states (git history, the preserved push evidence, the backups and their integrity,
the quoted source lines, the 39-cell classes) and check that the report contains no personal identifiers. They only
READ: git is called through an allow-list of read-only subcommands, backups are opened read-only, nothing is written.
They are software tests of a document, not research validation.

Run:  PYTHONDONTWRITEBYTECODE=1 python -B -m unittest discover -s pilot/audit_r44/tests -t pilot/audit_r44
Tests that need the git-ignored backups, the evidence bundle or the local Claude transcripts skip when those are absent.
"""
import glob
import hashlib
import json
import os
import re
import stat
import subprocess
import unittest
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
PKG = os.path.dirname(HERE)
PILOT = os.path.dirname(PKG)
ROOT = os.path.dirname(PILOT)

DOC = os.path.join(ROOT, "docs", "AUDIT_FOLLOWUP_R44_20261112.md")
BK = os.path.join(ROOT, "backups", "runs")
EVID = os.path.join(ROOT, "backups", "reports", "R44_push_evidence_20261112")
STAMP = "20261112T031901Z"
LEDGER = os.path.join(BK, "R44_BACKUP_LEDGER_%s.json" % STAMP)
SUMS = os.path.join(BK, "R44_SHA256SUMS_%s.txt" % STAMP)

COMMITS = ("1ca807d16fba94b279b7a2b1e3cb7b67241496d6", "81540bd511c17f1df2db1588018d4bda3a5fabea",
           "7e587f35cc48330012c25c5d09d952e6ba5c144d", "665e0d3d90b4811ee303540485237dfc7a616504")
COMMIT_TIMES = ("2026-11-12T10:33:09+08:00", "2026-11-11T09:32:56+08:00", "2026-11-11T09:32:28+08:00",
                "2026-11-09T21:09:26+08:00")
OUTPUT_SHA = "e8bbfb8e60e13a3adcf73479c76d8ed05590d30d46b422c37c563295de6e7ef6"
EXPECTED_SOURCES = {"c-live": 135, "d-live": 44, "e-live": 22, "e-second": 13, "case-inputs": 7, "configs": 11,
                    "pilot-records": 92, "docs": 34, "researcher-instructions": 148}
RUN_IDS = {"c-live": "RUN-20261109T053145-8314ab", "d-live": "RUN-20261109T053147-06b20b",
           "e-live": "RUN-20261111T021007-3af84e", "e-second": "RUN-20261111T024051-3cebcb"}
LOCAL_NAME = "Yue" + "Liao"          # built from pieces so this file does not carry the user name itself

READ_ONLY_GIT = {"log", "rev-parse", "diff", "diff-tree", "ls-files", "ls-tree", "grep", "status", "check-ignore",
                 "config", "show", "branch"}


def git(*args):
    assert args[0] in READ_ONLY_GIT, "tests may only run read-only git subcommands, got %r" % (args,)
    return subprocess.run(["git", "--no-optional-locks", *args], cwd=ROOT, capture_output=True, text=True,
                          encoding="utf-8")


def read(path):
    with open(path, encoding="utf-8") as fh:
        return fh.read()


def jload(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def sha_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def md_tables(text):
    lines = text.split("\n")
    i = 0
    while i < len(lines):
        if lines[i].startswith("|"):
            j = i
            while j < len(lines) and lines[j].startswith("|"):
                j += 1
            yield i + 1, lines[i:j]
            i = j
        else:
            i += 1


def n_cells(line):
    return len(line.strip().replace("\\|", "\x00").strip("|").split("|"))


def section(text, heading):
    """Text of the '## ' section whose heading starts with `heading`."""
    parts = re.split(r"(?m)^## ", text)
    for p in parts:
        if p.startswith(heading):
            return p
    raise AssertionError("no section %r" % heading)


def zip_for(label):
    hits = [p for p in glob.glob(os.path.join(BK, "*__r44-%s__*.zip" % label))]
    assert len(hits) == 1, (label, hits)
    return hits[0]


def transcripts_dir():
    hits = glob.glob(os.path.join(os.path.expanduser("~"), ".claude", "projects", "*SMPF-MAS"))
    return hits[0] if hits else None


class TestReadOnlyDiscipline(unittest.TestCase):
    def test_the_git_helper_refuses_every_write_subcommand(self):
        for sub in ("push", "commit", "reset", "revert", "fetch", "pull", "checkout", "gc", "update-index", "tag"):
            with self.assertRaises(AssertionError):
                git(sub)

    def test_no_pycache_was_written_by_this_package(self):
        for base, dirs, _ in os.walk(PKG):
            self.assertNotIn("__pycache__", dirs)

    def test_the_single_d3b_record_is_intact(self):
        d3b = os.path.join(PILOT, "d3b")
        outs = [os.path.join(b, f) for b, _, fs in os.walk(d3b) for f in fs if f == "output.json"]
        self.assertEqual(len(outs), 1)
        self.assertEqual(sha_file(outs[0]), OUTPUT_SHA)


class TestGitHistory(unittest.TestCase):
    def test_the_four_commits_in_order(self):
        self.assertEqual(tuple(git("log", "--format=%H").stdout.split()), COMMITS)

    def test_author_equals_committer_and_the_times_are_as_stated(self):
        rows = git("log", "--format=%an|%ae|%ad|%cn|%ce|%cd", "--date=iso-strict").stdout.strip().split("\n")
        self.assertEqual(len(rows), 4)
        for row, when in zip(rows, COMMIT_TIMES):
            an, ae, ad, cn, ce, cd = row.split("|")
            self.assertEqual((an, ae, ad), (cn, ce, cd))
            self.assertEqual(ad, when)
            self.assertEqual(an, "unknown")

    def test_commit_messages_state_no_push_and_name_the_claude_coauthor(self):
        want = {COMMITS[0]: "Claude Sonnet 5.5", COMMITS[1]: "Claude Opus 5.5", COMMITS[2]: "Claude Opus 5.5",
                COMMITS[3]: "Claude Sonnet 5.5"}
        for c, who in want.items():
            self.assertIn("Co-Authored-By: %s" % who, git("log", "-1", "--format=%B", c).stdout, c)
        for c in COMMITS[:3]:
            self.assertIn("no push", git("log", "-1", "--format=%B", c).stdout.lower(), c)

    def test_file_counts_of_the_pushed_commits(self):
        ns = git("diff", "--name-status", "--no-renames", COMMITS[3], COMMITS[0]).stdout.strip().split("\n")
        status = [l.split("\t")[0] for l in ns]
        self.assertEqual((status.count("A"), status.count("M"), len(ns)), (127, 28, 155))
        tops = {}
        for l in ns:
            p = l.split("\t")[1]
            top = p.split("/")[0] if "/" in p else "(root)"
            tops[top] = tops.get(top, 0) + 1
        self.assertEqual(tops, {"pilot": 85, "smpf_mas": 25, "docs": 25, "tests": 14, "tools": 2, "(root)": 2,
                                "data": 1, "configs": 1})
        per = [len(git("diff-tree", "--no-commit-id", "--name-only", "-r", "--no-renames", c).stdout.split("\n")) - 1
               for c in (COMMITS[2], COMMITS[1], COMMITS[0])]
        self.assertEqual(per, [3, 49, 105])
        self.assertEqual(len(git("ls-tree", "-r", "--name-only", COMMITS[3]).stdout.strip().split("\n")), 257)
        self.assertEqual(len(git("ls-tree", "-r", "--name-only", COMMITS[0]).stdout.strip().split("\n")), 384)

    def test_sixteen_pushed_files_carry_local_paths_and_all_are_in_pilot(self):
        pat = "%s|C:[\\\\/]+Users|AppData[\\\\/]" % LOCAL_NAME
        out = git("grep", "-I", "-l", "-E", pat, COMMITS[0], "--", ".").stdout.strip().split("\n")
        files = [l.split(":", 1)[1] for l in out if l]
        self.assertEqual(len(files), 16)
        self.assertTrue(all(f.startswith("pilot/") for f in files), files)

    def test_no_secret_like_string_in_the_pushed_tree(self):
        pat = "sk-ant-[A-Za-z0-9_-]{10,}|ghp_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|AKIA[0-9A-Z]{16}|-----BEGIN [A-Z ]*PRIVATE KEY"
        cp = git("grep", "-I", "-n", "-E", pat, COMMITS[0], "--", ".")
        self.assertEqual(cp.returncode, 1, cp.stdout[:200])

    def test_the_remote_tracking_reflog_records_exactly_the_two_pushes(self):
        p = os.path.join(ROOT, ".git", "logs", "refs", "remotes", "origin", "main")
        if not os.path.exists(p):
            self.skipTest("no remote-tracking reflog")
        lines = read(p).strip().split("\n")
        self.assertGreaterEqual(len(lines), 2)
        self.assertIn(" 1794229876 +0800\tupdate by push", lines[0])
        self.assertIn(" 1794450836 +0800\tupdate by push", lines[1])
        self.assertTrue(lines[1].split()[1] == COMMITS[0])


@unittest.skipUnless(os.path.isdir(EVID), "evidence bundle not present")
class TestEvidenceBundle(unittest.TestCase):
    def test_every_evidence_file_matches_the_checksum_list(self):
        n = 0
        for line in read(os.path.join(EVID, "SHA256SUMS.txt")).strip().split("\n"):
            digest, name = line.split(None, 1)
            name = name.lstrip("*")
            self.assertEqual(sha_file(os.path.join(EVID, name)), digest, name)
            n += 1
        self.assertEqual(n, 12)

    def test_the_vscode_git_log_shows_the_second_push(self):
        t = read(os.path.join(EVID, "vscode_Git_20261111T103723_window2.log"))
        self.assertIn("2026-11-12 10:33:56.822 [info] > git push origin main:main", t)
        self.assertIn("665e0d3..1ca807d  main -> main", t)
        self.assertIn("Opened repository (path): c:\\Users\\", t)

    def test_the_vscode_git_log_shows_the_first_push_and_the_remote_being_added(self):
        t = read(os.path.join(EVID, "vscode_Git_20261109T085002_window3.log"))
        self.assertIn("2026-11-09 21:11:02", t)
        self.assertRegex(t, r"> git remote add origin https://github\.com/[^ \n]+\.git")
        self.assertIn("2026-11-09 21:11:16.368 [info] > git push -u origin main", t)

    def test_the_remote_holds_only_main_at_the_local_head(self):
        lines = read(os.path.join(EVID, "ls_remote_authenticated_20261112.txt")).strip().split("\n")
        self.assertEqual(sorted(l.split("\t")[1] for l in lines), ["HEAD", "refs/heads/main"])
        self.assertTrue(all(l.split("\t")[0] == COMMITS[0] for l in lines))

    def test_anonymous_api_access_was_refused(self):
        self.assertTrue(read(os.path.join(EVID, "github_api_anonymous_20261112.txt")).strip().endswith("HTTP 404"))

    def test_the_two_push_entries_are_in_the_saved_reflog(self):
        lines = read(os.path.join(EVID, "git_reflog_origin_main.txt")).strip().split("\n")
        self.assertEqual([l.count("update by push") for l in lines], [1, 1])

    def test_no_other_session_issued_a_git_push(self):
        txt = read(os.path.join(EVID, "claude_transcript_git_push_commit_scan.txt"))
        first = txt.split("== user-text mentions of push")[0]
        rows = [l for l in first.split("\n") if l.startswith("('")]
        self.assertGreaterEqual(len(rows), 4)
        for r in rows:
            m = re.match(r"\('([^']*)', '([^']*)'", r)
            if m and m.group(2) != "1fa9be18":
                self.assertNotIn("git push", r)


@unittest.skipUnless(os.path.exists(LEDGER), "backups not present")
class TestBackups(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ledger = jload(LEDGER)

    def test_nine_sources_with_the_stated_file_counts(self):
        self.assertEqual({k: v["files"] for k, v in self.ledger["sources"].items()}, EXPECTED_SOURCES)

    def test_the_ledger_records_head_and_a_clean_tool_version(self):
        self.assertEqual(self.ledger["git"]["HEAD"], COMMITS[0])
        self.assertEqual(self.ledger["tool"], "tools/backup_runs.py")
        self.assertEqual(self.ledger["tool_version"], "1.0.0")

    def test_sources_were_unchanged_by_the_backup(self):
        for k, v in self.ledger["sources"].items():
            self.assertTrue(v["source_unchanged_hash_size_mtime"], k)
            self.assertEqual(v["source_agg_sha256_before"], v["source_agg_sha256_after"], k)

    def test_the_recorded_verification_passed(self):
        for k, v in self.ledger["sources"].items():
            tv = v["verify"]["tool_verify"]
            self.assertTrue(tv["ok"] and tv["archive_sha256_ok"] and tv["files_ok"], k)
            ind = v["verify"]["independent"]
            self.assertTrue(ind["zip_sha256_recomputed_equals_manifest"], k)
            self.assertTrue(ind["zip_member_count_equals_manifest_file_count"], k)
            self.assertIsNone(ind["zip_crc_test_bad_member"], k)

    def test_every_archive_still_matches_its_ledger_and_manifest_hashes(self):
        for k, v in self.ledger["sources"].items():
            zp = os.path.join(BK, v["archive"])
            man = jload(os.path.join(BK, v["manifest"]))
            self.assertEqual(sha_file(zp), v["archive_sha256"], k)
            self.assertEqual(man["archive_sha256"], v["archive_sha256"], k)
            self.assertEqual(man["file_count"], EXPECTED_SOURCES[k], k)
            with zipfile.ZipFile(zp) as z:
                self.assertIsNone(z.testzip(), k)
                want = {"%s/%s" % (man["source_name"], f["path"]): f["sha256"] for f in man["files"]}
                got = {n: hashlib.sha256(z.read(n)).hexdigest() for n in z.namelist() if not n.endswith("/")}
                self.assertEqual(got, want, k)

    def test_the_checksum_list_covers_all_eighteen_files(self):
        lines = read(SUMS).strip().split("\n")
        self.assertEqual(len(lines), 18)
        for line in lines:
            digest, name = line.split(None, 1)
            self.assertEqual(sha_file(os.path.join(BK, name.strip())), digest, name)

    def test_new_backup_files_are_read_only(self):
        for p in glob.glob(os.path.join(BK, "*r44*")) + [LEDGER, SUMS]:
            self.assertEqual(os.stat(p).st_mode & stat.S_IWRITE, 0, p)

    def test_the_four_runs_have_an_intact_hash_chain_and_database(self):
        for k, rid in RUN_IDS.items():
            man = jload(os.path.join(BK, self.ledger["sources"][k]["manifest"]))
            self.assertEqual([r["run_id"] for r in man["runs"]], [rid], k)
            r = man["runs"][0]
            self.assertTrue(r["execution_log"]["chain_ok"], k)
            self.assertEqual(r["integrity_check"], "ok", k)

    def test_the_backup_directory_is_git_ignored(self):
        self.assertEqual(git("check-ignore", "-q", "backups/runs/_probe.zip").returncode, 0)

    def test_previous_backups_still_match_their_own_manifests(self):
        n = 0
        for zp in glob.glob(os.path.join(BK, "*.zip")):
            if "r44" in os.path.basename(zp):
                continue
            mp = zp + ".manifest.json"
            if not os.path.exists(mp):
                continue
            self.assertEqual(sha_file(zp), jload(mp)["archive_sha256"], os.path.basename(zp))
            n += 1
        self.assertGreaterEqual(n, 49)

    def test_the_pilot_backup_holds_the_single_d3b_output_unchanged(self):
        with zipfile.ZipFile(zip_for("pilot-records")) as z:
            self.assertEqual(hashlib.sha256(z.read("pilot/d3b/run1/output.json")).hexdigest(), OUTPUT_SHA)

    def test_the_case_input_backup_holds_cases_c_d_e(self):
        with zipfile.ZipFile(zip_for("case-inputs")) as z:
            names = " ".join(z.namelist())
        for case in ("SYN_C_SLEEP_COMPLETE_V2.json", "SYN_D_ACTIVITY_COMPLETE_V2.json", "SYN_E_SPEAKING_COMPLETE_V3.json"):
            self.assertIn(case, names)

    def test_the_instruction_backup_holds_the_verbatim_researcher_text(self):
        want = {"instr_round5.txt": "Do not require direct user statements for every SOC",
                "instr_round8.txt": "D-16: Reject the proposed strict explicit-user-goal requirement.",
                "instr_round9.txt": "Verify D-16 against the approved SOP before proposing",
                "instr_round22.txt": "照建議處裡",
                "instr_round40.txt": "A2: Conditionally approve the candidate meaningfulness evidence criteria"}
        with zipfile.ZipFile(zip_for("researcher-instructions")) as z:
            for name, quote in want.items():
                self.assertIn(quote, z.read("acceptance/" + name).decode("utf-8"), name)

    def test_the_second_e_run_was_created_at_the_time_the_report_states(self):
        with zipfile.ZipFile(zip_for("e-second")) as z:
            info = json.loads(z.read(RUN_IDS["e-second"] + "/run.json").decode("utf-8"))
            names = z.namelist()
        self.assertEqual(info["created_at"], "2026-11-11T02:40:51.324+00:00")
        self.assertFalse(any(n.endswith("run_owner.json") for n in names))


class TestSourceLinesCitedByTheReport(unittest.TestCase):
    def setUp(self):
        self.sop = read(os.path.join(ROOT, "02_SMPF_Method_Rules", "03_SOC心理支持評估SOP.md")).split("\n")
        self.calc = read(os.path.join(ROOT, "03_QFD_SOC_Scoring", "01_計算公式與資料條件.md")).split("\n")

    def test_sop_lines(self):
        self.assertIn("使用者明確表述的目標、價值、重要性及反思參與", self.sop[8])
        self.assertIn("每個構面都必須有有效整數 1…7，缺值不得當作 1 或 0", self.sop[11])
        self.assertIn("詳細範例仍應於試行階段審核核定", self.sop[22])
        self.assertIn("讀取同一筆 DR、其關聯 UR、來源 Evidence 及情境", self.sop[25])
        self.assertIn("不從「情感分類」直接推定意義感分數", self.sop[26])
        self.assertIn("不足以評估時合法 abstain", self.sop[28])
        self.assertIn("保留問題供人工補充", self.sop[28])

    def test_calculation_document_lines(self):
        self.assertIn("未評估不得補 1、0 或 4", self.calc[13])
        self.assertIn("S_j=", self.calc[16])

    def test_evaluator_definition_and_engine_guards(self):
        agent = read(os.path.join(ROOT, ".claude", "agents", "smpf-soc-evaluator.md")).split("\n")
        self.assertIn("Never fill gaps with 1, 4 or 0", agent[19])
        quality = read(os.path.join(ROOT, "smpf_mas", "agents", "quality.py"))
        self.assertIn("a dimension is null; never filled with 1, 0 or 4", quality)
        self.assertIn('"SOC_WEIGHTS_NOT_APPROVED", "blocked"', quality)
        domain = read(os.path.join(ROOT, "smpf_mas", "agents", "domain.py"))
        self.assertIn("approved_soc_weights_readonly", domain)
        self.assertIn("importance in backend output ignored (k_i comes only from recorded ratings)", domain)
        backends = read(os.path.join(ROOT, "smpf_mas", "agents", "backends.py"))
        self.assertIn('"evaluate_soc": "03_SOC心理支持評估SOP.md"', backends)

    def test_protocol_text_cited_in_the_conflict_table(self):
        p = jload(os.path.join(PILOT, "soc_proto_v0.3_candidate", "protocol_v0.3_candidate.json"))
        self.assertEqual(p["items"]["meaningfulness"]["goal_value"],
                         "the user's explicit goal, value, importance or reflective engagement; preferences, emotions, "
                         "difficulties, observations and recollections are not goal_value")
        self.assertEqual(p["definition_map"]["meaningfulness"]["goal_value"], ["目標", "價值", "重要性", "反思參與"])
        self.assertIn("never a basis for a rating", p["mandatory_abstention"]["AB-6"])
        self.assertIn("no goal_value evidence in tier S or L", p["mandatory_abstention"]["AB-4"])
        self.assertIn("不轉成低分；缺使用者證據不是低意義感的證據", p["anchors"]["meaningfulness"]["abstain"]["abstain_or_uncertain"])
        by = {r["id"]: r for r in p["rules"]}
        self.assertIn("meaningfulness levels 2 and 3 are unassigned", by["P-15"]["text"])
        self.assertIn("importance and QFD scores do not", by["M-01"]["text"])
        self.assertIn("importance or QFD scores inside SOC", by["X-08"]["text"])
        self.assertEqual(by["X-08"]["status"], "not proposed")

    def test_the_registration_gap_claimed_for_d16_is_real(self):
        self.assertNotIn("D-16", read(os.path.join(ROOT, "docs", "DECISION_REGISTER_SUPPLEMENT.md")))
        line = read(os.path.join(ROOT, "docs", "ACCEPTANCE_REPORT_20261111.md")).split("\n")[143]
        self.assertIn("D-16 確認依 SOP 原文", line)

    def test_open_decisions_cited(self):
        t = read(os.path.join(ROOT, "docs", "OPEN_DECISIONS.md"))
        for od in ("OD-3", "OD-4", "OD-8", "OD-9", "OD-16"):
            self.assertIn("| %s |" % od, t)


class TestDocument(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = read(DOC)
        cls.cls = jload(os.path.join(PILOT, "soc_method_review_r43", "classification_r43.json"))

    def test_sections_exist_in_order(self):
        heads = re.findall(r"(?m)^## (\d+)\.", self.doc)
        self.assertEqual(heads, [str(i) for i in range(10)])

    def test_every_table_row_has_the_header_width(self):
        for start, rows in md_tables(self.doc):
            width = n_cells(rows[0])
            for k, row in enumerate(rows):
                self.assertEqual(n_cells(row), width, "line %d: %s" % (start + k, row[:80]))

    def test_no_personal_identifier_in_the_report(self):
        for bad in (LOCAL_NAME, "ADAT", "theyue", "micadat", "AppData", "C:/Users", "C:\\Users"):
            self.assertNotIn(bad, self.doc, bad)
        self.assertIsNone(re.search(r"[\w.+-]+@[\w-]+\.[\w.]+", self.doc))
        self.assertNotIn("github.com/", self.doc)

    def test_standing_statements(self):
        for s in ("沒有 push、revert、reset 或任何 git 寫入", "沒有指派評分、核准棄權或宣告 G3 通過", "也不是研究驗證",
                  "沒有上傳任何資料", "沒有改引擎、prompt、SOP、公式、權重、Gate 門檻、案例資料與已核准決定"):
            self.assertIn(s, self.doc)

    def test_the_numbers_in_the_push_section(self):
        s = section(self.doc, "1. push")
        for token in ("257 檔", "淨 155 個", "新增 127、修改 28", "遠端共 384 個追蹤檔", "16 個 `pilot/` 檔", "152 份",
                      "17 個提到 push", "`7e587f3`（3 檔）", "`81540bd`（49 檔）", "`1ca807d`（105 檔）", "10:33:56.822",
                      "`665e0d3..1ca807d  main -> main`", "12 個證據檔"):
            self.assertIn(token, s, token)

    def test_the_backup_table_matches_the_archives(self):
        if not os.path.exists(LEDGER):
            self.skipTest("backups not present")
        s = section(self.doc, "2. 備份")
        rows = [l for l in s.split("\n") if l.startswith("| ") and "`r44-" in l]
        self.assertEqual(len(rows), 9)
        for row in rows:
            cells = [c.strip() for c in row.strip().strip("|").split("|")]
            label = cells[1].strip("`")[len("r44-"):]
            self.assertEqual(int(cells[3]), EXPECTED_SOURCES[label], label)
            self.assertEqual(int(cells[4].replace(",", "")), round(os.path.getsize(zip_for(label)) / 1024), label)
        for token in (STAMP, "98 個檔（49 份備份）", "新增 20 個", "9／9"):
            self.assertIn(token, s, token)

    def test_the_five_classes_equal_the_r43_classification(self):
        s = section(self.doc, "5. 五類區分")
        c = self.cls["counts"]
        self.assertEqual(c["by_primary"], {"1": 2, "2": 22, "3": 4, "4": 10, "5": 1})
        self.assertEqual((c["rated"], c["abstained"]), (24, 15))
        cells = self.cls["cells"]
        by = {}
        for x in cells:
            by.setdefault(x["primary"], []).append(x)
        self.assertEqual(sorted(x["cell"] for x in by[1]), ["DR08:Me", "DR11:Me"])
        self.assertEqual(sorted(x["cell"] for x in by[3]), ["DR05:M", "DR11:M", "DR13:C", "DR13:M"])
        self.assertEqual([x["cell"] for x in by[5]], ["DR09:Me"])
        self.assertTrue(all(x["dim"] == "Me" and x["rating"] is None for x in by[4]))
        self.assertEqual(sorted(x["dr"] for x in by[4]),
                         ["DR01", "DR02", "DR03", "DR04", "DR05", "DR06", "DR07", "DR10", "DR12", "DR13"])
        lv = {}
        for x in by[2]:
            lv[x["rating"]] = lv.get(x["rating"], 0) + 1
        self.assertEqual(lv, {2: 6, 3: 7, 4: 3, 5: 6})
        self.assertEqual(sum(v for k, v in lv.items() if k <= 3), 13)
        self.assertEqual({x["rating"] for x in by[1]}, {5})
        for token in ("級別 2×6、3×7、4×3、5×6", "22（T 16、N 6）", "評分 24、棄權 15（4＋10＋1）", "其中 13 格 ≤3"):
            self.assertIn(token, s, token)
        # twelve DRs carry at least one abstained cell; only DR08 is fully rated
        with_null = {x["dr"] for x in cells if x["rating"] is None}
        self.assertEqual(len(with_null), 12)
        self.assertEqual({x["dr"] for x in cells} - with_null, {"DR08"})
        self.assertIn("12 個 DR 含 null 構面（只有 DR08 三構面齊全）", s)

    def test_the_conflict_table_has_six_rows_and_one_that_needs_a_ruling(self):
        s = section(self.doc, "3. D1")
        rows = [l for l in s.split("\n") if re.match(r"\| [1-6] \|", l)]
        self.assertEqual(len(rows), 6)
        self.assertEqual(sum("需你裁定" in r for r in rows), 1)
        for token in ("E01、E04、E19", "DR01、02、03、05、12、13", "DR04、06、07、10", "`docs/ACCEPTANCE_REPORT_20261111.md` 第 144 行",
                      "選項 B（建議）", "選項 A", "新規則", "D3-B 只有 DR08、DR11 的意義感被評（皆 5"):
            self.assertIn(token, s, token)

    def test_the_cited_source_lines_are_the_ones_named(self):
        s = section(self.doc, "3. D1")
        for token in ("SOP 第 9 行", "第 12 行", "第 27 行", "第 29 行", "計算文件第 14 行", "第 26 行",
                      "`.claude/agents/smpf-soc-evaluator.md` 第 20 行"):
            self.assertIn(token, s, token)

    def test_the_approval_list_is_minimal_and_separates_clarification_from_new_rules(self):
        s = section(self.doc, "6. 最小研究者核准清單")
        rows = [l for l in s.split("\n") if re.match(r"\| [1-9] \|", l)]
        self.assertEqual(len(rows), 5)
        self.assertIn("擬議新規則", s)
        self.assertIn("方法學澄清", s)
        self.assertIn("不需要授權（維持現狀）", s)
        self.assertIn("DR09 維持 OPT-0", s)

    def test_remaining_work_covers_the_four_requested_areas(self):
        s = section(self.doc, "7. 剩餘工作")
        for token in ("**G3 驗收**", "**G4 完成**", "**端到端驗證**", "**正式研究評估前**", "沒有真實 LLM 呼叫"):
            self.assertIn(token, s, token)

    def test_d2_keeps_both_items_provisional(self):
        s = section(self.doc, "4. D2")
        self.assertIn("暫定試行解釋；不是 SOP；未凍結", s)
        self.assertIn("沒有任何格被它改變", s)
        self.assertIn("不併入 SOP；不凍結", s)

    def test_the_researcher_reply_about_the_push_is_recorded_verbatim_with_its_limits(self):
        s = section(self.doc, "1. push")
        self.assertIn("1.5 研究者回覆（2026-11-12）", s)
        self.assertIn("「是我push的，你之後可以自己評估」", s)
        self.assertIn("本人操作，視為授權", s)
        # the vague delegation is NOT read as a blanket permission: no push, no method change, no LLM, no ratings
        for limit in ("不主動 push", "方法學變更（含 D1 的落實）等你授權", "不重跑 LLM", "不給評分", "不核准棄權"):
            self.assertIn(limit, s, limit)
        # the earlier "authorization cannot be judged / please confirm" wording is gone from the whole report
        for old in ("是否授權無法由證據判斷", "仍待你回答：push 是否你本人所為", "回覆是否本人所為", "誰操作無法判斷"):
            self.assertNotIn(old, self.doc, old)
        self.assertIn("**已回覆**：本人所為，不需處置", section(self.doc, "6. 最小研究者核准清單"))


@unittest.skipUnless(transcripts_dir(), "local Claude transcripts not present")
class TestTranscriptClaims(unittest.TestCase):
    CUTOFF = "2026-11-12T03:10:00"      # before the round-44 investigation began

    @classmethod
    def setUpClass(cls):
        cls.base = transcripts_dir()
        cls.files = glob.glob(os.path.join(cls.base, "**", "*.jsonl"), recursive=True)

    def test_there_are_152_transcripts_and_none_executed_git_push_before_the_investigation(self):
        self.assertGreaterEqual(len(self.files), 152)
        pat = re.compile(r"(^|[;&|]\s*|\n\s*)git\s+(-[Cc]\s+\S+\s+)*push\b")
        for f in self.files:
            with open(f, encoding="utf-8", errors="replace") as fh:
                for line in fh:
                    if "push" not in line:
                        continue
                    try:
                        o = json.loads(line)
                    except ValueError:
                        continue
                    ts = o.get("timestamp") or ""
                    if ts and ts >= self.CUTOFF:
                        continue
                    c = (o.get("message") or {}).get("content")
                    if not isinstance(c, list):
                        continue
                    for b in c:
                        if isinstance(b, dict) and b.get("type") == "tool_use" and b.get("name") in ("Bash", "PowerShell"):
                            cmd = (b.get("input") or {}).get("command") or ""
                            self.assertIsNone(pat.search(cmd), (os.path.basename(f), ts, cmd[:120]))

    def _lines(self, prefix):
        hits = glob.glob(os.path.join(self.base, prefix + "*.jsonl"))
        self.assertEqual(len(hits), 1, prefix)
        with open(hits[0], encoding="utf-8", errors="replace") as fh:
            return [json.loads(l) for l in fh if l.strip().startswith("{")]

    def test_the_researcher_instruction_not_to_push_and_the_last_message_of_the_committing_session(self):
        rows = self._lines("64cd32a1")
        hits = [o for o in rows if o.get("timestamp", "").startswith("2026-11-11T01:30:00")
                and "暫時不要 push 至 GitHub" in json.dumps(o, ensure_ascii=False)]
        self.assertTrue(hits)
        rows = self._lines("407c0080")
        last_text = [b.get("text", "") for o in rows if (o.get("message") or {}).get("role") == "assistant"
                     for b in ((o.get("message") or {}).get("content") or []) if isinstance(b, dict) and b.get("type") == "text"][-1]
        self.assertIn("僅本機，未 push", last_text)
        self.assertTrue(max(o.get("timestamp", "") for o in rows).startswith("2026-11-12T02:33"))

    def test_the_second_e_run_and_the_ui_were_started_by_session_0e8a74d9(self):
        rows = self._lines("0e8a74d9")
        cmds = []
        for o in rows:
            for b in ((o.get("message") or {}).get("content") or []):
                if isinstance(b, dict) and b.get("type") == "tool_use" and b.get("name") == "Bash":
                    cmds.append((o.get("timestamp", ""), (b.get("input") or {}).get("command", ""), (b.get("input") or {}).get("run_in_background")))
        run = [c for c in cmds if "smpf_mas run --case data/cases/SYN_E_SPEAKING_COMPLETE_V3.json" in c[1]]
        ui = [c for c in cmds if "smpf_mas ui --port 8765" in c[1]]
        self.assertEqual(len(run), 1)
        self.assertTrue(run[0][0].startswith("2026-11-11T02:40:49"))
        self.assertEqual(len(ui), 1)
        self.assertTrue(ui[0][2])
        self.assertTrue(ui[0][0].startswith("2026-11-11T02:40:53"))
        self.assertGreaterEqual(sum("smpf_mas advance" in c[1] and "3cebcb" in c[1] for c in cmds), 3)


if __name__ == "__main__":
    unittest.main()
