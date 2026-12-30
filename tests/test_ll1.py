"""
test_ll1.py - tests for Step 3B: the LL(1) parser (compiler/ll1.py) and the
trace mode of the recursive descent parser (compiler/parser.py).

Run from the ClassLang folder:  python -m unittest discover tests -v
"""

import os
import unittest

from compiler.ast_nodes import print_tree
from compiler.errors import ErrorHandler
from compiler.grammar import EPSILON, END, classlang_analysis
from compiler.lexer import Lexer
from compiler.ll1 import LL1Parser, parse_notes_example
from compiler.parser import Parser

# tests/ and samples/ are side by side, so go up one folder and into samples/.
PROJECT_FOLDER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SAMPLES_FOLDER = os.path.join(PROJECT_FOLDER, "samples")


def read(path):
    with open(path, encoding="utf-8-sig") as f:
        return f.read()


def samples():
    """(name, source) for every sample program."""
    return [(name, read(os.path.join(SAMPLES_FOLDER, name)))
            for name in sorted(os.listdir(SAMPLES_FOLDER))]


def ll1(source):
    """Tokenize and run the LL(1) parser. Returns (result, tokens)."""
    errors = ErrorHandler(source)
    tokens = Lexer(errors).run(source)
    return LL1Parser(errors).run(tokens), tokens


def leaves(node):
    """The terminals at the bottom of the tree, from left to right (no ε)."""
    if not node.children:
        return [] if node.symbol == EPSILON else [node]
    return [leaf for child in node.children for leaf in leaves(child)]


def rd(source, trace):
    """Run the recursive descent parser. Returns (parser, tree, error texts)."""
    errors = ErrorHandler(source)
    tokens = Lexer(errors).run(source)
    parser = Parser(errors, trace=trace)
    tree = parser.run(tokens)
    return parser, tree, [str(e) for e in errors.errors]


def tree_text(tree):
    """What print_tree prints, as one string."""
    import contextlib
    import io
    buffer = io.StringIO()
    with contextlib.redirect_stdout(buffer):
        print_tree(tree)
    return buffer.getvalue()


class AcceptTests(unittest.TestCase):

    def test_all_samples_are_accepted(self):
        self.assertEqual(len(samples()), 10)   # 10 since Step 4 added 10_factorial.txt
        for name, source in samples():
            with self.subTest(name):
                result, _ = ll1(source)
                self.assertTrue(result.accepted, str(result.error))
                self.assertIsNone(result.error)

    def test_tree_reads_back_as_the_program(self):
        """The leaves of the parse tree are exactly the tokens, in order."""
        for name, source in samples():
            with self.subTest(name):
                result, tokens = ll1(source)
                self.assertEqual([leaf.token for leaf in leaves(result.tree)], tokens[:-1])

    def test_steps(self):
        result, tokens = ll1(read(os.path.join(SAMPLES_FOLDER, "07_sum.txt")))
        first, last = result.steps[0], result.steps[-1]
        self.assertEqual(first.stack, ["Program", END])
        self.assertEqual(first.action, "2: Program → marks Program'")
        self.assertEqual(last.stack, [END])
        self.assertEqual(last.action, "accept")
        matches = [s for s in result.steps if s.action.startswith("match")]
        self.assertEqual(len(matches), len(tokens) - 1)       # every token but EOF

    def test_epsilon_in_the_tree(self):
        result, _ = ll1("marks lecture<> [ ]")
        program_rest = result.tree.children[1]                # Program'
        block = program_rest.children[3]
        self.assertEqual([c.symbol for c in block.children], ["[", "Statements", "]"])
        self.assertEqual(block.children[1].children[0].symbol, EPSILON)

    def test_used_cells_are_in_the_table(self):
        result, _ = ll1(read(os.path.join(SAMPLES_FOLDER, "06_day_of_week.txt")))
        self.assertTrue(result.used_cells)
        self.assertLessEqual(result.used_cells, set(classlang_analysis().table))


class RejectTests(unittest.TestCase):

    def check(self, source, line, col, message):
        result, _ = ll1(source)
        self.assertFalse(result.accepted)
        self.assertEqual(str(result.error), f"[LL(1)] Line {line}, Col {col}: {message}")
        self.assertTrue(result.steps[-1].action.startswith("error: "))

    def test_missing_end_of_statement(self):
        """broken.txt: the $ after  marks x := 5  is missing on line 2."""
        self.check(read(os.path.join(PROJECT_FOLDER, "broken.txt")), 2, 17,
                   "expected `$` but found `announce`")

    def test_wrong_tokens(self):
        cases = [
            ("marks lecture<> [\n    marks x := := 5$\n]", 2, 16,
             "expected the start of Expr but found `:=`"),
            ("marks lecture<> [\n    announce 1$\n    roll i from 1 by 2 [ ]\n]", 3, 19,
             "expected `to` but found `by`"),
            ("marks lecture<> [\n    quiz x [\n        option 1 [ ]\n    ]\n]", 3, 18,
             "expected `=>` but found `[`"),
            ("marks lecture<> [ answer 0$ ]\nmarks y$", 2, 1,
             "expected the end of the program but found `marks`"),
        ]
        for source, line, col, message in cases:
            with self.subTest(source):
                self.check(source, line, col, message)

    def test_no_lecture(self):
        self.check("marks x := 5$", 1, 14,
                   "expected the start of Program but found the end of the program")


class TraceTests(unittest.TestCase):

    def test_unary_calls_itself(self):
        parser, _, errors = rd("marks lecture<> [ announce --5$ ]", trace=True)
        self.assertEqual(errors, [])
        self.assertIn("parse_unary", parser.self_calls)
        self.assertEqual(parser.call_counts[("parse_unary", "parse_unary")], 1)
        parser, _, _ = rd("marks lecture<> [ announce -- --5$ ]", trace=True)
        self.assertEqual(parser.call_counts[("parse_unary", "parse_unary")], 2)

    def test_no_self_call_without_a_minus(self):
        parser, _, _ = rd("marks lecture<> [ announce 5$ ]", trace=True)
        self.assertNotIn("parse_unary", parser.self_calls)

    def test_trace_does_not_change_the_tree(self):
        programs = samples() + [("broken.txt", read(os.path.join(PROJECT_FOLDER, "broken.txt")))]
        for name, source in programs:
            with self.subTest(name):
                _, plain_tree, plain_errors = rd(source, trace=False)
                _, traced_tree, traced_errors = rd(source, trace=True)
                self.assertEqual(tree_text(traced_tree), tree_text(plain_tree))
                self.assertEqual(traced_errors, plain_errors)

    def test_trace_is_complete(self):
        """Every enter has its exit, and every token but EOF is matched once."""
        source = read(os.path.join(SAMPLES_FOLDER, "02_temperature.txt"))
        parser, _, _ = rd(source, trace=True)
        kinds = [event.kind for event in parser.trace]
        self.assertEqual(kinds.count("enter"), kinds.count("exit"))
        self.assertEqual(parser.trace[0].name, "parse_program")
        self.assertEqual(parser.trace[-1].name, "parse_program")
        matched = [event.name for event in parser.trace if event.kind == "match"]
        self.assertEqual(matched, [t.value for t in parser.tokens[:-1]])

    def test_trace_is_off_by_default(self):
        parser, _, _ = rd("marks lecture<> [ announce --5$ ]", trace=False)
        self.assertEqual(parser.trace, [])
        self.assertEqual(parser.call_counts, {})


def shape(node):
    """A tree as one line: E(T(F(id) T'(ε)) ...)"""
    if not node.children:
        return node.symbol
    return f"{node.symbol}({' '.join(shape(child) for child in node.children)})"


class TestNotesExample(unittest.TestCase):
    def test_id_plus_id_gives_the_tree_of_the_notes(self):
        _, result = parse_notes_example()
        self.assertTrue(result.accepted)
        self.assertEqual(shape(result.tree),
                         "E(T(F(id) T'(ε)) E'(+ T(F(id) T'(ε)) E'(ε)))")

    def test_leaves_keep_their_tokens(self):
        _, result = parse_notes_example()
        plus = result.tree.children[1].children[0]
        self.assertEqual((plus.token.value, plus.token.col), ("+", 4))


if __name__ == "__main__":
    unittest.main()
