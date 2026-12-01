"""Rule pack contract. An approved rule must be human-reviewed and fully cited."""

from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator

Op = Literal["eq", "ne", "gt", "gte", "lt", "lte", "in"]
RuleStatus = Literal["draft", "approved"]
CalculationType = Literal["overtime", "epf_employer", "epf_employee", "etf_employer"]
DocumentType = Literal["payslip", "attendance_record", "appointment_letter", "nic_copy"]

PLACEHOLDER_CLAUSE = "TO_VERIFY"
PLACEHOLDER_TEXT = "TO_TRANSLATE"


class Condition(BaseModel):
    fact: str
    op: Op
    value: Any


class Calculation(BaseModel):
    type: CalculationType
    multiplier: float | None = Field(default=None, gt=0)
    rate: float | None = Field(default=None, gt=0, le=1)
    # Monthly ordinary hours used to derive the hourly rate. Must be verified
    # against the Act; when absent the calculator returns no amount.
    hours_divisor: float | None = Field(default=None, gt=0)

    @model_validator(mode="after")
    def _needs_parameter(self) -> "Calculation":
        if self.type == "overtime" and self.multiplier is None:
            raise ValueError("overtime calculation requires a multiplier")
        if self.type != "overtime" and self.rate is None:
            raise ValueError(f"{self.type} calculation requires a rate")
        return self


class Citation(BaseModel):
    source_id: str
    clause: str
    page: int | None = None


class Question(BaseModel):
    # The fact this question collects, so the question flow knows where to store the answer.
    fact: str | None = None
    en: str
    si: str
    ta: str


class Rule(BaseModel):
    id: str
    version: int = Field(ge=1)
    status: RuleStatus = "draft"
    # Where the rule is authoritative (e.g. sector). Outside scope -> needs officer.
    scope: list[Condition] = []
    # Entitlement conditions. All true -> supported, any false -> not supported.
    applies_if: list[Condition]
    calculation: Calculation
    required_documents: list[DocumentType] = []
    citation: Citation
    question: Question
    reviewed_by: str | None = None

    @model_validator(mode="after")
    def _approved_rules_are_complete(self) -> "Rule":
        if self.status != "approved":
            return self
        problems = []
        if not self.applies_if:
            problems.append("applies_if must not be empty (it would support every claim)")
        if not self.reviewed_by:
            problems.append("reviewed_by is required")
        if self.citation.clause == PLACEHOLDER_CLAUSE or not self.citation.clause:
            problems.append("citation.clause must be verified")
        if PLACEHOLDER_TEXT in (self.question.si, self.question.ta):
            problems.append("question translations are still placeholders")
        if problems:
            raise ValueError("cannot approve rule: " + "; ".join(problems))
        return self


class RulePack(BaseModel):
    pack: str
    rules: list[Rule]

    @model_validator(mode="after")
    def _unique_ids(self) -> "RulePack":
        ids = [r.id for r in self.rules]
        if len(ids) != len(set(ids)):
            raise ValueError("duplicate rule ids in pack")
        return self
