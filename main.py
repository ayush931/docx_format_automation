"""
High-level orchestration for the judgment formatting pipeline.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from analyzer.diff_analyzer import DiffResult, analyze_pair
from docx import Document
from docx.shared import Cm

from engine.rule_engine import merge_rules
from style_parser.style_extractor import extract_style_config
from writer import docx_writer, template_loader


def _apply_page_setup(doc: Document, page_setup: dict[str, Any]) -> None:
    """Apply margin hints when centimetre values are available."""
    sec = doc.sections[0]
    mapping = {
        "top": "margin_top_cm",
        "bottom": "margin_bottom_cm",
        "left": "margin_left_cm",
        "right": "margin_right_cm",
    }
    for edge, key in mapping.items():
        val = page_setup.get(key)
        if val is None:
            continue
        try:
            setattr(sec, f"{edge}_margin", Cm(float(val)))
        except (TypeError, ValueError):
            continue


def run_pipeline(
    input_path: str,
    style_path: str,
    reference_path: str,
    template_path: str,
    output_path: str,
    *,
    debug: bool = False,
    show_diff: bool = False,
    export_rules_path: str | None = None,
    prepend_reference_prefix: bool | None = None,
) -> dict[str, Any]:
    style_cfg = extract_style_config(style_path)
    trim_anchor = style_cfg.get("text_rules", {}).get("trim_before_section_anchor")

    diff: DiffResult = analyze_pair(
        input_path,
        reference_path,
        style_guide_trim_anchor=trim_anchor,
    )

    if show_diff:
        for op in diff.diff_opcodes:
            print(op)

    tpl_doc = template_loader.load_template_document(template_path, debug=debug)
    names = template_loader.template_style_names(tpl_doc)

    rules = merge_rules(style_cfg, diff, names)
    _apply_page_setup(tpl_doc, rules.get("page_setup", {}))

    do_prefix = diff.insert_header_table if prepend_reference_prefix is None else prepend_reference_prefix
    out_doc = docx_writer.build_document(
        tpl_doc,
        rules,
        input_path,
        reference_path,
        prepend_reference_prefix=bool(do_prefix),
        reference_prefix_until_para=diff.reference_body_start_index,
    )

    out_path = Path(output_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    docx_writer.save_document(out_doc, str(out_path))

    summary = {
        "style_config_keys": list(style_cfg.keys()),
        "diff": diff.to_dict(),
        "resolved_rules": rules,
        "output": str(out_path),
    }

    if export_rules_path:
        er = Path(export_rules_path)
        er.parent.mkdir(parents=True, exist_ok=True)
        with open(er, "w", encoding="utf-8") as f:
            json.dump(
                {"style_config": style_cfg, "diff": diff.to_dict(), "merged_rules": rules},
                f,
                indent=2,
                default=str,
            )

    return summary
