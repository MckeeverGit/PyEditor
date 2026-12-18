"""PyEditor's step-through debugger for Python (dbgchild.py is the half inside your
program).

- Breakpoints: F9, or click beside a line number. A red ● shows them. They move with the
  line when you add or remove lines above them.
- Run (F5) with breakpoints pauses at them; Run > Step Through from the Start (F11) pauses
  at the first line.
- Pause (F8) stops a running program at the next line of your code, even one with no
  breakpoints (a loop that never ends, say).
- While paused: F5 continue, F10 step over, F11 step into, Shift+F11 step out,
  Shift+F5 stop. The DEBUGGER tab shows where you are (the call stack) and the
  variables, which you can open up to see inside lists, dictionaries and objects; the
  Evaluate box works out an expression right there.
- Breakpoints are remembered for each file between sessions, and changing them while the
  program runs takes effect at once.
"""
import json
import os
import threading
import tkinter as tk
from tkinter import ttk

import dbgpipes
import secretguard
from findreplace import visible

SUPPORTED = True        # Linux and Mac: pass_fds; Windows: a handle list (dbgpipes.py)
MAX_MESSAGE = 4_000_000
MAX_SAVED_FILES = 300   # breakpoints remembered for at most this many files


def shown(text):
    return visible(secretguard.redact_text(str(text)))


# ---------------------------------------------------------------- breakpoints
class Breakpoints:
    """Breakpoints are marks in the text, so they move with their line as you edit."""

    def __init__(self, app):
        self.app = app
        self.n = 0

    def marks(self, doc):
        return [m for m in doc.text.mark_names() if m.startswith("bp:")]

    def lines(self, doc):
        out = set()
        for m in self.marks(doc):
            try:
                out.add(int(doc.text.index(m).split(".")[0]))
            except tk.TclError:
                pass
        return sorted(out)

    def has(self, doc, line):
        return line in self.lines(doc)

    def toggle(self, doc, line):
        if doc.lang != "python":
            self.app.flash_status("Breakpoints work in Python files.", 3)
            return
        t = doc.text
        here = [m for m in self.marks(doc) if int(t.index(m).split(".")[0]) == line]
        if here:
            for m in here:
                t.mark_unset(m)
            self.app.announce(f"Breakpoint removed, line {line}")
        else:
            self.n += 1
            name = f"bp:{self.n}"
            t.mark_set(name, f"{line}.0")
            t.mark_gravity(name, "left")
            self.app.announce(f"Breakpoint set, line {line}")
        doc.gutter.redraw()
        self.app.redraw_extra_gutters(doc)
        self.remember(doc)
        self.app.debug.breaks_changed()

    def clear_all(self):
        for d in self.app.docs:
            for m in self.marks(d):
                d.text.mark_unset(m)
            d.gutter.redraw()
            self.app.redraw_extra_gutters(d)
            self.remember(d, save=False)
        self.app.save_config()
        self.app.debug.breaks_changed()

    def restore(self, doc, lines):
        """Put breakpoints back on these lines (after the whole text was replaced)."""
        for m in self.marks(doc):
            doc.text.mark_unset(m)
        last = int(doc.text.index("end-1c").split(".")[0])
        for line in lines:
            if line <= last:
                self.n += 1
                doc.text.mark_set(f"bp:{self.n}", f"{line}.0")
                doc.text.mark_gravity(f"bp:{self.n}", "left")

    # -- remembered between sessions (in PyEditor's settings, which only you can read)
    def saved(self):
        """{file: [lines]} from the settings, checked (the file could have been edited)."""
        raw = self.app.config.get("breakpoints")
        out = {}
        if isinstance(raw, dict):
            for path, lines in list(raw.items())[-MAX_SAVED_FILES:]:
                if isinstance(path, str) and os.path.isabs(path) and isinstance(lines, list):
                    good = sorted({n for n in lines if isinstance(n, int) and
                                   not isinstance(n, bool) and 0 < n < 10_000_000})[:500]
                    if good:
                        out[path] = good
        return out

    def remember(self, doc, save=True):
        """Store this file's breakpoints (or forget them if it has none)."""
        if not doc.path or doc.lang != "python":
            return
        saved = self.saved()
        path = os.path.abspath(doc.path)
        lines = self.lines(doc)
        saved.pop(path, None)             # re-added at the end: newest last
        if lines:
            saved[path] = lines
        while len(saved) > MAX_SAVED_FILES:
            saved.pop(next(iter(saved)))
        self.app.config["breakpoints"] = saved
        if save:
            self.app.save_config()

    def bring_back(self, doc):
        """After opening a file: put back the breakpoints it had last time."""
        if not doc.path or doc.lang != "python":
            return
        lines = self.saved().get(os.path.abspath(doc.path))
        if lines:
            self.restore(doc, lines)
            doc.gutter.redraw()
            self.app.redraw_extra_gutters(doc)

    def all(self):
        """{file: [lines]} for every open Python file with a name."""
        out = {}
        for d in self.app.docs:
            if d.path and d.lang == "python":
                lines = self.lines(d)
                if lines:
                    out[os.path.abspath(d.path)] = lines
        return out


# ---------------------------------------------------------------- one debug run
class Session:
    def __init__(self, app, proc, to_child, from_child, loud=True):
        self.app = app
        self.proc = proc
        self.to_child = os.fdopen(to_child, "w", encoding="utf-8")
        self.from_child = from_child
        self.state = "running"              # running / paused / ended
        self.loud = loud                    # started for breakpoints or stepping
        self.pausing = False                # Pause pressed, waiting for the program
        self.frames = []
        self.frame = 0
        self.shown_frame = None             # whose variables are in the list now
        self.var_rows = {}                  # vars tree id -> (frame, path)
        self.pending = {}                   # expand request id -> tree id
        self.req = 0
        self.lock = threading.Lock()
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self):
        f = os.fdopen(self.from_child, "r", encoding="utf-8", errors="replace")
        while True:
            try:
                line = f.readline(MAX_MESSAGE)
            except (OSError, ValueError):
                break
            if not line:
                break
            if not line.endswith("\n"):
                # far too long: skip the rest of it
                while line and not line.endswith("\n"):
                    line = f.readline(MAX_MESSAGE)
                continue
            try:
                msg = json.loads(line)
            except ValueError:
                continue
            if isinstance(msg, dict):
                self.app._queue.put((self.app.debug.on_event, (self, msg)))
        try:
            f.close()
        except OSError:
            pass
        self.app._queue.put((self.app.debug.on_event, (self, {"ev": "ended"})))

    def send(self, msg):
        try:
            with self.lock:
                self.to_child.write(json.dumps(msg) + "\n")
                self.to_child.flush()
            return True
        except (OSError, ValueError):
            return False

    def close(self):
        self.state = "ended"
        try:
            self.to_child.close()
        except (OSError, ValueError):
            pass


# ---------------------------------------------------------------- the debugger
class Debug:
    def __init__(self, app):
        self.app = app
        self.bps = Breakpoints(app)
        self.session = None
        self.toolbar = None
        self.eval_row = None

    # -- the DEBUGGER tab's extra parts (made once the tab exists)
    def build(self, left, right):
        app = self.app
        bar = tk.Frame(left)
        self.toolbar = bar
        self.state_lbl = tk.Label(bar, anchor="w", font=app.ui_font)
        self.state_lbl.pack(side="left", padx=(4, 10))
        self.btns = {}
        for key, text, func in (("pause", "⏸ Pause (F8)", self.pause),
                                ("continue", "▶ Continue (F5)", self.cont),
                                ("next", "⤼ Step Over (F10)", self.step_over),
                                ("step", "↓ Step Into (F11)", self.step_into),
                                ("return", "↑ Step Out (Shift+F11)", self.step_out),
                                ("stop", "■ Stop (Shift+F5)", app.stop)):
            b = tk.Button(bar, text=text, command=func, relief="flat", bd=0, padx=6,
                          font=app.ui_font, cursor="hand2")
            b.pack(side="left", padx=1)
            self.btns[key] = b
        row = tk.Frame(right)
        self.eval_row = row
        tk.Label(row, text="Evaluate:", font=app.ui_font).pack(side="left", padx=(4, 4))
        self.eval_var = tk.StringVar()
        self.eval_entry = tk.Entry(row, textvariable=self.eval_var, font=app.font,
                                   relief="flat", highlightthickness=1)
        self.eval_entry.pack(side="left", fill="x", expand=True)
        self.eval_entry.bind("<Return>", lambda e: self.evaluate())
        self.eval_out = tk.Label(right, anchor="w", justify="left", font=app.font,
                                 wraplength=600)
        tv = app.vars_tv
        tv.bind("<<TreeviewOpen>>", self.on_open, add="+")

    def apply_theme(self, t):
        if not self.toolbar:
            return
        bg, fg = t["gutter_bg"], t["fg"]
        for w in (self.toolbar, self.state_lbl, self.eval_row) + tuple(
                self.eval_row.winfo_children()):
            try:
                w.configure(bg=bg, fg=fg) if not isinstance(w, tk.Frame) else w.configure(bg=bg)
            except tk.TclError:
                pass
        self.eval_entry.configure(bg=t["bg"], fg=fg, insertbackground=t["cursor"],
                                  highlightbackground=t["gutter_fg"],
                                  highlightcolor=t["defname"])
        self.eval_out.configure(bg=bg, fg=fg)
        for key, b in self.btns.items():
            color = t["error"] if key == "stop" else t["string"] if key == "continue" else fg
            b.configure(bg=bg, fg=color, activebackground=t["select"], activeforeground=color,
                        disabledforeground=t["gutter_fg"])

    def show_controls(self, show):
        if not self.toolbar:
            return
        if show and not self.toolbar.winfo_manager():
            # packed before what's already there, so the lists don't take all the room
            self.toolbar.pack(side="top", fill="x", before=self.toolbar.master.pack_slaves()[0])
            first = self.eval_row.master.pack_slaves()[0]
            self.eval_row.pack(side="bottom", fill="x", pady=2, before=first)
            self.eval_out.pack(side="bottom", fill="x", after=self.eval_row)
        elif not show and self.toolbar.winfo_manager():
            self.toolbar.pack_forget()
            self.eval_row.pack_forget()
            self.eval_out.pack_forget()
            self.eval_out.configure(text="")
        self.update_buttons()

    def update_buttons(self):
        paused = self.paused()
        running = self.active() and not paused
        for key, b in self.btns.items():
            on = key == "stop" or (running if key == "pause" else paused)
            b.configure(state="normal" if on else "disabled")
        s = self.session
        if s is None:
            text = ""
        elif paused:
            fr = s.frames[0] if s.frames else {}
            text = f"⏸ Paused at {os.path.basename(fr.get('file', '?'))}:{fr.get('line', '?')}"
        elif s.pausing:
            text = "⏸ Pausing…"
        else:
            text = "▶ Running…"
        self.state_lbl.configure(text=text)
        if hasattr(self.app, "update_pause_button"):
            self.app.update_pause_button()

    # -- state
    def active(self):
        return self.session is not None and self.session.state != "ended"

    def paused(self):
        return self.session is not None and self.session.state == "paused"

    def breaks_changed(self):
        """Breakpoints apply at once: a running program gets them now, a paused one with
        the next step."""
        s = self.session
        if s is not None and s.state == "running":
            s.send({"breaks": self.bps.all()})

    # -- starting (called by app.run)
    def wants_debug(self, doc, step):
        """Every Python run goes through the debugger, so Pause works on any program (with
        no breakpoints it costs nothing: it stops watching lines once the program starts)."""
        return SUPPORTED and doc.lang == "python"

    def prepare(self):
        """Pipes for a debug run: (Popen arguments, env additions, finish)."""
        pipes = dbgpipes.ParentPipes()
        env = {"PYEDITOR_DEBUG": pipes.env_value}

        def started(proc, doc, step):
            pipes.started(proc is not None)
            if proc is None:
                return
            loud = bool(step or self.bps.all())
            self.session = Session(self.app, proc, pipes.to_child, pipes.from_child, loud)
            root = self.app.project_dir if self.app.project_dir and os.path.isdir(
                self.app.project_dir) else os.path.dirname(os.path.abspath(doc.path))
            roots = [root, os.path.dirname(os.path.abspath(doc.path))]
            self.session.send({"cmd": "start", "breaks": self.bps.all(),
                               "stop_at_start": bool(step), "roots": roots})
            self.show_controls(True)
            if not loud:
                return
            self.app.write_output("🐞 Debugging: the program pauses at breakpoints (●). "
                                  "F10 steps over, F11 steps into, F5 continues.\n\n",
                                  "dim" if "dim" in self.app.output.tag_names() else None)
        return pipes.popen_kwargs(), env, started

    # -- events from the program
    def on_event(self, session, msg):
        if session is not self.session:
            return
        ev = msg.get("ev")
        if ev == "paused":
            frames = msg.get("frames")
            if not isinstance(frames, list) or not frames:
                return
            session.state = "paused"
            session.pausing = False
            session.frames = [f for f in frames if isinstance(f, dict)]
            session.frame = 0
            session.shown_frame = None
            self.show_where(session.frames[0], msg.get("reason"))
            self.app.refresh_debugger(force=True)
            self.show_vars(msg.get("vars") or [], 0)
            self.update_buttons()
        elif ev == "vars":
            if msg.get("frame") == session.frame:
                self.show_vars(msg.get("vars") or [], session.frame)
        elif ev == "children":
            iid = session.pending.pop(msg.get("id"), None)
            if iid is not None:
                self.fill_children(iid, msg.get("items") or [])
        elif ev == "eval":
            ok = msg.get("ok")
            self.eval_out.configure(text=("= " if ok else "⚠ ") + shown(msg.get("value", ""))[:600],
                                    fg=self.app._theme_cache["fg" if ok else "error"]
                                    if getattr(self.app, "_theme_cache", None) else None)
            self.app.announce(("equals " if ok else "") + str(msg.get("value", ""))[:300])
        elif ev == "ended":
            self.end()

    def show_where(self, fr, reason):
        app = self.app
        path, line = fr.get("file"), fr.get("line")
        if not isinstance(path, str) or not isinstance(line, int) or not path.endswith(".py") \
                or not os.path.isfile(path):
            return
        self.clear_marker()
        doc = app.open_file(path)
        doc = doc or app.doc
        if not doc:
            return
        app.goto_line(line)
        t = doc.text
        t.tag_remove("flash", "1.0", "end")
        t.tag_add("debug_line", f"{line}.0", f"{line}.0 lineend+1c")
        t.tag_raise("debug_line")
        t.tag_raise("sel")
        doc.debug_line = line
        doc.gutter.redraw()
        app.redraw_extra_gutters(doc)
        why = {"breakpoint": "at a breakpoint", "start": "at the start", "step": "",
               "pause": "(you pressed Pause)"}.get(reason, "")
        code = shown(fr.get("code", ""))
        app.flash_status(f"⏸ Paused {why} on line {line}: {code[:80]}    "
                         "F10 over · F11 into · Shift+F11 out · F5 continue", 3600)
        app.announce(f"Paused {why}, line {line}. {code}")
        app.show_panel("debugger")

    def clear_marker(self):
        for d in self.app.docs:
            if getattr(d, "debug_line", None):
                d.text.tag_remove("debug_line", "1.0", "end")
                d.debug_line = None
                d.gutter.redraw()
                self.app.redraw_extra_gutters(d)

    def show_vars(self, items, frame):
        s = self.session
        tv = self.app.vars_tv
        tv.delete(*tv.get_children())
        if s:
            s.var_rows = {}
            s.pending = {}
            s.shown_frame = frame
        for it in items:
            if isinstance(it, dict):
                self._insert_var("", it, frame, [str(it.get("name", "?"))])
        if not items:
            tv.insert("", "end", text="(no variables here yet)", values=("",))

    def _insert_var(self, parent, it, frame, path):
        tv = self.app.vars_tv
        name = shown(it.get("name", "?"))[:80]
        value = shown(it.get("value", ""))[:300]
        typ = shown(it.get("type", ""))[:40]
        iid = tv.insert(parent, "end", text=name, values=(f"{value}   ({typ})",))
        if it.get("kids"):
            tv.insert(iid, "end", text="…", values=("",))
            if self.session:
                self.session.var_rows[iid] = (frame, path)
        return iid

    def on_open(self, _e=None):
        s = self.session
        tv = self.app.vars_tv
        iid = tv.focus()
        if not self.paused() or iid not in s.var_rows:
            return
        kids = tv.get_children(iid)
        if len(kids) != 1 or tv.item(kids[0], "text") != "…":
            return
        frame, path = s.var_rows[iid]
        s.req += 1
        s.pending[s.req] = iid
        s.send({"cmd": "expand", "id": s.req, "frame": frame, "path": path})

    def fill_children(self, iid, items):
        tv = self.app.vars_tv
        if not tv.exists(iid):
            return
        tv.delete(*tv.get_children(iid))
        frame, path = self.session.var_rows.get(iid, (0, []))
        for i, it in enumerate(items):
            if isinstance(it, dict):
                self._insert_var(iid, it, frame, path + [i])
        if not items:
            tv.insert(iid, "end", text="(empty)", values=("",))

    def select_frame(self, n):
        s = self.session
        if not self.paused() or not 0 <= n < len(s.frames) or n == s.shown_frame:
            return
        s.frame = n
        s.send({"cmd": "vars", "frame": n})

    def evaluate(self):
        if not self.paused():
            self.eval_out.configure(text="Evaluate works while the program is paused.")
            return
        expr = self.eval_var.get().strip()
        if expr:
            self.session.send({"cmd": "eval", "frame": self.session.frame, "expr": expr})

    # -- commands
    def pause(self):
        """F8: stop the running program at the next line of your code."""
        s = self.session
        if s is None or s.state != "running":
            if not self.app.is_running():
                self.app.flash_status("Nothing is running. Pause is for a running Python "
                                      "program.", 4)
            elif self.paused():
                self.app.flash_status("The program is already paused.", 3)
            else:
                self.app.flash_status("Pause works for Python programs.", 4)
            return
        if not s.send({"cmd": "pause"}):
            return
        s.pausing = True
        self.app.flash_status("⏸ Pausing… it stops at the next line of your code that runs "
                              "(a program waiting for typing pauses after you press Enter).", 8)
        self.app.announce("Pausing")
        self.update_buttons()

    def _resume(self, cmd):
        if not self.paused():
            return False
        s = self.session
        s.state = "running"
        self.clear_marker()
        self.app.flash_status("▶ Running…", 2)
        self.update_buttons()
        if not s.send({"cmd": cmd, "breaks": self.bps.all()}):
            self.end()
        return True

    def cont(self):
        return self._resume("continue")

    def step_over(self):
        return self._resume("next")

    def step_into(self):
        return self._resume("step")

    def step_out(self):
        return self._resume("return")

    def end(self):
        s = self.session
        if s is None:
            return
        s.close()
        self.session = None
        self.clear_marker()
        self.show_controls(False)
        if getattr(self.app, "_flash_text", "").startswith("⏸"):
            self.app.flash_status("", 0)
        self.app.refresh_debugger(force=True)
