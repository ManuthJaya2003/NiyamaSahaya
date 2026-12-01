"""Money calculations. Returns None when an input needed for the figure is missing."""

from app.schemas.case import Calculation as CaseCalculation
from app.schemas.rule import Calculation as RuleCalculation


def _money(value: float) -> float:
    return round(value + 1e-9, 2)


def overtime_due(
    basic: float | None, overtime_hours: float | None, calc: RuleCalculation
) -> float | None:
    if basic is None or overtime_hours is None:
        return None
    if calc.multiplier is None or calc.hours_divisor is None:
        return None
    hourly = basic / calc.hours_divisor
    return _money(hourly * calc.multiplier * overtime_hours)


def contribution_due(total_earnings: float | None, calc: RuleCalculation) -> float | None:
    if total_earnings is None or calc.rate is None:
        return None
    return _money(total_earnings * calc.rate)


def compare(computed: float | None, paid: float | None, claimed: float | None = None) -> CaseCalculation:
    """gap = computed - paid. Unknown inputs leave the gap empty."""
    gap = _money(computed - paid) if computed is not None and paid is not None else None
    return CaseCalculation(claimed=claimed, computed=computed, gap=gap)
