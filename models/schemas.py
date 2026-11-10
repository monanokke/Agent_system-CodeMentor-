from pydantic import BaseModel, Field
from typing import Literal, List


### Reader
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


### Task_Generator
class TaskExample(BaseModel):
    input: str
    output: str

class TaskDescription(BaseModel):
    title: str
    description: str
    input_data: str
    output_data: str
    constraints: list[str] = Field(default_factory=list)
    examples: list[TaskExample] = Field(default_factory=list)

class GeneratedTask(BaseModel):
    target_topic: str
    learning_objective: str
    difficulty: Literal["beginner", "intermediate", "advanced"]
    task: TaskDescription
    expected_concepts: list[str] = Field(default_factory=list)


### Analyzer
class CodeIssue(BaseModel):
    line: int = Field(description="Номер строки с ошибкой")
    description: str = Field(description="Описание ошибки")

class AnalysisResult(BaseModel):
    errors: List[CodeIssue] = Field(description="Список найденных ошибок")


### Fixer
class FixedResult(BaseModel):
    fixed_code: str = Field(description="Исправленный код")
    explanation: str = Field(description="Объяснение изменений")