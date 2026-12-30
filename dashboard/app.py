"""
app.py - the ClassLang dashboard, a small desktop-style tool for the compiler.

Start it by double-clicking run.bat, or from the ClassLang folder with:
    python -m streamlit run dashboard/app.py

Streamlit runs this file from top to bottom after every click. What must be
remembered between two runs (the code in the editor, the last result, the
theme) is kept in st.session_state. The compiler itself is not changed here:
this file only calls the phases and shows what they return.
"""

import inspect      # to read the source code of tokens.py
import re           # to find the `code` parts in the notes, and rule names
import sys
from collections import Counter
from dataclasses import dataclass, field
from functools import lru_cache   # to read SPEC.md only once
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
    Program, UnaryOp,
)
from compiler.errors import ErrorHandler
from compiler.grammar import ARROW, END, EPSILON, analyze, classlang_analysis, tidy_order
from compiler.lexer import (ACCEPTING, DEAD, END_CLASS, STATE_NAMES, TRANSITIONS, Lexer,
                            char_name)
from compiler.dfa import TOKEN_GROUPS, build_trie, edge_counts, trie_pairs   # Step 2B
from compiler.ll1 import (LL1Parser, NOTES_INPUT, input_text, parse_notes_example, show_token,
                          stack_text)
from compiler.parser import Parser
from compiler import lr                       # Step 3C: the LR parsers
from compiler import op_precedence as op      # Step 3C: operator precedence
from compiler.semantic import (CATEGORIES, SDD_NOTE, SDD_RULES, SemanticAnalyzer,   # Step 4
                               attribute_text, attribution, expr_text)
from compiler import sdd                     # Step 4: the 4 steps of the SDD notes
from compiler.sdd import classify            # the S- or L-attributed checker

# The editor with line numbers is an extra package (see requirements.txt).
# Without it the app still works, with a plain text box as the editor.
try:
    from streamlit_ace import st_ace
except Exception:          # not installed, or it does not fit this Streamlit
    st_ace = None

EDITOR_HEIGHT = 360        # in pixels, the same for both editors
TRACE_OPEN_DEPTH = 3       # the trace opens this many levels; the deeper ones are closed
OUTLINE_OPEN_DEPTH = 3     # the same for the Outline view of a parse tree
STEP_WINDOW = 8            # the LL(1) stack table shows this many steps before and after
NEW_FILE = "untitled.txt"  # the name shown after a click on New

# The six phases: the name in the Explorer, and the class that does the work.
# None means that the phase is not built yet.
PHASES = [
    ("Tokenizer", Lexer),
    ("Syntax", Parser),
    ("Semantic", SemanticAnalyzer),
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
/* LL(1) tree and call graph (Step 3B) */
.node.nonterminal path { fill: var(--n-statement); stroke: var(--l-statement); }
.node.terminal path    { fill: var(--n-name);      stroke: var(--l-name); }
.node.todo path        { fill: none;               stroke: var(--muted); }
.node.function path    { fill: var(--n-program);   stroke: var(--l-program); }
.node.recursive path   { fill: var(--accent-soft); stroke: var(--accent); stroke-width: 2.5; }
.edge.selfcall path    { stroke: var(--accent); stroke-width: 1.5; }
.edge.selfcall polygon { stroke: var(--accent); fill: var(--accent); }
.edge.selfcall text    { fill: var(--accent); font-weight: 600; }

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
.legend .nonterminal { background: var(--n-statement); border-color: var(--l-statement); }
.legend .terminal    { background: var(--n-name);      border-color: var(--l-name); }

/* The parse tree on "Actual size": a wide tree opens at its middle, where the
   Program node is, and not at the far left. For that an empty box is laid over
   the middle of the tree, and the browser starts there. (Not every browser
   knows this rule. The others start at the left.)
   :not([height]) means: not in fullscreen, where Streamlit sets the size. */
:is([class*="tree-actual"], [class*="graph-actual"]) div:not([height]) > [data-testid="stGraphVizChart"] {
    display: grid; grid-template-columns: max-content; justify-content: safe center; }
:is([class*="tree-actual"], [class*="graph-actual"]) div:not([height]) > [data-testid="stGraphVizChart"]::before {
    content: ""; width: min(300px, 100%); justify-self: center;
    scroll-initial-target: nearest; }
:is([class*="tree-actual"], [class*="graph-actual"]) div:not([height]) > [data-testid="stGraphVizChart"] > *,
:is([class*="tree-actual"], [class*="graph-actual"]) div:not([height]) > [data-testid="stGraphVizChart"]::before {
    grid-area: 1 / 1; }
/* The parse tree on "Fit to screen": small enough to be seen in one piece */
:is([class*="tree-fit"], [class*="graph-fit"], .st-key-callgraph) div:not([height]) > [data-testid="stGraphVizChart"] svg {
    max-width: 100%; height: auto; max-height: 70vh; max-height: 70svh; }
[class*="-tree-"], [class*="-graph-"], .st-key-callgraph { align-items: center; }

/* ----- The Lexical tab (Step 2B) ----- */
/* Its sub-tabs sit inside the Output tab, like the Parser sub-tabs */
.st-key-lexical-tabs, .st-key-lexical-tabs [data-testid="stTabs"],
.st-key-lexical-tabs [data-testid="stTabs"] > div { flex: none; height: auto; }
.st-key-lexical-tabs [data-testid="stTabPanel"] { overflow: visible; padding: 0.75rem 0 0; }
.st-key-lexical-tabs [role="tablist"] { padding: 0; }
/* DFA pictures: the state of this step, DEAD, faded and used arrows */
.node.current ellipse { fill: var(--accent-soft); stroke: var(--accent); stroke-width: 2.5; }
.node.accept.current ellipse:last-of-type { fill: none; }
.node.current text { font-weight: 700; }
.node.dead ellipse { fill: var(--red-bg); stroke: var(--red); stroke-width: 2; }
.node.dead text { fill: var(--red); font-weight: 600; }
.node.faded, .edge.faded { opacity: 0.3; }
.edge.used path { stroke: var(--accent); stroke-width: 2; }
.edge.used polygon { stroke: var(--accent); fill: var(--accent); }
.edge.used text { fill: var(--accent); font-weight: 600; }
.edge.dead path { stroke: var(--red); }
.edge.dead polygon { stroke: var(--red); fill: var(--red); }
.edge.dead text { fill: var(--red); font-weight: 600; }
.legend .usedkey  { background: var(--accent-soft); border-color: var(--accent); }
.legend .fadedkey { background: var(--n-program); border-color: var(--l-program); opacity: 0.35; }
.legend .deadkey  { background: var(--red-bg); border-color: var(--red); }
/* The characters of a token, and the sentence about the step */
.dfasay { margin: 0.25rem 0 0.5rem; font-size: 0.875rem; }
.dfasay code { font-family: var(--mono); background: var(--bar); padding: 0 0.25rem; border-radius: 3px; }
.dfasay .bad { color: var(--red); }
.chars { margin-bottom: 0.5rem; }
.chars .cell { min-width: 1.75rem; padding: 0.125rem 0.375rem; }
.chars .cell.ahead { color: var(--muted); }
.chars .cell.now { border-color: var(--accent); background: var(--accent-soft); font-weight: 700; }
.chars .cell.look { border-style: dashed; }
/* The whole-code DFA and the trie are tall: Fit to screen fits only their width */
:is(.st-key-whole-graph-fit, .st-key-trie-graph-fit) div:not([height]) > [data-testid="stGraphVizChart"] svg {
    max-height: none; }
/* Line-by-line: the line of code with the tokens underlined, then the walks */
.codeline { font-family: var(--mono); white-space: pre; overflow-x: auto; line-height: 2;
            padding: 0.375rem 0.75rem; border: 1px solid var(--border); border-radius: var(--radius);
            background: var(--bar); }
.codeline .tok { border-bottom: 2px solid var(--border); padding: 0 0.0625rem; }
.codeline .tok.done { border-bottom-color: var(--muted); }
.codeline .tok.now { border-bottom-color: var(--accent); background: var(--accent-soft); }
.codeline .tok.ahead { color: var(--muted); }
.codeline .tok.bad { border-bottom-color: var(--red); }
.codeline .cur { outline: 2px solid var(--accent); border-radius: 2px; }
.codeline .look { margin-left: 0.375rem; color: var(--muted); font-size: var(--small); }
.dfapaths { display: flex; flex-direction: column; gap: 0.375rem; margin-top: 0.625rem; }
.dfapath { display: flex; flex-wrap: wrap; align-items: center; gap: 0.25rem 0.375rem;
           font-size: var(--small); }
.dfapath .lex { font-family: var(--mono); font-weight: 700; min-width: 5rem; }
.dfapath .st { border: 1px solid var(--l-program); background: var(--n-program); color: var(--text);
               border-radius: 999px; padding: 0 0.5rem; white-space: nowrap; }
.dfapath .st.acc { background: var(--n-expression); border-color: var(--l-expression);
                   border-style: double; border-width: 3px; }
.dfapath .st.dead { background: var(--red-bg); border-color: var(--red); color: var(--red); }
.dfapath .ch { font-family: var(--mono); color: var(--muted); }
.dfapath .ch::after { content: " →"; }
.dfapath .ahead { opacity: 0.35; }
.dfapath .now { outline: 2px solid var(--accent); outline-offset: 1px; color: var(--text); }
.dfapath .type { font-weight: 600; }

/* ----- The Semantic and Symbol Table tabs (Step 4) ----- */
.st-key-semantic-tabs, .st-key-semantic-tabs [data-testid="stTabs"],
.st-key-semantic-tabs [data-testid="stTabs"] > div { flex: none; height: auto; }
.st-key-semantic-tabs [data-testid="stTabPanel"] { overflow: visible; padding: 0.75rem 0 0; }
.st-key-semantic-tabs [role="tablist"] { padding: 0; }
.banner.verdict { font-size: 1rem; display: flex; align-items: baseline; gap: 0.75rem; }
.banner.verdict b { font-size: 1.5rem; letter-spacing: 0.04em; margin: 0; }
.grid td.fail, .grid td.result.fail, .grid td.bad { color: var(--red); font-weight: 600; }
.grid td.warn, .grid td.result.warn { color: var(--amber); font-weight: 600; }
.grid td.result.pass { color: var(--green); }
.checks td.code { white-space: normal; }
.symtable { margin: 0.75rem 0 0 calc(var(--depth) * 1rem); border: 1px solid var(--border);
            border-left: 3px solid var(--accent); border-radius: var(--radius); background: var(--panel); }
.symhead { display: flex; flex-wrap: wrap; gap: 0.25rem 0.75rem; align-items: baseline;
           padding: 0.5rem 0.75rem 0; }
.symhead b { font-weight: 600; }
.symhead span { color: var(--muted); font-size: var(--small); }
.symtable .chain { color: var(--muted); font-size: var(--small); padding: 0 0.75rem 0.375rem; }
.symtable .hint { padding: 0 0.75rem 0.5rem; }
.wide { overflow-x: auto; }
.symtable .grid th, .symtable .grid td, .checks td:not(.code), .checks th { white-space: nowrap; }
.outline .attr { color: var(--muted); font-family: var(--mono); font-size: var(--small); }
.legend .attrkey { background: none; border: 1px dashed var(--muted); }

/* ----- The Parser tab (Step 3B) ----- */
/* Its sub-tabs sit inside the Output tab, which already scrolls: they take
   their natural height and do not stretch or scroll a second time. */
.st-key-parser-tabs, .st-key-parser-tabs [data-testid="stTabs"],
.st-key-parser-tabs [data-testid="stTabs"] > div { flex: none; height: auto; }
.st-key-parser-tabs [data-testid="stTabPanel"] { overflow: visible; padding: 0.75rem 0 0; }
.st-key-parser-tabs [role="tablist"] { padding: 0; }
[data-testid="stTabPanel"] h3 { font-size: 0.875rem; font-weight: 600; margin: 0.25rem 0 0; padding: 0; }
.hint { color: var(--muted); font-size: var(--small); margin: 0; }
.hint code, .why code, .stepcard code { font-family: var(--mono); }

/* A big table scrolls inside its own box, and its headings stay in view */
.scrollbox { max-height: 60vh; max-height: 60svh; overflow: auto; border: 1px solid var(--border);
             border-radius: var(--radius); }
.scrollbox .grid th { top: 0; z-index: 1; }
.sets th[scope="row"] { font-family: var(--mono); font-weight: 600; color: var(--text);
                        position: static; background: none; white-space: nowrap; }
.sets td.code { white-space: normal; word-spacing: 0.25rem; }

/* Grammar rules and the notes of every change */
.rules { font-family: var(--mono); font-size: var(--small); line-height: 1.6; overflow-x: auto;
         background: var(--bar); border: 1px solid var(--border); border-radius: var(--radius);
         padding: 0.5rem 0.75rem; }
.rules div { padding: 0 0.25rem 0 1.75rem; text-indent: -1.5rem; border-radius: 3px; }
.rules div:has(> .no) { padding-left: 3rem; text-indent: -2.75rem; }   /* numbered */
.rules .no { display: inline-block; width: 2.25rem; margin-right: 0.5rem; text-align: right;
             color: var(--muted); text-indent: 0; }
.notes { display: grid; gap: 0.5rem;
         container-type: inline-size; }        /* lets .change stack in a narrow panel */
.note { border: 1px solid var(--border); border-radius: var(--radius); padding: 0.5rem 0.75rem;
        font-size: var(--small); }
.note .head { display: flex; align-items: center; gap: 0.5rem; }
.note .head .no { color: var(--muted); min-width: 1.25rem; }
.note .head b { font-family: var(--mono); font-weight: 600; }
.note .chip { margin-left: auto; color: var(--muted); }
.note .why { margin: 0.25rem 0 0.375rem; }
/* Old → New side by side; in a narrow panel New goes below */
.note .change { display: grid; grid-template-columns: 1fr auto 1fr; gap: 0.5rem; }
.note .change .to { align-self: center; color: var(--muted); }
@container (max-width: 34rem) {
  .note .change { grid-template-columns: 1fr; }
  .note .change .to { justify-self: start; margin-left: 1rem; transform: rotate(90deg); }
}
.note .change > div > span { display: block; color: var(--muted); margin-bottom: 0.125rem; }
.note .change > div { display: flex; flex-direction: column; }      /* Old and New boxes */
.note .change .rules { padding: 0.375rem 0.5rem; flex: 1; }          /* as tall as each other */
.note .change i { color: var(--muted); }

/* The symbols of a rule: rule names, tokens and ε each look different */
.g-nt  { color: var(--keyword); font-weight: 600; }
.g-t   { color: var(--operator); font-family: var(--mono); }
.g-eps { color: var(--number); font-weight: 700; font-style: italic; padding: 0 0.125rem; }
.g-or  { color: var(--muted); }
.rules div.used { background: var(--accent-soft); box-shadow: inset 3px 0 var(--accent); }
.used-key { padding: 0 0.375rem; border-radius: 3px; background: var(--accent-soft);
            color: var(--accent); font-weight: 700; }
.legend.names b { color: var(--keyword); font-family: var(--mono); }

/* The Grammar sub-tab as a lesson: the card at the top */
.glance { display: grid; gap: 0.625rem; padding: 0.625rem 0.75rem; background: var(--panel);
          border: 1px solid var(--border); border-radius: var(--radius); }
.glance h3 { margin: 0; }
.glance-head { display: flex; flex-wrap: wrap; align-items: baseline; gap: 0 0.5rem;
               margin-bottom: 0.25rem; font-size: var(--small); }
.glance-head b { font-weight: 600; }
.glance .chips { gap: 0.25rem; }
.glance .chip { font-family: var(--mono); padding: 0 0.5rem; cursor: help; }
/* One step: its sentence, the "Why?" note and the label above the table */
.lesson { font-size: 0.875rem; line-height: 1.5; max-width: 90ch; margin: 0 0 0.5rem; }
.lesson code, .whynote code { font-family: var(--mono); }
.whynote { margin-bottom: 0.625rem; padding: 0.25rem 0.75rem; font-size: var(--small);
           border: 1px solid var(--border); border-left: 3px solid var(--accent);
           border-radius: var(--radius); }
.whynote summary { cursor: pointer; color: var(--accent); font-weight: 600; }
.whynote p { margin: 0.375rem 0; }
.changes { margin-bottom: 0.75rem; }
.changes > summary { cursor: pointer; font-size: var(--small); font-weight: 600; padding: 0.125rem 0;
                     margin-bottom: 0.375rem; }
.tablehead { margin: 0 0 0.25rem; }
/* A rule with one alternative per line: name | → x, then | y under the → */
.rules .rule { display: grid; grid-template-columns: max-content 1fr; column-gap: 0.375rem;
               padding: 0; text-indent: 0; }
.rules .rule > span:nth-child(even) { padding-left: 1rem; text-indent: -1rem; }   /* wraps under */
/* A grammar as a table, Rule | Productions, with the headings kept in view */
.grammar th[scope="row"] { position: static; background: none; color: var(--text); width: 1%;
                           white-space: nowrap; vertical-align: top; font-family: var(--mono); }
.grammar td { font-family: var(--mono); line-height: 1.6; }
.grammar td div { padding: 0 0.25rem 0 1rem; text-indent: -1rem; border-radius: 3px; }
.grammar.numbered td div { padding-left: 3.75rem; text-indent: -3.75rem; }
.grammar td .no { display: inline-block; width: 2.25rem; margin-right: 0.5rem; text-align: right;
                  color: var(--muted); text-indent: 0; }
.grammar tr.used th { background: var(--accent-soft); box-shadow: inset 3px 0 var(--accent); }
.grammar td div.used { background: var(--accent-soft); }

/* The rows of controls above a tree, the grammar and the table */
div[class*="st-key-"]:is([class*="-controls"], [class*="-setup"]) { flex-wrap: wrap; gap: 0.5rem 1rem; }
div[class*="st-key-"][class*="-setup"] [data-testid="stTextInput"] { flex: 1 1 14rem; min-width: 12rem; }
div[class*="st-key-"][class*="-setup"] [data-testid="stTextInput"] input { font-family: var(--mono); }
.st-key-grammar-controls [data-testid="stTextInput"] { flex: 1 1 14rem; min-width: 12rem; }
[data-testid="stExpander"] summary p { font-size: 0.875rem; font-weight: 600; }

/* The Outline view of a tree: boxes that open and close, like the trace */
.outline { font-size: var(--small); line-height: 1.7; overflow: auto; max-height: 70vh;
           max-height: 70svh; border: 1px solid var(--border); border-radius: var(--radius);
           padding: 0.375rem 0.5rem; }
.outline summary { cursor: pointer; white-space: nowrap; }
.outline .kids { margin-left: 0.4375rem; padding-left: 0.875rem; border-left: 1px solid var(--border); }
.outline .leaf { white-space: nowrap; padding-left: 1.0625rem; }   /* under the text, not the ▸ */
.outline .box { border: 1px solid; border-radius: 3px; padding: 0 0.375rem; }
.outline .detail { font-family: var(--mono); color: var(--muted); }
.outline .box.program     { background: var(--n-program);    border-color: var(--l-program); }
.outline .box.statement   { background: var(--n-statement);  border-color: var(--l-statement); }
.outline .box.expression  { background: var(--n-expression); border-color: var(--l-expression); }
.outline .box.literal     { background: var(--n-literal);    border-color: var(--l-literal); }
.outline .box.name        { background: var(--n-name);       border-color: var(--l-name); }
.outline .box.nonterminal { background: var(--n-statement);  border-color: var(--l-statement); }
.outline .box.terminal    { background: var(--n-name);       border-color: var(--l-name);
                            font-family: var(--mono); }
.outline .box.group       { border-color: transparent; color: var(--muted); padding: 0; }
.outline .box.todo        { border-style: dashed; border-color: var(--muted); color: var(--muted); }

/* Pseudo-code cards: as many side by side as fit */
.pseudos { display: grid; grid-template-columns: repeat(auto-fill, minmax(19rem, 1fr)); gap: 0.5rem;
           align-items: start; }
.pseudo { border: 1px solid var(--border); border-radius: var(--radius); overflow: hidden;
          background: var(--panel); }
.pseudo .head { display: flex; justify-content: space-between; gap: 0.5rem; background: var(--bar);
                padding: 0.25rem 0.625rem; font-size: var(--small);
                border-bottom: 1px solid var(--border); }
.pseudo .head code { font-family: var(--mono); font-weight: 600; }
.pseudo .head span { color: var(--muted); white-space: nowrap; }
.pseudo .rule { padding: 0.375rem 0.625rem 0; color: var(--muted); font: var(--small)/1.5 var(--mono);
                overflow-wrap: anywhere; }
.pseudo .code { padding: 0.375rem 0.625rem 0.625rem; font: var(--small)/1.6 var(--mono); }
/* each level goes 4 characters in; a line that wraps goes on 2 more characters in */
.pseudo .code div { padding-left: calc(var(--d) * 4ch + 2ch); text-indent: -2ch; }
.pseudo .code b { color: var(--accent); font-weight: 700; }
/* The teacher's method: the 3 steps, the pseudo-code card and the lists */
.lessonbox { border: 0; max-height: 40vh; max-height: 40svh; margin-bottom: 0.5rem; }
.pseudo.teacher { margin-bottom: 0.25rem; }
.algo { margin: 0; padding-left: 1.5rem; font-size: 0.875rem; line-height: 1.6; }
.algo li.now { color: var(--accent); font-weight: 600; }
.algo .hint { display: inline; font-weight: 400; }
.algo.checks { list-style: none; padding-left: 0; margin: 0.5rem 0; }
.banner.fact { margin-top: 0.5rem; }
/* Step 4: the S- and L-attributed rules side by side; one column when narrow */
.slrules { display: grid; grid-template-columns: 1fr 1fr; gap: 0.5rem; margin-bottom: 0.5rem; }
@media (max-width: 700px) { .slrules { grid-template-columns: 1fr; } }
.slrules ol, .banner ul { margin: 0.25rem 0 0; padding-left: 1.25rem; }
.whynote .algo { font-size: var(--small); }
/* The SDD table: wide monospace columns, so a rule does not wrap into a strip */
.sddtable td.code { font-family: var(--mono); white-space: normal; }
.sddtable td:first-child { white-space: nowrap; }
.sddtable td:nth-child(2) { min-width: 36ch; }
.whynote ul { margin: 0.25rem 0; padding-left: 1.25rem; }
/* S or L: a short chip, the letter says it (not only the colour) */
.slchip { display: inline-block; min-width: 1.5rem; padding: 0 0.375rem; text-align: center;
          border: 1px solid var(--accent); border-radius: 999px; font: 600 var(--small) var(--mono);
          color: var(--accent); background: var(--accent-soft); cursor: help; }
.slchip.l { border-color: var(--l-statement); color: var(--keyword); background: var(--n-statement); }
/* The full grammar's table of states */
.statetable th[scope="row"] { position: static; background: none; font-family: var(--mono);
                              font-weight: 600; color: var(--text); white-space: nowrap; }
.statetable th[scope="row"].bad { color: var(--red); }
.statetable td.code { white-space: normal; overflow-wrap: anywhere; }

/* The title bar of the Output panel, with the Focus button */
.st-key-output-bar { background: var(--bar); border-bottom: 1px solid var(--border);
                     padding: 0 0.25rem 0 0.75rem; min-height: 2rem; gap: 0.5rem; flex-wrap: nowrap; }
.st-key-output-bar h2 { font-size: var(--small); font-weight: 600; white-space: nowrap; }
.st-key-output-bar > :last-child { margin-left: auto; }
.st-key-output-bar button { min-height: 1.625rem; padding: 0 0.5rem; color: var(--text); }
.st-key-output-bar button:hover { color: var(--accent); background: var(--accent-soft); }
.st-key-output-bar button p { font-size: var(--small); }

/* The drop-down list and the search box in the colours of the theme */
:is([data-testid="stSelectbox"], [data-testid="stTextInput"]) [data-testid="stWidgetLabel"] p {
    color: var(--text); }
[data-testid="stSelectbox"] [role="group"], [data-testid="stTextInput"] [data-baseweb="input"] {
    background: var(--panel); border-color: var(--border); }
[data-testid="stSelectbox"] [role="group"]:focus-within,
[data-testid="stTextInput"] [data-baseweb="input"]:focus-within { border-color: var(--accent); }
:is([data-testid="stSelectbox"], [data-testid="stTextInput"]) input {
    color: var(--text); background: transparent; }
:is([data-testid="stSelectbox"], [data-testid="stTextInput"]) input::placeholder { color: var(--muted); }
:is([data-testid="stSelectbox"], [data-testid="stTextInput"]) svg { color: var(--muted); }
[data-testid="stSelectboxVirtualDropdown"] { background: var(--panel); color: var(--text);
                                            border: 1px solid var(--border); }
[data-testid="stSelectboxVirtualDropdown"] [role="option"] { color: var(--text); }
[data-testid="stSelectboxVirtualDropdown"] [role="option"]:is(:hover, [data-focused], [data-selected]) {
    background: var(--accent-soft); }

@media (max-width: 700px) { .note .change { grid-template-columns: 1fr; } }

/* Green and red banners: the words say it too, not only the colour */
.banner { border: 1px solid; border-radius: var(--radius); padding: 0.5rem 0.75rem;
          font-size: 0.875rem; }
.banner b { margin-right: 0.5rem; font-weight: 600; }
.banner.good { border-color: var(--green); color: var(--text);
               background: color-mix(in srgb, var(--green) 10%, var(--panel)); }
.banner.good b { color: var(--green); }
.banner.bad { border-color: var(--red); background: var(--red-bg); }
.banner.bad b { color: var(--red); }
.banner.note { border-color: var(--accent); }
.banner.note b { color: var(--accent); }
.banner code { display: block; font-family: var(--mono); font-size: var(--small); }
.banner code.inline { display: inline; }

/* The LL(1) table M: the top row and the first column stay in view */
.mtable { border-collapse: separate; border-spacing: 0; font-size: var(--small);
          font-family: var(--mono); }
.mtable th, .mtable td { padding: 0.25rem 0.5rem; border-bottom: 1px solid var(--border);
                         border-right: 1px solid var(--line); text-align: center;
                         white-space: nowrap; min-width: 2rem; }
.mtable thead th { position: sticky; top: 0; z-index: 2; background: var(--bar);
                   color: var(--muted); font-weight: 600; }
.mtable th[scope="row"] { position: sticky; left: 0; z-index: 1; background: var(--panel);
                          text-align: left; font-weight: 600; color: var(--text);
                          border-right: 1px solid var(--border); }
.mtable thead .corner { left: 0; z-index: 3; text-align: left; }
.mtable td { color: var(--muted); }
.mtable td.used, .used-key { background: var(--accent-soft); color: var(--accent); font-weight: 700; }
.used-key { padding: 0 0.375rem; border-radius: 3px; font-family: var(--mono); }
.mtable td.conflict { background: var(--red-bg); color: var(--red); font-weight: 700; }

/* Step 3C: the LR tables. Accept is green; GOTO starts after a thicker line;
   the row name of a conflict state is red. */
.mtable td.accept { color: var(--green); font-weight: 700;
                    background: color-mix(in srgb, var(--green) 12%, var(--panel)); }
.mtable .split { border-left: 2px solid var(--border); }
.mtable th[scope="row"].bad { color: var(--red); }
.optable td.rel-greater { color: var(--text); }
.optable td.rel-equal { color: var(--accent); font-weight: 700; }

/* The item sets as cards: as many side by side as fit */
.lrstates { display: grid; grid-template-columns: repeat(auto-fill, minmax(15rem, 1fr));
            gap: 0.5rem; align-items: start; }
.lrstate { border: 1px solid var(--border); border-radius: var(--radius); overflow: hidden;
           background: var(--panel); font-size: var(--small); }
.lrstate .head { display: flex; justify-content: space-between; align-items: baseline;
                 gap: 0.5rem; background: var(--bar); padding: 0.25rem 0.625rem;
                 border-bottom: 1px solid var(--border); }
.lrstate .head b { font-family: var(--mono); }
.lrstate .head span { color: var(--muted); text-align: right; }
.lrstate .items { padding: 0.375rem 0.625rem; font-family: var(--mono); line-height: 1.6; }
.lrstate .items div { padding-left: 2ch; text-indent: -2ch; overflow-wrap: anywhere; }
.lrstate .items .closure { color: var(--muted); }
.lrstate .items .done { font-weight: 700; }
.lrstate .gotos { padding: 0.25rem 0.625rem 0.375rem; border-top: 1px dashed var(--border);
                  color: var(--muted); font-family: var(--mono); overflow-wrap: anywhere; }
.lrstate.bad { border-color: var(--red); }
.lrstate.bad .head { background: var(--red-bg); }
.lrstate.bad .head span { color: var(--red); font-weight: 600; }

/* The GOTO graph */
.node.lrstate path  { fill: var(--n-program); stroke: var(--l-program); }
.node.lraccept path { fill: var(--n-literal); stroke: var(--l-literal); stroke-width: 2; }
.node.lrbad path    { fill: var(--red-bg); stroke: var(--red); stroke-width: 2; }
.legend .lrstate  { background: var(--n-program); border-color: var(--l-program); }
.legend .lraccept { background: var(--n-literal); border-color: var(--l-literal); }
.legend .lrbad    { background: var(--red-bg); border-color: var(--red); }

/* The stack tape: symbol over state, popped cells crossed out, pushed ones highlighted */
.tape { display: flex; flex-wrap: wrap; gap: 0.25rem; font-family: var(--mono); }
.tape .cell { display: inline-flex; flex-direction: column; align-items: center;
              min-width: 2.25rem; padding: 0 0.375rem; line-height: 1.35;
              border: 1px solid var(--border); border-radius: 3px; }
.tape .cell i { font-style: normal; }
.tape .cell b { color: var(--muted); font-size: 0.75rem; }
.tape .cell.top { border-color: var(--accent); }
.tape .cell.gone { border-style: dashed; color: var(--muted); text-decoration: line-through; }
.tape .cell.new { border-color: var(--accent); background: var(--accent-soft); }
.tape .cell.new b { color: var(--accent); }
.legend .cell-new { background: var(--accent-soft); border-color: var(--accent); }
.compare td.bad { color: var(--red); font-weight: 600; }
.compare td.good { color: var(--green); font-weight: 600; }
.compare code { font-family: var(--mono); }

/* The recursive descent trace: boxes in boxes, with a line for each level */
.trace { font-family: var(--mono); font-size: var(--small); line-height: 1.55; overflow-x: auto;
         border: 1px solid var(--border); border-radius: var(--radius); padding: 0.375rem 0.5rem;
         max-height: 60vh; max-height: 60svh; overflow-y: auto; }
.trace summary { cursor: pointer; white-space: nowrap; }
.trace summary code { color: var(--keyword); }
.trace summary span { color: var(--muted); margin-left: 0.75rem; }
.trace .kids { margin-left: 0.4375rem; padding-left: 0.875rem; border-left: 1px solid var(--border); }
.trace .tok { color: var(--muted); white-space: nowrap; }
.trace .tok code { color: var(--string); }

/* The LL(1) stack: Prev, the slider and Next on one line, then the current step */
:is(.st-key-stepper, [class*="-stepper"]) { gap: 0.75rem; }
:is(.st-key-stepper, [class*="-stepper"]) [data-testid="stSlider"] { flex: 1 1 8rem; min-width: 8rem; }
.stepcard { display: grid; grid-template-columns: max-content 1fr; gap: 0.375rem 0.75rem;
            align-items: baseline; border: 1px solid var(--border); border-radius: var(--radius);
            padding: 0.625rem 0.75rem; font-size: var(--small); }
.stepcard .label { color: var(--muted); }
.stepcard .symbols { display: flex; flex-wrap: wrap; gap: 0.25rem; font-family: var(--mono); }
.stepcard .symbols span { border: 1px solid var(--border); border-radius: 3px; padding: 0 0.375rem;
                          background: var(--bar); }
.stepcard .symbols .top { border-color: var(--accent); background: var(--accent-soft);
                          font-weight: 700; }
.stepcard .symbols .more { border: 0; background: none; color: var(--muted); }
.stepcard .action { font-family: var(--mono); font-weight: 600; }
.steps td.code { white-space: normal; overflow-wrap: anywhere; }
.steps tr.now td { background: var(--accent-soft); font-weight: 600; }
.steps tr.now td.num { color: var(--accent); }
.steps tr.failed td { color: var(--red); }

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
[data-testid="stExpander"] summary { background: var(--bar); color: var(--text); }
[data-testid="stExpander"] summary:hover { color: var(--accent); }
/* the track of a switch: visible when off, the accent colour when on */
[data-testid="stCheckbox"] label:has(input[role="switch"]) > span + div { background: var(--muted); }
[data-testid="stCheckbox"] label[data-selected]:has(input[role="switch"]) > span + div {
    background: var(--accent); }
/* the (?) after a switch: in the muted text colour of the theme */
[data-testid="stTooltipIcon"] [data-testid="stTooltipHoverTarget"] svg.icon { stroke: var(--muted); }
[data-testid="stCode"] pre, [data-testid="stCode"] code { background: var(--bar); color: var(--text); }
[data-testid="stCaptionContainer"] { color: var(--muted); opacity: 1; }
[data-testid="stSkipToContent"] { background: var(--panel); color: var(--accent); }
[data-testid="stElementToolbarButtonContainer"] { background: var(--panel); }

/* Code and numbers: every digit equally wide, and a zero that is not an O */
.grid, .issue pre, .screen, .counts, .statusbar, textarea, .mtable, .rules, .stepcard, .count,
.pseudo, .outline, .symhead {
    font-variant-numeric: tabular-nums slashed-zero; }
[data-testid="stGraphVizChart"], [data-testid="stTabPanel"], .screen, .st-key-files,
.scrollbox, .trace, .rules, .outline, .pseudo .code, .wide {
    scrollbar-width: thin; scrollbar-color: var(--edge) transparent; }

/* A clear ring around whatever the keyboard is on. It is drawn on the inside
   where the outside would be cut off. */
button:focus-visible, summary:focus-visible, a:focus-visible,
[data-testid="stTextInputRootElement"]:has(:focus-visible) {
    outline: 2px solid var(--accent) !important; outline-offset: 2px; box-shadow: none !important; }
[data-testid="stTextAreaRootElement"]:has(:focus-visible),
.screen:focus-visible, [data-testid="stTabPanel"]:focus-visible, .st-key-files:focus-visible,
.scrollbox:focus-visible, .trace:focus-visible, .outline:focus-visible,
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

# Focus mode: only the column with the Output panel is shown, at full width.
# The other columns are hidden and not removed, so the editor keeps its code.
FOCUS_CSS = """
.st-key-workspace [data-testid="stColumn"]:not(:has(.st-key-panel-output)) { display: none; }
.st-key-workspace [data-testid="stColumn"]:has(.st-key-panel-output) {
    flex: 1 1 100% !important; width: 100% !important; max-width: none !important; }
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

# The call graph of the recursive descent parser: from top to bottom.
CALL_STYLE = GRAPH_STYLE + """
    rankdir=TB; nodesep=0.25; ranksep=0.3;
"""

# The tokenizer DFA, as DOT text. Double circles are accepting states.
DFA_DOT = "digraph dfa {" + GRAPH_STYLE + """
    rankdir=LR; nodesep=0.2; ranksep=0.3;      // LR = from left to right
    node [class=state, shape=circle, style=filled, width=0.9, fixedsize=true, fontsize=9];
    begin [class=begin, shape=point, width=0.12];
    START; NAME [label="IN NAME"]; NUM [label="IN\\nNUMBER"];
    POINT [label="AFTER\\nPOINT"]; FRACTION [label="IN\\nFRACTION"]; TEXT [label="IN TEXT"];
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
    POINT -> FRACTION [label="digit"];
    FRACTION -> FRACTION [label="digit"];
    FRACTION -> A_NUM [label="other"];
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
    # The programs with mistakes are not in samples/ (Step 4 adds broken_semantic.txt)
    for name in ["broken.txt", "broken_semantic.txt"]:
        if (PROJECT_FOLDER / name).exists():
            files.append(PROJECT_FOLDER / name)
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
    lexer = Lexer(errors, trace=True)      # Step 2B: also record every DFA walk
    tokens = lexer.run(source)
    # trace=True records the trace for the Parser tab. The tree stays the same.
    parser = Parser(errors, trace=True)
    tree = parser.run(tokens)              # parse even after lexical errors
    # Step 3B: the textbook LL(1) parser runs next to the real one. It has its
    # own ErrorHandler, so its message is not counted as a Syntax error.
    ll1_errors = ErrorHandler(source)
    ll1 = LL1Parser(ll1_errors).run(tokens)
    st.session_state.ll1_step = 1          # the stack table starts at step 1
    # A new program has other statements: every tree shows the whole program
    # again, and every stack table starts at step 1
    for prefix in ["rd", "ll1", "op"] + list(LR_PREFIXES.values()):
        st.session_state.pop(f"{prefix}_part", None)
        st.session_state.pop(f"{prefix}_full_part", None)    # the full-grammar LR tree
        st.session_state.pop(f"{prefix}_step", None)
    # Step 3C: the bottom-up tabs start with the first expression of the program
    st.session_state.lr_expression = lr.first_expression(tokens, DEFAULT_EXPRESSION)
    for key in EXPRESSION_KEYS:
        st.session_state.pop(key, None)
    # Step 2B: the DFA sub-tabs start again at the first token and line
    for key in LEXICAL_KEYS:
        st.session_state.pop(key, None)
    # Step 4: the semantic analyzer. It runs only when the tokenizer and the
    # parser found no errors (then it returns a result marked skipped).
    semantic = SemanticAnalyzer(errors).run(tree)
    for key in SEMANTIC_KEYS:
        st.session_state.pop(key, None)
    st.session_state.result = {
        "source": source, "tokens": tokens, "tree": tree, "errors": errors,
        "parser": parser, "ll1": ll1, "ll1_errors": ll1_errors, "traces": lexer.traces,
        "semantic": semantic}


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
        elif phase is SemanticAnalyzer and result["semantic"].skipped:
            css_class, status = "soon", "Skipped"     # earlier errors: it did not run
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


# ---------------------------------------------------------------------------
# 3b. Builders for the Parser tab (Step 3B)
# ---------------------------------------------------------------------------
def code_marks(text):
    """Text with `code` in it: escape it, then show the `code` parts as code."""
    return re.sub(r"`([^`]+)`", r"<code>\1</code>", escape(text))


def trace_html(trace, open_all):
    """The recursive descent trace: every parse function is a box that opens
    and closes (<details>), with the functions it called and the tokens it
    read inside it. The first levels are open, the deeper ones closed."""
    parts = []
    for event in trace:
        if event.kind == "enter":
            is_open = " open" if open_all or event.depth < TRACE_OPEN_DEPTH else ""
            parts.append(f'<details{is_open}><summary><code>{event.name}</code>'
                         f'<span>line {event.line}</span></summary><div class="kids">')
        elif event.kind == "exit":
            parts.append("</div></details>")
        else:                                  # a token that was read
            parts.append(f'<div class="tok">match <code>{escape(event.name)}</code></div>')
    return f'<div class="trace">{"".join(parts)}</div>'


def trace_summary(parser):
    """One line: how many calls, tokens and levels the trace has."""
    calls = sum(event.kind == "enter" for event in parser.trace)
    matches = sum(event.kind == "match" for event in parser.trace)
    deepest = max((event.depth for event in parser.trace), default=0)
    return (f'<div class="count">{plural(calls, "call")} of parse functions, '
            f'{plural(matches, "token")} matched, {deepest + 1} levels deep</div>')


def call_graph_dot(parser):
    """Which parse function called which, and how often. A function that calls
    itself gets a thick outline and a loop."""
    names = []                                 # in the order they were first called
    for event in parser.trace:
        if event.kind == "enter" and event.name not in names:
            names.append(event.name)
    lines = []
    for name in names:
        look = "recursive" if name in parser.self_calls else "function"
        lines.append(f'"{name}" [class={look}];')
    for (caller, called), count in parser.call_counts.items():
        look = "selfcall" if caller == called else "call"
        lines.append(f'"{caller}" -> "{called}" [label=" {count}", class={look}];')
    return "digraph calls {" + CALL_STYLE + "\n".join(lines) + "}"


# ----- Names, symbols and rules for the Grammar, FIRST / FOLLOW and LL(1) Table tabs -----

# "Textbook names": the expression rules get the letters of the textbook grammar
#     E -> T E'     E' -> + T E' | ε     T -> F T'     T' -> * F T' | ε     F -> ( E ) | id
TEXTBOOK_NAMES = {
    "Additive": "E", "Additive'": "E'",
    "Term": "T", "Term'": "T'",
    "Primary": "F", "Primary'": "F'", "Primary''": "F''",
}
# One switch in each of the three sub-tabs. They always show the same value.
NAME_SWITCHES = ["names_grammar", "names_sets", "names_table"]
# Finds a whole rule name: Term, but not the Term inside Term' or Terms.
NAME_PATTERN = re.compile(r"(?<![\w'])(" + "|".join(
    re.escape(name) for name in sorted(TEXTBOOK_NAMES, key=len, reverse=True)) + r")(?![\w'])")


def textbook_names():
    """Is "Textbook names" switched on?"""
    return bool(st.session_state.get(NAME_SWITCHES[0]))


def copy_names_switch(changed):
    """One switch was clicked: give the other two the same value."""
    for key in NAME_SWITCHES:
        st.session_state[key] = st.session_state[changed]


def names_switch(key):
    """The "Textbook names" switch of one sub-tab."""
    st.toggle("Textbook names", key=key, on_change=copy_names_switch, args=(key,),
              help="Show the expression rules with the letters E, T and F of the textbook.")


def rename(symbol, on):
    """The textbook letter of a rule name, when the switch is on."""
    return TEXTBOOK_NAMES.get(symbol, symbol) if on else symbol


def rename_text(text, on):
    """The same as rename, for every rule name inside a sentence."""
    if not on:
        return text
    return NAME_PATTERN.sub(lambda match: TEXTBOOK_NAMES[match.group(1)], text)


def names_legend():
    """What the letters mean: E = Additive ..."""
    items = "".join(f"<span><b>{short}</b> = {escape(name)}</span>"
                    for name, short in TEXTBOOK_NAMES.items())
    return f'<div class="legend names">{items}</div>'


def all_nonterminals(analysis):
    """Every rule name of every step, to tell them apart from the terminals."""
    names = set(analysis.original) | set(analysis.without_recursion) | set(analysis.final)
    for note in analysis.recursion_notes + analysis.factoring_notes + analysis.unreachable_notes:
        for line in note.before + note.after:
            names.add(line.split(f" {ARROW} ")[0])
    return names


def symbol_html(symbol, nonterminals, on):
    """One grammar symbol in its colour: rule name, token, or ε."""
    if symbol == EPSILON:
        return '<span class="g-eps" title="ε: the empty string">ε</span>'
    if symbol in nonterminals:
        return f'<span class="g-nt">{escape(rename(symbol, on))}</span>'
    return f'<span class="g-t">{escape(symbol)}</span>'


def rule_html(name, alternatives, nonterminals, on, number=None, used=False):
    """One rule (or one numbered production) as a line of coloured symbols."""
    right = ' <span class="g-or">|</span> '.join(
        " ".join(symbol_html(s, nonterminals, on) for s in alternative)
        or symbol_html(EPSILON, nonterminals, on)
        for alternative in alternatives)
    label = f'<span class="no">{number}</span>' if number is not None else ""
    look = ' class="used"' if used else ""
    return (f"<div{look}>{label}{symbol_html(name, nonterminals, on)} "
            f'<span class="g-or">{ARROW}</span> {right}</div>')


def rule_text(name, alternatives, on):
    """The same rule as plain text, which the search box looks in."""
    right = " | ".join(" ".join(rename(s, on) for s in alt) or EPSILON for alt in alternatives)
    return f"{rename(name, on)} {ARROW} {right}"


def split_rule(line):
    """A rule line of a note, "A → x y | ε", back into (A, [[x, y], []])."""
    name, right = line.split(f" {ARROW} ", 1)
    alternatives = []
    for alternative in right.split(" | "):
        symbols = alternative.split()
        alternatives.append([] if symbols == [EPSILON] else symbols)
    return name, alternatives


def rules_box(rows):
    """Rule lines in one box, or a quiet message when the search found none."""
    rows = "".join(rows)
    if not rows:
        return empty_box("No match", "No rule here has that text.")
    return f'<div class="rules">{rows}</div>'


def matches(query, text, on):
    """Does the search text appear in this rule? Both names count: with
    "Textbook names" on, E and Additive both find the rule E."""
    return not query or query in text.lower() or query in rename_text(text, on).lower()


def count_text(shown, total, word):
    """58 rules, or 3 of 58 rules while searching."""
    return plural(total, word) if shown == total else f"{shown} of {plural(total, word)}"


def alternative_html(alternative, nonterminals, on):
    """The symbols of one production in their colours, or ε when it is empty."""
    return (" ".join(symbol_html(s, nonterminals, on) for s in alternative)
            or symbol_html(EPSILON, nonterminals, on))


def stacked_rule_html(line, nonterminals, on):
    """A rule line of a note, "A → x | y", with every alternative on its own
    line: the name, then → x, and under it | y. A grid keeps the | under the →."""
    name, alternatives = split_rule(line)
    cells = []
    for i, alternative in enumerate(alternatives):
        left = symbol_html(name, nonterminals, on) if i == 0 else ""    # the name only once
        mark = ARROW if i == 0 else "|"
        cells.append(f'<span>{left}</span><span><span class="g-or">{mark}</span> '
                     f"{alternative_html(alternative, nonterminals, on)}</span>")
    return f'<div class="rule">{"".join(cells)}</div>'


def changes_list(notes, nonterminals, on, query):
    """The "Changed in this step" list: for every change, the rule, why, and
    its old rules → its new rules. Returns (HTML, how many changes are shown)."""
    items = []
    for number, note in enumerate(notes, start=1):
        words = " ".join([note.nonterminal, note.step, note.reason] + note.before + note.after)
        if not matches(query, words, on):
            continue
        old = "".join(stacked_rule_html(line, nonterminals, on) for line in note.before)
        new = "".join(stacked_rule_html(line, nonterminals, on) for line in note.after)
        items.append(
            f'<div class="note"><div class="head"><span class="no">{number}</span>'
            f'<b>{escape(rename(note.nonterminal, on))}</b></div>'
            f'<div class="why">{code_marks(rename_text(note.reason, on))}</div>'
            f'<div class="change"><div><span>Old</span><div class="rules">{old}</div></div>'
            '<span class="to" aria-label="becomes">→</span>'
            f'<div><span>New</span><div class="rules">{new or "<i>removed</i>"}</div></div>'
            "</div></div>")
    if not items:
        return empty_box("No match", "No change here has that text."), 0
    return (f'<details class="changes" open><summary>Changed in this step · '
            f'{count_text(len(items), len(notes), "change")}</summary>'
            f'<div class="notes">{"".join(items)}</div></details>'), len(items)


def used_productions(result):
    """The numbers of the productions that the LL(1) parser used for this
    program. They are at the start of an action: "103: Expr → OrExpr Expr'"."""
    numbers = set()
    if result is not None:
        for step in result["ll1"].steps:
            head = step.action.split(":")[0]
            if head.isdigit():
                numbers.add(int(head))
    return numbers


def set_text(symbols, analysis):
    """A FIRST or FOLLOW set in the order of the table columns, ε last."""
    order = analysis.terminals + [EPSILON]
    return "  ".join(symbol for symbol in order if symbol in symbols)


def first_follow_html(analysis, on):
    """The table Variable | First() | Follow(), the way the teacher writes it.
    A variable that can be empty has ε in its First()."""
    rows = ""
    for name in analysis.nonterminals:
        rows += (f'<tr><th scope="row">{escape(rename(name, on))}</th>'
                 f'<td class="code">{escape(set_text(analysis.first[name], analysis))}</td>'
                 f'<td class="code">{escape(set_text(analysis.follow[name], analysis))}</td></tr>')
    return ('<div class="scrollbox" tabindex="0"><table class="grid sets"><thead><tr>'
            '<th>Variable</th><th>First()</th><th>Follow()</th>'
            f'</tr></thead><tbody>{rows}</tbody></table></div>')


def conflict_banner(analysis):
    """Green when the table has no conflicts, red with every conflict if not."""
    if not analysis.conflicts:
        return ('<div class="banner good"><b>✓ 0 conflicts</b>Every cell of the table has '
                'at most one production, so the grammar is LL(1).</div>')
    cells = "".join(f'<code>M[{escape(name)}, {escape(terminal)}] = '
                    f'{" or ".join(str(n) for n in numbers)}</code>'
                    for (name, terminal), numbers in analysis.conflicts.items())
    return (f'<div class="banner bad"><b>✗ {plural(len(analysis.conflicts), "conflict")}</b>'
            f'These cells have more than one production: {cells}</div>')


def ll1_table_html(analysis, used_cells, used_only, on):
    """The table M[A, a]: a row for each non-terminal, a column for each
    terminal, and in each cell the number of the production to use. The cells
    that the current program used are highlighted. Hover a number to see the
    production. "Used rows only" also leaves out the columns that are empty."""
    rows = analysis.nonterminals
    columns = analysis.terminals
    if used_only:
        used_rows = {name for name, _ in used_cells}
        rows = [name for name in rows if name in used_rows]
        columns = [t for t in columns if any((name, t) in analysis.table for name in rows)]
    head = '<th scope="col" class="corner">A \\ a</th>' + "".join(
        f'<th scope="col">{escape(terminal)}</th>' for terminal in columns)
    body = ""
    for name in rows:
        cells = ""
        for terminal in columns:
            numbers = analysis.table.get((name, terminal))
            if not numbers:
                cells += "<td></td>"
                continue
            look = "used" if (name, terminal) in used_cells else ""
            if len(numbers) > 1:
                look += " conflict"
            hint = rename_text(" or ".join(analysis.production(n) for n in numbers), on)
            cells += (f'<td class="{look}" title="{escape(hint)}">'
                      f'{" / ".join(str(n) for n in numbers)}</td>')
        body += f'<tr><th scope="row">{escape(rename(name, on))}</th>{cells}</tr>'
    return ('<div class="scrollbox" tabindex="0"><table class="mtable">'
            f'<thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>')


def production_rule(action):
    """What the teacher writes in the "Production rule" column:
        "match $"           -> pop            (a terminal on top matched the input)
        "12: E → T E'"      -> E → T E'       (the rule, without its number)
        accept, error: ...  -> stay as they are"""
    if action.startswith("match "):
        return "pop"
    number, _, rule = action.partition(": ")
    if number.isdigit():
        return rule
    return action


def step_rows(steps, current):
    """Rows of the table Stack | Input | Production rule. The current step is
    marked with ▶ (and a colour), so it is not shown by colour alone."""
    rows = ""
    for step in steps:
        is_now = step.number == current
        mark = "▶ " if is_now else ""
        look = "now" if is_now else ""
        if step.action.startswith("error"):
            look += " failed"
        rows += (f'<tr class="{look}" title="step {step.number}">'
                 f'<td class="code">{mark}{escape(stack_text(step.stack))}</td>'
                 f'<td class="code">{escape(input_text(step.remaining, 8))}</td>'
                 f'<td class="code">{escape(production_rule(step.action))}</td></tr>')
    return ('<table class="grid steps"><thead><tr>'
            '<th>Stack (top first)</th><th>Input</th><th>Production rule</th></tr></thead>'
            f'<tbody>{rows}</tbody></table>')


def step_card(step):
    """The state at one step: the stack as boxes (the top one marked), the
    input that is left, and what the parser does."""
    stack = "".join(f'<span class="{"top" if i == 0 else ""}">{escape(symbol)}</span>'
                    for i, symbol in enumerate(step.stack))
    tokens = "".join(f'<span class="{"top" if i == 0 else ""}">{escape(show_token(token))}</span>'
                     for i, token in enumerate(step.remaining[:12]))
    if len(step.remaining) > 12:
        tokens += f'<span class="more">+{len(step.remaining) - 12} more</span>'
    return (f'<div class="stepcard"><div class="label">Stack, top first</div>'
            f'<div class="symbols">{stack}</div>'
            f'<div class="label">Input, next token first</div><div class="symbols">{tokens}</div>'
            f'<div class="label">Production rule</div>'
            f'<div class="action">{escape(production_rule(step.action))}</div></div>')


# ----- Parse trees: the same three views for both trees -----
@dataclass
class ViewNode:
    """One box of a tree as it is shown. Both parse trees are turned into
    ViewNodes first, so that one set of functions draws either of them as a
    picture, an outline or text."""
    title: str                     # the first line: VarDecl, Expr, IDENTIFIER ...
    detail: str = ""               # the second line: marks total, or the token
    kind: str = "statement"        # the CSS class that gives the colour
    children: list = field(default_factory=list)
    note: str = ""                 # a third line (Step 4: the attributes, marks = 7)
    tip: str = ""                  # the text shown when the mouse is over the box

    def label(self):
        text = f"{self.title} {self.detail}".strip()
        return f"{text}  [{self.note}]" if self.note else text


def rd_view(node):
    """The syntax tree of parser.py as ViewNodes. "VarDecl marks i" becomes the
    two lines VarDecl / marks i, like before."""
    title, _, detail = node.label().partition(" ")
    kind = "group" if isinstance(node, Group) else node_kind(node)
    return ViewNode(title, detail, kind,
                    [rd_view(child) for child in node.children() if child is not None])


def matched_nothing(node, nonterminals):
    """True for ε, and for a rule of the tree that only has ε below it."""
    if node.symbol == EPSILON:
        return True
    if node.symbol not in nonterminals or not node.children:
        return False
    return all(matched_nothing(child, nonterminals) for child in node.children)


def kept_children(node, nonterminals):
    """The children that Compact keeps: the ones that matched a token."""
    return [child for child in node.children if not matched_nothing(child, nonterminals)]


def chain_label(chain):
    """A folded chain of rules on two lines:  Expr → OrExpr  /  → … → Primary"""
    if len(chain) == 1:
        return chain[0], ""
    first = f"{chain[0]} {ARROW} {chain[1]}"
    if len(chain) == 2:
        return first, ""
    if len(chain) == 3:
        return first, f"{ARROW} {chain[2]}"
    return first, f"{ARROW} … {ARROW} {chain[-1]}"


def ll1_view(node, nonterminals, compact):
    """A tree of grammar symbols (the LL(1) tree, and since Step 3C also the
    LR and operator precedence trees) as ViewNodes. nonterminals: the rule
    names of its grammar. With compact, leave out ε and the rules that matched
    nothing, and fold a chain of rules that each have only one rule below them
    into one box: Expr → OrExpr → … → Primary."""
    if node.symbol == EPSILON:
        return ViewNode(EPSILON, kind="group")
    if node.symbol not in nonterminals:                      # a terminal
        if node.token is None:                               # not reached: after an error
            return ViewNode(node.symbol, kind="todo")
        detail = show_token(node.token) if node.token.value != node.symbol else ""
        return ViewNode(node.symbol, detail, "terminal")
    if not node.children:                                    # not reached: after an error
        return ViewNode(node.symbol, kind="todo")
    if not compact:
        return ViewNode(node.symbol, kind="nonterminal",
                        children=[ll1_view(child, nonterminals, False) for child in node.children])
    chain = [node.symbol]
    kept = kept_children(node, nonterminals)
    while len(kept) == 1 and kept[0].symbol in nonterminals and kept[0].children:
        node = kept[0]                                       # go one rule down the chain
        chain.append(node.symbol)
        kept = kept_children(node, nonterminals)
    title, detail = chain_label(chain)
    return ViewNode(title, detail, "nonterminal",
                    [ll1_view(child, nonterminals, True) for child in kept])


# ----- The LL(1) tree in the style of the notes -----
TREE_STYLES = ["Notes style", "With productions"]     # the first one is the default
NOTES_NAMES = {"IDENTIFIER": "id", "NUMBER": "num"}   # a token type as the notes write it
NOTES_LEGEND = ('<div class="legend"><span><i class="nonterminal"></i>Variables</span>'
                '<span><i class="terminal"></i>Terminals, the leaves (hover one to see its '
                "text in the program)</span><span>ε  the variable derives ε</span></div>")


def notes_view(node, nonterminals, compact):
    """The tree the way the notes draw it, as ViewNodes:
      - every box shows only its symbol (E, T, E', Statement ...)
      - every step of the derivation is drawn, so no level is skipped
      - a variable that derives ε gets an ε leaf under it
      - the terminals are the leaves (id, +, marks, $ ...); the mouse over a
        leaf shows its real text and where it is in the program
    With compact (for big programs): the parts that matched nothing are left
    out, and a chain of variables with one child each becomes one box,
    written  Expr … Primary  (the first and the last variable)."""
    if node.symbol == EPSILON:
        return ViewNode(EPSILON, kind="group", tip="ε: the empty string")
    if node.symbol not in nonterminals:                      # a terminal: a leaf
        name = NOTES_NAMES.get(node.symbol, node.symbol)
        if node.token is None:                               # not reached: after an error
            return ViewNode(name, kind="todo", tip="never reached: the parser stopped at an error")
        token = node.token
        return ViewNode(name, kind="terminal",
                        tip=f"{show_token(token)}  (line {token.line}, col {token.col})")
    if not node.children:                                    # not reached: after an error
        return ViewNode(node.symbol, kind="todo", tip="never reached: the parser stopped at an error")
    title, children = node.symbol, node.children
    if compact:
        chain = [node.symbol]
        children = kept_children(node, nonterminals)
        while len(children) == 1 and children[0].symbol in nonterminals and children[0].children:
            node = children[0]                               # go one variable down the chain
            chain.append(node.symbol)
            children = kept_children(node, nonterminals)
        if len(chain) > 1:
            title = f"{chain[0]} … {chain[-1]}"
    return ViewNode(title, kind="nonterminal", tip=title,
                    children=[notes_view(child, nonterminals, compact) for child in children])


def view_dot(root):
    """A ViewNode tree as DOT text, the language that Graphviz draws."""
    lines = []

    def add(view):
        """Add one box and everything below it. Returns its name in DOT."""
        name = f"n{len(lines)}"                              # every box needs its own name
        label = dot_text(view.title) + ("\\n" + dot_text(view.detail) if view.detail else "")
        if view.note:                                        # Step 4: the attributes
            label += "\\n" + dot_text(view.note)
        if view.kind == "group":                             # Condition, Body, ε: only text
            look = 'class=group, shape=plaintext, style=""'
        elif view.kind == "todo":                            # never reached: dashed
            look = 'class=todo, style="rounded,dashed"'
        else:
            look = f"class={view.kind}"
        if view.tip:                                         # the text under the mouse
            look += f', tooltip="{dot_escape(view.tip).replace("&", "&amp;")}"'
        lines.append(f'{name} [label="{label}", {look}];')
        for child in view.children:
            lines.append(f"{name} -> {add(child)};")
        return name

    add(root)
    return "digraph tree {" + TREE_STYLE + "\n".join(lines) + "}"


def outline_html(view, depth=0):
    """A ViewNode tree as boxes that open and close. A click on a box with
    children opens or closes them. The first levels are open."""
    if view.kind == "nonterminal":           # a folded chain stays in one box
        label = f'<span class="box {view.kind}">{escape(view.label())}</span>'
    else:
        tip = f' title="{escape(view.tip)}"' if view.tip else ""     # the text under the mouse
        label = f'<span class="box {view.kind}"{tip}>{escape(view.title)}</span>'
        if view.detail:
            label += f' <span class="detail">{escape(view.detail)}</span>'
        if view.note:                        # Step 4: the attributes of the SDD
            label += f' <span class="attr">{escape(view.note)}</span>'
    if not view.children:
        return f'<div class="leaf">{label}</div>'
    is_open = " open" if depth < OUTLINE_OPEN_DEPTH else ""
    inside = "".join(outline_html(child, depth + 1) for child in view.children)
    return f'<details{is_open}><summary>{label}</summary><div class="kids">{inside}</div></details>'


def view_lines(view, indent="", last=True, top=True):
    """A ViewNode tree as text lines, drawn like print_tree in ast_nodes.py."""
    if top:
        lines = [view.label()]
    else:
        lines = [indent + ("└── " if last else "├── ") + view.label()]
        indent += "    " if last else "│   "
    for i, child in enumerate(view.children):
        lines += view_lines(child, indent, i == len(view.children) - 1, False)
    return lines


# ----- The statements in the dropdown above a tree -----
# The parts of a node whose children are statements (the rest are expressions)
STATEMENT_PARTS = {"Body", "Otherwise", "Others"}


def rd_statements(tree):
    """Every statement inside a block, in the order of the program: the body
    of each function, and each Body, Otherwise and Others part below it."""
    found = []

    def visit(node):
        if isinstance(node, Function):
            statements = node.body
        elif isinstance(node, Group) and node.title in STATEMENT_PARTS:
            statements = node.nodes
        else:
            statements = []
        for child in node.children():
            if child is None:
                continue
            if any(child is statement for statement in statements):
                found.append(child)
            visit(child)

    visit(tree)
    return found


def first_token(node):
    """The first token below a node of the LL(1) tree, or None."""
    if node.token is not None:
        return node.token
    for child in node.children:
        token = first_token(child)
        if token is not None:
            return token
    return None


def ll1_statements(root):
    """Every Statement node of the LL(1) tree that was reached, in order."""
    found = []

    def visit(node):
        if node.symbol == "Statement" and first_token(node) is not None:
            found.append(node)
        for child in node.children:
            visit(child)

    visit(root)
    return found


def statement_label(source_lines, line, col):
    """The text in the dropdown: Line 4: study i ?<= 5 ["""
    code = source_lines[line - 1][col - 1:].strip()
    if len(code) > 48:
        code = code[:47] + "…"
    return f"Line {line}: {code}"


# ----- Pseudo-code of the parse functions -----
# Each parse function of parser.py follows one rule of the grammar. A plain
# name is a rule of the EBNF in SPEC.md. A text with "=" is a rule written
# here: for a helper that SPEC.md has no rule for, or where the function reads
# the rule a little differently than SPEC.md writes it (then it says how).
FUNCTION_RULES = {
    "parse_program": 'program = { top_level }',          # reads items up to the end of the file
    "parse_top_level": 'top_level = function | declaration',
    "parse_function": ('function = ( type | "free" ) ( "lecture" | IDENT ) '
                       '"<" [ param { ":" param } ] ">" block'),   # also the lecture
    "parse_param": "param",
    "parse_block": 'block = "[" statements "]"',
    "parse_statements": 'statements = { statement }',
    "parse_statement": ('statement = declaration | name_statement | incdec | promote | if_stmt'
                        ' | quiz | while_loop | do_while | roll | revise | output | answer'
                        ' | single_word'),
    "parse_declaration": "declaration",
    "parse_variable_rest": "variable_rest",
    "parse_array_rest": 'array_rest = "(" [ NUMBER ] ")" [ ":=" "(" [ expr_list ] ")" ] "$"',
    "parse_name_statement": 'name_statement = call "$" | target ( assignment | ( "+++" | "---" ) "$" )',
    "parse_assignment": 'assignment = ( ":=" | "++=" | "--=" | "**=" | "//=" | "%%=" ) expr "$"',
    "parse_target": "target",
    "parse_incdec": 'incdec = ( "+++" | "---" ) target "$"',      # the prefix form only
    "parse_promote": "promote",
    "parse_condition": 'condition = expr',
    "parse_if": 'if_stmt = "test" condition block { "retest" condition block } [ "otherwise" block ]',
    "parse_quiz": 'quiz = "quiz" condition "[" { option } [ "others" "=>" option_block ] "]"',
    "parse_option": 'option = "option" literal { ":" literal } "=>" option_block',
    "parse_option_block": 'option_block = block',
    "parse_literal": "literal",
    "parse_while": 'while_loop = "study" condition block',
    "parse_do_while": "do_while",
    "parse_roll": "roll",
    "parse_revise": "revise",
    "parse_output": "output",
    "parse_answer": "answer",
    "parse_single_word": 'single_word = ( "report" | "break" | "skip" ) "$"',
    "parse_expr": "expr", "parse_or": "or_expr", "parse_and": "and_expr",
    "parse_not": "not_expr", "parse_equality": "equality", "parse_relation": "relation",
    "parse_additive": "additive", "parse_term": "term", "parse_unary": "unary",
    "parse_power": "power", "parse_postfix": "postfix", "parse_primary": "primary",
    "parse_call": 'call = IDENT "<" [ expr_list ] ">"',
    "parse_expr_list": 'expr_list = expr { ":" expr }',
}
EBNF_TOKENS = {"IDENT": "IDENTIFIER", "NUMBER": "NUMBER", "TEXT": "TEXT"}
SPECIAL_NAMES = {"incdec": "IncDec"}     # a rule name that is not made of words
MAX_LISTED_TOKENS = 6                     # a bigger set is written as FIRST(Name)


@lru_cache(maxsize=1)
def pseudo_rules():
    """All the rules as (trees, texts): name -> parsed rule, name -> its text.
    First the EBNF of SPEC.md, then the rules of FUNCTION_RULES on top."""
    spec = (PROJECT_FOLDER / "SPEC.md").read_text(encoding="utf-8")
    block = spec.split("### Grammar (EBNF)")[1].split("```")[1]   # the first code block
    texts = []
    for line in block.splitlines():
        line = line.strip()
        if line.startswith("|") and texts:
            texts[-1] += " " + line               # a rule that goes on to the next line
        elif "=" in line:
            texts.append(line.rstrip(";").strip())
    texts += [rule for rule in FUNCTION_RULES.values() if "=" in rule]
    trees, rule_texts = {}, {}
    for text in texts:
        name, body = text.split("=", 1)
        trees[name.strip()] = parse_ebnf(body)
        rule_texts[name.strip()] = " ".join(text.split())
    return trees, rule_texts


def parse_ebnf(text):
    """EBNF text as a tree of tuples:
        ("lit", "x")    the token "x"        ("tok", t)    IDENT, NUMBER or TEXT
        ("name", n)     another rule         ("seq", [..]) one after the other
        ("alt", [..])   a | b                ("rep", x)    { x }     ("opt", x)  [ x ]"""
    words = re.findall(r'"[^"]*"|\w+|[{}\[\]()|]', text)
    position = 0

    def alternatives():
        nonlocal position
        options = [sequence()]
        while position < len(words) and words[position] == "|":
            position += 1
            options.append(sequence())
        return options[0] if len(options) == 1 else ("alt", options)

    def sequence():
        items = []
        while position < len(words) and words[position] not in ("|", ")", "]", "}"):
            items.append(item())
        return items[0] if len(items) == 1 else ("seq", items)

    def item():
        nonlocal position
        word = words[position]
        position += 1
        if word in ("{", "[", "("):
            inside = alternatives()
            position += 1                         # the closing bracket
            return {"{": ("rep", inside), "[": ("opt", inside), "(": inside}[word]
        if word.startswith('"'):
            return ("lit", word[1:-1])
        if word in EBNF_TOKENS:
            return ("tok", EBNF_TOKENS[word])
        return ("name", word)

    return alternatives()


def ebnf_first(node, rules):
    """FIRST of a part of an EBNF rule (ε: the part can be empty)."""
    kind = node[0]
    if kind in ("lit", "tok"):
        return {node[1]}
    if kind == "name":
        return ebnf_first(rules[node[1]], rules) if node[1] in rules else set()
    if kind == "alt":
        return set().union(*(ebnf_first(option, rules) for option in node[1]))
    if kind in ("rep", "opt"):
        return ebnf_first(node[1], rules) | {EPSILON}
    result = set()                                # seq: like first_of in grammar.py
    for part in node[1]:
        first = ebnf_first(part, rules)
        result |= first - {EPSILON}
        if EPSILON not in first:
            return result
    return result | {EPSILON}


def after_first(node, rules):
    """The tokens that can come right after the first token of a part.
    ε means: the part can end right after its first token."""
    kind = node[0]
    if kind in ("lit", "tok"):
        return {EPSILON}
    if kind == "name":
        return after_first(rules[node[1]], rules) if node[1] in rules else {EPSILON}
    if kind == "alt":
        return set().union(*(after_first(option, rules) for option in node[1]))
    if kind in ("rep", "opt"):
        result = after_first(node[1], rules)
        if kind == "rep" and EPSILON in result:   # the same part can come again
            result |= ebnf_first(node[1], rules)
        return result
    parts = node[1]                               # seq
    if not parts:
        return {EPSILON}
    rest = ("seq", parts[1:])
    result = after_first(parts[0], rules)
    if EPSILON in result:                         # the first part is over: the rest follows
        result = (result - {EPSILON}) | ebnf_first(rest, rules)
    if EPSILON in ebnf_first(parts[0], rules):    # the first part can be left out
        result |= after_first(rest, rules)
    return result


def literal_options(node, rules):
    """The tokens, if the part is only a choice between single tokens
    (like type = "marks" | "decimal" | "text" | "status"), or else None."""
    kind = node[0]
    if kind in ("lit", "tok"):
        return [node[1]]
    if kind == "name" and node[1] in rules:
        return literal_options(rules[node[1]], rules)
    if kind == "alt":
        tokens = []
        for option in node[1]:
            found = literal_options(option, rules)
            if found is None:
                return None
            tokens += found
        return tokens
    return None


def proc_name(rule):
    """The procedure for a rule: additive -> Additive, if_stmt -> IfStmt"""
    return SPECIAL_NAMES.get(rule) or "".join(part.capitalize() for part in rule.split("_"))


def leading_name(node):
    """The rule a part starts with, or None: for  term { ... }  it is term."""
    if node[0] == "name":
        return node[1]
    if node[0] == "seq" and node[1]:
        return leading_name(node[1][0])
    return None


def tokens_phrase(tokens, node):
    """= x,  in { x, y },  or for a big set  in FIRST(Name)"""
    order = classlang_analysis().terminals
    tokens = sorted(tokens - {EPSILON},
                    key=lambda t: order.index(t) if t in order else len(order))
    if len(tokens) == 1:
        return f"= {tokens[0]}"
    if len(tokens) <= MAX_LISTED_TOKENS:
        return "in { " + ", ".join(tokens) + " }"
    name = leading_name(node) if node is not None else None
    if name is not None:
        return f"in FIRST({proc_name(name)})"
    return "in { " + ", ".join(tokens[:5]) + ", … }"


def branch_tests(options, rules):
    """The test in front of each choice of an alternative. If two choices can
    start with the same token, the token after it decides (next = <), or else
    the function has to look further ahead ("a Function starts here")."""
    firsts = [ebnf_first(option, rules) - {EPSILON} for option in options]
    tests = []
    for i, option in enumerate(options):
        test = "lookahead " + tokens_phrase(firsts[i], option)
        rivals = [j for j in range(len(options)) if j != i and firsts[i] & firsts[j]]
        if rivals:
            second = after_first(option, rules)
            rival_second = set().union(*(after_first(options[j], rules) for j in rivals))
            if EPSILON in second or len(second) > MAX_LISTED_TOKENS:
                pass                              # tried after the others: nothing to add
            elif not second & rival_second:
                test += " and next " + tokens_phrase(second, None)
            else:
                test += f" and a {proc_name(leading_name(option) or 'part')} starts here"
        tests.append(test)
    return tests


def group_single_tokens(options, rules):
    """NUMBER | TEXT | "present" ...: choices next to each other that are each
    one token become one choice, so they share one test."""
    groups = []
    for option in options:
        single = literal_options(option, rules) is not None
        if single and groups and groups[-1][0]:
            groups[-1][1].append(option)
        else:
            groups.append((single, [option]))
    return [parts[0] if len(parts) == 1 else ("alt", parts) for _, parts in groups]


def pseudo_lines(node, rules, depth, guarded):
    """The pseudo-code lines for a part of a rule. guarded: a test in front
    has already checked the first token, so it is matched as the lookahead."""
    pad = "    " * depth
    options = literal_options(node, rules)
    if options is not None:                       # one token, or a choice of tokens
        if len(options) == 1:
            return [f"{pad}match({options[0]})"]
        if guarded:
            return [f"{pad}match(lookahead)"]
        return [f"{pad}match one of {{ {', '.join(options)} }}"]
    kind = node[0]
    if kind == "name":
        return [f"{pad}{proc_name(node[1])}()"]
    if kind == "seq":
        lines = []
        for i, part in enumerate(node[1]):
            lines += pseudo_lines(part, rules, depth, guarded and i == 0)
        return lines
    if kind in ("rep", "opt"):
        word = "while" if kind == "rep" else "if"
        test = "lookahead " + tokens_phrase(ebnf_first(node[1], rules), node[1])
        return [f"{pad}{word} {test}"] + pseudo_lines(node[1], rules, depth + 1, True)
    options = group_single_tokens(node[1], rules)  # alt: if / else if / else error
    lines = []
    for i, (option, test) in enumerate(zip(options, branch_tests(options, rules))):
        lines.append(f"{pad}{'if' if i == 0 else 'else if'} {test}")
        lines += pseudo_lines(option, rules, depth + 1, True)
    return lines + [f"{pad}else", f"{pad}    error()"]


def pseudo_html(lines):
    """The lines with the first word (procedure, while, if, else) in bold and
    every call of a procedure in the colour of the rule names. Each line is a
    div that knows its depth (--d), so a long line that wraps stays indented."""
    html = []
    for line in lines:
        depth = (len(line) - len(line.lstrip())) // 4     # 4 spaces for each level
        text = escape(line.strip())
        text = re.sub(r"\b([A-Z][A-Za-z]*)\(\)", r'<span class="g-nt">\1</span>()', text)
        text = re.sub(r"^(procedure|while|else if|if|else)\b", r"<b>\1</b>", text)
        html.append(f'<div style="--d: {depth}">{text}</div>')
    return "".join(html)


def pseudo_cards(parser):
    """One card for every parse function that this program used, in the order
    they were first called. The pseudo-code is made from the function's rule."""
    trees, texts = pseudo_rules()
    calls = Counter(event.name for event in parser.trace if event.kind == "enter")
    order = list(dict.fromkeys(event.name for event in parser.trace if event.kind == "enter"))
    cards = ""
    for function in order:
        rule = FUNCTION_RULES.get(function)
        if rule is None:
            continue
        name = rule.split("=")[0].strip()
        lines = [f"procedure {proc_name(name)}()"] + pseudo_lines(trees[name], trees, 1, False)
        cards += (f'<div class="pseudo"><div class="head"><code>{function}</code>'
                  f'<span>{plural(calls[function], "call")}</span></div>'
                  f'<div class="rule">{escape(texts[name])}</div>'
                  f'<div class="code">{pseudo_html(lines)}</div></div>')
    return f'<div class="pseudos">{cards}</div>'


# ----- The teacher's method on the Recursive Descent sub-tab -----
# Step 1 check ambiguity, step 2 remove left recursion, step 3 check that it
# is deterministic (left factoring if needed), then the pseudo-code: one
# function for every variable.
MAX_GUARD_TOKENS = 3        # a test with more tokens is written  input in { ... }


@lru_cache(maxsize=1)
def expression_analysis():
    """The LL(1) steps of grammar.py run on the small expression grammar of the
    LR tabs (E, T, F). Made once, then remembered."""
    return analyze(lr.EXPRESSION_GRAMMAR)


def lesson_parts(choice):
    """The analysis (steps 2 and 3) and the CLR(1) table (step 1) of the chosen grammar."""
    if choice == GRAMMAR_CHOICES[0]:
        return expression_analysis(), lr.expression_tables()["CLR(1)"]
    return classlang_analysis(), lr.classlang_tables()["CLR(1)"]


def ambiguity_html(clr):
    """Step 1. A grammar is ambiguous when one input has two parse trees.
    A grammar whose CLR(1) table has no conflicts is LR(1), and an LR(1)
    grammar is never ambiguous: so that table is our test."""
    if not clr.conflicts:
        return ('<div class="banner good"><b>✓ Not ambiguous</b>The CLR(1) table of this grammar '
                "has 0 conflicts. A grammar like that gives exactly one parse tree for every "
                "input, so it is not ambiguous.</div>")
    return (f'<div class="banner bad"><b>✗ Maybe ambiguous</b>The CLR(1) table has '
            f'{plural(len(clr.conflicts), "conflict")}, so this test cannot prove that the '
            "grammar is not ambiguous.</div>")


def recursion_rule_html():
    """Step 2: the textbook rule  A → Aα | β  becomes  A → βA',  A' → ε | αA'."""
    names = {"A", "A'"}                                     # the variables of the rule
    old = stacked_rule_html("A → A α | β", names, False)
    new = (stacked_rule_html("A → β A'", names, False)
           + stacked_rule_html("A' → ε | α A'", names, False))
    return ('<div class="notes"><div class="note"><div class="head"><b>The rule</b></div>'
            '<div class="why">α is what comes after A in the left-recursive production; '
            "β is a production that does not start with A.</div>"
            f'<div class="change"><div><span>Left-recursive</span><div class="rules">{old}</div></div>'
            '<span class="to" aria-label="becomes">→</span>'
            f'<div><span>Becomes</span><div class="rules">{new}</div></div></div></div></div>')


def grammar_box(grammar, nonterminals):
    """A whole grammar as rule lines in one box that scrolls when it is long."""
    rows = "".join(rule_html(name, alternatives, nonterminals, False)
                   for name, alternatives in grammar.items())
    return f'<div class="scrollbox lessonbox" tabindex="0">{rules_box([rows])}</div>'


def guard(tokens):
    """The test of an if:  input == 'a'  or  input == 'a' || input == 'b',
    and for a big set  input in { 'a', 'b', ... }.  EOF has no quotes."""
    names = [END if token == END else f"'{token}'" for token in tokens]
    if len(names) <= MAX_GUARD_TOKENS:
        return " || ".join(f"input == {name}" for name in names)
    return "input in { " + ", ".join(names) + " }"


def symbol_code(symbol, variables):
    """The teacher's rule:  terminal → if (input == x) input++;   variable → function call"""
    if symbol in variables:
        return f"{symbol}();"
    return f"if (input == '{symbol}') input++;"


def production_code(symbols, variables):
    """The code of one production. When it starts with a terminal, that
    terminal is the test and the rest goes inside its braces:
        E → i E'   gives   if (input == 'i') { input++; E'(); }"""
    if symbols and symbols[0] not in variables:
        inside = ["input++;"] + [symbol_code(s, variables) for s in symbols[1:]]
        return f"if (input == '{symbols[0]}') {{ {' '.join(inside)} }}"
    return " ".join(symbol_code(s, variables) for s in symbols)


def start_tokens(name, symbols, analysis):
    """The tokens that make the parser pick this production: the columns of
    its number in the LL(1) table."""
    number = analysis.productions.index((name, symbols)) + 1    # numbered from 1
    return [t for t in analysis.terminals if number in analysis.table.get((name, t), [])]


def function_lines(name, analysis):
    """The function of one variable. One production: one line, like
        E() { T(); E'(); }
    Several: one line for each, joined by else. An ε production adds no code:
    when no test is true, the function returns without reading anything."""
    variables = analysis.final
    alternatives = analysis.final[name]
    if len(alternatives) == 1:
        return [f"{name}() {{ {production_code(alternatives[0], variables)} }}"]
    lines = [f"{name}() {{"]
    for symbols in alternatives:
        if not symbols:
            continue                                   # the ε production: written below
        code = production_code(symbols, variables)
        if symbols[0] in variables:                    # starts with a variable: test its tokens
            code = f"if ({guard(start_tokens(name, symbols, analysis))}) {{ {code} }}"
        word = "" if len(lines) == 1 else "else "     # the first test is a plain if
        lines.append(f"    {word}{code}")
    if [] in alternatives:
        lines.append(f"    // else {name} → ε: read nothing")
    lines.append("}")
    return lines


def teacher_pseudo_lines(analysis):
    """Main() first, then one function for every variable, in grammar order."""
    start = analysis.nonterminals[0]
    lines = [f"Main() {{ {start}(); if (input == EOF) parsing successful }}"]
    for name in analysis.final:
        lines += function_lines(name, analysis)
    return lines


def teacher_pseudo_html(analysis):
    """The "Pseudo-code" card: the rule above, the code, the note under it.
    Function names get the colour of the variables, if and else are bold."""
    html = ""
    for line in teacher_pseudo_lines(analysis):
        depth = (len(line) - len(line.lstrip())) // 4         # 4 spaces for each level
        text = escape(line.strip(), quote=False)              # keeps the ' of E'
        text = re.sub(r"([A-Za-z]\w*'*)\(\)", r'<span class="g-nt">\1</span>()', text)
        text = re.sub(r"\b(if|else)\b", r"<b>\1</b>", text)
        html += f'<div style="--d: {depth}">{text}</div>'
    count = plural(len(analysis.final) + 1, "function")
    return (f'<div class="pseudo teacher"><div class="head"><code>Pseudo-code</code><span>{count}</span></div>'
            '<div class="rule">terminal → if (input == x) input++;&nbsp;&nbsp;&nbsp;variable → function call</div>'
            f'<div class="code">{html}</div></div>'
            '<p class="hint">We check EOF, not $, because $ ends a statement in ClassLang.</p>')


def rd_lesson():
    """The teacher's 3 steps for the chosen grammar, in order, then the pseudo-code."""
    choice = st.segmented_control("Grammar", GRAMMAR_CHOICES, default=GRAMMAR_CHOICES[0],
                                  required=True, key="rd_lesson_grammar",
                                  label_visibility="collapsed")
    analysis, clr = lesson_parts(choice)
    nonterminals = all_nonterminals(analysis)

    with st.expander("Step 1: Check ambiguity", expanded=True):
        st.html('<p class="lesson">A grammar is ambiguous when one input has two parse trees. '
                "A parser cannot choose between them, so we check this first. The grammar:</p>"
                + grammar_box(analysis.original, nonterminals) + ambiguity_html(clr))

    notes = analysis.recursion_notes
    with st.expander(f"Step 2: Remove left recursion · {plural(len(notes), 'change')}",
                     expanded=True):
        changes = (changes_list(notes, nonterminals, False, "")[0] if notes else
                   '<div class="banner good"><b>✓ No left recursion</b>No variable starts '
                   "with itself, so nothing changes.</div>")
        st.html('<p class="lesson">A function that calls itself first, before reading a token, '
                "never stops. So every left-recursive rule is rewritten with this rule:</p>"
                + recursion_rule_html() + changes)

    notes = analysis.factoring_notes
    with st.expander(f"Step 3: Check deterministic, left factoring if needed · "
                     f"{plural(len(notes), 'change')}", expanded=True):
        if notes:
            verdict = (f'<div class="banner note"><b>Not deterministic yet</b>Some productions of one '
                       f"variable start the same way, so one token cannot choose. Left factoring "
                       f"takes the common start out ({plural(len(notes), 'change')}).</div>"
                       + changes_list(notes, nonterminals, False, "")[0])
        else:
            verdict = ('<div class="banner good"><b>✓ Deterministic</b>No two productions of one '
                       "variable start with the same symbol, so one look at the input picks the "
                       "production. No left factoring is needed.</div>")
        st.html('<p class="lesson">Deterministic means: one look at the next token tells which '
                "production to use.</p>" + verdict
                + '<p class="count tablehead">The grammar after the 3 steps</p>'
                + grammar_box(analysis.final, nonterminals))

    with st.expander("Pseudo-code", expanded=True):
        st.html(teacher_pseudo_html(analysis))


# The teacher's steps of the LL(1) algorithm, and the sub-tab that shows each one
LL1_STEPS = [("Check ambiguity", "Recursive Descent"),
             ("Check left recursion", "Grammar"),
             ("Check non-determinism and left factor", "Grammar"),
             ("FIRST and FOLLOW", "FIRST / FOLLOW"),
             ("Build the LL(1) table (a conflict = not LL(1))", "LL(1) Table"),
             ("Run the stack", "LL(1) Stack"),
             ("Parse tree", "LL(1) Tree")]


def algo_steps(here):
    """The "Steps of Algo" list. here: the numbers of the steps this sub-tab
    shows; they are marked with ◀ (and a colour)."""
    items = ""
    for number, (text, tab) in enumerate(LL1_STEPS, start=1):
        look = ' class="now"' if number in here else ""
        mark = " ◀ this tab" if number in here else ""
        items += f'<li{look}>{escape(text)} <span class="hint">({escape(tab)}){mark}</span></li>'
    with st.expander("Steps of Algo", expanded=4 in here):
        st.html(f'<ol class="algo">{items}</ol>')


def step_by(amount):
    """Prev and Next: move the stack table one step, but not past the ends."""
    steps = st.session_state.result["ll1"].steps
    st.session_state.ll1_step = min(max(st.session_state.ll1_step + amount, 1), len(steps))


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
    tabs = st.tabs(["Lexical", "Parser", "Semantic", "Errors", "Symbol Table",
                    "Intermediate Code", "Optimizer", "Target Code", "Reference"])

    with tabs[0]:
        lexical_tabs(result)               # Step 2B: the tokens and the DFA

    with tabs[1]:
        parser_tabs(result)

    with tabs[2]:
        semantic_tabs(result)              # Step 4: the semantic analyzer

    with tabs[3]:
        if result is None:
            st.html(empty_box("Not checked yet", "Press Compile to look for errors."))
        else:
            errors = result["errors"]
            messages = errors.sorted_messages()
            if messages:
                st.html("".join(issue_box(errors, message) for message in messages)
                        + f'<div class="count">{errors.summary()}</div>')
            else:
                st.html(empty_box("No errors", "The tokenizer, the parser and the semantic "
                                               "analyzer found no mistakes."))

    with tabs[4]:
        symbol_table_tab(result)           # Step 4: the chained symbol tables

    # The phases that are not built yet
    for tab, name, step in [(tabs[5], "Intermediate Code", 5), (tabs[6], "Optimizer", 6),
                            (tabs[7], "Target Code", 7)]:
        with tab:
            st.html(empty_box(name, f"Coming in Step {step}"))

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


def parser_tabs(result):
    """The Parser tab: a switch between the top-down parsers (Step 3B) and the
    bottom-up parsers (Step 3C), then the sub-tabs of the one chosen."""
    family = st.segmented_control("Parsers", ["Top-down", "Bottom-up"], default="Top-down",
                                  required=True, key="parser_family",
                                  label_visibility="collapsed")
    if family == "Top-down":
        top_down_tabs(result)
    else:
        bottom_up_tabs(result)


def top_down_tabs(result):
    """Step 3B: the real parser and the textbook LL(1) analysis."""
    analysis = classlang_analysis()            # the same for every program
    with st.container(key="parser-tabs"):
        tabs = st.tabs(["Recursive Descent", "Grammar", "FIRST / FOLLOW", "LL(1) Table",
                        "LL(1) Stack", "LL(1) Tree"])

    with tabs[0]:
        rd_lesson()                            # the teacher's 3 steps and the pseudo-code
        if result is None:
            st.html(empty_box("No parse tree yet", "Press Compile to see the tree, the "
                                                   "trace, the call graph and the parse functions."))
        else:
            recursive_descent_tab(result)

    with tabs[1]:
        algo_steps([2, 3])
        grammar_tab(analysis, result)

    with tabs[2]:
        algo_steps([4])
        names_switch("names_sets")
        hint = '<p class="hint">ε in FIRST means the rule can be empty. EOF is the end of the program.</p>'
        st.html(hint + (names_legend() if textbook_names() else "")
                + first_follow_html(analysis, textbook_names()))

    with tabs[3]:
        algo_steps([5])
        table_tab(analysis, result)

    with tabs[4]:
        algo_steps([6])
        if result is None:
            st.html(empty_box("No steps yet", "Press Compile to run the LL(1) parser."))
        else:
            ll1_stack_tab(result)

    with tabs[5]:
        algo_steps([7])
        ll1_tree_tab(analysis, result)         # the example works before Compile too


def tree_viewer(prefix, choices, make_view, legend, extra=None):
    """A parse tree with its controls: which part, which view, which size.
    prefix ("rd", "ll1", "slr1" ...) keeps the keys of the trees apart.
    choices: (text, node) pairs, "Whole program" first.
    make_view turns the chosen node into a ViewNode tree.
    extra, if given, adds a control to the row (the Compact switch)."""
    if st.session_state.get(f"{prefix}_part", 0) >= len(choices):
        st.session_state[f"{prefix}_part"] = 0       # another program: fewer parts
    part = 0
    if len(choices) > 1:                             # one part only: no menu to choose from
        part = st.selectbox("Part of the program", range(len(choices)), key=f"{prefix}_part",
                            format_func=lambda i: choices[i][0])
    with st.container(key=f"{prefix}-controls", horizontal=True, vertical_alignment="center"):
        view = st.segmented_control("View", ["Picture", "Outline", "Text"], default="Picture",
                                    required=True, key=f"{prefix}_view",
                                    label_visibility="collapsed")
        size = "Fit to screen"
        if view == "Picture":
            size = st.segmented_control("Size", ["Fit to screen", "Actual size"],
                                        default="Fit to screen", required=True,
                                        key=f"{prefix}_size", label_visibility="collapsed")
        if extra is not None:
            extra()
    tree = make_view(choices[part][1])
    if view == "Picture":
        st.html(legend)
        # The CSS finds the tree by the key of its container
        css = "tree" if prefix == "rd" else f"{prefix}-tree"
        with st.container(key=f"{css}-fit" if size == "Fit to screen" else f"{css}-actual"):
            st.graphviz_chart(view_dot(tree))
    elif view == "Outline":
        st.html(legend + f'<div class="outline" tabindex="0">{outline_html(tree)}</div>')
    else:
        st.code("\n".join(view_lines(tree)), language=None)


def recursive_descent_tab(result):
    """The parse tree of parser.py, its trace, its call graph and the pseudo-code."""
    parser = result["parser"]
    lines = result["source"].split("\n")
    st.html("<h3>Parse tree of this program</h3>")
    statements = [(statement_label(lines, node.line, node.col), node)
                  for node in rd_statements(result["tree"])]
    tree_viewer("rd", [("Whole program", result["tree"])] + statements, rd_view, tree_legend())

    st.html("<h3>Trace</h3>" + trace_summary(parser))
    open_all = st.toggle("Open every level", key="trace_open_all")
    st.html(trace_html(parser.trace, open_all))

    st.html("<h3>Call graph</h3>"
            '<p class="hint">An arrow goes from a parse function to a function it called; '
            "the number is how many times. A thick outline and a loop mark a function "
            "that calls itself"
            + (": " + ", ".join(f"<code>{name}</code>" for name in sorted(parser.self_calls))
               if parser.self_calls else " (none in this program)") + ".</p>")
    with st.container(key="callgraph"):
        st.graphviz_chart(call_graph_dot(parser))

    st.html("<h3>Parse functions of parser.py</h3>"
            '<p class="hint">One card for each parse function this program used, in the order '
            "they were first called. Each card is made from the grammar rule above its code: "
            "<b>lookahead</b> is the current token, <b>next</b> the token after it.</p>"
            + pseudo_cards(parser))


# ----- The Grammar sub-tab, written like a lesson -----

# What every step does and why, in one plain sentence each. `code` is shown as code.
STEP_TEXT = {
    "original": "The grammar of SPEC.md written as rules, the textbook way: a list repeats "
                "on the left, and an optional part is two alternatives. Every step below "
                "starts from here.",
    "recursion": "Left recursion: a rule like `Statements → Statements Statement` makes a "
                 "top-down parser loop forever, so we rewrite it to repeat on the right.",
    "substitution": "Substitution: `Assignment`, `IncDec` and `Call` can all start with a "
                    "name, but that is hidden inside each rule. We put the rule's own "
                    "productions in its place, so the shared start can be seen and taken "
                    "out by left factoring.",
    "factoring": "Left factoring: when two productions start the same way, one token is not "
                 "enough to choose between them, so we take the common start out once and "
                 "move the different endings into a new rule.",
    "unreachable": "Unreachable rules: after substitution, no rule uses some rules any more "
                   "(`Assignment`, for example), so we delete them.",
    "final": "The grammar the LL(1) parser uses: one look at the next token always tells it "
             "which production to take. The numbers are the ones in the LL(1) table.",
}

# The token types of each row of the "ClassLang at a glance" card
OPERATOR_TYPES = [token_file.TokenType.ARITH, token_file.TokenType.INCDEC,
                  token_file.TokenType.ASSIGN, token_file.TokenType.COMPARE,
                  token_file.TokenType.JOIN]
DELIMITER_TYPES = [token_file.TokenType.END, token_file.TokenType.BRACKET,
                   token_file.TokenType.SEPARATOR, token_file.TokenType.ARROW]


def symbols_of(types):
    """The symbols of tokens.py that have one of these token types, as
    (symbol, its token type), in the order of the types."""
    return [(symbol, kind.value) for kind in types
            for symbol, symbol_type in token_file.SYMBOL_TYPES.items() if symbol_type == kind]


def glance_card():
    """The card "ClassLang at a glance": the reserved words, the operators and
    the delimiters as small chips. Everything comes from compiler/tokens.py, so
    the card always matches the tokenizer. Hover a chip to see what it is."""
    words = [(word, f"C++: {cpp}", "t-type" if word in token_file.TYPES else "t-keyword")
             for word, cpp in token_file.RESERVED_WORDS.items()]
    operators = [(symbol, kind, "t-operator") for symbol, kind in symbols_of(OPERATOR_TYPES)]
    delimiters = [(symbol, kind, "") for symbol, kind in symbols_of(DELIMITER_TYPES)]
    delimiters += [(token_file.TEXT_QUOTE, "starts and ends a text", ""),
                   (token_file.COMMENT_MARK, "starts a note (a comment)", "")]
    rows = [("Reserved words", "Words you cannot use as names", words),
            ("Operators", "Symbols that do maths, compare, join text or store a value", operators),
            ("Delimiters and punctuation",
             "Marks that end a line, hold a block, inputs or a list, and separate the parts",
             delimiters)]
    html = ""
    for title, label, items in rows:
        chips = "".join(f'<code class="chip {look}" title="{escape(tip)}">{escape(symbol)}</code>'
                        for symbol, tip, look in items)
        html += (f'<div class="glance-row"><div class="glance-head"><b>{title}</b>'
                 f'<span class="count">{len(items)}</span><span class="hint">{label}</span></div>'
                 f'<div class="chips">{chips}</div></div>')
    return f'<section class="glance"><h3>ClassLang at a glance</h3>{html}</section>'


def replay(analysis, grammar, notes):
    """The grammar after some changes. Each note lists its rules before and
    after the change: put the after rules in, take out the rules it removed,
    then put every new rule right after the rule it was made from."""
    grammar = dict(grammar)
    for note in notes:
        after = dict(split_rule(line) for line in note.after)
        for line in note.before:
            name = split_rule(line)[0]
            if name not in after:
                grammar.pop(name, None)         # an unreachable rule: removed
        grammar.update(after)                   # changed rules and new rules
    return tidy_order(grammar, list(analysis.original))


def grammar_table(grammar, nonterminals, on, query, numbered=False, used=frozenset(),
                  only_used=False):
    """A whole grammar as a table, Rule | Productions, one row per rule. Each
    alternative is on its own line: the first starts with →, the others with |.
    numbered: the final grammar, with the production numbers of the LL(1) table,
    the "used" highlight, and the search and filter working per production.
    Returns (HTML, how many rules are shown)."""
    rows = []
    number = 0                                  # counts every production, shown or not
    for name, alternatives in grammar.items():
        lines = []                              # (number, production) of this row
        for alternative in alternatives:
            number += 1
            if numbered and only_used and number not in used:
                continue
            if numbered and not matches(query, rule_text(name, [alternative], False), on):
                continue
            lines.append((number, alternative))
        if not numbered and not matches(query, rule_text(name, alternatives, False), on):
            lines = []                          # a step table: the whole rule must match
        if not lines:
            continue
        cells = ""
        for i, (n, alternative) in enumerate(lines):
            label = f'<span class="no">{n}</span>' if numbered else ""
            look = ' class="used" title="used by this program"' if numbered and n in used else ""
            mark = ARROW if i == 0 else "|"
            cells += (f'<div{look}>{label}<span class="g-or">{mark}</span> '
                      f"{alternative_html(alternative, nonterminals, on)}</div>")
        row_used = numbered and any(n in used for n, _ in lines)
        row_look = ' class="used"' if row_used else ""     # the row of a used rule
        rows.append(f'<tr{row_look}><th scope="row">{symbol_html(name, nonterminals, on)}</th>'
                    f"<td>{cells}</td></tr>")
    if not rows:
        return empty_box("No match", "No rule here has that text."), 0
    kind = "grid grammar numbered" if numbered else "grid grammar"
    return (f'<div class="scrollbox" tabindex="0"><table class="{kind}"><thead><tr>'
            '<th scope="col">Rule</th><th scope="col">Productions</th></tr></thead>'
            f'<tbody>{"".join(rows)}</tbody></table></div>'), len(rows)


def return_type_why():
    """A small "Why?" note, closed at first: why Return type is written inside
    Function. Its last line keeps the exact conflict for the teacher."""
    conflict = lr.return_type_conflict()
    if conflict is None:                        # only if the old grammar is gone
        return ""
    return ('<details class="whynote"><summary>Why? Return type is written inside Function'
            "</summary><p>Return type was written as its own rule. That made the bottom-up "
            "parsers unable to decide between a declaration and a function until 2 tokens "
            "later, so we wrote it directly inside Function. The language did not change, "
            "only how the grammar is written.</p>"
            '<p class="hint">For the teacher: with <code>ReturnType → Type | free</code>, '
            f"CLR(1) had a {escape(conflict.kind)} conflict in state {conflict.state} on "
            f"<code>{escape(conflict.symbol)}</code>: {escape(' / '.join(conflict.actions))} "
            f"({escape('; '.join(conflict.reductions))}).</p></details>")


def step_section(title, text, grammar, notes, nonterminals, on, query, extra="",
                 table_label="The whole grammar after this step"):
    """One numbered step that opens and closes: the sentence that says what it
    does and why, the rules it changed (old → new), then the whole grammar.
    notes is None for step 1, which changes nothing. grammar is None for a step
    whose grammar is the final one (step 5): then no table is shown."""
    header, table = title, ""
    if grammar is not None:
        table, shown = grammar_table(grammar, nonterminals, on, query)
        header += f" · {count_text(shown, len(grammar), 'rule')}"
        table = f'<p class="count tablehead">{table_label}</p>' + table
    changes = ""
    if notes is not None:
        changes, count = changes_list(notes, nonterminals, on, query)
        header += f" · {count_text(count, len(notes), 'change')}"
    with st.expander(header, expanded=True):
        st.html(f'<p class="lesson">{code_marks(text)}</p>' + extra + changes + table)


def grammar_tab(analysis, result):
    """The grammar as a lesson: the words and symbols of ClassLang, then every
    step in order, each with what it does, what it changed and the whole grammar."""
    on = textbook_names()
    used = used_productions(result)
    nonterminals = all_nonterminals(analysis)
    st.html(glance_card())

    only_used = False
    with st.container(key="grammar-controls", horizontal=True, vertical_alignment="center"):
        names_switch("names_grammar")
        if result is not None:
            choice = st.segmented_control("Rules", ["All rules", "Rules used by this program"],
                                          default="All rules", required=True,
                                          key="grammar_filter", label_visibility="collapsed",
                                          help="Works on the final LL(1) grammar (step 6).")
            only_used = choice == "Rules used by this program"
        query = st.text_input("Search the productions", key="grammar_search", live=True,
                              placeholder="Search, e.g. Expr or ++", icon=":material/search:",
                              label_visibility="collapsed").strip().lower()

    legend = ('<span><span class="g-nt">Expr</span> non-terminal</span>'
              '<span><span class="g-t">marks</span> terminal (a token)</span>'
              '<span><span class="g-eps">ε</span> empty</span>')
    if result is not None:
        legend += (f'<span><span class="used-key">used</span> used by '
                   f'{escape(st.session_state.program)} ({plural(len(used), "production")})</span>')
    st.html(f'<div class="legend">{legend}</div>' + (names_legend() if on else ""))

    # Steps 3 and 4 take turns in grammar.py: after each substitution, left
    # factoring runs again. So each step lists only its own changes, and the
    # table of step 3 is the grammar right after the last substitution.
    factoring = analysis.factoring_notes
    substitutions = [note for note in factoring if note.step == "Substitution"]
    left_factoring = [note for note in factoring if note.step == "Left factoring"]
    last = max(i for i, note in enumerate(factoring) if note.step == "Substitution")
    after_substitution = replay(analysis, analysis.without_recursion, factoring[:last + 1])
    after_factoring = replay(analysis, analysis.without_recursion, factoring)

    step_section("1. Original grammar", STEP_TEXT["original"], analysis.original, None,
                 nonterminals, on, query, extra=return_type_why(),
                 table_label="The whole grammar")
    step_section("2. Left recursion removed", STEP_TEXT["recursion"],
                 analysis.without_recursion, analysis.recursion_notes, nonterminals, on, query)
    step_section("3. Substitution", STEP_TEXT["substitution"], after_substitution,
                 substitutions, nonterminals, on, query,
                 table_label="The whole grammar right after the last substitution. Left "
                             "factoring runs between the substitutions, so some of its "
                             "changes are already in.")
    step_section("4. Left factoring", STEP_TEXT["factoring"], after_factoring, left_factoring,
                 nonterminals, on, query)
    step_section("5. Unreachable rules removed", STEP_TEXT["unreachable"], None,
                 analysis.unreachable_notes, nonterminals, on, query)

    # The final LL(1) grammar: numbered, with the "used" highlight and filter
    left_out = ("Nothing was left out: every construct of SPEC.md is in the grammar."
                if not analysis.left_out else
                "Left out: " + "; ".join(f"{name} ({why})" for name, why in analysis.left_out))
    table, _ = grammar_table(analysis.final, nonterminals, on, query, numbered=True,
                             used=used, only_used=only_used)
    shown = sum(1 for n, (name, symbols) in enumerate(analysis.productions, start=1)
                if (not only_used or n in used)
                and matches(query, rule_text(name, [symbols], False), on))
    total = len(analysis.productions)
    header = (f"6. Final LL(1) grammar · {plural(len(analysis.final), 'rule')} · "
              f"{count_text(shown, total, 'production')}")
    with st.expander(header, expanded=True):
        st.html(f'<p class="lesson">{code_marks(STEP_TEXT["final"])} {left_out}</p>' + table)


def table_tab(analysis, result):
    """The LL(1) table M, with the cells of this program highlighted."""
    st.html(conflict_banner(analysis))
    used = result["ll1"].used_cells if result is not None else set()
    used_only = False
    with st.container(key="table-controls", horizontal=True, vertical_alignment="center"):
        if result is not None:
            view = st.segmented_control("Rows", ["Used rows only", "Full table"],
                                        default="Used rows only", required=True,
                                        key="table_view", label_visibility="collapsed")
            used_only = view == "Used rows only"
        names_switch("names_table")
    on = textbook_names()
    if result is None:
        st.html('<p class="hint">Press Compile to highlight the cells your program uses.</p>')
    else:
        st.html(f'<p class="hint"><b class="used-key">12</b> = a cell used by '
                f'{escape(st.session_state.program)} ({plural(len(used), "cell")}). '
                "Hover a number to see its production.</p>")
    st.html((names_legend() if on else "") + ll1_table_html(analysis, used, used_only, on))


def tree_style_controls():
    """The style of the LL(1) tree, and its Compact switch. Notes style starts
    with Compact off (every step drawn); With productions, the old view,
    starts with it on. Each style has its own switch, so each keeps its default."""
    style = st.segmented_control("Style", TREE_STYLES, default=TREE_STYLES[0], required=True,
                                 key="ll1_style", label_visibility="collapsed")
    if style == TREE_STYLES[0]:
        st.toggle("Compact", value=False, key="ll1_notes_compact",
                  help="For big programs: leave out the parts that matched nothing, and fold "
                       "a chain of variables with one child each into one box.")
    else:
        st.toggle("Compact", value=True, key="ll1_compact",
                  help="Hide ε and the rules that matched nothing, and fold a chain of "
                       "rules with one child each into one box.")


def ll1_tree_maker(nonterminals):
    """The function that turns a tree into ViewNodes in the chosen style."""
    if st.session_state.get("ll1_style", TREE_STYLES[0]) == TREE_STYLES[0]:
        compact = st.session_state.get("ll1_notes_compact", False)
        return lambda node: notes_view(node, nonterminals, compact)
    compact = st.session_state.get("ll1_compact", True)
    return lambda node: ll1_view(node, nonterminals, compact)


def ll1_legend():
    """The legend of the chosen style."""
    if st.session_state.get("ll1_style", TREE_STYLES[0]) == TREE_STYLES[0]:
        return NOTES_LEGEND
    return ('<div class="legend"><span><i class="nonterminal"></i>Non-terminals</span>'
            '<span><i class="terminal"></i>Terminals (tokens)</span>'
            '<span>ε  empty production</span></div>')


def notes_example_tree():
    """The example of page 17 of the notes: its grammar, its input and its tree."""
    analysis, run = parse_notes_example()
    rules = rules_box([rule_html(name, alternatives, analysis.final, False)
                       for name, alternatives in analysis.final.items()])
    st.html('<p class="hint">The expression grammar of the notes (page 17), with the input '
            f"<code>{escape(NOTES_INPUT)}</code>. Its + and * are the textbook's: ClassLang "
            "writes ++ and **.</p>" + rules
            + f'<p class="count">Accepted in {plural(len(run.steps), "step")} of the LL(1) '
              "stack: the tree grows with every production the stack used (a leftmost "
              "derivation).</p>")
    tree_viewer("ll1ex", [("Whole expression", run.tree)],
                lambda node: ll1_tree_maker(analysis.final)(node),
                ll1_legend(), extra=tree_style_controls)


def ll1_tree_tab(analysis, result):
    """The LL(1) parse tree: the example of the notes, or the program in the
    editor (whole or one statement), in Notes style or With productions."""
    source = st.segmented_control("Tree of", ["Expression grammar example", "My program"],
                                  default="Expression grammar example", required=True,
                                  key="ll1_tree_source", label_visibility="collapsed")
    if source == "Expression grammar example":
        notes_example_tree()
        return
    if result is None:
        st.html(empty_box("No LL(1) tree yet", "Press Compile to see the tree of your program."))
        return
    ll1 = result["ll1"]
    if not ll1.accepted:
        st.html('<p class="hint">The program was rejected, so the tree stops at the '
                "error. Dashed boxes are symbols that were never reached.</p>")
    lines = result["source"].split("\n")
    statements = []
    for node in ll1_statements(ll1.tree):
        token = first_token(node)
        statements.append((statement_label(lines, token.line, token.col), node))
    tree_viewer("ll1", [("Whole program", ll1.tree)] + statements,
                lambda node: ll1_tree_maker(analysis.final)(node),
                ll1_legend(), extra=tree_style_controls)


def ll1_stack_tab(result):
    """The LL(1) stack simulation, one step at a time."""
    ll1 = result["ll1"]
    steps = ll1.steps
    if ll1.accepted:
        st.html(f'<div class="banner good"><b>✓ Accepted</b>The program fits the LL(1) '
                f"grammar: {plural(len(steps), 'step')}.</div>")
    else:
        st.html(issue_box(result["ll1_errors"], ll1.error))
    with st.container(key="stepper", horizontal=True, vertical_alignment="center"):
        st.button("Prev", icon=":material/chevron_left:", on_click=step_by, args=(-1,))
        st.slider("Step", 1, len(steps), key="ll1_step", label_visibility="collapsed")
        st.button("Next", icon=":material/chevron_right:", on_click=step_by, args=(1,))
    current = st.session_state.ll1_step
    st.html(f'<div class="count">Step {current} of {len(steps)}</div>'
            + step_card(steps[current - 1]))
    low = max(current - STEP_WINDOW, 1)
    high = min(current + STEP_WINDOW, len(steps))
    st.html(f'<div class="count">Steps {low} to {high}</div>'
            + step_rows(steps[low - 1:high], current))
    with st.expander(f"Show all {len(steps)} steps"):
        st.html('<div class="scrollbox" tabindex="0">' + step_rows(steps, current) + "</div>")


# ---------------------------------------------------------------------------
# 4c. The Parser tab, bottom-up (Step 3C)
# ---------------------------------------------------------------------------
# The key prefix of each LR sub-tab: the four tabs are drawn together, so
# every widget needs its own key.
LR_PREFIXES = {"LR(0)": "lr0", "SLR(1)": "slr1", "CLR(1)": "clr1", "LALR(1)": "lalr1"}
GRAMMAR_CHOICES = ["Expression grammar", "Full ClassLang grammar"]
DEFAULT_EXPRESSION = "a ++ b ** c"
# The expression box of the four LR tabs and of Operator Precedence, and the
# grammar switch of the four LR tabs. Each group always shows one value.
EXPRESSION_KEYS = [f"{p}_expr" for p in LR_PREFIXES.values()] + ["op_expr"]
GRAMMAR_KEYS = [f"{p}_grammar" for p in LR_PREFIXES.values()]
MAX_STATE_CARDS = 24       # the full grammar has hundreds of states: show this many
TABLE_PAGE = 100           # a big full table is shown 100 states at a time
MAX_CONFLICTS_LISTED = 6   # the red banner lists this many conflicts
# The teacher's short names of the two kinds of conflict
CONFLICT_NAMES = {"shift-reduce": "S/R", "reduce-reduce": "R/R"}
# LALR(1) names a merged state by joining its CLR(1) numbers: 3 and 6 make 36.
# When a number has two digits this mark keeps them apart: 2 and 13 make 2/13.
LALR_JOIN = "/"
# Why the four methods give different results, one line each
WHY_METHODS = {
    "LR(0)": "Reduces in every column, so a state with a finished item and a shift always conflicts.",
    "SLR(1)": "The same states, but reduces only on FOLLOW(A): far fewer reduce entries.",
    "CLR(1)": "Reduces only on the lookahead of the item itself: the most exact, and the most states.",
    "LALR(1)": "CLR(1) lookaheads in LR(0)-sized states. Merging can only add reduce-reduce conflicts.",
}
LR_TREE_LEGEND = ('<div class="legend"><span><i class="nonterminal"></i>Non-terminals (reductions)</span>'
                  '<span><i class="terminal"></i>Terminals (shifted tokens)</span>'
                  '<span>ε  empty production</span></div>')
OP_NAMES = {"IDENTIFIER": "id", "NUMBER": "num"}   # short column names


def shared_value(keys, store, default):
    """Before the widgets are drawn: every widget of the group gets the shared
    value if it has none. The value itself lives in st.session_state[store],
    which Streamlit keeps even while the Top-down tabs are shown."""
    st.session_state.setdefault(store, default)
    for key in keys:
        st.session_state.setdefault(key, st.session_state[store])


def copy_setting(changed, keys, store):
    """A widget of a group changed: copy its value to the store and the others."""
    value = st.session_state[changed]
    st.session_state[store] = value
    for key in keys:
        st.session_state[key] = value


def expression_input(key):
    """The expression box. Returns the expression (the default when empty)."""
    text = st.text_input("Expression", key=key, on_change=copy_setting,
                         args=(key, EXPRESSION_KEYS, "lr_expression"),
                         placeholder=DEFAULT_EXPRESSION,
                         help="Names, numbers, ++ -- ** // %% and < >. Press Enter to parse.")
    return text.strip() or DEFAULT_EXPRESSION


def bottom_up_tabs(result):
    """Step 3C: the four LR methods, operator precedence and the comparison."""
    shared_value(GRAMMAR_KEYS, "lr_grammar", GRAMMAR_CHOICES[0])
    shared_value(EXPRESSION_KEYS, "lr_expression", DEFAULT_EXPRESSION)
    with st.container(key="parser-tabs"):
        tabs = st.tabs(lr.METHODS + ["Operator Precedence", "Compare"])
    for tab, method in zip(tabs, lr.METHODS):
        with tab:
            lr_tab(method, result)
    with tabs[4]:
        op_tab()
    with tabs[5]:
        compare_tab(result)


def lr_parse(table, use_full, text, result):
    """Run the shift-reduce parser on the program (full grammar) or on the
    expression. Returns (LRResult, ErrorHandler); (None, None) before Compile."""
    if not use_full:
        return lr.parse_text(text, table)
    if result is None:
        return None, None
    errors = ErrorHandler(result["source"])
    return lr.LRParser(errors, table).run(result["tokens"]), errors


def state_name(table, i):
    """The name of state i: its number, but in LALR(1) the CLR(1) numbers it
    was merged from, joined (CLR(1) states 3 and 6 become LALR(1) state 36)."""
    if not table.merged:
        return str(i)
    numbers = [str(n) for n in table.merged[i]]
    join = "" if all(len(n) == 1 for n in numbers) else LALR_JOIN
    return join.join(numbers)


def conflict_counts(table):
    """The conflicts by kind, with the teacher's names:  9 S/R, 1 R/R"""
    kinds = Counter(CONFLICT_NAMES[c.kind] for c in table.conflicts)
    return ", ".join(f"{count} {kind}" for kind, count in kinds.items())


def used_productions_of(run):
    """The numbers of the productions the parser reduced by."""
    if run is None:
        return set()
    return {int(m.group(1)) for step in run.steps
            if (m := re.match(r"reduce by r(\d+)", step.action))}


def lr_tab(method, result):
    """One LR sub-tab: grammar, item sets, DFA, table, stack and tree."""
    prefix = LR_PREFIXES[method]
    with st.container(key=f"{prefix}-setup", horizontal=True, vertical_alignment="bottom"):
        choice = st.segmented_control("Grammar", GRAMMAR_CHOICES, required=True,
                                      key=f"{prefix}_grammar", on_change=copy_setting,
                                      args=(f"{prefix}_grammar", GRAMMAR_KEYS, "lr_grammar"),
                                      label_visibility="collapsed")
        use_full = choice == GRAMMAR_CHOICES[1]
        text = "" if use_full else expression_input(f"{prefix}_expr")
    tables = lr.classlang_tables() if use_full else lr.expression_tables()
    table = tables[method]
    run, errors = lr_parse(table, use_full, text, result)

    # Another expression, grammar or program: the stack table starts at step 1
    signature = (choice, text, result["source"] if result else None)
    if st.session_state.get(f"{prefix}_step_of") != signature:
        st.session_state[f"{prefix}_step_of"] = signature
        st.session_state.pop(f"{prefix}_step", None)

    st.html(lr_banner(table, run, errors, use_full))
    aug = table.aug
    start = f"{aug.start} {ARROW} {aug.nonterminals[1]}"      # S' → S: shown first
    with st.expander(f"Augmented grammar ({start}) · {plural(len(aug.productions), 'production')}",
                     expanded=not use_full):
        st.html(augmented_html(aug, used_productions_of(run))
                + (follow_html(aug) if method == "SLR(1)" else ""))
    if method == "LALR(1)":
        lalr_section(tables)
    with st.expander(f"Item sets · {plural(len(table.states), 'state')}", expanded=True):
        if use_full:
            view = st.segmented_control("States", ["Search the states", "Table of states"],
                                        default="Search the states", required=True,
                                        key=f"{prefix}_state_view", label_visibility="collapsed")
            if view == "Table of states":
                state_table_section(table, prefix)
            else:
                state_search(table, prefix)
        else:
            st.html(item_cards(table, range(len(table.states))))
    with st.expander("GOTO graph: the DFA of the item sets", expanded=True):
        if use_full:
            st.html(f'<p class="hint">The full grammar has {plural(len(table.states), "state")}: '
                    "too many to draw. Choose the expression grammar to see the DFA drawn, or "
                    "use the table of states above.</p>")
        else:
            with st.container(key=f"{prefix}-graph-controls", horizontal=True,
                              vertical_alignment="center"):
                size = st.segmented_control("Size", ["Fit to screen", "Actual size"],
                                            default="Fit to screen", required=True,
                                            key=f"{prefix}_graph_size",
                                            label_visibility="collapsed")
                closure = st.toggle("Closure items too", value=True, key=f"{prefix}_closure",
                                    help="Each box shows all the items of its state, "
                                         "not only the kernel items.")
            st.html(DFA_LEGEND)
            look = "graph-fit" if size == "Fit to screen" else "graph-actual"
            with st.container(key=f"{prefix}-{look}"):
                st.graphviz_chart(goto_dot(table, closure))
    with st.expander("ACTION / GOTO table", expanded=True):
        lr_table_section(table, run, prefix)
    with st.expander("Stack simulation", expanded=True):
        lr_stack_section(run, table, prefix)
    with st.expander("Parse tree", expanded=True):
        lr_tree_section(run, table, prefix, result, use_full)


def lr_banner(table, run, errors, use_full):
    """Red: the conflicts, and that parsing is skipped. Green: no conflicts,
    with Accepted, or the error of a rejected program."""
    inadequate = f"Inadequate states: {len(table.inadequate())}."
    if table.conflicts:
        listed = "".join(f"<code>{escape(c.text())}</code>"
                         for c in table.conflicts[:MAX_CONFLICTS_LISTED])
        if len(table.conflicts) > MAX_CONFLICTS_LISTED:
            listed += f"<code>… and {len(table.conflicts) - MAX_CONFLICTS_LISTED} more</code>"
        return (f'<div class="banner bad"><b>✗ {plural(len(table.conflicts), "conflict")}</b>'
                f"{conflict_counts(table)} (S/R = shift-reduce, R/R = reduce-reduce). "
                f"{inadequate} They are marked red below. The grammar is not "
                f"{table.method}, so parsing is skipped.{listed}</div>")
    good = (f'<div class="banner good"><b>✓ 0 conflicts</b>The grammar is {table.method}: '
            f"every cell of the table has at most one action. {inadequate}")
    if run is None:
        return good + " Press Compile to parse the program in the editor.</div>"
    if run.accepted:
        what = "The program" if use_full else "The expression"
        return good + f" {what} is accepted in {plural(len(run.steps), 'step')}.</div>"
    return good + "</div>" + issue_box(errors, run.error)


def lalr_section(tables):
    """LALR(1): the case banner and the merge table."""
    clr, lalr = tables["CLR(1)"], tables["LALR(1)"]
    look = "bad" if lalr.case == 3 else "good"
    sentence = lr.case_text(clr, lalr).split(": ", 1)[1]      # without "Case n: "
    st.html(f'<div class="banner {look}"><b>Case {lalr.case}</b>{escape(sentence)}</div>')
    groups = [(i, g) for i, g in enumerate(lalr.merged) if len(g) > 1]
    with st.expander(f"Merge table · {plural(len(groups), 'merged state')}",
                     expanded=len(groups) <= 20):
        rows = ""
        for i, group in groups:
            core = "<br>".join(escape(lr.item_text(lalr.aug, item))
                               for item in lalr.states[i] if lr.is_kernel(item))
            rows += (f'<tr><td class="num">I{state_name(lalr, i)}</td>'
                     f'<td class="code">{", ".join(f"I{n}" for n in group)}</td>'
                     f'<td class="code">{core}</td></tr>')
        st.html('<p class="hint">CLR(1) states with the same items (the same core) become one '
                "LALR(1) state; their lookaheads are joined. The new state is named by joining "
                f"the CLR(1) numbers: I3 and I6 make I36, and a {LALR_JOIN} keeps numbers of two "
                f"digits apart (I2{LALR_JOIN}13).</p>"
                '<div class="scrollbox" tabindex="0"><table class="grid">'
                '<thead><tr><th class="num">LALR(1)</th><th>CLR(1) states merged</th>'
                f"<th>Core (kernel items)</th></tr></thead><tbody>{rows}</tbody></table></div>")


def augmented_html(aug, used):
    """The numbered productions, r0 = S' → S first. Used ones highlighted."""
    rows = [rule_html(name, [list(symbols)], aug.rules, False, number=f"r{n}", used=n in used)
            for n, (name, symbols) in enumerate(aug.productions)]
    hint = (f'<p class="hint">r0: {escape(aug.text(0))} is added first. Reducing by r0 at '
            "EOF means Accept." + (" A highlighted rule was used in a reduction." if used else "")
            + "</p>")
    return hint + rules_box(rows)


def follow_html(aug):
    """SLR(1): the FOLLOW sets, the only columns where it reduces."""
    rows = "".join(
        f'<tr><td class="code">{escape(name)}</td><td class="code">'
        f'{escape(" ".join(t for t in aug.terminals if t in aug.follow[name]))}</td></tr>'
        for name in aug.nonterminals)
    return ('<p class="hint">SLR(1) puts reduce by A → α only in the columns of FOLLOW(A):</p>'
            '<div class="scrollbox" tabindex="0"><table class="grid"><thead><tr>'
            f"<th>Non-terminal</th><th>FOLLOW</th></tr></thead><tbody>{rows}</tbody></table></div>")


def item_cards(table, numbers):
    """One card per state: its items (kernel first, closure items quieter,
    finished items in bold), its GOTO moves, and in red its conflicts."""
    aug = table.aug
    cards = ""
    for i in numbers:
        state = table.states[i]
        lines = ""
        for item, lookaheads in state.items():
            look = "kernel" if lr.is_kernel(item) else "closure"
            if lr.next_symbol(aug, item) is None:
                look += " done"                          # A → α · : a reduce item
            lines += f'<div class="{look}">{escape(lr.item_text(aug, item, lookaheads))}</div>'
        moves = ", ".join(f"{escape(symbol)} → I{state_name(table, j)}"
                          for (k, symbol), j in table.transitions.items() if k == i)
        conflicts = [c for c in table.conflicts if c.state == i]
        if conflicts:
            kinds = sorted({CONFLICT_NAMES[c.kind] for c in conflicts})
            on = ", ".join(c.symbol for c in conflicts)
            status = f"{', '.join(kinds)} conflict on {escape(on)}"
        elif (0, 1) in state:
            status = "accept on EOF"
        elif table.merged:
            status = "from CLR(1) " + ", ".join(f"I{n}" for n in table.merged[i])
        else:
            status = ""
        look = " bad" if conflicts else ""
        cards += (f'<div class="lrstate{look}"><div class="head"><b>I{state_name(table, i)}</b>'
                  f'<span>{status}</span></div><div class="items">{lines}</div>'
                  + (f'<div class="gotos">GOTO: {moves}</div>' if moves else "") + "</div>")
    return f'<div class="lrstates">{cards}</div>'


def state_search(table, prefix):
    """The full grammar has hundreds of states: a search box and the first
    matching cards. Without a search, the states with conflicts come first."""
    query = st.text_input("Search the states", key=f"{prefix}_state_search",
                          placeholder="A state number such as 8, or text such as Declaration",
                          icon=":material/search:", label_visibility="collapsed")
    query = query.strip().lower()
    if query[:1] == "i" and query[1:].isdigit():   # I8 is state 8
        query = query[1:]
    count = len(table.states)
    if query.isdigit():                            # a state by its name: 8, or 36 in LALR(1)
        numbers = [i for i in range(count) if state_name(table, i) == query]
    elif query:
        numbers = [i for i, state in enumerate(table.states)
                   if any(query in lr.item_text(table.aug, item, las).lower()
                          for item, las in state.items())]
    else:
        bad = sorted(table.inadequate())
        numbers = bad + [i for i in range(count) if i not in bad]
    shown = numbers[:MAX_STATE_CARDS]
    hint = (f'<p class="hint">{plural(count, "state")} in all. Showing {len(shown)} of '
            f"{len(numbers)}{' (the states with conflicts first)' if not query else ''}.</p>")
    st.html(hint + (item_cards(table, shown) if shown
                    else empty_box("No match", "No state has that text.")))


# The GOTO graph: states left to right; a conflict state red, the accept state green
DFA_STYLE = GRAPH_STYLE + """
    rankdir=LR; nodesep=0.25; ranksep=0.5; concentrate=true;
    node [fontname="Courier", fontsize=9, margin="0.12,0.06"];
"""
DFA_LEGEND = ('<div class="legend"><span><i class="lrstate"></i>State I0, I1, … with its items</span>'
              '<span><i class="lraccept"></i>Accept state</span>'
              '<span><i class="lrbad"></i>Conflict state</span></div>')


def dot_escape(text):
    """Text for a DOT label, not shortened (dot_text cuts long text)."""
    return text.replace("\\", "\\\\").replace('"', '\\"')


def goto_dot(table, closure=False):
    """The DFA: one box per state, I0, I1, ..., with its kernel items (and its
    closure items too when closure is True), and an arrow for every
    GOTO(I, X) = J, labelled X."""
    bad = table.inadequate()
    lines = []
    for i, state in enumerate(table.states):
        items = [lr.item_text(table.aug, item, las) for item, las in state.items()
                 if closure or lr.is_kernel(item)]
        label = (f"I{state_name(table, i)}\\l"
                 + "".join(dot_escape(text) + "\\l" for text in items))
        look = "lrbad" if i in bad else "lraccept" if (0, 1) in state else "lrstate"
        lines.append(f'I{i} [label="{label}", class={look}];')
    for (i, symbol), j in table.transitions.items():
        lines.append(f'I{i} -> I{j} [label=" {dot_escape(symbol)}"];')
    return "digraph goto {" + DFA_STYLE + "\n".join(lines) + "}"


def state_table_section(table, prefix):
    """The full grammar's item sets as one table, State | Kernel items | GOTO,
    100 states at a time (it has too many states to draw)."""
    count = len(table.states)
    pages = [(start, min(start + TABLE_PAGE, count)) for start in range(0, count, TABLE_PAGE)]
    page = 0
    if len(pages) > 1:
        page = st.selectbox("States", range(len(pages)), key=f"{prefix}_state_page",
                            format_func=lambda k: f"States {pages[k][0]} to {pages[k][1] - 1}",
                            label_visibility="collapsed")
    bad = table.inadequate()
    rows = ""
    for i in range(*pages[page]):
        state = table.states[i]
        kernel = "<br>".join(escape(lr.item_text(table.aug, item, las))
                             for item, las in state.items() if lr.is_kernel(item))
        moves = ", ".join(f"{escape(symbol)} → I{state_name(table, j)}"
                          for (k, symbol), j in table.transitions.items() if k == i)
        look = ' class="bad"' if i in bad else ""
        rows += (f'<tr><th scope="row"{look}>I{state_name(table, i)}</th>'
                 f'<td class="code">{kernel}</td><td class="code">{moves}</td></tr>')
    st.html('<p class="hint">Each state with its kernel items (the closure items are left out '
            "to keep it short) and where its GOTO arrows go.</p>"
            '<div class="scrollbox" tabindex="0"><table class="grid statetable"><thead><tr>'
            "<th>State</th><th>Kernel items</th><th>GOTO</th></tr></thead>"
            f"<tbody>{rows}</tbody></table></div>")


def lr_table_section(table, run, prefix):
    """The ACTION / GOTO table, the used rows or all of them."""
    used = run.used_cells if run is not None else set()
    count = len(table.states)
    pages = [(start, min(start + TABLE_PAGE, count)) for start in range(0, count, TABLE_PAGE)]
    with st.container(key=f"{prefix}-table-controls", horizontal=True,
                      vertical_alignment="center"):
        view = st.segmented_control("Rows", ["Used rows only", "Full table"],
                                    default="Used rows only", required=True,
                                    key=f"{prefix}_rows", label_visibility="collapsed")
        page = 0
        if view == "Full table" and len(pages) > 1:
            page = st.selectbox("States", range(len(pages)), key=f"{prefix}_page",
                                format_func=lambda k: f"States {pages[k][0]} to {pages[k][1] - 1}",
                                label_visibility="collapsed")
    if view == "Used rows only":
        rows = sorted({state for state, _ in used})
        if rows:
            hint = f"The {plural(len(rows), 'state')} the parser went through. "
        else:
            rows = sorted(table.inadequate())
            hint = "No parse ran, so only the states with conflicts are shown. "
    else:
        rows = list(range(*pages[page]))
        hint = ""
    hint += ("<b>s</b>n = shift and go to state n, <b>r</b>n = reduce by rn, "
             "<b>Accept</b> = the input is accepted; GOTO gives the state after a reduce. "
             "Hover a reduce to see its production.")
    st.html(f'<p class="hint">{hint}</p>'
            + lr_table_html(table, rows, used, view == "Used rows only"))


def lr_table_html(table, rows, used, drop_empty):
    """ACTION columns (terminals), then GOTO columns (non-terminals).
    Conflict cells red, accept green, used cells highlighted."""
    aug = table.aug
    terminals = aug.terminals
    nonterminals = aug.nonterminals[1:]               # S' never appears in GOTO
    if drop_empty:                                    # only the columns that have something
        terminals = [t for t in terminals if any((i, t) in table.action for i in rows)]
        nonterminals = [n for n in nonterminals if any((i, n) in table.goto for i in rows)]
    bad = table.inadequate()
    head = ('<th scope="col" class="corner">State</th>'
            + "".join(f'<th scope="col">{escape(t)}</th>' for t in terminals)
            + "".join(f'<th scope="col" class="goto{" split" if k == 0 else ""}">{escape(n)}</th>'
                      for k, n in enumerate(nonterminals)))
    body = ""
    for i in rows:
        cells = ""
        for t in terminals:
            actions = table.action.get((i, t), [])
            if not actions:
                cells += "<td></td>"
                continue
            look = []
            if (i, t) in used:
                look.append("used")
            if ("accept",) in actions:
                look.append("accept")
            if len(actions) > 1:
                look.append("conflict")
            hint = "; ".join(f"r{a[1]} = {aug.text(a[1])}" for a in actions if a[0] == "reduce")
            text = " / ".join(action_cell(table, a) for a in actions)
            cells += f'<td class="{" ".join(look)}" title="{escape(hint)}">{text}</td>'
        for k, n in enumerate(nonterminals):
            target = table.goto.get((i, n))
            look = ("used " if (i, n) in used else "") + ("split" if k == 0 else "")
            cells += f'<td class="{look}">{"" if target is None else state_name(table, target)}</td>'
        row_look = ' class="bad"' if i in bad else ""
        body += f'<tr><th scope="row"{row_look}>I{state_name(table, i)}</th>{cells}</tr>'
    return ('<div class="scrollbox" tabindex="0"><table class="mtable lrtable">'
            f"<thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>")


def action_cell(table, action):
    """One action as the teacher writes it in the table: s3, r2 or Accept."""
    if action[0] == "shift":
        return f"s{state_name(table, action[1])}"
    if action[0] == "reduce":
        return f"r{action[1]}"
    return "Accept"


def lr_stack_line(table, stack):
    """The stack the teacher's way, bottom first, states and symbols in turn:
    0 IDENTIFIER 5 F 3  (like lr.stack_text, with the LALR(1) state names)."""
    parts = []
    for symbol, state in stack:
        if symbol is not None:                     # the bottom cell has only a state
            parts.append(symbol)
        parts.append(state_name(table, state))
    return " ".join(parts)


def lr_action(table, step):
    """The action of a step. A shift names its state like the table does."""
    if step.action.startswith("shift") and step.pushed:
        return f"shift {state_name(table, step.pushed[0][1])}"
    return step.action


def lr_step_by(key, amount, total):
    """Prev and Next of one LR stack table: one step, not past the ends."""
    st.session_state[key] = min(max(st.session_state.get(key, 1) + amount, 1), total)


def tape_html(step, table):
    """The stack as a row of cells, the bottom on the left. Each cell shows a
    symbol over a state. Cells this step pops are crossed out; the cells it
    pushes come after them, highlighted."""
    cells = ""
    first_popped = len(step.stack) - step.popped
    for i, (symbol, state) in enumerate(step.stack):
        look = "gone" if step.popped and i >= first_popped else ""
        if not look and i == len(step.stack) - 1:
            look = "top"
        cells += (f'<span class="cell {look}"><i>{escape(symbol or "⊥")}</i>'
                  f"<b>{state_name(table, state)}</b></span>")
    for symbol, state in step.pushed:
        cells += (f'<span class="cell new"><i>{escape(symbol)}</i>'
                  f"<b>{state_name(table, state)}</b></span>")
    return f'<div class="tape">{cells}</div>'


def lr_step_card(step, table):
    """One step: the stack tape, the input that is left, and the action."""
    tokens = "".join(f'<span class="{"top" if i == 0 else ""}">{escape(show_token(t))}</span>'
                     for i, t in enumerate(step.remaining[:12]))
    if len(step.remaining) > 12:
        tokens += f'<span class="more">+{len(step.remaining) - 12} more</span>'
    return (f'<div class="stepcard"><div class="label">Stack, bottom first</div>{tape_html(step, table)}'
            f'<div class="label">Input, next token first</div><div class="symbols">{tokens}</div>'
            f'<div class="label">Action</div><div class="action">{escape(lr_action(table, step))}</div></div>'
            '<div class="legend tape-key"><span>Each cell: symbol over state (⊥ = the bottom)</span>'
            '<span><i class="cell-new"></i>pushed by this step</span>'
            '<span><s>crossed out</s> popped by this step</span></div>')


def lr_step_rows(steps, current, table):
    """Rows of the table Step | Stack | Input | Action, one row per step, the
    stack written like 0 IDENTIFIER 5 F 3. The current step is marked."""
    rows = ""
    for step in steps:
        is_now = step.number == current
        look = ("now" if is_now else "") + (" failed" if step.action.startswith("error") else "")
        rows += (f'<tr class="{look}"><td class="num">{"▶ " if is_now else ""}{step.number}</td>'
                 f'<td class="code">{escape(lr_stack_line(table, step.stack))}</td>'
                 f'<td class="code">{escape(input_text(step.remaining, 8))}</td>'
                 f'<td class="code">{escape(lr_action(table, step))}</td></tr>')
    return ('<table class="grid steps"><thead><tr><th class="num">Step</th>'
            "<th>Stack (bottom first: states and symbols)</th><th>Input</th><th>Action</th>"
            f"</tr></thead><tbody>{rows}</tbody></table>")


def lr_stack_section(run, table, prefix):
    """Prev / slider / Next, the step card with the tape, and the step table."""
    if run is None:
        st.html(empty_box("No steps yet", "Press Compile to parse the program in the editor."))
        return
    if run.skipped:
        st.html(empty_box("Parsing skipped", escape(run.skipped)))
        return
    steps = run.steps
    if not steps:                                  # the tokenizer found a mistake
        st.html(empty_box("No steps", "The text has a lexical error (see above)."))
        return
    key = f"{prefix}_step"
    st.session_state.setdefault(key, 1)
    with st.container(key=f"{prefix}-stepper", horizontal=True, vertical_alignment="center"):
        st.button("Prev", key=f"{prefix}_prev", icon=":material/chevron_left:",
                  on_click=lr_step_by, args=(key, -1, len(steps)))
        if len(steps) > 1:
            st.slider("Step", 1, len(steps), key=key, label_visibility="collapsed")
        st.button("Next", key=f"{prefix}_next", icon=":material/chevron_right:",
                  on_click=lr_step_by, args=(key, 1, len(steps)))
    current = min(st.session_state[key], len(steps))
    st.html(f'<div class="count">Step {current} of {len(steps)}</div>'
            + lr_step_card(steps[current - 1], table))
    low = max(current - STEP_WINDOW, 1)
    high = min(current + STEP_WINDOW, len(steps))
    st.html(f'<div class="count">Steps {low} to {high}</div>'
            + lr_step_rows(steps[low - 1:high], current, table))
    if len(steps) > high - low + 1:
        with st.expander(f"Show all {len(steps)} steps"):
            st.html('<div class="scrollbox" tabindex="0">' + lr_step_rows(steps, current, table)
                    + "</div>")


def lr_tree_section(run, table, prefix, result, use_full):
    """The tree built from the reductions, with the views of the other trees."""
    if run is None or run.tree is None:
        reason = ("Parsing was skipped because of the conflicts." if run is not None and run.skipped
                  else "There is no tree: the text was rejected." if run is not None
                  else "Press Compile to parse the program.")
        st.html(empty_box("No parse tree", reason))
        return
    choices = [("Whole program" if use_full else "Whole expression", run.tree)]
    if use_full:                                   # the statements, like the LL(1) tree
        lines = result["source"].split("\n")
        for node in ll1_statements(run.tree):
            token = first_token(node)
            choices.append((statement_label(lines, token.line, token.col), node))

    def compact_switch():
        st.toggle("Compact", value=True, key=f"{prefix}_compact",
                  help="Hide ε and fold a chain of rules with one child each into one box.")

    # The two grammars give different parts (statements or one expression), so
    # each has its own tree controls: a kept menu would show the other's parts.
    viewer = f"{prefix}_full" if use_full else prefix
    tree_viewer(viewer, choices,
                lambda node: ll1_view(node, table.aug.rules,
                                      st.session_state.get(f"{prefix}_compact", True)),
                LR_TREE_LEGEND, extra=compact_switch)


# ----- Operator precedence -----
def op_table_html():
    """The relation table: rows are the top terminal of the stack, columns
    the current token."""
    table = op.relation_table()
    names = [OP_NAMES.get(t, t) for t in op.TERMINALS]
    head = '<th scope="col" class="corner">a \\ b</th>' + "".join(
        f'<th scope="col">{escape(n)}</th>' for n in names)
    body = ""
    for a, name in zip(op.TERMINALS, names):
        cells = ""
        for b in op.TERMINALS:
            if a == b == END:                  # EOF on the stack and EOF in the input
                cells += '<td class="accept">Accept</td>'
                continue
            r = table.get((a, b), "")
            look = {op.LESS: "rel-less", op.EQUAL: "rel-equal", op.GREATER: "rel-greater"}.get(r, "")
            cells += f'<td class="{look}">{escape(r)}</td>'
        body += f'<tr><th scope="row">{escape(name)}</th>{cells}</tr>'
    return ('<div class="scrollbox" tabindex="0"><table class="mtable optable">'
            f"<thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>")


def op_functions_html():
    """The precedence functions f and g, or why there are none."""
    functions = op.precedence_functions()
    if functions is None:
        return empty_box("No precedence functions", "The graph of the relations has a cycle.")
    f, g = functions
    names = [OP_NAMES.get(t, t) for t in op.TERMINALS]
    head = '<th scope="col" class="corner"></th>' + "".join(
        f'<th scope="col">{escape(n)}</th>' for n in names)
    rows = "".join(f'<tr><th scope="row">{label}</th>'
                   + "".join(f"<td>{values[t]}</td>" for t in op.TERMINALS) + "</tr>"
                   for label, values in [("f(a)", f), ("g(b)", g)])
    return (f'<p class="hint">a {op.LESS} b means f(a) &lt; g(b), a {op.EQUAL} b means f(a) = g(b), '
            f"a {op.GREATER} b means f(a) &gt; g(b). Found as the longest paths in the graph of "
            "f and g nodes (the textbook method).</p>"
            '<div class="scrollbox" tabindex="0"><table class="mtable">'
            f"<thead><tr>{head}</tr></thead><tbody>{rows}</tbody></table></div>")


def op_step_rows(steps):
    """Step | Stack | Relation | Input | Action"""
    rows = ""
    for step in steps:
        look = "failed" if step.action.startswith("error") else ""
        rows += (f'<tr class="{look}"><td class="num">{step.number}</td>'
                 f'<td class="code">{escape(" ".join(step.stack))}</td>'
                 f'<td class="code rel">{escape(step.relation)}</td>'
                 f'<td class="code">{escape(input_text(step.remaining))}</td>'
                 f'<td class="code">{escape(step.action)}</td></tr>')
    return ('<table class="grid steps"><thead><tr><th class="num">Step</th><th>Stack</th>'
            "<th>Relation</th><th>Input</th><th>Action</th></tr></thead>"
            f"<tbody>{rows}</tbody></table>")


def op_grammar_html():
    """The "Operator grammar check" card: the grammar, then its two rules, each
    with ✓ or ✗ (in words too, not only colour), then the verdict."""
    variables = {op.NONTERMINAL}
    grammar = rules_box([rule_html(op.NONTERMINAL, op.GRAMMAR, variables, False)])
    epsilon = op.epsilon_productions()
    side_by_side = op.variables_side_by_side()
    checks = [("No ε production", not epsilon),
              ("No two variables next to each other (like E E)", not side_by_side)]
    items = "".join(f'<li>{"✓ yes" if ok else "✗ no"}: {escape(text)}</li>' for text, ok in checks)
    if op.is_operator_grammar():
        verdict = ('<div class="banner good"><b>✓ Operator grammar</b>Both rules hold, so the '
                   "operator precedence method can be used.</div>")
    else:
        verdict = ('<div class="banner bad"><b>✗ Not an operator grammar</b>A rule is broken, '
                   "so the operator precedence method cannot be used.</div>")
    return grammar + f'<ul class="algo checks">{items}</ul>' + verdict


def op_tab():
    """Operator precedence: first the operator grammar check, then the
    relations, f and g, the stack steps and the tree."""
    with st.container(key="op-setup", horizontal=True, vertical_alignment="bottom"):
        text = expression_input("op_expr")
    tokens, errors = lr.tokens_of(text)
    run = None if errors.has_errors() else op.OperatorPrecedenceParser(errors).run(tokens)
    with st.expander("Operator grammar check", expanded=True):
        st.html(op_grammar_html())
    st.html('<p class="hint">Binary operators of SPEC.md, highest first: ^^ (right to left), '
            "** // %%, ++ --, comparisons, ?= ?!, and, or, &amp;. The unary ones (not, "
            "negative --, +++ ---) are left out: an operator precedence parser cannot tell "
            "a unary -- from a binary -- by relations alone.</p>")
    with st.expander("Precedence relations", expanded=True):
        st.html(f'<div class="legend"><span><b>{op.LESS}</b> shift: a handle starts</span>'
                f"<span><b>{op.EQUAL}</b> shift: the same handle</span>"
                f"<span><b>{op.GREATER}</b> reduce: the handle ends</span>"
                "<span><b>Accept</b> at (EOF, EOF), the textbook's ($, $)</span>"
                "<span>blank: a mistake</span><span>id = IDENTIFIER, num = NUMBER</span></div>"
                + op_table_html())
    with st.expander("Precedence functions f and g", expanded=True):
        st.html(op_functions_html())
    if run is not None and run.accepted:
        st.html(f'<div class="banner good"><b>✓ Accepted</b>{escape(text)} in '
                f"{plural(len(run.steps), 'step')}.</div>")
    else:
        st.html(issue_box(errors, run.error if run is not None else errors.errors[0]))
    if run is not None:
        with st.expander("Steps of the stack method", expanded=True):
            st.html(op_step_rows(run.steps))
        with st.expander("Parse tree", expanded=True):
            if run.tree is None:
                st.html(empty_box("No parse tree", "The expression was rejected."))
            else:
                tree_viewer("op", [("Whole expression", run.tree)],
                            lambda node: ll1_view(node, {op.NONTERMINAL}, False),
                            LR_TREE_LEGEND)


# ----- Compare -----
def compare_html(tables, result_of):
    """One table: method | states | conflicts | inadequate states | result | why,
    then the fact line about the number of states."""
    rows = ""
    for method in lr.METHODS:
        table = tables[method]
        conflicts = conflict_counts(table) or "0"
        look = "bad" if table.conflicts else "good"
        rows += (f'<tr><th scope="row">{method}</th><td class="num">{len(table.states)}</td>'
                 f'<td class="{look}">{conflicts}</td><td class="num">{len(table.inadequate())}</td>'
                 f"<td>{result_of(method, table)}</td><td>{WHY_METHODS[method]}</td></tr>")
    return ('<table class="grid compare"><thead><tr><th>Method</th><th class="num">States</th>'
            '<th>Conflicts</th><th class="num">Inadequate states</th><th>Result</th><th>Why</th>'
            f"</tr></thead><tbody>{rows}</tbody></table>" + states_fact(tables))


def states_fact(tables):
    """The fact line  States: LR(0) = SLR(1) = LALR(1) ≤ CLR(1)  with our numbers.
    SLR(1) uses the LR(0) states, and LALR(1) merges the CLR(1) states back
    to the same number, so only CLR(1) can have more."""
    count = {method: len(tables[method].states) for method in lr.METHODS}
    return ('<div class="banner note fact"><b>States</b>LR(0) = SLR(1) = LALR(1) ≤ CLR(1): '
            f'{count["LR(0)"]} = {count["SLR(1)"]} = {count["LALR(1)"]} ≤ {count["CLR(1)"]}</div>')


def compare_tab(result):
    """Both grammars, every method, side by side."""
    text = st.session_state.get("lr_expression", DEFAULT_EXPRESSION)

    def expression_result(method, table):
        if table.conflicts:
            return "✗ not parsed (conflicts)"
        run, _ = lr.parse_text(text, table)
        counts = lr.expressions_accepted(method)
        verdict = "✓ accepts" if run.accepted else "✗ rejects"
        return (f"{verdict} <code>{escape(text)}</code> · "
                f"{counts[0]}/{counts[1]} classroom expressions")

    def program_result(method, table):
        if table.conflicts:
            return "✗ not parsed (conflicts)"
        counts = lr.samples_accepted(method)
        here = ""
        if result is not None:
            run, _ = lr_parse(table, True, "", result)
            here = ("✓ accepts this program · " if run.accepted else "✗ rejects this program · ")
        return f"{here}{counts[0]}/{counts[1]} samples"

    st.html("<h3>Expression grammar (E, T, F)</h3>"
            + compare_html(lr.expression_tables(), expression_result))
    tables = lr.classlang_tables()
    st.html("<h3>Full ClassLang grammar (as written in grammar.py)</h3>"
            + compare_html(tables, program_result)
            + f'<p class="hint">{escape(lr.case_text(tables["CLR(1)"], tables["LALR(1)"]))}</p>')
    st.html(return_type_banner())
    clr = tables["CLR(1)"]
    if clr.conflicts:                      # only if a later grammar change brings one back
        st.html("<h3>The conflicts that stop CLR(1), the strongest method</h3>"
                + item_cards(clr, sorted(clr.inadequate())))


def return_type_banner():
    """The note that ReturnType was inlined, with the old conflict as the reason.
    Shown on the Grammar sub-tab and on the Compare tab."""
    conflict = lr.return_type_conflict()
    if conflict is None:
        return ""
    return ('<div class="banner note"><b>Grammar form</b>'
            f"{escape(lr.RETURN_TYPE_NOTE)}. With the helper rule "
            "<code class=\"inline\">ReturnType → Type | free</code>, even CLR(1) had a "
            f"conflict in state {conflict.state} on <code class=\"inline\">"
            f"{escape(conflict.symbol)}</code>: {escape(conflict.kind)} "
            f"({escape(' / '.join(conflict.actions))}; {escape('; '.join(conflict.reductions))}). "
            "After <code class=\"inline\">marks</code> became <code class=\"inline\">Type</code>, "
            "a declaration (<code class=\"inline\">marks x := 5$</code>) shifts the name, but a "
            "function (<code class=\"inline\">marks add&lt;…&gt;</code>) first had to reduce "
            "<code class=\"inline\">ReturnType → Type</code>; which one it is shows only two "
            "tokens later. The language is the same: only the grammar's form changed.</div>")


# ---------------------------------------------------------------------------
# 4d. The Lexical tab (Step 2B): the tokenizer's DFA, token by token
# ---------------------------------------------------------------------------
LEXICAL_TABS = ["Tokens", "Token DFA", "Line-by-line DFA", "Whole-code DFA",
                "Prefix-trie DFA", "General DFA"]
# The one line under each sub-tab that says what it shows
LEXICAL_HINTS = {
    "Tokens": "Every token of the program. Choose one in the menu to watch the DFA read it.",
    "Token DFA": "One token read by the DFA: q0 is START, each arrow reads one character, "
                 "and a double circle is an accepting state.",
    "Line-by-line DFA": "The tokens of one line, read one after the other, the way the "
                        "tokenizer reads them.",
    "Whole-code DFA": "The tokenizer's DFA, drawn from the table in lexer.py. The arrows this "
                      "program used are highlighted with how often; the rest is faded.",
    "Prefix-trie DFA": "Every different lexeme of the program in one prefix tree (trie): "
                       "lexemes that start the same share their first states.",
    "General DFA": "The tokenizer DFA in short form, as in SPEC.md: the + path stands for "
                   "- * / % and ^ as well.",
}
PLAY_SECONDS = 0.7              # Play moves one step every 0.7 seconds
LEXICAL_KEYS = ["tokdfa_pick", "tokdfa_step", "tokdfa_playing",
                "linedfa_line", "linedfa_step", "linedfa_playing"]
# Accepting states that share a name; the symbols they hold tell them apart
STATE_DETAILS = {"COMPARE_OPEN": "?< ?>", "COMPARE": "?= ?! ?<= ?>=", "PLUS_PLUS": "++",
                 "MINUS_MINUS": "--", "DOUBLE": "** // %%", "POWER": "^^",
                 "ANNOUNCE_FORM": "announce!/~"}
WHOLE_LEGEND = ('<div class="legend"><span><i class="program"></i>state</span>'
                '<span><i class="expression"></i>accepting state (double circle)</span>'
                '<span><i class="usedkey"></i>used by this program (× how often)</span>'
                '<span><i class="fadedkey"></i>not used</span>'
                '<span><i class="deadkey"></i>DEAD: a lexical error</span></div>')


def lexical_tabs(result):
    """The Lexical tab: the tokens, and the DFA that made them."""
    with st.container(key="lexical-tabs"):
        # key and on_change make the tabs remember the open one, so that the
        # Tokens sub-tab can open the Token DFA sub-tab
        tabs = st.tabs(LEXICAL_TABS, key="lexical_tab", on_change="rerun")
        for tab, name in zip(tabs, LEXICAL_TABS):
            with tab:
                st.html(f'<p class="hint">{LEXICAL_HINTS[name]}</p>')
                if name == "General DFA":
                    general_dfa()                  # the same for every program
                elif result is None:
                    st.html(empty_box("Nothing to show yet", "Press Compile to tokenize the program."))
                elif name == "Tokens":
                    tokens_tab(result)
                elif not result["traces"]:
                    st.html(empty_box("No tokens", "The program is empty."))
                elif name == "Token DFA":
                    token_dfa_tab(result)
                elif name == "Line-by-line DFA":
                    line_dfa_tab(result)
                elif name == "Whole-code DFA":
                    whole_dfa_tab(result)
                else:
                    trie_tab(result)


# ----- Small helpers ---------------------------------------------------------
def shorten(text, width):
    """Text of at most width characters, with … where it was cut."""
    return text if len(text) <= width else text[:width - 1] + "…"


def trace_label(trace):
    """The menu text of one walk: 4:13  ?<=  COMPARE"""
    lexeme = shorten(trace.lexeme, 30)
    result = trace.token.type.value if trace.token is not None else "DEAD (lexical error)"
    return f"{trace.line}:{trace.col}   {lexeme}   {result}"


def state_label(state):
    """A state's name on two lines (IN / NUMBER), plus its symbols if another
    state has the same name. Ready for a DOT label."""
    parts = STATE_NAMES[state].split(" ", 1)
    if state in STATE_DETAILS:
        parts.append(STATE_DETAILS[state])
    return "\\n".join(dot_escape(part) for part in parts)


def reset_walk(prefix):
    """Another token or line was chosen: start again at step 0, not playing."""
    st.session_state[f"{prefix}_step"] = 0
    st.session_state[f"{prefix}_playing"] = False


def open_in_token_dfa():
    """The menu on the Tokens sub-tab: show the chosen token in Token DFA."""
    choice = st.session_state.tokens_open
    if choice is None:
        return
    st.session_state.tokdfa_pick = choice
    reset_walk("tokdfa")
    st.session_state.tokens_open = None            # the menu is empty again
    st.session_state.lexical_tab = "Token DFA"     # open that sub-tab


def current_char(trace, k):
    """Which character step k looks at: (its index in the lexeme, or None)
    and (the character after the lexeme, when the step only looks at it)."""
    if k == 0:
        return None, None
    step = trace.steps[k - 1]
    taken = sum(1 for s in trace.steps[:k - 1] if s.char_class not in (END_CLASS, ""))
    if step.char_class not in (END_CLASS, ""):      # the step takes a character
        return taken, None
    if taken < len(trace.lexeme) and trace.lexeme[taken] == step.char:
        return taken, None                         # stuck on a character of the lexeme
    return None, step.char                         # it looks at the next character


def step_sentence(trace, k):
    """What happens at step k, in words."""
    total = len(trace.steps)
    if k == 0:
        return (f'<p class="dfasay">Step 0 of {total}: the DFA is in <b>START</b>, '
                "before the first character.</p>")
    step = trace.steps[k - 1]
    before, after = STATE_NAMES[step.source], STATE_NAMES[step.target]
    seen = escape(char_name(step.char))
    if step.target == DEAD:
        text = (f"<b>{before}</b> has no arrow for <code>{seen}</code>, so the DFA goes to "
                f'<b class="bad">DEAD</b>: {escape(trace.error)}')
    elif step.char_class == END_CLASS:
        text = (f"<code>{seen}</code> cannot go on in <b>{before}</b>: it is left for the "
                f"next token, and the DFA moves to <b>{after}</b>.")
    else:
        text = f"<b>{before}</b> reads <code>{seen}</code> and moves to <b>{after}</b>."
    if k == total and trace.token is not None:
        kind = trace.token.type.value
        text += f" The token is {kind} <code>{escape(trace.lexeme)}</code>."
        if trace.steps[-1].target == "IDENTIFIER" and kind != "IDENTIFIER":
            text += " (The name is a reserved word, so its type is " + kind + ".)"
    return f'<p class="dfasay">Step {k} of {total}: {text}</p>'


def char_strip(trace, k):
    """The characters of the token as cells. The one step k reads is
    highlighted; a character that is only looked at gets a dashed cell."""
    index, look = current_char(trace, k)
    taken = k if index is None else index
    cells = ""
    for i, char in enumerate(trace.lexeme):
        look_class = "now" if i == index else "done" if i < taken else "ahead"
        cells += f'<span class="cell {look_class}"><i>{escape(char_name(char))}</i></span>'
    if look is not None:
        cells += f'<span class="cell look now"><i>{escape(char_name(look))}</i></span>'
    return f'<div class="tape chars">{cells}</div>'


def dfa_step_by(prefix, amount, total):
    """Prev and Next of a walk: one step, not past the ends."""
    key = f"{prefix}_step"
    st.session_state[key] = min(max(st.session_state.get(key, 0) + amount, 0), total)


def start_playing(prefix, total):
    """Play: from the start again if the walk is already at its end."""
    if st.session_state.get(f"{prefix}_step", 0) >= total:
        st.session_state[f"{prefix}_step"] = 0
    st.session_state[f"{prefix}_playing"] = True
    st.session_state[f"{prefix}_restart"] = True    # the timer needs a whole rerun


def stop_playing(prefix):
    """Pause."""
    st.session_state[f"{prefix}_playing"] = False
    st.session_state[f"{prefix}_restart"] = True


def dfa_stepper(prefix, total, draw):
    """Prev / slider / Next / Play over the steps 0 .. total of a walk, and
    draw(k) to show step k. While playing, this part of the page (a fragment)
    reruns by itself every PLAY_SECONDS and moves one step."""
    key, playing = f"{prefix}_step", f"{prefix}_playing"
    if st.session_state.get(key, 0) > total:
        st.session_state[key] = 0
    st.session_state.setdefault(key, 0)

    @st.fragment(run_every=PLAY_SECONDS if st.session_state.get(playing) else None)
    def player():
        # Play and Pause change the timer, which only a whole rerun can do
        if st.session_state.pop(f"{prefix}_restart", False):
            st.rerun()
        if st.session_state.get(playing):          # the timer ran out: one step on
            if st.session_state[key] < total:
                st.session_state[key] += 1
            else:                                  # at the end: stop
                st.session_state[playing] = False
                st.rerun()
        with st.container(key=f"{prefix}-stepper", horizontal=True, vertical_alignment="center"):
            st.button("Prev", key=f"{prefix}_prev", icon=":material/chevron_left:",
                      on_click=dfa_step_by, args=(prefix, -1, total))
            if total > 0:
                st.slider("Step", 0, total, key=key, label_visibility="collapsed")
            st.button("Next", key=f"{prefix}_next", icon=":material/chevron_right:",
                      on_click=dfa_step_by, args=(prefix, 1, total))
            if st.session_state.get(playing):
                st.button("Pause", key=f"{prefix}_pause", icon=":material/pause:",
                          on_click=stop_playing, args=(prefix,))
            else:
                st.button("Play", key=f"{prefix}_play", icon=":material/play_arrow:",
                          on_click=start_playing, args=(prefix, total))
        draw(st.session_state[key])

    player()


def size_switch(key):
    """Fit to screen / Actual size. Returns the container key ending."""
    size = st.segmented_control("Size", ["Fit to screen", "Actual size"], default="Fit to screen",
                                required=True, key=key, label_visibility="collapsed")
    return "fit" if size == "Fit to screen" else "actual"


# ----- 1. Tokens --------------------------------------------------------------
def tokens_tab(result):
    """The counts, a menu to open a token in Token DFA, and the table."""
    traces = result["traces"]
    st.html(token_counts(result["tokens"]))
    if traces:
        st.selectbox("Open a token in Token DFA", range(len(traces)), index=None,
                     key="tokens_open", format_func=lambda i: trace_label(traces[i]),
                     placeholder="Open a token in Token DFA…", on_change=open_in_token_dfa,
                     icon=":material/account_tree:", label_visibility="collapsed")
    st.html(token_table(result["tokens"]))


# ----- 2. Token DFA -----------------------------------------------------------
def token_dfa_tab(result):
    """One token: its own small DFA, q0 -> q1 -> ... -> qN, step by step."""
    traces = result["traces"]
    if st.session_state.get("tokdfa_pick", 0) >= len(traces):
        st.session_state.tokdfa_pick = 0
    pick = st.selectbox("Token", range(len(traces)), key="tokdfa_pick",
                        format_func=lambda i: trace_label(traces[i]),
                        on_change=reset_walk, args=("tokdfa",), label_visibility="collapsed")
    trace = traces[pick]

    size = size_switch("tokdfa_size")              # a long text token is wide

    def draw(k):
        st.html(step_sentence(trace, k) + char_strip(trace, k))
        with st.container(key=f"tokdfa-graph-{size}"):
            st.graphviz_chart(token_dfa_dot(trace, k))

    dfa_stepper("tokdfa", len(trace.steps), draw)


def token_dfa_dot(trace, current):
    """The walk as a chain q0 -> q1 -> ... Step current is highlighted: its
    state is filled, the arrow to it is bold, and later ones are faded."""
    lines = ["rankdir=LR; nodesep=0.3; ranksep=0.22;",
             "node [shape=circle, style=filled, fixedsize=true, width=0.8, fontsize=8];",
             "edge [fontsize=11];",
             "begin [class=begin, shape=point, width=0.1]; begin -> q0;"]
    for i in range(len(trace.steps) + 1):
        state = "START" if i == 0 else trace.steps[i - 1].target
        look = "dead" if state == DEAD else "accept" if state in ACCEPTING else "state"
        shape = "doublecircle" if look == "accept" else "circle"
        if i == current:
            look += " current"
        elif i > current:
            look += " faded"
        # q3 on top, the tokenizer's state under it
        lines.append(f'q{i} [class="{look}", shape={shape}, label="q{i}\\n{state_label(state)}"];')
    for i, step in enumerate(trace.steps, start=1):
        look = "used" if i == current else "faded" if i > current else ""
        if step.target == DEAD:
            look += " dead"
        lines.append(f'q{i - 1} -> q{i} [class="{look}", label="{dot_escape(step.label())}"];')
    return "digraph token {" + GRAPH_STYLE + "\n".join(lines) + "}"


# ----- 3. Line-by-line DFA ----------------------------------------------------
def line_dfa_tab(result):
    """One line: its code with the tokens underlined, and every walk below."""
    traces = result["traces"]
    source_lines = result["source"].split("\n")
    numbers = sorted({trace.line for trace in traces})
    if st.session_state.get("linedfa_line") not in numbers:
        st.session_state.linedfa_line = numbers[0]
    number = st.selectbox("Line", numbers, key="linedfa_line",
                          format_func=lambda n: f"Line {n}:  {shorten(source_lines[n - 1].strip(), 60)}",
                          on_change=reset_walk, args=("linedfa",), label_visibility="collapsed")
    row = [trace for trace in traces if trace.line == number]
    total = sum(len(trace.steps) for trace in row)

    def draw(g):
        st.html(line_html(source_lines[number - 1], row, g) + path_rows(row, g))

    dfa_stepper("linedfa", total, draw)


def locate(row, g):
    """Step g of a whole line -> (which token, its own step k)."""
    for i, trace in enumerate(row):
        if g <= len(trace.steps):
            return i, g
        g -= len(trace.steps)
    return len(row) - 1, len(row[-1].steps)


def line_html(code, row, g):
    """The line of code. The token being read is underlined in the accent
    colour, with the character of this step outlined."""
    now, k = locate(row, g)
    index, look = current_char(row[now], k)
    marks = {}                                   # column -> (token number, char index)
    for t, trace in enumerate(row):
        for c in range(len(trace.lexeme)):
            marks[trace.col - 1 + c] = (t, c)
    html = ""
    for col, char in enumerate(code.rstrip("\r")):
        if col not in marks:
            html += escape(char)
            continue
        t, c = marks[col]
        state = "done" if t < now else "now" if t == now else "ahead"
        bad = " bad" if row[t].token is None else ""
        here = " cur" if t == now and c == index else ""
        html += f'<span class="tok {state}{bad}{here}">{escape(char)}</span>'
    if look is not None:
        html += f'<span class="cur look">{escape(char_name(look))}</span>'
    return f'<div class="codeline">{html}</div>'


def path_rows(row, g):
    """Each token's walk as a row of states and characters. Steps not taken
    yet are faded; the step of now is outlined."""
    now, k = locate(row, g)
    rows = ""
    for t, trace in enumerate(row):
        done = len(trace.steps) if t < now else k if t == now else 0
        parts = f'<code class="lex">{escape(trace.lexeme)}</code><span class="st">START</span>'
        for n, step in enumerate(trace.steps, start=1):
            look = "" if n <= done else " ahead"
            if t == now and n == k:
                look = " now"
            kind = " dead" if step.target == DEAD else " acc" if step.target in ACCEPTING else ""
            parts += (f'<span class="ch{look}">{escape(step.label())}</span>'
                      f'<span class="st{kind}{look}">{STATE_NAMES[step.target]}</span>')
        result = trace.token.type.value if trace.token is not None else "lexical error"
        parts += f'<span class="type{"" if done == len(trace.steps) else " ahead"}">= {result}</span>'
        rows += f'<div class="dfapath">{parts}</div>'
    return f'<div class="dfapaths">{rows}</div>'


# ----- 4. Whole-code DFA ------------------------------------------------------
def whole_dfa_tab(result):
    """The full DFA of the table, with the counts of this program."""
    used, dead = edge_counts(result["traces"])
    arrows = sum(1 for row in TRANSITIONS if used[row])
    st.html(f'<div class="count">{plural(sum(used.values()), "move")} over {arrows} of '
            f'{len(TRANSITIONS)} arrows · {plural(sum(dead.values()), "lexical error")}</div>')
    size = size_switch("whole_size")
    st.html(WHOLE_LEGEND)
    with st.container(key=f"whole-graph-{size}"):
        st.graphviz_chart(whole_dfa_dot(used, dead))


def whole_dfa_dot(used, dead):
    """Every state and every row of TRANSITIONS. Used arrows are highlighted
    with × how often; unused states and arrows are faded."""
    lines = ["rankdir=LR; nodesep=0.12; ranksep=0.5;",
             "node [shape=circle, style=filled, fixedsize=true, width=0.95, fontsize=8];",
             'begin [class=begin, shape=point, width=0.12]; begin -> "START";']
    visited = {"START"} | set(dead)
    for source, _, target in used:
        visited |= {source, target}
    for state in STATE_NAMES:
        if state == DEAD:
            continue
        look = "accept" if state in ACCEPTING else "state"
        shape = "doublecircle" if look == "accept" else "circle"
        faded = "" if state in visited else " faded"
        lines.append(f'"{state}" [class="{look}{faded}", shape={shape}, label="{state_label(state)}"];')
    for row in TRANSITIONS:
        source, char_class, target = row
        count = used[row]
        label = char_class + (f"  ×{count}" if count else "")
        lines.append(f'"{source}" -> "{target}" [class="{"used" if count else "faded"}", '
                     f'label="{dot_escape(label)}"];')
    if dead:                                   # the errors of this program
        lines.append(f'"DEAD" [class="dead", label="DEAD\\n×{sum(dead.values())}"];')
        for source, count in dead.items():
            lines.append(f'"{source}" -> "DEAD" [class="dead", style=dashed, label="×{count}"];')
    return "digraph whole {" + GRAPH_STYLE + "\n".join(lines) + "}"


# ----- 5. Prefix-trie DFA -----------------------------------------------------
def trie_tab(result):
    """All different lexemes in one trie, with a filter by token group."""
    with st.container(key="trie-controls", horizontal=True, vertical_alignment="center"):
        groups = st.segmented_control("Token groups", list(TOKEN_GROUPS), selection_mode="multi",
                                      default=list(TOKEN_GROUPS), key="trie_groups",
                                      label_visibility="collapsed")
        size = size_switch("trie_size")
    pairs = trie_pairs(result["traces"], groups)
    if not pairs:
        st.html(empty_box("No lexemes", "Choose at least one token group above."))
        return
    trie = build_trie(pairs)
    st.html(f'<div class="count">{plural(trie.size, "state")} · {len(trie.accepting)} accepting '
            f'states = {plural(len(pairs), "different lexeme")}</div>')
    with st.container(key=f"trie-graph-{size}"):
        st.graphviz_chart(trie_dot(trie))


def trie_dot(trie):
    """S0 is the root; every arrow reads one character; a double circle ends a
    lexeme and shows its token type."""
    lines = ["rankdir=LR; nodesep=0.1; ranksep=0.28;",
             "node [shape=circle, style=filled, fixedsize=true, width=0.42, fontsize=8];",
             "begin [class=begin, shape=point, width=0.1]; begin -> S0;"]
    for state in range(trie.size):
        if state in trie.accepting:
            lines.append(f'S{state} [class=accept, shape=doublecircle, fixedsize=false, margin=0.02, '
                         f'fontsize=7, label="S{state}\\n{trie.accepting[state]}"];')
        else:
            lines.append(f'S{state} [class=state, label="S{state}"];')
    for (state, char), target in trie.edges.items():
        shown = "␣" if char == " " else char       # a space would be invisible
        lines.append(f'S{state} -> S{target} [label="{dot_escape(shown)}"];')
    return "digraph trie {" + GRAPH_STYLE + "\n".join(lines) + "}"


# ----- 6. General DFA ---------------------------------------------------------
def general_dfa():
    """The short DFA diagram of SPEC.md."""
    with st.container(key="dfa"):
        st.graphviz_chart(DFA_DOT)
    st.caption("Double circles are accepting states. The + path is the same for "
               "- * / % and ^, but only + and - have a third form (INCDEC). "
               "\"Other\" means any other character, which is left for the next token. "
               "A finished name becomes TYPE or KEYWORD if it is a reserved word. "
               "A character with no arrow leads to DEAD: a lexical error, such as 3. "
               "with no digit after the point.")


# ---------------------------------------------------------------------------
# 4e. The Semantic and Symbol Table tabs (Step 4)
# ---------------------------------------------------------------------------
SEMANTIC_TABS = ["Summary", "Check Matrix", "Errors", "Type Trace", "SDD", "Annotated Tree"]
SEMANTIC_HINTS = {
    "Summary": "Did the program pass the semantic check? The table counts the checks "
               "of each kind that passed, failed or gave a warning.",
    "Check Matrix": "Every check the semantic analyzer made, in the order it made them: "
                    "what it checked, on which line, and the result.",
    "Errors": "Only the semantic errors and warnings: mistakes in the meaning of the "
              "program, not in its spelling or grammar.",
    "Type Trace": "How the type of every expression was found. Inner parts come first, "
                  "because the types are worked out bottom-up.",
    "SDD": "Syntax directed definition: the grammar with its semantic rules (S or L for "
           "each), and a checker for S- and L-attributed rules.",
    "Annotated Tree": "The 4 steps of the notes: the grammar, the SDD, the parse tree, and "
                      "the annotated parse tree with every attribute written at its node.",
}
SEMANTIC_KEYS = ["sdd_part", "checks_show", "checks_category", "trace_line", "ann_expr"]
RESULT_WORDS = {"PASS": "Passed", "FAIL": "Failed", "WARN": "Warning"}
SKIPPED_TEXT = ("The tokenizer or the parser found errors. Fix them first: the meaning of a "
                "program can only be checked when its spelling and grammar are right.")


def semantic_tabs(result):
    """The Semantic tab and its six sub-tabs."""
    with st.container(key="semantic-tabs"):
        tabs = st.tabs(SEMANTIC_TABS)
        for tab, name in zip(tabs, SEMANTIC_TABS):
            with tab:
                st.html(f'<p class="hint">{SEMANTIC_HINTS[name]}</p>')
                if name == "Annotated Tree":
                    annotated_tab(result)          # its two examples need no program
                elif name == "SDD":
                    sdd_tab(result)                # its rules and checker need no program
                elif result is None:
                    st.html(empty_box("Not checked yet", "Press Compile to run the semantic analyzer."))
                elif result["semantic"].skipped:
                    st.html(empty_box("Semantic check skipped", SKIPPED_TEXT))
                elif name == "Summary":
                    semantic_summary(result["semantic"])
                elif name == "Check Matrix":
                    check_matrix_tab(result["semantic"])
                elif name == "Errors":
                    semantic_errors_tab(result)
                elif name == "Type Trace":
                    type_trace_tab(result["semantic"])


def verdict_banner(semantic):
    """The big PASS or FAIL at the top of the Summary."""
    errors, warnings = len(semantic.errors), len(semantic.warnings)
    if semantic.passed:
        extra = f", with {plural(warnings, 'warning')}" if warnings else ""
        return (f'<div class="banner verdict good"><b>PASS</b>The meaning of the program is '
                f'right{extra}.</div>')
    return (f'<div class="banner verdict bad"><b>FAIL</b>{plural(errors, "semantic error")} and '
            f'{plural(warnings, "warning")}. The Errors sub-tab shows each one.</div>')


def semantic_summary(semantic):
    """PASS or FAIL, the totals, and the checks of each category."""
    names = sum(len(table.symbols) for table in semantic.scopes.tables)
    chips = "".join(f'<span class="chip">{label} <b>{count}</b></span>' for label, count in [
        ("Errors", len(semantic.errors)), ("Warnings", len(semantic.warnings)),
        ("Symbol tables", len(semantic.scopes.tables)), ("Names", names),
        ("Typed expressions", len(semantic.type_trace))])
    counts = semantic.counts()
    rows = ""
    for category in CATEGORIES:
        passed, failed, warned = (counts[category][r] for r in ("PASS", "FAIL", "WARN"))
        rows += (f'<tr><td>{category}</td><td class="num">{passed}</td>'
                 f'<td class="num{" fail" if failed else ""}">{failed}</td>'
                 f'<td class="num{" warn" if warned else ""}">{warned}</td></tr>')
    st.html(verdict_banner(semantic)
            + f'<div class="counts"><div class="total"><b>{plural(len(semantic.checks), "check")}</b>'
              f'made</div><div class="chips">{chips}</div></div>'
            + '<table class="grid checksum"><thead><tr><th>Category</th><th class="num">Passed</th>'
              '<th class="num">Failed</th><th class="num">Warnings</th></tr></thead>'
              f'<tbody>{rows}</tbody></table>')


def check_matrix_tab(semantic):
    """Every check, with a filter by result and by category."""
    with st.container(key="checks-controls", horizontal=True, vertical_alignment="center"):
        show = st.segmented_control("Show", ["All", "Failed", "Warnings", "Passed"], default="All",
                                    required=True, key="checks_show", label_visibility="collapsed")
        counts = semantic.counts()
        choices = ["Every category"] + [c for c in CATEGORIES if sum(counts[c].values())]
        category = st.selectbox("Category", choices, key="checks_category",
                                label_visibility="collapsed")
    wanted = {"All": None, "Failed": "FAIL", "Warnings": "WARN", "Passed": "PASS"}[show]
    checks = [c for c in semantic.checks
              if (wanted is None or c.result == wanted)
              and (category == "Every category" or c.category == category)]
    st.html(f'<div class="count">{len(checks)} of {plural(len(semantic.checks), "check")}</div>')
    if not checks:
        st.html(empty_box("No checks here", "Choose another filter."))
        return
    rows = "".join(f'<tr><td>{c.category}</td><td class="result {c.result.lower()}">'
                   f'{RESULT_WORDS[c.result]}</td><td class="num">{c.line}</td>'
                   f'<td class="code">{escape(c.detail)}</td></tr>' for c in checks)
    st.html('<div class="scrollbox" tabindex="0"><table class="grid checks"><thead><tr>'
            '<th>Category</th><th>Result</th><th class="num">Line</th><th>Detail</th></tr></thead>'
            f'<tbody>{rows}</tbody></table></div>')


def semantic_errors_tab(result):
    """The semantic errors and warnings, each with its line of code and the ^."""
    semantic, errors = result["semantic"], result["errors"]
    messages = sorted(semantic.messages, key=lambda m: (m.line, m.col))
    if not messages:
        st.html(empty_box("No semantic errors", "Every name, type, call and answer is right."))
        return
    st.html("".join(issue_box(errors, message) for message in messages)
            + f'<div class="count">{plural(len(semantic.errors), "error")}, '
              f'{plural(len(semantic.warnings), "warning")}</div>')


def type_trace_tab(semantic):
    """Line | Expression | Type | Rule, for every expression."""
    lines = sorted({step.line for step in semantic.type_trace})
    if not lines:
        st.html(empty_box("No expressions", "This program has no expressions to type."))
        return
    line = st.selectbox("Line", ["Every line"] + lines, key="trace_line",
                        format_func=lambda x: x if x == "Every line" else f"Line {x}",
                        label_visibility="collapsed")
    steps = [s for s in semantic.type_trace if line == "Every line" or s.line == line]
    rows = "".join(f'<tr><td class="num">{s.line}</td><td class="code">{escape(s.expression)}</td>'
                   f'<td class="code{" bad" if s.type == "error" else ""}">{escape(s.type)}</td>'
                   f'<td>{escape(s.rule)}</td></tr>' for s in steps)
    st.html(f'<div class="count">{plural(len(steps), "expression")}</div>'
            '<div class="scrollbox" tabindex="0"><table class="grid"><thead><tr>'
            '<th class="num">Line</th><th>Expression</th><th>Type</th><th>Rule used</th></tr></thead>'
            f'<tbody>{rows}</tbody></table></div>')


def sdd_view(node):
    """The syntax tree as ViewNodes, like rd_view, with the attributes that
    the semantic analyzer wrote on each expression as a third line."""
    title, _, detail = node.label().partition(" ")
    kind = "group" if isinstance(node, Group) else node_kind(node)
    children = [sdd_view(child) for child in node.children() if child is not None]
    # attribute_text gives "" for a node that is not an expression
    return ViewNode(title, detail, kind, children, note=attribute_text(node))


def sdd_tab(result):
    """The SDD sub-tab in the order of the notes: Step 1 the grammar, Step 2
    the SDD (a clean table, the details in a "Why?" note under it), then the
    S- or L-attributed card with its checker. The whole program's syntax tree
    with its attributes is kept at the end, closed."""
    productions = "".join(f"<div>{escape(rule[0])}</div>" for rule in SDD_RULES)
    st.html("<h3>Step 1 Grammar</h3>" + rules_box([productions]))
    st.html("<h3>Step 2 SDD</h3>" + sdd_table_html() + sdd_why_html())
    sl_card()
    with st.expander("The whole program's syntax tree with its attributes", expanded=False):
        program_attribute_tree(result)


def sl_chip(letter, reason):
    """S or L as a short chip; the reason shows when the mouse is over it."""
    return f'<span class="slchip {letter.lower()}" title="{escape(reason)}">{letter}</span>'


def sdd_table_html():
    """The SDD as in the notes: Production | Semantic rule | Type (S or L)."""
    rows = ""
    for rule in SDD_RULES:
        production, semantic_rule = rule[0], rule[1]
        letter, reason = attribution(rule)
        rows += (f'<tr><td class="code">{escape(production)}</td>'
                 f'<td class="code">{escape(semantic_rule)}</td>'
                 f"<td>{sl_chip(letter, reason)}</td></tr>")
    return ('<div class="scrollbox" tabindex="0"><table class="grid sddtable"><thead><tr>'
            "<th>Production</th><th>Semantic rule</th><th>Type (S or L)</th>"
            f"</tr></thead><tbody>{rows}</tbody></table></div>")


def sdd_why_html():
    """The small "Why?" note under the table: for each rule its attributes,
    synthesized or inherited, and why it is S or L."""
    items = ""
    for rule in SDD_RULES:
        production, _, attributes, kind = rule
        letter, reason = attribution(rule)
        items += (f"<li><code>{escape(production)}</code>: <b>{letter}</b>, {escape(reason)}. "
                  f"Attributes {escape(attributes)}, {escape(kind)}.</li>")
    return ('<details class="whynote"><summary>Why? S or L for each rule</summary>'
            f"<p>{escape(SDD_NOTE)}</p><ul>{items}</ul></details>")


def program_attribute_tree(result):
    """The syntax tree of the whole program (or one statement) with the
    type = value the semantic analyzer wrote on each expression."""
    if result is None:
        st.html(empty_box("No program tree yet", "Press Compile to see it."))
        return
    if result["semantic"].skipped:
        st.html(empty_box("Semantic check skipped", SKIPPED_TEXT))
        return
    lines = result["source"].split("\n")
    statements = [(statement_label(lines, node.line, node.col), node)
                  for node in rd_statements(result["tree"])]
    legend = tree_legend().replace(
        "</div>", '<span><i class="attrkey"></i>Third line: type = value (synthesized)</span></div>')
    tree_viewer("sdd", [("Whole program", result["tree"])] + statements, sdd_view, legend)

# ----- The Annotated Tree sub-tab: the 4 steps of the notes -----
ANNOTATED_SOURCES = ["My program", "Expression evaluation", "Binary to decimal"]
ANNOTATED_LEGEND = ('<div class="legend"><span><b>↑</b> synthesized: worked out from the children</span>'
                    "<span><b>↓</b> inherited: from the parent or a left sibling</span>"
                    "<span><b>lexval</b> the text the tokenizer read</span></div>")


def annotated_dot(tree, with_attributes):
    """An annotated tree as DOT, root at the top, like the Notes-style LL(1)
    tree: the symbol, the text of a terminal under it, and (Step 4) every
    attribute on its own line, like E.val = 19 ↑."""
    lines = []

    def add(node):
        """Add one box and everything below it. Returns its name in DOT."""
        name = f"n{len(lines)}"                              # every box needs its own name
        label = [node.symbol]
        if node.lexeme and node.lexeme != node.symbol:       # NUMBER, then 5 under it
            label.append(node.lexeme)
        if with_attributes:
            label += [sdd.attr_text(node, attr) for attr in node.attrs]
        look = "nonterminal" if node.children else "terminal"
        text = "\\n".join(dot_text(part) for part in label)  # \n: a new line in the box
        lines.append(f'{name} [label="{text}", class={look}];')
        for child in node.children:
            lines.append(f"{name} -> {add(child)};")
        return name

    add(tree)
    return "digraph tree {" + TREE_STYLE + "\n".join(lines) + "}"


def four_steps(example):
    """The 4 steps of the notes for one example, each under a numbered heading."""
    grammar = "".join(f"<div>{escape(line)}</div>" for line in example.grammar)
    st.html("<h3>Step 1 Grammar</h3>" + rules_box([grammar]))

    kinds = {sdd.SYNTHESIZED: "↑ synthesized", sdd.INHERITED: "↓ inherited (and ↑ synthesized)"}
    rows = [(production, rule, kinds[kind]) for production, rule, kind in example.rules]
    st.html("<h3>Step 2 SDD</h3>"
            + html_table(["Production", "Semantic rule", "Attributes"], rows, code_columns=(0, 1)))

    st.html(f'<h3>Step 3 Parse tree</h3><p class="hint">The parse tree of '
            f"<code>{escape(example.text)}</code>, no attributes yet.</p>")
    with st.container(key="ann-parse-tree-fit"):
        st.graphviz_chart(annotated_dot(example.tree, False))

    st.html("<h3>Step 4 Annotated parse tree</h3>"
            '<p class="hint">The same tree with the attributes written at each node. The '
            "synthesized ones are worked out bottom-up: the children first.</p>" + ANNOTATED_LEGEND)
    with st.container(key="ann-annotated-tree-fit"):
        st.graphviz_chart(annotated_dot(example.tree, True))
    order = "".join(f"<li>{escape(step)}</li>" for step in sdd.evaluation_order(example.tree))
    st.html(f'<div class="banner good"><b>Result</b>{escape(example.answer)}</div>'
            '<details class="whynote"><summary>The order of the bottom-up evaluation</summary>'
            f'<ol class="algo">{order}</ol></details>')


def program_choice(result):
    """My program: a menu of the expressions the semantic analyzer checked,
    labelled with their line, and the example of the one chosen (or None)."""
    if result is None:
        st.html(empty_box("Not checked yet", "Press Compile to see the expressions of your "
                                             "program, or choose one of the two examples."))
        return None
    if result["semantic"].skipped:
        st.html(empty_box("Semantic check skipped", SKIPPED_TEXT))
        return None
    found = sdd.program_expressions(result["tree"])
    if not found:
        st.html(empty_box("No expressions", "This program has no expressions to annotate."))
        return None
    labels = [f"Line {node.line}: {expr_text(node)}" for node, _ in found]
    choice = st.selectbox("Expression", range(len(found)), key="ann_expr",
                          format_func=lambda i: labels[i])
    node, statement = found[choice]
    return sdd.program_example(node, statement, expr_text(node))


def annotated_tab(result):
    """The Annotated Tree sub-tab: my program or one of the two examples of
    the notes, each in the same 4 steps."""
    source = st.segmented_control("Example", ANNOTATED_SOURCES, default=ANNOTATED_SOURCES[0],
                                  required=True, key="ann_source", label_visibility="collapsed")
    if source == "Expression evaluation":
        example = sdd.evaluation_example()
    elif source == "Binary to decimal":
        example = sdd.binary_example()
    else:
        example = program_choice(result)
        if example is None:
            return
    four_steps(example)


# ----- The S- or L-attributed card of the SDD sub-tab -----
# The rules of the notes, side by side
SL_RULES = [("S-attributed", ["Uses only synthesized attributes.",
                              "Semantic actions are placed at the right end of the production (postfix).",
                              "Attributes are evaluated bottom-up."]),
            ("L-attributed", ["Uses synthesized and inherited attributes, but each inherited "
                              "attribute only from the parent or left siblings.",
                              "Semantic actions are placed anywhere on the right side of the production.",
                              "Attributes are evaluated by traversing the parse tree depth-first, "
                              "left to right."])]
SL_EXAMPLE = "A → B C { B.i = A.i ; C.i = B.i ; A.s = C.s }"


def sl_card():
    """The card "S-attributed or L-attributed?": the two rules of the notes
    side by side, numbered 1 to 3 in the order of the notes, then a checker
    for one production typed in the box."""
    columns = ""
    for name, points in SL_RULES:
        items = "".join(f"<li>{escape(point)}</li>" for point in points)
        columns += f'<div class="note"><div class="head"><b>{name}</b></div><ol>{items}</ol></div>'
    st.html(f'<h3>S-attributed or L-attributed?</h3><div class="slrules">{columns}</div>')
    text = st.text_input("Check one production", value=SL_EXAMPLE, key="sl_check",
                         help="The production, then its rules in { } with ; between them. "
                              "Write E1, E2 when a symbol comes twice.")
    answer = classify(text)
    look = "bad" if answer.answer == "Neither" else "good"
    mark = "✗" if answer.answer == "Neither" else "✓"
    reasons = "".join(f"<li>{escape(reason)}</li>" for reason in answer.reasons)
    st.html(f'<div class="banner {look}"><b>{mark} {answer.answer}</b><ul>{reasons}</ul></div>')



def symbol_table_tab(result):
    """Every symbol table of the program, Global first. Each table is moved in
    a little more than its parent, so the chain can be seen."""
    if result is None:
        st.html(empty_box("No symbol tables yet", "Press Compile to fill them."))
        return
    semantic = result["semantic"]
    if semantic.skipped:
        st.html(empty_box("No symbol tables", SKIPPED_TEXT))
        return
    tables = semantic.scopes.tables
    names = sum(len(table.symbols) for table in tables)
    html = ('<p class="hint">One table for each scope. A name is looked up in its own table '
            'first, then in the parent, and so on up to Global.</p>'
            f'<div class="count">{plural(len(tables), "table")} · {plural(names, "name")}</div>')
    for table in tables:
        parent = table.parent.name if table.parent else "none"
        chain = " › ".join(escape(name) for name in table.chain())
        html += (f'<div class="symtable" style="--depth: {min(table.depth(), 4)}">'
                 f'<div class="symhead"><b>Table {table.id}: {escape(table.name)}</b>'
                 f'<span>{table.kind} · parent: {escape(parent)}</span></div>'
                 f'<div class="chain">{chain}</div>')
        if table.symbols:
            rows = "".join(
                f'<tr><td class="num">{s.id}</td><td class="code">{escape(s.name)}</td>'
                f'<td>{s.kind}</td><td class="code">{escape(s.type_text())}</td>'
                f'<td class="num">{s.line}:{s.col}</td><td class="code">{escape(s.details())}</td>'
                f'<td>{"yes" if s.has_value else "no"}</td>'
                f'<td>{", ".join(map(str, s.used_on)) or "never"}</td></tr>'
                for s in table.symbols.values())
            html += ('<div class="wide"><table class="grid"><thead><tr><th class="num">Id</th>'
                     '<th>Name</th><th>Kind</th><th>Type</th><th class="num">Declared</th>'
                     '<th>Size / inputs</th><th>Value</th><th>Used on lines</th></tr></thead>'
                     f'<tbody>{rows}</tbody></table></div>')
        else:
            html += '<p class="hint">No names are declared here.</p>'
        html += "</div>"
    st.html(html)


def toggle_focus():
    """Focus: the Output panel gets the whole width. Click again to go back."""
    st.session_state.focus = not st.session_state.get("focus", False)


def output_bar():
    """The title bar of the Output panel, with the Focus button on the right."""
    focused = st.session_state.get("focus", False)
    with st.container(key="output-bar", horizontal=True, vertical_alignment="center"):
        st.html("<h2>Output</h2>", width="content")
        st.button("Exit focus" if focused else "Focus", key="focus-button", type="tertiary",
                  icon=":material/close_fullscreen:" if focused else ":material/open_in_full:",
                  help="Show the Explorer and the Editor again" if focused else
                       "Hide the Explorer and the Editor, so the Output gets the whole width",
                  on_click=toggle_focus)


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

focus_css = FOCUS_CSS if st.session_state.get("focus", False) else ""
st.html(f"<style>:root {{ {THEMES[st.session_state.theme]} "
        f"--editor-height: {EDITOR_HEIGHT}px; }} {CSS} {focus_css}</style>")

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
            output_bar()
            output_tabs(result)

st.html(status_bar(result))
