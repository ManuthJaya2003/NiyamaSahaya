from dataclasses import replace

import pytest
from app.agents import gemini_client
from app.config import get_settings
from google import genai
from google.genai import errors


def test_text_generation_uses_long_timeout_and_does_not_retry(monkeypatch):
    settings = replace(get_settings(), gemini_api_key="test-key")
    monkeypatch.setattr(gemini_client, "get_settings", lambda: settings)
    calls = []

    class Models:
        def generate_content(self, **kwargs):
            calls.append(kwargs)
            raise errors.APIError(503, {"error": {"message": "temporarily unavailable"}})

    client = type("FakeClient", (), {"models": Models()})()
    client_options = {}

    def create_client(**kwargs):
        client_options.update(kwargs)
        return client

    monkeypatch.setattr(genai, "Client", create_client)

    with pytest.raises(errors.APIError):
        gemini_client.gemini_text()("Explain this case.")

    assert client_options["http_options"].timeout == gemini_client.REQUEST_TIMEOUT_MS
    assert client_options["http_options"].retry_options.attempts == 1
    assert len(calls) == 1
    assert calls[0]["model"] == settings.model_text
