"""
test_phase_tables.py - the symbol table and the errors inside every phase.

The symbol table has the same five columns in every phase (Name | Type |
Scope | Kind | Line) and each phase fills more of them (see
compiler/phase_tables.py). Each phase's Errors sub-tab shows only the errors
of that phase, each with an error type and a hint (compiler/error_types.py).

Run from the ClassLang folder:  python -m unittest discover tests -v
"""

import unittest
from pathlib import Path

from compiler.error_types import ERROR_TYPES, WARNING, type_and_fix
from compiler.errors import ErrorHandler
from compiler.lexer import Lexer
from compiler.parser import Parser
from compiler.phase_tables import lexical_rows, parser_rows, scope_chains, semantic_rows
from compiler.semantic import SemanticAnalyzer

FOLDER = Path(__file__).resolve().parent.parent      # the ClassLang folder
PHASES = [Lexer.name, Parser.name, SemanticAnalyzer.name]   # Tokenizer, Syntax, Semantic


def compile_file(name):
    """Run the three phases on a file, as the dashboard does."""
    source = (FOLDER / name).read_text(encoding="utf-8")
    errors = ErrorHandler(source)
    tokens = Lexer(errors).run(source)
    tree = Parser(errors).run(tokens)
    semantic = SemanticAnalyzer(errors).run(tree)
    return tokens, tree, semantic, errors


def columns(rows):
    """The five columns of each row: Name, Type, Scope, Kind, Line."""
    return [(row.name, row.type, row.scope, row.kind, row.line) for row in rows]


class TestLexicalTable(unittest.TestCase):
    """After the tokenizer: only Name and Line (first seen)."""

    def test_sum_has_its_names_and_lines(self):
        tokens, _, _, _ = compile_file("samples/07_sum.txt")
        self.assertEqual(columns(lexical_rows(tokens)), [("i", None, None, None, 2),
                                                         ("total", None, None, None, 3)])

    def test_hover_shows_every_line_of_a_name(self):
        tokens, _, _, _ = compile_file("samples/07_sum.txt")
        self.assertEqual([row.lines for row in lexical_rows(tokens)], [[2, 4, 5, 6], [3, 5, 8]])


class TestParserTable(unittest.TestCase):
    """After the parser: + Type and Kind; Line is the declared line."""

    def test_sum_adds_types_and_kinds(self):
        tokens, tree, _, _ = compile_file("samples/07_sum.txt")
        self.assertEqual(columns(parser_rows(tokens, tree)), [
            ("lecture", "marks", None, "function () → marks", 1),
            ("i", "marks", None, "variable", 2),
            ("total", "marks", None, "variable", 3),
        ])

    def test_every_kind_of_declaration(self):
        tokens, tree, _, _ = compile_file("broken_semantic.txt")
        rows = {}                                     # name -> its (type, kind) rows
        for row in parser_rows(tokens, tree):
            rows.setdefault(row.name, []).append((row.type, row.kind))
        self.assertEqual(rows["PASS"], [("marks", "constant")])
        self.assertEqual(rows["big"], [("marks", "array [5]")])
        self.assertEqual(rows["who"], [("text", "parameter")])
        self.assertEqual(rows["greet"], [("free", "function (text) → free")])
        self.assertEqual(rows["twice"], [("marks", "function (marks : marks) → marks")])
        self.assertEqual(rows["i"], [(None, "roll counter")])     # no type is written for it
        self.assertEqual(len(rows["score"]), 3)        # a parameter and two variables: 3 rows
        self.assertEqual(rows["scor"], [(None, None)])   # a mistake: never declared

    def test_the_semantic_analyzer_agrees(self):
        # every name the semantic analyzer knows has the same type and kind here
        tokens, tree, semantic, _ = compile_file("samples/07_sum.txt")
        parser = [(r.name, r.type, r.kind, r.line) for r in parser_rows(tokens, tree)]
        semantic = [(r.name, r.type, r.kind, r.line) for r in semantic_rows(semantic.scopes)]
        self.assertEqual(parser, semantic)


class TestSemanticTable(unittest.TestCase):
    """After the semantic analyzer: + Scope, in one flat table."""

    def test_sum_tables_are_the_same_as_before(self):
        # the chained tables of semantic.py that the flat table is read from
        _, _, semantic, _ = compile_file("samples/07_sum.txt")
        tables = [(t.id, t.name, t.kind, [(s.id, s.name, s.kind, s.type_text(), s.line, s.col,
                                            s.details(), s.has_value, s.used_on)
                                           for s in t.symbols.values()])
                  for t in semantic.scopes.tables]
        self.assertEqual(tables, [
            (0, "Global", "global", [(1, "lecture", "function", "marks", 1, 7,
                                      "<> gives marks", True, [])]),
            (1, "lecture", "function", [(2, "i", "variable", "marks", 2, 11, "", True, [4, 5, 6]),
                                        (3, "total", "variable", "marks", 3, 11, "", True, [5, 8])]),
            (2, "study (line 4)", "block", []),
        ])

    def test_sum_flat_table(self):
        _, _, semantic, _ = compile_file("samples/07_sum.txt")
        rows = semantic_rows(semantic.scopes)
        self.assertEqual(columns(rows), [
            ("lecture", "marks", "Global", "function () → marks", 1),
            ("i", "marks", "lecture", "variable", 2),
            ("total", "marks", "lecture", "variable", 3),
        ])
        self.assertEqual([row.lines for row in rows], [[], [4, 5, 6], [5, 8]])   # used on
        self.assertEqual(scope_chains(semantic.scopes), ["Global → lecture → study (line 4)"])

    def test_a_name_in_two_scopes_is_two_rows(self):
        _, _, semantic, _ = compile_file("broken_semantic.txt")
        rows = [(row.scope, row.line) for row in semantic_rows(semantic.scopes)
                if row.name == "name"]
        self.assertEqual(rows, [("lecture", 43), ("test (line 48)", 51)])


class TestPhaseErrors(unittest.TestCase):
    """Each error shows up only in the Errors sub-tab of its own phase."""

    def only_in_its_own_phase(self, errors):
        for message in errors.sorted_messages():
            for phase in PHASES:
                self.assertEqual(message in errors.of_phase(phase), message.phase == phase)
        # together the three sub-tabs show every message (as the Console does)
        together = sum(len(errors.of_phase(phase)) for phase in PHASES)
        self.assertEqual(together, len(errors.sorted_messages()))

    def test_broken(self):
        _, _, _, errors = compile_file("broken.txt")
        self.only_in_its_own_phase(errors)
        where = lambda phase: [(m.line, m.col) for m in errors.of_phase(phase)]
        self.assertEqual(where("Tokenizer"), [(3, 18), (8, 18)])
        self.assertEqual(where("Syntax"), [(2, 17), (3, 18), (4, 5), (8, 20)])
        self.assertEqual(where("Semantic"), [])     # skipped: fix the others first

    def test_broken_semantic(self):
        _, _, semantic, errors = compile_file("broken_semantic.txt")
        self.only_in_its_own_phase(errors)
        self.assertEqual(errors.of_phase("Tokenizer"), [])
        self.assertEqual(errors.of_phase("Syntax"), [])
        self.assertEqual(len(errors.of_phase("Semantic")), len(semantic.messages))


class TestCodeCell(unittest.TestCase):
    """The Code cell of an Errors table: the code, with the wrong part apart."""

    def parts(self, name):
        _, _, _, errors = compile_file(name)
        return [errors.code_parts(m) for m in errors.sorted_messages()]

    def test_broken(self):
        self.assertEqual(self.parts("broken.txt"), [
            ("marks x := 5", "", ""),                 # a missing $: nothing to mark
            ("announce `Hi`", ";", ""),
            ("announce `Hi`", ";", ""),
            ("", "anounce", " x$"),                    # the spaces at the start are left out
            ("marks y := 2 ", "+", " 3$"),
            ("marks y := 2 + ", "3", "$"),
        ])

    def test_the_comment_is_left_out(self):
        # line 11 ends with  @ error: grade2 does not answer on every path
        self.assertEqual(self.parts("broken_semantic.txt")[0], ("marks ", "grade2", "<marks score> ["))

    def test_an_at_inside_a_text_stays(self):
        source = "text t := `a@b` ; @ note"
        errors = ErrorHandler(source)
        Lexer(errors).run(source)
        self.assertEqual(errors.code_parts(errors.errors[0]), ("text t := `a@b` ", ";", ""))


class TestErrorTypes(unittest.TestCase):
    """Every message gets a short error type and a hint."""

    def test_every_message_gets_a_type_and_a_hint(self):
        for name in ["broken.txt", "broken_semantic.txt"]:
            _, _, _, errors = compile_file(name)
            for message in errors.sorted_messages():
                error_type, fix = type_and_fix(message)
                self.assertIn(error_type, ERROR_TYPES, message.message)
                self.assertTrue(fix, message.message)
                self.assertEqual(error_type == WARNING, message.is_warning)

    def test_broken(self):
        _, _, _, errors = compile_file("broken.txt")
        self.assertEqual([type_and_fix(m) for m in errors.sorted_messages()], [
            ("missing $", "End the line with $"),
            ("invalid character", "Write $ instead of ;"),
            ("missing $", "End the line with $"),
            ("misspelled word", "Write the word it suggests"),
            ("invalid character", "Write ++ to add"),
            ("missing $", "End the line with $"),
        ])

    def test_broken_semantic(self):
        _, _, _, errors = compile_file("broken_semantic.txt")
        types = [type_and_fix(m)[0] for m in errors.sorted_messages()]
        self.assertEqual(types, [
            "missing answer", WARNING, WARNING, "wrong answer type", "function call", WARNING,
            "undeclared name", "declared twice", "scope error", "scope error", "built-in name",
            "constant changed", "loop", "type mismatch", "type mismatch", "type mismatch",
            "type mismatch", "array size/index", "empty value", "function call", "loop", "loop",
            "type mismatch", "function call", "quiz", "divide by zero", "array size/index",
            "array size/index", "quiz", "type mismatch", WARNING, WARNING, WARNING, WARNING,
        ])

    def test_lexical_types(self):
        for source, expected in [("marks x := 3.$", ("bad number", "A number cannot end with a point: write 3.0")),
                                 ("text t := `Ali$", ("unclosed text", "Text must end with ` on the same line")),
                                 ("marks x := 5;", ("invalid character", "Write $ instead of ;"))]:
            errors = ErrorHandler(source)
            Lexer(errors).run(source)
            self.assertEqual(type_and_fix(errors.errors[0]), expected)

    def test_syntax_types(self):
        for source, expected in [("marks lecture<> [ marks x := 5$", "missing ]"),
                                 ("marks lecture< [ ]", "missing >")]:
            errors = ErrorHandler(source)
            Parser(errors).run(Lexer(errors).run(source))
            self.assertEqual(type_and_fix(errors.errors[0])[0], expected, errors.errors[0].message)


if __name__ == "__main__":
    unittest.main()
