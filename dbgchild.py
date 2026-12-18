"""The half of PyEditor's debugger that runs inside your program (started by Run's wrapper
when you debug). It pauses at breakpoints and steps, and answers PyEditor's questions
about variables while paused.

It talks to PyEditor over two private pipes that only PyEditor and this program have,
one JSON message per line; nothing listens on the network (see dbgpipes.py).

Pause: a small thread listens for PyEditor's messages while the program runs. For Pause
(or breakpoints changed while running) it signals the program's main thread, which starts
watching lines again and stops at the next line of your code.
"""
import bdb
import json
import os
import queue
import reprlib
import signal
import sys
import threading
import tokenize
import types

import dbgpipes

MAX_VARS = 300
MAX_CHILDREN = 200
_HIDE = (types.ModuleType, types.FunctionType, types.BuiltinFunctionType, type)

_repr = reprlib.Repr()
_repr.maxlevel, _repr.maxlist, _repr.maxtuple, _repr.maxdict = 2, 20, 20, 20
_repr.maxset, _repr.maxfrozenset, _repr.maxdeque = 20, 20, 20
_repr.maxstring, _repr.maxother, _repr.maxlong = 240, 240, 60


def show(value):
    """A short, safe description of a value (its own __repr__ may fail)."""
    try:
        text = _repr.repr(value)
    except Exception as ex:          # noqa: BLE001  (anything the program's code raises)
        text = f"<can't show: {type(ex).__name__}>"
    return text if len(text) <= 300 else text[:297] + "..."


def has_children(v):
    try:
        if isinstance(v, (str, bytes, bytearray)) or isinstance(v, _HIDE):
            return False
        if isinstance(v, (dict, list, tuple, set, frozenset)):
            return len(v) > 0
        return bool(getattr(v, "__dict__", None))
    except Exception:                # noqa: BLE001
        return False


def children(v):
    """(label, value) pairs inside a value: items of a list/dict/set, or an object's
    attributes."""
    out = []
    try:
        if isinstance(v, dict):
            for k, x in list(v.items())[:MAX_CHILDREN]:
                out.append((show(k), x))
        elif isinstance(v, (list, tuple)):
            for i, x in enumerate(v[:MAX_CHILDREN]):
                out.append((f"[{i}]", x))
        elif isinstance(v, (set, frozenset)):
            for x in list(v)[:MAX_CHILDREN]:
                out.append(("•", x))
        elif getattr(v, "__dict__", None):
            for k, x in list(vars(v).items())[:MAX_CHILDREN]:
                if not k.startswith("__"):
                    out.append((k, x))
    except Exception:                # noqa: BLE001
        pass
    return out


def describe(label, v):
    return {"name": label, "value": show(v), "type": type(v).__name__, "kids": has_children(v)}


def code_line(filename, line, lines_cache={}):
    """A breakpoint on a blank or comment line moves down to the next line of code."""
    if filename not in lines_cache:
        try:
            with tokenize.open(filename) as f:
                lines_cache[filename] = f.read().split("\n")
        except (OSError, SyntaxError, UnicodeDecodeError):
            lines_cache[filename] = []
    lines = lines_cache[filename]
    for n in range(line, min(line + 30, len(lines) + 1)):
        s = lines[n - 1].strip()
        if s and not s.startswith("#"):
            return n
    return None


class Channel:
    """Messages from PyEditor arrive on a reading thread and wait in a queue, so they can
    be seen while the program runs (Pause) as well as while it's paused."""

    def __init__(self, value):
        r, w = dbgpipes.child_fds(value)
        self.r = os.fdopen(r, "r", encoding="utf-8")
        self.w = os.fdopen(w, "w", encoding="utf-8")
        self.q = queue.Queue()
        self.closed = False
        self.on_message = None          # set by the debugger: called on the reading thread
        self.lock = threading.Lock()

    def start_reading(self):
        threading.Thread(target=self._read, name="pyeditor-debugger", daemon=True).start()

    def _read(self):
        while True:
            msg = self._read_one()
            if msg is None:
                self.closed = True
                self.q.put(None)
                return
            self.q.put(msg)
            if self.on_message:
                try:
                    self.on_message(msg)
                except Exception:        # noqa: BLE001  (never break the program)
                    pass

    def _read_one(self):
        try:
            line = self.r.readline(1_000_000)
        except (OSError, ValueError):
            return None
        if not line:
            return None
        try:
            msg = json.loads(line)
        except ValueError:
            return {}
        return msg if isinstance(msg, dict) else {}

    def send(self, msg):
        try:
            with self.lock:
                self.w.write(json.dumps(msg) + "\n")
                self.w.flush()
        except (OSError, ValueError):
            pass

    def recv(self, block=True):
        """The next message; None once PyEditor has gone away (or, with block=False, if
        there's nothing waiting)."""
        if self.closed and self.q.empty():
            return None
        try:
            msg = self.q.get(block)
        except queue.Empty:
            return None
        if msg is None:
            self.q.put(None)             # keep saying "gone" to later calls
        return msg


class Debugger(bdb.Bdb):
    def __init__(self, chan, roots, stop_at_start):
        super().__init__()
        self.chan = chan
        self.roots = [os.path.realpath(r) + os.sep for r in roots if r]
        self.stop_at_start = stop_at_start
        self.started = False
        self.frames = []             # paused: your frames, innermost first
        self.in_pause = False        # True while stopped and talking to PyEditor
        self.want_pause = False      # Pause was pressed: stop at the next line of your code
        self.skip_once = False       # tracing was turned back on only to pick up breakpoints
        self.main_id = threading.main_thread().ident
        self.sig = getattr(signal, "SIGUSR1", None) or getattr(signal, "SIGBREAK", None)
        self.sig_ok = False

    # -- Pause and breakpoints while the program runs
    def listen(self):
        """Call on the main thread before the program starts."""
        if self.sig is not None:
            try:
                signal.signal(self.sig, self.on_signal)
                self.sig_ok = True
            except (ValueError, OSError):
                self.sig_ok = False
        self.chan.on_message = self.on_message
        self.chan.start_reading()

    def on_message(self, msg):
        """On the reading thread: wake the main thread for Pause or new breakpoints."""
        if self.in_pause or not self.sig_ok:
            return
        if msg.get("cmd") != "pause" and "breaks" not in msg:
            return
        try:
            if hasattr(signal, "pthread_kill"):
                # a real signal, so a sleeping program wakes up for it
                signal.pthread_kill(self.main_id, self.sig)
            else:
                import _thread
                _thread.interrupt_main(self.sig)
        except (OSError, ValueError, RuntimeError):
            pass

    def on_signal(self, _signum, frame):
        """On the main thread, between two steps of the program."""
        if self.in_pause or frame is None:
            return
        pause = changed = False
        while True:
            msg = self.chan.recv(block=False)
            if msg is None:
                break
            if "breaks" in msg:
                self.set_breaks(msg["breaks"])
                changed = True
            if msg.get("cmd") == "pause":
                pause = True
        if pause:
            self.want_pause = True
            self.skip_once = False
        elif changed:
            self.skip_once = True
        else:
            return
        # watch lines again from here (bdb stops watching when there's nothing to stop at)
        self.set_trace(frame)

    def is_user(self, filename):
        if not filename or filename.startswith("<"):
            return False
        real = os.path.realpath(filename)
        if os.sep + "site-packages" + os.sep in real or os.sep + "dist-packages" + os.sep in real:
            return False
        return any(real.startswith(r) for r in self.roots)

    def set_breaks(self, breaks):
        self.clear_all_breaks()
        if not isinstance(breaks, dict):
            return
        for f, lines in breaks.items():
            if not isinstance(f, str) or not isinstance(lines, list):
                continue
            for n in lines:
                if isinstance(n, int) and n > 0:
                    real = code_line(f, n)
                    if real:
                        self.set_break(self.canonic(f), real)

    # -- bdb calls these
    def user_call(self, frame, argument_list):
        pass

    def user_line(self, frame):
        filename = frame.f_code.co_filename
        if self.skip_once:
            # only here to start watching for new breakpoints: carry on unless this is one
            self.skip_once = False
            if not self.get_breaks(self.canonic(filename), frame.f_lineno):
                self.set_continue()
                return
        if not self.started:
            self.started = True
            if not self.stop_at_start:
                self.set_continue()
                return
            reason = "start"
        elif self.get_breaks(self.canonic(filename), frame.f_lineno):
            reason = "breakpoint"
        elif self.want_pause:
            reason = "pause"
        else:
            reason = "step"
        if reason != "breakpoint" and not self.is_user(filename):
            if reason == "pause":
                # paused inside code that isn't yours (a library's loop that calls yours,
                # say): keep going one line at a time until a line of yours runs
                self.set_step()
                return
            # stepped into code that isn't yours: let it run, stop again back in your code
            self.set_return(frame)
            return
        self.want_pause = False
        self.pause(frame, reason)

    def user_return(self, frame, return_value):
        pass

    def user_exception(self, frame, exc_info):
        pass

    # -- paused
    def pause(self, frame, reason):
        self.in_pause = True
        try:
            self._pause(frame, reason)
        finally:
            self.in_pause = False

    def _pause(self, frame, reason):
        stack, _i = self.get_stack(frame, None)
        mine = [(f, n) for f, n in stack if self.is_user(f.f_code.co_filename) or f is frame]
        mine.reverse()
        self.frames = [f for f, _n in mine]
        info = []
        for f, n in mine[:60]:
            try:
                import linecache
                code = linecache.getline(f.f_code.co_filename, n).strip()
            except Exception:        # noqa: BLE001
                code = ""
            info.append({"file": os.path.abspath(f.f_code.co_filename), "line": n,
                         "func": f.f_code.co_name, "code": code[:200]})
        self.chan.send({"ev": "paused", "reason": reason, "frames": info,
                        "vars": self.vars_of(0)})
        while True:
            msg = self.chan.recv()
            if msg is None:              # PyEditor went away: stop the program
                self.set_quit()
                return
            if "breaks" in msg:
                self.set_breaks(msg["breaks"])
            cmd = msg.get("cmd")
            if cmd == "continue":
                self.set_continue()
                return
            if cmd == "step":
                self.set_step()
                return
            if cmd == "next":
                self.set_next(frame)
                return
            if cmd == "return":
                self.set_return(frame)
                return
            if cmd == "stop":
                self.set_quit()
                return
            if cmd == "pause":
                continue                 # already paused
            if cmd == "vars":
                n = msg.get("frame", 0)
                self.chan.send({"ev": "vars", "frame": n, "vars": self.vars_of(n)})
            elif cmd == "expand":
                self.chan.send({"ev": "children", "id": msg.get("id"),
                                "items": self.expand(msg.get("frame", 0), msg.get("path"))})
            elif cmd == "eval":
                self.chan.send(self.evaluate(msg.get("frame", 0), msg.get("expr", "")))

    def frame_at(self, n):
        if isinstance(n, int) and 0 <= n < len(self.frames):
            return self.frames[n]
        return None

    def names_of(self, f):
        names = f.f_locals if f.f_code.co_name != "<module>" else f.f_globals
        out = []
        for k, v in list(names.items()):
            if k.startswith("__") or isinstance(v, _HIDE) or k.startswith("_pyeditor"):
                continue
            out.append((k, v))
        return out[:MAX_VARS]

    def vars_of(self, n):
        f = self.frame_at(n)
        return [describe(k, v) for k, v in self.names_of(f)] if f else []

    def expand(self, n, path):
        f = self.frame_at(n)
        if f is None or not isinstance(path, list) or not path:
            return []
        obj = dict(self.names_of(f)).get(path[0], None)
        for i in path[1:]:
            kids = children(obj)
            if not isinstance(i, int) or not 0 <= i < len(kids):
                return []
            obj = kids[i][1]
        return [describe(label, v) for label, v in children(obj)]

    def evaluate(self, n, expr):
        """Evaluate an expression the way your program would see it at this point. This
        runs your code (it's your program); PyEditor only sends what you type."""
        f = self.frame_at(n)
        if f is None or not isinstance(expr, str) or not expr.strip():
            return {"ev": "eval", "ok": False, "value": "Nothing to evaluate."}
        try:
            value = eval(compile(expr, "<evaluate>", "eval"), f.f_globals, f.f_locals)
            return {"ev": "eval", "ok": True, "expr": expr, "value": show(value)}
        except BaseException as ex:      # noqa: BLE001  (show any error, even SystemExit)
            return {"ev": "eval", "ok": False, "expr": expr,
                    "value": f"{type(ex).__name__}: {show(ex)[:200]}"}


def run(path, fds):
    """Run the program at `path` under the debugger."""
    chan = Channel(fds)
    first = chan._read_one() or {}
    roots = first.get("roots") if isinstance(first.get("roots"), list) else []
    roots = [r for r in roots if isinstance(r, str)] or [os.path.dirname(path)]
    dbg = Debugger(chan, roots, bool(first.get("stop_at_start")))
    dbg.set_breaks(first.get("breaks", {}))
    dbg.listen()
    with tokenize.open(path) as f:
        source = f.read()
    code = compile(source, path, "exec")
    main = types.ModuleType("__main__")
    main.__file__ = path
    main.__builtins__ = __builtins__
    sys.modules["__main__"] = main
    try:
        dbg.run(code, main.__dict__)
    finally:
        chan.send({"ev": "ended"})
