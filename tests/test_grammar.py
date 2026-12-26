"""
test_grammar.py - tests for Step 3B, the grammar analysis (compiler/grammar.py).

Run from the ClassLang folder:  python -m unittest discover tests -v
"""

import unittest

from compiler.grammar import (
    CLASS_TERMINALS, END, EPSILON, analyze, build_table, classlang_analysis,
    first_sets, follow_sets, left_recursive, nullable_set, parse_grammar,
    remove_left_recursion, rule_lines, same_start,
)
from compiler.tokens import ANNOUNCE_FORMS, RESERVED_WORDS, SYMBOL_TYPES

# Hand-checked sets, worked out on paper from the final grammar.
# Everything an expression can start with:
EXPR_FIRST = {"not", "--", "+++", "---", "NUMBER", "TEXT", "present", "absent",
              "empty", "newline", "ask", "IDENTIFIER", "<"}
# What can come after a whole expression: $ (end of a statement), ) (index, list),
# > (group, call), : (between inputs or items), [ (test, quiz, study, roll ...),
# and the words in the middle of roll and revise.
EXPR_FOLLOW = {"$", ")", ">", ":", "[", "to", "by", "times"}
# Each level adds the operators of the levels around it (SPEC.md, Precedence).
ADDITIVE_FOLLOW = EXPR_FOLLOW | {"&", "or", "and", "?=", "?!", "?<", "?>", "?<=", "?>="}
UNARY_FOLLOW = ADDITIVE_FOLLOW | {"++", "--", "**", "//", "%%"}
PRIMARY_FOLLOW = UNARY_FOLLOW | {"^^", "+++", "---"}


class GrammarTestCase(unittest.TestCase):
    """The ClassLang analysis is made once and shared by all tests."""

    @classmethod
    def setUpClass(cls):
        cls.analysis = classlang_analysis()


class LeftRecursionTests(GrammarTestCase):

    def test_original_grammar_is_left_recursive(self):
        found = left_recursive(self.analysis.original)
        for name in ["Expr", "OrExpr", "AndExpr", "Equality", "Relation", "Additive",
                     "Term", "Statements", "ExprList"]:
            self.assertIn(name, found)

    def test_no_left_recursion_is_left(self):
        self.assertEqual(left_recursive(self.analysis.without_recursion), [])
        self.assertEqual(left_recursive(self.analysis.final), [])

    def test_note_for_additive(self):
        note = [n for n in self.analysis.recursion_notes if n.nonterminal == "Additive"][0]
        self.assertEqual(note.before, ["Additive → Additive ++ Term | Additive -- Term | Term"])
        self.assertEqual(note.after, ["Additive → Term Additive'",
                                      "Additive' → ++ Term Additive' | -- Term Additive' | ε"])

    def test_note_for_a_list(self):
        note = [n for n in self.analysis.recursion_notes if n.nonterminal == "Statements"][0]
        self.assertEqual(note.before, ["Statements → Statements Statement | ε"])
        self.assertEqual(note.after, ["Statements → Statement Statements | ε"])

    def test_indirect_left_recursion(self):
        """The textbook example: S -> A a | b,  A -> S d | c.
        A is left-recursive through S: A => S d => A a d."""
        grammar = parse_grammar("S -> A a | b\nA -> S d | c")
        self.assertEqual(left_recursive(grammar), ["S", "A"])
        result, notes = remove_left_recursion(grammar)
        self.assertEqual(left_recursive(result), [])
        self.assertIn("Indirect", notes[0].reason)
        self.assertEqual(notes[0].after, ["A → A a d | b d | c"])
        self.assertEqual(rule_lines(result, ["A", "A'"]),
                         ["A → b d A' | c A'", "A' → a d A' | ε"])


class NoteTests(GrammarTestCase):

    def test_every_note_is_correct(self):
        """Replay the notes, one after the other, starting from the original
        grammar. Every "before" must be exactly what the rule is at that moment,
        and after the last note every rule must be the one in the final grammar."""
        current = {name: line for name, line in
                   zip(self.analysis.original, rule_lines(self.analysis.original,
                                                          self.analysis.original))}
        notes = (self.analysis.recursion_notes + self.analysis.factoring_notes
                 + self.analysis.unreachable_notes)
        for note in notes:
            self.assertEqual(note.before, [current[note.nonterminal]], note.reason)
            if not note.after:
                del current[note.nonterminal]               # an unreachable rule
            for line in note.after:
                current[line.split(" → ")[0]] = line
        final = rule_lines(self.analysis.final, self.analysis.final)
        self.assertEqual(sorted(current.values()), sorted(final))

    def test_left_factoring_is_complete(self):
        """No rule has two productions that start with the same symbol."""
        for name, productions in self.analysis.final.items():
            self.assertIsNone(same_start(productions), name)

    def test_statements_starting_with_a_name_are_factored(self):
        """Assignment, call and postfix +++ all start with IDENTIFIER."""
        final = self.analysis.final
        self.assertIn(["IDENTIFIER", "Statement''"], final["Statement"])
        self.assertEqual(final["Statement''"], [["Target'", "Statement'"], ["<", "Call'", "$"]])
        self.assertEqual(final["Statement'"], [["AssignOp", "Expr", "$"], ["IncDec'"]])

    def test_lecture_is_factored(self):
        """marks x := 5$  and  marks lecture<>  share the start marks."""
        self.assertEqual(self.analysis.final["Program'"],
                         [["IDENTIFIER", "TopItem'", "Program"], ["lecture", "<", ">", "Block"]])


class FirstFollowTests(GrammarTestCase):

    def test_first_of_the_expression_levels(self):
        first = self.analysis.first
        for name in ["Expr", "OrExpr", "AndExpr", "NotExpr"]:
            self.assertEqual(first[name], EXPR_FIRST, name)
        for name in ["Equality", "Relation", "Additive", "Term", "Unary"]:
            self.assertEqual(first[name], EXPR_FIRST - {"not"}, name)
        self.assertEqual(first["Primary"], EXPR_FIRST - {"not", "--", "+++", "---"})
        self.assertEqual(first["Additive'"], {"++", "--", EPSILON})
        self.assertEqual(first["Term'"], {"**", "//", "%%", EPSILON})
        self.assertEqual(first["Postfix'"], {"+++", "---", EPSILON})
        self.assertEqual(first["Power'"], {"^^", EPSILON})

    def test_follow_of_the_expression_levels(self):
        follow = self.analysis.follow
        self.assertEqual(follow["Expr"], EXPR_FOLLOW)
        self.assertEqual(follow["Expr'"], EXPR_FOLLOW)
        self.assertEqual(follow["Additive"], ADDITIVE_FOLLOW)
        self.assertEqual(follow["Additive'"], ADDITIVE_FOLLOW)
        self.assertEqual(follow["Unary"], UNARY_FOLLOW)
        self.assertEqual(follow["Primary"], PRIMARY_FOLLOW)

    def test_nullable(self):
        nullable = self.analysis.nullable
        for name in ["Statements", "MoreNames", "Retests", "Options", "Expr'", "Additive'"]:
            self.assertIn(name, nullable)
        for name in ["Program", "Statement", "Expr", "Block"]:
            self.assertNotIn(name, nullable)

    def test_end_marker_follows_the_program(self):
        self.assertEqual(self.analysis.follow["Program"], {END})


class TableTests(GrammarTestCase):

    def test_zero_conflicts(self):
        self.assertEqual(self.analysis.conflicts, {})

    def test_some_cells(self):
        table, analysis = self.analysis.table, self.analysis
        self.assertEqual(analysis.production(table[("Statement", "study")][0]),
                         "Statement → WhileLoop")
        self.assertEqual(analysis.production(table[("Additive'", "$")][0]), "Additive' → ε")
        self.assertNotIn(("Statement", "]"), table)

    def test_a_conflict_is_found(self):
        """S -> A b | a c, A -> a is not LL(1): both productions of S start with a."""
        grammar = parse_grammar("S -> A b | a c\nA -> a")
        productions = [(name, p) for name, ps in grammar.items() for p in ps]
        nullable = nullable_set(grammar)
        first = first_sets(grammar, nullable)
        follow = follow_sets(grammar, first, nullable)
        _, conflicts = build_table(grammar, productions, first, nullable, follow)
        self.assertEqual(conflicts, {("S", "a"): [1, 2]})

    def test_substitution_fixes_that_conflict(self):
        """A is replaced by a, then a is factored: S -> a S', S' -> b | c"""
        analysis = analyze("S -> A b | a c\nA -> a")
        self.assertEqual(analysis.conflicts, {})
        self.assertEqual(rule_lines(analysis.final, analysis.final), ["S → a S'", "S' → b | c"])


class LanguageTests(GrammarTestCase):

    def test_only_classlang_tokens(self):
        allowed = (set(RESERVED_WORDS) | set(ANNOUNCE_FORMS) | set(SYMBOL_TYPES)
                   | set(CLASS_TERMINALS) | {END})
        self.assertLessEqual(set(self.analysis.terminals), allowed)

    def test_whole_language_is_covered(self):
        """Every reserved word, announce! and announce~, and every symbol is used."""
        terminals = set(self.analysis.terminals)
        for word in list(RESERVED_WORDS) + list(ANNOUNCE_FORMS) + list(SYMBOL_TYPES):
            self.assertIn(word, terminals)
        self.assertEqual(self.analysis.left_out, [])


if __name__ == "__main__":
    unittest.main()
