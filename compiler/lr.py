"""
lr.py - Step 3C: the bottom-up (shift-reduce) parsers of the textbook.

The real parser is still the recursive descent parser (parser.py). This file
builds the four LR tables of the Dragon book (chapter 4.6 - 4.7) for any
grammar of grammar.py, and runs a shift-reduce parser with them:

    LR(0)    items  A → α · β                  reduce on every terminal
    SLR(1)   the same items                    reduce only on FOLLOW(A)
    CLR(1)   items  [A → α · β, a]             reduce only on the lookahead a
    LALR(1)  CLR(1) states with the same LR(0) core merged, lookaheads joined

Words used below:
  - an item is a production with a dot: how much of it has been seen
  - a state (I0, I1 ...) is a set of items: CLOSURE of its kernel items
  - GOTO(I, X) is the state reached from I after the symbol X
  - ACTION[state, terminal] is shift n, reduce by rn, or accept
  - GOTO[state, non-terminal] is the state after a reduce
  - a conflict is a cell with two actions: then the method cannot be used

In the code an item is a pair (production number, dot position) and every
state is a dict:  item -> set of lookaheads  (an empty set for LR(0)/SLR(1)).
"""

import os
import re                     # finds the production number in "reduce by r12: ..."
from dataclasses import dataclass, field
from functools import lru_cache

from compiler.errors import ErrorHandler
from compiler.grammar import (ARROW, END, EPSILON, ORIGINAL_GRAMMAR, first_of, first_sets,
                              follow_sets, nullable_set, parse_grammar, terminal_of,
                              terminal_order)
from compiler.lexer import Lexer
from compiler.ll1 import TreeNode, describe, show_token
from compiler.phase import Phase
from compiler.tokens import TokenType

METHODS = ["LR(0)", "SLR(1)", "CLR(1)", "LALR(1)"]
DOT = "·"                     # the dot of an item
MAX_LISTED = 5                # an error lists the expected tokens up to this many

# The small expression grammar of the classroom examples, in ClassLang tokens.
# The left recursion stays: an LR parser has no problem with it.
EXPRESSION_GRAMMAR = """
E -> E ++ T | E -- T | T
T -> T ** F | T // F | T %% F | F
F -> < E > | IDENTIFIER | NUMBER
"""

# Expressions to try the expression grammar on (main.py --compare, Compare tab)
CLASSROOM_EXPRESSIONS = ["a ++ b ** c", "<a ++ b> ** c", "x -- 1 // 2 %% n",
                         "total ++ 3 ** <i -- 1>"]

PROJECT_FOLDER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SAMPLES_FOLDER = os.path.join(PROJECT_FOLDER, "samples")


# ===========================================================================
# 1. The augmented grammar
# ===========================================================================
@dataclass
class Augmented:
    """A grammar with r0: S' → S added in front, every production numbered."""
    rules: dict            # name -> list of productions, S' first
    start: str             # S', the new start symbol
    productions: list      # productions[n] = (A, (symbols)), r0 first
    nonterminals: list     # S' first, then the rules in their order
    terminals: list        # every terminal, EOF last
    nullable: set
    first: dict
    follow: dict

    def text(self, number):
        """Production rn as text:  E → E ++ T"""
        name, symbols = self.productions[number]
        return f"{name} {ARROW} {' '.join(symbols) or EPSILON}"


def augment(grammar):
    """Add S' → S, where S is the start symbol (the first rule), and number
    every production: r0 is S' → S, then the productions in their order."""
    start = next(iter(grammar))
    new_start = start + "'"
    while new_start in grammar:                    # a name that is not used yet
        new_start += "'"
    rules = {new_start: [[start]]}
    rules.update(grammar)
    productions = [(name, tuple(p)) for name, ps in rules.items() for p in ps]
    nullable = nullable_set(rules)
    first = first_sets(rules, nullable)
    follow = follow_sets(rules, first, nullable)   # S' is first, so it gets EOF
    return Augmented(rules, new_start, productions, list(rules),
                     order_terminals(productions, rules), nullable, first, follow)


def order_terminals(productions, rules):
    """The terminals in the order of tokens.py (ClassLang tokens), then any
    other terminal (a textbook grammar: id, c, d) in the order it is written,
    and EOF last."""
    written = []
    for _, symbols in productions:
        for symbol in symbols:
            if symbol not in rules and symbol not in written:
                written.append(symbol)
    known = terminal_order(set(written))
    return known + [t for t in written if t not in known] + [END]


# ===========================================================================
# 2. Items, CLOSURE and GOTO
# ===========================================================================
def next_symbol(aug, item):
    """The symbol right after the dot, or None when the dot is at the end."""
    number, dot = item
    symbols = aug.productions[number][1]
    return symbols[dot] if dot < len(symbols) else None


def closure(aug, kernel, with_lookaheads):
    """CLOSURE of a set of items.
    For every item A → α · B β (the dot before a non-terminal B), add every
    production of B with the dot in front:  B → · γ.
    With lookaheads (CLR), the item [A → α · B β, a] adds [B → · γ, b] for
    every b in FIRST(β a). Repeat until nothing new is added."""
    items = {item: set(lookaheads) for item, lookaheads in kernel.items()}
    work = list(items)                    # items still to look at
    while work:
        item = work.pop(0)
        after = next_symbol(aug, item)
        if after not in aug.rules:        # a terminal after the dot, or the end
            continue
        new = set()
        if with_lookaheads:
            number, dot = item
            rest = first_of(aug.productions[number][1][dot + 1:], aug.rules,
                            aug.first, aug.nullable)          # FIRST(β)
            new = rest - {EPSILON}
            if EPSILON in rest:                               # β can be empty:
                new |= items[item]                            # then a itself
        for number, (name, _) in enumerate(aug.productions):
            if name != after:
                continue
            added = (number, 0)                               # B → · γ
            if added not in items:
                items[added] = set(new)
                work.append(added)
            elif not new <= items[added]:                     # new lookaheads
                items[added] |= new
                work.append(added)                            # look again
    return {item: frozenset(lookaheads) for item, lookaheads in items.items()}


def goto_kernel(aug, state, symbol):
    """The kernel of GOTO(I, X): every item of I with X after the dot, with
    the dot moved over X. The lookaheads go along unchanged."""
    kernel = {}
    for item, lookaheads in state.items():
        if next_symbol(aug, item) == symbol:
            moved = (item[0], item[1] + 1)
            kernel[moved] = kernel.get(moved, frozenset()) | lookaheads
    return kernel


def frozen(kernel):
    """A kernel as a value that can be a dict key (to find a state again)."""
    return frozenset((item, frozenset(lookaheads)) for item, lookaheads in kernel.items())


def canonical_collection(aug, with_lookaheads):
    """All the states, starting from I0 = CLOSURE({S' → · S}) (with lookahead
    EOF for CLR). From every state, GOTO on every symbol after a dot gives the
    next states. Returns (states, transitions): transitions[(i, X)] = j."""
    start_kernel = {(0, 0): {END} if with_lookaheads else set()}
    states = [closure(aug, start_kernel, with_lookaheads)]
    found = {frozen(start_kernel): 0}               # kernel -> state number
    transitions = {}
    i = 0
    while i < len(states):                          # states can be added on the way
        symbols = []                                # the symbols after a dot, in order
        for item in states[i]:
            symbol = next_symbol(aug, item)
            if symbol is not None and symbol not in symbols:
                symbols.append(symbol)
        for symbol in symbols:
            kernel = goto_kernel(aug, states[i], symbol)
            key = frozen(kernel)
            if key not in found:                    # a new state
                found[key] = len(states)
                states.append(closure(aug, kernel, with_lookaheads))
            transitions[(i, symbol)] = found[key]
        i += 1
    return states, transitions


# ===========================================================================
# 3. The ACTION / GOTO table and its conflicts
# ===========================================================================
@dataclass
class Conflict:
    """A cell of the ACTION table with two or more actions."""
    state: int
    symbol: str
    kind: str              # "shift-reduce" or "reduce-reduce"
    actions: list          # the actions as text: ["s7", "r2"]
    reductions: list = field(default_factory=list)   # "r8 = ReturnType → Type"

    def text(self):
        """state 8, `IDENTIFIER`: shift-reduce (s18 / r8; r8 = ReturnType → Type)"""
        detail = "; ".join(self.reductions)
        return (f"state {self.state}, `{self.symbol}`: {self.kind} "
                f"({' / '.join(self.actions)}{'; ' + detail if detail else ''})")


@dataclass
class LRTable:
    """Everything one method made: states, table and conflicts."""
    method: str
    aug: Augmented
    states: list           # states[i] = {item: lookaheads}
    transitions: dict      # (i, X) -> j, the GOTO function of the DFA
    action: dict           # (i, terminal) -> list of actions
    goto: dict             # (i, non-terminal) -> j
    conflicts: list
    merged: list = None    # LALR(1) only: merged[i] = the CLR(1) states of state i
    case: int = None       # LALR(1) only: 1, 2 or 3 (see lalr_case)

    def inadequate(self):
        """The states with a conflict."""
        return {conflict.state for conflict in self.conflicts}


def action_text(action):
    """("shift", 5) -> s5,  ("reduce", 3) -> r3,  ("accept",) -> acc"""
    if action[0] == "shift":
        return f"s{action[1]}"
    if action[0] == "reduce":
        return f"r{action[1]}"
    return "acc"


def build_table(method, aug, states, transitions):
    """Fill ACTION and GOTO from the states (Dragon book, Algorithms 4.46 / 4.56):
      - A → α · a β, a terminal  : ACTION[i, a] = shift GOTO(i, a)
      - A → α ·  (not r0)        : ACTION[i, b] = reduce by A → α, for b in
            every terminal (LR(0)), FOLLOW(A) (SLR(1)), the lookaheads (CLR, LALR)
      - S' → S ·                 : ACTION[i, EOF] = accept
      - GOTO(i, A) = j           : GOTO[i, A] = j"""
    action = {}

    def add(cell, new):
        actions = action.setdefault(cell, [])
        if new not in actions:                # the same shift from two items: once
            actions.append(new)

    for i, state in enumerate(states):
        for (number, dot), lookaheads in state.items():
            name, symbols = aug.productions[number]
            if dot < len(symbols):
                symbol = symbols[dot]
                if symbol not in aug.rules:                     # a terminal: shift
                    add((i, symbol), ("shift", transitions[(i, symbol)]))
            elif number == 0:                                   # S' → S ·
                add((i, END), ("accept",))
            else:                                               # A → α · : reduce
                if method == "LR(0)":
                    on = aug.terminals
                elif method == "SLR(1)":
                    on = aug.follow[name]
                else:
                    on = lookaheads
                for terminal in on:
                    add((i, terminal), ("reduce", number))
    goto = {cell: j for cell, j in transitions.items() if cell[1] in aug.rules}
    return LRTable(method, aug, states, transitions, action, goto,
                   find_conflicts(action, aug))


def find_conflicts(action, aug):
    """Every cell with two or more actions, in the order of the table."""
    conflicts = []
    for (i, terminal), actions in action.items():
        if len(actions) > 1:
            shifts = any(a[0] == "shift" for a in actions)
            kind = "shift-reduce" if shifts else "reduce-reduce"
            reductions = [f"r{a[1]} = {aug.text(a[1])}" for a in actions if a[0] == "reduce"]
            conflicts.append(Conflict(i, terminal, kind, [action_text(a) for a in actions],
                                      reductions))
    conflicts.sort(key=lambda c: (c.state, aug.terminals.index(c.symbol)))
    return conflicts


# ===========================================================================
# 4. LALR(1): merge the CLR(1) states with the same core
# ===========================================================================
def merge_states(clr):
    """The core of a state is its items without the lookaheads. CLR(1) states
    with the same core become one state, and their lookaheads are joined.
    The new states keep the order of their first CLR(1) state, so I0 stays I0.
    Returns the LALR(1) table."""
    number_of_core = {}                      # core -> LALR state number
    states, merged, new_number = [], [], {}
    for i, state in enumerate(clr.states):
        core = frozenset(state)              # the keys of the dict: the items
        if core not in number_of_core:
            number_of_core[core] = len(states)
            states.append({item: set(lookaheads) for item, lookaheads in state.items()})
            merged.append([i])
        else:
            j = number_of_core[core]
            for item, lookaheads in state.items():
                states[j][item] |= lookaheads
            merged[j].append(i)
        new_number[i] = number_of_core[core]
    states = [{item: frozenset(las) for item, las in state.items()} for state in states]
    transitions = {(new_number[i], symbol): new_number[j]
                   for (i, symbol), j in clr.transitions.items()}
    table = build_table("LALR(1)", clr.aug, states, transitions)
    table.merged = merged
    table.case = lalr_case(clr, table)
    return table


def lalr_case(clr, lalr):
    """The three cases of the textbook:
      1: fewer states than CLR(1), and no conflicts
      2: as many states as CLR(1) (nothing to merge), and no conflicts
      3: the merging made conflicts: the grammar is not LALR(1)"""
    if lalr.conflicts:
        return 3
    return 1 if len(lalr.states) < len(clr.states) else 2


def case_text(clr, lalr):
    """One sentence for the case of LALR(1)."""
    if lalr.case == 1:
        return (f"Case 1: merging made {len(clr.states)} CLR(1) states into "
                f"{len(lalr.states)} LALR(1) states, with no conflicts.")
    if lalr.case == 2:
        return (f"Case 2: no two CLR(1) states have the same core, so LALR(1) has "
                f"the same {len(lalr.states)} states, with no conflicts.")
    kinds = ", ".join(sorted({c.kind for c in lalr.conflicts}))
    if clr.conflicts:                         # the conflicts were there before merging
        return (f"Case 3: LALR(1) has {len(lalr.conflicts)} conflict(s) ({kinds}). "
                "CLR(1) has them too, so they do not come from the merging: the grammar "
                "is not LR(1), and so not LALR(1) either.")
    return (f"Case 3: merging made {len(lalr.conflicts)} conflict(s) ({kinds}), "
            "so the grammar is not LALR(1).")


# ===========================================================================
# 5. All four tables of a grammar
# ===========================================================================
@lru_cache(maxsize=8)
def lr_tables(text):
    """The four tables of a grammar written as text. They take a moment for
    the big grammar, so they are made once and then remembered."""
    aug = augment(parse_grammar(text))
    lr0_states, lr0_transitions = canonical_collection(aug, False)
    clr_states, clr_transitions = canonical_collection(aug, True)
    clr = build_table("CLR(1)", aug, clr_states, clr_transitions)
    return {
        "LR(0)": build_table("LR(0)", aug, lr0_states, lr0_transitions),
        "SLR(1)": build_table("SLR(1)", aug, lr0_states, lr0_transitions),  # same states
        "CLR(1)": clr,
        "LALR(1)": merge_states(clr),
    }


def expression_tables():
    """The four tables of the small expression grammar."""
    return lr_tables(EXPRESSION_GRAMMAR)


def classlang_tables():
    """The four tables of the whole ClassLang grammar, as written in grammar.py
    (before any LL(1) step: an LR parser needs none of them)."""
    return lr_tables(ORIGINAL_GRAMMAR)


# The full grammar used to have a helper rule for the return type of a function.
# With it, no LR method could parse ClassLang: after  marks  is reduced to Type
# and the next token is a name, a declaration (marks x := 5$) shifts the name,
# but a function (marks add<...>) must first reduce ReturnType -> Type. Which one
# it is shows only at the token after the name: two tokens ahead, so not LR(1).
# Writing the return types straight into Function removes the early reduce.
# The language stays the same: Type IDENTIFIER and free IDENTIFIER, as before.
WITH_RETURN_TYPE = ("Function     -> ReturnType IDENTIFIER < Params > Block"
                    " | ReturnType IDENTIFIER < > Block\n"
                    "ReturnType   -> Type | free\n")
INLINED_RETURN_TYPE = ("Function     -> Type IDENTIFIER < Params > Block"
                       " | Type IDENTIFIER < > Block\n"
                       "              | free IDENTIFIER < Params > Block"
                       " | free IDENTIFIER < > Block\n")
RETURN_TYPE_NOTE = "ReturnType was inlined into Function so the grammar is LR(1)"


@lru_cache(maxsize=1)
def return_type_conflict():
    """The CLR(1) conflict of the old grammar (with ReturnType). It is worked out
    again from the old rules, so the note shows the real state and token.
    None if grammar.py no longer has the inlined Function rule."""
    if INLINED_RETURN_TYPE not in ORIGINAL_GRAMMAR:
        return None
    old = ORIGINAL_GRAMMAR.replace(INLINED_RETURN_TYPE, WITH_RETURN_TYPE)
    conflicts = lr_tables(old)["CLR(1)"].conflicts
    return conflicts[0] if conflicts else None


def return_type_reason():
    """The note with its reason, e.g. "... LR(1). The old grammar's CLR(1)
    table had: state 8, `IDENTIFIER`: shift-reduce (s18 / r8; ...)"."""
    conflict = return_type_conflict()
    if conflict is None:
        return RETURN_TYPE_NOTE + "."
    return (f"{RETURN_TYPE_NOTE}. With ReturnType, even CLR(1) had this conflict: "
            f"{conflict.text()}")


# ===========================================================================
# 6. Showing items
# ===========================================================================
def item_text(aug, item, lookaheads=frozenset()):
    """An item as text:  E → E · ++ T   or with lookaheads  [C → c · C, c/d]"""
    number, dot = item
    name, symbols = aug.productions[number]
    right = list(symbols[:dot]) + [DOT] + list(symbols[dot:])
    text = f"{name} {ARROW} {' '.join(right)}"
    if lookaheads:
        order = aug.terminals
        shown = "/".join(sorted(lookaheads, key=order.index))
        return f"[{text}, {shown}]"
    return text


def is_kernel(item):
    """Kernel items: S' → · S and every item whose dot is not at the start."""
    return item == (0, 0) or item[1] > 0


# ===========================================================================
# 7. The shift-reduce parser
# ===========================================================================
@dataclass
class LRStep:
    """One row of the stack simulation."""
    number: int
    stack: list            # (symbol, state) cells, the bottom first; the bottom is (None, 0)
    remaining: list        # the tokens not read yet, the current one first
    action: str            # "shift 5", "reduce by r3: E → T", "accept", "error: ..."
    cell: tuple = None     # (state, terminal): the ACTION cell that was used
    popped: int = 0        # how many cells this step takes off the stack
    pushed: list = field(default_factory=list)   # the cells it puts on
    line: int = 0          # a reduce: the line where the production starts


@dataclass
class LRResult:
    """What the shift-reduce parser gives back."""
    accepted: bool
    steps: list
    tree: TreeNode = None
    error: object = None   # the CompilerMessage, when the program is rejected
    used_cells: set = field(default_factory=set)   # ACTION and GOTO cells used
    skipped: str = ""      # why it did not parse at all (the table has conflicts)


def conflict_reason(table):
    """Why a table with conflicts cannot be used to parse."""
    first = table.conflicts[0]
    return (f"The {table.method} table has {len(table.conflicts)} conflict(s), so "
            f"the parser would not know what to do. The first: {first.text()}. "
            "Parsing is skipped.")


class LRParser(Phase):
    """The shift-reduce parser of the textbook (Dragon book, Algorithm 4.44).
    The stack holds states (and, to show them, the symbols). Look at the state
    s on top and the current token a:
      ACTION[s, a] = shift n   -> push a and state n, read the next token
      ACTION[s, a] = reduce r  -> pop one cell for every symbol of A → β, then
                                  push A and the state GOTO[top, A]
      ACTION[s, a] = accept    -> the whole program fits
      empty                    -> error
    The tree is built from the reductions: A gets the popped symbols as children."""

    def __init__(self, errors, table):
        super().__init__(errors)
        self.table = table
        self.name = table.method               # the phase name in the messages

    def run(self, tokens):
        """Parse the tokens. Returns an LRResult."""
        table = self.table
        if table.conflicts:                    # two actions in a cell: cannot parse
            return LRResult(False, [], skipped=conflict_reason(table))

        # Each cell of the stack: (symbol, state, tree node, line). line is
        # where the cell's first token is. The top is the end.
        stack = [(None, 0, None, 0)]
        position = 0
        steps = []
        used = set()
        while True:
            state = stack[-1][1]
            token = tokens[position]
            terminal = terminal_of(token)
            step = LRStep(len(steps) + 1, [(s, n) for s, n, _, _ in stack],
                          tokens[position:], "", (state, terminal))
            steps.append(step)

            actions = table.action.get((state, terminal))
            if not actions:                    # an empty cell: a syntax error
                step.cell = None
                previous = tokens[position - 1] if position else None
                error = self.unexpected(state, token, previous)
                step.action = f"error: {error.message}"
                return LRResult(False, steps, None, error, used)
            used.add((state, terminal))
            action = actions[0]                # no conflicts: only one

            if action[0] == "shift":
                target = action[1]
                stack.append((terminal, target, TreeNode(terminal, token), token.line))
                step.pushed = [(terminal, target)]
                step.action = f"shift {target}"
                position += 1
            elif action[0] == "reduce":
                number = action[1]
                name, symbols = table.aug.productions[number]
                count = len(symbols)
                if count:                      # pop one cell per symbol of β
                    line = stack[-count][3]    # where the first popped cell starts
                    children = [node for _, _, node, _ in stack[-count:]]
                    del stack[-count:]
                else:                          # A → ε pops nothing
                    line = token.line          # it is used just before the next token
                    children = [TreeNode(EPSILON)]
                top = stack[-1][1]
                target = table.goto[(top, name)]
                used.add((top, name))
                stack.append((name, target, TreeNode(name, None, children), line))
                step.line = line
                step.popped = count
                step.pushed = [(name, target)]
                step.action = f"reduce by r{number}: {table.aug.text(number)}"
            else:                              # accept
                step.action = "accept"
                return LRResult(True, steps, stack[-1][2], None, used)

    def unexpected(self, state, token, previous=None):
        """The error message: SLR(1): unexpected `announce` in state 7"""
        expected = [t for t in self.table.aug.terminals if (state, t) in self.table.action]
        what = "end of the program" if terminal_of(token) == END else describe(token)
        message = f"unexpected {what} in state {state}"
        if (previous is not None and token.line > previous.line
                and terminal_of(token) != END and (state, "$") in self.table.action):
            # The bad token starts a new line, and $ would have been fine here:
            # only the $ at the end of the line before is missing. Report it
            # right after the last token of that line, like parser.py does.
            length = len(previous.value)
            if previous.type == TokenType.TEXT:
                length += 2                    # the two backticks are not in the value
            self.errors.error(self.name, previous.line, previous.col + length,
                              f"Homework incomplete! `$` missing at the end of the line "
                              f"({message})")
            return self.errors.errors[-1]
        if len(expected) <= MAX_LISTED:
            listed = ["the end of the program" if t == END else f"`{t}`" for t in expected]
            message += f" (expected {' or '.join(listed)})"
        self.errors.error(self.name, token.line, token.col, message)
        return self.errors.errors[-1]


# ===========================================================================
# 8. Helpers for main.py and the dashboard
# ===========================================================================
def stack_text(stack):
    """The stack as the textbook writes it, states and symbols in turn:
    0 IDENTIFIER 5   (the bottom first)"""
    parts = []
    for symbol, state in stack:
        if symbol is not None:
            parts.append(symbol)
        parts.append(str(state))
    return " ".join(parts)


def tokens_of(text):
    """The tokens of a piece of ClassLang text, and the ErrorHandler used."""
    errors = ErrorHandler(text)
    return Lexer(errors).run(text), errors


def parse_text(text, table):
    """Lex and parse a piece of text with one table. Returns (LRResult, errors)."""
    tokens, errors = tokens_of(text)
    if errors.has_errors():
        return LRResult(False, [], error=errors.errors[0]), errors
    return LRParser(errors, table).run(tokens), errors


def sample_grammar(source):
    """The part of the complete grammar (ORIGINAL_GRAMMAR) that one program
    uses: only the alternatives the LALR(1) parser reduced by, in the order of
    the grammar. Returns (grammar, lines):
      grammar  a dict like the one parse_grammar gives
      lines    (rule, symbols as a tuple) -> the first line of the program
               where that production was used
    None when the program has a mistake, because then it does not parse."""
    table = classlang_tables()["LALR(1)"]        # 0 conflicts, the fewest states
    run, _ = parse_text(source, table)
    if not run.accepted:
        return None
    first_line = {}                              # production number -> its first line
    for step in run.steps:
        match = re.match(r"reduce by r(\d+)", step.action)
        if match:
            number = int(match.group(1))
            first_line[number] = min(step.line, first_line.get(number, step.line))
    grammar, lines = {}, {}
    for number, (name, symbols) in enumerate(table.aug.productions):
        if number in first_line:                 # r0 (S' → Program) is never reduced: accept
            grammar.setdefault(name, []).append(list(symbols))
            lines[(name, tuple(symbols))] = first_line[number]
    return grammar, lines


def expression_terminals():
    """The terminals of the expression grammar."""
    return set(expression_tables()["SLR(1)"].aug.terminals) - {END}


def first_expression(tokens, default="a ++ b ** c"):
    """The first expression of a program that fits the expression grammar:
    a run of tokens that are all in the grammar, with an operator in it, that
    the SLR(1) parser accepts. The default when there is none."""
    allowed = expression_terminals()
    table = expression_tables()["SLR(1)"]
    runs, run = [], []
    for token in tokens:
        if terminal_of(token) in allowed:
            run.append(token)
        else:
            runs.append(run)
            run = []
    for run in runs:
        if len(run) < 3:                     # a b c at least: a value, an operator, a value
            continue
        text = " ".join(show_token(t) for t in run)
        result, _ = parse_text(text, table)
        if result.accepted:
            return text
    return default


@lru_cache(maxsize=8)
def samples_accepted(method):
    """How many of the sample programs the method accepts on the whole
    ClassLang grammar: (accepted, total). None if the table has conflicts."""
    table = classlang_tables()[method]
    if table.conflicts:
        return None
    names = sorted(os.listdir(SAMPLES_FOLDER))
    accepted = 0
    for name in names:
        with open(os.path.join(SAMPLES_FOLDER, name), encoding="utf-8") as f:
            result, _ = parse_text(f.read(), table)
        accepted += result.accepted
    return accepted, len(names)


def expressions_accepted(method):
    """How many CLASSROOM_EXPRESSIONS the method accepts on the expression
    grammar: (accepted, total). None if the table has conflicts."""
    table = expression_tables()[method]
    if table.conflicts:
        return None
    accepted = sum(parse_text(text, table)[0].accepted for text in CLASSROOM_EXPRESSIONS)
    return accepted, len(CLASSROOM_EXPRESSIONS)
