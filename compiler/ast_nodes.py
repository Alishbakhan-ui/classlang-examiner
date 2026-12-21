"""
ast_nodes.py - the nodes of the syntax tree.

The parser turns the flat list of tokens into a tree of these nodes. Each node
is a dataclass: a simple class that only holds data. Every node has:
  - line, col  : where it starts in the source, for error messages
                 (for a BinaryOp: where its operator is)
  - label()    : the text that print_tree shows for it
  - children() : the nodes below it in the tree
A child can be None when it was left out or when it had a syntax error.
"""

from dataclasses import dataclass


@dataclass
class Node:
    """The base of every node. The other classes inherit line and col."""
    line: int
    col: int

    def label(self):
        return type(self).__name__      # the class name, e.g. "Report"

    def children(self):
        return []                       # no children unless a class says so


@dataclass
class Group(Node):
    """Not a part of the language: only a heading inside the printed tree,
    such as "Condition" or "Body", with some nodes below it."""
    title: str
    nodes: list

    def label(self):
        return self.title

    def children(self):
        return self.nodes


# ---------------------------------------------------------------------------
# 1. The program and its functions
# ---------------------------------------------------------------------------
@dataclass
class Program(Node):
    """The whole file: global declarations and functions, lecture included."""
    items: list

    def children(self):
        return self.items


@dataclass
class Function(Node):
    """marks add<marks a : marks b> [ ... ]"""
    return_type: str
    name: str
    params: list      # list of Param
    body: list        # list of statements

    def label(self):
        return f"Function {self.name} : {self.return_type}"

    def children(self):
        return self.params + self.body


@dataclass
class Param(Node):
    """One input of a function: marks a"""
    type: str
    name: str

    def label(self):
        return f"Param {self.type} {self.name}"


# ---------------------------------------------------------------------------
# 2. Statements
# ---------------------------------------------------------------------------
@dataclass
class VarDecl(Node):
    """marks a : b := 3$   or   rule marks PASS := 50$"""
    type: str
    names: list       # one or more names
    value: Node       # None when no value is given
    is_rule: bool     # True for a constant

    def label(self):
        rule = "rule " if self.is_rule else ""
        return f"VarDecl {rule}{self.type} {' : '.join(self.names)}"

    def children(self):
        return [self.value]


@dataclass
class ArrayDecl(Node):
    """marks s(5)$   or   marks s() := (45 : 88)$"""
    type: str
    name: str
    size: str         # the number between ( ), or None for a list
    values: list      # the starting items, or None when none are given
    is_rule: bool

    def label(self):
        rule = "rule " if self.is_rule else ""
        return f"ArrayDecl {rule}{self.type} {self.name}({self.size or ''})"

    def children(self):
        return self.values or []


@dataclass
class Assign(Node):
    """x := 5$   or   s(1) ++= 5$"""
    target: Node      # a Name or an Index
    operator: str     # := ++= --= **= //= %%=
    value: Node

    def label(self):
        return f"Assign {self.operator}"

    def children(self):
        return [self.target, self.value]


@dataclass
class IncDec(Node):
    """+++i or i+++. It can be a statement or a part of an expression."""
    operator: str     # +++ or ---
    is_prefix: bool   # True for +++i, False for i+++
    target: Node

    def label(self):
        return f"IncDec {'prefix' if self.is_prefix else 'postfix'} {self.operator}"

    def children(self):
        return [self.target]


@dataclass
class Promote(Node):
    """promote i$   or   demote i$"""
    word: str         # promote or demote
    target: Node

    def label(self):
        return f"Promote {self.word}"

    def children(self):
        return [self.target]


@dataclass
class Retest(Node):
    """One retest part of an If: its condition and its block."""
    condition: Node
    body: list

    def children(self):
        return [Group(self.line, self.col, "Condition", [self.condition]),
                Group(self.line, self.col, "Body", self.body)]


@dataclass
class If(Node):
    """test ... [ ] retest ... [ ] otherwise [ ]"""
    condition: Node
    body: list
    retests: list     # list of Retest, can be empty
    otherwise: list   # list of statements, or None when there is no otherwise

    def children(self):
        parts = [Group(self.line, self.col, "Condition", [self.condition]),
                 Group(self.line, self.col, "Body", self.body)]
        parts = parts + self.retests
        if self.otherwise is not None:
            parts.append(Group(self.line, self.col, "Otherwise", self.otherwise))
        return parts


@dataclass
class Option(Node):
    """One option of a quiz: option 6 : 7 => [ ... ]"""
    values: list      # one or more constants
    body: list

    def children(self):
        return [Group(self.line, self.col, "Values", self.values),
                Group(self.line, self.col, "Body", self.body)]


@dataclass
class Quiz(Node):
    """quiz day [ option ... others ... ]"""
    value: Node       # what is compared with the options
    options: list     # list of Option
    others: list      # list of statements, or None when there is no others

    def children(self):
        parts = [Group(self.line, self.col, "Value", [self.value])] + self.options
        if self.others is not None:
            parts.append(Group(self.line, self.col, "Others", self.others))
        return parts


@dataclass
class While(Node):
    """study condition [ ... ]"""
    condition: Node
    body: list

    def children(self):
        return [Group(self.line, self.col, "Condition", [self.condition]),
                Group(self.line, self.col, "Body", self.body)]


@dataclass
class DoWhile(Node):
    """homework [ ... ] study condition$"""
    body: list
    condition: Node

    def children(self):
        return [Group(self.line, self.col, "Body", self.body),
                Group(self.line, self.col, "Condition", [self.condition])]


@dataclass
class Roll(Node):
    """roll i from 1 to 10 by 2 [ ... ]"""
    counter: str      # the name of the counter
    start: Node       # after from
    end: Node         # after to
    step: Node        # after by, or None when there is no by
    body: list

    def label(self):
        return f"Roll {self.counter}"

    def children(self):
        parts = [Group(self.line, self.col, "From", [self.start]),
                 Group(self.line, self.col, "To", [self.end])]
        if self.step is not None:
            parts.append(Group(self.line, self.col, "By", [self.step]))
        parts.append(Group(self.line, self.col, "Body", self.body))
        return parts


@dataclass
class Revise(Node):
    """revise 3 times [ ... ]"""
    count: Node
    body: list

    def children(self):
        return [Group(self.line, self.col, "Times", [self.count]),
                Group(self.line, self.col, "Body", self.body)]


@dataclass
class Output(Node):
    """announce x$, announce! x$ or announce~ x$"""
    word: str         # announce, announce! or announce~
    value: Node

    def label(self):
        return f"Output {self.word}"

    def children(self):
        return [self.value]


@dataclass
class Report(Node):
    """report$"""


@dataclass
class Answer(Node):
    """answer x$   or   answer$"""
    value: Node       # None for answer$

    def children(self):
        return [self.value]


@dataclass
class Break(Node):
    """break$"""


@dataclass
class Skip(Node):
    """skip$"""


@dataclass
class CallStmt(Node):
    """A call on its own line: greet<`Ali`>$"""
    call: Node

    def children(self):
        return [self.call]


# ---------------------------------------------------------------------------
# 3. Expressions
# ---------------------------------------------------------------------------
@dataclass
class BinaryOp(Node):
    """left operator right, e.g. a ++ b"""
    operator: str
    left: Node
    right: Node

    def label(self):
        return f"BinaryOp {self.operator}"

    def children(self):
        return [self.left, self.right]


@dataclass
class UnaryOp(Node):
    """--x (negative) or not x"""
    operator: str     # -- or not
    operand: Node

    def label(self):
        return f"UnaryOp {self.operator}"

    def children(self):
        return [self.operand]


@dataclass
class Literal(Node):
    """A value written in the program: 85, `Ali`, present, empty ..."""
    kind: str         # number, text, present, absent, empty or newline
    value: str        # as it is in the source (text without its backticks)

    def label(self):
        if self.kind == "number":
            return f"Literal {self.value}"
        if self.kind == "text":
            return f'Literal "{self.value}"'
        return f"Literal {self.kind}"


@dataclass
class Name(Node):
    """A variable: score"""
    name: str

    def label(self):
        return f"Name {self.name}"


@dataclass
class Index(Node):
    """One item of an array or list: s(0)"""
    name: str
    index: Node

    def label(self):
        return f"Index {self.name}"

    def children(self):
        return [self.index]


@dataclass
class Call(Node):
    """A function call: add<3 : 4>"""
    name: str
    args: list

    def label(self):
        return f"Call {self.name}"

    def children(self):
        return self.args


@dataclass
class Ask(Node):
    """ask `Your name?`"""
    prompt: str       # None when ask has no text after it

    def label(self):
        return "Ask" if self.prompt is None else f'Ask "{self.prompt}"'


# ---------------------------------------------------------------------------
# 4. Printing the tree
# ---------------------------------------------------------------------------
def print_tree(node):
    """Print a node and everything below it, with lines for the branches."""
    print(node.label())
    print_children(node, "")


def print_children(node, indent):
    """Print the children of a node. indent is what stands to their left."""
    children = [child for child in node.children() if child is not None]
    for number, child in enumerate(children, start=1):
        if number == len(children):      # the last child closes the branch
            print(indent + "└── " + child.label())
            print_children(child, indent + "    ")
        else:                            # more children follow: keep the line
            print(indent + "├── " + child.label())
            print_children(child, indent + "│   ")
