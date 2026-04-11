"""
Extract structured formatting hints from a natural-language style guide (.docx).

All rules are derived from document content and OOXML (no hard-coded judgment text).
"""

from __future__ import annotations

import re
import zipfile
from copy import deepcopy
from typing import Any
from xml.etree import ElementTree as ET

from docx import Document

from utils.regex_utils import (
    extract_cm_values,
    extract_font_name,
    extract_font_size_pt,
    find_quoted_strings,
    normalize_ws,
)

# OOXML namespaces
_NS = {
    "w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main",
}


def _local(tag: str) -> str:
    return "{%s}%s" % (_NS["w"], tag)


def _read_sect_pr_from_docx(path: str) -> dict[str, Any]:
    """
    Pull the first section's sectPr (margins, page size) from word/document.xml.
    """
    out: dict[str, Any] = {}
    try:
        with zipfile.ZipFile(path) as zf:
            xml = zf.read("word/document.xml")
    except (KeyError, OSError):
        return out

    root = ET.fromstring(xml)
    body = root.find("w:body", _NS)
    if body is None:
        return out
    sect = None
    for child in body:
        if child.tag == _local("sectPr"):
            sect = child
            break
    if sect is None:
        for child in reversed(list(body)):
            if child.tag == _local("sectPr"):
                sect = child
                break
    if sect is None:
        return out

    pg_sz = sect.find("w:pgSz", _NS)
    if pg_sz is not None:
        w = pg_sz.get(_local("w")) or pg_sz.get("{%s}w" % _NS["w"])
        h = pg_sz.get(_local("h")) or pg_sz.get("{%s}h" % _NS["w"])
        if w and h:
            try:
                out["page_width_twips"] = int(w)
                out["page_height_twips"] = int(h)
            except ValueError:
                pass

    pg_mar = sect.find("w:pgMar", _NS)
    if pg_mar is not None:
        for edge in ("top", "bottom", "left", "right", "header", "footer", "gutter"):
            q = "{%s}%s" % (_NS["w"], edge)
            val = pg_mar.get(q)
            if val is not None:
                try:
                    out[f"margin_{edge}_twips"] = int(val)
                except ValueError:
                    pass
    return out


def _twips_to_cm(twips: int) -> float:
    return round(twips / 567.0, 3)


def _merge_page_setup(sect_xml: dict[str, Any], text_cm: dict[str, float]) -> dict[str, Any]:
    page_setup: dict[str, Any] = {"source": []}
    if sect_xml:
        page_setup["source"].append("document_xml")
        if "page_width_twips" in sect_xml:
            page_setup["page_width_cm"] = _twips_to_cm(sect_xml["page_width_twips"])
        if "page_height_twips" in sect_xml:
            page_setup["page_height_cm"] = _twips_to_cm(sect_xml["page_height_twips"])
        for edge in ("top", "bottom", "left", "right", "header", "footer", "gutter"):
            key = f"margin_{edge}_twips"
            if key in sect_xml:
                page_setup[f"margin_{edge}_cm"] = _twips_to_cm(sect_xml[key])
    if text_cm:
        page_setup["source"].append("style_guide_text")
        for k, v in text_cm.items():
            page_setup.setdefault(f"margin_{k}_cm", v)
    return page_setup


def _style_like_token(q: str) -> bool:
    s = q.strip()
    if len(s) < 3 or len(s) > 48:
        return False
    if any(ch.isspace() for ch in s):
        return False
    return bool(re.match(r"^[A-Za-z][A-Za-z0-9]*$", s))


def _parse_instruction_rules(lines: list[str]) -> tuple[dict[str, Any], dict[str, str]]:
    """
    Map recurring instruction phrases to boolean flags and style aliases.
    """
    blob = "\n".join(lines)
    lower = blob.lower()

    text_rules: dict[str, Any] = {
        "replace_double_paragraphs": (
            "replace double paragraph" in lower or "^p^p" in lower
        ),
        "collapse_double_spaces": "double space" in lower and "single space" in lower,
        "nb_space_after_bracket": "non-breaking space" in lower and "bracket" in lower,
        "raw_lines": lines,
    }

    instr_hint = re.compile(
        r"(?i)style|paragraph|font|replace|heading|bold|normal|blockquote|→|->|\bcase\b",
    )
    style_mapping: dict[str, str] = {}
    for line in lines:
        if not instr_hint.search(line):
            continue
        for q in find_quoted_strings(line):
            if not _style_like_token(q):
                continue
            key = re.sub(r"\s+", "", q.lower())
            style_mapping[key] = q

    # Explicit arrows like: Bold text ... → "boldhead" style
    arrow_pat = re.compile(
        r"(?i)(.+?)\s*(?:→|->)\s*"
        r'(?:["\']|\u201c)([A-Za-z][A-Za-z0-9]*)(?:["\']|\u201d)',
    )
    for m in arrow_pat.finditer(blob):
        left = m.group(1).strip().lower()
        right = m.group(2)
        if "bold" in left:
            style_mapping.setdefault("bold_text", right)
        if "paragraph" in left or "list" in left:
            style_mapping.setdefault("body_text", right)

    font_name = extract_font_name(blob)
    font_size = extract_font_size_pt(blob)
    text_rules["default_font"] = font_name
    text_rules["default_font_size_pt"] = font_size

    # "Delete ... up to the “Judgement” section" → anchor phrase
    del_match = re.search(
        r"(?i)delete\s+text\s+from\s+the\s+beginning\s+up\s+to\s+the\s+[\"“']([^\"”']+)[\"”']",
        blob,
    )
    if del_match:
        text_rules["trim_before_section_anchor"] = del_match.group(1).strip()

    return text_rules, style_mapping


def extract_style_config(style_docx_path: str) -> dict[str, Any]:
    """
    Build the structured config dict required by the rule engine.
    """
    doc = Document(style_docx_path)
    lines = [normalize_ws(p.text) for p in doc.paragraphs if normalize_ws(p.text)]

    text_cm: dict[str, float] = {}
    for line in lines:
        text_cm.update(extract_cm_values(line))

    sect = _read_sect_pr_from_docx(style_docx_path)
    page_setup = _merge_page_setup(sect, text_cm)

    text_rules, style_mapping = _parse_instruction_rules(lines)

    # List / spacing hints as unstructured bullets for downstream heuristics
    list_rules = {
        "hanging_indent_cm": None,
        "tab_cm": None,
    }
    for line in lines:
        if re.search(r"(?i)hanging\s+by\s+([\d.]+)\s*cm", line):
            m = re.search(r"([\d.]+)\s*cm", line)
            if m:
                list_rules["hanging_indent_cm"] = float(m.group(1))
        if re.search(r"(?i)tabs?\s*→\s*([\d.]+)\s*cm", line) or re.search(
            r"(?i)tabs?\s*.*?([\d.]+)\s*cm",
            line,
        ):
            m = re.search(r"([\d.]+)\s*cm", line)
            if m and "tab" in line.lower():
                list_rules["tab_cm"] = float(m.group(1))

    return {
        "page_setup": page_setup,
        "text_rules": text_rules,
        "style_mapping": style_mapping,
        "list_rules": list_rules,
    }


def deepcopy_config(cfg: dict[str, Any]) -> dict[str, Any]:
    return deepcopy(cfg)
