"""
test_parser.py - tests for Phase 2, the syntax analyzer.

Run from the ClassLang folder:  python -m unittest discover tests -v
"""

import contextlib
import io
import os
import unittest

from compiler.ast_nodes import (
    ArrayDecl, Ask, Assign, BinaryOp, Break, Call, CallStmt, DoWhile, Function,
    If, IncDec, Index, Literal, Name, Output, Promote, Quiz, Roll, Skip,
    UnaryOp, VarDecl, print_tree,
)
from compiler.errors import ErrorHandler
from compiler.lexer import Lexer
from compiler.parser import Parser

# tests/ and samples/ are side by side, so go up one folder and into samples/.
PROJECT_FOLDER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SAMPLES_FOLDER = os.path.join(PROJECT_FOLDER, "samples")


def parse(source):
    """Tokenize and parse a whole program. Returns (tree, list of errors)."""
    errors = ErrorHandler()
    tokens = Lexer(errors).run(source)
    tree = Parser(errors).run(tokens)
    return tree, errors.errors


def show(node):
    """Write an expression with ( ) around every operation, so that a test can
    see what is done first:  3 ++ 4 ** 5  becomes  (3 ++ (4 ** 5))"""
    if isinstance(node, BinaryOp):
        return f"({show(node.left)} {node.operator} {show(node.right)})"
    if isinstance(node, UnaryOp):
        return f"({node.operator} {show(node.operand)})"
    if isinstance(node, IncDec) and node.is_prefix:
        return f"({node.operator}{show(node.target)})"
    if isinstance(node, IncDec):
        return f"({show(node.target)}{node.operator})"
    if isinstance(node, Literal):
        return node.value
    if isinstance(node, Name):
        return node.name
    if isinstance(node, Index):
        return f"{node.name}({show(node.index)})"
    if isinstance(node, Call):
        return f"{node.name}<{' : '.join(show(arg) for arg in node.args)}>"
    raise ValueError(f"show does not know {node}")


class ParserTestCase(unittest.TestCase):
    """Checks that the test classes below share."""

    def parse_body(self, statements):
        """Put the statements on line 2 of a lecture. There must be no errors.
        Returns the list of statement nodes."""
        tree, errors = parse(f"marks lecture<> [\n{statements}\n]")
        self.assertEqual(errors, [])
        return tree.items[0].body

    def check_expr(self, source, expected):
        """Parse one expression and compare its shape (see show)."""
        statements = self.parse_body(f"x := {source}$")
        self.assertEqual(show(statements[0].value), expected)

    def check_errors(self, source, expected):
        """The whole program must give exactly these (line, col, message)."""
        tree, errors = parse(source)
        self.assertEqual([(e.line, e.col, e.message) for e in errors], expected)
        for error in errors:
            self.assertEqual(error.phase, "Syntax")
        return tree

    def check_body_error(self, statements, line, col, message):
        """The same for one error in statements that start on line 2."""
        return self.check_errors(f"marks lecture<> [\n{statements}\n]",
                                 [(line, col, message)])


class TestSamples(ParserTestCase):

    def test_all_samples_have_no_errors(self):
        names = sorted(os.listdir(SAMPLES_FOLDER))
        self.assertEqual(len(names), 10)   # 10 since Step 4 added 10_factorial.txt
        for name in names:
            with self.subTest(sample=name):   # names the sample if it fails
                with open(os.path.join(SAMPLES_FOLDER, name), encoding="utf-8") as f:
                    tree, errors = parse(f.read())
                self.assertEqual(errors, [])
                self.assertEqual(tree.items[-1].name, "lecture")


class TestPrecedence(ParserTestCase):

    def test_multiply_before_add(self):
        self.check_expr("3 ++ 4 ** 5", "(3 ++ (4 ** 5))")

    def test_group_first(self):
        self.check_expr("<3 ++ 4> ** 5", "((3 ++ 4) ** 5)")

    def test_power_is_right_to_left(self):
        self.check_expr("2 ^^ 3 ^^ 2", "(2 ^^ (3 ^^ 2))")     # 2 ^^ 9

    def test_subtract_is_left_to_right(self):
        self.check_expr("9 -- 4 -- 2", "((9 -- 4) -- 2)")

    def test_not_is_above_the_comparison(self):
        self.check_expr("not score ?>= 50", "(not (score ?>= 50))")

    def test_and_before_or(self):
        self.check_expr("a ?> 0 and b ?< 5 or c", "(((a ?> 0) and (b ?< 5)) or c)")

    def test_join_is_last(self):
        self.check_expr("a & b ++ 1", "(a & (b ++ 1))")

    def test_negative(self):
        self.check_expr("--2 ^^ 2", "(-- (2 ^^ 2))")          # ^^ binds tighter
        self.check_expr("a -- --5", "(a -- (-- 5))")


class TestExpressions(ParserTestCase):

    def test_nested_call(self):
        self.check_expr("fToC<cToF<temp>>", "fToC<cToF<temp>>")

    def test_call_with_inputs(self):
        self.check_expr("add<3 : 4 ++ 1>", "add<3 : (4 ++ 1)>")

    def test_call_with_no_inputs(self):
        self.check_expr("show<>", "show<>")
        statement = self.parse_body("show<>$")[0]
        self.assertIsInstance(statement, CallStmt)
        self.assertEqual(statement.call.args, [])

    def test_index(self):
        self.check_expr("s(0)", "s(0)")

    def test_prefix_increment(self):
        self.check_expr("+++i ++ 1", "((+++i) ++ 1)")

    def test_postfix_increment(self):
        self.check_expr("i+++ ++ 1", "((i+++) ++ 1)")

    def test_ask(self):
        statements = self.parse_body("x := ask `Marks?`$ y := ask$")
        self.assertIsInstance(statements[0].value, Ask)
        self.assertEqual(statements[0].value.prompt, "Marks?")
        self.assertIsNone(statements[1].value.prompt)

    def test_text_is_never_a_symbol_or_word(self):
        # Text that looks like $ or ] or a keyword must stay a text value.
        self.check_expr("`$` & `]` & `retest`", "(($ & ]) & retest)")


class TestStatements(ParserTestCase):

    def test_several_names(self):
        node = self.parse_body("marks a : b := 3$")[0]
        self.assertIsInstance(node, VarDecl)
        self.assertEqual((node.type, node.names, show(node.value), node.is_rule),
                         ("marks", ["a", "b"], "3", False))

    def test_rule(self):
        node = self.parse_body("rule marks PASS := 50$")[0]
        self.assertEqual((node.names, show(node.value), node.is_rule),
                         (["PASS"], "50", True))

    def test_list_with_values(self):
        node = self.parse_body("marks s() := (45 : 88)$")[0]
        self.assertIsInstance(node, ArrayDecl)
        self.assertIsNone(node.size)
        self.assertEqual([show(value) for value in node.values], ["45", "88"])

    def test_array_with_size(self):
        node = self.parse_body("marks s(5)$")[0]
        self.assertIsInstance(node, ArrayDecl)
        self.assertEqual((node.name, node.size, node.values), ("s", "5", None))

    def test_assignments(self):
        nodes = self.parse_body("x ++= 5$ s(1) := 90$")
        self.assertIsInstance(nodes[0], Assign)
        self.assertEqual((show(nodes[0].target), nodes[0].operator), ("x", "++="))
        self.assertEqual((show(nodes[1].target), nodes[1].operator), ("s(1)", ":="))

    def test_change_by_one(self):
        nodes = self.parse_body("i+++$ ---i$ s(0)+++$ promote i$")
        self.assertEqual([show(node) for node in nodes[:3]],
                         ["(i+++)", "(---i)", "(s(0)+++)"])
        self.assertIsInstance(nodes[3], Promote)

    def test_if_with_all_parts(self):
        node = self.parse_body(
            "test a [ skip$ ] retest b [ ] retest c [ ] otherwise [ break$ ]")[0]
        self.assertIsInstance(node, If)
        self.assertIsInstance(node.body[0], Skip)
        self.assertEqual([show(part.condition) for part in node.retests], ["b", "c"])
        self.assertIsInstance(node.otherwise[0], Break)

    def test_roll_by_negative(self):
        node = self.parse_body("roll i from 5 to 1 by --1 [ announce i$ ]")[0]
        self.assertIsInstance(node, Roll)
        self.assertEqual((node.counter, show(node.start), show(node.end), show(node.step)),
                         ("i", "5", "1", "(-- 1)"))
        self.assertIsInstance(node.body[0], Output)

    def test_roll_without_by(self):
        self.assertIsNone(self.parse_body("roll i from 1 to 3 [ ]")[0].step)

    def test_quiz(self):
        node = self.parse_body(
            "quiz day [ option 1 => [ ] option 6 : 7 => [ skip$ ] others => [ ] ]")[0]
        self.assertIsInstance(node, Quiz)
        self.assertEqual([show(value) for value in node.options[1].values], ["6", "7"])
        self.assertIsInstance(node.options[1].body[0], Skip)
        self.assertEqual(node.others, [])

    def test_homework(self):
        node = self.parse_body("homework [ promote i$ ] study i ?<= 5$")[0]
        self.assertIsInstance(node, DoWhile)
        self.assertEqual(show(node.condition), "(i ?<= 5)")

    def test_function_with_inputs(self):
        tree, errors = parse("marks add<marks a : text b> [ answer a$ ]\n"
                             "free greet<> [ answer$ ]\nmarks lecture<> [ ]")
        self.assertEqual(errors, [])
        add = tree.items[0]
        self.assertIsInstance(add, Function)
        self.assertEqual([(p.type, p.name) for p in add.params],
                         [("marks", "a"), ("text", "b")])
        self.assertIsNone(tree.items[1].body[0].value)

    def test_print_tree(self):
        tree, errors = parse("marks lecture<> [ text name := ask `Your name?`$ report$ ]")
        output = io.StringIO()
        with contextlib.redirect_stdout(output):     # catch what is printed
            print_tree(tree)
        self.assertEqual(output.getvalue(),
                         'Program\n'
                         '└── Function lecture : marks\n'
                         '    ├── VarDecl text name\n'
                         '    │   └── Ask "Your name?"\n'
                         '    └── Report\n')


class TestErrors(ParserTestCase):
    """One test for each error message. Every test also makes sure that one
    mistake gives one error, and not a row of wrong ones after it."""

    def test_missing_end(self):
        # Reported where the $ belongs: on line 2, right after the 5.
        self.check_body_error(
            "marks x := 5\nannounce x$", 2, 13,
            "Homework incomplete! `$` missing at the end of the line")

    def test_missing_end_before_bracket(self):
        self.check_body_error(
            "test x [ answer ]", 2, 16,
            "Homework incomplete! `$` missing at the end of the line")

    def test_no_lecture(self):
        self.check_errors("marks add<> [ answer 1$ ]", [
            (1, 26, "No lecture found! Every program needs `marks lecture<> [ ]`")])

    def test_block_never_closed(self):
        self.check_errors("marks lecture<> [\nanswer 0$\n", [
            (1, 17, "A `[` was opened but never closed")])

    def test_block_never_closed_before_the_next_function(self):
        self.check_errors("marks one<> [\nanswer 1$\nmarks lecture<> [ ]", [
            (1, 13, "A `[` was opened but never closed")])

    def test_angle_never_closed(self):
        message = "A `<` was opened but never closed"
        self.check_body_error("x := add<3 : 4$", 2, 9, message)     # a call
        self.check_body_error("x := <3 ++ 4 ** 5$", 2, 6, message)  # a group
        self.check_errors("marks lecture< [ ]", [(1, 14, message)])

    def test_colon_after_option(self):
        self.check_body_error(
            "quiz day [ option 1 : [ skip$ ] option 2 => [ ] ]", 2, 21,
            "Option labels end with `=>`, like `option 1 => [ ... ]`")

    def test_option_without_block(self):
        self.check_body_error(
            "quiz day [ option 1 => announce `Monday`$ option 2 => [ ] ]", 2, 24,
            "An option needs a block: `option 1 => [ ... ]`")

    def test_retest_without_test(self):
        self.check_body_error("retest x ?> 5 [ skip$ ] otherwise [ ]", 2, 1,
                              "A retest needs a test first")

    def test_reserved_word_as_name(self):
        message = "`text` is a reserved word. Choose another name"
        self.check_body_error("marks text := 5$", 2, 7, message)
        self.check_body_error("text := 5$", 2, 1, message)

    def test_promote_in_expression(self):
        self.check_body_error(
            "x := promote a$", 2, 6,
            "`promote` must be on its own line. Use `+++a` inside an expression")

    def test_demote_in_expression(self):
        self.check_body_error(
            "x := demote a$", 2, 6,
            "`demote` must be on its own line. Use `---a` inside an expression")

    def test_misspelled_keyword(self):
        tree = self.check_body_error(
            "anounce `hi`$", 2, 1, "`anounce` not found. Did you mean `announce`?")
        self.assertIsInstance(tree.items[0].body[0], Output)

    def test_variable_close_to_a_keyword_is_fine(self):
        self.parse_body("tests := 5$ rolls+++$ asked<1>$")

    def test_anything_else(self):
        self.check_body_error("roll i to 5 [ ]", 2, 8,
                              "Expected `from` but found `to`")
        self.check_body_error("announce $", 2, 10,
                              "Expected a value but found `$`")

    def test_function_after_lecture(self):
        self.check_errors("marks lecture<> [ ]\nmarks one<> [ ]", [
            (2, 1, "Expected the end of the program after `lecture` but found `marks`")])


class TestRecovery(ParserTestCase):
    """After an error the parser must go on and find the next one."""

    def test_two_different_errors(self):
        self.check_errors(
            "marks lecture<> [\n"
            "    marks roll := 5$\n"
            "    announce `fine`$\n"
            "    announce `no end`\n"
            "]", [
                (2, 11, "`roll` is a reserved word. Choose another name"),
                (4, 22, "Homework incomplete! `$` missing at the end of the line")])

    def test_error_in_condition_and_in_its_block(self):
        self.check_errors(
            "marks lecture<> [\n"
            "    test x ?> [\n"
            "        marks y := $\n"
            "    ] otherwise [ ]\n"
            "    answer 0$\n"
            "]", [
                (2, 15, "Expected a value but found `[`"),
                (3, 20, "Expected a value but found `$`")])

    def test_missing_opening_bracket(self):
        self.check_body_error("test x ?> 5\nskip$\n]\nanswer 0$", 3, 1,
                              "Expected `[` but found `skip`")

    def test_bracket_missing_in_an_option(self):
        # The options after the broken one must still belong to the quiz.
        self.check_body_error(
            "quiz day [ option 1 => skip$ ] option 2 => [ ] others => [ ] ]", 2, 24,
            "An option needs a block: `option 1 => [ ... ]`")
        self.check_body_error(
            "quiz day [ option 1 => [ skip$ option 2 => [ ] others => [ ] ]", 2, 24,
            "A `[` was opened but never closed")

    def test_extra_closing_bracket(self):
        self.check_errors("marks lecture<> [ ] ]", [
            (1, 21, "Expected the end of the program after `lecture` but found `]`")])


if __name__ == "__main__":
    unittest.main()
