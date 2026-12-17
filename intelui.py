"""The editor side of PyEditor's Python code intelligence (pyintel.py does the thinking):

- Autocomplete: a list of suggestions while you type (after a dot, or 2 letters of a
  name); Ctrl+Shift+Space asks for it any time. Up/Down choose, Enter or Tab insert,
  Escape closes.
- Hover help: rest the mouse on a name (or press Ctrl+K) to see what it is, what to pass
  it and its help text.
- Go to Definition: F12 or Ctrl+Click jumps to where a name is defined; Alt+Left goes back.
- Rename Symbol: F2 renames a variable, function, class, parameter or attribute
  everywhere it's used, skipping strings, comments and other things that happen to have the
  same name. Changes in other files are made in tabs, unsaved, so you can look first.

The work runs on a background thread so typing never waits for it.
"""
import os
import re
import threading
import tkinter as tk
import tkinter.font as tkfont
from tkinter import simpledialog

import pyintel
import secretguard
from findreplace import visible


def shown_safely(text):
    """Text from code, ready to show: keys and passwords hidden, and invisible or
    text-reversing characters made visible."""
    return visible(secretguard.redact_text(text or ""))

TAG = "CodeIntelKeys"
WORD_BEFORE = re.compile(r"[A-Za-z_]\w*$")


def _inside_string_or_comment(line_before):
    """A quick check of the text before the cursor on this line."""
    quote = None
    i = 0
    while i < len(line_before):
        ch = line_before[i]
        if quote:
            if ch == "\\":
                i += 2
                continue
            if line_before.startswith(quote, i):
                i += len(quote)
                quote = None
                continue
        elif ch == "#":
            return True
        elif ch in "'\"":
            quote = ch * 3 if line_before.startswith(ch * 3, i) else ch
            i += len(quote)
            continue
        i += 1
    return quote is not None


def takes_arguments(item):
    """True if a function/class's signature (its .detail) lists any parameters."""
    m = re.match(r"\s*[\w.]+\((.*)\)", item.detail or "", re.S)
    if not m:
        return True                # unknown: leave the cursor inside, it's harmless
    params = [p.strip() for p in m.group(1).split(",")]
    params = [p for p in params if p and p not in ("self", "cls", "/", "*")]
    return bool(params)


def required_params(item):
    """The parameters you must give, from a signature like `area(radius, scale=1)`:
    ["radius"]. Leaves out ones with defaults, *args, **kwargs, self and cls."""
    m = re.match(r"\s*[\w.]+\((.*)\)", item.detail or "", re.S)
    if not m:
        return []
    out, depth, cur = [], 0, ""
    for ch in m.group(1) + ",":            # split on commas outside brackets
        if ch in "([{":
            depth += 1
        elif ch in ")]}":
            depth -= 1
        if ch == "," and depth == 0:
            out.append(cur.strip())
            cur = ""
        else:
            cur += ch
    names = []
    for k, p in enumerate(out):
        if k + 1 < len(out) and out[k + 1] in ("...", "…"):
            break        # "value, ..." in older Pythons' docs: any number, even none
        if not p or p in ("/", "*") or p.startswith("*") or "=" in p:
            if p == "*":
                break                          # what follows is keyword-only, optional or not
            continue
        name = p.split(":")[0].strip()
        if re.fullmatch(r"[A-Za-z_]\w*", name) and name not in ("self", "cls"):
            names.append(name)
    return names[:8]


class Worker:
    """One background thread that always works on the newest request only."""

    def __init__(self, app):
        self.app = app
        self._cv = threading.Condition()
        self._job = None
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def submit(self, func, done):
        with self._cv:
            self._job = (func, done)
            self._cv.notify()

    def _run(self):
        while True:
            with self._cv:
                while self._job is None:
                    self._cv.wait()
                func, done = self._job
                self._job = None
            try:
                result = func()
            except Exception:       # a bug here must never take the editor down
                result = None
            self.app._queue.put((done, (result,)))


class CodeIntel:
    def __init__(self, app):
        self.app = app
        self.t = None                    # theme colors
        self.worker = Worker(app)
        self.gen = 0
        self.popup = None
        self.popup_text = None
        self.items = []                  # every suggestion for the current spot
        self.shown = []                  # the ones that match what's typed
        self.manual = False
        self._job = None
        self.tip = None
        self._hover_job = None
        self._hover_at = None
        self.back = []                   # where you were before each Go to Definition
        self.last_trees = {}             # doc id -> last tree that parsed (while typing)
        self.docs = {}                   # text widget path -> its document
        app.root.bind_class(TAG, "<Key>", self.on_key_press)

    # ------------------------------------------------------------------ setup
    def attach(self, doc, t):
        tags = list(t.bindtags())
        if TAG not in tags:
            t.bindtags((TAG,) + tuple(tags))
        self.docs[str(t)] = doc
        t.bind("<Destroy>", lambda e: self.docs.pop(str(t), None) if e.widget is t else None,
               add="+")
        t.bind("<Motion>", lambda e: self.on_motion(doc, t, e), add="+")
        t.bind("<Leave>", self.on_leave, add="+")
        t.bind("<Button>", lambda e: (self.hide(), self.hide_tip()), add="+")
        t.bind("<FocusOut>", lambda e: self.app.root.after(120, self._focus_gone), add="+")
        click = "<Command-Button-1>" if self.app.root.tk.call("tk", "windowingsystem") == \
            "aqua" else "<Control-Button-1>"
        t.bind(click, lambda e: self.ctrl_click(doc, t, e))

    def apply_theme(self, t):
        self.t = t
        self.hide()
        self.hide_tip()

    def is_python(self, doc):
        return doc is not None and doc.lang == "python"

    def typing_elsewhere(self):
        """True while you're typing in another box (find bar, terminal, chat...), where
        F2, F12 and Ctrl+K belong to that box."""
        try:
            f = self.app.root.focus_get()
        except (tk.TclError, KeyError):
            return False
        return f is not None and str(f) not in self.docs and f.winfo_class() in (
            "Entry", "TEntry", "Text", "Spinbox", "TSpinbox", "TCombobox", "Listbox",
            "Treeview")

    def project_dir(self):
        d = self.app.project_dir
        return d if d and os.path.isdir(d) else None

    def _snapshot(self, doc, t, index="insert"):
        src = t.get("1.0", "end-1c")
        line, col = map(int, t.index(index).split("."))
        return src, line, col, doc.path, self.project_dir()

    def _intel(self, doc, src, path, project, line):
        key = id(doc)
        intel = pyintel.Intel(src, path, project, line=line, last_good=self.last_trees.get(key))
        if intel.tree is not None:
            self.last_trees[key] = intel.tree
        return intel

    # ------------------------------------------------------------- autocomplete
    def on_key_press(self, e):
        """Keys the suggestion list uses while it's open (this runs before the editor's own
        bindings)."""
        if self.tip is not None and getattr(self.tip, "keyboard", False):
            self.hide_tip()
            if e.keysym == "Escape":
                return "break"
        if self.popup is None or e.widget is not self.popup_text:
            self._after_key(e)
            return None
        k = e.keysym
        if k in ("Down", "Up", "Next", "Prior"):
            step = {"Down": 1, "Up": -1, "Next": 8, "Prior": -8}[k]
            self.move(step)
            return "break"
        if k in ("Return", "KP_Enter", "Tab"):
            if e.state & 0x4:        # Ctrl+Enter etc.: leave it to the editor
                self.hide()
                return None
            self.accept()
            return "break"
        if k == "Escape":
            self.hide()
            return "break"
        if k in ("Left", "Right", "Home", "End"):
            self.hide()
        self._after_key(e)
        return None

    def _after_key(self, e):
        """Look at a key once the editor has handled it (and inserted its character)."""
        doc = self.docs.get(str(e.widget))
        if doc is not None:
            ev = (e.keysym, e.char, e.state)
            self.app.root.after_idle(lambda: self.on_key(doc, e.widget, *ev))

    def on_key(self, doc, t, keysym, char, state):
        if not t.winfo_exists() or not self.is_python(doc):
            return
        if not char and keysym not in ("BackSpace", "Delete"):
            if keysym in ("Return", "KP_Enter", "Tab", "Escape", "Up", "Down", "Next",
                          "Prior", "Left", "Right", "Home", "End"):
                self.hide()        # the cursor moved on: drop a list still being worked out
            return                 # Shift, Ctrl and other keys that type nothing
        if state & 0x4 or state & 0x8:
            return                 # a Ctrl/Alt shortcut

        class e:                   # the key, as the code below reads it
            pass
        e.keysym, e.char = keysym, char
        self.hide_tip()
        mc = getattr(t, "_multicursor", None)
        if mc is not None and mc.cursors:
            self.hide()
            return
        if self.popup is not None and t is self.popup_text:
            if e.keysym == "BackSpace" or (e.char and (e.char.isalnum() or e.char == "_")):
                if self.refilter():
                    return
            elif e.char == ".":
                self.request(doc, t, manual=False)
                return
            elif e.char or e.keysym == "BackSpace":
                self.hide()
            return
        var = getattr(self.app, "autocomplete_var", None)
        if var is not None and not var.get():
            return
        # Any key that doesn't ask for a list cancels one that's still being worked out
        # (it would be for text that's no longer there).
        if not self._wants_list(t, e):
            self.hide()
            return
        if self._job:
            self.app.root.after_cancel(self._job)
        self._job = self.app.root.after(90, lambda: self.request(doc, t, manual=False))

    def _wants_list(self, t, e):
        if e.char == "." or (e.char and (e.char.isalnum() or e.char == "_")):
            before = t.get("insert linestart", "insert")
            if _inside_string_or_comment(before[:-1] if e.char == "." else before):
                return False
            if e.char == ".":
                return not re.search(r"(?<![\w.])\d+\.$", before) and bool(re.search(
                    r"[\w)\]\"']\.$", before))
            word = WORD_BEFORE.search(before)
            if not word or len(word.group()) < 2 or word.group()[0].isdigit():
                return False
            return not re.search(r"\b(def|class|as|global|nonlocal|lambda)\s+\w*$", before)
        return False

    def request(self, doc, t, manual=True):
        """Work out the suggestions for the cursor (in the background)."""
        self._job = None
        if not self.is_python(doc) or not t.winfo_exists():
            return
        self.gen += 1
        gen = self.gen
        src, line, col, path, project = self._snapshot(doc, t)
        at = t.index("insert")

        def work():
            intel = self._intel(doc, src, path, project, line)
            return intel.completions(line, col)

        def done(result):
            if gen != self.gen or result is None or not t.winfo_exists():
                return
            if t.index("insert").split(".")[0] != at.split(".")[0]:
                return
            self.items = result[1]
            self.manual = manual
            self.popup_text = t
            self.doc = doc
            if not self.refilter():
                if manual:
                    self.app.flash_status("No suggestions here.", 3)
        self.worker.submit(work, done)

    def current_prefix(self):
        t = self.popup_text
        before = t.get("insert linestart", "insert")
        m = re.search(r"\w*$", before)
        return m.group() if m else ""

    def refilter(self):
        """Narrow the list to what's typed so far. False (and the list closes) if nothing
        fits."""
        t = self.popup_text
        if t is None or not t.winfo_exists():
            self.hide()
            return False
        prefix = self.current_prefix()
        before = t.get("insert linestart", "insert")
        after_dot = before[:len(before) - len(prefix)].endswith(".")
        if not prefix and not after_dot and not self.manual:
            self.hide()
            return False
        pl = prefix.lower()
        starts, contains = [], []
        for it in self.items:
            n = it.name
            if n.startswith("_") and not prefix.startswith("_"):
                continue
            nl = n.lower()
            if nl.startswith(pl):
                starts.append(it)
            elif len(pl) >= 2 and pl in nl:
                contains.append(it)
        starts.sort(key=lambda it: (not it.name.startswith(prefix), it.rank, it.name.lower()))
        contains.sort(key=lambda it: (it.rank, it.name.lower()))
        shown = (starts + contains)[:80]
        if not shown or (len(shown) == 1 and shown[0].name == prefix):
            self.hide()
            return False
        self.shown = shown
        self.show_list(prefix)
        return True

    def _colors(self):
        t = self.t or {}
        return (t.get("gutter_bg", "#f3f3f3"), t.get("fg", "#000000"), t.get("select", "#cce"),
                t.get("comment", "#777777"), t.get("defname", "#0066cc"))

    def show_list(self, prefix):
        t = self.popup_text
        bg, fg, sel, dim, accent = self._colors()
        if self.popup is None:
            win = tk.Toplevel(self.app.root)
            win.withdraw()
            win.overrideredirect(True)
            self._keep_keys_in_editor(win)
            win.configure(bg=accent, padx=1, pady=1)
            box = tk.Frame(win, bg=bg)
            box.pack(fill="both", expand=True)
            lb = tk.Listbox(box, height=8, width=44, bg=bg, fg=fg, relief="flat",
                            selectbackground=sel, selectforeground=fg, highlightthickness=0,
                            activestyle="none", font=self.app.font, takefocus=0,
                            exportselection=False)
            lb.pack(fill="both", expand=True)
            detail = tk.Label(box, anchor="w", justify="left", bg=bg, fg=dim,
                              font=self.app.ui_font, wraplength=480)
            detail.pack(fill="x", padx=4, pady=(0, 2))
            lb.bind("<Button-1>", self._click)
            lb.bind("<MouseWheel>", lambda e: None)
            win.lb, win.detail = lb, detail
            self.popup = win
        lb = self.popup.lb
        lb.delete(0, "end")
        width = max(len(it.name) for it in self.shown)
        width = min(max(width, 12), 40)
        for it in self.shown:
            lb.insert("end", f" {it.name:<{width}}  {it.kind}")
        lb.configure(height=min(10, len(self.shown)), width=width + 12)
        lb.selection_clear(0, "end")
        lb.selection_set(0)
        lb.see(0)
        self._describe(0)
        # place it under the start of the word being typed
        t.update_idletasks()
        box = t.bbox(f"insert-{len(prefix)}c") or t.bbox("insert")
        if not box:
            self.hide()
            return
        x = t.winfo_rootx() + box[0]
        y = t.winfo_rooty() + box[1] + box[3] + 2
        self.popup.update_idletasks()
        h = self.popup.winfo_reqheight()
        if y + h > t.winfo_screenheight() - 40:
            y = t.winfo_rooty() + box[1] - h - 2
        self.popup.geometry(f"+{x}+{y}")
        self.popup.deiconify()
        self.popup.lift()

    def _describe(self, i):
        if self.popup is None or not 0 <= i < len(self.shown):
            return
        it = self.shown[i]
        first_doc = (it.doc or "").strip().split("\n")[0][:160]
        text = shown_safely(it.detail or it.name)[:200]
        if first_doc:
            text += "\n" + shown_safely(first_doc)
        self.popup.detail.configure(text=text)
        self.app.announce(f"{it.name}, {it.kind}")

    def move(self, step):
        lb = self.popup.lb
        cur = lb.curselection()
        i = max(0, min(len(self.shown) - 1, (cur[0] if cur else 0) + step))
        lb.selection_clear(0, "end")
        lb.selection_set(i)
        lb.see(i)
        self._describe(i)

    def _click(self, e):
        i = self.popup.lb.nearest(e.y)
        self.popup.lb.selection_clear(0, "end")
        self.popup.lb.selection_set(i)
        self.accept()
        return "break"

    def accept(self):
        if self.popup is None:
            return
        cur = self.popup.lb.curselection()
        if not cur:
            self.hide()
            return
        it = self.shown[cur[0]]
        t = self.popup_text
        prefix = self.current_prefix()
        # also replace the rest of a word the cursor is in the middle of
        after = re.match(r"\w*", t.get("insert", "insert lineend")).group()
        line_before = t.get("insert linestart", f"insert-{len(prefix)}c")
        self.hide()
        t.edit_separator()
        t.delete(f"insert-{len(prefix)}c", f"insert+{len(after)}c")
        t.insert("insert", it.name)
        app = self.app
        doc = getattr(self, "doc", None) or app.doc
        snip = None
        if app.config.get("snippets_tab", True) and not after:
            snip = app.snippets.match(t, doc.lang if doc else "python")
        if snip and snip[0] == it.name:
            # a word with a snippet (for, def, class, ...): expand it, as Tab would
            app.snippets.insert(t, snip[2], replace_chars=len(it.name),
                                path=doc.path if doc else None)
        elif self.wants_brackets(it, line_before, t.get("insert")):
            params = required_params(it)
            if params:
                # the parameters to fill in, as placeholders: type over each, Tab to the next
                body = it.name + "(" + ", ".join(
                    f"${{{n}:{p}}}" for n, p in enumerate(params, 1)) + ")$0"
                app.snippets.insert(t, body, replace_chars=len(it.name),
                                    path=doc.path if doc else None)
            else:
                t.insert("insert", "()")
                if takes_arguments(it):
                    t.mark_set("insert", "insert-1c")   # type the arguments next
        t.edit_separator()
        t.see("insert")
        t.focus_set()
        app.after_cursor_move()

    @staticmethod
    def wants_brackets(it, line_before, next_char):
        """Functions, methods and classes get () when chosen, except where they're named
        rather than called."""
        if it.kind not in ("function", "method", "class") or next_char == "(":
            return False
        b = line_before
        if re.match(r"\s*(import|from)\b", b) or b.rstrip().endswith("@") or \
                b.endswith(("@", ".@")):
            return False
        if it.kind == "class" and (
                re.match(r"\s*(except|class)\b", b) or re.search(r"(:|->)\s*$", b)
                or re.search(r"\b(isinstance|issubclass)\(", b)
                or re.search(r"\[\s*$|,\s*$", b) and re.search(r"[:\[]", b)):
            return False
        return True

    def hide(self):
        if self._job:
            self.app.root.after_cancel(self._job)
            self._job = None
        self.gen += 1
        if self.popup is not None:
            try:
                self.popup.destroy()
            except tk.TclError:
                pass
            self.popup = None

    def _focus_gone(self):
        f = self.app.root.focus_get()
        if f is None or f is not self.popup_text:
            self.hide()

    # --------------------------------------------------------------- hover help
    def on_motion(self, doc, t, e):
        if not self.is_python(doc) or self.popup is not None:
            return
        idx = t.index(f"@{e.x},{e.y}")
        box = t.bbox(idx)
        word = None
        if box and box[0] <= e.x < box[0] + max(box[2], 1) and box[1] <= e.y < box[1] + box[3]:
            ws, we = t.index(f"{idx} wordstart"), t.index(f"{idx} wordend")
            w = t.get(ws, we)
            if pyintel.IDENT.match(w) and not w[0].isdigit():
                word = (str(t), ws)
        if word == self._hover_at:
            return
        self._hover_at = word
        self.hide_tip(keep_target=True)
        if word is None:
            return
        if any(tag in ("comment", "string") for tag in t.tag_names(idx)):
            return
        self._hover_job = self.app.root.after(
            550, lambda: self.help_at(doc, t, idx, (e.x_root, e.y_root), word))

    def help_at(self, doc, t, index, where=None, hover_key=None, keyboard=False):
        """Show help for the name at `index` (by the mouse, or below the cursor)."""
        self._hover_job = None
        if not self.is_python(doc) or not t.winfo_exists():
            return
        src, line, col, path, project = self._snapshot(doc, t, index)
        gen = self.gen

        def work():
            return self._intel(doc, src, path, project, line).lookup(line, col)

        def done(item):
            if gen != self.gen or not t.winfo_exists():
                return
            if hover_key is not None and self._hover_at != hover_key:
                return
            if item is None:
                if keyboard:
                    self.app.flash_status("No help found for that.", 3)
                return
            if where is None:
                box = t.bbox(index) or (0, 0, 0, 0)
                pos = (t.winfo_rootx() + box[0], t.winfo_rooty() + box[1] + box[3] + 4)
            else:
                pos = (where[0] + 12, where[1] + 18)
            self.show_tip(item, pos, keyboard)
        self.worker.submit(work, done)

    def help_here(self):
        """Ctrl+K: help for the name at the cursor."""
        if self.typing_elsewhere():
            return
        doc, t = self.app.doc, self.app.text if self.app.doc else None
        if not self.is_python(doc):
            self.app.flash_status("Help for names works in Python files.", 3)
            return
        index = t.index("insert")
        if not re.match(r"\w", t.get(index)) and re.match(r"\w", t.get(f"{index}-1c")):
            index = t.index(f"{index}-1c")
        self.help_at(doc, t, index, keyboard=True)

    def tip_text(self, item):
        where = ""
        if item.where:
            path, line = item.where
            if path == "stdlib":
                where = f"From Python's standard library ({line})."
            elif path:
                proj = self.project_dir()
                shown = os.path.relpath(path, proj) if proj and os.path.realpath(
                    path).startswith(os.path.realpath(proj) + os.sep) else path
                where = f"Defined in {shown}, line {line}."
            else:
                where = f"Defined on line {line}."
        elif item.kind != "keyword":
            where = "Built into Python."
        doc_lines = (item.doc or "").strip().split("\n")
        body = "\n".join(shown_safely(l) for l in doc_lines[:14])
        if len(doc_lines) > 14:
            body += "\n…"
        return shown_safely(item.detail or item.name), item.kind, body, where

    def show_tip(self, item, pos, keyboard=False):
        self.hide_tip(keep_target=True)
        bg, fg, _sel, dim, accent = self._colors()
        head, kind, body, where = self.tip_text(item)
        win = tk.Toplevel(self.app.root)
        win.withdraw()
        win.overrideredirect(True)
        self._keep_keys_in_editor(win)
        win.configure(bg=accent, padx=1, pady=1)
        box = tk.Frame(win, bg=bg, padx=8, pady=6)
        box.pack(fill="both", expand=True)
        tk.Label(box, text=head, anchor="w", justify="left", bg=bg, fg=fg,
                 font=self.app.font, wraplength=560).pack(fill="x")
        tk.Label(box, text=kind + (f" · {where}" if where else ""), anchor="w", bg=bg, fg=dim,
                 font=self.app.ui_font, wraplength=560, justify="left").pack(fill="x")
        if body:
            tk.Label(box, text=body, anchor="w", justify="left", bg=bg, fg=fg,
                     font=self.app.ui_font, wraplength=560).pack(fill="x", pady=(4, 0))
        hint = "F12 goes to it" if item.where and item.where[0] != "stdlib" else ""
        if keyboard:
            hint = (hint + " · " if hint else "") + "Escape closes"
        if hint:
            tk.Label(box, text=hint, anchor="w", bg=bg, fg=dim,
                     font=self.app.ui_font).pack(fill="x", pady=(4, 0))
        win.update_idletasks()
        x = min(pos[0], win.winfo_screenwidth() - win.winfo_reqwidth() - 8)
        y = pos[1]
        if y + win.winfo_reqheight() > win.winfo_screenheight() - 40:
            y = max(0, pos[1] - win.winfo_reqheight() - 30)
        win.geometry(f"+{max(0, x)}+{y}")
        win.deiconify()
        win.lift()
        win.item = item
        self.tip = win
        win.keyboard = keyboard           # any key closes it
        if keyboard:
            self.app.announce(f"{head}. {kind}. {where} {body[:400]}")

    def _keep_keys_in_editor(self, win):
        """Pop-ups never keep the keyboard: on desktops where focus follows the mouse, one
        that opens under the pointer would otherwise take your typing."""
        def back(_e):
            t = self.app.text if self.app.doc else None
            if t is not None and t.winfo_exists():
                t.focus_set()
        win.bind("<FocusIn>", back)

    def on_leave(self, e):
        """The mouse left the editor: close hover help, unless Ctrl+K opened it or the
        mouse only moved onto the help itself (it can open under the pointer)."""
        tip = self.tip
        if tip is not None:
            if getattr(tip, "keyboard", False):
                return
            try:
                over = tip.winfo_containing(e.x_root, e.y_root)
            except (tk.TclError, KeyError):
                over = None
            if over is not None and str(over).startswith(str(tip)):
                return
        self.hide_tip()

    def hide_tip(self, keep_target=False):
        if self._hover_job:
            self.app.root.after_cancel(self._hover_job)
            self._hover_job = None
        if not keep_target:
            self._hover_at = None
        if self.tip is not None:
            try:
                self.tip.destroy()
            except tk.TclError:
                pass
            self.tip = None

    # ---------------------------------------------------------- go to definition
    def ctrl_click(self, doc, t, e):
        if not self.is_python(doc):
            return None            # Tk's usual Ctrl+Click
        t.mark_set("insert", f"@{e.x},{e.y}")
        t.focus_set()
        self.go_to_definition()
        return "break"

    def go_to_definition(self):
        if self.typing_elsewhere():
            return
        app = self.app
        doc = app.doc
        if not self.is_python(doc):
            app.flash_status("Go to Definition works in Python files.", 3)
            return
        t = app.text
        index = t.index("insert")
        if not re.match(r"\w", t.get(index)) and re.match(r"\w", t.get(f"{index}-1c")):
            index = t.index(f"{index}-1c")
        src, line, col, path, project = self._snapshot(doc, t, index)
        name = t.get(f"{index} wordstart", f"{index} wordend")
        app.flash_status("Looking…", 2)

        def work():
            return self._intel(doc, src, path, project, line).definition(line, col)

        def done(found):
            if not t.winfo_exists():
                return
            if not found:
                app.flash_status(f"Couldn't find where “{name}” is defined.", 5)
                return
            if found[0] == "builtin":
                app.flash_status(f"“{name}” is built into Python, so there's no file to "
                                 "open. Here's its help instead.", 6)
                box = t.bbox(index) or (0, 0, 0, 0)
                self.show_tip(found[1], (t.winfo_rootx() + box[0],
                                         t.winfo_rooty() + box[1] + box[3] + 4), True)
                return
            target, tline = found
            self.back.append((doc, doc.path, t.index("insert")))
            del self.back[:-50]
            self.jump(target, tline, name)
        self.worker.submit(work, done)

    def jump(self, path, line, name):
        app = self.app
        if path and (not app.doc or os.path.realpath(path) != os.path.realpath(app.doc.path or
                                                                               "")):
            if not os.path.isfile(path):
                app.flash_status("That file isn't there any more.", 4)
                return
            app.open_file(path)
            proj = self.project_dir()
            inside = proj and os.path.realpath(path).startswith(os.path.realpath(proj) + os.sep)
            if not inside:
                app.flash_status("This file is part of Python or an installed package, not "
                                 "your project: take care if you change it. Alt+Left goes "
                                 "back.", 8)
        app.goto_line(line)
        t = app.text
        text_line = t.get(f"{line}.0", f"{line}.0 lineend")
        m = re.search(r"\b" + re.escape(name) + r"\b", text_line)
        if m:
            t.mark_set("insert", f"{line}.{m.start()}")
            t.see("insert")
            app.after_cursor_move()

    def go_back(self):
        app = self.app
        while self.back:
            doc, path, index = self.back.pop()
            if doc in app.docs:
                app.switch_to(doc)
            elif path and os.path.isfile(path):
                app.open_file(path)
            else:
                continue
            t = app.text
            t.mark_set("insert", index)
            t.see("insert")
            t.focus_set()
            app.after_cursor_move()
            return
        app.flash_status("Nowhere to go back to.", 3)

    # ------------------------------------------------------------- rename
    def rename(self, new_name=None):
        if self.typing_elsewhere():
            return
        app = self.app
        doc = app.doc
        if not self.is_python(doc):
            app.flash_status("Rename Symbol works in Python files.", 3)
            return
        self.hide()
        self.hide_tip()
        t = doc.text
        view = app.text
        index = view.index("insert")
        if not re.match(r"\w", view.get(index)) and re.match(r"\w", view.get(f"{index}-1c")):
            index = view.index(f"{index}-1c")
        old = view.get(f"{index} wordstart", f"{index} wordend")
        if not pyintel.IDENT.match(old) or old[0].isdigit():
            app.flash_status("Put the cursor on a name first.", 4)
            return
        if new_name is None:
            new_name = simpledialog.askstring("Rename Symbol", f"Rename “{old}” to:",
                                              initialvalue=old, parent=app.root)
        if not new_name or new_name.strip() == old:
            return
        new_name = new_name.strip()
        src, line, col, path, project = self._snapshot(doc, view, index)
        open_texts = {}
        for d in app.docs:
            if d.path and d is not doc:
                open_texts[os.path.realpath(d.path)] = d.text.get("1.0", "end-1c")
        app.flash_status("Working out what to rename…", 3)

        def work():
            return pyintel.plan_rename(src, path, project, line, col, new_name, open_texts)

        def done(plan):
            if plan is None:
                app.flash_status("Rename didn't work here.", 4)
                return
            if plan.problem:
                app.flash_status(plan.problem, 7)
                return
            if not plan.count():
                app.flash_status(f"Nothing to rename for “{old}”.", 4)
                return
            if t.get("1.0", "end-1c") != src:
                app.flash_status("The file changed while PyEditor was working; press F2 "
                                 "again.", 5)
                return
            others = [p for p in plan.edits if p is not None]
            if others and not self.confirm(plan, old, new_name, src):
                return
            self.apply(doc, plan, old, new_name, src)
        self.worker.submit(work, done)

    def confirm(self, plan, old, new_name, src):
        """Show every change before renaming in other files. True to go ahead."""
        app = self.app
        bg, fg, sel, dim, accent = self._colors()
        win = tk.Toplevel(app.root)
        win.title("Rename Symbol")
        win.transient(app.root)
        win.configure(bg=bg, padx=12, pady=10)
        files = len(plan.edits)
        auto = getattr(app, "auto_save_var", None)
        note = ("\nOther files are changed in tabs. Auto Save is on, so they'll be saved; "
                "Ctrl+Z in each tab still undoes it." if auto is not None and auto.get() else
                "\nOther files are changed in tabs and not saved, so you can check them and "
                "undo (Ctrl+Z) before saving.")
        tk.Label(win, text=f"Rename “{old}” to “{new_name}”: {plan.count()} change"
                 f"{'s' if plan.count() != 1 else ''} in {files} file{'s' if files != 1 else ''}."
                 + note,
                 anchor="w", justify="left", bg=bg, fg=fg, font=app.ui_font,
                 wraplength=620).pack(fill="x")
        lb = tk.Listbox(win, height=14, width=90, bg=bg, fg=fg, relief="flat",
                        selectbackground=sel, selectforeground=fg, highlightthickness=1,
                        font=app.font, activestyle="none")
        lb.pack(fill="both", expand=True, pady=8)
        proj = self.project_dir()
        for p, spots in plan.edits.items():
            text = src if p is None else plan.sources.get(p, "")
            lines = text.split("\n")
            name = (app.doc.name if p is None else
                    os.path.relpath(p, proj) if proj else os.path.basename(p))
            for ln, _c in sorted(spots):
                body = lines[ln - 1].strip() if ln <= len(lines) else ""
                lb.insert("end", f"{name}:{ln}   {shown_safely(body)[:110]}")
        result = {"ok": False}
        row = tk.Frame(win, bg=bg)
        row.pack(fill="x")

        def go(ok):
            result["ok"] = ok
            win.destroy()
        tk.Button(row, text="Rename", command=lambda: go(True), default="active").pack(
            side="right")
        tk.Button(row, text="Cancel", command=lambda: go(False)).pack(side="right", padx=6)
        win.bind("<Return>", lambda e: go(True))
        win.bind("<Escape>", lambda e: go(False))
        win.protocol("WM_DELETE_WINDOW", lambda: go(False))
        lb.focus_set()
        app.announce(f"Rename {old} to {new_name}: {plan.count()} changes in {files} files. "
                     "Enter renames, Escape cancels.")
        app.rename_dialog = win          # handle for tests
        win.wait_window()
        app.rename_dialog = None
        return result["ok"]

    def _apply_edits(self, t, spots, old, new_name):
        """Rename at each (line, col), last first, as one undo step. False if the text there
        isn't the old name (so nothing is changed)."""
        for ln, col in spots:
            if t.get(f"{ln}.{col}", f"{ln}.{col + len(old)}") != old:
                return False
        undo = t.cget("autoseparators")
        t.configure(autoseparators=False)
        t.edit_separator()
        try:
            for ln, col in sorted(spots, reverse=True):
                t.delete(f"{ln}.{col}", f"{ln}.{col + len(old)}")
                t.insert(f"{ln}.{col}", new_name)
        finally:
            t.edit_separator()
            t.configure(autoseparators=undo)
        return True

    def apply(self, doc, plan, old, new_name, src):
        app = self.app
        t = doc.text
        if t.get("1.0", "end-1c") != src:
            app.flash_status("The file changed while you were deciding; press F2 again.", 5)
            return
        here = app.text.index("insert")
        changed_files = 0
        skipped = []
        for p, spots in plan.edits.items():
            if p is None:
                continue
            want = plan.sources.get(p)
            target = next((d for d in app.docs if d.path and
                           os.path.realpath(d.path) == os.path.realpath(p)), None)
            if target is None:
                app.open_file(p)
                target = next((d for d in app.docs if d.path and
                               os.path.realpath(d.path) == os.path.realpath(p)), None)
            if target is None or target.text.get("1.0", "end-1c") != want or \
                    not self._apply_edits(target.text, spots, old, new_name):
                skipped.append(os.path.basename(p))
                continue
            changed_files += 1
            target.text.event_generate("<<Change>>")
        if plan.edits.get(None):
            self._apply_edits(t, plan.edits[None], old, new_name)
            t.event_generate("<<Change>>")
        if doc in app.docs:
            app.switch_to(doc)
            view = app.text
            view.mark_set("insert", here)
            view.see("insert")
            view.focus_set()
        n = plan.count()
        msg = f"Renamed “{old}” to “{new_name}” in {n} place{'s' if n != 1 else ''}"
        if changed_files:
            auto = getattr(app, "auto_save_var", None)
            msg += (f", including {changed_files} other file{'s' if changed_files != 1 else ''}"
                    + (" (open in tabs)" if auto is not None and auto.get()
                       else " (open in tabs, not saved yet)"))
        msg += ". Ctrl+Z undoes it."
        if skipped:
            msg += f" Skipped (changed since): {', '.join(skipped)}."
        app.flash_status(msg, 8)
        app.after_cursor_move()
