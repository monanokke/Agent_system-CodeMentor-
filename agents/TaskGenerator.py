import json

from gigachat import GigaChat
from gigachat.models import ChatCompletionRequest, ChatMessage

from models.schemas import TaskRequirements

SYSTEM_PROMT = """

Ты - TaskGenerator, агент образовательной состемы для изучения программирования.

Твоя задача - составить задание по программированию, учитывая результаты, полученные от других агентов.

Из полученный данныз извлекай:
1. Язык программирования;
2. 


"""