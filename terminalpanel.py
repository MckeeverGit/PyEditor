"""The TERMINAL tab: a real shell (bash, or your usual shell) inside PyEditor,
like the terminal in VS Code. Type git commands, pip, ls, cd, python ... and press
Enter.

It runs the shell on a pseudo-terminal, so programs behave as they do in a normal
terminal: Ctrl+C stops the running command, password prompts hide what you type,
and `cd` sticks. Colors and full-screen programs (nano, vim, top) aren't supported:
the terminal says "dumb" so programs print plain text instead.

Inside the Flatpak the shell runs on your real system (through flatpak-spawn), so
it has your git, your files and your SSH keys.
"""
import codecs
import os
import queue
import re
import shutil
import signal
import struct
import subprocess
import sys
import threading
import tkinter as tk
from tkinter import ttk

try:
    import fcntl
    import pty
    import termios
    HAVE_PTY = True
except ImportError:          # Windows
    HAVE_PTY = False

IN_FLATPAK = os.path.exists("/.flatpak-info")

# Escape sequences programs print to move the cursor or change colors. A "dumb"
# terminal shouldn't get many, but prompts from ~/.bashrc often have some.
ANSI_RE = re.compile(r"\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)"      # OSC: window title etc.
                     r"|\x1b\[[0-?]*[ -/]*[@-~]"                # CSI: colors, cursor moves
                     r"|\x1b[()][0-9A-Za-z]"                    # character set
                     r"|\x1b[=>78DEHMNOZc]"                     # other two-byte codes
                     r"|[\x00\x0e-\x1a\x1c-\x1f\x7f]")          # other control chars (keeps \a \b \t \n \r \x1b)

GIT_EDITOR_HINT = ("echo 'This terminal cannot open a text editor. Give the message with -m, "
                   "for example:  git commit -m \"Describe what you changed\"' >&2; false")


def shell_command():
    """The program to start: the user's login shell (bash if unknown), interactive."""
    shell = os.environ.get("SHELL") or shutil.which("bash") or "/bin/sh"
    if IN_FLATPAK:
        # SHELL inside the sandbox is the sandbox's; ask the host for bash.
        return ["flatpak-spawn", "--host", "--watch-bus",
                "--env=TERM=dumb", "--env=PAGER=cat", "--env=GIT_PAGER=cat",
                f"--env=GIT_EDITOR={GIT_EDITOR_HINT}", "--env=PYEDITOR_TERMINAL=1",
                "bash", "-i"]
    return [shell, "-i"]


def shell_env():
    env = dict(os.environ)
    env.update(TERM="dumb", PAGER="cat", GIT_PAGER="cat", GIT_EDITOR=GIT_EDITOR_HINT,
               PYEDITOR_TERMINAL="1")
    for key in ("PYTHONPATH", "PYTHONHOME", "TCL_LIBRARY", "TK_LIBRARY"):
        env.pop(key, None)    # PyEditor's own settings; the user's programs shouldn't see them
    return env


class TerminalPanel:
    def __init__(self, app, parent):
        self.app = app
        self.frame = tk.Frame(parent)
        self.text = tk.Text(self.frame, font=app.font, height=8, bd=0, padx=8, pady=6,
                            highlightthickness=0, wrap="char", undo=False)
        ys = ttk.Scrollbar(self.frame, orient="vertical", command=self.text.yview)
        self.text.configure(yscrollcommand=ys.set)
        ys.pack(side="right", fill="y")
        self.text.pack(side="left", fill="both", expand=True)
        self.text.mark_set("tin", "end-1c")     # where your typing starts (after the output)
        self.text.mark_gravity("tin", "left")
        self.proc = None
        self.fd = None
        self._queue = queue.Queue()
        self._history, self._hist_pos = [], 0
        self._decoder = codecs.getincrementaldecoder("utf-8")("replace")
        self._polling = False
        t = self.text
        t.bind("<Key>", self._key)
        t.bind("<Return>", self._enter)
        t.bind("<KP_Enter>", self._enter)
        t.bind("<BackSpace>", self._backspace)
        t.bind("<Up>", lambda e: self._arrow("A") or self._history_move(-1))
        t.bind("<Down>", lambda e: self._arrow("B") or self._history_move(1))
        t.bind("<Left>", lambda e: self._arrow("D"))
        t.bind("<Right>", lambda e: self._arrow("C"))
        t.bind("<Tab>", lambda e: "break")
        t.bind("<Control-c>", self._ctrl_c)
        t.bind("<Control-d>", lambda e: (self._send("\x04"), "break")[1])
        t.bind("<Control-l>", lambda e: (self.clear(), "break")[1])
        t.bind("<Control-v>", self._paste)
        t.bind("<Control-V>", self._paste)       # Ctrl+Shift+V, like other terminals
        t.bind("<<Paste>>", self._paste)
        t.bind("<Home>", self._home)
        t.bind("<Configure>", lambda e: self._resize())

    # ------------------------------------------------------------ shell
    def start(self):
        if self.running():
            return
        if not HAVE_PTY:
            self._show("The terminal needs Linux or macOS.\n")
            return
        cwd = self.app.project_dir if getattr(self.app, "project_dir", None) else os.path.expanduser("~")
        cmd = shell_command()
        if IN_FLATPAK and not shutil.which("flatpak-spawn"):
            self._show("flatpak-spawn is missing, so the terminal can't reach your system.\n")
            return
        if IN_FLATPAK:
            cmd.insert(2, f"--directory={cwd}")
        master, slave = os.openpty()
        self._set_size(master)

        def make_controlling_terminal():
            # runs in the new process: the terminal belongs to this shell, so Ctrl+C reaches it
            fcntl.ioctl(0, termios.TIOCSCTTY, 0)

        env, venv = shell_env(), None
        hook = getattr(self.app, "terminal_env", None)
        if hook:
            try:
                env, venv = hook(env)
            except Exception:
                venv = None
        try:
            self.proc = subprocess.Popen(cmd, stdin=slave, stdout=slave, stderr=slave, cwd=cwd,
                                         env=env, start_new_session=True,
                                         preexec_fn=make_controlling_terminal, close_fds=True)
        except OSError as ex:
            os.close(master)
            os.close(slave)
            self._show(f"Couldn't start the shell: {ex}\n")
            return
        os.close(slave)
        self.fd = master
        if venv:
            self._show(f"(python and pip here use the packages in {venv})\n")
        self._decoder = codecs.getincrementaldecoder("utf-8")("replace")
        threading.Thread(target=self._read_loop, args=(master, self.proc), daemon=True).start()
        if not self._polling:
            self._polling = True
            self.text.after(30, self._poll)

    def running(self):
        return self.proc is not None and self.proc.poll() is None

    def _read_loop(self, fd, proc):
        while True:
            try:
                data = os.read(fd, 4096)
            except OSError:          # the shell closed the terminal
                data = b""
            if not data:
                break
            self._queue.put(data)
        proc.wait()
        self._queue.put(None)

    def _poll(self):
        chunks, ended = [], False
        try:
            while True:
                item = self._queue.get_nowait()
                if item is None:
                    ended = True
                    break
                chunks.append(item)
        except queue.Empty:
            pass
        if chunks:
            self._show(self._decoder.decode(b"".join(chunks)))
        if ended:
            if self.fd is not None:
                try:
                    os.close(self.fd)
                except OSError:
                    pass
            self.fd, self.proc = None, None
            self._show("\n[The shell has ended. Press Enter to start a new one.]\n")
            self._polling = False
            return
        self.text.after(30, self._poll)

    def stop(self):
        """Close the shell (when PyEditor closes)."""
        if self.running():
            try:
                os.killpg(self.proc.pid, signal.SIGHUP)
            except OSError:
                pass
        if self.fd is not None:
            try:
                os.close(self.fd)
            except OSError:
                pass
            self.fd = None

    def restart(self):
        self.stop()
        self.proc = None
        self.clear()
        self.start()

    # ------------------------------------------------------------ output
    def _show(self, s):
        t = self.text
        at_bottom = t.yview()[1] > 0.999
        s = ANSI_RE.sub("", s.replace("\r\n", "\n")).replace("\a", "")
        for piece in re.split(r"([\r\b])", s):
            if piece == "\r":            # back to the start of the line: next text overwrites it
                t.delete("tin linestart", "tin")
            elif piece == "\b":
                if t.compare("tin linestart", "<", "tin"):
                    t.delete("tin-1c", "tin")
            elif piece:
                t.insert("tin", piece, "out")
                t.mark_set("tin", "tin+%dc" % len(piece))
        if at_bottom:
            t.see("end")

    def clear(self):
        typed = self.typed()
        self.text.delete("1.0", "end")
        self.text.mark_set("tin", "1.0")
        if self.running():
            self._send("\n")             # ask the shell for a fresh prompt
        self.text.insert("end", typed)

    def typed(self):
        return self.text.get("tin", "end-1c")

    # ------------------------------------------------------------ input
    def _send(self, s):
        if self.fd is None:
            return
        try:
            os.write(self.fd, s.encode("utf-8"))
        except OSError:
            pass

    def password_mode(self):
        """True while a program reads a password (echo off, line mode)."""
        if self.fd is None:
            return False
        try:
            lflag = termios.tcgetattr(self.fd)[3]
        except (termios.error, OSError):
            return False
        return not (lflag & termios.ECHO) and bool(lflag & termios.ICANON)

    def _key(self, e):
        t = self.text
        if e.state & 0x4 and e.keysym.lower() not in ("c", "v", "d", "l"):   # other Ctrl keys
            return None if e.keysym.lower() in ("a", "x") else "break"
        if e.char and e.char.isprintable():
            if t.tag_ranges("sel"):
                t.tag_remove("sel", "1.0", "end")
            if t.compare("insert", "<", "tin"):
                t.mark_set("insert", "end-1c")
            if self.password_mode():
                self._secret = getattr(self, "_secret", "") + e.char
                t.insert("insert", "•", "typed")
                t.see("insert")
                return "break"
            t.insert("insert", e.char, "typed")
            t.see("insert")
            return "break"
        if e.keysym == "Delete" and t.compare("insert", "<", "tin"):
            return "break"
        return None

    def _backspace(self, e):
        t = self.text
        if t.tag_ranges("sel") and t.compare("sel.first", ">=", "tin"):
            t.delete("sel.first", "sel.last")
            return "break"
        if t.compare("insert", "<=", "tin"):
            return "break"
        t.delete("insert-1c")
        if getattr(self, "_secret", ""):
            self._secret = self._secret[:-1]
        return "break"

    def _enter(self, e):
        if not self.running():
            self.restart()
            return "break"
        line = self.typed()
        secret = getattr(self, "_secret", "")
        if secret and set(line) == {"•"} and len(line) == len(secret):
            line, self._secret = secret, ""
        else:
            self._secret = ""
            if line.strip() and (not self._history or self._history[-1] != line):
                self._history.append(line)
        self._hist_pos = len(self._history)
        self.text.delete("tin", "end-1c")       # the shell shows the line again itself
        if self.password_mode():
            self._show("\n")                    # the password stays hidden; just move on
        self._send(line + "\n")
        self.text.see("end")
        return "break"

    def program_running(self):
        """True while a program (not the shell's own prompt) is in the foreground."""
        if self.fd is None or not self.running():
            return False
        try:
            fg = os.tcgetpgrp(self.fd)
        except OSError:
            return False
        if IN_FLATPAK:        # the shell runs on the host; we only see flatpak-spawn
            try:
                lflag = termios.tcgetattr(self.fd)[3]
            except (termios.error, OSError):
                return False
            return not (lflag & termios.ICANON) and not self.typed()
        return fg != self.proc.pid

    def _arrow(self, code):
        """Arrow keys go to a running program (menus like `gh auth login`); at the shell's
        prompt, Up/Down recall earlier commands and Left/Right move in your line."""
        if self.program_running() and not self.typed():
            self._send("\x1b[" + code)
            return "break"
        return None

    def _history_move(self, step):
        if not self._history:
            return "break"
        self._hist_pos = max(0, min(len(self._history), self._hist_pos + step))
        line = self._history[self._hist_pos] if self._hist_pos < len(self._history) else ""
        self.text.delete("tin", "end-1c")
        self.text.insert("tin", line, "typed")
        self.text.mark_set("insert", "end-1c")
        self.text.see("end")
        return "break"

    def _ctrl_c(self, e):
        if self.text.tag_ranges("sel"):          # with a selection, Ctrl+C copies (like VS Code)
            return None
        self.text.delete("tin", "end-1c")
        self._secret = ""
        self._send("\x03")
        return "break"

    def _paste(self, e):
        try:
            s = self.text.clipboard_get()
        except tk.TclError:
            return "break"
        lines = s.replace("\r\n", "\n").split("\n")
        if self.text.compare("insert", "<", "tin"):
            self.text.mark_set("insert", "end-1c")
        self.text.insert("insert", lines[0], "typed")
        for more in lines[1:]:                    # pasting several lines runs them one by one
            self._enter(None)
            self.text.insert("end-1c", more, "typed")
        self.text.see("end")
        return "break"

    def _home(self, e):
        if self.text.compare("insert", ">=", "tin"):
            self.text.mark_set("insert", "tin")
            return "break"
        return None

    # ------------------------------------------------------------ size
    def _set_size(self, fd):
        try:
            import tkinter.font as tkfont
            f = tkfont.Font(font=self.text.cget("font"))
            cols = max(20, (self.text.winfo_width() - 20) // max(1, f.measure("0")))
            rows = max(5, self.text.winfo_height() // max(1, f.metrics("linespace")))
            fcntl.ioctl(fd, termios.TIOCSWINSZ, struct.pack("HHHH", rows, cols, 0, 0))
        except Exception:
            pass

    def _resize(self):
        if self.fd is not None:
            self._set_size(self.fd)

    # ------------------------------------------------------------ looks
    def apply_theme(self, t, font):
        self.frame.configure(bg=t["bg"])
        self.text.configure(bg=t["bg"], fg=t["fg"], insertbackground=t["cursor"],
                            selectbackground=t["select"], font=font)
        self.text.tag_configure("typed", foreground=t["string"])
