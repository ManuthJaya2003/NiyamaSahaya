"""Request and response bodies for the HTTP API."""

from typing import Any

from pydantic import BaseModel, field_validator

from .case import Case, Language, OfficerAction
from .rule import Question


class SessionCreate(BaseModel):
    language: Language
    consent: bool

    @field_validator("consent")
    @classmethod
    def _consent_required(cls, v: bool) -> bool:
        if not v:
            raise ValueError("consent is required to start a session")
        return v


class SessionOut(BaseModel):
    session_id: str
    language: Language


class AnswerIn(BaseModel):
    fact: str
    value: Any


class NextQuestion(BaseModel):
    rule_id: str | None = None
    fact: str | None = None
    question: Question | None = None
    done: bool = False


class ExtractedField(BaseModel):
    name: str
    value: float | int | str | None
    confidence: float
    needs_review: bool = False


class DocumentExtraction(BaseModel):
    document_type: str
    fields: list[ExtractedField]


class LiveTokenOut(BaseModel):
    token: str
    expires_at: str


class SubmitOut(BaseModel):
    case: Case


class CasePatch(OfficerAction):
    pass
