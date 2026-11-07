import os
from dotenv import load_dotenv
from gigachat import GigaChat

from main import api_key

load_dotenv()

api_key = os.getenv("GIGACHAT_CREDENTIALS")

with GigaChat(
    credentials=api_key,
    ca_bundle_file="certs/russian_trusted_root_ca.crt",
    timeout=60
) as client:

    models = client.get_models()

    print("Доступные модели: ")

    for model in models.data:
        print(model.id_)