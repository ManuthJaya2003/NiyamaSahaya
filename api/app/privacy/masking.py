"""Mask Sri Lankan NIC and phone numbers.

Only the last two characters are kept. This hides the value from logs and lists;
it does not hide data inside audio or images sent to a model, so demos must use
invented data.
"""

import re
from typing import Any

# Old NIC: 9 digits then V or X. New NIC: 12 digits.
_NIC = re.compile(r"(?<!\d)(?:\d{9}[VvXx]|\d{12}(?!\d))")

# Mobile and landline: 0 or +94 / 0094 / 94 then 9 digits, optional spaces or dashes.
_PHONE = re.compile(
    r"(?<![\d+])(?:\+94|0094|94|0)[ \-]?(?:\d[ \-]?){8}\d(?!\d)"
)

KEEP = 2


def _mask_match(match: re.Match[str]) -> str:
    raw = re.sub(r"[ \-]", "", match.group(0))
    return "*" * max(len(raw) - KEEP, 0) + raw[-KEEP:]


def mask_text(text: str) -> str:
    """Mask every NIC and phone number found in free text."""
    return _PHONE.sub(_mask_match, _NIC.sub(_mask_match, text))


def contains_sensitive(text: str) -> bool:
    return bool(_NIC.search(text) or _PHONE.search(text))


def mask_value(value: Any) -> Any:
    """Mask strings inside nested dicts, lists and tuples. Other types pass through."""
    if isinstance(value, str):
        return mask_text(value)
    if isinstance(value, dict):
        return {key: mask_value(item) for key, item in value.items()}
    if isinstance(value, list):
        return [mask_value(item) for item in value]
    if isinstance(value, tuple):
        return tuple(mask_value(item) for item in value)
    return value
