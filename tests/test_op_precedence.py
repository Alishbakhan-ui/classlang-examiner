"""
test_op_precedence.py - Step 3C: the operator precedence table, the
precedence functions and the stack method.
"""

import unittest

from compiler.lr import tokens_of
from compiler.op_precedence import (EQUAL, GREATER, LESS, OperatorPrecedenceParser,
                                    epsilon_productions, is_operator_grammar,
                                    precedence_functions, relation, relation_table,
                                    variables_side_by_side)


def parse(text):
    tokens, errors = tokens_of(text)
    return OperatorPrecedenceParser(errors).run(tokens)


def operator(node):
    """The operator of an E node with three children, or None."""
    return node.children[1].symbol if len(node.children) == 3 else None


class TestRelations(unittest.TestCase):
    def test_times_binds_tighter_than_plus(self):
        self.assertEqual(relation("++", "**"), LESS)       # shift the **
        self.assertEqual(relation("**", "++"), GREATER)    # reduce the ** first

    def test_left_associative_operators(self):
        self.assertEqual(relation("++", "++"), GREATER)
        self.assertEqual(relation("--", "++"), GREATER)
        self.assertEqual(relation("**", "//"), GREATER)

    def test_power_is_right_associative(self):
        self.assertEqual(relation("^^", "^^"), LESS)
        self.assertEqual(relation("^^", "**"), GREATER)

    def test_values_brackets_and_end(self):
        self.assertEqual(relation("IDENTIFIER", "++"), GREATER)
        self.assertEqual(relation("++", "NUMBER"), LESS)
        self.assertIsNone(relation("IDENTIFIER", "IDENTIFIER"))
        self.assertEqual(relation("<", ">"), EQUAL)
        self.assertEqual(relation("EOF", "++"), LESS)
        self.assertEqual(relation("++", "EOF"), GREATER)

    def test_precedence_functions_agree_with_every_relation(self):
        f, g = precedence_functions()
        for (a, b), r in relation_table().items():
            if r == LESS:
                self.assertLess(f[a], g[b], (a, b))
            elif r == EQUAL:
                self.assertEqual(f[a], g[b], (a, b))
            else:
                self.assertGreater(f[a], g[b], (a, b))


class TestOperatorGrammar(unittest.TestCase):
    def test_classlang_expressions_are_an_operator_grammar(self):
        self.assertTrue(is_operator_grammar())

    def test_an_epsilon_production_breaks_rule_1(self):
        self.assertEqual(epsilon_productions([["E", "++", "E"], []]), [[]])
        self.assertFalse(is_operator_grammar([["E", "++", "E"], []]))

    def test_two_variables_side_by_side_break_rule_2(self):
        grammar = [["E", "E"], ["IDENTIFIER"]]
        self.assertEqual(variables_side_by_side(grammar), [["E", "E"]])
        self.assertFalse(is_operator_grammar(grammar))


class TestStackMethod(unittest.TestCase):
    def test_parse_a_plus_b_times_c(self):
        result = parse("a ++ b ** c")
        self.assertTrue(result.accepted)
        actions = [s.action for s in result.steps]
        self.assertLess(actions.index("reduce E ** E → E"), actions.index("reduce E ++ E → E"))
        self.assertEqual(operator(result.tree), "++")
        self.assertEqual(operator(result.tree.children[2]), "**")   # ** below ++
        self.assertEqual(result.steps[-1].action, "accept")

    def test_power_groups_from_the_right(self):
        result = parse("2 ^^ 3 ^^ 2")
        self.assertEqual(operator(result.tree.children[2]), "^^")   # 2 ^^ (3 ^^ 2)
        self.assertIsNone(operator(result.tree.children[0]))

    def test_minus_groups_from_the_left(self):
        result = parse("a -- b -- c")
        self.assertEqual(operator(result.tree.children[0]), "--")   # (a -- b) -- c

    def test_brackets_first(self):
        result = parse("<a ++ b> ** c")
        self.assertEqual(operator(result.tree), "**")

    def test_relation_recorded_in_each_step(self):
        result = parse("a ++ b")
        self.assertEqual(result.steps[0].relation, LESS)
        self.assertEqual(result.steps[1].relation, GREATER)

    def test_errors_with_line_and_column(self):
        self.assertFalse(parse("a ++").accepted)
        result = parse("a b")
        self.assertEqual(str(result.error),
                         "[Operator precedence] Line 1, Col 3: no relation between `a` and `b`")
        self.assertIn("not part of the expression grammar", parse("a := 3").error.message)


if __name__ == "__main__":
    unittest.main()
