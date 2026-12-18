import json
import re


def parse_json_answer(answer: str) -> dict:
    """
    Достаёт JSON из ответа модели.

    Справляется с тремя случаями:
    1. чистый JSON;
    2. JSON в обёртке ```json ... ```;
    3. JSON с лишним текстом до или после (берём от первой { до последней }).
    """
    text = answer.strip()

    match = re.search(r"```(?:json)?\s*(.*?)```", text, re.DOTALL)
    if match:
        text = match.group(1).strip()

    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass

    start, end = text.find("{"), text.rfind("}")
    if start != -1 and end > start:
        try:
            return json.loads(text[start:end + 1])
        except json.JSONDecodeError as e:
            raise ValueError(f"Модель вернула некорректный JSON: {e}\n\nОтвет:\n{answer}") from e

    raise ValueError(f"В ответе модели нет JSON.\n\nОтвет:\n{answer}")