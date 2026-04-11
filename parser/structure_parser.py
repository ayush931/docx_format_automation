"""
Heuristic section detection from paragraph streams (no fixed judgment layout).
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from parser.docx_reader import ParagraphRecord


@dataclass
class SectionSpan:
    title: str
    start_index: int
    end_index: int  # exclusive


_HEADING_LINE = re.compile(
    r"^(Introduction|Issues|Conclusion|Order|Analysis|Background|"
    r"Plaintiff'?s evidence|Defendant'?s case|Discussion|Headnote)s?$",
    re.IGNORECASE,
)


def is_likely_heading(text: str) -> bool:
    t = (text or "").strip()
    if not t or len(t) > 120:
        return False
    if _HEADING_LINE.match(t):
        return True
    # Short title case without numbering
    if "\t" not in t and not re.match(r"^\[\d+\]", t) and len(t.split()) <= 8:
        if t.isupper() and len(t) > 3:
            return True
    return False


def detect_sections(paragraphs: list[ParagraphRecord]) -> list[SectionSpan]:
    """
    Split on detected heading lines. Empty sections are merged into neighbors.
    """
    indices: list[tuple[int, str]] = []
    for i, pr in enumerate(paragraphs):
        if is_likely_heading(pr.text):
            title = pr.text.strip()
            indices.append((i, title))
    if not indices:
        return [
            SectionSpan(title="Body", start_index=0, end_index=len(paragraphs)),
        ]
    spans: list[SectionSpan] = []
    for j, (start, title) in enumerate(indices):
        end = indices[j + 1][0] if j + 1 < len(indices) else len(paragraphs)
        if start < end:
            spans.append(SectionSpan(title=title, start_index=start, end_index=end))
    return spans or [SectionSpan(title="Body", start_index=0, end_index=len(paragraphs))]
