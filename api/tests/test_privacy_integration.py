import logging
from dataclasses import replace

import pytest
from app import routes
from app.config import get_settings
from app.engine.answers import AnswerError, coerce
from app.main import app
from app.store.sqlite import SQLiteStore
from fastapi.testclient import TestClient

NIC = "199012345678"
PHONE = "0771234567"


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(routes, "store", SQLiteStore(tmp_path / "privacy.sqlite3"))
    settings = get_settings()
    monkeypatch.setattr(routes, "get_settings", lambda: replace(settings, gemini_api_key=None))
    return TestClient(app)


def test_free_text_is_masked_before_it_is_stored():
    stored = coerce("issue_summary", f"Fired. My NIC is {NIC}, call {PHONE}.")
    assert NIC not in stored and PHONE not in stored
    assert stored.startswith("Fired. My NIC is ")


def test_structured_text_with_a_nic_is_rejected():
    with pytest.raises(AnswerError):
        coerce("sector", NIC)


def test_ordinary_sector_still_works():
    assert coerce("sector", "Shop") == "shop"


def test_officer_queue_never_shows_raw_values(client, caplog):
    created = client.post(
        "/api/sessions",
        json={"language": "en", "consent": True, "issue_type": "wrongful_termination"},
    ).json()
    sid = created["session_id"]
    with caplog.at_level(logging.INFO):
        reply = client.post(
            f"/api/sessions/{sid}/answers",
            json={"fact": "issue_summary", "value": f"Terminated. NIC {NIC} phone {PHONE}"},
        )
        assert reply.status_code == 200
        submit = client.post(f"/api/sessions/{sid}/submit", json={"issue_type": "wrongful_termination"})
        assert submit.status_code == 200
        queue = client.get("/api/cases")
    assert queue.status_code == 200
    assert NIC not in queue.text and PHONE not in queue.text
    assert NIC not in submit.text and PHONE not in submit.text
    assert NIC not in caplog.text and PHONE not in caplog.text
    assert "Terminated" in queue.text
