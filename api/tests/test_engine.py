from app.engine.calculator import compare, contribution_due, overtime_due
from app.engine.evaluator import evaluate
from app.schemas import Rule
from app.schemas.rule import Calculation


def overtime_rule(**over) -> Rule:
    base = {
        "id": "ot.shop_office.rate",
        "version": 1,
        "status": "approved",
        "scope": [{"fact": "sector", "op": "in", "value": ["shop", "office"]}],
        "applies_if": [{"fact": "weekly_hours", "op": "gt", "value": 45}],
        "calculation": {"type": "overtime", "multiplier": 1.5, "hours_divisor": 200},
        "required_documents": ["payslip", "attendance_record"],
        "citation": {"source_id": "test", "clause": "s.1", "page": 1},
        "question": {"en": "q", "si": "q", "ta": "q"},
        "reviewed_by": "tester",
    }
    return Rule.model_validate({**base, **over})


def test_supported_when_over_threshold():
    v = evaluate("unpaid_overtime", {"sector": "office", "weekly_hours": 52}, [overtime_rule()])
    assert v.result == "supported"
    assert v.rule_ids == ["ot.shop_office.rate"]


def test_exactly_45_hours_is_not_supported():
    v = evaluate("unpaid_overtime", {"sector": "shop", "weekly_hours": 45}, [overtime_rule()])
    assert v.result == "not_supported"


def test_46_hours_is_supported():
    v = evaluate("unpaid_overtime", {"sector": "shop", "weekly_hours": 46}, [overtime_rule()])
    assert v.result == "supported"


def test_sector_without_rule_needs_officer():
    v = evaluate("unpaid_overtime", {"sector": "tea_estate", "weekly_hours": 60}, [overtime_rule()])
    assert v.result == "needs_officer"


def test_missing_fact_needs_officer():
    v = evaluate("unpaid_overtime", {"sector": "office"}, [overtime_rule()])
    assert v.result == "needs_officer"


def test_missing_scope_fact_needs_officer():
    v = evaluate("unpaid_overtime", {"weekly_hours": 60}, [overtime_rule()])
    assert v.result == "needs_officer"


def test_draft_rules_are_ignored():
    draft = overtime_rule(
        status="draft", reviewed_by=None,
        citation={"source_id": "t", "clause": "TO_VERIFY", "page": None},
    )
    v = evaluate("unpaid_overtime", {"sector": "office", "weekly_hours": 60}, [draft])
    assert v.result == "needs_officer"


def test_unknown_issue_needs_officer():
    assert evaluate("unknown", {}, [overtime_rule()]).result == "needs_officer"


def test_incomparable_value_needs_officer():
    v = evaluate("unpaid_overtime", {"sector": "office", "weekly_hours": "lots"}, [overtime_rule()])
    assert v.result == "needs_officer"


def test_overtime_amount():
    calc = overtime_rule().calculation
    # 40000 / 200 = 200 per hour, x1.5 x 10 hours
    assert overtime_due(40000, 10, calc) == 3000.0


def test_overtime_without_divisor_returns_none():
    calc = Calculation(type="overtime", multiplier=1.5)
    assert overtime_due(40000, 10, calc) is None


def test_epf_contribution_amounts():
    employer = Calculation(type="epf_employer", rate=0.12)
    employee = Calculation(type="epf_employee", rate=0.08)
    assert contribution_due(50000, employer) == 6000.0
    assert contribution_due(50000, employee) == 4000.0


def test_etf_contribution_amount():
    assert contribution_due(50000, Calculation(type="etf_employer", rate=0.03)) == 1500.0


def test_contribution_missing_input():
    assert contribution_due(None, Calculation(type="etf_employer", rate=0.03)) is None


def test_compare_gap():
    c = compare(computed=3000.0, paid=0.0, claimed=3500.0)
    assert (c.claimed, c.computed, c.gap) == (3500.0, 3000.0, 3000.0)


def test_compare_unknown_leaves_gap_empty():
    assert compare(computed=None, paid=0.0).gap is None
