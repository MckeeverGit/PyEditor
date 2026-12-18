"""Python code intelligence for PyEditor: autocomplete, Go to Definition, hover help and
Rename Symbol.

How it knows things, and why it's safe:
- Your file, your other project files and installed packages are only *read* (parsed with
  Python's `ast`); their code is never run, so opening someone else's project can't run it.
- Python's own standard library (math, json, os, ...) is looked up by importing it in a
  separate helper process (`python pyintel.py describe math`) with a time limit. A few
  standard modules that do something just by being imported (antigravity opens a web page,
  `this` prints a poem, ...) are never imported. The helper doesn't see your project folder.
- Built-ins (print, len, str, ...) come from Python itself.
"""
import ast
import builtins
import importlib.util
import inspect
import io
import json
import keyword
import os
import re
import subprocess
import sys
import tokenize

MAX_SOURCE = 2_000_000
HELPER_SECONDS = 6
STDLIB = set(getattr(sys, "stdlib_module_names", ()))
NEVER_IMPORT = {"antigravity", "this", "idlelib", "turtledemo", "__hello__", "__phello__",
                "ensurepip", "venv", "pydoc_data", "lib2to3", "test", "tkinter.__main__"}

ICONS = {"function": "ƒ", "method": "ƒ", "class": "◆", "variable": "𝑥", "param": "𝑥",
         "module": "▣", "keyword": "⌘", "attribute": "𝑥", "property": "𝑥"}

IDENT = re.compile(r"[A-Za-z_]\w*\Z")


class Item:
    """One suggestion / one thing you can ask about."""
    __slots__ = ("name", "kind", "detail", "doc", "rank", "where")

    def __init__(self, name, kind, detail="", doc="", rank=5, where=None):
        self.name, self.kind, self.detail, self.doc = name, kind, detail, doc
        self.rank = rank          # lower = shown first (your own names before built-ins)
        self.where = where        # (path or None for this file, line) for Go to Definition

    def __repr__(self):
        return f"Item({self.name!r}, {self.kind!r})"


# ====================================================================== parsing your file
def parse_tolerant(src, line=None):
    """ast of src, or of src with the line being typed blanked out (it's often unfinished,
    like `math.`). None if neither parses."""
    try:
        return ast.parse(src)
    except (SyntaxError, ValueError):
        pass
    if line:
        lines = src.split("\n")
        if 1 <= line <= len(lines):
            cur = lines[line - 1]
            lines[line - 1] = cur[:len(cur) - len(cur.lstrip())] + "pass"
            try:
                return ast.parse("\n".join(lines))
            except (SyntaxError, ValueError):
                pass
    return None


def signature_of(node):
    """`name(a, b=1)` for a def, `Name(args of __init__)` for a class."""
    try:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            ret = f" -> {ast.unparse(node.returns)}" if node.returns else ""
            return f"{node.name}({ast.unparse(node.args)}){ret}"
        if isinstance(node, ast.ClassDef):
            for b in node.body:
                if isinstance(b, ast.FunctionDef) and b.name == "__init__":
                    args = ast.unparse(b.args)
                    args = re.sub(r"^\s*self\s*,?\s*", "", args)
                    return f"{node.name}({args})"
            return f"{node.name}()"
    except Exception:
        pass
    return getattr(node, "name", "")


def _doc(node):
    try:
        return ast.get_docstring(node) or ""
    except TypeError:
        return ""


LITERAL_TYPES = {ast.List: "list", ast.ListComp: "list", ast.Dict: "dict", ast.DictComp: "dict",
                 ast.Set: "set", ast.SetComp: "set", ast.Tuple: "tuple", ast.JoinedStr: "str"}
CALL_TYPES = {"input": "str", "str": "str", "repr": "str", "format": "str", "chr": "str",
              "int": "int", "len": "int", "ord": "int", "round": "int", "float": "float",
              "list": "list", "sorted": "list", "dict": "dict", "set": "set",
              "tuple": "tuple", "open": "file", "range": "range", "bytes": "bytes"}
BUILTIN_TYPES = {"str": str, "int": int, "float": float, "list": list, "dict": dict, "set": set,
                 "tuple": tuple, "bytes": bytes, "range": range, "file": io.TextIOWrapper}


def infer(value):
    """A simple guess at what a value is: "str", "list", "instance:Shape", ..."""
    if isinstance(value, ast.Constant):
        return {str: "str", int: "int", float: "float", bytes: "bytes",
                bool: "int"}.get(type(value.value))
    for t, name in LITERAL_TYPES.items():
        if isinstance(value, t):
            return name
    if isinstance(value, ast.Call):
        f = value.func
        if isinstance(f, ast.Name):
            if f.id in CALL_TYPES:
                return CALL_TYPES[f.id]
            return f"call:{f.id}"
        if isinstance(f, ast.Attribute):
            inner = infer(f.value)
            if inner == "str" and f.attr in ("upper", "lower", "strip", "title", "replace",
                                             "format", "capitalize", "lstrip", "rstrip"):
                return "str"
            if inner == "str" and f.attr == "split":
                return "list"
    if isinstance(value, ast.BinOp) and isinstance(value.op, ast.Add):
        return infer(value.left) or infer(value.right)
    return None


class Scope:
    def __init__(self, node, kind, parent=None):
        self.node, self.kind, self.parent = node, kind, parent
        self.names = {}           # name -> Item
        self.types = {}           # name -> inferred type
        self.globals = set()
        self.children = []
        self.start = getattr(node, "lineno", 1)
        self.end = getattr(node, "end_lineno", 10 ** 9)


class ClassInfo:
    def __init__(self, node):
        self.node = node
        self.name = node.name
        self.members = {}         # name -> Item
        self.types = {}           # attribute name -> inferred type (from self.x = ...)
        self.bases = [ast.unparse(b) for b in node.bases] if node.bases else []


class ModuleInfo:
    """Everything PyEditor knows about one file, from reading it (not running it)."""

    def __init__(self, tree, path=None):
        self.tree = tree
        self.path = path
        self.imports = {}         # alias -> ("module", "os.path") / ("from", "pkg.mod", "name", level)
        self.classes = {}         # name -> ClassInfo
        self.module = Scope(tree, "module")
        self.scopes = []          # every function scope
        if tree is not None:
            self._walk(tree.body, self.module, None)

    # -- building
    def _bind(self, scope, name, item, value=None):
        if name not in scope.names:
            scope.names[name] = item
        if value is not None:
            t = infer(value)
            if t:
                scope.types[name] = t

    def _targets(self, target):
        if isinstance(target, ast.Name):
            yield target
        elif isinstance(target, (ast.Tuple, ast.List)):
            for e in target.elts:
                yield from self._targets(e)
        elif isinstance(target, ast.Starred):
            yield from self._targets(target.value)

    def _walk(self, body, scope, cls):
        for node in body:
            self._stmt(node, scope, cls)

    def _stmt(self, node, scope, cls):
        line = getattr(node, "lineno", None)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            kind = "method" if cls is not None and scope.kind == "class" else "function"
            item = Item(node.name, kind, signature_of(node), _doc(node), 1, (None, line))
            self._bind(scope, node.name, item)
            if cls is not None and scope.kind == "class":
                cls.members.setdefault(node.name, item)
            fs = Scope(node, "function", scope)
            scope.children.append(fs)
            self.scopes.append(fs)
            args = node.args
            all_args = (args.posonlyargs + args.args + args.kwonlyargs
                        + [a for a in (args.vararg, args.kwarg) if a])
            for a in all_args:
                ann = f": {ast.unparse(a.annotation)}" if a.annotation else ""
                fs.names[a.arg] = Item(a.arg, "param", f"parameter {a.arg}{ann}", "", 0,
                                       (None, a.lineno))
            fs.method_of = cls if kind == "method" else None
            fs.self_name = (args.posonlyargs + args.args)[0].arg if (
                kind == "method" and (args.posonlyargs + args.args)) else None
            self._walk(node.body, fs, cls if kind == "method" else None)
            return
        if isinstance(node, ast.ClassDef):
            item = Item(node.name, "class", signature_of(node), _doc(node), 1, (None, line))
            self._bind(scope, node.name, item)
            info = ClassInfo(node)
            self.classes.setdefault(node.name, info)
            cs = Scope(node, "class", scope)
            scope.children.append(cs)
            self._walk(node.body, cs, info)
            for name, it in cs.names.items():
                info.members.setdefault(name, it if it.kind != "variable" else
                                        Item(name, "attribute", it.detail, "", 1, it.where))
            return
        if isinstance(node, ast.Import):
            for a in node.names:
                alias = a.asname or a.name.split(".")[0]
                mod = a.name if a.asname else a.name.split(".")[0]
                self.imports[alias] = ("module", mod)
                self._bind(scope, alias, Item(alias, "module", f"module {a.name}", "", 2,
                                              (None, line)))
            return
        if isinstance(node, ast.ImportFrom):
            for a in node.names:
                if a.name == "*":
                    continue
                alias = a.asname or a.name
                self.imports[alias] = ("from", node.module or "", a.name, node.level)
                self._bind(scope, alias, Item(alias, "variable",
                                              f"from {'.' * node.level}{node.module or ''} "
                                              f"import {a.name}", "", 2, (None, line)))
            return
        if isinstance(node, ast.Global):
            scope.globals.update(node.names)
            return
        if isinstance(node, (ast.Assign, ast.AnnAssign, ast.AugAssign)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            value = getattr(node, "value", None)
            for t in targets:
                for n in self._targets(t):
                    tgt = self.module if n.id in scope.globals else scope
                    src = ast.unparse(node).split("\n")[0][:80] if value is not None else n.id
                    self._bind(tgt, n.id, Item(n.id, "variable", src, "", 1, (None, n.lineno)),
                               value if len(targets) == 1 and isinstance(t, ast.Name) else None)
                # self.x = ... inside a method
                if isinstance(t, ast.Attribute) and isinstance(t.value, ast.Name) and \
                        cls is not None and t.value.id == getattr(scope, "self_name", None):
                    src = ast.unparse(node).split("\n")[0][:80]
                    cls.members.setdefault(t.attr, Item(t.attr, "attribute", src, "", 1,
                                                        (None, t.lineno)))
                    if value is not None and t.attr not in cls.types:
                        ty = infer(value)
                        if ty:
                            cls.types[t.attr] = ty
            if value is not None:
                self._expr(value, scope, cls)
            return
        if isinstance(node, (ast.For, ast.AsyncFor, ast.comprehension)):
            for n in self._targets(node.target):
                self._bind(scope, n.id, Item(n.id, "variable", f"loop variable {n.id}", "", 1,
                                             (None, n.lineno)))
        if isinstance(node, (ast.With, ast.AsyncWith)):
            for w in node.items:
                if w.optional_vars is not None:
                    for n in self._targets(w.optional_vars):
                        self._bind(scope, n.id, Item(n.id, "variable", ast.unparse(w)[:80],
                                                     "", 1, (None, n.lineno)),
                                   w.context_expr)
        if isinstance(node, ast.ExceptHandler) and node.name:
            self._bind(scope, node.name, Item(node.name, "variable", f"the error ({node.name})",
                                              "", 1, (None, node.lineno)))
        if isinstance(node, ast.Expr):
            self._expr(node.value, scope, cls)
        # walk into blocks (if/for/while/try/with/match) that stay in the same scope
        for field in ("body", "orelse", "finalbody", "handlers", "cases"):
            sub = getattr(node, field, None)
            if isinstance(sub, list):
                for s in sub:
                    if isinstance(s, ast.AST):
                        self._stmt(s, scope, cls)

    def _expr(self, value, scope, cls):
        # walrus targets (n := ...) and comprehension variables
        for sub in ast.walk(value):
            if isinstance(sub, ast.NamedExpr) and isinstance(sub.target, ast.Name):
                self._bind(scope, sub.target.id, Item(sub.target.id, "variable",
                                                      ast.unparse(sub)[:80], "", 1,
                                                      (None, sub.lineno)), sub.value)

    # -- looking things up
    def scope_at(self, line):
        """The innermost function scope around this line (or the module)."""
        best = self.module
        for s in self.scopes:
            if s.start <= line <= s.end and (best is self.module or s.start >= best.start):
                best = s
        return best

    def visible_names(self, line):
        """name -> Item for every name you can use on this line, nearest scope first."""
        out = {}
        s = self.scope_at(line)
        while s is not None:
            if s.kind != "class" or s is self.scope_at(line):
                for n, it in s.names.items():
                    out.setdefault(n, it)
            s = s.parent
        return out

    def type_of(self, name, line):
        s = self.scope_at(line)
        while s is not None:
            if name in s.types:
                return s.types[name]
            if name in s.names:
                return None
            s = s.parent
        return None

    def class_members(self, cname, seen=None):
        """Members of a class in this file, including what it inherits from classes here."""
        seen = seen or set()
        info = self.classes.get(cname)
        if info is None or cname in seen:
            return {}
        seen.add(cname)
        out = {}
        for b in info.bases:
            out.update(self.class_members(b, seen))
        out.update(info.members)
        return out


# ====================================================================== built-ins
def _short_doc(obj, limit=900):
    try:
        d = inspect.getdoc(obj) or ""
    except Exception:
        d = ""
    return d[:limit]


def _sig(name, obj):
    try:
        return f"{name}{inspect.signature(obj)}"
    except Exception:          # e.g. type hints that can't be worked out (NameError)
        doc = (getattr(obj, "__doc__", None) or "").strip().split("\n")[0]
        return doc if doc.startswith(name + "(") else f"{name}(…)" if callable(obj) else name


def _kind_of(obj):
    if inspect.ismodule(obj):
        return "module"
    if inspect.isclass(obj):
        return "class"
    if callable(obj):
        return "function"
    return "variable"


_BUILTIN_ITEMS = None


def builtin_items():
    global _BUILTIN_ITEMS
    if _BUILTIN_ITEMS is None:
        out = {}
        for name in dir(builtins):
            if name.startswith("_") and name != "__name__":
                continue
            obj = getattr(builtins, name)
            kind = _kind_of(obj)
            out[name] = Item(name, kind, _sig(name, obj) if kind != "variable" else name,
                             _short_doc(obj), 6)
        for kw in keyword.kwlist + list(getattr(keyword, "softkwlist", [])):
            if kw not in out and not kw.startswith("_"):
                out[kw] = Item(kw, "keyword", f"Python keyword", "", 7)
        _BUILTIN_ITEMS = out
    return _BUILTIN_ITEMS


def type_members(tname):
    """Methods of a built-in type, e.g. the things you can do with a str."""
    t = BUILTIN_TYPES.get(tname)
    if t is None:
        return {}
    out = {}
    for name in dir(t):
        if name.startswith("_"):
            continue
        obj = getattr(t, name, None)
        out[name] = Item(name, "method" if callable(obj) else "attribute", _sig(name, obj),
                         _short_doc(obj), 3)
    return out


# ====================================================================== other modules
def module_file(modname, level, here_dir, project_dir):
    """The .py file for a module in your project (read, never run), or None."""
    parts = [p for p in (modname or "").split(".") if p]
    bases = []
    if level:
        base = here_dir
        for _ in range(level - 1):
            base = os.path.dirname(base)
        bases = [base]
    else:
        bases = [d for d in (here_dir, project_dir) if d]
    for base in bases:
        if not parts:
            cand = [os.path.join(base, "__init__.py")]
        else:
            p = os.path.join(base, *parts)
            cand = [p + ".py", os.path.join(p, "__init__.py")]
        for c in cand:
            if os.path.isfile(c):
                return c
    return None


def read_source(path):
    try:
        if os.path.getsize(path) > MAX_SOURCE:
            return None
        with open(path, encoding="utf-8") as f:
            return f.read()
    except (OSError, UnicodeDecodeError):
        return None


_FILE_CACHE = {}


def module_info_for_file(path):
    """ModuleInfo for another file, cached until it changes."""
    try:
        mtime = os.path.getmtime(path)
    except OSError:
        return None
    hit = _FILE_CACHE.get(path)
    if hit and hit[0] == mtime:
        return hit[1]
    src = read_source(path)
    tree = parse_tolerant(src) if src is not None else None
    info = ModuleInfo(tree, path) if tree is not None else None
    _FILE_CACHE[path] = (mtime, info)
    return info


def items_from_info(info, path):
    out = {}
    for name, it in info.module.names.items():
        if name.startswith("_"):
            continue
        out[name] = Item(name, it.kind, it.detail, it.doc, 2, (path, it.where[1] if it.where
                                                                 else 1))
    return out


# -- the helper process (standard library only)
def is_stdlib(modname):
    """True for a standard-library module that is safe to import to look inside: no
    `__main__` parts (importing those runs a program) and none of the few that act on
    import."""
    parts = (modname or "").split(".")
    return (bool(parts[0]) and parts[0] in STDLIB and parts[0] not in NEVER_IMPORT
            and modname not in NEVER_IMPORT and "__main__" not in parts
            and all(IDENT.match(p) for p in parts))


# site-packages folders of the project's package space (.venv), searched as well when
# finding installed packages. They're only searched, never run: the helper is always
# PyEditor's own Python, so typing can't start a program from the project.
EXTRA_PATHS = []


def set_extra_paths(paths):
    global EXTRA_PATHS, _MODULE_NAMES
    paths = [p for p in paths if isinstance(p, str) and os.path.isdir(p)]
    if paths == EXTRA_PATHS:
        return
    EXTRA_PATHS = paths
    _MODULE_NAMES = None
    for k in [k for k in _DESCRIBE_CACHE if not is_stdlib(k)]:
        _DESCRIBE_CACHE.pop(k, None)


def _helper(args, timeout=HELPER_SECONDS):
    # -I: isolated (no environment variables, no user site, no current folder on the
    # path). Finding installed packages needs the user's site-packages, so not -I there.
    flags = ["-E"] if args and args[0] in ("find", "modules") else ["-I"]
    if args and args[0] in ("find", "modules"):
        args = list(args) + [json.dumps(EXTRA_PATHS)]
    try:
        r = subprocess.run([sys.executable] + flags + [os.path.abspath(__file__)] + args,
                           capture_output=True, text=True, encoding="utf-8", timeout=timeout,
                           cwd=os.path.dirname(os.path.abspath(__file__)),
                           stdin=subprocess.DEVNULL,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return json.loads(r.stdout or "null")
    except (subprocess.TimeoutExpired, OSError, ValueError):
        return None


_DESCRIBE_CACHE = {}


def describe_module(modname):
    """name -> Item for a standard-library module (from the helper process), or for an
    installed package (by reading its source). Cached."""
    if modname in _DESCRIBE_CACHE:
        return _DESCRIBE_CACHE[modname]
    out = {}
    if is_stdlib(modname):
        data = _helper(["describe", modname]) or {}
        for name, (kind, detail, doc) in data.items():
            out[name] = Item(name, kind, detail, doc, 3, ("stdlib", modname))
    else:
        path = _helper(["find", modname])
        if isinstance(path, str) and path.endswith(".py"):
            info = module_info_for_file(path)
            if info is not None:
                out = items_from_info(info, path)
    _DESCRIBE_CACHE[modname] = out
    return out


_MODULE_NAMES = None


def all_module_names():
    global _MODULE_NAMES
    if _MODULE_NAMES is None:
        names = _helper(["modules"]) or []
        _MODULE_NAMES = sorted(set(n for n in names if isinstance(n, str))
                               | {n for n in STDLIB if not n.startswith("_")})
    return _MODULE_NAMES


def stdlib_location(modname, attr):
    """(file, line) where a standard-library name is defined, or None (e.g. built in C)."""
    if not is_stdlib(modname):
        return None
    r = _helper(["where", modname, attr or ""])
    return tuple(r) if isinstance(r, list) and len(r) == 2 else None


def _helper_main(argv):
    """Runs in the helper process."""
    import importlib
    import pkgutil
    mode = argv[0]
    if mode in ("modules", "find") and len(argv) > (1 if mode == "modules" else 2):
        try:     # the project's package space: searched, not run
            extra = json.loads(argv[-1])
            sys.path[:0] = [p for p in extra if isinstance(p, str) and os.path.isdir(p)]
        except (ValueError, TypeError):
            pass
    if mode == "describe":
        modname = argv[1]
        if not is_stdlib(modname):
            print("{}")
            return
        try:
            mod = importlib.import_module(modname)
        except BaseException:
            print("{}")
            return
        out = {}
        names = getattr(mod, "__all__", None) or [n for n in dir(mod) if not n.startswith("_")]
        for name in names[:1500]:
            try:
                obj = getattr(mod, name)
            except Exception:
                continue
            kind = _kind_of(obj)
            detail = _sig(name, obj) if kind in ("function", "class") else (
                f"module {getattr(obj, '__name__', name)}" if kind == "module"
                else f"{name} = {repr(obj)[:60]}")
            out[name] = [kind, detail, _short_doc(obj, 700)]
        print(json.dumps(out))
    elif mode == "find":
        # where an installed package's source is (found, not imported)
        try:
            top = argv[1].split(".")[0]
            spec = importlib.util.find_spec(top)
            path = spec.origin if spec else None
            rest = argv[1].split(".")[1:]
            if spec and rest and spec.submodule_search_locations:
                for loc in spec.submodule_search_locations:
                    p = os.path.join(loc, *rest)
                    for c in (p + ".py", os.path.join(p, "__init__.py")):
                        if os.path.isfile(c):
                            path = c
                            break
            print(json.dumps(path))
        except BaseException:
            print("null")
    elif mode == "modules":
        names = set()
        try:
            for m in pkgutil.iter_modules():
                names.add(m.name)
        except BaseException:
            pass
        print(json.dumps(sorted(names)))
    elif mode == "where":
        modname, attr = argv[1], argv[2]
        if not is_stdlib(modname):
            print("null")
            return
        try:
            obj = importlib.import_module(modname)
            if attr:
                obj = getattr(obj, attr)
            f = inspect.getsourcefile(obj)
            line = inspect.getsourcelines(obj)[1] if not inspect.ismodule(obj) else 1
            print(json.dumps([f, max(1, line)]))
        except BaseException:
            print("null")


# ====================================================================== the engine
class Intel:
    """Answers "what could go here?", "where is this defined?" and "what is this?" for
    one file. `src` is the whole text, `line`/`col` are 1-based line and 0-based column."""

    def __init__(self, src, path=None, project_dir=None, line=None, last_good=None):
        self.src = src
        self.path = path
        self.here = os.path.dirname(path) if path else (project_dir or os.getcwd())
        self.project_dir = project_dir
        tree = parse_tolerant(src, line)
        self.tree = tree if tree is not None else last_good
        self.info = ModuleInfo(self.tree, path)

    # -- modules your code imports
    def module_items(self, modname, level=0):
        f = module_file(modname, level, self.here, self.project_dir)
        if f:
            info = module_info_for_file(f)
            return items_from_info(info, f) if info else {}
        if level:
            return {}
        return describe_module(modname)

    def resolve_module_chain(self, parts):
        """["os", "path"] -> items of os.path, if `os` is imported here."""
        imp = self.info.imports.get(parts[0])
        if not imp:
            return None
        if imp[0] == "module":
            modname = ".".join([imp[1]] + parts[1:])
            return self.module_items(modname)
        # from pkg import sub  (sub may itself be a module)
        _k, mod, name, level = imp
        full = ".".join(p for p in [mod, name] + parts[1:] if p)
        if module_file(full, level, self.here, self.project_dir) or is_stdlib(full):
            return self.module_items(full, level)
        return None

    def members_of(self, expr, line):
        """Things that can follow `expr.`"""
        parts = expr.split(".")
        info = self.info
        if not all(IDENT.match(p) for p in parts):
            return {}
        scope = info.scope_at(line)
        # self.<...> in a method
        if parts[0] == getattr(scope, "self_name", None) and getattr(scope, "method_of", None):
            if len(parts) == 1:
                return info.class_members(scope.method_of.name)
            ty = getattr(scope.method_of, "types", {}).get(parts[1])
            return self._members_of_type(ty) if len(parts) == 2 and ty else {}
        mods = self.resolve_module_chain(parts)
        if mods is not None:
            return mods
        if len(parts) == 1:
            name = parts[0]
            if name in info.classes:
                return info.class_members(name)
            ty = info.type_of(name, line)
            if ty:
                return self._members_of_type(ty)
        return {}

    def _members_of_type(self, ty):
        if ty.startswith("call:"):
            cname = ty[5:]
            if cname in self.info.classes:
                return self.info.class_members(cname)
            return {}
        return type_members(ty)

    def completions(self, line, col):
        """(prefix, [Item]) for the cursor position."""
        lines = self.src.split("\n")
        before = lines[line - 1][:col] if line <= len(lines) else ""
        m = re.match(r"^\s*from\s+([\w.]+)\s+import\s+(?:.*,\s*)?(\w*)$", before)
        if m:
            level = len(m.group(1)) - len(m.group(1).lstrip("."))
            items = self.module_items(m.group(1).lstrip("."), level)
            return m.group(2), list(items.values())
        m = re.match(r"^\s*(?:import|from)\s+([\w.]*)$", before)
        if m:
            typed = m.group(1)
            head, _, prefix = typed.rpartition(".")
            if head:
                items = self.module_items(head)
                return prefix, [it for it in items.values() if it.kind == "module"]
            names = set(all_module_names())
            for base in filter(None, {self.here, self.project_dir}):
                try:
                    for f in os.listdir(base):
                        if f.endswith(".py") and IDENT.match(f[:-3]):
                            names.add(f[:-3])
                        elif os.path.isfile(os.path.join(base, f, "__init__.py")):
                            names.add(f)
                except OSError:
                    pass
            return prefix, [Item(n, "module", f"module {n}", "", 2 if n not in STDLIB else 4)
                            for n in sorted(names)]
        m = re.search(r"([\"'])(?:(?!\1).)*\1\.(\w*)$", before)
        if m:
            return m.group(2), list(type_members("str").values())
        m = re.search(r"([A-Za-z_][\w.]*)\.(\w*)$", before)
        if m:
            return m.group(2), list(self.members_of(m.group(1), line).values())
        m = re.search(r"(?<![\w.])([A-Za-z_]\w*)$", before)
        prefix = m.group(1) if m else ""
        if not m and before[-1:].strip() and not before.endswith(("(", ",", " ", "[", "=")):
            return "", []
        names = dict(builtin_items())
        names.update(self.info.visible_names(line))
        return prefix, list(names.values())

    # -- what's under the cursor
    def chain_at(self, line, col):
        """("os.path", "join") style: the dotted name the cursor is on, split into the part
        before and the name itself. None if not on a name."""
        lines = self.src.split("\n")
        if not 1 <= line <= len(lines):
            return None
        text = lines[line - 1]
        start = col
        while start > 0 and (text[start - 1].isalnum() or text[start - 1] == "_"):
            start -= 1
        end = col
        while end < len(text) and (text[end].isalnum() or text[end] == "_"):
            end += 1
        name = text[start:end]
        if not name or not IDENT.match(name) or name[0].isdigit():
            return None
        base_m = re.search(r"([A-Za-z_][\w.]*)\.$", text[:start])
        return (base_m.group(1) if base_m else ""), name, start

    def lookup(self, line, col):
        """The Item for the name at the cursor (with .where for Go to Definition)."""
        found = self.chain_at(line, col)
        if not found:
            return None
        base, name, _start = found
        if base:
            return self.members_of(base, line).get(name)
        text_line = self.src.split("\n")[line - 1]
        # import lines: the module itself
        m = re.match(r"^\s*(?:import|from)\s+([\w.]+)", text_line)
        if m and name in m.group(1).split(".") and not re.match(
                r"^\s*from\s+[\w.]+\s+import\s+.*\b" + re.escape(name) + r"\b", text_line):
            modname = m.group(1)[:m.group(1).find(name) + len(name)]
            return self._module_item(modname)
        visible = self.info.visible_names(line)
        if name in visible:
            it = visible[name]
            imp = self.info.imports.get(name)
            if imp and it.kind in ("module", "variable") and it.where and \
                    it.where[1] == self._import_line(name):
                if imp[0] == "module":
                    return self._module_item(imp[1]) or it
                _k, mod, attr, level = imp
                items = self.module_items(mod, level)
                if attr in items:
                    return items[attr]
                sub = self._module_item(".".join(p for p in (mod, attr) if p), level)
                return sub or it
            return it
        return builtin_items().get(name)

    def _import_line(self, alias):
        for node in ast.walk(self.tree) if self.tree else ():
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                for a in node.names:
                    if (a.asname or a.name.split(".")[0]) == alias or a.asname == alias \
                            or (isinstance(node, ast.ImportFrom) and a.name == alias):
                        return node.lineno
        return None

    def _module_item(self, modname, level=0):
        f = module_file(modname, level, self.here, self.project_dir)
        if f:
            info = module_info_for_file(f)
            return Item(modname.split(".")[-1], "module", f"module {modname}",
                        _doc(info.tree) if info and info.tree else "", 2, (f, 1))
        if level:
            return None
        if is_stdlib(modname):
            return Item(modname.split(".")[-1], "module", f"module {modname} (standard library)",
                        "", 3, ("stdlib", modname))
        path = _helper(["find", modname])
        if isinstance(path, str) and path.endswith(".py"):
            info = module_info_for_file(path)
            return Item(modname, "module", f"module {modname}",
                        _doc(info.tree) if info and info.tree else "", 3, (path, 1))
        return None

    def definition(self, line, col):
        """(file or None for this file, line) where the name at the cursor is defined;
        ("builtin", Item) if it's built into Python; or None."""
        it = self.lookup(line, col)
        if it is None:
            return None
        if it.where is None:
            return ("builtin", it)
        where, ln = it.where
        if where == "stdlib":
            found = self.chain_at(line, col)
            base, name, _s = found
            modname = ln
            attr = name if it.kind != "module" else ""
            loc = stdlib_location(modname, attr)
            return loc if loc else ("builtin", it)
        return where, ln


# ====================================================================== rename
def name_tokens(src):
    """Every NAME token as (line, col, text, prev, next, depth_info) using tokenize, so
    strings and comments are never touched."""
    toks = []
    try:
        gen = list(tokenize.generate_tokens(io.StringIO(src).readline))
    except (tokenize.TokenError, IndentationError, SyntaxError):
        return None
    sig = [t for t in gen if t.type not in (tokenize.NL, tokenize.NEWLINE, tokenize.COMMENT,
                                           tokenize.INDENT, tokenize.DEDENT)]
    calls = []          # stack of the name of the function being called (or None)
    for i, t in enumerate(sig):
        if t.type == tokenize.OP and t.string in "([{":
            prev = sig[i - 1] if i else None
            target = None
            if t.string == "(" and prev is not None and prev.type == tokenize.NAME and \
                    not keyword.iskeyword(prev.string):
                target = prev.string
            calls.append(target)
        elif t.type == tokenize.OP and t.string in ")]}":
            if calls:
                calls.pop()
        if t.type == tokenize.NAME:
            prev = sig[i - 1] if i else None
            nxt = sig[i + 1] if i + 1 < len(sig) else None
            prev2 = sig[i - 2] if i >= 2 else None
            is_attr = prev is not None and prev.type == tokenize.OP and prev.string == "."
            base = prev2.string if is_attr and prev2 is not None and \
                prev2.type == tokenize.NAME else None
            is_kwarg = (nxt is not None and nxt.type == tokenize.OP and nxt.string == "="
                        and bool(calls) and prev is not None and prev.type == tokenize.OP
                        and prev.string in ("(", ","))
            toks.append({"line": t.start[0], "col": t.start[1], "text": t.string,
                         "attr": is_attr, "base": base, "kwarg": is_kwarg,
                         "call": calls[-1] if is_kwarg else None})
    return toks


class RenamePlan:
    def __init__(self):
        self.edits = {}           # path (None = this file) -> [(line, col)]
        self.what = ""
        self.problem = None
        self.sources = {}         # other file -> the text the plan was made from

    def add(self, path, line, col):
        self.edits.setdefault(path, [])
        if (line, col) not in self.edits[path]:
            self.edits[path].append((line, col))

    def count(self):
        return sum(len(v) for v in self.edits.values())


def _binds(scope, name):
    return name in scope.names and name not in scope.globals


def _innermost_function(info, line):
    best = None
    for s in info.scopes:
        if s.start <= line <= s.end and (best is None or s.start >= best.start):
            best = s
    return best


def _class_of_line(info, line):
    best = None
    for c in info.classes.values():
        n = c.node
        if n.lineno <= line <= n.end_lineno and (best is None or n.lineno >= best.node.lineno):
            best = c
    return best


def plan_rename(src, path, project_dir, line, col, new_name, open_texts=None):
    """Work out every place to change. Nothing is changed here. `open_texts` maps the
    real path of a file open in a tab to its current (maybe unsaved) text."""
    plan = RenamePlan()
    if not IDENT.match(new_name or "") or keyword.iskeyword(new_name):
        plan.problem = f"“{new_name}” isn't a valid Python name."
        return plan
    try:
        tree = ast.parse(src)
    except SyntaxError as ex:
        plan.problem = f"Fix the syntax error on line {ex.lineno} first."
        return plan
    info = ModuleInfo(tree, path)
    intel = Intel(src, path, project_dir)
    intel.tree, intel.info = tree, info
    found = intel.chain_at(line, col)
    if not found:
        plan.problem = "Put the cursor on a name first."
        return plan
    base, old, _start = found
    if old == new_name:
        plan.problem = "That's already its name."
        return plan
    if keyword.iskeyword(old) or (old in builtin_items() and old not in
                                  info.visible_names(line) and not base):
        plan.problem = f"“{old}” is built into Python, so it can't be renamed."
        return plan
    toks = name_tokens(src)
    if toks is None:
        plan.problem = "This file has an unfinished bracket or string; fix it first."
        return plan
    here_tok = next((t for t in toks if t["line"] == line and t["col"] <= col
                     <= t["col"] + len(t["text"]) and t["text"] == old), None)
    if here_tok is None:
        plan.problem = "Put the cursor on a name first."
        return plan

    scope = info.scope_at(line)
    is_attr_target = here_tok["attr"] or (here_tok["kwarg"] is False and
                                          _class_body_member(info, line, old))
    if here_tok["kwarg"]:
        # renaming `name=` in a call: rename the parameter of that function instead
        fn = next((s for s in info.scopes if getattr(s.node, "name", None) == here_tok["call"]
                   and old in s.names), None)
        if fn is None:
            plan.problem = f"Can't find which function “{old}=” belongs to."
            return plan
        return _rename_local(plan, info, toks, fn, old, new_name)

    if is_attr_target:
        cls = None
        if here_tok["attr"]:
            b = here_tok["base"]
            if b == getattr(scope, "self_name", None) and getattr(scope, "method_of", None):
                cls = scope.method_of
            elif b in info.classes:
                cls = info.classes[b]
            else:
                ty = info.type_of(b, line) if b else None
                if ty and ty.startswith("call:") and ty[5:] in info.classes:
                    cls = info.classes[ty[5:]]
        else:
            cls = _class_of_line(info, line)
        if cls is None:
            plan.problem = (f"PyEditor can't tell which class “.{old}” belongs to, so it "
                            "won't guess. Rename it where the class defines it.")
            return plan
        if new_name in info.class_members(cls.name):
            plan.problem = f"{cls.name} already has something called “{new_name}”."
            return plan
        plan.what = f"{cls.name}.{old}"
        instances = {n for s in [info.module] + info.scopes for n, ty in s.types.items()
                     if ty == f"call:{cls.name}"}
        for t in toks:
            if t["text"] != old:
                continue
            if t["attr"]:
                sc = info.scope_at(t["line"])
                if (t["base"] == getattr(sc, "self_name", None) and
                        getattr(sc, "method_of", None) is cls) or t["base"] == cls.name \
                        or t["base"] in instances:
                    plan.add(None, t["line"], t["col"])
            elif _class_of_line(info, t["line"]) is cls and \
                    _innermost_function(info, t["line"]) is None:
                plan.add(None, t["line"], t["col"])     # def name / class variable
            elif _class_of_line(info, t["line"]) is cls:
                fn = _innermost_function(info, t["line"])
                if fn is not None and fn.node.lineno == t["line"] and \
                        getattr(fn.node, "name", None) == old and fn.parent.kind == "class":
                    plan.add(None, t["line"], t["col"])
        return plan

    # a plain name: local to a function, or the module's
    fn = scope if scope.kind == "function" else None
    while fn is not None and not _binds(fn, old):
        fn = fn.parent if fn.parent is not None and fn.parent.kind == "function" else None
    if fn is not None:
        return _rename_local(plan, info, toks, fn, old, new_name)
    if old not in info.module.names:
        plan.problem = f"“{old}” isn't defined in this file."
        return plan
    if new_name in info.module.names:
        plan.problem = f"There's already a “{new_name}” in this file; renaming would mix them up."
        return plan
    plan.what = old
    for t in toks:
        if t["text"] != old or t["attr"] or t["kwarg"]:
            continue
        f = _innermost_function(info, t["line"])
        shadowed = False
        while f is not None:
            if _binds(f, old):
                shadowed = True
                break
            f = f.parent if f.parent is not None and f.parent.kind == "function" else None
        if not shadowed:
            plan.add(None, t["line"], t["col"])
    _rename_in_other_files(plan, path, project_dir, old, new_name, open_texts or {})
    return plan


def _class_body_member(info, line, name):
    cls = _class_of_line(info, line)
    if cls is None or name not in cls.members:
        return False
    fn = _innermost_function(info, line)
    if fn is None:
        return True
    return fn.node.lineno == line and getattr(fn.node, "name", None) == name and \
        fn.parent is not None and fn.parent.kind == "class"


def _rename_local(plan, info, toks, fn, old, new_name):
    if new_name in fn.names:
        plan.problem = (f"There's already a “{new_name}” in {getattr(fn.node, 'name', 'here')}"
                        "(); renaming would mix them up.")
        return plan
    plan.what = f"{old} in {getattr(fn.node, 'name', '')}()"
    is_param = fn.names.get(old) is not None and fn.names[old].kind == "param"
    fname = getattr(fn.node, "name", None)
    for t in toks:
        if t["text"] != old:
            continue
        if t["kwarg"]:
            if is_param and t["call"] == fname:
                plan.add(None, t["line"], t["col"])
            continue
        if t["attr"]:
            continue
        if not (fn.start <= t["line"] <= fn.end):
            continue
        inner = _innermost_function(info, t["line"])
        shadowed = False
        while inner is not None and inner is not fn:
            if _binds(inner, old):
                shadowed = True
                break
            inner = inner.parent if inner.parent is not None else None
        if not shadowed:
            # the def line itself contains the function name too: skip `def old(` of fn
            plan.add(None, t["line"], t["col"])
    return plan


def _module_name_of(path, project_dir):
    if not path or not project_dir:
        return None
    rel = os.path.relpath(os.path.realpath(path), os.path.realpath(project_dir))
    if rel.startswith(".."):
        return None
    rel = rel[:-3] if rel.endswith(".py") else rel
    parts = rel.split(os.sep)
    if parts[-1] == "__init__":
        parts = parts[:-1]
    return ".".join(parts) if parts and all(IDENT.match(p) for p in parts) else None


def project_py_files(project_dir, limit=3000):
    skip = {"node_modules", "__pycache__", "venv", "env", "build", "dist", "site-packages"}
    root = os.path.realpath(project_dir)
    n = 0
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        dirnames[:] = sorted(d for d in dirnames if not d.startswith(".") and d not in skip)
        for f in sorted(filenames):
            if f.endswith(".py") and not f.startswith("."):
                p = os.path.join(dirpath, f)
                if not os.path.islink(p):
                    yield p
                    n += 1
                    if n >= limit:
                        return


def _rename_in_other_files(plan, path, project_dir, old, new_name, open_texts):
    """Files in the project that import `old` from this file."""
    mod = _module_name_of(path, project_dir)
    if not mod:
        return
    real = os.path.realpath(project_dir)
    if real in (os.path.realpath(os.path.expanduser("~")), os.path.abspath(os.sep)):
        return                 # the whole home folder isn't a project: only this file
    plan.sources = {}
    short = mod.split(".")[-1]
    me = os.path.realpath(path)
    for other in project_py_files(project_dir):
        if os.path.realpath(other) == me:
            continue
        src = open_texts.get(os.path.realpath(other))
        if src is None:
            src = read_source(other)
        if src is None or old not in src or short not in src:
            continue
        try:
            tree = ast.parse(src)
        except SyntaxError:
            continue
        info = ModuleInfo(tree, other)
        here = os.path.dirname(other)
        uses_alias = set()       # `import mod as m` -> m.old
        direct = False           # `from mod import old` (no `as`): old used directly
        import_names = []        # (line, col) of `old` in `from mod import old`
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom):
                target = module_file(node.module or "", node.level, here, project_dir)
                if target and os.path.realpath(target) == me:
                    for a in node.names:
                        if a.name == old:
                            import_names.append(node.lineno)
                            if not a.asname:
                                direct = True
            elif isinstance(node, ast.Import):
                for a in node.names:
                    target = module_file(a.name, 0, here, project_dir)
                    if target and os.path.realpath(target) == me:
                        uses_alias.add(a.asname or a.name)
        if not (direct or import_names or uses_alias):
            continue
        plan.sources[other] = src
        toks = name_tokens(src)
        if toks is None:
            continue
        for t in toks:
            if t["text"] != old:
                continue
            if t["line"] in import_names and not t["attr"]:
                plan.add(other, t["line"], t["col"])
            elif t["attr"] and t["base"] is not None and any(
                    a.endswith(t["base"]) for a in uses_alias):
                plan.add(other, t["line"], t["col"])
            elif direct and not t["attr"] and not t["kwarg"]:
                f = _innermost_function(info, t["line"])
                if f is None or not _binds(f, old):
                    plan.add(other, t["line"], t["col"])


if __name__ == "__main__":
    _helper_main(sys.argv[1:])
