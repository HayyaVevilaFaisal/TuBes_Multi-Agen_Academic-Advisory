import os
from strands.models.ollama import OllamaModel

MODEL_ID = os.getenv("OLLAMA_MODEL", "qwen2.5:3b")

OLLAMA_HOST = os.getenv(
    "OLLAMA_HOST",
    "http://localhost:11434"
)


def get_model():
    return OllamaModel(
        host=OLLAMA_HOST,
        model_id=MODEL_ID,
        temperature=0.1,
        max_tokens=2048
    )
