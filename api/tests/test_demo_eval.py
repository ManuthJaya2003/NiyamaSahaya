import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RUNNER = ROOT / "eval" / "run_demo_eval.py"
CASES = ROOT / "eval" / "demo_cases.json"

SEVEN_MEASURES = (
    "verdict_accuracy",
    "clause_accuracy",
    "issue_accuracy",
    "desk_accuracy",
    "payslip_field_accuracy",
    "voice_facts_captured",
    "minutes_per_case",
)


def run_evaluation(case_file: Path, out: Path) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    env["PYTHON_DOTENV_DISABLED"] = "1"
    return subprocess.run(
        [sys.executable, str(RUNNER), "--cases", str(case_file), "--out", str(out)],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )


def test_demo_evaluation_reports_only_demo_smoke_checks(tmp_path):
    out = tmp_path / "results.json"
    result = run_evaluation(CASES, out)

    assert result.returncode == 0, result.stderr
    report = json.loads(result.stdout)
    assert report["evaluation_type"] == "demo-only-smoke-checks"
    assert report["cases_total"] == 30
    assert report["cases_passed"] == 30
    assert report["checks_failed"] == 0
    assert "not legal validation" in report["notice"]

    # The full report is written to --out without polluting stdout, and stdout
    # stays pure JSON.
    assert out.exists()
    assert json.loads(out.read_text(encoding="utf-8")) == report

    # All seven spec measures are reported with a value and an honest method.
    metrics = report["metrics"]
    assert tuple(metrics) == SEVEN_MEASURES
    for name, metric in metrics.items():
        assert isinstance(metric["value"], (int, float)), name
        assert isinstance(metric["method"], str) and metric["method"], name
    assert metrics["verdict_accuracy"]["value"] == 1.0
    assert metrics["clause_accuracy"]["value"] == 1.0
    assert metrics["desk_accuracy"]["value"] == 1.0
    assert metrics["payslip_field_accuracy"]["value"] == 1.0
    assert metrics["voice_facts_captured"]["value"] == 1.0
    # issue_accuracy depends on the classifier that ran (model when a key is
    # set, keyword baseline offline), so only the range is guaranteed here.
    assert 0.0 <= metrics["issue_accuracy"]["value"] <= 1.0
    assert metrics["minutes_per_case"]["value"] > 0


def test_demo_evaluation_returns_failure_for_a_mismatched_expectation(tmp_path):
    data = json.loads(CASES.read_text(encoding="utf-8"))
    data["cases"][0]["expected"]["verdict"] = "not_supported"
    case_file = tmp_path / "mismatch.json"
    case_file.write_text(json.dumps(data), encoding="utf-8")

    result = run_evaluation(case_file, tmp_path / "results.json")

    assert result.returncode == 1
    report = json.loads(result.stdout)
    assert report["cases_failed"] == 1
    assert report["checks_failed"] == 1
