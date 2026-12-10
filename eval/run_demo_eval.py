"""Replay deterministic smoke cases against the explicitly unverified demo rules."""

from __future__ import annotations

import argparse
import json
import math
import os
import statistics
import sys
import time
from pathlib import Path
from typing import Any

os.environ["PYTHON_DOTENV_DISABLED"] = "1"

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "api"))
sys.path.insert(0, str(ROOT / "eval"))

from app.agents.triage import classify_issue, run_triage  # noqa: E402
from app.engine.answers import AnswerError, record_answer  # noqa: E402
from app.engine.loader import load_pack  # noqa: E402
from app.schemas.case import Evidence  # noqa: E402
from classifier import baseline_generate  # noqa: E402

DEFAULT_CASES = ROOT / "eval" / "demo_cases.json"
DEFAULT_OUT = ROOT / "eval" / "results.json"
RULE_TYPES_BY_ISSUE = {
    "unpaid_overtime": {"overtime"},
    "unpaid_epf_etf": {"epf_employer", "epf_employee", "etf_employer"},
}
EXPECTED_FIELDS = {
    "verdict",
    "rule_ids",
    "computed",
    "gap",
    "desk",
    "missing_documents",
    "clause",
}
CONTRIBUTION_TYPES = {"epf_employer", "epf_employee", "etf_employer"}
# Payslip fields triage._calculate actually reads for each cited rule type.
CONSUMED_FIELDS = {
    "overtime": ("basic", "ot_paid"),
    "contributions": ("total_earnings",),
}
# Non-whitelisted facts the voice path must refuse (record_answer -> AnswerError).
INTRUSIONS = (("nic", "981234567V"), ("phone", "0711223344"), ("name", "Kamal Perera"))


def _read_cases(path: Path) -> list[dict[str, Any]]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"Could not read case file {path}: {exc}") from exc

    if not isinstance(data, dict) or data.get("evaluation_type") != "demo-only-smoke-checks":
        raise ValueError("Case file must declare evaluation_type=demo-only-smoke-checks")
    cases = data.get("cases")
    if not isinstance(cases, list) or not cases:
        raise ValueError("Case file must contain at least one case")

    seen_ids: set[str] = set()
    for case in cases:
        if not isinstance(case, dict):
            raise TypeError("Every case must be a JSON object")
        case_id = case.get("id")
        if not isinstance(case_id, str) or not case_id.strip() or case_id in seen_ids:
            raise ValueError("Every case must have a unique, non-empty id")
        seen_ids.add(case_id)
        if case.get("issue_type") not in RULE_TYPES_BY_ISSUE:
            raise ValueError(f"{case_id}: unsupported issue_type")
        if not isinstance(case.get("facts"), dict):
            raise TypeError(f"{case_id}: facts must be a JSON object")
        if not isinstance(case.get("evidence", []), list):
            raise TypeError(f"{case_id}: evidence must be a JSON array")
        expected = case.get("expected")
        if not isinstance(expected, dict):
            raise TypeError(f"{case_id}: expected must be a JSON object")
        if not expected:
            raise ValueError(f"{case_id}: expected must be a non-empty JSON object")
        unexpected = set(expected) - EXPECTED_FIELDS
        if unexpected:
            raise ValueError(f"{case_id}: unsupported expected fields: {sorted(unexpected)}")

    return cases


def _matches(expected: Any, actual: Any, field: str) -> bool:
    if field in {"computed", "gap"} and isinstance(expected, (int, float)):
        return isinstance(actual, (int, float)) and math.isclose(
            float(expected), float(actual), rel_tol=0, abs_tol=0.01
        )
    return expected == actual


def _issue_classifier() -> tuple[Any, str]:
    """(GenerateText callable for classify_issue, honest method description)."""
    if os.environ.get("GEMINI_API_KEY"):
        from app.agents.gemini_client import gemini_text

        return gemini_text(), (
            "classify_issue with the Gemini model (GEMINI_API_KEY is set; "
            "not deterministic offline)"
        )
    return baseline_generate, (
        "classify_issue with the deterministic keyword baseline in eval/classifier.py "
        "(offline, no API key)"
    )


def _rate(matched: int, total: int) -> float | None:
    """Share of matched items rounded to 4 dp; None when nothing was measurable."""
    return round(matched / total, 4) if total else None


def _confirmed_fixture_payslip(evidence: list[dict[str, Any]]) -> dict[str, Any] | None:
    for item in evidence:
        if item.get("type") == "payslip" and item.get("confirmed_by_user"):
            fields = item.get("fields")
            return fields if isinstance(fields, dict) else None
    return None


def _confirmed_engine_payslip(evidence: list[Evidence]) -> dict[str, Any] | None:
    for item in evidence:
        if item.type == "payslip" and item.confirmed_by_user:
            return item.fields
    return None


def _actual_clauses(case: Any) -> list[str]:
    """Sorted, deduplicated clause strings triage cited for this case."""
    return sorted({citation.clause for citation in case.citations})


def _consumed_payslip_fields(case: Any, rules: list[Any]) -> list[str]:
    """Exactly the payslip fields triage._calculate reads for the cited rules."""
    cited = {rule.calculation.type for rule in rules if rule.id in case.verdict.rule_ids}
    if "overtime" in cited:
        return list(CONSUMED_FIELDS["overtime"])
    if cited & CONTRIBUTION_TYPES:
        return list(CONSUMED_FIELDS["contributions"])
    return []


def _replay_voice(facts: dict[str, Any]) -> tuple[int, int, int, int]:
    """Replay facts through record_answer (the voice path) from an empty dict.

    Returns (whitelisted accepted, whitelisted attempted,
    intrusions rejected, intrusions attempted).
    """
    recorded: dict[str, Any] = {}
    accepted = attempted = rejected = 0
    for fact, value in facts.items():
        attempted += 1
        try:
            recorded = record_answer(recorded, fact, value)
            accepted += 1
        except AnswerError:
            pass
    for fact, value in INTRUSIONS:
        try:
            record_answer(recorded, fact, value)
        except AnswerError:
            rejected += 1
    return accepted, attempted, rejected, len(INTRUSIONS)


def evaluate(cases_path: Path) -> dict[str, Any]:
    cases = _read_cases(cases_path)
    rules = load_pack("labour", include_demo=True)
    if not rules or any("DEMO" not in rule.citation.source_id.upper() for rule in rules):
        raise ValueError("Expected explicitly labelled DEMO rules; refusing to run")

    generate_text, classifier_method = _issue_classifier()

    results = []
    checks_passed = 0
    checks_failed = 0
    verdict_matched = clause_matched = issue_matched = desk_matched = 0
    payslip_fields_matched = payslip_fields_checked = payslip_cases = 0
    voice_accepted = voice_attempted = intrusions_rejected = intrusions_attempted = 0

    for case_data in cases:
        expected = case_data["expected"]
        allowed_types = RULE_TYPES_BY_ISSUE[case_data["issue_type"]]
        relevant_rules = [rule for rule in rules if rule.calculation.type in allowed_types]
        evidence = [Evidence.model_validate(item) for item in case_data.get("evidence", [])]

        started = time.perf_counter()
        case = run_triage(
            case_id=case_data["id"],
            language=case_data.get("language", "en"),
            facts=case_data["facts"],
            evidence=evidence,
            rules=relevant_rules,
            issue_type=case_data["issue_type"],
        ).case
        duration_ms = round((time.perf_counter() - started) * 1000, 3)

        actual = {
            "verdict": case.verdict.result,
            "rule_ids": case.verdict.rule_ids,
            "computed": case.calculation.computed,
            "gap": case.calculation.gap,
            "desk": case.desk,
            "missing_documents": case.missing_documents,
            "clause": _actual_clauses(case),
        }
        checks = []
        for field, expected_value in expected.items():
            passed = _matches(expected_value, actual[field], field)
            checks.append(
                {
                    "field": field,
                    "passed": passed,
                    "expected": expected_value,
                    "actual": actual[field],
                }
            )
            if passed:
                checks_passed += 1
            else:
                checks_failed += 1

        # Spec measures, kept out of the per-case checks above.
        verdict_matched += expected.get("verdict") == actual["verdict"]
        clause_matched += expected.get("clause") == _actual_clauses(case)
        desk_matched += expected.get("desk") == actual["desk"]
        predicted = classify_issue(case_data.get("complaint") or "", generate_text)
        issue_matched += predicted == case_data["issue_type"]

        fixture_payslip = _confirmed_fixture_payslip(case_data.get("evidence", []))
        if fixture_payslip is not None:
            payslip_cases += 1
            engine_payslip = _confirmed_engine_payslip(case.evidence)
            for field in _consumed_payslip_fields(case, rules):
                payslip_fields_checked += 1
                engine_value = (engine_payslip or {}).get(field)
                if engine_value is not None and engine_value == fixture_payslip.get(field):
                    payslip_fields_matched += 1

        accepted, attempted, rejected, intrusion_total = _replay_voice(case_data["facts"])
        voice_accepted += accepted
        voice_attempted += attempted
        intrusions_rejected += rejected
        intrusions_attempted += intrusion_total

        results.append(
            {
                "id": case_data["id"],
                "passed": all(check["passed"] for check in checks),
                "duration_ms": duration_ms,
                "checks": checks,
            }
        )

    passed_cases = sum(result["passed"] for result in results)
    durations = [result["duration_ms"] for result in results]
    total_cases = len(results)
    metrics = {
        "verdict_accuracy": {
            "value": _rate(verdict_matched, total_cases),
            "method": "share of cases whose triage verdict equals expected.verdict",
            "correct": verdict_matched,
            "total": total_cases,
        },
        "clause_accuracy": {
            "value": _rate(clause_matched, total_cases),
            "method": (
                "share of cases whose citation clauses (sorted, deduplicated, read from "
                "case.citations) equal expected.clause, authored from the DEMO rule pack "
                "citation for the expected rule_ids"
            ),
            "correct": clause_matched,
            "total": total_cases,
        },
        "issue_accuracy": {
            "value": _rate(issue_matched, total_cases),
            "method": (
                "share of cases where the classified complaint issue type equals the "
                f"case's issue_type; ran {classifier_method}"
            ),
            "correct": issue_matched,
            "total": total_cases,
        },
        "desk_accuracy": {
            "value": _rate(desk_matched, total_cases),
            "method": "share of cases whose desk equals expected.desk",
            "correct": desk_matched,
            "total": total_cases,
        },
        "payslip_field_accuracy": {
            "value": _rate(payslip_fields_matched, payslip_fields_checked),
            "method": (
                "engine-consumed payslip fields vs confirmed evidence (model extraction "
                "accuracy is not measured offline); a field counts only when the engine's "
                "evidence carries a non-null value equal to the fixture's confirmed value"
            ),
            "fields_matched": payslip_fields_matched,
            "fields_checked": payslip_fields_checked,
            "cases_with_confirmed_payslip": payslip_cases,
        },
        "voice_facts_captured": {
            "value": _rate(
                voice_accepted + intrusions_rejected,
                voice_attempted + intrusions_attempted,
            ),
            "method": (
                "record_answer replay from an empty dict accepted "
                f"{voice_accepted}/{voice_attempted} whitelisted facts and rejected "
                f"{intrusions_rejected}/{intrusions_attempted} non-whitelisted intrusions "
                "(nic, phone, name) with AnswerError"
            ),
            "facts_accepted": voice_accepted,
            "facts_attempted": voice_attempted,
            "intrusions_rejected": intrusions_rejected,
            "intrusions_attempted": intrusions_attempted,
        },
        "minutes_per_case": {
            "value": round(statistics.mean(durations) / 60_000, 6),
            "method": (
                "mean of the per-case duration_ms collected around run_triage, converted "
                "to minutes and rounded to 6 decimal places (these cases run in "
                "sub-millisecond time, so 4 dp would report 0); median and total in "
                "sibling keys"
            ),
            "median_minutes": round(statistics.median(durations) / 60_000, 6),
            "total_minutes": round(sum(durations) / 60_000, 6),
        },
    }
    return {
        "evaluation_type": "demo-only-smoke-checks",
        "notice": (
            "These checks only verify consistency with unverified demo rules. "
            "They are not legal validation or evidence of real-world accuracy."
        ),
        "ruleset": "rules/demo/labour/demo.json",
        "cases_total": len(results),
        "cases_passed": passed_cases,
        "cases_failed": len(results) - passed_cases,
        "checks_passed": checks_passed,
        "checks_failed": checks_failed,
        "metrics": metrics,
        "results": results,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cases", type=Path, default=DEFAULT_CASES)
    parser.add_argument(
        "--out",
        type=Path,
        default=DEFAULT_OUT,
        help="write the full report to this path as pretty JSON (default eval/results.json)",
    )
    args = parser.parse_args(argv)

    try:
        report = evaluate(args.cases)
    except (ValueError, TypeError) as exc:
        print(f"Demo evaluation failed: {exc}", file=sys.stderr)
        return 2

    payload = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
    print(payload, end="")
    try:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(payload, encoding="utf-8")
    except OSError as exc:
        print(f"Demo evaluation could not write {args.out}: {exc}", file=sys.stderr)
        return 2
    return 0 if report["cases_failed"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
