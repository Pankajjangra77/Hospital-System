from __future__ import annotations

import re
from typing import Optional

# Accepts digits, spaces, hyphens, parentheses, plus signs, and dots
_PHONE_CHARS_RE = re.compile(r"^[\d\s\-\(\)\+\.]+$")
_MIN_DIGITS = 7


def normalize_phone(raw: Optional[str]) -> Optional[str]:
    """Strip surrounding whitespace; return None if input is None."""
    if raw is None:
        return None
    return raw.strip()


def is_valid_phone(raw: Optional[str]) -> bool:
    """
    Return True if the phone value is absent or follows an acceptable format.
    Accepts common formats: 1800-1234, (91) 1800-1234, +91-1800-1234, etc.
    Rejects values with letters or fewer than 7 digits.
    """
    if raw is None:
        return True
    stripped = raw.strip()
    if not stripped:
        return True  # blank treated as absent
    if not _PHONE_CHARS_RE.match(stripped):
        return False
    digit_count = sum(c.isdigit() for c in stripped)
    return digit_count >= _MIN_DIGITS
