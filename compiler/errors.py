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


def comment_start(code):
    """Where a comment (@ or @@) starts in a line of code, or the length of
    the line when it has none. An @ inside a text (between backticks) is not
    a comment."""
    in_text = False
    for index, char in enumerate(code):
        if char == "`":
            in_text = not in_text                # a backtick opens or closes a text
        elif char == "@" and not in_text:
            return index
    return len(code)


def wrong_end(code, start):
    """Where the wrong characters that begin at index start end: after a whole
    name or number, a whole text, or a group of symbols. It is start itself
    when there is nothing there (a space or the end of the line): then
    something is missing at that place."""
    if start >= len(code) or code[start].isspace():
        return start
    end = start + 1
    if code[start].isalnum() or code[start] == "_":          # a name or a number
        while end < len(code) and (code[end].isalnum() or code[end] in "_."):
            end += 1
    elif code[start] == "`":                                 # a text: up to its closing `
        closing = code.find("`", end)
        end = len(code) if closing == -1 else closing + 1
    else:                                                    # symbols, like ; or ?<
        while (end < len(code) and not code[end].isspace() and not code[end].isalnum()
               and code[end] not in "_`@"):
            end += 1
    return end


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

    def of_phase(self, phase):
        """Only the errors and warnings of one phase (e.g. "Tokenizer"), sorted
        by line, then by column. Each phase's Errors tab shows these."""
        return [message for message in self.sorted_messages() if message.phase == phase]

    def code_parts(self, message):
        """The line of code of a message in three parts: (before the mistake,
        the wrong characters, after them), for the Code cell of an Errors table.
        A comment at the end (@ ...) and the spaces at the start are left out.
        The wrong part is "" when something is missing there, like a $.
        None when the message has no line of code."""
        if not 1 <= message.line <= len(self.source_lines):
            return None
        code = self.source_lines[message.line - 1]
        start = message.col - 1                  # the index of the first wrong character
        end = wrong_end(code, start)
        cut = comment_start(code)
        if start < cut:                          # (a mistake inside the comment keeps it)
            code = code[:cut].rstrip()           # only the code, not the comment
        start, end = min(start, len(code)), min(end, len(code))
        indent = min(len(code) - len(code.lstrip()), start)   # the spaces at the start
        return code[indent:start], code[start:end], code[end:]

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
