from agents.llm_utils import Agent
from models.schemas import TesterResult, TestPlan, TestResult
from sandbox import run_python

SYSTEM_PROMPT = """
Ты Tester системы CodeMentor. По условию составь 3–5 разных независимых тестов.
Включи примеры пользователя, типичный и граничный случаи. Используй только допустимые
входы и однозначные ответы. input_data и expected_output — точные строки stdin и stdout
без пояснений. Рассчитай ответы по условию. Не предсказывай поведение программы.
"""


class Tester(Agent):
    def plan(self, task, requirements):
        return self.ask(
            TestPlan, SYSTEM_PROMPT, task=task, requirements=requirements
        ).generated_tests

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
