
import os

from dotenv import load_dotenv

from agents.reader import Reader
from agents.analyzer import Analyzer
from agents.fixer import Fixer

load_dotenv()

api_key = os.getenv("GIGACHAT_CREDENTIALS")

if not api_key:
    raise ValueError("Не найден ключ GigaChat API")

reader = Reader(api_key)
analyzer = Analyzer(api_key)
fixer = Fixer(api_key)

task = """
Напишите программу, которая получает список целых чисел
и выводит самое большое число из этого списка.
"""

student_code = """
numbers = [3, 8, 2, 5]
print(min(numbers))
"""


# ЭТАП 1. READER
reader_result = reader.read_task(task).model_dump_json(indent=2)

print("\nРезультат Reader:")
print(reader_result)


analysis_result = analyzer.analyze_code(
    task_text=reader_result,
    code_text=student_code
)

# ЭТАП 3. FIXER
print("\nРезультат Analyzer:")
issues_json = analysis_result.model_dump_json(indent=2)
print(issues_json)

fixed_result = fixer.fix_code(
    task_text=reader_result,
    code_text=student_code,
    issues_json=issues_json
)

print("\nРезультат Fixer:")
print(fixed_result.model_dump_json(indent=2))
