from app.engine.priority import desk_for, missing_documents, score
from app.schemas.case import Calculation, Evidence, Verdict

from tests.test_engine import overtime_rule


def test_desk_routing():
    assert desk_for("unpaid_overtime") == "wages"
    assert desk_for("unpaid_epf_etf") == "contributions"
    assert desk_for("wrongful_termination") == "termination"
    assert desk_for("unknown") == "general"


def test_missing_documents_excludes_supplied():
    rule = overtime_rule()
    payslip = Evidence(type="payslip", fields={"basic": 1})
    assert missing_documents([rule.id], [rule], [payslip]) == ["attendance_record"]


def test_missing_documents_ignores_uncited_rules():
    assert missing_documents([], [overtime_rule()], []) == []


def test_score_bands_and_reasons():
    p = score(
        "unpaid_overtime",
        Verdict(result="supported", rule_ids=["x"]),
        Calculation(computed=60000, gap=60000),
        {"months_unpaid": 3},
    )
    assert p.score == 50
    assert len(p.reasons) == 2


def test_needs_officer_adds_points():
    p = score("unknown", Verdict(result="needs_officer"), Calculation(), {})
    assert p.score == 10


def test_score_is_capped_at_100():
    p = score(
        "wrongful_termination",
        Verdict(result="needs_officer"),
        Calculation(gap=99999),
        {"months_unpaid": 12},
    )
    assert p.score <= 100
