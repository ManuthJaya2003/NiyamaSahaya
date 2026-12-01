import pytest
from app.schemas import Case, Rule, RulePack, SessionCreate
from pydantic import ValidationError

DRAFT_RULE = {
    "id": "ot.shop_office.rate",
    "version": 1,
    "status": "draft",
    "applies_if": [
        {"fact": "sector", "op": "in", "value": ["shop", "office"]},
        {"fact": "weekly_hours", "op": "gt", "value": 45},
    ],
    "calculation": {"type": "overtime", "multiplier": 1.5},
    "required_documents": ["payslip", "attendance_record"],
    "citation": {"source_id": "shop-office-act", "clause": "TO_VERIFY", "page": None},
    "question": {
        "en": "How many hours did you work that week?",
        "si": "TO_TRANSLATE",
        "ta": "TO_TRANSLATE",
    },
    "reviewed_by": None,
}


def test_plan_example_rule_parses_as_draft():
    rule = Rule.model_validate(DRAFT_RULE)
    assert rule.status == "draft"


def test_cannot_approve_placeholder_rule():
    with pytest.raises(ValidationError):
        Rule.model_validate({**DRAFT_RULE, "status": "approved"})


def test_approved_rule_needs_reviewer_clause_and_translations():
    approved = {
        **DRAFT_RULE,
        "status": "approved",
        "reviewed_by": "member3",
        "citation": {"source_id": "shop-office-act", "clause": "s.10", "page": 7},
        "question": {"en": "q", "si": "ප්‍රශ්නය", "ta": "கேள்வி"},
    }
    assert Rule.model_validate(approved).status == "approved"


def test_approved_rule_cannot_have_empty_applies_if():
    approved = {
        **DRAFT_RULE,
        "status": "approved",
        "reviewed_by": "member3",
        "applies_if": [],
        "citation": {"source_id": "x", "clause": "s.10", "page": 7},
        "question": {"en": "q", "si": "ප්‍රශ්නය", "ta": "கேள்வி"},
    }
    with pytest.raises(ValidationError):
        Rule.model_validate(approved)


def test_overtime_requires_multiplier():
    bad = {**DRAFT_RULE, "calculation": {"type": "overtime"}}
    with pytest.raises(ValidationError):
        Rule.model_validate(bad)


def test_unknown_operator_rejected():
    bad = {**DRAFT_RULE, "applies_if": [{"fact": "x", "op": "like", "value": 1}]}
    with pytest.raises(ValidationError):
        Rule.model_validate(bad)


def test_duplicate_rule_ids_rejected():
    with pytest.raises(ValidationError):
        RulePack.model_validate({"pack": "labour", "rules": [DRAFT_RULE, DRAFT_RULE]})


def test_plan_example_case_parses():
    case = Case.model_validate(
        {
            "case_id": "NS-0001",
            "language": "si",
            "issue_type": "unpaid_overtime",
            "facts": {"sector": "office", "weekly_hours": 52},
            "evidence": [
                {
                    "type": "payslip",
                    "fields": {"basic": 45000, "ot_paid": 0},
                    "confirmed_by_user": True,
                }
            ],
            "verdict": {"result": "needs_officer", "rule_ids": ["ot.shop_office.rate"]},
            "calculation": {"claimed": None, "computed": None, "gap": None},
            "missing_documents": ["attendance_record"],
            "priority": {"score": 0, "reasons": []},
            "desk": "wages",
            "status": "new",
        }
    )
    assert case.verdict.result == "needs_officer"


def test_session_requires_consent():
    with pytest.raises(ValidationError):
        SessionCreate(language="en", consent=False)
