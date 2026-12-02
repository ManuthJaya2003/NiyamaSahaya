import json
from dataclasses import replace
from types import SimpleNamespace

import pytest
from app import routes
from app.main import app
from app.routes import get_settings
from app.store.sqlite import SQLiteStore
from fastapi.testclient import TestClient


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(routes, "store", SQLiteStore(tmp_path / "test.sqlite3"))
    settings = get_settings()
    monkeypatch.setattr(routes, "get_settings", lambda: replace(settings, gemini_api_key=None))
    return TestClient(app)


def create_session(client):
    response = client.post("/api/sessions", json={"language": "en", "consent": True})
    assert response.status_code == 201
    return response.json()["session_id"]


def test_session_requires_consent(client):
    response = client.post("/api/sessions", json={"language": "en", "consent": False})
    assert response.status_code == 422


def test_answer_endpoint_stores_only_whitelisted_facts(client):
    session_id = create_session(client)

    response = client.post(
        f"/api/sessions/{session_id}/answers",
        json={"fact": "weekly_hours", "value": "48"},
    )

    assert response.status_code == 200
    assert response.json()["facts"] == {"weekly_hours": 48.0}
    rejected = client.post(
        f"/api/sessions/{session_id}/answers",
        json={"fact": "nic_number", "value": "199012345678"},
    )
    assert rejected.status_code == 422


def test_rules_route_returns_empty_for_drafts_but_never_exposes_them(client):
    response = client.get("/api/rules/labour")

    assert response.status_code == 200
    assert response.json() == {"pack": "labour", "rules": []}


def test_document_corrections_are_persisted_only_after_confirmation(client):
    session_id = create_session(client)

    response = client.post(
        f"/api/sessions/{session_id}/documents",
        data={"corrections": json.dumps({"basic": 50000, "ot_paid": 0})},
    )

    assert response.status_code == 200
    assert response.json()["document_type"] == "payslip"
    session = routes.store.get_session(session_id)
    evidence = session["evidence"][0]
    assert evidence["confirmed_by_user"] is True
    assert evidence["fields"]["basic"] == 50000


def test_document_upload_requires_server_model_configuration(client):
    session_id = create_session(client)

    response = client.post(
        f"/api/sessions/{session_id}/documents",
        files={"file": ("payslip.png", b"image", "image/png")},
    )

    assert response.status_code == 503
    assert "unavailable" in response.json()["detail"]


def test_live_token_requires_server_model_configuration(client):
    response = client.post("/api/live-token", json={"language": "en"})

    assert response.status_code == 503
    assert "not configured" in response.json()["detail"]


def test_live_token_is_short_lived_and_constrained_to_the_record_answer_tool(
    client, monkeypatch
):
    settings = replace(get_settings(), gemini_api_key="server-secret")
    monkeypatch.setattr(routes, "get_settings", lambda: settings)

    class AuthTokens:
        config = None

        def create(self, *, config):
            self.config = config
            return SimpleNamespace(
                name="ephemeral-token",
                expire_time="2026-12-02T13:00:00Z",
            )

    auth_tokens = AuthTokens()
    monkeypatch.setattr(
        routes.genai,
        "Client",
        lambda **kwargs: SimpleNamespace(auth_tokens=auth_tokens),
    )

    response = client.post("/api/live-token", json={"language": "si"})

    assert response.status_code == 200
    assert response.json()["token"] == "ephemeral-token"
    assert response.json()["model"] == settings.model_live
    assert auth_tokens.config.uses == 1
    constraint = auth_tokens.config.live_connect_constraints
    assert constraint.model == settings.model_live
    assert constraint.config.tools[0].function_declarations[0].name == "record_answer"


def test_submit_creates_officer_case_without_approved_rules(client):
    session_id = create_session(client)

    response = client.post(
        f"/api/sessions/{session_id}/submit",
        json={"issue_type": "unpaid_overtime"},
    )

    assert response.status_code == 200
    case = response.json()["case"]
    assert case["verdict"]["result"] == "needs_officer"
    assert case["verdict"]["rule_ids"] == []
    assert len(client.get("/api/cases").json()) == 1
    assert client.post(
        f"/api/sessions/{session_id}/submit",
        json={"issue_type": "unpaid_overtime"},
    ).status_code == 409


def test_officer_actions_require_reason_and_required_values(client):
    session_id = create_session(client)
    case_response = client.post(
        f"/api/sessions/{session_id}/submit",
        json={"issue_type": "unpaid_overtime"},
    )
    case_id = case_response.json()["case"]["case_id"]

    missing_reason = client.patch(
        f"/api/cases/{case_id}",
        json={"action": "accept", "reason": ""},
    )
    missing_desk = client.patch(
        f"/api/cases/{case_id}",
        json={"action": "reroute", "reason": "Send to wages"},
    )
    updated = client.patch(
        f"/api/cases/{case_id}",
        json={"action": "reroute", "reason": "Send to wages", "new_desk": "wages"},
    )

    assert missing_reason.status_code == 422
    assert missing_desk.status_code == 422
    assert updated.status_code == 200
    assert updated.json()["desk"] == "wages"
    assert updated.json()["status"] == "rerouted"
    assert updated.json()["audit"][0]["reason"] == "Send to wages"


@pytest.mark.parametrize("value", ["NaN", "Infinity"])
def test_answer_endpoint_rejects_non_finite_numbers(client, value):
    session_id = create_session(client)

    response = client.post(
        f"/api/sessions/{session_id}/answers",
        json={"fact": "weekly_hours", "value": value},
    )

    assert response.status_code == 422
