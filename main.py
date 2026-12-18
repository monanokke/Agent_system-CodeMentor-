
import os

from dotenv import load_dotenv

from agents.reader import Reader
from agents.analyzer import Analyzer
from agents.fixer import Fixer
from agents.optimizer import Optimizer
from agents.tester import Tester
from agents.verifier import Verifier
from agents.teacher import Teacher
from agents.task_generator import TaskGenerator

load_dotenv()

api_key = os.getenv("GIGACHAT_CREDENTIALS")

if not api_key:
    raise ValueError("Не найден ключ GigaChat API")

reader = Reader(api_key)
analyzer = Analyzer(api_key)
fixer = Fixer(api_key)
optimizer = Optimizer(api_key)
tester = Tester(api_key)
verifier = Verifier(api_key)
teacher = Teacher(api_key)
task_generator = TaskGenerator(
    api_key,
    model="GigaChat-3-Ultra"
)


task = """
Напишите программу на Python, которая получает список целых чисел
и выводит самое большое число из этого списка.
"""

student_code = """
numbers = [3, 8, 2, 5]
print(min(numbers))
"""


# ЭТАП 1. READER
reader_result = reader.read_task(task)

print("\nРезультат Reader:")
print(reader_result.model_dump_json(indent=2))


# ЭТАП 2. ANALYZER
analysis_result = analyzer.analyze_code(
    task_text=reader_result.model_dump_json(indent=2),
    code_text=student_code
)

print("\nРезультат Analyzer:")
print(analysis_result.model_dump_json(indent=2))


# ЭТАП 3. FIXER
fixed_result = fixer.fix_code(
    task_text=reader_result.model_dump_json(indent=2),
    code_text=student_code,
    issues_json=analysis_result.model_dump_json(indent=2)
)

print("\nРезультат Fixer:")
print(fixed_result.model_dump_json(indent=2))


# ЭТАП 4. OPTIMIZER
optimizer_result = optimizer.optimize(
    code=fixed_result.fixed_code,
    requirements=reader_result,
    analysis_notes=analysis_result.model_dump_json(indent=2)
)

print("\nРезультат Optimizer:")
print(optimizer_result.model_dump_json(indent=2))


# ЭТАП 5. TESTER
tester_result = tester.test(
    code=optimizer_result.optimized_code,
    requirements=reader_result,
    additional_context=optimizer_result.model_dump_json(indent=2)
)

print("\nРезультат Tester:")
print(tester_result.model_dump_json(indent=2))

# ЭТАП 6. VERIFIER
verification_result = verifier.verify(
    requirements=reader_result,
    original_code=student_code,
    fixed_code=optimizer_result.optimized_code,
    tester_result=tester_result
)

print("\nРезультат Verifier:")
print(verification_result.model_dump_json(indent=2))

# ЭТАП 7. TEACHER
teacher_result = teacher.explain(
    requirements=reader_result,
    original_code=student_code,
    fixed_code=optimizer_result.optimized_code,
    verification=verification_result,
    tester_result=tester_result,
    optimizer_result=optimizer_result
)

print("\nРезультат Teacher:")
print(teacher_result.model_dump_json(indent=2))

# ЭТАП 8. TASK GENERATOR

if analysis_result.errors:
    lines = student_code.splitlines()

    for issue in analysis_result.errors:
        if 1 <= issue.line <= len(lines):
            error_code = lines[issue.line - 1]
        else:
            error_code = student_code

        generated_task = task_generator.generate_task(
            original_task=task,
            programming_language=reader_result.language or "Python",
            student_code=student_code,
            error_code=error_code,
            error_explanation=issue.description
        )

        print("\nСгенерированная учебная задача:")
        print(generated_task.model_dump_json(indent=2))

else:
    print("\nОшибок не найдено. Генерация дополнительной задачи пропущена.")