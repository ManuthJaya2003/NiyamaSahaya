"""Request and response bodies for the HTTP API."""

from typing import Any

from pydantic import BaseModel, field_validator

from .case import Case, IssueType, Language, OfficerAction
from .rule import Question


class SessionCreate(BaseModel):
    language: Language
    consent: bool
    issue_type: IssueType = "unknown"

    @field_validator("consent")
    @classmethod
    def _consent_required(cls, v: bool) -> bool:
        if not v:
            raise ValueError("consent is required to start a session")
        return v


class AnswerIn(BaseModel):
    fact: str
    value: Any


class NextQuestion(BaseModel):
    rule_id: str | None = None
    fact: str | None = None
    question: Question | None = None
    done: bool = False


class SessionOut(BaseModel):
    session_id: str
    language: Language
    issue_type: IssueType
    next_question: NextQuestion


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
    model: str


class LiveTokenIn(BaseModel):
    language: Language


class SubmitOut(BaseModel):
    case: Case


class SessionSubmit(BaseModel):
    issue_type: IssueType


class VoiceFact(BaseModel):
    fact: str
    value: str | float | bool


class VoiceClipOut(BaseModel):
    transcript: str
    facts: list[VoiceFact]


class CasePatch(OfficerAction):
    pass
