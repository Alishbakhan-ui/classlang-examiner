"""
parser.py - Phase 2: the syntax analyzer.

It reads the tokens from left to right, checks that they follow the grammar in
SPEC.md, and builds the syntax tree (see ast_nodes.py).

The method is called recursive descent: there is one method for each grammar
rule, and a rule that uses another rule calls its method. For example
    while_loop = "study" expr block
becomes a method that reads "study", then calls parse_expr and parse_block.

When something is wrong, the method reports it and raises ParseError. This
jumps out to the nearest list of statements, which skips ahead to the next
$ or ] and keeps parsing, so one run shows every syntax error.
"""

import functools                # wraps: keeps the name of a traced method
from dataclasses import dataclass

from compiler.phase import Phase
from compiler.tokens import Token, TokenType, TYPES
from compiler.ast_nodes import (
    Program, Function, Param, VarDecl, ArrayDecl, Assign, IncDec, Promote,
    If, Retest, Quiz, Option, While, DoWhile, Roll, Revise, Output, Report,
    Answer, Break, Skip, CallStmt, BinaryOp, UnaryOp, Literal, Name, Index,
    Call, Ask,
)

# The types a variable can have. "free" is only for functions.
VARIABLE_TYPES = ["marks", "decimal", "text", "status"]

# The words that can come first outside every function.
TOP_LEVEL_WORDS = VARIABLE_TYPES + ["free", "rule"]

# The words that can come first in a statement, or after the block of a test.
# They are used to guess what a misspelled word was meant to be.
STATEMENT_WORDS = VARIABLE_TYPES + [
    "rule", "test", "retest", "otherwise", "quiz", "study", "homework", "roll",
    "revise", "announce", "report", "answer", "break", "skip", "promote", "demote",
]


class ParseError(Exception):
    """Raised after an error was reported, to leave the broken statement."""


# ---------------------------------------------------------------------------
# Trace mode (Step 3B). Parser(errors, trace=True) records every parse
# function that is entered and left, and every token that is read, so that the
# dashboard can show the trace and a call graph. Without trace=True nothing is
# recorded, and with it the tree and the errors are exactly the same.
# ---------------------------------------------------------------------------
@dataclass
class TraceEvent:
    """One line of the trace."""
    kind: str      # "enter", "exit" or "match"
    name: str      # the parse function, or for "match" the token's value
    depth: int     # how many parse functions are running around this one
    line: int      # where in the program it happened
    col: int


def traced(method):
    """Put @traced above a parse function to make it show up in the trace.
    When trace mode is off, the wrapper only calls the method."""
    @functools.wraps(method)
    def wrapper(self, *args, **kwargs):
        if not self.tracing:
            return method(self, *args, **kwargs)
        self.trace_enter(method.__name__)
        try:
            return method(self, *args, **kwargs)
        finally:                                 # also when a ParseError leaves it
            self.trace_exit(method.__name__)
    return wrapper


class Parser(Phase):
    """Turns the list of tokens into a syntax tree."""

    name = "Syntax"   # shown at the start of every error message

    def __init__(self, errors, trace=False):
        super().__init__(errors)
        self.tracing = trace         # True: record the trace (see traced above)

    def run(self, tokens):
        """Parse all the tokens. Returns the Program node."""
        self.tokens = list(tokens)   # a copy, because fix_spelling changes it
        self.pos = 0                 # index of the token we are looking at

        # Trace mode: what was recorded (used only when self.tracing is True)
        self.trace = []              # list of TraceEvent
        self.call_stack = []         # the parse functions running now
        self.call_counts = {}        # (caller, called) -> how many calls
        self.self_calls = set()      # functions that called themselves

        # Above 0: some ] is missing. Below 0: some [ is missing.
        # This helps to choose the best way to go on after a bracket error.
        brackets = [t.value for t in tokens if t.type == TokenType.BRACKET]
        self.bracket_balance = brackets.count("[") - brackets.count("]")

        return self.parse_program()

    # =======================================================================
    # Helpers: looking at tokens
    # =======================================================================

    @property
    def current(self):
        """The token we are looking at now."""
        return self.tokens[self.pos]

    @property
    def previous(self):
        """The token we read last."""
        return self.tokens[self.pos - 1]

    def peek(self, ahead):
        """The token that is `ahead` places further on (EOF at the end)."""
        return self.tokens[min(self.pos + ahead, len(self.tokens) - 1)]

    def at(self, *values, ahead=0):
        """Is the token one of these words or symbols?
        TEXT is left out, because the text `$` is not the symbol $."""
        token = self.peek(ahead)
        return token.type != TokenType.TEXT and token.value in values

    def at_type(self, *types, ahead=0):
        """Is the token of one of these token types?"""
        return self.peek(ahead).type in types

    def advance(self):
        """Read the current token: return it and move to the next one."""
        token = self.current
        if token.type != TokenType.EOF:   # never move past the end
            self.pos += 1
            if self.tracing:
                self.trace.append(TraceEvent("match", token.value, len(self.call_stack),
                                             token.line, token.col))
        return token

    def starts_function(self):
        """Does a function start here?  That is: type, name, <"""
        return self.at_type(TokenType.TYPE) and (
            self.at("<", ahead=2) or self.at("lecture", ahead=1))

    def statement_ended(self):
        """True where a statement must be over: at $ or ], at the end of the
        program, or when the next token is on a new line."""
        return (self.at("$", "]") or self.at_type(TokenType.EOF)
                or self.current.line > self.previous.line)

    # =======================================================================
    # Helpers: trace mode
    # =======================================================================

    def trace_enter(self, name):
        """A parse function starts. Count the call from the function that
        is running now; a function that calls itself is marked."""
        if self.call_stack:
            caller = self.call_stack[-1]
            pair = (caller, name)
            self.call_counts[pair] = self.call_counts.get(pair, 0) + 1
            if caller == name:
                self.self_calls.add(name)
        self.trace.append(TraceEvent("enter", name, len(self.call_stack),
                                     self.current.line, self.current.col))
        self.call_stack.append(name)

    def trace_exit(self, name):
        """A parse function ends (normally or with a ParseError)."""
        self.call_stack.pop()
        self.trace.append(TraceEvent("exit", name, len(self.call_stack),
                                     self.current.line, self.current.col))

    # =======================================================================
    # Helpers: reporting errors
    # =======================================================================

    def report(self, token, message):
        """Report an error at a token, and keep going."""
        self.errors.error(self.name, token.line, token.col, message)

    def fail(self, token, message):
        """Report an error and return a ParseError, used as: raise self.fail()"""
        self.report(token, message)
        return ParseError()

    def expected(self, what):
        """The general message: what should be here, and what is here."""
        if self.at_type(TokenType.EOF):
            found = "the end of the program"
        else:
            found = f"`{self.current.value}`"
        return f"Expected {what} but found {found}"

    def reserved_message(self, token):
        """The message for a reserved word that is used as a name."""
        return f"`{token.value}` is a reserved word. Choose another name"

    # =======================================================================
    # Helpers: reading a token that must be there
    # =======================================================================

    def expect(self, value):
        """Read this exact word or symbol, or fail."""
        if not self.at(value):
            raise self.fail(self.current, self.expected(f"`{value}`"))
        return self.advance()

    def expect_name(self):
        """Read a name and return it, or fail."""
        if self.at_type(TokenType.KEYWORD, TokenType.TYPE):
            raise self.fail(self.current, self.reserved_message(self.current))
        if not self.at_type(TokenType.IDENTIFIER):
            raise self.fail(self.current, self.expected("a name"))
        return self.advance().value

    def expect_type(self):
        """Read marks, decimal, text or status and return it, or fail."""
        if not self.at(*VARIABLE_TYPES):
            raise self.fail(self.current, self.expected("a type"))
        return self.advance().value

    def expect_end(self):
        """Read the $ at the end of a statement."""
        if self.at("$"):
            self.advance()
        elif self.statement_ended():
            # Only the $ is missing. Nothing has to be skipped, so report it
            # on the line of the last token, right after it, and go on.
            last = self.previous
            length = len(last.value)
            if last.type == TokenType.TEXT:
                length += 2              # the two backticks are not in the value
            self.errors.error(self.name, last.line, last.col + length,
                              "Homework incomplete! `$` missing at the end of the line")
        else:
            raise self.fail(self.current, self.expected("`$`"))

    def expect_closing_angle(self, opening):
        """Read the > that closes `opening`, which is the < token."""
        if self.at(">"):
            self.advance()
            return
        found = self.current
        message = self.expected("`>`")
        # Is there a > further on in this statement? If not, it was forgotten.
        while not self.at(">", "$", "[", "]") and not self.at_type(TokenType.EOF):
            self.advance()
        if self.at(">"):
            raise self.fail(found, message)
        raise self.fail(opening, "A `<` was opened but never closed")

    def reject_reserved_name(self):
        """Fail for  text := 5$ , where a reserved word is used as a name."""
        if (self.at_type(TokenType.TYPE, TokenType.KEYWORD)
                and self.at_type(TokenType.ASSIGN, ahead=1)):
            raise self.fail(self.current, self.reserved_message(self.current))

    # =======================================================================
    # Helpers: going on after an error
    # =======================================================================

    def recover(self):
        """Skip ahead: past the next $, or up to the next ].
        If a block starts first, parse it, so the mistakes inside it are found
        too and its ] is not taken for the end of the block around it."""
        while not self.at("]") and not self.at_type(TokenType.EOF):
            if self.at("["):
                self.parse_block()
                return
            if self.at("$"):
                self.advance()
                return
            self.advance()

    def skip_to_block(self):
        """If a [ comes before the next $ or ], move to it and return True.
        Otherwise stay here and return False."""
        ahead = 0
        while not (self.at("[", "$", "]", ahead=ahead)
                   or self.at_type(TokenType.EOF, ahead=ahead)):
            ahead += 1
        if self.at("[", ahead=ahead):
            self.pos += ahead
            return True
        return False

    def fix_spelling(self, choices):
        """If the current word is unknown but close to one of the choices,
        report "Did you mean ...?" and read it as the right word from now on."""
        word = self.current
        if word.type != TokenType.IDENTIFIER:
            return
        # A name followed by one of these is a correct statement, not a typo.
        if (self.at("<", "(", ahead=1)
                or self.at_type(TokenType.ASSIGN, TokenType.INCDEC, ahead=1)):
            return
        guess = self.errors.suggest(word.value, choices)
        if guess is not None:
            self.report(word, f"`{word.value}` not found. Did you mean `{guess}`?")
            token_type = TokenType.TYPE if guess in TYPES else TokenType.KEYWORD
            self.tokens[self.pos] = Token(token_type, guess, word.line, word.col)

    # =======================================================================
    # Program and functions
    # =======================================================================

    @traced
    def parse_program(self):
        """program = { declaration | function } main_function"""
        items = []
        lecture_done = False
        while not self.at_type(TokenType.EOF):
            try:
                if lecture_done:         # lecture must be the last thing
                    lecture_done = False     # say it only once
                    self.report(self.current,
                                self.expected("the end of the program after `lecture`"))
                    if not self.at(*TOP_LEVEL_WORDS):
                        raise ParseError()
                item = self.parse_top_level()
                items.append(item)
                if isinstance(item, Function) and item.name == "lecture":
                    lecture_done = True
            except ParseError:
                self.recover()
                if self.at("]"):         # there is no block to close out here
                    self.advance()

        keywords = [t.value for t in self.tokens if t.type == TokenType.KEYWORD]
        if "lecture" not in keywords:
            self.report(self.current, "No lecture found! Every program needs "
                                      "`marks lecture<> [ ]`")
        return Program(1, 1, items)

    @traced
    def parse_top_level(self):
        """One declaration or function, outside every block."""
        self.fix_spelling(TOP_LEVEL_WORDS)
        self.reject_reserved_name()
        if self.starts_function() or self.at("free"):
            return self.parse_function()
        if self.at("rule", *VARIABLE_TYPES):
            return self.parse_declaration()
        raise self.fail(self.current, self.expected("a function or a variable"))

    @traced
    def parse_function(self):
        """function      = ( type | "free" ) IDENT "<" [ param { ":" param } ] ">" block
        main_function = "marks" "lecture" "<" ">" block"""
        start = self.advance()               # the return type
        name = ""
        params = []
        try:
            if self.at("lecture"):
                name = self.advance().value
                if start.value != "marks":
                    self.report(start, "Expected `marks` before `lecture` "
                                       f"but found `{start.value}`")
            else:
                name = self.expect_name()
            opening = self.expect("<")
            # lecture has no inputs, so for lecture the > must come next.
            # At [ the > was forgotten: expect_closing_angle reports it.
            if name != "lecture" and not self.at(">", "["):
                params.append(self.parse_param())
                while self.at(":"):
                    self.advance()
                    params.append(self.parse_param())
            self.expect_closing_angle(opening)
        except ParseError:
            if not self.skip_to_block():     # the body can still be checked
                raise
        body = self.parse_block(go_on=True)
        return Function(start.line, start.col, start.value, name, params, body)

    @traced
    def parse_param(self):
        """param = type IDENT"""
        start = self.current
        param_type = self.expect_type()
        return Param(start.line, start.col, param_type, self.expect_name())

    # =======================================================================
    # Blocks
    # =======================================================================

    @traced
    def parse_block(self, go_on=False):
        """block = "[" { statement } "]"
        Returns the list of statements. For go_on, see open_block."""
        opening = self.open_block(go_on)
        statements = self.parse_statements(opening, "]")
        self.close_block(opening)
        return statements

    def open_block(self, go_on):
        """Read the [ and return it. If it is missing, report that, and then
        either return None, to go on as if it was there, or fail."""
        if self.at("["):
            return self.advance()
        self.report(self.current, self.expected("`[`"))
        # Something extra may stand before the [ , like the > 5 in: test x > 5 [
        # A keyword or type is the start of the first statement: do not skip it.
        if not self.at_type(TokenType.KEYWORD, TokenType.TYPE) and self.skip_to_block():
            return self.advance()
        # Go on if the caller asks for it, or if there is a ] too many: then
        # the block does end with ] and only its [ was forgotten.
        if go_on or self.bracket_balance < 0:
            return None
        raise ParseError()

    def close_block(self, opening):
        """Read the ] of the block that started at `opening`."""
        if self.at("]"):
            self.advance()
        elif opening is not None:
            self.report(opening, "A `[` was opened but never closed")

    def is_cut_off(self, opening):
        """Did the block stop without its ] ?  This is so at the end of the
        program, or when the next function starts while a ] is missing."""
        return self.at_type(TokenType.EOF) or (
            self.starts_function() and (opening is None or self.bracket_balance > 0))

    @traced
    def parse_statements(self, opening, *ends):
        """Parse statements until one of the words or symbols in `ends`."""
        statements = []
        while not self.at(*ends) and not self.is_cut_off(opening):
            if self.at("option", "others") and self.bracket_balance > 0:
                break                # the ] of the option before it is missing
            try:
                statements.append(self.parse_statement())
            except ParseError:
                self.recover()       # skip the broken statement and go on
        return statements

    # =======================================================================
    # Statements
    # =======================================================================

    @traced
    def parse_statement(self):
        """The first token decides which statement this is."""
        self.fix_spelling(STATEMENT_WORDS)
        self.reject_reserved_name()

        if self.at("rule", *VARIABLE_TYPES):
            return self.parse_declaration()
        if self.at_type(TokenType.IDENTIFIER):
            return self.parse_name_statement()
        if self.at("+++", "---"):
            return self.parse_incdec()
        if self.at("promote", "demote"):
            return self.parse_promote()
        if self.at("test"):
            return self.parse_if()
        if self.at("retest"):
            self.report(self.current, "A retest needs a test first")
            return self.parse_if()           # go on as if it was a test
        if self.at("quiz"):
            return self.parse_quiz()
        if self.at("study"):
            return self.parse_while()
        if self.at("homework"):
            return self.parse_do_while()
        if self.at("roll"):
            return self.parse_roll()
        if self.at("revise"):
            return self.parse_revise()
        if self.at("announce", "announce!", "announce~"):
            return self.parse_output()
        if self.at("answer"):
            return self.parse_answer()
        if self.at("report", "break", "skip"):
            return self.parse_single_word()
        raise self.fail(self.current, self.expected("a statement"))

    @traced
    def parse_declaration(self):
        """declaration = [ "rule" ] type IDENT ( variable_rest | array_rest )"""
        start = self.current
        is_rule = self.at("rule")
        if is_rule:
            self.advance()
        var_type = self.expect_type()
        name = self.expect_name()
        if self.at("("):
            return self.parse_array_rest(start, is_rule, var_type, name)
        return self.parse_variable_rest(start, is_rule, var_type, name)

    @traced
    def parse_variable_rest(self, start, is_rule, var_type, name):
        """variable_rest = { ":" IDENT } [ ":=" expr ] "$" """
        names = [name]
        while self.at(":"):
            self.advance()
            names.append(self.expect_name())
        value = None
        if self.at(":="):
            self.advance()
            value = self.parse_expr()
        self.expect_end()
        return VarDecl(start.line, start.col, var_type, names, value, is_rule)

    @traced
    def parse_array_rest(self, start, is_rule, var_type, name):
        """array_rest = "(" [ NUMBER ] ")"
                     [ ":=" "(" [ expr { ":" expr } ] ")" ] "$" """
        self.expect("(")
        size = None
        if self.at_type(TokenType.NUMBER):
            size = self.advance().value
        self.expect(")")
        values = None
        if self.at(":="):
            self.advance()
            self.expect("(")
            values = []
            if not self.at(")"):
                values = self.parse_expr_list()
            self.expect(")")
        self.expect_end()
        return ArrayDecl(start.line, start.col, var_type, name, size, values, is_rule)

    @traced
    def parse_name_statement(self):
        """A statement that starts with a name. What follows the name decides:
        a call  greet<>$ , an assignment  x := 5$  or a postfix  i+++$ """
        start = self.current
        if self.at("<", ahead=1):
            call = self.parse_call()
            self.expect_end()
            return CallStmt(start.line, start.col, call)

        target = self.parse_target()
        if self.at_type(TokenType.ASSIGN):
            return self.parse_assignment(target)
        if self.at("+++", "---"):
            operator = self.advance().value
            self.expect_end()
            return IncDec(start.line, start.col, operator, False, target)
        raise self.fail(self.current, self.expected(
            f"`:=`, `+++`, `---` or `<` after `{start.value}`"))

    @traced
    def parse_assignment(self, target):
        """assignment = target ( ":=" | "++=" | "--=" | ... ) expr "$"
        The target has been read already."""
        operator = self.advance().value
        value = self.parse_expr()
        self.expect_end()
        return Assign(target.line, target.col, target, operator, value)

    @traced
    def parse_target(self):
        """target = IDENT [ "(" expr ")" ]"""
        start = self.current
        name = self.expect_name()
        if not self.at("("):
            return Name(start.line, start.col, name)
        self.advance()
        index = self.parse_expr()
        self.expect(")")
        return Index(start.line, start.col, name, index)

    @traced
    def parse_incdec(self):
        """incdec = ( "+++" | "---" ) target "$"
        The postfix form starts with a name: see parse_name_statement."""
        start = self.advance()
        target = self.parse_target()
        self.expect_end()
        return IncDec(start.line, start.col, start.value, True, target)

    @traced
    def parse_promote(self):
        """promote = ( "promote" | "demote" ) target "$" """
        start = self.advance()
        target = self.parse_target()
        self.expect_end()
        return Promote(start.line, start.col, start.value, target)

    @traced
    def parse_condition(self):
        """The expr between a word like test and its block. If it is wrong,
        move to the [ so that the block can still be checked."""
        try:
            return self.parse_expr()
        except ParseError:
            if not self.skip_to_block():
                raise
            return None

    @traced
    def parse_if(self):
        """if_stmt = "test" expr block { "retest" expr block } [ "otherwise" block ]"""
        start = self.advance()
        condition = self.parse_condition()
        body = self.parse_block()

        retests = []
        self.fix_spelling(STATEMENT_WORDS)       # it may be a misspelled retest
        while self.at("retest"):
            word = self.advance()
            retest_condition = self.parse_condition()
            retest_body = self.parse_block()
            retests.append(Retest(word.line, word.col, retest_condition, retest_body))
            self.fix_spelling(STATEMENT_WORDS)

        otherwise = None
        if self.at("otherwise"):
            self.advance()
            otherwise = self.parse_block()
        return If(start.line, start.col, condition, body, retests, otherwise)

    @traced
    def parse_quiz(self):
        """quiz = "quiz" expr "[" { option } [ "others" "=>" block ] "]" """
        start = self.advance()
        value = self.parse_condition()
        opening = self.open_block(go_on=self.at("option"))
        options = []
        others = None
        while not self.at("]") and not self.is_cut_off(opening):
            self.fix_spelling(["option", "others"])
            try:
                if others is not None and self.at("option", "others"):
                    # others must come last
                    self.report(self.current, self.expected("`]` after `others`"))
                if self.at("option"):
                    options.append(self.parse_option())
                elif self.at("others"):
                    self.advance()
                    self.expect("=>")
                    others = self.parse_option_block()
                elif opening is None:
                    break                        # no [ ], so the quiz ends here
                else:
                    raise self.fail(self.current, self.expected("`option` or `]`"))
            except ParseError:
                self.recover()
        self.close_block(opening)
        return Quiz(start.line, start.col, value, options, others)

    @traced
    def parse_option(self):
        """option = "option" literal { ":" literal } "=>" block"""
        start = self.advance()
        values = [self.parse_literal()]
        # A : is followed by one more value: a number, --number or text.
        while self.at(":") and (self.at("--", ahead=1) or
                                self.at_type(TokenType.NUMBER, TokenType.TEXT, ahead=1)):
            self.advance()
            values.append(self.parse_literal())
        if self.at(":"):
            # No value after it, so this : was written in the place of => ,
            # as in C++. Go on as if it was => .
            self.report(self.current, "Option labels end with `=>`, "
                                      "like `option 1 => [ ... ]`")
            self.advance()
        else:
            self.expect("=>")
        return Option(start.line, start.col, values, self.parse_option_block())

    @traced
    def parse_option_block(self):
        """The block of an option or of others."""
        if self.at("["):
            return self.parse_block()
        self.report(self.current, "An option needs a block: `option 1 => [ ... ]`")
        # Go on as if the [ ] was there, up to the next option.
        statements = self.parse_statements(None, "option", "others", "]")
        if self.at("]") and self.bracket_balance < 0:
            self.advance()           # only the [ was forgotten: this is its ]
        return statements

    @traced
    def parse_literal(self):
        """literal = [ "--" ] NUMBER | TEXT"""
        start = self.current
        if self.at_type(TokenType.TEXT):
            return Literal(start.line, start.col, "text", self.advance().value)
        is_negative = self.at("--")
        if is_negative:
            self.advance()
        if not self.at_type(TokenType.NUMBER):
            raise self.fail(self.current, self.expected("a number or text"))
        number = self.advance()
        literal = Literal(number.line, number.col, "number", number.value)
        if is_negative:
            return UnaryOp(start.line, start.col, "--", literal)
        return literal

    @traced
    def parse_while(self):
        """while_loop = "study" expr block"""
        start = self.advance()
        condition = self.parse_condition()
        return While(start.line, start.col, condition, self.parse_block())

    @traced
    def parse_do_while(self):
        """do_while = "homework" block "study" expr "$" """
        start = self.advance()
        body = self.parse_block()
        self.expect("study")
        condition = self.parse_expr()
        self.expect_end()
        return DoWhile(start.line, start.col, body, condition)

    @traced
    def parse_roll(self):
        """roll = "roll" IDENT "from" expr "to" expr [ "by" expr ] block"""
        start = self.advance()
        counter = first = last = step = None
        try:
            counter = self.expect_name()
            self.expect("from")
            first = self.parse_expr()
            self.expect("to")
            last = self.parse_expr()
            if self.at("by"):
                self.advance()
                step = self.parse_expr()
        except ParseError:
            if not self.skip_to_block():     # the block can still be checked
                raise
        body = self.parse_block()
        return Roll(start.line, start.col, counter, first, last, step, body)

    @traced
    def parse_revise(self):
        """revise = "revise" expr "times" block"""
        start = self.advance()
        count = None
        try:
            count = self.parse_expr()
            self.expect("times")
        except ParseError:
            if not self.skip_to_block():
                raise
        return Revise(start.line, start.col, count, self.parse_block())

    @traced
    def parse_output(self):
        """output = ( "announce" | "announce!" | "announce~" ) expr "$" """
        start = self.advance()
        value = self.parse_expr()
        self.expect_end()
        return Output(start.line, start.col, start.value, value)

    @traced
    def parse_answer(self):
        """answer = "answer" [ expr ] "$" """
        start = self.advance()
        value = None
        if not self.statement_ended():       # there is something to give back
            value = self.parse_expr()
        self.expect_end()
        return Answer(start.line, start.col, value)

    @traced
    def parse_single_word(self):
        """report = "report" "$"   and also   "break" "$"   and   "skip" "$" """
        start = self.advance()
        self.expect_end()
        if start.value == "report":
            return Report(start.line, start.col)
        if start.value == "break":
            return Break(start.line, start.col)
        return Skip(start.line, start.col)

    # =======================================================================
    # Expressions
    #
    # Each level calls the level below it for its parts. The lowest level is
    # read first, so it binds tightest: in 3 ++ 4 ** 5, parse_additive gets
    # 4 ** 5 from parse_term as one finished part, so ** comes before ++.
    # =======================================================================

    def parse_binary(self, next_level, *operators):
        """Shared by all the levels of the form:  next { operator next }
        The loop makes it left to right: 9 -- 4 -- 2 is <9 -- 4> -- 2.
        It is a helper, not a grammar rule, so it is not @traced: in the trace,
        parse_expr calls parse_or directly."""
        left = next_level()
        while self.at(*operators):
            operator = self.advance()
            right = next_level()
            # What we have so far becomes the left side of the new node.
            left = BinaryOp(operator.line, operator.col, operator.value, left, right)
        return left

    @traced
    def parse_expr(self):
        """expr = or_expr { "&" or_expr }"""
        return self.parse_binary(self.parse_or, "&")

    @traced
    def parse_or(self):
        """or_expr = and_expr { "or" and_expr }"""
        return self.parse_binary(self.parse_and, "or")

    @traced
    def parse_and(self):
        """and_expr = not_expr { "and" not_expr }"""
        return self.parse_binary(self.parse_not, "and")

    @traced
    def parse_not(self):
        """not_expr = "not" not_expr | equality"""
        if self.at("not"):
            start = self.advance()
            return UnaryOp(start.line, start.col, "not", self.parse_not())
        return self.parse_equality()

    @traced
    def parse_equality(self):
        """equality = relation { ( "?=" | "?!" ) relation }"""
        return self.parse_binary(self.parse_relation, "?=", "?!")

    @traced
    def parse_relation(self):
        """relation = additive { ( "?<" | "?>" | "?<=" | "?>=" ) additive }"""
        return self.parse_binary(self.parse_additive, "?<", "?>", "?<=", "?>=")

    @traced
    def parse_additive(self):
        """additive = term { ( "++" | "--" ) term }"""
        return self.parse_binary(self.parse_term, "++", "--")

    @traced
    def parse_term(self):
        """term = unary { ( "**" | "//" | "%%" ) unary }"""
        return self.parse_binary(self.parse_unary, "**", "//", "%%")

    @traced
    def parse_unary(self):
        """unary = ( "--" | "+++" | "---" ) unary | power"""
        if self.at("--"):
            start = self.advance()
            return UnaryOp(start.line, start.col, "--", self.parse_unary())
        if self.at("+++", "---"):
            start = self.advance()
            return IncDec(start.line, start.col, start.value, True, self.parse_unary())
        return self.parse_power()

    @traced
    def parse_power(self):
        """power = postfix [ "^^" unary ]
        The right side calls parse_unary, which comes back here, so ^^ goes
        right to left: 2 ^^ 3 ^^ 2 is 2 ^^ <3 ^^ 2>."""
        left = self.parse_postfix()
        if self.at("^^"):
            operator = self.advance()
            right = self.parse_unary()
            return BinaryOp(operator.line, operator.col, "^^", left, right)
        return left

    @traced
    def parse_postfix(self):
        """postfix = primary [ "+++" | "---" ]"""
        node = self.parse_primary()
        if self.at("+++", "---"):
            operator = self.advance().value
            return IncDec(node.line, node.col, operator, False, node)
        return node

    @traced
    def parse_primary(self):
        """primary = NUMBER | TEXT | "present" | "absent" | "empty" | "newline"
                  | "ask" [ TEXT ] | call | target | "<" expr ">" """
        start = self.current
        if self.at_type(TokenType.NUMBER):
            return Literal(start.line, start.col, "number", self.advance().value)
        if self.at_type(TokenType.TEXT):
            return Literal(start.line, start.col, "text", self.advance().value)
        if self.at("present", "absent", "empty", "newline"):
            self.advance()
            return Literal(start.line, start.col, start.value, start.value)
        if self.at("ask"):
            self.advance()
            prompt = None
            if self.at_type(TokenType.TEXT):
                prompt = self.advance().value
            return Ask(start.line, start.col, prompt)
        if self.at_type(TokenType.IDENTIFIER):
            if self.at("<", ahead=1):        # < right after a name: a call
                return self.parse_call()
            return self.parse_target()
        if self.at("<"):                     # < anywhere else: a group
            # The tree needs no node for a group: its shape already shows
            # what belongs together.
            opening = self.advance()
            node = self.parse_expr()
            self.expect_closing_angle(opening)
            return node
        if self.at("promote", "demote"):
            symbol = "+++" if start.value == "promote" else "---"
            raise self.fail(start, f"`{start.value}` must be on its own line. "
                                   f"Use `{symbol}a` inside an expression")
        raise self.fail(start, self.expected("a value"))

    @traced
    def parse_call(self):
        """call = IDENT "<" [ expr { ":" expr } ] ">" """
        start = self.current
        name = self.expect_name()
        opening = self.expect("<")
        args = []
        # At $ [ or ] the > was forgotten: expect_closing_angle reports it.
        if not self.at(">", "$", "[", "]"):
            args = self.parse_expr_list()
        self.expect_closing_angle(opening)
        return Call(start.line, start.col, name, args)

    @traced
    def parse_expr_list(self):
        """expr { ":" expr }  -  the inputs of a call or the items of a list"""
        values = [self.parse_expr()]
        while self.at(":"):
            self.advance()
            values.append(self.parse_expr())
        return values
