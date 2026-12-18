import os

from dotenv import load_dotenv

from agents.llm_utils import connect

if __name__ == "__main__":
    load_dotenv()
    with connect(os.environ["GIGACHAT_CREDENTIALS"]) as client:
        for model in client.get_models().data:
            print(model.id_)
