"""Phase 1: the approved research artefacts are used unchanged."""
import importlib.util
import sys
import unittest

from smpf_mas import schema, scoring
from smpf_mas.util import ROOT, SPEC_DIRS, read_json

from tests.helpers import SYN


class TestPinnedCalculator(unittest.TestCase):
    def test_scoring_module_is_the_v010_file(self):
        self.assertEqual(scoring.scoring_file_digest(), scoring.PINNED_SHA256)

    def test_modified_calculator_is_refused(self):
        orig = scoring.PINNED_SHA256
        try:
            scoring.PINNED_SHA256 = "0" * 64
            with self.assertRaises(scoring.ScoringIntegrityError):
                scoring._load()
        finally:
            scoring.PINNED_SHA256 = orig

    def test_engine_reexports_original_functions(self):
        self.assertIs(scoring.integrate.__code__.co_filename.endswith("smpf_scoring.py"), True)
        self.assertEqual(scoring.SELECTABLE_METHODS, ("multiplicative_step12", "weighted_additive_step13"))

    def test_original_package_unit_tests_pass(self):
        sys.path.insert(0, str(SPEC_DIRS["scoring"]))
        try:
            spec = importlib.util.spec_from_file_location(
                "test_smpf_scoring_v07", SPEC_DIRS["scoring"] / "tests" / "test_smpf_scoring_v07.py")
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            suite = unittest.defaultTestLoader.loadTestsFromModule(mod)
            result = unittest.TextTestRunner(stream=open("nul" if sys.platform == "win32" else "/dev/null", "w"),
                                             verbosity=0).run(suite)
            self.assertTrue(result.wasSuccessful())
            self.assertEqual(result.testsRun, 11)
        finally:
            sys.path.remove(str(SPEC_DIRS["scoring"]))

    def test_golden_outputs_reproduce_without_overwriting(self):
        sys.path.insert(0, str(SPEC_DIRS["scoring"]))
        try:
            spec = importlib.util.spec_from_file_location("run_synthetic_cases", SPEC_DIRS["pilots"] / "run_synthetic_cases.py")
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            for folder in SYN:
                self.assertEqual(mod.run(folder), read_json(folder / "expected_calculation_output.json"))
        finally:
            sys.path.remove(str(SPEC_DIRS["scoring"]))


class TestSchemas(unittest.TestCase):
    def test_every_schema_uses_only_supported_keywords(self):
        for name in schema.all_schema_names():
            schema.get_schema(name)

    def test_unknown_keyword_rejected(self):
        with self.assertRaises(schema.SchemaKeywordError):
            schema._check_keywords({"type": "object", "patternProperties": {}})

    def test_original_intake_tool_output_is_a_valid_bundle(self):
        spec = importlib.util.spec_from_file_location("normalize_intake", SPEC_DIRS["intake"] / "normalize_intake.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        blank = read_json(SPEC_DIRS["intake"] / "examples" / "six_section_intake_blank.json")
        bundle = mod.normalize_six_sections(blank)
        self.assertEqual(schema.validate_named("standardized_research_bundle", bundle), [])
        self.assertEqual(bundle["original_evidence"], [])  # tool never creates evidence

    def test_validator_semantics(self):
        s = {"type": "object", "additionalProperties": False, "required": ["a"],
             "properties": {"a": {"type": ["integer", "null"], "enum": [None, 0, 1, 3]},
                            "b": {"type": "string", "pattern": "^E\\d+$"}}}
        self.assertEqual(schema.validate({"a": 3}, s), [])
        self.assertEqual(schema.validate({"a": None}, s), [])
        self.assertTrue(schema.validate({"a": True}, s))      # bool is not an integer
        self.assertTrue(schema.validate({"a": 2}, s))         # not in enum
        self.assertTrue(schema.validate({"a": 1, "c": 1}, s))  # additionalProperties
        self.assertTrue(schema.validate({"a": 1, "b": "X1"}, s))
        self.assertTrue(schema.validate({}, s))

    def test_spec_files_untouched(self):
        # spot-check: the approved method rules still declare the three rankings
        rules = read_json(ROOT / "02_SMPF_Method_Rules" / "method_rules_v07.json")
        self.assertEqual(rules["stage4"]["three_rankings_must_be_retained"],
                         ["qfd_only", "multiplicative_step12", "weighted_additive_step13"])


if __name__ == "__main__":
    unittest.main()
