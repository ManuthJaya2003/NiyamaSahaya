"""Mask NIC and phone numbers in every formatted log line, including exception text.

Masking happens on the final string, after formatting. The log record itself is not
changed, because other formatters (for example uvicorn's access log) read its fields.
"""

import logging

from app.privacy.masking import mask_text

_installed = False


def install_log_masking() -> None:
    """Patch Formatter.format so every handler emits masked text. Safe to call twice."""
    global _installed
    if _installed:
        return
    original_format = logging.Formatter.format

    def format_masked(self: logging.Formatter, record: logging.LogRecord) -> str:
        return mask_text(original_format(self, record))

    logging.Formatter.format = format_masked  # type: ignore[method-assign]
    _installed = True
