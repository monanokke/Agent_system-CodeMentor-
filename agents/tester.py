from pydantic import BaseModel, Field

from agents.llm_utils import Agent, InvalidResponse, record
from models.schemas import TestCase, TesterResult, TestPlan, TestResult
from sandbox import SandboxError, run_python

SYSTEM_PROMPT = """
В Monty нет del, используй pop. Не используй sys, файлы и сторонние модули. В строках Python предпочитай одинарные кавычки.
Ты Tester системы CodeMentor. По условию составь три независимых теста.
Используй небольшие входы, которые легко проверить вручную. Не выводи длинные последовательности, если можно выбрать меньший допустимый размер.
Добавь типичный и граничный случаи. Не повторяй открытые примеры. Напиши независимое короткое решение в reference_code на Python с input() и print(). Используй только допустимые
входы и однозначные ответы. input_data и expected_output — точные строки stdin и stdout
без пояснений. Верни один объект с reference_code и generated_tests.
Внутри JSON экранируй переносы как \\n, в Python используй одинарные кавычки.
Каждый тест содержит name, description, input_data, expected_output, test_type (positive или edge). Рассчитай ответы по условию. Не предсказывай поведение программы.
"""


class ReferenceLines(BaseModel):
    lines: list[str] = Field(min_length=1, max_length=150)


class ExamplePair(BaseModel):
    stdin: str
    stdout: str


class ExamplePairs(BaseModel):
    cases: list[ExamplePair] = Field(min_length=2, max_length=5)


class PlanConflict(RuntimeError):
    """Reference and independently calculated answers disagree."""


class Tester(Agent):
    def split_plan(self, task):
        # Keep code and expected results independent, even on the fallback path.
        source = self.ask(
            ReferenceLines,
            "Реши задачу на Python. Верни строки кода по одной в lines, сохрани отступы. Только input и print, без sys и del.",
            task=task,
        )
        pairs = self.ask(
            ExamplePairs,
            "Придумай три новых допустимых теста, включая граничный. Вычисли stdout по условию. stdin и stdout — строки без пояснений.",
            task=task,
        )
        return TestPlan(
            reference_code="\n".join(source.lines),
            generated_tests=[
                TestCase(
                    name=str(i),
                    description="Дополнительный тест",
                    test_type="positive",
                    input_data=c.stdin,
                    expected_output=c.stdout,
                )
                for i, c in enumerate(pairs.cases, 1)
            ],
        )

    def checked_cases(self, task, public, verifier, runner):
        cases = list(public)
        try:
            plan = self.ask(TestPlan, SYSTEM_PROMPT, task=task)
        except InvalidResponse:
            return self.check_plan(self.split_plan(task), task, cases, verifier, runner)
        try:
            return self.check_plan(plan, task, cases, verifier, runner)
        except PlanConflict:
            pass
        except SandboxError as exc:
            if "NotImplementedError:" not in str(exc):
                raise
        return self.check_plan(self.split_plan(task), task, cases, verifier, runner)

    def check_plan(self, plan, task, public, verifier, runner):
        cases = list(public)
        generated = []
        for case in plan.generated_tests:
            if all(
                c.input_data.rstrip() != case.input_data.rstrip()
                for c in cases + generated
            ):
                generated.append(case)
        if not generated:
            if not cases:
                raise PlanConflict("Нет подтверждённых тестов")
            return cases
        if public and not self.test(plan.reference_code, public, runner).overall_passed:
            raise PlanConflict(
                "Проверочное решение Tester противоречит открытому примеру"
            )
        checked = self.test(plan.reference_code, generated, runner)
        record("plan_checks", checked)
        for result in checked.test_results:
            case = result.test_case
            if result.passed:
                cases.append(case)
                continue
            # No candidate output, student code or predicted answer in this request.
            vote = verifier.resolve(task, case.input_data)
            if not vote.valid_input:
                continue
            answer = vote.output.rstrip()
            if answer == case.expected_output.rstrip() or (
                not result.error_message and answer == result.actual_output.rstrip()
            ):
                cases.append(case.model_copy(update={"expected_output": vote.output}))
            else:
                raise PlanConflict("Не удалось согласовать ожидаемый ответ теста")
        if not cases:
            raise PlanConflict("Нет подтверждённых тестов")
        return cases

    @staticmethod
    def test(code, cases, runner=run_python):
        if not cases:
            raise ValueError("Нет тестов")
        results = []
        for case in cases:
            output, error = runner(code, case.input_data)
            passed = error is None and output.rstrip() == case.expected_output.rstrip()
            results.append(
                TestResult(
                    test_case=case,
                    passed=passed,
                    actual_output=output,
                    error_message=error,
                )
            )
        return TesterResult(
            generated_tests=cases,
            test_results=results,
            overall_passed=all(r.passed for r in results),
        )
