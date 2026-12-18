from pydantic import BaseModel, Field

from agents.llm_utils import Agent, InvalidResponse, record
from models.schemas import DisputedOutput, ExerciseReview, VerificationResult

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
Для каждого пункта requirements_check обязательны requirement (строка) и satisfied (true либо false). Проверь все требования. Тесты выполнены в Monty (используй input и print без системных модулей).
"""


class Check(BaseModel):
    text: str
    ok: bool
    note: str


class CompactReview(VerificationResult):
    requirements_check: list[Check] = Field(min_length=1)


class Verifier(Agent):
    def resolve(self, task, stdin):
        return self.ask(
            DisputedOutput,
            "Перепроверь допустимость ввода по условию и вычисли точный stdout самостоятельно. Для недопустимого ввода верни valid_input=false и пустой output.",
            task=task,
            stdin=stdin,
        )

    def verify(self, requirements, original_code, fixed_code, tester_result):
        data = dict(
            requirements=requirements,
            original_code=original_code,
            fixed_code=fixed_code,
            tests=tester_result,
        )
        try:
            return self.ask(VerificationResult, SYSTEM_PROMPT, **data)
        except InvalidResponse:
            # Preserve the verdict and every check. Never infer a missing boolean.
            prompt = SYSTEM_PROMPT.split("Для каждого пункта")[0] + (
                "Проверь все требования. Каждый элемент requirements_check — объект "
                "с полями text (требование), ok (true либо false), note (комментарий)."
            )
            review = self.ask(CompactReview, prompt, **data)
            result = VerificationResult(
                **review.model_dump(exclude={"requirements_check"}),
                requirements_check=[
                    dict(requirement=c.text, satisfied=c.ok, comment=c.note)
                    for c in review.requirements_check
                ],
            )
            record("VerificationResult", result)
            return result

    def review_task(self, original, goal, exercise):
        return self.ask(
            ExerciseReview,
            """Проверь, что новая задача самостоятельна, отличается от исходной, тренирует выбранный навык,
            соответствует сложности, имеет однозначные условия и верные примеры. При проблемах отклони и дай feedback.
            Отклони пересказ той же вычислительной задачи и простую замену min на max или обратно.
            Проверь каждый пример и ограничения на совместимость с текстом, включая границы и неполные группы.
            Если неполные группы запрещены, округление вверх не решает задачу для остатка.
            Оцени минимальный алгоритм решения. Отклони beginner, требующий бинарного поиска или сложной математики.
            В practice проверь, что навык реально нужен, в challenge требуется новый шаг.
            При отказе укажи конкретное противоречие или причину и способ исправления.
            Дай в reference_code короткое решение Monty Python 3 только с input() и print(), без del (для словарей используй pop), sys, файлов и внешних библиотек.
            При отклонении можно вернуть # вместо решения.""",
            original=original,
            goal=goal,
            exercise=exercise,
        )
