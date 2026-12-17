"""Code snippets for PyEditor.

Type a short word (like `for` or `html`) and press Tab: the word becomes a block of code
with blanks to fill in. The first blank is selected, so just type. Press Tab to jump to the
next blank and Shift+Tab to go back. Escape (or Tab after the last blank) finishes.

Snippets use the same format as VS Code's, so snippets written for VS Code work here:
  $1, $2 ...        blanks, visited in order; $0 is where the cursor ends up
  ${1:text}         a blank with text already filled in (selected, so typing replaces it)
  $CURRENT_YEAR     variables, see VARIABLES below
  \\t in a body     one indent level (4 spaces); new lines keep the current indentation

Your own snippets go in ~/.config/pyeditor/snippets/<language>.json (Edit > My Snippets),
for example python.json, and override built-in ones with the same prefix.
"""
import json
import os
import re
import time

INDENT = "    "

# --------------------------------------------------------------------------- library
# prefix: (description, body). In bodies, \t means one indent level.
PYTHON = {
    "main": ("main() and the if __name__ check",
             'def main():\n\t${1:pass}\n\n\nif __name__ == "__main__":\n\tmain()\n'),
    "def": ("function", "def ${1:name}(${2}):\n\t${0:pass}"),
    "defd": ("function with a docstring",
             'def ${1:name}(${2}):\n\t"""${3:What this function does.}"""\n\t${0:pass}'),
    "defr": ("function that returns a value",
             "def ${1:name}(${2:value}):\n\t${3:result = value}\n\treturn ${4:result}"),
    "if": ("if", "if ${1:condition}:\n\t${0:pass}"),
    "ife": ("if / else", "if ${1:condition}:\n\t${2:pass}\nelse:\n\t${0:pass}"),
    "ifel": ("if / elif / else",
             "if ${1:condition}:\n\t${2:pass}\nelif ${3:condition}:\n\t${4:pass}\n"
             "else:\n\t${0:pass}"),
    "elif": ("elif", "elif ${1:condition}:\n\t${0:pass}"),
    "else": ("else", "else:\n\t${0:pass}"),
    "for": ("for loop over a list", "for ${1:item} in ${2:items}:\n\t${0:print(item)}"),
    "forr": ("for loop over numbers (range)",
             "for ${1:i} in range(${2:10}):\n\t${0:print(i)}"),
    "fore": ("for loop with position numbers (enumerate)",
             "for ${1:i}, ${2:item} in enumerate(${3:items}, start=${4:1}):\n"
             "\t${0:print(i, item)}"),
    "ford": ("for loop over a dictionary",
             "for ${1:key}, ${2:value} in ${3:data}.items():\n\t${0:print(key, value)}"),
    "while": ("while loop", "while ${1:condition}:\n\t${0:pass}"),
    "whilet": ("menu loop: repeat until the user quits",
               'while True:\n\tchoice = input("${1:Choose an option (q to quit): }")'
               '\n\tif choice == "${2:q}":\n\t\tbreak\n\t$0'),
    "try": ("try / except",
            "try:\n\t${1:pass}\nexcept ${2:ValueError}:\n\t${0:print(\"That didn't work.\")}"),
    "tryf": ("try / except / finally",
             "try:\n\t${1:pass}\nexcept ${2:Exception} as error:\n\t${3:print(error)}\n"
             "finally:\n\t${0:pass}"),
    "with": ("open a file safely",
             'with open("${1:notes.txt}", "${2:r}", encoding="utf-8") as ${3:f}:\n'
             "\t${0:text = f.read()}"),
    "readl": ("read a file line by line",
              'with open("${1:notes.txt}", encoding="utf-8") as f:\n'
              "\tfor line in f:\n\t\t${0:print(line.strip())}"),
    "jload": ("load data from a JSON file",
              'with open("${1:data.json}", encoding="utf-8") as f:\n\t${2:data} = json.load(f)'),
    "jsave": ("save data to a JSON file",
              'with open("${1:data.json}", "w", encoding="utf-8") as f:\n'
              "\tjson.dump(${2:data}, f, indent=4)"),
    "class": ("class",
              "class ${1:Name}:\n\tdef __init__(self, ${2:value}):\n\t\t${3:self.value = value}"
              "\n\n\tdef ${4:describe}(self):\n\t\t${0:return self.value}"),
    "init": ("__init__ method", "def __init__(self, ${1:value}):\n\t${0:self.value = value}"),
    "meth": ("method (function inside a class)", "def ${1:name}(self${2}):\n\t${0:pass}"),
    "str": ("__str__: how print() shows an object",
            'def __str__(self):\n\treturn f"${0:{self.value\\}}"'),
    "inp": ("ask for text", '${1:name} = input("${2:What is your name? }")'),
    "inpi": ("ask for a whole number", '${1:age} = int(input("${2:How old are you? }"))'),
    "inpf": ("ask for a decimal number", '${1:price} = float(input("${2:Price? }"))'),
    "pf": ("print an f-string", 'print(f"${1:Hello, {name\\}}")'),
    "lc": ("list comprehension", "[${1:x * 2} for ${2:x} in ${3:items}]"),
    "dc": ("dictionary comprehension", "{${1:k}: ${2:v} for ${3:k}, ${4:v} in ${5:data}.items()}"),
    "lam": ("lambda (tiny function)", "lambda ${1:x}: ${0:x * 2}"),
    "imp": ("import", "import ${0:random}"),
    "from": ("from ... import", "from ${1:random} import ${0:randint}"),
    "rand": ("random whole number", "${1:number} = random.randint(${2:1}, ${3:100})"),
    "todo": ("TODO comment", "# TODO: ${0}"),
}

HTML = {
    "html": ("full web page",
             '<!DOCTYPE html>\n<html lang="${1:en}">\n<head>\n\t<meta charset="UTF-8">\n'
             '\t<meta name="viewport" content="width=device-width, initial-scale=1.0">\n'
             '\t<title>${2:My Page}</title>\n\t<link rel="stylesheet" href="${3:style.css}">\n'
             "</head>\n<body>\n\t$0\n\t<script src=\"${4:script.js}\"></script>\n"
             "</body>\n</html>\n"),
    "!": ("full web page (same as html)", None),   # filled in below
    "link": ("link a CSS file", '<link rel="stylesheet" href="${0:style.css}">'),
    "script": ("link a JavaScript file", '<script src="${0:script.js}"></script>'),
    "style": ("<style> block", "<style>\n\t$0\n</style>"),
    "meta": ("mobile-friendly viewport tag",
             '<meta name="viewport" content="width=device-width, initial-scale=1.0">'),
    "div": ("<div> with a class", '<div class="${1:box}">\n\t$0\n</div>'),
    "section": ("<section> with a heading",
                '<section id="${1:about}">\n\t<h2>${2:Heading}</h2>\n\t$0\n</section>'),
    "header": ("<header>", "<header>\n\t$0\n</header>"),
    "footer": ("<footer>", "<footer>\n\t${0:<p>&copy; $CURRENT_YEAR</p>}\n</footer>"),
    "nav": ("navigation bar with links",
            '<nav>\n\t<ul>\n\t\t<li><a href="${1:index.html}">${2:Home}</a></li>\n'
            '\t\t<li><a href="${3:about.html}">${4:About}</a></li>\n\t</ul>\n</nav>'),
    "h1": ("main heading", "<h1>${0:Title}</h1>"),
    "h2": ("heading", "<h2>${0:Heading}</h2>"),
    "p": ("paragraph", "<p>${0}</p>"),
    "a": ("link", '<a href="${1:https://}">${0:link text}</a>'),
    "img": ("image", '<img src="${1:image.png}" alt="${0:describe the picture}">'),
    "ul": ("bulleted list", "<ul>\n\t<li>${1}</li>\n\t<li>${2}</li>\n\t<li>${0}</li>\n</ul>"),
    "ol": ("numbered list", "<ol>\n\t<li>${1}</li>\n\t<li>${2}</li>\n\t<li>${0}</li>\n</ol>"),
    "li": ("list item", "<li>${0}</li>"),
    "table": ("table with a header row",
              "<table>\n\t<tr>\n\t\t<th>${1:Name}</th>\n\t\t<th>${2:Score}</th>\n\t</tr>\n"
              "\t<tr>\n\t\t<td>${3}</td>\n\t\t<td>${0}</td>\n\t</tr>\n</table>"),
    "form": ("form with a text box and a button",
             '<form action="${1:#}">\n\t<label>${2:Name}\n'
             '\t\t<input type="${3:text}" name="${4:name}">\n\t</label>\n'
             '\t<button type="submit">${0:Send}</button>\n</form>'),
    "input": ("input box", '<input type="${1:text}" name="${2:name}" placeholder="${0}">'),
    "button": ("button", '<button type="button" id="${1:my-button}">${0:Click me}</button>'),
    "btn": ("button (same as button)", None),
    "label": ("label with an input",
              '<label>${1:Email}\n\t<input type="${2:email}" name="${0:email}">\n</label>'),
    "select": ("drop-down list",
               '<select name="${1:choice}">\n\t<option value="${2:a}">${3:Option A}</option>\n'
               '\t<option value="${4:b}">${0:Option B}</option>\n</select>'),
    "textarea": ("big text box", '<textarea name="${1:message}" rows="${2:5}">${0}</textarea>'),
    "video": ("video", '<video src="${1:movie.mp4}" controls>${0}</video>'),
    "comment": ("comment", "<!-- ${0} -->"),
    "br": ("line break", "<br>"),
}
HTML["!"] = (HTML["!"][0], HTML["html"][1])
HTML["btn"] = (HTML["btn"][0], HTML["button"][1])

CSS = {
    "rule": ("selector and its rules", "${1:.class} {\n\t$0\n}"),
    "reset": ("simple reset for new pages",
              "*,\n*::before,\n*::after {\n\tbox-sizing: border-box;\n}\n\nbody {\n"
              "\tmargin: 0;\n\tfont-family: ${1:system-ui, sans-serif};\n"
              "\tline-height: 1.5;\n}\n$0"),
    "root": ("color variables",
             ":root {\n\t--${1:main-color}: ${2:#3366ff};\n\t--${3:text-color}: ${4:#222222};\n}"),
    "var": ("use a variable", "var(--${0:main-color})"),
    "flex": ("flexbox row",
             "display: flex;\njustify-content: ${1:space-between};\nalign-items: ${2:center};\n"
             "gap: ${0:1rem};"),
    "flexc": ("flexbox column", "display: flex;\nflex-direction: column;\ngap: ${0:1rem};"),
    "center": ("center things inside", "display: flex;\njustify-content: center;\n"
               "align-items: center;"),
    "grid": ("grid of equal columns",
             "display: grid;\ngrid-template-columns: repeat(${1:3}, 1fr);\ngap: ${0:1rem};"),
    "gridauto": ("grid that fits as many as it can",
                 "display: grid;\ngrid-template-columns: repeat(auto-fit, minmax(${1:200px}, 1fr));"
                 "\ngap: ${0:1rem};"),
    "media": ("rules for small screens", "@media (max-width: ${1:600px}) {\n\t$0\n}"),
    "hover": ("hover effect", "${1:a}:hover {\n\t$0\n}"),
    "font": ("font family", "font-family: ${0:system-ui, sans-serif};"),
    "fs": ("font size", "font-size: ${0:1rem};"),
    "fw": ("font weight", "font-weight: ${0:bold};"),
    "color": ("text color", "color: ${0:#222222};"),
    "bg": ("background color", "background-color: ${0:#ffffff};"),
    "bgi": ("background image",
            'background-image: url("${1:image.jpg}");\nbackground-size: ${2:cover};\n'
            "background-position: ${0:center};"),
    "m": ("margin", "margin: ${1:0} ${0:auto};"),
    "p": ("padding", "padding: ${1:1rem} ${0:2rem};"),
    "border": ("border", "border: ${1:1px} ${2:solid} ${0:#cccccc};"),
    "radius": ("rounded corners", "border-radius: ${0:8px};"),
    "shadow": ("drop shadow", "box-shadow: 0 ${1:2px} ${2:8px} rgba(0, 0, 0, ${0:0.15});"),
    "trans": ("smooth change (transition)", "transition: ${1:all} ${2:0.2s} ease;"),
    "w": ("width", "width: ${0:100%};"),
    "maxw": ("max width, centered", "max-width: ${1:960px};\nmargin: 0 auto;"),
    "pos": ("position", "position: ${1:relative};\ntop: ${2:0};\nleft: ${0:0};"),
    "import": ("import another CSS file or a font", '@import url("${0}");'),
    "keyframes": ("animation",
                  "@keyframes ${1:fade-in} {\n\tfrom {\n\t\t${2:opacity: 0;}\n\t}\n"
                  "\tto {\n\t\t${3:opacity: 1;}\n\t}\n}\n$0"),
    "anim": ("use an animation", "animation: ${1:fade-in} ${2:0.5s} ${0:ease-out};"),
}

JAVASCRIPT = {
    "log": ("console.log", "console.log(${0});"),
    "fn": ("function", "function ${1:name}(${2}) {\n\t$0\n}"),
    "arrow": ("arrow function", "const ${1:name} = (${2}) => {\n\t$0\n};"),
    "if": ("if", "if (${1:condition}) {\n\t$0\n}"),
    "ife": ("if / else", "if (${1:condition}) {\n\t$2\n} else {\n\t$0\n}"),
    "for": ("for loop with a counter",
            "for (let i = 0; i < ${1:items}.length; i++) {\n\t${0:console.log(i);}\n}"),
    "forof": ("for loop over a list", "for (const ${1:item} of ${2:items}) {\n\t$0\n}"),
    "forin": ("for loop over an object's keys", "for (const ${1:key} in ${2:object}) {\n\t$0\n}"),
    "each": ("forEach", "${1:items}.forEach((${2:item}) => {\n\t$0\n});"),
    "while": ("while loop", "while (${1:condition}) {\n\t$0\n}"),
    "switch": ("switch",
               "switch (${1:value}) {\n\tcase ${2:1}:\n\t\t$3\n\t\tbreak;\n\tdefault:\n\t\t$0\n}"),
    "try": ("try / catch", "try {\n\t$1\n} catch (error) {\n\t${0:console.error(error);}\n}"),
    "const": ("constant", "const ${1:name} = ${0:value};"),
    "let": ("variable", "let ${1:name} = ${0:value};"),
    "obj": ("object", "const ${1:person} = {\n\t${2:name}: ${3:\"Ada\"},\n\t$0\n};"),
    "class": ("class",
              "class ${1:Name} {\n\tconstructor(${2:value}) {\n\t\t${3:this.value = value;}\n\t}"
              "\n\n\t${4:describe}() {\n\t\t${0:return this.value;}\n\t}\n}"),
    "qs": ("find one element on the page",
           'const ${1:element} = document.querySelector("${0:#id}");'),
    "qsa": ("find all matching elements",
            'const ${1:elements} = document.querySelectorAll("${0:.class}");'),
    "on": ("react to a click (or another event)",
           '${1:button}.addEventListener("${2:click}", (event) => {\n\t$0\n});'),
    "ready": ("run code once the page has loaded",
              'document.addEventListener("DOMContentLoaded", () => {\n\t$0\n});'),
    "text": ("change an element's text", "${1:element}.textContent = ${0:\"Hello!\"};"),
    "make": ("create and add an element",
             'const item = document.createElement("${1:li}");\n'
             'item.textContent = ${2:"New item"};\n${3:list}.appendChild(item);$0'),
    "fetch": ("load JSON from a URL",
              'async function ${1:loadData}() {\n\tconst response = await fetch("${2:data.json}");'
              "\n\tconst ${3:data} = await response.json();\n\t$0\n}"),
    "timeout": ("run code after a delay", "setTimeout(() => {\n\t$0\n}, ${1:1000});"),
    "interval": ("run code again and again", "setInterval(() => {\n\t$0\n}, ${1:1000});"),
    "rand": ("random whole number",
             "const ${1:number} = Math.floor(Math.random() * ${2:100}) + ${0:1};"),
    "save": ("save in the browser (localStorage)",
             'localStorage.setItem("${1:key}", JSON.stringify(${0:data}));'),
    "load": ("load from the browser (localStorage)",
             'const ${1:data} = JSON.parse(localStorage.getItem("${0:key}"));'),
    "imp": ("import", 'import ${1:name} from "${0:./module.js}";'),
    "todo": ("TODO comment", "// TODO: ${0}"),
}

JSON = {
    "kv": ("key and text value", '"${1:key}": "${0:value}"'),
    "kn": ("key and number", '"${1:key}": ${0:0}'),
    "kb": ("key and true/false", '"${1:key}": ${0:true}'),
    "obj": ("key and object", '"${1:key}": {\n\t$0\n}'),
    "arr": ("key and list", '"${1:key}": [\n\t$0\n]'),
}

TEXT = {   # .txt and .md files, like your learning notes
    "today": ("today's date", "$CURRENT_MONTH_NAME $CURRENT_DATE, $CURRENT_YEAR"),
    "entry": ("dated notes entry", "## $CURRENT_MONTH_NAME $CURRENT_DATE, $CURRENT_YEAR\n- $0"),
    "h1": ("title", "# ${0:Title}"),
    "h2": ("heading", "## ${0:Heading}"),
    "h3": ("small heading", "### ${0:Heading}"),
    "link": ("link", "[${1:text}](${0:https://})"),
    "img": ("image", "![${1:description}](${0:image.png})"),
    "code": ("code block", "```${1:python}\n$0\n```"),
    "todo": ("checkbox", "- [ ] ${0}"),
    "done": ("ticked checkbox", "- [x] ${0}"),
    "table": ("table", "| ${1:Column} | ${2:Column} |\n| --- | --- |\n| ${3} | ${0} |"),
    "b": ("bold", "**${0}**"),
}

BUILTIN = {"python": PYTHON, "html": HTML, "css": CSS, "javascript": JAVASCRIPT,
           "json": JSON, "markdown": TEXT, "text": TEXT}
LANGS = list(BUILTIN)

USER_TEMPLATE = """{
  // Your own snippets for %(name)s. Type the prefix, then press Tab.
  // Same format as VS Code snippets. Lines starting with // are ignored.
  // $1, $2 ... are blanks (Tab moves between them); ${1:text} has text filled in;
  // $0 is where the cursor ends up. Save this file and they work straight away.
  //
  // "My hello": {
  //   "prefix": "hello",
  //   "body": ["%(example)s"],
  //   "description": "says hello"
  // }
}
"""
EXAMPLES = {"python": 'print(\\"Hello, ${1:world}!\\")', "javascript":
            'console.log(\\"Hello, ${1:world}!\\");', "html": "<p>Hello, ${1:world}!</p>",
            "css": "color: ${1:hotpink};", "json": '\\"${1:greeting}\\": \\"hello\\"',
            "markdown": "Hello, **${1:world}**!", "text": "Hello, ${1:world}!"}

MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August",
          "September", "October", "November", "December"]


def variables(path=None):
    now = time.localtime()
    return {
        "CURRENT_YEAR": str(now.tm_year), "CURRENT_YEAR_SHORT": str(now.tm_year)[2:],
        "CURRENT_MONTH": f"{now.tm_mon:02d}", "CURRENT_MONTH_NAME": MONTHS[now.tm_mon - 1],
        "CURRENT_MONTH_NAME_SHORT": MONTHS[now.tm_mon - 1][:3],
        "CURRENT_DATE": str(now.tm_mday), "CURRENT_HOUR": f"{now.tm_hour:02d}",
        "CURRENT_MINUTE": f"{now.tm_min:02d}", "CURRENT_SECOND": f"{now.tm_sec:02d}",
        "TM_FILENAME": os.path.basename(path) if path else "untitled",
        "TM_FILENAME_BASE": os.path.splitext(os.path.basename(path))[0] if path else "untitled",
        "TM_DIRECTORY": os.path.dirname(path) if path else "",
    }


# --------------------------------------------------------------------------- parsing
_TOKEN = re.compile(r"\\([\\$}])|\$(\d+)|\$\{(\d+)(?::|\})|\$\{([A-Z_]+)(?::([^}]*))?\}"
                    r"|\$([A-Z_]+)|(\})|(\n)|(\t)")


def parse(body, indent="", vars=None):
    """Turn a snippet body into (text, stops).

    stops: {number: (start, end)} character offsets of each blank's first appearance.
    Later appearances of a number ("mirrors") get the same default text."""
    vars = vars or {}
    out, stops, stack, defaults = [], {}, [], {}
    pos = 0

    def length():
        return sum(len(s) for s in out)

    for m in _TOKEN.finditer(body):
        out.append(body[pos:m.start()])
        pos = m.end()
        esc, plain, opened, var, var_default, bare_var, close, nl, tab = m.groups()
        if esc:
            out.append(esc)
        elif plain or (opened and m.group(0).endswith("}")):
            n = int(plain or opened)
            if n in stops:          # mirror: repeat what the first one says
                out.append(defaults.get(n, ""))
            else:
                stops[n] = (length(), length())
        elif opened:
            stack.append((int(opened), length()))
        elif var or bare_var:
            name = var or bare_var
            if name in vars:
                out.append(vars[name])
            elif var_default is not None:
                out.append(var_default)
            elif bare_var:
                out.append("$" + name)   # not a variable we know: keep it as written
        elif close:
            if stack:
                n, start = stack.pop()
                text = "".join(out)[start:]
                if n not in stops:
                    stops[n] = (start, length())
                    defaults[n] = text
            else:
                out.append("}")
        elif nl:
            out.append("\n" + indent)
        elif tab:
            out.append(INDENT)
    out.append(body[pos:])
    return "".join(out), stops


def _strip_comments(src):
    return "\n".join(l for l in src.splitlines() if not l.lstrip().startswith("//"))


def load_user_file(path):
    """Read a VS Code-style snippets file: {name: {prefix, body, description}}."""
    with open(path, encoding="utf-8") as f:
        data = json.loads(_strip_comments(f.read()) or "{}")
    result = {}
    for name, sn in data.items():
        if not isinstance(sn, dict) or "body" not in sn or "prefix" not in sn:
            continue
        body = sn["body"]
        body = "\n".join(body) if isinstance(body, list) else str(body)
        prefixes = sn["prefix"] if isinstance(sn["prefix"], list) else [sn["prefix"]]
        for p in prefixes:
            result[str(p)] = (sn.get("description") or name, body)
    return result


# --------------------------------------------------------------------------- engine
class Snippets:
    """Expands snippets in PyEditor's editor and moves between their blanks."""

    WORD = re.compile(r"(?<![.\w])[!\w]+$")   # not right after a dot (obj.if)

    def __init__(self, app, user_dir):
        self.app = app
        self.user_dir = user_dir
        self.extra = {lang: {} for lang in LANGS}     # added by extensions
        self._cache = {}                              # lang -> (mtime, snippets)
        self.errors = {}

    # -- what's available
    def user_path(self, lang):
        return os.path.join(self.user_dir, lang + ".json")

    def _user(self, lang):
        path = self.user_path(lang)
        try:
            mtime = os.path.getmtime(path)
        except OSError:
            return {}
        cached = self._cache.get(lang)
        if cached and cached[0] == mtime:
            return cached[1]
        try:
            snips = load_user_file(path)
            self.errors.pop(lang, None)
        except (OSError, ValueError) as ex:
            snips = {}
            self.errors[lang] = f"{os.path.basename(path)}: {ex}"
        self._cache[lang] = (mtime, snips)
        return snips

    def all_for(self, lang):
        merged = dict(BUILTIN.get(lang, {}))
        merged.update(self.extra.get(lang, {}))
        merged.update(self._user(lang))
        return merged

    def add(self, lang, prefix, body, description=""):
        self.extra.setdefault(lang, {})[prefix] = (description or prefix, body)

    def lang_at(self, text, doc_lang):
        """The language at the cursor: HTML files contain CSS in <style> and JS in <script>."""
        if doc_lang != "html":
            return doc_lang
        before = text.get("1.0", "insert").lower()
        for tag, lang in (("script", "javascript"), ("style", "css")):
            start = before.rfind("<" + tag)
            if start > before.rfind("</" + tag) and before.find(">", start) != -1:
                return lang
        return "html"

    def match(self, text, doc_lang):
        """(prefix, description, body) for the word just before the cursor, or None."""
        if text.tag_ranges("sel"):
            return None
        before = text.get("insert linestart", "insert")
        m = self.WORD.search(before)
        if not m:
            return None
        word = m.group(0)
        snips = self.all_for(self.lang_at(text, doc_lang))
        if word in snips and snips[word][1] is not None:
            return word, snips[word][0], snips[word][1]
        return None

    # -- inserting
    def insert(self, text, body, replace_chars=0, path=None):
        """Insert a snippet at the cursor (replacing the `replace_chars` before it)."""
        session = getattr(text, "_snippet", None)
        if session:
            self.finish(text)
        line_start = text.get("insert linestart", "insert")
        indent = re.match(r"[ \t]*", line_start).group(0)
        snippet_text, stops = parse(body, indent, variables(path))
        # one Undo step for the whole expansion (Tk would otherwise split delete/insert)
        auto = text.cget("autoseparators")
        text.configure(autoseparators=False)
        try:
            text.edit_separator()
            if replace_chars:
                text.delete(f"insert-{replace_chars}c", "insert")
            start = text.index("insert")
            text.insert("insert", snippet_text)
            end = text.index("insert")
            text.edit_separator()
        finally:
            text.configure(autoseparators=auto)
        order = sorted(n for n in stops if n > 0)
        if not order and 0 not in stops:
            return    # nothing to fill in: the cursor is already at the end
        marks = []
        for n in order + ([0] if 0 in stops else []):
            s, e = stops[n]
            ms, me = f"snip_s{n}", f"snip_e{n}"
            text.mark_set(ms, f"{start}+{s}c")
            text.mark_gravity(ms, "left")
            text.mark_set(me, f"{start}+{e}c")
            text.mark_gravity(me, "right")
            marks.append((n, ms, me))
        text.mark_set("snip_end", end)
        text.mark_gravity("snip_end", "right")
        text.mark_set("snip_begin", start)
        text.mark_gravity("snip_begin", "left")
        text._snippet = {"marks": marks, "i": -1}
        text.tag_configure("snippet_blank", underline=True)
        for n, ms, me in marks:
            if n:
                text.tag_add("snippet_blank", ms, me)
        self.jump(text, 1)

    def active(self, text):
        session = getattr(text, "_snippet", None)
        if not session:
            return False
        # still inside the snippet?
        if (text.compare("insert", "<", "snip_begin")
                or text.compare("insert", ">", "snip_end")):
            self.finish(text)
            return False
        return True

    def jump(self, text, step):
        """Go to the next (step=1) or previous (step=-1) blank. Returns False when done."""
        session = text._snippet
        i = session["i"] + step
        marks = session["marks"]
        if i < 0:
            i = 0
        if i >= len(marks):      # past the last blank: go to the end of the snippet
            text.tag_remove("sel", "1.0", "end")
            text.mark_set("insert", "snip_end")
            self.finish(text)
            return False
        session["i"] = i
        n, ms, me = marks[i]
        text.tag_remove("sel", "1.0", "end")
        if text.compare(ms, "<", me):
            text.tag_add("sel", ms, me)
        text.mark_set("insert", me)
        text.see("insert")
        if n == 0:               # $0 is the final stop
            self.finish(text)
        return True

    def finish(self, text):
        session = getattr(text, "_snippet", None)
        if not session:
            return
        text.tag_remove("snippet_blank", "1.0", "end")
        for n, ms, me in session["marks"]:
            text.mark_unset(ms, me)
        text.mark_unset("snip_end", "snip_begin")
        text._snippet = None

    # -- the Tab key
    def on_tab(self, text, doc_lang, path=None):
        """Handle Tab. Returns True if a snippet used it."""
        if self.active(text):
            self.jump(text, 1)
            return True
        if not self.app.config.get("snippets_tab", True):
            return False
        found = self.match(text, doc_lang)
        if not found:
            return False
        prefix, _desc, body = found
        self.insert(text, body, replace_chars=len(prefix), path=path)
        return True

    def on_shift_tab(self, text):
        if self.active(text):
            self.jump(text, -1)
            return True
        return False
