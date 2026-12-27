"""
test_lr.py - Step 3C: the LR(0), SLR(1), CLR(1) and LALR(1) tables and the
shift-reduce parser, checked against known textbook results.
"""

import os
import unittest

from compiler.grammar import END, EPSILON, parse_grammar
from compiler.grammar import ORIGINAL_GRAMMAR
from compiler.lr import (EXPRESSION_GRAMMAR, INLINED_RETURN_TYPE, METHODS, SAMPLES_FOLDER,
                         LRParser, augment, canonical_collection, case_text,
                         classlang_tables, expression_tables, first_expression, item_text,
                         lr_tables, parse_text, return_type_conflict, return_type_reason,
                         samples_accepted, tokens_of)

# The textbook grammar E → E + T | T, T → T * F | F, F → ( E ) | id in ClassLang tokens
CLASSIC = """
E -> E ++ T | T
T -> T ** F | F
F -> < E > | IDENTIFIER
"""
# Dragon book example 4.54 / 4.58
DRAGON = """
S -> C C
C -> c C | d
"""
# Dragon book example 4.48: SLR(1) has a conflict, LALR(1) has none
POINTERS = """
S -> L = R | R
L -> * R | id
R -> L
"""
# A grammar that is LR(1), but merging makes a reduce-reduce conflict
NOT_LALR = """
S -> a A d | b B d | a B e | b A e
A -> c
B -> c
"""


def leaves(node):
    """The tokens at the bottom of a tree, left to right (ε left out)."""
    if not node.children:
        return [] if node.symbol == EPSILON else [node.token.value]
    return [value for child in node.children for value in leaves(child)]


class TestTextbookStates(unittest.TestCase):
    def test_classic_expression_grammar_has_12_lr0_states(self):
        self.assertEqual(len(lr_tables(CLASSIC)["LR(0)"].states), 12)

    def test_classic_grammar_lr0_conflicts_slr1_none(self):
        tables = lr_tables(CLASSIC)
        self.assertTrue(tables["LR(0)"].conflicts)
        self.assertEqual(tables["SLR(1)"].conflicts, [])

    def test_our_expression_grammar_states(self):
        # 12 states of the classic grammar, plus 7 for --, //, %% and NUMBER:
        # each new operator adds a state after it and one after its right side
        tables = expression_tables()
        self.assertEqual(len(tables["LR(0)"].states), 19)
        self.assertEqual(len(tables["SLR(1)"].states), 19)

    def test_expression_grammar_lr0_conflicts_slr1_none(self):
        tables = expression_tables()
        self.assertTrue(tables["LR(0)"].conflicts)
        self.assertTrue(all(c.kind == "shift-reduce" for c in tables["LR(0)"].conflicts))
        self.assertEqual(tables["SLR(1)"].conflicts, [])
        self.assertEqual(tables["CLR(1)"].conflicts, [])
        self.assertEqual(tables["LALR(1)"].conflicts, [])

    def test_augmented_grammar(self):
        aug = augment(parse_grammar(EXPRESSION_GRAMMAR))
        self.assertEqual(aug.text(0), "E' → E")
        self.assertEqual(len(aug.productions), 11)          # r0 to r10
        self.assertEqual(aug.terminals[-1], END)
        self.assertEqual(aug.follow["E"], {"++", "--", ">", END})

    def test_dragon_clr1_10_states_lalr1_7_states_case_1(self):
        tables = lr_tables(DRAGON)
        self.assertEqual(len(tables["CLR(1)"].states), 10)
        self.assertEqual(len(tables["LALR(1)"].states), 7)
        self.assertEqual(len(tables["LR(0)"].states), 7)
        self.assertEqual(tables["LALR(1)"].conflicts, [])
        self.assertEqual(tables["LALR(1)"].case, 1)

    def test_lalr_merges_cover_every_clr_state_once(self):
        lalr = lr_tables(DRAGON)["LALR(1)"]
        merged = sorted(n for group in lalr.merged for n in group)
        self.assertEqual(merged, list(range(10)))
        self.assertEqual(sum(len(group) == 2 for group in lalr.merged), 3)   # I36, I47, I89

    def test_slr1_shift_reduce_conflict_lalr1_none(self):
        tables = lr_tables(POINTERS)
        conflicts = tables["SLR(1)"].conflicts
        self.assertEqual(len(conflicts), 1)
        self.assertEqual(conflicts[0].symbol, "=")
        self.assertEqual(conflicts[0].kind, "shift-reduce")
        self.assertEqual(tables["CLR(1)"].conflicts, [])
        self.assertEqual(tables["LALR(1)"].conflicts, [])
        self.assertEqual(tables["LALR(1)"].case, 1)

    def test_merging_makes_reduce_reduce_conflict_case_3(self):
        tables = lr_tables(NOT_LALR)
        self.assertEqual(tables["CLR(1)"].conflicts, [])
        lalr = tables["LALR(1)"]
        self.assertEqual(lalr.case, 3)
        self.assertTrue(lalr.conflicts)
        self.assertTrue(all(c.kind == "reduce-reduce" for c in lalr.conflicts))

    def test_case_2_when_nothing_merges(self):
        tables = lr_tables("S -> a")
        self.assertEqual(len(tables["CLR(1)"].states), len(tables["LALR(1)"].states))
        self.assertEqual(tables["LALR(1)"].case, 2)

    def test_conflict_report_names_state_symbol_kind_and_actions(self):
        conflict = lr_tables(POINTERS)["SLR(1)"].conflicts[0]
        text = conflict.text()
        self.assertIn(f"state {conflict.state}", text)
        self.assertIn("shift-reduce", text)
        self.assertRegex(text, r"s\d+ / r\d+|r\d+ / s\d+")

    def test_item_text_with_lookaheads(self):
        aug = augment(parse_grammar(DRAGON))
        states, _ = canonical_collection(aug, True)
        texts = [item_text(aug, item, las) for state in states for item, las in state.items()]
        self.assertIn("[C → c · C, c/d]", texts)
        self.assertIn("[S' → · S, EOF]", texts)


class TestShiftReduceParser(unittest.TestCase):
    def test_parse_a_plus_b_times_c_puts_times_below_plus(self):
        result, _ = parse_text("a ++ b ** c", expression_tables()["SLR(1)"])
        self.assertTrue(result.accepted)
        root = result.tree                                  # E → E ++ T
        self.assertEqual([c.symbol for c in root.children], ["E", "++", "T"])
        times = root.children[2]                            # T → T ** F
        self.assertEqual([c.symbol for c in times.children], ["T", "**", "F"])
        self.assertEqual(leaves(root), ["a", "++", "b", "**", "c"])

    def test_steps_shift_reduce_accept(self):
        result, _ = parse_text("a ++ b ** c", expression_tables()["SLR(1)"])
        self.assertEqual(result.steps[0].action, "shift 5")
        self.assertEqual(result.steps[1].action, "reduce by r9: F → IDENTIFIER")
        self.assertEqual(result.steps[-1].action, "accept")
        self.assertEqual(len(result.steps), 14)

    def test_reduce_pops_one_cell_per_symbol(self):
        result, _ = parse_text("a ++ b ** c", expression_tables()["CLR(1)"])
        for step, after in zip(result.steps, result.steps[1:]):
            if step.action.startswith("reduce"):
                self.assertEqual(len(after.stack), len(step.stack) - step.popped + 1)

    def test_every_conflict_free_method_gives_the_same_tree(self):
        tables = expression_tables()
        trees = [parse_text("<a ++ b> ** c -- 7", tables[m])[0].tree for m in METHODS[1:]]
        self.assertEqual(leaves(trees[0]), leaves(trees[1]))
        self.assertEqual(leaves(trees[1]), leaves(trees[2]))

    def test_conflicts_stop_the_parser(self):
        result, _ = parse_text("a ++ b", expression_tables()["LR(0)"])
        self.assertFalse(result.accepted)
        self.assertEqual(result.steps, [])
        self.assertIn("conflict", result.skipped)
        self.assertIn("Parsing is skipped", result.skipped)

    def test_error_in_teacher_style(self):
        result, _ = parse_text("a ++ announce", expression_tables()["SLR(1)"])
        self.assertFalse(result.accepted)
        self.assertRegex(str(result.error),
                         r"^\[SLR\(1\)\] Line 1, Col 6: unexpected `announce` in state \d+")

    def test_error_at_the_end(self):
        result, _ = parse_text("a ++", expression_tables()["LALR(1)"])
        self.assertIn("unexpected end of the program", result.error.message)

    def test_first_expression_of_a_program(self):
        tokens, _ = tokens_of("marks lecture<> [\n    marks x := a ++ 2 ** b$\n]")
        self.assertEqual(first_expression(tokens), "a ++ 2 ** b")
        tokens, _ = tokens_of("marks lecture<> [ answer 0$ ]")
        self.assertEqual(first_expression(tokens), "a ++ b ** c")


class TestFullClassLangGrammar(unittest.TestCase):
    def test_all_four_methods_report_states_and_conflicts(self):
        tables = classlang_tables()
        for method in METHODS:
            self.assertGreater(len(tables[method].states), 0)
            self.assertIsInstance(tables[method].conflicts, list)
        # LR(0), SLR(1) and LALR(1) always have the same number of states
        self.assertEqual(len(tables["LR(0)"].states), len(tables["SLR(1)"].states))
        self.assertEqual(len(tables["LR(0)"].states), len(tables["LALR(1)"].states))
        self.assertGreater(len(tables["CLR(1)"].states), len(tables["LALR(1)"].states))
        # each method is at least as strong as the one before it
        self.assertGreaterEqual(len(tables["LR(0)"].conflicts), len(tables["SLR(1)"].conflicts))
        self.assertGreaterEqual(len(tables["SLR(1)"].conflicts), len(tables["CLR(1)"].conflicts))

    def test_full_grammar_counts_after_inlining_return_type(self):
        tables = classlang_tables()
        self.assertEqual(len(tables["LR(0)"].states), 258)
        self.assertEqual(len(tables["CLR(1)"].states), 886)
        self.assertEqual(len(tables["LALR(1)"].states), 258)
        self.assertTrue(tables["LR(0)"].conflicts)      # LR(0) still cannot do it
        for method in ("SLR(1)", "CLR(1)", "LALR(1)"):
            self.assertEqual(tables[method].conflicts, [], method)

    def test_full_grammar_lalr_case_1(self):
        tables = classlang_tables()
        self.assertEqual(tables["LALR(1)"].case, 1)
        self.assertTrue(case_text(tables["CLR(1)"], tables["LALR(1)"]).startswith("Case 1"))

    def test_old_return_type_rule_had_the_lr1_conflict(self):
        # With ReturnType -> Type | free, a declaration and a function both start
        # with Type IDENTIFIER, and the reduce ReturnType -> Type had to be chosen
        # before the token after the name could be seen: two tokens ahead.
        self.assertIn(INLINED_RETURN_TYPE, ORIGINAL_GRAMMAR)
        self.assertNotIn("ReturnType", ORIGINAL_GRAMMAR)
        conflict = return_type_conflict()
        self.assertEqual(conflict.state, 8)
        self.assertEqual(conflict.symbol, "IDENTIFIER")
        self.assertEqual(conflict.kind, "shift-reduce")
        self.assertIn("ReturnType → Type", conflict.text())
        self.assertIn("inlined into Function", return_type_reason())

    def test_slr1_clr1_lalr1_accept_all_samples(self):
        names = sorted(os.listdir(SAMPLES_FOLDER))
        self.assertEqual(len(names), 10)   # 10 since Step 4 added 10_factorial.txt
        for method in ("SLR(1)", "CLR(1)", "LALR(1)"):
            self.assertEqual(samples_accepted(method), (10, 10), method)

    def test_broken_program_rejected_on_the_right_line(self):
        # broken.txt forgets the $ after  marks x := 5  on line 2
        with open(os.path.join(os.path.dirname(SAMPLES_FOLDER), "broken.txt"), encoding="utf-8") as f:
            text = f.read()
        for method in ("SLR(1)", "CLR(1)", "LALR(1)"):
            tokens, errors = tokens_of(text)
            result = LRParser(errors, classlang_tables()[method]).run(tokens)
            self.assertFalse(result.accepted, method)
            self.assertEqual((result.error.line, result.error.col), (2, 17), method)
            self.assertIn("$` missing at the end of the line", result.error.message)

    def test_every_conflict_free_method_accepts_all_samples(self):
        tables = classlang_tables()
        for method in METHODS:
            table = tables[method]
            if table.conflicts:
                continue
            for name in sorted(os.listdir(SAMPLES_FOLDER)):
                with open(os.path.join(SAMPLES_FOLDER, name), encoding="utf-8") as f:
                    result, _ = parse_text(f.read(), table)
                self.assertTrue(result.accepted, f"{method} rejects {name}")


if __name__ == "__main__":
    unittest.main()
