import unittest
from unittest.mock import patch

from evaluation.check_dataset import main


class DockerTests(unittest.TestCase):
    @patch("evaluation.check_dataset.Tester.test")
    def test_missing_engine_is_not_a_failed_submission(self, test):
        with (
            patch("sandbox.subprocess.run", side_effect=OSError),
            self.assertRaisesRegex(RuntimeError, "docker info"),
        ):
            main()
        test.assert_not_called()
