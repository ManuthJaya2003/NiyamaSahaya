import json

from app.agents.explainer import build_explanation, numbers_are_grounded
from app.agents.triage import classify_issue, run_triage
from app.schemas import Rule
from app.schemas.case import Evidence

from tests.test_engine import overtime_rule


def epf_rule() -> Rule:
    return Rule.model_validate(
        {
            "id": "epf.employer.rate",
            "version": 1,
            "status": "approved",
            "scope": [],
            "applies_if": [{"fact": "epf_paid_by_employer", "op": "eq", "value": False}],
            "calculation": {"type": "epf_employer", "rate": 0.12},
            "required_documents": ["payslip"],
            "citation": {"source_id": "epf-act", "clause": "s.1", "page": 1},
            "question": {"en": "q", "si": "q", "ta": "q"},
            "reviewed_by": "tester",
        }
    )


def payslip(confirmed=True, **fields) -> Evidence:
    base = {"basic": 40000, "ot_paid": 0, "total_earnings": 50000}
    return Evidence(type="payslip", fields={**base, **fields}, confirmed_by_user=confirmed)


def triage(facts, evidence, rules, **kw):
    return run_triage(
        case_id="NS-0001", language="en", facts=facts, evidence=evidence, rules=rules, **kw
    )


OT_FACTS = {"sector": "office", "weekly_hours": 52, "overtime_hours_month": 10}


def test_overtime_supported_with_checked_amount():
    r = triage(OT_FACTS, [payslip()], [overtime_rule()], issue_type="unpaid_overtime")
    case = r.case
    assert case.verdict.result == "supported"
    assert case.calculation.computed == 3000.0  # 40000/200 * 1.5 * 10
    assert case.calculation.gap == 3000.0
    assert case.desk == "wages"
    assert case.missing_documents == ["attendance_record"]
    assert case.priority.score > 0


def test_unconfirmed_payslip_is_not_used():
    r = triage(OT_FACTS, [payslip(confirmed=False)], [overtime_rule()], issue_type="unpaid_overtime")
    assert r.case.calculation.computed is None
    assert r.case.verdict.result == "needs_officer"
    assert any(s.name == "downgrade" for s in r.trace)


def test_no_payslip_goes_to_officer():
    r = triage(OT_FACTS, [], [overtime_rule()], issue_type="unpaid_overtime")
    assert r.case.verdict.result == "needs_officer"
    assert "payslip" in r.case.missing_documents


def test_missing_divisor_goes_to_officer():
    rule = overtime_rule(calculation={"type": "overtime", "multiplier": 1.5})
    r = triage(OT_FACTS, [payslip()], [rule], issue_type="unpaid_overtime")
    assert r.case.verdict.result == "needs_officer"


def test_not_supported_is_not_downgraded():
    facts = {"sector": "office", "weekly_hours": 40, "overtime_hours_month": 0}
    r = triage(facts, [payslip()], [overtime_rule()], issue_type="unpaid_overtime")
    assert r.case.verdict.result == "not_supported"


def test_unknown_sector_needs_officer():
    facts = {**OT_FACTS, "sector": "tea_estate"}
    r = triage(facts, [payslip()], [overtime_rule()], issue_type="unpaid_overtime")
    assert r.case.verdict.result == "needs_officer"


def test_epf_gap_defaults_to_nothing_paid():
    facts = {"epf_paid_by_employer": False}
    r = triage(facts, [payslip()], [epf_rule()], issue_type="unpaid_epf_etf")
    assert r.case.verdict.result == "supported"
    assert r.case.calculation.computed == 6000.0  # 12% of 50000
    assert r.case.calculation.gap == 6000.0
    assert r.case.desk == "contributions"


def test_termination_goes_to_officer_with_no_verdict():
    r = triage({}, [], [overtime_rule()], issue_type="wrongful_termination")
    assert r.case.verdict.result == "needs_officer"
    assert r.case.desk == "termination"


def test_classify_uses_model_label():
    r = triage(
        {}, [], [], complaint_text="They never paid my overtime",
        generate_text=lambda p: "unpaid_overtime",
    )
    assert r.case.issue_type == "unpaid_overtime"
    assert r.trace[0].by == "gemini"


def test_classify_rejects_unexpected_output():
    assert classify_issue("x", lambda p: "I think it's overtime!") == "unknown"
    assert classify_issue("x", lambda p: "Unpaid_Overtime\n") == "unpaid_overtime"


def test_classify_reads_the_json_label():
    assert (
        classify_issue("x", lambda p: '{"label": "unpaid_epf_etf"}') == "unpaid_epf_etf"
    )
    assert (
        classify_issue("x", lambda p: '```json\n{"label": "wrongful_termination"}\n```')
        == "wrongful_termination"
    )


def test_classify_rejects_json_with_a_bad_label():
    assert classify_issue("x", lambda p: '{"label": "pay me now"}') == "unknown"
    assert classify_issue("x", lambda p: '{"kind": "unpaid_overtime"}') == "unknown"


def test_classify_survives_model_failure():
    def boom(p):
        raise RuntimeError("down")

    assert classify_issue("x", boom) == "unknown"


def test_no_text_or_model_means_unknown():
    r = triage({}, [], [])
    assert r.case.issue_type == "unknown"
    assert r.case.verdict.result == "needs_officer"


def test_trace_lists_steps_in_order():
    r = triage(OT_FACTS, [payslip()], [overtime_rule()], issue_type="unpaid_overtime")
    assert [s.name for s in r.trace] == [
        "classify", "evaluate", "calculate", "documents", "priority", "explain",
    ]


def test_on_step_callback_is_called():
    seen = []
    triage(OT_FACTS, [payslip()], [overtime_rule()], issue_type="unpaid_overtime", on_step=seen.append)
    assert len(seen) == 6


def test_explanation_template_used_without_model():
    r = triage(OT_FACTS, [payslip()], [overtime_rule()], issue_type="unpaid_overtime")
    assert "guidance" in r.case.explanation
    assert "3000.00" in r.case.explanation


def test_explanation_accepts_grounded_model_text():
    text = "Your claim looks supported. The amount due is 3000.00. An officer decides."
    r = triage(OT_FACTS, [payslip()], [overtime_rule()], issue_type="unpaid_overtime",
               generate_text=lambda p: text)
    assert r.case.explanation == text


def test_explanation_rejects_invented_number():
    r = triage(OT_FACTS, [payslip()], [overtime_rule()], issue_type="unpaid_overtime",
               generate_text=lambda p: "You are owed 99999.00 rupees.")
    assert "99999" not in r.case.explanation
    assert "guidance" in r.case.explanation


def test_explanation_reads_the_json_reply():
    reply = json.dumps(
        {"explanation": "Your claim looks supported. The amount due is 3000.00."}
    )
    r = triage(OT_FACTS, [payslip()], [overtime_rule()], issue_type="unpaid_overtime",
               generate_text=lambda p: reply)
    assert r.case.explanation == "Your claim looks supported. The amount due is 3000.00."
    assert r.trace[-1].by == "gemini"


def test_explanation_json_with_invented_number_falls_back():
    reply = json.dumps({"explanation": "You are owed 99999.00 rupees."})
    r = triage(OT_FACTS, [payslip()], [overtime_rule()], issue_type="unpaid_overtime",
               generate_text=lambda p: reply)
    assert "99999" not in r.case.explanation
    assert "guidance" in r.case.explanation


def test_explanation_falls_back_when_model_fails():
    def boom(p):
        raise RuntimeError("down")

    r = triage(OT_FACTS, [payslip()], [overtime_rule()], issue_type="unpaid_overtime",
               generate_text=boom)
    assert "guidance" in r.case.explanation


def test_numbers_grounded_helper():
    facts = {"computed_amount": 3000.0, "cited_rules": [{"clause": "s.10(2)"}]}
    assert numbers_are_grounded("Amount 3,000.00 under s.10(2)", facts)
    assert not numbers_are_grounded("Amount 4000", facts)


def test_build_explanation_reports_source():
    case = triage(OT_FACTS, [payslip()], [overtime_rule()], issue_type="unpaid_overtime").case
    _, source = build_explanation(case, [overtime_rule()], None)
    assert source == "template"
