import json
import unittest
from types import SimpleNamespace

from agents.reader import Reader
from main import mentor
from sandbox import run_python

GOOD = "print(int(input())+1)"
BAD = "print(input())"
CASE = {
    "name": "one",
    "is_critical": False,
    "description": "one",
    "input_data": "1",
    "expected_output": "2",
    "test_type": "positive",
}
PLAN = {"generated_tests": [CASE]}
REQ = {"language": "Python", "task_goal": "increment"}
ISSUES = {"errors": [{"line": 1, "description": "missing increment"}]}
FIX = {"fixed_code": GOOD, "explanation": "increment"}
OPT = {"original_code": GOOD, "optimized_code": GOOD}
OK = {
    "verdict": "approved",
    "requirements_check": [{"requirement": "increment", "satisfied": True}],
}
GOAL = {
    "mode": "practice",
    "topic": "addition",
    "skill": "add",
    "difficulty": "beginner",
    "evidence": ["missing increment"],
}
LESSON = {"priorities": [GOAL]}
TASK = {
    "target_topic": "addition",
    "learning_objective": "add",
    "difficulty": "beginner",
    "task": {
        "title": "pairs",
        "description": "Sum two numbers",
        "input_data": "two lines",
        "output_data": "sum",
        "examples": [{"input": "2\n3", "output": "5"}],
    },
}
REVIEW = {
    "approved": True,
    "feedback": "",
    "reference_code": "print(int(input())+int(input()))",
}


class Client:
    def __init__(self, *answers):
        self.chat = self
        self.answers = iter(answers)
        self.inputs = []

    def create(self, request):
        self.inputs.append(json.loads(request.messages[1].content[0].text))
        answer = next(self.answers)
        text = answer if isinstance(answer, str) else json.dumps(answer)
        return SimpleNamespace(
            messages=[SimpleNamespace(content=[SimpleNamespace(text=text)])]
        )


def run(code, value):
    if code == GOOD and value == "3 8 2":
        return "8", None
    if code == REVIEW["reference_code"]:
        return "5", None
    return ("2" if code == GOOD else "1"), None


class MentorTests(unittest.TestCase):
    def test_retry_and_feedback(self):
        client = Client(
            REQ,
            ISSUES,
            PLAN,
            FIX,
            dict(OPT, optimized_code=BAD),
            OK,
            FIX,
            OPT,
            OK,
            LESSON,
            TASK,
            REVIEW,
        )
        _, task = mentor("increment", BAD, client, run)
        self.assertEqual(task.target_topic, GOAL["topic"])
        self.assertFalse(client.inputs[6]["feedback"]["tests"]["overall_passed"])
        self.assertFalse(client.inputs[9]["original_tests"]["overall_passed"])
        self.assertTrue(client.inputs[9]["corrected_tests"]["overall_passed"])
        self.assertEqual(client.inputs[10]["goal"]["skill"], "add")

    def test_challenge_and_recheck(self):
        client = Client(
            REQ,
            {"errors": []},
            PLAN,
            OPT,
            OK,
            {"priorities": [dict(GOAL, mode="challenge")]},
            TASK,
            dict(REVIEW, reference_code=BAD),
            TASK,
            REVIEW,
        )
        mentor("increment", GOOD, client, run)
        self.assertEqual(client.inputs[6]["goal"]["mode"], "challenge")
        self.assertIn("tests", client.inputs[8]["feedback"])

    def test_rejection_stops_before_teacher(self):
        client = Client(
            REQ, ISSUES, PLAN, *([FIX, OPT, dict(OK, verdict="needs_review")] * 3)
        )
        with self.assertRaisesRegex(RuntimeError, "трёх"):
            mentor("increment", BAD, client, run)

    def test_invalid_json_and_schema(self):
        reader = Reader(
            client=Client(
                "bad",
                {},
                "```json\n" + json.dumps(REQ) + "\n```",
            )
        )
        self.assertEqual(reader.read_task("increment").language, "Python")
        with self.assertRaises(RuntimeError):
            Reader(client=Client({}, {}, {})).read_task("test")

    def test_user_example_overrides_model(self):
        from models.schemas import TestCase

        conflict = {"generated_tests": [dict(CASE, expected_output="wrong")]}
        client = Client(REQ, ISSUES, conflict, FIX, OPT, OK, LESSON, TASK, REVIEW)
        mentor("increment", BAD, client, run, [TestCase(**CASE)])
        self.assertEqual(client.inputs[5]["tests"]["generated_tests"], [CASE])

    def test_invalid_exercise(self):
        client = Client(
            REQ,
            ISSUES,
            PLAN,
            FIX,
            OPT,
            OK,
            LESSON,
            TASK,
            dict(REVIEW, approved=False),
            TASK,
            dict(REVIEW, reference_code=BAD),
        )
        with self.assertRaisesRegex(RuntimeError, "задания"):
            mentor("increment", BAD, client, run)


class SandboxTests(unittest.TestCase):
    def test_pipeline(self):
        client = Client(REQ, ISSUES, PLAN, FIX, OPT, OK, LESSON, TASK, REVIEW)
        mentor("increment", BAD, client)

    def test_limits(self):
        for code in [
            "while True: pass",
            'print("a"*20000)',
            "x=bytearray(200000000)",
            "import os;os.fork()",
            'open("/tmp/new","w")',
            'import socket;socket.create_connection(("192.0.2.1",80))',
        ]:
            with self.subTest(code=code):
                self.assertIsNotNone(run_python(code, "")[1])


class EvaluationTests(unittest.TestCase):
    def test_trace_and_holdout(self):
        from evaluation.data import ROOT, load
        from evaluation.run_evaluation import evaluate

        sample = load(ROOT / "dataset.json")[0]
        client = Client(REQ, ISSUES, PLAN, FIX, OPT, OK, LESSON, TASK, REVIEW)
        result = evaluate(sample, 1, client, run)
        self.assertEqual(result["summary"]["status"], "success")
        self.assertEqual(result["summary"]["calls"], 9)
        self.assertFalse(result["summary"]["fixed"])
        self.assertEqual(len(result["hidden_after"]["test_results"]), 3)
        for value in (sample.hidden_tests[0].input, sample.expected.error_description):
            self.assertNotIn(value, json.dumps(client.inputs, ensure_ascii=False))

    def test_failure_resume_and_repeat(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory

        from evaluation.data import ROOT, load, save
        from evaluation.metrics import export
        from evaluation.run_evaluation import batch

        sample = load(ROOT / "dataset.json")[0]
        with TemporaryDirectory() as temp:
            folder = Path(temp)
            save(folder / "results.json", [])
            batch(folder, [sample], 1, Client({}, {}, {}), run)
            self.assertIsNone(export(folder)["accuracy"])
            client = Client(
                *([REQ, ISSUES, PLAN, FIX, OPT, OK, LESSON, TASK, REVIEW] * 2)
            )
            batch(folder, [sample], 2, client, run)
            batch(folder, [sample], 2, Client(), run)
            metrics = export(folder)
            self.assertEqual(metrics["count"], 2)
            records = json.loads((folder / "results.json").read_text(encoding="utf8"))
            self.assertEqual(
                [(r["test_id"], r["repeat"]) for r in records],
                [(sample.test_id, 1), (sample.test_id, 2)],
            )
            self.assertEqual(
                records[0]["exercise"]["task"]["title"], TASK["task"]["title"]
            )
            self.assertEqual(metrics["tp"], 2)
            self.assertEqual(metrics["success_rate"], 1)
            self.assertEqual(metrics["fixed"], 0)
            self.assertTrue((folder / "summary.csv").exists())
