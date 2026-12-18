from gigachat import GigaChat
from gigachat.models import ChatCompletionRequest, ChatMessage

from typing import Optional

from models.schemas import TaskRequirements, TesterResult, VerificationResult
from agents.llm_utils import parse_json_answer

SYSTEM_PROMPT = """
Ты - Verifier, агент образовательной системы для изучения программирования.

Твоя задача - независимо проверить исправленный код: соответствует ли он требованиям к задаче
и не внёс ли исправленный вариант новых ошибок. Ты не доверяешь предыдущим агентам и проверяешь всё сам.

Тебе передают:
1. Требования к решению (результат работы Reader);
2. Исходный код пользователя;
3. Исправленный код;
4. Результаты тестирования от агента Tester (если есть).

Что нужно сделать:
1. Пройти по каждому требованию (входные и выходные данные, ограничения, критерии правильного ответа)
   и отметить, выполняется ли оно в исправленном коде;
2. Проверить особые случаи (edge_cases) из требований;
3. Найти новые ошибки (регрессии), которых не было в исходном коде;
4. Найти исходные ошибки, которые остались неисправленными;
5. Найти лишние изменения, не связанные с исправлением ошибки (код должен меняться минимально);
6. Учесть результаты тестов: если есть упавшие тесты или overall_passed = false, вердикт не может быть "approved".
   Учти, что Tester оценивает тесты по логике, а не реальным запуском, поэтому его выводы нужно перепроверять по коду.

Вердикт (verdict):
- "approved" - код соответствует всем требованиям, новых ошибок нет;
- "rejected" - код нарушает требования или внесены новые ошибки;
- "needs_review" - данных недостаточно для уверенного вывода.

ВАЖНЫЕ ПРАВИЛА:

- Не переписывай и не исправляй код.
- Не пиши программный код.
- Не придумывай требования, которых нет в списке требований.
- Не утверждай, что код работает, если это нельзя обосновать по коду или результатам тестов.
- Если информации недостаточно, выбирай "needs_review" и объясни почему в summary.
- Если нечего указать, оставляй соответствующий список пустым.
- Верни только корректный JSON без Markdown и пояснений.

Формат JSON:
{
    "verdict": "approved | rejected | needs_review",
    "requirements_check": [
        {"requirement": "строка", "satisfied": true, "comment": "строка"}
    ],
    "new_issues": [],
    "unresolved_issues": [],
    "unnecessary_changes": [],
    "summary": "строка"
}
"""


class Verifier:

    def __init__(self, api_key: str):
        self.client = GigaChat(
            base_url="https://api.giga.chat/v1",
            credentials=api_key,
            scope="GIGACHAT_API_PERS",
            verify_ssl_certs=False
        )

    def verify(
        self,
        requirements: TaskRequirements,
        original_code: str,
        fixed_code: str,
        tester_result: Optional[TesterResult] = None,
    ) -> VerificationResult:

        if not original_code.strip():
            raise ValueError("Ошибка: Исходный код пустой")
        if not fixed_code.strip():
            raise ValueError("Ошибка: Исправленный код пустой")

        if tester_result is not None:
            tests_text = tester_result.model_dump_json(indent=2, exclude={"generated_tests"})
        else:
            tests_text = "Тесты не запускались"

        user_message = (
            "Проверь исправленный код.\n\n"
            f"ТРЕБОВАНИЯ К РЕШЕНИЮ:\n{requirements.model_dump_json(indent=2)}\n\n"
            f"ИСХОДНЫЙ КОД:\n{original_code}\n\n"
            f"ИСПРАВЛЕННЫЙ КОД:\n{fixed_code}\n\n"
            f"РЕЗУЛЬТАТЫ ТЕСТИРОВАНИЯ:\n{tests_text}"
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

        return VerificationResult.model_validate(data)
