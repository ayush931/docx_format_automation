"""
Paragraph-level cleaning driven by style-guide flags (no fixed judgment text).
"""

from __future__ import annotations

import re

from utils.regex_utils import normalize_ws


def clean_paragraph_text(text: str, text_rules: dict) -> str:
    t = text or ""
    if text_rules.get("collapse_double_spaces"):
        t = re.sub(r" {2,}", " ", t)
    t = normalize_ws(t) if t else t
    if text_rules.get("nb_space_after_bracket"):
        t = re.sub(
            r"\[(\d+)\]\s+",
            lambda m: f"[{m.group(1)}]\u00a0\u00a0",
            t,
        )
    return t


def dedupe_empty_paragraph_indices(paragraphs: list[str]) -> set[int]:
    """Return indices of paragraphs that are redundant empties (double breaks)."""
    drop: set[int] = set()
    prev_empty = False
    for i, t in enumerate(paragraphs):
        empty = not (t or "").strip()
        if empty and prev_empty:
            drop.add(i)
        prev_empty = empty
    return drop


def normalize_blank_runs(text_rules: dict, paragraphs: list[str]) -> list[str]:
    """
    Collapse duplicate blank paragraphs when ``replace_double_paragraphs`` is set.
    """
    if not text_rules.get("replace_double_paragraphs"):
        return paragraphs
    out: list[str] = []
    prev_blank = False
    for t in paragraphs:
        blank = not (t or "").strip()
        if blank and prev_blank:
            continue
        out.append(t)
        prev_blank = blank
    return out
