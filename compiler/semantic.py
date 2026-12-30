"""
semantic.py - Phase 3: the semantic analyzer (Step 4).

The parser checked the form of the program (the grammar). This phase checks
its meaning, following SPEC.md:
  - every name is declared before it is used, and only used inside its scope
  - every value has the right type (types are written on the expressions)
  - constants and the roll counter are never changed
  - functions are written before they are called, and calls match them
  - a function that gives a value answers on every path
  - a variable declared with no value gets one before it is used

It walks the syntax tree from top to bottom. For every expression it works
out a type (and the value, when it is a constant) and writes them on the node
as node.attr_type and node.attr_value. This is a syntax directed definition
(SDD): see SDD_RULES at the end of this file.

It runs only when the tokenizer and the parser found no errors: on a broken
tree it would only report mistakes that are not really there.

No error floods: an undeclared name is reported once per scope, and an
expression with an error gets the type "error". An expression that has an
"error" part is not reported again, so one mistake gives one message.
"""

import re                       # finds a name inside a line of code
from collections import Counter
from dataclasses import dataclass, field

from compiler.phase import Phase
from compiler.tokens import BUILTINS
from compiler.ast_nodes import (
    Function, VarDecl, ArrayDecl, Assign, IncDec, Promote, If, Quiz, While,
    DoWhile, Roll, Revise, Output, Report, Answer, Break, Skip, CallStmt,
    BinaryOp, UnaryOp, Literal, Name, Index, Call, Ask,
)
from compiler.symbol_table import (
    ScopeStack, VARIABLE, CONSTANT, ARRAY, LIST, FUNCTION, PARAMETER, ROLL_COUNTER,
)

# ---------------------------------------------------------------------------
# Types
# ---------------------------------------------------------------------------
NUMBERS = ("marks", "decimal")
ERROR = "error"          # the type of an expression that has a mistake in it
EMPTY = "empty"          # the type of the value empty: it fits every variable
NOTHING = "free"         # what a free function gives back

# The operators, in groups that follow the same type rule
ARITHMETIC = ("++", "--", "**", "%%", "^^")     # // has its own rule
ORDERING = ("?<", "?>", "?<=", "?>=")
EQUALITY = ("?=", "?!")
LOGIC = ("and", "or")

# Is a variable declared with no value (marks x$) given one yet?
YES, MAYBE, NO = "yes", "maybe", "no"

# The categories of the check matrix, in the order the dashboard shows them
CATEGORIES = ["Declarations", "Scope", "Types", "Constants", "Functions",
              "Return paths", "Conditions", "Loops", "Arrays", "Quiz",
              "Empty variables", "Division", "Unused names"]

# What each built-in function takes and gives back (SPEC.md, "Built-in
# functions"). admit and drop are checked on their own, in check_admit_drop.
#   name: (what its input must be, what it gives back)
BUILTIN_RULES = {
    "length":    ("text or list", "marks"),
    "topper":    ("list of numbers", "item"),      # item: the type of the items
    "lowest":    ("list of numbers", "item"),
    "average":   ("list of numbers", "decimal"),
    "grade":     ("number", "text"),
    "upper":     ("text", "text"),
    "lower":     ("text", "text"),
    "abs":       ("number", "same"),               # same: the type of its input
    "sqrt":      ("number", "decimal"),
    "round":     ("number", "marks"),
    "toMarks":   ("number or text", "marks"),
    "toDecimal": ("number or text", "decimal"),
    "toText":    ("one value", "text"),
}


def list_of(item_type):
    """The type of a whole array or list, as written in ClassLang: marks()"""
    return f"{item_type}()"


def item_of(type_):
    """The item type of an array or list type (marks() -> marks), else None."""
    return type_[:-2] if type_.endswith("()") else None


def type_words(type_):
    """A type in words, for the messages: marks, or a list of marks."""
    item = item_of(type_)
    return f"a list of {item}" if item else type_


def fits(target, value):
    """Can a value of type 'value' be stored in a 'target'?  A decimal
    accepts marks (3 becomes 3.0). empty fits every type. An error fits
    everything, so that it is not reported a second time."""
    return value in (target, ERROR, EMPTY) or (target == "decimal" and value == "marks")


def accepts(kind, type_):
    """Does a built-in input of this kind (see BUILTIN_RULES) accept the type?"""
    item = item_of(type_)
    if kind == "text or list":
        return type_ == "text" or item is not None
    if kind == "list of numbers":
        return item in NUMBERS
    if kind == "number":
        return type_ in NUMBERS
    if kind == "text":
        return type_ == "text"
    if kind == "number or text":
        return type_ in NUMBERS or type_ == "text"
    return item is None and type_ != EMPTY          # "one value"


# ---------------------------------------------------------------------------
# Constant values (the "value" attribute of the SDD)
# ---------------------------------------------------------------------------
def as_text(value):
    """A value as & would join it: present, absent, 3, 3.5 or the text."""
    if value is True:
        return "present"
    if value is False:
        return "absent"
    return str(value)


def fold(operator, a, b):
    """The value of  a operator b  when both values are known, else None.
    Working out constant expressions while checking is called constant folding."""
    if a is None or b is None:
        return None
    try:
        if operator == "&":
            return as_text(a) + as_text(b)
        if operator == "++":
            return a + b
        if operator == "--":
            return a - b
        if operator == "**":
            return a * b
        if operator == "//":
            return a / b                    # // always gives a decimal
        if operator == "%%":
            return a % b
        if operator == "^^":
            return a ** b if abs(b) <= 64 else None    # keep the numbers small
        if operator in ("?=", "?!"):
            return (a == b) == (operator == "?=")
        if operator == "?<":
            return a < b
        if operator == "?>":
            return a > b
        if operator == "?<=":
            return a <= b
        if operator == "?>=":
            return a >= b
        if operator == "and":
            return a and b
        if operator == "or":
            return a or b
    except (ArithmeticError, TypeError, ValueError):    # e.g. dividing by zero
        return None
    return None


def attribute_text(node):
    """The attributes written on an expression node, as text: marks = 7"""
    type_ = getattr(node, "attr_type", None)
    if type_ is None:
        return ""
    value = getattr(node, "attr_value", None)
    if value is None:
        return type_
    shown = f"`{value}`" if isinstance(value, str) else as_text(value)
    return f"{type_} = {shown}"


# ---------------------------------------------------------------------------
# An expression as ClassLang text (for the type trace)
# ---------------------------------------------------------------------------
# Higher binds tighter (SPEC.md, "Precedence"). Groups < > are added back
# only where the tree needs them.
PRECEDENCE = {"&": 1, "or": 2, "and": 3, "not": 4, "?=": 5, "?!": 5,
              "?<": 6, "?>": 6, "?<=": 6, "?>=": 6, "++": 7, "--": 7,
              "**": 8, "//": 8, "%%": 8, "^^": 10}
UNARY_LEVEL, POSTFIX_LEVEL, PRIMARY_LEVEL = 9, 11, 12


def expr_text(node):
    """An expression written back as ClassLang: <3 ++ 4> ** 5"""
    return text_and_level(node)[0]


def grouped(node, level):
    """The text of a part, in < > if it binds less tightly than 'level'."""
    text, own_level = text_and_level(node)
    return text if own_level >= level else f"<{text}>"


def text_and_level(node):
    """(text, precedence level) of an expression."""
    if node is None:
        return "?", PRIMARY_LEVEL
    if isinstance(node, Literal):
        if node.kind == "text":
            return f"`{node.value}`", PRIMARY_LEVEL
        return node.value, PRIMARY_LEVEL
    if isinstance(node, Name):
        return node.name, PRIMARY_LEVEL
    if isinstance(node, Index):
        return f"{node.name}({expr_text(node.index)})", PRIMARY_LEVEL
    if isinstance(node, Call):
        return f"{node.name}<{' : '.join(expr_text(arg) for arg in node.args)}>", PRIMARY_LEVEL
    if isinstance(node, Ask):
        return "ask" + (f" `{node.prompt}`" if node.prompt is not None else ""), PRIMARY_LEVEL
    if isinstance(node, IncDec):
        if node.is_prefix:
            return node.operator + grouped(node.target, UNARY_LEVEL), UNARY_LEVEL
        return grouped(node.target, PRIMARY_LEVEL) + node.operator, POSTFIX_LEVEL
    if isinstance(node, UnaryOp):
        if node.operator == "not":
            return "not " + grouped(node.operand, PRECEDENCE["not"]), PRECEDENCE["not"]
        return "--" + grouped(node.operand, UNARY_LEVEL), UNARY_LEVEL
    if isinstance(node, BinaryOp):
        level = PRECEDENCE[node.operator]
        if node.operator == "^^":              # right to left
            left, right = grouped(node.left, POSTFIX_LEVEL), grouped(node.right, UNARY_LEVEL)
        else:                                  # left to right
            left, right = grouped(node.left, level), grouped(node.right, level + 1)
        return f"{left} {node.operator} {right}", level
    return "?", PRIMARY_LEVEL


def start_of(node):
    """(line, col) of the first character of an expression. A BinaryOp keeps
    the place of its operator, so go down its left side."""
    while isinstance(node, BinaryOp) and node.left is not None:
        node = node.left
    return node.line, node.col


# ---------------------------------------------------------------------------
# Looking at blocks without checking them
# ---------------------------------------------------------------------------
def always_answers(statements):
    """True if these statements answer on every path (for the return check).
    A test answers on every path only with an otherwise, and when every one
    of its blocks answers; a quiz only with others. A loop may run 0 times,
    so it never counts, except homework, which always runs once."""
    for statement in statements:
        if isinstance(statement, Answer):
            return True
        if isinstance(statement, If) and statement.otherwise is not None:
            blocks = [statement.body] + [r.body for r in statement.retests] + [statement.otherwise]
            if all(always_answers(block) for block in blocks):
                return True
        if isinstance(statement, Quiz) and statement.others is not None:
            blocks = [option.body for option in statement.options] + [statement.others]
            if all(always_answers(block) for block in blocks):
                return True
        if isinstance(statement, DoWhile) and always_answers(statement.body):
            return True
    return False


def found_in_loop_body(statements, kinds):
    """True if a statement of one of these kinds (e.g. Break) is in this loop
    body, also inside its tests and quizzes, but not inside an inner loop:
    a break there leaves only the inner loop."""
    for statement in statements:
        if isinstance(statement, kinds):
            return True
        blocks = []
        if isinstance(statement, If):
            blocks = [statement.body] + [r.body for r in statement.retests] + [statement.otherwise or []]
        elif isinstance(statement, Quiz):
            blocks = [option.body for option in statement.options] + [statement.others or []]
        if any(found_in_loop_body(block, kinds) for block in blocks):
            return True
    return False


# ---------------------------------------------------------------------------
# What the analyzer gives back
# ---------------------------------------------------------------------------
@dataclass
class Check:
    """One row of the check matrix."""
    category: str      # one of CATEGORIES
    result: str        # PASS, FAIL or WARN
    line: int
    detail: str


@dataclass
class TypeStep:
    """One row of the type trace: how the type of one expression was found."""
    line: int
    expression: str
    type: str
    rule: str


@dataclass
class SemanticResult:
    """Everything the semantic analyzer found."""
    skipped: bool                       # True: it did not run (earlier errors)
    scopes: ScopeStack                  # every symbol table
    checks: list = field(default_factory=list)       # list of Check
    type_trace: list = field(default_factory=list)   # list of TypeStep
    messages: list = field(default_factory=list)     # its errors and warnings

    @property
    def errors(self):
        return [m for m in self.messages if not m.is_warning]

    @property
    def warnings(self):
        return [m for m in self.messages if m.is_warning]

    @property
    def passed(self):
        """True when it ran and found no error (warnings are allowed)."""
        return not self.skipped and not self.errors

    def counts(self):
        """category -> {"PASS": n, "FAIL": n, "WARN": n}, for every category."""
        table = {category: {"PASS": 0, "FAIL": 0, "WARN": 0} for category in CATEGORIES}
        for check in self.checks:
            table[check.category][check.result] += 1
        return table


# ---------------------------------------------------------------------------
# The analyzer
# ---------------------------------------------------------------------------
class SemanticAnalyzer(Phase):
    """Checks the meaning of the syntax tree and fills the symbol tables."""

    name = "Semantic"

    def run(self, tree):
        """Check the whole program. Returns a SemanticResult."""
        self.scopes = ScopeStack()      # the chained symbol tables
        self.checks = []                # the check matrix
        self.type_trace = []
        self.messages = []
        if self.errors.has_errors() or tree is None:
            # Lexical or syntax errors: the tree may be broken, so do not check it
            return SemanticResult(True, self.scopes)

        self.function_name = None       # the function being checked (None outside)
        self.return_type = None         # its return type
        self.loop_depth = 0             # how many loops are around this statement
        self.assigned = {}              # symbol id -> YES, MAYBE or NO (see need_value)
        self.empty_reported = set()     # symbol ids already reported as empty
        self.reported = set()           # (table id, name): unknown names already reported
        self.skip_empty_check = None    # the x of  x ?= empty  (see check_binary)
        self.calls = Counter()          # function name -> calls from other functions
        # Every function of the program and its line, to tell "written further
        # down" apart from "not written at all"
        self.function_lines = {item.name: item.line for item in tree.items
                               if isinstance(item, Function)}

        for item in tree.items:
            if isinstance(item, Function):
                self.check_function(item)
            else:
                self.check_statement(item)          # a global declaration

        globals_table = self.scopes.current
        self.close_scope()                          # Global: its unused names
        for symbol in globals_table.symbols.values():
            if symbol.kind == FUNCTION and symbol.name != "lecture" and not self.calls[symbol.name]:
                self.warn("Unused names", (symbol.line, symbol.col),
                          f"Function `{symbol.name}` is never called")
        return SemanticResult(False, self.scopes, self.checks, self.type_trace, self.messages)

    # =======================================================================
    # Reporting
    # =======================================================================

    def error(self, category, where, message):
        """Report an error at where = (line, col) and add a FAIL to the matrix."""
        line, col = where
        self.errors.error(self.name, line, col, message)
        self.messages.append(self.errors.errors[-1])
        self.checks.append(Check(category, "FAIL", line, message))

    def warn(self, category, where, message):
        """Report a warning and add a WARN to the matrix."""
        line, col = where
        self.errors.warning(self.name, line, col, message)
        self.messages.append(self.errors.warnings[-1])
        self.checks.append(Check(category, "WARN", line, message))

    def passed(self, category, line, detail):
        """Add a PASS to the matrix: a check that found nothing wrong."""
        self.checks.append(Check(category, "PASS", line, detail))

    def name_col(self, line, col, name):
        """The column of the word 'name' on this line, at or after col.
        Some nodes keep only where their statement starts (marks a : b := 3$),
        so the name is looked up in the code to put the ^ under it."""
        if 1 <= line <= len(self.errors.source_lines):
            code = self.errors.source_lines[line - 1]
            # (?<!\w) and (?!\w): the whole word only, so a is not found in marks
            match = re.compile(r"(?<!\w)" + re.escape(name) + r"(?!\w)").search(code, col - 1)
            if match:
                return match.start() + 1
        return col

    # =======================================================================
    # Scopes and names
    # =======================================================================

    def close_scope(self):
        """End a scope. Its variables and inputs that were never used get a
        warning. (The roll counter is left out: a loop may just count.)"""
        table = self.scopes.current
        for symbol in table.symbols.values():
            if symbol.used_on:
                continue
            where = (symbol.line, symbol.col)
            if symbol.kind in (VARIABLE, CONSTANT, ARRAY, LIST):
                self.warn("Unused names", where, f"`{symbol.name}` is declared but never used")
            elif symbol.kind == PARAMETER:
                self.warn("Unused names", where,
                          f"Parameter `{symbol.name}` of `{table.name}` is never used")
        self.scopes.close()

    def can_declare(self, name, where):
        """Check a new name before it is declared here. Reports what is wrong
        and returns False only when the name is already in this same table
        (then the first one is kept)."""
        if name in BUILTINS:
            self.error("Declarations", where,
                       f"`{name}` is a built-in function. Choose another name")
            return True                 # declare it anyway, so its uses are not reported
        here = self.scopes.current.lookup_here(name)
        if here is not None:
            self.error("Declarations", where,
                       f"`{name}` is already declared on line {here.line}. Choose another name")
            return False
        outer = self.scopes.lookup(name)
        if outer is not None:
            self.error("Scope", where,
                       f"`{name}` is already in use from line {outer.line}. A name cannot "
                       f"be declared again in an inner block")
            return True
        self.passed("Declarations", where[0], f"`{name}` declared in {self.scopes.current.name}")
        return True

    def find_name(self, name, node):
        """The symbol that a name in the code means, looked up from the current
        table through its parents. Records the line where it is used.
        Reports an unknown name once per scope and returns None."""
        node.attr_scope = self.scopes.current.name     # inherited: the scope it is looked up from
        symbol = self.scopes.lookup(name)
        if symbol is not None:
            if node.line not in symbol.used_on:
                symbol.used_on.append(node.line)
            self.passed("Scope", node.line, f"`{name}` found (declared on line {symbol.line})")
            return symbol
        if self.already_reported(name):
            return None
        self.reported.add((self.scopes.current.id, name))
        closed = self.scopes.closed_symbol(name)
        if closed is not None:
            old, table = closed
            self.error("Scope", (node.line, node.col),
                       f"`{name}` was declared inside {table.name} on line {old.line}, "
                       f"so it cannot be used outside that block")
            return None
        message = (f"Student `{name}` is not enrolled! Declare it first, "
                   f"like `marks {name} := 0$`.")
        guess = self.errors.suggest(name, self.scopes.visible_names())
        if guess is not None:
            message += f" Did you mean `{guess}`?"
        self.error("Declarations", (node.line, node.col), message)
        return None

    def already_reported(self, name):
        """Was this unknown name reported in this scope or a scope around it?"""
        table = self.scopes.current
        while table is not None:
            if (table.id, name) in self.reported:
                return True
            table = table.parent
        return False

    # =======================================================================
    # Empty variables
    #
    # self.assigned follows every variable declared with no value (marks x$):
    #   YES   it got a value on every path up to here
    #   MAYBE it got one on some paths only (one branch, or inside a loop)
    #   NO    it never got one
    # =======================================================================

    def need_value(self, symbol, node):
        """A variable is read here: it must have a value."""
        state = self.assigned.get(symbol.id, YES)       # not followed: it has one
        if symbol.id in self.empty_reported:
            return                                      # said once is enough
        where = (node.line, node.col)
        if state == NO:
            self.empty_reported.add(symbol.id)
            self.error("Empty variables", where,
                       f"`{symbol.name}` is empty! Give it a value before you use it")
        elif state == MAYBE:
            self.empty_reported.add(symbol.id)
            self.warn("Empty variables", where, f"`{symbol.name}` may still be empty here")
        elif symbol.id in self.assigned:
            self.passed("Empty variables", node.line, f"`{symbol.name}` has a value here")

    def give_value(self, symbol):
        """A variable gets a value here."""
        symbol.has_value = True
        if symbol.id in self.assigned:
            self.assigned[symbol.id] = YES

    @staticmethod
    def merge(states):
        """Join the states of several paths that meet again (after a test or a
        loop): YES only if every path gave the value, NO only if none did."""
        merged = {}
        for symbol_id in set().union(*states):
            values = {state.get(symbol_id, YES) for state in states}
            if values == {YES}:
                merged[symbol_id] = YES
            elif values == {NO}:
                merged[symbol_id] = NO
            else:
                merged[symbol_id] = MAYBE
        return merged

    # =======================================================================
    # Functions
    # =======================================================================

    def check_function(self, node):
        """marks add<marks a : marks b> [ ... ]"""
        name_where = (node.line, self.name_col(node.line, node.col + len(node.return_type), node.name))
        # The name is declared before the body is checked, so the function can
        # call itself (recursion). A function further down is not declared yet.
        if node.name and self.can_declare(node.name, name_where):
            self.scopes.declare(node.name, FUNCTION, node.return_type, *name_where,
                                params=[p.type for p in node.params], has_value=True)
        self.function_name = node.name
        self.return_type = node.return_type
        self.loop_depth = 0
        # A global declared with no value may or may not have been given one
        # by another function, so here it starts as MAYBE.
        self.assigned = {s.id: MAYBE for s in self.scopes.tables[0].symbols.values()
                         if s.kind == VARIABLE and not s.has_value}

        self.scopes.open(node.name, "function", node.line)
        for param in node.params:
            where = (param.line, self.name_col(param.line, param.col + len(param.type), param.name))
            if self.can_declare(param.name, where):
                self.scopes.declare(param.name, PARAMETER, param.type, *where, has_value=True)
        self.check_statements(node.body)

        # Return paths. answer 0$ at the end of lecture is optional (SPEC.md).
        if node.return_type != NOTHING and node.name != "lecture":
            if always_answers(node.body):
                self.passed("Return paths", node.line, f"`{node.name}` answers on every path")
            else:
                self.error("Return paths", name_where,
                           f"`{node.name}` does not answer on every path")
        self.close_scope()
        self.function_name = None

    # =======================================================================
    # Statements
    # =======================================================================

    def check_block(self, statements, name, line):
        """A block [ ... ] with its own symbol table."""
        self.scopes.open(name, "block", line)
        ended = self.check_statements(statements)
        self.close_scope()
        return ended

    def check_statements(self, statements):
        """Check statements one after the other. Returns True if the path
        ends here (answer, break or skip), so nothing after them runs."""
        ended = False
        answered = False
        warned = False
        for statement in statements:
            if statement is None:
                continue
            if answered and not warned:
                warned = True
                self.warn("Return paths", (statement.line, statement.col),
                          "This line never runs: it comes after `answer`")
            if self.check_statement(statement):
                ended = True
            if always_answers([statement]):
                answered = True
        return ended

    def check_statement(self, node):
        """One statement. Returns True if the path ends after it."""
        if isinstance(node, VarDecl):
            self.check_var_decl(node)
        elif isinstance(node, ArrayDecl):
            self.check_array_decl(node)
        elif isinstance(node, Assign):
            self.check_assign(node)
        elif isinstance(node, (IncDec, Promote)):
            self.check_step_by_one(node)
        elif isinstance(node, If):
            return self.check_if(node)
        elif isinstance(node, Quiz):
            return self.check_quiz(node)
        elif isinstance(node, (While, DoWhile, Roll, Revise)):
            self.check_loop(node)
        elif isinstance(node, Output):
            self.check_value(node.value)
        elif isinstance(node, Report):
            self.check_report(node)
        elif isinstance(node, Answer):
            return self.check_answer(node)
        elif isinstance(node, (Break, Skip)):
            word = "break" if isinstance(node, Break) else "skip"
            if self.loop_depth == 0:
                self.error("Loops", (node.line, node.col), f"`{word}` works only inside a loop")
                return False
            self.passed("Loops", node.line, f"`{word}` is inside a loop")
            return True
        elif isinstance(node, CallStmt):
            self.check_value(node.call, statement=True)
        return False

    def check_var_decl(self, node):
        """marks a : b := 3$   or   rule marks PASS := 50$"""
        # The value first: in  marks x := x ++ 1$  the x on the right is not declared yet.
        value_type = None
        if node.value is not None:
            value_type = self.check_value(node.value, expected=node.type)
        if node.is_rule and node.value is None:
            self.error("Constants", (node.line, node.col),
                       f"A rule needs its value now, like `rule {node.type} {node.names[0]} := 50$`")
        place = node.col
        for name in node.names:
            col = self.name_col(node.line, place, name)
            place = col + len(name)
            if not self.can_declare(name, (node.line, col)):
                continue
            symbol = self.scopes.declare(name, CONSTANT if node.is_rule else VARIABLE, node.type,
                                         node.line, col, has_value=node.value is not None,
                                         is_rule=node.is_rule)
            if node.is_rule and node.value is not None:
                symbol.value = node.value.attr_value        # known while checking
            if node.value is None and not node.is_rule:
                self.assigned[symbol.id] = NO               # marks x$ : x is empty
        if value_type is not None:
            self.check_fits(node.type, value_type, node.value, " : ".join(node.names))

    def check_fits(self, target_type, value_type, value_node, what):
        """Is the value's type right for 'what', which has target_type?"""
        if fits(target_type, value_type):
            self.passed("Types", value_node.line, f"`{what}` is {target_type}: {value_type} fits")
        else:
            self.error("Types", start_of(value_node),
                       f"Wrong seat! `{what}` is {target_type}, but you gave it "
                       f"{type_words(value_type)}")

    def check_array_decl(self, node):
        """marks s(5)$   or   marks s() := (45 : 88)$"""
        size = None
        if node.size is not None:
            if node.size.isdigit():
                size = int(node.size)
            else:                                       # marks s(2.5)$
                self.error("Arrays", (node.line, node.col),
                           f"The size of an array must be a whole number, not {node.size}")
        if size == 0:                                   # marks s(0)$
            self.error("Arrays", (node.line, self.name_col(node.line, node.col, node.name)),
                       "An array needs at least 1 seat. Use a list like `marks s()$` for an empty one")
        for value in node.values or []:
            if value is not None:
                self.check_fits(node.type, self.check_value(value, expected=node.type),
                                value, f"{node.name}()")
        where = (node.line, self.name_col(node.line, node.col, node.name))
        if size is not None and node.values and len(node.values) > size:
            self.error("Arrays", where, f"`{node.name}` has room for {size} items, "
                                        f"but {len(node.values)} are given")
        if self.can_declare(node.name, where):
            self.scopes.declare(node.name, ARRAY if node.size is not None else LIST, node.type,
                                *where, size=size, has_value=True, is_rule=node.is_rule)

    def check_target(self, target, reads):
        """The variable or item that a statement changes (the left side of
        := , or the x of +++x and promote x). reads is True when its old value
        is used too (++= , +++). Returns (symbol, type); (None, ERROR) on a mistake."""
        if target is None:
            return None, ERROR
        symbol = self.find_name(target.name, target)
        if symbol is None:
            if isinstance(target, Index):
                self.check_value(target.index)
            return None, ERROR
        where = (target.line, target.col)
        if symbol.kind == FUNCTION:
            self.error("Functions", where, f"`{symbol.name}` is a function, not a variable")
            return None, ERROR
        if symbol.is_rule:
            self.error("Constants", where, f"Rules are rules! `{symbol.name}` cannot be changed")
            return None, ERROR
        if symbol.kind == ROLL_COUNTER:
            self.error("Loops", where, f"Hands off! `{symbol.name}` is the roll counter, "
                                       f"and only the roll loop can change it")
            return None, ERROR
        self.passed("Constants", target.line, f"`{symbol.name}` can be changed")
        if isinstance(target, Index):
            return symbol, self.check_index(target, symbol)
        if symbol.is_collection():
            self.error("Arrays", where, f"`{symbol.name}` is a {symbol.kind}: change one item, "
                                        f"like `{symbol.name}(0) := 5$`")
            return None, ERROR
        if reads:
            self.need_value(symbol, target)
        return symbol, symbol.type

    def check_assign(self, node):
        """x := 5$   x ++= 5$   s(1) := 90$"""
        symbol, target_type = self.check_target(node.target, reads=node.operator != ":=")
        expected = target_type if target_type != ERROR else None
        value_type = self.check_value(node.value, expected=expected)
        name = expr_text(node.target)
        if symbol is not None and node.operator == ":=":
            self.check_fits(target_type, value_type, node.value, name)
        elif symbol is not None and ERROR not in (target_type, value_type):
            self.check_compound(node, name, target_type, value_type)
        if symbol is not None and not isinstance(node.target, Index):
            self.give_value(symbol)

    def check_compound(self, node, name, target_type, value_type):
        """++= --= **= //= %%= : maths on the old value, then store."""
        operator = node.operator[:-1]                   # ++= -> ++
        for side_type, side in ((target_type, f"`{name}`"), (value_type, "the value")):
            if side_type not in NUMBERS:
                self.maths_error(node.operator, side_type, side, start_of(node.value))
                return
        if operator in ("//", "%%") and getattr(node.value, "attr_value", None) == 0:
            self.error("Division", start_of(node.value), "Cannot divide by zero")
            return
        if operator == "//" and target_type != "decimal":
            self.error("Types", (node.line, node.col),
                       f"`//=` always gives a decimal, so `{name}` must be decimal")
            return
        result = "decimal" if "decimal" in (target_type, value_type) else "marks"
        self.check_fits(target_type, result, node.value, name)

    def maths_error(self, operator, type_, side, where):
        """The message for maths on something that is not a number."""
        if type_ == "text":
            self.error("Types", where, f"No maths on text! `{operator}` needs numbers, "
                                       f"but {side} is text")
        elif type_ == EMPTY:
            self.error("Empty variables", where, f"`empty` has no value, so `{operator}` cannot use it")
        else:
            self.error("Types", where, f"`{operator}` needs numbers, but {side} is {type_words(type_)}")

    def check_step_by_one(self, node):
        """+++i$  i---$  promote i$  demote i$ : the variable must be a number.
        (+++ inside an expression comes here through check_expression.)"""
        symbol, type_ = self.check_target(node.target, reads=True)
        word = node.operator if isinstance(node, IncDec) else node.word
        if type_ not in NUMBERS and type_ != ERROR:
            self.error("Types", (node.line, node.col),
                       f"`{word}` works only on marks or decimal, but "
                       f"`{expr_text(node.target)}` is {type_words(type_)}")
            type_ = ERROR
        if symbol is not None and not isinstance(node.target, Index):
            self.give_value(symbol)
        return type_

    def check_condition(self, node, word):
        """The condition of test, retest, study or homework must be status."""
        type_ = self.check_value(node)
        if type_ == "status":
            self.passed("Conditions", node.line, f"the `{word}` condition is status")
        elif type_ != ERROR:
            self.error("Conditions", start_of(node),
                       f"A `{word}` condition must be present or absent (status), "
                       f"but this is {type_words(type_)}")

    def check_branches(self, branches, goes_on_without):
        """The blocks of a test or a quiz: only one of them runs.
        branches: a list of (check, statements, name, line); check() checks a
        retest's condition, or is None. goes_on_without: True when it can
        happen that no block runs (no otherwise / others).
        Returns True if every path ends inside the blocks."""
        before = dict(self.assigned)
        going_on = [before] if goes_on_without else []   # states of the paths that go on
        for check, statements, name, line in branches:
            self.assigned = dict(before)
            if check is not None:
                check()
            if not self.check_block(statements, name, line):
                going_on.append(self.assigned)
        if not going_on:                                  # every block ends: nothing after runs
            self.assigned = before
            return True
        self.assigned = self.merge(going_on)
        return False

    def check_if(self, node):
        """test ... [ ] retest ... [ ] otherwise [ ]"""
        self.check_condition(node.condition, "test")
        branches = [(None, node.body, f"test (line {node.line})", node.line)]
        for retest in node.retests:
            # lambda r=retest: the retest condition is checked when its block is reached
            branches.append((lambda r=retest: self.check_condition(r.condition, "retest"),
                             retest.body, f"retest (line {retest.line})", retest.line))
        if node.otherwise is not None:
            branches.append((None, node.otherwise, f"otherwise (test line {node.line})", node.line))
        return self.check_branches(branches, node.otherwise is None)

    def check_quiz(self, node):
        """quiz day [ option 1 => [ ] ... others => [ ] ]"""
        quiz_type = self.check_value(node.value)
        if quiz_type not in ("marks", "decimal", "text", ERROR):
            self.error("Quiz", start_of(node.value),
                       f"A quiz needs marks, decimal or text, but this is {type_words(quiz_type)}")
            quiz_type = ERROR                             # do not report every option too
        seen = {}                                         # option value -> its line
        branches = []
        for option in node.options:
            for value in option.values:
                value_type = self.check_value(value)
                shown = expr_text(value)
                if quiz_type != ERROR and not fits(quiz_type, value_type):
                    self.error("Quiz", start_of(value), f"Option {shown} is {value_type}, but the "
                                                        f"quiz checks {type_words(quiz_type)}")
                key = value.attr_value
                if key is None:                           # a mistake in the value itself
                    continue
                if isinstance(key, (int, float)):
                    key = float(key)                      # option 1 and option 1.0 are the same
                if key in seen:
                    self.error("Quiz", start_of(value), f"Option {shown} is already used in this "
                                                        f"quiz (line {seen[key]})")
                else:
                    seen[key] = value.line
                    self.passed("Quiz", value.line, f"option {shown} is used once")
            branches.append((None, option.body, f"option (line {option.line})", option.line))
        if node.others is not None:
            branches.append((None, node.others, f"others (quiz line {node.line})", node.line))
        return self.check_branches(branches, node.others is None)

    def check_loop(self, node):
        """study, homework, roll and revise."""
        before = dict(self.assigned)
        runs_once = False                     # homework always runs its body once
        if isinstance(node, While):
            self.check_condition(node.condition, "study")
            self.warn_endless(node.condition, node.body, "study")
            name = f"study (line {node.line})"
        elif isinstance(node, DoWhile):
            name = f"homework (line {node.line})"
            # a break or skip can jump over the rest of the body
            runs_once = not found_in_loop_body(node.body, (Break, Skip))
        elif isinstance(node, Revise):
            count = self.check_value(node.count)
            if count not in ("marks", ERROR):
                self.error("Loops", start_of(node.count), f"`revise` needs a whole number of times "
                                                          f"(marks), but this is {type_words(count)}")
            name = f"revise (line {node.line})"
        else:
            self.check_roll_parts(node)
            name = f"roll {node.counter} (line {node.line})"

        self.scopes.open(name, "block", node.line)
        if isinstance(node, Roll) and node.counter:
            # The counter is made as marks and lives only inside its loop
            where = (node.line, self.name_col(node.line, node.col + 4, node.counter))
            if self.can_declare(node.counter, where):
                self.scopes.declare(node.counter, ROLL_COUNTER, "marks", *where, has_value=True)
        self.loop_depth += 1
        self.check_statements(node.body)
        self.loop_depth -= 1
        self.close_scope()

        if isinstance(node, DoWhile):
            self.check_condition(node.condition, "homework")
            self.warn_endless(node.condition, node.body, "homework")
        if not runs_once:
            # The body may run 0 times, so what it gives a value to may still be empty
            self.assigned = self.merge([before, self.assigned])

    def check_roll_parts(self, node):
        """from, to and by of a roll: whole numbers, and by is not 0."""
        for part, word in ((node.start, "from"), (node.end, "to"), (node.step, "by")):
            if part is None:
                continue
            type_ = self.check_value(part)
            if type_ not in ("marks", ERROR):
                self.error("Loops", start_of(part), f"The roll counter is marks, so `{word}` "
                                                    f"needs marks, but this is {type_words(type_)}")
        if node.step is not None and getattr(node.step, "attr_value", None) == 0:
            self.error("Loops", start_of(node.step), "`by 0` would roll forever. The step cannot be 0")
        first = getattr(node.start, "attr_value", None)
        last = getattr(node.end, "attr_value", None)
        if node.step is None and type(first) is int and type(last) is int and first > last:
            self.warn("Loops", (node.line, node.col),
                      f"`roll {node.counter} from {first} to {last}` runs 0 times. "
                      f"To count down, add `by --1`")

    def warn_endless(self, condition, body, word):
        """study present [ ] with no break never stops."""
        if getattr(condition, "attr_value", None) is True:
            if found_in_loop_body(body, (Break, Answer)):
                self.passed("Loops", condition.line, "the loop has a way out")
            else:
                self.warn("Loops", start_of(condition),
                          f"This {word} loop never ends: its condition is always present "
                          f"and it has no `break`")

    def check_report(self, node):
        """report$ prints every variable, so every name in scope counts as used."""
        table = self.scopes.current
        while table is not None:
            for symbol in table.symbols.values():
                if symbol.kind != FUNCTION and node.line not in symbol.used_on:
                    symbol.used_on.append(node.line)
            table = table.parent

    def check_answer(self, node):
        """answer x$ or answer$. Returns True: nothing after it runs."""
        where = (node.line, node.col)
        if self.function_name is None:
            self.error("Functions", where, "`answer` works only inside a function")
            return False
        name, wanted = self.function_name, self.return_type
        if node.value is None:
            if wanted == NOTHING:
                self.passed("Functions", node.line, f"`{name}` is free and answers nothing")
            else:
                self.error("Functions", where, f"`{name}` must answer a {wanted} value, "
                                               f"like `answer 0$`")
            return True
        value_type = self.check_value(node.value, expected=wanted if wanted != NOTHING else None)
        if wanted == NOTHING:
            self.error("Functions", start_of(node.value),
                       f"`{name}` is free and gives nothing back: use `answer$`")
        elif fits(wanted, value_type):
            self.passed("Functions", node.line, f"`{name}` answers {value_type} for {wanted}")
        else:
            self.error("Functions", start_of(node.value),
                       f"Wrong answer type! `{name}` must answer {wanted}, but this is "
                       f"{type_words(value_type)}")
        return True

    # =======================================================================
    # Expressions: the type (and value) of every expression
    # =======================================================================

    def check_value(self, node, expected=None, statement=False):
        """Work out the type of an expression, write it on the node
        (node.attr_type, node.attr_value) and add a line to the type trace.
        expected: the type of the variable the value goes into; only ask uses
        it (an inherited attribute). statement: a call on its own line."""
        if node is None:
            return ERROR
        node.attr_expected = expected      # inherited: the type it must fit (None: no such type)
        type_, value, rule = self.check_expression(node, expected, statement)
        node.attr_type = type_
        node.attr_value = value
        self.type_trace.append(TypeStep(node.line, expr_text(node), type_, rule))
        return type_

    def check_expression(self, node, expected, statement):
        """Returns (type, value, the rule that gave the type)."""
        if isinstance(node, Literal):
            return self.check_literal(node)
        if isinstance(node, Name):
            return self.check_name(node)
        if isinstance(node, Index):
            symbol = self.find_name(node.name, node)
            if symbol is None:
                self.check_value(node.index)
                return ERROR, None, "not declared"
            return self.check_index(node, symbol), None, f"an item of `{node.name}`"
        if isinstance(node, Call):
            return self.check_call(node, statement)
        if isinstance(node, Ask):
            if expected in ("marks", "decimal", "text", "status"):
                return expected, None, f"ask takes the type of its variable ({expected})"
            return "text", None, "ask on its own gives text"
        if isinstance(node, IncDec):
            type_ = self.check_step_by_one(node)
            return type_, None, f"{node.operator} keeps the type of its variable"
        if isinstance(node, UnaryOp):
            return self.check_unary(node)
        if isinstance(node, BinaryOp):
            return self.check_binary(node)
        return ERROR, None, "unknown expression"

    def check_literal(self, node):
        """A value written in the code."""
        if node.kind == "number":
            if "." in node.value:
                return "decimal", float(node.value), "a number with a point is decimal"
            return "marks", int(node.value), "a whole number is marks"
        if node.kind == "text":
            return "text", node.value, "text between backticks is text"
        if node.kind in ("present", "absent"):
            return "status", node.kind == "present", "present and absent are status"
        if node.kind == "newline":
            return "text", None, "newline is text"
        return EMPTY, None, "empty fits every type"

    def check_name(self, node):
        """A variable used as a value."""
        symbol = self.find_name(node.name, node)
        if symbol is None:
            return ERROR, None, "not declared"
        if symbol.kind == FUNCTION:
            self.error("Functions", (node.line, node.col),
                       f"`{node.name}` is a function: call it with < >, like `{node.name}<>`")
            return ERROR, None, "a function used as a value"
        if node is not self.skip_empty_check:
            self.need_value(symbol, node)
        if symbol.is_collection():
            return list_of(symbol.type), None, f"`{node.name}` is a {symbol.kind} of {symbol.type}"
        return (symbol.type, symbol.value if symbol.is_rule else None,
                f"`{node.name}` was declared {symbol.type} on line {symbol.line}")

    def check_index(self, node, symbol):
        """s(i): s must be an array or list, i must be marks and inside a fixed
        array. Returns the item type, or ERROR."""
        index_type = self.check_value(node.index)
        where = start_of(node.index) if node.index is not None else (node.line, node.col)
        if not symbol.is_collection():
            self.error("Arrays", (node.line, node.col),
                       f"`{node.name}` is not an array or a list, so it has no roll numbers")
            return ERROR
        if index_type not in ("marks", ERROR):
            self.error("Arrays", where, f"A roll number must be marks, but this is {type_words(index_type)}")
            return ERROR
        number = getattr(node.index, "attr_value", None)
        if type(number) is int:                          # a constant index
            if number < 0:
                self.error("Arrays", where, f"Roll number {number} is not in this array: "
                                            f"roll numbers start at 0")
                return ERROR
            if symbol.size is not None and number >= symbol.size:
                self.error("Arrays", where, f"Roll number {number} is not in this array "
                                            f"(size {symbol.size}, last is {symbol.size - 1})")
                return ERROR
        self.passed("Arrays", node.line, f"`{expr_text(node)}` is an item of a {symbol.kind}")
        return symbol.type

    def check_call(self, node, statement):
        """add<3 : 4>  or a built-in like length<s>."""
        types = [self.check_value(arg) for arg in node.args]
        if node.name in BUILTINS:
            return self.check_builtin(node, types, statement)
        where = (node.line, node.col)
        symbol = self.scopes.lookup(node.name)
        if symbol is None:
            if self.already_reported(node.name):
                return ERROR, None, "not declared"
            self.reported.add((self.scopes.current.id, node.name))
            if node.name in self.function_lines:
                self.error("Functions", where,
                           f"`{node.name}` is written further down (line "
                           f"{self.function_lines[node.name]}). A function must be written "
                           f"before it is called")
            else:
                functions = [s.name for s in self.scopes.tables[0].symbols.values()
                             if s.kind == FUNCTION] + BUILTINS
                message = f"There is no function `{node.name}`. Write it before you call it"
                guess = self.errors.suggest(node.name, functions)
                if guess is not None:
                    message += f". Did you mean `{guess}`?"
                self.error("Functions", where, message)
            return ERROR, None, "not declared"
        if node.line not in symbol.used_on:
            symbol.used_on.append(node.line)
        if symbol.kind != FUNCTION:
            self.error("Functions", where, f"`{node.name}` is a {symbol.kind}, not a function")
            return ERROR, None, "not a function"
        if node.name != self.function_name:              # a call to itself does not count
            self.calls[node.name] += 1
        if len(types) != len(symbol.params):
            self.error("Functions", where, f"`{node.name}` needs "
                                           f"{self.inputs(len(symbol.params))}, but got {len(types)}")
            return ERROR, None, "wrong number of inputs"
        wrong = False
        for number, (param_type, arg_type, arg) in enumerate(zip(symbol.params, types, node.args), 1):
            if not fits(param_type, arg_type):
                wrong = True
                self.error("Types", start_of(arg), f"Wrong seat! Input {number} of `{node.name}` "
                                                   f"is {param_type}, but you gave it {type_words(arg_type)}")
        if not wrong:
            self.passed("Functions", node.line, f"`{node.name}` is called with the right inputs")
        if symbol.type == NOTHING and not statement:
            self.error("Functions", where, f"`{node.name}` is free and gives nothing back, "
                                           f"so it cannot be used inside an expression")
            return ERROR, None, "a free function inside an expression"
        return symbol.type, None, f"`{node.name}` gives {symbol.type}"

    @staticmethod
    def inputs(count):
        """1 input, 2 inputs"""
        return "1 input" if count == 1 else f"{count} inputs"

    def check_builtin(self, node, types, statement):
        """A built-in function: the number and types of its inputs, and the
        type it gives back (SPEC.md, "Built-in functions")."""
        name, where = node.name, (node.line, node.col)
        wanted = 2 if name in ("admit", "drop") else 1
        if len(types) != wanted:
            self.error("Functions", where, f"`{name}` needs {self.inputs(wanted)}, but got {len(types)}")
            return ERROR, None, "wrong number of inputs"
        if ERROR in types:
            return ERROR, None, "an input has an error"
        if name in ("admit", "drop"):
            return self.check_admit_drop(node, types, statement)
        kind, gives = BUILTIN_RULES[name]
        if not accepts(kind, types[0]):
            self.error("Types", start_of(node.args[0]), f"`{name}` needs {kind}, "
                                                        f"but got {type_words(types[0])}")
            return ERROR, None, "wrong input type"
        self.passed("Functions", node.line, f"`{name}` gets {type_words(types[0])}")
        if gives == "item":
            gives = item_of(types[0])
        elif gives == "same":
            gives = types[0]
        return gives, None, f"built-in `{name}` gives {gives}"

    def check_admit_drop(self, node, types, statement):
        """admit<s : v>  and  drop<s : i>: only a list can grow or shrink."""
        name, where = node.name, (node.line, node.col)
        if not statement:
            self.error("Functions", where, f"`{name}` gives nothing back, so it cannot be used "
                                           f"inside an expression")
            return ERROR, None, "nothing to give back"
        item = item_of(types[0])
        first = node.args[0]
        symbol = self.scopes.lookup(first.name) if isinstance(first, Name) else None
        if item is None:
            self.error("Arrays", start_of(first), f"`{name}` needs a list first, "
                                                  f"but got {type_words(types[0])}")
        elif symbol is not None and symbol.kind == ARRAY:
            self.error("Arrays", start_of(first), f"`{symbol.name}` is a fixed array of {symbol.size}. "
                                                  f"Only a list made with `()` can use `{name}`")
        elif symbol is not None and symbol.is_rule:
            self.error("Constants", start_of(first), f"Rules are rules! `{symbol.name}` cannot be changed")
        elif name == "admit" and not fits(item, types[1]):
            self.error("Types", start_of(node.args[1]), f"Wrong seat! The list holds {item}, "
                                                        f"but you gave it {type_words(types[1])}")
        elif name == "drop" and types[1] != "marks":
            self.error("Arrays", start_of(node.args[1]), f"A roll number must be marks, "
                                                         f"but this is {type_words(types[1])}")
        else:
            self.passed("Arrays", node.line, f"`{name}` changes a list")
        return NOTHING, None, f"`{name}` changes the list and gives nothing back"

    def check_unary(self, node):
        """--x (negative) and not x"""
        type_ = self.check_value(node.operand)
        value = getattr(node.operand, "attr_value", None)
        if type_ == ERROR:
            return ERROR, None, "an error below"
        if node.operator == "not":
            if type_ == "status":
                return "status", (not value) if value is not None else None, "not gives status"
            self.error("Types", (node.line, node.col),
                       f"`not` needs present or absent (status), but got {type_words(type_)}")
            return ERROR, None, "not on a non-status value"
        if type_ in NUMBERS:
            return type_, -value if value is not None else None, "-- in front keeps the type"
        self.maths_error("--", type_, "the value", start_of(node.operand))
        return ERROR, None, "-- on a non-number"

    def check_binary(self, node):
        """left operator right: the type rules of SPEC.md, "Operators"."""
        operator = node.operator
        # x ?= empty asks whether x is empty, so x need not have a value here
        for side, other in ((node.left, node.right), (node.right, node.left)):
            if (operator in EQUALITY and isinstance(side, Name) and isinstance(other, Literal)
                    and other.kind == "empty"):
                self.skip_empty_check = side
        left = self.check_value(node.left)
        right = self.check_value(node.right)
        self.skip_empty_check = None
        a = getattr(node.left, "attr_value", None)
        b = getattr(node.right, "attr_value", None)
        where = (node.line, node.col)

        if operator == "&":
            if NOTHING in (left, right):
                return ERROR, None, "nothing to join"
            return "text", fold("&", a, b), "& joins anything into text"
        if ERROR in (left, right):
            return ERROR, None, "an error below"              # reported already

        if operator in ARITHMETIC or operator == "//":
            for type_, side in ((left, "the left side"), (right, "the right side")):
                if type_ not in NUMBERS:
                    self.maths_error(operator, type_, side, where)
                    return ERROR, None, "maths on a non-number"
            if operator in ("//", "%%") and b == 0:
                self.error("Division", start_of(node.right), "Cannot divide by zero")
                return ("decimal" if operator == "//" else left), None, "dividing by zero"
            if operator == "^^" and left == right == "marks" and b is not None and b < 0:
                # 2 ^^ --1 is 0.5, which is not marks. (A negative power that is
                # not a constant will be a runtime error in a later phase.)
                self.error("Types", start_of(node.right), "A negative power gives a decimal. "
                           "Write the base as decimal, like `2.0 ^^ --1`")
                return ERROR, None, "a negative power of marks"
            if operator == "//":
                return "decimal", fold(operator, a, b), "// always gives decimal"
            if left == right == "marks":
                return "marks", fold(operator, a, b), f"marks {operator} marks gives marks"
            return "decimal", fold(operator, a, b), f"{operator} with a decimal gives decimal"

        if operator in ORDERING:
            if "text" in (left, right):
                self.error("Types", where, f"Text cannot be put in order: `{operator}` works only "
                                           f"on numbers. Use `?=` or `?!` for text")
                return ERROR, None, "ordering text"
            if left not in NUMBERS or right not in NUMBERS:
                self.error("Types", where, f"`{operator}` compares numbers, but got "
                                           f"{type_words(left)} and {type_words(right)}")
                return ERROR, None, "ordering a non-number"
            return "status", fold(operator, a, b), "a comparison gives status"

        if operator in EQUALITY:
            def family(type_):
                return "number" if type_ in NUMBERS else type_
            if EMPTY not in (left, right) and (family(left) != family(right) or item_of(left)):
                self.error("Types", where, f"`{operator}` compares two values of the same kind, "
                                           f"but got {type_words(left)} and {type_words(right)}")
                return ERROR, None, "comparing different kinds"
            return "status", fold(operator, a, b), "a comparison gives status"

        # and, or
        for type_, side in ((left, "the left side"), (right, "the right side")):
            if type_ != "status":
                self.error("Types", where, f"`{operator}` needs present or absent (status) on "
                                           f"both sides, but {side} is {type_words(type_)}")
                return ERROR, None, "logic on a non-status value"
        return "status", fold(operator, a, b), f"{operator} gives status"


# ---------------------------------------------------------------------------
# Syntax directed definition (SDD): the grammar with its semantic rules,
# textbook style. E1 and T are the parts of the production; .type and .val
# are attributes.
# ---------------------------------------------------------------------------
SDD_RULES = [
    # (production, semantic rule, attribute, synthesized or inherited)
    ("E → E1 ++ T  (also -- ** %% ^^)",
     "E.type = combine(E1.type, T.type)  (marks only if both are marks); E.val = E1.val op T.val",
     "E.type, E.val", "synthesized"),
    ("E → E1 // T", "E.type = decimal; check T.val ≠ 0", "E.type, E.val", "synthesized"),
    ("E → E1 ?< T  (also ?> ?<= ?>=)", "E.type = status if E1 and T are numbers, else error",
     "E.type", "synthesized"),
    ("E → E1 ?= T  (also ?!)", "E.type = status if E1 and T are the same kind, else error",
     "E.type", "synthesized"),
    ("E → E1 and T  (also or)", "E.type = status if E1 and T are status, else error",
     "E.type", "synthesized"),
    ("E → not E1", "E.type = status if E1.type = status, else error", "E.type", "synthesized"),
    ("E → E1 & T", "E.type = text; E.val = text(E1.val) + text(T.val)", "E.type, E.val", "synthesized"),
    ("F → NUMBER", "F.type = marks, or decimal if it has a point; F.val = NUMBER.lexval",
     "F.type, F.val", "synthesized"),
    ("F → TEXT", "F.type = text; F.val = TEXT.lexval", "F.type, F.val", "synthesized"),
    ("F → IDENT", "F.type = lookup(F.scope, IDENT.name).type", "F.type",
     "synthesized (uses the inherited F.scope)"),
    ("F → IDENT < Args >", "F.type = lookup(Global, IDENT.name).return type; check Args against the inputs",
     "F.type", "synthesized"),
    ("F → ask", "F.type = F.expected", "F.expected", "inherited (from the declaration or assignment)"),
    ("Decl → T IDENT := E", "E.expected = T.type; check fits(T.type, E.type); add IDENT to Decl.scope",
     "E.expected, Decl.scope", "inherited"),
    ("Block → [ S ]", "S.scope = new table(parent = Block.scope)", "S.scope", "inherited"),
    ("Func → T IDENT < P > Block", "add IDENT to Global first (recursion); "
     "Block.scope = new table(Global); Block.return = T.type", "Block.scope, Block.return", "inherited"),
    ("S → test E Block", "check E.type = status", "E.type", "synthesized (checked by S)"),
    ("S → answer E $", "check fits(S.return, E.type)", "S.return", "inherited"),
]

SDD_NOTE = ("The checker is S-attributed for expressions: every type and value is "
            "synthesized, worked out from the children, bottom-up. It is L-attributed "
            "where the scope, the expected type (for ask) and the return type are passed "
            "down: those are inherited from the parent or from the left siblings, which "
            "are checked first.")


# Why each rule with an inherited attribute is L-attributed (the other rules
# have only synthesized attributes, so they are S-attributed)
L_REASONS = {
    "F → IDENT": "F.scope is inherited from the parent: the scope of the statement",
    "F → ask": "F.expected is inherited from the declaration or assignment above it",
    "Decl → T IDENT := E": "E.expected comes from T, a left sibling; Decl.scope from the parent",
    "Block → [ S ]": "S.scope comes from the parent, Block",
    "Func → T IDENT < P > Block": "Block.return comes from T, a left sibling",
    "S → answer E $": "S.return is inherited from the function around it (the parent)",
}


def attribution(rule):
    """S or L for one row of SDD_RULES, and why. A rule that only works out
    synthesized attributes is S-attributed; a rule that uses an inherited one
    (only from the parent or a left sibling) is L-attributed."""
    production, _, _, kind = rule
    if "inherited" in kind:
        return "L", L_REASONS.get(production, "uses an inherited attribute")
    return "S", "only synthesized attributes, worked out from the children"
