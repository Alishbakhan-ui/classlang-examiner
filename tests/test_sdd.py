"""
test_sdd.py - Step 4: the SDD examples of the notes, the annotated trees of a
program, and the S-attributed / L-attributed checker (compiler/sdd.py).

Run from the ClassLang folder:  python -m unittest discover tests -v
"""

import unittest

from compiler.errors import ErrorHandler
from compiler.lexer import Lexer
from compiler.parser import Parser
from compiler.sdd import (binary_example, classify, evaluation_example, evaluation_order,
                          program_example, program_expressions, production_of)
from compiler.semantic import SDD_RULES, SemanticAnalyzer, attribution


def shape(node):
    """A tree as one line: E(E(T(F(digit))) + T(...))"""
    if not node.children:
        return node.symbol
    return f"{node.symbol}({' '.join(shape(child) for child in node.children)})"


def checked(source):
    """The syntax tree of a program after the semantic analyzer has run."""
    errors = ErrorHandler(source)
    tree = Parser(errors).run(Lexer(errors).run(source))
    SemanticAnalyzer(errors).run(tree)
    return tree


class TestExamplesOfTheNotes(unittest.TestCase):
    def test_expression_evaluation_gives_19(self):
        example = evaluation_example()
        self.assertEqual(example.answer, "E.val = 19 ↑")
        self.assertEqual(shape(example.tree),
                         "E(E(T(T(F(digit)) * F(digit))) + T(F(digit)))")   # 3 * 5 first

    def test_values_are_worked_out_bottom_up(self):
        order = evaluation_order(evaluation_example().tree)
        self.assertEqual(order, ["F.val = 3 ↑", "T.val = 3 ↑", "F.val = 5 ↑", "T.val = 15 ↑",
                                 "E.val = 15 ↑", "F.val = 4 ↑", "T.val = 4 ↑", "E.val = 19 ↑"])

    def test_binary_to_decimal_gives_5_625(self):
        example = binary_example()
        self.assertEqual(example.answer, "S.dv = 5.625 ↑")
        right = example.tree.children[2]                 # L of .101
        self.assertEqual((right.get("dv"), right.get("nb")), (5, 3))
        self.assertEqual(production_of(example.tree), "S → L . L")


class TestProgramExpressions(unittest.TestCase):
    def test_a_declaration_gives_an_annotated_tree(self):
        tree = checked("marks lecture<> [ marks x := 3 ++ 4 ** 3$ announce x$ ]")
        expressions = program_expressions(tree)
        self.assertEqual(len(expressions), 2)            # 3 ++ 4 ** 3, and the x of announce
        node, statement = expressions[0]
        example = program_example(node, statement, "3 ++ 4 ** 3")
        self.assertEqual(example.answer, "E.type = marks ↑")
        names = [a.name for a in example.tree.attrs]
        self.assertEqual(names, ["expected", "type", "val"])     # E.expected ↓ from marks x
        self.assertEqual(example.tree.get("val"), 15)

    def test_a_name_inherits_its_scope(self):
        tree = checked("marks lecture<> [ marks x := 3$ announce x$ ]")
        node, statement = program_expressions(tree)[1]
        factor = program_example(node, statement, "x").tree.children[0]
        self.assertEqual(factor.get("scope"), "lecture")


class TestAttributionChecker(unittest.TestCase):
    def test_only_synthesized_is_s_attributed(self):
        self.assertEqual(classify("E → E1 + T { E.val = E1.val + T.val }").answer, "S-attributed")

    def test_parent_and_left_sibling_is_l_attributed(self):
        result = classify("A → B C { B.i = A.i ; C.i = B.i ; A.s = C.s }")
        self.assertEqual(result.answer, "L-attributed")

    def test_right_sibling_is_neither(self):
        result = classify("A -> L R { L.i = R.s ; A.s = L.s }")
        self.assertEqual(result.answer, "Neither")
        self.assertIn("L.i uses R, a right sibling", result.reasons)

    def test_empty_text_is_neither(self):
        self.assertEqual(classify("").answer, "Neither")


class TestSddRules(unittest.TestCase):
    def test_every_rule_is_s_or_l(self):
        letters = {attribution(rule)[0] for rule in SDD_RULES}
        self.assertEqual(letters, {"S", "L"})


if __name__ == "__main__":
    unittest.main()
