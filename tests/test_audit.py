import unittest

from evaluation.audit import audit


def entry(i, tokens, status="success"):
    return {
        "test_id": i,
        "repeat": 1,
        "events": [{"agent": "Reader", "stage": "TaskRequirements", "tokens": tokens}],
        "summary": {
            "status": status,
            "calls": 1,
            "detected": True,
            "has_error": True,
            "line_correct": True,
            "topic_correct": True,
            "mode_correct": True,
            "difficulty_correct": True,
            "examples_passed": True,
            "after": 3,
            "hidden_count": 3,
            "expected_topic": "syntax",
        },
    }


class AuditTests(unittest.TestCase):
    def test_projection_includes_failures(self):
        rows = [entry(1, 100), entry(2, 200), entry(3, 30, "pipeline_error")]
        rows[1]["summary"]["after"] = 1
        report = audit(rows, 6)
        self.assertEqual(report["estimated_total"], 660)
        self.assertEqual(report["mismatch_rate"], 0.5)
        self.assertEqual(report["mismatches"], {"hidden_tests": ["2/1"]})
        self.assertEqual(report["success"], 2)

    def test_missing_and_prior(self):
        row = entry(1, None)
        row["prior_tokens"] = 100
        result = audit([row], 80)
        self.assertIsNone(result["estimated_total"])
        self.assertEqual(result["recorded_tokens"], 100)
