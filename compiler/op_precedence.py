"""
op_precedence.py - Step 3C: the operator precedence parser of the textbook
(Dragon book, 4.6 in the first edition), for ClassLang expressions.

Between two terminals a (the topmost terminal on the stack) and b (the
current token) there is at most one relation:
    a ⋖ b   b has higher precedence: shift b (a handle starts at b)
    a ≐ b    they belong to the same handle: shift b (only  <  ≐  >)
    a ⋗ b   a has higher precedence: reduce (the handle ends at a)
    blank    a mistake
The relations follow the precedence and associativity of SPEC.md: an
operator of a higher level is ⋗ one of a lower level; at the same level a
left-associative operator is ⋗ itself and a right-associative one (^^) ⋖.

Only binary operators are in the table. The unary ones (not, negative --,
prefix and postfix +++ ---) are left out on purpose: -- is both a unary and a
binary operator, and an operator precedence parser cannot tell them apart by
relations alone (the textbook's known weak point).
"""

from dataclasses import dataclass, field

from compiler.grammar import END, terminal_of
from compiler.ll1 import TreeNode, describe, show_token
from compiler.phase import Phase

LESS, EQUAL, GREATER = "⋖", "≐", "⋗"

# The levels of SPEC.md (Precedence), highest first, with the associativity
LEVELS = [
    (["^^"], "right"),                       # 3. power: right to left
    (["**", "//", "%%"], "left"),            # 5.
    (["++", "--"], "left"),                  # 6.
    (["?<", "?>", "?<=", "?>="], "left"),    # 7.
    (["?=", "?!"], "left"),                  # 8.
    (["and"], "left"),                       # 10.
    (["or"], "left"),                        # 11.
    (["&"], "left"),                         # 12. join
]
OPERATORS = [op for ops, _ in LEVELS for op in ops]
OPERANDS = ["IDENTIFIER", "NUMBER"]
# Every terminal of the table, in the order of its rows and columns
TERMINALS = OPERANDS + OPERATORS + ["<", ">", END]
# The level of each operator (0 is the highest) and its associativity
LEVEL = {op: n for n, (ops, _) in enumerate(LEVELS) for op in ops}
ASSOCIATIVITY = {op: side for ops, side in LEVELS for op in ops}
NONTERMINAL = "E"            # the one non-terminal of the reductions

# The grammar the parser reduces by:  E → E op E | < E > | IDENTIFIER | NUMBER
GRAMMAR = ([[NONTERMINAL, op, NONTERMINAL] for op in OPERATORS]     # E ++ E, E ** E ...
           + [["<", NONTERMINAL, ">"], ["IDENTIFIER"], ["NUMBER"]])


# ---------------------------------------------------------------------------
# The operator grammar check: the method works only on an operator grammar
# ---------------------------------------------------------------------------
def epsilon_productions(productions=GRAMMAR):
    """Rule 1 of an operator grammar: no ε production. Returns the ones it breaks."""
    return [symbols for symbols in productions if not symbols]


def variables_side_by_side(productions=GRAMMAR, variables=(NONTERMINAL,)):
    """Rule 2: no two variables next to each other (like E E). Returns the
    productions that break it."""
    bad = []
    for symbols in productions:
        for left, right in zip(symbols, symbols[1:]):     # every pair of neighbours
            if left in variables and right in variables:
                bad.append(symbols)
                break
    return bad


def is_operator_grammar(productions=GRAMMAR, variables=(NONTERMINAL,)):
    """True when both rules hold."""
    return not epsilon_productions(productions) and not variables_side_by_side(productions, variables)


def relation(a, b):
    """The relation between a (on the stack) and b (the input), or None."""
    if a in OPERANDS:                        # a value is ⋗ what can follow it
        return GREATER if b in OPERATORS or b in (">", END) else None
    if b in OPERANDS:                        # a value that comes is shifted
        return LESS if a in OPERATORS or a in ("<", END) else None
    if a in OPERATORS and b in OPERATORS:
        if LEVEL[a] < LEVEL[b]:              # a binds tighter: reduce a first
            return GREATER
        if LEVEL[a] > LEVEL[b]:
            return LESS
        return GREATER if ASSOCIATIVITY[a] == "left" else LESS   # same level
    if a in OPERATORS:                       # b is <, > or EOF
        return {"<": LESS, ">": GREATER, END: GREATER}[b]
    if b in OPERATORS:                       # a is <, > or EOF
        return {"<": LESS, ">": GREATER, END: LESS}[a]
    # only brackets and EOF are left
    return {("<", "<"): LESS, ("<", ">"): EQUAL, (">", ">"): GREATER,
            (">", END): GREATER, (END, "<"): LESS}.get((a, b))


def relation_table():
    """The whole table: (a, b) -> relation, only the cells that have one."""
    return {(a, b): relation(a, b) for a in TERMINALS for b in TERMINALS
            if relation(a, b) is not None}


# ---------------------------------------------------------------------------
# Precedence functions f and g
# ---------------------------------------------------------------------------
def precedence_functions(table=None):
    """Numbers f(a) and g(b) with  a ⋖ b -> f(a) < g(b),  a ≐ b -> f(a) = g(b),
    a ⋗ b -> f(a) > g(b). The textbook method:
      1. make a node f_a and g_a for every terminal; join f_a and g_b if a ≐ b
      2. an edge f_a -> g_b if a ⋗ b, and g_b -> f_a if a ⋖ b
      3. f(a) is the length of the longest path from f_a (the same for g)
    If the graph has a cycle there are no functions: returns None."""
    table = table or relation_table()
    group = {}                                   # node -> the name of its group
    for a in TERMINALS:
        group[("f", a)] = ("f", a)
        group[("g", a)] = ("g", a)
    for (a, b), r in table.items():
        if r == EQUAL:                           # f_a and g_b are one node
            group[("g", b)] = group[("f", a)]
    edges = {node: set() for node in set(group.values())}
    for (a, b), r in table.items():
        if r == GREATER:
            edges[group[("f", a)]].add(group[("g", b)])
        elif r == LESS:
            edges[group[("g", b)]].add(group[("f", a)])

    longest = {}                                 # node -> longest path from it
    visiting = set()                             # nodes on the current path

    def depth(node):
        if node in longest:
            return longest[node]
        if node in visiting:                     # back on the path: a cycle
            raise ValueError("cycle")
        visiting.add(node)
        longest[node] = max((depth(n) + 1 for n in edges[node]), default=0)
        visiting.discard(node)
        return longest[node]

    try:
        f = {a: depth(group[("f", a)]) for a in TERMINALS}
        g = {a: depth(group[("g", a)]) for a in TERMINALS}
    except ValueError:
        return None
    return f, g


# ---------------------------------------------------------------------------
# The parser
# ---------------------------------------------------------------------------
@dataclass
class OPStep:
    """One row of the step table."""
    number: int
    stack: list            # the stack as text, the bottom first: EOF E ++ b
    relation: str          # the relation between the top terminal and the input
    remaining: list        # the tokens not read yet
    action: str            # "shift", "reduce E ++ E → E", "accept", "error: ..."


@dataclass
class OPResult:
    accepted: bool
    steps: list
    tree: TreeNode = None
    error: object = None


def symbol_text(symbol, node):
    """A stack cell as text: E, an operator, or the value of a name or number."""
    if symbol in OPERANDS:
        return show_token(node.token)
    return symbol


class OperatorPrecedenceParser(Phase):
    """The stack method (Dragon book, Algorithm 4.37):
      a = the topmost terminal on the stack, b = the current token
      a = b = EOF        -> accept
      a ⋖ b or a ≐ b    -> shift b
      a ⋗ b             -> reduce: pop until the top terminal is ⋖ the
                            terminal popped last; the popped part (the handle)
                            becomes one E
      no relation        -> error"""

    name = "Operator precedence"

    def run(self, tokens):
        # Each cell: (symbol, tree node). EOF is at the bottom.
        stack = [(END, None)]
        position = 0
        steps = []
        while True:
            token = tokens[position]
            b = terminal_of(token)
            top = next(i for i in range(len(stack) - 1, -1, -1)
                       if stack[i][0] != NONTERMINAL)        # the topmost terminal
            a = stack[top][0]
            step = OPStep(len(steps) + 1, [symbol_text(s, n) for s, n in stack], "",
                          tokens[position:], "")
            steps.append(step)

            if b not in TERMINALS:
                return self.fail(steps, token, f"{describe(token)} is not part of the "
                                               "expression grammar")
            if a == END and b == END:
                if len(stack) == 2:                          # EOF E: one whole expression
                    step.action = "accept"
                    return OPResult(True, steps, stack[1][1])
                return self.fail(steps, token, "the expression is empty")
            r = relation(a, b)
            step.relation = r or "none"
            if r in (LESS, EQUAL):
                stack.append((b, TreeNode(b, token)))
                step.action = "shift"
                position += 1
            elif r == GREATER:
                handle = self.pop_handle(stack)
                node = self.reduce(handle)
                if node is None:
                    shown = " ".join(s for s, _ in handle)
                    where = next((n.token for s, n in handle if n.token is not None), token)
                    return self.fail(steps, where, f"`{shown}` is not a whole expression")
                stack.append((NONTERMINAL, node))
                step.action = f"reduce {' '.join(s for s, _ in handle)} → E"
            else:
                shown = "the start" if a == END else f"`{symbol_text(a, stack[top][1])}`"
                return self.fail(steps, token, f"no relation between {shown} and {describe(token)}")

    def pop_handle(self, stack):
        """Pop until the top terminal is ⋖ the terminal popped last. An E
        right below the handle belongs to it too (the left operand)."""
        handle = []
        while True:
            symbol, node = stack.pop()
            handle.insert(0, (symbol, node))
            if symbol == NONTERMINAL:
                continue
            below = next(s for s, _ in reversed(stack) if s != NONTERMINAL)
            if relation(below, symbol) == LESS:
                break
        if stack[-1][0] == NONTERMINAL:
            handle.insert(0, stack.pop())
        return handle

    def reduce(self, handle):
        """The tree node for a handle: a value, E op E, or < E >. None if the
        handle is none of these (a mistake such as  a ++ )."""
        symbols = [s for s, _ in handle]
        nodes = [n for _, n in handle]
        if len(symbols) == 1 and symbols[0] in OPERANDS:
            return TreeNode(NONTERMINAL, None, nodes)
        if (len(symbols) == 3 and symbols[0] == symbols[2] == NONTERMINAL
                and symbols[1] in OPERATORS):
            return TreeNode(NONTERMINAL, None, nodes)
        if symbols == ["<", NONTERMINAL, ">"]:
            return TreeNode(NONTERMINAL, None, nodes)
        return None

    def fail(self, steps, token, message):
        """Record an error and stop."""
        self.errors.error(self.name, token.line, token.col, message)
        steps[-1].action = f"error: {message}"
        return OPResult(False, steps, None, self.errors.errors[-1])
