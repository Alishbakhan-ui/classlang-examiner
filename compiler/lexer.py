"""
lexer.py - Phase 1: the tokenizer.

It reads the source text one character at a time, from left to right, and
groups the characters into tokens:

    marks x := 5$   ->   TYPE marks, IDENTIFIER x, ASSIGN :=, NUMBER 5, END $

Spaces and comments make no tokens. A character that does not belong to
ClassLang is reported to the ErrorHandler and skipped, and the tokenizer keeps
going, so one run shows every mistake.

Step 2B: every token is read by one walk through a DFA (deterministic finite
automaton). The whole DFA is the table TRANSITIONS below: (state, character
class, next state). The DFA tab of the dashboard draws the same states.
With trace=True the tokenizer also records the walk of every token, so the
dashboard and "main.py file --dfa" can show it step by step.
"""

from dataclasses import dataclass

from compiler.phase import Phase
from compiler.tokens import Token, TokenType, RESERVED_WORDS, TYPES, ANNOUNCE_FORMS

# The characters that numbers and names are made of.
DIGITS = "0123456789"
LETTERS = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ"
NAME_START = LETTERS + "_"           # a name starts with a letter or _
NAME_CHARS = NAME_START + DIGITS     # after that, digits are allowed too

# Characters that are common mistakes -> the message that explains the fix.
# They are used only when the DFA gets stuck, so "+" here means a "+" on
# its own, not the start of "++".
BAD_CHARACTERS = {
    ";": "`;` is not used in ClassLang. End the line with `$`",
    "{": "`{ }` is not used in ClassLang. Blocks use `[ ]`",
    "}": "`{ }` is not used in ClassLang. Blocks use `[ ]`",
    "+": "`+` alone is not a ClassLang symbol. Use `++` to add",
    "-": "`-` alone is not a ClassLang symbol. Use `--` to subtract",
    "*": "`*` alone is not a ClassLang symbol. Use `**` to multiply",
    "/": "`/` alone is not a ClassLang symbol. Use `//` to divide",
    "%": "`%` alone is not a ClassLang symbol. Use `%%` to find the remainder",
    "^": "`^` alone is not a ClassLang symbol. Use `^^` to raise to a power",
    "=": "`=` alone is not a ClassLang symbol. Use `:=` to store or `?=` to compare",
    "?": "`?` must be followed by = ! < or >",
    ",": "ClassLang has no comma. Separate items with `:`",
    '"': "Text goes between backticks, like `Ali`",
    "'": "Text goes between backticks, like `Ali`",
}
# The states. Each one: id -> the name the DFA tab shows. The ids are only
# used inside the program; the names are what a student sees.
STATE_NAMES = {
    "START": "START",
    "NAME": "IN NAME",              # inside a name: total
    "INTEGER": "IN NUMBER",         # inside the digits before a point: 3
    "POINT": "AFTER POINT",         # just read the point: 3.   (a digit must come)
    "FRACTION": "IN FRACTION",      # inside the digits after the point: 3.14
    "TEXT_OPEN": "IN TEXT",         # after the opening backtick: `Ali
    "QUESTION": "AFTER ?",
    "PLUS": "AFTER +",
    "MINUS": "AFTER -",
    "STAR": "AFTER *",
    "SLASH": "AFTER /",
    "PERCENT": "AFTER %",
    "CARET": "AFTER ^",
    "COLON": "AFTER :",
    "EQUALS": "AFTER =",
    # The accepting states. Several give the same token type; they are
    # different states because different characters may still follow them.
    "IDENTIFIER": "IDENTIFIER",     # a whole name (TYPE or KEYWORD if reserved)
    "ANNOUNCE_FORM": "KEYWORD",     # announce! or announce~
    "NUMBER": "NUMBER",
    "TEXT": "TEXT",
    "COMPARE_OPEN": "COMPARE",      # ?< or ?>   : an = may still follow
    "COMPARE": "COMPARE",           # ?= ?! ?<= ?>=
    "PLUS_PLUS": "ARITH",           # ++         : a + or an = may still follow
    "MINUS_MINUS": "ARITH",         # --         : a - or an = may still follow
    "DOUBLE": "ARITH",              # ** // %%   : an = may still follow
    "POWER": "ARITH",               # ^^         : nothing may follow
    "INCDEC": "INCDEC",
    "ASSIGN": "ASSIGN",
    "SEPARATOR": "SEPARATOR",
    "ARROW": "ARROW",
    "JOIN": "JOIN",
    "END": "END",
    "BRACKET": "BRACKET",
    "DEAD": "DEAD",                 # stuck: a lexical error
}

# The accepting states and the token type each one gives.
ACCEPTING = {
    "IDENTIFIER": TokenType.IDENTIFIER, "ANNOUNCE_FORM": TokenType.KEYWORD,
    "NUMBER": TokenType.NUMBER, "TEXT": TokenType.TEXT,
    "COMPARE_OPEN": TokenType.COMPARE, "COMPARE": TokenType.COMPARE,
    "PLUS_PLUS": TokenType.ARITH, "MINUS_MINUS": TokenType.ARITH,
    "DOUBLE": TokenType.ARITH, "POWER": TokenType.ARITH,
    "INCDEC": TokenType.INCDEC, "ASSIGN": TokenType.ASSIGN,
    "SEPARATOR": TokenType.SEPARATOR, "ARROW": TokenType.ARROW,
    "JOIN": TokenType.JOIN, "END": TokenType.END, "BRACKET": TokenType.BRACKET,
}

DEAD = "DEAD"

# The character classes with more than one character. Any other class in the
# table is one character: "+" means exactly a +.
CHARACTER_CLASSES = {
    "letter or _": NAME_START,
    "letter, digit or _": NAME_CHARS,
    "digit": DIGITS,
    "[ ] < > ( )": "[]<>()",
}
# Three special classes:
END_CLASS = "end"                     # any character, or the end of the code. It
                                      # is only looked at, not taken: it starts the
                                      # next token
TEXT_CLASS = "not ` or new line"      # any character that may be inside text
ANNOUNCE_CLASS = "! or ~ after announce"   # only "announce" may go on with ! or ~
                                           # (the full DFA would spell the word out)

# The transitions: (state, character class, next state).
# For each state the rows are tried from top to bottom, and the first class
# that fits the character is used. No row fits: in an accepting state the
# token is finished; in any other state the DFA goes to DEAD (an error).
TRANSITIONS = [
    # names: a letter or _, then letters, digits or _
    ("START", "letter or _", "NAME"),
    ("NAME", "letter, digit or _", "NAME"),
    ("NAME", ANNOUNCE_CLASS, "ANNOUNCE_FORM"),
    ("NAME", END_CLASS, "IDENTIFIER"),
    # numbers: digits, then optionally a point and at least one digit
    ("START", "digit", "INTEGER"),
    ("INTEGER", "digit", "INTEGER"),
    ("INTEGER", ".", "POINT"),
    ("INTEGER", END_CLASS, "NUMBER"),
    ("POINT", "digit", "FRACTION"),           # no row for other characters: DEAD
    ("FRACTION", "digit", "FRACTION"),
    ("FRACTION", END_CLASS, "NUMBER"),
    # text: from one backtick to the next, on one line
    ("START", "`", "TEXT_OPEN"),
    ("TEXT_OPEN", "`", "TEXT"),
    ("TEXT_OPEN", TEXT_CLASS, "TEXT_OPEN"),     # a new line or the end: DEAD
    # comparisons: ? then = ! < or >, and < and > may take an =
    ("START", "?", "QUESTION"),
    ("QUESTION", "=", "COMPARE"),
    ("QUESTION", "!", "COMPARE"),
    ("QUESTION", "<", "COMPARE_OPEN"),
    ("QUESTION", ">", "COMPARE_OPEN"),
    ("COMPARE_OPEN", "=", "COMPARE"),
    # + and - : one is an error, two make ARITH, three make INCDEC, two and = ASSIGN
    ("START", "+", "PLUS"),
    ("PLUS", "+", "PLUS_PLUS"),
    ("PLUS_PLUS", "+", "INCDEC"),
    ("PLUS_PLUS", "=", "ASSIGN"),
    ("START", "-", "MINUS"),
    ("MINUS", "-", "MINUS_MINUS"),
    ("MINUS_MINUS", "-", "INCDEC"),
    ("MINUS_MINUS", "=", "ASSIGN"),
    # * / % : one is an error, two make ARITH, two and = make ASSIGN
    ("START", "*", "STAR"),
    ("STAR", "*", "DOUBLE"),
    ("START", "/", "SLASH"),
    ("SLASH", "/", "DOUBLE"),
    ("START", "%", "PERCENT"),
    ("PERCENT", "%", "DOUBLE"),
    ("DOUBLE", "=", "ASSIGN"),
    # ^ : one is an error, two make ARITH (there is no ^^=)
    ("START", "^", "CARET"),
    ("CARET", "^", "POWER"),
    # : alone is SEPARATOR, := is ASSIGN
    ("START", ":", "COLON"),
    ("COLON", "=", "ASSIGN"),
    ("COLON", END_CLASS, "SEPARATOR"),
    # = only starts =>
    ("START", "=", "EQUALS"),
    ("EQUALS", ">", "ARROW"),
    # one character is the whole token
    ("START", "$", "END"),
    ("START", "&", "JOIN"),
    ("START", "[ ] < > ( )", "BRACKET"),
]

# The message for a DFA that gets stuck in one of these states. In any other
# state the message depends on the first character (BAD_CHARACTERS).
DEAD_MESSAGES = {
    "POINT": "Malformed number: a point must be followed by digits",
    "TEXT_OPEN": "Text started but never closed with a backtick",
}

# A short "how to fix" hint for each lexical error (the Lexical > Errors tab).
# The key is the message the tokenizer gives, so each hint sits next to it.
UNCLOSED_NOTE = "Note opened with `@@` but never closed"
FIX_HINTS = {
    DEAD_MESSAGES["POINT"]: "A number cannot end with a point: write 3.0",
    DEAD_MESSAGES["TEXT_OPEN"]: "Text must end with ` on the same line",
    UNCLOSED_NOTE: "Close the note with @@, or use one @ for a one-line note",
    BAD_CHARACTERS[";"]: "Write $ instead of ;",
    BAD_CHARACTERS["{"]: "Write [ and ] around a block, not { and }",   # the same for }
    BAD_CHARACTERS["+"]: "Write ++ to add",
    BAD_CHARACTERS["-"]: "Write -- to subtract",
    BAD_CHARACTERS["*"]: "Write ** to multiply",
    BAD_CHARACTERS["/"]: "Write // to divide",
    BAD_CHARACTERS["%"]: "Write %% for the remainder",
    BAD_CHARACTERS["^"]: "Write ^^ for a power",
    BAD_CHARACTERS["="]: "Write := to store a value, or ?= to compare",
    BAD_CHARACTERS["?"]: "Write ?= ?! ?< ?> ?<= or ?>=",
    BAD_CHARACTERS[","]: "Write : between the items",
    BAD_CHARACTERS['"']: "Put text between backticks: `Ali`",    # the same for '
}
OTHER_HINT = "Remove this character, or put it inside a text: `...`"


def fix_hint(message):
    """The "how to fix" hint of one lexical error message."""
    return FIX_HINTS.get(message, OTHER_HINT)


def fits(char_class, char, lexeme):
    """Does the character belong to the class? char is "" at the end of the
    code. lexeme is the part of the token read so far (for announce!)."""
    if char_class == END_CLASS:
        return True                          # "end" fits anything, so it comes last
    if char == "":
        return False                         # at the end of the code only "end" fits
    if char_class == TEXT_CLASS:
        return char not in "`\n"
    if char_class == ANNOUNCE_CLASS:
        return lexeme + char in ANNOUNCE_FORMS
    if char_class in CHARACTER_CLASSES:
        return char in CHARACTER_CLASSES[char_class]
    return char == char_class                # a class of one character


def next_row(state, char, lexeme):
    """The first row of the table for this state whose class fits, or None."""
    for row in TRANSITIONS:
        if row[0] == state and fits(row[1], char, lexeme):
            return row
    return None


# ===========================================================================
# The trace: the walk of one token through the DFA
# ===========================================================================
@dataclass
class DFAStep:
    """One move of the DFA: from a state, on a character, to a state."""
    source: str          # the state before (an id of STATE_NAMES)
    char: str            # the character looked at ("" = the end of the code)
    target: str          # the state after
    char_class: str      # the class of the table row used ("" for a move to DEAD)

    def label(self):
        """What the arrow shows: the character, or "end" when the character is
        only looked at (it belongs to the next token)."""
        if self.char_class == END_CLASS:
            return "end"
        return char_name(self.char)


@dataclass
class TokenTrace:
    """The walk of one token (or of one lexical error)."""
    lexeme: str          # the characters as written in the code
    line: int
    col: int
    steps: list          # the DFASteps, from START to an accepting state or DEAD
    token: Token = None  # the token made; None for a lexical error
    error: str = ""      # the message of a lexical error

    def final(self):
        """The last state: an accepting state, or DEAD."""
        return self.steps[-1].target


def char_name(char):
    """A character as an arrow label: spaces and the end are written in words."""
    names = {" ": "space", "\t": "tab", "\n": "new line", "\r": "return", "": "end of code"}
    return names.get(char, char)


# ===========================================================================
# The tokenizer
# ===========================================================================
class Lexer(Phase):
    """Turns source text into a list of tokens."""

    name = "Tokenizer"   # shown at the start of every error message

    def __init__(self, errors, trace=False):
        super().__init__(errors)
        self.trace = trace     # True: also record the DFA walk of every token
        self.traces = []       # the TokenTraces, in the order of the code

    def run(self, source):
        """Tokenize the whole source. The last token is always EOF."""
        self.source = source   # the text being read
        self.pos = 0           # index of the next character to read
        self.line = 1          # line of that character (counted from 1)
        self.col = 1           # column of that character (counted from 1)
        self.tokens = []       # the tokens made so far
        self.traces = []

        # Each round handles one thing: a space, a comment, or one walk of the
        # DFA (a token or an error).
        while self.pos < len(self.source):
            char = self.source[self.pos]
            if char in " \t\r\n":
                self.advance(1)              # spaces, tabs and new lines: skip
            elif char == "@":
                self.skip_comment()
            else:
                self.read_token()

        self.add_token(TokenType.EOF, "", self.line, self.col)
        return self.tokens

    # ----- small helpers ---------------------------------------------------

    def advance(self, count):
        """Move forward by count characters, keeping line and col correct."""
        for _ in range(count):
            if self.source[self.pos] == "\n":
                self.line += 1     # a new line starts...
                self.col = 1       # ...back at column 1
            else:
                self.col += 1
            self.pos += 1

    def add_token(self, token_type, value, line, col):
        """Make one token and put it at the end of the list."""
        self.tokens.append(Token(token_type, value, line, col))

    def end_of_line(self):
        """Return the index where the current line ends."""
        end = self.source.find("\n", self.pos)
        if end == -1:                  # find gives -1 when there is no new line,
            end = len(self.source)     # so this is the last line of the file
        return end

    # ----- comments ----------------------------------------------------------

    def skip_comment(self):
        """Skip  @ a one-line note  or  @@ a note over several lines @@."""
        if not self.source.startswith("@@", self.pos):
            # One @ : the comment goes to the end of the line.
            self.advance(self.end_of_line() - self.pos)
            return

        # Two @ : look for the closing @@, starting after the opening one.
        closing = self.source.find("@@", self.pos + 2)
        if closing == -1:
            self.errors.error(self.name, self.line, self.col, UNCLOSED_NOTE)
            # Skip only this line, so the lines below are still checked.
            self.advance(self.end_of_line() - self.pos)
        else:
            self.advance(closing + 2 - self.pos)   # + 2 also skips the closing @@

    # ----- one walk of the DFA ---------------------------------------------

    def read_token(self):
        """Walk the DFA from START. Take characters while a row of the table
        fits (always the longest token: +++ before ++). Then make the token,
        or report the error if the walk did not end in an accepting state."""
        line, col = self.line, self.col        # where the token starts
        state = "START"
        end = self.pos                         # index after the last character taken
        steps = []
        while True:
            char = self.source[end:end + 1]    # the next character, "" at the end
            row = next_row(state, char, self.source[self.pos:end])
            if row is None:
                break                          # no row fits: the walk stops here
            steps.append(DFAStep(state, char, row[2], row[1]))
            if row[1] != END_CLASS:            # "end" only looks at the character
                end += 1
            state = row[2]

        if state in ACCEPTING:
            lexeme = self.source[self.pos:end]
            token_type = self.token_type(state, lexeme)
            value = lexeme[1:-1] if token_type == TokenType.TEXT else lexeme  # no backticks
            self.add_token(token_type, value, line, col)
            self.advance(len(lexeme))
            self.record(lexeme, line, col, steps, self.tokens[-1], "")
            return

        # Stuck in a state that is not accepting: a lexical error.
        steps.append(DFAStep(state, char, DEAD, ""))
        first = self.source[self.pos]
        message = DEAD_MESSAGES.get(state, BAD_CHARACTERS.get(
            first, f"`{first}` is not allowed in class"))
        self.errors.error(self.name, line, col, message)
        if state == "TEXT_OPEN":
            skip = self.end_of_line() - self.pos   # skip only this line
        else:
            skip = max(end - self.pos, 1)          # what was read, at least one character
        lexeme = self.source[self.pos:self.pos + skip]
        self.advance(skip)
        self.record(lexeme, line, col, steps, None, message)

    def token_type(self, state, lexeme):
        """The type of the finished token. A finished name is a TYPE or a
        KEYWORD when it is a reserved word."""
        if state == "IDENTIFIER":
            if lexeme in TYPES:
                return TokenType.TYPE
            if lexeme in RESERVED_WORDS:
                return TokenType.KEYWORD
        return ACCEPTING[state]

    def record(self, lexeme, line, col, steps, token, error):
        """Keep the walk, but only in trace mode."""
        if self.trace:
            self.traces.append(TokenTrace(lexeme, line, col, steps, token, error))
