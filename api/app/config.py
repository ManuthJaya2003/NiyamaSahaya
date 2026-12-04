"""Settings read from the environment. The repo-root .env is loaded if present."""

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

try:  # Use the OS certificate store so networks that inspect HTTPS still verify.
    import truststore

    truststore.inject_into_ssl()
except ImportError:
    pass

ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / ".env")


@dataclass(frozen=True)
class Settings:
    gemini_api_key: str | None
    model_text: str
    model_live: str
    model_text_fallback: str
    model_vision: str
    store: str
    google_cloud_project: str | None

    def __repr__(self) -> str:  # never print the key
        return f"Settings(model_text={self.model_text!r}, model_live={self.model_live!r}, model_vision={self.model_vision!r}, store={self.store!r})"


def get_settings() -> Settings:
    return Settings(
        gemini_api_key=os.getenv("GEMINI_API_KEY") or None,
        model_text=os.getenv("MODEL_TEXT", "gemini-3.8-flash"),
        model_live=os.getenv("MODEL_LIVE", "gemini-3.8-live"),
        model_text_fallback=os.getenv("MODEL_TEXT_FALLBACK", "gemini-3.6-flash"),
        model_vision=os.getenv("MODEL_VISION", "gemini-3.5-flash-lite"),
        store=os.getenv("STORE", "sqlite"),
        google_cloud_project=os.getenv("GOOGLE_CLOUD_PROJECT") or None,
    )
