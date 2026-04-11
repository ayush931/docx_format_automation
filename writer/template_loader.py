"""
Load a Word template (.dot / .dotx / .docx) for python-docx.

Legacy binary ``.dot`` files (OLE compound) are converted with LibreOffice
when available, since python-docx requires OOXML packages.
"""

from __future__ import annotations

import shutil
import subprocess
import tempfile
from pathlib import Path

from docx import Document


def _is_ooxml_package(path: str) -> bool:
    try:
        with open(path, "rb") as f:
            return f.read(4) == b"PK\x03\x04"
    except OSError:
        return False


def _convert_with_libreoffice(dot_path: str, out_dir: Path) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    cmd = [
        "soffice",
        "--headless",
        "--convert-to",
        "docx",
        "--outdir",
        str(out_dir),
        dot_path,
    ]
    subprocess.run(cmd, check=True, capture_output=True, text=True)
    stem = Path(dot_path).stem
    converted = out_dir / f"{stem}.docx"
    if not converted.is_file():
        raise FileNotFoundError(
            f"LibreOffice conversion did not produce {converted}. "
            "Ensure soffice is installed.",
        )
    return converted


def resolve_template_path(template_path: str, debug: bool = False) -> str:
    """
    Return a path to an OOXML document backed by the same template styles.

    If ``template_path`` is already OOXML, it is returned unchanged.
    Otherwise a temporary ``.docx`` conversion is created (caller may cache).
    """
    p = Path(template_path)
    if not p.is_file():
        raise FileNotFoundError(template_path)
    if p.suffix.lower() in {".docx", ".dotx"} and _is_ooxml_package(str(p)):
        return str(p)
    if _is_ooxml_package(str(p)):
        return str(p)
    tmp = Path(tempfile.mkdtemp(prefix="judgment_tpl_"))
    conv = _convert_with_libreoffice(str(p), tmp)
    if debug:
        cache = p.parent / f".{p.stem}_converted.docx"
        try:
            shutil.copy(conv, cache)
        except OSError:
            pass
    return str(conv)


def load_template_document(template_path: str, debug: bool = False) -> Document:
    """Open the template as a python-docx ``Document`` (styles available)."""
    path = resolve_template_path(template_path, debug=debug)
    return Document(path)


def template_style_names(doc: Document) -> set[str]:
    return {s.name for s in doc.styles if s.name}


def canonical_style_name(template_names: set[str], wanted: str | None) -> str | None:
    if not wanted:
        return None
    for n in template_names:
        if n.lower() == wanted.strip().lower():
            return n
    return None
