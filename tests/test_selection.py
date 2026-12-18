import json
import unittest
from contextlib import nullcontext, redirect_stderr
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from evaluation import run_evaluation as cli
from main import practice
from models.schemas import ExerciseReview, GeneratedTask, LearningGoal
from sandbox import run_python


class SelectionTests(unittest.TestCase):
    def test_only_these_ids(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "dataset.json").write_bytes(
                (cli.ROOT / "dataset.json").read_bytes()
            )
            with (
                patch.object(cli, "ROOT", root),
                patch.object(cli, "connect", return_value=nullcontext(None)),
                patch.object(cli, "batch") as batch,
                patch.dict("os.environ", GIGACHAT_CREDENTIALS="dummy"),
                patch("sys.argv", ["runner", "--ids", "1", "5", "8", "9", "13", "1"]),
            ):
                cli.main()
            folder, rows, repeat, _ = batch.call_args.args
            self.assertEqual([s.test_id for s in rows], [1, 5, 8, 9, 13])
            self.assertEqual(repeat, 1)
            self.assertEqual(
                json.loads((folder / "config.json").read_text())["planned"], 5
            )

    def test_unknown_id_stops_before_api(self):
        with (
            patch("sys.argv", ["runner", "--ids", "1", "999999"]),
            patch.object(cli, "connect") as connect,
            redirect_stderr(StringIO()),
            self.assertRaises(SystemExit),
        ):
            cli.main()
        connect.assert_not_called()

    def test_topic_id_and_blank_example(self):
        goal = LearningGoal(
            topic_id="initialization",
            topic="Инициализация аккумулятора",
            skill="Произведение",
            mode="practice",
            difficulty="beginner",
            evidence=["Начальное значение 0"],
        )
        generator = Mock()
        generator.generate_task.return_value = GeneratedTask(
            target_topic="initialization",
            learning_objective="Умножение",
            difficulty="beginner",
            task={
                "title": "Произведение",
                "description": "Перемножьте числа строки, для пустой выведите 1.",
                "input_data": "Строка",
                "output_data": "Число",
                "examples": [
                    {"input": "", "output": "1"},
                    {"input": "2 3 4", "output": "24"},
                ],
            },
        )
        verifier = Mock()
        verifier.review_task.return_value = ExerciseReview(
            approved=True,
            feedback="",
            reference_code="p=1\nfor x in input().split():\n    p*=int(x)\nprint(p)",
        )
        exercise = practice(
            "Факториал", "print(0)", goal, generator, verifier, run_python, "print(1)"
        )
        self.assertEqual(exercise.target_topic, goal.topic)
        self.assertEqual(generator.generate_task.call_count, 1)
