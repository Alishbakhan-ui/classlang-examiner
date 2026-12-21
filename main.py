"""
main.py - entry point of the ClassLang Examiner.

Usage:
    python main.py samples/01_hello.txt    tokens, parse tree and errors of one file
    python main.py --all                   one summary line for every sample

Step 3: runs Phase 1 (the tokenizer) and Phase 2 (the syntax analyzer).
"""

import os    # to list the files in samples/
import sys   # sys.argv holds the words typed after "python"

from compiler.ast_nodes import print_tree
from compiler.errors import ErrorHandler
from compiler.lexer import Lexer
from compiler.parser import Parser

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


def main():
    # Print in UTF-8, so the tree lines and text in any language can be shown.
    sys.stdout.reconfigure(encoding="utf-8")

    print("=" * 40)
    print("  ClassLang Examiner")
    print("=" * 40)

    # sys.argv[0] is "main.py", sys.argv[1] is the file name or --all
    if len(sys.argv) < 2:
        print("\nUsage: python main.py <file>   or   python main.py --all")
    elif sys.argv[1] == "--all":
        show_all()
    else:
        try:
            show_file(sys.argv[1])
        except FileNotFoundError:
            print(f"\nError: file not found: {sys.argv[1]}")


# Run main() only when this file is started directly (not when imported)
if __name__ == "__main__":
    main()
