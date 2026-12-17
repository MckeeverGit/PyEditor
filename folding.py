"""Code folding for PyEditor: hide a block (a function, class, loop, HTML element...) so it
takes one line.

Click ▾ beside a line number to fold the block under it, ▸ to open it again, or use
Ctrl+Shift+[ / Ctrl+Shift+] for the block the cursor is in. Edit > Fold All / Unfold All
do every block.

A block is the lines under a line that are indented further than it (so it works for
Python and for neatly indented HTML, CSS and JavaScript). Folded lines are only hidden, never
removed: saving, searching and copying still see the whole file, and moving the cursor or a
search into a folded block opens it.
"""
import itertools

_ids = itertools.count(1)


def _indent(line):
    return len(line) - len(line.lstrip(" \t"))


def fold_end(lines, n):
    """If line n (1-based) starts a block, the last line of that block, else None."""
    if n < 1 or n > len(lines):
        return None
    head = lines[n - 1]
    if not head.strip():
        return None
    base = _indent(head)
    end = None
    for k in range(n, len(lines)):
        line = lines[k]
        if not line.strip():
            continue
        if _indent(line) > base:
            end = k + 1
        else:
            break
    return end


def is_foldable(lines, i):
    """True if lines[i] (0-based) starts a block: the next non-blank line is indented more.
    Cheap: used for every visible line to draw the ▾ arrows."""
    if i < 0 or i >= len(lines) or not lines[i].strip():
        return False
    for k in range(i + 1, len(lines)):
        if lines[k].strip():
            return _indent(lines[k]) > _indent(lines[i])
    return False


class Folding:
    def __init__(self, app):
        self.app = app

    # -- what is folded
    @staticmethod
    def _fold_tags(t, index):
        return [tag for tag in t.tag_names(index) if tag.startswith("fold_")]

    def folded_at(self, t, line):
        """The fold tag whose hidden part starts at the end of this line, or None."""
        tags = self._fold_tags(t, f"{line}.0 lineend")
        for tag in tags:
            first = t.tag_ranges(tag)
            if first and t.compare(first[0], "==", f"{line}.0 lineend"):
                return tag
        return None

    def foldable(self, t, line, lines=None):
        if lines is None:
            last = int(t.index("end-1c").split(".")[0])
            # only look as far as needed: the block can't be longer than the file
            lines = t.get("1.0", "end-1c").split("\n") if last < 4000 else None
        if lines is None:
            chunk = t.get(f"{line}.0", f"{line}.0 + 400 lines").split("\n")
            end = fold_end(chunk, 1)
            return None if end is None else line + end - 1
        return fold_end(lines, line)

    # -- fold / unfold
    def fold(self, t, line):
        if self.folded_at(t, line):
            return True
        end = self.foldable(t, line)
        if not end:
            return False
        tag = f"fold_{next(_ids)}"
        t.tag_configure(tag, elide=True)
        t.tag_add(tag, f"{line}.0 lineend", f"{end}.0 lineend")
        t.tag_add("folded_head", f"{line}.0", f"{line}.0 lineend")
        # keep the cursor out of the hidden part
        if t.compare("insert", ">", f"{line}.0 lineend") and \
                t.compare("insert", "<=", f"{end}.0 lineend"):
            t.mark_set("insert", f"{line}.0 lineend")
        self._redraw()
        return True

    def unfold(self, t, line):
        tag = self.folded_at(t, line)
        if not tag:
            return False
        t.tag_delete(tag)
        t.tag_remove("folded_head", f"{line}.0", f"{line}.0 lineend")
        self._redraw()
        return True

    def toggle(self, t, line):
        if not self.unfold(t, line):
            self.fold(t, line)

    def block_head(self, t, line):
        """The line that starts the block the cursor is in (this line if it starts one)."""
        lines = t.get("1.0", "end-1c").split("\n")
        if fold_end(lines, line):
            return line
        here = lines[line - 1] if line <= len(lines) else ""
        k = line - 1
        while k >= 1 and not lines[k - 1].strip():
            k -= 1
        base = _indent(here) if here.strip() else (_indent(lines[k - 1]) if k >= 1 else 0)
        for n in range(line - 1, 0, -1):
            s = lines[n - 1]
            if s.strip() and _indent(s) < base and fold_end(lines, n):
                return n
        return None

    def fold_here(self, t):
        line = int(t.index("insert").split(".")[0])
        head = self.block_head(t, line)
        if head and self.fold(t, head):
            t.mark_set("insert", f"{head}.0 lineend")
            t.see("insert")
            self.app.flash_status(f"Folded the block at line {head}. "
                                  "Ctrl+Shift+] opens it.", 3)

    def unfold_here(self, t):
        line = int(t.index("insert").split(".")[0])
        if not self.unfold(t, line):
            self.reveal(t, "insert")

    def fold_all(self, t):
        lines = t.get("1.0", "end-1c").split("\n")
        n = 1
        count = 0
        while n <= len(lines):
            end = fold_end(lines, n)
            if end:
                if not self.folded_at(t, n):
                    tag = f"fold_{next(_ids)}"
                    t.tag_configure(tag, elide=True)
                    t.tag_add(tag, f"{n}.0 lineend", f"{end}.0 lineend")
                    t.tag_add("folded_head", f"{n}.0", f"{n}.0 lineend")
                    count += 1
                n = end + 1        # top-level blocks only
            else:
                n += 1
        t.mark_set("insert", "insert linestart")
        while self._fold_tags(t, "insert") and t.compare("insert", ">", "1.0"):
            t.mark_set("insert", "insert -1 lines linestart")
        self._redraw()
        return count

    def unfold_all(self, t):
        for tag in t.tag_names():
            if tag.startswith("fold_"):
                t.tag_delete(tag)
        t.tag_remove("folded_head", "1.0", "end")
        self._redraw()

    def reveal(self, t, index):
        """Open every fold hiding this position (used by the cursor, Find and Go to Line)."""
        opened = False
        for tag in self._fold_tags(t, index):
            ranges = t.tag_ranges(tag)
            if ranges and t.compare(index, ">", ranges[0]):
                head = t.index(f"{ranges[0]} linestart")
                t.tag_delete(tag)
                t.tag_remove("folded_head", head, f"{head} lineend")
                opened = True
        if opened:
            self._redraw()
        return opened

    def check(self, t):
        """After an edit: drop folds that no longer start at the end of a line (for
        example after the line above them was deleted), so nothing stays hidden by mistake."""
        changed = False
        for tag in t.tag_names():
            if not tag.startswith("fold_"):
                continue
            r = t.tag_ranges(tag)
            if not r or t.compare(r[0], "!=", f"{r[0]} lineend") or \
                    t.compare(r[0], "==", r[1]):
                head = t.index(f"{r[0]} linestart") if r else None
                t.tag_delete(tag)
                if head:
                    t.tag_remove("folded_head", head, f"{head} lineend")
                changed = True
        if changed:
            self._redraw()

    def _redraw(self):
        doc = self.app.doc
        if doc:
            doc.gutter.redraw()
            for g in getattr(doc, "extra_gutters", []):
                g.redraw()
