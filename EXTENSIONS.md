# Writing PyEditor Extensions

An extension is one Python file in your extensions folder:

    ~/.config/pyeditor/extensions/
    (snap install: ~/snap/pyeditor/current/.config/pyeditor/extensions/)

PyEditor loads every `.py` file there when it starts (files starting with `_` are skipped).
Each file needs a `setup(editor)` function. PyEditor calls it and hands you `editor`,
which is how your extension talks to the app.

**Fastest start:** Extensions > New Extension… writes a working example and opens it.
After you change an extension, save it and choose **Extensions > Reload Extensions**.

> Extensions are ordinary Python code running inside PyEditor, so they can do anything
> a Python program can. Only install extensions you wrote yourself or trust.


> **Safety:** an extension is a Python program with the same access as you: your files,
> your network and even your Claude sign-in. PyEditor asks before running a new extension
> and again whenever its file changes. Only install extensions you wrote yourself or got
> from someone you trust, and read them first.

## A complete example

```python
def setup(editor):
    def shout():
        editor.replace_selection(editor.get_selection().upper())

    editor.add_menu_item("UPPERCASE Selection", shout, shortcut="Ctrl+Shift+U")
```

That adds **Extensions > (your extension) > UPPERCASE Selection**, with the shortcut Ctrl+Shift+U.

## Everything `editor` can do

### The document
| Call | What it does |
|---|---|
| `editor.get_text()` | Returns all of the code in the current tab as a string |
| `editor.set_text(s)` | Replaces all of the code (can be undone with Ctrl+Z) |
| `editor.get_selection()` | Returns the highlighted text (`""` if nothing is highlighted) |
| `editor.replace_selection(s)` | Replaces the highlighted text, or types `s` at the cursor if nothing is highlighted |
| `editor.insert(s)` | Types `s` at the cursor |
| `editor.current_line()` | Returns the text of the cursor's line |
| `editor.cursor()` | Returns `(line, column)`, both starting at 1 |
| `editor.set_cursor(line, column=1)` | Moves the cursor |
| `editor.language` | The current tab's language: `"python"`, `"html"`, `"css"`, `"javascript"`, `"json"`, `"markdown"` or `"text"` |
| `editor.path` | The open file's full path, or `None` if it hasn't been saved yet |

### Talking to the user
| Call | What it does |
|---|---|
| `editor.message("text")` | Pop-up message box |
| `editor.ask("Question?", default="")` | Asks for a line of text and returns it, or `None` if the user cancels |
| `editor.print(...)` | Writes to the output panel. Add `error=True` for red text |
| `editor.ask_claude("question")` | Asks Claude in the Claude panel, with the open file attached (the user must be signed in) |

### Adding to the editor
| Call | What it does |
|---|---|
| `editor.add_menu_item(label, func, shortcut=None)` | Adds an item under Extensions > *your extension* |
| `editor.add_toolbar_button(label, func)` | Adds a button to the toolbar |
| `editor.add_snippet(language, prefix, body, description)` | Adds a Tab snippet, e.g. `editor.add_snippet("python", "hi", 'print("Hi, ${1:you}!")', "says hi")`. Body uses VS Code snippet syntax: `$1`, `${1:default}`, `$0` |
| `editor.bind_key("Ctrl+Shift+K", func)` | Runs `func()` when the keys are pressed. Use `Ctrl`, `Alt`, `Shift` + a letter, or keys like `F6` |
| `editor.add_syntax_rule(regex, color, bold=False, italic=False)` | Colors every match of a regular expression (see below) |
| `editor.add_theme(name, colors, mode="dark", base=None)` | Adds a theme to the Theme menu. `colors` uses the same names as theme files (see HOW-TO-CHANGE-THEMES.txt) |
| `editor.theme` | The current theme's colors, e.g. `editor.theme["keyword"]` |

The `color` for `add_syntax_rule` can be:
- a hex code like `"#ff5555"`
- a theme color name like `"keyword"` or `"string"`, so it follows the current theme
- one color per mode: `{"light": "#c00000", "dark": "#ff6b6b"}`

### Events
`editor.on(event, func)` runs `func` when something happens:

| Event | When | `func` receives |
|---|---|---|
| `"open"` | After a file is opened | `path` |
| `"before_save"` | Just before saving. You can still change the text here | `path` |
| `"save"` | After saving | `path` |
| `"change"` | Shortly after the text changes | nothing |
| `"theme"` | After the theme changes | theme name |
| `"run"` | When the Run button or F5 starts a program | `path` |

```python
def setup(editor):
    editor.on("save", lambda path: editor.print("Saved", path))
```

### Advanced
`editor.text` is the raw tkinter `Text` widget of the current tab and `editor.root` is the main window, if you need
something the list above doesn't cover.

## When something goes wrong
If an extension has an error, PyEditor keeps running. The error and the line it happened on
appear in red in the output panel. Fix the file and choose **Reload Extensions**.

## Turning extensions off
Each extension has an **Enabled** checkbox under Extensions > *its name*. To remove one
for good, delete its file from the extensions folder.

## Examples included
- `word_count.py`: a menu item with a shortcut
- `todo_highlighter.py`: custom color-coding
- `strip_trailing_spaces.py`: an event (`before_save`)
