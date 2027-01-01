"""
grammar.py - Step 3B: the ClassLang grammar as a context-free grammar, and the
textbook analysis that a top-down LL(1) parser needs.

The real parser is still the recursive descent parser in parser.py. This file
only studies the grammar, and ll1.py uses the result to parse a second time
with a table, the way the textbook does it.

The steps, in order. Each one is a function below:
  1. ORIGINAL_GRAMMAR   the EBNF of SPEC.md written the textbook way, with
                        left recursion in the lists and in the expressions
  2. remove_left_recursion   direct (A -> A x) and indirect (A -> B x, B -> A y)
  3. left_factor        common prefixes: A -> x y | x z  becomes  A -> x A'
     substitute         a prefix hidden behind a non-terminal is made visible
                        first, then factored
  4. remove_unreachable rules that no production uses any more
  5. nullable, FIRST and FOLLOW
  6. build_table        the LL(1) table M[A, a] and its conflicts

Words used in this file:
  terminal      a token. Written as its value (marks, :=, $), except for the
                three token types whose value changes: IDENTIFIER, NUMBER, TEXT
  non-terminal  a rule name, starting with a capital letter (Expr, Statement)
  production    one right side of a rule:  Additive -> Term Additive'
  ε (epsilon)   the empty right side: the rule may match nothing

A grammar is kept as a dict:  non-terminal -> list of productions, and each
production is a list of symbols. The empty list [] is ε. The first
non-terminal in the dict is the start symbol.
"""

from dataclasses import dataclass, field
from functools import lru_cache

from compiler.tokens import TokenType, RESERVED_WORDS, ANNOUNCE_FORMS, SYMBOL_TYPES

EPSILON = "ε"       # shown for an empty right side
END = "EOF"         # the end marker. Not "$": in ClassLang $ ends a statement
ARROW = "→"

# The token types whose value changes. The grammar uses the type as terminal.
CLASS_TERMINALS = ["IDENTIFIER", "NUMBER", "TEXT"]

# The most rounds the substitution step may take. ClassLang needs about 20;
# this only stops a broken grammar from looping forever.
MAX_ROUNDS = 200


# ===========================================================================
# 1. The original grammar
# ===========================================================================
# Written from the EBNF in SPEC.md, the textbook way:
#   - { x } (repeat) is a left-recursive list:   List -> List x | ε
#   - [ x ] (optional) is two alternatives:      A -> b x | b
#   - each expression level is left-recursive:   Additive -> Additive ++ Term | Term
# The steps below must turn this into an LL(1) grammar.
#
# Format: one rule per line, "Name -> alternative | alternative". Symbols are
# separated by spaces. A line that starts with | goes on with the rule above.
# A line that starts with # is a comment. ε is the empty alternative.
#
# Program is the only list written right-recursive: { item } main_function is
# "items, then the main function":  Program -> TopItem Program | MainFunction.
# The usual form  Program -> TopItems MainFunction, TopItems -> TopItems TopItem | ε
# can never be LL(1): after the last item TopItems -> ε must be chosen on
# marks, but marks also starts one more item (marks x := 5$).
#
# Function writes its return types out (Type ... | free ...) instead of using a
# helper rule ReturnType -> Type | free. The language is the same, but with the
# helper the grammar is not LR(1): after Type the LR parser would have to decide
# "reduce ReturnType -> Type" before it can see whether a declaration or a
# function follows (see lr.py, return_type_conflict).
ORIGINAL_GRAMMAR = """
# ----- program and functions -----
Program      -> TopItem Program | MainFunction
TopItem      -> Declaration | Function
MainFunction -> marks lecture < > Block
Function     -> Type IDENTIFIER < Params > Block | Type IDENTIFIER < > Block
              | free IDENTIFIER < Params > Block | free IDENTIFIER < > Block
Params       -> Params : Param | Param
Param        -> Type IDENTIFIER
Type         -> marks | decimal | text | status
Block        -> [ Statements ]
Statements   -> Statements Statement | ε

# ----- statements -----
Statement    -> Declaration | Assignment | IncDec | Promote | IfStmt | Quiz
              | WhileLoop | DoWhile | Roll | Revise | Output | Report | Answer
              | break $ | skip $ | Call $
Declaration  -> rule Type IDENTIFIER DeclRest | Type IDENTIFIER DeclRest
DeclRest     -> VariableRest | ArrayRest
VariableRest -> MoreNames := Expr $ | MoreNames $
MoreNames    -> MoreNames : IDENTIFIER | ε
ArrayRest    -> ( NUMBER ) ArrayValues $ | ( ) ArrayValues $
ArrayValues  -> := ( ExprList ) | := ( ) | ε
Assignment   -> Target AssignOp Expr $
AssignOp     -> := | ++= | --= | **= | //= | %%=
Target       -> IDENTIFIER ( Expr ) | IDENTIFIER
IncDec       -> +++ Target $ | --- Target $ | Target +++ $ | Target --- $
Promote      -> promote Target $ | demote Target $
IfStmt       -> test Expr Block Retests otherwise Block | test Expr Block Retests
Retests      -> Retests retest Expr Block | ε
Quiz         -> quiz Expr [ Options others => Block ] | quiz Expr [ Options ]
Options      -> Options Option | ε
Option       -> option Literals => Block
Literals     -> Literals : Literal | Literal
Literal      -> -- NUMBER | NUMBER | TEXT
WhileLoop    -> study Expr Block
DoWhile      -> homework Block study Expr $
Roll         -> roll IDENTIFIER from Expr to Expr by Expr Block
              | roll IDENTIFIER from Expr to Expr Block
Revise       -> revise Expr times Block
Output       -> announce Expr $ | announce! Expr $ | announce~ Expr $
Report       -> report $
Answer       -> answer Expr $ | answer $

# ----- expressions, lowest precedence first (SPEC.md, Precedence) -----
Expr         -> Expr & OrExpr | OrExpr
OrExpr       -> OrExpr or AndExpr | AndExpr
AndExpr      -> AndExpr and NotExpr | NotExpr
NotExpr      -> not NotExpr | Equality
Equality     -> Equality ?= Relation | Equality ?! Relation | Relation
Relation     -> Relation ?< Additive | Relation ?> Additive
              | Relation ?<= Additive | Relation ?>= Additive | Additive
Additive     -> Additive ++ Term | Additive -- Term | Term
Term         -> Term ** Unary | Term // Unary | Term %% Unary | Unary
Unary        -> -- Unary | +++ Unary | --- Unary | Power
Power        -> Postfix ^^ Unary | Postfix
Postfix      -> Primary +++ | Primary --- | Primary
Primary      -> NUMBER | TEXT | present | absent | empty | newline
              | ask TEXT | ask | Call | Target | < Expr >
Call         -> IDENTIFIER < ExprList > | IDENTIFIER < >
ExprList     -> ExprList : Expr | Expr
"""

# The rules of ORIGINAL_GRAMMAR under the 4 headings of the Grammar page
GRAMMAR_GROUPS = [
    ("Program and functions", ["Program", "TopItem", "MainFunction", "Function", "Params",
                               "Param", "Type", "Block", "Statements"]),
    ("Declarations", ["Declaration", "DeclRest", "VariableRest", "MoreNames", "ArrayRest",
                      "ArrayValues"]),
    ("Statements", ["Statement", "Assignment", "AssignOp", "Target", "IncDec", "Promote",
                    "IfStmt", "Retests", "Quiz", "Options", "Option", "Literals", "Literal",
                    "WhileLoop", "DoWhile", "Roll", "Revise", "Output", "Report", "Answer"]),
    ("Expressions", ["Expr", "OrExpr", "AndExpr", "NotExpr", "Equality", "Relation",
                     "Additive", "Term", "Unary", "Power", "Postfix", "Primary", "Call",
                     "ExprList"]),
]

# Constructs of SPEC.md that could not be made LL(1) and are left out of the
# grammar, as (construct, reason). Every construct fits, so the list is empty.
# Two of them need one more token at first sight (marks lecture<> against
# marks x := 5$, and the statements that start with a name); the substitution
# step solves both (see substitute_hidden_prefixes).
LEFT_OUT = []


# ===========================================================================
# Small helpers
# ===========================================================================
def parse_grammar(text):
    """Read grammar text (the format of ORIGINAL_GRAMMAR) into a dict."""
    grammar = {}
    name = None                                  # the rule we are reading
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("|"):                 # more alternatives of the same rule
            right = line[1:]
        else:
            name, right = line.split("->")
            name = name.strip()
            grammar[name] = []
        for alternative in right.split("|"):
            symbols = alternative.split()
            if symbols == [EPSILON]:
                symbols = []                     # ε is the empty production
            grammar[name].append(symbols)
    return grammar


def grammar_text(grammar):
    """A grammar dict written back as text, in the format of ORIGINAL_GRAMMAR,
    so that analyze() can run on it:  Type -> marks | text"""
    lines = []
    for name, productions in grammar.items():
        right = " | ".join(" ".join(symbols) or EPSILON for symbols in productions)
        lines.append(f"{name} -> {right}")
    return "\n".join(lines)


def copy_grammar(grammar):
    """A copy that can be changed without changing the original."""
    return {name: [list(production) for production in productions]
            for name, productions in grammar.items()}


def is_nonterminal(symbol, grammar):
    """Every symbol that has a rule is a non-terminal; the others are terminals."""
    return symbol in grammar


def new_name(name, grammar):
    """A new non-terminal for a rule: Additive gives Additive', then Additive'' ..."""
    name += "'"
    while name in grammar:
        name += "'"
    return name


def production_text(name, production):
    """One production as text:  Additive → Term Additive'   or   Additive' → ε"""
    return f"{name} {ARROW} {' '.join(production) or EPSILON}"


def rule_lines(grammar, names):
    """Whole rules as text, one line each:  Type → marks | decimal | text | status"""
    lines = []
    for name in names:
        if name in grammar:
            right = " | ".join(" ".join(p) or EPSILON for p in grammar[name])
            lines.append(f"{name} {ARROW} {right}")
    return lines


def base_name(name):
    """The rule that a new non-terminal was made from: Statement'' -> Statement"""
    return name.rstrip("'")


@dataclass
class Note:
    """One change made by a step, for the notes the teacher reads."""
    step: str          # "Left recursion", "Left factoring", "Substitution" or "Unreachable"
    nonterminal: str   # the rule that changed
    before: list       # the rule(s) before, as text lines
    after: list        # the rule(s) after, as text lines
    reason: str        # why the change was made


# ===========================================================================
# 2. Left recursion
# ===========================================================================
def left_corners(grammar, name, nullable=frozenset()):
    """Every symbol that can come first in something `name` derives.
    With `nullable`, a symbol after a nullable non-terminal can also come
    first (A -> B C, where B can be empty, can start with C)."""
    found = set()
    todo = [name]
    while todo:
        current = todo.pop()
        for production in grammar.get(current, []):
            for symbol in production:
                if symbol not in found:
                    found.add(symbol)
                    if is_nonterminal(symbol, grammar):
                        todo.append(symbol)
                if symbol not in nullable:       # this symbol is never empty: stop
                    break
    return found


def left_recursive(grammar):
    """The non-terminals that are left-recursive in any way, A =>+ A ...
    directly, through other rules, or behind rules that can be empty."""
    nullable = nullable_set(grammar)
    return [name for name in grammar if name in left_corners(grammar, name, nullable)]


def remove_left_recursion(grammar):
    """The textbook algorithm (Dragon book, Algorithm 4.19). Returns the new
    grammar and the notes. For each rule A, in order:
      - indirect: if A -> B x, where B comes earlier and B can start with A,
        put B's productions in the place of B. Now the recursion is direct.
        (Only when B can start with A: the other rules are left as they are.)
      - direct: A -> A a | b  becomes  A -> b A'  and  A' -> a A' | ε"""
    grammar = copy_grammar(grammar)
    notes = []
    order = list(grammar)
    for i, name in enumerate(order):
        for earlier in order[:i]:
            starts_with_earlier = any(p and p[0] == earlier for p in grammar[name])
            if starts_with_earlier and name in left_corners(grammar, earlier):
                before = rule_lines(grammar, [name])
                new_productions = []
                for production in grammar[name]:
                    if production and production[0] == earlier:
                        for replacement in grammar[earlier]:
                            new_productions.append(replacement + production[1:])
                    else:
                        new_productions.append(production)
                grammar[name] = new_productions
                notes.append(Note(
                    "Left recursion", name, before, rule_lines(grammar, [name]),
                    f"Indirect: {name} starts with {earlier}, and {earlier} can start "
                    f"with {name}. {earlier} is replaced by its productions"))
        note = remove_direct_left_recursion(grammar, name)
        if note is not None:
            notes.append(note)
    return grammar, notes


def remove_direct_left_recursion(grammar, name):
    """A -> A a1 | A a2 | b1 | b2  becomes
         A  -> b1 A' | b2 A'
         A' -> a1 A' | a2 A' | ε
    Changes the grammar. Returns a Note, or None if A is not left-recursive."""
    recursive = [p[1:] for p in grammar[name] if p and p[0] == name]   # the a's
    others = [p for p in grammar[name] if not (p and p[0] == name)]    # the b's
    if not recursive:
        return None
    before = rule_lines(grammar, [name])

    if others == [[]]:
        # A -> A a | ε is just a list of a's. The usual result would be A -> A'
        # with A' -> a A' | ε, but A' is not needed: A itself becomes the list.
        grammar[name] = [alpha + [name] for alpha in recursive] + [[]]
        return Note("Left recursion", name, before, rule_lines(grammar, [name]),
                    f"Direct: {name} -> {name} a | ε is a list of a's. It is written "
                    f"right-recursive, {name} -> a {name} | ε, so no new rule is needed")

    tail = new_name(name, grammar)
    grammar[name] = [beta + [tail] for beta in others]
    grammar[tail] = [alpha + [tail] for alpha in recursive] + [[]]
    return Note("Left recursion", name, before, rule_lines(grammar, [name, tail]),
                f"Direct: {name} -> {name} a | b becomes {name} -> b {tail} "
                f"and {tail} -> a {tail} | ε")


# ===========================================================================
# 3. Left factoring
# ===========================================================================
def common_prefix(productions):
    """The longest start that all the productions share."""
    prefix = []
    for symbols in zip(*productions):            # all 1st symbols, all 2nd ...
        if len(set(symbols)) != 1:
            break
        prefix.append(symbols[0])
    return prefix


def same_start(productions):
    """The positions of the first group of 2 or more productions that begin
    with the same symbol, or None."""
    for production in productions:
        if production:
            group = [j for j, other in enumerate(productions)
                     if other and other[0] == production[0]]
            if len(group) >= 2:
                return group
    return None


def left_factor(grammar, notes):
    """A -> x y | x z | w  becomes  A -> x A' | w  and  A' -> y | z
    Repeats until no rule has two productions with the same first symbol.
    Changes the grammar and adds a Note for every change."""
    changed = True
    while changed:
        changed = False
        for name in list(grammar):
            group = same_start(grammar[name])
            if group is None:
                continue
            before = rule_lines(grammar, [name])
            members = [grammar[name][i] for i in group]
            prefix = common_prefix(members)
            tail = new_name(name, grammar)
            new_productions = []
            for i, production in enumerate(grammar[name]):
                if i == group[0]:
                    new_productions.append(prefix + [tail])   # where the first one was
                elif i not in group:
                    new_productions.append(production)
            grammar[name] = new_productions
            grammar[tail] = [member[len(prefix):] for member in members]
            notes.append(Note("Left factoring", name, before,
                              rule_lines(grammar, [name, tail]),
                              f"{len(members)} productions start with "
                              f"`{' '.join(prefix)}`: the common start is taken out"))
            changed = True
    return grammar


def substitute_hidden_prefixes(grammar, notes):
    """Some common starts are hidden behind a non-terminal. In
        Statement -> Assignment | IncDec | Call $
    all three can start with IDENTIFIER, but no two productions start with the
    same symbol, so left_factor sees nothing to do. Here, when two productions
    of a rule can start with the same terminal (their FIRST sets overlap), the
    non-terminal in front is replaced by its productions. Then left_factor runs
    again and takes the common start out. Repeat until there is no overlap.

    Which of the two productions p and q gets its first symbol replaced:
      - if one starts with a terminal: the other one
      - if q's first symbol can come first in p's: p, so that both then start
        with the same symbol (B ... against A ..., when A can start with B)
      - otherwise p, the earlier one"""
    for _ in range(MAX_ROUNDS):
        overlap = find_overlap(grammar)
        if overlap is None:
            return grammar
        name, i, j, shared = overlap
        k = choose_to_expand(grammar, grammar[name][i], grammar[name][j], i, j)
        inner = grammar[name][k][0]              # the non-terminal to replace
        rest = grammar[name][k][1:]
        before = rule_lines(grammar, [name])
        grammar[name][k:k + 1] = [replacement + rest for replacement in grammar[inner]]
        notes.append(Note("Substitution", name, before, rule_lines(grammar, [name]),
                          f"Two productions of {name} can both start with "
                          f"`{shared}`. {inner} is replaced by its productions, "
                          f"so that the common start can be factored"))
        left_factor(grammar, notes)
    raise RuntimeError("substitute_hidden_prefixes did not finish")


def find_overlap(grammar):
    """A rule with two productions whose FIRST sets share a terminal, as
    (rule, i, j, one shared terminal), or None.
    The rules are checked from the last one up, so that a rule is fixed before
    the rules that use it: TopItem is factored before Program copies it."""
    nullable = nullable_set(grammar)
    first = first_sets(grammar, nullable)
    for name in reversed(list(grammar)):
        productions = grammar[name]
        sets = [first_of(p, grammar, first, nullable) - {EPSILON} for p in productions]
        for i in range(len(productions)):
            for j in range(i + 1, len(productions)):
                shared = sets[i] & sets[j]
                if shared:
                    return name, i, j, sorted(shared)[0]
    return None


def choose_to_expand(grammar, p, q, i, j):
    """Which of two overlapping productions (p at i, q at j) to expand."""
    if not is_nonterminal(p[0], grammar):
        return j
    if not is_nonterminal(q[0], grammar):
        return i
    if q[0] in left_corners(grammar, p[0]):
        return i
    if p[0] in left_corners(grammar, q[0]):
        return j
    return i


# ===========================================================================
# 4. Unreachable rules
# ===========================================================================
def remove_unreachable(grammar, notes):
    """Delete the rules that can no longer be reached from the start symbol.
    After substitution, for example, no production uses Assignment any more."""
    start = next(iter(grammar))
    reached = {start}
    todo = [start]
    while todo:
        for production in grammar[todo.pop()]:
            for symbol in production:
                if is_nonterminal(symbol, grammar) and symbol not in reached:
                    reached.add(symbol)
                    todo.append(symbol)
    for name in list(grammar):
        if name not in reached:
            notes.append(Note("Unreachable", name, rule_lines(grammar, [name]), [],
                              f"No production uses {name} any more, so it is removed"))
            del grammar[name]
    return grammar


def tidy_order(grammar, original_order):
    """Put every new rule right after the rule it was made from:
    Statement, Statement', Statement'' ... The language does not change."""
    def place(name):
        return original_order.index(base_name(name)), len(name)
    return {name: grammar[name] for name in sorted(grammar, key=place)}


# ===========================================================================
# 5. Nullable, FIRST and FOLLOW
# ===========================================================================
def nullable_set(grammar):
    """The non-terminals that can derive ε. A is nullable if one of its
    productions has only nullable symbols (ε has none, so it counts).
    Repeat until nothing new is found."""
    nullable = set()
    changed = True
    while changed:
        changed = False
        for name, productions in grammar.items():
            if name not in nullable and any(all(s in nullable for s in p) for p in productions):
                nullable.add(name)
                changed = True
    return nullable


def first_of(symbols, grammar, first, nullable):
    """FIRST of a list of symbols: the terminals that can come first.
    Has ε in it if all the symbols can be empty (or there are none)."""
    result = set()
    for symbol in symbols:
        if not is_nonterminal(symbol, grammar):
            result.add(symbol)                   # a terminal is its own FIRST
            return result
        result |= first[symbol] - {EPSILON}
        if symbol not in nullable:               # it cannot be empty: stop here
            return result
    result.add(EPSILON)                          # everything can be empty
    return result


def first_sets(grammar, nullable=None):
    """FIRST(A) for every non-terminal A. Repeat until nothing new is added."""
    if nullable is None:
        nullable = nullable_set(grammar)
    first = {name: set() for name in grammar}
    changed = True
    while changed:
        changed = False
        for name, productions in grammar.items():
            for production in productions:
                new = first_of(production, grammar, first, nullable)
                if not new <= first[name]:       # something is not there yet
                    first[name] |= new
                    changed = True
    return first


def follow_sets(grammar, first, nullable):
    """FOLLOW(A): the terminals that can come right after A.
      - FOLLOW(start symbol) has the end marker EOF
      - for X -> a B b: FIRST(b) without ε goes into FOLLOW(B)
      - if b can be empty (or there is no b): FOLLOW(X) goes into FOLLOW(B)
    Repeat until nothing new is added."""
    follow = {name: set() for name in grammar}
    follow[next(iter(grammar))].add(END)
    changed = True
    while changed:
        changed = False
        for name, productions in grammar.items():
            for production in productions:
                for k, symbol in enumerate(production):
                    if not is_nonterminal(symbol, grammar):
                        continue
                    after = first_of(production[k + 1:], grammar, first, nullable)
                    new = after - {EPSILON}
                    if EPSILON in after:
                        new |= follow[name]
                    if not new <= follow[symbol]:
                        follow[symbol] |= new
                        changed = True
    return follow


# ===========================================================================
# 6. The LL(1) table
# ===========================================================================
def build_table(grammar, productions, first, nullable, follow):
    """M[A, a] = the numbers of the productions to use for rule A on terminal a.
    For production number n, A -> x:
      - n goes into M[A, a] for every terminal a in FIRST(x)
      - if x can be empty: also for every terminal a in FOLLOW(A)
    A cell with two or more numbers is a conflict: then the grammar is not LL(1).
    Returns (table, conflicts)."""
    table = {}
    for number, (name, production) in enumerate(productions, start=1):
        lookahead = first_of(production, grammar, first, nullable)
        if EPSILON in lookahead:
            lookahead = (lookahead - {EPSILON}) | follow[name]
        for terminal in lookahead:
            table.setdefault((name, terminal), []).append(number)
    conflicts = {cell: numbers for cell, numbers in table.items() if len(numbers) > 1}
    return table, conflicts


def terminal_order(terminals):
    """The terminals in the order of tokens.py: the words, then the three token
    types, then the symbols, and EOF last."""
    order = (list(RESERVED_WORDS) + list(ANNOUNCE_FORMS) + CLASS_TERMINALS
             + list(SYMBOL_TYPES) + [END])
    return [t for t in order if t in terminals]


def terminal_of(token):
    """The terminal for a token from the lexer: the type for a name, a number
    or a text, EOF at the end, and the value for every word and symbol."""
    if token.type.value in CLASS_TERMINALS:
        return token.type.value
    if token.type == TokenType.EOF:
        return END
    return token.value


# ===========================================================================
# Everything together
# ===========================================================================
@dataclass
class Analysis:
    """The result of every step, for main.py, ll1.py and the dashboard."""
    original: dict                 # the grammar as written above
    without_recursion: dict        # after step 2
    final: dict                    # after steps 3 and 4: the LL(1) grammar
    recursion_notes: list          # notes of step 2
    factoring_notes: list          # notes of step 3 (factoring and substitution)
    unreachable_notes: list        # notes of step 4
    productions: list              # numbered from 1: productions[n - 1] = (A, [symbols])
    nonterminals: list             # the start symbol first
    terminals: list                # with EOF at the end
    nullable: set
    first: dict                    # non-terminal -> set of terminals (and ε)
    follow: dict                   # non-terminal -> set of terminals (and EOF)
    table: dict                    # (A, a) -> list of production numbers
    conflicts: dict                # the cells of the table with 2 or more numbers
    left_out: list = field(default_factory=lambda: list(LEFT_OUT))

    def production(self, number):
        """Production number n as text."""
        name, symbols = self.productions[number - 1]
        return production_text(name, symbols)


def analyze(text=ORIGINAL_GRAMMAR):
    """Run every step on a grammar. Returns an Analysis."""
    original = parse_grammar(text)
    without_recursion, recursion_notes = remove_left_recursion(original)

    factoring_notes = []
    final = copy_grammar(without_recursion)
    left_factor(final, factoring_notes)
    substitute_hidden_prefixes(final, factoring_notes)

    unreachable_notes = []
    remove_unreachable(final, unreachable_notes)
    final = tidy_order(final, list(original))

    productions = [(name, p) for name, ps in final.items() for p in ps]
    nullable = nullable_set(final)
    first = first_sets(final, nullable)
    follow = follow_sets(final, first, nullable)
    table, conflicts = build_table(final, productions, first, nullable, follow)
    used = {s for _, p in productions for s in p if not is_nonterminal(s, final)}
    return Analysis(original, without_recursion, final, recursion_notes,
                    factoring_notes, unreachable_notes, productions, list(final),
                    terminal_order(used | {END}), nullable, first, follow,
                    table, conflicts)


@lru_cache(maxsize=1)
def classlang_analysis():
    """The analysis of the ClassLang grammar. It never changes, so it is made
    once and then remembered (that is what lru_cache does)."""
    return analyze()
