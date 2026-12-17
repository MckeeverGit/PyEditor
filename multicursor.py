"""Multiple cursors for PyEditor: type in several places at once.

- Alt+Click adds a cursor where you click.
- Ctrl+Shift+Up / Ctrl+Shift+Down (or Shift+Alt+Up/Down) add a cursor on the line above/below.
- Ctrl+D selects the word at the cursor; press it again to add the next copy of that text.
- Ctrl+Shift+L adds a cursor at every copy of the selected text.
- Escape (or a plain click) goes back to one cursor.

While there are extra cursors, typing, Backspace, Delete, Enter, Tab, paste and the arrow,
Home and End keys work at every cursor. One Ctrl+Z undoes the whole edit.
"""
import tkinter as tk

TAG = "MultiCursorKeys"


class MultiCursor:
    def __init__(self, app, text, indent="    "):
        self.app = app
        self.t = text
        self.indent = indent
        self.cursors = []      # [{"head": mark, "anchor": mark or None}]
        self._n = 0
        tags = list(text.bindtags())
        if TAG not in tags:
            text.bindtags((TAG,) + tuple(tags))
        text.bind("<Alt-Button-1>", self.on_alt_click)

    # -- class-wide key handling (runs before the editor's own keys)
    @staticmethod
    def install(root):
        root.bind_class(TAG, "<Key>", MultiCursor._dispatch)
        root.bind_class(TAG, "<Button-1>", MultiCursor._click)

    @staticmethod
    def _of(widget):
        return getattr(widget, "_multicursor", None)

    @staticmethod
    def _dispatch(e):
        mc = MultiCursor._of(e.widget)
        if mc and mc.cursors:
            return mc.on_key(e)
        return None

    @staticmethod
    def _click(e):
        mc = MultiCursor._of(e.widget)
        if mc and mc.cursors and not (e.state & 0x8):     # a plain click: one cursor again
            mc.clear()
        return None

    # -- cursors
    def _new_mark(self, index, prefix="mc"):
        self._n += 1
        name = f"{prefix}{self._n}"
        self.t.mark_set(name, index)
        self.t.mark_gravity(name, "right")
        return name

    def add(self, index, anchor=None):
        t = self.t
        index = t.index(index)
        if t.compare(index, "==", "insert") and not anchor:
            return False
        for c in self.cursors:
            if t.compare(c["head"], "==", index):
                return False
        a = None
        if anchor is not None:
            a = self._new_mark(anchor, "mca")
            t.mark_gravity(a, "left")
        self.cursors.append({"head": self._new_mark(index), "anchor": a})
        self.draw()
        return True

    def clear(self):
        t = self.t
        for c in self.cursors:
            for m in (c["head"], c["anchor"]):
                if m:
                    try:
                        t.mark_unset(m)
                    except tk.TclError:
                        pass
        self.cursors = []
        t.tag_remove("mcursor", "1.0", "end")
        t.tag_remove("mcsel", "1.0", "end")

    def count(self):
        return len(self.cursors) + 1

    def draw(self):
        t = self.t
        t.tag_remove("mcursor", "1.0", "end")
        t.tag_remove("mcsel", "1.0", "end")
        for c in self.cursors:
            t.tag_add("mcursor", c["head"])
            if c["anchor"] and t.compare(c["anchor"], "<", c["head"]):
                t.tag_add("mcsel", c["anchor"], c["head"])
        t.tag_raise("mcursor")

    def _all_ranges(self):
        """(start, end, kind, cursor) for every cursor: kind "main" or "extra"."""
        t = self.t
        out = []
        if t.tag_ranges("sel"):
            out.append((t.index("sel.first"), t.index("sel.last"), "main", None))
        else:
            i = t.index("insert")
            out.append((i, i, "main", None))
        for c in self.cursors:
            h = t.index(c["head"])
            a = t.index(c["anchor"]) if c["anchor"] else h
            s, e = (a, h) if t.compare(a, "<=", h) else (h, a)
            out.append((s, e, "extra", c))
        return out

    def _drop_anchors(self):
        t = self.t
        for c in self.cursors:
            if c["anchor"]:
                t.mark_unset(c["anchor"])
                c["anchor"] = None
        t.tag_remove("sel", "1.0", "end")

    def _dedupe(self):
        t = self.t
        seen = [t.index("insert")]
        keep = []
        for c in self.cursors:
            i = t.index(c["head"])
            if i in seen:
                t.mark_unset(c["head"])
                if c["anchor"]:
                    t.mark_unset(c["anchor"])
                continue
            seen.append(i)
            keep.append(c)
        self.cursors = keep

    # -- editing
    def edit(self, make):
        """Replace each cursor's selection (or nothing) with make(start, end)'s text,
        last position first, as one undo step. make may return None to skip a cursor."""
        t = self.t
        ranges = sorted(self._all_ranges(), key=lambda r: tuple(map(int, r[0].split("."))),
                        reverse=True)
        auto = t.cget("autoseparators")
        t.configure(autoseparators=False)
        t.edit_separator()
        try:
            for s, e, kind, c in ranges:
                result = make(s, e)
                if result is None:
                    continue
                del_s, del_e, new = result
                # pin the positions down now: "3.2-1c" would mean something else after
                # the delete
                del_s, del_e = t.index(del_s), t.index(del_e)
                if t.compare(del_s, "<", del_e):
                    t.delete(del_s, del_e)
                if new:
                    t.insert(del_s, new)
                if kind == "main":
                    t.mark_set("insert", f"{del_s}+{len(new)}c")
                else:
                    t.mark_set(c["head"], f"{del_s}+{len(new)}c")
        finally:
            t.edit_separator()
            t.configure(autoseparators=auto)
        self._drop_anchors()
        self._dedupe()
        self.draw()
        self.app.after_cursor_move()

    def move(self, where):
        """Move every cursor. where(index) gives the new index."""
        t = self.t
        self._drop_anchors()
        t.mark_set("insert", where(t.index("insert")))
        for c in self.cursors:
            t.mark_set(c["head"], where(t.index(c["head"])))
        self._dedupe()
        self.draw()
        t.see("insert")
        self.app.after_cursor_move()

    def on_key(self, e):
        t = self.t
        ks = e.keysym
        ctrl, alt = bool(e.state & 0x4), bool(e.state & 0x8)
        if ks == "Escape":
            self.clear()
            return "break"
        if ctrl and ks.lower() in ("c", "d", "l", "s", "f", "h", "z", "y", "a"):
            if ks.lower() in ("z", "y", "a"):
                self.clear()        # undo/redo/select all: back to one cursor
            return None             # copy, Ctrl+D, save, find... work as usual
        if ctrl and ks.lower() == "v" or ks == "Insert" and e.state & 0x1:
            try:
                clip = t.clipboard_get()
            except tk.TclError:
                return "break"
            self.edit(lambda s, e_: (s, e_, clip))
            return "break"
        if ctrl and ks in ("Up", "Down"):
            return None
        if ks in ("Shift_L", "Shift_R", "Control_L", "Control_R", "Alt_L", "Alt_R",
                  "Super_L", "Super_R", "Caps_Lock", "ISO_Level3_Shift"):
            return None
        if ks == "BackSpace":
            def back(s, e_):
                if s != e_:
                    return s, e_, ""
                if t.compare(s, "==", "1.0"):
                    return None
                return f"{s}-1c", s, ""
            self.edit(back)
            return "break"
        if ks == "Delete":
            def fwd(s, e_):
                if s != e_:
                    return s, e_, ""
                if t.compare(s, ">=", "end-1c"):
                    return None
                return s, f"{s}+1c", ""
            self.edit(fwd)
            return "break"
        if ks in ("Return", "KP_Enter"):
            def newline(s, e_):
                line = t.get(f"{s} linestart", f"{s} lineend")
                lead = line[:len(line) - len(line.lstrip(" \t"))]
                return s, e_, "\n" + lead
            self.edit(newline)
            return "break"
        if ks == "Tab":
            self.edit(lambda s, e_: (s, e_, self.indent))
            return "break"
        if ks in ("Left", "Right", "Home", "End", "Up", "Down") and not ctrl and not alt:
            def where(i):
                line, col = map(int, i.split("."))
                if ks == "Left":
                    return t.index(f"{i}-1c")
                if ks == "Right":
                    return t.index(f"{i}+1c")
                if ks == "Home":
                    text = t.get(f"{line}.0", f"{line}.0 lineend")
                    first = len(text) - len(text.lstrip(" \t"))
                    return f"{line}.{first if col != first else 0}"
                if ks == "End":
                    return t.index(f"{line}.0 lineend")
                target = line - 1 if ks == "Up" else line + 1
                last = int(t.index("end-1c").split(".")[0])
                target = max(1, min(last, target))
                return t.index(f"{target}.{col}")   # Tk clamps the column to the line
            self.move(where)
            return "break"
        if e.char and (e.char.isprintable() or e.char == " ") and not ctrl and not alt:
            ch = e.char
            self.edit(lambda s, e_: (s, e_, ch))
            return "break"
        if ctrl or alt or ks.startswith("F"):
            return None
        return "break"

    # -- adding cursors
    def on_alt_click(self, e):
        t = self.t
        idx = t.index(f"@{e.x},{e.y}")
        if not self.add(idx):
            # clicking an existing cursor removes it
            for c in list(self.cursors):
                if t.compare(c["head"], "==", idx):
                    t.mark_unset(c["head"])
                    self.cursors.remove(c)
            self.draw()
        self.app.flash_status(f"{self.count()} cursors. Escape goes back to one.", 3)
        return "break"

    def add_vertical(self, step):
        t = self.t
        heads = [t.index("insert")] + [t.index(c["head"]) for c in self.cursors]
        lines = [int(h.split(".")[0]) for h in heads]
        col = int(t.index("insert").split(".")[1])
        edge = min(lines) if step < 0 else max(lines)
        target = edge + step
        last = int(t.index("end-1c").split(".")[0])
        if 1 <= target <= last:
            self.add(t.index(f"{target}.{col}"))
            t.see(f"{target}.0")
            self.app.flash_status(f"{self.count()} cursors. Escape goes back to one.", 3)

    def _word_at_insert(self):
        t = self.t
        s = t.index("insert wordstart")
        e = t.index("insert wordend")
        word = t.get(s, e)
        if not word.strip() or not (word[0].isalnum() or word[0] == "_"):
            s = t.index("insert-1c wordstart")
            e = t.index("insert-1c wordend")
            word = t.get(s, e)
        if not word.strip() or not (word[0].isalnum() or word[0] == "_"):
            return None
        return s, e

    def add_next_match(self):
        """Ctrl+D: select the word, then add the next copy of the selected text."""
        t = self.t
        if not t.tag_ranges("sel"):
            r = self._word_at_insert()
            if r:
                t.tag_add("sel", *r)
                t.mark_set("insert", r[1])
            return
        needle = t.get("sel.first", "sel.last")
        if not needle:
            return
        ends = [t.index("sel.last")] + [t.index(c["head"]) for c in self.cursors]
        start = max(ends, key=lambda i: tuple(map(int, i.split("."))))
        for _ in range(2):
            pos = t.search(needle, start, stopindex="end", exact=True)
            if not pos:
                start = "1.0"
                continue
            end = f"{pos}+{len(needle)}c"
            if t.compare(pos, "==", "sel.first"):
                break
            if any(t.compare(c["head"], "==", end) for c in self.cursors):
                start = end
                continue
            self.add(end, anchor=pos)
            t.see(pos)
            self.app.flash_status(f"{self.count()} cursors on “{needle[:30]}”. "
                                  "Escape goes back to one.", 3)
            return
        self.app.flash_status("No more copies of the selection.", 3)

    def add_all_matches(self):
        """Ctrl+Shift+L: a cursor at every copy of the selected text."""
        t = self.t
        if not t.tag_ranges("sel"):
            r = self._word_at_insert()
            if not r:
                return
            t.tag_add("sel", *r)
            t.mark_set("insert", r[1])
        needle = t.get("sel.first", "sel.last")
        first = t.index("sel.first")
        pos = "1.0"
        added = 0
        while True:
            pos = t.search(needle, pos, stopindex="end", exact=True)
            if not pos:
                break
            end = t.index(f"{pos}+{len(needle)}c")
            if t.compare(pos, "!=", first) and self.add(end, anchor=pos):
                added += 1
            pos = end
            if added > 2000:
                break
        self.app.flash_status(f"{self.count()} cursors on “{needle[:30]}”. "
                              "Escape goes back to one.", 3)

    def apply_theme(self, theme):
        self.t.tag_configure("mcursor", background=theme["cursor"], foreground=theme["bg"])
        self.t.tag_configure("mcsel", background=theme["select"])


def attach(app, text, indent="    "):
    if not getattr(text, "_multicursor", None):
        text._multicursor = MultiCursor(app, text, indent)
    return text._multicursor
