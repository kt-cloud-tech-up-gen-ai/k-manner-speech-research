import unittest

from scoring import feedback_scores


class FeedbackScoringTest(unittest.TestCase):
    def base_good(self):
        return {
            "gold_label": "잘된 문장",
            "prediction_label": "잘된 문장",
            "model_error_type": "",
            "model_error_span": "",
            "model_correction": "",
        }

    def test_empty_markers_are_consistent(self):
        for marker in ("", "없음", "해당 없음", "해당없음", "none", "null", "-"):
            with self.subTest(marker=marker):
                row = self.base_good()
                row["model_error_type"] = marker
                row["model_error_span"] = marker
                row["model_correction"] = marker
                score = feedback_scores(row)
                self.assertFalse(score["unnecessary_feedback"])
                self.assertTrue(score["overall_feedback_correct"])

    def test_real_correction_on_good_sentence_is_unnecessary(self):
        row = self.base_good()
        row["model_correction"] = "다르게 말해 주세요."
        score = feedback_scores(row)
        self.assertTrue(score["unnecessary_feedback"])
        self.assertFalse(score["overall_feedback_correct"])

    def test_bad_sentence_identical_feedback_components_pass(self):
        row = {
            "gold_label": "잘못된 문장",
            "prediction_label": "잘못된 문장",
            "gold_error_type": "명령·강압",
            "model_error_type": "명령·강압",
            "gold_error_span": "당장 하세요",
            "model_error_span": "당장 하세요",
            "reference_feedback": "명령적인 표현은 상대를 압박합니다.",
            "model_feedback": "명령적인 표현은 상대를 압박합니다.",
            "reference_correction": "가능하면 부탁드려도 될까요?",
            "model_correction": "가능하면 부탁드려도 될까요?",
        }
        score = feedback_scores(row)
        self.assertTrue(score["overall_feedback_correct"])
        self.assertFalse(score["error_omitted"])


if __name__ == "__main__":
    unittest.main()
