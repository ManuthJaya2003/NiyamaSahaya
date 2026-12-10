from dataclasses import replace

import pytest
from app import routes
from app.agents.triage import run_triage
from app.config import get_settings
from app.engine.loader import load_pack
from app.main import app
from app.schemas.case import Evidence
from app.store.sqlite import SQLiteStore
from fastapi.testclient import TestClient


def payslip(**fields) -> Evidence:
    base = {"basic": 45000, "ot_paid": 0, "total_earnings": 52000}
    return Evidence(type="payslip", fields={**base, **fields}, confirmed_by_user=True)


def triage(issue, facts, rules):
    return run_triage(
        case_id="NS-DEMO",
        language="en",
        facts=facts,
        evidence=[payslip()],
        rules=[r for r in rules if r.calculation.type in issue],
        issue_type="unpaid_epf_etf" if "epf_employer" in issue else "unpaid_overtime",
    ).case


EPF = {"epf_employer", "epf_employee", "etf_employer"}


def test_demo_rules_are_off_by_default():
    rules = load_pack("labour")
    assert len(rules) == 4
    assert all(not rule.id.startswith("demo.") for rule in rules)


def test_demo_rules_load_when_asked_and_are_labelled():
    rules = load_pack("labour", include_demo=True)
    assert len(rules) == 4
    for rule in rules:
        assert "DEMO" in rule.citation.source_id
        assert "DEMO" in rule.citation.clause
        assert "DEMO" in (rule.reviewed_by or "")


def test_env_switch_turns_demo_rules_on(monkeypatch):
    monkeypatch.setenv("DEMO_RULES", "1")
    assert all(rule.id.startswith("demo.") for rule in load_pack("labour"))
    monkeypatch.setenv("DEMO_RULES", "0")
    assert all(not rule.id.startswith("demo.") for rule in load_pack("labour"))


def test_epf_etf_supported_with_computed_amount():
    rules = load_pack("labour", include_demo=True)
    case = triage(EPF, {"epf_paid_by_employer": False, "etf_paid_by_employer": False}, rules)
    assert case.verdict.result == "supported"
    # 12% + 8% + 3% of 52000
    assert case.calculation.computed == 11960.0
    assert case.calculation.gap == 11960.0
    assert case.desk == "contributions"


def test_only_unpaid_contributions_are_counted():
    rules = load_pack("labour", include_demo=True)
    case = triage(EPF, {"epf_paid_by_employer": True, "etf_paid_by_employer": False}, rules)
    assert case.verdict.rule_ids == ["demo.etf.employer.rate"]
    assert case.calculation.computed == 1560.0


def test_everything_paid_is_not_supported():
    rules = load_pack("labour", include_demo=True)
    case = triage(EPF, {"epf_paid_by_employer": True, "etf_paid_by_employer": True}, rules)
    assert case.verdict.result == "not_supported"


def test_overtime_supported_in_shop():
    rules = load_pack("labour", include_demo=True)
    facts = {"sector": "shop", "weekly_hours": 48, "overtime_hours_month": 40}
    case = triage({"overtime"}, facts, rules)
    assert case.verdict.result == "supported"
    assert case.calculation.computed == 11250.0  # 45000 / 240 * 1.5 * 40
    assert "attendance_record" in case.missing_documents


def test_overtime_in_other_sector_needs_officer():
    rules = load_pack("labour", include_demo=True)
    facts = {"sector": "factory", "weekly_hours": 60, "overtime_hours_month": 40}
    assert triage({"overtime"}, facts, rules).verdict.result == "needs_officer"


def test_explanation_shows_the_demo_label():
    rules = load_pack("labour", include_demo=True)
    facts = {"sector": "shop", "weekly_hours": 48, "overtime_hours_month": 40}
    assert "DEMO" in triage({"overtime"}, facts, rules).explanation


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("DEMO_RULES", "1")
    monkeypatch.setattr(routes, "store", SQLiteStore(tmp_path / "demo.sqlite3"))
    settings = get_settings()
    monkeypatch.setattr(routes, "get_settings", lambda: replace(settings, gemini_api_key=None))
    return TestClient(app)


def test_api_journey_reaches_a_supported_case(client):
    created = client.post(
        "/api/sessions",
        json={"language": "en", "consent": True, "issue_type": "unpaid_overtime"},
    ).json()
    sid = created["session_id"]
    for fact, value in (("weekly_hours", 48), ("sector", "shop"), ("overtime_hours_month", 40)):
        assert client.post(f"/api/sessions/{sid}/answers", json={"fact": fact, "value": value}).status_code == 200
    # No payslip confirmed yet, so the amount cannot be checked: officer decides.
    result = client.post(f"/api/sessions/{sid}/submit", json={"issue_type": "unpaid_overtime"})
    assert result.status_code == 200
    assert result.json()["case"]["verdict"]["result"] == "needs_officer"
    assert [c["case_id"] for c in client.get("/api/cases").json()] == [result.json()["case"]["case_id"]]


def test_api_demo_journey_returns_expected_triage_case_contract(client):
    session = client.post(
        "/api/sessions",
        json={"language": "en", "consent": True, "issue_type": "unpaid_overtime"},
    ).json()
    session_id = session["session_id"]

    for fact, value in (
        ("weekly_hours", 48),
        ("sector", "shop"),
        ("overtime_hours_month", 40),
    ):
        response = client.post(
            f"/api/sessions/{session_id}/answers",
            json={"fact": fact, "value": value},
        )
        assert response.status_code == 200

    payslip = client.post(
        f"/api/sessions/{session_id}/documents",
        data={"corrections": '{"basic": 45000, "ot_paid": 0, "total_earnings": 52000}'},
    )
    assert payslip.status_code == 200

    submitted = client.post(
        f"/api/sessions/{session_id}/submit",
        json={"issue_type": "unpaid_overtime"},
    )

    assert submitted.status_code == 200
    case = submitted.json()["case"]
    assert case["verdict"] == {
        "result": "supported",
        "rule_ids": ["demo.ot.shop_office.rate"],
    }
    assert case["citations"] == [
        {
            "rule_id": "demo.ot.shop_office.rate",
            "source_id": "DEMO RULE (not the law)",
            "clause": "DEMO ONLY - unverified",
            "page": None,
        }
    ]
    assert case["calculation"] == {"claimed": None, "computed": 11250.0, "gap": 11250.0}
    assert case["missing_documents"] == ["attendance_record"]
    assert case["desk"] == "wages"


def test_rules_endpoint_lists_demo_rules_when_enabled(client):
    rules = client.get("/api/rules/labour").json()["rules"]
    assert len(rules) == 4


def test_api_approved_pack_journey_returns_reviewed_rule_result(client, monkeypatch):
    monkeypatch.setenv("DEMO_RULES", "0")
    created = client.post(
        "/api/sessions",
        json={"language": "en", "consent": True, "issue_type": "unpaid_overtime"},
    ).json()
    session_id = created["session_id"]

    assert created["next_question"]["fact"] == "weekly_hours"
    for fact, value in (
        ("weekly_hours", 48),
        ("sector", "shop"),
        ("overtime_hours_month", 40),
    ):
        response = client.post(
            f"/api/sessions/{session_id}/answers",
            json={"fact": fact, "value": value},
        )
        assert response.status_code == 200

    confirmed_payslip = client.post(
        f"/api/sessions/{session_id}/documents",
        data={"corrections": '{"basic": 45000, "ot_paid": 0, "total_earnings": 52000}'},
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
        "rule_ids": ["ot.shop_office.rate"],
    }
    assert case["citations"] == [
        {
            "rule_id": "ot.shop_office.rate",
            "source_id": "shop-office-act",
            "clause": "Shop and Office Employees Regulations, 1954, regs. 6-9; especially regs. 7, 8(b), and 9(2)",
            "page": 192,
        }
    ]
    assert case["calculation"] == {"claimed": None, "computed": 11250.0, "gap": 11250.0}


def test_api_approved_contribution_pack_computes_reviewed_amount(client, monkeypatch):
    monkeypatch.setenv("DEMO_RULES", "0")
    created = client.post(
        "/api/sessions",
        json={"language": "en", "consent": True, "issue_type": "unpaid_epf_etf"},
    ).json()
    session_id = created["session_id"]

    for fact, value in (
        ("epf_paid_by_employer", False),
        ("etf_paid_by_employer", False),
        ("months_unpaid", 3),
    ):
        response = client.post(
            f"/api/sessions/{session_id}/answers",
            json={"fact": fact, "value": value},
        )
        assert response.status_code == 200

    confirmed_payslip = client.post(
        f"/api/sessions/{session_id}/documents",
        data={"corrections": '{"total_earnings": 52000}'},
    )
    assert confirmed_payslip.status_code == 200

    submitted = client.post(
        f"/api/sessions/{session_id}/submit",
        json={"issue_type": "unpaid_epf_etf"},
    )

    assert submitted.status_code == 200
    case = submitted.json()["case"]
    assert case["verdict"] == {
        "result": "supported",
        "rule_ids": [
            "epf.employer.rate",
            "epf.employee.rate",
            "etf.employer.rate",
        ],
    }
    assert case["calculation"] == {"claimed": None, "computed": 11960.0, "gap": 11960.0}
    assert case["desk"] == "contributions"
