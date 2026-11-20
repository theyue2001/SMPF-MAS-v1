"""tools/qc_firstpass_eval.py (engine 0.4.8): sandbox first-pass packets are read-only on the run."""
import contextlib
import hashlib
import importlib.util
import io
import json
from pathlib import Path

from smpf_mas import qc_scope
from smpf_mas.util import ROOT, read_json

from tests.test_phase3_claude_code import fixture_answer
from tests.helpers import SYN
from tests.test_qc_q2q3 import Base, QCDriver


def tool():
    spec = importlib.util.spec_from_file_location("qc_firstpass_eval", ROOT / "tools" / "qc_firstpass_eval.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def digest(rd: Path) -> dict:
    return {p.relative_to(rd).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(rd.rglob("*")) if p.is_file()}


class TestFirstPassEval(Base):
    def run_tool(self, *argv):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            self.assertEqual(tool().main(list(argv)), 0)
        return json.loads(buf.getvalue())

    def test_packet_and_score_never_touch_the_run(self):
        drv = QCDriver()
        case, run = self.to_g2(drv)
        rd = Path(run.run_dir)
        run.close()
        before = digest(rd)
        out = self.tmp / "eval"
        res = self.run_tool("packet", str(rd), "--version", "1", "--out", str(out))
        self.assertEqual(res["status"], "pending")
        pk = read_json(res["packet"]["packet_path"])
        payload = None
        from smpf_mas.qc_consistency import ReadOnlyView
        v = ReadOnlyView(rd)
        try:
            payload = v.get("stage2/requirements", 1)
        finally:
            v.close()
        self.assertEqual(pk["inputs"]["checklist"], qc_scope.checklist_items("G2", payload))
        self.assertEqual(pk["inputs"]["review_scope"], "full")
        self.assertNotIn("human_adjudication", pk["inputs"])
        Path(pk["output_path"]).write_text(json.dumps(fixture_answer(SYN[0], pk, {}), ensure_ascii=False),
                                           encoding="utf-8")
        rep = self.run_tool("score", str(rd), "--version", "1", "--out", str(out))
        self.assertTrue(rep["coverage_complete"])
        self.assertEqual(digest(rd), before, "the run is byte-identical after packet + score")

    def test_out_inside_the_run_is_refused(self):
        drv = QCDriver()
        case, run = self.to_g2(drv)
        rd = Path(run.run_dir)
        run.close()
        with self.assertRaises(SystemExit):
            tool().main(["packet", str(rd), "--version", "1", "--out", str(rd / "eval")])
