"""
lexer.py - Phase 1: the tokenizer.

It reads the source text one character at a time, from left to right, and
groups the characters into tokens:

    marks x := 5$   ->   TYPE marks, IDENTIFIER x, ASSIGN :=, NUMBER 5, END $

Spaces and comments make no tokens. A character that does not belong to
ClassLang is reported to the ErrorHandler and skipped, and the tokenizer keeps
going, so one run shows every mistake.
"""

from compiler.phase import Phase
from compiler.tokens import (
    Token, TokenType, RESERVED_WORDS, TYPES, ANNOUNCE_FORMS, SYMBOLS, SYMBOL_TYPES,
)

# The characters that numbers and names are made of.
DIGITS = "0123456789"
LETTERS = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ"
NAME_START = LETTERS + "_"           # a name starts with a letter or _
NAME_CHARS = NAME_START + DIGITS     # after that, digits are allowed too

# Characters that are common mistakes -> the message that explains the fix.
# They are looked up only after no correct symbol was found, so "+" here
# means a "+" on its own, not the start of "++".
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


class Lexer(Phase):
    """Turns source text into a list of tokens."""

    name = "Tokenizer"   # shown at the start of every error message

    def run(self, source):
        """Tokenize the whole source. The last token is always EOF."""
        self.source = source   # the text being read
        self.pos = 0           # index of the next character to read
        self.line = 1          # line of that character (counted from 1)
        self.col = 1           # column of that character (counted from 1)
        self.tokens = []       # the tokens made so far

        # Each round handles one thing: a space, a comment, a token or an
        # error. The first character decides which one it is.
        while self.pos < len(self.source):
            char = self.source[self.pos]
            if char in " \t\r\n":
                self.advance(1)              # spaces, tabs and new lines: skip
            elif char == "@":
                self.skip_comment()
            elif char == "`":
                self.read_text()
            elif char in DIGITS:
                self.read_number()
            elif char in NAME_START:
                self.read_word()
            else:
                self.read_symbol()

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

    def end_of_run(self, start, allowed):
        """Starting at index start, pass over every character that is in
        allowed. Return the index of the first one that is not."""
        end = start
        while end < len(self.source) and self.source[end] in allowed:
            end += 1
        return end

    # ----- one method for each kind of thing -------------------------------

    def skip_comment(self):
        """Skip  @ a one-line note  or  @@ a note over several lines @@."""
        if not self.source.startswith("@@", self.pos):
            # One @ : the comment goes to the end of the line.
            self.advance(self.end_of_line() - self.pos)
            return

        # Two @ : look for the closing @@, starting after the opening one.
        closing = self.source.find("@@", self.pos + 2)
        if closing == -1:
            self.errors.error(self.name, self.line, self.col,
                              "Note opened with `@@` but never closed")
            # Skip only this line, so the lines below are still checked.
            self.advance(self.end_of_line() - self.pos)
        else:
            self.advance(closing + 2 - self.pos)   # + 2 also skips the closing @@

    def read_text(self):
        """Read `some text` as one TEXT token, without the backticks.
        Text must start and end on the same line."""
        line, col = self.line, self.col        # the token starts at the backtick
        # Look for the closing backtick, but only up to the end of this line.
        closing = self.source.find("`", self.pos + 1, self.end_of_line())
        if closing == -1:
            self.errors.error(self.name, line, col,
                              "Text started but never closed with a backtick")
            # Skip only this line, so the lines below are still checked.
            self.advance(self.end_of_line() - self.pos)
        else:
            value = self.source[self.pos + 1:closing]   # between the backticks
            self.advance(closing + 1 - self.pos)        # + 1 skips the closing one
            self.add_token(TokenType.TEXT, value, line, col)

    def read_number(self):
        """Read digits, then optionally a point and more digits: 85 or 3.14."""
        line, col = self.line, self.col
        end = self.end_of_run(self.pos, DIGITS)
        # The point belongs to the number only if a digit comes after it.
        # source[end + 1:end + 2] is that next character, or "" at the end.
        next_char = self.source[end + 1:end + 2]
        if self.source.startswith(".", end) and next_char != "" and next_char in DIGITS:
            end = self.end_of_run(end + 1, DIGITS)
        value = self.source[self.pos:end]
        self.advance(len(value))
        self.add_token(TokenType.NUMBER, value, line, col)

    def read_word(self):
        """Read a word and decide if it is a TYPE, a KEYWORD or an IDENTIFIER."""
        line, col = self.line, self.col
        end = self.end_of_run(self.pos, NAME_CHARS)
        # announce! and announce~ are one token: if the word plus the very
        # next character is one of them, take that character as well.
        if self.source[self.pos:end + 1] in ANNOUNCE_FORMS:
            end += 1
        value = self.source[self.pos:end]
        self.advance(len(value))

        if value in TYPES:
            token_type = TokenType.TYPE
        elif value in RESERVED_WORDS or value in ANNOUNCE_FORMS:
            token_type = TokenType.KEYWORD
        else:
            token_type = TokenType.IDENTIFIER
        self.add_token(token_type, value, line, col)

    def read_symbol(self):
        """Read the longest symbol that fits here, or report a bad character."""
        # SYMBOLS is sorted longest first, so +++ is tried before ++ and the
        # first symbol that fits is always the longest one.
        for symbol in SYMBOLS:
            if self.source.startswith(symbol, self.pos):
                self.add_token(SYMBOL_TYPES[symbol], symbol, self.line, self.col)
                self.advance(len(symbol))
                return

        # No symbol fits. Use the special message for this character if there
        # is one, otherwise the general message.
        char = self.source[self.pos]
        message = BAD_CHARACTERS.get(char, f"`{char}` is not allowed in class")
        self.errors.error(self.name, self.line, self.col, message)
        self.advance(1)   # skip the bad character and keep going
