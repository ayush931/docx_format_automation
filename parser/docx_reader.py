"""
Read Word documents into lightweight paragraph records for analysis and transforms.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from docx import Document
from docx.table import Table
from docx.text.paragraph import Paragraph


@dataclass
class RunInfo:
    text: str
    bold: bool | None = None
    italic: bool | None = None


@dataclass
class ParagraphRecord:
    """One paragraph worth of content plus style and inline signals."""

    text: str
    style_name: str
    runs: list[RunInfo] = field(default_factory=list)
    # OOXML element for advanced cloning (optional)
    _element: Any = None

    @property
    def norm_text(self) -> str:
        from utils.regex_utils import normalize_ws

        return normalize_ws(self.text)


@dataclass
class TableRecord:
    """Simple 2D cell text matrix."""

    rows: list[list[str]]


@dataclass
class DocxContent:
    paragraphs: list[ParagraphRecord]
    tables: list[TableRecord]


def _runs_from_paragraph(p: Paragraph) -> list[RunInfo]:
    runs: list[RunInfo] = []
    for r in p.runs:
        runs.append(
            RunInfo(
                text=r.text or "",
                bold=r.bold,
                italic=r.italic,
            ),
        )
    return runs


def paragraph_record(p: Paragraph) -> ParagraphRecord:
    style_name = p.style.name if p.style is not None else "Normal"
    return ParagraphRecord(
        text=p.text or "",
        style_name=style_name,
        runs=_runs_from_paragraph(p),
        _element=p._element,
    )


def table_record(t: Table) -> TableRecord:
    rows: list[list[str]] = []
    for row in t.rows:
        rows.append([(c.text or "").strip() for c in row.cells])
    return TableRecord(rows=rows)


def read_docx(path: str) -> DocxContent:
    doc = Document(path)
    paras = [paragraph_record(p) for p in doc.paragraphs]
    tables = [table_record(t) for t in doc.tables]
    return DocxContent(paragraphs=paras, tables=tables)


def load_document(path: str) -> Document:
    """Return a live python-docx Document (for writing/cloning)."""
    return Document(path)
