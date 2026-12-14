import json
import httpx
from app.core.config import get_settings
from app.core.errors import AppError

class LLMUnavailableError(AppError):
    code = "llm_unavailable"
    status_code = 503
    default_message = "The language model is not reachable"

class LLMResponseError(AppError):
    code = "llm_bad_response"
    status_code = 502
    default_message = "The language model returned an unusable answer"

def chat_json(system: str, user: str, schema: dict, *, timeout: float = 120.0) -> dict:
    """Send one chat request and return the model's answer as a dict.

    `schema` is a JSON schema; Ollama forces the answer to match it.
    """
    settings = get_settings()
    payload = {
        "model": settings.LLM_MODEL,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        "format": schema,
        "stream": False,
        "options": {"temperature": 0, "num_ctx": 8192},
        "keep_alive": "30m",
    }

    try:
        response = httpx.post(
            f"{settings.OLLAMA_BASE_URL.rstrip('/')}/api/chat",
            json=payload,
            timeout=timeout,
        )
        response.raise_for_status()
    except httpx.HTTPStatusError as exc:
        if exc.response.status_code == 404:
            raise LLMUnavailableError(
                f"Model '{settings.LLM_MODEL}' is not installed. Run: ollama pull {settings.LLM_MODEL}"
            ) from exc
        raise LLMUnavailableError() from exc
    except httpx.HTTPError as exc:
        raise LLMUnavailableError() from exc

    try:
        data = json.loads(response.json()["message"]["content"])
    except (KeyError, TypeError, ValueError) as exc:
        raise LLMResponseError() from exc

    if not isinstance(data, dict):
        raise LLMResponseError()
    return data