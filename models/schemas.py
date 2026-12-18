from typing import Any, Literal, get_args

from pydantic import BaseModel, Field, model_validator


class TaskRequirements(BaseModel):
    language: str = Field(description="Какой язык программирования используется")
    task_goal: str = Field(description="Что требуется сделать")

    input_data: list[str] = Field(
        default_factory=list, description="Какие вводные данные получает программа"
    )
    output_data: list[str] = Field(
        default_factory=list,
        description="Какие данные выводит или возвращает программа",
    )
    constraints: list[str] = Field(default_factory=list, description="Ограничения")
    concepts: list[str] = Field(
        default_factory=list, description="Темы, которые затрагивает задача"
    )
    edge_cases: list[str] = Field(
        default_factory=list, description="Особые случаи вводных данных"
    )
    acceptance_criteria: list[str] = Field(
        default_factory=list, description="Критерии для проверки решения"
    )
    ambiguities: list[str] = Field(
        default_factory=list, description="Возможные непонятные моменты"
    )
    assumptions: list[str] = Field(
        default_factory=list, description="Предположения, сделанные при разборе задачи"
    )


### Task_Generator
class TaskExample(BaseModel):
    input: str
    output: str


class TaskDescription(BaseModel):
    title: str = Field(min_length=1)
    description: str = Field(min_length=1)
    input_data: str = Field(min_length=1)
    output_data: str = Field(min_length=1)
    constraints: list[str] = Field(default_factory=list)
    examples: list[TaskExample] = Field(min_length=1, max_length=3)


class GeneratedTask(BaseModel):
    target_topic: str = Field(min_length=1)
    learning_objective: str = Field(min_length=1)
    difficulty: Literal["beginner", "intermediate", "advanced"]
    task: TaskDescription
    expected_concepts: list[str] = Field(default_factory=list)


### Analyzer
class CodeIssue(BaseModel):
    line: int = Field(ge=1, description="Номер строки с ошибкой")
    description: str = Field(description="Описание ошибки")


class AnalysisResult(BaseModel):
    errors: list[CodeIssue] = Field(description="Список найденных ошибок")


### Fixer
class FixedResult(BaseModel):
    fixed_code: str = Field(description="Исправленный код")
    explanation: str = Field(description="Объяснение изменений")


# Verifier
class RequirementCheck(BaseModel):
    requirement: str
    satisfied: bool
    comment: str = ""


class VerificationResult(BaseModel):
    verdict: Literal["approved", "rejected", "needs_review"]
    requirements_check: list[RequirementCheck] = Field(default_factory=list)
    new_issues: list[str] = Field(default_factory=list)
    unresolved_issues: list[str] = Field(default_factory=list)
    unnecessary_changes: list[str] = Field(default_factory=list)
    summary: str = ""


class ChangeExplanation(BaseModel):
    change: str
    why: str


class AlternativeApproach(BaseModel):
    approach: str
    pros: str = ""
    cons: str = ""


Topic = Literal[
    "min_max",
    "loop_boundaries",
    "indexing",
    "initialization",
    "conditions",
    "syntax",
    "strings",
    "edge_cases",
    "arithmetic",
    "input_output",
    "algorithms",
    "other",
]


class LearningGoal(BaseModel):
    topic_id: Topic

    @model_validator(mode="before")
    @classmethod
    def normalize_topic(cls, data):
        if not isinstance(data, dict):
            return data
        aliases = {
            "синтаксис": "syntax",
            "условия": "conditions",
            "индексация": "indexing",
            "границы цикла": "loop_boundaries",
            "минимум и максимум": "min_max",
            "нахождение минимума и максимума": "min_max",
            "арифметика": "arithmetic",
            "граничные случаи": "edge_cases",
            "строки": "strings",
            "инициализация переменных": "initialization",
        }
        for field in ("topic_id", "topic"):
            raw = str(data.get(field, "")).lower().strip()
            key = aliases.get(raw, raw.replace(" ", "_").replace("-", "_"))
            if key in get_args(Topic) and key != "other":
                return {**data, "topic_id": key}
        return data

    topic: str = Field(min_length=1)
    skill: str = Field(min_length=1)
    mode: Literal["practice", "challenge"]
    difficulty: Literal["beginner", "intermediate", "advanced"]
    evidence: list[str] = Field(min_length=1)
    probable_cause: str = ""


class TeacherExplanation(BaseModel):
    priorities: list[LearningGoal] = Field(min_length=1, max_length=3)
    summary: str = ""
    what_was_wrong: list[str] = Field(default_factory=list)
    changes: list[ChangeExplanation] = Field(default_factory=list)
    why_it_works: str = ""
    how_to_avoid: list[str] = Field(default_factory=list)
    edge_cases: list[str] = Field(default_factory=list)
    alternatives: list[AlternativeApproach] = Field(default_factory=list)
    check_questions: list[str] = Field(default_factory=list)
    analogy: str = ""
    optimizations: list[ChangeExplanation] = Field(default_factory=list)


# Optimizer
class OptimizationSuggestion(BaseModel):
    description: str = Field(min_length=1)
    reason: str
    impact: Literal["performance", "readability", "maintainability", "memory", "style"]
    before_snippet: str | None = None
    after_snippet: str | None = None


class OptimizerResult(BaseModel):
    original_code: str
    optimized_code: str = Field(min_length=1)
    improvements: list[OptimizationSuggestion] = Field(default_factory=list)
    is_optimized: bool = False
    explanation: str = ""
    trade_offs: list[str] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)


class TestCase(BaseModel):
    name: str
    description: str = Field(min_length=1)
    input_data: str = Field(min_length=1)
    expected_output: str
    test_type: Literal["positive", "edge", "negative", "boundary"]
    is_critical: bool = False


class TestResult(BaseModel):
    test_case: TestCase
    passed: bool
    actual_output: Any | None = None
    error_message: str | None = None
    execution_time_ms: float | None = None


class TesterResult(BaseModel):
    generated_tests: list[TestCase] = Field(default_factory=list)
    test_results: list[TestResult] = Field(default_factory=list)
    overall_passed: bool = False
    coverage_notes: str = ""
    summary: str = ""
    recommendations: list[str] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)


class TestPlan(BaseModel):
    reference_code: str = Field(min_length=1)
    generated_tests: list[TestCase] = Field(min_length=1, max_length=5)


class ExerciseReview(BaseModel):
    approved: bool
    feedback: str
    reference_code: str = Field(min_length=1)


class DisputedOutput(BaseModel):
    valid_input: bool
    output: str


class ExerciseCheck(BaseModel):
    student_reuse: bool
    solution_reuse: bool
    duplicate: bool
