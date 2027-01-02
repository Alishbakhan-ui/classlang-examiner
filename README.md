# ClassLang Examiner

A compiler for ClassLang, a classroom-themed programming language inspired by C++, built in Python for the Compiler Construction course at Riphah International University.


## About ClassLang

ClassLang is a small programming language with a classroom theme. Its structure follows C++, but every keyword is a lowercase classroom word. A statement ends with `$` instead of `;`, and blocks go inside `[ ]` instead of `{ }`. Every program starts from its main function, `marks lecture<>`.

```text
marks lecture<> [
    text name := ask `Your name?`$
    announce `Welcome to class, ` & name$
    announce! `assalam o alaikum`$
    answer 0$
]
```

| ClassLang | C++ | Meaning |
| --- | --- | --- |
| `lecture` | `main` | the main function |
| `marks` | `int` | whole number |
| `decimal` | `float` | number with a point |
| `text` | `string` | words |
| `status` | `bool` | `present` or `absent` |
| `test` | `if` | condition |
| `roll` | `for` | counting loop |
| `study` | `while` | repeat while true |
| `announce` | `cout` | print |
| `answer` | `return` | give back a value |

The full language is described in [SPEC.md](SPEC.md).

## Compiler phases

| # | Phase | What it does |
| --- | --- | --- |
| 1 | Tokenizer | Splits the source code into tokens |
| 2 | Syntax Analyzer | Checks the grammar and builds the syntax tree |
| 3 | Semantic Analyzer | Checks types, scope and every answer path, and builds the chained symbol tables |
| 4 | Intermediate Code | Turns the tree into simple three-address steps |
| 5 | Optimizer | Makes the intermediate code shorter and faster |
| 6 | Target Code | Produces Python code that can be run |

All phases share one error handler (compiler/errors.py), which collects the errors so one run can show several mistakes, and a symbol table that stores the declared names and their types. In the dashboard, the Lexical, Parser and Semantic tabs each end with a Symbol table and an Errors view, in one format for every phase. The symbol table always has the columns Name | Type | Scope | Kind | Line, and each phase fills more of them (compiler/phase_tables.py). Each Errors view shows only that phase's errors as No | Error type | Line:Col | Code | Message: the Code cell marks the wrong characters, and a "Fix:" hint sits under each message (compiler/error_types.py).

## Teacher-style errors

Each error gives the phase, line and column, then shows the line of code with a `^` under the mistake. This is one of the six errors from `python main.py broken.txt`:

```text
[Syntax] Line 2, Col 17: Homework incomplete! `$` missing at the end of the line
    2 |     marks x := 5
      |                 ^
```

## Project structure

```text
ClassLang/
├── compiler/          the tokenizer, the parser, the syntax tree and the error handler
├── dashboard/         the Streamlit dashboard
├── samples/           nine correct ClassLang programs
├── tests/             the unit tests
├── main.py            runs the compiler in the terminal
├── broken.txt         a program with mistakes, to show the error messages
├── requirements.txt   the packages for the dashboard
└── SPEC.md            the full language specification
```

## Getting started (Windows)

You need Python 3.12 or newer. Run these commands from the project folder.

Install the packages for the dashboard. The compiler itself only needs Python.

```powershell
python -m pip install -r requirements.txt
```

Show the tokens, syntax tree and errors of one program:

```powershell
python main.py samples/01_hello.txt
```

Show one summary line for every sample:

```powershell
python main.py --all
```

Start the dashboard, which opens at http://localhost:8501:

```powershell
python -m streamlit run dashboard/app.py
```

Run the tests:

```powershell
python -m unittest discover tests
```

## Sample programs

| File | What it shows |
| --- | --- |
| `01_hello.txt` | input with `ask`, joining text with `&`, and printing in uppercase with `announce!` |
| `02_temperature.txt` | functions with inputs, nested calls and `decimal` maths |
| `03_largest.txt` | a list, a `roll` loop, and the built-in functions `length` and `topper` |
| `04_result_card.txt` | a `rule` constant, `test` / `retest` / `otherwise`, `grade` and `report` |
| `05_even_odd.txt` | a `roll` loop with a condition and the remainder operator `%%` |
| `06_day_of_week.txt` | a `quiz` with options, and a `revise` loop |
| `07_sum.txt` | a `study` loop that adds the numbers 1 to 5 |
| `08_class_list.txt` | adding to a list with `admit`, and a `homework ... study` loop |
| `09_countdown.txt` | `roll` counting down and in steps, `promote` and `round` |
| `10_factorial.txt` | a recursive function: `factorial` calls itself, and `lecture` calls it |

## Testing

| File | Tests | What they cover |
| --- | --- | --- |
| `tests/test_lexer.py` | 34 | token types, longest match, comments, text, positions and tokenizer errors |
| `tests/test_dfa.py` | 20 | the tokenizer DFA: token paths, DEAD on errors, traces of every sample and the prefix trie |
| `tests/test_parser.py` | 51 | precedence, expressions, statements, syntax errors and going on after an error |
| `tests/test_errors.py` | 2 | the `^` under the right column, and the order of the messages |
| `tests/test_grammar.py` | 19 | left recursion, left factoring, FIRST and FOLLOW sets |
| `tests/test_ll1.py` | 11 | the LL(1) table, the stack parser and its errors |
| `tests/test_lr.py` | 27 | LR(0), SLR(1), CLR(1) and LALR(1) tables, conflicts and the shift-reduce parser |
| `tests/test_op_precedence.py` | 14 | operator precedence relations, precedence functions and the stack method |
| `tests/test_sample_grammar.py` | 7 | the grammar of each of the 10 samples: only rules of the complete grammar, the first line where each production was used, and the recursive descent steps run on it |
| `tests/test_sdd.py` | 10 | the SDD examples of the notes (3 * 5 + 4 = 19, 101.101 = 5.625), annotated trees of a program and the S- / L-attributed checker |
| `tests/test_symbol_table.py` | 14 | the chained symbol tables: lookup through parents, scopes, entries and used lines |
| `tests/test_semantic.py` | 68 | every semantic error and warning, return paths, empty variables, types on expressions, SDD and 500 changed programs |
| `tests/test_phase_tables.py` | 18 | the symbol table after each phase (name and line, then type and kind, then scope), each error only in its own phase, the Code cell (wrong part marked, comment left out), and an error type and a hint for every message |
| **Total** | **295** | |

The tests also check that all ten samples pass every phase without errors.

## Team

- Alishba Khan (50553), GitHub: Alishbakhan-ui
- Aqsa Khushi (49942)

**Course:** Compiler Construction, BSCS 8th semester, Riphah International University, Lahore
