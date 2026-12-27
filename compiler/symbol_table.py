"""
symbol_table.py - the chained symbol tables of the semantic analyzer (Step 4).

A symbol table remembers every name the program declares: what it is (a
variable, a function ...), its type, and where it was declared and used.

ClassLang has one table per scope (SPEC.md, "Scope"):

    Global                      the names written outside every function
      +-- add                   one table for each function (and for lecture)
      |     +-- test (line 3)   one table for each block inside it
      +-- lecture
            +-- roll i (line 7)

Each table knows its parent, the table around it. To find a name, lookup()
looks in the current table first, then in its parent, then in the parent's
parent, up to Global. This is called a chain of tables.

A table is never thrown away when its block ends: it is only closed, so the
dashboard can still show every table after the check.
"""

from dataclasses import dataclass, field

# The kinds of names (the "kind" column of the dashboard)
VARIABLE = "variable"
CONSTANT = "constant"            # rule marks PASS := 50$
ARRAY = "array"                  # marks s(5)$      a fixed size
LIST = "list"                    # marks s() ...    a size that can grow
FUNCTION = "function"
PARAMETER = "parameter"          # one input of a function
ROLL_COUNTER = "roll counter"    # the i of  roll i from 1 to 10


@dataclass
class Symbol:
    """One entry of a symbol table: one declared name."""
    id: int                  # a unique number, so later phases can tell apart two x's
    name: str
    kind: str                # one of the kinds above
    type: str                # marks, decimal, text or status; for a function its
                             # return type (free too); for an array its item type
    line: int                # where it was declared
    col: int
    size: int = None         # an array: its number of items (None for a list)
    params: list = None      # a function: the types of its inputs, in order
    has_value: bool = False  # True once it holds a value
    used_on: list = field(default_factory=list)   # the lines where it is used
    is_rule: bool = False    # True for rule: it can never be changed
    value: object = None     # a rule's value, when it is known while checking

    def is_collection(self):
        """True for an array or a list."""
        return self.kind in (ARRAY, LIST)

    def details(self):
        """The size of an array, or the inputs and return type of a function."""
        if self.kind == FUNCTION:
            return f"<{' : '.join(self.params)}> gives {self.type}"
        if self.kind == ARRAY:
            return f"size {self.size if self.size is not None else '?'}"
        if self.kind == LIST:
            return "size can grow"
        return ""

    def type_text(self):
        """The type as it is written in ClassLang: marks, or marks() for a list."""
        if self.is_collection():
            return f"{self.type}({self.size if self.size is not None else ''})"
        return self.type


@dataclass
class SymbolTable:
    """The names of one scope."""
    id: int                  # 0 for Global, then 1, 2, 3 ... in the order they open
    name: str                # Global, add, lecture, test (line 5) ...
    kind: str                # global, function or block
    line: int                # where the scope starts (0 for Global)
    parent: "SymbolTable" = None                       # the table around this one
    symbols: dict = field(default_factory=dict)        # name -> Symbol
    is_open: bool = True     # False after its ] : its names cannot be used any more

    def lookup_here(self, name):
        """The symbol with this name in this table only, or None."""
        return self.symbols.get(name)

    def lookup(self, name):
        """Look in this table, then in its parent, and so on up to Global.
        Returns the first symbol with this name, or None if no table has it."""
        table = self
        while table is not None:
            if name in table.symbols:
                return table.symbols[name]
            table = table.parent            # one step up the chain
        return None

    def chain(self):
        """The names of the tables from Global down to this one."""
        names = []
        table = self
        while table is not None:
            names.insert(0, table.name)
            table = table.parent
        return names

    def depth(self):
        """0 for Global, 1 for a function, 2 for a block in it, and so on."""
        return len(self.chain()) - 1


class ScopeStack:
    """All the tables of one program, and the one that is in use now."""

    def __init__(self):
        self.tables = []               # every table, in the order they were opened
        self.next_symbol_id = 1
        self.current = self.open("Global", "global", 0)

    def open(self, name, kind, line):
        """Start a new scope inside the current one and make it current."""
        parent = self.current if self.tables else None
        table = SymbolTable(len(self.tables), name, kind, line, parent)
        self.tables.append(table)
        self.current = table
        return table

    def close(self):
        """End the current scope: go back to its parent. The table is kept."""
        self.current.is_open = False
        self.current = self.current.parent

    def declare(self, name, kind, type_, line, col, **details):
        """Add a name to the current table and return its new Symbol.
        details can be size=..., params=... or has_value=..."""
        symbol = Symbol(self.next_symbol_id, name, kind, type_, line, col, **details)
        self.next_symbol_id += 1
        self.current.symbols[name] = symbol
        return symbol

    def lookup(self, name):
        """Find a name from the current table up through its parents."""
        return self.current.lookup(name)

    def closed_symbol(self, name):
        """A symbol with this name in a table whose block has ended, or None.
        Used for the message "it cannot be used outside its block"."""
        for table in self.tables:
            if not table.is_open and name in table.symbols:
                return table.symbols[name], table
        return None

    def visible_names(self):
        """Every name that can be used here (for "Did you mean ...?")."""
        names = []
        table = self.current
        while table is not None:
            names += list(table.symbols)
            table = table.parent
        return names

    def all_symbols(self):
        """Every symbol of every table."""
        return [symbol for table in self.tables for symbol in table.symbols.values()]

    def find(self, name, table_name=None):
        """The first symbol with this name (in the table with this name, if
        one is given). Handy for tests and for the dashboard."""
        for table in self.tables:
            if table_name is None or table.name == table_name:
                if name in table.symbols:
                    return table.symbols[name]
        return None
