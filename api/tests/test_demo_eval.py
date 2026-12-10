import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RUNNER = ROOT / "eval" / "run_demo_eval.py"
CASES = ROOT / "eval" / "demo_cases.json"


def run_evaluation(case_file: Path) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    env["PYTHON_DOTENV_DISABLED"] = "1"
    return subprocess.run(
        [sys.executable, str(RUNNER), "--cases", str(case_file)],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )


def test_demo_evaluation_reports_only_demo_smoke_checks():
    result = run_evaluation(CASES)

    assert result.returncode == 0, result.stderr
    report = json.loads(result.stdout)
    assert report["evaluation_type"] == "demo-only-smoke-checks"
    assert report["cases_total"] == 30
    assert report["cases_passed"] == 30
    assert report["checks_failed"] == 0
    assert "not legal validation" in report["notice"]


def test_demo_evaluation_returns_failure_for_a_mismatched_expectation(tmp_path):
    data = json.loads(CASES.read_text(encoding="utf-8"))
    data["cases"][0]["expected"]["verdict"] = "not_supported"
    case_file = tmp_path / "mismatch.json"
    case_file.write_text(json.dumps(data), encoding="utf-8")

    result = run_evaluation(case_file)

    assert result.returncode == 1
    report = json.loads(result.stdout)
    assert report["cases_failed"] == 1
    assert report["checks_failed"] == 1
