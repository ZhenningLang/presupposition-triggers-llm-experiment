import tiktoken

_enc = None

def _get_encoder():
    global _enc
    if _enc is None:
        try:
            _enc = tiktoken.encoding_for_model("gpt-4o")
        except Exception:
            _enc = tiktoken.get_encoding("cl100k_base")
    return _enc


def estimate_tokens(text: str) -> int:
    """Estimate token count for a string. Uses tiktoken with fallback."""
    try:
        return len(_get_encoder().encode(text))
    except Exception:
        # fallback: ~1.3 tokens per word for English, ~1.5 per char for Chinese
        return max(1, int(len(text) * 0.6))


def estimate_cost(input_tokens: int, output_tokens: int, pricing: dict) -> float:
    """Estimate cost in USD given token counts and pricing dict ($/M tokens)."""
    return (input_tokens * pricing["input"] + output_tokens * pricing["output"]) / 1_000_000
