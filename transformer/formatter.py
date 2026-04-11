"""
Formatting helpers (quote detection, etc.).
"""

from __future__ import annotations

import re


def paragraph_is_quote_wrapped(text: str) -> bool:
    t = (text or "").strip()
    if len(t) < 3:
        return False
    openers = ('"', "\u201c", "\u2018")
    closers = ('"', "\u201d", "\u2019")
    return t[0] in openers and t[-1] in closers


def strip_leading_paragraph_markers_for_heading_check(text: str) -> str:
    return re.sub(r"^\[\d+\]\s*", "", (text or "").strip())
