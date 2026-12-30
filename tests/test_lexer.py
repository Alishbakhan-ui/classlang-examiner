"""
test_lexer.py - tests for Phase 1, the tokenizer.

Run from the ClassLang folder:  python -m unittest discover tests -v
"""

import os
import unittest

from compiler.errors import ErrorHandler
from compiler.lexer import Lexer

# tests/ and samples/ are side by side, so go up one folder and into samples/.
PROJECT_FOLDER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SAMPLES_FOLDER = os.path.join(PROJECT_FOLDER, "samples")


def tokenize(source):
    """Tokenize some source text. Returns (tokens, list of errors)."""
    errors = ErrorHandler()
    tokens = Lexer(errors).run(source)
    return tokens, errors.errors


class LexerTestCase(unittest.TestCase):
    """Two checks that all the test classes below share."""

    def check_tokens(self, source, expected):
        """source must give exactly these (type, value) pairs and no errors.
        The EOF token at the end is checked here, so tests do not list it."""
        tokens, errors = tokenize(source)
        pairs = [(token.type.value, token.value) for token in tokens]
        self.assertEqual(pairs, expected + [("EOF", "")])
        self.assertEqual(errors, [])

    def check_error(self, source, message, col):
        """source must give exactly one error: this message, line 1, this col.
        Returns the token values, to check that the tokenizer kept going."""
        tokens, errors = tokenize(source)
        self.assertEqual([str(error) for error in errors],
                         [f"[Tokenizer] Line 1, Col {col}: {message}"])
        return [token.value for token in tokens]


class TestSamples(LexerTestCase):

    def test_all_samples_have_no_errors(self):
        names = sorted(os.listdir(SAMPLES_FOLDER))
        self.assertEqual(len(names), 10)   # 10 since Step 4 added 10_factorial.txt
        for name in names:
            with self.subTest(sample=name):   # names the sample if it fails
                with open(os.path.join(SAMPLES_FOLDER, name), encoding="utf-8") as f:
                    tokens, errors = tokenize(f.read())
                self.assertEqual(errors, [])
                self.assertEqual(tokens[-1].type.value, "EOF")


class TestLongestMatch(LexerTestCase):

    def test_prefix_increment(self):
        self.check_tokens("+++i", [("INCDEC", "+++"), ("IDENTIFIER", "i")])

    def test_postfix_increment(self):
        self.check_tokens("i+++", [("IDENTIFIER", "i"), ("INCDEC", "+++")])

    def test_add_and_store(self):
        self.check_tokens("a ++= 5", [
            ("IDENTIFIER", "a"), ("ASSIGN", "++="), ("NUMBER", "5")])

    def test_less_or_equal(self):
        self.check_tokens("x ?<= 3", [
            ("IDENTIFIER", "x"), ("COMPARE", "?<="), ("NUMBER", "3")])

    def test_store(self):
        self.check_tokens("x := 5", [
            ("IDENTIFIER", "x"), ("ASSIGN", ":="), ("NUMBER", "5")])

    def test_option_arrow(self):
        self.check_tokens("option 1 => [ ]", [
            ("KEYWORD", "option"), ("NUMBER", "1"), ("ARROW", "=>"),
            ("BRACKET", "["), ("BRACKET", "]")])

    def test_negative_number_is_two_tokens(self):
        self.check_tokens("--5", [("ARITH", "--"), ("NUMBER", "5")])


class TestWordsAndNumbers(LexerTestCase):

    def test_announce_upper_is_one_token(self):
        self.check_tokens("announce! `hi`$", [
            ("KEYWORD", "announce!"), ("TEXT", "hi"), ("END", "$")])

    def test_announce_lower_is_one_token(self):
        self.check_tokens("announce~ `HI`$", [
            ("KEYWORD", "announce~"), ("TEXT", "HI"), ("END", "$")])

    def test_type_keyword_and_identifier(self):
        self.check_tokens("marks test _score1 Marks", [
            ("TYPE", "marks"), ("KEYWORD", "test"),
            ("IDENTIFIER", "_score1"), ("IDENTIFIER", "Marks")])

    def test_numbers(self):
        self.check_tokens("85 3.14", [("NUMBER", "85"), ("NUMBER", "3.14")])

    def test_line_and_column(self):
        tokens, errors = tokenize("marks x\n  x := 5$")
        places = [(token.value, token.line, token.col) for token in tokens]
        self.assertEqual(places, [
            ("marks", 1, 1), ("x", 1, 7),
            ("x", 2, 3), (":=", 2, 5), ("5", 2, 8), ("$", 2, 9), ("", 2, 10)])


class TestCommentsAndText(LexerTestCase):

    def test_line_comment(self):
        self.check_tokens("x @ note ; # {\ny", [
            ("IDENTIFIER", "x"), ("IDENTIFIER", "y")])

    def test_block_comment(self):
        self.check_tokens("x @@ block\n ; over lines @@ y", [
            ("IDENTIFIER", "x"), ("IDENTIFIER", "y")])

    def test_text_keeps_symbols(self):
        self.check_tokens("`Cost: 5$ [ok] @ 'shop'`", [
            ("TEXT", "Cost: 5$ [ok] @ 'shop'")])

    def test_empty_text(self):
        self.check_tokens("``", [("TEXT", "")])


class TestErrors(LexerTestCase):
    """One test for each error message. Each one also checks that the tokens
    around the mistake are still found."""

    def test_semicolon(self):
        values = self.check_error(
            "x ; y", "`;` is not used in ClassLang. End the line with `$`", 3)
        self.assertEqual(values, ["x", "y", ""])

    def test_curly_braces(self):
        for brace in "{}":
            with self.subTest(brace=brace):
                values = self.check_error(
                    f"x {brace} y",
                    "`{ }` is not used in ClassLang. Blocks use `[ ]`", 3)
                self.assertEqual(values, ["x", "y", ""])

    def check_single_operator(self, char, hint):
        """Shared by the six tests below, which differ only in the symbol."""
        values = self.check_error(
            f"x {char} y", f"`{char}` alone is not a ClassLang symbol. {hint}", 3)
        self.assertEqual(values, ["x", "y", ""])

    def test_single_plus(self):
        self.check_single_operator("+", "Use `++` to add")

    def test_single_minus(self):
        self.check_single_operator("-", "Use `--` to subtract")

    def test_single_star(self):
        self.check_single_operator("*", "Use `**` to multiply")

    def test_single_slash(self):
        self.check_single_operator("/", "Use `//` to divide")

    def test_single_percent(self):
        self.check_single_operator("%", "Use `%%` to find the remainder")

    def test_single_caret(self):
        self.check_single_operator("^", "Use `^^` to raise to a power")

    def test_single_equals(self):
        self.check_single_operator("=", "Use `:=` to store or `?=` to compare")

    def test_question_mark_alone(self):
        values = self.check_error("x ? y", "`?` must be followed by = ! < or >", 3)
        self.assertEqual(values, ["x", "y", ""])

    def test_comma(self):
        values = self.check_error(
            "x , y", "ClassLang has no comma. Separate items with `:`", 3)
        self.assertEqual(values, ["x", "y", ""])

    def test_quotes(self):
        for quote in "\"'":
            with self.subTest(quote=quote):
                values = self.check_error(
                    f"x {quote} y", "Text goes between backticks, like `Ali`", 3)
                self.assertEqual(values, ["x", "y", ""])

    def test_text_not_closed(self):
        values = self.check_error(
            "x `Ali, hello$\ny", "Text started but never closed with a backtick", 3)
        self.assertEqual(values, ["x", "y", ""])   # the next line is still read

    def test_text_must_close_on_the_same_line(self):
        # The backtick on line 2 must not close the text that began on line 1.
        values = self.check_error(
            "announce `Hi$\nannounce `Bye`$",
            "Text started but never closed with a backtick", 10)
        self.assertEqual(values, ["announce", "announce", "Bye", "$", ""])

    def test_block_comment_not_closed(self):
        values = self.check_error(
            "x @@ my note\ny", "Note opened with `@@` but never closed", 3)
        self.assertEqual(values, ["x", "y", ""])   # the next line is still read

    def test_any_other_character(self):
        values = self.check_error("x # y", "`#` is not allowed in class", 3)
        self.assertEqual(values, ["x", "y", ""])

    def test_one_run_shows_every_error(self):
        tokens, errors = tokenize("marks x = 5;\nx , #")
        self.assertEqual([(error.line, error.col) for error in errors],
                         [(1, 9), (1, 12), (2, 3), (2, 5)])


if __name__ == "__main__":
    unittest.main()
