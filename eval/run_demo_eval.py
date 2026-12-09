"""Replay deterministic smoke cases against the explicitly unverified demo rules."""

from __future__ import annotations

import argparse
import json
import math
import os
import sys
import time
from pathlib import Path
from typing import Any

os.environ["PYTHON_DOTENV_DISABLED"] = "1"

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "api"))

from app.agents.triage import run_triage
from app.engine.loader import load_pack
from app.schemas.case import Evidence

DEFAULT_CASES = ROOT / "eval" / "demo_cases.json"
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
}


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


def evaluate(cases_path: Path) -> dict[str, Any]:
    cases = _read_cases(cases_path)
    rules = load_pack("labour", include_demo=True)
    if not rules or any("DEMO" not in rule.citation.source_id.upper() for rule in rules):
        raise ValueError("Expected explicitly labelled DEMO rules; refusing to run")

    results = []
    checks_passed = 0
    checks_failed = 0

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

        results.append(
            {
                "id": case_data["id"],
                "passed": all(check["passed"] for check in checks),
                "duration_ms": duration_ms,
                "checks": checks,
            }
        )

    passed_cases = sum(result["passed"] for result in results)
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
        "results": results,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cases", type=Path, default=DEFAULT_CASES)
    args = parser.parse_args(argv)

    try:
        report = evaluate(args.cases)
    except (ValueError, TypeError) as exc:
        print(f"Demo evaluation failed: {exc}", file=sys.stderr)
        return 2

    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["cases_failed"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
