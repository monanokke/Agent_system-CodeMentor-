
import os
from dotenv import load_dotenv
from gigachat import GigaChat


# Загружаем переменные из файла .env
load_dotenv()

# Получаем API-ключ
api_key = os.getenv("GIGACHAT_CREDENTIALS")

if not api_key:
    raise ValueError(
        "Не найден ключ GIGACHAT_CREDENTIALS. Проверь файл .env"
    )


# Подключаемся к GigaChat
try:
    with GigaChat(
        credentials=api_key,
        ca_bundle_file=os.path.expanduser("~/Downloads/russian_trusted_root_ca_pem.crt"),
        timeout=60
    ) as client:

        # Получаем список доступных моделей
        models = client.get_models()

        print("\nПодключение к GigaChat успешно!")
        print("\nДоступные модели:\n")

        model_ids = []

        for model in models.data:
            model_ids.append(model.id_)
            print(model.id_)

        # Проверяем наличие нужной модели
        target_model = "GigaChat-3-Ultra"

        print("\nПроверка нужной модели:")

        if target_model in model_ids:
            print(f"{target_model} найдена в списке доступных моделей.")
        else:
            print(f"{target_model} не найдена в списке доступных моделей.")

except Exception as error:
    print("\nНе удалось подключиться к GigaChat.")
    print(f"Тип ошибки: {type(error).__name__}")
    print(f"Описание: {error}")
