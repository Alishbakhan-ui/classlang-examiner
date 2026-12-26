"""
dfa.py - Step 2B: what the dashboard and main.py show about the tokenizer's DFA.

The DFA itself is the table TRANSITIONS in lexer.py. This file only uses the
walks (traces) the tokenizer records in trace mode:
  - trace_source   tokenize with trace=True
  - path_text      one walk as text: START -t-> IN NAME ... -end-> IDENTIFIER
  - edge_counts    how often the program used every row of the table
  - build_trie     all lexemes of a program in one prefix tree (a trie)
"""

from collections import Counter
from dataclasses import dataclass, field

from compiler.errors import ErrorHandler
from compiler.lexer import DEAD, STATE_NAMES, Lexer
from compiler.tokens import TokenType

# The groups of the trie filter: group name -> the token types in it.
TOKEN_GROUPS = {
    "Keywords": {TokenType.TYPE, TokenType.KEYWORD},
    "Names": {TokenType.IDENTIFIER},
    "Symbols": {TokenType.ARITH, TokenType.INCDEC, TokenType.ASSIGN, TokenType.COMPARE,
                TokenType.JOIN, TokenType.ARROW, TokenType.SEPARATOR, TokenType.BRACKET,
                TokenType.END},
    "Numbers": {TokenType.NUMBER},
    "Text": {TokenType.TEXT},
}


def trace_source(source):
    """Tokenize in trace mode. Returns (tokens, traces, errors)."""
    errors = ErrorHandler(source)
    lexer = Lexer(errors, trace=True)
    tokens = lexer.run(source)
    return tokens, lexer.traces, errors


def path_text(trace):
    """START -t-> IN NAME -o-> IN NAME -end-> IDENTIFIER"""
    parts = [STATE_NAMES[trace.steps[0].source]]
    for step in trace.steps:
        parts.append(f"-{step.label()}-> {STATE_NAMES[step.target]}")
    return " ".join(parts)


def edge_counts(traces):
    """How many times the program used each row of the table, as a Counter
    of (state, character class, next state). Moves to DEAD are counted per
    state in a second Counter."""
    used = Counter()
    dead = Counter()
    for trace in traces:
        for step in trace.steps:
            if step.target == DEAD:
                dead[step.source] += 1
            else:
                used[(step.source, step.char_class, step.target)] += 1
    return used, dead


@dataclass
class Trie:
    """A prefix tree: one DFA that reads every lexeme of the program.
    State 0 (S0) is the root. Lexemes that start the same share states."""
    edges: dict = field(default_factory=dict)       # (state, character) -> state
    accepting: dict = field(default_factory=dict)   # state -> token type name
    lexemes: dict = field(default_factory=dict)     # state -> the lexeme it accepts
    size: int = 1                                   # number of states (S0 is there)


def build_trie(pairs):
    """pairs: (lexeme, token type name). Walk each lexeme from S0; make a new
    state only where no edge for the character exists yet."""
    trie = Trie()
    for lexeme, type_name in pairs:
        state = 0
        for char in lexeme:
            if (state, char) not in trie.edges:      # a new branch starts here
                trie.edges[(state, char)] = trie.size
                trie.size += 1
            state = trie.edges[(state, char)]
        trie.accepting[state] = type_name             # the whole lexeme ends here
        trie.lexemes[state] = lexeme
    return trie


def trie_pairs(traces, groups=None):
    """The different lexemes of the tokens (not the errors), in the order they
    first appear, as (lexeme, token type name). groups: only these filter
    groups (None = all)."""
    allowed = None
    if groups is not None:
        allowed = set().union(*(TOKEN_GROUPS[name] for name in groups)) if groups else set()
    pairs = {}
    for trace in traces:
        if trace.token is None:
            continue                                  # an error makes no token
        if allowed is not None and trace.token.type not in allowed:
            continue
        pairs.setdefault(trace.lexeme, trace.token.type.value)
    return list(pairs.items())
