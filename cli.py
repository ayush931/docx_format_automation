#!/usr/bin/env python3
"""
CLI entry point for legal judgment DOCX formatting.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

# Ensure project root importable when invoked as ``python cli.py``
_ROOT = Path(__file__).resolve().parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from main import run_pipeline  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(
        description="Format legal judgment .docx using a style guide, reference output, and template.",
    )
    p.add_argument("--input", required=True, help="Path to raw input .docx")
    p.add_argument("--style", required=True, help="Path to style guide .docx")
    p.add_argument("--reference", required=True, help="Path to reference formatted .docx")
    p.add_argument("--template", required=True, help="Path to Word template (.dot / .dotx / .docx)")
    p.add_argument("--output", required=True, help="Path for final .docx")
    p.add_argument("--debug", action="store_true", help="Verbose diagnostics / cache converted template")
    p.add_argument(
        "--export-rules",
        metavar="PATH",
        help="Write merged JSON rules (style + diff + engine output)",
    )
    p.add_argument(
        "--show-diff",
        action="store_true",
        help="Print difflib opcodes learned from input vs reference",
    )
    p.add_argument(
        "--no-prefix",
        action="store_true",
        help="Do not prepend the reference editorial prefix (tables / summary block)",
    )
    args = p.parse_args(argv)

    summary = run_pipeline(
        args.input,
        args.style,
        args.reference,
        args.template,
        args.output,
        debug=args.debug,
        show_diff=args.show_diff,
        export_rules_path=args.export_rules,
        prepend_reference_prefix=False if args.no_prefix else None,
    )

    if args.debug:
        print(json.dumps({k: summary[k] for k in ("output",) if k in summary}, indent=2))
    print("Wrote:", summary["output"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
