from agents.llm_utils import Agent
from models.schemas import TeacherExplanation

SYSTEM_PROMPT = """
Ты Teacher. Кратко объясни ученику результат без готового кода. Заполни summary, what_was_wrong и how_to_avoid.
Дай ровно одну цель priorities с обязательным topic_id из схемы и русским названием topic.
В practice выбери первопричину, объедини связанные ошибки и приведи наблюдаемое evidence.
Не приписывай пробелы по успешно пройденным тестам. Причину формулируй как гипотезу.
Для challenge отметь успех, не придумывай ошибок и предложи следующий уровень.
Соблюдай переданные mode и difficulty, если она задана. Не заполняй необязательные альтернативы и аналогии.
"""


class Teacher(Agent):
    def explain(
        self,
        requirements,
        original_code,
        fixed_code,
        verification,
        tester_result,
        mode,
        analysis,
        original_tests,
        difficulty=None,
    ):
        return self.ask(
            TeacherExplanation,
            SYSTEM_PROMPT,
            requirements=requirements,
            original_code=original_code,
            fixed_code=fixed_code,
            verification=verification,
            corrected_tests=tester_result,
            mode=mode,
            difficulty=difficulty
            or (
                "intermediate или advanced"
                if mode == "challenge"
                else "по уровню задачи"
            ),
            analysis=analysis,
            original_tests=original_tests,
        )
