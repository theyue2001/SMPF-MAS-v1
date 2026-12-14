import csv
import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from smpf_mas import consensus, rating_input
from tests.test_rating_input import icfg
from tools import r3_gform_csv_to_aggregate as converter

SAMPLES = Path(__file__).resolve().parents[1] / "docs" / "r3_rating_contract_v04"
ROSTER = ["P01", "P02", "P03", "P04", "P05"]
POLICY = {"min_valid_responses": 5, "status": rating_input.POLICY_APPROVED, "approval_ref": "RD-TEST"}


class GoogleFormsOrder(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.plan = self.root / "order.csv"
        self.plan.write_text("評分者代碼,先做\nP01,X\nP02,Y\nP03,X\nP04,Y\nP05,X\n", encoding="utf-8-sig")

    def convert(self, step, output, *options):
        args = ["convert", "--raters", ",".join(ROSTER), "--out-dir", str(output), "--emit", *options]
        pending = {}
        for condition in ("A", "B1"):
            name = "X01_pending_ur_ratings.json" if step == 5 else "X03_pending_dr_ratings.json"
            doc = json.loads((SAMPLES / f"{condition}_complete" / name).read_text())
            doc.update(evaluation_mode="FORMAL", release_policy=POLICY)
            pending_path = self.root / f"{condition}-pending.json"
            raw = consensus.dump(doc)
            pending_path.write_bytes(raw)
            pending[condition] = doc, consensus.file_sha256(raw)
            parsed = converter.load_pending(pending_path)
            titles = [converter.question_title(parsed, key, item, dimension)
                      for key, item, dimension in converter.cells_of(parsed)]
            response_path = self.root / f"{condition}.csv"
            with response_path.open("w", encoding="utf-8", newline="") as handle:
                writer = csv.writer(handle)
                writer.writerow(["評分者代碼", *titles])
                writer.writerows([code, *([3] * len(titles))] for code in ROSTER)
            args.extend(["--input", str(pending_path), str(response_path)])
        with redirect_stdout(io.StringIO()):
            result = converter.main(args)
        responses = {}
        for file in output.glob("X0*.json"):
            doc = json.loads(file.read_bytes())
            responses[doc["condition"]] = doc
        return result, pending, responses

    def validate(self, step, pending, response):
        doc, digest = pending
        return consensus.validate_aggregate_response(
            step, doc, digest, response, run_mode="FORMAL",
            config=icfg(evaluation_mode="FORMAL", rating_release_policy=POLICY), confirmed={},
        )

    def test_both_formal_steps_accept_the_researchers_order(self):
        for step in (5, 10):
            with self.subTest(step=step):
                code, pending, responses = self.convert(
                    step, self.root / f"step-{step}", "--plan", str(self.plan), "--a-label", "Y",
                )
                self.assertEqual(code, 0)
                self.assertEqual(set(responses), {"A", "B1"})
                for condition, response in responses.items():
                    expected = [2, 1, 2, 1, 2] if condition == "A" else [1, 2, 1, 2, 1]
                    positions = response["presentation"]["rater_positions"]
                    self.assertEqual(positions, dict(zip(ROSTER, expected)))
                    self.assertEqual(self.validate(step, pending[condition], response), [])
                    positions.pop("P05")
                    self.assertIn("V-23", " ".join(self.validate(step, pending[condition], response)))
                    positions["P05"] = expected[-1]
                    response["presentation"]["position_in_session"] = 1
                    self.assertIn("V-23", " ".join(self.validate(step, pending[condition], response)))
                    response["presentation"].pop("rater_positions")
                    self.assertEqual(self.validate(step, pending[condition], response), [])

    def test_formal_conversion_requires_a_complete_order_table(self):
        code, _, responses = self.convert(5, self.root / "without-plan")
        self.assertEqual(code, 2)
        self.assertEqual(responses, {})
        self.plan.write_text("評分者代碼,先做\nP01,X\n", encoding="utf-8")
        code, _, responses = self.convert(5, self.root / "incomplete-plan", "--plan", str(self.plan))
        self.assertEqual(code, 2)
        self.assertEqual(responses, {})

    def test_order_table_refuses_duplicate_rows(self):
        self.plan.write_text("評分者代碼,先做\nP01,X\nP01,Y\n", encoding="utf-8")
        with self.assertRaisesRegex(converter.Problem, "P01 重複"):
            converter.load_plan(self.plan, "X")
