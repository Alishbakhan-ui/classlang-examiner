"""
ll1.py - Step 3B: a table-driven predictive parser, the LL(1) parser of the
textbook. It runs on the same tokens as the real parser (parser.py), but it
uses the LL(1) table of grammar.py instead of one function per rule.

The method (Dragon book, Algorithm 4.34). There is a stack of grammar
symbols, with EOF at the bottom and the start symbol on top. Look at the top
of the stack and at the current token (its terminal a):
  - top is EOF and a is EOF          -> accept: the whole program fits
  - top is a terminal equal to a      -> match: pop it and read the next token
  - top is a terminal, not a          -> error: expected the top, found a
  - top is a non-terminal A           -> look in the table, M[A, a]:
        a production A -> X Y Z       -> pop A, push Z, Y, X (X ends on top)
        an empty cell                 -> error
Every step is recorded (Stack | Input | Action) for the dashboard and main.py,
and the parse tree is built on the way: the children of A are the symbols of
the production that was used.

One more rule, from the same chapter of the textbook: if M[A, a] is empty but
A can derive ε, the ε-production is used anyway. That never lets a mistake
through. It only finds it one step later, at a terminal, which gives a clear
message:  expected `$` but found `announce`  instead of "no rule for Postfix'".
"""

from dataclasses import dataclass, field

from compiler.errors import CompilerMessage, ErrorHandler
from compiler.grammar import END, EPSILON, ARROW, analyze, classlang_analysis, terminal_of
from compiler.phase import Phase
from compiler.tokens import Token, TokenType

# An error message lists the expected tokens if there are at most this many.
# Otherwise it names the rule, e.g. "expected a Statement".
MAX_LISTED = 5


@dataclass
class TreeNode:
    """One node of the LL(1) parse tree: a grammar symbol. A terminal gets the
    token it matched; a non-terminal gets the symbols of its production."""
    symbol: str
    token: object = None                       # the Token, for a terminal
    children: list = field(default_factory=list)

    def label(self):
        """IDENTIFIER, NUMBER and TEXT also show their value: IDENTIFIER total"""
        if self.token is not None and self.symbol != self.token.value:
            return f"{self.symbol} {show_token(self.token)}"
        return self.symbol


@dataclass
class Step:
    """One row of the stack simulation."""
    number: int
    stack: list        # the symbols on the stack, the top first
    remaining: list    # the tokens not read yet, the current one first
    action: str        # "match $", "Statement → Output", "accept" or "error: ..."
    cell: tuple = None # (A, a) when a cell of the table M was used


@dataclass
class LL1Result:
    """What the LL(1) parser gives back."""
    accepted: bool
    steps: list
    tree: TreeNode
    error: CompilerMessage = None              # None when accepted
    used_cells: set = field(default_factory=set)


def show_token(token):
    """A token as it is written in the program: text gets its backticks back."""
    if token.type == TokenType.TEXT:
        return f"`{token.value}`"
    if token.type == TokenType.EOF:
        return END
    return token.value


def describe(token):
    """A token for an error message: `announce`, or the end of the program."""
    if token.type == TokenType.EOF:
        return "the end of the program"
    return f"`{show_token(token)}`"


class LL1Parser(Phase):
    """The table-driven parser. It stops at the first error."""

    name = "LL(1)"

    def __init__(self, errors, analysis=None):
        super().__init__(errors)
        # The grammar, FIRST/FOLLOW and table M. By default: ClassLang's.
        self.analysis = analysis or classlang_analysis()

    def run(self, tokens):
        """Parse the tokens. Returns an LL1Result."""
        grammar = self.analysis.final
        table = self.analysis.table
        root = TreeNode(self.analysis.nonterminals[0])     # the start symbol

        # The stack holds (symbol, tree node) pairs. The top is the END of the
        # Python list, so append() pushes and pop() pops.
        stack = [(END, None), (root.symbol, root)]
        position = 0                                       # the current token
        steps = []
        used_cells = set()

        while True:
            symbol, node = stack[-1]
            token = tokens[position]
            terminal = terminal_of(token)
            step = Step(len(steps) + 1,
                        [s for s, _ in reversed(stack)],   # the top first
                        tokens[position:], "")
            steps.append(step)

            if symbol == END and terminal == END:
                step.action = "accept"
                return LL1Result(True, steps, root, None, used_cells)

            if symbol not in grammar:                      # a terminal on top
                if symbol == terminal:
                    stack.pop()
                    node.token = token
                    position += 1
                    step.action = f"match {show_token(token)}"
                    continue
                error = self.mismatch(symbol, tokens, position)
                step.action = f"error: {error.message}"
                return LL1Result(False, steps, root, error, used_cells)

            numbers = table.get((symbol, terminal))        # a non-terminal on top
            if numbers:
                step.cell = (symbol, terminal)
                used_cells.add(step.cell)
                number = numbers[0]                       # 0 conflicts: only one
                note = ""
            elif symbol in self.analysis.nullable:
                number = self.epsilon_production(symbol)   # the default (see the top)
                note = " (default, not in the table)"
            else:
                error = self.no_rule(symbol, token)
                step.action = f"error: {error.message}"
                return LL1Result(False, steps, root, error, used_cells)

            _, production = self.analysis.productions[number - 1]
            stack.pop()
            node.children = [TreeNode(s) for s in production] or [TreeNode(EPSILON)]
            # Push the right side backwards, so that its first symbol is on top.
            for child in reversed(node.children if production else []):
                stack.append((child.symbol, child))
            step.action = f"{number}: {symbol} {ARROW} {' '.join(production) or EPSILON}{note}"

    def epsilon_production(self, symbol):
        """The number of the production symbol -> ε (or one whose symbols can
        all be empty)."""
        nullable = self.analysis.nullable
        for number, (name, production) in enumerate(self.analysis.productions, start=1):
            if name == symbol and all(s in nullable for s in production):
                return number
        raise ValueError(f"{symbol} is not nullable")

    def mismatch(self, expected, tokens, position):
        """Error: a terminal is on top of the stack, but another token came."""
        token = tokens[position]
        wanted = "the end of the program" if expected == END else f"`{expected}`"
        message = f"expected {wanted} but found {describe(token)}"
        line, col = token.line, token.col
        if expected == "$" and position > 0 and token.line > tokens[position - 1].line:
            # Like the real parser: a forgotten $ at the end of a line is shown
            # right after the last token of that line, not on the next line.
            last = tokens[position - 1]
            length = len(last.value) + (2 if last.type == TokenType.TEXT else 0)
            line, col = last.line, last.col + length
        return self.report(line, col, message)

    def no_rule(self, symbol, token):
        """Error: the cell M[symbol, token] is empty."""
        expected = [a for a in self.analysis.terminals if (symbol, a) in self.analysis.table]
        if len(expected) <= MAX_LISTED:
            listed = [f"`{a}`" if a != END else "the end of the program" for a in expected]
            what = listed[0] if len(listed) == 1 else ", ".join(listed[:-1]) + " or " + listed[-1]
        else:
            what = f"the start of {symbol}"
        return self.report(token.line, token.col, f"expected {what} but found {describe(token)}")

    def report(self, line, col, message):
        """Record the error in the shared ErrorHandler and return it."""
        self.errors.error(self.name, line, col, message)
        return self.errors.errors[-1]


# ---------------------------------------------------------------------------
# Small helpers for main.py and the dashboard
# ---------------------------------------------------------------------------
def stack_text(stack):
    """The stack as one line, the top first:  Statement Statements ] EOF"""
    return " ".join(stack)


def input_text(tokens, limit=None):
    """The tokens that are left, as one line. With a limit, only that many."""
    shown = [show_token(t) for t in tokens[:limit]]
    if limit is not None and len(tokens) > limit:
        shown.append("…")
    return " ".join(shown)


# ---------------------------------------------------------------------------
# The example of the notes (page 17): the textbook expression grammar and
# the input  id + id . It uses + * ( ) id, not ClassLang's tokens.
# ---------------------------------------------------------------------------
NOTES_GRAMMAR = """
E  -> T E'
E' -> + T E' | ε
T  -> F T'
T' -> * F T' | ε
F  -> ( E ) | id
"""
NOTES_INPUT = "id + id"


def notes_tokens(text):
    """The tokens of the example, one for each word. The ClassLang lexer does
    not know + or id, so they are made here: the value is the terminal."""
    tokens = []
    col = 1
    for word in text.split():
        kind = TokenType.KEYWORD if word.isalpha() else TokenType.ARITH   # id, or + * ( )
        tokens.append(Token(kind, word, 1, col))
        col += len(word) + 1                    # the word and the space after it
    tokens.append(Token(TokenType.EOF, "", 1, col))
    return tokens


def parse_notes_example(text=NOTES_INPUT):
    """Run the LL(1) parser on the example. Returns (analysis, LL1Result)."""
    analysis = analyze(NOTES_GRAMMAR)
    return analysis, LL1Parser(ErrorHandler(text), analysis).run(notes_tokens(text))


def tree_lines(node, indent="", last=True, top=True):
    """The parse tree as text lines, drawn like print_tree in ast_nodes.py."""
    if top:
        lines = [node.label()]
    else:
        lines = [indent + ("└── " if last else "├── ") + node.label()]
        indent += "    " if last else "│   "
    for i, child in enumerate(node.children):
        lines += tree_lines(child, indent, i == len(node.children) - 1, False)
    return lines
