from pydantic import BaseModel, Field

class TaskRequirements(BaseModel):
    language: str = Field(description="Какой язык программирования используется")

    task_goal: str = Field(description="Что требуется сделать")

    input_data: list[str] = Field(description="Какие вводные данные получает программа")

    output_data: list[str] = Field(description="Какие данные выводит или возвращает программа")

    constraints: list[str] = Field(description="Ограничения")

    concepts: list[str] = Field(description="Темы, которые затрагивает задача")

    edge_cases: list[str] = Field(description="Особые случаи вводных данных")

    acceptance_criteria: list[str] = Field(description="Критерии для проверки решения")

    ambiguities: list[str] = Field(description="Возможные непонятные моменты")
