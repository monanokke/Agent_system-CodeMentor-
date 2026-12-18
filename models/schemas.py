from pydantic import BaseModel, Field
from typing import Literal, List, Optional, Any


class TaskRequirements(BaseModel):
    language: str = Field(description="Какой язык программирования используется")
    task_goal: str = Field(description="Что требуется сделать")

    input_data: list[str] = Field(default_factory=list, description="Какие вводные данные получает программа")
    output_data: list[str] = Field(default_factory=list, description="Какие данные выводит или возвращает программа")
    constraints: list[str] = Field(default_factory=list, description="Ограничения")
    concepts: list[str] = Field(default_factory=list, description="Темы, которые затрагивает задача")
    edge_cases: list[str] = Field(default_factory=list, description="Особые случаи вводных данных")
    acceptance_criteria: list[str] = Field(default_factory=list, description="Критерии для проверки решения")
    ambiguities: list[str] = Field(default_factory=list, description="Возможные непонятные моменты")
    assumptions: list[str] = Field(default_factory=list, description="Предположения, сделанные при разборе задачи")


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



### анелены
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

class TeacherExplanation(BaseModel):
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

### влада
class OptimizationSuggestion(BaseModel):
    description: str
    reason: str
    impact: Literal[
        "performance",
        "readability",
        "maintainability",
        "memory",
        "style"
    ]
    before_snippet: Optional[str] = None
    after_snippet: Optional[str] = None


class OptimizerResult(BaseModel):
    original_code: str
    optimized_code: str
    improvements: List[OptimizationSuggestion] = Field(default_factory=list)
    is_optimized: bool = False
    explanation: str = ""
    trade_offs: List[str] = Field(default_factory=list)
    assumptions: List[str] = Field(default_factory=list)


class TestCase(BaseModel):
    name: str
    description: str
    input_data: Any
    expected_output: Any
    test_type: Literal["positive", "edge", "negative", "boundary"]
    is_critical: bool = False


class TestResult(BaseModel):
    test_case: TestCase
    passed: bool
    actual_output: Optional[Any] = None
    error_message: Optional[str] = None
    execution_time_ms: Optional[float] = None


class TesterResult(BaseModel):
    generated_tests: List[TestCase] = Field(default_factory=list)
    test_results: List[TestResult] = Field(default_factory=list)
    overall_passed: bool = False
    coverage_notes: str = ""
    summary: str = ""
    recommendations: List[str] = Field(default_factory=list)
    assumptions: List[str] = Field(default_factory=list)
