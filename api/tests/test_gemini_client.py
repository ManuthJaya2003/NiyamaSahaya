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
    assert calls[0]["model"] == settings.model_fast


def test_json_generation_requests_json_mime_type(monkeypatch):
    settings = replace(get_settings(), gemini_api_key="test-key")
    monkeypatch.setattr(gemini_client, "get_settings", lambda: settings)
    calls = []

    class Models:
        def generate_content(self, **kwargs):
            calls.append(kwargs)
            return type("Response", (), {"text": '{"label": "unpaid_overtime"}'})()

    monkeypatch.setattr(genai, "Client", lambda **kw: type("C", (), {"models": Models()})())

    reply = gemini_client.gemini_json()("Classify this.")

    assert reply == '{"label": "unpaid_overtime"}'
    assert calls[0]["config"].response_mime_type == "application/json"


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ('{"label": "unpaid_overtime"}', {"label": "unpaid_overtime"}),
        ('```json\n{"explanation": "Paid 3000.00"}\n```', {"explanation": "Paid 3000.00"}),
        ('  {"label": "unknown"}  ', {"label": "unknown"}),
        ("unpaid_overtime", None),
        ("not json at all", None),
        ("[1, 2, 3]", None),
        ("", None),
    ],
)
def test_parse_json_object(raw, expected):
    assert gemini_client.parse_json_object(raw) == expected
