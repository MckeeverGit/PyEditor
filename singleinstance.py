"""One PyEditor window: opening a file (from the file manager, a terminal, or "Open With")
while PyEditor is already running opens it in a new tab of that window, and brings the
window to the front, instead of starting a second PyEditor.

The running PyEditor listens on a local socket file in a folder only your account can
open (your runtime folder, or a private 0700 folder). Nothing listens on the network,
and on Linux it also checks that whoever connects is your own user account. Only a list
of file paths is accepted.

Not used on Windows yet. `pyeditor --new-window` (or PYEDITOR_NEW_WINDOW=1) starts a
separate window anyway.
"""
import json
import os
import socket
import stat
import struct
import sys
import tempfile
import threading

MAX_MESSAGE = 256_000
SUPPORTED = sys.platform != "win32" and hasattr(socket, "AF_UNIX")


def _private_dir():
    """A folder only this user can use, or None."""
    uid = os.getuid()
    candidates = []
    run = os.environ.get("XDG_RUNTIME_DIR")
    if run:
        candidates.append(os.path.join(run, "pyeditor"))
    candidates.append(os.path.join(tempfile.gettempdir(), f"pyeditor-{uid}"))
    for d in candidates:
        try:
            os.makedirs(d, mode=0o700, exist_ok=True)
            st = os.lstat(d)
            if (stat.S_ISDIR(st.st_mode) and st.st_uid == uid
                    and stat.S_IMODE(st.st_mode) & 0o077 == 0):
                return d
        except OSError:
            continue
    return None


def socket_path():
    d = _private_dir()
    if not d:
        return None
    name = "pyeditor.sock"
    if os.environ.get("SNAP_NAME"):
        name = "pyeditor-snap.sock"
    return os.path.join(d, name)


def wanted(argv):
    return (SUPPORTED and "--new-window" not in argv
            and os.environ.get("PYEDITOR_NEW_WINDOW") != "1")


def forward(argv):
    """If a PyEditor is already running, hand it these files and return True (this one
    should then quit). False if this one should start normally."""
    if not wanted(argv):
        return False
    path = socket_path()
    if not path or not os.path.exists(path):
        return False
    files = [os.path.abspath(a) for a in argv if not a.startswith("--")]
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
            s.settimeout(3)
            s.connect(path)
            s.sendall((json.dumps({"open": files}) + "\n").encode("utf-8"))
            s.shutdown(socket.SHUT_WR)
            reply = s.recv(64)
        return reply.startswith(b"ok")
    except OSError:
        return False             # nobody answering (left over from a crash): start normally


class Server:
    def __init__(self, app):
        self.app = app
        self.sock = None
        self.path = None

    def start(self, argv=()):
        if not wanted(list(argv)):
            return False
        path = socket_path()
        if not path:
            return False
        try:
            st = os.lstat(path)
            if stat.S_ISSOCK(st.st_mode) and st.st_uid == os.getuid():
                try:                     # is another PyEditor still answering there?
                    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as probe:
                        probe.settimeout(1)
                        probe.connect(path)
                    return False         # yes: leave it be
                except OSError:
                    os.unlink(path)      # no: left over from a PyEditor that crashed
            else:
                return False             # something else is there: leave it alone
        except FileNotFoundError:
            pass
        except OSError:
            return False
        try:
            s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            old = os.umask(0o177)
            try:
                s.bind(path)
            finally:
                os.umask(old)
            os.chmod(path, 0o600)
            s.listen(4)
        except OSError:
            return False
        self.sock, self.path = s, path
        threading.Thread(target=self._serve, args=(s,), daemon=True).start()
        return True

    def _peer_ok(self, conn):
        if hasattr(socket, "SO_PEERCRED"):
            try:
                creds = conn.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED,
                                        struct.calcsize("3i"))
                _pid, uid, _gid = struct.unpack("3i", creds)
                return uid == os.getuid()
            except OSError:
                return False
        return True                      # the folder is private to this user anyway

    def _serve(self, sock):
        while True:
            try:
                conn, _ = sock.accept()
            except OSError:
                return
            try:
                conn.settimeout(3)
                if not self._peer_ok(conn):
                    continue
                data = b""
                while len(data) < MAX_MESSAGE:
                    chunk = conn.recv(65536)
                    if not chunk:
                        break
                    data += chunk
                try:
                    msg = json.loads(data.decode("utf-8"))
                except ValueError:
                    continue
                files = msg.get("open") if isinstance(msg, dict) else None
                if not isinstance(files, list):
                    continue
                files = [f for f in files[:100] if isinstance(f, str) and os.path.isabs(f)
                         and "\x00" not in f and not os.path.isdir(f)]
                self.app._queue.put((self.open_here, (files,)))
                conn.sendall(b"ok\n")
            except OSError:
                pass
            finally:
                try:
                    conn.close()
                except OSError:
                    pass

    def open_here(self, files):
        app = self.app
        for f in files:
            app.open_file(f)
        root = app.root
        try:
            root.deiconify()
            root.lift()
            root.attributes("-topmost", True)
            root.after(300, lambda: root.attributes("-topmost", False))
            root.focus_force()
            if app.doc:
                app.text.focus_set()
        except Exception:                # noqa: BLE001  (a window manager quirk)
            pass

    def stop(self):
        if self.sock is not None:
            try:
                self.sock.close()
            except OSError:
                pass
            try:
                st = os.lstat(self.path)
                if stat.S_ISSOCK(st.st_mode):
                    os.unlink(self.path)
            except OSError:
                pass
            self.sock = None
