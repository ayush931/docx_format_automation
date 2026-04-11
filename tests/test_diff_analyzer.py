import sys
import tempfile
import unittest
from pathlib import Path

# Project root on path
_ROOT = Path(__file__).resolve().parents[1]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from analyzer.diff_analyzer import analyze_pair  # noqa: E402
from docx import Document  # noqa: E402


def _write_doc(path: str, lines: list[str]) -> None:
    d = Document()
    for t in lines:
        d.add_paragraph(t)
    d.save(path)


class DiffAnalyzerTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmpdir = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmpdir.name)

    def tearDown(self) -> None:
        self._tmpdir.cleanup()

    def test_learns_style_map_and_trim_anchor(self) -> None:
        inp = self.tmp / "in.docx"
        ref = self.tmp / "ref.docx"
        _write_doc(
            str(inp),
            [
                "PREAMBLE",
                "START",
                "Hello world",
                "Second line",
            ],
        )
        _write_doc(
            str(ref),
            [
                "Header one",
                "Header two",
                "START",
                "Hello world",
                "Second line",
            ],
        )
        r = analyze_pair(str(inp), str(ref), style_guide_trim_anchor="START")
        self.assertEqual(r.input_body_start_index, 2)
        self.assertGreater(r.reference_body_start_index, 0)
        self.assertTrue(any(r.diff_opcodes))


if __name__ == "__main__":
    unittest.main()
