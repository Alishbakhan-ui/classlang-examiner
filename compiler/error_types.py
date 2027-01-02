"""
error_types.py - a short error type and a "how to fix" hint for every message.

The Errors sub-tab of each phase shows one table, the same in every phase:

    No | Error type | Line:Col | Code | Message   (and under the message: "Fix: ...")

The error type is a short name for the kind of mistake, like "missing $" or
"undeclared name". It is found from the words of the message. Each rule below
is (words in the message, error type, how to fix). The first rule whose words
are in the message is used, so the more exact rules come first.
"""

from compiler.lexer import DEAD_MESSAGES, UNCLOSED_NOTE, Lexer, fix_hint
from compiler.parser import Parser

WARNING = "Warning"     # the error type of every warning (shown in amber)

# The tokenizer: its messages are fixed texts, so they are looked up exactly.
LEXICAL_TYPES = {
    DEAD_MESSAGES["POINT"]: "bad number",            # 3.
    DEAD_MESSAGES["TEXT_OPEN"]: "unclosed text",     # `Ali
    UNCLOSED_NOTE: "unclosed note",                  # @@ ...
}
INVALID_CHARACTER = "invalid character"              # every other lexical error: ; + { ...

# The parser
SYNTAX_RULES = [
    ("`$` missing", "missing $", "End the line with $"),
    ("Expected `$`", "missing $", "End the line with $"),
    ("Expected `]`", "missing ]", "Close the block with ]"),
    ("`[` was opened but never closed", "missing ]", "Close the block with ]"),
    ("Expected `[`", "missing [", "Start the block with ["),
    ("Expected `>`", "missing >", "Close the inputs with >"),
    ("`<` was opened but never closed", "missing >", "Close the inputs with >"),
    ("Did you mean", "misspelled word", "Write the word it suggests"),
    ("is a reserved word", "reserved word", "Choose a name that is not a ClassLang word"),
    ("No lecture found", "missing lecture", "Add  marks lecture<> [ ]  to the program"),
]
UNEXPECTED_TOKEN = ("unexpected token", "Check the word at the ^ and the one before it")

# The semantic analyzer: its errors ...
SEMANTIC_RULES = [
    # names
    ("is not enrolled", "undeclared name", "Declare it first, or fix the spelling"),
    ("There is no function", "undeclared name", "Write the function first, or fix the spelling"),
    ("is already declared", "declared twice", "Choose another name"),
    ("is a built-in function", "built-in name", "Choose a name that is not a built-in"),
    ("is already in use from line", "scope error", "Use a new name in the inner block"),
    ("cannot be used outside that block", "scope error", "Use it inside its block, or declare it before"),
    # values that cannot change, and values that are missing
    ("Rules are rules", "constant changed", "Drop rule if it must change"),
    ("A rule needs its value", "constant changed", "Give the rule its value, like := 50"),
    ("only the roll loop can change it", "loop", "Use another variable inside the loop"),
    ("is empty!", "empty value", "Give it a value before you use it"),
    ("has no value", "empty value", "Use a real value instead of empty"),
    ("divide by zero", "divide by zero", "Divide by a number that is not 0"),
    # answers of functions
    ("Wrong answer type", "wrong answer type", "Answer a value of the function's type"),
    ("must answer a", "wrong answer type", "Answer a value, like answer 0$"),
    ("use `answer$`", "wrong answer type", "Write answer$ with no value"),
    ("does not answer on every path", "missing answer", "Add an answer at the end of the function"),
    ("Wrong seat", "type mismatch", "Give it a value of its own type"),
    # calling functions
    ("`answer` works only inside a function", "function call", "Move the answer into a function"),
    ("is written further down", "function call", "Move the function above the call"),
    ("inputs, but got", "function call", "Give it as many inputs as it needs"),
    ("input, but got", "function call", "Give it as many inputs as it needs"),
    ("is a function, not a variable", "function call", "Call it with < >, or use a variable"),
    ("is a function: call it", "function call", "Call it with < >"),
    ("not a function", "function call", "Call only a function"),
    ("gives nothing back", "function call", "Call it on a line of its own"),
    # arrays and lists
    ("has no roll numbers", "array size/index", "Use roll numbers only on an array or a list"),
    ("A roll number must be marks", "array size/index", "Use a whole number (marks) as the roll number"),
    ("Roll number", "array size/index", "Use a roll number from 0 up to the last one"),
    ("at least 1 seat", "array size/index", "Give the array a size of 1 or more"),
    ("The size of an array", "array size/index", "Write a whole number, like marks s(5)$"),
    ("has room for", "array size/index", "Give as many items as the size"),
    ("change one item", "array size/index", "Change one item, like s(0) := 5$"),
    ("needs a list first", "array size/index", "Give it a list as the first input"),
    ("Only a list made with", "array size/index", "Make it a list with ( ), like marks s()$"),
    # quiz
    ("A quiz needs", "quiz", "Quiz a marks, decimal or text value"),
    ("already used in this quiz", "quiz", "Use each option only once"),
    ("the quiz checks", "quiz", "Give every option the type of the quiz"),
    # loops
    ("works only inside a loop", "loop", "Use it only inside a loop"),
    ("`by 0`", "loop", "Use a step that is not 0, like by 1"),
    ("`revise` needs", "loop", "Give revise a whole number of times"),
    ("The roll counter is marks", "loop", "Use marks for from, to and by"),
    # types
    ("No maths on text", "type mismatch", "Use numbers with ++ -- ** //"),
    ("cannot be put in order", "type mismatch", "Compare text with ?= or ?!"),
    ("negative power", "type mismatch", "Write the base as decimal, like 2.0"),
    ("condition must be present or absent", "type mismatch", "Use a comparison, like x ?> 5"),
    ("always gives a decimal", "type mismatch", "Make the variable decimal"),
    ("works only on marks or decimal", "type mismatch", "Use it on marks or decimal"),
]
# Every other semantic error is about types: semantic.py reports them under "Types".
TYPE_MISMATCH = ("type mismatch", "Use a value of the type it needs")

# ... and its warnings. Their error type is always Warning.
WARNING_RULES = [
    ("is never called", WARNING, "Call it, or remove it"),
    ("never used", WARNING, "Use it, or remove it"),
    ("never runs", WARNING, "Move it above the answer, or remove it"),
    ("runs 0 times", WARNING, "To count down, add by --1"),
    ("never ends", WARNING, "Add a break, or change the condition"),
    ("may still be empty", WARNING, "Give it a value on every path first"),
]
OTHER_WARNING = (WARNING, "Check this line")

# Every error type, for the tests
ERROR_TYPES = ({INVALID_CHARACTER, UNEXPECTED_TOKEN[0], TYPE_MISMATCH[0], WARNING}
               | set(LEXICAL_TYPES.values())
               | {error_type for _, error_type, _ in SYNTAX_RULES + SEMANTIC_RULES})


def first_rule(rules, text, default):
    """(error type, how to fix) of the first rule whose words are in text."""
    for words, error_type, fix in rules:
        if words in text:
            return error_type, fix
    return default


def type_and_fix(message):
    """(error type, how to fix) for one CompilerMessage."""
    text = message.message
    if message.is_warning:                          # only the semantic analyzer warns
        return first_rule(WARNING_RULES, text, OTHER_WARNING)
    if message.phase == Lexer.name:                 # Tokenizer
        return LEXICAL_TYPES.get(text, INVALID_CHARACTER), fix_hint(text)
    if message.phase == Parser.name:                # Syntax
        return first_rule(SYNTAX_RULES, text, UNEXPECTED_TOKEN)
    return first_rule(SEMANTIC_RULES, text, TYPE_MISMATCH)
