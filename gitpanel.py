"""The GIT tab in PyEditor's bottom panel: see what changed, read the changes, commit,
pull and push. It uses the `git` command, so it works with any Git host (GitHub, ...).

Safe by design: it never force-pushes, and Pull only fast-forwards (it won't silently
merge). Anything risky is left to the terminal.
"""
import os
import shutil
import subprocess
import threading
import tkinter as tk
from tkinter import ttk

import secretguard

STATUS_WORDS = {"M": "changed", "A": "added", "D": "deleted", "R": "renamed",
                "C": "copied", "U": "conflict", "?": "new", "T": "type changed"}


def git_env():
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0", LC_ALL="C")
    # never wait for a password prompt nobody can see
    env.setdefault("GIT_SSH_COMMAND", "ssh -o BatchMode=yes")
    return env


IN_FLATPAK = os.path.exists("/.flatpak-info")


def git_command(cwd):
    """How to start git: the installed one, or (in the Flatpak, which has no git of
    its own) the one on your real system through flatpak-spawn. None if there is none."""
    git = shutil.which("git")
    if git:
        return [git]
    if IN_FLATPAK and shutil.which("flatpak-spawn"):
        env = git_env()
        return (["flatpak-spawn", "--host", f"--directory={cwd}"]
                + [f"--env={k}={env[k]}" for k in ("GIT_TERMINAL_PROMPT", "LC_ALL", "GIT_SSH_COMMAND")]
                + ["git"])
    return None


def run_git(args, cwd, timeout=120):
    """Returns (ok, output)."""
    git = git_command(cwd)
    if not git:
        return False, "Git isn't installed. Install it with: sudo apt install git"
    try:
        r = subprocess.run(git + args, cwd=cwd, capture_output=True, text=True,
                           timeout=timeout, env=git_env())
    except subprocess.TimeoutExpired:
        return False, "Git took too long (no internet, or waiting for a password?)."
    except OSError as ex:
        return False, str(ex)
    out = (r.stdout + ("\n" if r.stdout and r.stderr else "") + r.stderr).strip()
    if git[0] == "flatpak-spawn" and r.returncode == 127 and "git" in out:
        return False, "Git isn't installed on this computer. Install it with: sudo apt install git"
    return r.returncode == 0, out


def parse_status(text):
    """`git status --porcelain=v1 -b` -> (branch_line, [(code, word, path)])."""
    branch, files = "", []
    for line in text.splitlines():
        if line.startswith("## "):
            branch = line[3:]
            continue
        if len(line) < 4:
            continue
        x, y, path = line[0], line[1], line[3:]
        code = x if x not in " ?" else y
        if line.startswith("??"):
            code = "?"
        if " -> " in path:
            path = path.split(" -> ", 1)[1]
        files.append((code, STATUS_WORDS.get(code, code), path.strip('"')))
    return branch, files


class GitPanel:
    def __init__(self, app, parent):
        self.app = app
        self.repo = None
        self.busy = False
        self.frame = tk.Frame(parent)
        f = self.frame
        ui = app.ui_font

        top = tk.Frame(f)
        top.pack(fill="x", padx=app_px(app, 8), pady=(app_px(app, 4), 0))
        self.info = tk.Label(top, anchor="w", font=ui, text="")
        self.info.pack(side="left", fill="x", expand=True)
        self.buttons = {}
        for key, label, cmd in (("refresh", "↻ Refresh", self.refresh),
                                ("pull", "⇣ Pull", self.pull),
                                ("push", "⇡ Push", self.push),
                                ("init", "Start a Repository Here", self.init_repo)):
            b = tk.Button(top, text=label, command=cmd, relief="flat", bd=0, cursor="hand2",
                          padx=app_px(app, 8), pady=app_px(app, 1), font=ui)
            self.buttons[key] = b
        for key in ("push", "pull", "refresh"):
            self.buttons[key].pack(side="right", padx=app_px(app, 2))

        body = tk.Frame(f)
        body.pack(fill="both", expand=True, padx=app_px(app, 8), pady=app_px(app, 4))
        self.tree = ttk.Treeview(body, columns=("what",), show="headings",
                                 selectmode="browse", height=4)
        self.tree.heading("what", text="Changed files (double-click to open)", anchor="w")
        sb = ttk.Scrollbar(body, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.tree.pack(fill="both", expand=True)
        self.tree.bind("<Double-Button-1>", self.open_selected)
        self.tree.bind("<Return>", self.open_selected)
        self.paths = {}

        bottom = tk.Frame(f)
        bottom.pack(fill="x", padx=app_px(app, 8), pady=(0, app_px(app, 6)))
        self.diff_btn = tk.Button(bottom, text="Show Changes", command=self.show_diff,
                                  relief="flat", bd=0, cursor="hand2", font=ui,
                                  padx=app_px(app, 8), pady=app_px(app, 1))
        self.diff_btn.pack(side="left")
        self.msg = tk.Entry(bottom, font=ui, relief="flat", highlightthickness=1)
        self.msg.pack(side="left", fill="x", expand=True, padx=app_px(app, 6))
        self.msg.bind("<Return>", lambda e: self.commit())
        self.placeholder = "Describe what you changed, then press Enter to commit"
        self.msg.bind("<FocusIn>", lambda e: self._placeholder(False))
        self.msg.bind("<FocusOut>", lambda e: self._placeholder(True))
        self.commit_btn = tk.Button(bottom, text="✓ Commit All", command=self.commit,
                                    relief="flat", bd=0, cursor="hand2", font=ui,
                                    padx=app_px(app, 8), pady=app_px(app, 1))
        self.commit_btn.pack(side="right")
        self.all_buttons = list(self.buttons.values()) + [self.diff_btn, self.commit_btn]
        self._placeholder(True)

    # ------------------------------------------------------------- helpers
    def _placeholder(self, show):
        t = self.app.current_theme()
        if show and not self.msg.get():
            self.msg.insert(0, self.placeholder)
            self.msg.configure(fg=t["gutter_fg"])
        elif not show and self.msg.get() == self.placeholder:
            self.msg.delete(0, "end")
            self.msg.configure(fg=t["fg"])

    def message_text(self):
        m = self.msg.get().strip()
        return "" if m == self.placeholder else m

    def folder(self):
        app = self.app
        if app.project_dir and os.path.isdir(app.project_dir):
            return app.project_dir
        if app.doc and app.doc.path:
            return os.path.dirname(app.doc.path)
        return None

    def apply_theme(self, t):
        bg = t["gutter_bg"]
        for w in (self.frame, self.info.master, self.tree.master, self.msg.master):
            w.configure(bg=bg)
        self.info.configure(bg=bg, fg=t["fg"])
        for b in self.all_buttons:
            b.configure(bg=t["gutter_bg"], fg=t["fg"], activebackground=t["current_line"],
                        activeforeground=t["fg"], highlightthickness=0)
        self.commit_btn.configure(fg=t["string"], activeforeground=t["string"])
        self.msg.configure(bg=t["bg"], fg=t["gutter_fg"] if self.msg.get() == self.placeholder
                           else t["fg"], insertbackground=t["cursor"],
                           highlightbackground=t["current_line"], highlightcolor=t["defname"])
        for code, color in (("M", "decorator"), ("?", "string"), ("A", "string"),
                            ("D", "error"), ("U", "error"), ("R", "defname")):
            self.tree.tag_configure(code, foreground=t[color])

    def _set_busy(self, busy, text=None):
        self.busy = busy
        for b in self.all_buttons:
            b.configure(state="disabled" if busy else "normal")
        if text:
            self.info.configure(text=text)

    def _bg(self, work, done):
        def run():
            result = work()
            self.app._queue.put((done, (result,)))
        threading.Thread(target=run, daemon=True).start()

    def _say(self, text, ok=True):
        """Write Git's words to the Output panel. Problems switch to it; successes don't,
        so you stay on the GIT tab."""
        if not ok:
            self.app.show_panel("output")
        text = secretguard.hide_url_passwords(text)    # a token in a remote's address stays hidden
        self.app.write_output(text.rstrip() + "\n", None if ok else "err")

    # ------------------------------------------------------------- status
    def refresh(self):
        if self.busy:
            return
        folder = self.folder()
        if not folder:
            self.show_not_repo(None)
            return
        self._set_busy(True, "Checking…")

        def work():
            ok, top = run_git(["rev-parse", "--show-toplevel"], folder, timeout=15)
            if not ok:
                return ("norepo", folder, top)
            ok, st = run_git(["status", "--porcelain=v1", "-b"], top, timeout=30)
            return ("ok", top, st) if ok else ("error", top, st)

        self._bg(work, self._refreshed)

    def _refreshed(self, result):
        self._set_busy(False)
        kind, where, text = result
        if kind == "norepo":
            self.show_not_repo(where, text)
            return
        self.repo = where
        self.buttons["init"].pack_forget()
        if kind == "error":
            self.info.configure(text=f"Git problem: {text.splitlines()[-1] if text else '?'}")
            return
        branch, files = parse_status(text)
        self.tree.delete(*self.tree.get_children())
        self.paths = {}
        for code, word, path in files:
            iid = self.tree.insert("", "end", values=(f"{word:<9} {path}",), tags=(code,))
            self.paths[iid] = path
        name, _, rest = branch.partition("...")
        ahead = behind = ""
        if "[" in rest:
            info = rest[rest.index("[") + 1:rest.rindex("]")]
            for part in info.split(", "):
                if part.startswith("ahead"):
                    ahead = f"   ⇡ {part.split()[1]} to push"
                elif part.startswith("behind"):
                    behind = f"   ⇣ {part.split()[1]} to pull"
        if name.startswith("No commits yet on "):
            name = name[len("No commits yet on "):] + " (no commits yet)"
        n = len(files)
        changed = "no changes" if not n else f"{n} changed file{'s' if n != 1 else ''}"
        upstream = "" if "..." in branch else "   (not linked to GitHub yet)"
        self.info.configure(text=f"{os.path.basename(where)}  ·  branch {name}  ·  "
                                 f"{changed}{ahead}{behind}{upstream}")

    def show_not_repo(self, folder, detail=""):
        self.repo = None
        self.tree.delete(*self.tree.get_children())
        self.paths = {}
        if not shutil.which("git"):
            self.info.configure(text="Git isn't installed. Install it with: sudo apt install git")
            return
        if not folder:
            self.info.configure(text="Open a folder (File > Open Folder…) to use Git.")
            return
        self.info.configure(text=f"{os.path.basename(folder)} isn't a Git repository yet.")
        self.buttons["init"].pack(side="right", padx=self.app_px(2))

    def app_px(self, n):
        return app_px(self.app, n)

    # ------------------------------------------------------------- actions
    def init_repo(self):
        folder = self.folder()
        if not folder or self.busy:
            return
        ok, out = run_git(["init", "-b", "main"], folder, timeout=30)
        self._say(out, ok)
        self.refresh()

    def open_selected(self, _e=None):
        sel = self.tree.selection()
        if not sel or not self.repo:
            return
        path = os.path.join(self.repo, self.paths[sel[0]])
        if os.path.isfile(path):
            self.app.open_file(path)

    def show_diff(self):
        """Show what changed, line by line, in the Output panel (+ added, - removed)."""
        if not self.repo or self.busy:
            return
        sel = self.tree.selection()
        path = self.paths.get(sel[0]) if sel else None
        repo = self.repo

        def work():
            args = ["diff", "HEAD", "--"] + ([path] if path else [])
            ok, out = run_git(args, repo, timeout=30)
            if not ok and "ambiguous argument 'HEAD'" in out:   # no commits yet
                ok, out = run_git(["diff", "--"] + ([path] if path else []), repo, timeout=30)
            new = [p for p in self.paths.values() if p and (not path or p == path)]
            untracked = []
            ok2, st = run_git(["ls-files", "--others", "--exclude-standard", "--"]
                              + ([path] if path else []), repo, timeout=30)
            if ok2:
                untracked = [p for p in st.splitlines() if p in new or not path]
            return ok, out, untracked

        def done(result):
            ok, out, untracked = result
            app = self.app
            app.clear_output()
            app.show_panel("output")
            what = path or "all changed files"
            app.write_output(f"Changes in {what} since the last commit "
                             f"(green + = added, red - = removed):\n\n")
            if not out.strip() and not untracked:
                app.write_output("No changes.\n")
            for line in out.splitlines():
                tag = None
                if line.startswith(("+++", "---", "diff --git", "index ")):
                    tag = "diff_meta"
                elif line.startswith("+"):
                    tag = "diff_add"
                elif line.startswith("-"):
                    tag = "diff_del"
                elif line.startswith("@@"):
                    tag = "diff_hunk"
                app.write_output(line + "\n", tag)
            for p in untracked:
                app.write_output(f"\nnew file: {p} (not in any commit yet)\n", "diff_add")
        self._bg(work, done)

    def commit(self):
        if not self.repo or self.busy:
            return
        message = self.message_text()
        if not message:
            self.msg.focus_set()
            self.info.configure(text="Type a short message saying what you changed first "
                                     "(like \"Add the guessing game\").")
            return
        for d in self.app.docs:   # commit what's on screen, not an older saved copy
            if d.modified and d.path and d.path.startswith(self.repo + os.sep):
                self.app.save(d)
        repo = self.repo
        self._set_busy(True, "Committing…")

        def work():
            ok, out = run_git(["add", "-A"], repo, timeout=60)
            if not ok:
                return ok, out
            return run_git(["commit", "-m", message], repo, timeout=60)

        def done(result):
            ok, out = result
            self._set_busy(False)
            if ok:
                self.msg.delete(0, "end")
                self._placeholder(self.app.root.focus_get() is not self.msg)
                self.app.flash_status("✓ Committed: " + message[:60])
                self._say(out)
            elif "Please tell me who you are" in out or "user.email" in out:
                self._say("Git needs your name and email before the first commit. In a "
                          "terminal, run:\n  git config --global user.name \"Your Name\"\n"
                          "  git config --global user.email \"you@example.com\"\n", False)
            elif "nothing to commit" in out:
                self._say("Nothing to commit: no files changed since the last commit.")
            else:
                self._say(out, False)
            self.refresh()
        self._bg(work, done)

    def push(self):
        if not self.repo or self.busy:
            return
        repo = self.repo
        self._set_busy(True, "Pushing… (sending your commits)")

        def work():
            ok_r, remotes = run_git(["remote"], repo, timeout=15)
            if ok_r and not remotes.strip():
                return False, ("This repository isn't linked to GitHub (or another host) yet. "
                               "Create an empty repository on GitHub, then in a terminal "
                               "run:\n  git remote add origin git@github.com:YOU/REPO.git\n"
                               "and click ⇡ Push again.")
            ok, out = run_git(["push"], repo)
            if not ok and "has no upstream branch" in out:
                ok_b, branch = run_git(["rev-parse", "--abbrev-ref", "HEAD"], repo, timeout=15)
                ok_r, remotes = run_git(["remote"], repo, timeout=15)
                if ok_b and ok_r and "origin" in remotes.split():
                    ok, out = run_git(["push", "-u", "origin", branch.strip()], repo)
            return ok, out

        def done(result):
            ok, out = result
            self._set_busy(False)
            if ok:
                self.app.flash_status("✓ Pushed to " + (self._remote_name() or "the remote"))
                self._say(out or "Pushed.")
            elif "rejected" in out and ("fetch first" in out or "non-fast-forward" in out):
                self._say("Push refused: the copy online has commits you don't have yet. "
                          "Click ⇣ Pull first, then Push again. (PyEditor never force-pushes,"
                          " so nothing online gets overwritten.)\n\n" + out, False)
            elif "Permission denied" in out or "Authentication failed" in out \
                    or "could not read Username" in out:
                self._say("Push failed: GitHub didn't accept your login. For SSH "
                          "(git@github.com:...), make sure your SSH key is added to GitHub "
                          "and unlocked. Git's message:\n\n" + out, False)
            else:
                self._say(out, False)
            self.refresh()
        self._bg(work, done)

    def _remote_name(self):
        return "origin" if self.repo else None

    def pull(self):
        if not self.repo or self.busy:
            return
        repo = self.repo
        self._set_busy(True, "Pulling… (getting new commits)")

        def work():
            return run_git(["pull", "--ff-only"], repo)

        def done(result):
            ok, out = result
            self._set_busy(False)
            if ok:
                self.app.flash_status("✓ Pulled: " + (out.splitlines()[0] if out else "done"))
                self._say(out)
                for d in self.app.docs:     # show the new versions of open files
                    if d.path and not d.modified and os.path.isfile(d.path):
                        self.app.reload_from_disk(d)
            elif "Not possible to fast-forward" in out or "diverg" in out:
                self._say("Pull stopped: your commits and the online ones went different "
                          "ways, so they need to be combined (merged) by hand. Ask Claude "
                          "to walk you through it in a terminal. Nothing was changed.\n\n"
                          + out, False)
            else:
                self._say(out, False)
            self.refresh()
        self._bg(work, done)


def app_px(app, n):
    return int(n * getattr(app, "ui_scale", 1) + 0.5)
