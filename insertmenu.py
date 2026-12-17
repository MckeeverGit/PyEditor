"""The Insert menu: common pieces of code, ready to fill in.

It's in the menu bar (Insert), on the right-click menu in the editor, and on Ctrl+I (which
opens it at the cursor). Choosing an item writes it at the cursor with placeholders: type
over the highlighted part, press Tab to go to the next one. In Python files you get the
list below; in other languages, that language's snippets.
"""
import tkinter as tk

# (group, [(label, snippet body)]). Bodies use the snippet syntax: ${1:placeholder},
# $0 = where the cursor ends, \t = one indent.
PYTHON = [
    ("Output and Input", [
        ("print(…)", 'print(${1:"Hello"})$0'),
        ("print with an f-string", 'print(f"${1:Hello, {name\\}}")$0'),
        ("input(…) into a variable", '${1:name} = input("${2:What is your name? }")$0'),
        ("Number from input", '${1:age} = int(input("${2:How old are you? }"))$0'),
    ]),
    ("Functions", [
        ("Function", "def ${1:name}(${2}):\n\t${0:pass}"),
        ("Function that returns a value", "def ${1:name}(${2:value}):\n\t${3:result = value}"
                                          "\n\treturn ${0:result}"),
        ("Function with a docstring", 'def ${1:name}(${2}):\n\t"""${3:What it does.}"""\n'
                                      "\t${0:pass}"),
        ("lambda", "lambda ${1:x}: ${0:x * 2}"),
        ("return", "return ${0:result}"),
    ]),
    ("Decisions", [
        ("if", "if ${1:condition}:\n\t${0:pass}"),
        ("if / else", "if ${1:condition}:\n\t${2:pass}\nelse:\n\t${0:pass}"),
        ("if / elif / else", "if ${1:condition}:\n\t${2:pass}\nelif ${3:other}:\n\t${4:pass}"
                             "\nelse:\n\t${0:pass}"),
        ("match / case", "match ${1:value}:\n\tcase ${2:1}:\n\t\t${3:pass}\n\tcase _:\n"
                         "\t\t${0:pass}"),
    ]),
    ("Loops", [
        ("for each item in a list", "for ${1:item} in ${2:items}:\n\t${0:print(item)}"),
        ("for a number of times (range)", "for ${1:i} in range(${2:10}):\n\t${0:print(i)}"),
        ("for with index (enumerate)", "for ${1:i}, ${2:item} in enumerate(${3:items}):\n"
                                       "\t${0:print(i, item)}"),
        ("for key, value in a dictionary", "for ${1:key}, ${2:value} in ${3:data}.items():\n"
                                           "\t${0:print(key, value)}"),
        ("while", "while ${1:condition}:\n\t${0:pass}"),
        ("break", "break"),
        ("continue", "continue"),
    ]),
    ("Data", [
        ("Variable", "${1:name} = ${0:value}"),
        ("List", "${1:items} = [${0:1, 2, 3}]"),
        ("Dictionary", '${1:data} = {${2:"key"}: ${0:"value"}\\}'),
        ("Tuple", "${1:point} = (${0:0, 0})"),
        ("Set", "${1:seen} = {${0:1, 2, 3}\\}"),
        ("List comprehension", "[${1:x * 2} for ${2:x} in ${0:items}]"),
        ("Add to a list (append)", "${1:items}.append(${0:item})"),
    ]),
    ("Classes", [
        ("Class", "class ${1:Name}:\n\tdef __init__(self${2:, value}):\n"
                  "\t\t${3:self.value = value}\n$0"),
        ("Method", "def ${1:name}(self${2}):\n\t${0:pass}"),
        ("__str__ (how print shows it)", 'def __str__(self):\n\treturn f"${0:{self.value\\}}"'),
        ("Dataclass", "from dataclasses import dataclass\n\n\n@dataclass\nclass ${1:Point}:\n"
                      "\t${2:x}: ${3:int} = ${4:0}\n$0"),
    ]),
    ("Errors", [
        ("try / except", "try:\n\t${1:pass}\nexcept ${2:ValueError}:\n"
                         "\t${0:print(\"That didn't work.\")}"),
        ("try / except / finally", "try:\n\t${1:pass}\nexcept ${2:Exception} as error:\n"
                                   "\t${3:print(error)}\nfinally:\n\t${0:pass}"),
        ("raise an error", 'raise ${1:ValueError}("${0:Something went wrong}")'),
        ("assert", 'assert ${1:condition}, "${0:message}"'),
    ]),
    ("Files", [
        ("Read a file", 'with open("${1:file.txt}", encoding="utf-8") as f:\n'
                        "\t${2:text} = f.read()\n$0"),
        ("Read a file line by line", 'with open("${1:file.txt}", encoding="utf-8") as f:\n'
                                     "\tfor line in f:\n\t\t${0:print(line.strip())}"),
        ("Write a file", 'with open("${1:file.txt}", "w", encoding="utf-8") as f:\n'
                         '\tf.write(${0:"Hello\\\\n"})'),
    ]),
    ("Program", [
        ("import", "import ${0:math}"),
        ("from … import …", "from ${1:math} import ${0:sqrt}"),
        ("main() and if __name__ == \"__main__\"",
         'def main():\n\t${0:pass}\n\n\nif __name__ == "__main__":\n\tmain()'),
        ("Comment", "# ${0:note}"),
        ("Docstring", '"""${0:What this does.}"""'),
    ]),
]


def fill(menu, app):
    """Build an Insert menu for the current file's language. It's built once per language
    and reused: new menu windows are slow to appear on some desktops (Wayland)."""
    doc = app.doc
    lang = doc.lang if doc else "python"
    if doc:
        try:
            lang = app.snippets.lang_at(app.text, doc.lang)
        except Exception:        # noqa: BLE001
            pass
    if getattr(menu, "_insert_lang", None) == lang:
        return
    menu._insert_lang = lang
    try:
        menu.delete(0, "end")
    except tk.TclError:          # an empty menu, on Python 3.10/3.11
        pass
    for child in list(menu.winfo_children()):     # the old submenus
        child.destroy()
    if lang == "python":
        for group, items in PYTHON:
            sub = tk.Menu(menu, tearoff=0)
            for label, body in items:
                sub.add_command(label=label, command=lambda b=body: insert(app, b))
            menu.add_cascade(label=group, menu=sub)
    else:
        snips = sorted((k, d, b) for k, (d, b) in app.snippets.all_for(lang).items()
                       if b is not None)
        if not snips:
            menu.add_command(label="(nothing to insert for this kind of file)",
                             state="disabled")
        for k, d, b in snips[:40]:
            menu.add_command(label=f"{d}   ({k})", command=lambda b=b: insert(app, b))
    menu.add_separator()
    menu.add_command(label="Search Snippets…", accelerator="Ctrl+Space",
                     command=app.snippet_picker)
    try:
        app.style_menu(menu)
    except Exception:            # noqa: BLE001  (themes still apply on the next change)
        pass


def insert(app, body):
    """Write a piece of code at the cursor (over the selection, if any)."""
    if not app.doc:
        return
    t = app.text
    t.focus_set()
    if t.tag_ranges("sel"):
        t.delete("sel.first", "sel.last")
    # starting on a line that already has code: begin a new line below it
    if body.count("\n") and t.get("insert linestart", "insert lineend").strip() and \
            t.get("insert", "insert lineend").strip() == "":
        indent = t.get("insert linestart", "insert lineend")
        indent = indent[:len(indent) - len(indent.lstrip())]
        t.insert("insert", "\n" + indent)
    app.snippets.insert(t, body, path=app.doc.path)
    app.after_cursor_move()


def popup_at_cursor(app, menu):
    """Ctrl+I: open the Insert menu just below the cursor."""
    if not app.doc:
        return
    fill(menu, app)
    t = app.text
    box = t.bbox("insert") or (0, 0, 0, 0)
    x = t.winfo_rootx() + box[0]
    y = t.winfo_rooty() + box[1] + box[3]
    app.popup_menu(menu, x, y, 0)
