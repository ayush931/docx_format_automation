"""
Merge style-guide rules (authoritative) with diff-learned rules (adaptive).

Priority: explicit style guide mappings win; diff fills gaps.
"""

from __future__ import annotations

import re
from copy import deepcopy
from typing import Any

from analyzer.diff_analyzer import DiffResult
from writer.template_loader import canonical_style_name


def merge_rules(
    style_config: dict[str, Any],
    diff: DiffResult,
    template_style_names: set[str],
) -> dict[str, Any]:
    """
    Produce a single resolved config for the writer/transformer.

    ``template_style_names`` is used to keep only styles that exist on the template.
    """
    names = template_style_names
    cfg: dict[str, Any] = {
        "page_setup": deepcopy(style_config.get("page_setup", {})),
        "text_rules": deepcopy(style_config.get("text_rules", {})),
        "list_rules": deepcopy(style_config.get("list_rules", {})),
        "style_map": {},
        "style_map_short": {},
        "learned_patterns": dict(diff.learned_patterns),
        "diff_meta": {
            "insert_header_table": diff.insert_header_table,
            "reference_body_start_index": diff.reference_body_start_index,
            "input_body_start_index": diff.input_body_start_index,
        },
    }
    if diff.running_head_plan:
        cfg["running_head_plan"] = deepcopy(diff.running_head_plan)

    guide_map: dict[str, Any] = style_config.get("style_mapping", {}) or {}

    guide_bold: str | None = None
    guide_body: str | None = None

    for key, raw in guide_map.items():
        if not isinstance(raw, str):
            continue
        canon = canonical_style_name(names, raw)
        if not canon:
            continue
        kl = str(key).lower()
        if "bold" in kl:
            guide_bold = canon
        if "body" in kl or "normal" in kl or "paragraph" in kl or "list" in kl:
            guide_body = canon

    # Values-only pass: quoted style names like "boldhead" / "NormalText"
    for raw in guide_map.values():
        if not isinstance(raw, str):
            continue
        canon = canonical_style_name(names, raw)
        if not canon:
            continue
        low = raw.lower()
        if "bold" in low and "normal" not in low:
            guide_bold = guide_bold or canon
        if "normal" in low or "body" in low:
            guide_body = guide_body or canon

    if guide_bold:
        cfg["guide_bold_style"] = guide_bold
    if guide_body:
        cfg["guide_body_style"] = guide_body

    for src, dst in (diff.style_map or {}).items():
        c = canonical_style_name(names, dst)
        if c:
            cfg["style_map"][src] = c
    for src, dst in (diff.style_map_short or {}).items():
        c = canonical_style_name(names, dst)
        if c:
            cfg["style_map_short"][src] = c

    tr = cfg["text_rules"]
    if diff.normalize_paragraphs is not None:
        tr.setdefault("normalize_paragraphs", diff.normalize_paragraphs)

    return cfg


def resolve_paragraph_style(
    rules: dict[str, Any],
    input_style: str,
    text: str,
    is_bold_only_run: bool,
    template_style_names: set[str],
    default_style: str = "Normal",
) -> str:
    """
    Pick the concrete Word style name for one paragraph.
    """
    from parser.structure_parser import is_likely_heading
    from utils.regex_utils import normalize_ws

    names = template_style_names
    t = (text or "").strip()
    short_map = rules.get("style_map_short", {}) or {}
    long_map = rules.get("style_map", {}) or {}
    patterns = rules.get("learned_patterns", {}) or {}

    if patterns.get("judge_line_uses_boldhead") and re.search(r"(?i)\s+j\.?\s*$", t):
        bh = rules.get("guide_bold_style") or canonical_style_name(names, "BoldHead")
        if bh:
            return bh

    if is_bold_only_run:
        gb = rules.get("guide_bold_style")
        if gb:
            return gb

    nt = normalize_ws(t)
    lead_num = bool(re.match(r"^\[\d+\]", nt))
    if (
        input_style in short_map
        and not lead_num
        and (len(nt) <= 48 or is_likely_heading(nt))
    ):
        cand = short_map[input_style]
        c = canonical_style_name(names, cand)
        if c:
            return c

    if input_style in long_map:
        lm = long_map[input_style]
        c = canonical_style_name(names, lm)
        if c:
            return c

    gb = rules.get("guide_body_style")
    if gb:
        return gb

    fb = canonical_style_name(names, default_style) or canonical_style_name(names, "Normal")
    return fb or "Normal"
