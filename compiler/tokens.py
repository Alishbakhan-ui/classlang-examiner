"""
tokens.py - the vocabulary of ClassLang.

This file holds everything the tokenizer needs to know about the words and
symbols of the language (see "Tokens and grammar" in the spec):
  - TokenType : the 15 kinds of token
  - Token     : one token (its type, its text, and where it was found)
  - RESERVED_WORDS, TYPES, BUILTINS, SYMBOLS : the fixed word and symbol lists
"""

from dataclasses import dataclass   # makes a simple class that just holds data
from enum import Enum               # a fixed set of named values


# ---------------------------------------------------------------------------
# 1. Token types
# ---------------------------------------------------------------------------
class TokenType(Enum):
    """Every token the tokenizer makes has exactly one of these types."""
    TYPE = "TYPE"              # marks decimal text status free
    KEYWORD = "KEYWORD"        # every other reserved word, plus announce! and announce~
    IDENTIFIER = "IDENTIFIER"  # a name: letter or _, then letters, digits or _
    NUMBER = "NUMBER"          # digits, with an optional point and digits: 85, 3.14
    TEXT = "TEXT"              # anything between two backticks: `Ali`
    ARITH = "ARITH"            # ++ -- ** // %% ^^
    INCDEC = "INCDEC"          # +++ ---
    ASSIGN = "ASSIGN"          # := ++= --= **= //= %%=
    COMPARE = "COMPARE"        # ?= ?! ?< ?> ?<= ?>=
    JOIN = "JOIN"              # &
    ARROW = "ARROW"            # =>
    SEPARATOR = "SEPARATOR"    # :
    BRACKET = "BRACKET"        # [ ] < > ( )
    END = "END"                # $  (end of a statement)
    EOF = "EOF"                # end of the program


# ---------------------------------------------------------------------------
# 2. The Token itself
# ---------------------------------------------------------------------------
@dataclass
class Token:
    """One token: what kind it is, its exact text, and its position."""
    type: TokenType   # which kind of token (from TokenType above)
    value: str        # the exact text from the source, e.g. "marks" or ":="
    line: int         # line number where the token starts (counted from 1)
    col: int          # column number where the token starts (counted from 1)


# ---------------------------------------------------------------------------
# 3. Reserved words: ClassLang word -> C++ equivalent
#    The spec has exactly 36. "(none)" means C++ has no direct match.
# ---------------------------------------------------------------------------
RESERVED_WORDS = {
    # Program
    "lecture": "main",
    # Data types
    "marks": "int",
    "decimal": "float",
    "text": "string",
    "status": "bool",
    "free": "void",
    # Constants
    "rule": "const",
    # Values
    "present": "true",
    "absent": "false",
    "empty": "NULL",
    # Input / Output
    "announce": "cout <<",
    "ask": "cin >>",
    "newline": "endl",
    # Conditionals
    "test": "if",
    "retest": "else if",
    "otherwise": "else",
    "quiz": "switch",
    "option": "case",
    "others": "default",
    # Loops
    "study": "while",
    "homework": "do",
    "roll": "for",
    "from": "(none)",
    "to": "(none)",
    "by": "(none)",
    "revise": "(none)",
    "times": "(none)",
    "break": "break",
    "skip": "continue",
    # Change by one
    "promote": "i++;",
    "demote": "i--;",
    # Functions
    "answer": "return",
    # Logic
    "and": "&&",
    "or": "||",
    "not": "!",
    # Report
    "report": "(none)",
}

# The 5 reserved words that name a type. The tokenizer gives these the
# token type TYPE; every other reserved word becomes a KEYWORD.
TYPES = {"marks", "decimal", "text", "status", "free"}

# announce! and announce~ are also KEYWORD tokens (spec: "every other
# reserved word, plus announce! and announce~"). They are not separate
# reserved words: they are the word "announce" followed straight away by ! or ~.
ANNOUNCE_FORMS = {
    "announce!": "print in UPPERCASE",
    "announce~": "print in lowercase",
}


# ---------------------------------------------------------------------------
# 4. Built-in functions (15). They are called with < > like any function,
#    and their names cannot be used as variable or function names.
# ---------------------------------------------------------------------------
BUILTINS = [
    "length",     # length of text, array or list
    "admit",      # add an item to the end of a list
    "drop",       # remove the item at an index
    "topper",     # largest value
    "lowest",     # smallest value
    "average",    # average value
    "grade",      # A 80+, B 65+, C 50+, F below
    "upper",      # text in UPPERCASE
    "lower",      # text in lowercase
    "abs",        # value without its minus sign
    "sqrt",       # square root
    "round",      # nearest whole number
    "toMarks",    # convert to marks
    "toDecimal",  # convert to decimal
    "toText",     # convert to text
]


# ---------------------------------------------------------------------------
# 5. Symbols: each symbol -> the token type it makes
# ---------------------------------------------------------------------------
SYMBOL_TYPES = {
    # ARITH: every maths operator is written twice
    "++": TokenType.ARITH,
    "--": TokenType.ARITH,
    "**": TokenType.ARITH,
    "//": TokenType.ARITH,
    "%%": TokenType.ARITH,
    "^^": TokenType.ARITH,
    # INCDEC: add or subtract 1
    "+++": TokenType.INCDEC,
    "---": TokenType.INCDEC,
    # ASSIGN: store a value
    ":=": TokenType.ASSIGN,
    "++=": TokenType.ASSIGN,
    "--=": TokenType.ASSIGN,
    "**=": TokenType.ASSIGN,
    "//=": TokenType.ASSIGN,
    "%%=": TokenType.ASSIGN,
    # COMPARE: every comparison starts with ?
    "?=": TokenType.COMPARE,
    "?!": TokenType.COMPARE,
    "?<": TokenType.COMPARE,
    "?>": TokenType.COMPARE,
    "?<=": TokenType.COMPARE,
    "?>=": TokenType.COMPARE,
    # JOIN, ARROW, SEPARATOR, END
    "&": TokenType.JOIN,
    "=>": TokenType.ARROW,
    ":": TokenType.SEPARATOR,
    "$": TokenType.END,
    # BRACKET
    "[": TokenType.BRACKET,
    "]": TokenType.BRACKET,
    "<": TokenType.BRACKET,
    ">": TokenType.BRACKET,
    "(": TokenType.BRACKET,
    ")": TokenType.BRACKET,
}

# All symbols, sorted longest first. The tokenizer tries them in this order,
# so it always takes the longest match: for "+++" it finds "+++" (INCDEC)
# before it could wrongly stop at "++" (ARITH).
SYMBOLS = sorted(SYMBOL_TYPES.keys(), key=len, reverse=True)

# Two more marks of the language that never become a token of their own:
# the tokenizer reads them itself (see "Tokens and grammar" in the spec).
TEXT_QUOTE = "`"     # starts and ends a text: `Ali` becomes one TEXT token
COMMENT_MARK = "@"   # @ starts a note to the end of the line; @@ ... @@ spans lines
