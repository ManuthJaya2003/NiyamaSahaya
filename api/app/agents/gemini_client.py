"""Shared Gemini calls with retry and model fallback."""

import json
import re
import time
from collections.abc import Callable
from typing import Any

from app.config import get_settings

RETRYABLE = {429, 500, 503, 504}
REQUEST_TIMEOUT_MS = 60_000

# generate(prompt, document_bytes, mime_type) -> raw model text (JSON)
Generate = Callable[[str, bytes, str], str]
# generate_text(prompt) -> model text, either a JSON object or plain text
GenerateText = Callable[[str], str]

_FENCE = re.compile(r"^```(?:json)?\s*(.*?)\s*```$", re.DOTALL)


def parse_json_object(text: str) -> dict[str, Any] | None:
    """Best-effort parse of a model reply into a JSON object.

    Returns None when the reply is not a JSON object, so callers can fall back
    to treating the reply as plain text. Markdown fences are tolerated.
    """
    candidate = _FENCE.sub(r"\1", text.strip())
    try:
        value = json.loads(candidate)
    except (json.JSONDecodeError, ValueError):
        return None
    return value if isinstance(value, dict) else None


def _make_caller(json_output: bool, *, retry_transient: bool = True, fast: bool = False):
    """Return call(contents) with retry on busy errors, then the fallback model.

    temperature, top_p and top_k stay unset on purpose. Short tasks (payslip
    extraction, rephrasing) run on the fast MODEL_FAST model; the big text
    model is several times slower.
    """
    from google import genai
    from google.genai import errors, types

    settings = get_settings()
    if not settings.gemini_api_key:
        raise RuntimeError("GEMINI_API_KEY is not set")
    client = genai.Client(
        api_key=settings.gemini_api_key,
        http_options=types.HttpOptions(
            timeout=REQUEST_TIMEOUT_MS,
            retry_options=(
                types.HttpRetryOptions(attempts=1) if not retry_transient else None
            ),
        ),
    )
    config = (
        types.GenerateContentConfig(response_mime_type="application/json")
        if json_output
        else None
    )

    def call(contents: list) -> str:
        last_error: Exception | None = None
        models = (
            (
                (settings.model_fast, settings.model_fast, settings.model_text_fallback)
                if fast
                else (settings.model_text, settings.model_text, settings.model_text_fallback)
            )
            if retry_transient
            else ((settings.model_fast,) if fast else (settings.model_text,))
        )
        for model in models:
            try:
                response = client.models.generate_content(
                    model=model, contents=contents, config=config
                )
                return response.text or ""
            except errors.APIError as exc:
                if not retry_transient or exc.code not in RETRYABLE:
                    raise
                last_error = exc
                time.sleep(3)
        raise RuntimeError("Gemini is busy on all configured models; try again shortly") from last_error

    return call, types


def gemini_generate() -> Generate:
    """Document or image plus prompt in, JSON text out."""
    call, types = _make_caller(json_output=True, fast=True)

    def generate(prompt: str, document: bytes, mime_type: str) -> str:
        return call([types.Part.from_bytes(data=document, mime_type=mime_type), prompt])

    return generate


def gemini_text() -> GenerateText:
    """Prompt in, plain text out. Runs on the fast model: short rephrase
    tasks (case explanations) do not need the big model."""
    call, _ = _make_caller(json_output=False, retry_transient=False, fast=True)
    return lambda prompt: call([prompt])


def gemini_json() -> GenerateText:
    """Prompt in, a JSON object out (response_mime_type is application/json).

    Used for the steps that must return structured data: issue classification
    and the worker-facing explanation. Callers still parse defensively and fall
    back to plain text, so an injected plain-text reply keeps working."""
    call, _ = _make_caller(json_output=True, retry_transient=False, fast=True)
    return lambda prompt: call([prompt])
