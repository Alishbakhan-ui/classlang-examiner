"""
test_symbol_table.py - Step 4: the chained symbol tables.

Run from the ClassLang folder:  python -m unittest discover tests -v
"""

import unittest

from compiler.errors import ErrorHandler
from compiler.lexer import Lexer
from compiler.parser import Parser
from compiler.semantic import SemanticAnalyzer
from compiler.symbol_table import (ARRAY, CONSTANT, FUNCTION, LIST, PARAMETER, ROLL_COUNTER,
                                   VARIABLE, ScopeStack)


def tables_of(source):
    """The ScopeStack the semantic analyzer filled for this program."""
    errors = ErrorHandler(source)
    tree = Parser(errors).run(Lexer(errors).run(source))
    return SemanticAnalyzer(errors).run(tree).scopes


class TestScopeStack(unittest.TestCase):
    """The tables on their own, without the analyzer."""

    def setUp(self):
        self.scopes = ScopeStack()                       # starts with Global
        self.scopes.declare("PASS", CONSTANT, "marks", 1, 1)
        self.scopes.open("lecture", "function", 2)
        self.scopes.declare("x", VARIABLE, "marks", 3, 5)
        self.scopes.open("test (line 4)", "block", 4)
        self.scopes.declare("y", VARIABLE, "text", 5, 9)

    def test_lookup_goes_up_through_the_parents(self):
        self.assertEqual(self.scopes.lookup("y").line, 5)      # this table
        self.assertEqual(self.scopes.lookup("x").line, 3)      # the parent
        self.assertEqual(self.scopes.lookup("PASS").line, 1)   # Global
        self.assertIsNone(self.scopes.lookup("z"))

    def test_lookup_here_does_not_look_up(self):
        self.assertIsNotNone(self.scopes.current.lookup_here("y"))
        self.assertIsNone(self.scopes.current.lookup_here("x"))

    def test_chain_parent_and_depth(self):
        table = self.scopes.current
        self.assertEqual(table.chain(), ["Global", "lecture", "test (line 4)"])
        self.assertEqual(table.parent.name, "lecture")
        self.assertEqual(table.depth(), 2)
        self.assertIsNone(self.scopes.tables[0].parent)

    def test_closing_keeps_the_table(self):
        self.scopes.close()
        self.assertEqual(self.scopes.current.name, "lecture")
        self.assertIsNone(self.scopes.lookup("y"))             # out of scope now
        self.assertEqual(len(self.scopes.tables), 3)           # but still kept
        symbol, table = self.scopes.closed_symbol("y")
        self.assertEqual((symbol.name, table.name), ("y", "test (line 4)"))

    def test_ids_are_unique(self):
        ids = [symbol.id for symbol in self.scopes.all_symbols()]
        self.assertEqual(ids, [1, 2, 3])

    def test_visible_names(self):
        self.assertEqual(sorted(self.scopes.visible_names()), ["PASS", "x", "y"])


class TestFilledTables(unittest.TestCase):
    """The tables the semantic analyzer fills."""

    PROGRAM = """marks total := 0$
marks add<marks a : marks b> [
    answer a ++ b$
]
marks lecture<> [
    marks s(3)$
    marks list() := (1 : 2)$
    marks x$
    roll i from 1 to 3 [
        x := add<i : total>$
    ]
    test x ?> 2 [
        text note := `big`$
        announce note & s(0) & list(1)$
    ]
    answer 0$
]"""

    def setUp(self):
        self.scopes = tables_of(self.PROGRAM)

    def test_one_table_per_scope_global_first(self):
        names = [table.name for table in self.scopes.tables]
        self.assertEqual(names, ["Global", "add", "lecture", "roll i (line 9)", "test (line 12)"])
        parents = [table.parent.name if table.parent else None for table in self.scopes.tables]
        self.assertEqual(parents, [None, "Global", "Global", "lecture", "lecture"])

    def test_function_entry(self):
        add = self.scopes.find("add", "Global")
        self.assertEqual((add.kind, add.type, add.params), (FUNCTION, "marks", ["marks", "marks"]))
        self.assertEqual(add.details(), "<marks : marks> gives marks")

    def test_parameters_live_in_their_function(self):
        a = self.scopes.find("a", "add")
        self.assertEqual((a.kind, a.type, a.has_value), (PARAMETER, "marks", True))
        self.assertIsNone(self.scopes.find("a", "lecture"))

    def test_roll_counter_is_marks_in_its_loop_only(self):
        i = self.scopes.find("i")
        self.assertEqual((i.kind, i.type), (ROLL_COUNTER, "marks"))
        self.assertEqual([t.name for t in self.scopes.tables if "i" in t.symbols], ["roll i (line 9)"])

    def test_arrays_and_lists(self):
        s, numbers = self.scopes.find("s"), self.scopes.find("list")
        self.assertEqual((s.kind, s.size, s.type_text()), (ARRAY, 3, "marks(3)"))
        self.assertEqual((numbers.kind, numbers.size, numbers.type_text()), (LIST, None, "marks()"))

    def test_used_on_lines(self):
        self.assertEqual(self.scopes.find("total").used_on, [10])
        self.assertEqual(self.scopes.find("x").used_on, [10, 12])
        self.assertEqual(self.scopes.find("note").used_on, [14])

    def test_has_value_after_assignment(self):
        self.assertTrue(self.scopes.find("x").has_value)       # x := ... in the loop
        scopes = tables_of("marks lecture<> [\n    marks y$\n    answer 0$\n]")
        self.assertFalse(scopes.find("y").has_value)

    def test_all_tables_closed_after_the_check(self):
        self.assertTrue(all(not table.is_open for table in self.scopes.tables))


if __name__ == "__main__":
    unittest.main()
