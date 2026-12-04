"""Diagnostic: run payslip extraction on the sample image and print the error code."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "api"))

from app.agents.gemini_client import gemini_generate
from app.agents.payslip_extractor import extract_payslip

image = Path("docs/samples/sample-payslip.png").read_bytes()
try:
    result = extract_payslip(image, "image/png", gemini_generate())
    for field in result.fields:
        print(f"{field.name}: {field.value} (conf {field.confidence})")
except Exception as exc:  # noqa: BLE001
    print(f"{type(exc).__name__}: {exc}")
