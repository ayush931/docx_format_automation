import unittest

from transformer.cleaner import (
    clean_paragraph_text,
    dedupe_empty_paragraph_indices,
    normalize_blank_runs,
)


class CleanerTests(unittest.TestCase):
    def test_collapse_double_spaces(self):
        t = clean_paragraph_text("foo  bar", {"collapse_double_spaces": True})
        self.assertEqual(t, "foo bar")

    def test_nbsp_after_paragraph_number(self):
        t = clean_paragraph_text("[1] Hello", {"nb_space_after_bracket": True})
        self.assertIn("\u00a0", t)
        self.assertTrue(t.startswith("[1]"))

    def test_dedupe_empty_indices(self):
        paras = ["a", "", "", "b"]
        drop = dedupe_empty_paragraph_indices(paras)
        self.assertIn(2, drop)

    def test_normalize_blank_runs(self):
        paras = ["a", "", "", "b"]
        out = normalize_blank_runs({"replace_double_paragraphs": True}, paras)
        self.assertEqual(out, ["a", "", "b"])


if __name__ == "__main__":
    unittest.main()
