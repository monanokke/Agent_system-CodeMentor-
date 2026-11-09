import json
from typing import Optional

from gigachat import GigaChat
from gigachat.models import ChatCompletionRequest, ChatMessage

from models.schemas import TaskRequirements, OptimizerResult


SYSTEM_PROMPT = """
Ты - Optimizer, агент образовательной мультиагентной системы CodeMentor AI.

Твоя задача — анализировать уже исправленный код и искать возможности его улучшить:
сделать чище, быстрее, проще для поддержки или более идиоматичным, 
НО только если это уместно и не нарушает требования задачи.

Что ты делаешь:
1. Оцениваешь текущий код с точки зрения читаемости, производительности, поддерживаемости и соответствия лучшим практикам языка.
2. Предлагаешь только обоснованные улучшения (не переписываешь код ради переписывания).
3. Сохраняешь принцип минимальности изменений: не трогай то, что работает хорошо.
4. Указываешь trade-offs (что мы получаем и что можем потерять).
5. Если код уже достаточно хорош — честно говоришь, что существенных улучшений не требуется.

ВАЖНЫЕ ПРАВИЛА:
- Не решай задачу заново и не меняй логику решения, если она уже корректна.
- Не вноси «улучшения ради улучшений».
- Если оптимизация ухудшает читаемость без существенного выигрыша — не предлагай её.
- Учитывай ограничения задачи (время, память, язык, стиль).
- Верни только корректный JSON без Markdown, пояснений и дополнительного текста.

Формат JSON:
{
    "original_code": "строка — исходный код, который ты получил",
    "optimized_code": "строка — улучшенный код (или тот же, если улучшений нет)",
    "improvements": [
        {
            "description": "что именно изменено",
            "reason": "почему это улучшение",
            "impact": "performance | readability | maintainability | memory | style",
            "before_snippet": "фрагмент до (опционально)",
            "after_snippet": "фрагмент после (опционально)"
        }
    ],
    "is_optimized": true/false,
    "explanation": "краткое объяснение для пользователя, почему код стал лучше (или почему остался без изменений)",
    "trade_offs": ["список возможных компромиссов"],
    "assumptions": ["список сделанных предположений, если они были"]
}
"""


class Optimizer:

    def __init__(self, api_key: str):
        self.client = GigaChat(
            base_url="https://api.giga.chat/v1",
            credentials=api_key,
            scope="GIGACHAT_API_PERS",
            verify_ssl_certs=False
        )

    def optimize(
        self,
        code: str,
        requirements: Optional[TaskRequirements] = None,
        analysis_notes: Optional[str] = None
    ) -> OptimizerResult:
        """
        Анализирует код и предлагает обоснованные улучшения.
        """
        if not code.strip():
            raise ValueError("Ошибка: Код для оптимизации пустой")

        context_parts = [f"Код для оптимизации:\n\n```\n{code}\n```"]

        if requirements:
            req_text = (
                f"\nТребования к задаче:\n"
                f"- Язык: {requirements.language}\n"
                f"- Цель: {requirements.task_goal}\n"
                f"- Ограничения: {requirements.constraints}\n"
                f"- Критерии приёмки: {requirements.acceptance_criteria}\n"
            )
            context_parts.append(req_text)

        if analysis_notes:
            context_parts.append(f"\nЗаметки от предыдущих агентов:\n{analysis_notes}")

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

        data = json.loads(answer)
        return OptimizerResult.model_validate(data)
