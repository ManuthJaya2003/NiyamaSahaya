"""Shared Gemini call with retry and model fallback."""

import time
from collections.abc import Callable

from app.config import get_settings

RETRYABLE = {429, 500, 503}

# generate(prompt, document_bytes, mime_type) -> raw model text
Generate = Callable[[str, bytes, str], str]


def gemini_generate() -> Generate:
    """Real Gemini call returning JSON text. temperature, top_p and top_k stay unset."""
    from google import genai
    from google.genai import errors, types

    settings = get_settings()
    if not settings.gemini_api_key:
        raise RuntimeError("GEMINI_API_KEY is not set")
    client = genai.Client(api_key=settings.gemini_api_key)
    config = types.GenerateContentConfig(response_mime_type="application/json")

    def generate(prompt: str, document: bytes, mime_type: str) -> str:
        contents = [types.Part.from_bytes(data=document, mime_type=mime_type), prompt]
        last_error: Exception | None = None
        # Primary model twice, then the fallback model, for busy-service errors only.
        for model in (settings.model_text, settings.model_text, settings.model_text_fallback):
            try:
                response = client.models.generate_content(
                    model=model, contents=contents, config=config
                )
                return response.text or ""
            except errors.APIError as exc:
                if exc.code not in RETRYABLE:
                    raise
                last_error = exc
                time.sleep(3)
        raise RuntimeError("Gemini is busy on all configured models; try again shortly") from last_error

    return generate
