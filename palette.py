"""The Command Palette (Ctrl+Shift+P): every menu command in one searchable list.

Type part of a command's name (or its menu, like "fold" or "theme"), Up/Down to choose,
Enter to run it. Commands you used last are at the top. The list is read from the menus
each time, so it always matches them.
"""
import tkinter as tk


def _label(menu, i):
    try:
        return str(menu.entrycget(i, "label")).strip()
    except tk.TclError:
        return ""


def collect(menu, path=(), out=None, seen=None):
    """(path labels, accelerator, menu, index, kind) for every usable menu entry."""
    out = [] if out is None else out
    seen = set() if seen is None else seen
    if str(menu) in seen:
        return out
    seen.add(str(menu))
    try:
        post = menu.cget("postcommand")
        if post:
            menu.tk.eval(post)          # menus that fill themselves when opened
    except tk.TclError:
        pass
    try:
        last = menu.index("end")
    except tk.TclError:
        return out
    if last is None:
        return out
    for i in range(last + 1):
        kind = menu.type(i)
        if kind in ("separator", "tearoff"):
            continue
        label = _label(menu, i)
        if not label or label.startswith("("):     # "(Alt+Click adds a cursor…)" notes
            continue
        try:
            if str(menu.entrycget(i, "state")) == "disabled":
                continue
        except tk.TclError:
            continue
        if kind == "cascade":
            try:
                sub = menu.nametowidget(menu.entrycget(i, "menu"))
            except (tk.TclError, KeyError):
                continue
            collect(sub, path + (label,), out, seen)
        elif kind in ("command", "checkbutton", "radiobutton"):
            try:
                acc = str(menu.entrycget(i, "accelerator"))
            except tk.TclError:
                acc = ""
            out.append((path + (label,), acc, menu, i, kind))
    return out


class CommandPalette:
    def __init__(self, app):
        self.app = app
        self.recent = []            # " › " joined paths, most recent first
        self.win = None

    def open(self):
        app = self.app
        if self.win is not None and self.win.winfo_exists():
            self.win.lift()
            self.entry.focus_set()
            return self.win
        t = app._theme_cache or {}
        bg, fg = t.get("gutter_bg", "#f3f3f3"), t.get("fg", "#000")
        items = []
        for path, acc, menu, i, kind in collect(app.menus[0]):
            name = " › ".join(p for p in path)
            if kind == "checkbutton":
                try:
                    on = bool(menu.tk.globalgetvar(menu.entrycget(i, "variable")))
                except tk.TclError:
                    on = False
                name += "  (on)" if on else "  (off)"
            elif kind == "radiobutton":          # one of several choices: mark the current one
                try:
                    if str(menu.tk.globalgetvar(menu.entrycget(i, "variable"))) == \
                            str(menu.entrycget(i, "value")):
                        name += "  (chosen)"
                except tk.TclError:
                    pass
            items.append((name, acc, menu, i))
        win = tk.Toplevel(app.root)
        self.win = win
        win.title("Command Palette")
        win.transient(app.root)
        win.configure(bg=bg, padx=10, pady=8)
        tk.Label(win, text="Type to find a command, Enter to run it, Escape to close.",
                 anchor="w", bg=bg, fg=fg, font=app.ui_font).pack(fill="x")
        query = tk.StringVar()
        self.entry = tk.Entry(win, textvariable=query, bg=t.get("bg", "#fff"), fg=fg,
                              insertbackground=t.get("cursor", fg), relief="flat",
                              font=app.ui_font, highlightthickness=1,
                              highlightcolor=t.get("defname", "#06c"))
        self.entry.pack(fill="x", pady=6)
        lb = tk.Listbox(win, height=16, width=80, bg=t.get("bg", "#fff"), fg=fg,
                        relief="flat", selectbackground=t.get("select", "#ccf"),
                        selectforeground=fg, highlightthickness=0, font=app.ui_font,
                        activestyle="none", exportselection=False)
        lb.pack(fill="both", expand=True)
        self.lb = lb
        shown = []

        def refill(*_):
            words = query.get().lower().split()
            if words:
                hits = [it for it in items if all(w in it[0].lower() for w in words)]
                last = lambda it: it[0].lower().rsplit(" › ", 1)[-1]   # noqa: E731
                hits.sort(key=lambda it: (not last(it).startswith(words[0]),
                                          it[0] not in self.recent, len(it[0])))
            else:
                order = {name: n for n, name in enumerate(self.recent)}
                hits = sorted(items, key=lambda it: order.get(it[0], len(order)))
            shown[:] = hits
            lb.delete(0, "end")
            width = 64
            for name, acc, _m, _i in hits:
                lb.insert("end", f"{name:<{width}} {acc}" if acc else name)
            if hits:
                lb.selection_set(0)
                lb.see(0)
                app.announce(hits[0][0])

        def move(step):
            if not shown:
                return "break"
            cur = lb.curselection()
            i = max(0, min(len(shown) - 1, (cur[0] if cur else -1) + step))
            lb.selection_clear(0, "end")
            lb.selection_set(i)
            lb.see(i)
            app.announce(shown[i][0])
            return "break"

        def run(*_):
            cur = lb.curselection()
            if not shown or not cur:
                return "break"
            name, _acc, menu, i = shown[cur[0]]
            self.recent = [name] + [r for r in self.recent if r != name][:19]
            self.close()
            app.root.after_idle(lambda: menu.invoke(i))
            return "break"

        query.trace_add("write", refill)
        self.entry.bind("<Down>", lambda e: move(1))
        self.entry.bind("<Up>", lambda e: move(-1))
        self.entry.bind("<Next>", lambda e: move(10))
        self.entry.bind("<Prior>", lambda e: move(-10))
        self.entry.bind("<Return>", run)
        lb.bind("<Double-Button-1>", run)
        lb.bind("<Return>", run)
        win.bind("<Escape>", lambda e: self.close())
        win.protocol("WM_DELETE_WINDOW", self.close)
        refill()
        win.update_idletasks()
        x = app.root.winfo_rootx() + (app.root.winfo_width() - win.winfo_reqwidth()) // 2
        win.geometry(f"+{max(0, x)}+{app.root.winfo_rooty() + 60}")
        self.entry.focus_set()
        win.run = run                # handles for tests
        win.query = query
        return win

    def close(self):
        if self.win is not None:
            try:
                self.win.destroy()
            except tk.TclError:
                pass
            self.win = None
            if self.app.doc:
                self.app.text.focus_set()
