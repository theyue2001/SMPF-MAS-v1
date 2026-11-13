"""Local review interface: case management, evidence review, stage outputs,
Stage Gates, human decisions, traceability, logs and exports.

Security: binds to 127.0.0.1, rejects foreign Host headers (DNS rebinding) and
requires a per-process token on every POST (cross-site requests). There is no
user authentication: reviewer identity is what the reviewer types, and every
decision is logged with channel 'ui'.
"""
from __future__ import annotations

import json
import re
import secrets
import traceback
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from ..baseline import BaselineRun
from ..cases import load_case
from ..intake.common import IntakeError
from ..exports.runner import ExportNotReady, export_run
from ..runlock import RunBusy, run_lock
from ..runs import evidence_view, find_run, list_cases, list_runs, make_backend, next_actions, open_run, summarize
from ..trace import trace_requirement
from ..util import ROOT, read_json
from ..workflow import DecisionError, MASRun

STATIC = Path(__file__).parent / "static"
SAFE_FILE = re.compile(r"^SMPF_(Quality_House|Results)(_DRAFT)?\.(pdf|xlsx)$")
MIME = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8",
        ".css": "text/css; charset=utf-8", ".pdf": "application/pdf",
        ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"}


class ApiError(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


class App:
    def __init__(self, runs_dir, port, workspace=None):
        self.runs_dir = Path(runs_dir)
        self.port = port
        self.workspace = Path(workspace) if workspace else None   # intake workspace (default data/intake/)
        self.token = secrets.token_urlsafe(24)

    # ---------------------------------------------------------- read endpoints
    def run_dir(self, rid):
        try:
            return find_run(self.runs_dir, rid)
        except FileNotFoundError as exc:
            raise ApiError(404, str(exc)) from exc

    def with_run(self, rid, fn):
        run = open_run(self.run_dir(rid))
        try:
            return fn(run)
        finally:
            run.ctx.memory.close()

    def detail(self, rid):
        rd = self.run_dir(rid)
        s = summarize(rd)
        info = read_json(rd / "run.json")
        s.update(run_id=rid, backend=info["backend"], config=info["config"], created_at=info["created_at"],
                 next_actions=next_actions(rd)["actions"])

        def extra(run):
            v = run.ctx.memory.view("human")
            meta = v.get("input/case_meta")
            st = v.get("workflow/state") if not isinstance(run, BaselineRun) else None
            return {"case_meta": meta, "anticipated": (st or {}).get("anticipated_human_inputs", []),
                    "history": (st or {}).get("history", [])[-40:],
                    "exports": sorted(p.name for p in (rd / "exports").glob("SMPF_*")) if (rd / "exports").exists() else []}
        s.update(self.with_run(rid, extra))
        return s

    def stages(self, rid):
        def fn(run):
            v = run.ctx.memory.view("human")
            out = {k.replace("/", "_"): v.get(k) for k in (
                "stage1/context_analysis", "stage1/needs", "stage2/requirements", "stage2/qfd_calc", "stage3/soc",
                "stage3/soc_calc", "stage4/prioritization", "stage4/final_selection", "approved/G1", "approved/G2",
                "approved/G3", "approved/G4", "human/weights/soc", "human/weights/integration",
                "human/method_decision", "input/importance_records", "human/importance", "input/need_clues",
                "stage2/importance")}
            out["semantic_qc"] = {g: v.get(f"gate/{g}/semantic_qc") for g in ("G1", "G2", "G3")}
            return out
        return self.with_run(rid, fn)

    def gates(self, rid):
        def fn(run):
            v = run.ctx.memory.view("human")
            out = []
            for g in ("G1", "G2", "G3", "G4"):
                for ver in range(1, (v.latest_version(f"gate/{g}/report") or 0) + 1):
                    out.append(v.get(f"gate/{g}/report", ver))
            return out
        return self.with_run(rid, fn)

    def requests(self, rid):
        def fn(run):
            v = run.ctx.memory.view("human")
            return {"requests": list((v.get("human/requests") or {}).values()),
                    "decisions": v.get("human/decisions") or []}
        return self.with_run(rid, fn)

    def log(self, rid, tail):
        def fn(run):
            ok, problems = run.ctx.log.verify()
            return {"verified": ok, "problems": problems, "events": run.ctx.log.read()[-tail:]}
        return self.with_run(rid, fn)

    # ---------------------------------------------------------- write endpoints
    def create_run(self, body):
        case_path = ROOT / body["case"]
        if ROOT not in case_path.resolve().parents:
            raise ApiError(400, "case must be inside the project")
        case = load_case(case_path)
        from ..intake.pipeline import MESSAGES, require_confirmed
        try:
            require_confirmed(case)          # no Stage 1 for an intake-built bundle without researcher confirmation
        except IntakeError as exc:
            raise ApiError(409, f"{exc.code}: {MESSAGES[exc.code][0]}。{MESSAGES[exc.code][1]}") from exc
        cond = body.get("condition", "B1")
        config = read_json(ROOT / body["config"]) if body.get("config") else {}
        backend = make_backend(body.get("backend", "claude_code"), case)
        if cond == "A":
            run = BaselineRun.create(case, backend, config, self.runs_dir)
            run.advance()
        else:
            run = MASRun.create(case, cond, backend, config, self.runs_dir)
            run.advance()
        run.ctx.memory.close()
        return {"run_id": run.ctx.run_id}

    def advance(self, rid):
        rd = self.run_dir(rid)
        with run_lock(rd):
            run = open_run(rd)
            try:
                run.advance()
            finally:
                run.ctx.memory.close()
        return self.detail(rid)

    def decide(self, rid, body):
        rd = self.run_dir(rid)
        dec = {k: v for k, v in body.items() if k in ("request_id", "decision", "reviewer_id", "reviewer_role",
                                                       "rationale", "issue_ids", "subjects", "target_stage", "payload")
               and v not in (None, "", [])}
        dec["channel"] = "ui"
        with run_lock(rd):
            run = open_run(rd)
            try:
                if isinstance(run, BaselineRun):
                    raise ApiError(400, "condition A has no human review requests")
                run.submit_decision(dec)
                run.advance()
            finally:
                run.ctx.memory.close()
        return self.detail(rid)

    # ---------------------------------------------------------- intake (one-entry workflow)
    @staticmethod
    def _case_path(summary):
        """Project-relative bundle path the UI can pass to create_run (None when outside the project)."""
        bp = summary.get("bundle_path")
        if bp:
            try:
                summary["case_path"] = str(Path(bp).resolve().relative_to(ROOT.resolve())).replace("\\", "/")
            except ValueError:
                summary["case_path"] = None
        return summary

    def intake_check(self, body):
        from ..intake import pipeline as ip
        raw = {k: body.get(k) for k in ip.JOB_KEYS if k != "workspace" and body.get(k) not in (None, "")}
        raw["workspace"] = self.workspace            # the UI never writes outside the one intake workspace
        job = ip.normalize_job(raw, ROOT)             # relative paths (e.g. the mapping list) are project-relative
        return self._case_path(ip.run_intake(job, replace=bool(body.get("replace"))))

    def wizard_run(self, body):
        from ..intake import pipeline as ip, wizard
        raw = wizard.compose(body["spec"])
        raw["workspace"] = self.workspace
        job = ip.normalize_job({k: v for k, v in raw.items() if k != "generated_in" and v not in (None, "")}, ROOT)
        out = self._case_path(ip.run_intake(job, replace=bool(body.get("replace"))))
        out["generated_in"] = raw["generated_in"]
        return out

    def intake_confirm(self, body):
        from ..intake import pipeline as ip
        ip.confirm_intake(body.get("case_id"), reviewer_id=body.get("reviewer_id", ""),
                          reviewer_role=body.get("reviewer_role", ""),
                          acknowledge_warnings=bool(body.get("acknowledge_warnings")),
                          note=body.get("note"), workspace=self.workspace, channel="ui",
                          explanations=body.get("explanations") or {})
        return self._case_path(ip.read_status(body.get("case_id"), self.workspace))

    def export(self, rid, body):
        rd = self.run_dir(rid)
        with run_lock(rd):
            return export_run(rd, draft=bool(body.get("draft")), include_excerpts=bool(body.get("include_excerpts")))


def make_handler(app: App):
    class Handler(BaseHTTPRequestHandler):
        server_version = "SMPF-MAS-UI"

        def log_message(self, fmt, *args):  # quiet console
            return

        def _host_ok(self):
            return self.headers.get("Host") in (f"127.0.0.1:{app.port}", f"localhost:{app.port}")

        def _send(self, status, body: bytes, ctype):
            self.send_response(status)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Security-Policy", "default-src 'self'; style-src 'self'; script-src 'self'")
            self.end_headers()
            self.wfile.write(body)

        def _json(self, status, obj):
            self._send(status, json.dumps(obj, ensure_ascii=False, default=str).encode("utf-8"),
                       "application/json; charset=utf-8")

        def _dispatch(self, method):
            if not self._host_ok():
                return self._json(403, {"error": "bad Host header"})
            url = urlparse(self.path)
            parts = [p for p in url.path.split("/") if p]
            try:
                if method == "POST":
                    n = int(self.headers.get("Content-Length") or 0)
                    raw = self.rfile.read(n) if n else b""
                    if self.headers.get("X-SMPF-Token") != app.token:
                        raise ApiError(403, "missing or wrong UI token")
                    body = json.loads(raw or b"{}")
                if method == "GET" and not parts:
                    html = (STATIC / "index.html").read_text(encoding="utf-8").replace("{{TOKEN}}", app.token)
                    return self._send(200, html.encode("utf-8"), MIME[".html"])
                if method == "GET" and parts[0] == "static" and len(parts) == 2:
                    f = STATIC / parts[1]
                    if f.suffix not in MIME or not f.exists() or f.parent != STATIC:
                        raise ApiError(404, "not found")
                    return self._send(200, f.read_bytes(), MIME[f.suffix])
                if parts[:1] != ["api"]:
                    raise ApiError(404, "not found")
                r = parts[1:]
                if method == "POST" and r == ["fs", "list"]:
                    from . import fsbrowse
                    try:
                        return self._json(200, fsbrowse.list_dir(body.get("path"), body.get("exts"),
                                                                 "dir" if body.get("want") == "dir" else "file"))
                    except fsbrowse.BrowseError as exc:
                        raise ApiError(400, str(exc)) from exc
                if method == "POST" and r[:1] == ["wizard"] and len(r) == 2:
                    from ..intake import wizard as wz
                    if r[1] == "scan-form":
                        return self._json(200, wz.scan_form(body["path"], body.get("row")))
                    if r[1] == "scan-folder":
                        return self._json(200, wz.scan_folder(body["path"]))
                    if r[1] == "column-values":
                        return self._json(200, wz.column_values(body["path"], int(body.get("header_row") or 1),
                                                                body["column"]))
                    if r[1] == "pair":
                        return self._json(200, {"pairs": wz.pair_refs(body["refs"], body["files"])})
                    if r[1] == "run":
                        return self._json(200, app.wizard_run(body))
                if method == "POST" and r[:1] == ["identity"] and len(r) == 2:
                    from ..intake import idmap_builder as ib
                    if r[1] == "headers":
                        return self._json(200, ib.headers_of(body["path"], int(body.get("header_row") or 1),
                                                             body.get("sheet") or None))
                    if r[1] == "build":
                        return self._json(200, ib.build_identity_map(
                            body["source"], body["name_column"], body.get("out") or None,
                            header_row=int(body.get("header_row") or 1), sheet=body.get("sheet") or None,
                            alias_columns=[a for a in body.get("alias_columns", []) if a],
                            student_id_column=body.get("student_id_column") or None,
                            id_column=body.get("id_column") or None))
                    if r[1] == "lookup":          # names go to the local browser only
                        return self._json(200, {"who": ib.lookup(body["path"])})
                if r[:1] == ["intake"]:
                    from ..intake import pipeline as ip
                    if method == "GET" and r == ["intake"]:
                        return self._json(200, {"cases": ip.list_intakes(app.workspace), "mappings": sorted(
                            str(p.relative_to(ROOT)).replace("\\", "/") for p in (ROOT / "configs" / "intake").glob(
                                "google_form_mapping*.json"))})
                    if method == "GET" and len(r) == 2:
                        return self._json(200, app._case_path(ip.read_status(r[1], app.workspace)))
                    if method == "POST" and r == ["intake", "check"]:
                        return self._json(200, app.intake_check(body))
                    if method == "POST" and r == ["intake", "confirm"]:
                        return self._json(200, app.intake_confirm(body))
                    raise ApiError(404, "not found")
                if method == "GET" and r == ["cases"]:
                    return self._json(200, list_cases())
                if method == "GET" and r == ["configs"]:
                    return self._json(200, sorted(str(p.relative_to(ROOT)).replace("\\", "/")
                                                  for p in (ROOT / "configs").glob("*.json")))
                if r == ["runs"]:
                    if method == "GET":
                        return self._json(200, list_runs(app.runs_dir))
                    return self._json(200, app.create_run(body))
                if len(r) >= 2 and r[0] == "runs":
                    rid, rest = r[1], r[2:]
                    if method == "GET":
                        if not rest:
                            return self._json(200, app.detail(rid))
                        if rest == ["evidence"]:
                            return self._json(200, app.with_run(rid, evidence_view))
                        if rest == ["stages"]:
                            return self._json(200, app.stages(rid))
                        if rest == ["gates"]:
                            return self._json(200, app.gates(rid))
                        if rest == ["requests"]:
                            return self._json(200, app.requests(rid))
                        if rest == ["log"]:
                            tail = int(parse_qs(url.query).get("tail", ["200"])[0])
                            return self._json(200, app.log(rid, tail))
                        if len(rest) == 2 and rest[0] == "trace":
                            return self._json(200, app.with_run(rid, lambda run: trace_requirement(run.ctx, rest[1])))
                        if len(rest) == 2 and rest[0] == "files" and SAFE_FILE.match(rest[1]):
                            f = app.run_dir(rid) / "exports" / rest[1]
                            if not f.exists():
                                raise ApiError(404, "file not exported yet")
                            return self._send(200, f.read_bytes(), MIME[f.suffix])
                    else:
                        if rest == ["advance"]:
                            return self._json(200, app.advance(rid))
                        if rest == ["decision"]:
                            return self._json(200, app.decide(rid, body))
                        if rest == ["export"]:
                            return self._json(200, app.export(rid, body))
                raise ApiError(404, "not found")
            except ApiError as exc:
                return self._json(exc.status, {"error": str(exc)})
            except IntakeError as exc:
                from ..intake.pipeline import MESSAGES
                what, fix = MESSAGES.get(exc.code, (exc.code, ""))
                return self._json(400, {"error": f"{exc.code}: {what}。{fix}", "code": exc.code})
            except (DecisionError, ExportNotReady, RunBusy, ValueError, KeyError, FileNotFoundError) as exc:
                return self._json(400, {"error": f"{type(exc).__name__}: {exc}"})
            except Exception as exc:  # pragma: no cover - surfaced to the reviewer
                return self._json(500, {"error": f"{type(exc).__name__}: {exc}",
                                        "trace": traceback.format_exc()[-1500:]})

        def do_GET(self):
            self._dispatch("GET")

        def do_POST(self):
            self._dispatch("POST")

    return Handler


def make_server(runs_dir, port: int = 8765, workspace=None):
    app = App(runs_dir, port, workspace)
    httpd = HTTPServer(("127.0.0.1", port), make_handler(app))
    app.port = httpd.server_address[1]
    return httpd, app


def serve(runs_dir, port: int = 8765):
    httpd, app = make_server(runs_dir, port)
    print(f"SMPF–MAS UI: http://127.0.0.1:{app.port}/  (local only; Ctrl+C to stop)", flush=True)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()
