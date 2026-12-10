import json
import sqlite3
from dataclasses import replace
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

import pytest
from app import routes
from app.main import app
from app.privacy.masking import mask_text
from app.routes import get_settings
from app.schemas.case import Case, Priority, Verdict
from app.store.sqlite import SQLiteStore
from fastapi.testclient import TestClient
from google.genai import errors


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(routes, "store", SQLiteStore(tmp_path / "test.sqlite3"))
    rules_dir = tmp_path / "rules"
    drafts_dir = rules_dir / "drafts"
    drafts_dir.mkdir(parents=True)
    source_draft = Path(__file__).resolve().parents[2] / "rules" / "drafts" / "labour.json"
    (drafts_dir / "labour.json").write_text(source_draft.read_text(encoding="utf-8"), encoding="utf-8")
    monkeypatch.setattr(routes, "RULES_DIR", rules_dir)
    settings = get_settings()
    monkeypatch.setattr(routes, "get_settings", lambda: replace(settings, gemini_api_key=None))
    return TestClient(app)


def create_session(client, issue_type="unknown", language="en"):
    response = client.post(
        "/api/sessions",
        json={"language": language, "consent": True, "issue_type": issue_type},
    )
    assert response.status_code == 201
    return response.json()["session_id"]


def answer_overtime_questions(client, session_id):
    for fact, value in (("sector", "shop"), ("weekly_hours", 48), ("overtime_hours_month", 12)):
        response = client.post(
            f"/api/sessions/{session_id}/answers",
            json={"fact": fact, "value": value},
        )
        assert response.status_code == 200


def install_approved_overtime_rule(tmp_path, monkeypatch):
    rules_dir = tmp_path / "rules"
    pack_dir = rules_dir / "packs" / "labour"
    pack_dir.mkdir(parents=True)
    pack = {
        "pack": "labour",
        "rules": [
            {
                "id": "test.overtime.shop-office",
                "version": 1,
                "status": "approved",
                "scope": [
                    {"fact": "sector", "op": "in", "value": ["shop", "office"]}
                ],
                "applies_if": [{"fact": "weekly_hours", "op": "gt", "value": 45}],
                "calculation": {
                    "type": "overtime",
                    "multiplier": 1.5,
                    "hours_divisor": 200,
                },
                "required_documents": ["payslip", "attendance_record"],
                "citation": {
                    "source_id": "synthetic-act",
                    "clause": "section 1",
                    "page": 1,
                },
                "question": {
                    "fact": "weekly_hours",
                    "en": "How many hours do you work each week?",
                    "si": "සතියකට පැය කීයක් වැඩ කරනවාද?",
                    "ta": "வாரத்திற்கு எத்தனை மணிநேரம் வேலை செய்கிறீர்கள்?",
                },
                "reviewed_by": "Synthetic test reviewer",
            }
        ],
    }
    (pack_dir / "overtime.json").write_text(json.dumps(pack), encoding="utf-8")
    monkeypatch.setattr(routes, "RULES_DIR", rules_dir)


def test_session_requires_consent(client):
    response = client.post("/api/sessions", json={"language": "en", "consent": False})
    assert response.status_code == 422


@pytest.mark.parametrize(
    "issue_type",
    ["wrongful_termination", "unknown"],
)
def test_unclassified_issues_collect_summary_and_route_to_officer(client, issue_type):
    created = client.post(
        "/api/sessions",
        json={"language": "en", "consent": True, "issue_type": issue_type},
    )
    assert created.status_code == 201
    session_id = created.json()["session_id"]
    assert created.json()["next_question"]["fact"] == "issue_summary"

    answer = client.post(
        f"/api/sessions/{session_id}/answers",
        json={"fact": "issue_summary", "value": "My employment ended without an explanation."},
    )
    assert answer.status_code == 200
    assert answer.json()["next_question"]["done"] is True

    correction = client.post(
        f"/api/sessions/{session_id}/answers",
        json={"fact": "issue_summary", "value": "My employment ended without notice."},
    )
    assert correction.status_code == 200

    submitted = client.post(
        f"/api/sessions/{session_id}/submit",
        json={"issue_type": issue_type},
    )
    assert submitted.status_code == 200
    case = submitted.json()["case"]
    assert case["facts"]["issue_summary"] == "My employment ended without notice."
    assert case["verdict"] == {"result": "needs_officer", "rule_ids": []}


def test_answer_endpoint_allows_correction_without_skipping_current_question(client):
    session_id = create_session(client, issue_type="unpaid_overtime")
    client.post(
        f"/api/sessions/{session_id}/answers",
        json={"fact": "sector", "value": "shop"},
    )

    correction = client.post(
        f"/api/sessions/{session_id}/answers",
        json={"fact": "sector", "value": "office"},
    )

    assert correction.status_code == 200
    assert correction.json()["facts"]["sector"] == "office"
    assert correction.json()["next_question"]["fact"] == "weekly_hours"


def test_sqlite_store_migrates_existing_sessions_with_default_issue(tmp_path):
    database = tmp_path / "existing.sqlite3"
    with sqlite3.connect(database) as connection:
        connection.execute(
            """
            CREATE TABLE sessions (
                session_id TEXT PRIMARY KEY,
                language TEXT NOT NULL,
                facts TEXT NOT NULL DEFAULT '{}',
                evidence TEXT NOT NULL DEFAULT '[]',
                submitted INTEGER NOT NULL DEFAULT 0
            )
            """
        )
        connection.execute(
            "INSERT INTO sessions (session_id, language) VALUES (?, ?)",
            ("existing-session", "en"),
        )

    session = SQLiteStore(database).get_session("existing-session")

    assert session is not None
    assert session["issue_type"] == "unknown"
    assert session["facts"] == {}


def test_answer_endpoint_stores_only_whitelisted_facts(client):
    session_id = create_session(client, issue_type="unpaid_overtime")

    response = client.post(
        f"/api/sessions/{session_id}/answers",
        json={"fact": "sector", "value": "shop"},
    )

    assert response.status_code == 200
    assert response.json()["facts"] == {"sector": "shop"}
    wrong_question = client.post(
        f"/api/sessions/{session_id}/answers",
        json={"fact": "overtime_hours_month", "value": 12},
    )
    assert wrong_question.status_code == 409
    rejected = client.post(
        f"/api/sessions/{session_id}/answers",
        json={"fact": "nic_number", "value": "199012345678"},
    )
    assert rejected.status_code == 422


def test_overtime_session_returns_localized_questions_and_advances(client):
    session = client.post(
        "/api/sessions",
        json={"language": "si", "consent": True, "issue_type": "unpaid_overtime"},
    ).json()
    session_id = session["session_id"]

    assert session["next_question"]["fact"] == "sector"
    assert session["next_question"]["question"]["si"]
    assert session["next_question"]["done"] is False

    answers = [
        ("sector", "shop", "weekly_hours"),
        ("weekly_hours", 48, "overtime_hours_month"),
        ("overtime_hours_month", 12, None),
    ]
    for fact, value, expected_next in answers:
        response = client.post(
            f"/api/sessions/{session_id}/answers",
            json={"fact": fact, "value": value},
        )
        assert response.status_code == 200
        question = response.json()["next_question"]
        assert question["fact"] == expected_next
        assert question["done"] is (expected_next is None)


def test_epf_session_requires_relevant_answers_before_submission(client):
    session_id = create_session(client, issue_type="unpaid_epf_etf")
    first = client.post(
        f"/api/sessions/{session_id}/submit",
        json={"issue_type": "unpaid_epf_etf"},
    )
    assert first.status_code == 409
    assert "epf_paid_by_employer" in first.json()["detail"]

    expected_questions = [
        ("epf_paid_by_employer", "no", "etf_paid_by_employer"),
        ("etf_paid_by_employer", "yes", "months_unpaid"),
        ("months_unpaid", 2, None),
    ]
    for fact, value, expected_next in expected_questions:
        response = client.post(
            f"/api/sessions/{session_id}/answers",
            json={"fact": fact, "value": value},
        )
        assert response.status_code == 200
        assert response.json()["next_question"]["fact"] == expected_next

    submitted = client.post(
        f"/api/sessions/{session_id}/submit",
        json={"issue_type": "unpaid_epf_etf"},
    )
    assert submitted.status_code == 200
    assert submitted.json()["case"]["facts"] == {
        "epf_paid_by_employer": False,
        "etf_paid_by_employer": True,
        "months_unpaid": 2.0,
    }


def test_session_issue_type_cannot_be_changed_during_submission(client):
    session_id = create_session(client, issue_type="unpaid_overtime")

    response = client.post(
        f"/api/sessions/{session_id}/submit",
        json={"issue_type": "unpaid_epf_etf"},
    )

    assert response.status_code == 409
    assert "does not match" in response.json()["detail"]


def test_optional_claim_amount_can_be_added_after_required_questions(client):
    session_id = create_session(client, issue_type="unpaid_overtime")
    answer_overtime_questions(client, session_id)

    answer = client.post(
        f"/api/sessions/{session_id}/answers",
        json={"fact": "claimed_amount", "value": "15000"},
    )
    cleared = client.post(
        f"/api/sessions/{session_id}/answers",
        json={"fact": "claimed_amount", "value": None},
    )
    answer_again = client.post(
        f"/api/sessions/{session_id}/answers",
        json={"fact": "claimed_amount", "value": "15000"},
    )
    submitted = client.post(
        f"/api/sessions/{session_id}/submit",
        json={"issue_type": "unpaid_overtime"},
    )

    assert answer.status_code == 200
    assert answer.json()["next_question"]["done"] is True
    assert cleared.status_code == 200
    assert "claimed_amount" not in cleared.json()["facts"]
    assert answer_again.status_code == 200
    assert submitted.status_code == 200
    assert submitted.json()["case"]["facts"]["claimed_amount"] == 15000.0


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


def enable_model_features(monkeypatch, generate_stub=None, text_stub=None):
    """Turn the key-gated features on without reaching the real Gemini API.

    The client fixture clears GEMINI_API_KEY, and these routes only run when a
    key is configured, so the key is faked here. Every model call is stubbed:
    constructing a client would otherwise read the developer's own .env and, on
    CI, raise because no key exists there at all.
    """
    settings = replace(get_settings(), gemini_api_key="server-secret")
    monkeypatch.setattr(routes, "get_settings", lambda: settings)
    monkeypatch.setattr(
        routes, "gemini_generate", lambda: (generate_stub or (lambda p, d, m: "{}"))
    )
    monkeypatch.setattr(routes, "gemini_json", lambda: (text_stub or (lambda p: "")))


def test_voice_clip_requires_server_model_configuration(client):
    session_id = create_session(client)

    response = client.post(
        f"/api/sessions/{session_id}/voice",
        files={"file": ("clip.webm", b"audio", "audio/webm")},
    )

    assert response.status_code == 503
    assert "unavailable" in response.json()["detail"]


def test_voice_clip_rejects_an_unsupported_audio_type(client):
    session_id = create_session(client)

    response = client.post(
        f"/api/sessions/{session_id}/voice",
        files={"file": ("notes.txt", b"hello", "text/plain")},
    )

    assert response.status_code == 415
    assert "WebM" in response.json()["detail"]


def test_voice_clip_returns_only_whitelisted_facts_the_flow_accepts(client, monkeypatch):
    seen = {}

    def fake_generate(prompt, document, mime_type):
        seen.update(prompt=prompt, document=document, mime_type=mime_type)
        return json.dumps(
            {
                "transcript": "My overtime was not paid for September.",
                "facts": [
                    {"fact": "sector", "value": "shop"},
                    {"fact": "weekly_hours", "value": "48"},
                    {"fact": "overtime_hours_month", "value": 12},
                    {"fact": "claimed_amount", "value": 15000},
                    {"fact": "nic", "value": "199012345678"},
                    {"fact": "sector", "value": "office"},
                    {"fact": "issue_summary", "value": {"nested": "object"}},
                ],
            }
        )

    enable_model_features(monkeypatch, generate_stub=fake_generate)
    session_id = create_session(client, issue_type="unpaid_overtime")

    response = client.post(
        f"/api/sessions/{session_id}/voice",
        files={"file": ("clip.webm", b"audio-bytes", "audio/webm")},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["transcript"] == "My overtime was not paid for September."
    assert [item["fact"] for item in payload["facts"]] == [
        "sector",
        "weekly_hours",
        "overtime_hours_month",
        "claimed_amount",
    ]
    assert seen["mime_type"] == "audio/webm"
    assert seen["document"] == b"audio-bytes"
    assert "record_answer" in seen["prompt"] or "facts" in seen["prompt"]

    # The client posts each fact to /answers, exactly like the live path does.
    for item in payload["facts"]:
        posted = client.post(f"/api/sessions/{session_id}/answers", json=item)
        assert posted.status_code == 200, posted.text

    submitted = client.post(
        f"/api/sessions/{session_id}/submit", json={"issue_type": "unpaid_overtime"}
    )
    assert submitted.status_code == 200
    assert submitted.json()["case"]["facts"] == {
        "sector": "shop",
        "weekly_hours": 48.0,
        "overtime_hours_month": 12.0,
        "claimed_amount": 15000.0,
    }


def test_voice_clip_is_unavailable_once_the_session_is_submitted(client, monkeypatch):
    enable_model_features(monkeypatch)
    session_id = create_session(client, issue_type="unpaid_overtime")
    answer_overtime_questions(client, session_id)
    client.post(f"/api/sessions/{session_id}/submit", json={"issue_type": "unpaid_overtime"})

    response = client.post(
        f"/api/sessions/{session_id}/voice",
        files={"file": ("clip.webm", b"audio", "audio/webm")},
    )

    assert response.status_code == 409
    assert "already been submitted" in response.json()["detail"]


def test_queue_returns_masked_worker_contact_details_only(client):
    routes.store.save_case(
        Case(
            case_id="NS-CONTACT-1",
            language="en",
            issue_type="unpaid_overtime",
            facts={"nic": "199012345678", "phone": "0771234567", "sector": "shop"},
            verdict=Verdict(result="needs_officer"),
            priority=Priority(score=45),
        )
    )

    queue = client.get("/api/cases")

    assert queue.status_code == 200
    facts = queue.json()[0]["facts"]
    assert facts["nic"] == mask_text("199012345678")
    assert facts["phone"] == mask_text("0771234567")
    assert "199012345678" not in queue.text
    assert "0771234567" not in queue.text


def test_live_token_is_short_lived_and_constrained_to_the_record_answer_tool(
    client, monkeypatch
):
    settings = replace(get_settings(), gemini_api_key="server-secret")
    monkeypatch.setattr(routes, "get_settings", lambda: settings)

    class AuthTokens:
        config = None

        def create(self, *, config):
            self.config = config
            return SimpleNamespace(name="ephemeral-token")

    auth_tokens = AuthTokens()
    monkeypatch.setattr(
        routes.genai,
        "Client",
        lambda **kwargs: SimpleNamespace(auth_tokens=auth_tokens),
    )

    response = client.post("/api/live-token", json={"language": "si"})

    assert response.status_code == 200
    assert response.json()["token"] == "ephemeral-token"
    assert response.json()["expires_at"] == auth_tokens.config.expire_time.isoformat().replace(
        "+00:00", "Z"
    )
    assert response.json()["model"] == settings.model_live
    assert auth_tokens.config.uses == 1
    constraint = auth_tokens.config.live_connect_constraints
    assert constraint.model == settings.model_live
    assert constraint.config.tools[0].function_declarations[0].name == "record_answer"


@pytest.mark.parametrize(
    ("status_code", "expected_detail"),
    [
        (403, "Gemini rejected the server API key or project access."),
        (400, "Gemini rejected the Live API model or token configuration."),
        (429, "Gemini Live API quota was exceeded."),
    ],
)
def test_live_token_reports_actionable_upstream_error_without_logging_secrets(
    client, monkeypatch, caplog, status_code, expected_detail
):
    settings = replace(get_settings(), gemini_api_key="test-key-must-not-be-logged")
    monkeypatch.setattr(routes, "get_settings", lambda: settings)

    class AuthTokens:
        def create(self, *, config):
            raise errors.APIError(
                status_code,
                {"error": {"message": "provider response contains details"}},
            )

    monkeypatch.setattr(
        routes.genai,
        "Client",
        lambda **kwargs: SimpleNamespace(auth_tokens=AuthTokens()),
    )

    response = client.post("/api/live-token", json={"language": "en"})

    assert response.status_code == 502
    assert response.json()["detail"].startswith(expected_detail)
    assert "test-key-must-not-be-logged" not in caplog.text
    assert f"HTTP status {status_code}" in caplog.text


def test_submit_creates_officer_case_without_approved_rules(client):
    session_id = create_session(client, issue_type="unpaid_overtime")
    answer_overtime_questions(client, session_id)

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


def test_approved_rule_worker_to_officer_journey(client, monkeypatch, tmp_path):
    install_approved_overtime_rule(tmp_path, monkeypatch)

    created = client.post(
        "/api/sessions",
        json={
            "language": "en",
            "consent": True,
            "issue_type": "unpaid_overtime",
        },
    )
    assert created.status_code == 201
    session_id = created.json()["session_id"]
    question = created.json()["next_question"]
    assert question["fact"] == "weekly_hours"

    answers = [
        ("weekly_hours", 48, "sector"),
        ("sector", "shop", "overtime_hours_month"),
        ("overtime_hours_month", 12, None),
    ]
    for fact, value, expected_fact in answers:
        response = client.post(
            f"/api/sessions/{session_id}/answers",
            json={"fact": fact, "value": value},
        )
        assert response.status_code == 200
        question = response.json()["next_question"]
        assert question["fact"] == expected_fact

    confirmed_payslip = client.post(
        f"/api/sessions/{session_id}/documents",
        data={"corrections": json.dumps({"basic": 40000, "ot_paid": 0})},
    )
    assert confirmed_payslip.status_code == 200

    submitted = client.post(
        f"/api/sessions/{session_id}/submit",
        json={"issue_type": "unpaid_overtime"},
    )
    assert submitted.status_code == 200
    case = submitted.json()["case"]
    assert case["verdict"] == {
        "result": "supported",
        "rule_ids": ["test.overtime.shop-office"],
    }
    assert case["citations"] == [
        {
            "rule_id": "test.overtime.shop-office",
            "source_id": "synthetic-act",
            "clause": "section 1",
            "page": 1,
        }
    ]
    assert case["calculation"] == {"claimed": None, "computed": 3600.0, "gap": 3600.0}
    assert case["missing_documents"] == ["attendance_record"]
    assert case["desk"] == "wages"

    queue = client.get("/api/cases")
    assert queue.status_code == 200
    assert queue.json()[0]["case_id"] == case["case_id"]
    action = client.patch(
        f"/api/cases/{case['case_id']}",
        json={"action": "accept", "reason": "Synthetic integration review"},
    )
    assert action.status_code == 200
    assert action.json()["status"] == "accepted"
    assert action.json()["audit"][0]["reason"] == "Synthetic integration review"
    created_at = action.json()["audit"][0]["created_at"]
    assert datetime.fromisoformat(created_at).tzinfo is not None
    assert client.get("/api/cases").json()[0]["status"] == "accepted"


def test_officer_actions_require_reason_and_required_values(client):
    session_id = create_session(client, issue_type="unpaid_overtime")
    answer_overtime_questions(client, session_id)
    case_response = client.post(
        f"/api/sessions/{session_id}/submit",
        json={"issue_type": "unpaid_overtime"},
    )
    case_id = case_response.json()["case"]["case_id"]

    missing_reason = client.patch(
        f"/api/cases/{case_id}",
        json={"action": "accept", "reason": ""},
    )
    whitespace_reason = client.patch(
        f"/api/cases/{case_id}",
        json={"action": "accept", "reason": "   "},
    )
    missing_desk = client.patch(
        f"/api/cases/{case_id}",
        json={"action": "reroute", "reason": "Send to wages"},
    )
    same_desk = client.patch(
        f"/api/cases/{case_id}",
        json={"action": "reroute", "reason": "Keep in wages", "new_desk": "wages"},
    )
    same_score = client.patch(
        f"/api/cases/{case_id}",
        json={
            "action": "override",
            "reason": "Keep current priority",
            "new_priority_score": case_response.json()["case"]["priority"]["score"],
        },
    )
    updated = client.patch(
        f"/api/cases/{case_id}",
        json={
            "action": "reroute",
            "reason": "Send to contributions",
            "new_desk": "contributions",
        },
    )

    assert missing_reason.status_code == 422
    assert whitespace_reason.status_code == 422
    assert missing_desk.status_code == 422
    assert same_desk.status_code == 409
    assert same_score.status_code == 409
    assert updated.status_code == 200
    assert updated.json()["desk"] == "contributions"
    assert updated.json()["status"] == "rerouted"
    assert updated.json()["audit"][0]["reason"] == "Send to contributions"


def test_officer_actions_prevent_duplicate_current_status(client):
    session_id = create_session(client, issue_type="unpaid_overtime")
    answer_overtime_questions(client, session_id)
    case_response = client.post(
        f"/api/sessions/{session_id}/submit",
        json={"issue_type": "unpaid_overtime"},
    )
    case_id = case_response.json()["case"]["case_id"]

    accepted = client.patch(
        f"/api/cases/{case_id}",
        json={"action": "accept", "reason": "Begin officer review"},
    )
    duplicate_accept = client.patch(
        f"/api/cases/{case_id}",
        json={"action": "accept", "reason": "Duplicate accept"},
    )
    documents_requested = client.patch(
        f"/api/cases/{case_id}",
        json={"action": "request_documents", "reason": "Request attendance record"},
    )
    duplicate_request = client.patch(
        f"/api/cases/{case_id}",
        json={"action": "request_documents", "reason": "Request same documents again"},
    )
    accepted_after_request = client.patch(
        f"/api/cases/{case_id}",
        json={"action": "accept", "reason": "Continue after document follow-up"},
    )

    assert accepted.status_code == 200
    assert accepted.json()["status"] == "accepted"
    assert duplicate_accept.status_code == 409
    assert documents_requested.status_code == 200
    assert documents_requested.json()["status"] == "documents_requested"
    assert duplicate_request.status_code == 409
    assert accepted_after_request.status_code == 200
    assert accepted_after_request.json()["status"] == "accepted"
    assert [entry["action"] for entry in accepted_after_request.json()["audit"]] == [
        "accept",
        "request_documents",
        "accept",
    ]


@pytest.mark.parametrize("value", ["NaN", "Infinity"])
def test_answer_endpoint_rejects_non_finite_numbers(client, value):
    session_id = create_session(client, issue_type="unpaid_overtime")
    client.post(
        f"/api/sessions/{session_id}/answers",
        json={"fact": "sector", "value": "shop"},
    )
    client.post(
        f"/api/sessions/{session_id}/answers",
        json={"fact": "weekly_hours", "value": 40},
    )

    response = client.post(
        f"/api/sessions/{session_id}/answers",
        json={"fact": "weekly_hours", "value": value},
    )

    assert response.status_code == 422
