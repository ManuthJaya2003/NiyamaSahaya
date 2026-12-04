"""Check that the Gemini key works and that the configured models exist.

Run from the repo root:  python scripts/check_gemini.py
Prints model names only. The key is never printed.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "api"))

from app.config import get_settings
from google import genai


def main() -> int:
    s = get_settings()
    if not s.gemini_api_key:
        print("GEMINI_API_KEY is not set. Copy .env.example to .env and add your key.")
        return 1

    client = genai.Client(api_key=s.gemini_api_key)
    try:
        available = {m.name.removeprefix("models/") for m in client.models.list()}
    except Exception as exc:  # noqa: BLE001 - CLI check, report any failure by type only
        print(f"Could not list models: {type(exc).__name__}")
        return 1

    print(f"Key accepted. {len(available)} models visible.")
    for label, name in (
        ("MODEL_TEXT", s.model_text),
        ("MODEL_LIVE", s.model_live),
        ("MODEL_FAST", s.model_fast),
    ):
        print(f"{label} = {name}: {'found' if name in available else 'NOT FOUND'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
