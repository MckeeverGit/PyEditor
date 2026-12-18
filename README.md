<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="data/pyeditor-logo.png">
    <img src="data/pyeditor-logo-light.png" alt="PyEditor" width="300">
  </picture>
</p>

# PyEditor

A simple IDE for Python, HTML, CSS, and JS.

I am not a Python programmer...yet. That said, when I started out to learn Python, I wasn't impressed 
with the IDE options currently available. Most of them are either too difficult (VS Code) or far to simple and featureless (Thonny).
While not necessarily bad in any respect, they just didn't offer the features that I felt would make a good IDE a solid choice for a
beginner like myself. So, with the help of ClaudeAI, I created PyEditor. For now, vibe-coding is the only skill I have available, but it's my hope
that in the future, as I build my skillset, I can edit or update this with my own code. 

I am also making this FOSS for the community to enjoy and build on with the hopes that they can make it better. It is distributed under the [GNU General Public License v3](LICENSE) to serve that purpose. 

<H2>Features</H2>

Color-coding, auto-closing brackets, themes, fonts, extensions, boilerplate templates and a
built-in Claude chat panel. Built on Python's standard library (tkinter); the Claude panel
adds Anthropic's `anthropic` library, which PyEditor installs for you.

## Download
Get the installer for your computer (version 0.7.3):

| Computer | Download | Then |
|---|---|---|
| Ubuntu / Debian | [pyeditor_0.7.3_all.deb](https://github.com/MckeeverGit/PyEditor/releases/download/v0.7.3/pyeditor_0.7.3_all.deb) | `sudo apt install ./pyeditor_0.7.3_all.deb` |
| Any Linux with Flatpak | [PyEditor-0.7.3.flatpak](https://github.com/MckeeverGit/PyEditor/releases/download/v0.7.3/PyEditor-0.7.3.flatpak) | `flatpak install --user PyEditor-0.7.3.flatpak` |
| Mac (macOS 11 or newer) | [PyEditor-0.7.3-mac.zip](https://github.com/MckeeverGit/PyEditor/releases/download/v0.7.3/PyEditor-0.7.3-mac.zip) | unzip, drag **PyEditor.app** to Applications |

All versions: [Releases](https://github.com/MckeeverGit/PyEditor/releases). See
[Installing on other computers](#installing-on-other-computers) for what each one needs.

## Running it
- **App menu:** search for "PyEditor" (after running `./install.sh` once)
- **Terminal:** `pyeditor` or `pyeditor somefile.py`
- To remove it from the app menu: `./uninstall.sh`

The app menu entry runs `pyeditor.py` straight from this folder, so any change you make
takes effect the next time you open it. If you move this folder, run `./install.sh` again.

## Installing on other computers
Build the installers from this folder; they land in `dist/`:

| Computer | Build it with | Install it there |
|---|---|---|
| Ubuntu / Debian | `sh packaging/build-deb.sh` | `sudo apt install ./pyeditor_0.7.3_all.deb` |
| Any Linux with Flatpak | `sh packaging/build-flatpak.sh` (first build takes several minutes) | `flatpak install --user PyEditor-0.7.3.flatpak` |
| Mac (macOS 11 or newer) | `sh packaging/build-mac.sh` | unzip, drag **PyEditor.app** to Applications |

- **.deb:** for Ubuntu 22.04 or newer and the systems built on it (Pop!_OS, Linux Mint,
  Zorin, elementary): it needs Python 3.10 or newer. apt also installs Python's Tk support
  if it's missing. Remove it with `sudo apt remove pyeditor`.
- **Flatpak:** the computer needs Flathub (`flatpak remote-add --if-not-exists flathub
  https://dl.flathub.org/repo/flathub.flatpakrepo`) so it can fetch the runtime. The GIT
  tab, the terminal and the Ubuntu file chooser use the computer's own git, shell and
  zenity, so install git there for those.
- **Mac:** the Mac needs Python from [python.org](https://www.python.org/downloads/macos/)
  (its installer includes Tk; if it's missing, PyEditor says so and opens that page). The
  app isn't signed by Apple, so the first time: right-click PyEditor.app > **Open** > Open
  (or, if macOS refuses, System Settings > Privacy & Security > **Open Anyway**). The ⌘
  key works for the shortcuts too (⌘S, ⌘O, ...), and you can open files from Finder.

Everywhere, the Claude library and Ruff download themselves the first time they're needed.

## The window
- **Explorer** (left, top): the files in your project folder. Click one to open it in a tab.
  File > Open Folder… picks the folder; **+** makes a new file, **↻** refreshes.
- **Outline** (left, bottom): the classes (◆) and functions (ƒ) in the current file. Click to jump.
- **Tabs**: one per open file. ● means unsaved changes. Middle-click or × closes a tab.
- **Minimap** (right edge): the whole file in miniature. Click or drag to scroll.
- **▶ Run** (toolbar, top-right of the tabs, or F5): saves and runs the current file.
- **Output** (bottom): what your program prints. Click a `File "...", line N` link to jump there.
- **Debugger** (bottom): mistakes found while you type (⛔ errors, ⚠ warnings). If your
  program crashes, it jumps to the line that failed and lists the stack trace. Click
  a step to see its variables on the right. The status bar shows the error and warning counts.

- **Claude** (right): chat with Claude about your code without leaving the editor. See below.

Your open tabs and project folder are remembered for next time.

## Claude panel
> **PyEditor is not made by Anthropic.** It's an independent, free project. Anthropic, the
> company that makes Claude, doesn't make, endorse or support it. PyEditor connects to Claude
> with *your own* Claude Console account, the same way any other app would.

Click **Sign in with Claude** in the panel on the right (View > Claude Panel, or Ctrl+L).
Your browser opens; approve the sign-in and you're ready. Don't want Claude? Click **×** (or
"Not now") to hide the panel; it stays hidden, and PyEditor doesn't connect to Claude
while it's hidden. The first time, PyEditor sets
itself up automatically (about a minute).

- Claude sees the file you have open (with line numbers), your selection, the Debugger's
  problems and your last run's output, so you can just ask "why doesn't this work?".
  Turn that off under ⚙ > Show Claude my open file.
- **Explain selection**, **Why the error?** and **Review my code** are one-click questions.
  **Ask Claude** on the Output/Debugger bar does the same for the current error.
- Every code block in a reply has **Insert** (puts it at your cursor, replacing any
  selection; Ctrl+Z undoes it) and **Copy**.
- ⚙ picks the model: Opus (smartest), Sonnet (about half the price) or Haiku (cheapest).
  The bottom of the panel shows roughly what this session and this month have cost;
  ⚙ > Spending Estimates… lists each month and the total since you started.
- **Saved chats:** every conversation is saved as you go, and your last chat is back the
  next time you open PyEditor. **☰** (or ⚙ > Past Chats) reopens older ones; **＋** starts
  a new one. The newest 50 are kept in `~/.local/share/pyeditor/chats/`, readable only by
  your user account. ⚙ > Delete This Chat removes one.
- **Learning notes:** Claude reads `~/.config/pyeditor/claude-notes.md` at the start of
  every chat, so it knows what you've learned and what you're working on. Open it with
  ⚙ > Learning Notes… and write anything that helps, such as a summary of an earlier
  lesson. **Save to my notes** (bottom right of the panel) has Claude add a few bullet
  points about the current chat.

**Accounts and cost: Claude in PyEditor is not free.** PyEditor itself costs nothing, but
Claude isn't part of PyEditor. It's Anthropic's AI, running on Anthropic's computers.
Here's how paying for it works:

- **You pay Anthropic, not PyEditor.** Sign-in uses a **Claude Console** account
  (platform.claude.com), which you can create while signing in. You add prepaid credit to it
  (Billing in the Console), and each question uses a little of that credit. PyEditor never
  sees or gets any of that money, and it can't pay for you. With no credit, Claude can't
  answer.
- **Why every question costs something.** Each time you ask, PyEditor sends a package of text
  to Claude: your question, the whole chat so far, your learning notes, and (unless you turn it
  off) your open file and last output. Claude reads it all and writes an answer. Anthropic
  charges for the amount of text read and written. It counts this in *tokens*, small pieces of
  words: roughly 100 tokens for every 75 words.
- **What makes it cost more.** A big open file, a long chat (it's all re-sent with every
  question), long answers and the smartest model all cost more.
- **How much.** A typical question costs a few cents or less. A whole lesson costs from a
  few cents up to about a dollar, depending on the model and how long the chat gets. The
  bottom of the panel shows roughly what this session and this month have cost, and
  ⚙ > Spending Estimates… keeps a running total (an estimate: the Console's Billing page
  has the real bill).
- **Ways to spend less:**
  - Pick Sonnet or Haiku under ⚙.
  - Start a new chat (**＋**) when you change topics.
  - Turn off ⚙ > Show Claude my open file when Claude doesn't need it.
- **Subscriptions don't count.** A Claude Pro or Max subscription (the claude.ai app) is
  separate from Console credit. Anthropic doesn't let other apps use those subscriptions, so
  it can't be used here.

**Security.** Signing in uses Anthropic's own `ant` sign-in tool; PyEditor never sees your
password. If you use an API key instead (⚙ > Use an API Key…), it's stored encrypted in your
system keyring (GNOME Keyring), never in a plain file. If no keyring is available, the key is
kept only in memory and you're asked again next time.

Behind the scenes, PyEditor keeps Anthropic's Python library and the sign-in tool in
`~/.local/share/pyeditor/` (nothing system-wide changes).

## Languages
PyEditor understands **Python, HTML, CSS, JavaScript, JSON and Markdown** (picked from the file name;
change it with View > Language). For each one you get color-coding, an Outline, and the
Debugger listing mistakes as you type:

| Language | Checks while you type | Run (F5) |
|---|---|---|
| Python | full syntax check, plus Ruff's code warnings: unused variables and imports, misspelled names that would crash, and more | runs it; crashes show the line, stack and variables |
| HTML | unclosed/mismatched tags, duplicate ids, misspelled tags (`<dvi>`), links, scripts and pictures pointing at files that don't exist (with "did you mean…?"), pictures without alt text, classes no CSS on the page styles, plus the CSS/JS inside `<style>`/`<script>` | opens the page in your browser |
| CSS | unbalanced braces, missing `;`, misspelled properties (`colr:`), colors that aren't colors (`grean`, `#ggg`), `url(…)` files that don't exist | opens the site's index.html |
| JavaScript | brackets and strings; names that aren't defined (`consol.log`: "did you mean console?"), variables never used, `=` where `===` was meant, `==` instead of `===`, missing semicolons that change what the code does; full syntax check if Node.js is installed | runs it with Node.js (or opens the page if Node.js isn't installed); crashes show the line and stack in the Debugger |
| JSON | full check | — |
| Markdown (`.md`) | color for headings, **bold**, *italic*, `code`, links, lists, checkboxes and quotes; the Outline lists the headings | shows the **Markdown Preview** beside the editor (see below) |

HTML helpers: typing `<div>` adds `</div>`, Enter between tags opens a new indented line,
and typing `</` finishes the closing tag. Ctrl+/ uses each language's own comment style.

**Build a website:** File > New Website… makes a folder with `index.html`, `style.css` and
`script.js` already linked together and opens it. Press F5 to see it in your browser.

**Live preview:** Run opens web pages through a tiny web server inside PyEditor (only
your own computer can reach it). Every time you save an HTML, CSS or JS file of that
site, the browser reloads the page by itself.

**Browser errors come back to PyEditor:** while a page is open in the live preview, its
`console.log` messages and its errors show in the Output panel. An error's line is marked
in your file, and the DEBUGGER tab shows where it happened and which functions led there
(Chrome, Edge, Firefox and Safari). Files the page couldn't load are listed too.

**Node.js** (free) lets PyEditor run and fully check JavaScript. PyEditor offers to install it
the first time it starts (and from Run > Install Node.js), and `install.sh` asks too.

**Font > Choose Code Font…** lists every font installed on your computer, with a search
box, a size setting and a live preview of color-coded code. Fixed-width fonts are marked;
they keep indentation lined up, but any font works. **Font > Choose Menu & Panel Font…**
does the same for the menus, tabs, sidebar and panels. The quick-pick list under the Font
menu has your fixed-width fonts.

## Editing tools
**Find and Replace** (Ctrl+F / Ctrl+H, or Edit > Find…)
- A bar above the editor highlights every match and counts them ("3 of 12").
- Enter or F3 goes to the next match, Shift+Enter or Shift+F3 to the previous one.
- **Aa** matches case, **W** matches whole words, and **.\*** uses a regular expression
  (Python syntax). In the replacement, `\1` puts back a group.
- **Replace All** is undone with a single Ctrl+Z.

**Find in Files** (Ctrl+Shift+F)
- Searches every text file in the project folder and lists the matches in the **SEARCH**
  tab. Double-click a match, or press Enter, to open it.
- **files:** narrows the search, e.g. `*.py` or `*.html, *.css`.
- Hidden folders (`.git`, `.venv`…), `node_modules`, `__pycache__`, binary files and files
  over 2 MB are skipped.

**Code folding**
- Click **▾** beside a line number to fold the block under it into one line, and **▸** to
  open it again.
- Ctrl+Shift+[ and Ctrl+Shift+] fold and unfold the block you're in. Edit > Folding has
  Fold All and Unfold All.
- Folded lines are only hidden: saving, searching and copying still include them.

**Multiple cursors**
- **Alt+Click** adds a cursor, and **Ctrl+Shift+Up/Down** adds one on the line above or
  below.
- **Ctrl+D** selects the word at the cursor; press it again to add the next copy.
  **Ctrl+Shift+L** selects every copy.
- Typing, Backspace, Delete, Enter, Tab, paste and the arrow keys work at every cursor.
  Escape goes back to one cursor.

**Split editor** (Ctrl+\\, or View > Split Editor)
- Opens a second editor beside the first.
- Pick any open file from the top of the new side, or keep the same file to see two places
  in it at once. Both sides edit the same text.

## Python code help
These work in Python files, offline, and are in **Edit > Python Code**.

**Autocomplete**
- A list of suggestions appears as you type: after a dot (`math.`, `self.`, `name.`), or
  after the first two letters of a name.
- Suggestions come from your file, your other project files, Python's built-in names and
  the standard library. Up/Down choose, **Enter** or **Tab** inserts, **Escape** closes.
- **Ctrl+Shift+Space** shows the list any time. Turn off the automatic list with
  **Suggest While Typing**.

**Help for any name**
- Rest the mouse on a name, or press **Ctrl+K**, to see what it is, what to pass it, its help
  text and where it's defined. With Read Aloud on, Ctrl+K reads it out.

**Go to Definition**
- **F12** or **Ctrl+Click** on a name jumps to where it's defined, even in another file of
  your project. **Alt+Left** goes back to where you were.

**Rename Symbol**
- Put the cursor on a variable, function, class, parameter or attribute and press **F2**.
  It's renamed everywhere it's used. Strings, comments and other things that just happen
  to share the name are left alone.
- Files in your project that import it are changed too. You see every change first, and
  those files are changed in tabs, not saved, so you can check them.
- One Ctrl+Z undoes the rename in each file.

## Insert menu
Common pieces of code, ready to fill in: **Insert** in the menu bar, **right-click** in the
editor, or **Ctrl+I** (opens it at the cursor).
- Python: print, input, functions, if/else, loops, lists and dictionaries, classes,
  try/except, reading and writing files, imports, `main()` and more.
- Other languages list their own snippets.
- The highlighted part is a placeholder: type over it, then press **Tab** for the next one.

When you choose a function from the suggestion list, its brackets and the values it needs
are filled in the same way: `area(radius)` with `radius` ready to type over.

## Step-through debugger
Watch your Python program run one line at a time (Linux and macOS for now).

- **Breakpoints:** click beside a line number, or press **F9**. A red ● marks the line;
  the program will pause there. Breakpoints move with their line as you edit.
- Press **F5** to run: with breakpoints, the program pauses at the first one it reaches. Or
  press **F11** to pause at the very first line.
- While it's paused, a **➜** marks the line about to run, and the **DEBUGGER** tab shows:
  - where you are, and which functions called it (click one to see its variables)
  - every variable and its value; open lists, dictionaries and objects to see inside
  - an **Evaluate** box: type an expression, like `total * 2`, to work it out right there
- Then: **F10** runs the next line (Step Over), **F11** goes into a function call (Step
  Into), **Shift+F11** finishes the current function (Step Out), **F5** carries on to the
  next breakpoint, and **Shift+F5** stops.
- Stepping only goes into your own files, not into Python's or installed packages' code.
- **Pause (F8)** stops a running program at the next line of your code, even with no
  breakpoints: handy for a loop that never ends. Then step, look at the variables, or
  press F5 to let it carry on.
- Breakpoints are remembered for each file, so they're back next time you open it, and
  setting one while the program runs takes effect straight away.

## Tests, problems and commands
**TESTS tab** (Run > Run All Tests, or **Ctrl+Shift+T**)
- Runs your project's tests with pytest if it's installed, otherwise Python's built-in
  unittest (files named `test_something.py`).
- ✓ / ✗ for each test, with the reason it failed. Double-click a failed test to open the
  line that failed. **Run Failed** runs just those again; **Stop** ends a stuck run.

**PROBLEMS tab** (View > Problems in the Whole Project)
- Checks every Python file in the project, not just the open one: ✖ errors that would
  crash the program, ▲ warnings. Double-click to open the line. It checks again whenever
  you save.

**Command Palette** (**Ctrl+Shift+P**)
- Every menu command in one list: type part of its name and press Enter.

**One window**
- Opening a file from your file manager while PyEditor is open adds it as a tab in that
  window. To get a separate window anyway: `pyeditor --new-window file.py`.

**Open Recent, Auto Save and crash recovery**
- File > **Open Recent** lists your last files and folders.
- File > **Auto Save** saves files by themselves. You choose when: 1.5 seconds (the
  default), 5 seconds, 30 seconds or 2 minutes after you stop typing, or when you switch
  tabs or leave PyEditor. Untitled files wait for you to name them.
- **Save** is grayed out while the file has nothing new to save (File > Save As… still
  works), and comes back as soon as you change something.
- Even with Auto Save off, PyEditor keeps a private backup copy of unsaved work every few
  seconds. If the computer or PyEditor crashes, it offers the work back the next time it
  starts.

## Packages (adding libraries like pygame)
Packages are extra libraries other people have written, like **pygame** for games or
**requests** for the web. The free, official place they come from is
[PyPI](https://pypi.org), the Python Package Index. Open the **PACKAGES** tab (View >
Packages) to add them without typing pip commands:

- **Install**: type a name (for example `pygame`) and press Install. Before anything is
  installed, PyEditor shows what PyPI says about it (what it does, who made it, its
  licence, how long it's been around) and asks you to OK it.
- **Find Packages** lists popular, beginner-friendly packages by what they're for: games,
  websites, charts, pictures, spreadsheets, the terminal and testing. Double-click one to
  install it.
- **Search PyPI…** opens pypi.org in your browser with your words filled in. When you find
  a package, type its name in the box and press Install.
- **Remove** takes a package out again.
- **More ▾** has the rest: update a package, install a specific version, install
  everything in `requirements.txt`, and show the helper packages your packages need.
- **Forgot to install something?** If your program stops with `No module named 'pygame'`,
  PyEditor offers to install it. It knows the names that differ: `import cv2` needs
  `opencv-python`, `import PIL` needs `pillow`.

**Where packages go:** each project folder gets its own package space, a `.venv` folder
inside it (an existing `venv` folder made with `python -m venv` works too). Files that
aren't in a project share one package space. Run, the TESTS tab, the debugger, the
TERMINAL tab and code suggestions all use the same package space, so what you install is
what your program sees. PyEditor also keeps the project's `requirements.txt` up to date
(the list others use to install what your project needs: `pip install -r
requirements.txt`).

## Markdown Preview
In a Markdown (`.md`) file, press **F5** or **Ctrl+Shift+V** (or View > Markdown Preview) to
see the formatted page beside your text. It updates as you type and scrolls along with the
editor.
- **Supported:**
  - headings and paragraphs
  - **bold**, *italic*, ~~strikethrough~~ and `code`
  - code blocks, quotes, nested lists, `- [ ]` checkboxes and tables
  - `---` lines, links and PNG/GIF images
- **Links:** click one, or press Enter on it. Web links open in your browser, `#heading` links
  jump within the page, and links to other files open them in PyEditor.
- **Open in Browser** (top of the preview) shows the same page in your web browser. It
  reloads every time you save, shows web images, and works with screen readers.
- **Safe for files you download:** HTML written inside the Markdown is shown as text and
  never run. Links can only go to web pages, email addresses, headings or nearby files.

## The GIT tab
The bottom panel's **GIT** tab works with the folder you have open (File > Open Folder…):

- the branch, how many files changed, and commits waiting to be pushed or pulled
- the list of changed files (double-click one to open it)
- **Show Changes:** what changed since the last commit, line by line, in the Output panel
  (green `+` added, red `-` removed); select a file first to see just that one
- type a message and press **Enter** (or **✓ Commit All**) to commit everything
- **⇣ Pull** and **⇡ Push** to sync with GitHub
- **Start a Repository Here** for a folder that isn't a repository yet

It's careful: Push never forces (if GitHub has commits you don't, it tells you to Pull
first), and Pull only fast-forwards (if both sides changed, it stops and explains instead
of merging). It uses your normal Git setup and SSH keys. Snap users: run
`sudo snap connect pyeditor:ssh-keys` once so the snap can use your SSH key.

## The TERMINAL tab
The bottom panel's **TERMINAL** tab (or **Ctrl+`**, like VS Code) is a real shell, opened in
your project folder. Type any command and press Enter, for example:

```
git status
git add -A
git commit -m "Add the guessing game"
git push
pip install requests
python3 my_script.py
```

When the project has a package space (see Packages), `python` and `pip` in the terminal use
it, just like `source .venv/bin/activate`.

- **Ctrl+C** stops the running command (with text selected, it copies instead)
- **↑ / ↓** bring back earlier commands; **Ctrl+L** or the **Clear** button clears the screen
- password prompts hide what you type (shown as •)
- pasting several lines runs them one after another
- `exit` ends the shell; press Enter to start a new one (or Run > New Terminal)

It's a plain-text terminal: no colors, and full-screen programs (nano, vim, top) don't work.
Because it can't open a text editor, give commit messages with `-m` (git reminds you).

## The COURSE sidebar
If your learning notes (see the Claude panel) contain a course map, the sidebar shows a
**COURSE** section: each unit's lessons and projects with ✓ done, ▶ where you are and ○ to
come, plus how many you've finished. **Double-click** a lesson and Claude starts it (or
continues, or reviews it if it's done); **▶** continues where you left off; **✎** opens the
notes. It updates by itself when the notes change. A course map looks like this:

```markdown
### Unit 1: First steps
- 1.1 Your first script: print() and comments
- 1.2 Variables and types
- **Warm-up project: Tip Calculator.**
```

and the progress notes below it say where you are ("Next: Lesson 1.3", "Finished Lesson 1.2").

**Good to know before you start**
- **There's no built-in course.** The COURSE sidebar started as a tool for PyEditor's author
  to learn Python with Claude. It shows *your* course, from your own learning notes. Until
  you add a course map, the section stays hidden.
- **Your teacher is an AI.** Claude is a good tutor, but it can be wrong. Run the code
  yourself, and check anything important against the official docs (docs.python.org, or
  MDN for HTML, CSS and JavaScript). This isn't an accredited course or a certificate.
- **Lessons use Claude credit.** Each lesson is a chat with Claude, so it costs a little
  money from your Console account (see "Accounts and cost" above).

**Make your own course.** Not sure how to ask? Copy this prompt into the Claude panel.
1. Change the words in [brackets] to suit you.
2. Paste Claude's course map into ⚙ > Learning Notes… and save.

The COURSE section appears in the sidebar.

```text
Please design a beginner-friendly course for me to learn [Python / JavaScript / HTML and CSS /
Markdown] inside PyEditor.

About me: [I have never programmed before / I know a little Python / ...].
My goal: [build small games / make my own website / automate boring tasks / ...].
Time I have: about [30 minutes a day / 3 hours a week].

Write the course map in EXACTLY this format, so PyEditor's COURSE sidebar can read it:

## Course map
### Unit 1: [unit title]
- 1.1 [lesson title]: [one line saying what I'll learn]
- 1.2 [lesson title]: [one line]
- **Project: [project name].**

Rules for the map:
- 4 to 8 units. Each unit has 3 to 6 numbered lessons (1.1, 1.2, ... then 2.1, 2.2, ...)
  and ends with one small project written as a bold line with the word "Project" in it.
- Each lesson is small enough for one sitting and builds only on earlier lessons.
- Use only what runs in PyEditor: [for Python: the standard library and input() / for
  JavaScript: Node.js scripts or a web page / for HTML and CSS: pages I view with Live
  Preview / for Markdown: .md files I view with Markdown Preview (Ctrl+Shift+V)].
- After the map, add exactly these two lines:
## Progress
Next: Lesson 1.1

Then stop. Don't start teaching yet: I'll double-click Lesson 1.1 in the COURSE sidebar
when I'm ready. When we do a lesson, teach one idea at a time, give me a short exercise to
type and run myself, and don't show the answer until I've tried.
```

When you finish a lesson, click **Save to my notes**, or add two lines under `## Progress`
yourself: "Finished Lesson 1.1", then "Next: Lesson 1.2". The sidebar ticks off the lesson and
moves ▶ to the next one.

## Programs that ask questions (`input()`)
When your program calls `input()`, PyEditor jumps to the Output panel and the status bar
says your program is waiting. Type your answer right there and press **Enter**: it goes to
the program, which carries on. Your answers show in a different color. You can answer as
many questions as the program asks; Stop (Shift+F5) ends it even while it's waiting.

## Format Document
**Edit > Format Document** (Ctrl+Shift+I) tidies the current file. **Ctrl+Z** undoes it.

- **Python:** uses [Ruff](https://docs.astral.sh/ruff/), the same style as the popular
  Black formatter (spacing, line breaks, blank lines between functions). Ruff is installed
  for you: `install.sh` sets it up, the snap includes it, and otherwise PyEditor downloads
  it into its own folder the first time you format a Python file (no admin password).
  If the code has a syntax error, it tells you which line to fix first.
- **JSON:** re-laid out with 4-space indents, keeping the order of keys.
- **HTML, CSS and JavaScript:** fixes indentation and removes spaces at line ends. It
  never moves code onto other lines, so it can't break anything.

Turn on **Edit > Format on Save** to tidy every time you save.

## Snippets
Type a short word and press **Tab** to get a block of ready-made code. For example
`for` in a Python file gives

```python
for item in items:
    print(item)
```

with `item` selected: just type to replace it, then press **Tab** to jump to `items`,
and Tab again for the last blank (Shift+Tab goes back, Escape finishes). When the word
before the cursor is a snippet, the status bar says what Tab will insert.

There are 142 built-in snippets for Python, HTML, CSS, JavaScript, JSON and text/Markdown
files (HTML files get the CSS ones inside `<style>` and the JavaScript ones inside
`<script>`). See them all with **Edit > Insert Snippet…** (Ctrl+Space). A few to try:

| Language | Try |
|---|---|
| Python | `main`, `def`, `if`, `ife`, `for`, `forr`, `while`, `whilet`, `try`, `with`, `jload`, `jsave`, `class`, `inp`, `inpi`, `pf` |
| HTML | `!` (whole page), `link`, `script`, `nav`, `ul`, `a`, `img`, `form`, `button`, `table` |
| CSS | `reset`, `root`, `flex`, `center`, `grid`, `media`, `hover`, `shadow`, `radius` |
| JavaScript | `log`, `fn`, `arrow`, `forof`, `qs`, `on`, `ready`, `fetch`, `timeout`, `save`, `load` |
| JSON | `kv`, `kn`, `obj`, `arr` |
| Text / Markdown | `entry` (dated notes heading), `today`, `h2`, `todo`, `code`, `link`, `table` |

**Your own snippets:** Edit > **My Snippets…** opens `~/.config/pyeditor/snippets/<language>.json`
for the language you're in. It uses VS Code's snippet format, so snippets made for VS Code
work here too. They take effect when you save the file. Turn Tab expansion off with
Edit > **Tab Expands Snippets**.

## Keyboard shortcuts
| Keys | Does |
|---|---|
| F5 / Shift+F5 | Run / Stop |
| F8 | Pause a running Python program |
| Ctrl+` | Open the terminal (again: back to the code) |
| Ctrl+N, Ctrl+O, Ctrl+S, Ctrl+Shift+S | New, Open, Save, Save As |
| Ctrl+W | Close tab |
| Ctrl+Tab / Ctrl+Shift+Tab | Next / previous tab |
| Ctrl+B | Show/hide the sidebar |
| Ctrl+J | Show/hide the Output & Debugger panel |
| Ctrl+L | Show/hide the Claude panel |
| Enter / Shift+Enter (in the Claude panel) | Send / new line |
| Ctrl+G | Go to line |
| Ctrl+/ | Comment / uncomment lines |
| Tab / Shift+Tab | Indent / unindent (works on several lines); after a snippet word, inserts the snippet |
| Ctrl+Space | Insert Snippet (searchable list) |
| Ctrl+Shift+I | Format Document |
| Ctrl+T | Switch light/dark theme |
| Ctrl++ / Ctrl+- | Bigger / smaller text |
| F6 / Shift+F6 | Move between the editor, Explorer, Outline, bottom panel and Claude |
| F10, or Alt + underlined letter | Open the menus |
| Ctrl+Shift+U / Ctrl+Shift+M / Ctrl+Shift+G | Go to Output / Debugger / Git |
| Ctrl+Alt+A | Read Aloud on/off (see Accessibility) |
| F1 | Keyboard help |
| Ctrl+Shift+V | Markdown Preview (in a `.md` file) |
| Ctrl+F / Ctrl+H | Find / Replace (F3 / Shift+F3: next / previous) |
| Ctrl+Shift+F | Find in Files |
| Ctrl+Shift+[ / Ctrl+Shift+] | Fold / unfold the block you're in |
| Alt+Click, Ctrl+Shift+Up/Down | Add a cursor |
| Ctrl+D / Ctrl+Shift+L | Add the next copy / every copy of the selection as a cursor |
| Ctrl+\\ | Split editor |
| Ctrl+Shift+Space | Show suggestions (Python) |
| Ctrl+K | Help for the name at the cursor |
| F12 or Ctrl+Click / Alt+Left | Go to Definition / go back |
| F2 | Rename Symbol |
| F9 | Set or remove a breakpoint |
| Ctrl+I / right-click | Insert common code (print, function, loop…) |
| Ctrl+Shift+P | Command Palette |
| Ctrl+Shift+T | Run all tests |
| F11 | Step through from the start (Python) |
| F10 / F11 / Shift+F11 | While paused: step over / into / out (F5 continues) |

## Your files
Everything you can customize lives in `~/.config/pyeditor/`:

| Folder | What goes there | Guide |
|---|---|---|
| `themes/` | `.json` color themes | `HOW-TO-CHANGE-THEMES.txt`, `theme-template.json` |
| `extensions/` | `.py` extensions | `EXTENSIONS.md` |
| `templates/` | `.py` boilerplate for File > New from Template | `templates/_README.txt` |
| `snippets/` | your own snippets, one `.json` per language (VS Code format) | Edit > My Snippets… |

Settings (theme, font, size, author name) are saved in `~/.config/pyeditor.json`.

**Adding a theme someone gave you:** Theme > **Add Theme from File…** and pick its `.json`
(or open it in PyEditor and choose Theme > **Use This File as a Theme**). PyEditor checks it,
saves a copy in `themes/` and switches to it. Files that aren't themes are refused with the
reason; only the name, light/dark and colors are kept, and a file can't replace a built-in
theme.

## Project layout
```
pyeditor.py                 the app
claude_panel.py             the Claude chat panel (sign-in, chat, code insert)
filechooser.py              file chooser windows (Ubuntu's, with New Folder)
snippets.py                 Tab snippets: the built-in library and the engine
formatter.py                Format Document (Ruff for Python, built-in for the rest)
livepreview.py              the local web server that reloads pages when you save
gitpanel.py                 the GIT tab
coursepanel.py              the COURSE section of the sidebar
terminalpanel.py            the TERMINAL tab
accessibility.py            Read Aloud and keyboard access
mdpreview.py                the Markdown Preview
findreplace.py              Find / Replace and Find in Files
folding.py                  code folding
multicursor.py              multiple cursors
recovery.py                 crash recovery (backup copies of unsaved work)
pyintel.py                  Python code understanding: suggestions, help, definitions, rename
intelui.py                  the suggestion list, help pop-up, Go to Definition and Rename
debugpanel.py               the step-through debugger (breakpoints, controls, variables)
dbgchild.py                 the debugger's half that runs inside your program
dbgpipes.py                 the debugger's private pipes (Linux, Mac and Windows)
webcheck.py                 the HTML, CSS and JavaScript warnings
insertmenu.py               the Insert menu and the right-click Insert menu
palette.py                  the Command Palette
testpanel.py                the TESTS tab
packagepanel.py             the PACKAGES tab (pip, package spaces, PyPI details)
problemspanel.py            the PROBLEMS tab
singleinstance.py           one window: files you open become tabs in it
CHANGELOG.md                what changed in each version
EXTENSIONS.md               how to write extensions
HOW-TO-CHANGE-THEMES.txt    every theme color explained
theme-template.json         starting point for a new theme
examples/                   copied into ~/.config/pyeditor the first time it runs
data/                       icon + app-menu entry (for install.sh)
snap/                       packaging for the Ubuntu App Center (Snap Store)
packaging/                  builds the .deb, Flatpak and Mac installers (into dist/)
install.sh / uninstall.sh   add/remove the app-menu entry for your user
```

## Accessibility
PyEditor is meant to be usable by everyone. Here's what works today, and what doesn't yet.

**High-contrast themes.** Theme > High Contrast (dark), High Contrast (light) and High Contrast
Yellow (dark). Every color in them is at least 7:1 against the background (WCAG AAA). Every
color in the other built-in themes, including One Dark Pro and Monokai, is at least 4.5:1
(WCAG AA), except Dracula, which keeps its VS Code colors exactly (its comments are about 3:1).
Ctrl+Plus makes all text bigger.

**Not color alone.** Errors show ✖ and warnings show ▲ in the line numbers. Error lines are
underlined as well as tinted. The status bar says "Error:" or "Warning:", and the Stop button
says "(running)" while a program runs.

**Keyboard only.** Everything can be done without a mouse:
- F6 moves between the editor, Explorer, Outline, Course, the bottom panel and the Claude box.
- Tab moves between buttons, and Enter or Space presses one. The focused button has an outline.
- F10, or Alt + the underlined letter, opens the menus. F1 lists every shortcut.

**Read Aloud (View > Accessibility).** PyEditor can speak with your computer's own voice:
- the line you move to, any problem on it, and list items as you arrow through them
- when a run finishes or crashes, status messages and Claude's replies
- Ctrl+Alt+R reads the current line, Ctrl+Alt+E the problems, Ctrl+Alt+O the output, and
  Ctrl+Alt+W says where you are.

It uses `spd-say` on Linux (`sudo apt install speech-dispatcher` if it's missing), `say` on a
Mac, and the built-in voice on Windows. It turns itself on the first time if your screen reader
is on. Passwords and keys are never read out; you'll hear "hidden".

**Screen readers: not yet.** PyEditor is built on Tk, which doesn't talk to screen readers
(Orca, NVDA, VoiceOver), so they can't read inside the window. Read Aloud covers the main
things until Tk adds that. If something doesn't work for you, please
[open an issue](https://github.com/MckeeverGit/PyEditor/issues).

## Security and privacy
- **Your Claude key** is kept only in your system's encrypted keyring (Ubuntu's Secret
  Service, the macOS Keychain or Windows Credential Manager). PyEditor never writes it to a
  file; if no encrypted keyring is available, it keeps the key in memory and asks again
  next time.
- **What Claude sees:** when you ask Claude, PyEditor sends the open file, your selection,
  the end of the Output panel and your learning notes. Before sending, it replaces
  anything that looks like a password, API key, token or private key with
  `[hidden by PyEditor]` and tells you. Files made for secrets (`.env`, SSH keys, `*.pem`,
  credentials files, anything in `.ssh` or `.git`) are never sent at all.
- **Live preview** only answers your own computer, and only serves the website's visible
  files: never hidden files (`.git`, `.env`), key or credential files, or anything a link
  points to outside the folder. It won't serve your whole home folder. Error reports from
  the page are only accepted with a secret code made fresh each time, so other web sites
  can't send fake ones; they're size- and rate-limited and shown as plain text, with keys
  hidden.
- **The web page checks** only read your files and look at whether linked files exist in
  the site's folder. They never look outside it, and never at network paths.
- **Crash-recovery copies** of unsaved work are kept in
  `~/.local/share/pyeditor/recovery/`, readable only by your user account. They're deleted
  when you save or close the tab, or close PyEditor normally. Passwords and keys in them
  are replaced with `[hidden by PyEditor]`, and files made for secrets (`.env`, key files)
  are never copied.
- **Search** runs regular expressions and Find in Files in a separate helper process with a
  time limit, so a pattern that would take forever can't freeze PyEditor or lose your work.
  Search results show invisible control characters and text-direction marks as `⟨U+202E⟩`,
  so a line can't disguise what it really says.
- **Python code help** reads your project's files but never runs them, so opening someone
  else's project can't run its code. To list what's in Python's own standard modules
  (`math`, `json`…), it imports them in a separate, isolated helper that ignores your
  project folder and Python environment settings. The few standard modules that do
  something when imported are never imported. Rename never saves files for you, and
  never follows links out of your project.
- **The debugger** talks to your program through two private pipes that only PyEditor and
  that program have; it opens no network port. Keys and passwords in variable values are
  hidden on screen.
- **Settings** (`~/.config/pyeditor.json`, with your recent files, breakpoints and Claude
  spending estimates) can only be read by your user account.
- **One window:** a second launch hands its files to the open PyEditor through a socket
  file in a folder only your account can open; on Linux it also checks the sender is
  your own account. Only file paths are accepted.
- **Tests** run your project's code, so they only run when you ask.
- **Packages:** nothing is installed or removed until you OK it, after seeing PyPI's
  details. You're warned about names one typo away from popular packages (a common trick
  for fake packages), brand-new packages and known security problems. Packages go into a
  package space, never into your system's Python, and PyEditor never uses sudo. Names are
  checked before they reach pip, only pypi.org is used, and pip reads no settings files,
  so a project can't point it at another download site. Lines in `requirements.txt` that
  could install from somewhere else (links, paths, `--index-url`) are skipped. The list of
  installed packages is read from files, without running anything. A package space that
  came with someone else's project could contain anything, so PyEditor asks before using
  it, and the TERMINAL tab only switches to package spaces PyEditor made or you approved.
  PyEditor tells PyPI only that it is "PyEditor", nothing about you.
- **Extensions** are programs with the same access as you. PyEditor asks before running a
  new one, and again whenever one changes. Only allow extensions you trust.
- **Downloaded libraries** (the Claude library and Ruff) are pinned to exact versions and
  checked against their published checksums, so a tampered download is refused.
- **The Flatpak** can run commands on your computer outside its sandbox: the TERMINAL tab,
  the GIT tab and the file chooser need that. So treat it like a normal app, not a sandboxed one.

Found a security problem? See [SECURITY.md](SECURITY.md).

## License
PyEditor is free software, released under the **GNU General Public License v3** (or, at
your option, any later version). You may use it, study it, change it and share it, as long
as anything you pass on stays under the same license, with its source code. See
[LICENSE](LICENSE) for the full terms.

Copyright © 2026 William McKeever

**Credits.** The One Dark Pro theme's colors come from
[One Dark Pro](https://github.com/Binaryify/OneDark-Pro) for VS Code, Copyright (c) 2013-2022
Binaryify, used under the MIT License. The Monokai theme's colors come from the Monokai theme
built into [VS Code](https://github.com/microsoft/vscode/tree/main/extensions/theme-monokai),
Copyright (c) Microsoft Corporation, MIT License (itself based on
[Colorsublime-Themes](https://github.com/Colorsublime/Colorsublime-Themes); Monokai was
created by Wimer Hazenberg). In both, a few colors are a shade lighter in PyEditor so every
color reads at 4.5:1 or better. PyEditor's Monokai is the classic scheme, not the paid
Monokai Pro. The Dracula theme's colors come from
[Dracula for VS Code](https://github.com/dracula/visual-studio-code), Copyright (c) 2016
Dracula Theme, MIT License; it's the free Dracula, not the paid Dracula Pro.
