import unittest

from run_local_cpu_benchmark import OUTPUT_SCHEMA, parse_json_content


class RunnerParsingTest(unittest.TestCase):
    def test_first_complete_json_survives_trailing_output(self):
        raw = (
            '{"prediction_label":"잘된 문장","feedback":"적절합니다.",'
            '"error_type":"","error_span":"","correction":""}'
            ' trailing generation that never reached a prompt'
        )

        parsed = parse_json_content(raw)

        self.assertEqual(parsed["prediction_label"], "잘된 문장")
        self.assertEqual(parsed["model_feedback"], "적절합니다.")

    def test_incomplete_json_is_rejected(self):
        with self.assertRaises(ValueError):
            parse_json_content('{"prediction_label":"잘된 문장"')

    def test_free_text_fields_have_generation_bounds(self):
        properties = OUTPUT_SCHEMA["properties"]
        for field in ("feedback", "error_type", "error_span", "correction"):
            self.assertGreater(properties[field]["maxLength"], 0)


if __name__ == "__main__":
    unittest.main()
