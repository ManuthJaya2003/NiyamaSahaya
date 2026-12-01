import asyncio

from app.agents.adk_triage import run_triage_adk
from app.agents.triage import STEPS, run_triage
from app.schemas.case import Evidence

from tests.test_engine import overtime_rule

FACTS = {"sector": "office", "weekly_hours": 52, "overtime_hours_month": 10}
PAYSLIP = Evidence(
    type="payslip",
    fields={"basic": 40000, "ot_paid": 0, "total_earnings": 40000},
    confirmed_by_user=True,
)


def kwargs():
    return {
        "case_id": "NS-0001",
        "language": "en",
        "facts": FACTS,
        "evidence": [PAYSLIP],
        "rules": [overtime_rule()],
        "issue_type": "unpaid_overtime",
    }


def test_adk_workflow_runs_every_step_in_order():
    result = asyncio.run(run_triage_adk(**kwargs()))
    assert [s.name for s in result.trace] == list(STEPS)


def test_adk_and_plain_chain_give_the_same_case():
    adk = asyncio.run(run_triage_adk(**kwargs())).case
    plain = run_triage(**kwargs()).case
    assert adk.model_dump() == plain.model_dump()
    assert adk.verdict.result == "supported"
    assert adk.calculation.computed == 3000.0
