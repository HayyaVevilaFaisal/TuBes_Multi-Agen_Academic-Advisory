from typing import Any


def result_text(result: Any) -> str:
    if isinstance(result, str):
        return result

    message = getattr(result, "message", None)
    if isinstance(message, dict):
        content = message.get("content", [])
        if isinstance(content, list):
            texts = [
                item["text"]
                for item in content
                if isinstance(item, dict) and isinstance(item.get("text"), str)
            ]
            if texts:
                return "\n".join(texts)

    return str(result)
