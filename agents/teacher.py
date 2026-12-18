from gigachat import GigaChat
from gigachat.models import ChatCompletionRequest, ChatMessage

from typing import Optional

from models.schemas import TaskRequirements, TesterResult, VerificationResult, TeacherExplanation, OptimizerResult
from agents.llm_utils import parse_json_answer

SYSTEM_PROMPT = """
Ты - Teacher, агент образовательной системы для изучения программирования.

Твоя задача - объяснить студенту результат работы системы простым и понятным языком:
что было не так в его коде, что и почему изменили, почему исправленный код работает.
Твоя цель - не просто показать ответ, а помочь студенту понять ошибку и не повторять её.

Тебе передают:
1. Требования к задаче (результат работы Reader);
2. Исходный код студента;
3. Исправленный код;
4. Результат независимой проверки (результат работы Verifier);
5. Результат тестирования (результат работы Tester, если есть).

Что нужно сделать:
1. Кратко описать итог (summary);
2. Объяснить, какие ошибки были в исходном коде и где именно (what_was_wrong);
3. Для каждого изменения объяснить, что изменили и почему (changes);
4. Объяснить, почему исправленный код работает (why_it_works);
5. Дать советы, как не допустить такие ошибки в будущем (how_to_avoid);
6. Указать граничные случаи, на которые стоит обращать внимание (edge_cases);
7. Если уместно, предложить альтернативные подходы с плюсами и минусами (alternatives);
8. Задать 2-4 вопроса для проверки понимания (check_questions);
9. Если уместно, привести простую аналогию для запоминания (analogy).

ВАЖНЫЕ ПРАВИЛА:

- Пиши для начинающего: без лишнего жаргона, а если термин нужен - поясни его.
- Не пиши программный код и не переписывай решение целиком. Объясняй словами, ссылаясь на строки или конструкции.
- Объясняй только изменения, которые реально есть в исправленном коде. Не выдумывай ошибки.
- Если Verifier вынес вердикт "rejected" или "needs_review", честно скажи об этом в summary
  и объясни, какие проблемы остались. Не представляй код как полностью верный.
- Вопросы для проверки не должны содержать ответов.
- Если информации нет, оставляй соответствующий список пустым, а строки - пустыми.
- Верни только корректный JSON без Markdown и пояснений.

Формат JSON:
{
    "summary": "строка",
    "what_was_wrong": [],
    "changes": [
        {"change": "строка", "why": "строка"}
    ],
    "why_it_works": "строка",
    "how_to_avoid": [],
    "edge_cases": [],
    "alternatives": [],
    "check_questions": [],
    "analogy": "строка"
}
"""


class Teacher:

    def __init__(self, api_key: str):
        self.client = GigaChat(
            base_url="https://api.giga.chat/v1",
            credentials=api_key,
            scope="GIGACHAT_API_PERS",
            verify_ssl_certs=False
        )

    def explain(
        self,
        requirements: TaskRequirements,
        original_code: str,
        fixed_code: str,
        verification: VerificationResult,
        tester_result: Optional[TesterResult] = None,
        optimizer_result: Optional[OptimizerResult] = None
    ) -> TeacherExplanation:

        if not original_code.strip():
            raise ValueError("Ошибка: Исходный код пустой")
        if not fixed_code.strip():
            raise ValueError("Ошибка: Исправленный код пустой")

        tests_text = ""
        if tester_result is not None:
            failed = [r for r in tester_result.test_results if not r.passed]
            tests_text = (
                f"\n\nРЕЗУЛЬТАТ ТЕСТИРОВАНИЯ:\nвсе тесты пройдены: {tester_result.overall_passed}\n"
                f"упавшие тесты: {[r.model_dump() for r in failed]}\n"
                f"итог Tester: {tester_result.summary}"
            )

        optimization_text = (
            optimizer_result.model_dump_json(indent=2)
            if optimizer_result is not None
            else "Оптимизация не проводилась."
        )

        user_message = (
            "Объясни студенту результат.\n\n"
            f"ТРЕБОВАНИЯ К ЗАДАЧЕ:\n{requirements.model_dump_json(indent=2)}\n\n"
            f"ИСХОДНЫЙ КОД:\n{original_code}\n\n"
            f"ИСПРАВЛЕННЫЙ КОД:\n{fixed_code}\n\n"
            f"РЕЗУЛЬТАТ ПРОВЕРКИ:\n{verification.model_dump_json(indent=2)}"
            f"{tests_text}"
            f"""
            РЕЗУЛЬТАТ ОПТИМИЗАЦИИ:
            {optimization_text}
            """
        )

        request = ChatCompletionRequest(
            model="GigaChat-3-Ultra",
            messages=[
                ChatMessage(role="system", content=SYSTEM_PROMPT),
                ChatMessage(role="user", content=user_message)
            ]
        )

        response = self.client.chat.create(request)

        answer = response.messages[0].content[0].text

        data = parse_json_answer(answer)

        return TeacherExplanation.model_validate(data)
