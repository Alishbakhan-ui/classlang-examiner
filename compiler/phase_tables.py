"""
phase_tables.py - the symbol table after each phase, in one format.

In the standard compiler diagram the symbol table sits next to every phase:
each phase reads it and adds what it has found out. ClassLang shows the table
after each phase, always with the same five columns:

    Name | Type | Scope | Kind | Line

    Tokenizer  Name, and Line: where the name is first seen. It only sees
               words, so it cannot know the type, the scope or the kind yet.
    Parser     + Type (as it is written) and Kind, read from the syntax tree.
               Line becomes the line of the declaration.
    Semantic   + Scope: the chained tables of symbol_table.py, filled and
               checked by semantic.py. A name declared in two scopes is two rows.

A cell that a phase cannot fill yet is None. The dashboard shows it as "—".
"""

from dataclasses import dataclass

from compiler.ast_nodes import ArrayDecl, Function, Param, Roll, VarDecl
from compiler.symbol_table import (ARRAY, CONSTANT, FUNCTION, LIST, PARAMETER,
                                   ROLL_COUNTER, VARIABLE)
from compiler.tokens import TokenType


@dataclass
class Row:
    """One row of the symbol table."""
    name: str
    type: str       # marks, decimal, text, status (free for a function); None: not known yet
    scope: str      # the table it is in: Global, lecture, study (line 4) ...; None: not known yet
    kind: str       # variable, array [5], function (marks) → marks ...; None: not known yet
    line: int       # where it is first seen (tokenizer) or declared (parser, semantic)
    lines: list     # the lines where it is used: shown when the mouse is on the name


def kind_text(kind, size=None, params=None, returns=None):
    """The Kind column: the kind with its details, e.g. array [5] or
    function (marks : text) → marks."""
    if kind == ARRAY:
        return f"array [{'?' if size is None else size}]"
    if kind == FUNCTION:
        return f"function ({' : '.join(params)}) → {returns}"
    return kind                                   # variable, constant, list ...


def lines_of(tokens, name):
    """Every line where the name appears, each line once, in order."""
    lines = []
    for token in tokens:
        is_word = token.type in (TokenType.IDENTIFIER, TokenType.KEYWORD)   # lecture is a KEYWORD
        if is_word and token.value == name and token.line not in lines:
            lines.append(token.line)
    return lines


def lexical_rows(tokens):
    """The symbol table after the tokenizer: one row for each different
    name (IDENTIFIER token), in the order they first appear."""
    rows = []
    seen = set()
    for token in tokens:
        if token.type == TokenType.IDENTIFIER and token.value not in seen:
            seen.add(token.value)
            rows.append(Row(token.value, None, None, None, token.line,
                            lines_of(tokens, token.value)))
    return rows


def declarations(node, found=None):
    """Every declaration in the syntax tree, in the order of the code, as a
    list of (name, type, kind, line). It walks the tree depth-first."""
    if found is None:
        found = []
    if isinstance(node, Function):
        params = [param.type for param in node.params]
        kind = kind_text(FUNCTION, params=params, returns=node.return_type)
        found.append((node.name, node.return_type, kind, node.line))
    elif isinstance(node, Param):
        found.append((node.name, node.type, PARAMETER, node.line))
    elif isinstance(node, VarDecl):
        kind = CONSTANT if node.is_rule else VARIABLE      # rule marks PASS := 50$
        for name in node.names:                            # marks a : b := 3$ has two
            found.append((name, node.type, kind, node.line))
    elif isinstance(node, ArrayDecl):
        kind = kind_text(ARRAY, size=node.size) if node.size is not None else LIST   # s(5) or s()
        found.append((node.name, node.type, kind, node.line))
    elif isinstance(node, Roll):
        # no type is written for a roll counter: only the semantic analyzer knows it
        found.append((node.counter, None, ROLL_COUNTER, node.line))
    for child in node.children():                          # then everything below it
        if child is not None:                              # None: left out or a mistake
            declarations(child, found)
    return found


def parser_rows(tokens, tree):
    """The symbol table after the parser: one row for each declaration in the
    syntax tree, and the tokenizer's row for a name that is never declared
    (a built-in like length, or a mistake)."""
    rows = []
    declared = set()
    if tree is not None:                          # no tree: only the tokenizer's rows
        for name, type_, kind, line in declarations(tree):
            if not name:
                continue                          # a declaration with a syntax error
            rows.append(Row(name, type_, None, kind, line, lines_of(tokens, name)))
            declared.add(name)
    for row in lexical_rows(tokens):
        if row.name not in declared:
            rows.append(row)
    rows.sort(key=lambda row: row.line)           # in the order of the code
    return rows


def semantic_rows(scopes):
    """The symbol table after the semantic analyzer: every symbol of every
    table (scope), in the order of the code."""
    rows = []
    for table in scopes.tables:
        for symbol in table.symbols.values():
            kind = kind_text(symbol.kind, symbol.size, symbol.params, symbol.type)
            rows.append(Row(symbol.name, symbol.type, table.name, kind, symbol.line,
                            symbol.used_on))
    rows.sort(key=lambda row: row.line)
    return rows


def scope_chains(scopes):
    """The chain of each innermost scope, from Global down to it, like
    Global → lecture → study (line 4). A name is looked up along its chain."""
    parents = {table.parent.id for table in scopes.tables if table.parent is not None}
    return [" → ".join(table.chain()) for table in scopes.tables if table.id not in parents]
