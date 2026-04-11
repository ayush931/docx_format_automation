"""
Compare raw input .docx with reference output .docx to learn adaptive transforms.

Uses difflib.SequenceMatcher on paragraph text, plus table presence checks.
"""

from __future__ import annotations

import re
from copy import deepcopy
from dataclasses import dataclass, field
from difflib import SequenceMatcher

from docx import Document

from parser.docx_reader import DocxContent, ParagraphRecord, read_docx
from parser.structure_parser import is_likely_heading
from utils.regex_utils import normalize_ws, strip_punctuation_soft


def _para_lines(content: DocxContent, skip_empty: bool = True) -> list[str]:
    out: list[str] = []
    for p in content.paragraphs:
        t = normalize_ws(p.text)
        if skip_empty and not t:
            continue
        out.append(t)
    return out


def _best_body_anchor(input_lines: list[str], ref_lines: list[str]) -> int:
    """
    Find index in ref_lines where substantive overlap with input begins.
    Uses longest ref prefix that doesn't match as "inserted header" region.
    """
    sm = SequenceMatcher(a=input_lines, b=ref_lines, autojunk=False)
    match = sm.find_longest_match(0, len(input_lines), 0, len(ref_lines))
    if match.size == 0:
        return 0
    # Prefer earliest long match in reference
    best = match
    for m in sm.get_matching_blocks():
        if m.size > best.size:
            best = m
        elif m.size == best.size and m.b < best.b:
            best = m
    return best.b


def _fuzzy_key(line: str) -> str:
    return strip_punctuation_soft(line)


def _lead_paragraph_number(text: str) -> int | None:
    m = re.match(r"^\s*\[(\d+)\]\s*", text or "")
    return int(m.group(1)) if m else None


def _align_style_pairs(
    input_paras: list[ParagraphRecord],
    ref_paras: list[ParagraphRecord],
    ref_body_start: int,
    in_body_start: int,
) -> tuple[dict[str, str], dict[str, str], dict[str, object]]:
    """
    Learn input→reference style mapping using local text similarity.

    Reference output may split a single input paragraph across pages, so we
    score short windows instead of requiring identical fuzzy keys.
    """
    ref_slice = [p for p in ref_paras[ref_body_start:] if normalize_ws(p.text)]
    in_slice = [p for p in input_paras[in_body_start:] if normalize_ws(p.text)]
    if not in_slice or not ref_slice:
        return {}, {}, {}

    ref_texts = [normalize_ws(p.text) for p in ref_slice]
    ref_styles = [p.style_name for p in ref_slice]
    ref_nums = [_lead_paragraph_number(t) for t in ref_texts]

    votes: dict[str, dict[str, int]] = {}
    votes_long: dict[str, dict[str, int]] = {}
    votes_short: dict[str, dict[str, int]] = {}
    judge_boldhead = False
    ref_pos = 0
    for inp in in_slice:
        itext = normalize_ws(inp.text)
        inum = _lead_paragraph_number(itext)
        ikey = _fuzzy_key(itext[:400])
        best_j = -1
        best_r = 0.0
        lo = max(0, ref_pos - 5)
        hi = min(len(ref_texts), ref_pos + 60)
        for j in range(lo, hi):
            rtext = ref_texts[j]
            if inum is not None and ref_nums[j] is not None and inum != ref_nums[j]:
                continue
            r = SequenceMatcher(a=ikey, b=_fuzzy_key(rtext[:400]), autojunk=False).ratio()
            if r > best_r:
                best_r = r
                best_j = j
        if best_j >= 0 and best_r >= 0.55:
            ins = inp.style_name
            rsn = ref_styles[best_j]
            if "running" in rsn.lower():
                continue
            use_short = (
                inum is None
                and (
                    len(itext) <= 48
                    or is_likely_heading(itext)
                )
            )
            if use_short and rsn.lower() == "boldhead" and re.search(
                r"(?i)\s+j\.?\s*$",
                itext.strip(),
            ):
                judge_boldhead = True
            bucket = votes_short if use_short else votes_long
            bucket.setdefault(ins, {})
            bucket[ins][rsn] = bucket[ins].get(rsn, 0) + 1
            ref_pos = best_j + 1

    def _collapse(v: dict[str, dict[str, int]]) -> dict[str, str]:
        out: dict[str, str] = {}
        for ins, counts in v.items():
            out[ins] = max(counts.items(), key=lambda x: x[1])[0]
        return out

    patterns: dict[str, object] = {}
    if judge_boldhead:
        patterns["judge_line_uses_boldhead"] = True
    return _collapse(votes_long), _collapse(votes_short), patterns


def _detect_heading_patterns(ref_paras: list[ParagraphRecord], ref_body_start: int) -> list[str]:
    patterns: list[str] = []
    skip_substrings = ("page ", " of ", "jol ")
    for p in ref_paras[ref_body_start : ref_body_start + 80]:
        t = normalize_ws(p.text)
        if not t or len(t) > 100:
            continue
        st = p.style_name.lower()
        if "running" in st or "footer" in st or "header" in st:
            continue
        low = t.lower()
        if any(s in low for s in skip_substrings) and re.match(r"^page\s+\d+", low):
            continue
        if st.startswith("heading") or st in ("boldhead", "casehead1", "judgementhead"):
            patterns.append(t)
    return patterns[:20]


@dataclass
class DiffResult:
    """Serializable learned rules + debug artifacts."""

    remove_before_anchor: str | None = None
    insert_header_table: bool = False
    normalize_paragraphs: bool = True
    heading_patterns: list[str] = field(default_factory=list)
    style_map: dict[str, str] = field(default_factory=dict)
    """Default paragraph-style mapping for long / numbered paragraphs."""
    style_map_short: dict[str, str] = field(default_factory=dict)
    """Mapping for short, non-numbered lines (e.g. judge line → BoldHead)."""
    learned_patterns: dict[str, object] = field(default_factory=dict)
    """e.g. judge_line_uses_boldhead: True when reference styles judge lines as BoldHead."""
    reference_body_start_index: int = 0
    input_body_start_index: int = 0
    inserted_prefix_paragraph_count: int = 0
    prefix_table_snapshot: list[list[str]] | None = None
    diff_opcodes: list[tuple[str, int, int, int, int]] = field(default_factory=list)
    running_head_plan: dict[str, object] | None = None
    """
    Learned from the reference: where to insert ``Page N of …`` lines in the body
    (input has no JOL running heads; the reference interleaves many of them).
    """

    def to_dict(self) -> dict:
        return {
            "remove_before": self.remove_before_anchor,
            "insert_header_table": self.insert_header_table,
            "normalize_paragraphs": self.normalize_paragraphs,
            "heading_patterns": self.heading_patterns,
            "style_map": self.style_map,
            "style_map_short": self.style_map_short,
            "learned_patterns": self.learned_patterns,
            "reference_body_start_index": self.reference_body_start_index,
            "input_body_start_index": self.input_body_start_index,
            "inserted_prefix_paragraph_count": self.inserted_prefix_paragraph_count,
            "prefix_table_snapshot": self.prefix_table_snapshot,
            "running_head_plan": self.running_head_plan,
        }


def _anchor_variants(anchor: str) -> set[str]:
    """Accept Judgment/Judgement and minor punctuation variants."""
    a = anchor.strip().lower()
    variants = {a}
    if "judg" in a:
        variants.add(a.replace("judgement", "judgment"))
        variants.add(a.replace("judgment", "judgement"))
    return variants


def _find_input_trim_index(
    input_paras: list[ParagraphRecord],
    anchor: str | None,
) -> int:
    if not anchor:
        return 0
    variants = _anchor_variants(anchor)
    for i, p in enumerate(input_paras):
        low = (p.text or "").lower()
        if any(v in low for v in variants):
            # Exclude the anchor line itself from kept body (instruction: before case briefings)
            return min(i + 1, len(input_paras))
    return 0


_PAGE_OF_LINE = re.compile(r"(?i)^page\s+(\d+)\s+of\s+(.+)$")


def learn_running_head_plan(reference_path: str, ref_body_start_para: int) -> dict[str, object] | None:
    """
    Scan the reference from the body start: count substantive paragraphs and record
    every ``Page N of …`` line (N >= 2; page 1 is expected in the cloned prefix).

    Returns a plan with reference thresholds scaled to the input length in the writer.
    """
    doc = Document(reference_path)
    insert_after_ref_counts: list[int] = []
    rh_style: str | None = None
    suffix: str | None = None
    substantive = 0

    for i in range(ref_body_start_para, len(doc.paragraphs)):
        p = doc.paragraphs[i]
        t = (p.text or "").strip()
        if not t:
            continue
        st = p.style.name or ""
        m = _PAGE_OF_LINE.match(t)
        is_rh_line = m is not None or (
            "running" in st.lower() and "page" in t.lower() and "of" in t.lower()
        )
        if is_rh_line and m:
            page_n = int(m.group(1))
            suf = m.group(2).strip()
            if page_n >= 2:
                suffix = suffix or suf
                rh_style = rh_style or st
                insert_after_ref_counts.append(substantive)
            continue
        substantive += 1

    if not insert_after_ref_counts or not suffix:
        return None
    return {
        "ref_substantive_total": max(1, substantive),
        "insert_after_ref_counts": insert_after_ref_counts,
        "suffix": suffix,
        "reference_style": rh_style or "Arunninghead",
    }


def _ref_start_for_trimmed_input(
    ref_paras: list[ParagraphRecord],
    trimmed_input_paras: list[ParagraphRecord],
) -> int:
    """
    Locate the first reference paragraph that aligns with the start of trimmed input.
    """
    ti_lines = [normalize_ws(p.text) for p in trimmed_input_paras if normalize_ws(p.text)]
    if not ti_lines:
        return 0
    ref_lines = [(i, normalize_ws(p.text)) for i, p in enumerate(ref_paras) if normalize_ws(p.text)]
    if not ref_lines:
        return 0
    seed = _fuzzy_key(ti_lines[0])
    best_j = ref_lines[0][0]
    best_score = -1.0
    for j, rtext in ref_lines[: min(200, len(ref_lines))]:
        if not rtext:
            continue
        s = SequenceMatcher(a=seed, b=_fuzzy_key(rtext), autojunk=False).ratio()
        if s > best_score:
            best_score = s
            best_j = j
        if s >= 0.92:
            return j
    return best_j


def analyze_pair(
    input_path: str,
    reference_path: str,
    style_guide_trim_anchor: str | None = None,
) -> DiffResult:
    in_content = read_docx(input_path)
    ref_content = read_docx(reference_path)
    in_lines = _para_lines(in_content)
    ref_lines = _para_lines(ref_content)

    sm = SequenceMatcher(a=in_lines, b=ref_lines, autojunk=False)
    result = DiffResult()
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        result.diff_opcodes.append((tag, i1, i2, j1, j2))

    anchor = style_guide_trim_anchor
    if anchor is not None:
        result.remove_before_anchor = anchor
        result.input_body_start_index = _find_input_trim_index(
            in_content.paragraphs,
            anchor,
        )
    else:
        # Infer trim start from sequence alignment when the guide is silent
        ref_body_line = _best_body_anchor(in_lines, ref_lines)
        non_empty_in_indices = [i for i, p in enumerate(in_content.paragraphs) if normalize_ws(p.text)]

        def line_index_to_para_index(non_empty_indices: list[int], line_idx: int) -> int:
            if not non_empty_indices:
                return 0
            if line_idx <= 0:
                return non_empty_indices[0]
            if line_idx >= len(non_empty_indices):
                return non_empty_indices[-1] + 1
            return non_empty_indices[line_idx]

        if ref_body_line < len(ref_lines):
            seed = ref_lines[ref_body_line]
            found = False
            for i, line in enumerate(in_lines):
                if strip_punctuation_soft(line) == strip_punctuation_soft(seed):
                    result.input_body_start_index = line_index_to_para_index(non_empty_in_indices, i)
                    found = True
                    break
            if not found:
                result.input_body_start_index = 0
        else:
            result.input_body_start_index = 0

    trimmed_paras = in_content.paragraphs[result.input_body_start_index :]
    ref_para_start = _ref_start_for_trimmed_input(ref_content.paragraphs, trimmed_paras)

    result.reference_body_start_index = ref_para_start
    result.insert_header_table = len(ref_content.tables) > len(in_content.tables)
    if result.insert_header_table and ref_content.tables:
        result.prefix_table_snapshot = ref_content.tables[0].rows

    # Count reference paragraphs before body = inserted editorial header region
    result.inserted_prefix_paragraph_count = ref_para_start

    in_body_para_idx = result.input_body_start_index
    result.style_map, result.style_map_short, result.learned_patterns = _align_style_pairs(
        in_content.paragraphs,
        ref_content.paragraphs,
        ref_para_start,
        in_body_para_idx,
    )
    result.heading_patterns = _detect_heading_patterns(
        ref_content.paragraphs,
        ref_para_start,
    )
    result.running_head_plan = learn_running_head_plan(reference_path, ref_para_start)
    return result


def clone_prefix_elements(reference_path: str, until_para_index: int) -> list:
    """
    Return list of oxml paragraph/table elements to prepend (deep copies).
    ``until_para_index`` counts only ``w:p`` children (document order).
    """
    ref = Document(reference_path)
    elements: list = []
    p_count = 0
    body = ref.element.body
    for child in list(body):
        if child.tag.endswith("tbl"):
            if p_count < until_para_index:
                elements.append(deepcopy(child))
            continue
        if child.tag.endswith("p"):
            if p_count < until_para_index:
                elements.append(deepcopy(child))
            p_count += 1
            if p_count >= until_para_index:
                break
    return elements
