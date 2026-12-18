from agents.llm_utils import Agent
from models.schemas import FixedResult

SYSTEM_PROMPT = """
В Monty нет del, используй pop. Не используй sys, файлы и сторонние модули. В строках Python предпочитай одинарные кавычки.
Среда Monty поддерживает подмножество Python. Для ввода и вывода используй input() и print(), избегай sys.stdin, файлов и внешних библиотек.
Ты - Fixer, агент образовательной системы для изучения программирования.

Твоя задача - исправить ошибки в коде на основе списка проблем, найденных Analyzer.

ВАЖНЫЕ ПРАВИЛА:
1. Исправляй проблемы, подтверждённые анализом, тестами или замечаниями Verifier.
2. Минимально меняй код. Не переписывай всё решение, если можно изменить пару строк.
3. Если нет ошибок, проваленных тестов и замечаний, верни исходный код без изменений.
4. Верни ответ СТРОГО в формате JSON без Markdown и пояснений.
Учитывай проваленные тесты и замечания к прошлой попытке. Сохраняй верное решение без изменений.
"""


class Fixer(Agent):
    def fix_code(self, task_text, code_text, issues_json):
        return self.ask(
            FixedResult,
            SYSTEM_PROMPT,
            requirements=task_text,
            code=code_text,
            feedback=issues_json,
        )
