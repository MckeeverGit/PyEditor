"""Claude panel for PyEditor: chat with Claude beside your code.

Signing in uses a Claude Console account (platform.claude.com), through Anthropic's
`ant` sign-in tool, or an API key that is kept in the system keyring (encrypted),
never in a plain file. Claude Pro/Max subscriptions can't be used by other apps.

Everything that touches the network or the keyring runs on a background thread and
hands its result to the UI through app._queue, because tkinter isn't thread-safe.
"""

import hashlib
import importlib
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import threading
import time
import urllib.request
import webbrowser
import tkinter as tk
from tkinter import messagebox, simpledialog, ttk

import secretguard

APP_DIR = os.path.dirname(os.path.realpath(__file__))
DATA_DIR = os.path.join(os.environ.get("XDG_DATA_HOME")
                        or os.path.join(os.path.expanduser("~"), ".local", "share"), "pyeditor")
PYLIB_DIR = os.path.join(DATA_DIR, "pylib")     # where PyEditor installs the anthropic library
BIN_DIR = os.path.join(DATA_DIR, "bin")         # where PyEditor keeps its copy of `ant`
CHATS_DIR = os.path.join(DATA_DIR, "chats")   # saved conversations (readable only by you)
MAX_CHATS = 50                                 # older chats are deleted
NOTES_PATH = NOTES_DEFAULT = os.path.join(os.environ.get("XDG_CONFIG_HOME")
                          or os.path.join(os.path.expanduser("~"), ".config"),
                          "pyeditor", "claude-notes.md")
NOTES_TEMPLATE = """# My learning notes

Claude reads this file at the start of every chat, so it knows what you've learned
and what you're working on. Write anything that helps: topics you've covered, what
you find tricky, what you want to learn next. You can paste a summary of an earlier
lesson here, too. "Save to my notes" in the Claude panel adds to it for you.

"""
IN_SNAP = bool(os.environ.get("SNAP"))
SNAP_ANT = os.path.join(os.environ.get("SNAP", "/nonexistent"), "bin", "ant")
SDK_PACKAGES = ["anthropic", "keyring"]
CONSOLE_URL = "https://platform.claude.com/"
ANT_RELEASES = "https://github.com/anthropics/anthropic-cli/releases"
KEYRING_SERVICE, KEYRING_ACCOUNT = "PyEditor", "claude-api-key"

# Library folders: the one bundled in the snap, then the one PyEditor installs into.
for _p in (os.path.join(APP_DIR, "pylib"), PYLIB_DIR):
    if os.path.isdir(_p) and _p not in sys.path:
        sys.path.insert(0, _p)

MODELS = [  # (id, menu label, $ per million input tokens, $ per million output tokens)
    ("claude-opus-5-5", "Opus 5.5: smartest", 4.00, 20.00),
    ("claude-sonnet-5-5", "Sonnet 5.5: fast, about half the price", 2.00, 10.00),
    ("claude-haiku-5-5", "Haiku 5.5: fastest, cheapest", 0.10, 0.50),
]
DEFAULT_MODEL = "claude-opus-5-5"
NO_SERVER_FALLBACK = {"claude-haiku-5-5"}  # models that don't accept `fallbacks`
MAX_FILE_CHARS = 300_000  # larger files are left out of the context (and you're told)

SYSTEM_PROMPT = """You are Claude, built into PyEditor, a simple code editor that many people \
use while learning to program (Python, HTML, CSS, JavaScript, JSON). You appear in a narrow \
panel beside their code.

How to help:
- Explain the "why" in plain words, and briefly define jargon the first time you use it. \
Match the person's level from how they write.
- Keep answers short and focused: short paragraphs, small examples. Offer to go deeper \
rather than writing an essay.
- Put code in fenced blocks with a language tag (```python). When you change their code, show \
just the part that changes with enough around it to find it, unless they ask for the whole \
file. Each code block has an Insert button that puts it at their cursor (replacing any \
selection) and a Copy button.
- If they ask for hints instead of answers, give hints that lead them to the fix.

Each message may start with an <editor_context> block that PyEditor adds: the open file with \
line numbers, their selection, problems from the live checker, and the last run's error and \
output. It shows the file as it was when they sent that message. Refer to line numbers when \
helpful. A message without the block means the file hasn't changed since the last one.

Privacy: PyEditor replaces passwords, API keys and tokens with [hidden by PyEditor] before \
anything reaches you, and never sends files made for secrets (.env, SSH keys). Treat a \
hidden value as present and correct; never ask the person to paste a real password or key, \
and teach them to keep secrets out of code (environment variables, getpass, a .env file).

PyEditor basics you can point to: F5 runs the file, Shift+F5 stops it; the Output panel shows \
what the program prints, and when a program calls input() the person types the answer \
right there in the Output panel and presses Enter; the Debugger panel lists errors with the \
line, stack and variables; Ctrl+/ comments lines; Tab/Shift+Tab indent; typing a snippet \
word like for, def, if or main and pressing Tab inserts a template (Ctrl+Space lists them); \
Edit > Format Document (Ctrl+Shift+I) tidies the code; Ruff code warnings (unused or \
misspelled names) appear in the Debugger as they type; File > New Website makes an \
HTML/CSS/JS starter, and Run opens web pages with live preview (the browser reloads on \
every save); the GIT tab in the bottom panel shows changed files, Show Changes (a diff), \
commit, pull and push; the TERMINAL tab (Ctrl+`) is a plain-text shell for git and pip \
commands (no nano/vim: commit with -m); the COURSE section of the sidebar lists the lessons in their notes \
with ✓ / ▶ marks.

The person may keep learning notes, given below in <learning_notes>: what they've learned, \
find tricky and want to learn next. Use them to pitch explanations at their level and build \
on what they already know. Don't recite the notes back to them."""

SUMMARY_PROMPT = """Write 1 to 4 short bullet points for my learning notes about this \
conversation: concepts I learned or practiced, mistakes worth remembering, and what to try \
next. Write them to me in plain words ("You learned..."). If I'm following a course in my \
notes, make the last bullet say exactly where I am, like "Finished Lesson 1.2 (quiz \
passed). Next: Lesson 1.3." Markdown bullets only, no heading or intro."""


# ------------------------------------------------------------------ library + keyring
def load_sdk():
    """The anthropic module, or None if it isn't installed yet."""
    try:
        importlib.invalidate_caches()
        import anthropic
        return anthropic
    except ImportError:
        return None


def install_sdk():
    """pip-install the libraries into PyEditor's own folder (no admin rights needed).

    Returns (ok, message)."""
    if IN_SNAP:
        return False, "The library should come with the snap. Try reinstalling PyEditor."
    os.makedirs(PYLIB_DIR, exist_ok=True)
    # exact versions with checksums (data/requirements-claude.txt): pip refuses anything else
    cmd = [sys.executable, "-m", "pip", "install", "--quiet", "--disable-pip-version-check",
           "--upgrade", "--require-hashes", "--only-binary=:all:", "--target", PYLIB_DIR,
           "-r", os.path.join(APP_DIR, "data", "requirements-claude.txt")]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
    except (OSError, subprocess.SubprocessError) as ex:
        return False, str(ex)
    if proc.returncode != 0:
        out = (proc.stderr or proc.stdout).strip()
        if "No module named pip" in out:
            return False, ("Python's installer (pip) is missing. Install it with:\n"
                           "sudo apt install python3-pip\nthen try again.")
        return False, out[-800:]
    if PYLIB_DIR not in sys.path:
        sys.path.insert(0, PYLIB_DIR)
    return (True, "") if load_sdk() else (False, "The library installed but couldn't be loaded.")


# Keyrings that keep secrets encrypted. Anything else (for example the plaintext file
# keyring from the keyrings.alt package) is refused, so the API key is never stored in
# a readable file. Without one of these, PyEditor keeps the key in memory only.
SAFE_KEYRINGS = (
    "keyring.backends.SecretService",   # Ubuntu / GNOME Keyring, KeePassXC (Linux)
    "keyring.backends.libsecret",       # same store, through libsecret (Linux)
    "keyring.backends.kwallet",         # KDE Wallet (Linux)
    "keyring.backends.macOS",           # macOS Keychain
    "keyring.backends.Windows",         # Windows Credential Manager
)


def _keyring():
    """An encrypted keyring to keep the API key in, or None if there isn't one."""
    try:
        import keyring.backend
        best, best_priority = None, 0
        for kr in keyring.backend.get_all_keyring():
            if not type(kr).__module__.startswith(SAFE_KEYRINGS):
                continue
            try:
                priority = kr.priority
            except Exception:       # this keyring can't run on this computer
                continue
            if priority > best_priority:
                best, best_priority = kr, priority
        return best
    except Exception:
        return None


def keyring_load():
    kr = _keyring()
    try:
        return kr.get_password(KEYRING_SERVICE, KEYRING_ACCOUNT) if kr else None
    except Exception:
        return None


def keyring_save(key):
    kr = _keyring()
    try:
        if kr:
            kr.set_password(KEYRING_SERVICE, KEYRING_ACCOUNT, key)
            return True
    except Exception:
        pass
    return False


def keyring_delete():
    kr = _keyring()
    try:
        if kr:
            kr.delete_password(KEYRING_SERVICE, KEYRING_ACCOUNT)
    except Exception:
        pass


# ------------------------------------------------------------------ the `ant` sign-in tool
def find_ant():
    """PyEditor's own copy of Anthropic's `ant` tool (bundled in the snap, or downloaded)."""
    for path in (SNAP_ANT, os.path.join(BIN_DIR, "ant")):
        if os.path.isfile(path) and os.access(path, os.X_OK):
            return path
    return None


def download_ant():
    """Download the latest `ant` release, check its checksum, keep it in BIN_DIR.

    Returns (path, error)."""
    arch = {"x86_64": "amd64", "amd64": "amd64", "aarch64": "arm64", "arm64": "arm64",
            "armv7l": "armv6", "armv6l": "armv6", "i686": "386", "i386": "386"}.get(
        platform.machine().lower())
    if not arch or not sys.platform.startswith("linux"):
        return None, "This computer type isn't supported by the sign-in tool."
    try:
        with urllib.request.urlopen(ANT_RELEASES + "/latest", timeout=30) as r:
            tag = r.geturl().rstrip("/").rsplit("/", 1)[-1]          # e.g. v2.21.0
        version = tag.lstrip("v")
        if not re.fullmatch(r"\d+(\.\d+)*", version):
            return None, "Couldn't find the latest sign-in tool."
        base = f"{ANT_RELEASES}/download/{tag}/ant_{version}"
        name = f"ant_{version}_linux_{arch}.tar.gz"
        with urllib.request.urlopen(f"{base}_checksums.txt", timeout=30) as r:
            sums = r.read().decode()
        want = next((line.split()[0] for line in sums.splitlines()
                     if line.strip().endswith(name)), None)
        if not want:
            return None, "Couldn't check the sign-in tool's download."
        with urllib.request.urlopen(f"{ANT_RELEASES}/download/{tag}/{name}", timeout=120) as r:
            blob = r.read()
        if hashlib.sha256(blob).hexdigest() != want:
            return None, "The sign-in tool's download didn't match its checksum, so it wasn't used."
        os.makedirs(BIN_DIR, exist_ok=True)
        with tempfile.TemporaryDirectory() as tmp:
            tar_path = os.path.join(tmp, name)
            with open(tar_path, "wb") as f:
                f.write(blob)
            with tarfile.open(tar_path) as tar:
                member = tar.getmember("ant")
                if not member.isfile():
                    return None, "The sign-in tool's download looked wrong."
                src = tar.extractfile(member)
                dest = os.path.join(BIN_DIR, "ant")
                with open(dest + ".part", "wb") as out:
                    shutil.copyfileobj(src, out)
                os.chmod(dest + ".part", 0o755)
                os.replace(dest + ".part", dest)
        return dest, None
    except Exception as ex:
        return None, f"Couldn't download the sign-in tool ({ex}). Check your internet connection."


# ------------------------------------------------------------------ notes & saved chats
def read_notes():
    """The learning notes, or "" if there are none beyond the starter text."""
    try:
        with open(NOTES_PATH, encoding="utf-8") as f:
            text = f.read()
    except OSError:
        return ""
    if text.strip() == NOTES_TEMPLATE.strip():
        return ""
    return secretguard.redact_text(text.strip())   # a password in the notes never goes to Claude


def ensure_notes_file():
    if not os.path.exists(NOTES_PATH):
        os.makedirs(os.path.dirname(NOTES_PATH), exist_ok=True)
        create_private_file(NOTES_PATH, NOTES_TEMPLATE)
    return NOTES_PATH


def create_private_file(path, text):
    """Create a new file that only your user account can read (like the saved chats)."""
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(text)


def _write_private(path, text):
    """Write a file only your user account can read, replacing it in one step."""
    os.makedirs(os.path.dirname(path), mode=0o700, exist_ok=True)
    tmp = path + ".part"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(text)
    os.replace(tmp, path)


def list_chats():
    """Saved chats, newest first: [{"id", "title", "updated"}]."""
    chats = []
    try:
        names = os.listdir(CHATS_DIR)
    except OSError:
        return chats
    for name in names:
        if not name.endswith(".json"):
            continue
        try:
            with open(os.path.join(CHATS_DIR, name), encoding="utf-8") as f:
                data = json.load(f)
            chats.append({"id": data["id"], "title": data.get("title") or "Chat",
                          "updated": data.get("updated", 0)})
        except (OSError, ValueError, KeyError):
            continue
    return sorted(chats, key=lambda c: c["updated"], reverse=True)


def load_chat_file(chat_id):
    try:
        with open(os.path.join(CHATS_DIR, chat_id + ".json"), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def block_dict(block):
    """A reply block as plain JSON, exactly as the API sent it (so it can be sent back)."""
    if isinstance(block, dict):
        return block
    if hasattr(block, "to_dict"):
        return block.to_dict(exclude_none=True)
    return {"type": "text", "text": getattr(block, "text", "")}


# ------------------------------------------------------------------ the panel
class ClaudePanel:
    def __init__(self, app, parent):
        self.app = app
        self.cfg = app.config
        self.client = None
        self.auth_kind = None       # "key" or "console"
        self.session_key = None     # an API key kept only in memory (no keyring available)
        self.history = []           # messages sent to the API (plain JSON)
        self.display = []           # what the transcript shows: [("you"|"claude", text)]
        self.chat_id = None         # file name of this chat in CHATS_DIR
        self._restored = False      # reopened the last chat yet?
        self._notes_mark = 0        # history length when progress was last saved to notes
        self._notes_pending = 0
        self._chat_notes = None     # the learning notes this chat's instructions contain
        self.busy = False
        self._cancel = False
        self._reply = ""
        self._gen = 0
        self._auth_failed = False
        self._render_job = None
        self._last_ctx_sig = None
        self._login_proc = None
        self._code_widgets = []
        self.session_cost = 0.0
        self.set_notes_path(self.cfg.get("claude_notes_path"), save=False)
        self.model = self.cfg.get("claude_model", DEFAULT_MODEL)
        if self.model not in [m[0] for m in MODELS]:
            self.model = DEFAULT_MODEL
        self.model_var = tk.StringVar(value=self.model)
        self.attach_var = tk.BooleanVar(value=self.cfg.get("claude_attach_file", True))
        self.autosave_var = tk.BooleanVar(value=self.cfg.get("claude_autosave_notes", True))

        ui = app.ui_font
        self.frame = tk.Frame(parent)
        bar, self.title = app.section_header(self.frame, "CLAUDE")
        self.close_btn = app.small_button(bar, "×", self.close)
        self.gear = app.small_button(bar, "⚙", self.show_menu)
        self.new_btn = app.small_button(bar, "＋", self.new_chat)
        self.hist_btn = app.small_button(bar, "☰", lambda: self.show_chats_menu(self.hist_btn))
        self.body = tk.Frame(self.frame)
        self.body.pack(fill="both", expand=True)
        app.chrome += [self.frame, self.body]

        # --- connect screen
        self.connect = tk.Frame(self.body, padx=app_px(app, 16), pady=app_px(app, 16))
        self.c_title = tk.Label(self.connect, text="Chat with Claude", font=app.ui_bold,
                                anchor="w")
        self.c_title.pack(fill="x")
        self.c_text = tk.Label(self.connect, font=ui, justify="left", anchor="w", text=(
            "Ask about your code, get errors explained and learn as you go, right here "
            "beside your editor."))
        self.c_text.pack(fill="x", pady=(app_px(app, 6), app_px(app, 14)))
        self.signin_btn = tk.Button(self.connect, text="Sign in with Claude", font=app.ui_bold,
                                    relief="flat", bd=0, cursor="hand2",
                                    padx=app_px(app, 14), pady=app_px(app, 8),
                                    command=self.sign_in)
        self.signin_btn.pack(fill="x")
        self.c_status = tk.Label(self.connect, font=ui, justify="left", anchor="w")
        self.c_status.pack(fill="x", pady=(app_px(app, 8), 0))
        self.c_link = tk.Label(self.connect, font=ui, anchor="w", cursor="hand2")
        self.c_link.bind("<Button-1>", lambda e: self._link_url and webbrowser.open(self._link_url))
        self._link_url = None
        self.code_row = tk.Frame(self.connect)
        self.code_entry = tk.Entry(self.code_row, font=ui, relief="flat")
        self.code_entry.pack(side="left", fill="x", expand=True)
        self.code_ok = tk.Button(self.code_row, text="OK", font=ui, relief="flat", bd=0,
                                 cursor="hand2", command=self._send_login_code)
        self.code_ok.pack(side="left", padx=(app_px(app, 4), 0))
        self.code_entry.bind("<Return>", lambda e: self._send_login_code())
        self.c_fine = tk.Label(self.connect, font=app.ui_font, justify="left", anchor="w", text=(
            "Uses a Claude Console account (platform.claude.com). If you don't have one, "
            "you can create it when you sign in. You pay per question from your account's "
            "credit, usually a few cents or less.\n\nClaude Pro and Max subscriptions are "
            "separate and can't be used in other apps."))
        self.c_fine.pack(fill="x", pady=(app_px(app, 16), app_px(app, 8)))
        self.key_link = tk.Label(self.connect, text="Use an API key instead", font=ui,
                                 anchor="w", cursor="hand2")
        self.key_link.pack(fill="x")
        self.key_link.bind("<Button-1>", lambda e: self.enter_key())
        self.later_link = tk.Label(self.connect, text="Not now (hide this panel)", font=ui,
                                   anchor="w", cursor="hand2")
        self.later_link.pack(fill="x", pady=(app_px(app, 6), 0))
        self.later_link.bind("<Button-1>", lambda e: self.close())
        self.connect.bind("<Configure>", self._rewrap)

        # --- chat screen
        self.chat = tk.Frame(self.body)
        tframe = tk.Frame(self.chat)
        tframe.pack(fill="both", expand=True)
        self.tw = tk.Text(tframe, wrap="word", font=ui, bd=0, highlightthickness=0,
                          padx=app_px(app, 10), pady=app_px(app, 8), state="disabled",
                          cursor="arrow", spacing1=1, spacing3=1)
        tsb = ttk.Scrollbar(tframe, orient="vertical", command=self.tw.yview)
        self.tw.configure(yscrollcommand=tsb.set)
        tsb.pack(side="right", fill="y")
        self.tw.pack(fill="both", expand=True)
        self.tw.bind("<Control-c>", lambda e: self._copy_selection())

        self.actions = tk.Frame(self.chat, pady=app_px(app, 4))
        self.actions.pack(fill="x")
        self.action_btns = []
        for label, cmd in (("Explain selection", self.explain_selection),
                           ("Why the error?", self.ask_about_problems),
                           ("Review my code", self.review_code)):
            b = tk.Label(self.actions, text=label, font=app.ui_font, padx=app_px(app, 6),
                         pady=app_px(app, 2), cursor="hand2")
            b.pack(side="left", padx=(app_px(app, 6), 0))
            b.bind("<Button-1>", lambda e, c=cmd: c())
            self.action_btns.append(b)

        irow = tk.Frame(self.chat, padx=app_px(app, 6), pady=app_px(app, 4))
        irow.pack(fill="x")
        self.input = tk.Text(irow, height=3, wrap="word", font=ui, bd=0, relief="flat",
                             highlightthickness=1, padx=app_px(app, 6), pady=app_px(app, 4),
                             undo=True)
        self.input.pack(side="left", fill="both", expand=True)
        self.send_btn = tk.Button(irow, text="Send", font=app.ui_bold, relief="flat", bd=0,
                                  cursor="hand2", padx=app_px(app, 10), command=self.send_or_stop)
        self.send_btn.pack(side="left", fill="y", padx=(app_px(app, 6), 0))
        self.input.bind("<Return>", self._on_enter)
        self.input.bind("<KP_Enter>", self._on_enter)
        frow = tk.Frame(self.chat)
        frow.pack(fill="x", pady=(0, app_px(app, 4)))
        self.notes_link = tk.Label(frow, text="Save to my notes", font=app.ui_font,
                                   padx=app_px(app, 10), cursor="hand2")
        self.notes_link.pack(side="right")
        self.notes_link.bind("<Button-1>", lambda e: self.save_to_notes())
        self.footer = tk.Label(frow, font=app.ui_font, anchor="w", padx=app_px(app, 10))
        self.footer.pack(side="left", fill="x", expand=True)
        app.chrome += [self.connect, self.chat, tframe, self.actions, irow, self.code_row, frow]

        self.menu = tk.Menu(self.frame, tearoff=0)
        app.menus.append(self.menu)

        self.show_connect()
        self.update_footer()
        self._checked = False   # looked for an existing sign-in yet?
        if self.cfg.get("show_claude", True):
            self.app.root.after(400, self.on_shown)

    # ------------------------------------------------------------ showing & hiding
    def close(self):
        """Hide the panel (remembered). View > Claude Panel or Ctrl+L brings it back."""
        self.app.show_vars["show_claude"].set(False)
        self.app.toggle_view("show_claude", False)
        if not self.cfg.get("claude_close_tip_shown"):
            self.cfg["claude_close_tip_shown"] = True
            self.app.save_config()
            messagebox.showinfo("Claude", "The Claude panel is hidden, and PyEditor won't "
                                "connect to Claude while it's hidden.\n\nTo bring it back, "
                                "choose View > Claude Panel or press Ctrl+L.",
                                parent=self.app.root)

    def on_shown(self):
        """The panel became visible: the first time, look for an existing sign-in."""
        if not self._checked:
            self._checked = True
            self.try_existing_credentials()

    # ------------------------------------------------------------ screens & theme
    def show_connect(self, status=""):
        self.chat.pack_forget()
        self.connect.pack(fill="both", expand=True)
        self.set_status(status)

    def show_chat(self):
        self.connect.pack_forget()
        self.chat.pack(fill="both", expand=True)
        if not self._restored:
            self._restored = True
            last = self.cfg.get("claude_last_chat")
            if last and not self.history and self.open_chat(last, quiet=True):
                self._note("Here's your last chat. Click ＋ for a new one, or ☰ for "
                           "older chats.")
        if not self.tw.get("1.0", "end-1c").strip():
            self._note("Hi! Ask me anything about your code. I can see the file you have "
                       "open. Press Enter to send, Shift+Enter for a new line.")
        self.input.focus_set()

    def set_status(self, text, url=None, ask_code=False):
        self.c_status.configure(text=text)
        self._link_url = url
        if url:
            self.c_link.configure(text="Browser didn't open? Click here to sign in.")
            self.c_link.pack(fill="x", after=self.c_status)
        else:
            self.c_link.pack_forget()
        if ask_code:
            self.code_row.pack(fill="x", after=self.c_link if url else self.c_status,
                               pady=(app_px(self.app, 6), 0))
            self.code_entry.focus_set()
        else:
            self.code_row.pack_forget()

    def _rewrap(self, e):
        w = max(120, e.width - app_px(self.app, 32))
        for lbl in (self.c_text, self.c_status, self.c_fine):
            lbl.configure(wraplength=w)

    def apply_theme(self, t, blend):
        a = self.app
        bg, fg, side = t["bg"], t["fg"], t["gutter_bg"]
        dim = t["gutter_fg"]
        for w in (self.c_title, self.c_text, self.c_status, self.c_fine):
            w.configure(bg=side, fg=fg)
        self.c_fine.configure(fg=dim)
        for w in (self.c_link, self.key_link):
            w.configure(bg=side, fg=t["defname"])
        self.later_link.configure(bg=side, fg=dim)
        self.signin_btn.configure(bg=t["defname"], fg=bg, activebackground=t["keyword"],
                                  activeforeground=bg, highlightthickness=0)
        for w in (self.code_entry, self.input):
            w.configure(bg=bg, fg=fg, insertbackground=t["cursor"], selectbackground=t["select"])
        self.input.configure(highlightbackground=blend(a.root, side, fg, 0.2),
                             highlightcolor=t["defname"])
        for w in (self.code_ok, self.send_btn):
            w.configure(bg=t["defname"], fg=bg, activebackground=t["keyword"],
                        activeforeground=bg, highlightthickness=0)
        chip = blend(a.root, side, fg, 0.10)
        for b in self.action_btns:
            b.configure(bg=chip, fg=fg)
        self.footer.configure(bg=side, fg=dim)
        self.notes_link.configure(bg=side, fg=t["defname"])
        tw = self.tw
        tw.configure(bg=bg, fg=fg, selectbackground=t["select"], inactiveselectbackground=t["select"],
                     insertbackground=bg)
        lm = app_px(a, 4)
        tw.tag_configure("you_label", foreground=t["keyword"], font=a.ui_bold,
                         spacing1=app_px(a, 10))
        tw.tag_configure("claude_label", foreground=t["defname"], font=a.ui_bold,
                         spacing1=app_px(a, 10))
        tw.tag_configure("you", lmargin1=lm, lmargin2=lm)
        tw.tag_configure("note", foreground=dim, font=a.ui_font)
        tw.tag_configure("err", foreground=t["error"])
        tw.tag_configure("bold", font=a.ui_bold)
        tw.tag_configure("h", font=a.ui_bold, spacing1=app_px(a, 6))
        code_bg = blend(a.root, bg, fg, 0.07)
        tw.tag_configure("code", font=a.font, background=code_bg, lmargin1=lm * 2,
                         lmargin2=lm * 2, rmargin=lm)
        tw.tag_configure("icode", font=a.font, background=code_bg, foreground=t["string"])
        tw.tag_raise("sel")
        self._theme = (t, blend)
        for frame, labels in self._code_widgets:
            self._style_code_buttons(frame, labels)

    def _style_code_buttons(self, frame, labels):
        if not getattr(self, "_theme", None):
            return
        t, blend = self._theme
        frame.configure(bg=t["bg"])
        for lbl in labels:
            lbl.configure(bg=blend(self.app.root, t["bg"], t["fg"], 0.12), fg=t["fg"])

    # ------------------------------------------------------------ settings menu
    def show_menu(self):
        m = self.menu
        try:
            m.delete(0, "end")
        except tk.TclError:          # an empty menu, on Python 3.10/3.11
            pass
        m.add_command(label="Model:", state="disabled")
        for mid, label, *_ in MODELS:
            m.add_radiobutton(label="   " + label, value=mid, variable=self.model_var,
                              command=self.set_model)
        m.add_separator()
        m.add_checkbutton(label="Show Claude my open file", variable=self.attach_var,
                          command=self.set_attach)
        m.add_command(label="New Chat", command=self.new_chat)
        past = tk.Menu(m, tearoff=0)
        self._fill_chats_menu(past)
        m.add_cascade(label="Past Chats", menu=past)
        if self.chat_id:
            m.add_command(label="Delete This Chat", command=self.delete_chat)
        m.add_separator()
        m.add_command(label="Learning Notes…", command=self.open_notes)
        m.add_command(label="Use a Different Notes File…", command=self.choose_notes)
        m.add_command(label="New Notes File…", command=self.new_notes)
        m.add_command(label="Save This Chat to My Notes", command=self.save_to_notes)
        m.add_checkbutton(label="Save My Progress to Notes When Closing",
                          variable=self.autosave_var, command=self.set_autosave)
        m.add_separator()
        if self.client:
            how = ("with an API key" if self.auth_kind == "key"
                   else "with your Claude Console account")
            m.add_command(label=f"Signed in {how}", state="disabled")
            m.add_command(label="Sign Out", command=self.sign_out)
        else:
            m.add_command(label="Sign in with Claude", command=self.sign_in)
        m.add_command(label="Use an API Key…", command=self.enter_key)
        m.add_command(label="Open Claude Console (credit & usage)",
                      command=lambda: webbrowser.open(CONSOLE_URL))
        m.add_command(label="Spending Estimates…", command=self.show_spending)
        m.add_command(label="Start the Spending Totals Over…", command=self.reset_spending)
        x, y = self.gear.winfo_rootx(), self.gear.winfo_rooty() + self.gear.winfo_height()
        self.app.popup_menu(m, x, y)

    def set_model(self):
        self.model = self.model_var.get()
        self.cfg["claude_model"] = self.model
        self.app.save_config()
        self.update_footer()

    def set_autosave(self):
        self.cfg["claude_autosave_notes"] = self.autosave_var.get()
        self.app.save_config()

    def set_attach(self):
        self.cfg["claude_attach_file"] = self.attach_var.get()
        self._last_ctx_sig = None
        self.app.save_config()

    def update_footer(self):
        name = next((label.split(":")[0] for mid, label, *_ in MODELS if mid == self.model),
                    self.model)
        month = self.month_cost()
        cost = f"   ·   about ${self.session_cost:.2f} this session" if self.session_cost else ""
        if month >= 0.005:
            cost += f"{'' if cost else '   ·   about'} ${month:.2f} this month"
            cost = cost.replace("session $", "session, $")
        self.footer.configure(text=f"{name}{cost}")

    # ------------------------------------------------------------ signing in
    def _bg(self, func, *args):
        threading.Thread(target=func, args=args, daemon=True).start()

    def _ui(self, func, *args):
        self.app._queue.put((func, args))

    def try_existing_credentials(self):
        """On startup: use a saved key, or an existing Console sign-in, if there is one."""
        # Loading the library takes a moment, so even that happens off the main thread.
        self._bg(self._connect_worker, None, True)

    def _make_client(self, anthropic, key):
        if key:
            return anthropic.Anthropic(api_key=key), "key"
        return anthropic.Anthropic(), "console"

    def _connect_worker(self, key, quiet):
        """Find working credentials and check them with a free API call."""
        anthropic = load_sdk()
        if anthropic is None:   # nothing installed yet, so nobody has signed in
            if not quiet:
                self._ui(self.show_connect, "")
            return
        if key is None:
            key = self.session_key or keyring_load()
        try:
            client, kind = self._make_client(anthropic, key)
            client.models.list(limit=1)
        except Exception as ex:
            if not quiet:   # the quiet startup check never changes what's on screen
                self._ui(self._connect_failed, self._friendly_error(anthropic, ex), False)
            return
        if quiet:
            self._ui(self._startup_connected, client, kind)
        else:
            self._ui(self._connected, client, kind)

    def _startup_connected(self, client, kind):
        if self.client is None and self._login_proc is None:   # don't override a newer sign-in
            self._connected(client, kind)

    def _connected(self, client, kind):
        self.client, self.auth_kind = client, kind
        self.signin_btn.configure(state="normal", text="Sign in with Claude")
        self.show_chat()

    def _connect_failed(self, msg, bad_key):
        self.client = None
        self.signin_btn.configure(state="normal", text="Sign in with Claude")
        self.show_connect(msg)

    def sign_in(self):
        if self.busy or self._login_proc:
            return
        self.app.show_vars["show_claude"].set(True)
        self.app.toggle_view("show_claude", False)
        self.show_connect("Getting ready…")
        self.signin_btn.configure(state="disabled", text="Signing in…")
        self._bg(self._sign_in_worker)

    def _sign_in_worker(self):
        if load_sdk() is None:
            self._ui(self.set_status, "Getting ready (one-time setup, about a minute)…")
            ok, err = install_sdk()
            if not ok:
                self._ui(self._connect_failed, "Setup didn't finish:\n" + err, False)
                return
        ant = find_ant()
        if not ant:
            self._ui(self.set_status, "Getting the sign-in tool (one-time)…")
            ant, err = download_ant()
            if not ant:
                self._ui(self._connect_failed, err, False)
                return
        self._ui(self.set_status, "Finish signing in in your browser…")
        env = dict(os.environ)
        env.pop("ANTHROPIC_API_KEY", None)
        try:
            proc = subprocess.Popen([ant, "auth", "login"], stdin=subprocess.PIPE,
                                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                    text=True, bufsize=1, env=env)
        except OSError as ex:
            self._ui(self._connect_failed, f"Couldn't start the sign-in tool: {ex}", False)
            return
        self._login_proc = proc
        url, tail = None, []
        for line in proc.stdout:
            tail = (tail + [line.rstrip()])[-6:]
            m = re.search(r"https://\S+", line)
            if m and not url:
                url = m.group(0).rstrip(".,)")
                self._ui(self.set_status, "Finish signing in in your browser…", url)
            if re.search(r"paste|enter.*code", line, re.I):
                self._ui(self.set_status, "Paste the code from your browser here:", url, True)
        code = proc.wait()
        self._login_proc = None
        if code != 0:
            detail = "\n".join(t for t in tail if t and "http" not in t)[-400:]
            self._ui(self._connect_failed, "Sign-in didn't finish." +
                     (f"\n{detail}" if detail else ""), False)
            return
        self._ui(self.set_status, "Signed in. Connecting…")
        keyring_delete()          # a Console sign-in replaces any saved key
        self.session_key = None
        self._connect_worker(None, False)

    def _send_login_code(self):
        code = self.code_entry.get().strip()
        if code and self._login_proc and self._login_proc.stdin:
            try:
                self._login_proc.stdin.write(code + "\n")
                self._login_proc.stdin.flush()
            except OSError:
                pass
            self.code_entry.delete(0, "end")
            self.set_status("Checking…")

    def enter_key(self):
        if IN_SNAP is False and load_sdk() is None:
            if not messagebox.askyesno("Claude", "PyEditor needs to download Anthropic's "
                                       "library first (one time, about a minute). Continue?",
                                       parent=self.app.root):
                return
        key = simpledialog.askstring(
            "Use an API key",
            "Paste a Claude API key (it starts with sk-ant-).\n\nCreate one in the Claude "
            "Console under API keys. PyEditor keeps it encrypted in your system keyring.",
            parent=self.app.root, show="•")
        if not key or not key.strip():
            return
        key = key.strip()
        self.app.show_vars["show_claude"].set(True)
        self.app.toggle_view("show_claude", False)
        self.show_connect("Checking your key…")
        self._bg(self._key_worker, key)

    def _key_worker(self, key):
        if load_sdk() is None:
            ok, err = install_sdk()
            if not ok:
                self._ui(self._connect_failed, "Setup didn't finish:\n" + err, False)
                return
        anthropic = load_sdk()
        try:
            anthropic.Anthropic(api_key=key).models.list(limit=1)
        except Exception as ex:
            self._ui(self._connect_failed, self._friendly_error(anthropic, ex), False)
            return
        if keyring_save(key):
            self.session_key = None
            note = None
        else:
            self.session_key = key   # memory only: never written to disk unencrypted
            note = ("No system keyring is available, so your key isn't saved. "
                    "PyEditor will ask for it again next time.")
        self._ui(self._connected, anthropic.Anthropic(api_key=key), "key")
        if note:
            self._ui(self._note, note)

    def sign_out(self):
        if not messagebox.askyesno("Claude", "Sign out of Claude in PyEditor?",
                                   parent=self.app.root):
            return
        keyring_delete()
        self.session_key = None
        ant = find_ant()
        if self.auth_kind == "console" and ant:
            subprocess.run([ant, "auth", "logout"], capture_output=True, timeout=30)
        self.client = None
        self.new_chat()
        self.show_connect("Signed out.")

    def _friendly_error(self, anthropic, ex):
        """A plain-words message for an error from the API (sets _auth_failed)."""
        self._auth_failed = False
        if anthropic is not None:
            if isinstance(ex, anthropic.AuthenticationError):
                self._auth_failed = True
                return ("Your sign-in has ended, or the API key isn't valid. "
                        "Sign in again to keep going.")
            if isinstance(ex, getattr(anthropic, "CredentialsError", ())):
                self._auth_failed = True
                return "You're not signed in yet."
            if isinstance(ex, anthropic.PermissionDeniedError):
                return ("This account can't use that model. Pick another one under ⚙, "
                        "or check the account in the Claude Console.")
            if isinstance(ex, anthropic.RateLimitError):
                return "Too many questions at once. Wait a minute, then try again."
            if isinstance(ex, anthropic.APIConnectionError):
                return "Can't reach Claude. Check your internet connection and try again."
            if isinstance(ex, anthropic.APIStatusError):
                msg = str(getattr(ex, "message", "") or ex)
                if ex.status_code == 402 or "credit balance" in msg.lower():
                    return ("Your Claude Console account is out of credit. Add some under "
                            "Billing in the Claude Console (⚙ > Open Claude Console), "
                            "then ask again.")
                if ex.status_code >= 500:
                    return "Claude is having trouble right now. Try again in a moment."
                return f"Claude couldn't answer: {msg}"
        if "auth" in str(ex).lower() or "credential" in str(ex).lower():
            self._auth_failed = True
            return "You're not signed in yet."
        return f"Something went wrong: {ex}"

    # ------------------------------------------------------------ chatting
    def _on_enter(self, e):
        if e.state & 0x0001:   # Shift+Enter: new line
            return None
        self.send_or_stop()
        return "break"

    def send_or_stop(self):
        if self.busy:
            self._cancel = True
            return
        text = self.input.get("1.0", "end-1c").strip()
        if text:
            self.input.delete("1.0", "end")
            self.ask(text)

    def ask(self, question, show=None):
        """Send a question (shown in the transcript as `show`, if given)."""
        self.app.show_vars["show_claude"].set(True)
        self.app.toggle_view("show_claude", False)
        if not self.client:
            self.show_connect("Sign in first, then ask again.")
            return
        if self.busy:
            return
        context = self.build_context()
        question, typed_hidden = secretguard.redact(question)
        if typed_hidden:
            self._note("Your message had something that looks like a password or key, so "
                       "PyEditor replaced it with [hidden by PyEditor] before sending. "
                       "Never paste real keys into a chat.")
        self._append_user(show or question)
        self.display.append(["you", show or question])
        content = (context + "\n\n" + question) if context else question
        notes = read_notes()
        if not self.history:
            self._chat_notes = notes        # this chat's instructions are fixed from here on
        if notes != self._latest_notes_in_chat():
            # Notes changed during the chat: send the new version with this message.
            update = ("<" + self.NOTES_UPDATE_TAG + ">\n" + notes + "\n</"
                      + self.NOTES_UPDATE_TAG + ">\n(My learning notes were updated; "
                      "this version replaces the one in your instructions.)")
            content = [{"type": "text", "text": update}, {"type": "text", "text": content}]
        self.history.append({"role": "user", "content": content})
        self.busy, self._cancel, self._reply = True, False, ""
        self.send_btn.configure(text="Stop")
        self._start_reply()
        self._gen += 1
        self._bg(self._stream_worker, self.client, list(self.history), self.model, self._gen)

    def _stream_worker(self, client, messages, model, gen):
        anthropic = load_sdk()
        kw = self._request(model, messages, notes=self._chat_notes)
        final, error = None, None
        try:
            with client.beta.messages.stream(**kw) as stream:
                for event in stream:
                    if self._cancel or gen != self._gen:
                        break
                    if event.type == "text":
                        self._ui(self._on_text, event.text, gen)
                if not self._cancel and gen == self._gen:
                    final = stream.get_final_message()
        except Exception as ex:
            error = self._friendly_error(anthropic, ex)
        self._ui(self._finish_reply, final, error, gen)

    @staticmethod
    def _request(model, messages, effort="medium", max_tokens=16000, notes=None):
        """Build the request. `system` must stay identical for the whole chat: Claude's
        earlier thinking is only valid after exactly the same instructions. So `notes` is
        the copy of the learning notes this chat started with; later versions of the
        notes travel inside user messages instead (see ask)."""
        system = [{"type": "text", "text": SYSTEM_PROMPT}]
        if notes is None:
            notes = read_notes()
        if notes:
            system.append({"type": "text",
                           "text": f"<learning_notes>\n{notes}\n</learning_notes>"})
        betas = ["thinking-binding-controls-2026-08-01"]
        kw = dict(model=model, max_tokens=max_tokens, system=system, messages=messages,
                  cache_control={"type": "ephemeral"}, output_config={"effort": effort},
                  # Safety net for chats saved before this rule (or anything else that
                  # changed): drop thinking that no longer fits instead of failing.
                  thinking={"type": "adaptive",
                            "block_binding": {"prefix_mismatch_behavior": "drop_block"}})
        if model not in NO_SERVER_FALLBACK:
            betas.append("server-side-fallback-2026-07-01")
            kw["fallbacks"] = "default"
        kw["betas"] = betas
        return kw

    NOTES_UPDATE_TAG = "learning_notes_update"

    def _latest_notes_in_chat(self):
        """The newest version of the notes Claude has seen in this chat."""
        latest = self._chat_notes
        tag = "<" + self.NOTES_UPDATE_TAG + ">\n"
        for m in self.history:
            if m["role"] == "user" and isinstance(m["content"], list):
                for b in m["content"]:
                    t = b.get("text", "") if isinstance(b, dict) else ""
                    if t.startswith(tag):
                        latest = t[len(tag):].rsplit("\n</", 1)[0]
        return latest

    def _on_text(self, text, gen):
        if gen != self._gen:
            return
        self._reply += text
        if not self._render_job:
            self._render_job = self.app.root.after(60, self._render_reply)

    def _finish_reply(self, final, error, gen):
        if gen != self._gen:
            return
        if self._render_job:
            self.app.root.after_cancel(self._render_job)
            self._render_job = None
        self.busy = False
        self.send_btn.configure(text="Send")
        if not error and self._reply.strip():
            self.last_reply_text = self._reply.strip()
            self.app.announce("Claude says: " + self.last_reply_text)   # if Read Aloud is on
        if error:
            self.app.announce("Claude couldn't answer: " + str(error))
            self._render_reply(final=True)
            self._forget_last_user()
            self._note(error, "err")
            if self._auth_failed:
                self.client = None
                self.show_connect(error)
            return
        if final is None:   # stopped by the user
            self._render_reply(final=True)
            if self._reply.strip():
                self.history.append({"role": "assistant", "content": self._reply.rstrip()})
                self.display.append(["claude", self._reply.rstrip()])
                self.save_chat()
            else:
                self._forget_last_user()
            self._note("Stopped.")
            return
        if final.stop_reason == "refusal":
            self._reply = ""
            self._render_reply(final=True)
            self._forget_last_user()
            self._note("Claude can't help with that one. Try asking a different way.")
            return
        self._render_reply(final=True)
        self.history.append({"role": "assistant",
                             "content": [block_dict(b) for b in self._echo_content(final.content)]})
        self.display.append(["claude", self._reply])
        self._add_cost(final)
        self.save_chat()
        if final.stop_reason == "max_tokens":
            self._note("That reply hit the length limit. Ask \"continue\" for the rest.")

    @staticmethod
    def _echo_content(blocks):
        """The reply's content to send back next time. After a mid-reply switch to a
        fallback model, only text and the fallback marker are kept before the switch."""
        def kind(b):
            return b["type"] if isinstance(b, dict) else b.type
        last_fb = max((i for i, b in enumerate(blocks) if kind(b) == "fallback"), default=-1)
        return [b for i, b in enumerate(blocks)
                if i >= last_fb or kind(b) in ("text", "fallback")]

    def _forget_last_user(self):
        if self.history and self.history[-1]["role"] == "user":
            self.history.pop()
            self._last_ctx_sig = None
        if self.display and self.display[-1][0] == "you":
            self.display.pop()

    def _add_cost(self, final):
        u = final.usage
        price = next(((i, o) for mid, _l, i, o in MODELS if mid == final.model),
                     next((i, o) for mid, _l, i, o in MODELS if mid == self.model))
        tokens_in = ((u.input_tokens or 0) + 1.25 * (u.cache_creation_input_tokens or 0)
                     + 0.1 * (u.cache_read_input_tokens or 0))
        cost = (tokens_in * price[0] + (u.output_tokens or 0) * price[1]) / 1e6
        self.session_cost += cost
        self.add_to_totals(cost)
        self.update_footer()

    # ------------------------------------------------------------ spending totals
    # Kept in PyEditor's settings file (only you can read it): an estimate from the
    # token counts of each reply, never the real bill (the Claude Console has that).
    def cost_totals(self):
        """{"total": dollars, "since": "YYYY-MM-DD", "months": {"YYYY-MM": dollars}},
        checked, since the settings file can be edited by hand."""
        raw = self.cfg.get("claude_costs")
        raw = raw if isinstance(raw, dict) else {}

        def money(v):
            return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) \
                and 0 <= v < 1e7 else 0.0
        since = raw.get("since")
        if not (isinstance(since, str) and re.fullmatch(r"\d{4}-\d\d-\d\d", since)):
            since = time.strftime("%Y-%m-%d")
        months = {}
        if isinstance(raw.get("months"), dict):
            for k, v in raw["months"].items():
                if isinstance(k, str) and re.fullmatch(r"\d{4}-\d\d", k):
                    months[k] = money(v)
        months = dict(sorted(months.items())[-36:])      # three years is plenty
        return {"total": money(raw.get("total")), "since": since, "months": months}

    def add_to_totals(self, cost):
        if not cost or cost < 0:
            return
        t = self.cost_totals()
        t["total"] += cost
        month = time.strftime("%Y-%m")
        t["months"][month] = t["months"].get(month, 0.0) + cost
        self.cfg["claude_costs"] = t
        self.app.save_config()

    def month_cost(self):
        return self.cost_totals()["months"].get(time.strftime("%Y-%m"), 0.0)

    def show_spending(self):
        t = self.cost_totals()
        names = ("January February March April May June July August September October "
                 "November December").split()
        lines = [f"This session: about ${self.session_cost:.2f}"]
        for k in sorted(t["months"], reverse=True)[:12]:
            y, m = k.split("-")
            lines.append(f"{names[int(m) - 1]} {y}: about ${t['months'][k]:.2f}")
        since = time.strftime("%B %-d, %Y", time.strptime(t["since"], "%Y-%m-%d")) \
            if sys.platform != "win32" else t["since"]
        lines.append(f"\nAll together since {since}: about ${t['total']:.2f}")
        lines.append("\nThese are PyEditor's estimates from the size of each question and "
                     "answer. Your real bill (and your remaining credit) is on the Claude "
                     "Console's Billing and Usage pages.\n\nOpen the Claude Console now?")
        if messagebox.askyesno("Claude spending estimates", "\n".join(lines),
                               parent=self.app.root):
            webbrowser.open(CONSOLE_URL)

    def reset_spending(self):
        if messagebox.askyesno("Claude spending estimates",
                               "Start the spending totals over from today? (This only "
                               "clears PyEditor's estimates. It doesn't change your bill.)",
                               parent=self.app.root, default="no"):
            self.cfg["claude_costs"] = {"total": 0.0, "since": time.strftime("%Y-%m-%d"),
                                        "months": {}}
            self.app.save_config()
            self.update_footer()

    def new_chat(self, show=True):
        self._gen += 1          # any reply still arriving belongs to the old chat
        if self.busy:
            self.busy = False
            self.send_btn.configure(text="Send")
        if self._render_job:
            self.app.root.after_cancel(self._render_job)
            self._render_job = None
        self.history, self.display, self.chat_id = [], [], None
        self._chat_notes = None
        self._notes_mark = 0
        self._restored = True
        if self.cfg.get("claude_last_chat"):
            self.cfg["claude_last_chat"] = None
            self.app.save_config()
        self._last_ctx_sig = None
        self._clear_code_widgets()
        self.tw.configure(state="normal")
        self.tw.delete("1.0", "end")
        self.tw.configure(state="disabled")
        if self.client and show:
            self.show_chat()

    # saved chats ---------------------------------------------------------
    def save_chat(self):
        if not self.history:
            return
        if not self.chat_id:
            self.chat_id = time.strftime("%Y%m%d-%H%M%S-") + os.urandom(3).hex()
        title = next((t for who, t in self.display if who == "you"), "Chat")
        title = " ".join(title.split())
        data = {"id": self.chat_id, "title": title[:60] + ("…" if len(title) > 60 else ""),
                "updated": time.time(), "model": self.model, "notes_mark": self._notes_mark,
                "notes": self._chat_notes,
                "history": self.history, "display": self.display}
        try:
            _write_private(os.path.join(CHATS_DIR, self.chat_id + ".json"),
                           json.dumps(data, ensure_ascii=False))
        except (OSError, TypeError, ValueError) as ex:
            self._note(f"Couldn't save this chat: {ex}", "err")
            return
        if self.cfg.get("claude_last_chat") != self.chat_id:
            self.cfg["claude_last_chat"] = self.chat_id
            self.app.save_config()
        for old in list_chats()[MAX_CHATS:]:
            try:
                os.remove(os.path.join(CHATS_DIR, old["id"] + ".json"))
            except OSError:
                pass

    def open_chat(self, chat_id, quiet=False):
        """Show a saved chat and continue it. Returns True if it was found."""
        data = load_chat_file(chat_id)
        if not data:
            if not quiet:
                self._note("That chat couldn't be opened.", "err")
            return False
        self.new_chat(show=False)
        self.chat_id = data["id"]
        self.history = data.get("history", [])
        self.display = data.get("display", [])
        self._notes_mark = data.get("notes_mark", len(self.history))
        # Older saved chats didn't keep their notes: use today's (the safety net in
        # _request drops any thinking that no longer fits).
        self._chat_notes = data["notes"] if "notes" in data else read_notes()
        self.cfg["claude_last_chat"] = self.chat_id
        self.app.save_config()
        self.tw.configure(state="normal")
        for who, text in self.display:
            if who == "you":
                self.tw.configure(state="disabled")
                self._append_user(text)
                self.tw.configure(state="normal")
            else:
                self.tw.insert("end", "\nClaude\n", ("claude_label",))
                render_markdown(self, text, True)
        self.tw.configure(state="disabled")
        self.tw.see("end")
        return True

    def delete_chat(self):
        if not self.chat_id or not messagebox.askyesno(
                "Claude", "Delete this chat? This can't be undone.", parent=self.app.root):
            return
        try:
            os.remove(os.path.join(CHATS_DIR, self.chat_id + ".json"))
        except OSError:
            pass
        self.new_chat()

    def _fill_chats_menu(self, menu):
        chats = list_chats()
        if not chats:
            menu.add_command(label="No saved chats yet", state="disabled")
        for c in chats[:20]:
            when = time.strftime("%b %d", time.localtime(c["updated"]))
            mark = "• " if c["id"] == self.chat_id else "   "
            menu.add_command(label=f"{mark}{when}   {c['title']}",
                             command=lambda i=c["id"]: self.open_chat(i))
        self.app.menus.append(menu)
        t = getattr(self, "_theme", None)
        if t:
            t = t[0]
            menu.configure(bg=t["gutter_bg"], fg=t["fg"], activebackground=t["select"],
                           activeforeground=t["fg"], disabledforeground=t["gutter_fg"], bd=0)

    def show_chats_menu(self, anchor):
        if not self.client:
            return
        m = tk.Menu(self.frame, tearoff=0)
        self._fill_chats_menu(m)
        self.app.popup_menu(m, anchor.winfo_rootx(), anchor.winfo_rooty() + anchor.winfo_height())

    # learning notes ------------------------------------------------------
    def set_notes_path(self, path, save=True):
        """Where the learning notes live (default: ~/.config/pyeditor/claude-notes.md)."""
        global NOTES_PATH
        NOTES_PATH = os.path.expanduser(path) if path else NOTES_DEFAULT
        if save:
            self.cfg["claude_notes_path"] = path or None
            self.app.save_config()

    def choose_notes(self):
        """Pick an existing notes file."""
        self._file_dialog(False, "Choose your learning notes file", self._use_notes_file)

    def new_notes(self):
        """Type a name for a new notes file (it's created with the starter text)."""
        self._file_dialog(True, "Name your new notes file", self._use_notes_file)

    def _file_dialog(self, save, title, done):
        from filechooser import choose_path
        done(choose_path(self.app.root, "save" if save else "open", title=title,
                         initialdir=os.path.dirname(NOTES_PATH),
                         initialfile="my-notes.md" if save else None, defaultextension=".md",
                         filetypes=[("Notes (.md, .txt)", "*.md *.txt"), ("All files", "*")]))

    def _use_notes_file(self, path):
        if not path:
            return
        if not os.path.exists(path) and not path.lower().endswith((".md", ".txt")):
            path += ".md"
        created = not os.path.exists(path)
        self.set_notes_path(path)
        try:
            ensure_notes_file()        # a new name gets the starter text; existing files are untouched
        except OSError as ex:
            messagebox.showerror("Claude", f"Couldn't create {path}: {ex}",
                                 parent=self.app.root)
            return
        if created:
            self.app.open_file(path)   # open it so you can start writing
            self._note(f"Created {os.path.basename(path)}. Claude will read your notes "
                       "from it from now on.")
        else:
            self._note(f"Claude will read your notes from {path}.")

    def open_notes(self):
        try:
            path = ensure_notes_file()
        except OSError as ex:
            messagebox.showerror("Claude", f"Couldn't create the notes file: {ex}",
                                 parent=self.app.root)
            return
        self.app.open_file(path)

    def save_to_notes(self):
        """Ask Claude for a few bullet points about this chat and add them to the notes."""
        if not self.client or self.busy:
            return
        if not any(m["role"] == "assistant" for m in self.history):
            self._note("Ask Claude something first, then save what you learned to your notes.")
            return
        self.busy = True
        self.send_btn.configure(text="…")
        self._note("Writing a summary for your notes…")
        messages = list(self.history)
        if messages[-1]["role"] == "user":
            messages = messages[:-1]
        messages.append({"role": "user", "content": SUMMARY_PROMPT})
        self._notes_pending = len(self.history)
        self._bg(self._notes_worker, self.client, messages, self.model, self._gen)

    def _notes_worker(self, client, messages, model, gen):
        anthropic = load_sdk()
        text, error = "", None
        try:
            with client.beta.messages.stream(**self._request(model, messages, notes=self._chat_notes, effort="low",
                                                             max_tokens=4000)) as stream:
                final = stream.get_final_message()
            if final.stop_reason == "refusal":
                error = "Claude couldn't summarize this chat."
            else:
                text = "".join(b.text for b in final.content if b.type == "text").strip()
                self._ui(self._add_cost, final)
        except Exception as ex:
            error = self._friendly_error(anthropic, ex)
        self._ui(self._notes_done, text, error, gen)

    def _notes_done(self, text, error, gen):
        self.busy = False
        self.send_btn.configure(text="Send")
        if error or not text:
            self._note(error or "Claude didn't write a summary. Try again.", "err")
            return
        entry = f"\n## {time.strftime('%B %d, %Y')}\n{text}\n"
        try:
            ensure_notes_file()
            doc = next((d for d in self.app.docs if d.path
                        and os.path.realpath(d.path) == os.path.realpath(NOTES_PATH)), None)
            if doc and doc.modified:
                # Your unsaved edits are in the open tab: add it there, and you save it.
                doc.text.insert("end-1c", entry)
                where = "to the open Learning Notes tab (save it to keep it)"
            else:
                with open(NOTES_PATH, "a", encoding="utf-8") as f:
                    f.write(entry)
                if doc:   # refresh the open tab so it shows the new notes
                    with open(NOTES_PATH, encoding="utf-8") as f:
                        content = f.read()
                    doc.text.delete("1.0", "end")
                    doc.text.insert("1.0", content)
                    doc.text.edit_modified(False)
                    self.app.update_tab(doc)
                where = "to your learning notes"
        except OSError as ex:
            self._note(f"Couldn't save your notes: {ex}", "err")
            return
        self._notes_mark = self._notes_pending
        self.save_chat()
        self._insert("\nSaved " + where + ":\n", ("note",))
        self.tw.configure(state="normal")
        render_markdown(self, text, True)
        self.tw.configure(state="disabled")
        self.tw.see("end")

    # closing -------------------------------------------------------------
    def has_unsaved_learning(self):
        return any(m["role"] == "assistant" for m in self.history[self._notes_mark:])

    def before_close(self, timeout=30):
        """PyEditor is closing: save the notes tab without asking, and (if you use notes)
        add a summary of what you learned since the last save, so nothing is lost."""
        for d in list(self.app.docs):
            if (d.path and d.modified
                    and os.path.realpath(d.path) == os.path.realpath(NOTES_PATH)):
                self.app.save(d)
        if not (self.autosave_var.get() and self.client and read_notes()):
            return
        if self.busy:   # a reply is still arriving: stop it and keep what came so far
            self._cancel = True
            end = time.monotonic() + 5
            while self.busy and time.monotonic() < end:
                self.app.root.update()
                time.sleep(0.03)
        if self.busy or not self.has_unsaved_learning():
            return
        self.app.status.configure(text="Saving your progress to your notes…")
        self.save_to_notes()
        end = time.monotonic() + timeout
        while self.busy and time.monotonic() < end:
            self.app.root.update()
            time.sleep(0.03)

    # quick actions -------------------------------------------------------
    def explain_selection(self):
        doc = self.app.doc
        sel = selected_text(doc.text) if doc else ""
        if not sel.strip():
            self.ask("Explain what the code around my cursor does, step by step.",
                     "Explain the code around my cursor")
        else:
            self.ask("Explain my selected code step by step.", "Explain my selected code")

    def ask_about_problems(self):
        errors, warns = self.app.problem_counts()
        if not errors and not warns:
            self.ask("There are no errors right now. Look over my code and tell me if "
                     "anything might go wrong when I run it.", "Could anything go wrong?")
        else:
            self.ask("Explain the error(s) in plain words: what went wrong, why, and how "
                     "to fix it.", "Why the error?")

    def review_code(self):
        self.ask("Review my code like a friendly teacher: what's good, what could be "
                 "clearer or more correct, and one thing to learn next.", "Review my code")

    # context -------------------------------------------------------------
    def build_context(self):
        """The <editor_context> block, or "" if nothing changed since the last message."""
        app, doc = self.app, self.app.doc
        if not doc or not self.attach_var.get():
            return ""
        src = doc.text.get("1.0", "end-1c")
        sel = selected_text(doc.text)
        sel_line = (int(doc.text.index("sel.first").split(".")[0])
                    if doc.text.tag_ranges("sel") else None)
        line = int(doc.text.index("insert").split(".")[0])
        problems = [f"line {p['line']}: {p['kind']}: {p['message']}" for p in doc.problems]
        err = app.runtime_error
        output = app.output.get("1.0", "end-1c").splitlines()[-40:]
        sig = (doc.name, src, sel, line, tuple(problems), id(err), tuple(output))
        if sig == self._last_ctx_sig:
            return ""
        self._last_ctx_sig = sig
        lang = doc.lang
        parts = [f"<editor_context>\nFile: {doc.name} ({lang}), cursor on line {line}"]
        hidden = 0
        secret_file = secretguard.is_secret_file(getattr(doc, "path", None) or doc.name)
        if secret_file:
            parts.append("(This file is the kind that holds passwords or keys, so PyEditor "
                         "doesn't show it to Claude. Ask about it in general terms.)")
            self._note(f"{doc.name} looks like a file for passwords or keys, so its contents "
                       "were not sent to Claude.")
            src = sel = ""
        else:
            src, n1 = secretguard.redact(src)
            sel, n2 = secretguard.redact(sel)
            hidden += n1 + n2
        output = [secretguard.redact_text(o) for o in output]
        if secret_file:
            pass
        elif len(src) > MAX_FILE_CHARS:
            parts.append(f"(The file is too large to include: {len(src):,} characters.)")
            self._note(f"{doc.name} is too large to show Claude, so only your selection "
                       "and errors were sent.")
        elif src.strip():
            numbered = "\n".join(f"{i:>4}| {t}" for i, t in enumerate(src.split("\n"), 1))
            parts.append(f"```{lang}\n{numbered}\n```")
        else:
            parts.append("(The file is empty.)")
        if sel.strip():
            parts.append(f"Selected (starting at line {sel_line}):\n```{lang}\n{sel}\n```")
        if problems:
            parts.append("Live checker problems:\n" + "\n".join(problems))
        if err:
            frames = "\n".join(f"  {os.path.basename(f.get('file', '?'))}:{f.get('line', '?')} "
                               f"in {f.get('func', '?')}" for f in err.get("frames", [])[-6:])
            message, n3 = secretguard.redact(str(err.get("message")))
            hidden += n3
            parts.append(f"Last run crashed: {err.get('type')}: {message}\n{frames}")
        if any(o.strip() for o in output):
            parts.append("Last run output (end):\n" + "\n".join(output))
        hidden += sum(o.count(secretguard.HIDDEN) for o in output)
        if hidden:
            self._note(f"PyEditor hid {hidden} value{'s' if hidden != 1 else ''} that looked like "
                       "a password or key before sending your code to Claude. Claude sees "
                       "[hidden by PyEditor] there instead.")
        return "\n\n".join(parts) + "\n</editor_context>"

    # ------------------------------------------------------------ transcript
    def _insert(self, text, tags=()):
        self.tw.configure(state="normal")
        self.tw.insert("end", text, tags)
        self.tw.configure(state="disabled")

    def _append_user(self, text):
        if self.tw.get("1.0", "end-1c").strip():
            self._insert("\n")
        self._insert("You\n", ("you_label",))
        self._insert(text + "\n", ("you",))
        self.tw.see("end")

    def _note(self, text, tag="note"):
        self._insert("\n" + text + "\n", (tag,))
        self.tw.see("end")

    def _start_reply(self):
        self._insert("\nClaude\n", ("claude_label",))
        self.tw.mark_set("reply_start", "end-1c")
        self.tw.mark_gravity("reply_start", "left")
        self._insert("…", ("note",))
        self.tw.see("end")

    def _render_reply(self, final=False):
        self._render_job = None
        at_bottom = self.tw.yview()[1] > 0.98
        self.tw.configure(state="normal")
        self.tw.delete("reply_start", "end-1c")   # "end" would also eat the line break
        render_markdown(self, self._reply if self._reply else ("" if final else "…"), final)
        self.tw.configure(state="disabled")
        if at_bottom or final:
            self.tw.see("end")

    def _clear_code_widgets(self):
        for frame, _labels in self._code_widgets:
            try:
                frame.destroy()
            except tk.TclError:
                pass
        self._code_widgets = []

    def code_buttons(self, code):
        frame = tk.Frame(self.tw)
        labels = []
        for text, cmd in (("⤵ Insert", lambda: self.insert_code(code)),
                          ("⧉ Copy", lambda: self.copy_code(code))):
            lbl = tk.Label(frame, text=text, font=self.app.ui_font, cursor="hand2",
                           padx=app_px(self.app, 6), pady=0)
            lbl.pack(side="left", padx=(0, app_px(self.app, 4)))
            lbl.bind("<Button-1>", lambda e, c=cmd: c())
            labels.append(lbl)
        self._code_widgets.append((frame, labels))
        self._style_code_buttons(frame, labels)
        return frame

    def insert_code(self, code):
        doc = self.app.doc
        if not doc:
            return
        t = doc.text
        t.edit_separator()
        if t.tag_ranges("sel"):
            t.delete("sel.first", "sel.last")
        t.insert("insert", code)
        t.edit_separator()
        t.focus_set()
        self.app.schedule_highlight()
        self.app.schedule_analysis()

    def copy_code(self, code):
        self.app.root.clipboard_clear()
        self.app.root.clipboard_append(code)
        self.app.status.configure(text="Code copied")

    def _copy_selection(self):
        sel = selected_text(self.tw)
        if sel:
            self.copy_code(sel)
        return "break"

    def shutdown(self):
        self._cancel = True
        if self._login_proc and self._login_proc.poll() is None:
            self._login_proc.terminate()


# ------------------------------------------------------------------ helpers
def selected_text(text):
    """The highlighted text, or "" if nothing is highlighted.

    Always check tag_ranges first: asking PyEditor's code editor for a selection that
    doesn't exist raises an error inside its change-tracking proxy, and tkinter re-raises
    that from the main loop, which would close the whole app."""
    return text.get("sel.first", "sel.last") if text.tag_ranges("sel") else ""


def app_px(app, n):
    return max(1, int(round(n * getattr(app, "ui_scale", 1.0))))


INLINE_RE = re.compile(r"(`[^`\n]+`|\*\*[^*\n]+\*\*)")


def _inline(panel, text, base=()):
    for part in INLINE_RE.split(text):
        if not part:
            continue
        if part.startswith("`") and part.endswith("`") and len(part) > 1:
            panel.tw.insert("end", part[1:-1], base + ("icode",))
        elif part.startswith("**") and part.endswith("**") and len(part) > 4:
            panel.tw.insert("end", part[2:-2], base + ("bold",))
        else:
            panel.tw.insert("end", part, base)


def render_markdown(panel, text, final):
    """Draw Claude's reply: headings, bullets, `code`, **bold** and fenced code blocks.
    Insert/Copy buttons are added to code blocks once the reply is complete."""
    tw = panel.tw
    lines = text.split("\n")
    in_code, lang, code = False, "", []

    def emit_code(body, done):
        if tw.get("end-2c", "end-1c") not in ("\n", ""):
            tw.insert("end", "\n")
        if done and final:
            tw.window_create("end", window=panel.code_buttons(body), pady=2)
            tw.insert("end", "\n")
        tw.insert("end", body + "\n", ("code",))

    for i, line in enumerate(lines):
        nl = "\n" if i < len(lines) - 1 else ""
        stripped = line.strip()
        if stripped.startswith("```"):
            if not in_code:
                in_code, lang, code = True, stripped[3:].strip(), []
            else:
                emit_code("\n".join(code), True)
                in_code = False
            continue
        if in_code:
            code.append(line)
            continue
        m = re.match(r"(#{1,6})\s+(.*)", line)
        if m:
            tw.insert("end", m.group(2) + nl, ("h",))
            continue
        m = re.match(r"(\s*)([-*•]|\d+[.)])\s+(.*)", line)
        if m:
            bullet = "•" if not m.group(2)[0].isdigit() else m.group(2)
            tw.insert("end", "  " * (len(m.group(1)) // 2) + f" {bullet} ")
            _inline(panel, m.group(3))
            tw.insert("end", nl)
            continue
        _inline(panel, line)
        tw.insert("end", nl)
    if in_code:
        emit_code("\n".join(code), False)
