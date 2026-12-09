"""Validate and store answers from the typed form or the voice model's record_answer call.

Voice output is untrusted: only whitelisted facts are accepted and every value is
type-checked, so a mis-heard or injected answer cannot write arbitrary data.
"""

import math
import re
from typing import Any

from app.privacy.masking import contains_sensitive, mask_text
from app.schemas.rule import Question, Rule
from app.schemas.session import NextQuestion

# fact name -> value kind
FACT_KINDS: dict[str, str] = {
    "sector": "text",
    "weekly_hours": "number",
    "overtime_hours_month": "number",
    "claimed_amount": "number",
    "months_unpaid": "number",
    "contribution_paid_amount": "number",
    "epf_paid_by_employer": "bool",
    "etf_paid_by_employer": "bool",
    "issue_summary": "long_text",
}

_TRUE = {"true", "yes", "y", "1"}
_FALSE = {"false", "no", "n", "0"}
_NUMBER = re.compile(r"-?\d[\d,]*(?:\.\d+)?")
MAX_TEXT = 40


class AnswerError(ValueError):
    """The answer was rejected. The message is safe to show or speak."""


def coerce(fact: str, value: Any) -> Any:
    kind = FACT_KINDS.get(fact)
    if kind is None:
        raise AnswerError(f"unknown fact: {fact}")

    if kind == "bool":
        if isinstance(value, bool):
            return value
        text = str(value).strip().lower()
        if text in _TRUE:
            return True
        if text in _FALSE:
            return False
        raise AnswerError(f"{fact} needs a yes or no answer")

    if kind == "long_text":
        if not isinstance(value, str):
            raise AnswerError(f"{fact} needs a text description")
        text = value.strip()
        if not text or len(text) > 500:
            raise AnswerError(f"{fact} must be between 1 and 500 characters")
        # Never store a NIC or phone number a worker typed into free text.
        return mask_text(text)

    if kind == "number":
        if isinstance(value, bool):
            raise AnswerError(f"{fact} needs a number")
        if isinstance(value, (int, float)):
            number = float(value)
        else:
            tokens = _NUMBER.findall(str(value))
            if len(tokens) != 1:
                raise AnswerError(f"{fact} needs a single number")
            number = float(tokens[0].replace(",", ""))
        if not math.isfinite(number) or number < 0:
            raise AnswerError(f"{fact} cannot be negative")
        if fact == "months_unpaid" and not number.is_integer():
            raise AnswerError(f"{fact} must be a whole number")
        return number

    text = str(value).strip().lower()
    if (
        not text
        or len(text) > MAX_TEXT
        or not re.fullmatch(r"[a-z0-9_ \-]+", text)
        or contains_sensitive(text)
    ):
        raise AnswerError(f"{fact} has an invalid value")
    return text.replace(" ", "_")


def record_answer(facts: dict[str, Any], fact: str, value: Any) -> dict[str, Any]:
    """Return a new facts dict with the validated answer. Raises AnswerError."""
    return {**facts, fact: coerce(fact, value)}


def next_question(
    facts: dict[str, Any],
    rules: list[Rule],
    extra_questions: list[Question] | None = None,
) -> NextQuestion:
    """First unanswered question from approved rules (then any extras)."""
    candidates: list[tuple[str | None, Question]] = [
        (r.id, r.question) for r in rules if r.status == "approved"
    ] + [(None, q) for q in (extra_questions or [])]

    asked: set[str] = set()
    for rule_id, question in candidates:
        fact = question.fact
        if not fact or fact in asked:
            continue
        asked.add(fact)
        if fact not in facts:
            return NextQuestion(rule_id=rule_id, fact=fact, question=question)
    return NextQuestion(done=True)


# Function declaration for the Live API session (used by the web app's token setup).
RECORD_ANSWER_DECLARATION = {
    "name": "record_answer",
    "description": (
        "Save one fact the worker has stated. Call it only for something the worker "
        "actually said. Do not guess."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "fact": {"type": "string", "enum": sorted(FACT_KINDS)},
            "value": {"type": "string", "description": "The worker's answer as a number, yes/no or short word."},
        },
        "required": ["fact", "value"],
    },
}
