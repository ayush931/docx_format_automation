"""
Lightweight regex helpers for extracting structured data from free-form guide text.
Patterns are generic (no case-specific literals).
"""

from __future__ import annotations

import re
from typing import Iterable, Iterator


def find_quoted_strings(text: str) -> list[str]:
    """Extract double-quoted fragments (ASCII or Unicode “curly” quotes)."""
    found = re.findall(r'"([^"]+)"', text)
    found += re.findall(r"\u201c([^\u201d]+)\u201d", text)
    found += re.findall(r"\u2018([^\u2019]+)\u2019", text)
    return found


def find_single_quoted_strings(text: str) -> list[str]:
    return re.findall(r"'([^']+)'", text)


def extract_cm_values(text: str) -> dict[str, float]:
    """
    Parse phrases like 'Top – 3 cm' or 'Left: 3cm' into a dict label -> cm.
    Keys are lowercased single tokens (top, bottom, left, right, gutter, header, footer).
    """
    out: dict[str, float] = {}
    # Label followed by separator and number + cm
    pattern = re.compile(
        r"(?i)\b(top|bottom|left|right|gutter|header|footer)\b\s*"
        r"[-–—:]\s*([\d.]+)\s*cm",
    )
    for m in pattern.finditer(text):
        key = m.group(1).lower()
        try:
            out[key] = float(m.group(2))
        except ValueError:
            continue
    return out


def extract_font_size_pt(text: str) -> int | None:
    m = re.search(r"(?i)\bsize\s*:\s*(\d{1,2})\b", text)
    if m:
        return int(m.group(1))
    return None


def extract_font_name(text: str) -> str | None:
    m = re.search(r"(?i)\bfont\s*:\s*([A-Za-z0-9\s]+?)(?:\n|$|,|;|\.)", text)
    if m:
        return m.group(1).strip()
    return None


def iter_instruction_lines(paragraphs: Iterable[str]) -> Iterator[str]:
    for raw in paragraphs:
        line = (raw or "").strip()
        if line:
            yield line


def normalize_ws(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").strip())


def strip_punctuation_soft(text: str) -> str:
    """Lowercase alnum tokens for fuzzy paragraph matching."""
    return re.sub(r"[^a-z0-9]+", " ", (text or "").lower()).strip()


def case_number_patterns() -> list[re.Pattern[str]]:
    return [
        re.compile(r"(?i)\bCASE\s+NO\.?\s*:?\s*([^\n]+)", re.MULTILINE),
        re.compile(r"(?i)\bCase\s+No\.?\s*:?\s*([^\n]+)", re.MULTILINE),
    ]


def judgment_date_patterns() -> list[re.Pattern[str]]:
    return [
        re.compile(
            r"(?i)Judgment\s+Date\(s\)\s*:\s*([^\n]+)",
        ),
        re.compile(
            r"(?i)\b(?:on|dated)\s+(\d{1,2}\s*/\s*\d{1,2}\s*/\s*\d{2,4})\b",
        ),
    ]
