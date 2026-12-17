"""Find and Replace (Ctrl+F / Ctrl+H) and Find in Files (Ctrl+Shift+F) for PyEditor.

The find bar sits above the editor. As you type it highlights every match and shows
"3 of 12". Enter / F3 goes to the next match, Shift+Enter / Shift+F3 to the previous one.
Aa = match case, W = whole word, .* = regular expression (Python's `re` syntax; in Replace,
\\1 or \\g<name> puts back a group). Replace All is one Ctrl+Z.

Find in Files searches every text file in the project folder, in the background, and lists
the matches in the SEARCH tab of the bottom panel.

Safety: a badly written regular expression can take practically forever (for example
(a+)+$ on a long line), and Python can't interrupt it. So regular-expression searches, and
every Find in Files, run in a separate helper process with a time limit: PyEditor itself
never freezes, and Stop always works. Search results show hidden control characters and
text-direction marks visibly, so a line can't disguise what it really says. Hidden folders (.git, .venv, ...),
node_modules, __pycache__, files that look binary and files over 2 MB are skipped, and links
that point outside the folder aren't followed.
"""
import fnmatch
import json
import os
import re
import subprocess
import sys
import threading
import tkinter as tk
from tkinter import ttk

MAX_MATCHES = 10000          # in one file (the find bar)
REGEX_SECONDS = 3            # a regular expression gets this long in the find bar
MAX_FILE_RESULTS = 5000      # across the project (Find in Files)
MAX_FILE_BYTES = 2_000_000
SKIP_DIRS = {"node_modules", "__pycache__", "venv", "env", "build", "dist", "site-packages"}

_TK_SURROGATES = None


def _tk_counts_surrogates(widget):
    """Tk 8.6 may count an emoji as 2 characters. Find out once, so match positions line up."""
    global _TK_SURROGATES
    if _TK_SURROGATES is None:
        t = tk.Text(widget)
        t.insert("1.0", "\U0001F600")
        _TK_SURROGATES = t.index("end-1c") == "1.2"
        t.destroy()
    return _TK_SURROGATES


def build_pattern(query, case=False, word=False, regex=False):
    """The compiled pattern for these options, or raises re.error with a message."""
    if not query:
        return None
    body = query if regex else re.escape(query)
    if word:
        body = rf"(?<!\w)(?:{body})(?!\w)"
    flags = re.MULTILINE | (0 if case else re.IGNORECASE)
    return re.compile(body, flags)


def find_spans(pattern, src, limit=MAX_MATCHES):
    """(start, end) character offsets of the matches (empty matches skipped)."""
    out = []
    for m in pattern.finditer(src):
        if m.end() > m.start():
            out.append((m.start(), m.end()))
            if len(out) >= limit:
                break
    return out


class OffsetMap:
    """Turns Python string offsets into Tk text indices ("line.column")."""

    def __init__(self, src, surrogates):
        self.src = src
        self.starts = [0]
        for i, ch in enumerate(src):
            if ch == "\n":
                self.starts.append(i + 1)
        self.surrogates = surrogates

    def index(self, offset):
        import bisect
        line = bisect.bisect_right(self.starts, offset) - 1
        col_text = self.src[self.starts[line]:offset]
        col = len(col_text)
        if self.surrogates:
            col += sum(1 for ch in col_text if ord(ch) > 0xFFFF)
        return f"{line + 1}.{col}"


# ------------------------------------------------------------------ the helper process
class TooSlow(Exception):
    pass


def _worker_cmd(mode):
    return [sys.executable, "-I", os.path.abspath(__file__), mode]


def run_worker(mode, payload, timeout=REGEX_SECONDS):
    """Run a search in the helper process. Raises TooSlow, or re.error for a bad pattern."""
    try:
        r = subprocess.run(_worker_cmd(mode), input=json.dumps(payload), capture_output=True,
                           text=True, encoding="utf-8", timeout=timeout,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except subprocess.TimeoutExpired:
        raise TooSlow() from None
    out = json.loads(r.stdout or "null")
    if isinstance(out, dict) and "error" in out:
        raise re.error(out["error"])
    return out


def _pattern_from(payload):
    return build_pattern(payload["query"], payload.get("case"), payload.get("word"),
                         payload.get("regex"))


def _worker_main(mode):
    payload = json.loads(sys.stdin.read())
    try:
        pattern = _pattern_from(payload)
    except re.error as ex:
        print(json.dumps({"error": str(ex)}))
        return
    if mode == "spans":
        print(json.dumps(find_spans(pattern, payload["src"])))
    elif mode == "sub":
        count = 0
        repl = payload["repl"]

        def sub(m):
            nonlocal count
            if m.end() == m.start():
                return m.group(0)
            count += 1
            return m.expand(repl) if payload.get("regex") else repl
        try:
            print(json.dumps({"text": pattern.sub(sub, payload["src"]), "count": count}))
        except (re.error, IndexError) as ex:
            print(json.dumps({"error": f"Replace text: {ex}"}))
    elif mode == "files":
        for hit in search_files(payload["root"], pattern, payload.get("include", "")):
            sys.stdout.write(json.dumps(hit) + "\n")
            sys.stdout.flush()


_CONTROL = re.compile("[\x00-\x08\x0b-\x1f\x7f\u200b-\u200f\u202a-\u202e\u2066-\u2069\ufeff]")


def visible(line):
    """Show control characters and text-direction marks as ⟨U+202E⟩ instead of letting
    them hide or reorder text."""
    return _CONTROL.sub(lambda m: f"⟨U+{ord(m.group(0)):04X}⟩", line)


# ------------------------------------------------------------------ the find bar
class FindBar(tk.Frame):
    def __init__(self, app, parent):
        super().__init__(parent, bd=0, highlightthickness=0)
        self.app = app
        self.matches = []        # (start index, end index)
        self.current = -1
        self._job = None
        self._text = None
        self.case = tk.BooleanVar(value=False)
        self.word = tk.BooleanVar(value=False)
        self.regex = tk.BooleanVar(value=False)
        self.find_var = tk.StringVar()
        self.repl_var = tk.StringVar()
        ui = app.ui_font

        row1 = tk.Frame(self)
        row1.pack(fill="x", padx=6, pady=(4, 2))
        self.row2 = tk.Frame(self)
        self.rows = [row1, self.row2]
        self.toggle_btn = tk.Label(row1, text="▸", font=ui, width=2, cursor="hand2")
        self.toggle_btn.pack(side="left")
        self.toggle_btn.bind("<Button-1>", lambda e: self.show(replace=not self.replacing))
        self.find_entry = tk.Entry(row1, textvariable=self.find_var, font=ui, width=30,
                                   relief="flat", highlightthickness=1)
        self.find_entry.pack(side="left", padx=(2, 4), ipady=2)
        self.opt_btns = []
        for var, label, tip in ((self.case, "Aa", "Match case"), (self.word, "W", "Whole word"),
                                (self.regex, ".*", "Regular expression")):
            b = tk.Checkbutton(row1, text=label, variable=var, indicatoron=False, font=ui,
                               relief="flat", bd=0, padx=6, cursor="hand2", offrelief="flat",
                               command=self.refresh)
            b.pack(side="left", padx=1)
            b.tip = tip
            self.opt_btns.append(b)
        self.count_lbl = tk.Label(row1, text="", font=ui, padx=8, anchor="w", width=16)
        self.count_lbl.pack(side="left")
        self.buttons = []
        for label, cmd in (("↑", lambda: self.step(-1)), ("↓", lambda: self.step(1)),
                           ("×", self.hide)):
            b = tk.Button(row1, text=label, command=cmd, font=ui, relief="flat", bd=0,
                          padx=8, cursor="hand2")
            b.pack(side="left", padx=1)
            self.buttons.append(b)

        self.repl_entry = tk.Entry(self.row2, textvariable=self.repl_var, font=ui, width=30,
                                   relief="flat", highlightthickness=1)
        spacer = tk.Label(self.row2, text="", width=2)
        spacer.pack(side="left")
        self.rows.append(spacer)
        self.repl_entry.pack(side="left", padx=(2, 4), ipady=2)
        for label, cmd in (("Replace", self.replace_one), ("Replace All", self.replace_all)):
            b = tk.Button(self.row2, text=label, command=cmd, font=ui, relief="flat", bd=0,
                          padx=10, cursor="hand2")
            b.pack(side="left", padx=2)
            self.buttons.append(b)
        self.replacing = False

        self.find_var.trace_add("write", lambda *a: self._typed())
        for e in (self.find_entry, self.repl_entry):
            e.bind("<Escape>", lambda ev: (self.hide(), "break")[1])
            e.bind("<Shift-Return>", lambda ev: (self.step(-1), "break")[1])
            e.bind("<Alt-c>", lambda ev: self._flip(self.case))
            e.bind("<Alt-w>", lambda ev: self._flip(self.word))
            e.bind("<Alt-r>", lambda ev: self._flip(self.regex))
            # in a text box Tk treats Ctrl+H as Backspace; here it opens Replace instead
            e.bind("<Control-h>", lambda ev: (self.show(replace=True), "break")[1])
            e.bind("<Control-f>", lambda ev: (self.show(replace=self.replacing), "break")[1])
        self.find_entry.bind("<Return>", lambda ev: (self.step(1), "break")[1])
        self.find_entry.bind("<KP_Enter>", lambda ev: (self.step(1), "break")[1])
        self.repl_entry.bind("<Return>", lambda ev: (self.replace_one(), "break")[1])
        self.repl_entry.bind("<Control-Return>", lambda ev: (self.replace_all(), "break")[1])

    def _typed(self):
        if self.regex.get():          # wait until typing pauses: each try runs a process
            if self._job:
                self.after_cancel(self._job)
            self._job = self.after(300, self.refresh)
        else:
            self.refresh()

    def _payload(self, src):
        return {"query": self.find_var.get(), "case": self.case.get(), "word": self.word.get(),
                "regex": self.regex.get(), "src": src}

    def _flip(self, var):
        var.set(not var.get())
        self.refresh()
        return "break"

    # -- showing
    def is_open(self):
        return bool(self.winfo_manager())

    def show(self, replace=False):
        self.replacing = replace
        if replace:
            self.row2.pack(fill="x", padx=6, pady=(0, 4))
        else:
            self.row2.pack_forget()
        self.toggle_btn.configure(text="▾" if replace else "▸")
        if not self.is_open():
            self.pack(side="top", fill="x", before=self.app.doc_split)
        t = self.app.text
        if t.tag_ranges("sel"):
            sel = t.get("sel.first", "sel.last")
            if sel and "\n" not in sel and len(sel) < 200:
                self.find_var.set(sel)
        target = self.repl_entry if replace and self.find_var.get() else self.find_entry
        target.focus_set()
        target.select_range(0, "end")
        target.icursor("end")
        self.refresh()

    def hide(self):
        if self._job:
            self.after_cancel(self._job)
            self._job = None
        if self.is_open():
            self.pack_forget()
        self.clear_marks()
        if self.app.doc:
            self.app.text.focus_set()

    # -- searching
    def pattern(self):
        try:
            p = build_pattern(self.find_var.get(), self.case.get(), self.word.get(),
                              self.regex.get())
        except re.error as ex:
            self.count_lbl.configure(text="Bad pattern", fg=self.t["error"])
            self.count_lbl.tip = str(ex)
            return False
        return p

    def clear_marks(self):
        for t in self._texts():
            t.tag_remove("find_match", "1.0", "end")
            t.tag_remove("find_current", "1.0", "end")
        self.matches, self.current = [], -1

    def _texts(self):
        if not self.app.doc:
            return []
        return [self.app.text]

    def schedule(self):
        """Call after the text changes: matches are found again shortly."""
        if not self.is_open():
            return
        if self._job:
            self.after_cancel(self._job)
        self._job = self.after(200, lambda: self.refresh(keep_place=True))

    def refresh(self, keep_place=False):
        self._job = None
        if not self.app.doc or not self.is_open():
            return
        t = self.app.text
        theme = self.t
        self.count_lbl.configure(fg=theme["fg"])
        was = self.matches[self.current][0] if 0 <= self.current < len(self.matches) else None
        self.clear_marks()
        p = self.pattern()
        if p is False:
            return
        if p is None:
            self.count_lbl.configure(text="")
            return
        src = t.get("1.0", "end-1c")
        self._gen = getattr(self, "_gen", 0) + 1
        if self.regex.get():
            # in the helper process, waited for in the background: PyEditor never pauses
            gen, payload = self._gen, self._payload(src)
            self.count_lbl.configure(text="Searching…")

            def work():
                try:
                    result = run_worker("spans", payload)
                except TooSlow:
                    result = "slow"
                except re.error:
                    result = "bad"
                self.app._queue.put((self._apply, (gen, t, src, result, keep_place, was)))
            threading.Thread(target=work, daemon=True).start()
            return
        self._apply(self._gen, t, src, find_spans(p, src), keep_place, was)

    def _apply(self, gen, t, src, spans, keep_place, was):
        theme = self.t
        if gen != self._gen or not self.is_open() or t is not self.app.text:
            return              # the search changed (or the bar closed) meanwhile
        if spans == "slow":
            self.count_lbl.configure(text="Pattern too slow", fg=theme["error"])
            self.app.flash_status("That regular expression took too long, so the search "
                                  "was stopped. Try a simpler pattern.", 6)
            return
        if spans == "bad":
            self.count_lbl.configure(text="Bad pattern", fg=theme["error"])
            return
        if t.get("1.0", "end-1c") != src:
            self.schedule()     # the text changed while we searched: look again
            return
        self.count_lbl.configure(fg=theme["fg"])
        omap = OffsetMap(src, _tk_counts_surrogates(self))
        self.matches = [(omap.index(s), omap.index(e)) for s, e in spans]
        for s, e in self.matches:
            t.tag_add("find_match", s, e)
        t.tag_raise("find_match")
        t.tag_raise("find_current")
        t.tag_raise("sel")
        if not self.matches:
            self.count_lbl.configure(text="No results", fg=theme["error"])
            return
        # the first match at or after the cursor (or where we were)
        anchor = was if (keep_place and was) else t.index("insert")
        if not keep_place and t.tag_ranges("sel"):
            anchor = t.index("sel.first")
        self.current = next((k for k, (s, _e) in enumerate(self.matches)
                             if t.compare(s, ">=", anchor)), 0)
        self._show_current(move=not keep_place)

    def _show_current(self, move=True):
        t = self.app.text
        t.tag_remove("find_current", "1.0", "end")
        if not self.matches:
            return
        s, e = self.matches[self.current]
        t.tag_add("find_current", s, e)
        more = "+" if len(self.matches) >= MAX_MATCHES else ""
        self.count_lbl.configure(text=f"{self.current + 1} of {len(self.matches)}{more}")
        if move:
            folding = getattr(self.app, "folding", None)
            if folding:
                folding.reveal(t, s)
            t.tag_remove("sel", "1.0", "end")
            t.tag_add("sel", s, e)
            t.mark_set("insert", e)
            t.see(s)
            self.app.after_cursor_move()
            self.app.announce(f"Match {self.current + 1} of {len(self.matches)}, line "
                              f"{s.split('.')[0]}")

    def step(self, direction):
        if not self.matches:
            self.refresh()
            if not self.matches:
                return
        self.current = (self.current + direction) % len(self.matches)
        self._show_current()

    # -- replacing
    def _replacement(self, matched):
        repl = self.repl_var.get()
        if not self.regex.get():
            return repl
        p = self.pattern()
        m = p.fullmatch(matched) if p else None
        if not m:
            return repl
        try:
            return m.expand(repl)
        except (re.error, IndexError) as ex:
            raise ValueError(f"Replace text: {ex}") from ex

    def replace_one(self):
        if not self.matches:
            self.refresh()
            if not self.matches:
                return
        t = self.app.text
        s, e = self.matches[self.current]
        sel = t.tag_ranges("sel")
        if not (sel and t.compare(sel[0], "==", s) and t.compare(sel[1], "==", e)):
            self._show_current()          # first press: just go to the match
            return
        try:
            new = self._replacement(t.get(s, e))
        except ValueError as ex:
            self.app.flash_status(str(ex), 5)
            return
        auto = t.cget("autoseparators")
        t.configure(autoseparators=False)       # one Ctrl+Z undoes the whole replace
        t.edit_separator()
        t.delete(s, e)
        t.insert(s, new)
        t.edit_separator()
        t.configure(autoseparators=auto)
        t.mark_set("insert", f"{s}+{len(new)}c")
        self.refresh(keep_place=False)

    def replace_all(self):
        p = self.pattern()
        if not p or not self.app.doc:
            return
        t = self.app.text
        src = t.get("1.0", "end-1c")
        payload = dict(self._payload(src), repl=self.repl_var.get())
        try:
            if self.regex.get():
                out = run_worker("sub", payload)
            else:
                count = 0

                def sub(m):
                    nonlocal count
                    if m.end() == m.start():
                        return m.group(0)
                    count += 1
                    return self.repl_var.get()
                out = {"text": p.sub(sub, src), "count": count}
        except TooSlow:
            self.app.flash_status("That regular expression took too long, so nothing was "
                                  "replaced.", 6)
            return
        except re.error as ex:
            self.app.flash_status(str(ex), 5)
            return
        new, count = out["text"], out["count"]
        if not count:
            self.app.flash_status("Nothing to replace.", 3)
            return
        pos = t.index("insert")
        top = t.yview()[0]
        t.configure(autoseparators=False)
        t.edit_separator()
        t.delete("1.0", "end-1c")
        t.insert("1.0", new)
        t.edit_separator()
        t.configure(autoseparators=True)
        t.mark_set("insert", pos)
        t.yview_moveto(top)
        self.app.flash_status(f"Replaced {count} match{'es' if count != 1 else ''} "
                              f"(Ctrl+Z undoes it).", 5)
        self.refresh(keep_place=True)

    # -- colors
    def apply_theme(self, t):
        self.t = t
        bg, fg = t["gutter_bg"], t["fg"]
        self.configure(bg=bg)
        for w in self.rows + [self.toggle_btn, self.count_lbl]:
            w.configure(bg=bg)
        self.toggle_btn.configure(fg=fg)
        for e in (self.find_entry, self.repl_entry):
            e.configure(bg=t["bg"], fg=fg, insertbackground=t["cursor"],
                        highlightbackground=t["gutter_fg"], highlightcolor=t["cursor"],
                        selectbackground=t["select"], selectforeground=fg)
        for b in self.buttons:
            b.configure(bg=bg, fg=fg, activebackground=t["select"], activeforeground=fg)
        for b in self.opt_btns:
            b.configure(bg=bg, fg=fg, selectcolor=t["select"], activebackground=t["select"],
                        activeforeground=fg)


# ------------------------------------------------------------------ Find in Files
def iter_files(root, include=""):
    """Text files under root worth searching (see the module notes for what's skipped)."""
    pats = [p.strip() for p in re.split(r"[,;]", include or "") if p.strip()]
    root = os.path.realpath(root)
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        dirnames[:] = sorted(d for d in dirnames
                             if not d.startswith(".") and d not in SKIP_DIRS)
        for name in sorted(filenames):
            if name.startswith("."):
                continue
            if pats and not any(fnmatch.fnmatch(name, p) for p in pats):
                continue
            path = os.path.join(dirpath, name)
            try:
                if os.path.islink(path):
                    real = os.path.realpath(path)
                    if not real.startswith(root + os.sep):
                        continue
                if os.path.getsize(path) > MAX_FILE_BYTES:
                    continue
            except OSError:
                continue
            yield path


def search_files(root, pattern, include="", stop=None, limit=MAX_FILE_RESULTS):
    """Yields (path, line number, column, line text, match length) for each match."""
    found = 0
    for path in iter_files(root, include):
        if stop is not None and stop.is_set():
            return
        try:
            with open(path, "rb") as f:
                data = f.read(MAX_FILE_BYTES + 1)
        except OSError:
            continue
        if b"\0" in data[:8192]:
            continue          # binary
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError:
            continue
        for n, line in enumerate(text.splitlines(), 1):
            for m in pattern.finditer(line):
                if m.end() == m.start():
                    continue
                yield path, n, m.start(), line, m.end() - m.start()
                found += 1
                if found >= limit:
                    return


class SearchPanel:
    """The SEARCH tab: Find in Files."""

    def __init__(self, app, parent):
        self.app = app
        self.frame = tk.Frame(parent)
        self._stop = None
        self._gen = 0
        ui = app.ui_font
        top = tk.Frame(self.frame)
        top.pack(fill="x", padx=6, pady=4)
        self.top = top
        self.query = tk.StringVar()
        self.include = tk.StringVar(value=app.config.get("search_include", ""))
        self.case = tk.BooleanVar(value=False)
        self.word = tk.BooleanVar(value=False)
        self.regex = tk.BooleanVar(value=False)
        self.entry = tk.Entry(top, textvariable=self.query, font=ui, width=32, relief="flat",
                              highlightthickness=1)
        self.entry.pack(side="left", ipady=2)
        self.opt_btns = []
        for var, label in ((self.case, "Aa"), (self.word, "W"), (self.regex, ".*")):
            b = tk.Checkbutton(top, text=label, variable=var, indicatoron=False, font=ui,
                               relief="flat", bd=0, padx=6, cursor="hand2", offrelief="flat")
            b.pack(side="left", padx=1)
            self.opt_btns.append(b)
        self.inc_lbl = tk.Label(top, text="  files:", font=ui)
        self.inc_lbl.pack(side="left")
        self.inc_entry = tk.Entry(top, textvariable=self.include, font=ui, width=14,
                                  relief="flat", highlightthickness=1)
        self.inc_entry.pack(side="left", ipady=2)
        self.go_btn = tk.Button(top, text="Search", font=ui, relief="flat", bd=0, padx=10,
                                cursor="hand2", command=self.search)
        self.go_btn.pack(side="left", padx=6)
        self.stop_btn = tk.Button(top, text="Stop", font=ui, relief="flat", bd=0, padx=10,
                                  cursor="hand2", command=self.stop)
        self.status = tk.Label(top, text="Type something and press Enter. "
                               "files: e.g. *.py (blank = all)", font=ui, anchor="w")
        self.status.pack(side="left", fill="x", expand=True)
        body = tk.Frame(self.frame)
        body.pack(fill="both", expand=True)
        self.tree = ttk.Treeview(body, columns=("where",), show="tree", selectmode="browse")
        sb = ttk.Scrollbar(body, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.tree.pack(fill="both", expand=True)
        self.tree.bind("<Double-Button-1>", self.open_selected)
        self.tree.bind("<Return>", self.open_selected)
        for e in (self.entry, self.inc_entry):
            e.bind("<Return>", lambda ev: (self.search(), "break")[1])
            e.bind("<KP_Enter>", lambda ev: (self.search(), "break")[1])
        self.rows = {}

    def focus(self, text=None):
        if text:
            self.query.set(text)
        self.entry.focus_set()
        self.entry.select_range(0, "end")

    def root_dir(self):
        app = self.app
        if app.project_dir and os.path.isdir(app.project_dir):
            return app.project_dir
        if app.doc and app.doc.path:
            return os.path.dirname(app.doc.path)
        return None

    def search(self):
        root = self.root_dir()
        q = self.query.get()
        self.tree.delete(*self.tree.get_children())
        self.rows = {}
        if self._stop:
            self._stop.set()
        if not q:
            self.status.configure(text="Type what to look for.")
            return
        if not root:
            self.status.configure(text="Open a folder first (File > Open Folder…).")
            return
        if os.path.realpath(root) in (os.path.realpath(os.path.expanduser("~")),
                                      os.path.abspath(os.sep)):
            self.status.configure(text="That's your whole home folder: open a project "
                                  "folder to search it.")
            return
        try:
            pattern = build_pattern(q, self.case.get(), self.word.get(), self.regex.get())
        except re.error as ex:
            self.status.configure(text=f"Bad pattern: {ex}")
            return
        del pattern            # (checked above; the search itself runs in the helper)
        self.app.config["search_include"] = self.include.get()
        self._gen += 1
        gen, stop = self._gen, threading.Event()
        self._stop = stop
        self.status.configure(text=f"Searching {os.path.basename(root) or root}…")
        payload = {"query": q, "case": self.case.get(), "word": self.word.get(),
                   "regex": self.regex.get(), "root": root, "include": self.include.get()}
        self.stop_btn.pack(side="left", padx=(0, 6), before=self.status)

        def work():
            batch, total, files = [], 0, set()
            try:
                proc = subprocess.Popen(_worker_cmd("files"), stdin=subprocess.PIPE,
                                        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                        text=True, encoding="utf-8",
                                        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            except OSError:
                self.app._queue.put((self._done, (gen, 0, 0, True)))
                return
            self._proc = proc
            try:
                proc.stdin.write(json.dumps(payload))
                proc.stdin.close()
            except OSError:
                pass
            for line in proc.stdout:
                if stop.is_set():
                    break
                try:
                    hit = tuple(json.loads(line))
                except ValueError:
                    continue
                batch.append(hit)
                total += 1
                files.add(hit[0])
                if len(batch) >= 200:
                    self.app._queue.put((self._add, (gen, root, batch)))
                    batch = []
            if proc.poll() is None:
                proc.kill()
            proc.wait()
            self.app._queue.put((self._add, (gen, root, batch)))
            self.app._queue.put((self._done, (gen, total, len(files), stop.is_set())))
        threading.Thread(target=work, daemon=True).start()

    def stop(self):
        if self._stop:
            self._stop.set()
        proc = getattr(self, "_proc", None)
        if proc and proc.poll() is None:
            proc.kill()

    def _add(self, gen, root, hits):
        if gen != self._gen:
            return
        tv = self.tree
        for path, n, col, line, length in hits:
            parent = f"f:{path}"
            if not tv.exists(parent):
                rel = os.path.relpath(path, root)
                tv.insert("", "end", iid=parent, text=f"📄 {rel}", open=True)
                self.rows[parent] = (path, None, 0, 0)
            shown = visible(line.strip())
            cut = len(line) - len(line.lstrip())
            if len(shown) > 160:
                start = max(0, col - cut - 60)
                shown = ("…" if start else "") + shown[start:start + 150] + "…"
            iid = tv.insert(parent, "end", text=f"{n}:  {shown}")
            self.rows[iid] = (path, n, col, length)

    def _done(self, gen, total, files, stopped):
        if gen != self._gen:
            return
        self.stop_btn.pack_forget()
        if stopped and total == 0:
            self.status.configure(text="Stopped.")
        elif total == 0:
            self.status.configure(text="No results.")
        else:
            more = f" (stopped at {MAX_FILE_RESULTS})" if total >= MAX_FILE_RESULTS else ""
            self.status.configure(text=f"{total} result{'s' if total != 1 else ''} in "
                                  f"{files} file{'s' if files != 1 else ''}{more}. "
                                  "Double-click or Enter opens one.")
        self.app.announce(self.status.cget("text"))
        kids = self.tree.get_children()
        if kids:
            first = self.tree.get_children(kids[0])
            if first:
                self.tree.focus(first[0])
                self.tree.selection_set(first[0])

    def open_selected(self, e=None):
        iid = self.tree.focus()
        row = self.rows.get(iid)
        if not row:
            return "break"
        path, n, col, length = row
        doc = self.app.open_file(path)
        if doc and n:
            t = doc.text
            s = f"{n}.{col}"
            folding = getattr(self.app, "folding", None)
            if folding:
                folding.reveal(t, s)
            t.tag_remove("sel", "1.0", "end")
            t.tag_add("sel", s, f"{s}+{length}c")
            t.mark_set("insert", s)
            t.see(s)
            self.app.after_cursor_move()
            t.focus_set()
        return "break"

    def apply_theme(self, t):
        bg, fg = t["gutter_bg"], t["fg"]
        for w in (self.frame, self.top, self.inc_lbl, self.status):
            w.configure(bg=bg)
        for w in (self.inc_lbl, self.status):
            w.configure(fg=fg)
        for e in (self.entry, self.inc_entry):
            e.configure(bg=t["bg"], fg=fg, insertbackground=t["cursor"],
                        highlightbackground=t["gutter_fg"], highlightcolor=t["cursor"],
                        selectbackground=t["select"], selectforeground=fg)
        for b in (self.go_btn, self.stop_btn):
            b.configure(bg=t["select"], fg=fg, activebackground=t["select"],
                        activeforeground=fg)
        for b in self.opt_btns:
            b.configure(bg=bg, fg=fg, selectcolor=t["select"], activebackground=t["select"],
                        activeforeground=fg)


if __name__ == "__main__":       # the helper process (see run_worker)
    _worker_main(sys.argv[1])
