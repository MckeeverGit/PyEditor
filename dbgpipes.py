"""The two private pipes between PyEditor and a program being debugged.

Nothing listens on the network: the pipes are made by PyEditor and handed only to the
program it starts.
- Linux and Mac: the program gets the pipes' file numbers (subprocess pass_fds).
- Windows: the program gets the pipes' handles, and only those (a handle list), and
  opens them with msvcrt.

This file has no tkinter in it, so the program's side can use it too.
"""
import os
import sys

WINDOWS = sys.platform == "win32"


class ParentPipes:
    """PyEditor's side. Use popen_kwargs() and env_value when starting the program, then
    started(ok) to close the program's ends here; to_child / from_child are PyEditor's ends
    (file numbers)."""

    def __init__(self):
        c_r, self.to_child = os.pipe()        # PyEditor -> program
        self.from_child, c_w = os.pipe()      # program -> PyEditor
        self._child = (c_r, c_w)
        if WINDOWS:
            import msvcrt
            handles = [msvcrt.get_osfhandle(fd) for fd in self._child]
            for h in handles:
                os.set_handle_inheritable(h, True)
            self._handles = handles
            self.env_value = "h:%d,%d" % tuple(handles)
        else:
            self._handles = []
            self.env_value = "%d,%d" % self._child

    def popen_kwargs(self):
        if WINDOWS:
            import subprocess
            si = subprocess.STARTUPINFO()
            # only these two handles are passed on (plus the program's own stdin/out/err)
            si.lpAttributeList = {"handle_list": list(self._handles)}
            return {"startupinfo": si, "close_fds": True}
        return {"pass_fds": self._child}

    def started(self, ok):
        """After Popen: the program has its copies now, so close ours of its ends. If it
        didn't start, close everything."""
        for fd in self._child:
            try:
                os.close(fd)
            except OSError:
                pass
        if not ok:
            for fd in (self.to_child, self.from_child):
                try:
                    os.close(fd)
                except OSError:
                    pass


def child_fds(value):
    """The program's side: turn PYEDITOR_DEBUG's value into (read fd, write fd)."""
    if not isinstance(value, str) or len(value) > 60:
        raise ValueError("bad debugger pipes")
    if value.startswith("h:"):
        import msvcrt
        r, w = (int(x) for x in value[2:].split(","))
        return msvcrt.open_osfhandle(r, os.O_RDONLY), msvcrt.open_osfhandle(w, 0)
    r, w = (int(x) for x in value.split(","))
    return r, w
