"""Deterministic rule evaluation. No model output is consulted here."""

from typing import Any

from app.schemas.case import IssueType, Verdict
from app.schemas.rule import Condition, Rule

CALCULATION_FOR_ISSUE: dict[str, set[str]] = {
    "unpaid_overtime": {"overtime"},
    "unpaid_epf_etf": {"epf_employer", "epf_employee", "etf_employer"},
}

_MISSING = object()


def check_condition(cond: Condition, facts: dict[str, Any]) -> bool | None:
    """True/False, or None when the fact is missing or not comparable."""
    actual = facts.get(cond.fact, _MISSING)
    if actual is _MISSING or actual is None:
        return None
    try:
        match cond.op:
            case "eq":
                return actual == cond.value
            case "ne":
                return actual != cond.value
            case "gt":
                return actual > cond.value
            case "gte":
                return actual >= cond.value
            case "lt":
                return actual < cond.value
            case "lte":
                return actual <= cond.value
            case "in":
                return actual in cond.value
    except TypeError:
        return None
    return None


def _all(conds: list[Condition], facts: dict[str, Any]) -> bool | None:
    """False if any is False, None if any is unknown, else True."""
    results = [check_condition(c, facts) for c in conds]
    if any(r is False for r in results):
        return False
    if any(r is None for r in results):
        return None
    return True


def evaluate(issue_type: IssueType, facts: dict[str, Any], rules: list[Rule]) -> Verdict:
    """Pick a verdict from approved rules only. Anything unclear goes to an officer."""
    wanted = CALCULATION_FOR_ISSUE.get(issue_type)
    if not wanted:
        return Verdict(result="needs_officer")

    candidates = [
        r for r in rules if r.status == "approved" and r.calculation.type in wanted
    ]
    in_scope: list[Rule] = []
    for rule in candidates:
        scope = _all(rule.scope, facts)
        if scope is None:
            return Verdict(result="needs_officer", rule_ids=[rule.id])
        if scope:
            in_scope.append(rule)

    if not in_scope:
        return Verdict(result="needs_officer")

    outcomes = [(rule, _all(rule.applies_if, facts)) for rule in in_scope]
    if any(o is None for _, o in outcomes):
        return Verdict(
            result="needs_officer", rule_ids=[r.id for r, o in outcomes if o is None]
        )

    supported = [r.id for r, o in outcomes if o]
    if supported:
        return Verdict(result="supported", rule_ids=supported)
    return Verdict(result="not_supported", rule_ids=[r.id for r, _ in outcomes])
