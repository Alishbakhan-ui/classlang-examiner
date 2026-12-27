"""
main.py - entry point of the ClassLang Examiner.

Usage:
    python main.py samples/01_hello.txt         tokens, parse tree and errors of one file
    python main.py --all                        one summary line for every sample
    python main.py samples/07_sum.txt --ll1     the LL(1) parser on one file (Step 3B)
    python main.py --grammar                    the grammar analysis (Step 3B)
    python main.py samples/07_sum.txt --slr1    one LR method on one file (Step 3C);
                                                also --lr0, --clr1 and --lalr1
    python main.py --lr expr "a ++ b ** c"      every bottom-up method on an expression
    python main.py --compare                    states and conflicts of every LR method
    python main.py samples/07_sum.txt --dfa     the DFA path of every token (Step 2B)
    python main.py samples/07_sum.txt --dfa 4   only the tokens of line 4
    python main.py samples/04_result_card.txt --semantic
                                                also the type trace and the SDT rules (Step 4)

Step 3: runs Phase 1 (the tokenizer) and Phase 2 (the syntax analyzer).
Step 3B adds the textbook LL(1) analysis next to the real parser.
Step 3C adds the textbook bottom-up parsers: LR(0), SLR(1), CLR(1), LALR(1)
and operator precedence.
Step 4 adds Phase 3, the semantic analyzer: the symbol tables, the checks,
the semantic errors and warnings.
"""

import os    # to list the files in samples/
import sys   # sys.argv holds the words typed after "python"

from compiler.ast_nodes import print_tree
from compiler.errors import ErrorHandler
from compiler.lexer import Lexer
from compiler.parser import Parser
from compiler.grammar import EPSILON, classlang_analysis, rule_lines
from compiler.ll1 import LL1Parser, input_text, stack_text, tree_lines
from compiler import lr
from compiler import op_precedence as op
from compiler.dfa import path_text, trace_source
from compiler.semantic import CATEGORIES, SDT_NOTE, SDT_RULES, SemanticAnalyzer

# The samples folder next to this file, wherever the command is run from.
SAMPLES_FOLDER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "samples")


def compile_file(filename):
    """Run every phase on one file. Returns (tokens, tree, error handler,
    semantic result)."""
    # utf-8-sig reads normal UTF-8 and also drops the invisible mark (BOM)
    # that some Windows editors put at the start of a file.
    with open(filename, encoding="utf-8-sig") as f:
        source = f.read()
    errors = ErrorHandler(source)        # a fresh, empty one for each file
    tokens = Lexer(errors).run(source)
    tree = Parser(errors).run(tokens)    # parse even after lexical errors
    # Step 4: runs only when there were no lexical or syntax errors
    semantic = SemanticAnalyzer(errors).run(tree)
    return tokens, tree, errors, semantic


def count_errors(errors, phase):
    """How many of the errors were found by this phase (Lexer, Parser ...)?"""
    return len([error for error in errors.errors if error.phase == phase.name])


def show_tokens(tokens):
    """Print the token table and the total."""
    # :>4 means "right side of 4 spaces", :<10 means "left side of 10 spaces"
    print(f"{'No':>4} | {'Line':>4} | {'Col':>3} | {'Type':<10} | Value")
    print("-----+------+-----+------------+" + "-" * 30)
    for number, token in enumerate(tokens, start=1):
        print(f"{number:>4} | {token.line:>4} | {token.col:>3} | "
              f"{token.type.value:<10} | {token.value}")
    print(f"\nTotal tokens: {len(tokens)} (including EOF)")


def show_file(filename, details=False):
    """Print the token table, the parse tree, the semantic check and the
    errors of one file. details (--semantic): also the type trace and SDT."""
    tokens, tree, errors, semantic = compile_file(filename)

    print(f"\nFile: {filename}\n")
    show_tokens(tokens)

    print("\nParse tree:\n")
    print_tree(tree)

    show_semantic(semantic, details)

    print()
    errors.print_messages()


def show_all():
    """Print one summary line for every file in samples/."""
    print(f"\n{'File':<24} | {'Tokens':>6} | {'Lexical errors':>14} | {'Syntax errors':>13} | "
          f"{'Semantic errors':>15} | {'Warnings':>8}")
    print("-" * 25 + "+--------+----------------+---------------+-----------------+---------")
    for name in sorted(os.listdir(SAMPLES_FOLDER)):
        tokens, tree, errors, semantic = compile_file(os.path.join(SAMPLES_FOLDER, name))
        checked = "skipped" if semantic.skipped else len(semantic.errors)
        print(f"{name:<24} | {len(tokens):>6} | {count_errors(errors, Lexer):>14} | "
              f"{count_errors(errors, Parser):>13} | {checked:>15} | {len(errors.warnings):>8}")


# ---------------------------------------------------------------------------
# Step 4: the semantic analyzer
# ---------------------------------------------------------------------------
def print_rows(headings, rows):
    """A table with | between the columns, each column as wide as its
    widest cell. Numbers (int) go to the right, text to the left."""
    widths = [max([len(str(h))] + [len(str(row[i])) for row in rows]) for i, h in enumerate(headings)]

    def line(cells):
        parts = [f"{c:>{w}}" if isinstance(c, int) else f"{str(c):<{w}}" for c, w in zip(cells, widths)]
        return "  " + " | ".join(parts).rstrip()

    print(line(headings))
    print("  " + "-+-".join("-" * w for w in widths))
    for row in rows:
        print(line(row))


def show_symbol_tables(scopes):
    """Every symbol table, Global first. Each one names its parent."""
    heading("Symbol tables (a name is looked up in its table, then in the parent, up to Global)")
    for table in scopes.tables:
        parent = table.parent.name if table.parent else "none"
        print(f"\nTable {table.id}: {table.name}   ({table.kind}, parent: {parent})")
        if not table.symbols:
            print("  (no names)")
            continue
        rows = [(s.id, s.name, s.kind, s.type_text(), f"{s.line}:{s.col}", s.details() or "-",
                 "yes" if s.has_value else "no", ", ".join(map(str, s.used_on)) or "-")
                for s in table.symbols.values()]
        print_rows(["Id", "Name", "Kind", "Type", "Declared", "Size / inputs", "Value",
                    "Used on lines"], rows)


def show_semantic(semantic, details):
    """The symbol tables and the check matrix summary (and with details,
    the type trace and the SDT rules)."""
    if semantic.skipped:
        heading("Semantic analyzer")
        print("Skipped: fix the lexical and syntax errors first.")
        return
    show_symbol_tables(semantic.scopes)

    heading("Semantic checks (the check matrix, one line per category)")
    counts = semantic.counts()
    print_rows(["Category", "Pass", "Fail", "Warn"],
               [(c, counts[c]["PASS"], counts[c]["FAIL"], counts[c]["WARN"]) for c in CATEGORIES])
    verdict = "PASS" if semantic.passed else "FAIL"
    print(f"\nSemantic result: {verdict} ({len(semantic.errors)} errors, "
          f"{len(semantic.warnings)} warnings, {len(semantic.checks)} checks)")

    if details:
        heading("Type trace (inner expressions first: the types are synthesized bottom-up)")
        print_rows(["Line", "Expression", "Type", "Rule"],
                   [(s.line, cut(s.expression, 40), s.type, s.rule) for s in semantic.type_trace])
        heading("SDT: the semantic rules")
        print_rows(["Production", "Semantic rule", "Attribute", "Kind"], SDT_RULES)
        print(f"\n{SDT_NOTE}")


# ---------------------------------------------------------------------------
# Step 3B: the grammar and the LL(1) parser
# ---------------------------------------------------------------------------
def heading(text):
    """A title line with a line under it."""
    print(f"\n{text}\n{'-' * len(text)}")


def cut(text, width):
    """Text that is at most width characters long, with … where it was cut."""
    return text if len(text) <= width else text[:width - 1] + "…"


def ordered(symbols, analysis):
    """A FIRST or FOLLOW set as text, in the order of the table columns, ε last."""
    order = analysis.terminals + [EPSILON]
    return " ".join(s for s in order if s in symbols)


def show_notes(notes):
    """Every change of one step: the reason, then the rules before and after."""
    for number, note in enumerate(notes, start=1):
        print(f"\n{number:>2}. [{note.step}] {note.nonterminal}: {note.reason}")
        for line in note.before:
            print(f"      before: {line}")
        for line in note.after or ["(removed)"]:
            print(f"      after:  {line}")


def show_notes_summary(analysis):
    """One line per step: how many changes, and to which rules."""
    groups = [("Left recursion removed", analysis.recursion_notes),
              ("Left factoring", [n for n in analysis.factoring_notes if n.step == "Left factoring"]),
              ("Substitution", [n for n in analysis.factoring_notes if n.step == "Substitution"]),
              ("Unreachable rules removed", analysis.unreachable_notes)]
    for title, notes in groups:
        # dict.fromkeys drops the repeated names and keeps the order
        names = list(dict.fromkeys(note.nonterminal for note in notes))
        print(f"{title + ':':<28}{len(notes):>3}   {', '.join(names)}")
    print(f"{'Final grammar:':<28}{len(analysis.productions):>3} productions, "
          f"{len(analysis.nonterminals)} non-terminals, {len(analysis.terminals)} terminals (with EOF)")
    left_out = ", ".join(name for name, _ in analysis.left_out) or "none"
    print(f"{'Left out of the grammar:':<28}{left_out}")


def show_first_follow(analysis):
    """The table Non-terminal | Nullable | FIRST | FOLLOW."""
    width = max(len(name) for name in analysis.nonterminals)
    print(f"{'Non-terminal':<{width}} | Nullable | FIRST | FOLLOW")
    for name in analysis.nonterminals:
        nullable = "yes" if name in analysis.nullable else "no"
        print(f"{name:<{width}} | {nullable:<8} | {{ {ordered(analysis.first[name], analysis)} }} "
              f"| {{ {ordered(analysis.follow[name], analysis)} }}")


def show_conflicts(analysis):
    """The number of conflicts, and every conflict cell if there are any."""
    print(f"LL(1) conflicts: {len(analysis.conflicts)}")
    for (name, terminal), numbers in analysis.conflicts.items():
        print(f"    M[{name}, {terminal}] = " + " or ".join(analysis.production(n) for n in numbers))


def show_table(analysis):
    """The table M, one line per non-terminal: terminal→production number."""
    width = max(len(name) for name in analysis.nonterminals)
    for name in analysis.nonterminals:
        cells = [f"{t}→{analysis.table[(name, t)][0]}" for t in analysis.terminals
                 if (name, t) in analysis.table]
        print(f"{name:<{width}} | {'  '.join(cells)}")


def show_grammar():
    """python main.py --grammar"""
    analysis = classlang_analysis()
    heading("1. Original grammar (from the EBNF in SPEC.md, with left recursion)")
    for line in rule_lines(analysis.original, analysis.original):
        print(line)
    heading("2. Removing left recursion")
    show_notes(analysis.recursion_notes)
    heading("3. Left factoring (and substitution of hidden common starts)")
    show_notes(analysis.factoring_notes)
    heading("4. Removing unreachable rules")
    show_notes(analysis.unreachable_notes)
    heading("Summary")
    show_notes_summary(analysis)
    heading("5. Final LL(1) grammar (numbered productions)")
    for number in range(1, len(analysis.productions) + 1):
        print(f"{number:>4}. {analysis.production(number)}")
    heading("6. Nullable, FIRST and FOLLOW")
    show_first_follow(analysis)
    heading("7. LL(1) table M[A, a]: terminal→production number")
    show_table(analysis)
    print()
    show_conflicts(analysis)


def show_ll1(filename):
    """python main.py <file> --ll1"""
    analysis = classlang_analysis()
    with open(filename, encoding="utf-8-sig") as f:
        source = f.read()
    errors = ErrorHandler(source)
    tokens = Lexer(errors).run(source)
    result = LL1Parser(errors).run(tokens)

    print(f"\nFile: {filename}")
    heading("Grammar notes (python main.py --grammar shows every change)")
    show_notes_summary(analysis)
    heading("Nullable, FIRST and FOLLOW")
    show_first_follow(analysis)
    print()
    show_conflicts(analysis)

    heading("LL(1) stack simulation (the top of the stack is on the left)")
    print(f"{'Step':>4} | {'Stack':<44} | {'Input':<34} | Action")
    print("-" * 5 + "+" + "-" * 46 + "+" + "-" * 36 + "+" + "-" * 30)
    for step in result.steps:
        print(f"{step.number:>4} | {cut(stack_text(step.stack), 44):<44} | "
              f"{cut(input_text(step.remaining, 6), 34):<34} | {step.action}")

    print()
    if result.accepted:
        print(f"Accepted: the program fits the LL(1) grammar ({len(result.steps)} steps, "
              f"{len(result.used_cells)} cells of the table used)")
    else:
        print("Rejected:")
        print(errors.format_message(result.error))


# ---------------------------------------------------------------------------
# Step 3C: the bottom-up parsers
# ---------------------------------------------------------------------------
# The command line flag of each LR method
LR_FLAGS = {"--lr0": "LR(0)", "--slr1": "SLR(1)", "--clr1": "CLR(1)", "--lalr1": "LALR(1)"}
MAX_CONFLICTS_SHOWN = 20


def cut_left(text, width):
    """Like cut, but keeps the end: the top of an LR stack is on the right."""
    return text if len(text) <= width else "…" + text[-(width - 1):]


def show_lr_summary(table):
    """How many entries of each kind the ACTION and GOTO table has."""
    actions = [a for cell in table.action.values() for a in cell]
    shifts = sum(a[0] == "shift" for a in actions)
    reduces = sum(a[0] == "reduce" for a in actions)
    print(f"States: {len(table.states)}   terminals: {len(table.aug.terminals)}   "
          f"non-terminals: {len(table.aug.nonterminals)}")
    print(f"ACTION entries: {shifts} shift, {reduces} reduce, 1 accept   "
          f"GOTO entries: {len(table.goto)}")


def show_lr_conflicts(table):
    """Every conflict (at most MAX_CONFLICTS_SHOWN), or that there is none."""
    if not table.conflicts:
        print(f"Conflicts: none, so the grammar is {table.method}.")
        return
    print(f"Conflicts: {len(table.conflicts)} (states {sorted(table.inadequate())})")
    for conflict in table.conflicts[:MAX_CONFLICTS_SHOWN]:
        print(f"  {conflict.text()}")
    if len(table.conflicts) > MAX_CONFLICTS_SHOWN:
        print(f"  ... and {len(table.conflicts) - MAX_CONFLICTS_SHOWN} more")
    # The items of the first conflict states show why the method cannot decide
    for state in sorted(table.inadequate())[:3]:
        print(f"  Items of state {state}:")
        for item, lookaheads in table.states[state].items():
            print(f"      {lr.item_text(table.aug, item, lookaheads)}")


def show_lalr_case(tables):
    """The merge summary and the case of LALR(1)."""
    lalr = tables["LALR(1)"]
    merged = [group for group in lalr.merged if len(group) > 1]
    print(f"Merged: {len(merged)} groups of CLR(1) states with the same core, e.g. "
          + ", ".join("{" + ", ".join(map(str, g)) + "}" for g in merged[:4]))
    print(lr.case_text(tables["CLR(1)"], lalr))


def show_lr_steps(result, errors):
    """The stack simulation, then Accepted or the error."""
    if result.skipped:
        print(result.skipped)
        return
    print(f"{'Step':>4} | {'Stack (states and symbols, the top on the right)':<50} | "
          f"{'Input':<30} | Action")
    print("-" * 5 + "+" + "-" * 52 + "+" + "-" * 32 + "+" + "-" * 30)
    for step in result.steps:
        print(f"{step.number:>4} | {cut_left(lr.stack_text(step.stack), 50):<50} | "
              f"{cut(input_text(step.remaining, 6), 30):<30} | {step.action}")
    print()
    if result.accepted:
        print(f"Accepted ({len(result.steps)} steps)")
    else:
        print("Rejected:")
        print(errors.format_message(result.error))


def show_lr(filename, method):
    """python main.py <file> --slr1  (or --lr0, --clr1, --lalr1)"""
    tables = lr.classlang_tables()
    table = tables[method]
    with open(filename, encoding="utf-8-sig") as f:
        source = f.read()
    errors = ErrorHandler(source)
    tokens = Lexer(errors).run(source)

    print(f"\nFile: {filename}")
    heading(f"{method} on the whole ClassLang grammar (as written, before the LL(1) steps)")
    print(f"{len(table.aug.productions)} productions, r0 = {table.aug.text(0)}")
    show_lr_summary(table)
    show_lr_conflicts(table)
    if method == "LALR(1)":
        show_lalr_case(tables)
    heading(f"{method} stack simulation")
    show_lr_steps(lr.LRParser(errors, table).run(tokens), errors)


def show_expression_grammar(tables):
    """The numbered augmented productions and the FOLLOW sets."""
    aug = tables["SLR(1)"].aug
    heading("Expression grammar (augmented)")
    for number in range(len(aug.productions)):
        print(f"  r{number:<3} {aug.text(number)}")
    print("\nFOLLOW sets (SLR(1) reduces only on these):")
    for name in aug.nonterminals:
        print(f"  FOLLOW({name}) = {{ {' '.join(t for t in aug.terminals if t in aug.follow[name])} }}")


def show_op_table():
    """The operator precedence relation table, with short column names."""
    table = op.relation_table()
    names = {"IDENTIFIER": "id", "NUMBER": "num"}
    short = [names.get(t, t) for t in op.TERMINALS]
    print("      " + "".join(f"{s:>5}" for s in short))
    for a, name in zip(op.TERMINALS, short):
        row = "".join(f"{table.get((a, b), ''):>5}" for b in op.TERMINALS)
        print(f"{name:>5} {row}")


def show_lr_expression(text):
    """python main.py --lr expr "a ++ b ** c" """
    tables = lr.expression_tables()
    print(f"\nExpression: {text}")
    show_expression_grammar(tables)
    accepted_tree = None
    for method in lr.METHODS:
        table = tables[method]
        heading(f"{method}: {len(table.states)} states")
        show_lr_conflicts(table)
        if method == "LALR(1)":
            show_lalr_case(tables)
        result, errors = lr.parse_text(text, table)
        show_lr_steps(result, errors)
        if result.accepted:
            accepted_tree = result.tree
    if accepted_tree is not None:
        heading("Parse tree (from the reductions)")
        print("\n".join(tree_lines(accepted_tree)))

    heading("Operator precedence: relations (rows: top of the stack, columns: the input)")
    show_op_table()
    functions = op.precedence_functions()
    if functions:
        f, g = functions
        print("\nPrecedence functions:")
        print("  a    " + " ".join(f"{t:>4}" for t in ["id", "num"] + op.TERMINALS[2:]))
        print("  f(a) " + " ".join(f"{f[t]:>4}" for t in op.TERMINALS))
        print("  g(a) " + " ".join(f"{g[t]:>4}" for t in op.TERMINALS))
    else:
        print("\nThere are no precedence functions: the graph has a cycle.")
    tokens, errors = lr.tokens_of(text)
    result = op.OperatorPrecedenceParser(errors).run(tokens)
    heading("Operator precedence: stack method")
    print(f"{'Step':>4} | {'Stack':<28} | {'Rel':^4} | {'Input':<24} | Action")
    print("-" * 5 + "+" + "-" * 30 + "+" + "-" * 6 + "+" + "-" * 26 + "+" + "-" * 24)
    for step in result.steps:
        print(f"{step.number:>4} | {cut_left(' '.join(step.stack), 28):<28} | "
              f"{step.relation:^4} | {cut(input_text(step.remaining), 24):<24} | {step.action}")
    print()
    print("Accepted" if result.accepted else errors.format_message(result.error))


def compare_rows(tables, accepts):
    """One line per method: method | states | conflicts | accepts"""
    for method in lr.METHODS:
        table = tables[method]
        kinds = sorted({c.kind for c in table.conflicts})
        conflicts = f"{len(table.conflicts)} ({', '.join(kinds)})" if kinds else "0"
        print(f"  {method:<8} | {len(table.states):>6} | {conflicts:<20} | {accepts(method)}")


def show_compare():
    """python main.py --compare"""
    header = f"  {'Method':<8} | {'States':>6} | {'Conflicts':<20} | Accepts"
    line = "  " + "-" * 9 + "+" + "-" * 8 + "+" + "-" * 22 + "+" + "-" * 34

    def expression_result(method):
        counts = lr.expressions_accepted(method)
        if counts is None:
            return "not parsed: the table has conflicts"
        return f"{counts[0]}/{counts[1]} classroom expressions"

    def sample_result(method):
        counts = lr.samples_accepted(method)
        if counts is None:
            return "not parsed: the table has conflicts"
        return f"{'yes' if counts[0] == counts[1] else 'no'}: {counts[0]}/{counts[1]} samples"

    heading("Expression grammar (E, T, F)")
    print(header)
    print(line)
    compare_rows(lr.expression_tables(), expression_result)

    heading("Full ClassLang grammar (as written in grammar.py)")
    print(header)
    print(line)
    tables = lr.classlang_tables()
    compare_rows(tables, sample_result)
    print()
    print(lr.case_text(tables["CLR(1)"], tables["LALR(1)"]))
    for conflict in tables["CLR(1)"].conflicts:
        print(f"CLR(1) conflict: {conflict.text()}")
    print(f"Note: {lr.return_type_reason()}")
    print("\nWhy they differ: LR(0) reduces on every token, SLR(1) only on FOLLOW, "
          "CLR(1) only on the exact lookahead (more states), LALR(1) merges CLR(1) "
          "states with the same core (as few states as LR(0)).")


def show_dfa(filename, line=None):
    """python main.py file --dfa [line]: the walk of every token through the
    tokenizer's DFA, one token per line. With a line number, only that line."""
    with open(filename, encoding="utf-8-sig") as f:
        source = f.read()
    tokens, traces, errors = trace_source(source)
    if line is not None:
        traces = [trace for trace in traces if trace.line == line]
    heading(f"Tokenizer DFA: {filename}" + (f", line {line}" if line is not None else ""))
    if not traces:
        print("No tokens on this line.")
        return
    # The lexemes in one column, as wide as the longest one (at most 16)
    width = min(max(len(trace.lexeme) for trace in traces), 16)
    for trace in traces:
        place = f"{trace.line}:{trace.col}"
        text = f"  {place:<6} {trace.lexeme:<{width}}  {path_text(trace)}"
        if trace.token is None:                     # a lexical error
            text += f"   ({trace.error})"
        elif trace.token.type.value != trace.steps[-1].target and \
                trace.steps[-1].target == "IDENTIFIER":
            text += f"   (reserved word: {trace.token.type.value})"
        print(text)
    print(f"\n{len(traces)} walks, {sum(t.token is None for t in traces)} lexical errors")


def main():
    # Print in UTF-8, so the tree lines and text in any language can be shown.
    sys.stdout.reconfigure(encoding="utf-8")

    print("=" * 40)
    print("  ClassLang Examiner")
    print("=" * 40)

    # sys.argv[0] is "main.py", sys.argv[1] is the file name or --all
    if len(sys.argv) < 2:
        print("\nUsage: python main.py <file>   or   python main.py --all")
        print("       python main.py <file> --ll1   or   python main.py --grammar")
        print("       python main.py <file> --lr0 / --slr1 / --clr1 / --lalr1")
        print('       python main.py --lr expr "a ++ b ** c"   or   python main.py --compare')
        print("       python main.py <file> --dfa   or   python main.py <file> --dfa 4")
        print("       python main.py <file> --semantic")
    elif sys.argv[1] == "--all":
        show_all()
    elif sys.argv[1] == "--grammar":
        show_grammar()
    elif sys.argv[1] == "--compare":
        show_compare()
    elif sys.argv[1] == "--lr":
        # python main.py --lr expr "a ++ b ** c": the expression is the last word
        show_lr_expression(sys.argv[-1] if len(sys.argv) > 3 else "a ++ b ** c")
    elif "--dfa" in sys.argv:
        # main.py file --dfa [line]: the word after --dfa, if any, is the line
        where = sys.argv.index("--dfa")
        filename = [word for word in sys.argv[1:where]][0]
        line = int(sys.argv[where + 1]) if len(sys.argv) > where + 1 else None
        try:
            show_dfa(filename, line)
        except FileNotFoundError:
            print(f"\nError: file not found: {filename}")
    elif any(flag in sys.argv for flag in LR_FLAGS):
        flag = next(flag for flag in sys.argv if flag in LR_FLAGS)
        filename = [word for word in sys.argv[1:] if word != flag][0]
        try:
            show_lr(filename, LR_FLAGS[flag])
        except FileNotFoundError:
            print(f"\nError: file not found: {filename}")
    elif "--semantic" in sys.argv:
        # the file is the word that is not --semantic:  main.py file --semantic
        filename = [word for word in sys.argv[1:] if word != "--semantic"][0]
        try:
            show_file(filename, details=True)
        except FileNotFoundError:
            print(f"\nError: file not found: {filename}")
    elif "--ll1" in sys.argv:
        # the file is the word that is not --ll1:  main.py file --ll1
        filename = [word for word in sys.argv[1:] if word != "--ll1"][0]
        try:
            show_ll1(filename)
        except FileNotFoundError:
            print(f"\nError: file not found: {filename}")
    else:
        try:
            show_file(sys.argv[1])
        except FileNotFoundError:
            print(f"\nError: file not found: {sys.argv[1]}")


# Run main() only when this file is started directly (not when imported)
if __name__ == "__main__":
    main()
