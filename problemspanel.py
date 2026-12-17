"""The PROBLEMS tab: Ruff's checks for every Python file in the project, not just the open
one. ✖ marks errors that would crash the program (syntax errors, names that don't
exist); ▲ marks warnings. Double-click (or Enter) opens the line. It refreshes by itself
when you save a file. Ruff only reads the files; nothing is run.
"""
import json
import os
import subprocess
import threading
import tkinter as tk
from tkinter import ttk

import secretguard
from findreplace import visible

CRASHES = {"invalid-syntax", "F821", "F822", "F823", "E999", "F632", "F706", "F704", "PLE0101"}
MAX_PROBLEMS = 5000


def shown(text):
    return visible(secretguard.redact_text(str(text)))


class ProblemsPanel:
    def __init__(self, app, parent):
        self.app = app
        self.frame = tk.Frame(parent)
        self.gen = 0
        self.running = False
        self.again = False
        self.checked = False             # run once, then refresh on every save
        self.rows = {}
        self.results = []
        ui = app.ui_font
        top = tk.Frame(self.frame)
        top.pack(fill="x", padx=6, pady=4)
        self.top = top
        self.go_btn = tk.Button(top, text="Check Project", font=ui, relief="flat", bd=0,
                                padx=10, cursor="hand2", command=self.check)
        self.go_btn.pack(side="left")
        self.errors_only = tk.BooleanVar(value=False)
        self.only_btn = tk.Checkbutton(top, text="Errors only", variable=self.errors_only,
                                       command=self.show, font=ui, relief="flat", bd=0,
                                       cursor="hand2")
        self.only_btn.pack(side="left", padx=8)
        self.status = tk.Label(top, text="Checks every Python file in the project folder.",
                               font=ui, anchor="w")
        self.status.pack(side="left", fill="x", expand=True, padx=6)
        body = tk.Frame(self.frame)
        body.pack(fill="both", expand=True)
        self.tree = ttk.Treeview(body, columns=("where",), show="tree", selectmode="browse")
        self.tree.column("where", width=90, stretch=False, anchor="e")
        sb = ttk.Scrollbar(body, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.tree.pack(fill="both", expand=True)
        self.tree.bind("<Double-Button-1>", self.open_selected)
        self.tree.bind("<Return>", self.open_selected)

    def root_dir(self):
        app = self.app
        if app.project_dir and os.path.isdir(app.project_dir):
            return app.project_dir
        if app.doc and app.doc.path:
            return os.path.dirname(app.doc.path)
        return None

    def check(self):
        """Run Ruff over the project in the background."""
        import formatter as code_formatter
        root = self.root_dir()
        if not root:
            self.status.configure(text="Open a folder first (File > Open Folder…).")
            return
        if os.path.realpath(root) in (os.path.realpath(os.path.expanduser("~")),
                                      os.path.abspath(os.sep)):
            self.status.configure(text="That's your whole home folder: open a project "
                                  "folder to check it.")
            return
        ruff = code_formatter.find_ruff()
        if not ruff:
            self.status.configure(text="The checker (Ruff) isn't installed yet: Edit > "
                                  "Format Document installs it.")
            return
        if self.running:
            self.again = True
            return
        self.running = True
        self.checked = True
        self.gen += 1
        gen = self.gen
        self.status.configure(text="Checking…")
        # files open with unsaved changes: check what's in the tab, not on disk
        unsaved = {os.path.realpath(d.path): d.text.get("1.0", "end-1c") for d in self.app.docs
                   if d.path and d.modified and d.path.endswith(".py")}

        def work():
            items = []
            try:
                r = subprocess.run(
                    [ruff, "check", "--output-format", "json", "--exit-zero", "--no-cache",
                     "--force-exclude", "--", root],
                    capture_output=True, text=True, timeout=90, cwd=root,
                    stdin=subprocess.DEVNULL,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
                items = json.loads(r.stdout or "[]")
            except (OSError, subprocess.SubprocessError, ValueError):
                items = None
            if items is not None:
                items = [it for it in items if isinstance(it, dict) and
                         os.path.realpath(str(it.get("filename"))) not in unsaved]
                for path, src in unsaved.items():
                    if not path.startswith(os.path.realpath(root) + os.sep):
                        continue
                    try:
                        r = subprocess.run(
                            [ruff, "check", "--output-format", "json", "--exit-zero",
                             "--no-cache", "--stdin-filename", path, "-"],
                            input=src, capture_output=True, text=True, timeout=20,
                            cwd=root, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
                        more = json.loads(r.stdout or "[]")
                        items += [dict(it, filename=path) for it in more
                                  if isinstance(it, dict)]
                    except (OSError, subprocess.SubprocessError, ValueError):
                        pass
            self.app._queue.put((self.done, (gen, root, items)))
        threading.Thread(target=work, daemon=True).start()

    def done(self, gen, root, items):
        self.running = False
        if gen != self.gen:
            return
        if items is None:
            self.status.configure(text="The check didn't finish (the project may be too big).")
        else:
            results = []
            for it in items[:MAX_PROBLEMS]:
                code = str(it.get("code") or "")
                msg = str(it.get("message") or "")
                loc = it.get("location") if isinstance(it.get("location"), dict) else {}
                row = loc.get("row") if isinstance(loc.get("row"), int) else 1
                col = loc.get("column") if isinstance(loc.get("column"), int) else 1
                path = str(it.get("filename") or "")
                friendly = self.app.LINT_FRIENDLY.get(code)
                if friendly:
                    import re
                    name = re.search(r"`([^`]+)`", msg)
                    msg = friendly.format(name=f"`{name.group(1)}`" if name else "This")
                crash = (not code) or code in CRASHES or "SyntaxError" in msg
                results.append({"file": path, "line": row, "col": col, "code": code,
                                "message": msg, "kind": "error" if crash else "warning"})
            results.sort(key=lambda r: (r["kind"] != "error", r["file"], r["line"]))
            self.results = results
            self.root = root
            self.show()
        if self.again:
            self.again = False
            self.check()

    def show(self):
        tv = self.tree
        tv.delete(*tv.get_children())
        self.rows = {}
        only = self.errors_only.get()
        files = {}
        for r in self.results:
            if only and r["kind"] != "error":
                continue
            files.setdefault(r["file"], []).append(r)
        errors = sum(r["kind"] == "error" for r in self.results)
        warns = len(self.results) - errors
        for f in sorted(files, key=lambda f: (not any(p["kind"] == "error" for p in files[f]),
                                              f.lower())):
            probs = files[f]
            rel = os.path.relpath(f, self.root) if os.path.isabs(f) else f
            e = sum(p["kind"] == "error" for p in probs)
            label = f"{shown(rel)}   " + (f"✖ {e}  " if e else "") + \
                (f"▲ {len(probs) - e}" if len(probs) - e else "")
            frow = tv.insert("", "end", text=label, open=bool(e) or len(files) <= 8)
            for p in sorted(probs, key=lambda p: (p["kind"] != "error", p["line"])):
                icon = "✖" if p["kind"] == "error" else "▲"
                code = f" ({p['code']})" if p["code"] and p["code"] != "invalid-syntax" else ""
                if p["code"] == "invalid-syntax":
                    p = dict(p, message="Syntax error: " + p["message"])
                iid = tv.insert(frow, "end", text=f"{icon} {shown(p['message'])[:200]}{code}",
                                values=(f"line {p['line']}",), tags=(p["kind"],))
                self.rows[iid] = p
        if not self.results:
            tv.insert("", "end", text="✓ No problems found in the project.")
            text = "✓ No problems found."
        else:
            text = (f"✖ {errors} error{'s' if errors != 1 else ''}, ▲ {warns} warning"
                    f"{'s' if warns != 1 else ''} in {len({r['file'] for r in self.results})} "
                    "files")
        self.status.configure(text=text)
        self.app.announce(text)

    def file_saved(self, path):
        """After a save: check again (if the tab has been used)."""
        if self.checked and path and path.endswith(".py"):
            if getattr(self, "_job", None):
                self.app.root.after_cancel(self._job)
            self._job = self.app.root.after(800, self.check)

    def open_selected(self, _e=None):
        sel = self.tree.selection()
        p = self.rows.get(sel[0]) if sel else None
        if p and p["file"].endswith(".py") and os.path.isfile(p["file"]):
            self.app.goto(p["file"], max(1, p["line"]))
        return "break"

    def apply_theme(self, t):
        bg, fg = t["gutter_bg"], t["fg"]
        for w in (self.frame, self.top, self.status):
            w.configure(bg=bg)
        self.status.configure(fg=fg)
        self.go_btn.configure(bg=t["select"], fg=fg, activebackground=t["select"],
                              activeforeground=fg)
        self.only_btn.configure(bg=bg, fg=fg, selectcolor=t["select"],
                                activebackground=t["select"], activeforeground=fg)
        self.tree.tag_configure("error", foreground=t["error"])
        self.tree.tag_configure("warning", foreground=t["decorator"])
