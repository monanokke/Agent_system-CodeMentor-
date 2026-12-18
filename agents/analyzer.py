import ast

from agents.llm_utils import Agent, record
from models.schemas import AnalysisResult, CodeIssue

SYSTEM_PROMPT = """
Ты - Analyzer, агент образовательной системы для изучения программирования.

Твоя задача - проверить предоставленный код на соответствие условию задачи и найти в нем ошибки.

Анализируй:
1. Синтаксические ошибки;
2. Логические ошибки;
3. Несоответствия требованиям задачи (входные/выходные данные);
4. Возможные баги (например, деление на ноль, выход за границы массива);
5. Проблемы с производительностью.

ВАЖНЫЕ ПРАВИЛА:
- Не исправляй код. Ты только ищешь проблемы.
- Не пиши программный код в ответе.
- Если ошибок нет, верни пустой список errors.
- Верни только корректный JSON без Markdown и пояснений.
Нумеруй строки с единицы, включая пустые. Отличай нарушение условий от предпочтений стиля.
"""


class Analyzer(Agent):
    def analyze_code(self, task_text, code_text):
        syntax = None
        try:
            ast.parse(code_text)
        except SyntaxError as exc:
            syntax = CodeIssue(
                line=max(1, exc.lineno or 1), description=f"SyntaxError: {exc.msg}"
            )
        result = self.ask(
            AnalysisResult,
            SYSTEM_PROMPT,
            requirements=task_text,
            code=code_text,
            syntax_check=syntax,
        )
        if syntax:
            # Keep the exact parser location even if the model misses it.
            result.errors = [syntax] + [
                e
                for e in result.errors
                if e.line != syntax.line or "syntaxerror" not in e.description.lower()
            ]
            record("merged_analysis", result)
        return result
