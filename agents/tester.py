import json
from typing import Optional, Any

from gigachat import GigaChat
from gigachat.models import ChatCompletionRequest, ChatMessage

from models.schemas import TaskRequirements, TesterResult
from agents.llm_utils import parse_json_answer


SYSTEM_PROMPT = """
Ты - Tester, агент образовательной мультиагентной системы CodeMentor AI.

Твоя задача — генерировать качественные тестовые сценарии для проверки кода
и оценивать, проходит ли код эти тесты (включая граничные и негативные случаи).

Что ты делаешь:
1. На основе требований задачи и кода генерируешь набор тестов:
   - позитивные (основной happy-path);
   - граничные (edge / boundary);
   - негативные (некорректный ввод, ошибки).
2. Для каждого теста указываешь: название, описание, входные данные, ожидаемый результат, тип теста.
3. Мысленно (или по логике) «прогоняешь» код по этим тестам и фиксируешь результат.
4. Делаешь вывод: overall_passed, что именно упало, какие риски остались.
5. Даёшь рекомендации, какие ещё тесты стоит добавить.

ВАЖНЫЕ ПРАВИЛА:
- Не исправляй код. Твоя роль — только тестирование и проверка.
- Генерируй тесты, которые реально помогают понять корректность решения.
- Обязательно покрывай edge-cases и негативные сценарии.
- Если информации недостаточно — укажи это в assumptions.
- Верни только корректный JSON без Markdown, пояснений и дополнительного текста.

Формат JSON:
{
    "generated_tests": [
        {
            "name": "строка",
            "description": "строка",
            "input_data": "любые данные (строка/число/список/объект)",
            "expected_output": "ожидаемый результат",
            "test_type": "positive | edge | negative | boundary",
            "is_critical": true/false
        }
    ],
    "test_results": [
        {
            "test_case": { ... тот же объект TestCase ... },
            "passed": true/false,
            "actual_output": "что получилось (или null)",
            "error_message": "текст ошибки или null",
            "execution_time_ms": null
        }
    ],
    "overall_passed": true/false,
    "coverage_notes": "краткий комментарий о покрытии",
    "summary": "итоговое резюме для пользователя",
    "recommendations": ["что ещё стоит проверить"],
    "assumptions": ["список сделанных предположений"]
}
"""


class Tester:

    def __init__(self, api_key: str):
        self.client = GigaChat(
            base_url="https://api.giga.chat/v1",
            credentials=api_key,
            scope="GIGACHAT_API_PERS",
            verify_ssl_certs=False
        )

    def test(
        self,
        code: str,
        requirements: Optional[TaskRequirements] = None,
        additional_context: Optional[str] = None
    ) -> TesterResult:
        """
        Генерирует тесты и оценивает, проходит ли код эти тесты.
        """
        if not code.strip():
            raise ValueError("Ошибка: Код для тестирования пустой")

        context_parts = [f"Код для тестирования:\n\n```\n{code}\n```"]

        if requirements:
            req_text = (
                f"\nТребования к задаче:\n"
                f"- Язык: {requirements.language}\n"
                f"- Цель: {requirements.task_goal}\n"
                f"- Входные данные: {requirements.input_data}\n"
                f"- Выходные данные: {requirements.output_data}\n"
                f"- Ограничения: {requirements.constraints}\n"
                f"- Edge-cases из условия: {requirements.edge_cases}\n"
                f"- Критерии приёмки: {requirements.acceptance_criteria}\n"
            )
            context_parts.append(req_text)

        if additional_context:
            context_parts.append(f"\nДополнительный контекст:\n{additional_context}")

        user_content = "\n".join(context_parts)

        request = ChatCompletionRequest(
            model="GigaChat-3-Ultra",
            messages=[
                ChatMessage(role="system", content=SYSTEM_PROMPT),
                ChatMessage(role="user", content=user_content)
            ]
        )

        response = self.client.chat.create(request)
        answer = response.messages[0].content[0].text

        data = parse_json_answer(answer)
        return TesterResult.model_validate(data)
