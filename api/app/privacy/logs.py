"""Mask NIC and phone numbers in every log record, including exception text."""

import logging

from app.privacy.masking import mask_text, mask_value

_installed = False


def install_log_masking() -> None:
    """Wrap the record factory so no handler ever sees a raw value. Safe to call twice."""
    global _installed
    if _installed:
        return
    previous = logging.getLogRecordFactory()

    def factory(*args, **kwargs) -> logging.LogRecord:
        record = previous(*args, **kwargs)
        try:
            record.msg = mask_text(record.getMessage())
            record.args = ()
        except Exception:  # noqa: BLE001 - a bad format string must not break logging
            record.msg = mask_text(f"{record.msg!s} {mask_value(record.args)!r}")
            record.args = ()
        return record

    logging.setLogRecordFactory(factory)

    original_format_exception = logging.Formatter.formatException

    def format_exception(self, exc_info) -> str:
        return mask_text(original_format_exception(self, exc_info))

    logging.Formatter.formatException = format_exception  # type: ignore[method-assign]
    _installed = True
