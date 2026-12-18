from agents.llm_utils import Agent, record
from models.schemas import TesterResult, TestPlan, TestResult
from sandbox import run_python

SYSTEM_PROMPT = """
Ты Tester системы CodeMentor. По условию составь три независимых теста.
Добавь типичный и граничный случаи. Не повторяй открытые примеры. Напиши независимое короткое решение в reference_code на Python с input() и print(). Используй только допустимые
входы и однозначные ответы. input_data и expected_output — точные строки stdin и stdout
без пояснений. Верни один объект с reference_code и generated_tests.
Внутри JSON экранируй переносы как \\n, в Python используй одинарные кавычки.
Каждый тест содержит name, description, input_data, expected_output, test_type (positive или edge). Рассчитай ответы по условию. Не предсказывай поведение программы.
"""


class Tester(Agent):
    def checked_cases(self, task, public, verifier, runner):
        cases = list(public)
        plan = self.ask(TestPlan, SYSTEM_PROMPT, task=task)
        generated = []
        for case in plan.generated_tests:
            if all(
                c.input_data.rstrip() != case.input_data.rstrip()
                for c in cases + generated
            ):
                generated.append(case)
        if not generated:
            return cases
        if public and not self.test(plan.reference_code, public, runner).overall_passed:
            raise RuntimeError(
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
                raise RuntimeError("Не удалось согласовать ожидаемый ответ теста")
        if not cases:
            raise RuntimeError("Нет подтверждённых тестов")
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
