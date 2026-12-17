"""Format Document for PyEditor (Edit > Format Document, Ctrl+Shift+I).

- Python: Ruff (the same style as the popular Black formatter). PyEditor installs Ruff into
  its own folder: install.sh does it, the snap bundles it, and otherwise PyEditor downloads
  it the first time you format a Python file (no admin password needed).
- JSON: Python's json module (4-space indent, keeps the order of keys).
- HTML, CSS, JavaScript: fixes indentation and removes spaces at line ends. It doesn't
  move code onto other lines, so it can't break anything.
"""
import json
import os
import re
import shutil
import subprocess
import sys

INDENT = "    "
APP_DIR = os.path.dirname(os.path.realpath(__file__))
DATA_DIR = os.path.join(os.environ.get("XDG_DATA_HOME")
                        or os.path.join(os.path.expanduser("~"), ".local", "share"), "pyeditor")
PYLIB_DIR = os.path.join(DATA_DIR, "pylib")
IN_SNAP = bool(os.environ.get("SNAP"))


class FormatError(Exception):
    pass


class NeedsRuff(FormatError):
    pass


# --------------------------------------------------------------------------- Python
def find_ruff():
    for path in (os.path.join(APP_DIR, "pylib", "bin", "ruff"),     # the snap
                 os.path.join(PYLIB_DIR, "bin", "ruff"),           # install.sh / auto-install
                 shutil.which("ruff")):
        if path and os.path.isfile(path) and os.access(path, os.X_OK):
            return path
    return None


def install_ruff():
    """pip-install Ruff into PyEditor's own folder. Returns (ok, message)."""
    if IN_SNAP:
        return False, "Ruff should come with the snap. Try reinstalling PyEditor."
    os.makedirs(PYLIB_DIR, exist_ok=True)
    # exact version with checksums (data/requirements-ruff.txt): pip refuses anything else
    cmd = [sys.executable, "-m", "pip", "install", "--quiet", "--disable-pip-version-check",
           "--upgrade", "--require-hashes", "--only-binary=:all:", "--target", PYLIB_DIR,
           "-r", os.path.join(APP_DIR, "data", "requirements-ruff.txt")]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
    except (OSError, subprocess.SubprocessError) as ex:
        return False, str(ex)
    if r.returncode != 0 or not find_ruff():
        tail = (r.stderr or r.stdout).strip().splitlines()[-3:]
        return False, "\n".join(tail) or "pip didn't install it"
    return True, "ok"


def format_python(src, path=None):
    ruff = find_ruff()
    if not ruff:
        raise NeedsRuff("Ruff isn't installed yet")
    name = os.path.basename(path) if path else "untitled.py"
    try:
        r = subprocess.run([ruff, "format", "--stdin-filename", name, "-"], input=src,
                           capture_output=True, text=True, timeout=30,
                           cwd=os.path.dirname(path) if path else None)
    except (OSError, subprocess.SubprocessError) as ex:
        raise FormatError(f"Ruff couldn't run: {ex}")
    if r.returncode != 0:
        msg = (r.stderr or r.stdout).strip().splitlines()
        msg = next((l for l in msg if "error" in l.lower()), msg[0] if msg else "unknown error")
        m = re.search(r":(\d+):(\d+): (.*)", msg)
        if m:
            raise FormatError(f"Fix the syntax error on line {m.group(1)} first: {m.group(3)}")
        raise FormatError(msg.replace("error: ", ""))
    return r.stdout


# --------------------------------------------------------------------------- JSON
def format_json(src):
    try:
        data = json.loads(src)
    except ValueError as ex:
        raise FormatError(f"Fix the JSON error first: {ex}")
    return json.dumps(data, indent=4, ensure_ascii=False) + "\n"


# --------------------------------------------------------------------------- re-indent
def _brace_depths(lines, base=0):
    """For CSS/JS lines, the indent depth of each line, from {[( that are still open.
    Skips strings and comments. Returns [(depth or None-if-keep-as-is, stripped_line)]."""
    out = []
    depth = base
    in_block_comment = False
    in_template = False
    for raw in lines:
        line = raw.strip()
        if in_template:                   # inside a multi-line `template string`: keep it
            out.append((None, raw.rstrip()))
        elif in_block_comment:
            out.append((depth, (" " + line) if line.startswith("*") else line))
        else:
            lead_closers = len(re.match(r"[)\]}]*", line).group(0))
            out.append((max(base, depth - lead_closers), line))
        # now scan the line to update the state
        i, n = 0, len(raw)
        quote = None
        while i < n:
            c = raw[i]
            nxt = raw[i + 1] if i + 1 < n else ""
            if in_block_comment:
                if c == "*" and nxt == "/":
                    in_block_comment = False
                    i += 1
            elif in_template:
                if c == "\\":
                    i += 1
                elif c == "`":
                    in_template = False
            elif quote:
                if c == "\\":
                    i += 1
                elif c == quote:
                    quote = None
            elif c == "/" and nxt == "*":
                in_block_comment = True
                i += 1
            elif c == "/" and nxt == "/":
                break
            elif c in "\"'":
                quote = c
            elif c == "`":
                in_template = True
            elif c in "{[(":
                depth += 1
            elif c in "}])":
                depth = max(base, depth - 1)
            i += 1
    return out


def reindent_braces(src, base=0):
    lines = src.split("\n")
    result = []
    for depth, line in _brace_depths(lines, base):
        if depth is None:
            result.append(line)
        elif line == "":
            result.append("")
        else:
            result.append(INDENT * depth + line)
    return "\n".join(result)


VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta",
        "param", "source", "track", "wbr", "!doctype"}
RAW = ("script", "style", "pre", "textarea")
TAG = re.compile(r"<!--.*?-->|<(/?)([A-Za-z!][\w:-]*)((?:\"[^\"]*\"|'[^']*'|[^'\">])*)(/?)>",
                 re.S)


def reindent_html(src):
    lines = src.split("\n")
    out = []
    depth = 0
    raw_tag = None          # inside <script>, <style>, <pre> or <textarea>
    raw_lines = []
    raw_depth = 0
    in_comment = False

    def flush_raw():
        if raw_tag in ("script", "style"):
            body = "\n".join(raw_lines)
            out.extend(reindent_braces(body, raw_depth + 1).split("\n") if raw_lines else [])
        else:
            out.extend(raw_lines)    # <pre> and <textarea>: spaces matter, keep them

    for raw in lines:
        line = raw.strip()
        if raw_tag:
            m = re.search(r"</" + raw_tag + r"\s*>", line, re.I)
            if not m:
                raw_lines.append(raw.rstrip())   # script/style lines get re-indented later
                continue
            if raw_tag in ("pre", "textarea"):
                # spaces before </pre> are part of the text: keep the line exactly
                out.extend(raw_lines)
                out.append(raw.rstrip())
                raw_lines, raw_tag = [], None
                depth = max(0, depth - 1)
                continue
            if m.start() > 0:   # code before the closing tag on the same line
                raw_lines.append(line[:m.start()].strip())
                line = line[m.start():]
            flush_raw()
            raw_lines, raw_tag = [], None
        if in_comment:
            out.append(INDENT * depth + line if line else "")
            if "-->" in line:
                in_comment = False
            continue
        if not line:
            out.append("")
            continue
        # a line that starts with closing tags moves out first
        lead_m = re.match(r"(?:\s*</[A-Za-z][\w:-]*\s*>)+", line)
        lead = lead_m.group(0).count("</") if lead_m else 0
        out.append(INDENT * max(0, depth - lead) + line)
        for m in TAG.finditer(line):
            if m.group(0).startswith("<!--"):
                continue
            closing, name, _attrs, selfclose = m.groups()
            name = name.lower()
            if name in VOID or selfclose:
                continue
            if closing:
                depth = max(0, depth - 1)
            else:
                depth += 1
                rest = line[m.end():]
                if name in RAW and not re.search(r"</" + name + r"\s*>", rest, re.I):
                    raw_tag, raw_depth = name, depth - 1
                    if rest.strip():
                        raw_lines.append(rest.strip())
                    break
        if "<!--" in line and "-->" not in line[line.rfind("<!--"):]:
            in_comment = True
    if raw_tag:
        flush_raw()
    return "\n".join(out)


# --------------------------------------------------------------------------- main
def format_code(lang, src, path=None):
    """Returns the formatted text. Raises FormatError (or NeedsRuff)."""
    if lang == "python":
        return format_python(src, path)
    if lang == "json":
        return format_json(src)
    if lang in ("css", "javascript"):
        new = reindent_braces(src)
    elif lang == "html":
        new = reindent_html(src)
    else:
        raise FormatError("Format Document works for Python, JSON, HTML, CSS and JavaScript.")
    new = "\n".join(l.rstrip() for l in new.split("\n"))
    return new.rstrip("\n") + "\n" if src.strip() else new
