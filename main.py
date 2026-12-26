"""
main.py - entry point of the ClassLang Examiner.

Usage:
    python main.py samples/01_hello.txt         tokens, parse tree and errors of one file
    python main.py --all                        one summary line for every sample
    python main.py samples/07_sum.txt --ll1     the LL(1) parser on one file (Step 3B)
    python main.py --grammar                    the grammar analysis (Step 3B)

Step 3: runs Phase 1 (the tokenizer) and Phase 2 (the syntax analyzer).
Step 3B adds the textbook LL(1) analysis next to the real parser.
"""

import os    # to list the files in samples/
import sys   # sys.argv holds the words typed after "python"

from compiler.ast_nodes import print_tree
from compiler.errors import ErrorHandler
from compiler.lexer import Lexer
from compiler.parser import Parser
from compiler.grammar import EPSILON, classlang_analysis, rule_lines
from compiler.ll1 import LL1Parser, input_text, stack_text

# The samples folder next to this file, wherever the command is run from.
SAMPLES_FOLDER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "samples")


def compile_file(filename):
    """Run every phase on one file. Returns (tokens, tree, error handler)."""
    # utf-8-sig reads normal UTF-8 and also drops the invisible mark (BOM)
    # that some Windows editors put at the start of a file.
    with open(filename, encoding="utf-8-sig") as f:
        source = f.read()
    errors = ErrorHandler(source)        # a fresh, empty one for each file
    tokens = Lexer(errors).run(source)
    tree = Parser(errors).run(tokens)    # parse even after lexical errors
    return tokens, tree, errors


def count_errors(errors, phase):
    """How many of the errors were found by this phase (Lexer or Parser)?"""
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


def show_file(filename):
    """Print the token table, the parse tree and the errors of one file."""
    tokens, tree, errors = compile_file(filename)

    print(f"\nFile: {filename}\n")
    show_tokens(tokens)

    print("\nParse tree:\n")
    print_tree(tree)

    print()
    errors.print_messages()


def show_all():
    """Print one summary line for every file in samples/."""
    print(f"\n{'File':<24} | {'Tokens':>6} | {'Lexical errors':>14} | {'Syntax errors':>13}")
    print("-" * 25 + "+--------+----------------+--------------")
    for name in sorted(os.listdir(SAMPLES_FOLDER)):
        tokens, tree, errors = compile_file(os.path.join(SAMPLES_FOLDER, name))
        print(f"{name:<24} | {len(tokens):>6} | {count_errors(errors, Lexer):>14} | "
              f"{count_errors(errors, Parser):>13}")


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
    elif sys.argv[1] == "--all":
        show_all()
    elif sys.argv[1] == "--grammar":
        show_grammar()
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
