"""
Apply paragraph / character styles that exist on the active template document.
"""

from __future__ import annotations

from docx.text.paragraph import Paragraph

from writer.template_loader import canonical_style_name


def safe_paragraph_style(
    paragraph: Paragraph,
    style_name: str,
    template_names: set[str],
    fallback: str = "Normal",
) -> None:
    """Assign ``style_name`` if present on template, else ``fallback``."""
    canon = canonical_style_name(template_names, style_name)
    fb = canonical_style_name(template_names, fallback) or fallback
    try:
        paragraph.style = canon or fb
    except (KeyError, ValueError):
        paragraph.style = fb


def style_exists(template_names: set[str], style_name: str) -> bool:
    return canonical_style_name(template_names, style_name) is not None


def default_body_style_name(template_names: set[str]) -> str:
    for cand in ("NormalText", "Normal", "Body Text"):
        if canonical_style_name(template_names, cand):
            return cand  # type: ignore[return-value]
    return "Normal"


def pick_quote_style(template_names: set[str]) -> str | None:
    for cand in ("Blockquote", "Quote", "Intense Quote"):
        n = canonical_style_name(template_names, cand)
        if n:
            return n
    return None
