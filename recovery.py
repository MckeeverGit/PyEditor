"""Crash recovery for PyEditor: unsaved work survives a crash or a power cut.

Every few seconds, each tab with unsaved changes is copied to
~/.local/share/pyeditor/recovery/ (a folder only your user account can open; each file is
readable only by you). Saving or closing the tab removes its copy, and so does closing
PyEditor normally. If PyEditor didn't close normally, the next start offers the copies back.

Copies belonging to another PyEditor window that is still open are left alone.

Passwords and keys are never written into a copy: they're replaced with
"[hidden by PyEditor]" (the same check PyEditor uses before sending anything to Claude), and
files made for secrets (.env, key files, credentials...) aren't copied at all.
"""
import json
import os
import sys
import time
import uuid

import secretguard

DATA_DIR = os.path.join(os.environ.get("XDG_DATA_HOME")
                        or os.path.join(os.path.expanduser("~"), ".local", "share"), "pyeditor")
RECOVERY_DIR = os.path.join(DATA_DIR, "recovery")
MAX_BYTES = 20_000_000


def _private_dir():
    os.makedirs(RECOVERY_DIR, mode=0o700, exist_ok=True)
    try:
        os.chmod(RECOVERY_DIR, 0o700)
    except OSError:
        pass
    return RECOVERY_DIR


def _write_private(path, text):
    """Replace path with text, readable only by you, without following a planted link."""
    tmp = f"{path}.{os.getpid()}.part"
    flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_NOFOLLOW", 0)
    fd = os.open(tmp, flags, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(text)
    os.replace(tmp, path)


def _alive(pid):
    if pid == os.getpid():
        return True
    if sys.platform == "win32":
        return False        # (no Windows installer yet; treat older copies as left over)
    try:
        os.kill(pid, 0)     # signal 0 only asks "does it exist?"
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False
    try:        # a recycled number used by some other program doesn't count
        with open(f"/proc/{pid}/cmdline", "rb") as f:
            return b"pyeditor" in f.read().lower()
    except OSError:
        return True


class Recovery:
    def __init__(self):
        self.pid = os.getpid()
        self.saved_rev = {}       # doc uid -> the edit count we last copied

    def path_for(self, doc):
        if not getattr(doc, "recovery_id", None):
            doc.recovery_id = uuid.uuid4().hex
        return os.path.join(RECOVERY_DIR, f"{self.pid}-{doc.recovery_id}.json")

    def snapshot(self, docs):
        """Copy every tab with unsaved changes (only the ones that changed since last time)."""
        for doc in docs:
            if not doc.modified:
                continue
            rev = getattr(doc, "edit_count", 0)
            if self.saved_rev.get(id(doc)) == rev:
                continue
            if doc.path and secretguard.is_secret_file(doc.path):
                continue
            text = doc.text.get("1.0", "end-1c")
            if len(text) > MAX_BYTES:
                continue
            text = secretguard.redact_text(text)
            try:
                _private_dir()
                _write_private(self.path_for(doc), json.dumps({
                    "path": doc.path, "lang": doc.lang, "text": text,
                    "cursor": doc.text.index("insert"), "time": time.time()}))
                self.saved_rev[id(doc)] = rev
            except OSError:
                pass

    def forget(self, doc):
        """The tab was saved or closed: its copy isn't needed."""
        self.saved_rev.pop(id(doc), None)
        if getattr(doc, "recovery_id", None):
            try:
                os.remove(self.path_for(doc))
            except OSError:
                pass

    def forget_all_mine(self):
        try:
            names = os.listdir(RECOVERY_DIR)
        except OSError:
            return
        for name in names:
            if name.startswith(f"{self.pid}-"):
                try:
                    os.remove(os.path.join(RECOVERY_DIR, name))
                except OSError:
                    pass

    def leftovers(self):
        """Copies from a PyEditor that didn't close normally: [(file, data)], oldest first."""
        try:
            names = os.listdir(RECOVERY_DIR)
        except OSError:
            return []
        found = []
        for name in names:
            full = os.path.join(RECOVERY_DIR, name)
            if name.endswith(".part"):
                if time.time() - os.path.getmtime(full) > 3600:
                    try:
                        os.remove(full)
                    except OSError:
                        pass
                continue
            if not name.endswith(".json") or "-" not in name:
                continue
            try:
                pid = int(name.split("-", 1)[0])
            except ValueError:
                continue
            if _alive(pid):
                continue
            try:
                if os.path.islink(full) or os.path.getsize(full) > MAX_BYTES * 2:
                    continue
                with open(full, encoding="utf-8") as f:
                    data = json.load(f)
                if not isinstance(data, dict) or not isinstance(data.get("text"), str):
                    continue
            except (OSError, ValueError):
                continue
            found.append((full, data))
        found.sort(key=lambda fd: fd[1].get("time", 0))
        return found

    @staticmethod
    def discard(files):
        for full in files:
            try:
                os.remove(full)
            except OSError:
                pass
