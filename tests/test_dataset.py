import unittest

from evaluation.data import ROOT, load


class DatasetTests(unittest.TestCase):
    def test_paired_solutions(self):
        samples = {s.test_id: s for s in load(ROOT / "dataset.json")}
        for number in range(11, 81, 2):
            with self.subTest(number=number):
                bad, good = samples[number], samples[number + 1]
                self.assertEqual(bad.task_id, good.task_id)
                self.assertEqual(bad.public(), good.public())
                self.assertEqual(bad.hidden_tests, good.hidden_tests)
                self.assertTrue(bad.expected.has_error)
                self.assertFalse(good.expected.has_error)
                self.assertEqual(len(bad.hidden_tests), 3)
                changed = [
                    i
                    for i, (a, b) in enumerate(
                        zip(
                            bad.student_code.splitlines(),
                            good.student_code.splitlines(),
                            strict=True,
                        ),
                        1,
                    )
                    if a != b
                ]
                self.assertEqual(changed, [bad.expected.error_line])
