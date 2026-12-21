"""
errors.py - one shared ErrorHandler for every phase of the compiler.

Each phase reports problems here instead of stopping the program, so the
compiler can collect several errors and show them all at the end.

Message format, with the line of code and a ^ under the mistake:

    [Syntax] Line 2, Col 17: Homework incomplete! `$` missing at the end of the line
        2 |     marks x := 5
          |                 ^
"""

import difflib                      # standard library: finds similar words
from dataclasses import dataclass

from compiler.tokens import RESERVED_WORDS, BUILTINS


@dataclass
class CompilerMessage:
    """One error or warning, and where it happened."""
    phase: str     # which phase found it, e.g. "Tokenizer"
    line: int      # line number in the source
    col: int       # column number in the source
    message: str   # what went wrong
    is_warning: bool = False   # True for a warning, False for an error

    def __str__(self):
        # This is the one message format used by the whole compiler.
        kind = "Warning: " if self.is_warning else ""
        return f"[{self.phase}] Line {self.line}, Col {self.col}: {kind}{self.message}"


class ErrorHandler:
    """Collects the errors and warnings from all phases."""

    def __init__(self, source=None):
        """source is the program text. It can be left out: then the messages
        are shown without the line of code and the ^."""
        self.errors = []     # list of CompilerMessage (problems that stop compiling)
        self.warnings = []   # list of CompilerMessage (problems that do not stop it)
        self.source_lines = []
        if source is not None:
            self.source_lines = source.split("\n")   # line 1 is source_lines[0]

    def error(self, phase, line, col, message):
        """Record an error."""
        self.errors.append(CompilerMessage(phase, line, col, message))

    def warning(self, phase, line, col, message):
        """Record a warning."""
        self.warnings.append(CompilerMessage(phase, line, col, message, is_warning=True))

    def has_errors(self):
        """True if at least one error was recorded."""
        return len(self.errors) > 0

    def sorted_messages(self):
        """All errors and warnings together, sorted by line, then by column."""
        return sorted(self.errors + self.warnings,
                      key=lambda message: (message.line, message.col))

    def format_message(self, message):
        """One message as text, with the line of code and a ^ below it."""
        if message.line > len(self.source_lines):
            return str(message)          # no source code: skip the ^ part
        code = self.source_lines[message.line - 1]
        # The ^ needs col - 1 characters before it. They are spaces, but a tab
        # in the code stays a tab, so that the ^ moves just as far as the code.
        before = code[:message.col - 1]
        padding = "".join("\t" if char == "\t" else " " for char in before)
        # :>5 puts the line number on the right side of 5 spaces
        return (f"{message}\n"
                f"{message.line:>5} | {code}\n"
                f"{'':>5} | {padding}^")

    def summary(self):
        """The last line of the output, e.g. "4 errors, 0 warnings"."""
        if not self.errors and not self.warnings:
            return "No errors"
        # "1 error" but "2 errors"
        error_word = "error" if len(self.errors) == 1 else "errors"
        warning_word = "warning" if len(self.warnings) == 1 else "warnings"
        return (f"{len(self.errors)} {error_word}, "
                f"{len(self.warnings)} {warning_word}")

    def print_messages(self):
        """Print every message from top to bottom, then the summary line."""
        for message in self.sorted_messages():
            print(self.format_message(message))
            print()
        print(self.summary())

    def suggest(self, word, choices=None):
        """
        Find the known word closest to a misspelled one, for a
        "Did you mean ...?" hint. Returns the closest word, or None.

        By default it compares with all reserved words and built-in names.
        A later phase can pass its own choices, e.g. the declared variables.
        """
        if choices is None:
            choices = list(RESERVED_WORDS) + BUILTINS
        # get_close_matches gives the best matches that are at least 60% alike.
        # n=1 means we only want the single best one.
        matches = difflib.get_close_matches(word, choices, n=1, cutoff=0.6)
        if matches:
            return matches[0]
        return None
