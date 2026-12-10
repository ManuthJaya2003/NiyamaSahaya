"""Case record contract shared by the triage pipeline, the API and the officer desk."""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

Language = Literal["en", "si", "ta"]
IssueType = Literal["unpaid_epf_etf", "unpaid_overtime", "wrongful_termination", "unknown"]
VerdictResult = Literal["supported", "not_supported", "needs_officer"]
Desk = Literal["wages", "contributions", "termination", "general"]
CaseStatus = Literal[
    "new", "accepted", "documents_requested", "rerouted", "overridden"
]


class Evidence(BaseModel):
    type: Literal["payslip", "attendance_record"]
    fields: dict[str, float | int | str | None]
    confirmed_by_user: bool = False


class Verdict(BaseModel):
    result: VerdictResult
    rule_ids: list[str] = []


class RuleCitation(BaseModel):
    rule_id: str
    source_id: str
    clause: str
    page: int | None = None


class Calculation(BaseModel):
    claimed: float | None = None
    computed: float | None = None
    gap: float | None = None


class Priority(BaseModel):
    score: int = Field(default=0, ge=0, le=100)
    reasons: list[str] = []


class OfficerAction(BaseModel):
    action: Literal["accept", "request_documents", "reroute", "override"]
    reason: str = Field(min_length=1)
    new_desk: Desk | None = None
    new_priority_score: int | None = Field(default=None, ge=0, le=100)

    @field_validator("reason")
    @classmethod
    def reason_must_not_be_blank(cls, value: str) -> str:
        reason = value.strip()
        if not reason:
            raise ValueError("Reason cannot be blank")
        return reason


class AuditEntry(OfficerAction):
    created_at: datetime | None = None


class Case(BaseModel):
    case_id: str
    language: Language
    issue_type: IssueType
    facts: dict[str, Any] = {}
    evidence: list[Evidence] = []
    verdict: Verdict
    citations: list[RuleCitation] = []
    calculation: Calculation = Calculation()
    missing_documents: list[str] = []
    priority: Priority = Priority()
    desk: Desk = "general"
    status: CaseStatus = "new"
    # Wording for the worker. Display only: code never reads it back.
    explanation: str | None = None
    audit: list[AuditEntry] = []
