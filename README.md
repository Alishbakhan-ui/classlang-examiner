# ClassLang Examiner

A compiler for ClassLang, a classroom-themed programming language inspired by C++, built in Python for the Compiler Construction course at Riphah International University.

*Screenshot coming soon*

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

| # | Phase | What it does | Status |
| --- | --- | --- | --- |
| 1 | Tokenizer | Splits the source code into tokens | Done |
| 2 | Syntax Analyzer | Checks the grammar and builds the syntax tree | Done |
| 3 | Semantic Analyzer | Will check the meaning, such as types and undeclared names | Planned |
| 4 | Intermediate Code | Will turn the tree into simple steps | Planned |
| 5 | Optimizer | Will make the intermediate code shorter and faster | Planned |
| 6 | Target Code | Will produce Python code that can be run | Planned |

ClassLang programs can be checked, but not run yet. Running them needs the later phases.

All phases share one error handler (`compiler/errors.py`). It collects the errors, so one run can show several mistakes. A shared symbol table, which will store the declared names and their types, is planned with the semantic analyzer.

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

## Testing

There are 87 unit tests, and all of them pass.

| File | Tests | What they cover |
| --- | --- | --- |
| `tests/test_lexer.py` | 34 | token types, longest match, comments, text, positions and tokenizer errors |
| `tests/test_parser.py` | 51 | precedence, expressions, statements, syntax errors and going on after an error |
| `tests/test_errors.py` | 2 | the `^` under the right column, and the order of the messages |

The tests also check that all nine samples pass the tokenizer and the parser without errors.

## Roadmap

- ✅ Project setup
- ✅ Tokenizer
- ✅ Parser
- ✅ Dashboard
- ⬜ Semantic analyzer
- ⬜ Intermediate code
- ⬜ Optimizer
- ⬜ Target code
- ⬜ Final dashboard
- ⬜ More sample programs

## Team

- Alishba Khan (50553), GitHub: Alishbakhan-ui
- Aqsa Khushi (49942)

**Course:** Compiler Construction, BSCS 8th semester, Riphah International University, Lahore
