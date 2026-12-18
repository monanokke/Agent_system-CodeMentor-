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
PLAN = {"reference_code": GOOD, "generated_tests": [CASE]}
REQ = {"language": "Python", "task_goal": "increment"}
ISSUES = {"errors": [{"line": 1, "description": "missing increment"}]}
FIX = {"fixed_code": GOOD, "explanation": "increment"}
OPT = {"original_code": GOOD, "optimized_code": GOOD}
OK = {
    "verdict": "approved",
    "requirements_check": [{"requirement": "increment", "satisfied": True}],
}
GOAL = {
    "topic_id": "arithmetic",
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
    def test_verifier_retry_preserves_negative_check(self):
        from agents.verifier import Verifier

        broken = dict(OK, requirements_check=[{"requirement": "increment"}])
        retry = dict(OK, requirements_check=[dict(text="increment", ok=False, note="bug")])
        client = Client(broken, broken, broken, retry)
        report = Verifier(client=client).verify(REQ, BAD, GOOD, {})
        self.assertFalse(report.requirements_check[0].satisfied)
        self.assertEqual(report.requirements_check[0].comment, "bug")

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
            FIX,
            OPT,
            OK,
            LESSON,
            dict(TASK, difficulty="intermediate"),
            dict(REVIEW, reference_code=BAD),
            {"valid_input": False, "output": ""},
            dict(TASK, difficulty="intermediate"),
            REVIEW,
        )
        mentor("increment", GOOD, client, run)
        self.assertEqual(client.inputs[7]["goal"]["mode"], "challenge")
        self.assertIn("tests", client.inputs[10]["feedback"])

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

        conflict = {
            "reference_code": GOOD,
            "generated_tests": [dict(CASE, expected_output="wrong")],
        }
        client = Client(REQ, ISSUES, conflict, FIX, OPT, OK, LESSON, TASK, REVIEW)
        mentor("increment", BAD, client, run, [TestCase(**CASE)])
        self.assertEqual(client.inputs[5]["tests"]["cases"][0]["expected"], "2")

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
            {"valid_input": True, "output": "5"},
            TASK,
            dict(REVIEW, approved=False),
            TASK,
            dict(REVIEW, approved=False),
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
            (folder / "expert_review.csv").write_text(
                "test_id;repeat;gap_supported;verdict;relevance;clarity;correctness;difficulty;learning_value;originality\n1;1;yes;correct;5;5;4;4;3;3\n1;2;no;incorrect;;;;;;\n"
            )
            metrics = export(folder)
            self.assertEqual(metrics["learning_gap_precision"], 0.5)
            self.assertEqual(metrics["educational_quality_5"], 4)
            self.assertEqual(metrics["student_reuse_rate"], 0)


class RegressionTests(unittest.TestCase):
    def test_syntax_with_model(self):
        from agents.analyzer import Analyzer

        client = Client({"errors": []})
        result = Analyzer(client=client).analyze_code(REQ, "x = 1\nprint(x")
        self.assertEqual(client.inputs[0]["syntax_check"]["line"], 2)
        self.assertEqual(result.errors[0].line, 2)

    def test_even_numbers(self):
        from agents.tester import Tester
        from agents.verifier import Verifier
        from sandbox import run_python

        case = dict(CASE, input_data="-2 -3 0 7", expected_output="3")
        plan = {
            "generated_tests": [case],
            "reference_code": "print(sum(x%2==0 for x in map(int,input().split())))",
        }
        client = Client(plan, {"valid_input": True, "output": "2"})
        cases = Tester(client=client).checked_cases(
            "Сколько чётных?", [], Verifier(client=client), run_python
        )
        self.assertEqual(cases[0].expected_output, "2")
        self.assertNotIn("expected_output", client.inputs[1])

    def test_repeat_rejected(self):
        import copy

        duplicate = copy.deepcopy(TASK)
        duplicate["task"]["examples"] = [{"input": "1", "output": "1"}]
        client = Client(
            REQ, ISSUES, PLAN, FIX, OPT, OK, LESSON, duplicate, TASK, REVIEW
        )
        _, exercise = mentor("increment", BAD, client)
        self.assertEqual(exercise.task.examples[0].output, "5")
        self.assertIn("reason", client.inputs[-2]["feedback"])

    def test_topic(self):
        from pydantic import ValidationError

        from models.schemas import LearningGoal

        goal = dict(GOAL, topic="loop_boundaries", topic_id="other")
        self.assertEqual(LearningGoal(**goal).topic_id, "loop_boundaries")
        goal.pop("topic_id")
        with self.assertRaises(ValidationError):
            LearningGoal(**dict(goal, topic="неизвестно"))

    def test_diagnostics(self):
        from agents.llm_utils import trace

        events = []
        token = trace.set(events)
        try:
            Reader(client=Client({}, REQ)).read_task("test")
        finally:
            trace.reset(token)
        self.assertIn("language", events[0]["validation_error"])
        self.assertGreater(events[0]["prompt_chars"], 0)

    def test_environment_failure_is_not_a_wrong_answer(self):
        from evaluation.data import ROOT, load
        from evaluation.run_evaluation import evaluate
        from sandbox import SandboxError

        def runner(code, stdin):
            if code == GOOD:
                raise SandboxError("worker unavailable")
            return "1", None

        result = evaluate(
            load(ROOT / "dataset.json")[0], 1, Client(REQ, ISSUES, PLAN), runner
        )
        self.assertEqual(result["status"], "environment_error")
        self.assertIsNone(result["summary"]["after"])

    def test_recheck_old_attempt(self):
        from evaluation.recheck import recheck

        events = [
            {
                "stage": "ExerciseReview",
                "result": {
                    "reference_code": "import sys\nprint(sys.stdin.read().strip())"
                },
            },
            {
                "stage": "exercise_tests",
                "result": {
                    "overall_passed": False,
                    "test_results": [
                        {"test_case": {"input_data": "5", "expected_output": "5"}}
                    ],
                },
            },
        ]
        row = {"test_id": 7, "repeat": 1, "events": events}
        replay = recheck([row], {7: "print(0)"})[0]
        self.assertEqual(replay["reference_passed"], 1)
        self.assertEqual(replay["student_passed"], 0)
        self.assertFalse(events[1]["result"]["overall_passed"])

    def test_all_agents_for_every_completed_path(self):
        from agents.llm_utils import trace

        expected = [
            "Reader",
            "Analyzer",
            "Tester",
            "Fixer",
            "Optimizer",
            "Verifier",
            "Teacher",
            "TaskGenerator",
            "Verifier",
        ]
        for code in (GOOD, BAD, "print("):
            with self.subTest(code=code):
                task = dict(TASK, difficulty="intermediate") if code == GOOD else TASK
                if code == "print(":
                    task = dict(task, target_topic="Синтаксис Python")
                client = Client(
                    REQ,
                    ISSUES if code == BAD else {"errors": []},
                    PLAN,
                    FIX,
                    OPT,
                    OK,
                    LESSON,
                    task,
                    REVIEW,
                )
                events = []
                token = trace.set(events)
                try:
                    lesson, _ = mentor("increment", code, client)
                finally:
                    trace.reset(token)
                self.assertEqual(
                    [e["agent"] for e in events if "agent" in e and "result" in e],
                    expected,
                )
                self.assertEqual(
                    lesson.priorities[0].mode,
                    "challenge" if code == GOOD else "practice",
                )


class ExerciseSafetyTests(unittest.TestCase):
    def test_literal_newlines_and_ambiguous_json(self):
        from agents.llm_utils import parse_json_answer

        text = 'Ответ: ```json\n{"code":"x = 1\nprint(x)"}\n```'
        self.assertEqual(parse_json_answer(text)["code"], "x = 1\nprint(x)")
        self.assertEqual(
            parse_json_answer('{"code":"x,]", "cases":[1,],}'),
            {"code": "x,]", "cases": [1]},
        )
        for bad in ("{} {}", "[{}]", '{"code":'):
            with self.assertRaises(ValueError):
                parse_json_answer(bad)

    def test_independent_repair(self):
        wrong = dict(
            TASK, task=dict(TASK["task"], examples=[{"input": "2\n3", "output": "999"}])
        )
        client = Client(
            REQ,
            ISSUES,
            PLAN,
            FIX,
            OPT,
            OK,
            LESSON,
            wrong,
            REVIEW,
            {"valid_input": True, "output": "5"},
        )
        _, exercise = mentor("increment", BAD, client, run)
        self.assertEqual(exercise.task.examples[0].output, "5")
        self.assertNotIn("999", str(client.inputs[-1]))
        self.assertNotIn("reference_code", str(client.inputs[-1]))

    def test_repair_cannot_turn_into_repeat(self):
        wrong = dict(
            TASK, task=dict(TASK["task"], examples=[{"input": "1", "output": "999"}])
        )
        client = Client(
            REQ,
            ISSUES,
            PLAN,
            FIX,
            OPT,
            OK,
            LESSON,
            wrong,
            dict(REVIEW, reference_code=GOOD),
            {"valid_input": True, "output": "2"},
            TASK,
            REVIEW,
        )
        _, exercise = mentor("increment", BAD, client, run)
        self.assertEqual(exercise.task.examples[0].output, "5")

    def test_levels(self):
        from main import LEVELS, target_level

        for level, challenge in zip(LEVELS, ("intermediate", "advanced", "advanced")):
            self.assertEqual(target_level(level, "practice"), level)
            self.assertEqual(target_level(level, "challenge"), challenge)
        client = Client(
            REQ,
            ISSUES,
            PLAN,
            FIX,
            OPT,
            OK,
            LESSON,
            dict(TASK, difficulty="advanced"),
            REVIEW,
        )
        lesson, _ = mentor("increment", BAD, client, run, level="advanced")
        self.assertEqual(client.inputs[6]["difficulty"], "advanced")
        self.assertEqual(lesson.priorities[0].difficulty, "advanced")

    def test_unsupported_generated_code_requires_fresh_checks(self):
        unsupported = "a = {}\ndel a[0]"
        client = Client(
            REQ, ISSUES, dict(PLAN, reference_code=unsupported),
            {"lines": ["x = int(input())", "print(x+1)"]},
            {"cases": [{"stdin": "1", "stdout": "2"}, {"stdin": "5", "stdout": "6"}]},
            FIX, dict(OPT, optimized_code=unsupported),
            FIX, OPT, OK, LESSON, TASK, REVIEW,
        )
        _, exercise = mentor("increment", BAD, client)
        self.assertIn("unsupported_in_monty", client.inputs[7]["feedback"])
        self.assertEqual(exercise.task.title, "pairs")

    def test_split_plan_after_broken_json(self):
        client = Client(
            REQ,
            ISSUES,
            "bad",
            "bad",
            "bad",
            {"lines": ["x = int(input())", "print(x+1)"]},
            {"cases": [{"stdin": "1", "stdout": "2"}, {"stdin": "5", "stdout": "6"}]},
            FIX,
            OPT,
            OK,
            LESSON,
            TASK,
            REVIEW,
        )
        _, exercise = mentor("increment", BAD, client)
        self.assertEqual(exercise.task.title, "pairs")
        self.assertEqual(client.inputs[5], client.inputs[6])

    def test_split_plan_must_pass_public_examples(self):
        from models.schemas import TestCase

        client = Client(
            REQ,
            ISSUES,
            dict(
                PLAN, reference_code=BAD, generated_tests=[dict(CASE, input_data="9")]
            ),
            {"lines": [BAD]},
            {"cases": [{"stdin": "4", "stdout": "5"}, {"stdin": "5", "stdout": "6"}]},
        )
        with self.assertRaisesRegex(RuntimeError, "открытому"):
            mentor("increment", BAD, client, examples=[TestCase(**CASE)])

    def test_recover_after_unsupported_reference_and_rejection(self):
        client = Client(
            REQ,
            ISSUES,
            PLAN,
            FIX,
            OPT,
            OK,
            LESSON,
            TASK,
            dict(REVIEW, reference_code="a = {}\ndel a[0]"),
            TASK,
            dict(REVIEW, approved=False),
            TASK,
            REVIEW,
        )
        _, exercise = mentor("increment", BAD, client)
        self.assertEqual(exercise.task.title, "pairs")
        self.assertIn("instruction", client.inputs[-2]["feedback"])
