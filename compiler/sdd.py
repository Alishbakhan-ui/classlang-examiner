"""
sdd.py - Step 4: syntax directed definitions (SDD), the way the notes teach them.

An SDD is a grammar with semantic rules: every production says how the
attributes of its symbols are worked out. The notes do it in 4 steps:
    Step 1  the grammar
    Step 2  the SDD: the semantic rules of each production
    Step 3  the parse tree of the input
    Step 4  the annotated parse tree: the tree with every attribute written on it

Two kinds of attributes:
    synthesized  ↑  worked out from the children (bottom-up)
    inherited    ↓  passed down from the parent or from a left sibling

This file has:
    1. the annotated parse tree (ANode) and how to work out its attributes
    2. the two examples of the notes: expression evaluation, binary to decimal
    3. the expressions of a compiled program as annotated trees
    4. the checker: is a production with its rules S-attributed or L-attributed?
"""

import re
from dataclasses import dataclass, field

from compiler.ast_nodes import Answer, BinaryOp, UnaryOp, Literal, Name, Index, Call, Ask

SYNTHESIZED = "synthesized"      # ↑
INHERITED = "inherited"          # ↓
LEXICAL = "lexical"              # lexval: given by the tokenizer, not by a rule
ARROWS = {SYNTHESIZED: "↑", INHERITED: "↓", LEXICAL: ""}


# ===========================================================================
# 1. The annotated parse tree
# ===========================================================================
@dataclass
class Attr:
    """One attribute written on a node: E.val = 19 ↑"""
    name: str            # val, type, dv ...
    value: object
    kind: str            # SYNTHESIZED, INHERITED or LEXICAL


@dataclass
class ANode:
    """One node of the parse tree: its grammar symbol, its children, and for a
    leaf (a terminal) the text from the input."""
    symbol: str
    children: list = field(default_factory=list)
    lexeme: str = ""
    attrs: list = field(default_factory=list)

    def get(self, name):
        """The value of one attribute of this node: node.get("val")"""
        return next(a.value for a in self.attrs if a.name == name)


def value_text(value):
    """An attribute value as it is written on the tree: 19, 5.625, present"""
    if value is True:
        return "present"
    if value is False:
        return "absent"
    if isinstance(value, float):
        return f"{value:g}"                      # 5.625, and 3.0 as 3
    return str(value)


def attr_text(node, attr):
    """E.val = 19 ↑"""
    return f"{node.symbol}.{attr.name} = {value_text(attr.value)} {ARROWS[attr.kind]}".rstrip()


def production_of(node):
    """The production a node was made by, as text:  E → E + T"""
    return f"{node.symbol} → {' '.join(child.symbol for child in node.children)}"


def annotate(node, rules):
    """Step 4: work out the synthesized attributes bottom-up. First every
    child (so their values are known), then the node itself, with the rule
    of its production. rules: production text -> function(children) that
    gives a dict of the node's attributes."""
    for child in node.children:
        annotate(child, rules)
    if node.children:                            # a leaf already has its lexval
        for name, value in rules[production_of(node)](node.children).items():
            node.attrs.append(Attr(name, value, SYNTHESIZED))


def evaluation_order(node):
    """The synthesized attributes in the order they were worked out
    (children first: a postorder walk). For the "bottom-up" list."""
    order = []
    for child in node.children:
        order += evaluation_order(child)
    order += [attr_text(node, a) for a in node.attrs if a.kind == SYNTHESIZED]
    return order


@dataclass
class Example:
    """Everything the 4 steps show for one input."""
    title: str
    grammar: list        # Step 1: the productions, as text
    rules: list          # Step 2: (production, semantic rule, kind)
    text: str            # the input
    tree: ANode          # Steps 3 and 4: the parse tree, its attributes filled in
    answer: str          # the attribute of the root, the result: E.val = 19


# ===========================================================================
# 2. The examples of the notes
# ===========================================================================
# ----- Expression evaluation:  3 * 5 + 4  gives  E.val = 19 -----
EVALUATION_GRAMMAR = ["E → E + T | T", "T → T * F | F", "F → digit"]
EVALUATION_SDD = [("E → E1 + T", "E.val = E1.val + T.val", SYNTHESIZED),
                  ("E → T", "E.val = T.val", SYNTHESIZED),
                  ("T → T1 * F", "T.val = T1.val * F.val", SYNTHESIZED),
                  ("T → F", "T.val = F.val", SYNTHESIZED),
                  ("F → digit", "F.val = digit.lexval", SYNTHESIZED)]
# The same rules as code: c is the list of children of the node
EVALUATION_RULES = {
    "E → E + T": lambda c: {"val": c[0].get("val") + c[2].get("val")},
    "E → T": lambda c: {"val": c[0].get("val")},
    "T → T * F": lambda c: {"val": c[0].get("val") * c[2].get("val")},
    "T → F": lambda c: {"val": c[0].get("val")},
    "F → digit": lambda c: {"val": c[0].get("lexval")},
}


def term_tree(term):
    """The parse tree of a term like 3*5: T → T * F | F, so the first digit
    is the deepest (the grammar is left-recursive)."""
    node = None
    for digit in term.split("*"):
        leaf = ANode("digit", lexeme=digit, attrs=[Attr("lexval", int(digit), LEXICAL)])
        factor = ANode("F", [leaf])
        node = ANode("T", [factor]) if node is None else ANode("T", [node, ANode("*", lexeme="*"), factor])
    return node


def evaluation_tree(text):
    """Step 3: the parse tree of E → E + T | T for text like 3 * 5 + 4.
    * binds tighter than +, so the text is cut at every + into terms first."""
    node = None
    for term in text.replace(" ", "").split("+"):
        right = term_tree(term)
        node = ANode("E", [right]) if node is None else ANode("E", [node, ANode("+", lexeme="+"), right])
    return node


def evaluation_example(text="3 * 5 + 4"):
    """The 4 steps for expression evaluation."""
    tree = evaluation_tree(text)
    annotate(tree, EVALUATION_RULES)
    return Example("Expression evaluation", EVALUATION_GRAMMAR, EVALUATION_SDD, text, tree,
                   attr_text(tree, tree.attrs[-1]))


# ----- Binary to decimal:  101.101  gives  S.dv = 5.625 -----
BINARY_GRAMMAR = ["S → L . L", "L → L B | B", "B → 0 | 1"]
BINARY_SDD = [("S → L1 . L2", "S.dv = L1.dv + L2.dv / 2^(L2.nb)", SYNTHESIZED),
              ("L → L1 B", "L.dv = 2 * L1.dv + B.dv ;  L.nb = L1.nb + 1", SYNTHESIZED),
              ("L → B", "L.dv = B.dv ;  L.nb = 1", SYNTHESIZED),
              ("B → 0", "B.dv = 0", SYNTHESIZED),
              ("B → 1", "B.dv = 1", SYNTHESIZED)]
# dv: the decimal value; nb: the number of bits. c is the list of children.
BINARY_RULES = {
    "S → L . L": lambda c: {"dv": c[0].get("dv") + c[2].get("dv") / 2 ** c[2].get("nb")},
    "L → L B": lambda c: {"dv": 2 * c[0].get("dv") + c[1].get("dv"), "nb": c[0].get("nb") + 1},
    "L → B": lambda c: {"dv": c[0].get("dv"), "nb": 1},
    "B → 0": lambda c: {"dv": 0},
    "B → 1": lambda c: {"dv": 1},
}


def bits_tree(bits):
    """L → L B | B for a row of bits: the first bit is the deepest."""
    node = None
    for bit in bits:
        b = ANode("B", [ANode(bit, lexeme=bit)])          # B → 0  or  B → 1
        node = ANode("L", [b]) if node is None else ANode("L", [node, b])
    return node


def binary_tree(text):
    """Step 3: the parse tree of S → L . L for text like 101.101"""
    left, right = text.split(".")
    return ANode("S", [bits_tree(left), ANode(".", lexeme="."), bits_tree(right)])


def binary_example(text="101.101"):
    """The 4 steps for binary to decimal."""
    tree = binary_tree(text)
    annotate(tree, BINARY_RULES)
    return Example("Binary to decimal", BINARY_GRAMMAR, BINARY_SDD, text, tree,
                   attr_text(tree, tree.attrs[0]))


# ===========================================================================
# 3. The expressions of a compiled program
# ===========================================================================
# The grammar the expression trees are drawn in. The parser has already
# decided the order of the operators (precedence), so one rule is enough.
PROGRAM_GRAMMAR = ["E → E1 op E2   (op: ++ -- ** // %% ^^ ?< ?> ?<= ?>= ?= ?! and or &)",
                   "E → op E1      (not, or -- for a negative value)",
                   "E → F",
                   "F → NUMBER | TEXT | IDENT | IDENT ( E ) | IDENT < E : … > | ask",
                   "F → present | absent | empty | newline"]
PROGRAM_SDD = [
    ("E → E1 op E2", "E.type = combine(E1.type, E2.type) ;  E.val = E1.val op E2.val", SYNTHESIZED),
    ("E → op E1", "E.type = the type op gives ;  E.val = op E1.val", SYNTHESIZED),
    ("E → F", "E.type = F.type ;  E.val = F.val", SYNTHESIZED),
    ("F → NUMBER", "F.type = marks (decimal with a point) ;  F.val = NUMBER.lexval", SYNTHESIZED),
    ("F → TEXT", "F.type = text ;  F.val = TEXT.lexval", SYNTHESIZED),
    ("F → IDENT", "F.scope = the scope of the statement ↓ ;  F.type = lookup(F.scope, IDENT).type ↑",
     INHERITED),
    ("F → ask", "F.expected = the type of the variable ↓ ;  F.type = F.expected ↑", INHERITED),
    ("Decl → T IDENT := E", "E.expected = T.type ↓", INHERITED),
    ("S → answer E $", "E.return = the return type of the function ↓", INHERITED),
]
EXPRESSIONS = (BinaryOp, UnaryOp, Literal, Name, Index, Call, Ask)


def program_expressions(tree):
    """Every expression the semantic analyzer checked (it wrote a type on
    it), the outermost ones only: their parts are inside their trees.
    Returns a list of (expression, the statement it is in)."""
    found = []

    def visit(node, parent):
        if node is None:
            return
        if isinstance(node, EXPRESSIONS) and getattr(node, "attr_type", None) is not None:
            found.append((node, parent))
            return
        for child in node.children():
            visit(child, node)

    visit(tree, None)
    return found


def synthesized(node):
    """The type and the value the analyzer worked out (bottom-up) for a node."""
    attrs = [Attr("type", node.attr_type, SYNTHESIZED)]
    value = getattr(node, "attr_value", None)
    if value is not None:
        if node.attr_type == "text":
            value = "`" + value + "`"                   # a text value keeps its backticks
        attrs.append(Attr("val", value, SYNTHESIZED))
    return attrs


def leaf(symbol, text):
    """A terminal with its text from the program, and its lexval."""
    return ANode(symbol, lexeme=text, attrs=[Attr("lexval", text, LEXICAL)])


def factor_tree(node):
    """F → NUMBER | TEXT | IDENT | ... for one operand of the program."""
    inherited = []
    if isinstance(node, Literal) and node.kind == "number":
        children = [leaf("NUMBER", node.value)]
    elif isinstance(node, Literal) and node.kind == "text":
        children = [leaf("TEXT", "`" + node.value + "`")]
    elif isinstance(node, Literal):
        children = [ANode(node.kind, lexeme=node.kind)]           # present, absent ...
    elif isinstance(node, Name):
        children = [leaf("IDENT", node.name)]
    elif isinstance(node, Index):
        children = [leaf("IDENT", node.name), ANode("("), expression_tree(node.index), ANode(")")]
    elif isinstance(node, Call):
        children = [leaf("IDENT", node.name), ANode("<")]
        for i, argument in enumerate(node.args):
            if i:
                children.append(ANode(":"))
            children.append(expression_tree(argument))
        children.append(ANode(">"))
    elif isinstance(node, Ask):
        children = [ANode("ask", lexeme="ask")]
    else:
        children = [ANode(node.label())]
    if getattr(node, "attr_scope", None):                           # looked up in a scope
        inherited.append(Attr("scope", node.attr_scope, INHERITED))
    if isinstance(node, Ask) and node.attr_expected:
        inherited.append(Attr("expected", node.attr_expected, INHERITED))
    return ANode("F", children, attrs=inherited + synthesized(node))


def expression_tree(node):
    """One expression of the program as a parse tree of PROGRAM_GRAMMAR, with
    the attributes the semantic analyzer wrote on it."""
    if isinstance(node, BinaryOp):
        children = [expression_tree(node.left), ANode(node.operator, lexeme=node.operator),
                    expression_tree(node.right)]
    elif isinstance(node, UnaryOp):
        children = [ANode(node.operator, lexeme=node.operator), expression_tree(node.operand)]
    else:
        children = [factor_tree(node)]                              # E → F
    return ANode("E", children, attrs=synthesized(node))


def program_example(node, statement, text):
    """The 4 steps for one expression of the program. statement: the node it
    is in, for the inherited attribute of the root (expected or return)."""
    tree = expression_tree(node)
    if node.attr_expected and not isinstance(node, Ask):
        name = "return" if isinstance(statement, Answer) else "expected"
        tree.attrs.insert(0, Attr(name, node.attr_expected, INHERITED))
    return Example("My program", PROGRAM_GRAMMAR, PROGRAM_SDD, text, tree,
                   attr_text(tree, next(a for a in tree.attrs if a.name == "type")))


# ===========================================================================
# 4. S-attributed or L-attributed?
# ===========================================================================
# S-attributed: only synthesized attributes; evaluated bottom-up.
# L-attributed: synthesized and inherited; an inherited attribute of a symbol
#               in the body uses only the parent or the symbols to its LEFT;
#               evaluated depth-first, left to right.
@dataclass
class Attribution:
    answer: str          # "S-attributed", "L-attributed" or "Neither"
    reasons: list        # one line for every rule


def read_production(text):
    """A → B C { B.i = A.i ; C.i = B.i ; A.s = C.s }  into
    ("A", ["B", "C"], ["B.i = A.i", "C.i = B.i", "A.s = C.s"]).
    -> works as well as →. Write E1, E2 for a symbol that comes twice."""
    production, _, actions = text.partition("{")
    head, _, body = production.replace("->", "→").partition("→")
    rules = [rule.strip() for rule in actions.replace("}", "").split(";") if rule.strip()]
    return head.strip(), body.split(), rules


def classify(text):
    """Is the production with its rules S-attributed, L-attributed or neither?
    Each rule is  X.a = ... Y.b ... : X.a is worked out from the Y.b's."""
    head, body, rules = read_production(text)
    if not head or not rules:
        return Attribution("Neither", ["Write a production and its rules, like "
                                       "A → B C { B.i = A.i ; A.s = C.s }"])
    reasons = []
    inherited = False                  # True once a rule gives an attribute to a body symbol
    broken = False                     # True once a rule breaks the L-attributed rule
    for rule in rules:
        target, _, right = rule.partition("=")
        owner = target.strip().split(".")[0]                     # X of X.a
        used = re.findall(r"([A-Za-z]\w*'*)\.\w+", right)       # every Y of Y.b
        if owner == head:                                        # the head: synthesized
            reasons.append(f"{target.strip()} is synthesized (it belongs to the head {head})")
            continue
        if owner not in body:
            reasons.append(f"{owner} is not in the production")
            broken = True
            continue
        inherited = True                                         # a body symbol: inherited
        place = body.index(owner)                                # its position in the body
        problems = []
        for name in used:
            if name == head:
                continue                                         # the parent: allowed
            if name not in body:
                problems.append(f"{target.strip()} uses {name}, which is not in the production")
            elif body.index(name) > place:
                problems.append(f"{target.strip()} uses {name}, a right sibling")
            elif body.index(name) == place:
                problems.append(f"{target.strip()} uses {name} itself, not its parent or a left sibling")
        if problems:
            reasons += problems
            broken = True
        else:
            reasons.append(f"{target.strip()} is inherited, only from the parent or left siblings")
    if broken:
        return Attribution("Neither", reasons)
    if inherited:
        return Attribution("L-attributed", reasons)
    return Attribution("S-attributed", reasons + ["Only synthesized attributes, so it is "
                                                  "L-attributed too"])
