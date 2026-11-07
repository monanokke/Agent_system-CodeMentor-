import os

from dotenv import load_dotenv

from agents.reader import Reader

load_dotenv()

api_key = os.getenv("GIGACHAT_CREDENTIALS")

if not api_key:
    raise ValueError("Не найден ключ GagaChat API")

reader = Reader(api_key)

task = """
Напишите программу, которая получает список целых чисел
и выводит самое большое число из этого списка. Решала задачу на плюсах
"""

result = reader.read_task(task)

print("\nРезультат работы Reader:\n")

print(result.model_dump_json(indent=2))