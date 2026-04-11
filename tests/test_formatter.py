import unittest

from transformer.formatter import paragraph_is_quote_wrapped


class FormatterTests(unittest.TestCase):
    def test_ascii_quotes(self):
        self.assertTrue(paragraph_is_quote_wrapped('"short quote"'))

    def test_curly_quotes(self):
        self.assertTrue(paragraph_is_quote_wrapped("\u201cHis injury\u201d"))

    def test_non_quote(self):
        self.assertFalse(paragraph_is_quote_wrapped("plain text"))


if __name__ == "__main__":
    unittest.main()
