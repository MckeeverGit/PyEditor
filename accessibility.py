"""Accessibility helpers for PyEditor.

Tk (the toolkit PyEditor is built on) doesn't talk to screen readers like Orca, NVDA or
VoiceOver, so they can't see inside PyEditor. Until that changes, PyEditor can speak for
itself:

- Speaker: reads text aloud with the computer's own voice (speech-dispatcher's
  `spd-say` on Linux, `say` on a Mac, Windows' built-in speech on Windows).
- make_keyboard_friendly(): every control you can click can also be reached with Tab
  and pressed with Enter or Space, and shows an outline when it has the keyboard focus.
"""
import os
import shutil
import subprocess
import sys
import threading
import tkinter as tk


class Speaker:
    """Speaks text with the system voice. New speech interrupts the old.

    Safety: the text always goes to the speech program through stdin, never on its
    command line. That way a line of code can't be mistaken for an option (`say -o file`
    would write a file), and other accounts on the computer can't read it with `ps`.
    Passwords and keys are replaced with "hidden" before anything is spoken."""

    def __init__(self):
        self.proc = None
        self.lock = threading.Lock()
        self.engine, self.cmd = self._find_engine()

    @staticmethod
    def _find_engine():
        if sys.platform == "darwin":
            say = "/usr/bin/say"
            return ("say", [say, "-f", "-"]) if os.path.exists(say) else (None, None)
        if sys.platform == "win32":
            # A full path, so a powershell.exe planted in a project folder is never run.
            root = os.environ.get("SystemRoot", r"C:\Windows")
            ps = os.path.join(root, "System32", "WindowsPowerShell", "v1.0", "powershell.exe")
            if not os.path.exists(ps):
                return None, None
            return "windows", [ps, "-NoProfile", "-NonInteractive", "-Command",
                               "Add-Type -AssemblyName System.Speech; "
                               "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
                               "$s.Speak([Console]::In.ReadToEnd())"]
        if os.path.exists("/.flatpak-info"):
            spawn = shutil.which("flatpak-spawn")
            # the Flatpak asks the real system to speak
            return ("host-spd-say", [spawn, "--host", "spd-say", "-e"]) if spawn else (None, None)
        spd = shutil.which("spd-say")
        return ("spd-say", [spd, "-e"]) if spd else (None, None)

    def available(self):
        return self.engine is not None

    def stop(self):
        with self.lock:
            proc, self.proc = self.proc, None
        if proc and proc.poll() is None:
            try:
                proc.terminate()
            except OSError:
                pass
        if self.engine in ("spd-say", "host-spd-say"):
            try:
                subprocess.Popen(self.cmd[:-1] + ["--cancel"], stdin=subprocess.DEVNULL,
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            except OSError:
                pass

    def say(self, text):
        text = " ".join(str(text or "").split())
        if not text or not self.engine:
            return
        try:
            import secretguard
            text = secretguard.redact_text(text).replace(secretguard.HIDDEN, "hidden")
        except Exception:
            return          # if hiding secrets fails, say nothing rather than risk it
        text = text[:4000]
        self.stop()
        try:
            proc = subprocess.Popen(self.cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
                                    stderr=subprocess.DEVNULL,
                                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            proc.stdin.write(text.encode("utf-8", "replace") + b"\n")
            proc.stdin.close()
        except OSError:
            return
        with self.lock:
            self.proc = proc


def screen_reader_running():
    """True if the desktop's screen reader is switched on (GNOME / Ubuntu)."""
    if not shutil.which("gsettings"):
        return False
    try:
        r = subprocess.run(["gsettings", "get", "org.gnome.desktop.a11y.applications",
                            "screen-reader-enabled"], capture_output=True, text=True, timeout=3)
        return r.stdout.strip() == "true"
    except (OSError, subprocess.SubprocessError):
        return False


# ------------------------------------------------------------------ keyboard
def _press(widget):
    """Do what a mouse click on this widget does."""
    if isinstance(widget, tk.Button):
        widget.invoke()
        return
    for seq in ("<Button-1>", "<ButtonRelease-1>"):
        if widget.bind(seq):
            widget.event_generate(seq, x=1, y=1)
    if widget.bind("<Double-Button-1>") and not widget.bind("<Button-1>"):
        widget.event_generate("<Double-Button-1>", x=1, y=1)


def make_keyboard_friendly(root, focus_color, scale=1.0, on_focus=None):
    """Every clickable control in the window can be reached with Tab and pressed with
    Enter or Space, and shows an outline in `focus_color` while it has the focus."""
    thick = max(2, round(2 * scale))
    stack = [root]
    while stack:
        w = stack.pop()
        stack.extend(w.winfo_children())
        clickable = False
        if isinstance(w, tk.Button):
            clickable = True
        elif isinstance(w, (tk.Label, tk.Frame)):
            try:
                clickable = (w.cget("cursor") == "hand2" and
                             bool(w.bind("<Button-1>") or w.bind("<ButtonRelease-1>")))
            except tk.TclError:
                clickable = False
        if not clickable:
            continue
        try:
            bg = w.master.cget("bg") if w.master else w.cget("bg")
            w.configure(takefocus=1, highlightthickness=thick, highlightcolor=focus_color,
                        highlightbackground=bg)
        except tk.TclError:
            continue
        if not getattr(w, "_a11y_keys", False):
            w.bind("<Return>", lambda e, w=w: (_press(w), "break")[1], add="+")
            w.bind("<KP_Enter>", lambda e, w=w: (_press(w), "break")[1], add="+")
            w.bind("<space>", lambda e, w=w: (_press(w), "break")[1], add="+")
            if on_focus:
                w.bind("<FocusIn>", lambda e, w=w: on_focus(w), add="+")
            w._a11y_keys = True


def describe(widget):
    """A short spoken name for a control: its text, or nothing."""
    try:
        text = widget.cget("text")
    except (tk.TclError, AttributeError):
        return ""
    return " ".join(str(text).split())
