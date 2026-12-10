"""Deterministic offline issue classifier for the demo evaluation.

CI has no API key, so the eval cannot depend on a model. classify_issue() from
app.agents.triage calls a GenerateText callable with a formatted prompt; this
module provides that callable as a keyword baseline: it extracts the worker's
complaint from the prompt and picks the issue type with the most keyword hits.
Ties or no hits classify as "unknown".
"""

from __future__ import annotations

COMPLAINT_MARKER = "Complaint: "

KEYWORDS: dict[str, tuple[str, ...]] = {
    "unpaid_overtime": ("overtime", "extra hours", "after-hours", "hours a week"),
    "unpaid_epf_etf": ("epf", "etf", "contribution", "pf fund"),
    "wrongful_termination": ("terminated", "fired", "dismissed", "sacked"),
}


def complaint_from_prompt(prompt: str) -> str:
    """Pull the worker's text out of triage.CLASSIFY_PROMPT."""
    return prompt.rsplit(COMPLAINT_MARKER, 1)[-1].strip().lower()


def classify_complaint(text: str) -> str:
    """Keyword vote: unique highest score wins, otherwise unknown."""
    scores = {
        label: sum(text.count(keyword) for keyword in keywords)
        for label, keywords in KEYWORDS.items()
    }
    best = max(scores.values())
    if best == 0 or list(scores.values()).count(best) > 1:
        return "unknown"
    return max(scores, key=scores.get)


def baseline_generate(prompt: str) -> str:
    """Drop-in GenerateText stand-in: no network, fully deterministic."""
    return classify_complaint(complaint_from_prompt(prompt))
