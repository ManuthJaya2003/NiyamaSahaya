"""Time payslip extraction on a given model. Usage: python scripts/extraction_benchmark.py <model>"""

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "api"))

from app.agents.gemini_client import gemini_generate
from app.agents.payslip_extractor import extract_payslip

image = Path("docs/samples/sample-payslip.png").read_bytes()
start = time.perf_counter()
try:
    result = extract_payslip(image, "image/png", gemini_generate())
    filled = sum(1 for f in result.fields if f.value is not None)
    print(f"model OK: {filled}/8 fields in {time.perf_counter() - start:.1f}s")
except Exception as exc:  # noqa: BLE001
    print(f"{type(exc).__name__}: {exc}")
