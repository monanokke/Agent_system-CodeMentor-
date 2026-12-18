import argparse
import os
import sys
from pathlib import Path
from subprocess import SubprocessError

from dotenv import load_dotenv
from gigachat.exceptions import GigaChatException
from httpx import HTTPError

from agents.analyzer import Analyzer
from agents.fixer import Fixer
from agents.llm_utils import connect, record
from agents.optimizer import Optimizer
from agents.reader import Reader
from agents.task_generator import TaskGenerator
from agents.teacher import Teacher
from agents.tester import Tester
from agents.verifier import Verifier
from models.schemas import ExerciseCheck, TestCase, topic_key
from sandbox import SandboxError, run_python


def accepted(report, tests):
    return (
        tests.overall_passed
        and report.verdict == "approved"
        and bool(report.requirements_check)
        and all(check.satisfied for check in report.requirements_check)
        and not report.new_issues
        and not report.unresolved_issues
    )


LEVELS = ("beginner", "intermediate", "advanced")


def target_level(level, mode):
    if level is None:
        return None
    index = LEVELS.index(level) + int(mode == "challenge")
    return LEVELS[min(index, len(LEVELS) - 1)]


def repair_example(exercise, result, verifier, reference, runner, code, approved_code):
    # A single disputed stdout can be checked without revealing either answer.
    failed = [i for i, test in enumerate(result.test_results) if not test.passed]
    if len(failed) != 1:
        return None
    i = failed[0]
    test = result.test_results[i]
    if test.error_message is not None or not isinstance(test.actual_output, str):
        return None
    statement = exercise.task.model_dump_json(exclude={"examples"})
    vote = verifier.resolve(statement, test.test_case.input_data)
    if not vote.valid_input or vote.output.rstrip() != test.actual_output.rstrip():
        return None
    cases = list(result.generated_tests)
    output = test.actual_output.rstrip()
    cases[i] = test.test_case.model_copy(update={"expected_output": output})
    checked = Tester.test(reference, cases, runner)
    if not checked.overall_passed or any(
        Tester.test(program, cases, runner).overall_passed
        for program in dict.fromkeys((code, approved_code))
    ):
        return None
    repaired = exercise.model_copy(deep=True)
    repaired.task.examples[i].output = output
    record("repaired_exercise", repaired)
    record("exercise_tests", checked)
    return repaired


def practice(task, code, goal, generator, verifier, runner, approved_code):
    feedback = None
    for attempt in range(4):
        if attempt >= 2:
            feedback = {
                **feedback,
                "instruction": "Выбери другую постановку для того же навыка и уровня. Дай два маленьких примера с легко проверяемыми ответами. Укажи точный формат каждой строки ввода.",
            }
        exercise = generator.generate_task(task, "Python", code, goal, feedback)
        rejected = {"previous": exercise.task.description[:500]}
        if (
            topic_key(exercise.target_topic)
            not in {goal.topic_id, topic_key(goal.topic)}
            or exercise.difficulty != goal.difficulty
        ):
            feedback = {
                **rejected,
                "reason": f"Нужны target_topic={goal.topic_id}, difficulty={goal.difficulty}",
            }
            continue
        exercise.target_topic = goal.topic
        examples = [
            TestCase(
                name=str(i),
                description="Пример",
                test_type="positive",
                input_data=e.input,
                expected_output=e.output,
            )
            for i, e in enumerate(exercise.task.examples, 1)
        ]
        student = Tester.test(code, examples, runner).overall_passed
        solution = (
            student
            if approved_code == code
            else Tester.test(approved_code, examples, runner).overall_passed
        )
        duplicate = " ".join(exercise.task.description.lower().split()) in " ".join(
            task.lower().split()
        )
        record(
            "exercise_check",
            ExerciseCheck(
                student_reuse=student, solution_reuse=solution, duplicate=duplicate
            ),
        )
        if student or solution or duplicate:
            hint = {
                "min_max": "Найди разность двух экстремумов, а не один экстремум.",
                "strings": "Измени набор обрабатываемых символов. Например, разверни только часть строки.",
            }.get(goal.topic_id, "Потребуй другой результат с тем же навыком.")
            feedback = {
                **rejected,
                "reason": "Повтор условия или прежнее решение прошло все примеры. "
                + hint,
                "student_reuse": student,
                "solution_reuse": solution,
            }

            continue
        review = verifier.review_task(task, goal, exercise)
        if not review.approved:
            feedback = {**rejected, "reason": review.feedback}
            continue
        try:
            result = Tester.test(review.reference_code, examples, runner)
        except SandboxError as exc:
            if "NotImplementedError:" not in str(exc):
                raise
            feedback = {**rejected, "reason": str(exc)}
            continue
        if result.overall_passed:
            record("exercise_tests", result)
            return exercise
        record("before_repair", result)
        repaired = repair_example(
            exercise,
            result,
            verifier,
            review.reference_code,
            runner,
            code,
            approved_code,
        )
        if repaired is not None:
            return repaired
        record("exercise_tests", result)
        feedback = {
            **rejected,
            "reason": "Примеры расходятся с проверочным решением",
            "tests": result,
        }
    raise RuntimeError(
        f"Не удалось подтвердить корректность нового задания за четыре попытки. {feedback['reason']}"
    )


def mentor(task, code, client, runner=run_python, examples=(), *, level=None):
    if not task.strip() or not code.strip():
        raise ValueError("Нужны условие и код")
    reader, analyzer, fixer, optimizer, tester, verifier, teacher, generator = (
        cls(client=client)
        for cls in (
            Reader,
            Analyzer,
            Fixer,
            Optimizer,
            Tester,
            Verifier,
            Teacher,
            TaskGenerator,
        )
    )
    cases = list(examples)
    for case in cases:
        task += f"\nПример ввода\n{case.input_data}\nПример вывода\n{case.expected_output}\n"
    requirements = reader.read_task(task)
    if not requirements.language.lower().strip().startswith(("python", "питон")):
        raise ValueError("Исполнение поддерживается только для Python 3")
    analysis = analyzer.analyze_code(requirements, code)
    cases = tester.checked_cases(task, cases, verifier, runner)
    original = tester.test(code, cases, runner)
    record("original_tests", original)
    feedback = {"analysis": analysis, "student_tests": original}
    for _ in range(3):
        candidate = fixer.fix_code(requirements, code, feedback).fixed_code
        optimized = optimizer.optimize(candidate, requirements, analysis)
        proposed = optimized.optimized_code
        try:
            tests = original if proposed == code else tester.test(proposed, cases, runner)
        except SandboxError as exc:
            if "NotImplementedError:" not in str(exc):
                raise
            feedback = {
                "analysis": analysis,
                "student_tests": original,
                "previous_code": proposed,
                "unsupported_in_monty": str(exc),
            }
            continue
        record("candidate_tests", tests)
        report = verifier.verify(requirements, code, proposed, tests)
        if accepted(report, tests):
            break
        feedback.update(previous_code=proposed, tests=tests, verification=report)
    else:
        raise RuntimeError(
            "После трёх проверок решение не подтверждено. Проверьте условие и тесты."
        )
    record("approved", optimized)
    mode = (
        "challenge"
        if original.overall_passed and not analysis.errors and candidate == code
        else "practice"
    )
    difficulty = target_level(level, mode)
    lesson = teacher.explain(
        requirements,
        code,
        proposed,
        report,
        tests,
        mode,
        analysis,
        original,
        difficulty,
    )
    goal = lesson.priorities[0]
    goal.mode = mode
    if difficulty:
        goal.difficulty = difficulty
    elif mode == "challenge" and goal.difficulty == "beginner":
        goal.difficulty = "intermediate"
    if analysis.errors and analysis.errors[0].description.startswith("SyntaxError:"):
        goal.topic_id = "syntax"
        goal.topic = "Синтаксис Python"
    lesson.priorities = [goal]
    record("selected_goal", goal)
    exercise = practice(task, code, goal, generator, verifier, runner, proposed)
    return lesson, exercise


def multiline(label):
    print(label + " (отдельная строка END завершает ввод)")
    lines = []
    while (line := input()) != "END":
        lines.append(line)
    return "\n".join(lines)


def main():
    load_dotenv()
    parser = argparse.ArgumentParser(description="CodeMentor • Python 3, stdin/stdout")
    parser.add_argument("--task", type=Path, help="Условие с форматами ввода и вывода")
    parser.add_argument("--level", choices=LEVELS, help="Сложность исходной задачи")
    parser.add_argument("--code", type=Path, help="Файл решения Python")
    parser.add_argument(
        "--example",
        nargs=2,
        type=Path,
        action="append",
        default=[],
        metavar=("INPUT", "OUTPUT"),
    )
    args = parser.parse_args()
    key = os.getenv("GIGACHAT_CREDENTIALS")
    if not key:
        parser.error("Задайте GIGACHAT_CREDENTIALS")
    task = (
        args.task.read_text(encoding="utf8")
        if args.task
        else multiline("Условие, форматы ввода и вывода, ограничения")
    )
    code = (
        args.code.read_text(encoding="utf8")
        if args.code
        else multiline("Ваш код Python")
    )
    examples = [
        TestCase(
            name=f"Пример {i}",
            description="Из условия",
            test_type="positive",
            input_data=src.read_text(encoding="utf8"),
            expected_output=out.read_text(encoding="utf8"),
        )
        for i, (src, out) in enumerate(args.example, 1)
    ]
    if not task.strip():
        parser.error("Пустое условие")
    with connect(key) as client:
        lesson, exercise = mentor(
            "Python 3, stdin/stdout.\n" + task,
            code,
            client,
            examples=examples,
            level=args.level,
        )
    goal = lesson.priorities[0]
    new = exercise.task
    print(lesson.summary, *lesson.what_was_wrong, *lesson.how_to_avoid, sep="\n")
    print("\nНавык для практики", goal.skill, *goal.evidence, sep="\n")
    print(
        "\n" + new.title,
        exercise.difficulty,
        exercise.learning_objective,
        new.description,
        "Ввод",
        new.input_data,
        "Вывод",
        new.output_data,
        *new.constraints,
        sep="\n",
    )
    for i, example in enumerate(new.examples, 1):
        print(f"\nПример {i}", "Ввод", example.input, "Вывод", example.output, sep="\n")


if __name__ == "__main__":
    try:
        main()
    except (GigaChatException, HTTPError) as exc:
        sys.exit(
            f"GigaChat ({type(exc).__name__}). Проверьте подключение, ключ, модель и сертификаты."
        )
    except (RuntimeError, ValueError, OSError, EOFError, SubprocessError) as exc:
        sys.exit(str(exc))
