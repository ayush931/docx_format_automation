"""
Extract neutral legal metadata fields using regex utilities.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from utils.regex_utils import case_number_patterns, judgment_date_patterns


@dataclass
class JudgmentMetadata:
    case_number: str | None = None
    judgment_date: str | None = None
    parties_hint: str | None = None
    judge: str | None = None


def extract_metadata(blob: str) -> JudgmentMetadata:
    meta = JudgmentMetadata()
    if not blob:
        return meta
    for pat in case_number_patterns():
        m = pat.search(blob)
        if m:
            meta.case_number = m.group(1).strip()
            break
    for pat in judgment_date_patterns():
        m = pat.search(blob)
        if m:
            meta.judgment_date = m.group(1).strip()
            break
    pm = re.search(
        r"(?i)In the matter between:?\s*(.+?)(?:\n\n|\nand\n)",
        blob,
        re.DOTALL,
    )
    if pm:
        meta.parties_hint = pm.group(1).strip()[:500]
    jm = re.search(r"(?i)^([A-Z][A-Za-z'’\-\s]+)\s+J\.?\s*$", blob, re.MULTILINE)
    if jm:
        meta.judge = jm.group(1).strip() + " J"
    return meta
