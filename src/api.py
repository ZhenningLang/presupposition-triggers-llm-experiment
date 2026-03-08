import time
from openai import OpenAI
from src.config import (
    OPENROUTER_API_KEY, OPENROUTER_BASE_URL,
    COPILOT_BASE_URL, COPILOT_API_KEY, COPILOT_MODELS,
)

_clients: dict[str, OpenAI] = {}


def _get_client(backend: str) -> OpenAI:
    if backend not in _clients:
        if backend == "copilot":
            _clients[backend] = OpenAI(base_url=COPILOT_BASE_URL, api_key=COPILOT_API_KEY)
        else:
            if not OPENROUTER_API_KEY:
                raise RuntimeError("OPENROUTER_API_KEY not set. Copy .env.example to .env and fill it in.")
            _clients[backend] = OpenAI(base_url=OPENROUTER_BASE_URL, api_key=OPENROUTER_API_KEY)
    return _clients[backend]


def _resolve_model(model: str) -> tuple[str, str]:
    """Returns (backend, actual_model_name)."""
    if model in COPILOT_MODELS:
        return "copilot", COPILOT_MODELS[model]
    return "openrouter", model


def chat(model: str, messages: list[dict], temperature: float = 0, max_retries: int = 3, **kwargs) -> dict:
    """Call chat API. Routes to Copilot or OpenRouter based on model config."""
    backend, actual_model = _resolve_model(model)
    client = _get_client(backend)
    last_err = None

    for attempt in range(max_retries):
        try:
            resp = client.chat.completions.create(
                model=actual_model,
                messages=messages,
                temperature=temperature,
                **kwargs,
            )
            choice = resp.choices[0]
            usage = resp.usage
            cost = getattr(usage, "cost", None) if usage else None

            return {
                "content": choice.message.content or "",
                "prompt_tokens": usage.prompt_tokens if usage else 0,
                "completion_tokens": usage.completion_tokens if usage else 0,
                "cost": cost if cost else 0.0,
                "generation_id": resp.id,
                "model": resp.model,
                "backend": backend,
            }
        except Exception as e:
            last_err = e
            if attempt < max_retries - 1:
                wait = 2 ** (attempt + 1)
                print(f"  [retry] {e} — waiting {wait}s...")
                time.sleep(wait)

    raise RuntimeError(f"API call failed after {max_retries} retries: {last_err}")
