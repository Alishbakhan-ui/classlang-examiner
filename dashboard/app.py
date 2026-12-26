"""
app.py - the ClassLang dashboard, a small desktop-style tool for the compiler.

Start it by double-clicking run.bat, or from the ClassLang folder with:
    python -m streamlit run dashboard/app.py

Streamlit runs this file from top to bottom after every click. What must be
remembered between two runs (the code in the editor, the last result, the
theme) is kept in st.session_state. The compiler itself is not changed here:
this file only calls the phases and shows what they return.
"""

import contextlib   # to catch what print_tree prints
import inspect      # to read the source code of tokens.py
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

from compiler import tokens as token_file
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

EDITOR_HEIGHT = 360        # in pixels, the same for both editors
NEW_FILE = "untitled.txt"  # the name shown after a click on New

# The six phases: the name in the Explorer, and the class that does the work.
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

# The kinds of nodes in the parse tree: CSS class -> name in the legend.
NODE_KINDS = {
    "program": "Program parts", "statement": "Statements",
    "expression": "Expressions", "literal": "Literals", "name": "Names",
}

# What the operators of each token type are for (Reference tab).
OPERATOR_GROUPS = {
    "ARITH": "Maths", "INCDEC": "Add or subtract 1", "ASSIGN": "Store a value",
    "COMPARE": "Compare", "JOIN": "Join text", "ARROW": "Quiz option",
    "SEPARATOR": "Separate items", "BRACKET": "Brackets", "END": "End a statement",
}


# ---------------------------------------------------------------------------
# 1. Themes and styles
# ---------------------------------------------------------------------------
# A theme is only a list of colours with names. Everything below uses the
# names, so the panels, tables, console and graphs all change together.
# Red and amber are only for errors and warnings.
THEMES = {
    # White paper, dark ink, and the blue of the lines in a notebook
    "Notebook": """
        color-scheme: light;
        --page: #e9edf2;    --panel: #fdfdfb;   --bar: #eff1f4;    --border: #cfd6e0;
        --text: #1f2a3d;    --muted: #55617a;   --line: #dbe7f3;
        --accent: #2f69a6;  --accent-hover: #24558a; --on-accent: #ffffff; --accent-soft: #dfebf7;
        --red: #b3261e;     --red-bg: #fdf0ef;  --amber: #8a5a00;  --amber-bg: #fdf5e2;
        --green: #23743b;
        --keyword: #6a3fb0; --type: #0b6b72;    --number: #93348a; --string: #2b7440;
        --operator: #2f69a6;
        --n-program: #f1f3f6;    --l-program: #7a879d;
        --n-statement: #ece5f9;  --l-statement: #8a6bc8;
        --n-expression: #ddf0f1; --l-expression: #3f9096;
        --n-literal: #e2f2e3;    --l-literal: #559a5c;
        --n-name: #e3edf8;       --l-name: #6f95c2;
        --edge: #8290a6;
        --console: #1f2a3d;   --c-text: #eef2f8;  --c-muted: #b4c0d3; --c-green: #8fdca5;
        --c-red: #ffaaa3;     --c-amber: #f5c26b;
        --editor-blend: multiply;
    """,
    # A slate-green board, white chalk, and one piece of yellow chalk
    "Chalkboard": """
        color-scheme: dark;
        --page: #1b2926;    --panel: #22332f;   --bar: #2b3e39;    --border: #41564f;
        --text: #f1f3ea;    --muted: #b6c4bd;   --line: #2b3e39;
        --accent: #f0dc82;  --accent-hover: #f7eaab; --on-accent: #22332f; --accent-soft: #3a4b3f;
        --red: #ffa69e;     --red-bg: #42302d;  --amber: #ffb765;  --amber-bg: #41372a;
        --green: #93dca4;
        --keyword: #cdb9ff; --type: #8fe0d8;    --number: #f1b9e9; --string: #a9e3a6;
        --operator: #a5d2f7;
        --n-program: #2b3e39;    --l-program: #8ea69d;
        --n-statement: #443c5f;  --l-statement: #b5a0ea;
        --n-expression: #1f4e4e; --l-expression: #6cc3bd;
        --n-literal: #30553a;    --l-literal: #8bcb95;
        --n-name: #394c5e;       --l-name: #9ab7d0;
        --edge: #8ea69d;
        --console: #14201d;   --c-text: #f1f3ea;  --c-muted: #b6c4bd; --c-green: #93dca4;
        --c-red: #ffa69e;     --c-amber: #ffb765;
        --editor-blend: screen;
    """,
}

CSS = """
/* ----- The page: a toolbar, three columns of panels and a status bar ----- */
:root { --radius: 6px; --gap: 0.5rem; --small: 0.8125rem;
        --mono: "Source Code Pro", Consolas, "Courier New", monospace;
        /* the height that is left for the panels */
        --work: calc(100vh - 6.25rem); --work: calc(100svh - 6.25rem); }
.stApp, [data-testid="stFullScreenFrame"]:has(> div[height]) {
    background: var(--page); color: var(--text); }
[data-testid="stHeader"] { display: none; }
.block-container { max-width: none; padding: var(--gap) 0.75rem 1.75rem; }
.block-container > [data-testid="stVerticalBlock"] { gap: var(--gap); }
.stApp h1, .stApp h2 { font-family: inherit; margin: 0; padding: 0; color: inherit; }

/* Toolbar */
.st-key-toolbar { gap: var(--gap); min-height: 2.75rem; padding: 0.25rem 0.25rem 0.5rem;
                  border-bottom: 2px solid var(--accent); }
.brand { display: flex; align-items: center; gap: 0.625rem; margin-right: 1rem; }
.brand h1 { font-size: 1.125rem; font-weight: 700; white-space: nowrap; }
.brand i { font: 700 0.875rem var(--mono); background: var(--accent); color: var(--on-accent);
           border-radius: var(--radius); padding: 0.25rem 0.375rem; }
.st-key-toolbar > :last-child { margin-left: auto; }      /* the theme switch */

/* Panels: a thin border and a slim title bar with the name */
[class*="st-key-panel-"] { background: var(--panel); border: 1px solid var(--border);
                           border-radius: var(--radius); gap: 0; overflow: hidden; }
.bar { display: flex; align-items: center; justify-content: space-between; gap: 0.75rem;
       background: var(--bar); border-bottom: 1px solid var(--border);
       padding: 0 0.75rem; min-height: 2rem; font-size: var(--small); }
.bar h2 { font-size: var(--small); font-weight: 600; white-space: nowrap; }
.bar span { color: var(--muted); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }

/* The panels fill the window like in a desktop program. The Explorer, the
   Console and the Output take the space that is left, and scroll inside. */
.st-key-workspace [data-testid="stHorizontalBlock"] { gap: var(--gap); }
.st-key-workspace [data-testid="stColumn"] > [data-testid="stVerticalBlock"] {
    height: var(--work); min-height: 34rem; gap: var(--gap); }
.st-key-workspace [data-testid="stLayoutWrapper"]:has(> .st-key-panel-explorer),
.st-key-workspace [data-testid="stLayoutWrapper"]:has(> .st-key-panel-console),
.st-key-workspace [data-testid="stLayoutWrapper"]:has(> .st-key-panel-output) {
    flex: 1 1 0; min-height: 0; }
.st-key-panel-explorer, .st-key-panel-console, .st-key-panel-output { height: 100%; }

/* Explorer: files as a list. The open file has a bar on its left side. */
.st-key-files { gap: 0; padding: 0.375rem 0; overflow-y: auto; }
.folder { font-size: var(--small); color: var(--muted); padding: 0.125rem 0.75rem; }
.st-key-files button { justify-content: flex-start; min-height: 1.75rem; border: 0;
                       border-left: 3px solid transparent; border-radius: 0;
                       padding: 0 0.75rem 0 1.25rem; background: transparent; color: var(--text); }
.st-key-files button > div { justify-content: flex-start; }
.st-key-files button p { font-size: var(--small); overflow: hidden; text-overflow: ellipsis; }
.st-key-files button:hover { background: var(--accent-soft); color: var(--text); }
.st-key-files button[data-testid="stBaseButton-primary"] {
    background: var(--accent-soft); border-left-color: var(--accent); color: var(--text); }
.st-key-files button[data-testid="stBaseButton-primary"] p { font-weight: 600; }

/* Phases: a dot and a word for the status */
.phases { padding: 0.375rem 0.75rem; font-size: var(--small); }
.phase { display: flex; align-items: center; gap: 0.5rem; min-height: 1.625rem; }
.phase i { width: 0.625rem; height: 0.625rem; border-radius: 50%; flex: none;
           background: var(--muted); }
.phase span { margin-left: auto; color: var(--muted); white-space: nowrap; }
.phase.passed i { background: var(--green); }  .phase.passed span { color: var(--green); }
.phase.errors i { background: var(--red); }    .phase.errors span { color: var(--red); }
.phase.soon { color: var(--muted); }
.phase.soon i { background: transparent; border: 1px solid var(--muted); }

/* Editor. It lives in a frame that this CSS cannot reach, so it gets a white or
   a black theme, and the blending turns the white or black into our panel.
   The frame has an edge of 8 pixels around the editor, which is cut off here. */
.st-key-editor { background: var(--panel); height: var(--editor-height); overflow: hidden; }
.st-key-editor iframe { display: block; color-scheme: light; border: 0;
                        width: calc(100% + 18px); max-width: none; margin: -8px;
                        mix-blend-mode: var(--editor-blend); }
[data-testid="stTextAreaRootElement"] { background: transparent; border: 0; }
[data-testid="stTextArea"] textarea { font-family: var(--mono); font-size: 0.875rem;
    line-height: 1.5; white-space: pre; overflow-x: auto; color: var(--text);
    background: transparent; caret-color: var(--text); }

/* Console: looks like a terminal. Long messages go on to the next line, but
   a line of code never does, so that the ^ stays under the mistake. */
.st-key-panel-console { background: var(--console); }
.st-key-panel-console > :last-child { flex: 1 1 0; min-height: 0; }
.st-key-panel-console > :last-child [data-testid="stHtml"] { height: 100%; }
.screen { height: 100%; overflow: auto; padding: 0.75rem; color: var(--c-text);
          font-family: var(--mono); font-size: var(--small); line-height: 1.5; }
.screen .line { white-space: pre-wrap; overflow-wrap: anywhere; }
.screen .code { white-space: pre; margin-bottom: 1rem; }
.screen .dim  { color: var(--c-muted); }
.screen .good { color: var(--c-green); }
.screen .error   { color: var(--c-red); }
.screen .warning { color: var(--c-amber); }

/* Output: the tabs stay at the top, and what is below them scrolls */
.st-key-panel-output > :last-child, .st-key-panel-output [data-testid="stTabs"],
.st-key-panel-output [data-testid="stTabs"] > div { flex: 1 1 0; min-height: 0; height: 100%; }
.st-key-panel-output [data-testid="stTabs"] > div { display: flex; flex-direction: column; }
[role="tablist"] { flex: none; flex-wrap: wrap; gap: 0 1rem; padding: 0 0.75rem; }
[role="tablist"]::after { background: var(--border); }
[role="tab"] { height: 2rem; color: var(--muted); }
[role="tab"] p { font-size: var(--small); }
[role="tab"]:hover, [role="tab"][aria-selected="true"] { color: var(--accent); }
[role="tab"][aria-selected="true"] p { font-weight: 600; }
[role="tab"][data-selected] .react-aria-SelectionIndicator { background: var(--accent); }
[data-testid="stTabPanel"] { flex: 1 1 0; min-height: 0; overflow: auto; padding: 0.75rem; }
[data-testid="stTabPanel"] > [data-testid="stVerticalBlock"] { gap: 0.75rem; }

/* The big number of tokens, and next to it a chip for every type */
.counts { display: flex; flex-wrap: wrap; align-items: center; gap: 0.5rem 1.25rem; }
.total  { color: var(--muted); font-size: var(--small); white-space: nowrap; }
.total b { display: block; color: var(--text); font-size: 1.625rem; font-weight: 700;
           line-height: 1.2; }
.chips  { display: flex; flex-wrap: wrap; gap: 0.375rem; flex: 1 1 14rem; }
.chip   { background: var(--bar); border: 1px solid var(--border); border-radius: 999px;
          padding: 0 0.625rem; font-size: var(--small); white-space: nowrap; }
.chip b { color: var(--text); font-weight: 600; margin-left: 0.25rem; }

/* Tables: the heading row stays visible while the panel scrolls */
.grid { width: 100%; border-collapse: collapse; font-size: var(--small); }
.grid th { position: sticky; top: -0.75rem; background: var(--bar); color: var(--muted);
           font-weight: 600; text-align: left; }
.grid th, .grid td { padding: 0.3125rem 0.75rem; border: 0; border-bottom: 1px solid var(--border); }
.grid .num { text-align: right; width: 1%; }
.grid td.num { color: var(--muted); }
.grid .code { font-family: var(--mono); white-space: pre-wrap; }
.tokens .code { width: 70%; }
.count { color: var(--muted); font-size: var(--small); }
.t-keyword { color: var(--keyword); }  .t-type   { color: var(--type); }
.t-name    { color: var(--text); }     .t-number { color: var(--number); }
.t-text    { color: var(--string); }   .t-operator { color: var(--operator); }
.t-delimiter { color: var(--muted); }

/* Errors (red) and warnings (amber) */
.issue { background: var(--red-bg); border: 1px solid var(--red); border-radius: var(--radius);
         padding: 0.625rem 0.75rem; margin-bottom: 0.5rem; font-size: 0.875rem; }
.issue .where { color: var(--red); font-size: var(--small); font-weight: 600; }
.issue .what  { margin: 0.125rem 0 0.375rem; overflow-wrap: anywhere; }
.issue pre { margin: 0; padding: 0; background: none; border: 0; overflow-x: auto;
             color: var(--text); font-family: var(--mono); font-size: var(--small);
             line-height: 1.5; }
.issue.warning { background: var(--amber-bg); border-color: var(--amber); }
.issue.warning .where { color: var(--amber); }

/* Empty tabs: a piece of paper (or board) with faint writing lines */
.empty { border: 1px solid var(--border); border-radius: var(--radius); padding: 1.5rem 1rem;
         text-align: center; color: var(--muted); font-size: 0.875rem; line-height: 1.5rem;
         background: repeating-linear-gradient(transparent 0 calc(1.5rem - 1px),
                                               var(--line) calc(1.5rem - 1px) 1.5rem); }
.empty b { display: block; color: var(--text); font-weight: 600; }

/* Graphs. Graphviz only decides the places; all colours come from here. */
[data-testid="stGraphVizChart"] { overflow-x: auto; padding-bottom: 0.5rem; }
[data-testid="stGraphVizChart"] svg { max-width: none; pointer-events: none;
                                      display: block; margin: 0 auto; }
.node text { fill: var(--text); }
[class*="st-key-tree-"] { align-items: center; }
.edge text, .group text { fill: var(--muted); }
.edge path { stroke: var(--edge); }
.edge polygon { stroke: var(--edge); fill: var(--edge); }
.node.program path    { fill: var(--n-program);    stroke: var(--l-program); }
.node.statement path  { fill: var(--n-statement);  stroke: var(--l-statement); }
.node.expression path { fill: var(--n-expression); stroke: var(--l-expression); }
.node.literal path    { fill: var(--n-literal);    stroke: var(--l-literal); }
.node.name path       { fill: var(--n-name);       stroke: var(--l-name); }
.node.state ellipse   { fill: var(--n-program);    stroke: var(--l-program); }
.node.accept ellipse  { fill: var(--n-expression); stroke: var(--l-expression); }
.node.accept ellipse:last-of-type { fill: none; }       /* the outer circle */
.node.begin ellipse   { fill: var(--edge);         stroke: var(--edge); }

/* The DFA is as wide as the panel, but never so small that it cannot be read */
.st-key-dfa div:not([height]) > [data-testid="stGraphVizChart"] svg {
    width: 100%; min-width: 30rem; max-width: 46rem; height: auto; }

/* What the colours in the parse tree mean */
.legend { display: flex; flex-wrap: wrap; gap: 0.125rem 0.875rem; color: var(--muted);
          font-size: var(--small); }
.legend i { display: inline-block; width: 0.75rem; height: 0.75rem; margin-right: 0.375rem;
            border: 1px solid; border-radius: 3px; vertical-align: -1px; }
.legend .program    { background: var(--n-program);    border-color: var(--l-program); }
.legend .statement  { background: var(--n-statement);  border-color: var(--l-statement); }
.legend .expression { background: var(--n-expression); border-color: var(--l-expression); }
.legend .literal    { background: var(--n-literal);    border-color: var(--l-literal); }
.legend .name       { background: var(--n-name);       border-color: var(--l-name); }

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

/* Status bar: always at the bottom of the window */
.statusbar { position: fixed; inset: auto 0 0 0; z-index: 5; display: flex; flex-wrap: wrap;
             gap: 0 1.25rem; padding: 0.1875rem 1rem; background: var(--bar); color: var(--muted);
             border-top: 1px solid var(--border); font-size: var(--small); }
.statusbar b { color: var(--text); font-weight: 600; }
.statusbar .error { color: var(--red); }  .statusbar .warning { color: var(--amber); }
.statusbar :last-child { margin-left: auto; }

/* Streamlit's own buttons, inputs and boxes, in the colours of the theme */
.stApp button { white-space: nowrap; }
.stApp button p { font-size: 0.875rem; }
.st-key-toolbar button, [data-testid="stButtonGroup"] button { min-height: 2rem; padding: 0 0.75rem; }
[data-testid="stBaseButton-secondary"], [data-testid="stMenuButtonButton"],
[data-variant="segmented_control"], [data-testid="stBaseButton-elementToolbar"] {
    background: var(--panel); border-color: var(--border); color: var(--text); }
[data-testid="stBaseButton-secondary"]:is(:hover, :active),
[data-testid="stMenuButtonButton"]:is(:hover, :active, [aria-expanded="true"]),
[data-variant="segmented_control"]:is(:hover, :active, [data-selected="true"]) {
    background: var(--accent-soft) !important; border-color: var(--accent) !important;
    color: var(--text) !important; }
[data-variant="segmented_control"][data-selected="true"] p { font-weight: 600; }
[role="menu"] { background: var(--panel); border: 1px solid var(--border);
                border-radius: var(--radius); color: var(--text); outline: none; }
[role="menuitem"] { color: var(--text); font-size: 0.875rem; }
[role="menuitem"]:is(:hover, :focus, [data-focused="true"]) { background: var(--accent-soft); }
[data-testid="stBaseButton-primary"] {
    background: var(--accent); border-color: var(--accent); color: var(--on-accent); }
[data-testid="stBaseButton-primary"]:is(:hover, :active, :focus-visible) {
    background: var(--accent-hover); border-color: var(--accent-hover); color: var(--on-accent); }
[data-testid="stTextInputRootElement"] { background: var(--panel); border-color: var(--border); }
[data-testid="stTextInputRootElement"]:focus-within { border-color: var(--accent); }
[data-testid="stTextInputRootElement"] * { background: transparent; color: var(--text); }
[data-testid="stTextInputRootElement"] input::placeholder { color: var(--muted); opacity: 1; }
[data-testid="stExpander"] details { border-color: var(--border); background: transparent; }
[data-testid="stExpander"] summary:hover { color: var(--accent); }
[data-testid="stCode"] pre, [data-testid="stCode"] code { background: var(--bar); color: var(--text); }
[data-testid="stCaptionContainer"] { color: var(--muted); opacity: 1; }
[data-testid="stSkipToContent"] { background: var(--panel); color: var(--accent); }
[data-testid="stElementToolbarButtonContainer"] { background: var(--panel); }

/* Code and numbers: every digit equally wide, and a zero that is not an O */
.grid, .issue pre, .screen, .counts, .statusbar, textarea {
    font-variant-numeric: tabular-nums slashed-zero; }
[data-testid="stGraphVizChart"], [data-testid="stTabPanel"], .screen, .st-key-files {
    scrollbar-width: thin; scrollbar-color: var(--edge) transparent; }

/* A clear ring around whatever the keyboard is on. It is drawn on the inside
   where the outside would be cut off. */
button:focus-visible, summary:focus-visible, a:focus-visible,
[data-testid="stTextInputRootElement"]:has(:focus-visible) {
    outline: 2px solid var(--accent) !important; outline-offset: 2px; box-shadow: none !important; }
[data-testid="stTextAreaRootElement"]:has(:focus-visible),
.screen:focus-visible, [data-testid="stTabPanel"]:focus-visible, .st-key-files:focus-visible,
[data-testid="stGraphVizChart"]:focus-visible, .st-key-files button:focus-visible,
[role="tab"]:focus-visible {
    outline: 2px solid var(--accent) !important; outline-offset: -2px; box-shadow: none !important; }
.screen:focus-visible { outline-color: var(--c-text) !important; }

/* Narrow windows: the panels go below each other and the page scrolls */
@media (max-width: 1000px) {
    .st-key-workspace [data-testid="stHorizontalBlock"] { flex-wrap: wrap; }
    .st-key-workspace [data-testid="stColumn"] { flex: 1 1 100%; min-width: 100%; }
    .st-key-workspace [data-testid="stColumn"] > [data-testid="stVerticalBlock"] {
        height: auto; min-height: 0; }
    .st-key-workspace [data-testid="stLayoutWrapper"]:has(> [class*="st-key-panel-"]) {
        flex: none !important; }
    .st-key-workspace [class*="st-key-panel-"], .st-key-workspace [class*="st-key-panel-"] > *,
    .st-key-panel-output [data-testid="stTabs"], .st-key-panel-output [data-testid="stTabs"] > div,
    [data-testid="stTabPanel"] { flex: none !important; height: auto; }
    .screen { max-height: 22rem; }
    .grid th, .grid td { padding-inline: 0.5rem; }
    .block-container { padding-bottom: 3.5rem; }
    .st-key-toolbar > :last-child { margin-left: 0; } }

@media (prefers-reduced-motion: reduce) {
    * { animation: none !important; transition: none !important; } }
"""

# The look of both graphs. There are no colours here: every node has a class,
# and the CSS above gives the class its colours.
GRAPH_STYLE = """
    bgcolor="transparent";
    node [fontname="Helvetica", fontsize=10, style="filled,rounded", shape=box, height=0.3];
    edge [fontname="Helvetica", fontsize=9, arrowsize=0.6];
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
    node [class=state, shape=circle, style=filled, width=0.9, fixedsize=true, fontsize=9];
    begin [class=begin, shape=point, width=0.12];
    START; NAME [label="IN NAME"]; NUM [label="IN\\nNUMBER"];
    POINT [label="AFTER\\nPOINT"]; TEXT [label="IN TEXT"];
    QUESTION [label="AFTER ?"]; PLUS [label="AFTER +"];
    COLON [label="AFTER :"]; EQUALS [label="AFTER ="];

    node [class=accept, shape=doublecircle, width=0.95];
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
# 2. Opening a program and compiling it
# ---------------------------------------------------------------------------
def find_programs():
    """All the programs in the Explorer: file name -> path."""
    files = sorted((PROJECT_FOLDER / "samples").glob("*.txt"))
    broken = PROJECT_FOLDER / "broken.txt"
    if broken.exists():
        files.append(broken)
    return {file.name: file for file in files}


def show_in_editor(name, source):
    """Put a program in the editor and forget the old result."""
    st.session_state.program = name
    st.session_state.source = source       # the code as it is now
    st.session_state.loaded = source       # the code as it was opened
    st.session_state.result = None
    # The editor with line numbers ignores new text once it is on the page, so
    # every program gets a new editor, with its own key.
    st.session_state.loads = st.session_state.get("loads", 0) + 1
    st.session_state.editor_key = f"editor {st.session_state.loads}"


def open_program(name):
    """Open a file from the Explorer."""
    # utf-8-sig also drops the invisible mark some Windows editors add
    show_in_editor(name, find_programs()[name].read_text(encoding="utf-8-sig"))


def open_from_menu():
    """Open the file that was chosen in the menu of the toolbar."""
    if st.session_state.open_menu:
        open_program(st.session_state.open_menu)


def new_program():
    """Start with an empty editor."""
    show_in_editor(NEW_FILE, "")


def code_editor():
    """The code box: with line numbers if streamlit-ace is installed."""
    if st_ace is None:
        st.text_area("Code", key="source", height=EDITOR_HEIGHT, label_visibility="collapsed")
        return
    dark = st.session_state.theme == "Chalkboard"
    with st.container(key="editor"):
        # auto_update sends the code to Python while typing, so there is no
        # extra "Apply" button.
        st.session_state.source = st_ace(
            value=st.session_state.loaded, key=st.session_state.editor_key,
            language="text", theme="tomorrow_night_bright" if dark else "chrome",
            font_size=14, tab_size=4, height=EDITOR_HEIGHT, auto_update=True)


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


def title_bar(name, note=""):
    """The slim bar at the top of a panel, with an optional note on the right."""
    return f'<div class="bar"><h2>{name}</h2><span>{escape(note)}</span></div>'


def phase_list(result):
    """The six phases, each with a coloured dot and its status in words."""
    rows = ""
    for name, phase in PHASES:
        if phase is None:
            css_class, status = "soon", "Coming soon"
        elif result is None:
            css_class, status = "waiting", "Not run"
        else:
            # count the errors that this phase reported
            count = sum(e.phase == phase.name for e in result["errors"].errors)
            if count == 0:
                css_class, status = "passed", "Passed"
            else:
                css_class, status = "errors", plural(count, "error")
        rows += f'<div class="phase {css_class}"><i></i>{name}<span>{status}</span></div>'
    return f'<div class="phases">{rows}</div>'


def status_bar(result):
    """The bar at the bottom: state, tokens, errors, warnings and the theme."""
    if result is None:
        items = "<b>Ready</b>"
    else:
        changed = st.session_state.source != result["source"]
        errors, warnings = len(result["errors"].errors), len(result["errors"].warnings)
        state = "Code changed, press Compile" if changed else "Compiled"
        items = (f'<b>{state}</b><span>{plural(len(result["tokens"]), "token")}</span>'
                 f'<span class="{"error" if errors else ""}">{plural(errors, "error")}</span>'
                 f'<span class="{"warning" if warnings else ""}">{plural(warnings, "warning")}</span>')
    return (f'<div class="statusbar" role="status">{items}'
            f'<span>{st.session_state.theme} theme</span></div>')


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
                 f'<td class="code">{escape(token.value)}</td></tr>')
    return ('<table class="grid tokens"><thead><tr>'
            '<th class="num">No</th><th class="num">Line</th><th class="num">Col</th>'
            f'<th>Type</th><th>Value</th></tr></thead><tbody>{rows}</tbody></table>')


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
    # tabindex lets the keyboard reach the console, to scroll it with the arrows
    return f'<div class="screen" role="log" aria-label="Console" tabindex="0">{lines}</div>'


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
    items = "".join(f'<span><i class="{kind}"></i>{name}</span>'
                    for kind, name in NODE_KINDS.items())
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
            look = 'class=group, shape=plaintext, style=""'
        else:
            look = f"class={node_kind(node)}"
        lines.append(f'{name} [label="{label}", {look}];')
        for child in node.children():
            if child is not None:
                child_name = add(child)
                lines.append(f"{name} -> {child_name};")
        return name

    add(tree)
    return "digraph tree {" + TREE_STYLE + "\n".join(lines) + "}"


def reserved_words():
    """The reserved words of tokens.py: a list of (word, C++ word, category).

    The category is only written as a comment there, above its words:
        # Data types
        "marks": "int",
    so this reads the text of tokens.py, and nothing has to be typed twice."""
    text = inspect.getsource(token_file)
    text = text.split("RESERVED_WORDS = {")[1].split("\n}")[0]
    rows, category = [], ""
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("#"):
            category = line[1:].strip()
        elif line:
            word = line.split('"')[1]
            rows.append((word, token_file.RESERVED_WORDS[word], category))
    return rows


def operator_rows():
    """The symbols of tokens.py by token type: a list of (type, use, symbols)."""
    groups = {}
    for symbol, token_type in token_file.SYMBOL_TYPES.items():
        groups.setdefault(token_type.value, []).append(symbol)
    return [(name, OPERATOR_GROUPS.get(name, ""), "  ".join(symbols))
            for name, symbols in groups.items()]


def html_table(headings, rows, code_columns):
    """A simple table. code_columns: the numbers of the columns with code."""
    head = "".join(f"<th>{heading}</th>" for heading in headings)
    body = ""
    for row in rows:
        cells = "".join(f'<td class="{"code" if i in code_columns else ""}">{escape(cell)}</td>'
                        for i, cell in enumerate(row))
        body += f"<tr>{cells}</tr>"
    return f'<table class="grid"><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>'


# ---------------------------------------------------------------------------
# 4. The panels of the page
# ---------------------------------------------------------------------------
def toolbar(programs):
    """Name, New, Open sample, Compile and the theme switch."""
    with st.container(key="toolbar", horizontal=True, vertical_alignment="center"):
        st.html('<div class="brand"><i aria-hidden="true">[$]</i><h1>ClassLang Examiner</h1></div>',
                width="content")
        # on_click runs before the page is drawn again, so everything on the
        # page already shows the new program or the new result.
        st.button("New", icon=":material/note_add:", on_click=new_program)
        st.menu_button("Open sample", list(programs), key="open_menu",
                       icon=":material/folder_open:", on_click=open_from_menu)
        st.button("Compile", icon=":material/play_arrow:", type="primary",
                  on_click=compile_source)
        st.segmented_control("Theme", list(THEMES), key="theme", required=True,
                             label_visibility="collapsed")


def explorer(programs):
    """The list of files. A click opens the file."""
    with st.container(key="panel-explorer"):
        st.html(title_bar("Explorer"))
        with st.container(key="files"):
            st.html('<div class="folder">samples</div>')
            for name in programs:
                if name == "broken.txt":           # it is not in samples/
                    st.html('<div class="folder">with mistakes</div>')
                is_open = name == st.session_state.program
                st.button(name, key=f"file {name}", icon=":material/description:",
                          type="primary" if is_open else "tertiary", width="stretch",
                          on_click=open_program, args=(name,))


def output_tabs(result):
    """The tabs of the Output panel."""
    tabs = st.tabs(["Tokens", "Parse Tree", "Errors", "Symbol Table", "Intermediate Code",
                    "Optimizer", "Target Code", "DFA", "Reference"])

    with tabs[0]:
        if result is None:
            st.html(empty_box("No tokens yet", "Press Compile to see them."))
        else:
            st.html(token_counts(result["tokens"]))
            st.html(token_table(result["tokens"]))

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
                st.html("".join(issue_box(errors, message) for message in messages)
                        + f'<div class="count">{errors.summary()}</div>')
            else:
                st.html(empty_box("No errors", "The tokenizer and the parser found no mistakes."))

    # The phases that are not built yet
    for tab, name, step in [(tabs[3], "Symbol Table", 4), (tabs[4], "Intermediate Code", 5),
                            (tabs[5], "Optimizer", 6), (tabs[6], "Target Code", 7)]:
        with tab:
            st.html(empty_box(name, f"Coming in Step {step}"))

    with tabs[7]:
        with st.container(key="dfa"):
            st.graphviz_chart(DFA_DOT)
        st.caption("Double circles are accepting states. The + path is the same for "
                   "- * / % and ^, but only + and - have a third form (INCDEC). "
                   "\"Other\" means any other character, which is left for the next token. "
                   "A finished name becomes TYPE or KEYWORD if it is a reserved word.")

    with tabs[8]:
        # live=True searches while typing, without pressing Enter
        search = st.text_input("Search the reserved words", key="search", live=True,
                               placeholder="Search: a word, its C++ form or a category",
                               label_visibility="collapsed", icon=":material/search:")
        words = reserved_words()
        found = [row for row in words if search.strip().lower() in " ".join(row).lower()]
        st.html(f'<div class="count">{len(found)} of {plural(len(words), "reserved word")}</div>')
        if found:
            st.html(html_table(["ClassLang", "C++", "Category"], found, code_columns=(0, 1)))
        else:
            st.html(empty_box("No match", "Try another word, such as loop or int."))
        st.html('<div class="count">Operators and symbols</div>')
        st.html(html_table(["Type", "Used for", "Symbols"], operator_rows(), code_columns=(2,)))


# ---------------------------------------------------------------------------
# 5. The page
# ---------------------------------------------------------------------------
st.set_page_config(page_title="ClassLang Examiner", page_icon=":material/menu_book:",
                   layout="wide")

programs = find_programs()
if "theme" not in st.session_state:        # the very first run
    st.session_state.theme = "Notebook"
    open_program(next(iter(programs)))
result = st.session_state.result           # None until Compile is pressed

st.html(f"<style>:root {{ {THEMES[st.session_state.theme]} "
        f"--editor-height: {EDITOR_HEIGHT}px; }} {CSS}</style>")

toolbar(programs)

with st.container(key="workspace"):
    left, middle, right = st.columns([18, 42, 40])

    with left:
        explorer(programs)
        with st.container(key="panel-phases"):
            st.html(title_bar("Phases") + phase_list(result))

    with middle:
        with st.container(key="panel-editor"):
            title = st.empty()             # filled below, when the code is known
            code_editor()
            edited = st.session_state.source != st.session_state.loaded
            title.html(title_bar("Editor", st.session_state.program
                                 + (" (edited)" if edited else "")))
        with st.container(key="panel-console"):
            st.html(title_bar("Console"))
            st.html(console(result))

    with right:
        with st.container(key="panel-output"):
            st.html(title_bar("Output"))
            output_tabs(result)

st.html(status_bar(result))
