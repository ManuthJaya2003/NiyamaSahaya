"""Priority score, desk routing and missing-document checklist. Pure code, no model text."""

from app.schemas.case import Calculation, Desk, Evidence, IssueType, Priority, Verdict
from app.schemas.rule import Rule

DESK_FOR_ISSUE: dict[str, Desk] = {
    "unpaid_overtime": "wages",
    "unpaid_epf_etf": "contributions",
    "wrongful_termination": "termination",
    "unknown": "general",
}


def desk_for(issue_type: IssueType) -> Desk:
    return DESK_FOR_ISSUE.get(issue_type, "general")


def missing_documents(
    rule_ids: list[str], rules: list[Rule], evidence: list[Evidence]
) -> list[str]:
    """Documents required by the cited rules that the worker has not supplied."""
    have = {e.type for e in evidence}
    needed: list[str] = []
    for rule in rules:
        if rule.id not in rule_ids:
            continue
        for doc in rule.required_documents:
            if doc not in have and doc not in needed:
                needed.append(doc)
    return needed


def score(
    issue_type: IssueType,
    verdict: Verdict,
    calculation: Calculation,
    facts: dict,
) -> Priority:
    points = 0
    reasons: list[str] = []

    if issue_type == "wrongful_termination":
        points += 30
        reasons.append("Wrongful termination complaint")

    gap = calculation.gap
    if gap is not None and gap > 0:
        if gap >= 50000:
            points += 30
            reasons.append(f"Unpaid amount of {gap:.2f} is 50,000 or more")
        elif gap >= 10000:
            points += 20
            reasons.append(f"Unpaid amount of {gap:.2f} is 10,000 or more")
        else:
            points += 10
            reasons.append(f"Unpaid amount of {gap:.2f}")

    months = facts.get("months_unpaid")
    if isinstance(months, (int, float)) and months > 0:
        if months >= 3:
            points += 20
            reasons.append(f"Unpaid for {months:g} months")
        else:
            points += 10
            reasons.append(f"Unpaid for {months:g} month(s)")

    if verdict.result == "needs_officer":
        points += 10
        reasons.append("Automated check could not decide")

    return Priority(score=min(points, 100), reasons=reasons)
