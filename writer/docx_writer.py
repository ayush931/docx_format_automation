"""
Assemble the final judgment document on top of a template.
"""

from __future__ import annotations

from io import BytesIO

from docx import Document
from docx.oxml.ns import qn

from analyzer.diff_analyzer import clone_prefix_elements
from engine.rule_engine import resolve_paragraph_style
from parser.docx_reader import paragraph_record
from transformer.cleaner import clean_paragraph_text
from transformer.formatter import paragraph_is_quote_wrapped
from writer import style_applier
from writer.template_loader import canonical_style_name, template_style_names


def _clear_body_keep_sectpr(doc: Document) -> None:
    body = doc.element.body
    sect = None
    for child in list(body):
        if child.tag == qn("w:sectPr"):
            sect = child
        body.remove(child)
    if sect is not None:
        body.append(sect)


def _append_body_elements(doc: Document, elements: list) -> None:
    body = doc.element.body
    sect = body.find(qn("w:sectPr"))
    if sect is None:
        for el in elements:
            body.append(el)
        return
    insert_at = list(body).index(sect)
    for i, el in enumerate(elements):
        body.insert(insert_at + i, el)


def _document_clone(doc: Document) -> Document:
    buf = BytesIO()
    doc.save(buf)
    buf.seek(0)
    return Document(buf)


def _paragraph_is_all_bold(p) -> bool:
    if not p.runs:
        return False
    flags = [r.bold for r in p.runs if (r.text or "").strip()]
    if not flags or any(b is None for b in flags):
        return False
    return all(flags)


def _count_substantive_paragraphs(src: Document, start: int, text_rules: dict) -> int:
    n = 0
    for p in src.paragraphs[start:]:
        t = clean_paragraph_text(p.text or "", text_rules)
        if t.strip():
            n += 1
    return n


def _scale_running_head_thresholds(plan: dict, input_substantive_total: int) -> list[int]:
    """Map reference ``after N substantive`` positions to the input paragraph count."""
    r_total = max(1, int(plan.get("ref_substantive_total", 1)))
    raw: list[int] = list(plan.get("insert_after_ref_counts") or [])
    if not raw:
        return []
    i_total = max(1, input_substantive_total)
    scaled: list[int] = []
    prev = -1
    for c in raw:
        s = int(round(c * i_total / r_total))
        s = max(1, s)
        s = max(s, prev + 1)
        if s > i_total:
            break
        scaled.append(s)
        prev = s
    return scaled


def _append_running_head_paragraph(
    out: Document,
    page_num: int,
    suffix: str,
    style_name: str,
    template_names: set[str],
    default_body: str,
) -> None:
    line = f"Page {page_num} of {suffix}"
    p = out.add_paragraph()
    p.add_run(line)
    style_applier.safe_paragraph_style(p, style_name, template_names, fallback=default_body)


def _apply_runs(new_p, source_p, cleaned_text: str) -> None:
    if _paragraph_is_all_bold(source_p) and cleaned_text.strip():
        r = new_p.add_run(cleaned_text)
        r.bold = True
        return
    new_p.add_run(cleaned_text)


def build_document(
    template_doc: Document,
    rules: dict,
    input_path: str,
    reference_path: str,
    *,
    prepend_reference_prefix: bool,
    reference_prefix_until_para: int,
) -> Document:
    """
    Clone the template, optionally prepend learned reference prefix (tables + headings),
    then stream trimmed input paragraphs with resolved styles.
    """
    out = _document_clone(template_doc)
    names = template_style_names(out)
    default_body = style_applier.default_body_style_name(names)

    _clear_body_keep_sectpr(out)

    if prepend_reference_prefix and reference_prefix_until_para > 0:
        prefix = clone_prefix_elements(reference_path, reference_prefix_until_para)
        _append_body_elements(out, prefix)

    src = Document(input_path)
    start = int(rules.get("diff_meta", {}).get("input_body_start_index", 0))
    text_rules = rules.get("text_rules", {})

    plan = rules.get("running_head_plan")
    rh_thresholds: list[int] = []
    rh_suffix = ""
    rh_style = "Arunninghead"
    if isinstance(plan, dict) and plan.get("insert_after_ref_counts"):
        i_sub = _count_substantive_paragraphs(src, start, text_rules)
        rh_thresholds = _scale_running_head_thresholds(plan, i_sub)
        rh_suffix = str(plan.get("suffix") or "").strip()
        raw_st = str(plan.get("reference_style") or "Arunninghead")
        cs = canonical_style_name(names, raw_st)
        rh_style = cs or raw_st

    rh_event = 0
    emitted_substantive = 0
    next_page_num = 2

    for p in src.paragraphs[start:]:
        pr = paragraph_record(p)
        text = clean_paragraph_text(pr.text, text_rules)
        if not text.strip():
            continue

        while (
            rh_suffix
            and rh_event < len(rh_thresholds)
            and emitted_substantive == rh_thresholds[rh_event]
        ):
            _append_running_head_paragraph(
                out,
                next_page_num,
                rh_suffix,
                rh_style,
                names,
                default_body,
            )
            next_page_num += 1
            rh_event += 1

        quote_style = style_applier.pick_quote_style(names)
        is_quote = bool(quote_style and paragraph_is_quote_wrapped(text))
        bold_only = _paragraph_is_all_bold(p) and not is_quote

        st = resolve_paragraph_style(
            rules,
            pr.style_name,
            text,
            bold_only,
            names,
            default_style=default_body,
        )
        if is_quote:
            st = quote_style or st

        new_p = out.add_paragraph()
        _apply_runs(new_p, p, text)
        style_applier.safe_paragraph_style(new_p, st, names, fallback=default_body)
        emitted_substantive += 1

    return out


def save_document(doc: Document, path: str) -> None:
    doc.save(path)
