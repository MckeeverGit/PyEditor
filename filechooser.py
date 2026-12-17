"""File chooser windows for PyEditor.

Uses Ubuntu's own file chooser (zenity, GTK) when it's available. Unlike Tk's basic
dialog, that one has a New Folder button, bookmarks, search and a stable folder drop-down.
Falls back to Tk's dialog when zenity is missing (and inside the snap, which can't run
programs from the host system).

While the chooser is open, PyEditor keeps redrawing but ignores clicks and keys, just
like with a normal dialog.
"""
import os
import shutil
import subprocess
import threading
import time
import tkinter as tk
from tkinter import filedialog

IN_SNAP = bool(os.environ.get("SNAP"))
IN_FLATPAK = os.path.exists("/.flatpak-info")
_host_zenity = None


def _zenity():
    """The command that starts zenity, as a list, or None."""
    global _host_zenity
    if IN_SNAP:
        return None
    if IN_FLATPAK:   # the sandbox has no zenity: use the one on the real system, if any
        if _host_zenity is None:
            try:
                ok = subprocess.run(["flatpak-spawn", "--host", "which", "zenity"],
                                    capture_output=True, timeout=5).returncode == 0
            except (OSError, subprocess.SubprocessError):
                ok = False
            _host_zenity = ["flatpak-spawn", "--host", "zenity"] if ok else []
        return _host_zenity or None
    z = shutil.which("zenity")
    return [z] if z else None


def choose_path(root, mode, title=None, initialdir=None, initialfile=None,
                filetypes=(), defaultextension=None):
    """Ask for a path.

    mode: "open" (one file), "open_many" (list of files), "save" or "folder".
    filetypes: [(label, "*.py *.pyw"), ...] as for tkinter.filedialog.
    Returns "" (or [] for open_many) when cancelled.
    """
    initialdir = initialdir if initialdir and os.path.isdir(initialdir) else os.path.expanduser("~")
    zenity = _zenity()
    if not zenity:
        return _tk_dialog(root, mode, title, initialdir, initialfile, filetypes, defaultextension)

    args = zenity + ["--file-selection", "--modal"]
    if title:
        args.append(f"--title={title}")
    if mode == "folder":
        args.append("--directory")
    else:
        for label, pats in filetypes:
            args.append(f"--file-filter={label} | {pats}")
    if mode == "save":
        args += ["--save", "--filename=" + os.path.join(initialdir, initialfile or "untitled")]
    else:
        args.append("--filename=" + os.path.join(initialdir, ""))
    if mode == "open_many":
        args += ["--multiple", "--separator=\n"]

    result = {}

    def run():
        try:
            r = subprocess.run(args, capture_output=True, text=True)
            result["out"] = r.stdout.rstrip("\n") if r.returncode == 0 else ""
        except OSError:
            result["fail"] = True

    t = threading.Thread(target=run, daemon=True)
    t.start()
    _wait(root, t)
    if result.get("fail"):
        return _tk_dialog(root, mode, title, initialdir, initialfile, filetypes, defaultextension)

    out = result.get("out", "")
    if mode == "open_many":
        return [p for p in out.split("\n") if p]
    if mode == "save" and out and defaultextension and not os.path.splitext(out)[1]:
        out += defaultextension
    return out


def _wait(root, thread):
    """Keep the window drawn (so the desktop doesn't call it "not responding") while
    blocking clicks and keys until the chooser closes."""
    busy = False
    try:
        root.tk.call("tk", "busy", "hold", root)
        busy = True
    except tk.TclError:
        pass
    try:
        while thread.is_alive():
            try:
                root.update()
            except tk.TclError:
                break
            time.sleep(0.02)
    finally:
        if busy:
            try:
                root.tk.call("tk", "busy", "forget", root)
            except tk.TclError:
                pass


def _tk_dialog(root, mode, title, initialdir, initialfile, filetypes, defaultextension):
    kw = {"parent": root, "initialdir": initialdir}
    if title:
        kw["title"] = title
    if mode == "folder":
        return filedialog.askdirectory(**kw) or ""
    kw["filetypes"] = list(filetypes) or [("All files", "*")]
    if mode == "open":
        return filedialog.askopenfilename(**kw) or ""
    if mode == "open_many":
        return list(filedialog.askopenfilenames(**kw) or [])
    return filedialog.asksaveasfilename(initialfile=initialfile or "",
                                        defaultextension=defaultextension or "", **kw) or ""
