# ClassLang — Final Language Specification

Dec 18, 2026 · @alishba

## Overview

ClassLang is a small programming language with a classroom theme. Its structure follows C++, while every keyword is a lowercase classroom word. Every table shows the C++ form beside the ClassLang form. A program runs from its main function, `marks lecture<>`.

```
marks lecture<> [
    text name := `Ali`$
    announce `Assalam o Alaikum, ` & name$
    answer 0$
]
```

## Reserved words

ClassLang has 36 reserved words, all lowercase. They cannot be used as variable or function names.

| Category | Keyword | C++ | Meaning |
| --- | --- | --- | --- |
| Program | `lecture` | `main` | the main function |
| Data types | `marks` | `int` | whole number |
| Data types | `decimal` | `float` | number with a point |
| Data types | `text` | `string` | words |
| Data types | `status` | `bool` | present or absent |
| Data types | `free` | `void` | function gives nothing back |
| Constants | `rule` | `const` | value can never change |
| Values | `present` | `true` | true |
| Values | `absent` | `false` | false |
| Values | `empty` | `NULL` | no value yet |
| Input/Output | `announce` | `cout <<` | print |
| Input/Output | `ask` | `cin >>` | read input |
| Input/Output | `newline` | `endl` | new line inside one announce |
| Conditionals | `test` | `if` | if |
| Conditionals | `retest` | `else if` | else if |
| Conditionals | `otherwise` | `else` | else |
| Conditionals | `quiz` | `switch` | switch |
| Conditionals | `option` | `case` | one case of a quiz |
| Conditionals | `others` | `default` | default case |
| Loops | `study` | `while` | repeat while true |
| Loops | `homework` | `do` | do-while |
| Loops | `roll` | `for` | counting loop |
| Loops | `from` | (none) | start of a roll |
| Loops | `to` | (none) | end of a roll |
| Loops | `by` | (none) | step of a roll |
| Loops | `revise` | (none) | repeat N times |
| Loops | `times` | (none) | used with revise |
| Loops | `break` | `break` | leave the loop |
| Loops | `skip` | `continue` | go to the next round |
| Change by one | `promote` | `i++;` | add 1 (own line only) |
| Change by one | `demote` | `i--;` | subtract 1 (own line only) |
| Functions | `answer` | `return` | give back a value |
| Logic | `and` | `&&` | both true |
| Logic | `or` | `\|\|` | one true |
| Logic | `not` | `!` | the opposite |
| Report | `report` | (none) | print all variables |

## Data and variables

### Data types

| Type | C++ | Holds | Example |
| --- | --- | --- | --- |
| `marks` | `int` | whole numbers: `3`, `85`, `--2` | `marks score := 85$` |
| `decimal` | `float` | numbers with a point; a whole number becomes `3.0` | `decimal pi := 3.14$` |
| `text` | `string` | anything between backticks except a backtick | ``text name := `Ali`$`` |
| `status` | `bool` | `present` or `absent` | `status passed := present$` |
| `free` | `void` | nothing; only as a function’s return type | `free greet<>` |

### Declaring variables

| What | C++ | ClassLang |
| --- | --- | --- |
| one variable | `int x = 3;` | `marks x := 3$` |
| several, same value | `int a = 3, b = 3;` | `marks a : b := 3$` |
| no value yet | `int x;` | `marks x$` (x is `empty`) |
| constant | `const int PASS = 50;` | `rule marks PASS := 50$` |
| change a value | `x = 10;` | `x := 10$` |

### Arrays and lists

A number inside `( )` makes a fixed-size array; empty `( )` makes a list that can grow. The index starts at 0, and every item must have the element type.

| What | C++ | ClassLang |
| --- | --- | --- |
| fixed array of 5 | `int s[5];` | `marks s(5)$` |
| list with values | `vector<int> s = {45, 88};` | `marks s() := (45 : 88)$` |
| empty list | `vector<int> s;` | `marks s()$` |
| read an item | `s[0]` | `s(0)` |
| change an item | `s[1] = 90;` | `s(1) := 90$` |
| add to the end of a list | `s.push_back(90);` | `admit<s : 90>$` |
| remove an item from a list | `s.erase(s.begin() + 1);` | `drop<s : 1>$` |
| number of items | `s.size()` | `length<s>` |

A fixed array cannot use `admit` or `drop`. An index below 0 or past the end is an error.

### How declarations are told apart

The parser reads the type, then the name, then the next symbol.

| After the name | It is | Example |
| --- | --- | --- |
| `<` | a function | `marks add<marks a : marks b> [ ]` |
| `(` | an array or list | `marks s() := (45 : 88)$` |
| `:=` or `$` | a variable | `marks x := 5$` |

### empty

`empty` means a variable has no value yet, like NULL in C++: the seat exists, but nobody is sitting in it. Using an empty variable in a calculation is an error.

```
marks score$                      @ declared, value is empty for now
score := ask `Marks?`$            @ now it has a value
text topper := empty$
test topper ?= empty [
    announce `No topper found yet`$
]
```

### Naming rules

| Rule | Allowed | Not allowed |
| --- | --- | --- |
| starts with a letter or `_` | `score`, `_total` | `2score` |
| then letters, digits or `_` only | `mark_1`, `topScore` | `my-mark` |
| upper and lower case are different | `Score` and `score` are two names |  |
| not a reserved word | `lesson` | `text`, `roll` |
| not a built-in function name | `myLength` | `length`, `grade` |

By habit, constants are written in capitals, like `PASS`.

### Scope

A name exists from where it is declared to the end of its `[ ]` block.

- A variable declared inside a block can be used only inside that block.
- A variable declared outside every function is global.
- Function inputs exist only inside their function.
- The `roll` counter is made automatically as `marks` and exists only inside its loop.
- A name cannot be declared again in an inner block while the outer one is in use.

## Operators

Every maths operator is written twice, every comparison starts with `?`, `:=` stores a value and `&` joins text. A single `+`, `-`, `*`, `/` or `=` is not a ClassLang symbol.

### Arithmetic

| Operator | Meaning | C++ | ClassLang | Result |
| --- | --- | --- | --- | --- |
| `++` | add | `3 + 4` | `3 ++ 4` | 7 |
| `--` | subtract | `9 - 4` | `9 -- 4` | 5 |
| `--` (in front) | negative number | `-5` | `--5` | −5 |
| `**` | multiply | `4 * 5` | `4 ** 5` | 20 |
| `//` | divide (always gives a decimal) | `7 / 2` | `7 // 2` | 3.5 |
| `%%` | remainder | `7 % 2` | `7 %% 2` | 1 |
| `^^` | power | `pow(2, 3)` | `2 ^^ 3` | 8 |

### Storing

| Operator | Meaning | C++ | ClassLang |
| --- | --- | --- | --- |
| `:=` | store a value | `x = 5;` | `x := 5$` |
| `++=` | add and store | `x += 5;` | `x ++= 5$` |
| `--=` | subtract and store | `x -= 5;` | `x --= 5$` |
| `**=` | multiply and store | `x *= 5;` | `x **= 5$` |
| `//=` | divide and store (x must be decimal) | `x /= 5;` | `x //= 5$` |
| `%%=` | remainder and store | `x %= 5;` | `x %%= 5$` |

### Increment and decrement

`+++` and `---` add or subtract 1 and can be written before the variable (prefix) or after it (postfix), anywhere in an expression. `promote` and `demote` do the same as a statement on their own line only. All four work only on `marks` or `decimal` variables.

| Form | C++ | ClassLang | What happens |
| --- | --- | --- | --- |
| prefix increment | `++i` | `+++i` | 1 is added first, then the new value is used |
| postfix increment | `i++` | `i+++` | the old value is used first, then 1 is added |
| prefix decrement | `--i` | `---i` | 1 is subtracted first, then the new value is used |
| postfix decrement | `i--` | `i---` | the old value is used first, then 1 is subtracted |
| promote | `i++;` (own line) | `promote i$` | adds 1, own line only |
| demote | `i--;` (own line) | `demote i$` | subtracts 1, own line only |

```
marks a := 5$
promote a$             @ a = 6
marks b := +++a$       @ a = 7, b = 7
marks c := a+++$       @ c = 7, a = 8
demote a$              @ a = 7
```

### Comparison

| Operator | Meaning | C++ | ClassLang |
| --- | --- | --- | --- |
| `?=` | equal | `a == b` | `a ?= b` |
| `?!` | not equal | `a != b` | `a ?! b` |
| `?<` | less than | `a < b` | `a ?< b` |
| `?>` | greater than | `a > b` | `a ?> b` |
| `?<=` | less or equal | `a <= b` | `a ?<= b` |
| `?>=` | greater or equal | `a >= b` | `a ?>= 50` |

### Logic and joining

| Operator | Meaning | C++ | ClassLang |
| --- | --- | --- | --- |
| `and` | both must be true | `a > 0 && a < 10` | `a ?> 0 and a ?< 10` |
| `or` | one must be true | `a == 1 \|\| a == 2` | `a ?= 1 or a ?= 2` |
| `not` | the opposite | `!passed` | `not passed` |
| `&` | join into text | `name + " scored " + to_string(score)` | ``name & ` scored ` & score`` |

`&` turns numbers and `status` values into text before joining. Text can be compared only with `?=` and `?!`.

### Precedence (highest first)

1. `< >` grouping and function calls, `( )` index
2. postfix `+++` `---`
3. `^^` power (right to left: `2 ^^ 3 ^^ 2` is `2 ^^ 9`)
4. prefix `+++` `---`, negative `--`
5. `**` `//` `%%`
6. `++` `--`
7. `?<` `?>` `?<=` `?>=`
8. `?=` `?!`
9. `not`
10. `and`
11. `or`
12. `&` join
13. `:=` `++=` `--=` `**=` `//=` `%%=`

```
marks c := 3 ++ 4 ** 5$        @ 23 (multiply first)
marks d := <3 ++ 4> ** 5$      @ 35 (group first)
```

## Delimiters and comments

| Delimiter | Job | C++ | ClassLang example |
| --- | --- | --- | --- |
| `$` | end of statement | `;` | `announce x$` |
| `[ ]` | block: function body, test, loop, quiz option | `{ }` | `test x ?> 5 [ ... ]` |
| `< >` | function definition, call and grouping | `( )` | `add<3 : 4>`, `<a ++ b> ** 2` |
| `( )` | array or list: declaration, values and index | `[ ]` and `{ }` | `marks s() := (45 : 88)$`, `s(0)` |
| `` ` ` `` | text | `" "` | `` `Hello` `` |
| `:` | separator: names, inputs, list items, option values | `,` | `marks a : b := 3$` |
| `=>` | ends an option label in a quiz | `:` after `case` | ``option 1 => [ announce `Monday`$ ]`` |
| `@` | comment to the end of the line | `//` | `@ this is ignored` |
| `@@ ... @@` | comment over several lines | `/* ... */` | `@@ author: Alishba @@` |

ClassLang has no comma and no curly braces. Blocks need no `$` after the closing `]`. Text may contain `"`, `'`, `:`, `$` and brackets, but not a backtick, and it must start and end on the same line.

## Functions

A function is written as return type, name, inputs in `< >`, then the body in `[ ]`. Inputs are separated by `:` and each names its type. The value is given back with `answer`.

| Part | C++ | ClassLang |
| --- | --- | --- |
| define a function | `int add(int a, int b) { }` | `marks add<marks a : marks b> [ ]` |
| give back a value | `return a + b;` | `answer a ++ b$` |
| function with no return value | `void greet(string name) { }` | `free greet<text name> [ ]` |
| leave a function early | `return;` | `answer$` |
| call a function | `add(3, 4)` | `add<3 : 4>` |
| call with no inputs | `show()` | `show<>` |
| main function | `int main() { }` | `marks lecture<> [ ]` |

```
marks add<marks a : marks b> [
    answer a ++ b$
]

text remark<marks score> [
    test score ?>= 80 [ answer `Excellent`$ ]
    otherwise [ answer `Keep working`$ ]
]

free greet<text name> [
    announce `Hello ` & name$
]

marks lecture<> [
    announce add<3 : 4>$                  @ 7
    announce remark<85>$                  @ Excellent
    greet<`Ali`>$                         @ Hello Ali
    answer 0$
]
```

**Rules**

- A function must be written before it is called.
- The number and types of values in a call must match the definition.
- `answer` must give back a value of the return type; a `free` function uses `answer$` or no `answer` at all.
- Every program has exactly one `marks lecture<>`, where it starts running.
- `answer 0$` at the end of `lecture` is optional; if it is left out, the lecture gives back 0.
- Calls can be nested: `fToC<cToF<temp>>`.

## Conditionals

Every condition must give `present` or `absent`.

| Form | C++ | ClassLang |
| --- | --- | --- |
| if | `if (x > 0) { }` | `test x ?> 0 [ ]` |
| if-else | `if (x > 0) { } else { }` | `test x ?> 0 [ ] otherwise [ ]` |
| if, else if, else | `if (...) { } else if (...) { } else { }` | `test ... [ ] retest ... [ ] otherwise [ ]` |
| switch | `switch (day) { case 1: ... break; default: ... }` | `quiz day [ option 1 => [ ] others => [ ] ]` |

### test, retest, otherwise

```
test score ?>= 80 [
    announce `Grade A`$
] retest score ?>= 50 [
    announce `Pass`$
] otherwise [
    announce `Fail`$
]
```

`test` comes first; `retest` can repeat any number of times; `otherwise` is optional and comes last.

### quiz, option, others

```
quiz day [
    option 1     => [ announce `Monday`$ ]
    option 2     => [ announce `Tuesday`$ ]
    option 6 : 7 => [ announce `Weekend`$ ]
    others       => [ announce `Class day`$ ]
]
```

- A quiz can have any number of options.
- Every option’s statements go inside `[ ]`, even a single statement.
- Each option value must be a constant (a number or text); several values are separated by `:`.
- Only the matching option runs; there is no fall-through and no `break` is needed.
- `others` is optional, runs when no option matches, and comes last.

## Loops

| Loop | Think of it as | C++ | ClassLang | Runs |
| --- | --- | --- | --- | --- |
| `roll` | count from one number to another | `for (int i = 1; i <= 3; i++) { }` | `roll i from 1 to 3 [ ]` | i = 1, 2, 3 |
| `roll ... by` | count in steps, or count down | `for (int i = 10; i >= 1; i--) { }` | `roll i from 10 to 1 by --1 [ ]` | i = 10 down to 1 |
| `study` | check first, then repeat while true | `while (i <= 3) { }` | `study i ?<= 3 [ ]` | 0 or more times |
| `homework ... study` | do once first, then check | `do { } while (i <= 3);` | `homework [ ] study i ?<= 3$` | at least once |
| `revise` | repeat exactly N times | `for (int k = 0; k < 3; k++) { }` | `revise 3 times [ ]` | exactly 3 times |
| `break` | leave the loop now | `break;` | `break$` |  |
| `skip` | go to the next round | `continue;` | `skip$` |  |

### roll

```
roll i from 1 to 10 [ announce i$ ]          @ 1 2 3 ... 10
roll i from 0 to 10 by 2 [ announce i$ ]     @ 0 2 4 6 8 10
roll i from 10 to 1 by --1 [ announce i$ ]   @ 10 9 8 ... 1
```

- Both ends are included. The counter is made automatically as `marks` and exists only inside the loop.
- Without `by`, `roll` counts up by 1. If the start is already past the end, the loop runs 0 times.
- `by 0` is an error.

### study

```
marks i := 1$
study i ?<= 5 [
    announce i$
    promote i$
]
```

### homework ... study

The body runs once before the condition is checked. The `study` line after `]` ends with `$`.

```
marks i := 1$
homework [
    announce i$
    promote i$
] study i ?<= 5$
```

### revise

```
revise 3 times [
    announce `Study hard!`$
]
```

### break and skip

```
roll i from 1 to 10 [
    test i ?= 3 [ skip$ ]        @ skip 3
    test i ?= 7 [ break$ ]       @ stop at 7
    announce i$
]
@ prints 1 2 4 5 6
```

`break` and `skip` work only inside a loop.

## Built-ins

### Input and output words

These are reserved words written without `< >`. Each `announce` ends with a new line; several items in one `announce` are joined with `&`.

| Word | Meaning | C++ | ClassLang | Output |
| --- | --- | --- | --- | --- |
| `announce` | print | `cout << "Hi" << endl;` | ``announce `Hi`$`` | Hi |
| `announce!` | print in UPPERCASE | `toupper` on each letter | ``announce! `salam`$`` | SALAM |
| `announce~` | print in lowercase | `tolower` on each letter | ``announce~ `SALAM`$`` | salam |
| `newline` | new line inside one announce | `endl` | ``announce `A` & newline & `B`$`` | A, then B below |
| `ask` | read input, converted to the variable’s type | `cin >> n;` | ``marks n := ask `Marks?`$`` | waits for input |
| `report` | print every variable’s name, type and value | (none) | `report$` | a report card table |

```
text name := `Sara`$
marks score := 72$
status passed := score ?>= 50$
report$
@@
  output:
  name    | text   | Sara
  score   | marks  | 72
  passed  | status | present
@@
```

### Built-in functions

Called with `< >` like any function. Their names cannot be used as variable or function names.

| Function | Meaning | Gives back | C++ | ClassLang | Result |
| --- | --- | --- | --- | --- | --- |
| `length<x>` | length of text, array or list | marks | `s.size()` | ``length<`Ali`>`` | 3 |
| `admit<s : v>` | add an item to the end of a list | nothing | `s.push_back(v);` | `admit<scores : 90>$` | list grows by 1 |
| `drop<s : i>` | remove the item at index i | nothing | `s.erase(s.begin() + i);` | `drop<scores : 0>$` | list shrinks by 1 |
| `topper<s>` | largest value | item type | `*max_element(...)` | `topper<scores>` | largest item |
| `lowest<s>` | smallest value | item type | `*min_element(...)` | `lowest<scores>` | smallest item |
| `average<s>` | average value | decimal | sum divided by size | `average<scores>` | e.g. 66.7 |
| `grade<n>` | grade: A 80+, B 65+, C 50+, F below | text | (none) | `grade<72>` | B |
| `upper<t>` | text in UPPERCASE | text | `toupper` on each letter | ``upper<`ali`>`` | ALI |
| `lower<t>` | text in lowercase | text | `tolower` on each letter | ``lower<`ALI`>`` | ali |
| `abs<x>` | value without its minus sign | same as x | `abs(x)` | `abs<--7>` | 7 |
| `sqrt<x>` | square root | decimal | `sqrt(x)` | `sqrt<16>` | 4.0 |
| `round<x>` | nearest whole number | marks | `round(x)` | `round<3.6>` | 4 |
| `toMarks<x>` | convert to marks (drops the decimal part) | marks | `stoi(x)`, `(int)x` | ``toMarks<`42`>``, `toMarks<3.9>` | 42, 3 |
| `toDecimal<x>` | convert to decimal | decimal | `stof(x)` | ``toDecimal<`2.5`>`` | 2.5 |
| `toText<x>` | convert to text | text | `to_string(x)` | `toText<42>` | `42` as text |

## Semantic rules

The semantic analyzer checks the meaning of a program. It runs only when the tokenizer and the parser found no errors. These rules decide the cases that the sections above leave open.

### Names and scope

- A name cannot be declared again while a global, a function, a function input or a variable of an outer block with that name is in use. `marks total := 0$` outside every function and `marks total := 1$` inside `lecture` is an error.
- A `rule` gets its value where it is declared: `rule marks PASS$` is an error.

### Empty variables

- A variable declared with no value (`marks x$`) must get a value on every path before it is read. Read before any value is an error; given a value on some paths only (one branch, or only inside a loop) is the warning "`x` may still be empty here".
- A global declared with no value may still be empty inside a function: reading it before that function gives it a value is the warning "`x` may still be empty here".
- `x ?= empty` and `x ?! empty` do not read `x`, so they are allowed before `x` has a value.
- `text t := empty$` gives `t` a value: the value `empty`.
- `empty` cannot be used in maths: `x ++ empty` is an error.
- The body of `homework` always runs once, so a value given in it counts after the loop, unless the body has a `break` or `skip`.
- A block that ends with `answer`, `break` or `skip` is left out when the paths meet again: after `test c [ x := 1$ ] otherwise [ answer 0$ ]`, `x` has a value.

### Types

- `ask` takes the type of its variable only when it is the whole value of a declaration, an assignment or an `answer`: `marks n := ask$` reads marks. Anywhere else `ask` gives text, so `marks n := ask ++ 1$` is maths on text.
- Dividing by a constant 0 is an error for `//`, `%%`, `//=` and `%%=`: `x // 0`, `x %% <2 -- 2>`.
- `^^` with marks on both sides and a negative constant power is an error: "A negative power gives a decimal. Write the base as decimal, like `2.0 ^^ --1`".
- A negative power that is not a constant (`2 ^^ n` with `n` below 0) will be a runtime error.
- `topper`, `lowest` and `average` take only a list of numbers (text cannot be put in order).
- `toMarks` and `toDecimal` take a number or text, not `status`. `toText` takes any single value.

### Arrays and lists

- A fixed array needs at least 1 seat: `marks s(0)$` is an error. "An array needs at least 1 seat. Use a list like `marks s()$` for an empty one".
- The size of a fixed array is a whole number: `marks s(2.5)$` is an error.
- More starting values than the size is an error; fewer is allowed: `marks s(5) := (1 : 2)$`.
- A negative constant index is an error: `s(--1)`. An index that is not a constant is checked when the program runs.
- The items of an array are not checked for being empty: an array or list always counts as having a value.
- A whole array or list cannot be given a new value: `s := (1 : 2)$` is an error. Change one item: `s(0) := 1$`.
- Arrays and lists cannot be compared with `?=` or `?!`.
- `&` joins any value into text, a list too.

### Functions and answer

- A function that gives a value can be called on its own line; the value is thrown away: `add<1 : 2>$`.
- `lecture` may leave out `answer`, so it has no "answer on every path" check. `answer$` inside `lecture` is an error, because `lecture` gives marks.
- `answer` outside a function cannot be written: outside every function the grammar allows only declarations.

### Loops

- `from`, `to` and `by` of a `roll` must be marks, because the counter is marks: `roll i from 1.5 to 3` is an error.
- The number of a `revise` must be marks: `revise 2.5 times` is an error.

### Quiz

- The value of a `quiz` must be marks, decimal or text: a quiz on `status` is an error. "A quiz needs marks, decimal or text, but this is status".
- Every option value must fit the type of the quiz value. A decimal quiz accepts marks options.
- `option 1` and `option 1.0` are the same value, so using both is a duplicate.

### Warnings

- A name counts as used when it appears anywhere after its declaration, also when it is only given a value.
- `report$` uses every variable in scope.
- A `roll` counter is never warned as unused, and `lecture` is never warned as never called.
- A function that only calls itself counts as never called.
- The endless-loop warning is also given for `homework [ ... ] study present$`. An `answer` inside the loop counts as a way out, like `break`.
- "This line never runs" is given once per block, on the first line after an `answer`. Lines after `break` or `skip` get no warning.

## Tokens and grammar

### Token types

The tokenizer always takes the longest match. Comments and spaces never become tokens.

| Token type | Matches | Example |
| --- | --- | --- |
| TYPE | `marks` `decimal` `text` `status` `free` | `marks` |
| KEYWORD | every other reserved word, plus `announce!` and `announce~` | `test`, `roll` |
| IDENTIFIER | a name: letter or `_`, then letters, digits or `_` | `score` |
| NUMBER | digits, with an optional point and digits | `85`, `3.14` |
| TEXT | anything between two backticks | `` `Ali` `` |
| ARITH | `++` `--` `**` `//` `%%` `^^` | `++` |
| INCDEC | `+++` `---` | `+++` |
| ASSIGN | `:=` `++=` `--=` `**=` `//=` `%%=` | `:=` |
| COMPARE | `?=` `?!` `?<` `?>` `?<=` `?>=` | `?>=` |
| JOIN | `&` | `&` |
| ARROW | `=>` | `=>` |
| SEPARATOR | `:` | `:` |
| BRACKET | `[` `]` `<` `>` `(` `)` | `[` |
| END | `$` | `$` |
| EOF | end of the program |  |

### Tokenizer DFA

*Diagram: The tokenizer follows one path from the first character to one token (Tokenizer DFA · 10 paths from the first character)*

The `+` path is the same for `-`, `*`, `/`, `%` and `^`: one is an error, two make ARITH, and a third (or an `=`) makes INCDEC or ASSIGN. A number with no point goes straight from IN NUMBER to NUMBER.

### Grammar (EBNF)

`{ }` means repeat zero or more times, `[ ]` means optional and `|` means or.

```
program       = { declaration | function } main_function ;
main_function = "marks" "lecture" "<" ">" block ;
function      = ( type | "free" ) IDENT "<" [ param { ":" param } ] ">" block ;
param         = type IDENT ;
type          = "marks" | "decimal" | "text" | "status" ;
block         = "[" { statement } "]" ;

statement     = declaration | assignment | incdec | promote | if_stmt | quiz
              | while_loop | do_while | roll | revise | output | report
              | answer | "break" "$" | "skip" "$" | call "$" ;
declaration   = [ "rule" ] type IDENT ( variable_rest | array_rest ) ;
variable_rest = { ":" IDENT } [ ":=" expr ] "$" ;
array_rest    = "(" [ NUMBER ] ")" [ ":=" "(" [ expr { ":" expr } ] ")" ] "$" ;
assignment    = target ( ":=" | "++=" | "--=" | "**=" | "//=" | "%%=" ) expr "$" ;
target        = IDENT [ "(" expr ")" ] ;
incdec        = ( ( "+++" | "---" ) target | target ( "+++" | "---" ) ) "$" ;
promote       = ( "promote" | "demote" ) target "$" ;
if_stmt       = "test" expr block { "retest" expr block } [ "otherwise" block ] ;
quiz          = "quiz" expr "[" { option } [ "others" "=>" block ] "]" ;
option        = "option" literal { ":" literal } "=>" block ;
while_loop    = "study" expr block ;
do_while      = "homework" block "study" expr "$" ;
roll          = "roll" IDENT "from" expr "to" expr [ "by" expr ] block ;
revise        = "revise" expr "times" block ;
output        = ( "announce" | "announce!" | "announce~" ) expr "$" ;
report        = "report" "$" ;
answer        = "answer" [ expr ] "$" ;

expr          = or_expr { "&" or_expr } ;
or_expr       = and_expr { "or" and_expr } ;
and_expr      = not_expr { "and" not_expr } ;
not_expr      = "not" not_expr | equality ;
equality      = relation { ( "?=" | "?!" ) relation } ;
relation      = additive { ( "?<" | "?>" | "?<=" | "?>=" ) additive } ;
additive      = term { ( "++" | "--" ) term } ;
term          = unary { ( "**" | "//" | "%%" ) unary } ;
unary         = ( "--" | "+++" | "---" ) unary | power ;
power         = postfix [ "^^" unary ] ;
postfix       = primary [ "+++" | "---" ] ;
primary       = NUMBER | TEXT | "present" | "absent" | "empty" | "newline"
              | "ask" [ TEXT ] | call | target | "<" expr ">" ;
call          = IDENT "<" [ expr { ":" expr } ] ">" ;
literal       = [ "--" ] NUMBER | TEXT ;
```

## Sample programs

### 1. Hello class

```
marks lecture<> [
    text name := ask `Your name?`$
    announce `Welcome to class, ` & name$
    announce! `assalam o alaikum`$
    answer 0$
]
```

### 2. Celsius to Fahrenheit

```
decimal cToF<decimal c> [
    answer c ** 9 // 5 ++ 32$
]
decimal fToC<decimal f> [
    answer <f -- 32> ** 5 // 9$
]
marks lecture<> [
    decimal temp := ask `Temperature in C?`$
    announce `In F: ` & cToF<temp>$
    announce `Back to C: ` & fToC<cToF<temp>>$
    answer 0$
]
```

### 3. Find the largest mark

```
marks lecture<> [
    marks scores() := (45 : 88 : 67 : 92 : 71)$
    marks big := scores(0)$
    roll i from 1 to length<scores> -- 1 [
        test scores(i) ?> big [
            big := scores(i)$
        ]
    ]
    announce `Largest: ` & big$
    announce `Check with topper: ` & topper<scores>$
    answer 0$
]
```

### 4. Result card

```
marks lecture<> [
    rule marks PASS := 50$
    text name := ask `Student name?`$
    marks score := ask `Marks?`$
    status passed := score ?>= PASS$
    test score ?>= 80 [
        announce name & ` got an A`$
    ] retest passed [
        announce name & ` passed with grade ` & grade<score>$
    ] otherwise [
        announce name & ` failed`$
    ]
    report$
    answer 0$
]
```

### 5. Even or odd, 1 to 10

```
marks lecture<> [
    roll i from 1 to 10 [
        test i %% 2 ?= 0 [
            announce i & ` is even`$
        ] otherwise [
            announce i & ` is odd`$
        ]
    ]
    answer 0$
]
```

### 6. Day of the week

```
marks lecture<> [
    marks day := ask `Day number (1-3)?`$
    quiz day [
        option 1 => [ announce `Monday`$ ]
        option 2 => [ announce `Tuesday`$ ]
        option 3 => [ announce `Wednesday`$ ]
        others   => [ announce `Not a class day`$ ]
    ]
    revise 2 times [
        announce~ `SEE YOU TOMORROW`$
    ]
    answer 0$
]
```

### 7. Sum of 1 to 5

```
marks lecture<> [
    marks i := 1$
    marks total := 0$
    study i ?<= 5 [
        total ++= i$
        i+++$
    ]
    announce `Total: ` & total$
    answer 0$
]
```

### 8. Class list

```
marks lecture<> [
    marks scores() := (45 : 88)$
    admit<scores : 67>$
    marks i := 0$
    homework [
        announce scores(i)$
        i+++$
    ] study i ?< length<scores>$
    answer 0$
]
```

### 9. Countdown and attendance

```
marks lecture<> [
    roll i from 5 to 1 by --1 [
        announce i$
    ]
    announce `Class starts!`$
    marks attended := 0$
    roll r from 1 to 30 by 2 [
        promote attended$
    ]
    announce `Present: ` & attended$
    announce `Average rounded: ` & round<66.7>$
    answer 0$
]
```
