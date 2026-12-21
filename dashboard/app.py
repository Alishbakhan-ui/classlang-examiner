"""
app.py - the ClassLang dashboard.

Start it from the ClassLang folder:
    python -m streamlit run dashboard/app.py

Streamlit runs this file from top to bottom after every click. What must be
remembered between two runs (the code in the editor and the last result) is
kept in st.session_state. The compiler itself is not changed here: this file
only calls the phases and shows what they return.
"""

import contextlib   # to catch what print_tree prints
import io           # a text buffer that print can write into
import sys
from collections import Counter
from html import escape           # makes < > & safe to show inside HTML
from pathlib import Path

import streamlit as st

# The compiler package is one folder up, so add that folder to the places
# where Python looks for imports. This must come before the imports below.
PROJECT_FOLDER = Path(__file__).resolve().parent.parent
if str(PROJECT_FOLDER) not in sys.path:
    sys.path.insert(0, str(PROJECT_FOLDER))

from compiler.ast_nodes import (
    Ask, BinaryOp, Call, Function, Group, IncDec, Index, Literal, Name, Param,
    Program, UnaryOp, print_tree,
)
from compiler.errors import ErrorHandler
from compiler.lexer import Lexer
from compiler.parser import Parser

# The editor with line numbers is an extra package (see requirements.txt).
# Without it the app still works, with a plain text box as the editor.
try:
    from streamlit_ace import st_ace
except Exception:          # not installed, or it does not fit this Streamlit
    st_ace = None

EDITOR_HEIGHT = 380        # in pixels, the same for both editors

# The six phases: the name on the card, and the class that does the work.
# None means that the phase is not built yet.
PHASES = [
    ("Tokenizer", Lexer),
    ("Syntax", Parser),
    ("Semantic", None),
    ("Intermediate Code", None),
    ("Optimizer", None),
    ("Target Code", None),
]

# Token type -> the CSS class that gives its colour (see CSS below).
# Types that are not listed here are operators.
TOKEN_CLASSES = {
    "KEYWORD": "t-keyword", "TYPE": "t-type", "IDENTIFIER": "t-name",
    "NUMBER": "t-number", "TEXT": "t-text",
    "SEPARATOR": "t-delimiter", "BRACKET": "t-delimiter", "END": "t-delimiter",
    "EOF": "t-delimiter",
}

# The kinds of nodes in the parse tree: name in the legend, fill, border.
# The hues are those of the token colours: violet, teal and green.
NODE_KINDS = {
    "program":    ("Program parts", "#131d31", "#5b6f8f"),
    "statement":  ("Statements",    "#382d58", "#9079d8"),
    "expression": ("Expressions",   "#0c3b35", "#29a395"),
    "literal":    ("Literals",      "#2b5038", "#6ecf91"),
    "name":       ("Names",         "#30405a", "#839ab9"),
}


# ---------------------------------------------------------------------------
# 1. Colours and styles
# ---------------------------------------------------------------------------
# All colours are named once in :root and used by name below. The accents are
# teal, green and violet; the token colours are lighter or darker shades of
# them with the same hue. Red is only for errors and amber only for warnings.
CSS = """
<style>
:root {
    --page: #0b1220;      --surface: #131d31;   --border: #2a3a56;   --console: #060a13;
    --text: #e2e8f0;      --muted: #9fb0c8;
    --teal: hsl(173 80% 40%);    --teal-soft: hsl(173 60% 62%);  --teal-pale: hsl(173 70% 84%);
    --green: hsl(142 55% 58%);   --green-soft: hsl(142 60% 76%);
    --violet: hsl(255 85% 78%);  --violet-pale: hsl(255 85% 91%);
    --red: hsl(0 90% 76%);       --red-bg: hsl(0 45% 14%);
    --amber: hsl(43 95% 62%);    --amber-bg: hsl(43 50% 12%);
    --green-bg: hsl(142 40% 11%);
    --radius: 10px;
    --mono: "Source Code Pro", Consolas, "Courier New", monospace;
}

/* Page: less empty space at the top, and not too wide on big screens */
.block-container { max-width: 1440px; padding: 2rem 2rem 3rem; }
[data-testid="stHeader"] { background: transparent; }

/* Header */
.head h1 { font-size: 1.75rem; font-weight: 700; margin: 0; padding: 0; }
.head p  { color: var(--muted); margin: 0.25rem 0 0; }

/* Phase cards: 6 in a row, then 3, then 2 on narrow screens */
.phases { display: grid; gap: 0.75rem; grid-template-columns: repeat(6, minmax(0, 1fr)); }
.phase  { background: var(--surface); border: 1px solid var(--border);
          border-radius: var(--radius); padding: 0.75rem 1rem; }
.phase .name   { font-weight: 600; font-size: 0.95rem; }
.phase .status { font-size: 0.85rem; margin-top: 0.25rem; color: var(--muted); }
.phase.passed .status { color: var(--green); }
.phase.errors .status { color: var(--red); }
.phase.soon { background: transparent; border-style: dashed; }
.phase.soon .name { color: var(--muted); font-weight: 400; }
@media (max-width: 1000px) { .phases { grid-template-columns: repeat(3, minmax(0, 1fr)); } }
@media (max-width: 560px)  { .phases { grid-template-columns: repeat(2, minmax(0, 1fr)); }
                             .block-container { padding: 2rem 1rem; } }

/* Result bar and the other one-line messages */
.bar { background: var(--surface); border: 1px solid var(--border);
       border-radius: var(--radius); padding: 0.625rem 1rem; color: var(--muted); }
.bar.ok  { background: var(--green-bg); border-color: var(--green); color: var(--green); }
.bar.bad { background: var(--red-bg);   border-color: var(--red);   color: var(--red); }

/* The big number of tokens, and next to it a chip for every type */
.counts { display: flex; flex-wrap: wrap; align-items: center; gap: 0.75rem 1.5rem;
          margin-bottom: 1rem; }
.total  { color: var(--muted); font-size: 0.85rem; white-space: nowrap; }
.total b { display: block; color: var(--text); font-size: 1.75rem; font-weight: 700;
           line-height: 1.2; }
.chips  { display: flex; flex-wrap: wrap; gap: 0.5rem; flex: 1 1 16rem; }
.chip   { background: var(--surface); border: 1px solid var(--border); border-radius: 999px;
          padding: 0.125rem 0.75rem; font-size: 0.85rem; white-space: nowrap; }
.chip b { color: var(--text); font-weight: 600; margin-left: 0.25rem; }

/* Console: looks like a terminal. Long messages go on to the next line, but
   a line of code never does, so that the ^ stays under the mistake. */
.console { background: var(--console); border: 1px solid var(--border);
           border-radius: var(--radius); overflow: hidden; }
.console .title { background: var(--surface); border-bottom: 1px solid var(--border);
                  color: var(--muted); font-size: 0.85rem; font-weight: 600;
                  padding: 0.375rem 1rem; }
.console .screen { max-height: 360px; overflow: auto; padding: 0.75rem 1rem;
                   font-family: var(--mono); font-size: 0.85rem; line-height: 1.5; }
.console .line { white-space: pre-wrap; overflow-wrap: anywhere; }
.console .code { white-space: pre; margin-bottom: 1rem; }
.console .dim  { color: var(--muted); }
.console .good { color: var(--green); }
.console .error   { color: var(--red); }
.console .warning { color: var(--amber); }

/* What the colours in the parse tree mean */
.legend { display: flex; flex-wrap: wrap; gap: 0.25rem 1rem; color: var(--muted);
          font-size: 0.85rem; }
.legend i { display: inline-block; width: 0.75rem; height: 0.75rem; margin-right: 0.375rem;
            border: 1px solid; border-radius: 3px; vertical-align: -1px; }

/* Token table: scrolls inside its own box, the heading row stays visible */
.table-box { max-height: 560px; overflow: auto; border: 1px solid var(--border);
             border-radius: var(--radius); }
.tokens { width: 100%; border-collapse: collapse; font-family: var(--mono); font-size: 0.85rem; }
.tokens th { position: sticky; top: 0; background: var(--surface); color: var(--muted);
             font-weight: 600; text-align: left; }
.tokens th, .tokens td { padding: 0.375rem 0.75rem; border: 0;
                         border-bottom: 1px solid var(--border); }
.tokens .num { text-align: right; width: 1%; }
.tokens td.num { color: var(--muted); }
.tokens .value { white-space: pre; width: 70%; }
.t-keyword { color: var(--violet); }      .t-type   { color: var(--teal-pale); }
.t-name    { color: var(--text); }        .t-number { color: var(--violet-pale); }
.t-text    { color: var(--green-soft); }  .t-operator { color: var(--teal-soft); }
.t-delimiter { color: var(--muted); }

/* Errors (red) and warnings (amber) */
.issue { background: var(--red-bg); border: 1px solid var(--red);
         border-radius: var(--radius); padding: 0.75rem 1rem; margin-bottom: 0.75rem; }
.issue .where { color: var(--red); font-size: 0.85rem; font-weight: 600; }
.issue .what  { margin: 0.25rem 0 0.5rem; overflow-wrap: anywhere; }
.issue pre { margin: 0; padding: 0; background: none; border: 0; overflow-x: auto;
             color: var(--text); font-family: var(--mono); font-size: 0.85rem; line-height: 1.5; }
.issue.warning { background: var(--amber-bg); border-color: var(--amber); }
.issue.warning .where { color: var(--amber); }

/* Empty tabs and tabs for the steps to come */
.empty { border: 1px dashed var(--border); border-radius: var(--radius);
         padding: 2.5rem 1rem; text-align: center; color: var(--muted); }
.empty b { display: block; color: var(--text); font-weight: 600; margin-bottom: 0.25rem; }

/* Code and numbers: every digit equally wide, and a zero that is not an O */
.tokens, .issue pre, .console, .counts, textarea { font-variant-numeric: tabular-nums slashed-zero; }
[data-testid="stTextArea"] textarea { font-family: var(--mono); font-size: 0.875rem;
                                      line-height: 1.5; white-space: pre; overflow-x: auto; }
/* The editor with line numbers. Its blue theme is made softer to fit the page. */
.label { font-size: 0.875rem; }
.st-key-editor iframe { border: 1px solid var(--border); border-radius: var(--radius);
                        filter: saturate(0.5); }

/* Compile button: big, with dark text because white on teal is hard to read.
   Under the mouse it gets lighter: a darker teal would hide the dark text. */
[data-testid="stButton"] button { min-height: 3rem; white-space: nowrap; }
[data-testid="stButton"] button p { font-size: 1.05rem; font-weight: 700; color: var(--page); }
[data-testid="stButton"] button:is(:hover, :active, :focus-visible) {
    background: var(--teal-soft); border-color: var(--teal-soft); }

/* Graphs: always at full size, so the text stays readable. A graph that is
   wider than its column scrolls inside its own box. */
[data-testid="stGraphVizChart"] { overflow-x: auto; padding-bottom: 0.5rem; }
[data-testid="stGraphVizChart"] svg { max-width: none; pointer-events: none;
                                      display: block; margin: 0 auto; }
[data-testid="stGraphVizChart"], .screen { scrollbar-width: thin;
                                           scrollbar-color: var(--muted) var(--surface); }
/* The parse tree on "Actual size": a wide tree opens at its middle, where the
   Program node is, and not at the far left. For that an empty box is laid over
   the middle of the tree, and the browser starts there. (Not every browser
   knows this rule. The others start at the left.)
   :not([height]) means: not in fullscreen, where Streamlit sets the size. */
.st-key-tree-actual div:not([height]) > [data-testid="stGraphVizChart"] {
    display: grid; grid-template-columns: max-content; justify-content: safe center; }
.st-key-tree-actual div:not([height]) > [data-testid="stGraphVizChart"]::before {
    content: ""; width: min(300px, 100%); justify-self: center;
    scroll-initial-target: nearest; }
.st-key-tree-actual div:not([height]) > [data-testid="stGraphVizChart"] > *,
.st-key-tree-actual div:not([height]) > [data-testid="stGraphVizChart"]::before { grid-area: 1 / 1; }
/* The parse tree on "Fit to screen": small enough to be seen in one piece */
.st-key-tree-fit div:not([height]) > [data-testid="stGraphVizChart"] svg {
    max-width: 100%; height: auto; max-height: 70vh; max-height: 70svh; }
[data-testid="stCaptionContainer"] { color: var(--muted); opacity: 1; }

/* A clear ring around whatever the keyboard is on. The :has() lines are for
   the dropdown and the editor, where the ring goes around the whole box. */
button:focus-visible, summary:focus-visible, a:focus-visible,
.table-box:focus-visible, .screen:focus-visible, iframe:focus,
[data-testid="stGraphVizChart"]:focus-visible,
[data-testid="stTextAreaRootElement"]:has(:focus-visible),
[data-testid="stSelectbox"] div:has(> input:focus-visible) {
    outline: 2px solid var(--teal-pale) !important; outline-offset: 2px; }
[data-testid="stGraphVizChart"]:focus-visible, .screen:focus-visible {
    outline-offset: -2px; }                 /* inside, or it would be cut off */
/* The row of tabs cuts off everything outside it, so a tab gets its ring from a
   frame that fits inside the row. The 4px make room for it on the left. */
[role="tab"]:focus-visible { outline: none; box-shadow: none !important; }
[role="tab"]:focus-visible::before { content: ""; position: absolute; inset: 4px -4px 6px;
    border: 2px solid var(--teal-pale); border-radius: 4px; }
[role="tablist"] { padding-left: 4px; margin-left: -4px; }
[role="tablist"]::after { margin-left: 4px; }

@media (prefers-reduced-motion: reduce) {
    * { animation: none !important; transition: none !important; } }
</style>
"""

# The look of both graphs. The colours are the same as in the CSS above, but
# Graphviz cannot read CSS names, so they are written out.
GRAPH_STYLE = """
    bgcolor="transparent";
    node [fontname="Helvetica", fontsize=10, fontcolor="#e2e8f0", color="#2a3a56",
          fillcolor="#131d31", style="filled,rounded", shape=box, height=0.3];
    edge [fontname="Helvetica", fontsize=9, fontcolor="#9fb0c8", color="#5b6f8f",
          arrowsize=0.6];
"""

# The parse tree: from top to bottom, with straight lines from the bottom of a
# node to the top of its children, and no arrows. ordering=out keeps the
# children in the order of the program.
TREE_STYLE = GRAPH_STYLE + """
    rankdir=TB; splines=line; ordering=out; nodesep=0.2; ranksep=0.45;
    edge [arrowhead=none, tailport=s, headport=n];
"""

# The tokenizer DFA, as DOT text. Double circles are accepting states.
DFA_DOT = "digraph dfa {" + GRAPH_STYLE + """
    rankdir=LR; nodesep=0.2; ranksep=0.3;      // LR = from left to right
    node [shape=circle, style=filled, width=0.9, fixedsize=true, fontsize=9];
    begin [shape=point, width=0.12, color="#9fb0c8", fillcolor="#9fb0c8"];
    START; NAME [label="IN NAME"]; NUM [label="IN\\nNUMBER"];
    POINT [label="AFTER\\nPOINT"]; TEXT [label="IN TEXT"];
    QUESTION [label="AFTER ?"]; PLUS [label="AFTER +"];
    COLON [label="AFTER :"]; EQUALS [label="AFTER ="];

    node [shape=doublecircle, color="#14b8a6", width=0.95];
    A_NAME [label="IDENTIFIER"]; A_NUM [label="NUMBER"]; A_TEXT [label="TEXT"];
    A_COMPARE [label="COMPARE"]; A_ARITH [label="ARITH"];
    A_INCDEC [label="INCDEC /\\nASSIGN"]; A_ASSIGN [label="ASSIGN"];
    A_SEPARATOR [label="SEPARATOR"]; A_ARROW [label="ARROW"];
    A_END [label="END"]; A_BRACKET [label="BRACKET /\\nJOIN"];

    begin -> START;
    START -> START [label="space orGAP\\ncommentGAP"];
    START -> NAME [label="letter or _"];
    NAME -> NAME [label="letter, digit or _"];
    NAME -> A_NAME [label="other"];
    START -> NUM [label="digit"];
    NUM -> NUM [label="digit"];
    NUM -> A_NUM [label="other"];
    NUM -> POINT [label="."];
    POINT -> POINT [label="digit"];
    POINT -> A_NUM [label="other"];
    START -> TEXT [label="`"];
    TEXT -> TEXT [label="not ` or new line"];
    TEXT -> A_TEXT [label="`"];
    START -> QUESTION [label="?"];
    QUESTION -> A_COMPARE [label="=  !  <  >  <=  >="];
    START -> PLUS [label="+"];
    PLUS -> A_ARITH [label="+"];
    A_ARITH -> A_INCDEC [label="+ or ="];
    START -> COLON [label=":"];
    COLON -> A_ASSIGN [label="="];
    COLON -> A_SEPARATOR [label="other"];
    START -> EQUALS [label="="];
    EQUALS -> A_ARROW [label=">"];
    START -> A_END [label="$"];
    START -> A_BRACKET [label="[ ] < > ( ) &"];
}""".replace("GAP", "&#160;" * 16)   # spaces that push that label off the arrows


# ---------------------------------------------------------------------------
# 2. Loading a file and compiling
# ---------------------------------------------------------------------------
def find_programs():
    """All the programs for the dropdown: file name -> path."""
    files = sorted((PROJECT_FOLDER / "samples").glob("*.txt"))
    broken = PROJECT_FOLDER / "broken.txt"
    if broken.exists():
        files.append(broken)
    return {file.name: file for file in files}


def load_program():
    """Put the chosen file in the editor and forget the old result."""
    path = find_programs()[st.session_state.program]
    # utf-8-sig also drops the invisible mark some Windows editors add
    st.session_state.source = path.read_text(encoding="utf-8-sig")
    st.session_state.result = None
    # Only for the editor with line numbers. It ignores new text once it is on
    # the page, so every program gets a new editor, with its own key.
    st.session_state.loaded = st.session_state.source
    st.session_state.editor_key = f"editor {st.session_state.get('loads', 0)}"
    st.session_state.loads = st.session_state.get("loads", 0) + 1


def code_editor():
    """The code box: with line numbers if streamlit-ace is installed."""
    if st_ace is None:
        st.text_area("Code", key="source", height=EDITOR_HEIGHT)
        return
    st.html('<div class="label">Code</div>')
    with st.container(key="editor"):
        # The editor adds 15 pixels below itself. auto_update sends the code
        # to Python while typing, so there is no extra "Apply" button.
        st.session_state.source = st_ace(
            value=st.session_state.loaded, key=st.session_state.editor_key,
            language="text", theme="cobalt", font_size=14, tab_size=4,
            height=EDITOR_HEIGHT - 15, auto_update=True)


def compile_source():
    """Run the phases on the code in the editor and remember the result."""
    # This runs before code_editor(), so the newest text of the editor with line
    # numbers is fetched here. None: nothing was typed, or it is not installed.
    typed = st.session_state.get(st.session_state.editor_key)
    if typed is not None:
        st.session_state.source = typed
    source = st.session_state.source
    errors = ErrorHandler(source)
    tokens = Lexer(errors).run(source)
    tree = Parser(errors).run(tokens)      # parse even after lexical errors
    st.session_state.result = {
        "source": source, "tokens": tokens, "tree": tree, "errors": errors}


# ---------------------------------------------------------------------------
# 3. Small builders: each returns HTML or DOT text
# ---------------------------------------------------------------------------
def plural(count, word):
    """1 error, 2 errors"""
    return f"{count} {word}" if count == 1 else f"{count} {word}s"


def phase_cards(result):
    """The row of six cards with the status of every phase."""
    cards = ""
    for name, phase in PHASES:
        if phase is None:
            css_class, status = "soon", "Coming soon"
        elif result is None:
            css_class, status = "waiting", "Not run yet"
        else:
            # count the errors that this phase reported
            count = sum(e.phase == phase.name for e in result["errors"].errors)
            if count == 0:
                css_class, status = "passed", "Passed"
            else:
                css_class, status = "errors", plural(count, "error")
        cards += (f'<div class="phase {css_class}"><div class="name">{name}</div>'
                  f'<div class="status">{status}</div></div>')
    return f'<div class="phases">{cards}</div>'


def result_bar(result):
    """The one-line result at the top of the right column."""
    if result is None:
        return '<div class="bar" role="status">Press Compile to check the program.</div>'
    if st.session_state.source != result["source"]:
        return ('<div class="bar" role="status">The code has changed. '
                'Press Compile to update the results below.</div>')
    count = len(result["errors"].errors)
    css_class = "bad" if count else "ok"
    return (f'<div class="bar {css_class}" role="status">Compiled: '
            f'{plural(len(result["tokens"]), "token")}, {plural(count, "error")}</div>')


def empty_box(title, text):
    """A quiet box for a tab that has nothing to show yet."""
    return f'<div class="empty"><b>{title}</b>{text}</div>'


def token_class(type_name):
    """The CSS class of a token type. What is not in the list is an operator."""
    return TOKEN_CLASSES.get(type_name, "t-operator")


def token_counts(tokens):
    """The total as a big number, and a chip for each type, the most common first."""
    counts = Counter(token.type.value for token in tokens)
    chips = "".join(f'<span class="chip {token_class(name)}">{name} <b>{count}</b></span>'
                    for name, count in counts.most_common())
    return (f'<div class="counts"><div class="total"><b>{plural(len(tokens), "token")}</b>'
            f'including EOF</div><div class="chips">{chips}</div></div>')


def token_table(tokens):
    """The table No | Line | Col | Type | Value."""
    rows = ""
    for number, token in enumerate(tokens, start=1):
        name = token.type.value
        rows += (f'<tr><td class="num">{number}</td><td class="num">{token.line}</td>'
                 f'<td class="num">{token.col}</td>'
                 f'<td class="{token_class(name)}">{name}</td>'
                 f'<td class="value">{escape(token.value)}</td></tr>')
    # tabindex lets the keyboard reach the box, to scroll it with the arrows
    return ('<div class="table-box" tabindex="0"><table class="tokens"><thead><tr>'
            '<th class="num">No</th><th class="num">Line</th><th class="num">Col</th>'
            f'<th>Type</th><th>Value</th></tr></thead><tbody>{rows}</tbody></table></div>')


def console(result):
    """The terminal under the editor. It shows the same text as main.py."""
    if result is None:
        lines = '<div class="line dim">Press Compile to check your program.</div>'
    else:
        errors = result["errors"]
        lines = ""
        for message in errors.sorted_messages():
            kind = "warning" if message.is_warning else "error"
            # the message is on the first line, the code and the ^ come after it
            first, *code = errors.format_message(message).split("\n")
            lines += (f'<div class="line {kind}">{escape(first)}</div>'
                      f'<div class="code">{escape(chr(10).join(code))}</div>')
        if errors.has_errors():
            lines += f'<div class="line error">{errors.summary()}</div>'
        else:
            tokens = plural(len(result["tokens"]), "token")
            lines += f'<div class="line good">✓ Compiled successfully: {tokens}, 0 errors</div>'
            # STEP 7: add the output of the running program to `lines` here.
    return ('<div class="console"><div class="title">Console</div>'
            '<div class="screen" role="log" aria-label="Console" tabindex="0">'
            f'{lines}</div></div>')


def issue_box(errors, message):
    """One error (red) or warning (amber) with its line of code and the ^."""
    kind = "Warning" if message.is_warning else "Error"
    # format_message gives the message on the first line and the code after it.
    code = "\n".join(errors.format_message(message).split("\n")[1:])
    return (f'<div class="issue {kind.lower()}">'
            f'<div class="where">{kind} in {message.phase}, '
            f'line {message.line}, column {message.col}</div>'
            f'<div class="what">{escape(message.message)}</div>'
            f'<pre>{escape(code)}</pre></div>')


def tree_text(tree):
    """The text that print_tree prints, as a string."""
    buffer = io.StringIO()
    with contextlib.redirect_stdout(buffer):   # print writes into the buffer
        print_tree(tree)
    return buffer.getvalue()


def node_kind(node):
    """The kind of a node in the parse tree, which decides its colour."""
    if isinstance(node, (Program, Function, Param)):
        return "program"
    if isinstance(node, Literal):
        return "literal"
    if isinstance(node, Name):
        return "name"
    if isinstance(node, (BinaryOp, UnaryOp, IncDec, Index, Call, Ask)):
        return "expression"
    return "statement"                        # everything else


def tree_legend():
    """The line that explains the colours of the parse tree."""
    items = "".join(f'<span><i style="background:{fill}; border-color:{border}"></i>{name}</span>'
                    for name, fill, border in NODE_KINDS.values())
    return f'<div class="legend">{items}</div>'


def dot_text(text):
    """Text for a label. \\ " and & have a special meaning in DOT."""
    if len(text) > 24:                        # long text would make a huge box
        text = text[:23] + "…"
    return text.replace("\\", "\\\\").replace('"', '\\"').replace("&", "&amp;")


def tree_dot(tree):
    """The parse tree as DOT text, the language that Graphviz draws."""
    lines = []

    def add(node):
        """Add one node and everything below it. Returns its name in DOT."""
        name = f"n{len(lines)}"               # every node needs its own name
        # Two lines, "VarDecl" and "marks x", make a narrow box
        first, _, rest = node.label().partition(" ")
        label = dot_text(first) + ("\\n" + dot_text(rest) if rest else "")
        if isinstance(node, Group):           # Condition, Body: only text, no box
            look = 'shape=plaintext, style="", fontcolor="#9fb0c8"'
        else:
            _, fill, border = NODE_KINDS[node_kind(node)]
            look = f'fillcolor="{fill}", color="{border}"'
        lines.append(f'{name} [label="{label}", {look}];')
        for child in node.children():
            if child is not None:
                child_name = add(child)
                lines.append(f"{name} -> {child_name};")
        return name

    add(tree)
    return "digraph tree {" + TREE_STYLE + "\n".join(lines) + "}"


# ---------------------------------------------------------------------------
# 4. The page
# ---------------------------------------------------------------------------
st.set_page_config(page_title="ClassLang Examiner", layout="wide")
st.markdown(CSS, unsafe_allow_html=True)

programs = find_programs()
if "source" not in st.session_state:       # the very first run: load a file
    st.session_state.program = next(iter(programs))
    load_program()
result = st.session_state.result           # None until Compile is pressed

st.html('<div class="head"><h1>ClassLang Examiner</h1>'
        '<p>A compiler for ClassLang, the classroom language</p></div>')
st.html(phase_cards(result))

left, right = st.columns([2, 3], gap="medium")      # 40% and 60%

with left:
    # on_change and on_click run before the page is drawn again, so the cards
    # at the top already show the new result.
    st.selectbox("Program", list(programs), key="program", on_change=load_program)
    code_editor()
    st.button("Compile", type="primary", width="stretch", on_click=compile_source)
    st.html(console(result))

with right:
    st.html(result_bar(result))
    tabs = st.tabs(["Tokens", "Parse Tree", "Errors", "Symbol Table",
                    "Intermediate Code", "Optimizer", "Target Code", "DFA"])

    with tabs[0]:
        if result is None:
            st.html(empty_box("No tokens yet", "Press Compile to see them."))
        else:
            st.html(token_counts(result["tokens"]) + token_table(result["tokens"]))

    with tabs[1]:
        if result is None:
            st.html(empty_box("No parse tree yet", "Press Compile to see it."))
        else:
            size = st.segmented_control(
                "Tree size", ["Fit to screen", "Actual size"], default="Fit to screen",
                required=True, label_visibility="collapsed")
            st.html(tree_legend())
            # The CSS finds the tree by the key of its container
            with st.container(key="tree-fit" if size == "Fit to screen" else "tree-actual"):
                st.graphviz_chart(tree_dot(result["tree"]))
            with st.expander("Show the tree as text"):
                st.code(tree_text(result["tree"]), language=None)

    with tabs[2]:
        if result is None:
            st.html(empty_box("Not checked yet", "Press Compile to look for errors."))
        else:
            errors = result["errors"]
            messages = errors.sorted_messages()
            if messages:
                boxes = "".join(issue_box(errors, message) for message in messages)
                st.html(boxes + f'<div class="bar">{errors.summary()}</div>')
            else:
                st.html('<div class="bar ok">No errors</div>')

    # The phases that are not built yet
    for tab, name, step in [(tabs[3], "Symbol Table", 4), (tabs[4], "Intermediate Code", 5),
                            (tabs[5], "Optimizer", 6), (tabs[6], "Target Code", 7)]:
        with tab:
            st.html(empty_box(name, f"Coming in Step {step}"))

    with tabs[7]:
        st.graphviz_chart(DFA_DOT)
        st.caption("Double circles are accepting states. The + path is the same for "
                   "- * / % and ^, but only + and - have a third form (INCDEC). "
                   "\"Other\" means any other character, which is left for the next token. "
                   "A finished name becomes TYPE or KEYWORD if it is a reserved word.")
