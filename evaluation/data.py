import json
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field, TypeAdapter, model_validator

from models.schemas import TaskExample, TestCase, Topic

ROOT = Path(__file__).parent
Level = Literal["beginner", "intermediate", "advanced"]


class Expected(BaseModel):
    has_error: bool
    error_type: str | None
    error_line: int | None
    error_description: str | None
    target_topic: Topic | None
    expected_mode: Literal["practice", "challenge"]
    difficulty: Level


class Sample(BaseModel):
    test_id: int = Field(gt=0)
    task_id: int
    title: str
    difficulty: Level
    task: str
    constraints: list[str] = Field(default_factory=list)
    input_description: str
    output_description: str
    student_code: str = Field(min_length=1)
    examples: list[TaskExample] = Field(min_length=1)
    hidden_tests: list[TaskExample] = Field(min_length=1)
    expected: Expected

    @model_validator(mode="after")
    def check(self):
        inputs = [e.input.rstrip() for e in self.examples + self.hidden_tests]
        if len(inputs) != len(set(inputs)):
            raise ValueError("Повтор входа в одном тесте")
        line = self.expected.error_line
        if line is not None and not 1 <= line <= len(self.student_code.splitlines()):
            raise ValueError("Строка вне решения")
        return self

    def public(self):
        limits = " ".join(self.constraints)
        return (
            f"Python 3, stdin/stdout. {self.title}. {self.task} {limits}\nВвод: {self.input_description}\nВывод: {self.output_description}",
            cases(self.examples),
        )


def cases(examples):
    return [
        TestCase(
            name=str(i),
            description="Пример",
            test_type="positive",
            input_data=e.input,
            expected_output=e.output,
        )
        for i, e in enumerate(examples, 1)
    ]


def load(path):
    rows = TypeAdapter(list[Sample]).validate_json(path.read_bytes(), strict=True)
    if not rows or len({r.test_id for r in rows}) != len(rows):
        raise ValueError("Нужны уникальные test_id и непустой набор")
    return rows


def save(path, data):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(
        json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf8"
    )
    tmp.replace(path)
