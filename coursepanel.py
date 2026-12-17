"""The COURSE section of PyEditor's sidebar.

It reads the learning-notes file the Claude panel uses (Markdown) and, if that file has a
course map, lists the units, lessons and projects:  ✓ done   ▶ where you are   ○ still to come.
Double-click a lesson (or press ▶ Continue) and Claude picks it up.

What it looks for (any course written this way works, not just the Python one):
    ### Unit 1: First steps                 a unit
    - 1.2 Variables and types: ...          a lesson ("number then title")
    - **Warm-up project: Tip Calculator.**  a project (bold, with "project" in it)
and in the progress notes below the map, the newest line that says where you are, like
"Next: Unit 1, Lesson 1.3" or "In Lesson 1.2", plus "Finished Lesson 1.2" / "skipped
Lesson 1.1" lines.
"""
import os
import re
import tkinter as tk
from tkinter import ttk

UNIT = re.compile(r"^#{2,4}\s+((?:Unit|Module|Part|Week|Chapter)\s+(\d+)\s*[:.-]?\s*(.*))$", re.I)
LESSON = re.compile(r"^[-*]\s+(\d+\.\d+)\s+(.+)$")
PROJECT = re.compile(r"^[-*]\s+\*\*(.+?)\*\*")
LESSON_REF = re.compile(r"Lesson\s+(\d+\.\d+)", re.I)


def short_title(text):
    """'Variables and types: text (`str`), ...' -> 'Variables and types'."""
    text = re.sub(r"`([^`]*)`", r"\1", text)
    text = text.split(":")[0].strip()
    return text[:48] + ("…" if len(text) > 48 else "")


def parse_course(md):
    """Returns (units, current_id, done_ids) or None if there's no course map.

    units: [(title, [(item_id, kind, label)])]; kind is "lesson" or "project"."""
    lines = md.splitlines()
    units, cur = [], None
    map_end = 0
    for i, line in enumerate(lines):
        m = UNIT.match(line)
        if m:
            cur = (m.group(1).strip(), [])
            units.append(cur)
            map_end = i
            continue
        if cur is None:
            continue
        if re.match(r"^#{1,3}\s", line):          # another heading ends the unit
            cur = None
            continue
        m = LESSON.match(line)
        if m:
            cur[1].append((m.group(1), "lesson", f"{m.group(1)} {short_title(m.group(2))}"))
            map_end = i
            continue
        m = PROJECT.match(line)
        if m and re.search(r"project|graduation", m.group(1), re.I):
            name = m.group(1).rstrip(".:").strip()
            cur[1].append((f"p:{name}", "project", name))
            map_end = i
    if not any(items for _t, items in units):
        return None
    order = [iid for _t, items in units for iid, _k, _l in items]
    progress = lines[map_end + 1:]
    done, current = set(), None
    for line in progress:
        low = line.lower()
        for m in LESSON_REF.finditer(line):
            before = low[max(0, m.start() - 40):m.start()]
            if re.search(r"(finished|completed|passed|skipped|done with)\s*$", before.strip()) \
                    or re.search(r"\(quiz passed\)|\bdone\b", low[m.end():m.end() + 20]):
                done.add(m.group(1))
        if "next:" in low or re.search(r"\bin lesson\b", low):
            seg = line[low.index("next:"):] if "next:" in low else line
            m = LESSON_REF.search(seg)
            if m and m.group(1) in order:
                current = m.group(1)
            else:   # "Next: Project 1, Milestone 2" / "Next: Tip Calculator"
                for iid in order:
                    if iid.startswith("p:"):
                        words = re.sub(r"^(warm-up\s+)?project(\s+\d+)?:\s*", "", iid[2:],
                                       flags=re.I).split("(")[0].strip()
                        key = iid[2:].split(":")[0].strip().lower()
                        if (words and words.lower() in low) or (key and key in low
                                                                 and "project" in key):
                            current = iid
                            break
    if current:
        for iid in order[:order.index(current)]:
            done.add(iid)
        done.discard(current)
    return units, current, done


class CoursePanel:
    def __init__(self, app, sidebar):
        self.app = app
        self.sidebar = sidebar
        self.frame = tk.Frame(sidebar)
        self.shown = False
        self._mtime = None
        self._path = None
        self.items = {}
        bar, self.title = app.section_header(self.frame, "COURSE")
        app.small_button(bar, "✎", self.open_notes)
        app.small_button(bar, "▶", self.continue_course)
        self.tree = ttk.Treeview(self.frame, show="tree", selectmode="browse")
        sb = ttk.Scrollbar(self.frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.tree.pack(fill="both", expand=True)
        self.tree.bind("<Double-Button-1>", self.on_double)
        self.tree.bind("<Return>", self.on_double)
        app.chrome.append(self.frame)
        self._job = None
        self.refresh()

    def notes_path(self):
        import claude_panel
        return claude_panel.NOTES_PATH

    def refresh(self, force=False):
        """Re-read the notes if they changed (checked every few seconds)."""
        path = self.notes_path()
        try:
            mtime = os.path.getmtime(path)
        except OSError:
            mtime = None
        if force or mtime != self._mtime or path != self._path:
            self._mtime, self._path = mtime, path
            course = None
            if mtime is not None:
                try:
                    with open(path, encoding="utf-8") as f:
                        course = parse_course(f.read())
                except (OSError, UnicodeDecodeError):
                    course = None
            self.show(course)
        self._job = self.app.root.after(3000, self.refresh)

    def show(self, course):
        if not course:
            if self.shown:
                self.sidebar.forget(self.frame)
                self.shown = False
            return
        if not self.shown:
            self.sidebar.add(self.frame, stretch="always", minsize=self.app_px(80),
                             height=self.app_px(self.app.config.get("course_height", 240)))
            self.shown = True
        units, current, done = course
        open_state = {self.tree.item(i, "text"): self.tree.item(i, "open")
                      for i in self.tree.get_children()}
        self.tree.delete(*self.tree.get_children())
        self.items = {}
        total = sum(len(items) for _t, items in units)
        finished = 0
        current_node = None
        for title, items in units:
            unit_done = items and all(iid in done for iid, _k, _l in items)
            has_current = any(iid == current for iid, _k, _l in items)
            node = self.tree.insert("", "end", text=("✓ " if unit_done else "") + title,
                                    open=open_state.get(("✓ " if unit_done else "") + title,
                                                        has_current or not current),
                                    tags=("unit",))
            for iid, kind, label in items:
                if iid in done:
                    mark, tag = "✓", "done"
                    finished += 1
                elif iid == current:
                    mark, tag = "▶", "current"
                else:
                    mark, tag = ("★" if kind == "project" else "○"), "todo"
                child = self.tree.insert(node, "end", text=f"{mark} {label}", tags=(tag,))
                self.items[child] = (iid, kind, label, tag)
                if iid == current:
                    current_node = child
        self.title.configure(text=f"COURSE  {finished}/{total}")
        if current_node:
            self.tree.see(current_node)
        self.apply_theme(self.app.current_theme())

    def app_px(self, n):
        return int(n * getattr(self.app, "ui_scale", 1) + 0.5)

    def apply_theme(self, t):
        self.tree.tag_configure("done", foreground=t["gutter_fg"])
        self.tree.tag_configure("current", foreground=t["string"])
        self.tree.tag_configure("todo", foreground=t["fg"])
        self.tree.tag_configure("unit", foreground=t["defname"])

    # ------------------------------------------------------------- actions
    def on_double(self, _e=None):
        sel = self.tree.selection()
        if not sel or sel[0] not in self.items:
            return "break"
        iid, kind, label, tag = self.items[sel[0]]
        name = label if kind == "project" else f"Lesson {label}"
        if tag == "current":
            q = f"Let's continue my course: {name}. Pick up where I left off."
        elif tag == "done":
            q = f"Let's review {name} from my course: a quick recap and a short quiz."
        else:
            q = (f"I'd like to work on {name} from my course. If I've skipped something "
                 f"I need first, tell me before we start.")
        self.app.claude.ask(q, f"▶ {name}")
        return "break"

    def continue_course(self):
        self.app.claude.ask("Let's continue my course where I left off.",
                            "▶ Continue my course")

    def open_notes(self):
        self.app.claude.open_notes()

    def shutdown(self):
        if self._job:
            self.app.root.after_cancel(self._job)
            self._job = None
