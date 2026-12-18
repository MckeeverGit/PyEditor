"""The PACKAGES tab: add and remove the extra Python libraries ("packages") your
programs import, like pygame or requests, without typing pip commands.

Where packages go
  * A project (a folder you opened) gets its own package space: a `.venv` folder
    inside it. Each project keeps its own packages, so one project can't break another.
    An existing `venv` or `env` folder made by `python -m venv` is used too.
  * Files that aren't in a project share one package space in PyEditor's data folder.
  * Run, the TESTS tab, the debugger and the TERMINAL tab all use the same space, so
    what you install here is what your program sees.
  * Projects get a requirements.txt (the list other people use to install what your
    project needs). PyEditor adds and removes lines in it as you install and remove.

Finding packages
  * "Find Packages" lists hand-picked, popular packages for beginners.
  * "Search PyPI…" opens pypi.org (the official, free package site) in your browser.
    PyPI has no search service for programs, so PyEditor doesn't pretend to search it.
  * Before every install PyEditor asks PyPI's free information service about the
    package (https://pypi.org/pypi/<name>/json, no account or key needed) and shows
    what it is, who made it and its licence, with warnings for look-alike names, brand
    new packages and known security problems.

Safety rules
  * Nothing is installed or removed without you clicking OK on what will happen.
  * Packages always go into a package space, never into your system's Python, and
    PyEditor never uses sudo / administrator rights.
  * Names are checked before they reach pip, and a "--" stops pip from reading a name
    as an option. Only pypi.org is used (a project can't point pip somewhere else).
  * The version you saw is the version that's installed (name==version).
  * Listing packages only reads files; it never runs anything from the project.
  * A package space that came with a project (one PyEditor didn't make) holds programs
    from the project. PyEditor asks before installing with it, and the TERMINAL tab
    only switches to spaces PyEditor made or you said yes to, so a downloaded project
    can't slip its own `git` or `ls` into your terminal.
  * pip reads no settings files (PIP_CONFIG_FILE=/dev/null), so a project's pip.conf
    can't add another download site.
  * PyEditor tells PyPI only that it is "PyEditor": nothing about you.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
import tkinter as tk
from tkinter import messagebox, simpledialog, ttk

from findreplace import visible

DATA_DIR = os.path.join(os.environ.get("XDG_DATA_HOME")
                        or os.path.join(os.path.expanduser("~"), ".local", "share"), "pyeditor")
SHARED_ENV = os.path.join(DATA_DIR, "venv")     # for files that aren't in a project
TRUST_FILE = os.path.join(DATA_DIR, "package-spaces.json")   # spaces PyEditor made or you OK'd
PYPI = "https://pypi.org"
SIMPLE_INDEX = PYPI + "/simple"
USER_AGENT = "PyEditor (package manager)"
INFO_LIMIT = 16 * 1024 * 1024                    # biggest PyPI answer PyEditor reads
REQ_LIMIT = 1024 * 1024                          # biggest requirements.txt PyEditor edits
PIP_SECONDS = 900
IS_WIN = sys.platform == "win32"
IN_FLATPAK = os.path.exists("/.flatpak-info")

NAME_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9._-]{0,98}[A-Za-z0-9])?$")
VERSION_RE = re.compile(r"^[0-9][0-9A-Za-z.+!_]{0,40}$")
# one requirements.txt line: name, [extras], version rules, ; environment marker
REQ_RE = re.compile(r"^(?P<name>[A-Za-z0-9](?:[A-Za-z0-9._-]{0,98}[A-Za-z0-9])?)\s*"
                    r"(?P<extras>\[\s*[A-Za-z0-9._-]+(?:\s*,\s*[A-Za-z0-9._-]+)*\s*\])?\s*"
                    r"(?P<spec>(?:===|==|!=|<=|>=|~=|<|>)\s*[0-9A-Za-z.*+!_-]+"
                    r"(?:\s*,\s*(?:===|==|!=|<=|>=|~=|<|>)\s*[0-9A-Za-z.*+!_-]+)*)?\s*"
                    r"(?P<marker>;[\w\s.'\"<>=!~(),-]*)?$")
PIP_PREFIX = re.compile(r"^\s*(?:(?:python3?|py)\s+-m\s+)?pip3?\s+install\s+", re.I)

# What you `import` -> what you install, where they differ.
IMPORT_TO_PACKAGE = {
    "cv2": "opencv-python", "PIL": "pillow", "sklearn": "scikit-learn",
    "bs4": "beautifulsoup4", "yaml": "pyyaml", "dateutil": "python-dateutil",
    "serial": "pyserial", "usb": "pyusb", "Crypto": "pycryptodome",
    "dotenv": "python-dotenv", "docx": "python-docx", "pptx": "python-pptx",
    "attr": "attrs", "OpenGL": "PyOpenGL", "wx": "wxPython", "jwt": "PyJWT",
    "telegram": "python-telegram-bot", "discord": "discord.py", "skimage": "scikit-image",
    "fitz": "pymupdf", "github": "PyGithub", "magic": "python-magic",
    "speech_recognition": "SpeechRecognition", "dns": "dnspython", "git": "GitPython",
    "zmq": "pyzmq", "Xlib": "python-xlib", "OpenSSL": "pyOpenSSL",
    "MySQLdb": "mysqlclient", "psycopg2": "psycopg2-binary", "yt_dlp": "yt-dlp",
    "googleapiclient": "google-api-python-client", "websocket": "websocket-client",
    "slugify": "python-slugify", "multipart": "python-multipart", "Bio": "biopython",
    "win32api": "pywin32", "win32con": "pywin32", "win32gui": "pywin32",
}
# Imports pip can't provide: they come with your system (or aren't real packages).
NOT_FROM_PIP = {
    "tkinter": "tkinter comes with Python, but Ubuntu and Pop!_OS ship it separately. "
               "Open a terminal and run:  sudo apt install python3-tk",
    "_tkinter": "tkinter comes with Python, but Ubuntu and Pop!_OS ship it separately. "
                "Open a terminal and run:  sudo apt install python3-tk",
    "gi": "gi (GTK for Python) comes from your system, not pip. Open a terminal and "
          "run:  sudo apt install python3-gi",
}

# The beginner catalogue: (category, [(package, what it's for), ...])
CATALOGUE = [
    ("Games and graphics", [
        ("pygame", "Make 2D games: windows, pictures, sounds, keyboard and mouse."),
        ("arcade", "Modern 2D games with simple drawing and physics."),
        ("ursina", "Make 3D games with very little code."),
    ]),
    ("Websites and the internet", [
        ("requests", "Download web pages and talk to web services (APIs)."),
        ("beautifulsoup4", "Pull text and links out of web pages."),
        ("flask", "Build your own small website or web app."),
    ]),
    ("Data and charts", [
        ("numpy", "Fast math with lists of numbers (arrays)."),
        ("pandas", "Tables of data: read CSV and Excel files, sort, filter, total."),
        ("matplotlib", "Draw charts and graphs."),
    ]),
    ("Pictures and documents", [
        ("pillow", "Open, edit and save pictures (import it as PIL)."),
        ("openpyxl", "Read and write Excel spreadsheets (.xlsx)."),
        ("python-docx", "Make and edit Word documents (import it as docx)."),
        ("pypdf", "Read, split and join PDF files."),
        ("qrcode", "Make QR codes (add pillow to save them as pictures)."),
    ]),
    ("Apps and the terminal", [
        ("customtkinter", "Modern-looking tkinter windows and buttons."),
        ("rich", "Colors, tables and progress bars in the terminal."),
        ("colorama", "Simple colored text in the terminal."),
    ]),
    ("Testing", [
        ("pytest", "Write and run tests (the TESTS tab uses it)."),
    ]),
]

# Popular names. A name one typo away from one of these gets a warning, because fake
# packages copy popular names with small changes ("reqeusts").
POPULAR = set("""
requests numpy pandas matplotlib pillow flask django fastapi pygame pygame-ce arcade
beautifulsoup4 lxml scipy scikit-learn seaborn plotly pytest rich colorama click typer
openpyxl xlrd pyyaml python-dateutil pytz tqdm boto3 botocore urllib3 certifi idna
charset-normalizer setuptools wheel pip six attrs jinja2 markupsafe werkzeug sqlalchemy
psycopg2 psycopg2-binary pymysql cryptography pyopenssl cffi pycparser packaging
pyparsing jsonschema protobuf grpcio google-api-python-client tensorflow torch
torchvision keras opencv-python transformers nltk spacy sympy networkx simplejson ujson
httpx aiohttp websockets selenium scrapy pyautogui pynput pyinstaller black ruff flake8
mypy pylint isort coverage tox virtualenv pipenv poetry python-dotenv pydantic uvicorn
gunicorn streamlit gradio dash bokeh altair statsmodels xgboost lightgbm openai
anthropic tweepy discord.py python-telegram-bot pyserial pyusb paramiko fabric docker
kubernetes redis pymongo elasticsearch celery kivy pyqt5 pyqt6 pyside6 wxpython
customtkinter pysimplegui ttkbootstrap emoji faker arrow pendulum toml tomli regex
chardet html5lib markdown pygments docutils sphinx mkdocs jupyter notebook ipython
ipykernel jupyterlab qrcode pyttsx3 speechrecognition gtts pytube yt-dlp moviepy imageio
scikit-image pymupdf pypdf pypdf2 reportlab python-docx python-pptx xlsxwriter tabulate
prettytable termcolor pyglet panda3d ursina pymunk numba cython pycryptodome pyjwt
""".split()) | {p for _c, items in CATALOGUE for p, _d in items}
HELPERS = {"pip", "setuptools", "wheel"}


# ------------------------------------------------------------------ names
def normalize(name):
    """The form PyPI compares names in: lower case, runs of -_. become one -."""
    return re.sub(r"[-_.]+", "-", name).lower()


POPULAR_NORM = {normalize(p) for p in POPULAR}


def parse_spec(text):
    """What was typed in the box -> (name, version or None). Raises ValueError with a
    sentence for the user. Accepts "requests", "requests==2.32.3" and a pasted
    "pip install requests"."""
    text = PIP_PREFIX.sub("", (text or "").strip()).strip()
    if not text:
        raise ValueError("Type a package name first, for example  requests")
    if any(c.isspace() for c in text):
        raise ValueError("One package at a time, please (no spaces in the name).")
    name, sep, version = text.partition("==")
    if not NAME_RE.match(name):
        raise ValueError(f"'{visible(text[:60])}' isn't a package name. Names use letters, "
                         "numbers, - _ and . (for example  beautifulsoup4).")
    if sep and not VERSION_RE.match(version):
        raise ValueError(f"'{visible(version[:40])}' isn't a version number "
                         "(for example  2.32.3).")
    return name, (version or None)


def parse_requirement(line):
    """One requirements.txt line -> (name, full line) for a plain package line, or
    None for anything else (options like --index-url, URLs, paths, -e, -r)."""
    line = line.split(" #", 1)[0].strip()
    if not line or line.startswith("#"):
        return None
    m = REQ_RE.match(line)
    return (m.group("name"), line) if m else None


def _distance(a, b, limit=2):
    """Edit distance (with swapped neighbours counting as one edit), stopping early
    once it's over `limit`."""
    if abs(len(a) - len(b)) > limit:
        return limit + 1
    prev2, prev = None, list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i] + [0] * len(b)
        for j, cb in enumerate(b, 1):
            cur[j] = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb))
            if (prev2 is not None and i > 1 and j > 1 and ca == b[j - 2]
                    and a[i - 2] == cb):
                cur[j] = min(cur[j], prev2[j - 2] + 1)
        if min(cur) > limit:
            return limit + 1
        prev2, prev = prev, cur
    return prev[-1]


def lookalike(name):
    """The popular package this name is suspiciously close to, or None."""
    n = normalize(name)
    if n in POPULAR_NORM or len(n) < 4:
        return None
    squash = n.replace("-", "")
    best = None
    for p in sorted(POPULAR):
        pn = normalize(p)
        limit = 2 if len(pn) >= 9 else 1
        if squash == pn.replace("-", "") or _distance(n, pn, limit) <= limit:
            if best is None or _distance(n, pn, 3) < _distance(n, normalize(best), 3):
                best = p
    return best


def package_for_import(module):
    """The package to install for `import module` (mapped where the names differ)."""
    top = module.split(".")[0]
    return IMPORT_TO_PACKAGE.get(top, top)


# ------------------------------------------------------------------ package spaces
def env_python(env):
    return os.path.join(env, "Scripts", "python.exe") if IS_WIN else os.path.join(env, "bin", "python")


def is_env(env):
    return bool(env) and os.path.isfile(os.path.join(env, "pyvenv.cfg")) and os.path.isfile(env_python(env))


def common_folder(path):
    """Home, Desktop, Documents and friends: folders that hold loose files, not projects."""
    home = os.path.realpath(os.path.expanduser("~"))
    real = os.path.realpath(path)
    names = ("Desktop", "Documents", "Downloads", "Music", "Pictures", "Videos", "Public",
             "Templates", "tmp")
    return real in ({home, os.path.abspath(os.sep), os.path.realpath(DATA_DIR)}
                    | {os.path.join(home, n) for n in names}
                    | {os.path.realpath(p) for p in ("/tmp", "/var/tmp")})


def project_root(app):
    """The project folder whose package space the current file uses, or None for the
    shared space (a loose file, or a file outside the open folder)."""
    root = getattr(app, "project_dir", None)
    if not root or not os.path.isdir(root) or common_folder(root):
        return None
    doc = getattr(app, "doc", None)
    path = getattr(doc, "path", None)
    if path:
        real_root = os.path.realpath(root)
        if not os.path.realpath(path).startswith(real_root + os.sep):
            return None
    return root


def env_for(root):
    """The package space for a project folder (None = the shared one). It may not exist
    yet; PyEditor makes it on the first install."""
    if not root:
        return SHARED_ENV
    for name in (".venv", "venv", "env"):
        cand = os.path.join(root, name)
        if is_env(cand):
            return cand
    return os.path.join(root, ".venv")


def python_for(root):
    """The Python that Run, the tests and the debugger use."""
    env = env_for(root)
    return env_python(env) if is_env(env) else sys.executable


def _trusted_list():
    try:
        with open(TRUST_FILE, encoding="utf-8") as f:
            data = json.load(f)
        return [p for p in data if isinstance(p, str)] if isinstance(data, list) else []
    except (OSError, ValueError):
        return []


def trusted(env):
    """Did PyEditor make this package space, or did you say it's OK to use?"""
    real = os.path.realpath(env)
    return real == os.path.realpath(SHARED_ENV) or real in _trusted_list()


def remember(env):
    real = os.path.realpath(env)
    items = [p for p in _trusted_list() if p != real and os.path.isdir(p)] + [real]
    try:
        os.makedirs(DATA_DIR, mode=0o700, exist_ok=True)
        tmp = TRUST_FILE + ".tmp"
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_NOFOLLOW", 0), 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(items[-500:], f)
        os.replace(tmp, TRUST_FILE)
    except OSError:
        pass


def site_packages(env):
    if IS_WIN:
        cands = [os.path.join(env, "Lib", "site-packages")]
    else:
        lib = os.path.join(env, "lib")
        try:
            cands = [os.path.join(lib, d, "site-packages") for d in sorted(os.listdir(lib))
                     if d.startswith("python")]
        except OSError:
            cands = []
    return [c for c in cands if os.path.isdir(c)]


def env_version(env):
    """(major, minor) of a package space's Python, from its pyvenv.cfg."""
    try:
        with open(os.path.join(env, "pyvenv.cfg"), encoding="utf-8", errors="replace") as f:
            for line in f.read(8192).splitlines():
                key, _, val = line.partition("=")
                if key.strip() in ("version", "version_info"):
                    m = re.match(r"\s*(\d+)\.(\d+)", val)
                    if m:
                        return int(m.group(1)), int(m.group(2))
    except OSError:
        pass
    return None


def _clean(value, limit=300):
    """Text from a package or PyPI, safe to show: no control or direction characters,
    one line, not too long."""
    text = " ".join(str(value or "").split())
    text = visible(text)
    return text if len(text) <= limit else text[:limit - 1] + "…"


def list_installed(env):
    """The packages in a package space, read from its files (nothing is run):
    [{name, version, summary, requested}] sorted by name."""
    out = {}
    for sp in site_packages(env):
        try:
            entries = sorted(os.listdir(sp))[:20000]
        except OSError:
            continue
        for entry in entries:
            if not entry.endswith(".dist-info"):
                continue
            d = os.path.join(sp, entry)
            info = {"name": "", "version": "", "summary": ""}
            try:
                with open(os.path.join(d, "METADATA"), encoding="utf-8", errors="replace") as f:
                    head = f.read(65536)
            except OSError:
                continue
            for line in head.split("\n\n", 1)[0].splitlines():
                key, _, val = line.partition(":")
                key = key.strip().lower()
                if key in ("name", "version", "summary") and not info[key]:
                    info[key] = val.strip()
            if not info["name"]:
                continue
            info = {k: _clean(v, 200) for k, v in info.items()}
            info["requested"] = os.path.exists(os.path.join(d, "REQUESTED"))
            out[normalize(info["name"])] = info
    return [out[k] for k in sorted(out)]


def requires_python_ok(spec, version):
    """Does Python `version` (major, minor) meet a Requires-Python rule like ">=3.10"?
    Unknown rules count as yes (pip makes the final call)."""
    if not spec or not version:
        return True
    ops = {">=": lambda a, b: a >= b, ">": lambda a, b: a > b, "<=": lambda a, b: a <= b,
           "<": lambda a, b: a < b, "==": lambda a, b: a == b, "!=": lambda a, b: a != b}
    for clause in str(spec).split(","):
        m = re.match(r"\s*(>=|<=|==|!=|>|<)\s*(\d+)(?:\.(\d+))?(?:\.(\d+|\*))?\s*$", clause)
        if not m:
            continue
        op, major, minor = m.group(1), int(m.group(2)), int(m.group(3) or 0)
        star = m.group(4) == "*"
        if star and op in ("==", "!="):
            same = version[:1] == (major,) if m.group(3) is None else version == (major, minor)
            if same != (op == "=="):
                return False
            continue
        target = (major, minor)
        if op == ">" and m.group(4) not in (None, "0", "*"):
            op = ">="      # >3.10.2 is met by 3.11 but also by later 3.10s: don't refuse
        if not ops[op](tuple(version), target):
            if op in ("<=", "==") and tuple(version) == target:
                continue
            return False
    return True


# ------------------------------------------------------------------ PyPI
class NotOnPyPI(Exception):
    pass


def fetch_info(name):
    """Ask PyPI about a package. Returns its JSON answer; raises NotOnPyPI or OSError."""
    if not NAME_RE.match(name):
        raise NotOnPyPI(name)
    url = f"{PYPI}/pypi/{urllib.parse.quote(name, safe='')}/json"
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT,
                                               "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            if not r.geturl().startswith(PYPI + "/"):
                raise OSError("PyPI sent PyEditor somewhere else.")
            body = r.read(INFO_LIMIT + 1)
    except urllib.error.HTTPError as ex:
        if ex.code == 404:
            raise NotOnPyPI(name) from None
        raise OSError(f"PyPI answered {ex.code}.") from None
    if len(body) > INFO_LIMIT:
        raise OSError("PyPI's answer was too big.")
    try:
        data = json.loads(body.decode("utf-8"))
    except ValueError:
        raise OSError("PyPI's answer couldn't be read.") from None
    if not isinstance(data, dict) or not isinstance(data.get("info"), dict):
        raise OSError("PyPI's answer couldn't be read.")
    return data


def summarize(data, env_ver=None, installed=None):
    """PyPI's answer -> the facts and warnings PyEditor shows before an install."""
    i = data.get("info") or {}
    name = _clean(i.get("name"), 100)
    author = i.get("author") or i.get("maintainer") or ""
    if not author:
        email = i.get("author_email") or i.get("maintainer_email") or ""
        author = re.sub(r"\s*<[^>]*>", "", str(email)).strip()
    lic = i.get("license_expression") or i.get("license") or ""
    if not lic or len(str(lic)) > 60:
        classes = [c.split("::")[-1].strip() for c in (i.get("classifiers") or [])
                   if isinstance(c, str) and c.startswith("License ::")]
        lic = ", ".join(classes) or ("see the package's page" if lic else "not stated")
    urls = i.get("project_urls") if isinstance(i.get("project_urls"), dict) else {}
    home = ""
    for key in ("Homepage", "Home", "Source", "Source Code", "Repository", "Documentation"):
        if isinstance(urls.get(key), str):
            home = urls[key]
            break
    home = home or i.get("home_page") or f"{PYPI}/project/{name}/"
    if not re.match(r"^https?://", str(home)):
        home = f"{PYPI}/project/{name}/"
    releases = data.get("releases") if isinstance(data.get("releases"), dict) else {}
    times = []
    for files in releases.values():
        for f in files if isinstance(files, list) else []:
            t = f.get("upload_time") if isinstance(f, dict) else None
            if isinstance(t, str):
                times.append(t)
    vulns = [v for v in (data.get("vulnerabilities") or []) if isinstance(v, dict)]
    facts = {
        "name": name, "version": _clean(i.get("version"), 60),
        "summary": _clean(i.get("summary")) or "(no description)",
        "author": _clean(author, 100) or "not stated", "license": _clean(lic, 100),
        "home": _clean(home, 200), "requires_python": _clean(i.get("requires_python"), 60),
        "first": min(times)[:10] if times else "", "latest": max(times)[:10] if times else "",
        "releases": len(releases), "vulns": len(vulns),
        "versions": sorted(releases, key=_version_key, reverse=True)[:200],
    }
    warn = []
    near = lookalike(str(i.get("name") or ""))
    if near:
        warn.append(f"The name is very close to the popular package '{near}'. "
                    "Fake packages copy popular names with small changes.")
    try:
        age = (time.time() - time.mktime(time.strptime(facts["first"], "%Y-%m-%d"))) / 86400
    except (ValueError, OverflowError):
        age = None
    if age is not None:
        if age < 90 and normalize(name) not in POPULAR_NORM:
            warn.append(f"It's brand new (first published {facts['first']}). New packages "
                        "haven't been checked by many people yet.")
    if 0 < facts["releases"] < 3 and normalize(name) not in POPULAR_NORM:
        warn.append(f"It has only {facts['releases']} release(s) so far.")
    if vulns:
        warn.append(f"PyPI lists {len(vulns)} known security problem(s) in this version.")
    if i.get("yanked"):
        warn.append("Its author withdrew this version (\"yanked\").")
    if not requires_python_ok(i.get("requires_python"), env_ver):
        warn.append(f"It needs Python {facts['requires_python']}, and this project's Python "
                    f"is {env_ver[0]}.{env_ver[1]}: it will probably fail to install.")
    if installed:
        facts["installed"] = installed
    facts["warnings"] = warn
    return facts


def _version_key(v):
    """Sort key for versions: 2.0.dev1 < 2.0rc1 < 2.0 < 2.0.post1 < 2.0.1."""
    key = []
    for p in re.findall(r"\d+|[A-Za-z]+", str(v)):
        if p.isdigit():
            key.append((2, int(p), ""))
        elif p.lower() in ("post", "rev", "r"):
            key.append((1.5, 0, p.lower()))
        else:
            key.append((0, 0, p.lower()))
    return key + [(1, 0, "")]


def card_text(f):
    lines = [f"{f['name']} {f['version']}", f["summary"], "",
             f"Made by: {f['author']}", f"Licence: {f['license']}",
             f"Home page: {f['home']}"]
    if f.get("first"):
        lines.append(f"First published {f['first']}, {f['releases']} releases, newest "
                     f"{f['latest']}")
    if f.get("requires_python"):
        lines.append(f"Needs Python {f['requires_python']}")
    if f.get("installed"):
        lines.append(f"You have version {f['installed']}"
                     + ("" if f["installed"] == f["version"] else f" (newest is {f['version']})"))
    for w in f["warnings"]:
        lines.append("⚠ " + w)
    return "\n".join(lines)


# ------------------------------------------------------------------ pip
def pip_env():
    env = dict(os.environ)
    for k in list(env):
        if k.startswith("PIP_") or k in ("PYTHONPATH", "PYTHONHOME", "PYTHONSTARTUP",
                                         "PYTHONUSERBASE", "PYEDITOR_DEBUG",
                                         "PYEDITOR_APPDIR", "PYEDITOR_REPORT"):
            env.pop(k)
    # no pip settings files at all (global, user, or a pip.conf inside the package space)
    env.update(PYTHONNOUSERSITE="1", PIP_NO_INPUT="1", PYTHONIOENCODING="utf-8",
               PIP_CONFIG_FILE=os.devnull)
    return env


def install_cmd(env, specs, upgrade=False):
    """pip, run by the package space's own Python, from pypi.org only."""
    cmd = [env_python(env), "-m", "pip", "install", "--disable-pip-version-check",
           "--no-input", "--isolated", "--index-url", SIMPLE_INDEX, "--prefer-binary"]
    if upgrade:
        cmd.append("--upgrade")
    return cmd + ["--"] + list(specs)


def remove_cmd(env, names):
    return [env_python(env), "-m", "pip", "uninstall", "-y", "--disable-pip-version-check",
            "--no-input", "--isolated", "--"] + list(names)


def explain_pip_failure(out, env_ver):
    low = out.lower()
    if "no matching distribution" in low or "could not find a version" in low:
        ver = f"{env_ver[0]}.{env_ver[1]}" if env_ver else "this"
        return (f"pip couldn't find a version that works with Python {ver} on this "
                "computer. Check the name, or try another version (More ▾ > Install a "
                "Specific Version…).")
    if "failed building wheel" in low or "subprocess-exited-with-error" in low:
        return ("This package had to be built from its source code, which needs extra "
                "tools on your computer. Try a different package or an older version.")
    if "connection" in low or "network" in low or "temporary failure" in low:
        return "pip couldn't reach pypi.org. Check your internet connection."
    if "no module named pip" in low:
        return "This package space has no pip. Use More ▾ > Start This Project's Package Space Over."
    return "pip couldn't finish. Its messages are above."


def update_requirements(path, name, version):
    """Add, change or (version None) remove one package's line in requirements.txt,
    leaving every other line alone. Returns a short message, or "" if nothing changed."""
    if os.path.islink(path):
        return "requirements.txt is a link, so PyEditor left it alone."
    lines = []
    if os.path.exists(path):
        try:
            if os.path.getsize(path) > REQ_LIMIT:
                return "requirements.txt is too big for PyEditor to edit."
            with open(path, encoding="utf-8", errors="strict") as f:
                lines = f.read().splitlines()
        except (OSError, UnicodeDecodeError):
            return "PyEditor couldn't read requirements.txt, so it left it alone."
    elif version is None:
        return ""
    else:
        lines = ["# The packages this project needs. Others can install them all with:",
                 "#   pip install -r requirements.txt",
                 "# (PyEditor updates this file when you install or remove packages.)"]
    want = normalize(name)
    new_line = f"{name}=={version}" if version else None
    out, found = [], False
    for line in lines:
        req = parse_requirement(line)
        if req and normalize(req[0]) == want:
            if new_line and not found:
                out.append(new_line)
            found = True
            continue
        out.append(line)
    if not found:
        if not new_line:
            return ""
        out.append(new_line)
    if out == lines:
        return ""
    tmp = path + ".pyeditor-tmp"
    try:
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_NOFOLLOW", 0), 0o644)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write("\n".join(out) + "\n")
        os.replace(tmp, path)
    except OSError as ex:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        return f"Couldn't update requirements.txt: {ex.strerror or ex}"
    return "requirements.txt updated."


def base_python():
    """The Python that makes package spaces. Inside the snap its path has the snap's
    revision number in it (/snap/pyeditor/123/...), which changes with every update:
    use /snap/pyeditor/current/... so package spaces keep working after updates."""
    exe = sys.executable
    snap, name = os.environ.get("SNAP"), os.environ.get("SNAP_NAME")
    if snap and name and exe.startswith(snap.rstrip("/") + "/"):
        current = os.path.join("/snap", name, "current") + exe[len(snap.rstrip("/")):]
        if os.path.isfile(current):
            return current
    return exe


def activate(env, base_env):
    """Environment variables for a shell that uses a package space (like `source
    .venv/bin/activate`)."""
    out = dict(base_env)
    bindir = os.path.dirname(env_python(env))
    out["PATH"] = bindir + os.pathsep + out.get("PATH", os.defpath)
    out["VIRTUAL_ENV"] = env
    out["VIRTUAL_ENV_PROMPT"] = os.path.basename(env)
    out.pop("PYTHONHOME", None)
    return out


# ------------------------------------------------------------------ the tab
class PackagePanel:
    def __init__(self, app, parent):
        self.app = app
        self.frame = tk.Frame(parent)
        self.busy = False
        self.view = "installed"
        self.show_helpers = tk.BooleanVar(value=False)
        self.rows = {}                 # tree id -> package name
        self.cache = {}                # normalized name -> (time, facts or None)
        self.select_gen = 0
        self.proc = None
        ui = app.ui_font
        top = tk.Frame(self.frame)
        top.pack(fill="x", padx=6, pady=(4, 0))
        self.entry = tk.Entry(top, font=ui, width=26, relief="flat")
        self.entry.pack(side="left", padx=(0, 4), ipady=2)
        self.hint = "package name, e.g. pygame"
        self.hinting = False
        self.entry.bind("<FocusIn>", lambda e: self._hint(False))
        self.entry.bind("<FocusOut>", lambda e: self._hint(True))
        self.entry.bind("<Return>", lambda e: self.install())
        self.entry.bind("<KP_Enter>", lambda e: self.install())
        self.btns = []

        def button(text, cmd):
            b = tk.Button(top, text=text, font=ui, relief="flat", bd=0, padx=10,
                          cursor="hand2", command=cmd)
            b.pack(side="left", padx=(0, 4))
            self.btns.append(b)
            return b
        self.install_btn = button("Install", self.install)
        self.remove_btn = button("Remove", self.remove)
        self.view_btn = button("Find Packages", self.toggle_view)
        button("Search PyPI…", self.search_pypi)
        self.more = tk.Menubutton(top, text="More ▾", font=ui, relief="flat", bd=0, padx=10,
                                  cursor="hand2")
        self.more.pack(side="left", padx=(0, 4))
        self.more_menu = tk.Menu(self.more, tearoff=False)
        self.more["menu"] = self.more_menu
        m = self.more_menu
        m.add_command(label="Update the Selected Package", command=self.update_selected)
        m.add_command(label="Install a Specific Version…", command=self.install_version)
        m.add_command(label="Install Everything in requirements.txt", command=self.install_requirements)
        m.add_command(label="Open requirements.txt", command=self.open_requirements)
        m.add_separator()
        m.add_checkbutton(label="Show Helper Packages Too", variable=self.show_helpers,
                          command=self.refresh)
        m.add_command(label="Refresh the List", command=self.refresh)
        m.add_command(label="Start This Project's Package Space Over…", command=self.start_over)
        self.where = tk.Label(top, text="", font=app.ui_small, anchor="w")
        self.where.pack(side="left", padx=6)
        self.status = tk.Label(self.frame, text="", font=ui, anchor="w", justify="left")
        self.status.pack(fill="x", padx=8, pady=(2, 2))
        self.status.bind("<Configure>", lambda e: self.status.configure(wraplength=max(200, e.width - 8)))
        body = tk.PanedWindow(self.frame, orient="horizontal", sashwidth=5, bd=0)
        body.pack(fill="both", expand=True)
        self.body = body
        left = tk.Frame(body)
        self.tree = ttk.Treeview(left, columns=("version", "about"), show="tree headings",
                                 selectmode="browse")
        self.tree.heading("#0", text="Package")
        self.tree.heading("version", text="Version")
        self.tree.heading("about", text="What it's for")
        self.tree.column("#0", width=170, stretch=False)
        self.tree.column("version", width=80, stretch=False)
        self.tree.column("about", width=300)
        sb = ttk.Scrollbar(left, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.tree.pack(fill="both", expand=True)
        right = tk.Frame(body)
        self.detail = tk.Text(right, wrap="word", height=8, relief="flat", font=app.font,
                              state="disabled", padx=6, pady=4, highlightthickness=0)
        dsb = ttk.Scrollbar(right, orient="vertical", command=self.detail.yview)
        self.detail.configure(yscrollcommand=dsb.set)
        dsb.pack(side="right", fill="y")
        self.detail.pack(fill="both", expand=True)
        body.add(left, stretch="always", minsize=240)
        body.add(right, width=380, minsize=150)
        self.left, self.right, self.top = left, right, top
        self.tree.bind("<<TreeviewSelect>>", self.on_select)
        self.tree.bind("<Double-Button-1>", self.on_activate)
        self.tree.bind("<Return>", self.on_activate)
        self.tree.bind("<Delete>", lambda e: self.remove())
        self._hint(True)

    def _hint(self, on):
        """Gray example text in the empty name box (gone as soon as you click in it)."""
        if on and not self.entry.get():
            self.hinting = True
            self.entry.insert(0, self.hint)
            self.entry.configure(fg=getattr(self, "_hint_fg", "gray"))
        elif not on and self.hinting:
            self.hinting = False
            if self.entry.get() == self.hint:
                self.entry.delete(0, "end")
            self.entry.configure(fg=getattr(self, "_fg", "black"))

    def typed(self):
        text = self.entry.get()
        return "" if text == self.hint else text.strip()

    # ---------------------------------------------------------------- where
    def root(self):
        return project_root(self.app)

    def env(self):
        return env_for(self.root())

    def describe_env(self):
        """Short: which package space this is (beside the buttons)."""
        root, env = self.root(), self.env()
        if root:
            name = os.path.basename(root)
            name = name if len(name) <= 24 else name[:23] + "…"
            return f"For: {_clean(name, 30)} ({os.path.basename(env)})"
        return "For: files outside a project"

    def sync(self):
        """Tell the editor's code completion about the current package space."""
        try:
            import pyintel
            env = self.env()
            pyintel.set_extra_paths(site_packages(env) if is_env(env) else [])
        except Exception:
            pass

    # ---------------------------------------------------------------- list
    def refresh(self):
        self.where.configure(text=self.describe_env())
        self.sync()
        self.tree.delete(*self.tree.get_children())
        self.rows = {}
        if self.view == "find":
            have = {normalize(p["name"]) for p in self.installed()}
            for cat, items in CATALOGUE:
                parent = self.tree.insert("", "end", text=cat, open=True, tags=("cat",))
                for name, about in items:
                    ver = "installed" if normalize(name) in have else ""
                    iid = self.tree.insert(parent, "end", text=name, values=(ver, about))
                    self.rows[iid] = name
            self.set_status("Double-click a package (or select it and press Install) to add "
                            "it. Search PyPI… finds thousands more.")
            return
        pkgs = self.installed()
        shown = [p for p in pkgs if self.show_helpers.get()
                 or (p["requested"] and normalize(p["name"]) not in HELPERS)]
        for p in shown:
            tags = () if p["requested"] and normalize(p["name"]) not in HELPERS else ("helper",)
            iid = self.tree.insert("", "end", text=p["name"],
                                   values=(p["version"], p["summary"]), tags=tags)
            self.rows[iid] = p["name"]
        if not shown:
            self.tree.insert("", "end", text="(nothing installed yet)", tags=("helper",))
            where = (f"this project (a {os.path.basename(self.env())} folder inside it)"
                     if self.root() else "files that aren't in a project (shared by all of them)")
            self.set_status(f"Packages you install here are for {where}. Type a name and press "
                            "Install, or try Find Packages.")
        else:
            hidden = len(pkgs) - len(shown)
            self.set_status(f"{len(shown)} package(s) you installed"
                            + (f", plus {hidden} helper package(s) they need (More ▾ shows "
                               "them)" if hidden else "") + ".")

    def installed(self):
        env = self.env()
        return list_installed(env) if is_env(env) else []

    def installed_version(self, name):
        want = normalize(name)
        for p in self.installed():
            if normalize(p["name"]) == want:
                return p["version"]
        return None

    def toggle_view(self):
        self.view = "find" if self.view == "installed" else "installed"
        self.view_btn.configure(text="Installed" if self.view == "find" else "Find Packages")
        self.refresh()

    def selected(self):
        sel = self.tree.selection()
        return self.rows.get(sel[0]) if sel else None

    def on_activate(self, e=None):
        name = self.selected()
        if name and self.view == "find":
            self.install(name)
        return "break"

    def on_select(self, e=None):
        """Show what PyPI says about the selected package (looked up in the background)."""
        name = self.selected()
        if not name:
            return
        self.select_gen += 1
        gen = self.select_gen
        have = self.installed_version(name)
        self.show(f"{name}\n\nAsking PyPI about it…")

        def done(facts, err):
            if gen != self.select_gen:
                return
            if facts:
                if have:
                    facts = dict(facts, installed=have)
                self.show(card_text(facts))
            else:
                self.show(f"{name}" + (f" {have}" if have else "") + f"\n\n{err}")
        self.lookup(name, done)

    def lookup(self, name, done, fresh=False):
        """facts about a package from PyPI -> done(facts, None) or done(None, message),
        called on the UI thread. Answers are kept for 10 minutes."""
        key = normalize(name)
        hit = self.cache.get(key)
        if hit and not fresh and time.monotonic() - hit[0] < 600:
            self.app.root.after_idle(lambda: done(*hit[1]))
            return
        env = self.env()
        ver = env_version(env) if is_env(env) else sys.version_info[:2]

        def work():
            try:
                result = (summarize(fetch_info(name), ver), None)
            except NotOnPyPI:
                result = (None, f"There's no package called '{name}' on PyPI. Check the "
                                "spelling, or use Search PyPI… to look for it.")
            except (OSError, ValueError, TypeError, KeyError) as ex:
                result = (None, f"Couldn't reach PyPI ({_clean(ex, 120)}). Check your "
                                "internet connection.")
            if result[0] or "no package" in (result[1] or ""):
                self.cache[key] = (time.monotonic(), result)
            self.app._queue.put((done, result))
        threading.Thread(target=work, daemon=True).start()

    # ---------------------------------------------------------------- actions
    def install(self, text=None, version=None, upgrade=False):
        if self.busy:
            self.set_status("Wait for the current job to finish.")
            return
        if os.name != "nt" and hasattr(os, "geteuid") and os.geteuid() == 0:
            self.set_status("PyEditor won't install packages while it runs as the "
                            "administrator (root). Start it normally.")
            return
        if text is None:
            text = self.typed() or (self.selected() if self.view == "find" else "")
        try:
            name, typed_version = parse_spec(text)
        except ValueError as ex:
            self.set_status(str(ex))
            return
        version = version or typed_version
        if name in NOT_FROM_PIP:
            messagebox.showinfo("Packages", NOT_FROM_PIP[name], parent=self.app.root)
            return
        mapped = IMPORT_TO_PACKAGE.get(name)
        if mapped and normalize(mapped) != normalize(name):
            if messagebox.askyesno(
                    "Packages", f"You import it as {name}, but the package to install is "
                    f"called {mapped}.\n\nInstall {mapped}?", parent=self.app.root):
                name = mapped
            else:
                return
        near = lookalike(name)
        if near:
            answer = messagebox.askyesnocancel(
                "Check the name",
                f"'{name}' is very close to the popular package '{near}'. Fake packages "
                f"copy popular names with small changes to trick people.\n\n"
                f"Install '{near}' instead?\n\nYes: install {near}\nNo: keep '{name}' "
                f"(you'll see its details first)\nCancel: install nothing",
                parent=self.app.root)
            if answer is None:
                return
            if answer:
                name = near
        self.set_busy(True, f"Looking up {name} on PyPI…")
        self.lookup(name, lambda f, err: self._install_checked(name, version, upgrade, f, err),
                    fresh=True)

    def _install_checked(self, name, version, upgrade, facts, err):
        self.set_busy(False)
        root = self.app.root
        if not facts:
            if err and "no package" in err:
                self.set_status(err)
                self.show(err)
                return
            if not messagebox.askyesno(
                    "Packages", f"{err}\n\nPyEditor couldn't check '{name}'. Install it "
                    "anyway, without seeing its details?", parent=root, default="no"):
                self.set_status("Nothing was installed.")
                return
            facts = None
        if facts:
            if NAME_RE.match(facts["name"]) and normalize(facts["name"]) == normalize(name):
                name = facts["name"]
            if not version and not VERSION_RE.match(facts["version"]):
                self.set_status(f"PyPI gave an odd version number for {name}, so PyEditor "
                                "won't install it.")
                return
            if version and version not in facts["versions"]:
                self.set_status(f"{name} has no version {version}. Pick one with More ▾ > "
                                "Install a Specific Version….")
                return
            version = version or facts["version"]
        have = self.installed_version(name)
        if have and version and have == version:
            self.set_status(f"{name} {have} is already installed.")
            self.show(card_text(dict(facts, installed=have)) if facts else f"{name} {have}")
            return
        if facts:
            self.show(card_text(dict(facts, installed=have) if have else facts))
        env = self.env()
        place = (f"this project's package space ({os.path.basename(env)})" if self.root()
                 else "the shared package space for files outside a project")
        verb = "Update" if have else "Install"
        what = f"{name} {version}" if version else name
        msg = (f"{verb} {what}" + (f" (you have {have})" if have else "") + f" into {place}?\n\n"
               + (card_text(facts) if facts else "(no details: PyPI couldn't be reached)")
               + "\n\nInstalling also downloads any packages it needs. Packages run code on "
               "your computer, so only install ones you trust.")
        if not messagebox.askyesno(f"{verb} a package", msg, parent=root,
                                   icon="warning" if facts and facts["warnings"] else "question"):
            self.set_status("Nothing was installed.")
            return
        if not self.ok_to_use():
            return
        spec = f"{name}=={version}" if version else name
        self.entry.delete(0, "end")
        self.run_job(f"{verb.rstrip('e')}ing {what}…", [lambda e: install_cmd(e, [spec], upgrade=bool(have))],
                     after=lambda ok: self._after_install(ok, name))

    def _after_install(self, ok, name):
        ver = self.installed_version(name)
        if ok and ver:
            note = update_requirements(os.path.join(self.root(), "requirements.txt"), name,
                                       ver) if self.root() else ""
            self.set_status(f"✓ Installed {name} {ver}." + (f" {note}" if note else ""))
            self.app.announce(f"Installed {name} {ver}.")
            self.app.flash_status(f"Installed {name} {ver}", 4)

    def remove(self):
        if self.busy:
            self.set_status("Wait for the current job to finish.")
            return
        name = self.selected()
        if self.view != "installed" or not name:
            self.set_status("Select an installed package in the list first.")
            return
        if normalize(name) == "pip":
            self.set_status("pip is what installs packages, so it stays.")
            return
        if not self.ok_to_use():
            return
        if not messagebox.askyesno(
                "Remove a package", f"Remove {name}?\n\nPrograms that import it will stop "
                "working until you install it again.", parent=self.app.root):
            return
        self.run_job(f"Removing {name}…", [lambda e: remove_cmd(e, [name])],
                     after=lambda ok: self._after_remove(ok, name))

    def _after_remove(self, ok, name):
        if ok and not self.installed_version(name):
            note = update_requirements(os.path.join(self.root(), "requirements.txt"), name,
                                       None) if self.root() else ""
            self.set_status(f"✓ Removed {name}." + (f" {note}" if note else ""))
            self.app.announce(f"Removed {name}.")

    def update_selected(self):
        name = self.selected()
        if self.view != "installed" or not name:
            self.set_status("Select an installed package in the list first.")
            return
        self.install(name, upgrade=True)

    def install_version(self):
        name = self.typed() or self.selected()
        if not name:
            self.set_status("Type or select a package first.")
            return
        try:
            name, _v = parse_spec(name)
        except ValueError as ex:
            self.set_status(str(ex))
            return

        def got(facts, err):
            if not facts:
                self.set_status(err)
                return
            recent = ", ".join(facts["versions"][:12])
            ver = simpledialog.askstring(
                "Install a Specific Version", f"Which version of {facts['name']}?\n\n"
                f"Newest first: {recent}", initialvalue=facts["version"], parent=self.app.root)
            if ver:
                self.install(facts["name"], version=ver.strip())
        self.lookup(name, got)

    def install_requirements(self):
        root = self.root()
        if self.busy:
            self.set_status("Wait for the current job to finish.")
            return
        if not root:
            self.set_status("requirements.txt belongs to a project: open its folder first.")
            return
        path = os.path.join(root, "requirements.txt")
        try:
            if os.path.getsize(path) > REQ_LIMIT:
                raise OSError("too big")
            with open(path, encoding="utf-8") as f:
                lines = f.read().splitlines()
        except (OSError, UnicodeDecodeError):
            self.set_status("This project has no requirements.txt PyEditor can read.")
            return
        specs, skipped, near = [], [], []
        for line in lines:
            req = parse_requirement(line)
            if req:
                specs.append(req[1])
                if lookalike(req[0]):
                    near.append(f"{req[0]} (close to {lookalike(req[0])})")
            elif line.strip() and not line.strip().startswith("#"):
                skipped.append(_clean(line, 80))
        if not specs:
            self.set_status("requirements.txt lists no packages.")
            return
        msg = ("Install these into this project's package space?\n\n" + "\n".join(specs[:40])
               + (f"\n…and {len(specs) - 40} more" if len(specs) > 40 else ""))
        if near:
            msg += "\n\n⚠ Names close to popular packages (check them):\n" + "\n".join(near)
        if skipped:
            msg += ("\n\nPyEditor will skip these lines (options, links and file paths could "
                    "install from somewhere other than PyPI):\n" + "\n".join(skipped[:10]))
        if not messagebox.askyesno("Install from requirements.txt", msg, parent=self.app.root,
                                   icon="warning" if near or skipped else "question"):
            return
        if not self.ok_to_use():
            return
        self.run_job("Installing everything in requirements.txt…",
                     [lambda e: install_cmd(e, specs)], after=lambda ok: ok and
                     self.set_status("✓ Installed everything in requirements.txt."))

    def open_requirements(self):
        root = self.root()
        if not root:
            self.set_status("requirements.txt belongs to a project: open its folder first.")
            return
        path = os.path.join(root, "requirements.txt")
        if not os.path.exists(path):
            self.set_status("No requirements.txt yet: PyEditor makes one on your first install.")
            return
        self.app.open_file(path)

    def start_over(self):
        root = self.root()
        if self.busy:
            self.set_status("Wait for the current job to finish.")
            return
        if not root:
            env = SHARED_ENV
        else:
            env = self.env()
        if not is_env(env):
            self.set_status("There's no package space to start over yet.")
            return
        pkgs = [p["name"] for p in self.installed() if p["requested"]
                and normalize(p["name"]) not in HELPERS]
        if not messagebox.askyesno(
                "Start over", f"Delete {env} and make a fresh, empty one?\n\nThis removes "
                f"{len(pkgs)} package(s) you installed. Your code isn't touched"
                + (", and requirements.txt stays, so More ▾ > Install Everything in "
                   "requirements.txt brings them back." if root else "."),
                parent=self.app.root, icon="warning", default="no"):
            return
        if os.path.islink(env) or not os.path.isfile(os.path.join(env, "pyvenv.cfg")):
            self.set_status("That folder doesn't look like a package space, so it was left alone.")
            return
        try:
            shutil.rmtree(env)
        except OSError as ex:
            self.set_status(f"Couldn't delete it: {ex.strerror or ex}")
            return
        self.run_job("Making a fresh package space…", [], after=lambda ok: ok and
                     self.set_status("✓ Fresh, empty package space ready."))

    def search_pypi(self):
        words = PIP_PREFIX.sub("", self.typed()).strip()
        url = f"{PYPI}/search/?q={urllib.parse.quote(words)}" if words else PYPI + "/"
        try:
            webbrowser.open(url)
            self.set_status("Opened pypi.org in your browser. When you find a package, type "
                            "its name here and press Install.")
        except Exception as ex:
            self.set_status(f"Couldn't open the browser: {ex}")

    def offer(self, module):
        """Run crashed with "No module named X": offer to install the package."""
        top = module.split(".")[0]
        if top in NOT_FROM_PIP:
            messagebox.showinfo("Packages", NOT_FROM_PIP[top], parent=self.app.root)
            return
        name = package_for_import(top)
        if not NAME_RE.match(name):
            return
        if not messagebox.askyesno(
                "A package is missing", f"Your program imports {top}, which isn't installed "
                f"for this {'project' if self.root() else 'file'}.\n\nLook up the package "
                f"{name} on PyPI and install it? You'll see what it is first.",
                parent=self.app.root):
            return
        self.app.show_panel("packages")
        if self.view != "installed":
            self.toggle_view()
        self.install(name)

    def ok_to_use(self):
        """A package space that came with the project (PyEditor didn't make it) holds the
        project's own programs: ask once before running pip with it."""
        env = self.env()
        if not is_env(env) or trusted(env):
            return True
        if not messagebox.askyesno(
                "A package space came with this project",
                f"This project already has a package space:\n{env}\n\nPyEditor didn't make "
                "it. If you made it yourself (python -m venv), say Yes. If the project came "
                "from someone else, the programs inside it could be anything: say No, then "
                "use More ▾ > Start This Project's Package Space Over.\n\nUse it?",
                parent=self.app.root, icon="warning", default="no"):
            self.set_status("Nothing was changed.")
            return False
        remember(env)
        return True

    # ---------------------------------------------------------------- running pip
    def run_job(self, title, steps, after=None):
        """Run commands one after another in the background (making the package space
        first if it doesn't exist yet), showing pip's messages as they come."""
        env = self.env()
        self.set_busy(True, title)
        self.show(title + "\n")
        base = base_python()
        need_env = not is_env(env)
        root = self.root()

        def work():
            ok = True
            if need_env:
                if os.path.lexists(env):
                    self.app._queue.put((self.log, (f"{env} exists but isn't a package space, "
                                                    "so PyEditor won't touch it. Rename or "
                                                    "delete it, then try again.\n",)))
                    ok = False
                else:
                    self.app._queue.put((self.log, (
                        "Making a package space (one time only)" +
                        (f" in {os.path.basename(env)}…\n" if root else "…\n"),)))
                    ok = self._run([base, "-m", "venv", env]) == 0
                    if ok:
                        remember(env)
                        try:     # git shouldn't save the package space (Python 3.13+ does this)
                            p = os.path.join(env, ".gitignore")
                            if not os.path.exists(p):
                                with open(p, "w", encoding="utf-8") as f:
                                    f.write("# made by PyEditor\n*\n")
                        except OSError:
                            pass
                    else:
                        if os.path.isdir(env) and not os.path.islink(env):
                            shutil.rmtree(env, ignore_errors=True)
                        self.app._queue.put((self.log, (
                            "\nPython couldn't make a package space. On Ubuntu and Pop!_OS, "
                            "open a terminal and run:\n  sudo apt install python3-venv\nthen "
                            "try again. (PyEditor never uses sudo itself.)\n",)))
            for step in steps:
                if not ok:
                    break
                code = self._run(step(env))
                ok = code == 0
                if not ok:
                    out = "".join(self._last_out)[-4000:]
                    ver = env_version(env)
                    self.app._queue.put((self.log, ("\n" + explain_pip_failure(out, ver) + "\n",)))
            self.app._queue.put((self._job_done, (ok, after)))
        threading.Thread(target=work, daemon=True).start()

    def _run(self, cmd):
        self._last_out = []
        try:
            self.proc = subprocess.Popen(
                cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                env=pip_env(), cwd=DATA_DIR if os.path.isdir(DATA_DIR) else os.path.expanduser("~"),
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except OSError as ex:
            self.app._queue.put((self.log, (f"Couldn't start Python: {ex}\n",)))
            return -1
        started = time.monotonic()
        for raw in iter(self.proc.stdout.readline, b""):
            line = raw[:4000].decode("utf-8", "replace")
            self._last_out.append(line)
            del self._last_out[:-200]
            self.app._queue.put((self.log, (visible(line.rstrip("\n")) + "\n",)))
            if time.monotonic() - started > PIP_SECONDS:
                self.proc.kill()
                self.app._queue.put((self.log, ("\nStopped: it took more than 15 minutes.\n",)))
                break
        return self.proc.wait()

    def _job_done(self, ok, after):
        self.set_busy(False)
        self.refresh()
        self.sync()
        if not ok:
            self.set_status("✗ That didn't work. The messages on the right say why.")
        if after:
            after(ok)

    # ---------------------------------------------------------------- helpers
    def set_busy(self, busy, text=None):
        self.busy = busy
        for b in (self.install_btn, self.remove_btn):
            b.configure(state="disabled" if busy else "normal")
        if text:
            self.set_status(text)

    def set_status(self, text):
        self.status.configure(text=text)

    def show(self, text):
        self.detail.configure(state="normal")
        self.detail.delete("1.0", "end")
        self.detail.insert("1.0", text)
        self.detail.configure(state="disabled")

    def log(self, text):
        self.detail.configure(state="normal")
        self.detail.insert("end", text)
        if float(self.detail.index("end")) > 3000:
            self.detail.delete("1.0", "end-2500l")
        self.detail.see("end")
        self.detail.configure(state="disabled")

    def apply_theme(self, t):
        bg, fg = t["gutter_bg"], t["fg"]
        for w in (self.frame, self.top, self.status, self.where, self.left, self.right):
            w.configure(bg=bg)
        self.body.configure(bg=bg)
        self.status.configure(fg=fg)
        self.where.configure(fg=t["comment"])
        for b in self.btns + [self.more]:
            b.configure(bg=t["select"], fg=fg, activebackground=t["select"],
                        activeforeground=fg, disabledforeground=t["gutter_fg"])
        self.install_btn.configure(fg=t["string"], activeforeground=t["string"])
        self._fg, self._hint_fg = fg, t["comment"]
        self.entry.configure(bg=t["bg"], fg=t["comment"] if self.hinting else fg,
                             insertbackground=t["cursor"],
                             disabledbackground=bg, highlightthickness=1,
                             highlightbackground=t["select"], highlightcolor=t["defname"])
        self.detail.configure(bg=t["bg"], fg=fg, insertbackground=t["cursor"])
        self.tree.tag_configure("helper", foreground=t["gutter_fg"])
        self.tree.tag_configure("cat", foreground=t["keyword"])
        if hasattr(self.app, "style_menu"):
            self.app.style_menu(self.more_menu, t)
