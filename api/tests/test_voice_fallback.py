import json

import pytest
from app.agents.voice_fallback import VoiceClipError, facts_from_clip


def generate(payload) -> str:
    return payload if isinstance(payload, str) else json.dumps(payload)


def test_facts_are_filtered_to_the_whitelist_and_normalised():
    reply = generate(
        {
            "transcript": "I was not paid overtime.",
            "facts": [
                {"fact": "sector", "value": "Tea Estate"},
                {"fact": "weekly_hours", "value": "48"},
                {"fact": "epf_paid_by_employer", "value": 0},
                {"fact": "etf_paid_by_employer", "value": "yes"},
                {"fact": "nic", "value": "199012345678"},
                {"fact": "phone", "value": "0771234567"},
                {"fact": "name", "value": "Kamal"},
                {"fact": "sector", "value": "office"},
                {"fact": "months_unpaid", "value": {"n": 2}},
                {"fact": "unknown_fact", "value": "x"},
            ],
        }
    )

    clip = facts_from_clip(b"audio", "audio/webm", "en", lambda prompt, doc, mime: reply)

    assert clip["transcript"] == "I was not paid overtime."
    assert clip["facts"] == [
        {"fact": "sector", "value": "Tea Estate"},
        {"fact": "weekly_hours", "value": "48"},
        {"fact": "epf_paid_by_employer", "value": False},
        {"fact": "etf_paid_by_employer", "value": "yes"},
    ]


def test_prompt_names_the_language_and_the_allowed_facts():
    seen = {}

    def record(prompt, doc, mime):
        seen["prompt"] = prompt
        return generate({"transcript": "ok", "facts": []})

    facts_from_clip(b"audio", "audio/wav", "si", record)

    assert "Sinhala" in seen["prompt"]
    assert "overtime_hours_month" in seen["prompt"]
    assert "NIC" in seen["prompt"]


def test_non_json_reply_is_rejected():
    with pytest.raises(VoiceClipError):
        facts_from_clip(b"audio", "audio/webm", "en", lambda p, d, m: "I worked 48 hours")


def test_model_failure_is_a_soft_error():
    def boom(prompt, doc, mime):
        raise RuntimeError("busy")

    with pytest.raises(VoiceClipError):
        facts_from_clip(b"audio", "audio/webm", "en", boom)


def test_empty_reply_is_rejected():
    with pytest.raises(VoiceClipError):
        facts_from_clip(b"audio", "audio/webm", "en", lambda p, d, m: '{"facts": []}')


def test_transcript_without_facts_is_allowed():
    clip = facts_from_clip(
        b"audio", "audio/webm", "ta", lambda p, d, m: '{"transcript": "எனக்கு சம்பளம் வரவில்லை", "facts": []}'
    )
    assert clip["transcript"] == "எனக்கு சம்பளம் வரவில்லை"
    assert clip["facts"] == []
