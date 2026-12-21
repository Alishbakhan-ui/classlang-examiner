"""
test_errors.py - tests for the way the ErrorHandler shows its messages.

Run from the ClassLang folder:  python -m unittest discover tests -v
"""

import unittest

from compiler.errors import ErrorHandler


class TestErrorDisplay(unittest.TestCase):

    def test_caret_is_under_the_right_column(self):
        errors = ErrorHandler("marks lecture<> [\n    marks x := 5\n]")
        errors.error("Syntax", 2, 17, "`$` missing")
        self.assertEqual(errors.format_message(errors.errors[0]),
                         "[Syntax] Line 2, Col 17: `$` missing\n"
                         "    2 |     marks x := 5\n"
                         "      |                 ^")

    def test_messages_are_sorted_by_line_then_column(self):
        errors = ErrorHandler()      # no source: the order does not need it
        errors.error("Tokenizer", 5, 1, "fourth")
        errors.error("Tokenizer", 2, 9, "third")
        errors.warning("Syntax", 2, 4, "second")
        errors.error("Syntax", 1, 8, "first")
        self.assertEqual([m.message for m in errors.sorted_messages()],
                         ["first", "second", "third", "fourth"])


if __name__ == "__main__":
    unittest.main()
