#!/usr/bin/env python3
# PyEditor - Copyright (C) 2026 William McKeever
# Free software under the GNU General Public License v3 or later; see the LICENSE file.
"""PyEditor - a simple Python editor.

Features:
  - Syntax color-coding
  - Auto-closing (), [], {}, "", ''
  - Auto-indent (and extra indent after a line ending in ':')
  - Light / dark mode (remembered between runs)
  - Tabs, file Explorer, Outline and Minimap (like VS Code)
  - Run (F5) with an Output panel, and a Debugger panel that lists errors with
    their line numbers, the stack trace and each frame's variables (like Godot)
  - Live syntax checking while you type
  - Python, HTML, CSS, JavaScript and JSON: color-coding, outline, problem
    checking; Run opens web pages in your browser (and runs .js with Node.js)
  - Add-on themes (~/.config/pyeditor/themes/*.json)
  - Extensions   (~/.config/pyeditor/extensions/*.py)  -- see EXTENSIONS.md
  - Boilerplate templates (~/.config/pyeditor/templates/*.py)

Run:  python3 pyeditor.py [file.py]
"""

import ast
import bisect
import builtins
import datetime
import getpass
import glob
import hashlib
import importlib.util
import json
import linecache
import keyword
import os
import queue
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import random
import tkinter as tk
import traceback
import unicodedata
import urllib.parse
import warnings
import webbrowser
from html.parser import HTMLParser
from pathlib import Path
from tkinter import filedialog, messagebox, simpledialog, ttk, font as tkfont

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import claude_panel  # noqa: E402  (the Claude chat panel, next to this file)
import formatter as code_formatter  # noqa: E402  (Format Document)
from livepreview import LivePreview  # noqa: E402  (auto-reloading web pages)
from gitpanel import GitPanel  # noqa: E402  (the GIT tab)
from terminalpanel import TerminalPanel  # noqa: E402  (the TERMINAL tab)
import accessibility as a11y  # noqa: E402  (read-aloud and keyboard access)
import mdpreview  # noqa: E402  (Markdown preview)
import findreplace  # noqa: E402  (Find / Replace, Find in Files)
import folding as folding_mod  # noqa: E402  (code folding)
import multicursor  # noqa: E402  (multiple cursors)
import recovery  # noqa: E402  (crash recovery)
import intelui  # noqa: E402  (Python autocomplete, help, Go to Definition, Rename)
import debugpanel  # noqa: E402  (step-through debugger)
import webcheck  # noqa: E402  (warnings for HTML, CSS and JavaScript)
import palette  # noqa: E402  (the Command Palette)
import testpanel  # noqa: E402  (the TESTS tab)
import problemspanel  # noqa: E402  (the PROBLEMS tab)
import packagepanel  # noqa: E402  (the PACKAGES tab)
import singleinstance  # noqa: E402  (one window: files open as tabs in it)
import insertmenu  # noqa: E402  (Insert menu, right-click menu)
from coursepanel import CoursePanel  # noqa: E402  (the COURSE sidebar section)
from snippets import Snippets  # noqa: E402  (Tab-expanding code snippets)
from filechooser import choose_path  # noqa: E402  (Ubuntu's file chooser, with New Folder)

APP_NAME = "PyEditor"
APP_VERSION = "0.7.2"
CONFIG_PATH = os.path.join(os.path.expanduser("~"), ".config", "pyeditor.json")
CONFIG_DIR = os.path.join(os.path.expanduser("~"), ".config", "pyeditor")
THEMES_DIR = os.path.join(CONFIG_DIR, "themes")
EXT_DIR = os.path.join(CONFIG_DIR, "extensions")
TEMPLATES_DIR = os.path.join(CONFIG_DIR, "templates")
APP_DIR = os.path.dirname(os.path.realpath(__file__))
GUIDE_PATH = os.path.join(APP_DIR, "EXTENSIONS.md")
THEME_GUIDE_PATH = os.path.join(APP_DIR, "HOW-TO-CHANGE-THEMES.txt")
# Always kept in the themes folder (copied there if missing):
THEME_HELP_FILES = {"HOW-TO-CHANGE-THEMES.txt": "HOW-TO-CHANGE-THEMES.txt",
                    "theme-template.json": "_TEMPLATE.json"}
INDENT = "    "
UI_SCALE = 1.0  # set in main() from the screen's DPI
MENU_PAD = "   "  # spaces around File, Edit, View… so they're easier to click apart


def px(n):
    """Scale a size in pixels for high-resolution screens."""
    return max(1, int(round(n * UI_SCALE)))


def detect_dpi():
    """The DPI the desktop asks X11 apps to draw at (Xft.dpi), or 96."""
    try:
        out = subprocess.run(["xrdb", "-query"], capture_output=True, text=True,
                             timeout=2).stdout
        m = re.search(r"^Xft\.dpi:\s*([\d.]+)", out, re.MULTILINE)
        if m and float(m.group(1)) >= 48:
            return float(m.group(1))
    except (OSError, subprocess.SubprocessError):
        pass
    return 96.0

# ---------------------------------------------------------------- themes
THEMES = {
    "Paper (light)": {
        "mode": "light",
        "bg": "#fafafa", "fg": "#24292e", "cursor": "#24292e",
        "select": "#cce4ff", "gutter_bg": "#f0f0f0", "gutter_fg": "#6c6c6c",
        "current_line": "#f2f6fb", "output_bg": "#f3f3f3", "output_fg": "#24292e",
        "error": "#c62828", "bracket_match": "#d7e8c8",
        "keyword": "#a626a4", "builtin": "#0179ad", "string": "#3f7f3e",
        "comment": "#707179", "number": "#986801", "defname": "#2867f0",
        "decorator": "#b04500", "self": "#d72f20",
    },
    "Midnight (dark)": {
        "mode": "dark",
        "bg": "#000000", "fg": "#d4d4d4", "cursor": "#ffffff",
        "select": "#203a5c", "gutter_bg": "#000000", "gutter_fg": "#6e7786",
        "current_line": "#101114", "output_bg": "#000000", "output_fg": "#d4d4d4",
        "error": "#f48771", "bracket_match": "#1f3a26",
        "keyword": "#c678dd", "builtin": "#56b6c2", "string": "#98c379",
        "comment": "#7f848e", "number": "#d19a66", "defname": "#61afef",
        "decorator": "#e5c07b", "self": "#e06c75",
    },
    "Sepia (light)": {
        "mode": "light",
        "bg": "#f4ecd8", "fg": "#433422", "cursor": "#433422",
        "select": "#e0cfa8", "gutter_bg": "#ebe0c6", "gutter_fg": "#6e6149",
        "current_line": "#efe5cc", "output_bg": "#ede3cb", "output_fg": "#433422",
        "error": "#b3261e", "bracket_match": "#d9cfa0",
        "keyword": "#8b3a62", "builtin": "#2b6f77", "string": "#59721d",
        "comment": "#756850", "number": "#a55218", "defname": "#3a5a9c",
        "decorator": "#8d6100", "self": "#a8432b",
    },
    "Forest (dark)": {
        "mode": "dark",
        # code colors avoid greens (they blended into the green background) and are all
        # at least 7:1 against it (WCAG AAA)
        "bg": "#111a15", "fg": "#d3dccf", "cursor": "#e8f0e4",
        "select": "#34503f", "gutter_bg": "#0d1510", "gutter_fg": "#aab4ae",
        "current_line": "#18221d", "output_bg": "#0b120e", "output_fg": "#d3dccf",
        "error": "#ff8a8a", "bracket_match": "#3d5a45",
        "keyword": "#ff9ff0", "builtin": "#7fe9ff", "string": "#ffd27a",
        "comment": "#b3aca2", "number": "#c9a8ff", "defname": "#9ec5ff",
        "decorator": "#fff59a", "self": "#ffb27f",
    },
    "Ocean (dark)": {
        "mode": "dark",
        "bg": "#0f1b2d", "fg": "#cfd8e6", "cursor": "#ffffff",
        "select": "#24406b", "gutter_bg": "#0c1626", "gutter_fg": "#6882aa",
        "current_line": "#152338", "output_bg": "#0a1322", "output_fg": "#cfd8e6",
        "error": "#ff8f8f", "bracket_match": "#2a4a5e",
        "keyword": "#ff9ecf", "builtin": "#6fd3e8", "string": "#a5e3a0",
        "comment": "#6f85a7", "number": "#ffc27a", "defname": "#82b4ff",
        "decorator": "#ffd866", "self": "#ff8a8a",
    },
    # One Dark Pro, from the VS Code theme by Binaryify (MIT License,
    # https://github.com/Binaryify/OneDark-Pro). Tk has no see-through colors, so the
    # selection is its color blended over the background. Comments, panel text and errors
    # are a shade lighter than the original so every color reaches 4.5:1 (WCAG AA), as
    # the README promises for the built-in themes.
    "One Dark Pro (dark)": {
        "mode": "dark",
        "bg": "#282c34", "fg": "#abb2bf", "cursor": "#528bff",
        "select": "#404859", "gutter_bg": "#21252b", "gutter_fg": "#9599a1",
        "current_line": "#2c313c", "output_bg": "#282c34", "output_fg": "#abb2bf",
        "error": "#e37981", "bracket_match": "#515a6b",
        "keyword": "#c678dd", "builtin": "#56b6c2", "string": "#98c379",
        "comment": "#9599a1", "number": "#d19a66", "defname": "#61afef",
        "decorator": "#e5c07b", "self": "#e5c07b",
    },
    # Classic Monokai (Wimer Hazenberg, 2006), from VS Code's built-in Monokai theme
    # (MIT License, Copyright (c) Microsoft Corporation; based on Colorsublime-Themes).
    # Selection blended to a solid color; the current-line shade is a little darker and
    # keywords, comments, errors and panel text a little lighter so every color reaches
    # 4.5:1 (WCAG AA), as the README promises for the built-in themes.
    "Monokai (dark)": {
        "mode": "dark",
        "bg": "#272822", "fg": "#f8f8f2", "cursor": "#f8f8f0",
        "select": "#575a5a", "gutter_bg": "#1e1f1c", "gutter_fg": "#979791",
        "current_line": "#2f3029", "output_bg": "#272822", "output_fg": "#f8f8f2",
        "error": "#f66868", "bracket_match": "#49483e",
        "keyword": "#fb5e97", "builtin": "#66d9ef", "string": "#e6db74",
        "comment": "#9b9886", "number": "#ae81ff", "defname": "#a6e22e",
        "decorator": "#fd971f", "self": "#fd971f",
    },
    # Dracula, from the VS Code theme by Zeno Rocha and contributors (MIT License,
    # Copyright (c) 2016 Dracula Theme, https://github.com/dracula/visual-studio-code).
    # Colors as in VS Code, not adjusted for contrast (comments are 3:1). VS Code marks
    # the current line with a border; Tk can't, so it gets Dracula's lighter background.
    "Dracula (dark)": {
        "mode": "dark",
        "bg": "#282a36", "fg": "#f8f8f2", "cursor": "#f8f8f2",
        "select": "#44475a", "gutter_bg": "#21222c", "gutter_fg": "#6272a4",
        "current_line": "#343746", "output_bg": "#282a36", "output_fg": "#f8f8f2",
        "error": "#ff5555", "bracket_match": "#44475a",
        "keyword": "#ff79c6", "builtin": "#8be9fd", "string": "#f1fa8c",
        "comment": "#6272a4", "number": "#bd93f9", "defname": "#50fa7b",
        "decorator": "#50fa7b", "self": "#bd93f9",
    },
    "Snow (light)": {
        "mode": "light",
        "bg": "#ffffff", "fg": "#1f2328", "cursor": "#1f2328",
        "select": "#dbe9ff", "gutter_bg": "#f6f8fa", "gutter_fg": "#68717c",
        "current_line": "#f6f8fa", "output_bg": "#f6f8fa", "output_fg": "#1f2328",
        "error": "#cf222e", "bracket_match": "#dafbe1",
        "keyword": "#cf222e", "builtin": "#0550ae", "string": "#0a3069",
        "comment": "#6e7781", "number": "#0550ae", "defname": "#8250df",
        "decorator": "#953800", "self": "#953800",
    },
    # High-contrast themes (every color at least 7:1 against its background, WCAG AAA)
    "High Contrast (dark)": {
        "mode": "dark",
        "bg": "#000000", "fg": "#ffffff", "cursor": "#ffff00",
        "select": "#0b3d91", "gutter_bg": "#000000", "gutter_fg": "#e0e0e0",
        "current_line": "#1c1c1c", "output_bg": "#000000", "output_fg": "#ffffff",
        "error": "#ff7070", "bracket_match": "#00585e",
        "keyword": "#ffd700", "builtin": "#00e5ff", "string": "#7cfc00",
        "comment": "#c8c8c8", "number": "#ff9de2", "defname": "#87cefa",
        "decorator": "#ffb347", "self": "#ff9e80",
    },
    "High Contrast (light)": {
        "mode": "light",
        "bg": "#ffffff", "fg": "#000000", "cursor": "#000000",
        "select": "#b3d7ff", "gutter_bg": "#ffffff", "gutter_fg": "#1a1a1a",
        "current_line": "#eef3fb", "output_bg": "#ffffff", "output_fg": "#000000",
        "error": "#b00000", "bracket_match": "#ffe680",
        "keyword": "#5b0094", "builtin": "#004f7a", "string": "#005a00",
        "comment": "#4a4a4a", "number": "#8a3b00", "defname": "#0030c0",
        "decorator": "#6e4400", "self": "#9a002e",
    },
    "High Contrast Yellow (dark)": {
        "mode": "dark",
        "bg": "#000000", "fg": "#ffff00", "cursor": "#ffffff",
        "select": "#2a2a6a", "gutter_bg": "#000000", "gutter_fg": "#ffff00",
        "current_line": "#1c1c00", "output_bg": "#000000", "output_fg": "#ffff00",
        "error": "#ff8080", "bracket_match": "#3a3a00",
        "keyword": "#ffffff", "builtin": "#00ffff", "string": "#9dff9d",
        "comment": "#d0d0a0", "number": "#ffb0ff", "defname": "#a0e0ff",
        "decorator": "#ffc870", "self": "#ffc0a0",
    },
}
DEFAULT_THEME = {"light": "Paper (light)", "dark": "Midnight (dark)"}
BUILTIN_THEMES = dict(THEMES)
COLOR_KEYS = [k for k in THEMES["Midnight (dark)"] if k != "mode"]
EVENTS = ("open", "before_save", "save", "change", "theme", "run")

# ------------------------------------------------------------ highlighting
_kw = r"\b(" + "|".join(keyword.kwlist + ["match", "case", "type"]) + r")\b"
_bi = r"\b(" + "|".join(n for n in dir(builtins) if not n.startswith("_")) + r")\b"
TOKEN_RE = re.compile(
    "|".join([
        r"(?P<comment>#[^\n]*)",
        r'(?P<string>[rRbBfFuU]{0,2}("""[\s\S]*?("""|\Z)|\'\'\'[\s\S]*?(\'\'\'|\Z)'
        r'|"[^"\\\n]*(\\.[^"\\\n]*)*"?|\'[^\'\\\n]*(\\.[^\'\\\n]*)*\'?))',
        r"(?P<decorator>^\s*@[\w.]+)",
        r"(?P<defname>(?<=\bdef\s)\w+|(?<=\bclass\s)\w+)",
        r"(?P<keyword>" + _kw + ")",
        r"(?P<self>\b(self|cls)\b)",
        r"(?P<builtin>" + _bi + ")",
        r"(?P<number>\b(0[xX][0-9a-fA-F_]+|0[bB][01_]+|0[oO][0-7_]+|\d[\d_]*\.?\d*([eE][+-]?\d+)?j?)\b)",
    ]),
    re.MULTILINE,
)
TAGS = ["comment", "string", "decorator", "defname", "keyword", "self", "builtin", "number"]

PAIRS = {"(": ")", "[": "]", "{": "}", '"': '"', "'": "'", "`": "`"}
CLOSERS = set(")]}")

# ---------------------------------------------------------------- languages
# Every language maps its pieces onto the same theme color names, so all
# themes work for every language.
LANG_NAMES = {"python": "Python", "html": "HTML", "css": "CSS", "javascript": "JavaScript",
              "json": "JSON", "markdown": "Markdown", "text": "Plain Text"}
EXT_LANG = {".py": "python", ".pyw": "python", ".html": "html", ".htm": "html",
            ".css": "css", ".js": "javascript", ".mjs": "javascript", ".cjs": "javascript",
            ".json": "json", ".txt": "text", ".md": "markdown", ".markdown": "markdown"}
LANG_EXT = {"python": ".py", "html": ".html", "css": ".css", "javascript": ".js",
            "json": ".json", "markdown": ".md", "text": ".txt"}
FILETYPES = {"python": ("Python", "*.py *.pyw"), "html": ("HTML", "*.html *.htm"),
             "css": ("CSS", "*.css"), "javascript": ("JavaScript", "*.js *.mjs *.cjs"),
             "json": ("JSON", "*.json"), "markdown": ("Markdown", "*.md *.markdown"),
             "text": ("Text", "*.txt")}
COMMENTS = {"python": ("#", ""), "javascript": ("//", ""), "css": ("/*", "*/"),
            "html": ("<!--", "-->"), "markdown": ("<!--", "-->")}
VOID_TAGS = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta",
             "param", "source", "track", "wbr"}
OPTIONAL_CLOSE = {"p", "li", "td", "th", "tr", "option", "optgroup", "dt", "dd", "thead",
                  "tbody", "tfoot", "colgroup", "html", "head", "body", "rt", "rp"}
NODE = shutil.which("node")

_js_kw = ("break case catch class const continue debugger default delete do else export "
          "extends finally for from function if import in instanceof let new of return static "
          "super switch throw try typeof var void while with yield async await get set true "
          "false null undefined NaN Infinity").split()
_js_bi = ("console document window navigator location history Math JSON Object Array String "
          "Number Boolean Symbol BigInt Promise Date RegExp Map Set WeakMap WeakSet Error "
          "TypeError RangeError SyntaxError Intl parseInt parseFloat isNaN isFinite setTimeout "
          "setInterval clearTimeout clearInterval requestAnimationFrame fetch localStorage "
          "sessionStorage alert confirm prompt require module exports process globalThis "
          "structuredClone Element HTMLElement Event URL FormData").split()
JS_RE = re.compile("|".join([
    r"(?P<comment>//[^\n]*|/\*[\s\S]*?(?:\*/|\Z))",
    r'(?P<string>"(?:\\.|[^"\\\n])*"?|\'(?:\\.|[^\'\\\n])*\'?|`(?:\\[\s\S]|[^`\\])*`?)',
    r"(?P<defname>(?<=\bfunction )[A-Za-z_$][\w$]*|(?<=\bclass )[A-Za-z_$][\w$]*"
    r"|[A-Za-z_$][\w$]*(?=\s*=\s*(?:async\s*)?(?:function\b|\([^()]*\)\s*=>|[A-Za-z_$][\w$]*\s*=>))"
    r"|\b(?!(?:if|for|while|switch|catch|function|return|with)\b)[A-Za-z_$][\w$]*"
    r"(?=\s*\([^()\n]*\)\s*\{))",
    r"(?P<keyword>\b(?:" + "|".join(_js_kw) + r")\b)",
    r"(?P<self>\bthis\b)",
    r"(?P<builtin>\b(?:" + "|".join(_js_bi) + r")\b)",
    r"(?P<number>\b(?:0[xX][\da-fA-F_]+|0[bB][01_]+|0[oO][0-7_]+"
    r"|\d[\d_]*(?:\.\d+)?(?:[eE][+-]?\d+)?n?)\b)",
    r"(?P<decorator>=>)",
]), re.MULTILINE)

JSON_RE = re.compile("|".join([
    r'(?P<defname>"(?:\\.|[^"\\\n])*"(?=\s*:))',
    r'(?P<string>"(?:\\.|[^"\\\n])*"?)',
    r"(?P<keyword>\b(?:true|false|null)\b)",
    r"(?P<number>-?\b\d+(?:\.\d+)?(?:[eE][+-]?\d+)?\b)",
]))

# Markdown: each group's name is a theme color (a number on the end keeps names unique).
MD_RE = re.compile("|".join([
    r"(?P<string1>^[ \t]*```[^\n]*\n[\s\S]*?(?:^[ \t]*```[ \t]*$|\Z))",   # ``` code block
    r"(?P<comment1><!--[\s\S]*?(?:-->|\Z))",                             # <!-- comment -->
    r"(?P<string2>`[^`\n]+`)",                                           # `inline code`
    r"(?P<defname>^[ \t]{0,3}#{1,6}[ \t].*$)",                            # # Heading
    r"(?P<comment2>^[ \t]{0,3}>.*$)",                                    # > quote
    r"(?P<comment3>^[ \t]{0,3}(?:-[ \t]*){3,}$|^[ \t]{0,3}(?:\*[ \t]*){3,}$)",  # ---
    r"(?P<number1>^[ \t]*(?:[-*+]|\d+[.)])[ \t]+(?:\[[ xX]\][ \t]+)?)",       # - item, 1. item, - [ ]
    r"(?P<builtin>!?\[[^\]\n]*\](?=\())",                               # [link text]
    r"(?P<comment4>(?<=\])\([^)\n]*\))",                                # (https://...)
    r"(?P<keyword>\*\*[^*\n]+\*\*|__[^_\n]+__)",                          # **bold**
    r"(?P<decorator>(?<![*\w])\*[^*\s][^*\n]*\*(?!\*)|(?<!\w)_[^_\s][^_\n]*_(?!\w))",  # *italic*
]), re.M)


def md_tokens(src, start=0, end=None):
    for m in MD_RE.finditer(src, start, len(src) if end is None else end):
        kind = m.lastgroup
        if kind:
            s, e = m.span(kind)
            if e > s:
                yield kind.rstrip("0123456789"), s, e


CSS_COMMENT_STRING = re.compile(r'(?P<comment>/\*[\s\S]*?(?:\*/|\Z))'
                                r'|(?P<string>"(?:\\.|[^"\\\n])*"?|\'(?:\\.|[^\'\\\n])*\'?)')
CSS_SELECTOR_RE = re.compile("|".join([
    r"(?P<decorator>@[\w-]+)",
    r"(?P<self>::?[\w-]+)",
    r"(?P<defname>[.#][\w-]+)",
    r"(?P<string>\[[^\]\n]*\]?)",
    r"(?P<number>(?<![\w-])\d+(?:\.\d+)?(?:px|em|rem|%|vh|vw|dpi|dppx)?\b)",
    r"(?P<keyword>(?<![\w-])[a-zA-Z][\w-]*|\*)",
]))
CSS_DECL_RE = re.compile("|".join([
    r"(?P<self>--[\w-]+)",
    r"(?P<builtin>[\w-]+(?=\s*:))",
    r"(?P<decorator>!important)",
    r"(?P<number>#[0-9a-fA-F]{3,8}\b|(?<![\w-])[-+]?(?:\d+\.?\d*|\.\d+)(?:%|[a-zA-Z]+)?)",
    r"(?P<defname>[\w-]+(?=\())",
    r"(?P<keyword>\b(?:inherit|initial|unset|revert|auto|none|transparent|currentColor)\b)",
]))

HTML_RE = re.compile("|".join([
    r"(?P<comment><!--[\s\S]*?(?:-->|\Z))",
    r"(?P<doctype><![^>]*>?)",
    r"(?P<tag></?[A-Za-z][\w:.-]*(?:\"[^\"]*\"?|'[^']*'?|[^'\"<>])*>?)",
    r"(?P<entity>&#?\w+;)",
]))
TAG_PARTS = re.compile(r'(?P<name>^</?[A-Za-z][\w:.-]*)'
                       r'|(?P<attr>[^\s=/>"\']+)(?:\s*=\s*(?P<value>"[^"]*"?|\'[^\']*\'?|[^\s>]+))?')
EMBED_OPEN = re.compile(r"<(script|style)\b(?:\"[^\"]*\"|'[^']*'|[^'\">])*>", re.IGNORECASE)


def regex_tokens(rx, src, start=0, end=None):
    for m in rx.finditer(src, start, len(src) if end is None else end):
        kind = m.lastgroup
        if kind:
            s, e = m.span(kind)
            if e > s:
                yield kind, s, e


def css_chunks(src, start, end):
    """Split CSS into (kind, s, e) pieces: comment/string tokens, and 'selector' or
    'decl' code chunks (text before a '{' is a selector; text inside braces is
    declarations). Yields comment/string tokens and code chunks in order."""
    masked = list(src[start:end])
    pieces = []
    for m in CSS_COMMENT_STRING.finditer(src, start, end):
        pieces.append((m.lastgroup, m.start(), m.end()))
        for i in range(m.start() - start, m.end() - start):
            if masked[i] != "\n":
                masked[i] = " "
    masked = "".join(masked)
    depth = 0
    for m in re.finditer(r"[^{};]+|[{};]", masked):
        text = m.group()
        if text == "{":
            depth += 1
        elif text == "}":
            depth = max(0, depth - 1)
        elif text != ";" and text.strip():
            nxt = masked[m.end():m.end() + 1]
            kind = "selector" if nxt == "{" or (depth == 0 and nxt != "}") else "decl"
            pieces.append((kind, start + m.start(), start + m.end(), depth))
    return masked, pieces


def css_tokens(src, start=0, end=None):
    end = len(src) if end is None else end
    masked, pieces = css_chunks(src, start, end)
    for piece in pieces:
        kind, s, e = piece[:3]
        if kind in ("comment", "string"):
            yield kind, s, e
        else:
            rx = CSS_SELECTOR_RE if kind == "selector" else CSS_DECL_RE
            for m in rx.finditer(masked, s - start, e - start):
                if m.lastgroup:
                    ms, me = m.span(m.lastgroup)
                    yield m.lastgroup, ms + start, me + start


def _html_plain(src, start, end):
    for m in HTML_RE.finditer(src, start, end):
        kind, base = m.lastgroup, m.start()
        if kind == "comment":
            yield "comment", m.start(), m.end()
        elif kind == "doctype":
            yield "decorator", m.start(), m.end()
        elif kind == "entity":
            yield "number", m.start(), m.end()
        elif kind == "tag":
            for p in TAG_PARTS.finditer(m.group()):
                if p.group("name"):
                    skip = 2 if p.group("name").startswith("</") else 1
                    yield "keyword", base + p.start("name") + skip, base + p.end("name")
                elif p.group("attr"):
                    yield "builtin", base + p.start("attr"), base + p.end("attr")
                    if p.group("value"):
                        yield "string", base + p.start("value"), base + p.end("value")


def html_embedded(src):
    """(language, start, end) for the code inside <script> and <style> blocks."""
    i = 0
    while True:
        m = EMBED_OPEN.search(src, i)
        if not m:
            return
        tag = m.group(1).lower()
        close = re.compile(r"</%s\s*>" % tag, re.IGNORECASE).search(src, m.end())
        body_end = close.start() if close else len(src)
        yield ("javascript" if tag == "script" else "css"), m.end(), body_end
        i = close.end() if close else len(src)


def html_tokens(src, start=0, end=None):
    end = len(src) if end is None else end
    pos = start
    for lang, s, e in html_embedded(src):
        if s >= end:
            break
        yield from _html_plain(src, pos, s)
        yield from tokenize(lang, src, s, min(e, end))
        pos = e
    if pos < end:
        yield from _html_plain(src, pos, end)


def tokenize(lang, src, start=0, end=None):
    """(color_name, start, end) for every colored piece of `src`."""
    if lang == "python":
        return regex_tokens(TOKEN_RE, src, start, end)
    if lang == "javascript":
        return regex_tokens(JS_RE, src, start, end)
    if lang == "json":
        return regex_tokens(JSON_RE, src, start, end)
    if lang == "css":
        return css_tokens(src, start, end)
    if lang == "html":
        return html_tokens(src, start, end)
    if lang == "markdown":
        return md_tokens(src, start, end)
    return iter(())


# ------------------------------------------------------------ code checks
def _line_of(src, pos):
    return src.count("\n", 0, pos) + 1


def bracket_problems(lang, src, start=0, end=None):
    """Unmatched brackets and unclosed strings/comments, ignoring text inside them."""
    end = len(src) if end is None else end
    problems = []
    masked = list(src[start:end])
    for kind, s, e in tokenize(lang, src, start, end):
        if kind not in ("comment", "string"):
            continue
        text = src[s:e]
        if kind == "string" and lang != "css" or kind == "string" and text[:1] in "\"'":
            q = text[0] if text[:1] in "\"'`" else None
            if q and (len(text) < 2 or text[-1] != q or text.endswith("\\" + q)
                      and not text.endswith("\\\\" + q)):
                what = "template string" if q == "`" else "string"
                problems.append({"kind": "error", "line": _line_of(src, s),
                                 "message": f"This {what} is never closed (missing {q})"})
        if kind == "comment" and text.startswith("/*") and not text.endswith("*/"):
            problems.append({"kind": "error", "line": _line_of(src, s),
                             "message": "This /* comment is never closed (missing */)"})
        for i in range(s - start, e - start):
            if masked[i] != "\n":
                masked[i] = " "
    stack = []
    line = _line_of(src, start)
    for ch in masked:
        if ch == "\n":
            line += 1
        elif ch in "([{":
            stack.append((ch, line))
        elif ch in ")]}":
            if not stack:
                problems.append({"kind": "error", "line": line,
                                 "message": f"Extra '{ch}' with no opening bracket before it"})
            else:
                opener, oline = stack.pop()
                if PAIRS[opener] != ch:
                    problems.append({"kind": "error", "line": line,
                                     "message": f"'{ch}' doesn't match the '{opener}' "
                                                f"opened on line {oline}"})
    for opener, oline in stack:
        problems.append({"kind": "error", "line": oline,
                         "message": f"'{opener}' is never closed (missing {PAIRS[opener]})"})
    return problems


def css_problems(src, start=0, end=None):
    end = len(src) if end is None else end
    problems = bracket_problems("css", src, start, end)
    masked, pieces = css_chunks(src, start, end)
    for piece in pieces:
        if piece[0] != "decl":
            continue
        s, e = piece[1], piece[2]
        text = masked[s - start:e - start]
        props = list(re.finditer(r"(?m)^\s*([\w-]+)\s*:", text))
        if len(props) > 1:
            first = props[0]
            problems.append({"kind": "warning", "line": _line_of(src, s + first.start(1)),
                             "message": f"Missing ';' after the '{first.group(1)}' line"})
        elif not props and not re.search(r"[\w-]+\s*:", text) and text.strip():
            problems.append({"kind": "warning",
                             "line": _line_of(src, s + len(text) - len(text.lstrip())),
                             "message": f"Expected 'property: value;' but found "
                                        f"'{text.strip()[:30]}'"})
    return problems


class _HTMLChecker(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack, self.problems, self.ids = [], [], {}

    def _ids(self, attrs, line):
        for k, v in attrs:
            if k == "id" and v:
                if v in self.ids:
                    self.problems.append({"kind": "warning", "line": line,
                                          "message": f"id=\"{v}\" is already used on line "
                                                     f"{self.ids[v]} (ids must be unique)"})
                else:
                    self.ids[v] = line

    def handle_starttag(self, tag, attrs):
        line = self.getpos()[0]
        self._ids(attrs, line)
        if tag not in VOID_TAGS:
            self.stack.append((tag, line))

    def handle_startendtag(self, tag, attrs):
        self._ids(attrs, self.getpos()[0])

    def handle_endtag(self, tag):
        line = self.getpos()[0]
        if tag in VOID_TAGS:
            return
        if tag not in [t for t, _ in self.stack]:
            self.problems.append({"kind": "error", "line": line,
                                  "message": f"</{tag}> has no matching <{tag}> to close"})
            return
        while self.stack:
            t, l = self.stack.pop()
            if t == tag:
                break
            if t not in OPTIONAL_CLOSE:
                self.problems.append({"kind": "warning", "line": l,
                                      "message": f"<{t}> is never closed (</{tag}> on line "
                                                 f"{line} closes its parent first)"})

    def finish(self):
        self.close()
        for t, l in self.stack:
            if t not in OPTIONAL_CLOSE:
                self.problems.append({"kind": "warning", "line": l,
                                      "message": f"<{t}> is never closed (missing </{t}>)"})
        return self.problems


def html_problems(src):
    checker = _HTMLChecker()
    try:
        checker.feed(src)
        problems = checker.finish()
    except Exception as ex:  # html.parser is forgiving, but just in case
        problems = [{"kind": "error", "line": 1, "message": f"Could not read the HTML: {ex}"}]
    for lang, s, e in html_embedded(src):
        problems += (bracket_problems("javascript", src, s, e) if lang == "javascript"
                     else css_problems(src, s, e))
    return problems


def node_syntax_check(src):
    """Ask Node.js to check JavaScript syntax. Returns a list of problems."""
    module = re.search(r"^\s*(import|export)\b", src, re.MULTILINE)
    fd, tmp = tempfile.mkstemp(prefix="pyeditor-", suffix=".mjs" if module else ".js")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(src)
        r = subprocess.run([NODE, "--check", tmp], capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.SubprocessError):
        return []
    finally:
        try:
            os.unlink(tmp)
        except OSError:
            pass
    if r.returncode == 0:
        return []
    line = re.search(re.escape(tmp) + r":(\d+)", r.stderr)
    msg = re.search(r"^(\w*Error: .*)$", r.stderr, re.MULTILINE)
    return [{"kind": "error", "line": int(line.group(1)) if line else 1,
             "message": msg.group(1) if msg else r.stderr.strip().splitlines()[-1]}]


def parse_node_error(text):
    """Turn a Node.js error printout into the Debugger's error format."""
    m = re.search(r"^(\w*(?:Error|Exception)\w*)(?:: (.*))?$", text, re.MULTILINE)
    if not m:
        return None
    frames = []
    # "at fn (/home/you/app.js:3:12)", "at file:///home/you/app.mjs:3:12",
    # "at fn (C:\\Users\\you\\app.js:3:12)"; node:internal frames are left out
    for fm in re.finditer(r"^\s+at (?:(.+?) \()?(?:file://(?=/))?/?((?<=/)[A-Za-z]:/[^():\n]+|"
                          r"/[^():\n]+|[A-Za-z]:\\[^():\n]+):(\d+):(\d+)\)?\s*$",
                          text, re.MULTILINE):
        path = urllib.parse.unquote(fm.group(2)) if "file://" in fm.group(0) else fm.group(2)
        frames.append({"file": path, "line": int(fm.group(3)),
                       "func": fm.group(1) or "<anonymous>",
                       "code": linecache.getline(path, int(fm.group(3))).strip(),
                       "locals": {}})
    frames.reverse()
    if not frames:
        first = re.match(r"(?:file://)?(/[^:\n]+):(\d+)", text.strip())
        if first:
            frames.append({"file": first.group(1), "line": int(first.group(2)), "func": "",
                           "code": linecache.getline(first.group(1), int(first.group(2))).strip(),
                           "locals": {}})
    return {"type": m.group(1), "message": m.group(2) or "", "frames": frames}


# ---------------------------------------------------------------- outlines
class _HTMLOutline(HTMLParser):
    LANDMARKS = {"header", "nav", "main", "section", "article", "aside", "footer", "form",
                 "table", "ul", "ol", "script", "style", "head", "body"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.items, self.stack, self.heading = [], [], None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        heading = re.fullmatch(r"h[1-6]", tag)
        show = heading or tag in self.LANDMARKS or a.get("id")
        if show:
            label = tag + (f"#{a['id']}" if a.get("id") else "")
            if a.get("class"):
                label += "." + ".".join(a["class"].split())
            depth = sum(1 for _, shown in self.stack if shown)
            self.items.append([depth, label, self.getpos()[0], "class" if heading else "func"])
            if heading:
                self.heading = self.items[-1]
        if tag not in VOID_TAGS:
            self.stack.append((tag, bool(show)))

    def handle_data(self, data):
        if self.heading is not None and data.strip():
            item = self.heading
            if "  " not in item[1]:
                item[1] += "  " + data.strip()[:40]

    def handle_endtag(self, tag):
        if self.heading and re.fullmatch(r"h[1-6]", tag):
            self.heading = None
        names = [t for t, _ in self.stack]
        if tag in names:
            while self.stack and self.stack.pop()[0] != tag:
                pass


JS_OUTLINE = re.compile(
    r"^(\s*)(?:export\s+)?(?:default\s+)?(?:async\s+)?"
    r"(?:function\*?\s+([\w$]+)|class\s+([\w$]+)"
    r"|(?:const|let|var)\s+([\w$]+)\s*=\s*(?:async\s*)?(?:function\b|\([^()]*\)\s*=>|[\w$]+\s*=>)"
    r"|(?:static\s+)?(?!(?:if|for|while|switch|catch|return|function|else)\b)([\w$]+)"
    r"\s*\([^()]*\)\s*\{)")


def outline_items(lang, src):
    """(indent, label, line, tag) for the Outline panel, for non-Python languages."""
    items = []
    if lang == "javascript":
        for i, line in enumerate(src.split("\n"), 1):
            m = JS_OUTLINE.match(line)
            if m:
                ind = len(m.group(1).expandtabs(4))
                if m.group(3):
                    items.append((ind, f"◆ {m.group(3)}", i, "class"))
                else:
                    name = m.group(2) or m.group(4) or m.group(5)
                    items.append((ind, f"ƒ {name}()", i, "func"))
    elif lang == "css":
        masked, pieces = css_chunks(src, 0, len(src))
        for piece in pieces:
            if piece[0] == "selector":
                raw = masked[piece[1]:piece[2]]  # comments already blanked out
                text = " ".join(raw.split())
                lead = len(raw) - len(raw.lstrip())
                items.append((piece[3], text[:60], _line_of(src, piece[1] + lead),
                              "class" if text.startswith("@") else "func"))
    elif lang == "markdown":
        in_code = False
        for i, line in enumerate(src.split("\n"), 1):
            if line.lstrip().startswith("```"):
                in_code = not in_code
                continue
            m = None if in_code else re.match(r"^ {0,3}(#{1,6})[ \t]+(.+?)[ \t#]*$", line)
            if m:
                level = len(m.group(1))
                try:        # "**Big** _idea_ with `code` and [a link](x)" -> plain words
                    label = " ".join(mdpreview.plain_text(m.group(2)).split()) or m.group(2)
                except Exception:      # noqa: BLE001  (show the heading as typed instead)
                    label = m.group(2)
                items.append(((level - 1) * 4, label[:60], i,
                              "class" if level <= 2 else "func"))
    elif lang == "html":
        p = _HTMLOutline()
        try:
            p.feed(src)
            p.close()
        except Exception:
            pass
        items = [tuple(x) for x in p.items]
    return items


def tk_sequence(shortcut):
    """Turn a shortcut like "Ctrl+Shift+D" or "F6" into a tkinter key sequence."""
    *mods, key = [p.strip() for p in shortcut.split("+")]
    names = {"ctrl": "Control", "control": "Control", "alt": "Alt", "shift": "Shift"}
    try:
        mods = [names[m.lower()] for m in mods]
    except KeyError as ex:
        raise ValueError(f"unknown key modifier {ex} in shortcut {shortcut!r}") from None
    if len(key) == 1 and key.isalpha():
        if "Shift" in mods:
            mods.remove("Shift")
            key = key.upper()
        else:
            key = key.lower()
    return "<" + "-".join(mods + [key]) + ">"


class ExtensionAPI:
    """The `editor` object an extension's setup(editor) function receives.

    See EXTENSIONS.md for a guide and examples.
    """

    def __init__(self, app, name):
        self._app = app
        self.name = name
        self.root = app.root

    @property
    def text(self):
        """The current tab's raw tkinter Text widget, for advanced use."""
        return self._app.text

    # ---- the document
    @property
    def path(self):
        """Full path of the open file, or None if it hasn't been saved yet."""
        return self._app.path

    @property
    def theme(self):
        """The current theme's colors, as a dict (e.g. editor.theme["keyword"])."""
        return dict(THEMES[self._app.theme_name])

    @property
    def language(self):
        """The current tab's language: "python", "html", "css", "javascript", "json",
        "markdown" or "text"."""
        return self._app.doc.lang

    def get_text(self):
        return self.text.get("1.0", "end-1c")

    def set_text(self, new_text):
        self.text.edit_separator()
        self.text.delete("1.0", "end")
        self.text.insert("1.0", new_text)
        self.text.edit_separator()
        self._app.schedule_highlight()

    def get_selection(self):
        return self.text.get("sel.first", "sel.last") if self.text.tag_ranges("sel") else ""

    def replace_selection(self, new_text):
        if self.text.tag_ranges("sel"):
            self.text.delete("sel.first", "sel.last")
        self.insert(new_text)

    def insert(self, new_text):
        """Type text at the cursor."""
        self.text.insert("insert", new_text)
        self._app.schedule_highlight()

    def cursor(self):
        """(line, column) of the cursor, both starting at 1."""
        line, col = self.text.index("insert").split(".")
        return int(line), int(col) + 1

    def set_cursor(self, line, column=1):
        self.text.mark_set("insert", f"{line}.{column - 1}")
        self.text.see("insert")
        self._app.after_cursor_move()

    def current_line(self):
        return self.text.get("insert linestart", "insert lineend")

    # ---- talking to the user
    def print(self, *args, error=False):
        """Write to the output panel at the bottom."""
        self._app.write_output(" ".join(map(str, args)) + "\n", "err" if error else None)

    def message(self, text, title=None):
        messagebox.showinfo(title or self.name, text, parent=self.root)

    def ask(self, prompt, title=None, default=""):
        """Ask for a line of text. Returns None if the user cancels."""
        return simpledialog.askstring(title or self.name, prompt, initialvalue=default,
                                      parent=self.root)

    # ---- adding things to the editor
    def ask_claude(self, question):
        """Sends `question` to the Claude panel (with the open file, like typing it)."""
        self._app.claude.ask(str(question))

    def add_menu_item(self, label, callback, shortcut=None):
        """Add an item under Extensions > <this extension>."""
        self._app._ext_items[self.name].append((label, self._wrap(callback), shortcut))
        if shortcut:
            self.bind_key(shortcut, callback)
        if not self._app._loading:
            self._app.build_extensions_menu()

    def add_snippet(self, language, prefix, body, description=""):
        """Add a snippet: typing `prefix` then Tab inserts `body` (VS Code snippet syntax:
        $1, ${1:default}, $0). language: "python", "html", "css", "javascript", "json"
        "markdown" or "text"."""
        self._app.snippets.add(language, prefix, body, description)

    def add_toolbar_button(self, label, callback):
        b = tk.Button(self._app.toolbar, text=label, command=self._wrap(callback),
                      relief="flat", padx=10, pady=2, bd=0, cursor="hand2")
        b.pack(side="left", padx=2)
        self._app.buttons.append(b)
        self._app._ext_widgets.append(b)
        if not self._app._loading:
            self._app.apply_theme()

    def bind_key(self, shortcut, callback):
        """Run callback() when a shortcut like "Ctrl+Shift+D" or "F6" is pressed."""
        self._app.add_ext_binding(tk_sequence(shortcut), self._wrap(callback))

    def on(self, event, callback):
        """Run callback when something happens. Events and what callback gets:
        open(path), before_save(path), save(path), change(), theme(name), run(path)."""
        if event not in EVENTS:
            raise ValueError(f"unknown event {event!r}; choose from {', '.join(EVENTS)}")
        self._app._ext_hooks[event].append(self._wrap(callback))

    def add_theme(self, name, colors, mode="dark", base=None):
        """Add a theme to the Theme menu. Colors you leave out come from `base`
        (a built-in theme name) or the default light/dark theme."""
        self._app.ext_themes[name] = self._app.make_theme(
            {"mode": mode, "base": base, "colors": colors}, name)
        if not self._app._loading:
            self._app.refresh_themes()

    def add_syntax_rule(self, pattern, color, bold=False, italic=False):
        """Color every match of a regular expression.
        color: "#rrggbb", a theme color name like "keyword", or
        {"light": "#...", "dark": "#..."}."""
        self._app._ext_rules.append((re.compile(pattern, re.MULTILINE), color, bold, italic))
        if not self._app._loading:
            self._app.apply_theme()
            self._app.schedule_highlight()

    def _wrap(self, fn):
        app, name = self._app, self.name

        def safe(*args, **kwargs):
            try:
                return fn(*args, **kwargs)
            except Exception:
                app.write_output(f"[{name}] error:\n{traceback.format_exc()}\n", "err")
        return safe


# ------------------------------------------------------------------ helpers
def can_install_system_packages():
    """True on Linux systems with apt and a graphical password prompt (not in a snap)."""
    return (sys.platform.startswith("linux") and not os.environ.get("SNAP")
            and bool(shutil.which("apt-get")) and bool(shutil.which("pkexec")))


# Refresh the software list (it's fine if that partly fails: one broken software
# source shouldn't block the install), then install. Wait up to 2 minutes if another
# installer such as Software Updater is busy.
NODE_INSTALL_SCRIPT = ("apt-get -o DPkg::Lock::Timeout=120 update; "
                       "apt-get -o DPkg::Lock::Timeout=120 install -y nodejs")


def node_install_failure_reason(code, output):
    """A plain-English reason the Node.js install failed."""
    if code == 126:
        return "The password window was closed before the install could start."
    if code == 127 and "apt-get" not in output:
        return ("Ubuntu didn't accept the password, or this account isn't allowed to "
                "install software.")
    if re.search(r"Could not get lock|Unable to acquire the dpkg frontend lock", output):
        return ("Another program is installing software right now (often Software "
                "Updater). Wait for it to finish, then try again.")
    if re.search(r"Unable to locate package nodejs|has no installation candidate", output):
        return ("Ubuntu's software list doesn't include Node.js. Turn on the "
                "\"Community-maintained (universe)\" source in Software & Updates, then "
                "try again.")
    if re.search(r"Temporary failure resolving|Could not resolve|Failed to fetch", output) \
            and "Setting up nodejs" not in output:
        return "PyEditor couldn't reach Ubuntu's software servers. Check your internet."
    if re.search(r"No space left on device", output):
        return "Your disk is full."
    errors = re.findall(r"^E: (.+)$", output, re.MULTILINE)
    if errors:
        return errors[-1]
    return f"The installer stopped with code {code}."


def sharp_text_setting():
    """GNOME's XWayland scaling value as text (e.g. "1.0"), or None if not on GNOME/Linux."""
    if not sys.platform.startswith("linux") or os.environ.get("XDG_SESSION_TYPE") != "wayland":
        return None
    try:
        r = subprocess.run(["gsettings", "get", "org.gnome.mutter.wayland",
                            "xwayland-scaling-factor"], capture_output=True, text=True,
                           timeout=3)
    except (OSError, subprocess.SubprocessError):
        return None
    return r.stdout.strip() if r.returncode == 0 else None


def blend(widget, c1, c2, amount):
    """Mix two colors: amount=0 gives c1, amount=1 gives c2."""
    a, b = widget.winfo_rgb(c1), widget.winfo_rgb(c2)
    return "#" + "".join(f"{int((x * (1 - amount) + y * amount) / 257):02x}"
                         for x, y in zip(a, b))


LINK_RE = re.compile(r'File "([^"]+)", line (\d+)'
                     r'|(?:file://)?(/[^\s():\'"]+\.\w+):(\d+)(?::\d+)?')
SKIP_NAMES = {"__pycache__", "node_modules", "venv"}

# Runs the user's program. On an error it prints a clean traceback and writes
# the stack frames (with their variables) to a JSON file for the Debugger.
INPUT_SIGNAL = "\x1b]pyeditor-input\x07"   # the runner prints this when input() waits

RUNNER = r'''
import bdb, builtins, json, linecache, os, runpy, sys, traceback, types

def _input(prompt=""):
    """input() that tells PyEditor it's waiting, so the Output panel can take the answer."""
    sys.stdout.write(str(prompt) + "\x1b]pyeditor-input\x07")
    sys.stdout.flush()
    line = sys.stdin.readline()
    if not line:
        raise EOFError("no more input (the program was stopped)")
    return line[:-1] if line.endswith("\n") else line

builtins.input = _input
_path = sys.argv[1]
_report = os.environ.pop("PYEDITOR_REPORT", None)
_debug = os.environ.pop("PYEDITOR_DEBUG", None)
_appdir = os.environ.pop("PYEDITOR_APPDIR", None)
sys.argv = sys.argv[1:]
sys.path[0] = os.path.dirname(os.path.abspath(_path))

_SKIP = {"<string>", runpy.__file__, bdb.__file__}
if _appdir:
    _SKIP.add(os.path.join(_appdir, "dbgchild.py"))

def _skip(name):
    return name in _SKIP or name.startswith("<frozen runpy")

def _show(value):
    try:
        text = repr(value)
    except Exception as ex:
        text = "<could not show: %s>" % ex
    return text if len(text) <= 300 else text[:297] + "..."

_HIDE = (types.ModuleType, types.FunctionType, types.BuiltinFunctionType, type)

try:
    if _debug and _appdir:
        sys.path.insert(0, _appdir)
        import dbgchild as _pyeditor_dbg
        del sys.path[0]
        _pyeditor_dbg.run(os.path.abspath(_path), _debug)
    else:
        runpy.run_path(_path, run_name="__main__")
except SystemExit:
    raise
except BaseException as exc:
    frames = []
    for frame, lineno in traceback.walk_tb(exc.__traceback__):
        fname = frame.f_code.co_filename
        if _skip(fname):
            continue
        frames.append({
            "file": fname if fname.startswith("<") else os.path.abspath(fname),
            "line": lineno,
            "func": frame.f_code.co_name,
            "code": linecache.getline(fname, lineno).strip(),
            "locals": {k: _show(v) for k, v in frame.f_locals.items()
                       if not k.startswith("__") and not isinstance(v, _HIDE)},
        })
    message = str(exc)
    if isinstance(exc, SyntaxError):
        message = exc.msg
        if exc.filename:
            frames.append({"file": os.path.abspath(exc.filename), "line": exc.lineno or 1,
                           "func": "<module>", "code": (exc.text or "").strip(),
                           "locals": {}})
    te = traceback.TracebackException.from_exception(exc)
    te.stack = traceback.StackSummary.from_list(
        [f for f in te.stack if not _skip(f.filename)])
    sys.stderr.write("".join(te.format()))
    sys.stderr.flush()
    if _report:
        with open(_report, "w", encoding="utf-8") as f:
            json.dump({"type": type(exc).__name__, "message": message,
                       "frames": frames[-60:]}, f)
    sys.exit(1)
'''


class CodeText(tk.Text):
    """A Text widget that sends a <<Change>> event after every edit."""

    def __init__(self, master, **kw):
        super().__init__(master, **kw)
        self._orig = self._w + "_orig"
        self.tk.call("rename", self._w, self._orig)
        self.tk.createcommand(self._w, self._proxy)

    def _proxy(self, command, *args):
        result = self.tk.call((self._orig, command) + args)
        if command in ("insert", "delete", "replace"):
            self.event_generate("<<Change>>", when="tail")
        return result

    def destroy(self):
        try:
            self.tk.deletecommand(self._w)
        except tk.TclError:
            pass
        super().destroy()


class LineNumbers(tk.Canvas):
    """Line numbers, ✖/▲ problem marks and ▾/▸ fold arrows beside a text view."""

    def __init__(self, master, doc, text=None):
        super().__init__(master, width=48, highlightthickness=0, bd=0)
        self.doc = doc
        self.view = text          # a second (split) view of the document, or None
        self.fg = self.cur = self.err = self.warn = "#999"
        self.dim = "#999"
        self.bind("<Button-1>", self.on_click)

    @property
    def t(self):
        return self.view or self.doc.text

    def redraw(self):
        self.delete("all")
        t, font = self.t, self.doc.app.font
        folding = self.doc.app.folding
        last = int(t.index("end-1c").split(".")[0])
        width = font.measure("0" * max(3, len(str(last)))) + px(48)   # ✖/▲ and ▾/▸
        if int(self["width"]) != width:
            self.configure(width=width)
        self.arrow_x = width - px(12)
        cur = int(t.index("insert").split(".")[0])
        errors, warnings_ = self.doc.error_lines, self.doc.warning_lines
        app = self.doc.app
        bps = set(app.debug.bps.lines(self.doc)) if hasattr(app, "debug") else set()
        paused = getattr(self.doc, "debug_line", None)
        i = t.index("@0,0")
        first = int(i.split(".")[0])
        if last <= 3000:
            lines, offset = t.get("1.0", "end-1c").split("\n"), 1
        else:
            lines, offset = t.get(f"{first}.0", f"{first}.0 + 400 lines").split("\n"), first
        small = (font.cget("family"), max(7, int(font.cget("size")) - 3))
        while True:
            d = t.dlineinfo(i)
            if d is None:
                break
            n = int(i.split(".")[0])
            color = self.cur if n == cur else self.fg
            mark = self.err if n in errors else self.warn if n in warnings_ else None
            if mark:
                color = mark
                self.create_rectangle(0, d[1], px(4), d[1] + d[3], fill=mark, width=0)
            if n == paused:
                # where the debugger is paused: an arrow (a shape, not only a color)
                self.create_text(px(13), d[1] + d[3] // 2, anchor="center", text="➜",
                                 fill=self.cur, font=small)
            elif n in bps:
                r = max(3, min(d[3] // 2 - 2, px(6)))
                cy = d[1] + d[3] // 2
                self.create_oval(px(13) - r, cy - r, px(13) + r, cy + r, fill=self.err,
                                 outline=self.err)
            elif mark:
                # a shape too, so errors and warnings don't rely on color alone
                self.create_text(px(13), d[1] + d[3] // 2, anchor="center",
                                 text="✖" if n in errors else "▲", fill=mark, font=small)
            self.create_text(width - px(22), d[1], anchor="ne", text=str(n), fill=color,
                             font=font)
            if folding.folded_at(t, n):
                self.create_text(self.arrow_x, d[1] + d[3] // 2, anchor="center", text="▸",
                                 fill=self.cur, font=small)
            elif 0 <= n - offset < len(lines) and folding_mod.is_foldable(lines, n - offset):
                self.create_text(self.arrow_x, d[1] + d[3] // 2, anchor="center", text="▾",
                                 fill=self.dim, font=small)
            nxt = t.index(f"{i} +1 display lines linestart")
            if nxt == i or t.compare(nxt, ">=", "end"):
                break
            i = nxt

    def on_click(self, e):
        """Click a ▾/▸ arrow to fold or unfold that block; click by a line number to set or
        remove a breakpoint (Python files)."""
        t = self.t
        n = int(t.index(f"@0,{e.y}").split(".")[0])
        if e.x < getattr(self, "arrow_x", 0) - px(10):
            if self.doc.lang == "python":
                self.doc.app.debug.bps.toggle(self.doc, n)
            return
        self.doc.app.folding.toggle(t, n)


class PeerText(tk.Text):
    """A second view of a document's text: same text, colors and undo, its own cursor and
    scroll position. Sends <<Change>> after edits, like CodeText."""

    def __init__(self, master, source, **kw):
        tk.BaseWidget._setup(self, master, {})
        self.tk.call(source._w, "peer", "create", self._w, *self._options(kw))
        self.children = {}
        master.children[self._name] = self
        self._orig = self._w + "_orig"
        self.tk.call("rename", self._w, self._orig)
        self.tk.createcommand(self._w, self._proxy)

    def _proxy(self, command, *args):
        result = self.tk.call((self._orig, command) + args)
        if command in ("insert", "delete", "replace"):
            self.event_generate("<<Change>>", when="tail")
        return result

    def destroy(self):
        try:
            self.tk.deletecommand(self._w)
        except tk.TclError:
            pass
        super().destroy()


class SplitView(tk.Frame):
    """View > Split Editor: a second editor beside the first, showing any open file (or a
    second place in the same one)."""

    def __init__(self, app, parent):
        super().__init__(parent, bd=0, highlightthickness=0)
        self.app = app
        self.doc = None
        self.peer = None
        self.gutter = None
        self.bar = tk.Frame(self)
        self.bar.pack(side="top", fill="x")
        self.pick = tk.Menubutton(self.bar, font=app.ui_font, relief="flat", bd=0, padx=px(10),
                                  pady=px(5), cursor="hand2", direction="below")
        self.pick_menu = tk.Menu(self.pick, tearoff=0, postcommand=self._fill_menu)
        self.pick.configure(menu=self.pick_menu)
        self.pick.pack(side="left")
        self.close_btn = tk.Label(self.bar, text="×", font=app.ui_bold, padx=px(8),
                                  cursor="hand2")
        self.close_btn.pack(side="right")
        self.close_btn.bind("<Button-1>", lambda e: app.toggle_split(False))
        self.body = tk.Frame(self)
        self.body.pack(fill="both", expand=True)

    def _fill_menu(self):
        m = self.pick_menu
        try:
            m.delete(0, "end")
        except tk.TclError:          # an empty menu, on Python 3.10/3.11
            pass
        for d in self.app.docs:
            m.add_command(label=("● " if d.modified else "   ") + d.name,
                          command=lambda d=d: self.show(d))

    def show(self, doc):
        app = self.app
        if self.peer is not None:
            if self.doc is not None and self.gutter in getattr(self.doc, "extra_gutters", []):
                self.doc.extra_gutters.remove(self.gutter)
            for w in self.body.winfo_children():
                w.destroy()
        self.doc = doc
        src = doc.text
        self.gutter = LineNumbers(self.body, doc, text=None)
        self.peer = PeerText(self.body, src, font=app.font, wrap="none", bd=0, padx=px(8),
                             pady=px(6), highlightthickness=0, insertwidth=px(2),
                             tabs=(app.font.measure(INDENT),), undo=True)
        self.gutter.view = self.peer
        self.peer.doc = doc
        ys = ttk.Scrollbar(self.body, orient="vertical", command=self.peer.yview)
        xs = ttk.Scrollbar(self.body, orient="horizontal", command=self.peer.xview)
        self.peer.configure(yscrollcommand=lambda *a: (ys.set(*a), self.gutter.redraw()),
                            xscrollcommand=xs.set)
        self.gutter.pack(side="left", fill="y")
        ys.pack(side="right", fill="y")
        xs.pack(side="bottom", fill="x")
        self.peer.pack(side="left", fill="both", expand=True)
        doc.extra_gutters = getattr(doc, "extra_gutters", []) + [self.gutter]
        self.peer.mark_set("insert", src.index("insert"))
        self.peer.yview(src.index("@0,0"))
        app.bind_text(doc, self.peer)
        if getattr(app, "_theme_cache", None):
            self.apply_theme(app._theme_cache)
        self.pick.configure(text=f"{doc.name}  ▾")

    def apply_theme(self, t):
        bg = t["gutter_bg"]
        for w in (self, self.bar, self.body, self.close_btn):
            w.configure(bg=bg)
        self.close_btn.configure(fg=t["fg"])
        self.pick.configure(bg=bg, fg=t["fg"], activebackground=t["select"],
                            activeforeground=t["fg"])
        if self.peer is not None:
            self.peer.configure(bg=t["bg"], fg=t["fg"], insertbackground=t["cursor"],
                                selectbackground=t["select"], selectforeground=t["fg"],
                                inactiveselectbackground=t["select"], font=self.app.font,
                                tabs=(self.app.font.measure(INDENT),))
            g = self.gutter
            g.configure(bg=bg)
            g.fg, g.cur, g.err, g.warn = t["gutter_fg"], t["fg"], t["error"], t["decorator"]
            g.dim = blend(self.app.root, t["gutter_bg"], t["gutter_fg"], 0.6)
            g.redraw()


def menu_last(m):
    """Index of a menu's last item, or None when it's empty. (On Python 3.10/3.11 asking an
    empty menu raises an error instead of answering None.)"""
    try:
        return m.index("end")
    except tk.TclError:
        return None


def line_starts(src):
    """Character offset where each line starts."""
    starts, pos = [0], 0
    while True:
        pos = src.find("\n", pos) + 1
        if not pos:
            return starts
        starts.append(pos)


class Minimap(tk.Canvas):
    """A tiny zoomed-out picture of the whole file. Click or drag to jump."""
    def __init__(self, master, doc):
        self.WIDTH = px(96)
        super().__init__(master, width=self.WIDTH, highlightthickness=0, bd=0, cursor="hand2")
        self.doc = doc
        self.line_h, self.nlines = 3.0, 1
        self.bind("<Button-1>", self.on_click)
        self.bind("<B1-Motion>", self.on_click)
        self.bind("<Configure>", lambda e: self.redraw())
        self.bind("<Button-4>", lambda e: self.doc.yview("scroll", -3, "units"))
        self.bind("<Button-5>", lambda e: self.doc.yview("scroll", 3, "units"))
        self.bind("<MouseWheel>",
                  lambda e: self.doc.yview("scroll", -1 if e.delta > 0 else 1, "units"))

    def redraw(self):
        try:
            if not self.winfo_exists() or not self.winfo_ismapped():
                return
        except tk.TclError:
            return              # its tab was closed
        self.delete("all")
        t = THEMES[self.doc.app.theme_name]
        src = self.doc.text.get("1.0", "end-1c")
        lines = src.split("\n")
        n = max(1, len(lines))
        self.nlines = n
        lh = self.line_h = min(3.0 * UI_SCALE, max(1, self.winfo_height()) / n)
        bar = max(lh - (UI_SCALE if lh >= 2 * UI_SCALE else 0), 0.6)
        cw = UI_SCALE      # width of one character
        x_off = px(4)
        w = self.WIDTH - px(4)
        dim = blend(self, t["fg"], t["bg"], 0.45)
        if n <= 8000:
            self.draw_picture(src, lines, t, dim, lh, bar, cw, x_off, w)
        for line in self.doc.warning_lines:
            self.create_rectangle(0, (line - 1) * lh, 3, (line - 1) * lh + max(lh, 2),
                                  fill=t["decorator"], width=0)
        for line in self.doc.error_lines:
            self.create_rectangle(0, (line - 1) * lh, self.WIDTH, (line - 1) * lh + max(lh, 2),
                                  fill=t["error"], width=0)
        self.draw_viewport()

    def draw_picture(self, src, lines, t, dim, lh, bar, cw, x_off, w):
        """Paint the text as colored bars into one image (thousands of separate canvas
        shapes made redrawing slow in long files)."""
        W = int(w)
        H = max(1, min(int(len(lines) * lh) + 2, max(1, self.winfo_height())))
        rows = {}           # pixel row -> list of colors
        bg = self.cget("bg")

        def paint(ln, c0, c1, color):
            x0, x1 = int(x_off + c0 * cw), min(int(x_off + c1 * cw + 0.999), W)
            if x0 >= x1:
                return
            y0 = int(ln * lh)
            for y in range(y0, min(max(int(ln * lh + bar), y0 + 1), H)):
                row = rows.get(y)
                if row is None:
                    row = rows[y] = [bg] * W
                row[x0:x1] = [color] * (x1 - x0)
        nonspace = re.compile(r"\S+")
        # in long files several lines share one pixel row: draw just one of them
        keep, last_y = set(), -1
        for i in range(len(lines)):
            y = int(i * lh)
            if y != last_y:
                keep.add(i)
                last_y = y
        for i, line in enumerate(lines):
            if i not in keep:
                continue
            for m in nonspace.finditer(line):
                if x_off + m.start() * cw >= W:
                    break
                paint(i, m.start(), m.end(), dim)
        if len(src) < 400_000:
            starts = line_starts(src)
            n = len(lines)
            cached = getattr(self.doc, "_tokens", None)
            toks = cached[1] if cached and cached[0] == src else tokenize(self.doc.lang, src)
            for kind, s, e in toks:
                ln = bisect.bisect_right(starts, s) - 1
                if ln not in keep and (ln + 1 >= n or starts[ln + 1] >= e):
                    continue
                while s < e and ln < n:
                    seg_end = min(e, starts[ln] + len(lines[ln]))
                    if seg_end > s and ln in keep:
                        paint(ln, s - starts[ln], seg_end - starts[ln], t[kind])
                    ln += 1
                    s = starts[ln] if ln < n else e
        img = tk.PhotoImage(master=self, width=W, height=H)
        blank = "{" + " ".join([bg] * W) + "}"
        data = " ".join(["{" + " ".join(rows[y]) + "}" if y in rows else blank
                         for y in range(H)])
        img.put(data)              # the whole picture in one call
        self._img = img            # keep a reference, or Tk drops the picture
        self.create_image(0, 0, image=img, anchor="nw")

    def draw_viewport(self):
        self.delete("viewport")
        if not self.winfo_ismapped():
            return
        first, last = self.doc.text.yview()
        total = self.nlines * self.line_h
        t = THEMES[self.doc.app.theme_name]
        self.create_rectangle(0, first * total, self.WIDTH, max(last * total, first * total + 6),
                              fill=blend(self, t["bg"], t["fg"], 0.10), outline="",
                              tags="viewport")
        self.tag_lower("viewport")

    def on_click(self, e):
        total = self.nlines * self.line_h
        if total <= 0:
            return
        first, last = self.doc.text.yview()
        self.doc.yview("moveto", max(0.0, e.y / total - (last - first) / 2))


class Document:
    """One open file: its tab, text area, line numbers and minimap."""

    def __init__(self, app, path=None):
        self.app = app
        self.path = path
        self.problems = []        # live syntax check: {"kind", "line", "message"}
        self.runtime_lines = {}   # line -> message, from the last run's error
        self.ext_bind_ids = []
        self.lang_override = None  # set from View > Language, or by a template
        self._hl_job = None

        self.frame = tk.Frame(app.doc_area)
        self.text = CodeText(self.frame, font=app.font, undo=True, maxundo=-1,
                             autoseparators=True, wrap="none", bd=0, padx=px(8), pady=px(6),
                             highlightthickness=0, tabs=(app.font.measure(INDENT),),
                             insertwidth=px(2))
        self.gutter = LineNumbers(self.frame, self)
        self.minimap = Minimap(self.frame, self)
        self.ys = ttk.Scrollbar(self.frame, orient="vertical", command=self.yview)
        self.xs = ttk.Scrollbar(self.frame, orient="horizontal", command=self.text.xview)
        self.text.configure(yscrollcommand=lambda *a: (self.ys.set(*a), self.on_scroll()),
                            xscrollcommand=self.xs.set)
        self.gutter.pack(side="left", fill="y")
        self.ys.pack(side="right", fill="y")
        if app.config.get("show_minimap", True):
            self.minimap.pack(side="right", fill="y")
        self.xs.pack(side="bottom", fill="x")
        self.text.pack(side="left", fill="both", expand=True)

        self.tab = tk.Frame(app.tabbar, cursor="hand2")
        self.tab_line = tk.Frame(self.tab, height=px(2))  # accent under the active tab
        self.tab_line.pack(side="bottom", fill="x")
        self.tab_label = tk.Label(self.tab, font=app.ui_font, padx=px(10), pady=px(5))
        self.tab_close = tk.Label(self.tab, text="×", font=app.ui_font, padx=px(4))
        self.tab_label.pack(side="left")
        self.tab_close.pack(side="left", padx=(0, px(6)))
        for w in (self.tab, self.tab_label):
            w.bind("<Button-1>", lambda e: app.switch_to(self))
            w.bind("<Button-2>", lambda e: app.close_doc(self))
        self.tab_close.bind("<Button-1>", lambda e: app.close_doc(self))
        self.tab.pack(side="left", padx=(0, 1))

    @property
    def name(self):
        return os.path.basename(self.path) if self.path else "Untitled"

    @property
    def modified(self):
        return bool(self.text.edit_modified())

    @property
    def lang(self):
        if self.lang_override:
            return self.lang_override
        if self.path:
            return EXT_LANG.get(os.path.splitext(self.path)[1].lower(), "text")
        return "python"

    @property
    def is_python(self):
        return self.lang == "python"

    @property
    def error_lines(self):
        lines = {p["line"]: p["message"] for p in self.problems if p["kind"] == "error"}
        lines.update(self.runtime_lines)
        return lines

    @property
    def warning_lines(self):
        return {p["line"]: p["message"] for p in self.problems if p["kind"] == "warning"}

    def is_blank(self):
        return not self.path and not self.modified and not self.text.get("1.0", "end-1c")

    def yview(self, *args):
        self.text.yview(*args)
        self.on_scroll()

    def on_scroll(self):
        self.gutter.redraw()
        self.minimap.draw_viewport()
        if self.app.md_preview.doc is self:
            if getattr(self, "_sync_job", None):
                self.app.root.after_cancel(self._sync_job)
            self._sync_job = self.app.root.after(80, self.app.sync_md_preview, self)

    def schedule_highlight(self):
        if self._hl_job:
            self.app.root.after_cancel(self._hl_job)
        self._hl_job = self.app.root.after(60, self.app.highlight, self)

    def destroy(self):
        if self._hl_job:
            self.app.root.after_cancel(self._hl_job)
        self.frame.destroy()
        self.tab.destroy()


class PyEditor:
    def __init__(self, root, paths=()):
        self.root = root
        self.ui_scale = UI_SCALE
        self.docs, self.doc = [], None
        self.proc = None
        self.runtime_error = None
        self.config = self.load_config()
        self.theme_name = self.config.get("theme", DEFAULT_THEME["dark"])
        self._analysis_job = None
        self.file_themes, self.ext_themes = {}, {}
        self.ext_names, self._ext_vars, self._ext_submenus = [], {}, []
        self._ext_items, self._ext_keymap, self._ext_widgets, self._ext_rules = {}, [], [], []
        self._ext_hooks = {e: [] for e in EVENTS}
        self._loading = False
        self._dbg_rows = {}
        self._queue = queue.Queue()  # background threads hand results to the UI here
        pd = self.config.get("project_dir")
        self.project_dir = pd if pd and os.path.isdir(pd) else None

        size = self.config.get("font_size", 12)
        self.mono_fonts = self.find_mono_fonts()
        family = self.config.get("font_family")
        if family not in set(tkfont.families()):
            family = next((f for f in ("JetBrains Mono", "Fira Code", "DejaVu Sans Mono",
                                       "Ubuntu Mono", "Monospace")
                           if f in self.mono_fonts),
                          self.mono_fonts[0] if self.mono_fonts else "TkFixedFont")
        self.font = tkfont.Font(family=family, size=size)
        self.ui_font = tkfont.nametofont("TkDefaultFont").copy()
        self.ui_bold = tkfont.Font(font=self.ui_font, weight="bold")
        self.ui_small = tkfont.Font(font=self.ui_font, weight="bold")
        self.set_ui_font(self.config.get("ui_font_family"), self.config.get("ui_font_size"),
                         save=False)

        self.snippets = Snippets(self, os.path.join(CONFIG_DIR, "snippets"))
        self.preview = LivePreview(
            on_report=lambda m: self._queue.put((self.on_browser_report, (m,))))
        self.speaker = a11y.Speaker()
        self.folding = folding_mod.Folding(self)
        self.recovery = recovery.Recovery()
        self._active_view = None          # the split view's text, while it has the focus
        multicursor.MultiCursor.install(self.root)
        self.root.bind("<FocusOut>", self._on_focus_out, add="+")
        self.root.bind("<Unmap>", self.close_popups, add="+")        # minimized
        self.intel = intelui.CodeIntel(self)
        self.debug = debugpanel.Debug(self)
        self.palette = palette.CommandPalette(self)
        if "read_aloud" not in self.config:        # first run: on if a screen reader is on
            self.config["read_aloud"] = a11y.screen_reader_running() and self.speaker.available()
        self.read_aloud_var = tk.BooleanVar(value=bool(self.config.get("read_aloud")))
        self._spoken_line = None
        self.build_ui()
        self.course = CoursePanel(self, self.sidebar)   # after the Claude panel: it reads its notes
        for tree in (self.explorer, self.outline, self.course.tree, self.debug_tv, self.git.tree):
            tree.bind("<<TreeviewSelect>>", lambda e, t=tree: self.speak_tree_item(t), add="+")
        self.bind_keys()
        self.ensure_user_dirs()
        self.build_templates_menu()
        self.load_user_themes()
        self.new_doc()
        self.load_extensions()  # also builds the Theme menu and applies the theme

        session = [] if paths else self.config.get("open_files", [])
        for p in [p for p in session if os.path.isfile(p)] + list(paths):
            self.open_file(p)
        current = self.config.get("current_file")
        if not paths and current:
            for d in self.docs:
                if d.path == current:
                    self.switch_to(d)
        if not self.project_dir and self.doc.path:
            self.project_dir = os.path.dirname(self.doc.path)
        self.refresh_explorer()
        self.apply_layout()
        self.update_title()
        self._poll_queue()
        self.root.after(1200, self.first_run_checks)
        self.root.after(600, self.offer_recovery)
        self._recovery_job = self.root.after(4000, self.recovery_tick)

    def _poll_queue(self):
        """Run work that background threads queued up (tkinter isn't thread-safe)."""
        try:
            while True:
                func, args = self._queue.get_nowait()
                func(*args)
        except queue.Empty:
            pass
        self._poll_job = self.root.after(30, self._poll_queue)

    # ---------------------------------------------------- current document
    @property
    def text(self):
        v = self._active_view
        if v is not None and getattr(v, "doc", None) is self.doc and v.winfo_exists():
            return v
        return self.doc.text

    def focus_view(self, doc, widget):
        """Typing goes to `widget` (the main editor of a tab, or the split view)."""
        main = widget is doc.text
        self._active_view = None if main else widget
        if doc is not self.doc and doc in self.docs:
            self.doc = doc
            self.style_tabs()
            self.update_title()
        if self.findbar.is_open():
            self.findbar.schedule()

    @property
    def path(self):
        return self.doc.path if self.doc else None

    @path.setter
    def path(self, value):
        self.doc.path = value

    @property
    def gutter(self):
        return self.doc.gutter

    # ---------------------------------------------------------------- UI
    def build_ui(self):
        m = re.match(r"(\d+)x(\d+)", self.config.get("size", "1200x780"))
        w, h = (int(m.group(1)), int(m.group(2))) if m else (1200, 780)
        self.root.geometry(f"{min(px(w), self.root.winfo_screenwidth())}x"
                           f"{min(px(h), self.root.winfo_screenheight() - px(60))}")
        self.style = ttk.Style(self.root)
        self.style.theme_use("clam")

        menubar = tk.Menu(self.root)
        m_file = tk.Menu(menubar, tearoff=0)
        m_file.add_command(label="New File", accelerator="Ctrl+N", command=self.new_file)
        self.m_tmpl = tk.Menu(m_file, tearoff=0)  # filled by build_templates_menu
        m_file.add_cascade(label="New from Template", menu=self.m_tmpl)
        m_file.add_command(label="New Website…", command=self.new_website)
        m_file.add_command(label="Open File…", accelerator="Ctrl+O", command=self.open_dialog)
        m_file.add_command(label="Open Folder…", command=self.open_folder_dialog)
        self.m_recent = tk.Menu(m_file, tearoff=0, postcommand=self.fill_recent_menu)
        m_file.add_cascade(label="Open Recent", menu=self.m_recent)
        m_file.add_separator()
        m_file.add_command(label="Save", accelerator="Ctrl+S", command=self.save_command)
        self.m_file = m_file
        m_file.add_command(label="Save As…", accelerator="Ctrl+Shift+S", command=self.save_as)
        m_file.add_command(label="Close Tab", accelerator="Ctrl+W",
                           command=lambda: self.close_doc(self.doc))
        self.auto_save_var = tk.BooleanVar(value=self.config.get("auto_save", False))
        mode = self.config.get("auto_save_when", "1.5") if self.auto_save_var.get() else "off"
        self.auto_save_mode = tk.StringVar(value=mode)
        m_auto = tk.Menu(m_file, tearoff=0)
        self.m_auto = m_auto
        for label, value in (("Off", "off"),
                             ("1.5 seconds after you stop typing", "1.5"),
                             ("5 seconds after you stop typing", "5"),
                             ("30 seconds after you stop typing", "30"),
                             ("2 minutes after you stop typing", "120"),
                             ("When you switch tabs or leave PyEditor", "focus")):
            m_auto.add_radiobutton(label=label, variable=self.auto_save_mode, value=value,
                                   command=self.set_auto_save_mode)
        m_file.add_cascade(label="Auto Save", menu=m_auto)
        m_file.add_separator()
        m_file.add_command(label="Set Author Name…", command=self.set_author)
        m_file.add_separator()
        m_file.add_command(label="Quit", accelerator="Ctrl+Q", command=self.quit)
        menubar.add_cascade(underline=len(MENU_PAD) + 0, label=MENU_PAD + "File" + MENU_PAD, menu=m_file)

        m_edit = tk.Menu(menubar, tearoff=0)
        m_edit.add_command(label="Undo", accelerator="Ctrl+Z",
                           command=lambda: self.text.event_generate("<<Undo>>"))
        m_edit.add_command(label="Redo", accelerator="Ctrl+Y",
                           command=lambda: self.text.event_generate("<<Redo>>"))
        m_edit.add_separator()
        m_edit.add_command(label="Toggle Comment", accelerator="Ctrl+/", command=self.toggle_comment)
        m_edit.add_command(label="Select All", accelerator="Ctrl+A", command=self.select_all)
        m_edit.add_command(label="Go to Line…", accelerator="Ctrl+G", command=self.go_to_line_dialog)
        m_edit.add_separator()
        m_edit.add_command(label="Find…", accelerator="Ctrl+F", command=lambda: self.findbar.show())
        m_edit.add_command(label="Replace…", accelerator="Ctrl+H",
                           command=lambda: self.findbar.show(replace=True))
        m_edit.add_command(label="Find Next", accelerator="F3",
                           command=lambda: self.findbar.step(1))
        m_edit.add_command(label="Find Previous", accelerator="Shift+F3",
                           command=lambda: self.findbar.step(-1))
        m_edit.add_command(label="Find in Files…", accelerator="Ctrl+Shift+F",
                           command=self.find_in_files)
        m_edit.add_separator()
        m_fold = tk.Menu(m_edit, tearoff=0)
        self.m_fold = m_fold
        m_fold.add_command(label="Fold Block", accelerator="Ctrl+Shift+[",
                           command=lambda: self.folding.fold_here(self.text))
        m_fold.add_command(label="Unfold Block", accelerator="Ctrl+Shift+]",
                           command=lambda: self.folding.unfold_here(self.text))
        m_fold.add_command(label="Fold All", command=lambda: self.folding.fold_all(self.text))
        m_fold.add_command(label="Unfold All", command=lambda: self.folding.unfold_all(self.text))
        m_edit.add_cascade(label="Folding", menu=m_fold)
        m_cur = tk.Menu(m_edit, tearoff=0)
        self.m_cur = m_cur
        m_cur.add_command(label="Add Cursor Above", accelerator="Ctrl+Shift+Up",
                          command=lambda: self.mc().add_vertical(-1))
        m_cur.add_command(label="Add Cursor Below", accelerator="Ctrl+Shift+Down",
                          command=lambda: self.mc().add_vertical(1))
        m_cur.add_command(label="Add Next Occurrence", accelerator="Ctrl+D",
                          command=lambda: self.mc().add_next_match())
        m_cur.add_command(label="Select All Occurrences", accelerator="Ctrl+Shift+L",
                          command=lambda: self.mc().add_all_matches())
        m_cur.add_command(label="Back to One Cursor", accelerator="Escape",
                          command=lambda: self.mc().clear())
        m_cur.add_separator()
        m_cur.add_command(label="(Alt+Click adds a cursor where you click)", state="disabled")
        m_edit.add_cascade(label="Multiple Cursors", menu=m_cur)
        m_edit.add_separator()
        m_py = tk.Menu(m_edit, tearoff=0)
        self.m_py = m_py
        self.autocomplete_var = tk.BooleanVar(value=self.config.get("autocomplete", True))
        m_py.add_command(label="Show Suggestions", accelerator="Ctrl+Shift+Space",
                         command=self.suggest)
        m_py.add_checkbutton(label="Suggest While Typing", variable=self.autocomplete_var,
                             command=self.set_autocomplete)
        m_py.add_separator()
        m_py.add_command(label="Show Help for Name", accelerator="Ctrl+K",
                         command=lambda: self.intel.help_here())
        m_py.add_command(label="Go to Definition", accelerator="F12",
                         command=lambda: self.intel.go_to_definition())
        m_py.add_command(label="Go Back", accelerator="Alt+Left",
                         command=lambda: self.intel.go_back())
        m_py.add_command(label="Rename Symbol…", accelerator="F2",
                         command=lambda: self.intel.rename())
        m_py.add_separator()
        m_py.add_command(label="(Ctrl+Click a name to go to its definition)", state="disabled")
        m_edit.add_cascade(label="Python Code", menu=m_py)
        m_edit.add_separator()
        m_edit.add_command(label="Format Document", accelerator="Ctrl+Shift+I",
                           command=self.format_document)
        self.format_on_save_var = tk.BooleanVar(value=self.config.get("format_on_save", False))
        self.lint_var = tk.BooleanVar(value=self.config.get("lint", True))
        m_edit.add_checkbutton(label="Format on Save", variable=self.format_on_save_var,
                               command=self.set_format_on_save)
        m_edit.add_checkbutton(label="Python Code Warnings (Ruff)", variable=self.lint_var,
                               command=self.set_lint)
        m_edit.add_separator()
        m_edit.add_command(label="Insert Snippet…", accelerator="Ctrl+Space",
                           command=self.snippet_picker)
        m_edit.add_command(label="My Snippets…", command=self.edit_my_snippets)
        self.snippets_tab_var = tk.BooleanVar(value=self.config.get("snippets_tab", True))
        m_edit.add_checkbutton(label="Tab Expands Snippets", variable=self.snippets_tab_var,
                               command=self.set_snippets_tab)
        menubar.add_cascade(underline=len(MENU_PAD) + 0, label=MENU_PAD + "Edit" + MENU_PAD, menu=m_edit)
        m_ins = tk.Menu(menubar, tearoff=0, postcommand=lambda: insertmenu.fill(m_ins, self))
        self.m_ins = m_ins
        insertmenu.fill(m_ins, self)
        menubar.add_cascade(underline=len(MENU_PAD) + 0, label=MENU_PAD + "Insert" + MENU_PAD,
                            menu=m_ins)
        # right-click menu in the editor, and the menu Ctrl+I opens at the cursor
        self.m_popins = tk.Menu(self.root, tearoff=0)
        self.m_context = tk.Menu(self.root, tearoff=0)

        m_view = tk.Menu(menubar, tearoff=0)
        self.show_vars = {k: tk.BooleanVar(value=self.config.get(k, True))
                          for k in ("show_sidebar", "show_minimap", "show_panel",
                                    "show_claude")}
        m_view.add_checkbutton(label="Sidebar (Explorer & Outline)", accelerator="Ctrl+B",
                               variable=self.show_vars["show_sidebar"],
                               command=lambda: self.toggle_view("show_sidebar", False))
        m_view.add_checkbutton(label="Minimap", variable=self.show_vars["show_minimap"],
                               command=lambda: self.toggle_view("show_minimap", False))
        m_view.add_checkbutton(label="Output & Debugger Panel", accelerator="Ctrl+J",
                               variable=self.show_vars["show_panel"],
                               command=lambda: self.toggle_view("show_panel", False))
        m_view.add_checkbutton(label="Claude Panel", accelerator="Ctrl+L",
                               variable=self.show_vars["show_claude"],
                               command=lambda: self.toggle_view("show_claude", False))
        self.lang_var = tk.StringVar(value="python")
        m_lang = tk.Menu(m_view, tearoff=0)
        for key, name in LANG_NAMES.items():
            m_lang.add_radiobutton(label=name, value=key, variable=self.lang_var,
                                   command=lambda k=key: self.set_language(k))
        m_view.add_cascade(label="Language", menu=m_lang)
        m_view.add_separator()
        m_view.add_command(label="Show Debugger", command=lambda: self.show_panel("debugger"))
        m_view.add_command(label="Problems in the Whole Project",
                           command=lambda: (self.show_panel("problems"), self.problems.check()))
        m_view.add_command(label="Packages (Add Libraries like pygame)",
                           command=lambda: self.show_panel("packages"))
        m_view.add_command(label="Command Palette…", accelerator="Ctrl+Shift+P",
                           command=lambda: self.palette.open())
        m_view.add_command(label="Show Output", command=lambda: self.show_panel("output"))
        m_view.add_separator()
        m_view.add_command(label="Split Editor", accelerator="Ctrl+\\", command=self.toggle_split)
        m_view.add_command(label="Markdown Preview", accelerator="Ctrl+Shift+V",
                           command=self.toggle_md_preview)
        m_view.add_command(label="Open Markdown Preview in Browser",
                           command=self.open_md_in_browser)
        m_view.add_separator()
        m_view.add_command(label="Toggle Light/Dark", accelerator="Ctrl+T", command=self.toggle_theme)
        m_view.add_command(label="Bigger Text", accelerator="Ctrl++", command=lambda: self.zoom(1))
        m_view.add_command(label="Smaller Text", accelerator="Ctrl+-", command=lambda: self.zoom(-1))
        m_view.add_separator()
        m_acc = tk.Menu(m_view, tearoff=0)
        self.m_acc = m_acc
        m_acc.add_checkbutton(label="Read Aloud", accelerator="Ctrl+Alt+A",
                              variable=self.read_aloud_var, command=self.set_read_aloud)
        m_acc.add_separator()
        m_acc.add_command(label="Read Current Line", accelerator="Ctrl+Alt+R",
                          command=self.read_current_line)
        m_acc.add_command(label="Read Problems", accelerator="Ctrl+Alt+E", command=self.read_problems)
        m_acc.add_command(label="Read Output", accelerator="Ctrl+Alt+O", command=self.read_output)
        m_acc.add_command(label="Read Claude's Last Reply", accelerator="Ctrl+Alt+C",
                          command=self.read_claude_reply)
        m_acc.add_command(label="Where Am I?", accelerator="Ctrl+Alt+W", command=self.where_am_i)
        m_acc.add_command(label="Stop Speaking", accelerator="Ctrl+Alt+X",
                          command=self.speaker.stop)
        m_acc.add_separator()
        m_acc.add_command(label="Next Area", accelerator="F6", command=lambda: self.cycle_area(1))
        m_acc.add_command(label="Previous Area", accelerator="Shift+F6",
                          command=lambda: self.cycle_area(-1))
        m_acc.add_command(label="Keyboard Help…", accelerator="F1", command=self.keyboard_help)
        m_view.add_cascade(label="Accessibility", menu=m_acc)
        menubar.add_cascade(underline=len(MENU_PAD) + 0, label=MENU_PAD + "View" + MENU_PAD, menu=m_view)

        self.theme_var = tk.StringVar(value=self.theme_name)
        self.m_theme = m_theme = tk.Menu(menubar, tearoff=0)  # filled by build_theme_menu
        menubar.add_cascade(underline=len(MENU_PAD) + 0, label=MENU_PAD + "Theme" + MENU_PAD, menu=m_theme)

        self.font_var = tk.StringVar(value=self.font.cget("family"))
        m_font = tk.Menu(menubar, tearoff=0)
        m_font.add_command(label="Choose Code Font…", command=lambda: self.font_dialog("editor"))
        m_font.add_command(label="Choose Menu & Panel Font…",
                           command=lambda: self.font_dialog("ui"))
        m_font.add_separator()
        m_font.add_command(label="Quick pick (fixed-width):", state="disabled")
        for fam in self.mono_fonts:
            m_font.add_radiobutton(label=fam, variable=self.font_var, value=fam,
                                   command=lambda f=fam: self.set_font(f))
        menubar.add_cascade(underline=len(MENU_PAD) + 1, label=MENU_PAD + "Font" + MENU_PAD, menu=m_font)

        self.m_ext = m_ext = tk.Menu(menubar, tearoff=0)  # filled by build_extensions_menu
        menubar.add_cascade(underline=len(MENU_PAD) + 1, label=MENU_PAD + "Extensions" + MENU_PAD, menu=m_ext)

        m_run = tk.Menu(menubar, tearoff=0)
        m_run.add_command(label="Run Current File", accelerator="F5", command=self.run)
        m_run.add_command(label="Pause", accelerator="F8", command=lambda: self.debug.pause())
        m_run.add_command(label="Stop", accelerator="Shift+F5", command=self.stop)
        m_run.add_separator()
        m_run.add_command(label="Run All Tests", accelerator="Ctrl+Shift+T",
                          command=self.run_tests)
        m_run.add_command(label="Run Tests in This File",
                          command=lambda: (self.show_panel("tests"), self.tests.run_file()))
        m_run.add_command(label="Run Failed Tests",
                          command=lambda: (self.show_panel("tests"), self.tests.run_failed()))
        m_run.add_separator()
        m_run.add_command(label="Toggle Breakpoint", accelerator="F9",
                          command=self.toggle_breakpoint)
        m_run.add_command(label="Remove All Breakpoints",
                          command=lambda: self.debug.bps.clear_all())
        m_run.add_command(label="Step Through from the Start", accelerator="F11",
                          command=lambda: self.debug_step("into"))
        m_run.add_command(label="Continue", accelerator="F5", command=self.run)
        m_run.add_command(label="Step Over", accelerator="F10",
                          command=lambda: self.debug_step("over"))
        m_run.add_command(label="Step Into", accelerator="F11",
                          command=lambda: self.debug_step("into"))
        m_run.add_command(label="Step Out", accelerator="Shift+F11",
                          command=lambda: self.debug_step("out"))
        m_run.add_separator()
        m_run.add_command(label="Terminal", accelerator="Ctrl+`", command=self.toggle_terminal)
        m_run.add_command(label="New Terminal (Restart the Shell)",
                          command=lambda: (self.show_panel("terminal"), self.terminal.restart()))
        m_run.add_separator()
        m_run.add_command(label="Open Web Page in Browser", command=self.open_in_browser)
        if can_install_system_packages():
            m_run.add_separator()
            m_run.add_command(label="Install Node.js (for JavaScript)…",
                              command=lambda: self.offer_node_install(asked_by_user=True))
        self.m_run = m_run
        menubar.add_cascade(underline=len(MENU_PAD) + 0, label=MENU_PAD + "Run" + MENU_PAD, menu=m_run)
        self.root.config(menu=menubar)
        self.menus = [menubar, m_file, self.m_tmpl, self.m_recent, m_edit, self.m_fold,
                      self.m_cur, self.m_py, self.m_auto, self.m_ins, self.m_popins, self.m_context, m_view, self.m_acc, m_lang, m_theme, m_font,
                      m_ext, m_run]

        self.chrome = []        # frames/labels painted in the gutter color
        self.headers = []       # small section-title labels

        # Toolbar
        self.toolbar = tk.Frame(self.root, padx=px(6), pady=px(4))
        self.toolbar.pack(side="top", fill="x")
        self.chrome.append(self.toolbar)
        self.buttons = []
        for label, cmd in (("New", self.new_file), ("Open", self.open_dialog),
                           ("Save", self.save_command)):
            self.buttons.append(self.make_button(self.toolbar, label, cmd))
        self.save_btn = self.buttons[-1]
        self.run_btn = self.make_button(self.toolbar, "▶  Run", self.run)
        self.pause_btn = self.make_button(self.toolbar, "⏸  Pause", lambda: self.debug.pause())
        self.stop_btn = self.make_button(self.toolbar, "■  Stop", self.stop)
        self.buttons += [self.run_btn, self.pause_btn, self.stop_btn]
        self.theme_btn = self.make_button(self.toolbar, "", self.toggle_theme, side="right")
        self.buttons.append(self.theme_btn)

        # Status bar (packed before the main area so it always stays visible)
        self.statusbar = tk.Frame(self.root)
        self.statusbar.pack(side="bottom", fill="x")
        self.status = tk.Label(self.statusbar, anchor="w", padx=px(8), pady=px(2),
                               font=self.ui_font)
        self.status.pack(side="left", fill="x", expand=True)
        self.problem_label = tk.Label(self.statusbar, padx=px(10), font=self.ui_font, cursor="hand2")
        self.problem_label.pack(side="right")
        self.problem_label.bind("<Button-1>", lambda e: self.show_panel("debugger"))
        self.chrome += [self.statusbar]

        # Main area: sidebar | (editor over bottom panel)
        self.hpaned = tk.PanedWindow(self.root, orient="horizontal", sashwidth=px(5), bd=0)
        self.hpaned.pack(fill="both", expand=True)

        self.sidebar = tk.PanedWindow(self.hpaned, orient="vertical", sashwidth=px(5), bd=0)
        self.build_explorer()
        self.build_outline()

        self.center = tk.PanedWindow(self.hpaned, orient="vertical", sashwidth=px(5), bd=0)
        self.hpaned.add(self.sidebar, width=px(self.config.get("sidebar_width", 230)),
                        minsize=px(140))
        self.hpaned.add(self.center, stretch="always", minsize=px(300))

        editor_col = tk.Frame(self.center)
        self.tabbar = tk.Frame(editor_col)
        self.tabbar.pack(side="top", fill="x")
        self.tab_stop = tk.Label(self.tabbar, text="■", font=self.ui_bold, padx=px(10),
                                 cursor="hand2")
        self.tab_run = tk.Label(self.tabbar, text="▶", font=self.ui_bold, padx=px(10),
                                cursor="hand2")
        self.tab_stop.pack(side="right")
        self.tab_run.pack(side="right")
        self.tab_run.bind("<Button-1>", lambda e: self.run())
        self.tab_stop.bind("<Button-1>", lambda e: self.stop())
        self.doc_split = tk.PanedWindow(editor_col, orient="horizontal", sashwidth=px(5), bd=0)
        self.doc_split.pack(fill="both", expand=True)
        self.doc_area = tk.Frame(self.doc_split)
        self.doc_split.add(self.doc_area, stretch="always", minsize=px(200))
        self.findbar = findreplace.FindBar(self, editor_col)
        self.split = SplitView(self, self.doc_split)
        self.md_preview = mdpreview.MarkdownPreview(self, self.doc_split)
        self.center.add(editor_col, stretch="always", minsize=px(150))
        self.chrome += [self.tabbar, self.tab_run, self.tab_stop, editor_col]

        self.build_bottom_panel()
        self.center.add(self.bottom, height=px(self.config.get("panel_height", 200)),
                        stretch="never", minsize=px(80))

        self.claude = claude_panel.ClaudePanel(self, self.hpaned)
        self.hpaned.add(self.claude.frame, width=px(self.config.get("claude_width", 360)),
                        stretch="never", minsize=px(240))

        self.root.protocol("WM_DELETE_WINDOW", self.quit)

    def make_button(self, parent, label, cmd, side="left"):
        b = tk.Button(parent, text=label, command=cmd, relief="flat", padx=px(10), pady=px(2),
                      bd=0, cursor="hand2", font=self.ui_font)
        b.pack(side=side, padx=px(2))
        return b

    def section_header(self, parent, title):
        bar = tk.Frame(parent)
        bar.pack(side="top", fill="x")
        lbl = tk.Label(bar, text=title, font=self.ui_small, anchor="w", padx=px(10), pady=px(4))
        lbl.pack(side="left")
        self.chrome.append(bar)
        self.headers.append(lbl)
        return bar, lbl

    def small_button(self, parent, text, cmd, tip=None):
        b = tk.Label(parent, text=text, font=self.ui_bold, padx=px(5), cursor="hand2")
        b.pack(side="right")
        b.bind("<Button-1>", lambda e: cmd())
        self.headers.append(b)
        return b

    def build_explorer(self):
        frame = tk.Frame(self.sidebar)
        bar, self.explorer_title = self.section_header(frame, "EXPLORER")
        self.small_button(bar, "…", self.open_folder_dialog)
        self.small_button(bar, "↻", self.refresh_explorer)
        self.small_button(bar, "+", self.new_file_in_folder)
        self.explorer = ttk.Treeview(frame, show="tree", selectmode="browse")
        sb = ttk.Scrollbar(frame, orient="vertical", command=self.explorer.yview)
        self.explorer.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.explorer.pack(fill="both", expand=True)
        self.explorer.bind("<<TreeviewOpen>>", lambda e: self.expand_dir(self.explorer.focus()))
        self.explorer.bind("<ButtonRelease-1>", self.on_explorer_click)
        self.explorer.bind("<Return>", self.on_explorer_click)
        self.sidebar.add(frame, stretch="always", minsize=px(100))
        self.chrome.append(frame)

    def build_outline(self):
        frame = tk.Frame(self.sidebar)
        self.section_header(frame, "OUTLINE")
        self.outline = ttk.Treeview(frame, show="tree", selectmode="browse")
        sb = ttk.Scrollbar(frame, orient="vertical", command=self.outline.yview)
        self.outline.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.outline.pack(fill="both", expand=True)
        self.outline.bind("<ButtonRelease-1>", self.on_outline_click)
        self.outline.bind("<Return>", self.on_outline_click)
        self.sidebar.add(frame, stretch="always", height=px(self.config.get("outline_height", 260)),
                         minsize=px(80))
        self.chrome.append(frame)

    def build_bottom_panel(self):
        self.bottom = tk.Frame(self.center)
        bar = tk.Frame(self.bottom)
        bar.pack(side="top", fill="x")
        self.chrome += [self.bottom, bar]
        self.panel_tabs = {}
        for key, title in (("output", "OUTPUT"), ("debugger", "DEBUGGER"), ("git", "GIT"),
                           ("terminal", "TERMINAL"), ("search", "SEARCH"),
                           ("tests", "TESTS"), ("problems", "PROBLEMS"),
                           ("packages", "PACKAGES")):
            holder = tk.Frame(bar)
            holder.pack(side="left", padx=(px(6), 0))
            lbl = tk.Label(holder, text=title, font=self.ui_small, padx=px(8), pady=px(4),
                           cursor="hand2")
            lbl.pack()
            line = tk.Frame(holder, height=px(2))
            line.pack(fill="x")
            lbl.bind("<Button-1>", lambda e, k=key: self.show_panel(k))
            self.panel_tabs[key] = (lbl, line)
            self.chrome.append(holder)
        self.small_button(bar, "Clear", self.clear_panel)
        self.small_button(bar, "Ask Claude", lambda: self.claude.ask_about_problems())
        self.panel_body = tk.Frame(self.bottom)
        self.panel_body.pack(fill="both", expand=True)

        self.git = GitPanel(self, self.panel_body)
        self.terminal = TerminalPanel(self, self.panel_body)
        self.search = findreplace.SearchPanel(self, self.panel_body)
        self.tests = testpanel.TestPanel(self, self.panel_body)
        self.problems = problemspanel.ProblemsPanel(self, self.panel_body)
        self.packages = packagepanel.PackagePanel(self, self.panel_body)

        # Output
        self.out_frame = tk.Frame(self.panel_body)
        self.output = tk.Text(self.out_frame, font=self.font, height=8, bd=0, padx=px(8), pady=px(6),
                              highlightthickness=0, state="disabled", wrap="word")
        oys = ttk.Scrollbar(self.out_frame, orient="vertical", command=self.output.yview)
        self.output.configure(yscrollcommand=oys.set)
        oys.pack(side="right", fill="y")
        self.output.pack(fill="both", expand=True)
        self.output.tag_configure("err")
        self.output.tag_configure("link", underline=True)
        self.output.mark_set("out_end", "1.0")
        self.output.mark_gravity("out_end", "left")
        self._input_open = False
        self.output.bind("<Key>", self._input_key)
        self.output.bind("<<Paste>>", lambda e: self._input_paste())
        self.output.tag_bind("link", "<Button-1>", self.on_output_link)
        self.output.tag_bind("link", "<Enter>", lambda e: self.output.config(cursor="hand2"))
        self.output.tag_bind("link", "<Leave>", lambda e: self.output.config(cursor=""))

        # Debugger: problems + stack on the left, variables on the right
        self.dbg_frame = tk.PanedWindow(self.panel_body, orient="horizontal", sashwidth=px(5), bd=0)
        left = tk.Frame(self.dbg_frame)
        self.debug_tv = ttk.Treeview(left, columns=("where",), show="tree headings",
                                     selectmode="browse")
        self.debug_tv.heading("#0", text="Problem / Stack Frame", anchor="w")
        self.debug_tv.heading("where", text="Location", anchor="w")
        self.debug_tv.column("#0", width=px(520), stretch=True)
        self.debug_tv.column("where", width=px(170), stretch=False)
        sb = ttk.Scrollbar(left, orient="vertical", command=self.debug_tv.yview)
        self.debug_tv.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.debug_tv.pack(fill="both", expand=True)
        self.debug_tv.bind("<<TreeviewSelect>>", self.on_debug_select)
        right = tk.Frame(self.dbg_frame)
        self.vars_tv = ttk.Treeview(right, columns=("value",), show="tree headings",
                                    selectmode="browse")
        self.vars_tv.heading("#0", text="Variable", anchor="w")
        self.vars_tv.heading("value", text="Value", anchor="w")
        self.vars_tv.column("#0", width=px(140), stretch=False)
        self.vars_tv.column("value", width=px(260), stretch=True)
        vsb = ttk.Scrollbar(right, orient="vertical", command=self.vars_tv.yview)
        self.vars_tv.configure(yscrollcommand=vsb.set)
        vsb.pack(side="right", fill="y")
        self.vars_tv.pack(fill="both", expand=True)
        self.debug.build(left, right)
        self.dbg_frame.add(left, stretch="always", minsize=px(250))
        self.dbg_frame.add(right, width=px(360), minsize=px(150))
        self.chrome += [self.panel_body, self.out_frame, left, right]
        self.current_panel = None
        self.show_panel("output")

    # ------------------------------------------------------------ layout
    def toggle_view(self, key, flip=True):
        if flip:
            self.show_vars[key].set(not self.show_vars[key].get())
        self.config[key] = self.show_vars[key].get()
        self.apply_layout()
        self.save_config()
        if key == "show_claude" and self.config[key]:
            self.claude.on_shown()
        return "break"

    def apply_layout(self):
        def set_pane(paned, child, show, **opts):
            present = str(child) in [str(p) for p in paned.panes()]
            if show and not present:
                paned.add(child, **opts)
            elif not show and present:
                paned.forget(child)
        set_pane(self.hpaned, self.sidebar, self.config.get("show_sidebar", True),
                 before=self.center, width=px(self.config.get("sidebar_width", 230)),
                 minsize=px(140))
        set_pane(self.hpaned, self.claude.frame, self.config.get("show_claude", True),
                 after=self.center, width=px(self.config.get("claude_width", 360)),
                 stretch="never", minsize=px(240))
        set_pane(self.center, self.bottom, self.config.get("show_panel", True),
                 height=px(self.config.get("panel_height", 200)), stretch="never",
                 minsize=px(80))
        show_map = self.config.get("show_minimap", True)
        for d in self.docs:
            if show_map and not d.minimap.winfo_manager():
                d.minimap.pack(side="right", fill="y", before=d.xs)
            elif not show_map and d.minimap.winfo_manager():
                d.minimap.pack_forget()
        if self.doc:
            self.root.after_idle(self.doc.minimap.redraw)

    def show_panel(self, key):
        if not self.config.get("show_panel", True):
            self.show_vars["show_panel"].set(True)
            self.toggle_view("show_panel", False)
        frames = {"output": self.out_frame, "debugger": self.dbg_frame, "git": self.git.frame,
                  "terminal": self.terminal.frame, "search": self.search.frame,
                  "tests": self.tests.frame, "problems": self.problems.frame,
                  "packages": self.packages.frame}
        for frame in frames.values():
            frame.pack_forget()
        frames[key].pack(fill="both", expand=True)
        if key == "git" and self.current_panel != "git":
            self.git.refresh()
        if key == "packages":
            self.packages.refresh()
        if key == "problems" and not self.problems.checked:
            self.problems.check()
        if key == "terminal":
            self.terminal.start()
            self.terminal.text.focus_set()
            self.terminal.text.mark_set("insert", "end-1c")
        self.current_panel = key
        self.style_panel_tabs()

    # ------------------------------------------------------------- tabs
    def new_doc(self, path=None):
        doc = Document(self, path)
        self.bind_text(doc)
        for seq, cb in self._ext_keymap:
            self._bind_ext(doc, seq, cb)
        self.docs.append(doc)
        if THEMES.get(self.theme_name):
            self.style_doc(doc, THEMES[self.theme_name])
        if self.config.get("show_minimap", True) is False:
            doc.minimap.pack_forget()
        self.switch_to(doc)
        return doc

    def switch_to(self, doc):
        if self.doc is not None and self.doc is not doc:
            self.auto_save_on_leave()
        for child in self.doc_area.pack_slaves():
            if child is not doc.frame:
                child.pack_forget()
        self.doc = doc
        if getattr(self, "packages", None):
            self.packages.sync()
        self._active_view = None
        if self.findbar.is_open():
            self.findbar.clear_marks()
            self.findbar.schedule()
        doc.frame.pack(fill="both", expand=True)
        self.style_tabs()
        self.update_title()
        doc.text.focus_set()
        self.highlight(doc)
        self.root.after_idle(doc.minimap.redraw)
        self.announce(f"{doc.name}, tab {self.docs.index(doc) + 1} of {len(self.docs)}")
        self.update_md_preview()

    def cycle_tab(self, step):
        if len(self.docs) > 1:
            i = self.docs.index(self.doc)
            self.switch_to(self.docs[(i + step) % len(self.docs)])
        return "break"

    def close_doc(self, doc):
        if not self.maybe_save_changes(doc):
            return
        self.recovery.forget(doc)
        if self.split.doc is doc:
            others = [d for d in self.docs if d is not doc]
            if others:
                self.split.show(others[0])
            else:
                self.toggle_split(False)
        idx = self.docs.index(doc)
        self.docs.remove(doc)
        doc.destroy()
        if not self.docs:
            self.doc = None
            self.new_doc()
        elif self.doc is doc:
            self.doc = None
            self.switch_to(self.docs[min(idx, len(self.docs) - 1)])
        self.update_title()

    def update_tab(self, doc):
        doc.tab_label.configure(text=doc.name)
        doc.tab_close.configure(text="●" if doc.modified else "×")

    # ------------------------------------------------------------- themes
    def apply_theme(self):
        t = THEMES[self.theme_name]
        self.root.configure(bg=t["gutter_bg"])
        for w in self.chrome:
            w.configure(bg=t["gutter_bg"])
        for lbl in self.headers:
            lbl.configure(bg=t["gutter_bg"], fg=t["gutter_fg"])
        self.status.configure(bg=t["gutter_bg"], fg=t["gutter_fg"])
        divider = blend(self.root, t["gutter_bg"], t["fg"], 0.12)
        for p in (self.hpaned, self.sidebar, self.center, self.dbg_frame):
            p.configure(bg=divider)
        for b in self.buttons:
            b.configure(bg=t["gutter_bg"], fg=t["fg"], activebackground=t["current_line"],
                        activeforeground=t["fg"], highlightthickness=0)
        self.run_btn.configure(fg=t["string"], activeforeground=t["string"])
        self.tab_run.configure(fg=t["string"])
        self.update_stop_buttons()
        self.theme_btn.configure(text="☀ Light" if t["mode"] == "dark" else "☾ Dark")
        for m in self.menus:
            self.style_menu(m, t)
        self.output.configure(bg=t["output_bg"], fg=t["output_fg"],
                              selectbackground=t["select"], insertbackground=t["cursor"])
        self.output.tag_configure("err", foreground=t["error"])
        self.output.tag_configure("input", foreground=t["string"])
        self.output.tag_configure("diff_add", foreground=t["string"])
        self.output.tag_configure("diff_del", foreground=t["error"])
        self.output.tag_configure("diff_hunk", foreground=t["defname"])
        self.output.tag_configure("diff_meta", foreground=t["gutter_fg"])
        self.git.apply_theme(t)
        self.terminal.apply_theme(t, self.font)
        self.doc_split.configure(bg=t["gutter_bg"])
        self.md_preview.apply_theme(t, self.font)
        self._theme_cache = t
        self.findbar.apply_theme(t)
        self.search.apply_theme(t)
        self.tests.apply_theme(t)
        self.problems.apply_theme(t)
        self.packages.apply_theme(t)
        self.split.apply_theme(t)
        self.intel.apply_theme(t)
        self.debug.apply_theme(t)
        if getattr(self, "course", None):
            self.course.apply_theme(t)
        self.refresh_keyboard_access()

        s = self.style
        rowh = self.ui_font.metrics("linespace") + px(6)
        s.configure("Treeview", background=t["gutter_bg"], fieldbackground=t["gutter_bg"],
                    foreground=t["fg"], borderwidth=0, font=self.ui_font, rowheight=rowh)
        s.map("Treeview", background=[("selected", t["select"])],
              foreground=[("selected", t["fg"])])
        s.layout("Treeview", [("Treeview.treearea", {"sticky": "nswe"})])
        s.configure("Treeview.Heading", background=t["gutter_bg"], foreground=t["gutter_fg"],
                    relief="flat", borderwidth=0, font=self.ui_small)
        s.map("Treeview.Heading", background=[("active", t["current_line"])])
        for orient in ("Vertical", "Horizontal"):
            s.configure(f"{orient}.TScrollbar", background=blend(self.root, t["gutter_bg"], t["fg"], 0.18),
                        troughcolor=t["gutter_bg"], bordercolor=t["gutter_bg"],
                        arrowcolor=t["gutter_fg"], lightcolor=t["gutter_bg"],
                        darkcolor=t["gutter_bg"], gripcount=0, arrowsize=px(12))
            s.map(f"{orient}.TScrollbar",
                  background=[("active", blend(self.root, t["gutter_bg"], t["fg"], 0.3))])
        dim = blend(self.root, t["fg"], t["gutter_bg"], 0.35)
        self.explorer.tag_configure("dir", foreground=t["fg"], font=self.ui_bold)
        self.explorer.tag_configure("py", foreground=t["fg"])
        self.explorer.tag_configure("other", foreground=dim)
        self.explorer.tag_configure("hint", foreground=t["gutter_fg"])
        self.outline.tag_configure("class", foreground=t["defname"])
        self.outline.tag_configure("func", foreground=t["builtin"])
        self.outline.tag_configure("note", foreground=t["gutter_fg"])
        self.debug_tv.tag_configure("error", foreground=t["error"])
        self.debug_tv.tag_configure("warning", foreground=t["decorator"])
        self.debug_tv.tag_configure("frame", foreground=t["fg"])
        self.debug_tv.tag_configure("ok", foreground=t["string"])
        self.vars_tv.tag_configure("note", foreground=t["gutter_fg"])

        self.claude.apply_theme(t, blend)
        for d in self.docs:
            self.style_doc(d, t)
        self.style_tabs()
        self.style_panel_tabs()
        self.update_problem_count()

    def style_doc(self, doc, t):
        text = doc.text
        text.configure(bg=t["bg"], fg=t["fg"], insertbackground=t["cursor"],
                       selectbackground=t["select"], selectforeground=t["fg"],
                       inactiveselectbackground=t["select"],
                       tabs=(self.font.measure(INDENT),))
        for tag in TAGS:
            text.tag_configure(tag, foreground=t[tag])
        text.tag_configure("comment", font=tkfont.Font(font=self.font, slant="italic"))
        text.tag_configure("current_line", background=t["current_line"])
        text.tag_configure("bracket_match", background=t["bracket_match"])
        text.tag_configure("error_line", background=blend(self.root, t["bg"], t["error"], 0.22),
                           underline=True)   # underlined as well as tinted (not color alone)
        text.tag_configure("warning_line",
                           background=blend(self.root, t["bg"], t["decorator"], 0.14))
        text.tag_configure("flash", background=t["select"])
        text.tag_configure("debug_line", background=blend(self.root, t["bg"], t["string"], 0.25))
        text.tag_configure("find_match", background=blend(self.root, t["bg"], t["builtin"], 0.25))
        text.tag_configure("find_current", background=t["select"], underline=True)
        text.tag_configure("folded_head", background=blend(self.root, t["bg"], t["comment"], 0.18))
        text.tag_configure("mcursor", background=t["cursor"], foreground=t["bg"])
        text.tag_configure("mcsel", background=t["select"])
        text.tag_lower("warning_line")
        text.tag_lower("error_line")
        text.tag_lower("current_line")
        text.tag_raise("sel")
        self.configure_rule_tags(t, text)
        doc.gutter.configure(bg=t["gutter_bg"])
        doc.gutter.fg, doc.gutter.cur = t["gutter_fg"], t["fg"]
        doc.gutter.dim = blend(self.root, t["gutter_bg"], t["gutter_fg"], 0.6)
        doc.gutter.err, doc.gutter.warn = t["error"], t["decorator"]
        doc.minimap.configure(bg=t["bg"])
        doc.frame.configure(bg=t["bg"])
        doc.gutter.redraw()
        doc.minimap.redraw()

    def style_tabs(self):
        t = THEMES.get(self.theme_name)
        if not t:
            return
        for d in self.docs:
            active = d is self.doc
            bg = t["bg"] if active else t["gutter_bg"]
            fg = t["fg"] if active else t["gutter_fg"]
            for w in (d.tab, d.tab_label, d.tab_close):
                w.configure(bg=bg)
            d.tab_line.configure(bg=t["defname"] if active else bg)
            d.tab_label.configure(fg=fg)
            d.tab_close.configure(fg=t["fg"] if d.modified else fg)
            self.update_tab(d)

    def style_panel_tabs(self):
        t = THEMES.get(self.theme_name)
        if not t:
            return
        for key, (lbl, line) in self.panel_tabs.items():
            active = key == self.current_panel
            lbl.configure(bg=t["gutter_bg"], fg=t["fg"] if active else t["gutter_fg"])
            line.configure(bg=t["defname"] if active else t["gutter_bg"])

    def configure_rule_tags(self, t, text):
        """Colors for extension syntax rules (tags ext0, ext1, ...)."""
        for i, (_rx, color, bold, italic) in enumerate(self._ext_rules):
            if isinstance(color, dict):
                color = color.get(t["mode"]) or next(iter(color.values()))
            elif color in COLOR_KEYS:
                color = t[color]
            opts = {"foreground": color}
            if bold or italic:
                opts["font"] = tkfont.Font(font=self.font, weight="bold" if bold else "normal",
                                           slant="italic" if italic else "roman")
            try:
                text.tag_configure(f"ext{i}", **opts)
            except tk.TclError as ex:
                self.write_output(f"Bad color in an extension syntax rule: {ex}\n", "err")

    def toggle_theme(self, _e=None):
        """Flip between your last-used light theme and last-used dark theme."""
        cur = THEMES[self.theme_name]["mode"]
        other = "light" if cur == "dark" else "dark"
        self.config[f"last_{cur}"] = self.theme_name
        target = self.config.get(f"last_{other}", DEFAULT_THEME[other])
        self.set_theme(target if target in THEMES else DEFAULT_THEME[other])
        return "break"

    def set_theme(self, name):
        self.theme_name = name
        self.theme_var.set(name)
        self.config[f"last_{THEMES[name]['mode']}"] = name
        self.apply_theme()
        self.after_cursor_move()
        self.save_config()
        self.fire("theme", name)

    def set_font(self, family):
        self.font.configure(family=family)
        self.font_var.set(family)
        self.apply_theme()
        self.save_config()

    def set_ui_font(self, family=None, size=None, save=True):
        """Font for menus, tabs, sidebar, panels and dialogs."""
        families = set(tkfont.families())
        family = family if family in families else self.ui_font.cget("family")
        size = int(size or self.ui_font.cget("size"))
        self.ui_font.configure(family=family, size=size)
        self.ui_bold.configure(family=family, size=size)
        self.ui_small.configure(family=family, size=max(7, size - 1))
        for name in ("TkDefaultFont", "TkTextFont", "TkMenuFont", "TkHeadingFont",
                     "TkCaptionFont", "TkTooltipFont"):
            try:
                tkfont.nametofont(name).configure(family=family, size=size)
            except tk.TclError:
                pass
        if save:
            self.config["ui_font_family"], self.config["ui_font_size"] = family, size
            self.apply_theme()
            self.save_config()

    def font_dialog(self, target="editor"):
        """Pick any installed font, with a search box and a live preview."""
        t = THEMES[self.theme_name]
        win = tk.Toplevel(self.root)
        win.title("Choose Font")
        win.transient(self.root)
        win.configure(bg=t["gutter_bg"], padx=px(14), pady=px(12))
        all_fonts = sorted({f for f in tkfont.families() if not f.startswith("@")},
                           key=str.lower)
        mono = set(self.mono_fonts)
        target_var = tk.StringVar(value=target)
        mono_only = tk.BooleanVar(value=False)
        search = tk.StringVar()
        size_var = tk.IntVar()
        preview_font = tkfont.Font(font=self.font)
        common = dict(bg=t["gutter_bg"], fg=t["fg"], font=self.ui_font)
        entry_opts = dict(bg=t["bg"], fg=t["fg"], insertbackground=t["cursor"],
                          relief="flat", highlightthickness=1,
                          highlightbackground=blend(win, t["gutter_bg"], t["fg"], 0.2),
                          highlightcolor=t["defname"], font=self.ui_font)
        check_opts = dict(common, activebackground=t["gutter_bg"], activeforeground=t["fg"],
                          selectcolor=t["bg"], highlightthickness=0, bd=0)

        top = tk.Frame(win, bg=t["gutter_bg"])
        top.grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, px(8)))
        tk.Label(top, text="Change the font for:", **common).pack(side="left")
        for value, label in (("editor", "Code editor"), ("ui", "Menus & panels")):
            tk.Radiobutton(top, text=label, value=value, variable=target_var,
                           command=lambda: load_target(), **check_opts).pack(side="left",
                                                                              padx=px(8))

        left = tk.Frame(win, bg=t["gutter_bg"])
        left.grid(row=1, column=0, sticky="nsew")
        tk.Label(left, text="Search installed fonts:", anchor="w", **common).pack(fill="x")
        search_entry = tk.Entry(left, textvariable=search, **entry_opts)
        search_entry.pack(fill="x", pady=(px(2), px(6)), ipady=px(3))
        lb_frame = tk.Frame(left, bg=t["gutter_bg"])
        lb_frame.pack(fill="both", expand=True)
        listbox = tk.Listbox(lb_frame, width=30, height=16, exportselection=False,
                             activestyle="none", selectbackground=t["select"],
                             selectforeground=t["fg"],
                             **{k: v for k, v in entry_opts.items() if k != "insertbackground"})
        lsb = ttk.Scrollbar(lb_frame, orient="vertical", command=listbox.yview)
        listbox.configure(yscrollcommand=lsb.set)
        lsb.pack(side="right", fill="y")
        listbox.pack(side="left", fill="both", expand=True)
        tk.Checkbutton(left, text="Only fixed-width fonts (keeps code lined up)",
                       variable=mono_only, command=lambda: fill(), **check_opts
                       ).pack(anchor="w", pady=(px(6), 0))
        count = tk.Label(left, anchor="w", **dict(common, fg=t["gutter_fg"]))
        count.pack(fill="x")

        right = tk.Frame(win, bg=t["gutter_bg"])
        right.grid(row=1, column=1, sticky="nsew", padx=(px(14), 0))
        size_row = tk.Frame(right, bg=t["gutter_bg"])
        size_row.pack(fill="x")
        tk.Label(size_row, text="Size:", **common).pack(side="left")
        tk.Spinbox(size_row, from_=6, to=48, width=4, textvariable=size_var,
                   command=lambda: update_preview(), buttonbackground=t["gutter_bg"],
                   **entry_opts).pack(side="left", padx=px(6))
        name_label = tk.Label(size_row, anchor="e", **dict(common, fg=t["gutter_fg"]))
        name_label.pack(side="right")
        preview = tk.Text(right, width=50, height=14, wrap="none", bd=0, padx=px(10),
                          pady=px(8), font=preview_font, bg=t["bg"], fg=t["fg"],
                          highlightthickness=1,
                          highlightbackground=blend(win, t["gutter_bg"], t["fg"], 0.2))
        preview.pack(fill="both", expand=True, pady=(px(6), 0))
        for tag in TAGS:
            preview.tag_configure(tag, foreground=t[tag])
        code_sample = ('# The quick brown fox jumps over the lazy dog\n'
                       'def greet(name, times=3):\n'
                       '    """Say hello a few times."""\n'
                       '    for i in range(times):\n'
                       '        print(f"Hello, {name}! #{i + 1}")\n'
                       '    return {"done": True, "count": times}\n\n'
                       'class Player:\n'
                       '    speed = 4.5\n\n'
                       '0O o0 1lI| {[()]} == != <= >= -> :=\n')
        ui_sample = ('EXPLORER    OUTLINE    DEBUGGER\n\n'
                     'File   Edit   View   Theme   Font   Run\n\n'
                     'main.py      helper.py      settings.json\n\n'
                     'The quick brown fox jumps over the lazy dog.\n'
                     'ABCDEFGHIJKLM nopqrstuvwxyz 0123456789')

        def visible_fonts():
            q = search.get().strip().lower()
            return [f for f in all_fonts
                    if (not mono_only.get() or f in mono) and q in f.lower()]

        def fill(select=None):
            listbox.delete(0, "end")
            fonts = visible_fonts()
            for f in fonts:
                listbox.insert("end", f + ("   (fixed-width)" if f in mono else ""))
            count.configure(text=f"{len(fonts)} of {len(all_fonts)} fonts")
            select = select or current_family()
            if select in fonts:
                i = fonts.index(select)
                listbox.selection_set(i)
                listbox.see(i)

        def current_family():
            sel = listbox.curselection()
            if sel:
                return visible_fonts()[sel[0]]
            return preview_font.cget("family")

        def load_target():
            src = self.font if target_var.get() == "editor" else self.ui_font
            preview_font.configure(family=src.cget("family"), size=src.cget("size"))
            size_var.set(src.cget("size"))
            fill(src.cget("family"))
            update_preview()

        def update_preview(_e=None):
            try:
                size = max(6, min(48, int(size_var.get())))
            except (tk.TclError, ValueError):
                size = preview_font.cget("size")
            family = current_family()
            preview_font.configure(family=family, size=size)
            name_label.configure(text=family)
            preview.configure(state="normal")
            preview.delete("1.0", "end")
            sample = code_sample if target_var.get() == "editor" else ui_sample
            preview.insert("1.0", sample)
            if target_var.get() == "editor":
                for m in TOKEN_RE.finditer(sample):
                    if m.lastgroup:
                        s_, e_ = m.span(m.lastgroup)
                        preview.tag_add(m.lastgroup, f"1.0+{s_}c", f"1.0+{e_}c")
            preview.configure(state="disabled")

        def apply(close=False):
            family, size = preview_font.cget("family"), preview_font.cget("size")
            if target_var.get() == "editor":
                self.font.configure(family=family, size=size)
                self.font_var.set(family)
                self.apply_theme()
                self.save_config()
                self.after_cursor_move()
            else:
                self.set_ui_font(family, size)
            if close:
                win.destroy()

        def reset():
            if target_var.get() == "editor":
                default = next((f for f in ("JetBrains Mono", "Fira Code", "DejaVu Sans Mono",
                                            "Ubuntu Mono") if f in mono), "TkFixedFont")
                preview_font.configure(family=default, size=12)
                size_var.set(12)
                fill(default)
            else:
                preview_font.configure(family=tkfont.nametofont("TkDefaultFont").cget("family"),
                                       size=10)
                size_var.set(10)
                fill(preview_font.cget("family"))
            update_preview()

        buttons = tk.Frame(win, bg=t["gutter_bg"])
        buttons.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(px(12), 0))
        btn_opts = dict(relief="flat", bd=0, padx=px(14), pady=px(4), cursor="hand2",
                        font=self.ui_font, bg=blend(win, t["gutter_bg"], t["fg"], 0.12),
                        fg=t["fg"], activebackground=t["select"], activeforeground=t["fg"],
                        highlightthickness=0)
        tk.Button(buttons, text="Reset to Default", command=reset, **btn_opts).pack(side="left")
        tk.Button(buttons, text="OK", command=lambda: apply(True),
                  **dict(btn_opts, bg=t["select"])).pack(side="right")
        tk.Button(buttons, text="Apply", command=apply, **btn_opts).pack(side="right",
                                                                       padx=px(6))
        tk.Button(buttons, text="Cancel", command=win.destroy, **btn_opts).pack(side="right")

        win.columnconfigure(0, weight=1)
        win.columnconfigure(1, weight=2)
        win.rowconfigure(1, weight=1)
        listbox.bind("<<ListboxSelect>>", update_preview)
        listbox.bind("<Double-Button-1>", lambda e: apply(True))
        search.trace_add("write", lambda *a: (fill(), update_preview()))
        size_var.trace_add("write", lambda *a: update_preview())
        win.bind("<Return>", lambda e: apply(True))
        win.bind("<Escape>", lambda e: win.destroy())
        load_target()
        search_entry.focus_set()
        self.font_win = win
        return win

    def find_mono_fonts(self):
        """Return installed fonts where every character is the same width."""
        found = set()
        families = set(tkfont.families())
        # Ask fontconfig which fonts are fixed-width (instant), then check just those.
        # Measuring every installed font instead can take several seconds.
        try:
            out = subprocess.run(["fc-list", ":", "family", "spacing"], capture_output=True,
                                 text=True, timeout=5).stdout
            candidates = set()
            for line in out.splitlines():
                names, _, rest = line.partition(":")
                m = re.search(r"spacing=(\d+)", rest)
                if m and int(m.group(1)) >= 90:  # 90 dual, 100 mono, 110 charcell
                    candidates.update(n for n in names.split(",") if n in families)
            if candidates:
                families = candidates
        except (OSError, subprocess.SubprocessError):
            pass
        for fam in families:
            if fam.startswith("@"):
                continue
            try:
                f = tkfont.Font(family=fam, size=12)
                if f.actual("family") == fam and f.metrics("fixed") \
                        and f.measure("iiii") == f.measure("MMMM"):
                    found.add(fam)
            except tk.TclError:
                pass
        return sorted(found, key=str.lower)

    def zoom(self, delta):
        size = max(6, min(40, self.font.cget("size") + delta))
        self.font.configure(size=size)
        self.apply_theme()
        self.save_config()
        return "break"

    # --------------------------------------------------------------- keys
    def bind_keys(self):
        self.shortcuts = [
            ("<Control-n>", self.new_file), ("<Control-o>", self.open_dialog),
            ("<Control-s>", self.save_command), ("<Control-S>", self.save_as),
            ("<Control-q>", self.quit), ("<Control-t>", self.toggle_theme),
            ("<Control-w>", lambda: self.close_doc(self.doc)),
            ("<Control-Tab>", lambda: self.cycle_tab(1)),
            ("<Control-ISO_Left_Tab>", lambda: self.cycle_tab(-1)),
            ("<Control-Next>", lambda: self.cycle_tab(1)),
            ("<Control-Prior>", lambda: self.cycle_tab(-1)),
            ("<Control-b>", lambda: self.toggle_view("show_sidebar")),
            ("<Control-j>", lambda: self.toggle_view("show_panel")),
            ("<Control-l>", lambda: self.toggle_view("show_claude")),
            ("<Control-g>", self.go_to_line_dialog),
            ("<Control-space>", self.snippet_picker),
            ("<Control-I>", self.format_document),
            ("<Control-plus>", lambda: self.zoom(1)), ("<Control-equal>", lambda: self.zoom(1)),
            ("<Control-minus>", lambda: self.zoom(-1)),
            ("<F5>", self.run), ("<Shift-F5>", self.stop),
            ("<F9>", self.toggle_breakpoint),
            ("<Control-P>", lambda: self.palette.open()),
            ("<Control-i>", self.insert_popup),
            ("<Control-T>", lambda: self.run_tests()),
            ("<F11>", lambda: self.debug_step("into")),
            ("<Shift-F11>", lambda: self.debug_step("out")),
            ("<Control-grave>", self.toggle_terminal),
            # keyboard access: areas, panels and read-aloud
            ("<F8>", lambda: self.debug.pause()),
            ("<F6>", lambda: self.cycle_area(1)), ("<Shift-F6>", lambda: self.cycle_area(-1)),
            ("<F1>", self.keyboard_help),
            ("<Control-V>", self.toggle_md_preview),
            ("<Control-f>", lambda: self.findbar.show()),
            ("<Control-h>", lambda: self.findbar.show(replace=True)),
            ("<F3>", lambda: self.findbar.step(1) if self.findbar.is_open()
             else self.findbar.show()),
            ("<Shift-F3>", lambda: self.findbar.step(-1) if self.findbar.is_open()
             else self.findbar.show()),
            ("<Control-F>", self.find_in_files),
            ("<Control-braceleft>", lambda: self.folding.fold_here(self.text)),
            ("<Control-braceright>", lambda: self.folding.unfold_here(self.text)),
            ("<Control-d>", lambda: self.mc().add_next_match()),
            ("<Control-L>", lambda: self.mc().add_all_matches()),
            ("<Control-Shift-Up>", lambda: self.mc().add_vertical(-1)),
            ("<Control-Shift-Down>", lambda: self.mc().add_vertical(1)),
            ("<Alt-Shift-Up>", lambda: self.mc().add_vertical(-1)),
            ("<Alt-Shift-Down>", lambda: self.mc().add_vertical(1)),
            ("<Control-backslash>", self.toggle_split),
            ("<Control-Shift-space>", self.suggest),
            ("<Control-k>", lambda: self.intel.help_here()),
            ("<F12>", lambda: self.intel.go_to_definition()),
            ("<Alt-Left>", lambda: self.intel.go_back()),
            ("<F2>", lambda: self.intel.rename()),
            ("<Control-U>", lambda: self.show_panel_focus("output")),
            ("<Control-M>", lambda: self.show_panel_focus("debugger")),
            ("<Control-G>", lambda: self.show_panel_focus("git")),
            ("<Control-Alt-a>", self.toggle_read_aloud),
            ("<Control-Alt-r>", self.read_current_line), ("<Control-Alt-e>", self.read_problems),
            ("<Control-Alt-o>", self.read_output), ("<Control-Alt-c>", self.read_claude_reply),
            ("<Control-Alt-w>", self.where_am_i), ("<Control-Alt-x>", self.speaker.stop),
        ]
        # F10 steps over while the debugger is paused; otherwise it opens the menus as usual
        self.root.bind("<F10>", lambda e: "break" if self.debug.paused() and
                       self.debug_step("over") else None)
        for seq, func in self.shortcuts:
            self.root.bind(seq, lambda e, f=func: (f(), "break")[1])
            if sys.platform == "darwin" and "Control-" in seq and seq != "<Control-grave>":
                # on a Mac, ⌘ works too (⌘S, ⌘O, ...); Ctrl+C in the terminal stays Ctrl
                self.root.bind(seq.replace("Control-", "Command-"),
                               lambda e, f=func: (f(), "break")[1])

    def bind_text(self, doc, t=None):
        t = t or doc.text
        multicursor.attach(self, t, INDENT)
        t.bind("<FocusIn>", lambda e: self.focus_view(doc, t), add="+")
        # App shortcuts go on the text too, so they win over Tk's built-in text keys
        # (e.g. Ctrl+T would otherwise swap two letters, Ctrl+O would add a line).
        for seq, func in self.shortcuts:
            t.bind(seq, lambda e, f=func: (f(), "break")[1])
        t.bind("<Control-y>", lambda e: (t.event_generate("<<Redo>>"), "break")[1])
        t.bind("<Control-a>", lambda e: self.select_all())
        t.bind("<Control-slash>", lambda e: self.toggle_comment())
        for ch in "([{\"'`":
            t.bind(ch, self.on_open_char)
        t.bind(">", self.on_gt)
        t.bind("/", self.on_slash)
        for ch in ")]}":
            t.bind(ch, self.on_close_char)
        t.bind("<BackSpace>", self.on_backspace)
        t.bind("<Return>", self.on_return)
        t.bind("<KP_Enter>", self.on_return)
        t.bind("<Tab>", self.on_tab)
        t.bind("<Escape>", lambda e: self.snippets.finish(t))
        t.bind("<ISO_Left_Tab>", self.on_shift_tab)
        t.bind("<Shift-Tab>", self.on_shift_tab)
        t.bind("<<Change>>", lambda e: self.on_doc_change(doc))
        t.bind("<<Modified>>", lambda e: (self.update_tab(doc), self.update_title()))
        t.bind("<KeyRelease>", lambda e: self.after_cursor_move())
        t.bind("<ButtonRelease-1>", lambda e: self.after_cursor_move())
        if t is doc.text:
            t.bind("<Configure>", lambda e: doc.gutter.redraw())
        self.intel.attach(doc, t)        # last, so its bindings add to the ones above
        menu_click = "<Button-2>" if sys.platform == "darwin" else "<Button-3>"
        t.bind(menu_click, lambda e: self.context_menu(e, t))
        if sys.platform == "darwin":
            t.bind("<Control-Button-1>", lambda e: self.context_menu(e, t), add="+")

    def add_ext_binding(self, seq, callback):
        self._ext_keymap.append((seq, callback))
        for d in self.docs:
            self._bind_ext(d, seq, callback)

    def _bind_ext(self, doc, seq, callback):
        fid = doc.text.bind(seq, lambda e: (callback(), "break")[1], add="+")
        doc.ext_bind_ids.append((seq, fid))

    def on_open_char(self, e):
        t = self.text
        ch = e.char
        close = PAIRS[ch]
        if t.tag_ranges("sel"):  # wrap selection
            s, en = t.index("sel.first"), t.index("sel.last")
            sel = t.get(s, en)
            t.delete(s, en)
            t.insert(s, ch + sel + close)
            t.tag_add("sel", f"{s}+1c", f"{s}+{len(sel) + 1}c")
            return "break"
        if ch == "`" and self.doc.lang not in ("javascript", "html"):
            return None
        nxt = t.get("insert")
        prev = t.get("insert-1c")
        if ch in "\"'`":
            if nxt == ch:  # step over closing quote
                t.mark_set("insert", "insert+1c")
                return "break"
            if prev.isalnum() or prev == "\\":  # e.g. don't
                return None
        if nxt and not (nxt.isspace() or nxt in ")]}:,;"):
            return None  # don't auto-close right before a word
        t.insert("insert", ch + close)
        t.mark_set("insert", "insert-1c")
        return "break"

    def on_close_char(self, e):
        t = self.text
        if t.get("insert") == e.char:
            t.mark_set("insert", "insert+1c")
            self.after_cursor_move()
            return "break"
        before = t.get("insert linestart", "insert")
        if self.doc.lang != "python" and before.strip() == "" and len(before) >= len(INDENT):
            t.delete(f"insert-{len(INDENT)}c", "insert")  # "}" on its own line steps back
        return None

    def in_embedded_code(self):
        """True if the cursor is inside a <script> or <style> block of an HTML file."""
        before = self.text.get("1.0", "insert").lower()
        for tag in ("script", "style"):
            start = before.rfind("<" + tag)
            if start > before.rfind("</" + tag) and before.find(">", start) != -1:
                return True
        return False

    def on_gt(self, e):
        """HTML: typing > after <div adds the matching </div>."""
        if self.doc.lang != "html" or self.text.tag_ranges("sel") or self.in_embedded_code():
            return None
        t = self.text
        before = t.get("insert linestart", "insert")
        m = re.search(r"<([A-Za-z][\w:-]*)(?:\s(?:\"[^\"]*\"|'[^']*'|[^'\"<>])*)?$", before)
        if not m or before.endswith("/") or m.group(1).lower() in VOID_TAGS:
            return None
        tag = m.group(1)
        if t.get("insert", f"insert+{len(tag) + 3}c") == f"</{tag}>":
            return None
        t.insert("insert", f"></{tag}>")
        t.mark_set("insert", f"insert-{len(tag) + 3}c")
        return "break"

    def on_slash(self, e):
        """HTML: typing </ finishes the closing tag for the nearest open element."""
        t = self.text
        if self.doc.lang != "html" or t.get("insert-1c") != "<" or self.in_embedded_code():
            return None
        src = re.sub(r"<!--[\s\S]*?-->", "", t.get("1.0", "insert-1c"))
        stack = []
        for m in re.finditer(r"<(/?)([A-Za-z][\w:-]*)(?:\"[^\"]*\"|'[^']*'|[^'\">])*?(/?)>", src):
            closing, tag, selfclose = m.group(1), m.group(2).lower(), m.group(3)
            if tag in VOID_TAGS or selfclose:
                continue
            if closing:
                if tag in stack:
                    while stack and stack.pop() != tag:
                        pass
            else:
                stack.append(tag)
        if not stack:
            return None
        closing = f"</{stack[-1]}>"
        if t.get("insert", f"insert+{len(closing)}c") == closing:
            t.delete("insert-1c")  # it's already there: step past it instead of repeating it
            t.mark_set("insert", f"insert+{len(closing)}c")
            return "break"
        before = t.get("insert linestart", "insert-1c")
        if before.strip() == "" and len(before) >= len(INDENT):
            t.delete(f"insert-{len(INDENT) + 1}c", "insert-1c")
        t.insert("insert", f"/{stack[-1]}>")
        return "break"

    def on_backspace(self, e):
        t = self.text
        if t.tag_ranges("sel"):
            return None
        prev, nxt = t.get("insert-1c"), t.get("insert")
        if prev in PAIRS and PAIRS[prev] == nxt:
            t.delete("insert-1c", "insert+1c")
            return "break"
        line_before = t.get("insert linestart", "insert")
        if line_before and line_before.strip() == "" and len(line_before) % 4 == 0:
            t.delete(f"insert-{len(INDENT)}c", "insert")
            return "break"
        return None

    def on_return(self, e):
        t = self.text
        if t.tag_ranges("sel"):
            t.delete("sel.first", "sel.last")
        line = t.get("insert linestart", "insert")
        indent = re.match(r"[ \t]*", line).group(0)
        stripped = line.rstrip()
        lang = self.doc.lang
        opens_tag = False
        if lang == "html" and not self.in_embedded_code():
            m = re.search(r"<([A-Za-z][\w-]*)(?:\s[^<>]*)?>\s*$", stripped)
            opens_tag = bool(m and m.group(1).lower() not in VOID_TAGS
                             and not stripped.endswith("/>"))
        if stripped.endswith(("(", "[", "{")) or opens_tag or (
                lang == "python" and stripped.endswith(":")):
            indent += INDENT
        elif lang == "python" and re.match(r"\s*(return|pass|break|continue|raise)\b", line):
            indent = indent[:-len(INDENT)] if len(indent) >= len(INDENT) else ""
        prev, nxt = t.get("insert-1c"), t.get("insert")
        t.edit_separator()
        between_tags = lang == "html" and prev == ">" and t.get("insert", "insert+2c") == "</"
        if (prev in "([{" and nxt == PAIRS.get(prev)) or between_tags:
            outer = re.match(r"[ \t]*", line).group(0)
            t.insert("insert", "\n" + indent + "\n" + outer)
            t.mark_set("insert", "insert-1line lineend")
        else:
            t.insert("insert", "\n" + indent)
        t.see("insert")
        return "break"

    def selected_lines(self):
        t = self.text
        if t.tag_ranges("sel"):
            first = int(t.index("sel.first").split(".")[0])
            last_idx = t.index("sel.last")
            last = int(last_idx.split(".")[0])
            if last_idx.endswith(".0") and last > first:
                last -= 1
            return first, last
        return None

    def on_tab(self, e):
        if self.snippets.on_tab(self.text, self.doc.lang, self.doc.path):
            self.after_cursor_move()
            return "break"
        rng = self.selected_lines()
        if rng:
            for ln in range(rng[0], rng[1] + 1):
                self.text.insert(f"{ln}.0", INDENT)
        else:
            self.text.insert("insert", INDENT)
        return "break"

    def on_shift_tab(self, e):
        if self.snippets.on_shift_tab(self.text):
            return "break"
        rng = self.selected_lines() or ((int(self.text.index("insert").split(".")[0]),) * 2)
        for ln in range(rng[0], rng[1] + 1):
            lead = re.match(r" {0,4}", self.text.get(f"{ln}.0", f"{ln}.end")).group(0)
            if lead:
                self.text.delete(f"{ln}.0", f"{ln}.{len(lead)}")
        return "break"

    def toggle_comment(self):
        """Comment or uncomment lines, using the current language's comment style."""
        t = self.text
        spec = COMMENTS.get(self.doc.lang)
        if not spec:
            return "break"
        opener, closer = spec
        rng = self.selected_lines() or ((int(t.index("insert").split(".")[0]),) * 2)
        lines = [t.get(f"{n}.0", f"{n}.end") for n in range(rng[0], rng[1] + 1)]
        is_commented = (lambda l: l.strip().startswith(opener) and l.rstrip().endswith(closer)
                        and len(l.strip()) >= len(opener) + len(closer))
        all_commented = all(is_commented(l) or not l.strip() for l in lines)
        t.edit_separator()
        for n, l in zip(range(rng[0], rng[1] + 1), lines):
            if not l.strip():
                continue
            ind = len(l) - len(l.lstrip())
            if all_commented:
                if closer:
                    m = re.search(r" ?" + re.escape(closer) + r"\s*$", l)
                    t.delete(f"{n}.{m.start()}", f"{n}.end")
                m = re.match(r"(\s*)" + re.escape(opener) + " ?", l)
                t.delete(f"{n}.{len(m.group(1))}", f"{n}.{m.end()}")
            else:
                if closer:
                    t.insert(f"{n}.end", " " + closer)
                t.insert(f"{n}.{ind}", opener + " ")
        t.edit_separator()
        return "break"

    def select_all(self):
        self.text.tag_add("sel", "1.0", "end-1c")
        return "break"

    def set_language(self, lang):
        """Choose how the current tab is colored and checked (View > Language)."""
        doc = self.doc
        auto = EXT_LANG.get(os.path.splitext(doc.path)[1].lower(), "text") if doc.path else "python"
        doc.lang_override = None if lang == auto else lang
        self.highlight(doc)
        self.after_cursor_move()

    # ----------------------------------------------------------- formatting
    FORMAT_LANGS = ("python", "json", "html", "css", "javascript")

    def current_theme(self):
        return THEMES[self.theme_name]

    def reload_from_disk(self, doc):
        """Show the file's current contents (e.g. after Git pulled a newer version)."""
        try:
            with open(doc.path, encoding="utf-8") as f:
                new = f.read()
        except (OSError, UnicodeDecodeError):
            return
        t = doc.text
        if t.get("1.0", "end-1c") == new:
            return
        pos = t.index("insert")
        t.delete("1.0", "end")
        t.insert("1.0", new)
        t.mark_set("insert", pos)
        t.edit_modified(False)
        doc.schedule_highlight()
        self.update_tab(doc)

    def flash_status(self, text, seconds=4):
        """Show a short message in the status bar that stays a few seconds."""
        waiting = (getattr(self, "_input_open", False)
                   and "waiting for you" in getattr(self, "_flash_text", "")
                   and getattr(self, "_flash_until", 0) > time.monotonic())
        if waiting and not text.startswith(("Sent:", "⌨")):
            return   # "your program is waiting for you" matters more than other news
        self._flash_text, self._flash_until = text, time.monotonic() + seconds
        self.announce(text)
        self.after_cursor_move()

    def set_format_on_save(self):
        self.config["format_on_save"] = self.format_on_save_var.get()
        self.save_config()

    def format_document(self, quiet=False):
        """Tidy the current file. Python uses Ruff; JSON, HTML, CSS and JS are built in."""
        doc = self.doc
        if not doc:
            return
        if doc.lang not in self.FORMAT_LANGS:
            if not quiet:
                self.flash_status(f"Format Document doesn't work for "
                                           f"{LANG_NAMES[doc.lang]} files.", 6)
            return
        t = doc.text
        src = t.get("1.0", "end-1c")
        try:
            new = code_formatter.format_code(doc.lang, src, doc.path)
        except code_formatter.NeedsRuff:
            self.install_formatter(then=None if quiet else self.format_document)
            return
        except code_formatter.FormatError as ex:
            if not quiet:
                self.flash_status(f"Couldn't format: {ex}", 8)
                self.show_panel("output")
                self.write_output(f"Format Document: {ex}\n", "err")
            return
        if new == src:
            if not quiet:
                self.flash_status("✓ Already tidy: nothing to change.")
            return
        line, col = map(int, t.index("insert").split("."))
        top = t.yview()[0]
        auto = t.cget("autoseparators")
        t.configure(autoseparators=False)
        try:
            bps = self.debug.bps.lines(doc)
            t.edit_separator()
            t.delete("1.0", "end-1c")
            t.insert("1.0", new)
            t.edit_separator()
            self.debug.bps.restore(doc, bps)
        finally:
            t.configure(autoseparators=auto)
        last = int(t.index("end-1c").split(".")[0])
        t.mark_set("insert", f"{min(line, last)}.{col}")
        t.yview_moveto(top)
        doc.schedule_highlight()
        self.after_cursor_move()
        if not quiet:
            self.flash_status("✓ Formatted. (Ctrl+Z undoes it.)")

    def install_formatter(self, then=None, quiet=False):
        """Download Ruff (Python formatting and warnings) into PyEditor's own folder, once."""
        if getattr(self, "_installing_formatter", False) or \
                (quiet and getattr(self, "_formatter_install_failed", False)):
            return
        self._installing_formatter = True
        if not quiet:
            self.show_panel("output")
            self.write_output("Setting up the Python formatter (Ruff). This happens once and "
                              "takes about 30 seconds…\n")
        self.flash_status("Setting up Ruff (Python formatting and code warnings)…", 30)

        def work():
            ok, msg = code_formatter.install_ruff()
            self._queue.put((done, (ok, msg)))

        def done(ok, msg):
            self._installing_formatter = False
            if ok:
                self.flash_status("✓ Ruff is ready: Python formatting and code warnings.")
                if not quiet:
                    self.write_output("✓ The Python formatter is ready.\n")
                if then:
                    then()
                if self.doc and self.doc.lang == "python":
                    self.check_syntax(self.doc)
            elif quiet:
                self._formatter_install_failed = True
                self.flash_status("Ruff couldn't be installed, so code warnings are off. "
                                  "Edit > Format Document tries again.", 8)
            else:
                self.write_output("✗ The Python formatter couldn't be installed:\n"
                                  f"{msg}\nCheck your internet connection and try "
                                  "Edit > Format Document again.\n", "err")
                self.status.configure(text="The Python formatter couldn't be installed.")
        threading.Thread(target=work, daemon=True).start()

    # ----------------------------------------------------------- snippets
    def set_snippets_tab(self):
        self.config["snippets_tab"] = self.snippets_tab_var.get()
        self.save_config()
        self.after_cursor_move()

    def edit_my_snippets(self):
        """Open (creating if needed) your own snippets file for the current language."""
        import snippets as snip
        lang = self.snippets.lang_at(self.text, self.doc.lang) if self.doc else "python"
        path = self.snippets.user_path(lang)
        if not os.path.exists(path):
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as f:
                f.write(snip.USER_TEMPLATE % {"name": LANG_NAMES[lang],
                                              "example": snip.EXAMPLES[lang]})
        self.open_file(path)

    def snippet_picker(self):
        """A searchable list of the snippets for the language at the cursor."""
        if not self.doc:
            return
        t = THEMES[self.theme_name]
        text = self.text
        lang = self.snippets.lang_at(text, self.doc.lang)
        items = sorted(self.snippets.all_for(lang).items())
        items = [(k, d, b) for k, (d, b) in items if b is not None]
        win = tk.Toplevel(self.root)
        win.title(f"Insert {LANG_NAMES[lang]} Snippet")
        win.transient(self.root)
        win.configure(bg=t["gutter_bg"], padx=px(12), pady=px(10))
        common = dict(bg=t["gutter_bg"], fg=t["fg"], font=self.ui_font)
        tk.Label(win, text="Type to search, Enter to insert. Tip: type the word on the "
                 "left in your code and press Tab.", anchor="w", **common).pack(fill="x")
        search = tk.StringVar()
        entry = tk.Entry(win, textvariable=search, bg=t["bg"], fg=t["fg"],
                         insertbackground=t["cursor"], relief="flat", font=self.ui_font,
                         highlightthickness=1, highlightcolor=t["defname"],
                         highlightbackground=blend(win, t["gutter_bg"], t["fg"], 0.2))
        entry.pack(fill="x", pady=px(6))
        lb = tk.Listbox(win, height=14, width=58, bg=t["bg"], fg=t["fg"], relief="flat",
                        selectbackground=t["select"], selectforeground=t["fg"],
                        highlightthickness=0, font=self.font, activestyle="none")
        lb.pack(fill="both", expand=True)
        if self.snippets.errors.get(lang):
            tk.Label(win, text="Problem in your snippets file: " + self.snippets.errors[lang],
                     anchor="w", wraplength=px(500), justify="left",
                     **dict(common, fg=t["error"])).pack(fill="x", pady=(px(6), 0))
        shown = []

        def refill(*_):
            q = search.get().strip().lower()
            shown[:] = [it for it in items if q in it[0].lower() or q in it[1].lower()]
            lb.delete(0, "end")
            for k, d, _b in shown:
                lb.insert("end", f"{k:<10} {d}")
            if shown:
                lb.selection_set(0)

        def move(step):
            if not shown:
                return "break"
            cur = lb.curselection()
            i = max(0, min(len(shown) - 1, (cur[0] if cur else -1) + step))
            lb.selection_clear(0, "end")
            lb.selection_set(i)
            lb.see(i)
            return "break"

        def choose(*_):
            cur = lb.curselection()
            if not shown or not cur:
                return "break"
            body = shown[cur[0]][2]
            win.destroy()
            text.focus_set()
            if text.tag_ranges("sel"):
                text.delete("sel.first", "sel.last")
            self.snippets.insert(text, body, path=self.doc.path)
            self.after_cursor_move()
            return "break"

        search.trace_add("write", refill)
        entry.bind("<Down>", lambda e: move(1))
        entry.bind("<Up>", lambda e: move(-1))
        entry.bind("<Return>", choose)
        lb.bind("<Double-Button-1>", choose)
        lb.bind("<Return>", choose)
        win.bind("<Escape>", lambda e: (win.destroy(), text.focus_set()))
        refill()
        entry.focus_set()
        win.choose = choose          # handle for tests
        return win

    def go_to_line_dialog(self):
        last = int(self.text.index("end-1c").split(".")[0])
        n = simpledialog.askinteger(APP_NAME, f"Go to line (1–{last}):", parent=self.root,
                                    minvalue=1, maxvalue=last)
        if n:
            self.goto_line(n)

    def goto_line(self, line):
        t = self.text
        t.mark_set("insert", f"{line}.0")
        t.see("insert")
        t.focus_set()
        t.tag_remove("flash", "1.0", "end")
        t.tag_add("flash", f"{line}.0", f"{line}.0 lineend+1c")
        self.root.after(700, lambda: t.winfo_exists() and t.tag_remove("flash", "1.0", "end"))
        self.after_cursor_move()

    def goto(self, path, line):
        """Open `path` (if it's a real file) and jump to `line`."""
        if path and not path.startswith("<"):
            if not os.path.isfile(path):
                return
            self.open_file(path)
        self.goto_line(line)

    # ---------------------------------------------------------- highlight
    def schedule_highlight(self):
        if self.doc:
            self.doc.schedule_highlight()

    def on_doc_change(self, doc):
        doc.edit_count = getattr(doc, "edit_count", 0) + 1
        doc.schedule_highlight()
        if doc is self.doc and self.findbar.is_open():
            self.findbar.schedule()
        when = self.config.get("auto_save_when", "1.5")
        if self.config.get("auto_save") and doc.path and when != "focus":
            job = getattr(doc, "_autosave_job", None)
            if job:
                self.root.after_cancel(job)
            try:
                ms = int(float(when) * 1000)
            except ValueError:
                ms = 1500
            doc._autosave_job = self.root.after(ms, self.auto_save, doc)

    def highlight(self, doc=None):
        doc = doc or self.doc
        doc._hl_job = None
        if doc not in self.docs:
            return
        self.folding.check(doc.text)
        for g in getattr(doc, "extra_gutters", []):
            g.redraw()
        if self.md_preview_shown():
            self.md_preview.schedule(doc)
        t = doc.text
        src = t.get("1.0", "end-1c")
        # One Tk call per color, with line.column positions worked out here: thousands
        # of separate "1.0+Nc" calls made typing in long files freeze for seconds.
        starts = line_starts(src)

        def pos(off):
            ln = bisect.bisect_right(starts, off) - 1
            return f"{ln + 1}.{off - starts[ln]}"
        raw = getattr(t, "_orig", str(t))      # skip the change-watching wrapper
        ranges = {tag: [] for tag in TAGS}
        toks = list(tokenize(doc.lang, src))
        doc._tokens = (src, toks)            # the minimap reuses these
        for kind, a, b in toks:
            ranges.setdefault(kind, []).extend((pos(a), pos(b)))
        for i, (rx, *_rest) in enumerate(self._ext_rules):
            r = ranges.setdefault(f"ext{i}", [])
            for m in rx.finditer(src):
                if m.end() > m.start():
                    r.extend((pos(m.start()), pos(m.end())))
        for tag, spans in ranges.items():
            t.tk.call(raw, "tag", "remove", tag, "1.0", "end")
            if spans:
                t.tk.call(raw, "tag", "add", tag, *spans)
        doc.gutter.redraw()
        if doc is self.doc:
            self.schedule_analysis()
            self.fire("change")

    def schedule_analysis(self):
        if self._analysis_job:
            self.root.after_cancel(self._analysis_job)
        self._analysis_job = self.root.after(400, self.analyze)

    def analyze(self):
        """Slower checks after typing pauses: syntax check, outline, minimap."""
        self._analysis_job = None
        doc = self.doc
        if not doc:
            return
        self.check_syntax(doc)
        self.update_outline()
        self.apply_marks(doc)
        doc.minimap.redraw()
        self.refresh_debugger()

    def site_root(self, doc):
        """Where a web page's "/..." links start: the project folder, if the page is in it."""
        if not doc.path:
            return None
        if self.project_dir and os.path.realpath(doc.path).startswith(
                os.path.realpath(self.project_dir) + os.sep):
            return self.project_dir
        return os.path.dirname(doc.path)

    def check_syntax(self, doc):
        doc.problems = []
        src = doc.text.get("1.0", "end-1c")
        lang = doc.lang
        if lang == "json":
            try:
                if src.strip():
                    json.loads(src)
            except json.JSONDecodeError as ex:
                doc.problems.append({"kind": "error", "line": ex.lineno,
                                     "message": f"JSON: {ex.msg}"})
            return
        deeper = self.config.get("lint", True)      # the warnings (webcheck.py)
        if lang == "html":
            doc.problems = html_problems(src)
            if deeper:
                doc.problems += webcheck.html_checks(src, doc.path, self.site_root(doc),
                                                     list(html_embedded(src)))
            return
        if lang == "css":
            doc.problems = css_problems(src)
            if deeper:
                doc.problems += webcheck.css_checks(src, page_path=doc.path,
                                                    site_root=self.site_root(doc))
            return
        if lang == "javascript":
            doc.problems = bracket_problems("javascript", src)
            if doc.problems:
                return
            if deeper:
                known, used = webcheck.js_file_neighbours(doc.path) if doc.path else ((), ())
                doc.problems = webcheck.js_warnings(src, known=known, used_elsewhere=used)
            if NODE:
                self.start_node_check(doc, src)
            return
        if lang != "python":
            return
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            try:
                compile(src, doc.path or "<untitled>", "exec", dont_inherit=True)
            except SyntaxError as ex:
                doc.problems.append({"kind": "error", "line": ex.lineno or 1,
                                     "message": f"{type(ex).__name__}: {ex.msg}"})
            except ValueError as ex:
                doc.problems.append({"kind": "error", "line": 1, "message": str(ex)})
        for w in caught:
            doc.problems.append({"kind": "warning", "line": w.lineno or 1,
                                 "message": f"{w.category.__name__}: {w.message}"})
        if not any(p["kind"] == "error" for p in doc.problems) and \
                self.config.get("lint", True):
            self.start_lint(doc, src)

    LINT_FRIENDLY = {
        "F401": "{name} is imported but never used",
        "F841": "{name} gets a value but is never used",
        "F821": "{name} isn't defined: a typo, or used before it's created? "
                "(this line will crash when it runs)",
        "F811": "{name} is defined twice; the second one replaces the first",
        "E711": "Compare to None with `is None` / `is not None`, not == or !=",
        "E712": "No need to compare to True/False: write `if x:` or `if not x:`",
        "E741": "Avoid single-letter names l, O and I (they look like 1 and 0)",
        "F541": "This f-string has no {braces} in it, so the f does nothing",
        "E722": "A bare `except:` hides every error, even typos; name the error, "
                "like `except ValueError:`",
    }

    def start_lint(self, doc, src):
        """Ruff's checks (unused names, typos that would crash, ...) in the background."""
        ruff = code_formatter.find_ruff()
        if not ruff:
            if not code_formatter.IN_SNAP:
                self.install_formatter(quiet=True)
            return
        path = doc.path

        def work():
            try:
                r = subprocess.run(
                    [ruff, "check", "--output-format", "json", "--exit-zero", "--no-cache",
                     "--stdin-filename", os.path.basename(path or "untitled.py"), "-"],
                    input=src, capture_output=True, text=True, timeout=20,
                    cwd=os.path.dirname(path) if path else None)
                items = json.loads(r.stdout or "[]")
            except (OSError, subprocess.SubprocessError, ValueError):
                return
            found = []
            for it in items:
                code = it.get("code") or ""
                msg = it.get("message") or ""
                name = re.search(r"`([^`]+)`", msg)
                friendly = self.LINT_FRIENDLY.get(code)
                if friendly:
                    msg = friendly.format(name=f"`{name.group(1)}`" if name else "This")
                found.append({"kind": "warning", "line": (it.get("location") or {}).get("row", 1),
                              "message": f"{msg} ({code})" if code else msg})
            self._queue.put((self.finish_lint, (doc, src, found)))
        threading.Thread(target=work, daemon=True).start()

    def finish_lint(self, doc, src, found):
        if doc not in self.docs or doc.text.get("1.0", "end-1c") != src:
            return  # the code changed since; a newer check is coming
        doc.problems = [p for p in doc.problems if not p.get("lint")] + \
            [dict(p, lint=True) for p in found]
        self.apply_marks(doc)
        doc.minimap.redraw()
        if doc is self.doc:
            self.refresh_debugger()
            self.after_cursor_move()

    def set_lint(self):
        self.config["lint"] = self.lint_var.get()
        self.save_config()
        if self.doc:
            self.check_syntax(self.doc)
            self.apply_marks(self.doc)
            self.refresh_debugger()

    def start_node_check(self, doc, src):
        """Node's full syntax check runs in the background so typing never stalls."""
        def work():
            problems = node_syntax_check(src)
            self._queue.put((self.finish_node_check, (doc, src, problems)))
        threading.Thread(target=work, daemon=True).start()

    def finish_node_check(self, doc, src, problems):
        if doc not in self.docs or doc.text.get("1.0", "end-1c") != src:
            return  # the code changed since; a newer check is coming
        if not problems:
            return  # no syntax error: the warnings already shown stay
        doc.problems = problems
        self.apply_marks(doc)
        doc.minimap.redraw()
        if doc is self.doc:
            self.refresh_debugger()
            self.after_cursor_move()

    def apply_marks(self, doc):
        t = doc.text
        t.tag_remove("error_line", "1.0", "end")
        t.tag_remove("warning_line", "1.0", "end")
        for line in doc.warning_lines:
            t.tag_add("warning_line", f"{line}.0", f"{line}.0 lineend+1c")
        for line in doc.error_lines:
            t.tag_add("error_line", f"{line}.0", f"{line}.0 lineend+1c")
        doc.gutter.redraw()

    def after_cursor_move(self):
        if not self.doc:
            return
        t = self.text
        self.folding.reveal(t, "insert")
        t.tag_remove("current_line", "1.0", "end")
        t.tag_add("current_line", "insert linestart", "insert lineend+1c")
        self.match_bracket()
        line, col = t.index("insert").split(".")
        err_msg = self.doc.error_lines.get(int(line))
        msg = err_msg or self.doc.warning_lines.get(int(line))
        info = (f"{self.path or 'Untitled'}    Ln {line}, Col {int(col) + 1}    "
                f"{LANG_NAMES[self.doc.lang]}")
        self.lang_var.set(self.doc.lang)
        hint = None
        if getattr(self, "_flash_until", 0) > time.monotonic():
            hint = f"{info}    {self._flash_text}"
        elif not msg and self.config.get("snippets_tab", True):
            found = self.snippets.match(t, self.doc.lang)
            if found:
                hint = f"{info}    ⇥ Tab inserts: {found[1]}"
        if (self.read_aloud_var.get() and self.root.focus_get() is t
                and line != self._spoken_line):
            self._spoken_line = line
            if getattr(self, "_line_job", None):
                self.root.after_cancel(self._line_job)
            self._line_job = self.root.after(250, self.read_current_line)   # after the key repeat settles
        self.status.configure(text=hint or (f"{info}    {'⛔ Error' if err_msg else '⚠ Warning'}: {msg}" if msg else
                              f"{info}    {self.theme_name}    "
                              f"{self.font.cget('family')} {self.font.cget('size')}pt"))
        self.doc.gutter.redraw()

    def match_bracket(self):
        t = self.text
        t.tag_remove("bracket_match", "1.0", "end")
        opens, closes = "([{", ")]}"
        for idx in ("insert", "insert-1c"):
            ch = t.get(idx)
            if ch and ch in opens + closes:
                break
        else:
            return
        idx = t.index(idx)
        if ch in opens:
            target, step, other = closes[opens.index(ch)], 1, ch
        else:
            target, step, other = opens[closes.index(ch)], -1, ch
        src = t.get("1.0", "end-1c")
        pos = len(t.get("1.0", idx))
        depth, i = 0, pos
        limit = 20000
        while 0 <= i < len(src) and limit:
            c = src[i]
            if c == other:
                depth += 1
            elif c == target:
                depth -= 1
                if depth == 0:
                    t.tag_add("bracket_match", idx, f"{idx}+1c")
                    t.tag_add("bracket_match", f"1.0+{i}c", f"1.0+{i + 1}c")
                    return
            i += step
            limit -= 1

    # ----------------------------------------------------------- explorer
    def open_folder_dialog(self):
        d = choose_path(self.root, "folder", title="Open Folder",
                        initialdir=self.project_dir or self.config.get("last_dir"))
        if d:
            self.project_dir = d
            self.config["project_dir"] = d
            self.add_recent("recent_folders", d)
            self.save_config()
            self.refresh_explorer()
            if not self.config.get("show_sidebar", True):
                self.toggle_view("show_sidebar")

    def refresh_explorer(self):
        if getattr(self, "packages", None):
            self.packages.sync()
        tv = self.explorer
        opened = {tv.item(i, "values")[0] for i in self._all_items(tv)
                  if tv.item(i, "open") and tv.item(i, "values")}
        tv.delete(*tv.get_children())
        if not self.project_dir:
            self.explorer_title.configure(text="EXPLORER")
            tv.insert("", "end", iid="__open__", text="Open a folder…", tags=("hint",))
            return
        self.explorer_title.configure(text=os.path.basename(self.project_dir).upper() or "/")
        self.fill_dir("", self.project_dir)
        for iid in list(self._all_items(tv)):
            vals = tv.item(iid, "values")
            if vals and vals[0] in opened:
                self.expand_dir(iid)
                tv.item(iid, open=True)
                for child in self._all_items(tv, iid):
                    cv = tv.item(child, "values")
                    if cv and cv[0] in opened:
                        self.expand_dir(child)
                        tv.item(child, open=True)

    def _all_items(self, tv, parent=""):
        for iid in tv.get_children(parent):
            yield iid
            yield from self._all_items(tv, iid)

    def fill_dir(self, parent, folder):
        tv = self.explorer
        try:
            entries = sorted(os.scandir(folder), key=lambda e: (not e.is_dir(), e.name.lower()))
        except OSError:
            return
        for e in entries:
            if e.name.startswith(".") or e.name in SKIP_NAMES or e.name.endswith(".egg-info"):
                continue
            if e.is_dir():
                iid = tv.insert(parent, "end", text=e.name, values=(e.path,), tags=("dir",))
                tv.insert(iid, "end", text="")  # placeholder so it shows an arrow
            else:
                kind = "py" if os.path.splitext(e.name)[1].lower() in EXT_LANG else "other"
                tv.insert(parent, "end", text=e.name, values=(e.path,), tags=(kind,))

    def expand_dir(self, iid):
        tv = self.explorer
        if not iid or "dir" not in tv.item(iid, "tags"):
            return
        kids = tv.get_children(iid)
        if len(kids) == 1 and not tv.item(kids[0], "values"):
            tv.delete(kids[0])
            self.fill_dir(iid, tv.item(iid, "values")[0])

    def on_explorer_click(self, e):
        tv = self.explorer
        iid = tv.identify_row(e.y) if e.type == tk.EventType.ButtonRelease else tv.focus()
        if not iid:
            return
        if iid == "__open__":
            self.open_folder_dialog()
            return
        if e.type == tk.EventType.ButtonRelease and "indicator" in tv.identify_element(e.x, e.y):
            return
        path = tv.item(iid, "values")[0]
        if os.path.isdir(path):
            self.expand_dir(iid)
            tv.item(iid, open=not tv.item(iid, "open"))
        else:
            self.open_file(path)

    def new_file_in_folder(self):
        folder = self.project_dir
        if not folder:
            self.open_folder_dialog()
            folder = self.project_dir
            if not folder:
                return
        sel = self.explorer.selection()
        if sel and self.explorer.item(sel[0], "values"):
            p = self.explorer.item(sel[0], "values")[0]
            folder = p if os.path.isdir(p) else os.path.dirname(p)
        name = simpledialog.askstring(APP_NAME, f"New file name (in {os.path.basename(folder)}):",
                                      initialvalue="new_file.py", parent=self.root)
        if not name or not name.strip():
            return
        path = os.path.join(folder, name.strip())
        if os.path.exists(path):
            messagebox.showerror(APP_NAME, f"{name} already exists.")
            return
        open(path, "w").close()
        self.refresh_explorer()
        self.open_file(path)

    # ------------------------------------------------------------ outline
    def update_outline(self):
        tv = self.outline
        tv.delete(*tv.get_children())
        src = self.text.get("1.0", "end-1c")
        if not self.doc.is_python:
            items = outline_items(self.doc.lang, src)
            parents = []  # (indent, iid) chain, so indented items nest under their parent
            for indent, label, line, tag in items:
                while parents and parents[-1][0] >= indent:
                    parents.pop()
                iid = tv.insert(parents[-1][1] if parents else "", "end", text=label,
                                values=(line,), tags=(tag,), open=True)
                parents.append((indent, iid))
            if not items:
                tv.insert("", "end", text="(nothing to outline yet)" if self.doc.lang != "text"
                          else "(no outline for plain text)", tags=("note",))
            return
        try:
            tree = ast.parse(src)
        except (SyntaxError, ValueError):
            # Still give a rough outline while the code has a mistake in it.
            for i, line in enumerate(src.split("\n"), 1):
                m = re.match(r"(\s*)(async\s+def|def|class)\s+(\w+)", line)
                if m:
                    cls = m.group(2) == "class"
                    tv.insert("", "end", text=("  " * (len(m.group(1)) // 4)) +
                              (f"◆ {m.group(3)}" if cls else f"ƒ {m.group(3)}()"),
                              values=(i,), tags=("class" if cls else "func",))
            return

        def add(parent, body):
            for node in body:
                if isinstance(node, ast.ClassDef):
                    iid = tv.insert(parent, "end", text=f"◆ {node.name}", values=(node.lineno,),
                                    tags=("class",), open=True)
                    add(iid, node.body)
                elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    iid = tv.insert(parent, "end", text=f"ƒ {node.name}()",
                                    values=(node.lineno,), tags=("func",), open=False)
                    add(iid, node.body)
        add("", tree.body)
        if not tv.get_children():
            tv.insert("", "end", text="(no functions or classes yet)", tags=("note",))

    def on_outline_click(self, e):
        iid = self.outline.focus()
        vals = self.outline.item(iid, "values") if iid else None
        if vals:
            self.goto_line(int(vals[0]))

    # ----------------------------------------------------------- debugger
    def refresh_debugger(self, force=False):
        # Only rebuild when something changed, so your selection doesn't jump around.
        sig = (id(self.runtime_error), id(self.doc),
               tuple(tuple(sorted(p.items())) for p in self.doc.problems) if self.doc else ())
        if sig == getattr(self, "_dbg_sig", None) and not force:
            return
        self._dbg_sig = sig
        tv = self.debug_tv
        tv.delete(*tv.get_children())
        self._dbg_rows = {}
        session = self.debug.session
        if session is not None and session.state == "paused" and session.frames:
            top = session.frames[0]
            iid = tv.insert("", "end", text="⏸ Paused here (the program is waiting for you)",
                            values=(f"{os.path.basename(str(top.get('file')))}:"
                                    f"{top.get('line')}",), tags=("frame",), open=True)
            self._dbg_rows[iid] = dict(top, dbg_frame=0)
            for n, fr in enumerate(session.frames):
                code = f"   {debugpanel.shown(fr.get('code', ''))}" if fr.get("code") else ""
                child = tv.insert(iid, "end", text=f"{n}   {fr.get('func')}(){code}",
                                  values=(f"{os.path.basename(str(fr.get('file')))}:"
                                          f"{fr.get('line')}",), tags=("frame",))
                self._dbg_rows[child] = dict(fr, dbg_frame=n)
                if n == 0:
                    tv.selection_set(child)
        err = self.runtime_error
        if err:
            frames = err["frames"]
            top = self.pick_user_frame(frames) or (frames[-1] if frames else {})
            where = f"{os.path.basename(top.get('file', '?'))}:{top.get('line', '?')}"
            iid = tv.insert("", "end", text=f"⛔ {err['type']}: {err['message']}",
                            values=(where,), tags=("error",), open=True)
            self._dbg_rows[iid] = top
            for n, fr in enumerate(reversed(frames)):
                code = f"   {fr['code']}" if fr.get("code") else ""
                child = tv.insert(iid, "end", text=f"{n}   {fr['func']}(){code}",
                                  values=(f"{os.path.basename(fr['file'])}:{fr['line']}",),
                                  tags=("frame",))
                self._dbg_rows[child] = fr
        if self.doc:
            for p in sorted(self.doc.problems, key=lambda p: (p["kind"] != "error", p["line"])):
                icon = "⛔" if p["kind"] == "error" else "⚠"
                iid = tv.insert("", "end", text=f"{icon} {p['message']}",
                                values=(f"{self.doc.name}:{p['line']}",), tags=(p["kind"],))
                self._dbg_rows[iid] = {"file": self.doc.path, "line": p["line"]}
        if not tv.get_children():
            tv.insert("", "end", text="✓ No problems found", tags=("ok",))
        self.update_problem_count()

    def problem_counts(self):
        errors = 1 if self.runtime_error else 0
        warns = 0
        if self.doc:
            errors += sum(p["kind"] == "error" for p in self.doc.problems)
            warns += sum(p["kind"] == "warning" for p in self.doc.problems)
        return errors, warns

    def update_problem_count(self):
        t = THEMES.get(self.theme_name)
        if not t:
            return
        errors, warns = self.problem_counts()
        self.problem_label.configure(text=f"⛔ {errors}   ⚠ {warns}", bg=t["gutter_bg"],
                                     fg=t["error"] if errors else
                                     t["decorator"] if warns else t["gutter_fg"])
        lbl = self.panel_tabs["debugger"][0]
        lbl.configure(text=f"DEBUGGER ({errors + warns})" if errors + warns else "DEBUGGER")
        if errors:
            lbl.configure(fg=t["error"])

    def on_debug_select(self, _e=None):
        sel = self.debug_tv.selection()
        if not sel:
            return  # list was rebuilt; keep showing the last frame's variables
        info = self._dbg_rows.get(sel[0])
        if info and "dbg_frame" in info:
            self.debug.select_frame(info["dbg_frame"])
            if info.get("line") and isinstance(info.get("file"), str) and \
                    info["file"].endswith(".py"):
                self.goto(info["file"], int(info["line"]))
            return
        self.show_locals(info.get("locals") if info else None)
        if info and info.get("line"):
            self.goto(info.get("file"), int(info["line"]))

    def show_locals(self, local_vars):
        tv = self.vars_tv
        tv.delete(*tv.get_children())
        if local_vars is None:
            tv.insert("", "end", text="Click a stack frame to see its variables",
                      tags=("note",))
        elif not local_vars:
            tv.insert("", "end", text="(no variables)", tags=("note",))
        else:
            for name in sorted(local_vars):
                tv.insert("", "end", text=name, values=(local_vars[name],))

    def pick_user_frame(self, frames):
        """The deepest stack frame that's in your code (not inside Python itself)."""
        system = tuple({sys.prefix, sys.base_prefix, sys.exec_prefix})
        for fr in reversed(frames):
            f = fr.get("file", "")
            if os.path.isfile(f) and not f.startswith(system) and "site-packages" not in f:
                return fr
        for fr in reversed(frames):
            if os.path.isfile(fr.get("file", "")):
                return fr
        return None

    # -------------------------------------------------------------- files
    def maybe_save_changes(self, doc=None):
        doc = doc or self.doc
        if not doc.modified:
            return True
        self.switch_to(doc)
        ans = messagebox.askyesnocancel(APP_NAME, f"Save changes to {doc.name}?")
        if ans is None:
            return False
        if ans:
            return self.save(doc)
        return True

    def new_file(self):
        self.new_doc()

    def open_dialog(self):
        known = " ".join(p for _, pats in FILETYPES.values() for p in pats.split())
        paths = choose_path(
            self.root, "open_many", title="Open",
            filetypes=[("Code files", known)] + list(FILETYPES.values()) + [("All files", "*")],
            initialdir=self.config.get("last_dir"))
        for p in paths:
            self.open_file(p)

    def open_file(self, path):
        path = os.path.abspath(path)
        for d in self.docs:
            if d.path == path:
                self.switch_to(d)
                return d
        try:
            if os.path.getsize(path) > 20_000_000:
                raise ValueError("this file is too big to edit here")
            with open(path, encoding="utf-8") as f:
                data = f.read()
        except FileNotFoundError:
            data = ""
        except UnicodeDecodeError:
            messagebox.showerror(APP_NAME, f"{os.path.basename(path)} isn't a text file.")
            return None
        except Exception as ex:
            messagebox.showerror(APP_NAME, f"Could not open file:\n{ex}")
            return None
        doc = self.doc if self.doc and self.doc.is_blank() else self.new_doc()
        doc.path = path
        doc.text.insert("1.0", data)
        doc.text.mark_set("insert", "1.0")
        doc.text.edit_reset()
        doc.text.edit_modified(False)
        self.debug.bps.bring_back(doc)
        self.config["last_dir"] = os.path.dirname(path)
        self.switch_to(doc)
        self.add_recent("recent_files", path)
        self.fire("open", path)
        return doc

    def save(self, doc=None, auto=False):
        doc = doc or self.doc
        if doc is not self.doc and not auto:
            self.switch_to(doc)
        if not doc.path:
            return False if auto else self.save_as(doc)
        if self.config.get("format_on_save", False) and doc is self.doc and not auto:
            self.format_document(quiet=True)
        self.fire("before_save", doc.path)
        try:
            with open(doc.path, "w", encoding="utf-8") as f:
                f.write(doc.text.get("1.0", "end-1c"))
        except Exception as ex:
            messagebox.showerror(APP_NAME, f"Could not save file:\n{ex}")
            return False
        doc.text.edit_modified(False)
        self.recovery.forget(doc)
        if self.debug.bps.lines(doc) or os.path.abspath(doc.path) in self.debug.bps.saved():
            self.debug.bps.remember(doc)      # breakpoints may have moved with the lines
        self.problems.file_saved(doc.path)
        self.update_tab(doc)
        self.update_title()
        self.fire("save", doc.path)
        if self.preview.file_saved(doc.path) and self.runtime_error and \
                self.runtime_error.get("browser"):
            # the page reloads now, so its old error mark goes
            self.runtime_error = None
            for d in self.docs:
                if d.runtime_lines:
                    d.runtime_lines = {}
                    self.apply_marks(d)
            self.refresh_debugger()
        if self.current_panel == "git":
            self.git.refresh()
        return True

    def save_as(self, doc=None):
        doc = doc or self.doc
        lang = doc.lang
        types = [FILETYPES[lang]] + [v for k, v in FILETYPES.items() if k != lang]
        p = choose_path(self.root, "save", title="Save As",
                        defaultextension=LANG_EXT[lang],
                        initialfile=(os.path.basename(doc.path) if doc.path
                                     else "untitled" + LANG_EXT[lang]),
                        filetypes=types + [("All files", "*")],
                        initialdir=self.project_dir or self.config.get("last_dir"))
        if not p:
            return False
        doc.path = os.path.abspath(p)
        if os.path.splitext(doc.path)[1].lower() in EXT_LANG:
            doc.lang_override = None  # the file name says what it is now
        self.config["last_dir"] = os.path.dirname(doc.path)
        ok = self.save(doc)
        if ok and self.project_dir and doc.path.startswith(self.project_dir):
            self.refresh_explorer()
        self.style_tabs()
        return ok

    def update_title(self):
        if not self.doc:
            return
        star = "• " if self.doc.modified else ""
        self.root.title(f"{star}{self.doc.name} — {APP_NAME}")
        self.update_save_state()
        self.update_tab(self.doc)
        self.style_tabs()
        self.after_cursor_move()

    # --------------------------------------------------------- first run
    def first_run_checks(self):
        """One-time offers on Linux: install Node.js, and sharper text on scaled screens."""
        if not self.config.get("asked_sharp_text") and sharp_text_setting() == "1.0":
            self.config["asked_sharp_text"] = True
            self.save_config()
            if messagebox.askyesno(
                    APP_NAME, "Is PyEditor's text a little blurry?\n\n"
                    "On screens scaled to sizes like 125% or 150%, GNOME stretches apps "
                    "like PyEditor, which softens the text. Changing one GNOME setting "
                    "makes it sharp.\n\nThis also affects other older-style (X11) apps; "
                    "most adjust automatically. You can undo it with:\n"
                    "gsettings set org.gnome.mutter.wayland xwayland-scaling-factor 1.0"
                    "\n\nChange the setting now?", parent=self.root):
                subprocess.run(["gsettings", "set", "org.gnome.mutter.wayland",
                                "xwayland-scaling-factor", "0"])
                messagebox.showinfo(APP_NAME, "Done. Close and reopen PyEditor to see the "
                                    "sharper text.", parent=self.root)
        if not self.config.get("asked_node") and not NODE and can_install_system_packages():
            self.config["asked_node"] = True
            self.save_config()
            self.offer_node_install()

    def offer_node_install(self, asked_by_user=False):
        global NODE
        NODE = shutil.which("node")
        if NODE:
            if asked_by_user:
                version = subprocess.run([NODE, "--version"], capture_output=True,
                                         text=True).stdout.strip()
                messagebox.showinfo(APP_NAME, f"Node.js {version} is already installed.",
                                    parent=self.root)
            return
        if not can_install_system_packages():
            messagebox.showinfo(APP_NAME, "Running JavaScript needs Node.js, which isn't "
                                "installed. Install it with your system's software tools.",
                                parent=self.root)
            return
        intro = ("Running JavaScript files needs Node.js, which isn't installed yet."
                 if asked_by_user else
                 "Welcome to PyEditor!\n\nNode.js isn't installed. It's free, and lets "
                 "PyEditor run JavaScript files and check them for mistakes. Web pages "
                 "(HTML, CSS) work without it.")
        if not messagebox.askyesno(APP_NAME, intro + "\n\nInstall Node.js now? You'll be "
                                   "asked for your password.", parent=self.root):
            if not asked_by_user:
                self.write_output("You can install Node.js any time from Run > Install "
                                  "Node.js.\n")
            return
        self.show_panel("output")
        self.write_output("Installing Node.js… (this can take a minute)\n")

        def work():
            lines = []
            try:
                proc = subprocess.Popen(["pkexec", "sh", "-c", NODE_INSTALL_SCRIPT],
                                        stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                        text=True)
                for line in proc.stdout:
                    lines.append(line)
                    self._queue.put((self.write_output, (line, None)))
                code = proc.wait()
            except OSError as ex:
                lines.append(str(ex))
                code = 1
            self._queue.put((self.finish_node_install, (code, lines)))
        threading.Thread(target=work, daemon=True).start()

    def finish_node_install(self, code, lines=()):
        global NODE
        NODE = shutil.which("node")
        if NODE:
            self.write_output("\n✓ Node.js is installed. Run (F5) now works for JavaScript "
                              "files.\n")
            if self.doc:
                self.schedule_analysis()
            return
        reason = node_install_failure_reason(code, "".join(lines))
        self.write_output(f"\n✗ Node.js wasn't installed: {reason}\n", "err")
        try:
            log = os.path.join(CONFIG_DIR, "node-install.log")
            with open(log, "w", encoding="utf-8") as f:
                f.write("".join(lines))
            self.write_output(f"  The installer's full messages are saved in {log}\n", "err")
        except OSError:
            pass
        messagebox.showerror(APP_NAME, f"Node.js wasn't installed.\n\n{reason}",
                             parent=self.root)

    # ---------------------------------------------------------------- run
    def _out_insert(self, s, tags):
        """Insert program output before anything the user is typing as an answer."""
        o = self.output
        o.mark_set("out_tmp", "out_end")
        o.mark_gravity("out_tmp", "right")
        o.insert("out_end", s, tags)
        o.mark_set("out_end", "out_tmp")

    def write_output(self, s, tag=None):
        self.output.configure(state="normal")
        if tag == "err":
            pos = 0
            for m in LINK_RE.finditer(s):
                self._out_insert(s[pos:m.start()], ("err",))
                self._out_insert(m.group(0), ("err", "link"))
                pos = m.end()
            self._out_insert(s[pos:], ("err",))
        else:
            self._out_insert(s, tag)
        self.output.see("end")
        if not self._input_open:
            self.output.configure(state="disabled")

    # ------------------------------------------------------- find, fold, cursors, split
    def mc(self):
        return multicursor.attach(self, self.text, INDENT)

    def suggest(self):
        """Ctrl+Shift+Space: show suggestions for the cursor now."""
        if self.intel.typing_elsewhere():
            return
        if not self.doc or self.doc.lang != "python":
            self.flash_status("Suggestions work in Python files.", 3)
            return
        self.intel.request(self.doc, self.text, manual=True)

    def set_autocomplete(self):
        self.config["autocomplete"] = self.autocomplete_var.get()
        self.save_config()
        if not self.autocomplete_var.get():
            self.intel.hide()

    def find_in_files(self):
        t = self.text if self.doc else None
        sel = ""
        if t is not None and t.tag_ranges("sel"):
            sel = t.get("sel.first", "sel.last")
            sel = sel if "\n" not in sel and len(sel) < 200 else ""
        self.show_panel("search")
        self.search.focus(sel or None)

    def toggle_split(self, show=None):
        """View > Split Editor (Ctrl+\\): a second editor beside the first."""
        shown = str(self.split) in [str(w) for w in self.doc_split.panes()]
        if show is None:
            show = not shown
        if show and not shown and self.doc:
            width = max(px(260), self.doc_area.winfo_width() // 2)
            self.doc_split.add(self.split, after=self.doc_area, stretch="always",
                               minsize=px(200), width=width)
            self.split.show(self.doc)
            self.split.peer.focus_set()
            self.flash_status("Split editor: pick a file at the top of the right side. "
                              "Ctrl+\\ closes it.", 5)
        elif not show and shown:
            if self.split.doc is not None and self.split.gutter in getattr(
                    self.split.doc, "extra_gutters", []):
                self.split.doc.extra_gutters.remove(self.split.gutter)
            self.doc_split.forget(self.split)
            for w in self.split.body.winfo_children():
                w.destroy()
            self.split.doc = self.split.peer = None
            self._active_view = None
            if self.doc:
                main = next((d for d in self.docs if d.frame in self.doc_area.pack_slaves()),
                            self.doc)
                self.switch_to(main)

    # ---------------------------------------------------------- recent, autosave
    def add_recent(self, key, path):
        items = [p for p in self.config.get(key, []) if p != path]
        self.config[key] = ([path] + items)[:12]

    def fill_recent_menu(self):
        m = self.m_recent
        try:
            m.delete(0, "end")
        except tk.TclError:          # an empty menu, on Python 3.10/3.11
            pass
        files = self.config.get("recent_files", [])[:10]
        folders = self.config.get("recent_folders", [])[:6]
        home = os.path.expanduser("~")
        for p in files:
            short = p.replace(home, "~", 1) if p.startswith(home) else p
            m.add_command(label=f"{os.path.basename(p)}    {os.path.dirname(short)}",
                          command=lambda p=p: self.open_recent(p, folder=False))
        if folders:
            if files:
                m.add_separator()
            for p in folders:
                short = p.replace(home, "~", 1) if p.startswith(home) else p
                m.add_command(label=f"📁 {short}",
                              command=lambda p=p: self.open_recent(p, folder=True))
        if not files and not folders:
            m.add_command(label="(nothing yet)", state="disabled")
        else:
            m.add_separator()
            m.add_command(label="Clear Recent", command=self.clear_recent)

    def open_recent(self, path, folder):
        key = "recent_folders" if folder else "recent_files"
        if not (os.path.isdir(path) if folder else os.path.isfile(path)):
            self.config[key] = [p for p in self.config.get(key, []) if p != path]
            self.save_config()
            self.flash_status(f"{path} isn't there any more, so it was taken off the list.", 5)
            return
        if folder:
            self.project_dir = path
            self.config["project_dir"] = path
            self.add_recent("recent_folders", path)
            self.save_config()
            self.refresh_explorer()
            if not self.config.get("show_sidebar", True):
                self.toggle_view("show_sidebar")
        else:
            self.open_file(path)

    def clear_recent(self):
        self.config["recent_files"] = []
        self.config["recent_folders"] = []
        self.save_config()

    def set_auto_save(self):
        """Auto Save on (with the chosen timing) or off."""
        on = self.auto_save_var.get()
        self.config["auto_save"] = on
        self.auto_save_mode.set(self.config.get("auto_save_when", "1.5") if on else "off")
        self.save_config()
        self.flash_status(self.auto_save_text() if on else "Auto Save is off.", 5)

    def set_auto_save_mode(self):
        """File > Auto Save: off, a number of seconds after you stop typing, or when you
        switch tabs / leave PyEditor."""
        mode = self.auto_save_mode.get()
        if mode == "off":
            self.auto_save_var.set(False)
        else:
            self.auto_save_var.set(True)
            self.config["auto_save_when"] = mode
        self.config["auto_save"] = self.auto_save_var.get()
        self.save_config()
        self.flash_status(self.auto_save_text() if mode != "off" else "Auto Save is off.", 5)

    def auto_save_text(self):
        when = self.config.get("auto_save_when", "1.5")
        if when == "focus":
            return ("Auto Save is on: files save when you switch tabs or leave PyEditor "
                    "(untitled files wait for a name).")
        secs = float(when)
        span = f"{int(secs // 60)} minutes" if secs >= 60 else f"{when} seconds"
        return f"Auto Save is on: files save {span} after you stop typing."

    def auto_save_on_leave(self):
        """'When you switch tabs or leave PyEditor': save what changed."""
        if not (self.config.get("auto_save") and
                self.config.get("auto_save_when") == "focus"):
            return
        for d in list(self.docs):
            if d.path and d.modified:
                self.save(d, auto=True)

    def _on_focus_out(self, e):
        # FocusOut comes from every widget; act only when no PyEditor window has focus left
        def left():
            if self.root.focus_get() is None:      # another app has focus now
                self.close_popups()
                self.auto_save_on_leave()
        self.root.after(200, left)

    def save_command(self):
        """Save from the menu, toolbar or Ctrl+S. With nothing new to save, it says so
        (Save is grayed out then; Save As still works)."""
        doc = self.doc
        if doc and doc.path and not doc.modified:
            self.flash_status("✓ Already saved. (File > Save As… saves a copy under a new "
                              "name.)", 3)
            return True
        return self.save()

    def update_save_state(self):
        """Gray out Save when the current file has nothing new to save."""
        doc = self.doc
        can = bool(doc and (doc.modified or not doc.path))
        try:
            self.m_file.entryconfigure("Save", state="normal" if can else "disabled")
        except (tk.TclError, AttributeError):
            pass
        btn = getattr(self, "save_btn", None)
        t = THEMES.get(self.theme_name) or {}
        if btn is not None and t:
            btn.configure(state="normal" if can else "disabled",
                          disabledforeground=t.get("gutter_fg", "#999"))

    def auto_save(self, doc):
        doc._autosave_job = None
        if doc in self.docs and doc.path and doc.modified and self.config.get("auto_save"):
            self.save(doc, auto=True)

    def recovery_tick(self):
        self.recovery.snapshot(self.docs)
        self._recovery_job = self.root.after(4000, self.recovery_tick)

    def offer_recovery(self):
        """If PyEditor didn't close normally last time, offer the unsaved work back."""
        found = self.recovery.leftovers()
        if not found:
            return
        names = [os.path.basename(d.get("path") or "") or "Untitled" for _f, d in found]
        listing = "\n".join(f"  • {n}" for n in names[:12])
        if len(names) > 12:
            listing += f"\n  … and {len(names) - 12} more"
        ok = messagebox.askyesno(
            APP_NAME, f"PyEditor didn't close properly last time. It kept unsaved work from "
            f"{len(found)} tab{'s' if len(found) != 1 else ''}:\n\n{listing}\n\n"
            "Restore it? (No throws these copies away.)", parent=self.root)
        if ok:
            for _full, data in found:
                path = data.get("path")
                doc = None
                if path and os.path.isfile(path):
                    doc = self.open_file(path)
                if doc is None:
                    doc = self.doc if self.doc and self.doc.is_blank() else self.new_doc()
                    if path:
                        doc.path = os.path.abspath(path)
                    elif data.get("lang") in LANG_NAMES:
                        doc.lang_override = data["lang"]
                doc.text.delete("1.0", "end")
                doc.text.insert("1.0", data["text"])
                try:
                    doc.text.mark_set("insert", data.get("cursor") or "1.0")
                except tk.TclError:
                    pass
                doc.text.edit_modified(True)
                self.update_tab(doc)
                self.switch_to(doc)
            self.flash_status("Restored your unsaved work. Save it to keep it.", 8)
        self.recovery.discard([f for f, _d in found])

    # ------------------------------------------------------- markdown preview
    def md_preview_shown(self):
        return str(self.md_preview) in [str(w) for w in self.doc_split.panes()]

    def toggle_md_preview(self, show=None):
        """Show/hide the formatted Markdown beside the editor (Ctrl+Shift+V, or F5)."""
        doc = self.doc
        if show is None:
            show = not self.md_preview_shown()
        if show and (not doc or doc.lang != "markdown"):
            self.flash_status("Markdown Preview is for Markdown (.md) files.", 4)
            return
        if doc:
            doc.md_preview_on = bool(show)
        self.update_md_preview()
        if show:
            self.announce("Markdown preview shown. F6 moves into it.")

    def update_md_preview(self):
        """Show the preview pane if the current tab wants it, and point it at that tab."""
        doc = self.doc
        want = bool(doc and doc.lang == "markdown" and getattr(doc, "md_preview_on", False))
        shown = self.md_preview_shown()
        if want and not shown:
            width = max(px(260), self.doc_split.winfo_width() // 2)
            self.doc_split.add(self.md_preview, stretch="always", minsize=px(200), width=width)
        elif shown and not want:
            self.doc_split.forget(self.md_preview)
        if want:
            self.md_preview.show(doc)
            self.root.after_idle(self.sync_md_preview)

    def sync_md_preview(self, doc=None):
        """Keep the preview scrolled to the part of the file you're looking at."""
        doc = doc or self.doc
        if doc is None or doc is not self.md_preview.doc or not self.md_preview_shown():
            return
        top = int(doc.text.index("@0,0").split(".")[0])
        self.md_preview.sync_to_line(top)

    def open_md_in_browser(self):
        """The same preview in your web browser; it reloads every time you save."""
        doc = self.doc
        if not doc or doc.lang != "markdown":
            self.flash_status("Open a Markdown (.md) file first.", 4)
            return
        if doc.modified or not doc.path:
            if not self.save(doc):
                return
        root = os.path.dirname(doc.path)
        if self.project_dir and os.path.realpath(doc.path).startswith(
                os.path.realpath(self.project_dir) + os.sep):
            root = self.project_dir
        try:
            url = self.preview.url_for(doc.path, root)
        except PermissionError as ex:
            messagebox.showinfo(APP_NAME, str(ex), parent=self.root)
            return
        except OSError:
            self.flash_status("Couldn't start the preview server.", 5)
            return
        webbrowser.open(url + "?preview")
        self.flash_status(f"Opened {doc.name} in your browser. It reloads when you save.", 5)

    # ------------------------------------------------------- accessibility
    def announce(self, text):
        """Say it aloud, if Read Aloud is on."""
        if getattr(self, "read_aloud_var", None) is not None and self.read_aloud_var.get():
            self.speaker.say(text)

    def speak_tree_item(self, tree):
        """Read the highlighted item of a list (Explorer, Outline, ...) as you arrow through it."""
        if self.root.focus_get() is not tree:
            return
        iid = tree.focus() or (tree.selection() or [None])[0]
        if not iid:
            return
        words = " ".join(str(x) for x in [tree.item(iid, "text")] + list(tree.item(iid, "values")) if x)
        if tree.get_children(iid):
            words += ", open" if tree.item(iid, "open") else ", closed"
        self.announce(words)

    def set_read_aloud(self):
        on = self.read_aloud_var.get()
        if on and not self.speaker.available():
            self.read_aloud_var.set(False)
            messagebox.showinfo(APP_NAME, "Read Aloud needs the computer's speech voice. On "
                                "Ubuntu, install it with:\n\nsudo apt install speech-dispatcher",
                                parent=self.root)
            return
        self.config["read_aloud"] = on
        self.save_config()
        if on:
            self.speaker.say("Read aloud is on. Press F1 for keyboard help.")
        else:
            self.speaker.stop()

    def toggle_read_aloud(self):
        self.read_aloud_var.set(not self.read_aloud_var.get())
        self.set_read_aloud()
        if not self.read_aloud_var.get():
            self.speaker.say("Read aloud is off.")

    def _speak_now(self, text):
        """Commands like Read Current Line speak even when Read Aloud is off."""
        if not self.speaker.available():
            self.flash_status("Speech isn't available on this computer "
                              "(Ubuntu: sudo apt install speech-dispatcher).", 6)
            return
        self.speaker.say(text)

    def read_current_line(self):
        if self.md_preview_shown() and self.root.focus_get() is self.md_preview.text:
            self._speak_now("Preview: " + (self.md_preview.current_line_text().strip()
                                           or "blank"))
            return
        if not self.doc:
            return
        t = self.doc.text
        n = int(t.index("insert").split(".")[0])
        text = t.get(f"{n}.0", f"{n}.0 lineend")
        indent = len(text) - len(text.lstrip(" "))
        words = f"Line {n}. " + (f"Indented {indent}. " if indent else "")
        words += text.strip() or "blank"
        problem = self.doc.error_lines.get(n) or self.doc.warning_lines.get(n)
        if problem:
            kind = "Error" if n in self.doc.error_lines else "Warning"
            words += f". {kind}: {problem}"
        self._speak_now(words)

    def read_problems(self):
        errors, warns = self.problem_counts()
        parts = [f"{errors} error{'s' if errors != 1 else ''}, "
                 f"{warns} warning{'s' if warns != 1 else ''}."]
        if self.runtime_error:
            parts.append(f"The last run crashed: {self.runtime_error.get('type')}: "
                         f"{self.runtime_error.get('message')}.")
        if self.doc:
            for p in sorted(self.doc.problems, key=lambda p: (p["kind"] != "error", p["line"]))[:10]:
                parts.append(f"{p['kind'].capitalize()} on line {p['line']}: {p['message']}.")
        self._speak_now(" ".join(parts))

    def read_output(self):
        lines = [l for l in self.output.get("1.0", "end-1c").splitlines() if l.strip()]
        self._speak_now("Output: " + (". ".join(lines[-15:]) if lines else "empty"))

    def read_claude_reply(self):
        reply = getattr(self.claude, "last_reply_text", "") or ""
        self._speak_now(("Claude says: " + reply) if reply.strip() else "No reply from Claude yet.")

    def where_am_i(self):
        if not self.doc:
            self._speak_now("No file is open.")
            return
        line, col = self.doc.text.index("insert").split(".")
        errors, warns = self.problem_counts()
        area = self.area_name(self.root.focus_get())
        self._speak_now(f"{self.doc.name}, {LANG_NAMES[self.doc.lang]}, line {line}, column "
                        f"{int(col) + 1}. {errors} errors, {warns} warnings. "
                        f"{'Not saved. ' if self.doc.modified else ''}Focus: {area}.")

    def areas(self):
        """The main areas F6 moves between, in order: (name, widget)."""
        found = [("Editor", self.text if self.doc else None),
                 ("Explorer", self.explorer), ("Outline", self.outline)]
        course = getattr(self, "course", None)
        if course and course.tree.winfo_ismapped():
            found.append(("Course", course.tree))
        if self.config.get("show_panel", True):
            panel = {"output": ("Output panel", self.output),
                     "debugger": ("Debugger", self.debug_tv),
                     "git": ("Git", self.git.tree),
                     "terminal": ("Terminal", self.terminal.text),
                     "search": ("Search results", self.search.tree),
                     "tests": ("Tests", self.tests.tree),
                     "problems": ("Problems", self.problems.tree),
                     "packages": ("Packages", self.packages.tree)}.get(self.current_panel)
            if panel:
                found.append(panel)
        if self.md_preview_shown():
            found.insert(1, ("Markdown preview", self.md_preview.text))
        if self.config.get("show_claude", True) and self.claude.input.winfo_ismapped():
            found.append(("Claude message box", self.claude.input))
        return [(n, w) for n, w in found if w is not None and w.winfo_ismapped()]

    def area_name(self, widget):
        for name, w in self.areas():
            if widget is w:
                return name
        return a11y.describe(widget) or "a control"

    def cycle_area(self, step):
        """F6 / Shift+F6: jump between the editor, sidebar, bottom panel and Claude."""
        areas = self.areas()
        if not areas:
            return
        now = self.root.focus_get()
        idx = next((i for i, (_, w) in enumerate(areas) if w is now), -1)
        name, widget = areas[(idx + step) % len(areas)]
        widget.focus_set()
        hint = ""
        if isinstance(widget, ttk.Treeview):
            kids = widget.get_children()
            if kids and not widget.focus():
                widget.focus(kids[0])
                widget.selection_set(kids[0])
            hint = " Up and Down to move, Enter to open."
        self.flash_status(f"Focus: {name}.{hint}", 3)

    def show_panel_focus(self, key):
        self.show_panel(key)
        widget = {"output": self.output, "debugger": self.debug_tv, "git": self.git.tree}[key]
        widget.focus_set()
        self.announce({"output": "Output panel", "debugger": "Debugger",
                       "git": "Git"}[key])

    def refresh_keyboard_access(self):
        """Clickable labels and buttons: reachable with Tab, pressed with Enter or Space,
        outlined when focused. Runs again now and then for controls added later."""
        t = THEMES[self.theme_name]
        a11y.make_keyboard_friendly(self.root, t["cursor"], UI_SCALE,
                                    on_focus=lambda w: self.announce(a11y.describe(w)))
        job = getattr(self, "_kbd_job", None)
        if job:
            self.root.after_cancel(job)
        self._kbd_job = self.root.after(3000, self.refresh_keyboard_access)

    def keyboard_help(self):
        text = ("Keyboard help\n\n"
                "F6 / Shift+F6: move between the editor, Explorer, Outline, Course, the "
                "bottom panel and the Claude message box\n"
                "Tab / Shift+Tab (outside the editor): move between buttons; Enter or Space "
                "presses one\n"
                "F10, or Alt + the underlined letter: open the menus\n"
                "Ctrl+Tab: next file tab\n"
                "F5 / Shift+F5: run / stop\n"
                "Ctrl+Shift+U: Output   Ctrl+Shift+M: Debugger   Ctrl+Shift+G: Git   "
                "Ctrl+`: Terminal\n"
                "Ctrl+L: Claude panel   Ctrl+B: sidebar   Ctrl+J: bottom panel\n"
                "Ctrl+Plus / Ctrl+Minus: bigger / smaller text   Ctrl+T: light/dark\n"
                "Ctrl+Shift+V (in a .md file): Markdown Preview; F6 moves into it\n"
                "Ctrl+F / Ctrl+H: find / replace (F3 next)   Ctrl+Shift+F: find in files\n"
                "Ctrl+Shift+[ / ]: fold / unfold   Ctrl+\\: split editor\n"
                "Ctrl+Shift+Up/Down or Ctrl+D: more cursors (Escape: back to one)\n"
                "Python: Ctrl+Shift+Space suggestions   Ctrl+K help for a name\n"
                "F12 go to definition (Alt+Left back)   F2 rename everywhere\n"
                "Ctrl+Shift+P: Command Palette (every command, searchable)\n"
                "Ctrl+I (or right-click): Insert common code (print, function, loop…)\n"
                "Ctrl+Shift+T: run your tests (TESTS tab)\n"
                "Debugger: F9 breakpoint   F11 step through from the start   F8 pause\n"
                "  paused: F5 continue  F10 step over  F11 step into  Shift+F11 step out\n\n"
                "Read aloud (View > Accessibility):\n"
                "Ctrl+Alt+A: read aloud on/off (then moving between lines reads each line)\n"
                "Ctrl+Alt+R: read this line   Ctrl+Alt+E: read problems\n"
                "Ctrl+Alt+O: read output   Ctrl+Alt+C: read Claude's last reply\n"
                "Ctrl+Alt+W: where am I?   Ctrl+Alt+X: stop speaking")
        if self.read_aloud_var.get():
            self.speaker.say(text.replace("\n", ". "))
        messagebox.showinfo(APP_NAME, text, parent=self.root)

    def clear_panel(self):
        """The bottom panel's Clear button: clears whichever tab is showing."""
        if self.current_panel == "terminal":
            self.terminal.clear()
        else:
            self.clear_output()

    def toggle_terminal(self):
        """Ctrl+` (like VS Code): open the terminal, or go back to the code."""
        if self.current_panel == "terminal" and self.root.focus_get() == self.terminal.text:
            self.text.focus_set()
        else:
            self.show_panel("terminal")

    def clear_output(self):
        self.output.configure(state="normal")
        self.output.delete("1.0", "end")
        self.output.mark_set("out_end", "1.0")
        self.output.mark_gravity("out_end", "left")
        if not self._input_open:
            self.output.configure(state="disabled")

    # ------------------------------------------------- typing answers into a program
    def start_input(self):
        """While a program runs, you can type into the Output panel; Enter sends the line."""
        self._input_open = True
        self.output.configure(state="normal")

    def end_input(self):
        self._input_open = False
        if "waiting for you" in getattr(self, "_flash_text", ""):
            self._flash_until = 0
        self.output.tag_remove("input_waiting", "1.0", "end")
        self.output.configure(state="disabled", cursor="")
        if self.root.focus_get() is self.output and self.doc:
            self.text.focus_set()

    def wants_input(self):
        """The program called input(): jump to the Output panel so you can answer."""
        if not self.is_running():
            return
        self.show_panel("output")
        o = self.output
        o.configure(state="normal")
        o.mark_set("insert", "end-1c")
        o.see("end")
        o.focus_set()
        self.flash_status("⌨  Your program is waiting for you: type your answer "
                          "in the Output panel and press Enter.", 3600)

    def _input_key(self, e):
        """Keys pressed in the Output panel: only the answer at the end can be edited."""
        o = self.output
        if not self._input_open:
            return None   # read-only (copying with Ctrl+C still works)
        ctrl = e.state & 0x4
        if e.keysym in ("Return", "KP_Enter"):
            answer = o.get("out_end", "end-1c")
            o.tag_add("input", "out_end", "end-1c")
            o.insert("end-1c", "\n")
            o.mark_set("out_end", "end-1c")
            o.see("end")
            try:
                self.proc.stdin.write((answer + "\n").encode("utf-8"))
                self.proc.stdin.flush()
            except (OSError, ValueError, AttributeError):
                pass
            self.flash_status("Sent: " + (answer if len(answer) < 60 else answer[:57] + "…"), 3)
            return "break"
        if ctrl and e.keysym.lower() in ("c", "a"):
            return None
        if e.keysym in ("BackSpace",):
            if o.tag_ranges("sel") and o.compare("sel.first", ">=", "out_end"):
                return None
            if o.compare("insert", "<=", "out_end"):
                return "break"
            return None
        if e.keysym in ("Left", "Right", "Up", "Down", "Home", "End", "Prior", "Next",
                        "Shift_L", "Shift_R", "Control_L", "Control_R"):
            return None
        if e.char or e.keysym == "Delete" or (ctrl and e.keysym.lower() in ("v", "x")):
            if o.compare("insert", "<", "out_end"):
                o.tag_remove("sel", "1.0", "end")
                o.mark_set("insert", "end-1c")
            if e.keysym == "Delete" and o.compare("insert", ">=", "end-1c"):
                return "break"
        return None

    def on_output_link(self, e):
        idx = self.output.index(f"@{e.x},{e.y}")
        line = self.output.get(f"{idx} linestart", f"{idx} lineend")
        col = int(idx.split(".")[1])
        for m in LINK_RE.finditer(line):
            if m.start() <= col <= m.end():
                self.goto(m.group(1) or m.group(3), int(m.group(2) or m.group(4)))
                return

    def page_for(self, doc):
        """The web page to open for this file: itself if HTML, else index.html nearby."""
        if doc.lang == "html" and doc.path:
            return doc.path
        folder = os.path.dirname(doc.path) if doc.path else self.project_dir
        for base in filter(None, (folder, self.project_dir)):
            index = os.path.join(base, "index.html")
            if os.path.isfile(index):
                return index
            pages = sorted(glob.glob(os.path.join(base, "*.html")))
            if pages:
                return pages[0]
        return None

    def open_in_browser(self):
        doc = self.doc
        if doc.modified or not doc.path:
            if not self.save(doc):
                return
        for d in self.docs:  # the page may use other open files (CSS, JS)
            if d.modified and d.path:
                self.save(d)
        self.switch_to(doc)
        page = self.page_for(doc)
        if not page:
            messagebox.showinfo(APP_NAME, "There's no web page (.html file) to open yet.\n\n"
                                "Make one with File > New Website… or File > New from "
                                "Template > Web Page.", parent=self.root)
            return
        self.show_panel("output")
        root = os.path.dirname(page)
        if self.project_dir and os.path.realpath(page).startswith(
                os.path.realpath(self.project_dir) + os.sep):
            root = self.project_dir
        try:
            url = self.preview.url_for(page, root)
        except OSError:
            url = None
        if url:
            webbrowser.open(url)
            self.write_output(f"🌐 Opened {os.path.basename(page)} in your web browser with "
                              f"live preview: every time you save, the page reloads by "
                              f"itself.\n   ({url})\n")
        else:
            webbrowser.open(Path(page).as_uri())
            self.write_output(f"🌐 Opened {os.path.basename(page)} in your web browser. After "
                              f"you change something, save and press F5 in the browser to "
                              f"refresh.\n")

    # a browser's stack line: "at fn (http://127.0.0.1:1234/app.js:12:5)" (Chrome, Edge)
    # or "fn@http://127.0.0.1:1234/app.js:12:5" (Firefox, Safari)
    BROWSER_FRAME = re.compile(r"(?:^\s*at\s+(?:(.{0,200}?)\s+\()?|^(.{0,200}?)@)"
                               r"(https?://[^\s()]{1,500}?):(\d{1,9}):(\d{1,9})\)?\s*$")

    def on_browser_report(self, msg):
        """An error or console message from a page in the live preview (livepreview.py).
        Everything in it comes from the page, so it's checked and shown as plain text."""
        def text(key, limit):
            v = msg.get(key)
            return debugpanel.shown(v)[:limit] if isinstance(v, (str, int, float)) else ""
        kind = msg.get("kind")
        message = text("message", 2000)
        page = self.preview.file_for(msg.get("page"))
        where = os.path.basename(page) if page else "the page"
        if kind == "console":
            level = msg.get("level") if msg.get("level") in ("log", "info", "warn",
                                                              "error") else "log"
            tag = "err" if level == "error" else None
            self.write_output(f"🌐 console.{level}: {message}\n", tag)
            return
        if kind == "load":
            self.write_output(f"🌐 {where}: {message} (a file it uses is missing, or the "
                              f"address is wrong)\n", "err")
            return
        if kind != "error":
            return
        typ = text("type", 80) or "Error"
        # browsers start the message with "Uncaught TypeError: ": the type is shown already
        message = re.sub(r"^(?:Uncaught\s+)?(?:" + re.escape(typ) + r"):\s*", "", message)
        frames = []
        lines = str(msg.get("stack") or "")[:20000].split("\n")
        for m in (self.BROWSER_FRAME.search(x) for x in lines[:60] if len(x) <= 600):
            if not m:
                continue
            path = self.preview.file_for(m.group(3))
            if path:
                line = int(m.group(4))
                frames.append({"file": path, "line": line,
                               "func": (m.group(1) or m.group(2) or "").strip()[:80]
                               or "<page>",
                               "code": linecache.getline(path, line).strip()[:200],
                               "locals": {}})
            if len(frames) >= 30:
                break
        if not frames:
            path = self.preview.file_for(msg.get("url"))
            line = msg.get("line")
            if path and isinstance(line, int) and not isinstance(line, bool) and line > 0:
                frames.append({"file": path, "line": line, "func": "<page>",
                               "code": linecache.getline(path, line).strip()[:200],
                               "locals": {}})
        frames.reverse()             # outermost first, like Python's
        top = frames[-1] if frames else None
        at = f"  ({os.path.basename(top['file'])}, line {top['line']})" if top else ""
        self.write_output(f"🌐 Error in {where}: {typ}: {message}{at}\n", "err")
        self.announce(f"The web page had an error: {typ}: {message}")
        if not top:
            return
        self.runtime_error = {"type": typ, "message": message, "frames": frames,
                              "browser": True}
        doc = next((d for d in self.docs if d.path and os.path.realpath(d.path) ==
                    os.path.realpath(top["file"])), None)
        if doc:                      # marked, without moving your cursor
            doc.runtime_lines = {int(top["line"]): f"{typ}: {message}"}
            self.apply_marks(doc)
            doc.minimap.redraw()
        self.refresh_debugger(force=True)

    def run(self, step=False):
        """F5. With breakpoints in a Python file it runs under the debugger; step=True
        (F11) pauses at the first line."""
        if self.debug.paused():
            self.debug.cont()
            return
        if self.proc and self.proc.poll() is None:
            self.write_output("A program is already running. Stop it first (Shift+F5).\n", "err")
            return
        doc = self.doc
        lang = doc.lang
        if lang in ("html", "css") or (lang == "javascript" and not NODE):
            if lang == "javascript" and not self.page_for(doc):
                self.offer_node_install(asked_by_user=True)
                return
            self.open_in_browser()
            return
        if lang == "markdown":
            self.toggle_md_preview(True)
            return
        if lang not in ("python", "javascript"):
            messagebox.showinfo(APP_NAME, f"{LANG_NAMES[lang]} files can't be run. Run works "
                                "for Python, JavaScript, web pages and Markdown (preview).",
                                parent=self.root)
            return
        if not doc.path or doc.modified:
            if not self.save(doc):
                return
        self.clear_output()
        self.runtime_error = None
        for d in self.docs:
            if d.runtime_lines:
                d.runtime_lines = {}
                self.apply_marks(d)
                d.minimap.redraw()
        self.refresh_debugger()
        self.show_panel("output")
        self.run_count = getattr(self, "run_count", 0) + 1
        self.run_started = time.monotonic()
        self.write_output(f"▶ Run {self.run_count}: {doc.name}   "
                          f"(started {time.strftime('%-I:%M:%S %p')})\n\n")
        self.fire("run", doc.path)
        fd, self._report = tempfile.mkstemp(prefix="pyeditor-", suffix=".json")
        os.close(fd)
        env = dict(os.environ, PYEDITOR_REPORT=self._report, PYTHONUNBUFFERED="1")
        for k in ("PYEDITOR_DEBUG", "PYEDITOR_APPDIR"):
            env.pop(k, None)
        self._stderr_lines = []
        cmd = ([NODE, doc.path] if lang == "javascript"
               else [self.project_python(), "-u", "-c", RUNNER, doc.path])
        debug = self.debug.wants_debug(doc, step)
        if not debugpanel.SUPPORTED and lang == "python" and self.debug.bps.all():
            self.write_output("(Breakpoints are ignored: the debugger isn't available on "
                              "Windows yet.)\n\n", "err")
        popen_kw, started = {}, None
        if debug:
            popen_kw, extra, started = self.debug.prepare()
            env.update(extra, PYEDITOR_APPDIR=APP_DIR)
        try:
            self.proc = subprocess.Popen(
                cmd,
                cwd=os.path.dirname(doc.path), env=env, stdout=subprocess.PIPE,
                stderr=subprocess.PIPE, stdin=subprocess.PIPE, bufsize=0, **popen_kw)
        except OSError as ex:
            if started:
                started(None, doc, step)
            self.write_output(f"Could not start Python: {ex}\n", "err")
            return
        if started:
            started(self.proc, doc, step)
        pumps = [threading.Thread(target=self._pump, args=(s, tag), daemon=True)
                 for s, tag in ((self.proc.stdout, None), (self.proc.stderr, "err"))]
        for p in pumps:
            p.start()
        self.start_input()
        self.update_stop_buttons()
        threading.Thread(target=self._wait, args=(self.proc, pumps, self._report, lang),
                         daemon=True).start()

    def _pump(self, stream, tag):
        """Pass the program's output to the panel as it arrives: in chunks, not lines,
        so a prompt like "Name? " shows up before the program waits for the answer."""
        import codecs
        decoder = codecs.getincrementaldecoder("utf-8")("replace")
        carry = ""
        fd = stream.fileno()
        while True:
            try:
                data = os.read(fd, 65536)
            except OSError:
                data = b""
            text = carry + decoder.decode(data, final=not data)
            carry = ""
            if data and tag is None:
                # hold back what might be the start of a split-up input signal
                for n in range(len(INPUT_SIGNAL) - 1, 0, -1):
                    if text.endswith(INPUT_SIGNAL[:n]):
                        text, carry = text[:-n], text[-n:]
                        break
            if text:
                if tag == "err":
                    self._stderr_lines.append(text)
                waiting = tag is None and INPUT_SIGNAL in text
                if waiting:
                    text = text.replace(INPUT_SIGNAL, "")
                self._queue.put((self.write_output, (text, tag)))
                if waiting:
                    self._queue.put((self.wants_input, ()))
            if not data:
                break

    def _wait(self, proc, pumps, report, lang="python"):
        code = proc.wait()
        for p in pumps:
            p.join(timeout=2)
        data = None
        if lang == "javascript" and code != 0:
            data = parse_node_error("".join(self._stderr_lines))
        try:
            if data is None and os.path.getsize(report):
                with open(report, encoding="utf-8") as f:
                    data = json.load(f)
        except (OSError, ValueError):
            pass
        finally:
            try:
                os.unlink(report)
            except OSError:
                pass
        self._queue.put((self.on_run_finished, (code, data)))

    def _input_paste(self):
        o = self.output
        if not self._input_open:
            return "break"
        try:
            clip = self.root.clipboard_get()
        except tk.TclError:
            return "break"
        if o.compare("insert", "<", "out_end"):
            o.mark_set("insert", "end-1c")
        o.insert("insert", clip.split("\n")[0])
        return "break"

    def on_run_finished(self, code, data):
        self.debug.end()
        self.end_input()
        took = time.monotonic() - getattr(self, "run_started", time.monotonic())
        took = f"{took:.2f} seconds" if took < 10 else f"{took:.0f} seconds"
        if getattr(self, "_stopped", False):
            self._stopped = False
            self.write_output(f"\n■ Stopped after {took}\n", "err")
        else:
            self.write_output(f"\n— Run {getattr(self, 'run_count', 1)} finished in {took} "
                              f"(exit code {code}) —\n", None if code == 0 else "err")
        self.update_stop_buttons()
        if data:
            self.announce(f"The program crashed: {data.get('type')}: {data.get('message')}. "
                          "Press Control Alt E to hear where.")
        elif not getattr(self, "_announced_stop", False):
            self.announce("Run finished." if code == 0 else f"Run finished with exit code {code}.")
        self._announced_stop = False
        if not data:
            return
        self.runtime_error = data
        target = self.pick_user_frame(data["frames"])
        if target:
            doc = self.open_file(target["file"])
            if doc:
                doc.runtime_lines = {int(target["line"]): f"{data['type']}: {data['message']}"}
                self.apply_marks(doc)
                self.goto_line(int(target["line"]))
                doc.minimap.redraw()
        self.refresh_debugger()
        self.show_panel("debugger")
        first = self.debug_tv.get_children()
        if first:
            self.debug_tv.selection_set(first[0])
            self.debug_tv.focus(first[0])
        missing = self.missing_module(data)
        if missing:
            self.root.after(50, lambda: self.packages.offer(missing))

    @staticmethod
    def missing_module(data):
        """The module a crash says isn't installed ("No module named 'pygame'"), if the
        Packages tab could install it."""
        if not data or data.get("type") != "ModuleNotFoundError":
            return None
        m = re.match(r"No module named '([A-Za-z_][\w.]{0,99})'$", str(data.get("message", "")))
        if not m:
            return None
        top = m.group(1).split(".")[0]
        if top in getattr(sys, "stdlib_module_names", ()) and top not in packagepanel.NOT_FROM_PIP:
            return None
        return m.group(1)

    def project_python(self):
        """The Python that Run, Tests and the debugger use: the package space of the
        current project (its .venv), or the shared one for loose files, once PyEditor (or
        you) has made it; until then PyEditor's own Python."""
        return packagepanel.python_for(packagepanel.project_root(self))

    def terminal_env(self, env):
        """The TERMINAL tab uses the same package space (like `source .venv/bin/activate`).
        Not in the Flatpak: its shell runs outside, where the sandbox's Python isn't."""
        if packagepanel.IN_FLATPAK:
            return env, None
        venv = packagepanel.env_for(packagepanel.project_root(self))
        # only spaces PyEditor made or you OK'd: a downloaded project's .venv/bin could
        # hold its own `git` or `ls`
        if not packagepanel.is_env(venv) or not packagepanel.trusted(venv):
            return env, None
        return packagepanel.activate(venv, env), venv

    def stop(self):
        if self.proc and self.proc.poll() is None:
            self._stopped = True
            if self.debug.active():
                self.debug.session.close()
            try:
                self.proc.stdin.close()
            except (OSError, AttributeError):
                pass
            self.proc.terminate()
            proc = self.proc
            # a program that ignores the polite request gets stopped for real
            self.root.after(1500, lambda: proc.poll() is None and proc.kill())
        else:
            self.show_panel("output")
            self.write_output("\nNothing is running: the program already finished. "
                              "(Stop is for programs that keep going, like loops "
                              "or windows.)\n")

    def debug_step(self, kind):
        """F10 / F11 / Shift+F11. F11 with nothing running starts stepping from the top."""
        if self.debug.paused():
            {"over": self.debug.step_over, "into": self.debug.step_into,
             "out": self.debug.step_out}[kind]()
            return True
        if kind == "into" and not self.is_running() and self.doc and self.doc.lang == "python":
            if not debugpanel.SUPPORTED:
                self.flash_status("Stepping through code isn't available on Windows yet.", 5)
                return True
            self.run(step=True)
            return True
        if self.debug.active():
            self.flash_status("The program is running; it pauses at the next breakpoint.", 3)
            return True
        return False

    def style_menu(self, m, t=None):
        """Theme colors for a menu and the submenus inside it."""
        t = t or self._theme_cache or THEMES.get(self.theme_name)
        if not t:
            return
        m.configure(bg=t["gutter_bg"], fg=t["fg"], activebackground=t["select"],
                    activeforeground=t["fg"], selectcolor=t["fg"],
                    disabledforeground=t["gutter_fg"], bd=0)
        last = menu_last(m)
        for i in range(0 if last is None else last + 1):
            if m.type(i) == "cascade":
                try:
                    self.style_menu(m.nametowidget(m.entrycget(i, "menu")), t)
                except (tk.TclError, KeyError):
                    pass

    def insert_popup(self):
        """Ctrl+I: the Insert menu, at the cursor."""
        insertmenu.popup_at_cursor(self, self.m_popins)

    def popup_menu(self, m, x, y, entry=None):
        """Open a pop-up menu. Clicking anywhere else, pressing Esc or minimizing closes it.
        (On Linux the menu keeps hold of the mouse while open; letting go of it right away,
        as Windows code does, left menus stranded on screen.)"""
        self.close_popups()
        self._posted_menu = m
        try:
            if entry is None:
                m.tk_popup(x, y)
            else:
                m.tk_popup(x, y, entry)
        finally:
            if sys.platform in ("win32", "darwin"):    # there tk_popup waits until it closes
                m.grab_release()

    def close_popups(self, e=None):
        """Close menus, the suggestion list and hover help (e.g. when PyEditor is minimized)."""
        if e is not None and e.widget is not self.root:
            return
        m = getattr(self, "_posted_menu", None)
        if m is not None:
            self._posted_menu = None
            try:
                m.unpost()
                for child in m.winfo_children():
                    child.unpost()
                m.grab_release()
            except tk.TclError:
                pass
        intel = getattr(self, "intel", None)
        if intel is not None:
            intel.hide()
            intel.hide_tip()

    def context_menu(self, e, t):
        """Right-click in the editor: Insert, and the usual Cut / Copy / Paste."""
        m = self.m_context
        try:
            m.delete(0, "end")
        except tk.TclError:          # an empty menu, on Python 3.10/3.11
            pass
        if not t.tag_ranges("sel"):
            t.mark_set("insert", f"@{e.x},{e.y}")
        if getattr(self, "m_ctx_ins", None) is None:
            self.m_ctx_ins = tk.Menu(m, tearoff=0)
        insertmenu.fill(self.m_ctx_ins, self)
        m.add_cascade(label="Insert", menu=self.m_ctx_ins)
        m.add_separator()
        m.add_command(label="Cut", accelerator="Ctrl+X",
                      command=lambda: t.event_generate("<<Cut>>"))
        m.add_command(label="Copy", accelerator="Ctrl+C",
                      command=lambda: t.event_generate("<<Copy>>"))
        m.add_command(label="Paste", accelerator="Ctrl+V",
                      command=lambda: t.event_generate("<<Paste>>"))
        m.add_command(label="Select All", accelerator="Ctrl+A", command=self.select_all)
        m.add_separator()
        m.add_command(label="Toggle Comment", accelerator="Ctrl+/", command=self.toggle_comment)
        if self.doc and self.doc.lang == "python":
            m.add_command(label="Go to Definition", accelerator="F12",
                          command=lambda: self.intel.go_to_definition())
            m.add_command(label="Rename Symbol…", accelerator="F2",
                          command=lambda: self.intel.rename())
            m.add_command(label="Toggle Breakpoint", accelerator="F9",
                          command=self.toggle_breakpoint)
        self.popup_menu(m, e.x_root, e.y_root)
        return "break"

    def run_tests(self):
        self.show_panel("tests")
        self.tests.run_all()

    def toggle_breakpoint(self):
        if self.doc:
            line = int(self.text.index("insert").split(".")[0])
            self.debug.bps.toggle(self.doc, line)

    def redraw_extra_gutters(self, doc):
        for g in getattr(doc, "extra_gutters", []):
            try:
                g.redraw()
            except tk.TclError:
                pass

    def is_running(self):
        return bool(self.proc and self.proc.poll() is None)

    def update_stop_buttons(self):
        """Stop is bright red while a program runs, and dimmed when there's nothing to stop."""
        t = THEMES[self.theme_name]
        running = self.is_running()
        fg = t["error"] if running else t["gutter_fg"]
        # the words change too, so the state doesn't depend on seeing red
        self.stop_btn.configure(fg=fg, activeforeground=fg,
                                text="■  Stop (running)" if running else "■  Stop")
        self.tab_stop.configure(fg=fg)
        self.update_pause_button()

    def update_pause_button(self):
        """Pause is lit while a Python program runs and isn't paused yet."""
        btn = getattr(self, "pause_btn", None)
        if btn is None:
            return
        t = THEMES[self.theme_name]
        can = self.debug.active() and not self.debug.paused()
        fg = t["number"] if can else t["gutter_fg"]
        btn.configure(fg=fg, activeforeground=fg)

    # ------------------------------------------------------------- themes
    def ensure_user_dirs(self):
        """Create the themes/extensions folders; the first time, copy in the examples."""
        seen = set(self.config.get("seen_examples", []))
        for sub in ("themes", "extensions", "templates", "snippets"):
            dest = os.path.join(CONFIG_DIR, sub)
            os.makedirs(dest, exist_ok=True)
            for f in glob.glob(os.path.join(APP_DIR, "examples", sub, "*")):
                key = f"{sub}/{os.path.basename(f)}"
                if key in seen:
                    continue  # offered before; if you deleted it, it stays deleted
                target = os.path.join(dest, os.path.basename(f))
                if not os.path.exists(target):
                    shutil.copy(f, target)
                seen.add(key)
        self.config["seen_examples"] = sorted(seen)
        for src_name, dest_name in THEME_HELP_FILES.items():
            src, dest = os.path.join(APP_DIR, src_name), os.path.join(THEMES_DIR, dest_name)
            if os.path.exists(src) and not os.path.exists(dest):
                shutil.copy(src, dest)

    def make_theme(self, data, label):
        mode = data.get("mode") or "dark"
        if mode not in ("light", "dark"):
            raise ValueError('"mode" must be "light" or "dark"')
        theme = dict(BUILTIN_THEMES.get(data.get("base")) or BUILTIN_THEMES[DEFAULT_THEME[mode]])
        colors = data.get("colors", {})
        if not isinstance(colors, dict):
            raise ValueError('"colors" must be a list of "name": "#color" pairs in { }')
        for key, value in colors.items():
            if key not in COLOR_KEYS:
                self.write_output(f"Theme {label}: unknown color name \"{key}\" (ignored). "
                                  f"Valid names: {', '.join(COLOR_KEYS)}\n", "err")
                continue
            self.root.winfo_rgb(value)  # raises if it isn't a real color
            theme[key] = value
        theme["mode"] = mode
        return theme

    def load_user_themes(self):
        self.file_themes = {}
        for f in sorted(glob.glob(os.path.join(THEMES_DIR, "*.json"))):
            label = os.path.basename(f)
            if label.startswith("_"):  # e.g. _TEMPLATE.json
                continue
            try:
                with open(f, encoding="utf-8") as fh:
                    data = json.load(fh)
                name = data.get("name") or os.path.splitext(label)[0]
                self.file_themes[name] = self.make_theme(data, label)
            except Exception as ex:
                self.write_output(f"Theme {label} could not be loaded: {ex}\n", "err")

    def refresh_themes(self):
        THEMES.clear()
        THEMES.update(BUILTIN_THEMES)
        THEMES.update(self.file_themes)
        THEMES.update(self.ext_themes)
        if self.theme_name not in THEMES:
            self.theme_name = DEFAULT_THEME.get(self.theme_name, DEFAULT_THEME["dark"])
        self.theme_var.set(self.theme_name)
        self.build_theme_menu()
        self.apply_theme()
        self.after_cursor_move()

    def reload_themes(self):
        self.load_user_themes()
        self.refresh_themes()

    def build_theme_menu(self):
        m = self.m_theme
        try:
            m.delete(0, "end")
        except tk.TclError:          # an empty menu, on Python 3.10/3.11
            pass
        groups = [("Built-in", BUILTIN_THEMES), ("Your themes", self.file_themes),
                  ("From extensions", self.ext_themes)]
        for title, table in groups:
            if not table:
                continue
            if menu_last(m) is not None:
                m.add_separator()
            m.add_command(label=title, state="disabled")
            for mode in ("light", "dark"):
                for name in sorted(n for n, th in table.items() if th["mode"] == mode):
                    m.add_radiobutton(label="  " + name, variable=self.theme_var, value=name,
                                      command=lambda n=name: self.set_theme(n))
        m.add_separator()
        m.add_command(label="Add Theme from File…", command=self.add_theme_from_file)
        m.add_command(label="Use This File as a Theme", command=self.use_open_file_as_theme)
        m.add_command(label="Save Current Theme as New…", command=self.save_theme_copy)
        m.add_command(label="Reload Themes", command=self.reload_themes)
        m.add_command(label="Open Themes Folder", command=lambda: self.open_folder(THEMES_DIR))
        m.add_command(label="How to Make Themes",
                      command=lambda: self.open_folder(THEME_GUIDE_PATH))

    THEME_FILE_LIMIT = 256 * 1024       # a theme is under 2 KB; anything this big isn't one

    def add_theme_from_file(self, path=None):
        """Theme > Add Theme from File…: check a theme .json, save a clean copy in the themes
        folder and switch to it."""
        if path is None:
            here = self.doc.path if self.doc and self.doc.path else None
            path = choose_path(self.root, "open", title="Add a Theme",
                               filetypes=[("Theme files", "*.json"), ("All files", "*")],
                               initialdir=os.path.dirname(here) if here else
                               self.config.get("last_theme_dir") or self.config.get("last_dir"))
        if not path:
            return None
        name = os.path.basename(path)
        try:
            data = self.read_theme_file(path)
            theme_name = self.clean_theme_name(data.get("name"), path)
            self.make_theme(data, name)            # checks the mode and every color
        except (OSError, ValueError, tk.TclError) as ex:
            messagebox.showerror(APP_NAME, f"{name} can't be used as a theme:\n\n{ex}\n\n"
                                 "Theme > How to Make Themes shows what a theme file looks like.",
                                 parent=self.root)
            return None
        self.config["last_theme_dir"] = os.path.dirname(os.path.abspath(path))
        if theme_name in BUILTIN_THEMES:         # never replace a built-in theme
            theme_name += " (yours)"
        clean = {"name": theme_name, "mode": data.get("mode") or "dark"}
        if isinstance(data.get("base"), str) and data["base"] in BUILTIN_THEMES:
            clean["base"] = data["base"]
        if isinstance(data.get("about"), str):
            clean["about"] = self.clean_theme_name(data["about"], path, limit=500)
        clean["colors"] = {k: v for k, v in data["colors"].items() if k in COLOR_KEYS}
        fname = re.sub(r"[^\w\- ()]+", "", theme_name).strip(" .") or "theme"
        os.makedirs(THEMES_DIR, exist_ok=True)
        dest = os.path.join(THEMES_DIR, fname + ".json")
        if os.path.realpath(os.path.dirname(dest)) != os.path.realpath(THEMES_DIR):
            return None                          # can't happen after the cleaning; just in case
        text = json.dumps(clean, indent=2, ensure_ascii=False) + "\n"
        if os.path.exists(dest):
            try:
                with open(dest, encoding="utf-8") as f:
                    same = f.read() == text
            except OSError:
                same = False
            if not same and not messagebox.askyesno(
                    APP_NAME, f"You already have a theme saved as {fname}.json. Replace it with "
                    f"the one from {name}?", parent=self.root):
                return None
        tmp = dest + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(text)
        os.replace(tmp, dest)
        self.reload_themes()
        if theme_name in THEMES:
            self.set_theme(theme_name)
            self.flash_status(f"✓ Added the theme {theme_name} and switched to it. It's in "
                              "Theme > Your themes from now on.", 6)
        return theme_name

    def use_open_file_as_theme(self):
        """Theme > Use This File as a Theme: the .json open in the editor (saved first)."""
        doc = self.doc
        if not doc or not doc.path or not doc.path.lower().endswith(".json"):
            messagebox.showinfo(APP_NAME, "Open a theme's .json file first (or use Theme > Add "
                                "Theme from File…).", parent=self.root)
            return None
        if doc.modified and not self.save(doc):
            return None
        return self.add_theme_from_file(doc.path)

    def read_theme_file(self, path):
        """The theme file's contents, or ValueError saying what's wrong with it."""
        if os.path.isdir(path):
            raise ValueError("That's a folder, not a file.")
        if os.path.getsize(path) > self.THEME_FILE_LIMIT:
            raise ValueError("It's far too big to be a theme file.")
        try:
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
        except UnicodeDecodeError:
            raise ValueError("It isn't a text file.") from None
        except json.JSONDecodeError as ex:
            raise ValueError(f"It isn't valid JSON (line {ex.lineno}: {ex.msg}).") from None
        if not isinstance(data, dict) or not isinstance(data.get("colors"), dict):
            raise ValueError('It has no "colors" section, so it isn\'t a theme file.')
        if not data["colors"]:
            raise ValueError('Its "colors" section is empty.')
        bad = [k for k, v in data["colors"].items() if not isinstance(v, str)]
        if bad:
            raise ValueError(f'"{bad[0]}" must be a color like "#1e1e1e".')
        return data

    @staticmethod
    def clean_theme_name(value, path, limit=60):
        """A theme name safe to show in menus: no control or text-direction characters."""
        if not isinstance(value, str) or not value.strip():
            value = os.path.splitext(os.path.basename(path))[0]
        value = "".join(ch for ch in value if not unicodedata.category(ch).startswith("C"))
        value = " ".join(value.split())[:limit].strip()
        return value or "My Theme"

    def save_theme_copy(self):
        name = simpledialog.askstring(APP_NAME, "Name for your new theme:",
                                      initialvalue=f"My {self.theme_name}", parent=self.root)
        if not name or not name.strip():
            return
        name = name.strip()
        t = THEMES[self.theme_name]
        data = {"name": name, "mode": t["mode"], "colors": {k: t[k] for k in COLOR_KEYS}}
        fname = re.sub(r"[^\w\- ()]+", "", name).strip() or "theme"
        path = os.path.join(THEMES_DIR, fname + ".json")
        if os.path.exists(path) and not messagebox.askyesno(
                APP_NAME, f"{fname}.json already exists. Replace it?"):
            return
        os.makedirs(THEMES_DIR, exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
        self.reload_themes()
        self.set_theme(name)
        if messagebox.askyesno(APP_NAME, f"Saved as {path}\n\nOpen it now to change the colors?\n"
                               "(After saving your changes, choose Theme > Reload Themes.)"):
            self.open_file(path)

    def open_folder(self, path):
        """Open a folder (or file) with the system's default app."""
        if not os.path.splitext(path)[1]:
            os.makedirs(path, exist_ok=True)
        try:
            if sys.platform == "win32":
                os.startfile(path)                      # File Explorer
            elif sys.platform == "darwin":
                subprocess.Popen(["open", path])        # Finder
            else:
                subprocess.Popen(["xdg-open", path])    # Linux: Files
        except OSError:
            messagebox.showinfo(APP_NAME, f"The folder is:\n{path}")

    # ---------------------------------------------------------- templates
    def build_templates_menu(self):
        m = self.m_tmpl
        try:
            m.delete(0, "end")
        except tk.TclError:          # an empty menu, on Python 3.10/3.11
            pass
        files = sorted(glob.glob(os.path.join(TEMPLATES_DIR, "*.*")), key=str.lower)
        files = [f for f in files if not os.path.basename(f).startswith("_")
                 and os.path.splitext(f)[1].lower() in EXT_LANG]
        if not files:
            m.add_command(label="(no templates yet)", state="disabled")
        for f in files:
            stem, ext = os.path.splitext(os.path.basename(f))
            lang = EXT_LANG[ext.lower()]
            label = stem.replace("_", " ").title()
            if lang != "python":
                label += f"  ({LANG_NAMES[lang]})"
            m.add_command(label=label, command=lambda f=f: self.new_from_template(f))
        m.add_separator()
        m.add_command(label="Reload Templates", command=self.build_templates_menu)
        m.add_command(label="Open Templates Folder",
                      command=lambda: self.open_folder(TEMPLATES_DIR))

    def get_author(self):
        if not self.config.get("author"):
            self.set_author()
        return self.config.get("author", "")

    def set_author(self):
        try:
            import pwd
            default = pwd.getpwuid(os.getuid()).pw_gecos.split(",")[0]
        except Exception:
            default = ""
        name = simpledialog.askstring(
            APP_NAME, "Your name, for the Author line in templates:",
            initialvalue=self.config.get("author") or default or getpass.getuser(),
            parent=self.root)
        if name is not None:
            self.config["author"] = name.strip()
            self.save_config()

    def new_from_template(self, path):
        try:
            with open(path, encoding="utf-8") as f:
                body = f.read()
        except OSError as ex:
            messagebox.showerror(APP_NAME, f"Could not open template:\n{ex}")
            return
        title = "Untitled"
        lang = EXT_LANG.get(os.path.splitext(path)[1].lower(), "text")
        if "{{title}}" in body:
            what = "page" if lang in ("html", "css", "javascript") else "program"
            title = simpledialog.askstring(APP_NAME, f"What is this {what} called?",
                                           parent=self.root)
            if title is None:
                return
            title = title.strip() or "Untitled"
        body, cursor_at = self.fill_template(body, title)
        doc = self.doc if self.doc.is_blank() else self.new_doc()
        doc.lang_override = lang
        doc.text.insert("1.0", body)
        self.text.edit_reset()
        self.text.edit_modified(True)  # unsaved, so Save asks for a file name
        self.text.mark_set("insert", f"1.0+{max(cursor_at, 0)}c")
        self.text.see("insert")
        self.text.focus_set()
        self.highlight()
        self.update_title()

    def fill_template(self, body, title):
        """Fill in {{title}}, {{author}}, {{date}}... Returns (text, cursor position)."""
        now = datetime.datetime.now()
        values = {
            "title": title,
            "author": self.get_author() if "{{author}}" in body else "",
            "date": now.strftime("%Y-%m-%d"),
            "year": str(now.year),
            "module": re.sub(r"\W+", "_", title.lower()).strip("_") or "program",
            "class": "".join(w.capitalize() for w in re.findall(r"\w+", title)) or "Program",
        }
        for key, value in values.items():
            body = body.replace("{{" + key + "}}", value)
        cursor_at = body.find("{{cursor}}")
        return body.replace("{{cursor}}", ""), cursor_at

    def new_website(self):
        """Make a folder with index.html, style.css and script.js, and open it."""
        name = simpledialog.askstring(APP_NAME, "What is your website called?",
                                      initialvalue="My Website", parent=self.root)
        if not name or not name.strip():
            return
        name = name.strip()
        parent = choose_path(self.root, "folder", title="Where should the website's folder go?",
                             initialdir=self.project_dir or os.path.expanduser("~"))
        if not parent:
            return
        folder = os.path.join(parent, re.sub(r"[^\w\- ]+", "", name).strip().replace(" ", "-")
                              .lower() or "website")
        if os.path.isdir(folder) and os.listdir(folder):
            messagebox.showerror(APP_NAME, f"{folder} already exists and isn't empty.")
            return
        os.makedirs(folder, exist_ok=True)
        files = (("index.html", "web_page.html"), ("style.css", "stylesheet.css"),
                 ("script.js", "script.js"))
        for out_name, template in files:
            src = os.path.join(TEMPLATES_DIR, template)
            if not os.path.isfile(src):
                src = os.path.join(APP_DIR, "examples", "templates", template)
            try:
                with open(src, encoding="utf-8") as f:
                    body = f.read()
            except OSError:
                body = ""
            body, _ = self.fill_template(body, name)
            with open(os.path.join(folder, out_name), "w", encoding="utf-8") as f:
                f.write(body)
        self.project_dir = folder
        self.config["project_dir"] = folder
        self.save_config()
        self.refresh_explorer()
        for out_name, _ in reversed(files):
            self.open_file(os.path.join(folder, out_name))
        self.show_panel("output")
        self.write_output(f"🌐 Made your website in {folder}\n   Press ▶ Run (F5) to open it "
                          f"in your browser.\n")

    # --------------------------------------------------------- extensions
    def fire(self, event, *args):
        for cb in list(self._ext_hooks.get(event, [])):
            cb(*args)

    def unload_extensions(self):
        for d in self.docs:
            for seq, fid in d.ext_bind_ids:
                try:
                    d.text.unbind(seq, fid)
                except tk.TclError:
                    pass
            d.ext_bind_ids = []
            for i in range(len(self._ext_rules)):
                d.text.tag_delete(f"ext{i}")
        for w in self._ext_widgets:
            self.buttons.remove(w)
            w.destroy()
        self._ext_items, self._ext_keymap, self._ext_widgets, self._ext_rules = {}, [], [], []
        self._ext_hooks = {e: [] for e in EVENTS}
        self.ext_themes = {}

    def load_extensions(self):
        self.unload_extensions()
        disabled = set(self.config.get("disabled_extensions", []))
        self.ext_names = []
        self._loading = True
        try:
            for f in sorted(glob.glob(os.path.join(EXT_DIR, "*.py"))):
                name = os.path.splitext(os.path.basename(f))[0]
                if name.startswith("_"):
                    continue
                self.ext_names.append(name)
                self._ext_items[name] = []
                if name in disabled:
                    continue
                if not self.extension_trusted(name, f):
                    disabled.add(name)
                    continue
                try:
                    spec = importlib.util.spec_from_file_location(f"pyeditor_ext_{name}", f)
                    module = importlib.util.module_from_spec(spec)
                    spec.loader.exec_module(module)
                    setup = getattr(module, "setup", None)
                    if not callable(setup):
                        raise RuntimeError("it has no setup(editor) function")
                    setup(ExtensionAPI(self, name))
                except Exception:
                    self.write_output(f"Extension '{name}' failed to load:\n"
                                      f"{traceback.format_exc()}\n", "err")
        finally:
            self._loading = False
        self.build_extensions_menu()
        self.refresh_themes()
        self.schedule_highlight()

    def extension_trusted(self, name, path):
        """Extensions are Python programs with all the access your user account has (your
        files, and even your Claude key). PyEditor runs one only after you say yes, and asks
        again whenever its file changes. Its own examples are trusted as they ship."""
        try:
            with open(path, "rb") as fh:
                data = fh.read()
        except OSError:
            return False
        digest = hashlib.sha256(data).hexdigest()
        bundled = os.path.join(APP_DIR, "examples", "extensions", os.path.basename(path))
        try:
            with open(bundled, "rb") as fh:
                if fh.read() == data:
                    return True
        except OSError:
            pass
        trusted = self.config.setdefault("trusted_extensions", {})
        if trusted.get(name) == digest:
            return True
        changed = name in trusted
        ok = messagebox.askyesno(
            APP_NAME,
            (f"The extension '{name}' has changed since you allowed it.\n\n" if changed else
             f"PyEditor found a new extension: '{name}'.\n\n")
            + "Extensions are programs that can do anything you can on this computer, "
            "including reading your files and your Claude sign-in. Only allow extensions "
            "you wrote yourself or got from someone you trust.\n\n"
            f"Run '{name}'?\n({path})",
            icon="warning", parent=self.root)
        if ok:
            trusted[name] = digest
        else:
            off = set(self.config.get("disabled_extensions", []))
            off.add(name)
            self.config["disabled_extensions"] = sorted(off)
            self.write_output(f"Extension '{name}' was not run. Turn it on any time from the "
                              "Extensions menu.\n")
        self.save_config()
        return ok

    def build_extensions_menu(self):
        m = self.m_ext
        try:
            m.delete(0, "end")
        except tk.TclError:          # an empty menu, on Python 3.10/3.11
            pass
        for sm in self._ext_submenus:
            self.menus.remove(sm)
            sm.destroy()
        self._ext_submenus, self._ext_vars = [], {}
        disabled = set(self.config.get("disabled_extensions", []))
        if not self.ext_names:
            m.add_command(label="(no extensions installed)", state="disabled")
        for name in self.ext_names:
            on = name not in disabled
            sm = tk.Menu(m, tearoff=0)
            self._ext_submenus.append(sm)
            self.menus.append(sm)
            items = self._ext_items.get(name, [])
            for label, cb, shortcut in items:
                sm.add_command(label=label, command=cb, accelerator=shortcut or "")
            if items:
                sm.add_separator()
            var = self._ext_vars[name] = tk.BooleanVar(value=on)
            sm.add_checkbutton(label="Enabled", variable=var,
                               command=lambda n=name: self.toggle_extension(n))
            title = name.replace("_", " ").title()
            m.add_cascade(label=title if on else f"{title} (off)", menu=sm)
        m.add_separator()
        m.add_command(label="New Extension…", command=self.new_extension)
        m.add_command(label="Reload Extensions", command=self.load_extensions)
        m.add_command(label="Open Extensions Folder", command=lambda: self.open_folder(EXT_DIR))
        m.add_command(label="How to Write Extensions & Themes",
                      command=lambda: self.open_folder(GUIDE_PATH))
        if THEMES.get(self.theme_name):
            self.apply_theme()

    def toggle_extension(self, name):
        disabled = set(self.config.get("disabled_extensions", []))
        disabled.symmetric_difference_update({name})
        self.config["disabled_extensions"] = sorted(disabled)
        self.save_config()
        self.load_extensions()

    def new_extension(self):
        title = simpledialog.askstring(APP_NAME, "Name for your new extension:",
                                       parent=self.root)
        if not title or not title.strip():
            return
        fname = re.sub(r"\W+", "_", title.strip().lower()).strip("_") or "my_extension"
        path = os.path.join(EXT_DIR, fname + ".py")
        if os.path.exists(path):
            messagebox.showerror(APP_NAME, f"{fname}.py already exists.")
            return
        os.makedirs(EXT_DIR, exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(EXTENSION_TEMPLATE.replace("NAME", title.strip()))
        self.load_extensions()
        self.open_file(path)

    # ------------------------------------------------------------- config
    def load_config(self):
        try:
            with open(CONFIG_PATH) as f:
                return json.load(f)
        except Exception:
            return {}

    def save_config(self):
        self.config.pop("geometry", None)
        self.config.update(theme=self.theme_name, font_size=self.font.cget("size"),
                           font_family=self.font.cget("family"))
        try:
            os.makedirs(os.path.dirname(CONFIG_PATH), exist_ok=True)
            # only you can read it: it lists your files, folders and breakpoints
            tmp = CONFIG_PATH + ".tmp"
            fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC |
                         getattr(os, "O_NOFOLLOW", 0), 0o600)
            with os.fdopen(fd, "w") as f:
                os.chmod(tmp, 0o600) if os.name != "nt" else None
                json.dump(self.config, f, indent=2)
            os.replace(tmp, CONFIG_PATH)
        except Exception:
            pass

    def quit(self):
        self.claude.before_close()   # saves the learning notes, so nothing is lost
        for d in list(self.docs):
            if not self.maybe_save_changes(d):
                return
        self.stop()
        self.config["open_files"] = [d.path for d in self.docs if d.path]
        self.config["current_file"] = self.doc.path if self.doc else None
        self.config["project_dir"] = self.project_dir
        try:
            if self.config.get("show_sidebar", True):
                self.config["sidebar_width"] = int(self.sidebar.winfo_width() / UI_SCALE)
            if self.config.get("show_panel", True):
                self.config["panel_height"] = int(self.bottom.winfo_height() / UI_SCALE)
            if self.config.get("show_claude", True):
                self.config["claude_width"] = int(self.claude.frame.winfo_width() / UI_SCALE)
            self.config["size"] = (f"{int(self.root.winfo_width() / UI_SCALE)}x"
                                   f"{int(self.root.winfo_height() / UI_SCALE)}")
        except tk.TclError:
            pass
        self.save_config()
        self.shutdown()

    def shutdown(self):
        """Stop timers and close the window."""
        if getattr(self, "instance", None):
            self.instance.stop()
        for job in (getattr(self, "_poll_job", None), self._analysis_job):
            if job:
                self.root.after_cancel(job)
        self.speaker.stop()         # don't keep talking after PyEditor closes
        for job in (getattr(self, "_recovery_job", None),):
            if job:
                self.root.after_cancel(job)
        self.recovery.forget_all_mine()   # closed normally: no crash copies needed
        job = getattr(self, "_kbd_job", None)
        if job:
            self.root.after_cancel(job)
        self.claude.shutdown()
        self.course.shutdown()
        self.preview.stop()
        self.terminal.stop()
        self.root.destroy()


EXTENSION_TEMPLATE = '''"""NAME - a PyEditor extension.

PyEditor runs setup(editor) when it starts. Use `editor` to add menu items,
keyboard shortcuts, toolbar buttons, color rules, themes and more.
The full list is in EXTENSIONS.md (Extensions > How to Write Extensions & Themes).

After changing this file, save it and choose Extensions > Reload Extensions.
"""


def setup(editor):
    def say_hello():
        line, column = editor.cursor()
        editor.message(f"Hello from NAME! Your cursor is on line {line}.")

    # Shows up under Extensions > NAME
    editor.add_menu_item("Say Hello", say_hello, shortcut="Ctrl+Shift+H")

    # More ideas:
    # editor.add_toolbar_button("Hello", say_hello)
    # editor.on("save", lambda path: editor.print("Saved", path))
    # editor.add_syntax_rule(r"\\bTODO\\b", "#ff5555", bold=True)
'''


# ---------------------------------------------------------------- splash screen
DESIGNER = "William McKeever"
SPLASH_MS = 1100  # how long the splash screen stays up (1.1 seconds)
ICON_PNG = os.path.join(APP_DIR, "data", "pyeditor.png")
ICON_DIR = os.path.join(APP_DIR, "data", "icons", "hicolor")


def splash_logo_path(light):
    """The logo for the splash: dark "Editor" text on light themes, white on dark ones,
    and the sharper double-size version on high-resolution screens."""
    name = "splash-logo" + ("-light" if light else "") + ("@2x" if UI_SCALE >= 1.5 else "")
    return os.path.join(APP_DIR, "data", name + ".png")


def set_window_icon(root):
    """Give the window (and the taskbar) the app icon, in several sizes."""
    icons = []
    for n in (16, 32, 48, 64, 128, 256):
        path = os.path.join(ICON_DIR, f"{n}x{n}", "apps", "pyeditor.png")
        try:
            icons.append(tk.PhotoImage(master=root, file=path))
        except tk.TclError:
            pass
    if not icons:
        try:
            icons = [tk.PhotoImage(master=root, file=ICON_PNG)]
        except tk.TclError:
            return
    root.iconphoto(True, *reversed(icons))
    root._icons = icons   # keep them alive
QUOTES = [
    "Every expert was once a beginner.",
    "Bugs aren't failures. They're clues.",
    "Every error message is a hint, not a verdict.",
    "Make it work, then make it better.",
    "Small steps every day add up to big programs.",
    "Confused? Good. That's what learning feels like.",
    "One line at a time. You've got this.",
    "Today's puzzle is tomorrow's skill.",
    "Great programmers aren't born. They're debugged.",
    "The best code is the code you keep improving.",
    "Stuck is just the step before \"I get it!\"",
    "Curiosity is your most powerful tool.",
]


def show_splash(root):
    """A small window with the name, designer and an encouraging quote, in the
    colors of the theme PyEditor will open with."""
    try:
        with open(CONFIG_PATH) as f:
            theme = json.load(f).get("theme")
    except Exception:
        theme = None
    t = THEMES.get(theme) or THEMES[DEFAULT_THEME["dark"]]
    set_window_icon(root)
    try:
        logo = tk.PhotoImage(master=root, file=splash_logo_path(t.get("mode") == "light"))
    except tk.TclError:
        logo = None
    w = px(560)
    h = (px(26) + logo.height() + px(170)) if logo else px(310)
    sp = tk.Toplevel(root)
    sp.overrideredirect(True)
    try:
        sp.attributes("-type", "splash")  # tells the window manager what this is (X11)
    except tk.TclError:
        pass
    x = (sp.winfo_screenwidth() - w) // 2
    y = (sp.winfo_screenheight() - h) // 3
    sp.geometry(f"{w}x{h}+{x}+{y}")
    c = tk.Canvas(sp, width=w, height=h, bg=t["bg"], highlightthickness=1,
                  highlightbackground=t["gutter_fg"], bd=0)
    c.pack(fill="both", expand=True)
    family = tkfont.nametofont("TkDefaultFont").cget("family")
    mono = next((f for f in ("JetBrains Mono", "Fira Code", "DejaVu Sans Mono", "Ubuntu Mono")
                 if f in tkfont.families()), "TkFixedFont")
    c.create_rectangle(0, 0, w, px(6), fill=t["defname"], width=0)
    if logo:
        c.create_image(w // 2, px(22), image=logo, anchor="n")   # the logo says "PyEditor"
        c.image = logo  # keep a reference so Tk doesn't drop the picture
        top = px(22) + logo.height() + px(6)
    else:
        c.create_text(w // 2, px(78), text="</>", fill=t["defname"], font=(mono, 22, "bold"))
        c.create_text(w // 2, px(104), text=APP_NAME, fill=t["fg"], font=(family, 30, "bold"),
                      anchor="n")
        top = px(156)
    c.create_text(w // 2, top, text="a simple, friendly code editor",
                  fill=t["gutter_fg"], font=(family, 11), anchor="n")
    c.create_text(w // 2, top + px(56), text=f"“{random.choice(QUOTES)}”", fill=t["string"],
                  font=(family, 13, "italic"), width=w - px(80), justify="center")
    c.create_text(w // 2, h - px(26), text=f"Designed by {DESIGNER}",
                  fill=t["gutter_fg"], font=(family, 10))
    sp.update()
    return sp


def main():
    global UI_SCALE
    if singleinstance.forward(sys.argv[1:]):
        return            # PyEditor is already open: the files open as tabs there
    files = [a for a in sys.argv[1:] if a != "--new-window"]
    root = tk.Tk(className="PyEditor")
    dpi = detect_dpi()
    UI_SCALE = dpi / 96.0
    root.tk.call("tk", "scaling", dpi / 72.0)  # font point sizes follow the real DPI
    root.withdraw()  # the main window appears when the splash screen closes
    try:
        splash = show_splash(root)
    except tk.TclError:
        splash = None
    shown = time.monotonic()  # the splash stays up SPLASH_MS from when it appears
    app = PyEditor(root, files)
    app.instance = singleinstance.Server(app)
    app.instance.start(sys.argv[1:])
    if sys.platform == "darwin":
        # files opened from Finder (double-click, drag onto the Dock icon), and ⌘Q
        root.createcommand("::tk::mac::OpenDocument",
                           lambda *paths: [app.open_file(p) for p in paths])
        root.createcommand("::tk::mac::Quit", app.quit)

    def finish():
        if splash is not None:
            splash.destroy()
        root.deiconify()
        root.lift()
    elapsed = int((time.monotonic() - shown) * 1000)
    root.after(max(0, SPLASH_MS - elapsed), finish)
    # Safety net: an error inside a Tk callback can be re-raised here, which would
    # otherwise close PyEditor (and lose unsaved work). Report it and keep running.
    while True:
        try:
            root.mainloop()
            break
        except Exception:
            try:
                if not root.winfo_exists():
                    break
            except tk.TclError:
                break
            report = traceback.format_exc()
            print(report, file=sys.stderr)
            try:
                app.write_output("PyEditor hit an internal error but kept running. "
                                 "Please report this:\n" + report, "err")
            except Exception:
                pass


if __name__ == "__main__":
    main()
