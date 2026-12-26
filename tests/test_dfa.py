"""
test_dfa.py - Step 2B: the tokenizer's DFA, its traces and the prefix trie.

Run from the ClassLang folder:  python -m unittest discover tests -v
"""

import os
import unittest

from compiler.dfa import build_trie, edge_counts, path_text, trace_source, trie_pairs
from compiler.errors import ErrorHandler
from compiler.lexer import ACCEPTING, DEAD, STATE_NAMES, Lexer
from compiler.tokens import SYMBOL_TYPES, TokenType

PROJECT_FOLDER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SAMPLES_FOLDER = os.path.join(PROJECT_FOLDER, "samples")


def samples():
    """(name, source) of the 9 sample programs."""
    for name in sorted(os.listdir(SAMPLES_FOLDER)):
        with open(os.path.join(SAMPLES_FOLDER, name), encoding="utf-8") as f:
            yield name, f.read()


def walk(text):
    """The trace of the first token of text."""
    return trace_source(text)[1][0]


def states(trace):
    """The names of the states of a walk, START first."""
    return [STATE_NAMES[trace.steps[0].source]] + [STATE_NAMES[s.target] for s in trace.steps]


class TestTraces(unittest.TestCase):
    def test_name(self):
        trace = walk("total")
        self.assertEqual(path_text(trace),
                         "START -t-> IN NAME -o-> IN NAME -t-> IN NAME -a-> IN NAME "
                         "-l-> IN NAME -end-> IDENTIFIER")
        self.assertEqual(trace.token.type, TokenType.IDENTIFIER)

    def test_reserved_word_ends_as_identifier_state_but_keyword_token(self):
        trace = walk("study i")
        self.assertEqual(trace.final(), "IDENTIFIER")       # the DFA reads a name...
        self.assertEqual(trace.token.type, TokenType.KEYWORD)  # ...then the word list decides

    def test_number_with_a_point(self):
        trace = walk("3.14")
        self.assertEqual(states(trace), ["START", "IN NUMBER", "AFTER POINT", "IN FRACTION",
                                         "IN FRACTION", "NUMBER"])
        self.assertEqual(trace.token.value, "3.14")

    def test_text(self):
        trace = walk("`Ali`")
        self.assertEqual(states(trace), ["START", "IN TEXT", "IN TEXT", "IN TEXT", "IN TEXT", "TEXT"])
        self.assertEqual(trace.lexeme, "`Ali`")      # as written
        self.assertEqual(trace.token.value, "Ali")        # the token has no backticks

    def test_compare_less_or_equal(self):
        self.assertEqual(path_text(walk("?<=")), "START -?-> AFTER ? -<-> COMPARE -=-> COMPARE")

    def test_incdec(self):
        trace = walk("+++")
        self.assertEqual(path_text(trace), "START -+-> AFTER + -+-> ARITH -+-> INCDEC")
        self.assertEqual(trace.token.type, TokenType.INCDEC)

    def test_assign_and_separator(self):
        self.assertEqual(path_text(walk(":=")), "START -:-> AFTER : -=-> ASSIGN")
        self.assertEqual(path_text(walk(": x")), "START -:-> AFTER : -end-> SEPARATOR")

    def test_arrow(self):
        trace = walk("=>")
        self.assertEqual(path_text(trace), "START -=-> AFTER = ->-> ARROW")
        self.assertEqual(trace.token.type, TokenType.ARROW)

    def test_announce_form(self):
        trace = walk("announce! x")
        self.assertEqual(trace.final(), "ANNOUNCE_FORM")
        self.assertEqual((trace.token.type, trace.token.value), (TokenType.KEYWORD, "announce!"))

    def test_every_symbol_reaches_its_type(self):
        # the table in lexer.py agrees with the symbol list in tokens.py
        for symbol, token_type in SYMBOL_TYPES.items():
            trace = walk(symbol)
            self.assertEqual(trace.lexeme, symbol, symbol)
            self.assertEqual(ACCEPTING[trace.final()], token_type, symbol)


class TestErrors(unittest.TestCase):
    def test_malformed_number(self):
        tokens, traces, errors = trace_source("marks x := 3.$")
        self.assertEqual([str(e) for e in errors.errors],
                         ["[Tokenizer] Line 1, Col 12: Malformed number: "
                          "a point must be followed by digits"])
        bad = traces[3]
        self.assertIsNone(bad.token)
        self.assertEqual(bad.lexeme, "3.")
        self.assertEqual(states(bad), ["START", "IN NUMBER", "AFTER POINT", "DEAD"])
        self.assertEqual(bad.steps[-1].char, "$")          # the character that did not fit
        # the tokenizer goes on after the error: the $ is still a token
        self.assertEqual([t.value for t in tokens], ["marks", "x", ":=", "$", ""])

    def test_malformed_number_without_trace(self):
        errors = ErrorHandler()
        Lexer(errors).run("3.")
        self.assertEqual([e.message for e in errors.errors],
                         ["Malformed number: a point must be followed by digits"])

    def test_unclosed_text_is_dead(self):
        trace = walk("`hi\nx")
        self.assertEqual(trace.final(), DEAD)
        self.assertEqual(trace.error, "Text started but never closed with a backtick")
        self.assertEqual(path_text(trace),
                         "START -`-> IN TEXT -h-> IN TEXT -i-> IN TEXT -new line-> DEAD")

    def test_bad_character_is_dead_from_start(self):
        trace = walk("#")
        self.assertEqual(path_text(trace), "START -#-> DEAD")
        self.assertEqual(trace.error, "`#` is not allowed in class")


class TestSamples(unittest.TestCase):
    def test_every_token_has_a_trace_that_ends_in_its_type(self):
        for name, source in samples():
            tokens, traces, errors = trace_source(source)
            self.assertEqual(len(traces), len(tokens) - 1, name)     # all but EOF
            for trace, token in zip(traces, tokens):
                self.assertIs(trace.token, token, name)
                final = trace.final()
                if final == "IDENTIFIER":     # a name: IDENTIFIER, or a reserved word
                    self.assertIn(token.type, (TokenType.IDENTIFIER, TokenType.TYPE,
                                               TokenType.KEYWORD), name)
                else:
                    self.assertEqual(ACCEPTING[final], token.type, f"{name} {token}")

    def test_trace_mode_does_not_change_the_tokens(self):
        sources = [source for _, source in samples()]
        with open(os.path.join(PROJECT_FOLDER, "broken.txt"), encoding="utf-8") as f:
            sources.append(f.read())
        for source in sources:
            plain_errors, traced_errors = ErrorHandler(source), ErrorHandler(source)
            plain = Lexer(plain_errors).run(source)
            traced = Lexer(traced_errors, trace=True).run(source)
            self.assertEqual(plain, traced)
            self.assertEqual([str(e) for e in plain_errors.errors],
                             [str(e) for e in traced_errors.errors])

    def test_edge_counts(self):
        _, traces, _ = trace_source("ab $ #")
        used, dead = edge_counts(traces)
        self.assertEqual(used[("NAME", "letter, digit or _", "NAME")], 1)   # the b
        self.assertEqual(used[("START", "$", "END")], 1)
        self.assertEqual(dead["START"], 1)                                  # the #


class TestTrie(unittest.TestCase):
    def test_shared_prefixes_share_states(self):
        trie = build_trie([("total", "IDENTIFIER"), ("test", "KEYWORD"), ("to", "KEYWORD")])
        s1 = trie.edges[(0, "t")]                  # S0 -t-> S1 is shared by all three
        self.assertEqual(s1, 1)
        self.assertEqual(trie.edges[(s1, "o")], 2)  # "to" and "total" share S1 -o-> S2
        self.assertIn((s1, "e"), trie.edges)       # test branches off after the t
        # states: S0, t, to, tot, tota, total, te, tes, test = 9
        self.assertEqual(trie.size, 9)
        to = trie.edges[(s1, "o")]
        self.assertEqual(trie.accepting[to], "KEYWORD")    # "to" ends inside "total"

    def test_accepting_states_equal_different_lexemes(self):
        for name, source in samples():
            _, traces, _ = trace_source(source)
            pairs = trie_pairs(traces)
            lexemes = {trace.lexeme for trace in traces if trace.token is not None}
            self.assertEqual(len(pairs), len(lexemes), name)
            self.assertEqual(len(build_trie(pairs).accepting), len(lexemes), name)

    def test_filter_by_group(self):
        _, traces, _ = trace_source("marks x := 5$")
        self.assertEqual(trie_pairs(traces, ["Keywords"]), [("marks", "TYPE")])
        self.assertEqual(trie_pairs(traces, ["Numbers", "Names"]),
                         [("x", "IDENTIFIER"), ("5", "NUMBER")])
        self.assertEqual(trie_pairs(traces, []), [])


if __name__ == "__main__":
    unittest.main()
