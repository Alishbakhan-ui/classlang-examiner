"""
test_sample_grammar.py - the grammar of each sample (Parser > Top-down >
Grammar, and "Sample code grammar" on the Recursive Descent sub-tab).

Run from the ClassLang folder:  python -m unittest discover tests -v
"""

import os
import unittest

from compiler.grammar import GRAMMAR_GROUPS, ORIGINAL_GRAMMAR, analyze, grammar_text, parse_grammar
from compiler.lr import lr_tables, sample_grammar

PROJECT_FOLDER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SAMPLES_FOLDER = os.path.join(PROJECT_FOLDER, "samples")
COMPLETE = parse_grammar(ORIGINAL_GRAMMAR)          # the complete grammar


def samples():
    """(name, source) for each of the 10 samples."""
    names = sorted(name for name in os.listdir(SAMPLES_FOLDER) if name.endswith(".txt"))
    for name in names:
        with open(os.path.join(SAMPLES_FOLDER, name), encoding="utf-8-sig") as f:
            yield name, f.read()


class TestSampleGrammar(unittest.TestCase):
    def test_there_are_10_samples(self):
        self.assertEqual(len(list(samples())), 10)

    def test_only_rules_of_the_complete_grammar(self):
        for name, source in samples():
            with self.subTest(sample=name):
                self.assertIsNotNone(sample_grammar(source))        # the sample parses
                grammar, _ = sample_grammar(source)
                self.assertEqual(next(iter(grammar)), "Program")    # the start symbol first
                for rule, productions in grammar.items():
                    for symbols in productions:
                        self.assertIn(symbols, COMPLETE[rule], f"{rule} → {symbols}")

    def test_recursive_descent_steps_run_on_it(self):
        for name, source in samples():
            with self.subTest(sample=name):
                text = grammar_text(sample_grammar(source)[0])
                analysis = analyze(text)                            # steps 2 and 3
                self.assertEqual(analysis.conflicts, {})            # deterministic: LL(1)
                self.assertEqual(lr_tables(text)["CLR(1)"].conflicts, [])   # step 1: not ambiguous
                self.assertEqual(analysis.nonterminals[0], "Program")

    def test_every_production_has_its_first_line(self):
        for name, source in samples():
            with self.subTest(sample=name):
                grammar, lines = sample_grammar(source)
                count = len(source.split("\n"))
                for rule, productions in grammar.items():
                    for symbols in productions:
                        line = lines[(rule, tuple(symbols))]
                        self.assertTrue(1 <= line <= count, f"{rule} → {symbols}: line {line}")

    def test_the_first_line_is_where_it_is_used(self):
        source = "marks lecture<> [\n    marks x := 5$\n    announce x$\n]"
        grammar, lines = sample_grammar(source)
        self.assertEqual(lines[("Output", ("announce", "Expr", "$"))], 3)
        self.assertEqual(lines[("VariableRest", ("MoreNames", ":=", "Expr", "$"))], 2)
        self.assertEqual(lines[("MainFunction", ("marks", "lecture", "<", ">", "Block"))], 1)

    def test_a_program_with_a_mistake_has_no_sample_grammar(self):
        self.assertIsNone(sample_grammar("marks lecture<> [ announce $ ]"))


class TestGrammarGroups(unittest.TestCase):
    def test_every_rule_is_under_one_heading(self):
        grouped = [rule for _, rules in GRAMMAR_GROUPS for rule in rules]
        self.assertEqual(sorted(grouped), sorted(COMPLETE))         # each rule, once


if __name__ == "__main__":
    unittest.main()
