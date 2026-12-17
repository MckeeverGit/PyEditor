"""The TESTS tab: run your project's tests and see ✓ / ✗ for each one.

Uses pytest when it's installed for the project's Python, otherwise Python's own
unittest (test files named test*.py). Double-click a test (or press Enter) to open it;
a failed test opens at the line that failed. Running tests runs your project's code, so
it only happens when you ask (Run All Tests, Run This File, Run Failed).
"""
import json
import os
import signal
import subprocess
import sys
import threading
import time
import tkinter as tk
from tkinter import ttk

import secretguard
from findreplace import visible

MARK = "\x1epyeditor-test "
MAX_LINE = 2_000_000
MAX_LOG = 300_000

# Runs in the project's Python, in the project folder. Prints one marked JSON line per
# event; everything else it prints is the tests' own output.
TEST_RUNNER = r'''
import importlib.util, inspect, json, os, sys, time, traceback
MARK = "\x1epyeditor-test "
root, mode, targets = sys.argv[1], sys.argv[2], json.loads(sys.argv[3])
out = sys.__stdout__

def emit(**k):
    out.write(MARK + json.dumps(k) + "\n")
    out.flush()

def inside(path):
    try:
        return os.path.realpath(path).startswith(os.path.realpath(root) + os.sep)
    except (TypeError, ValueError):
        return False

if mode != "unittest" and importlib.util.find_spec("pytest"):
    import pytest

    class Plugin:
        def pytest_collection_finish(self, session):
            emit(ev="collected", runner="pytest", tests=[
                {"id": i.nodeid, "file": str(getattr(i, "path", "")), "name": i.name,
                 "line": (i.location[1] or 0) + 1} for i in session.items])

        def pytest_collectreport(self, report):
            if report.failed:
                emit(ev="result", id=report.nodeid or "(collecting)", outcome="error",
                     secs=0, msg=str(report.longreprtext)[-6000:], where=None)

        def pytest_runtest_logreport(self, report):
            if report.when == "call" or report.failed or (report.skipped and
                                                          report.when == "setup"):
                outcome = report.outcome
                if report.when != "call" and report.failed:
                    outcome = "error"
                msg, where = "", None
                if report.failed or report.skipped:
                    msg = str(report.longreprtext)[-6000:]
                    crash = getattr(getattr(report, "longrepr", None), "reprcrash", None)
                    if crash is not None and inside(str(crash.path)):
                        where = [str(crash.path), int(crash.lineno)]
                emit(ev="result", id=report.nodeid, outcome=outcome,
                     secs=round(report.duration, 3), msg=msg, where=where)

    args = ["-q", "-p", "no:cacheprovider", "--rootdir", root] + (targets or [root])
    code = pytest.main(args, plugins=[Plugin()])
    emit(ev="done", code=int(code))
else:
    import unittest
    sys.path.insert(0, root)
    loader = unittest.TestLoader()
    try:
        names = []
        for t in targets:          # a file path becomes its module name
            if t.endswith(".py") and os.path.isfile(t) and inside(t):
                names.append(os.path.relpath(os.path.abspath(t), root)[:-3].replace(os.sep, "."))
            else:
                names.append(t)
        if targets:
            suite = loader.loadTestsFromNames(names)
        else:
            suite = loader.discover(root, pattern="test*.py", top_level_dir=root)
    except Exception:
        emit(ev="result", id="(finding tests)", outcome="error", secs=0,
             msg=traceback.format_exc()[-6000:], where=None)
        emit(ev="done", code=2)
        raise SystemExit(2)

    def flat(s):
        for t in s:
            if isinstance(t, unittest.TestSuite):
                yield from flat(t)
            else:
                yield t

    def where_of(test):
        try:
            fn = getattr(type(test), test._testMethodName)
            return inspect.getsourcefile(fn), inspect.getsourcelines(fn)[1]
        except Exception:
            return "", 0

    tests = list(flat(suite))
    listed = []
    for t in tests:
        f, n = where_of(t)
        listed.append({"id": t.id(), "file": f or "", "line": n, "name":
                       getattr(t, "_testMethodName", t.id())})
    emit(ev="collected", runner="unittest", tests=listed)

    class Result(unittest.TestResult):
        def startTest(self, test):
            self._t = time.monotonic()
            super().startTest(test)

        def _send(self, test, outcome, err=None, msg=""):
            where = None
            if err is not None:
                msg = self._exc_info_to_string(err, test)[-6000:]
                tb = err[2]
                while tb is not None:
                    f = tb.tb_frame.f_code.co_filename
                    if inside(f):
                        where = [os.path.abspath(f), tb.tb_lineno]
                    tb = tb.tb_next
            emit(ev="result", id=test.id(), outcome=outcome, msg=msg, where=where,
                 secs=round(time.monotonic() - getattr(self, "_t", time.monotonic()), 3))

        def addSuccess(self, test):
            super().addSuccess(test); self._send(test, "passed")

        def addFailure(self, test, err):
            super().addFailure(test, err); self._send(test, "failed", err)

        def addError(self, test, err):
            super().addError(test, err); self._send(test, "error", err)

        def addSkip(self, test, reason):
            super().addSkip(test, reason); self._send(test, "skipped", msg=str(reason))

        def addExpectedFailure(self, test, err):
            super().addExpectedFailure(test, err); self._send(test, "passed")

        def addUnexpectedSuccess(self, test):
            super().addUnexpectedSuccess(test)
            self._send(test, "failed", msg="Expected to fail, but it passed.")

    result = Result()
    result.buffer = True
    suite.run(result)
    emit(ev="done", code=0 if result.wasSuccessful() else 1)
'''

ICONS = {"passed": "✓", "failed": "✗", "error": "⚠", "skipped": "○", "running": "…",
         None: "·"}
WORDS = {"passed": "passed", "failed": "FAILED", "error": "ERROR", "skipped": "skipped",
         "running": "", None: ""}


def shown(text):
    return visible(secretguard.redact_text(str(text)))


class TestPanel:
    def __init__(self, app, parent):
        self.app = app
        self.frame = tk.Frame(parent)
        self.proc = None
        self.gen = 0
        self.tests = {}          # id -> info dict (file, line, name, outcome, msg, where)
        self.rows = {}           # tree id -> test id
        self.file_rows = {}      # file -> tree id
        self.log = []
        self.root_dir = None
        ui = app.ui_font
        top = tk.Frame(self.frame)
        top.pack(fill="x", padx=6, pady=4)
        self.top = top
        self.btns = []
        for text, cmd in (("▶ Run All Tests", self.run_all), ("Run This File", self.run_file),
                          ("Run Failed", self.run_failed), ("Stop", self.stop)):
            b = tk.Button(top, text=text, font=ui, relief="flat", bd=0, padx=10,
                          cursor="hand2", command=cmd)
            b.pack(side="left", padx=(0, 4))
            self.btns.append(b)
        self.status = tk.Label(top, text="Press Run All Tests. (pytest if it's installed, "
                               "otherwise unittest: files named test*.py.)", font=ui,
                               anchor="w")
        self.status.pack(side="left", fill="x", expand=True, padx=6)
        body = tk.PanedWindow(self.frame, orient="horizontal", sashwidth=5, bd=0)
        body.pack(fill="both", expand=True)
        self.body = body
        left = tk.Frame(body)
        self.tree = ttk.Treeview(left, columns=("time",), show="tree", selectmode="browse")
        self.tree.column("time", width=70, stretch=False, anchor="e")
        sb = ttk.Scrollbar(left, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.tree.pack(fill="both", expand=True)
        right = tk.Frame(body)
        self.detail = tk.Text(right, wrap="word", height=8, relief="flat", font=app.font,
                              state="disabled", padx=6, pady=4)
        dsb = ttk.Scrollbar(right, orient="vertical", command=self.detail.yview)
        self.detail.configure(yscrollcommand=dsb.set)
        dsb.pack(side="right", fill="y")
        self.detail.pack(fill="both", expand=True)
        body.add(left, stretch="always", minsize=200)
        body.add(right, width=420, minsize=150)
        self.left, self.right = left, right
        self.tree.bind("<<TreeviewSelect>>", self.on_select)
        self.tree.bind("<Double-Button-1>", self.open_selected)
        self.tree.bind("<Return>", self.open_selected)

    # ------------------------------------------------------------------ running
    def project_root(self):
        app = self.app
        root = app.project_dir if app.project_dir and os.path.isdir(app.project_dir) else (
            os.path.dirname(app.doc.path) if app.doc and app.doc.path else None)
        return root

    def python(self):
        f = getattr(self.app, "project_python", None)
        return f() if f else sys.executable

    def run_all(self):
        self.start([])

    def run_file(self):
        doc = self.app.doc
        if not doc or not doc.path or not doc.path.endswith(".py"):
            self.set_status("Open a Python test file first.")
            return
        if doc.modified:
            self.app.save(doc)
        self.start([doc.path])

    def run_failed(self):
        failed = [i for i, t in self.tests.items() if t.get("outcome") in ("failed", "error")
                  and not i.startswith("(")]
        if not failed:
            self.set_status("No failed tests to run again.")
            return
        self.start(failed)

    def start(self, targets):
        app = self.app
        if self.proc and self.proc.poll() is None:
            self.set_status("Tests are already running (Stop first).")
            return
        root = self.project_root()
        if not root:
            self.set_status("Open a folder (File > Open Folder…) or a file in your project.")
            return
        if os.path.realpath(root) in (os.path.realpath(os.path.expanduser("~")),
                                      os.path.abspath(os.sep)):
            self.set_status("That's your whole home folder: open a project folder to run "
                            "its tests.")
            return
        for d in app.docs:            # tests run what's on disk
            if d.modified and d.path and d.path.endswith(".py"):
                app.save(d)
        self.gen += 1
        gen = self.gen
        self.root_dir = root
        self.started = time.monotonic()
        self.log = []
        if not targets:
            self.tests = {}
            self.tree.delete(*self.tree.get_children())
            self.rows, self.file_rows = {}, {}
        else:
            for i in targets:
                if i in self.tests:
                    self.tests[i]["outcome"] = "running"
                    self.update_row(i)
        self.show_detail("")
        self.set_status("Running tests…")
        mode = "auto"
        env = dict(os.environ, PYTHONUNBUFFERED="1", PYTHONDONTWRITEBYTECODE="1")
        for k in ("PYEDITOR_DEBUG", "PYEDITOR_APPDIR", "PYEDITOR_REPORT"):
            env.pop(k, None)
        try:
            self.proc = subprocess.Popen(
                [self.python(), "-c", TEST_RUNNER, root, mode, json.dumps(targets)],
                cwd=root, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                stdin=subprocess.DEVNULL, start_new_session=(sys.platform != "win32"),
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except OSError as ex:
            self.set_status(f"Couldn't start Python: {ex}")
            return
        threading.Thread(target=self._read, args=(self.proc, gen), daemon=True).start()

    def _read(self, proc, gen):
        import io
        stream = io.TextIOWrapper(proc.stdout, encoding="utf-8", errors="replace")
        while True:
            try:
                line = stream.readline(MAX_LINE)
            except (OSError, ValueError):
                break
            if not line:
                break
            at = line.find(MARK)
            if at >= 0 and line.endswith("\n"):
                # pytest's progress dots can come just before the message, on the same line
                if at:
                    self.app._queue.put((self.on_output, (gen, line[:at])))
                try:
                    msg = json.loads(line[at + len(MARK):])
                except ValueError:
                    msg = None
                if isinstance(msg, dict):
                    self.app._queue.put((self.on_event, (gen, msg)))
                    continue
            self.app._queue.put((self.on_output, (gen, line)))
        code = proc.wait()
        self.app._queue.put((self.on_end, (gen, code)))

    def stop(self):
        p = self.proc
        if not p or p.poll() is not None:
            self.set_status("No tests are running.")
            return
        try:
            if sys.platform != "win32":
                os.killpg(p.pid, signal.SIGTERM)
            else:
                p.terminate()
        except OSError:
            pass
        self.root_after_kill(p)
        self.stopped = True

    def root_after_kill(self, p):
        def hard():
            if p.poll() is None:
                try:
                    if sys.platform != "win32":
                        os.killpg(p.pid, signal.SIGKILL)
                    else:
                        p.kill()
                except OSError:
                    pass
        self.app.root.after(1500, hard)

    # ------------------------------------------------------------------ results
    def on_output(self, gen, line):
        if gen != self.gen:
            return
        if sum(len(x) for x in self.log) < MAX_LOG:
            self.log.append(line)

    def on_event(self, gen, msg):
        if gen != self.gen:
            return
        ev = msg.get("ev")
        if ev == "collected":
            self.runner = msg.get("runner") if msg.get("runner") in ("pytest", "unittest") \
                else None
            for t in msg.get("tests") or []:
                if not isinstance(t, dict) or not isinstance(t.get("id"), str):
                    continue
                info = self.tests.setdefault(t["id"], {})
                info.update(file=str(t.get("file") or ""), name=str(t.get("name") or t["id"]),
                            line=t.get("line") if isinstance(t.get("line"), int) else 0)
                info["outcome"] = "running"
                self.update_row(t["id"])
        elif ev == "result":
            tid = msg.get("id")
            if not isinstance(tid, str):
                return
            info = self.tests.setdefault(tid, {"file": "", "name": tid, "line": 0})
            outcome = msg.get("outcome")
            info["outcome"] = outcome if outcome in ICONS else "error"
            info["msg"] = str(msg.get("msg") or "")[-6000:]
            w = msg.get("where")
            info["where"] = (w if isinstance(w, list) and len(w) == 2 and isinstance(w[0], str)
                             and isinstance(w[1], int) else None)
            secs = msg.get("secs")
            info["secs"] = secs if isinstance(secs, (int, float)) else None
            self.update_row(tid)
            self.set_status(self.summary(running=True))
        elif ev == "done":
            pass

    def on_end(self, gen, code):
        if gen != self.gen:
            return
        for tid, info in self.tests.items():
            if info.get("outcome") == "running":
                info["outcome"] = None          # never ran (stopped, or crashed)
                self.update_row(tid)
        stopped = getattr(self, "stopped", False)
        self.stopped = False
        took = time.monotonic() - self.started
        if not self.tests:
            text = ("Stopped." if stopped else
                    "No tests found. Name test files test_something.py, with functions "
                    "(pytest) or TestCase methods (unittest) whose names start with test.")
            self.show_detail("".join(self.log)[-20000:])
        else:
            text = self.summary() + f" in {took:.1f}s" + (" (stopped)" if stopped else "")
            failed = next((i for i, t in self.tests.items()
                           if t.get("outcome") in ("failed", "error")), None)
            if failed and failed in [self.rows.get(r) for r in self.rows]:
                row = next(r for r, i in self.rows.items() if i == failed)
                self.tree.selection_set(row)
                self.tree.see(row)
        self.set_status(text)
        self.app.announce(text)

    def summary(self, running=False):
        counts = {}
        for t in self.tests.values():
            counts[t.get("outcome")] = counts.get(t.get("outcome"), 0) + 1
        parts = [f"✓ {counts.get('passed', 0)} passed"]
        if counts.get("failed"):
            parts.append(f"✗ {counts['failed']} failed")
        if counts.get("error"):
            parts.append(f"⚠ {counts['error']} errors")
        if counts.get("skipped"):
            parts.append(f"○ {counts['skipped']} skipped")
        if running and counts.get("running"):
            parts.append(f"{counts['running']} to go")
        runner = getattr(self, "runner", None)
        return ", ".join(parts) + (f"  ({runner})" if runner else "")

    def update_row(self, tid):
        info = self.tests[tid]
        tv = self.tree
        f = info.get("file") or ""
        root = self.root_dir or ""
        rel = os.path.relpath(f, root) if f and root and os.path.isabs(f) else (f or "(other)")
        frow = self.file_rows.get(rel)
        if frow is None or not tv.exists(frow):
            frow = tv.insert("", "end", text=shown(rel), open=True)
            self.file_rows[rel] = frow
        row = next((r for r, i in self.rows.items() if i == tid), None)
        o = info.get("outcome")
        secs = info.get("secs")
        name = shown(info.get("name") or tid)[:120]
        text = f"{ICONS.get(o, '·')} {name}" + (f"   {WORDS[o]}" if WORDS.get(o) else "")
        values = (f"{secs:.2f}s" if isinstance(secs, (int, float)) else "",)
        if row is None or not tv.exists(row):
            row = tv.insert(frow, "end", text=text, values=values, tags=(o or "none",))
            self.rows[row] = tid
        else:
            tv.item(row, text=text, values=values, tags=(o or "none",))
        # the file row shows ✗ if anything in it failed
        kids = [self.tests[self.rows[k]].get("outcome") for k in tv.get_children(frow)
                if k in self.rows]
        bad = any(k in ("failed", "error") for k in kids)
        tv.item(frow, text=("✗ " if bad else "") + shown(rel))
        if tv.selection() and tv.selection()[0] == row:
            self.on_select()

    def on_select(self, _e=None):
        sel = self.tree.selection()
        tid = self.rows.get(sel[0]) if sel else None
        if tid is None:
            self.show_detail("".join(self.log)[-20000:] if self.log else "")
            return
        info = self.tests[tid]
        o = info.get("outcome")
        head = f"{shown(tid)}\n{WORDS.get(o) or 'not run'}\n\n"
        self.show_detail(head + shown(info.get("msg") or ""))

    def show_detail(self, text):
        d = self.detail
        d.configure(state="normal")
        d.delete("1.0", "end")
        d.insert("1.0", text)
        d.configure(state="disabled")

    def open_selected(self, _e=None):
        sel = self.tree.selection()
        tid = self.rows.get(sel[0]) if sel else None
        if tid is None:
            return "break"
        info = self.tests[tid]
        path, line = None, 0
        if info.get("where") and info.get("outcome") in ("failed", "error"):
            path, line = info["where"]
        elif info.get("file"):
            path, line = info["file"], info.get("line") or 1
        if path and path.endswith(".py") and os.path.isfile(path):
            self.app.goto(path, max(1, int(line)))
        return "break"

    def set_status(self, text):
        self.status.configure(text=text)

    def apply_theme(self, t):
        bg, fg = t["gutter_bg"], t["fg"]
        for w in (self.frame, self.top, self.status, self.left, self.right):
            w.configure(bg=bg)
        self.body.configure(bg=bg)
        self.status.configure(fg=fg)
        for b in self.btns:
            b.configure(bg=t["select"], fg=fg, activebackground=t["select"],
                        activeforeground=fg)
        self.btns[0].configure(fg=t["string"], activeforeground=t["string"])
        self.detail.configure(bg=t["bg"], fg=fg, insertbackground=t["cursor"])
        self.tree.tag_configure("failed", foreground=t["error"])
        self.tree.tag_configure("error", foreground=t["error"])
        self.tree.tag_configure("passed", foreground=t["string"])
        self.tree.tag_configure("skipped", foreground=t["gutter_fg"])
