import unittest

from tools.r3_gform_csv_to_aggregate import parse_ts, presentation_record


class GoogleFormsTimestamps(unittest.TestCase):
    def test_timestamp_formats_preserve_explicit_offsets(self):
        cases = {
            "2026/12/14 9:59:59 上午 GMT+8": "2026-12-14T09:59:59+08:00",
            "2026/12/14 12:01:02 上午 GMT+8": "2026-12-14T00:01:02+08:00",
            "2026/12/14 12:01:02 下午 GMT+8": "2026-12-14T12:01:02+08:00",
            "2026/12/14 3:10:00 PM GMT-3:30": "2026-12-14T15:10:00-03:30",
            "2026/12/14 下午 3:10:00": "2026-12-14T15:10:00",
            "2026/12/14下午3:10:00": "2026-12-14T15:10:00",
            "2026-12-14T07:10:00Z": "2026-12-14T07:10:00+00:00",
        }
        for given, expected in cases.items():
            with self.subTest(given=given):
                self.assertEqual(parse_ts(given).isoformat(), expected)

    def test_invalid_time_or_zone_remains_unparsed(self):
        for given in ("", "2026/12/14 19:00:00 上午 GMT+8", "2026/12/14 9:59:59 上午 GMT+25"):
            with self.subTest(given=given):
                self.assertIsNone(parse_ts(given))

    def test_presentation_only_reports_an_order_supported_by_timestamps(self):
        plan = {"rater_order": {"P01": ["X", "Y"]}}
        labels = {"A": "X", "B1": "Y"}
        a = "2026/12/14 9:59:59 上午 GMT+8"
        cases = (
            ("2026-12-14T02:00:00Z", {"P01": "X"}),
            ("2026-12-14T01:59:59Z", {}),
            ("2026/12/14 10:00:00", {}),
        )
        for b, expected in cases:
            with self.subTest(b=b):
                conditions = {
                    "A": {"responses": [{"rater": "P01", "ts": parse_ts(a)}]},
                    "B1": {"responses": [{"rater": "P01", "ts": parse_ts(b)}]},
                }
                record = presentation_record(plan, ["P01"], conditions, labels)
                self.assertEqual(record["observed_first"], expected)
