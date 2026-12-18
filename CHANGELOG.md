# Changelog

All notable changes to PyEditor are listed here, newest first.
Version numbers match `version:` in `snap/snapcraft.yaml`.

## [Unreleased]

Nothing yet: changes since 0.7.3 go here.

## [0.7.3] - 2026-12-17

### Added
- Find and Replace (Ctrl+F / Ctrl+H): match case, whole word and regular expressions,
  every match highlighted with a count, and Replace All as one undo step.
- Find in Files (Ctrl+Shift+F): searches the project folder in the background. Results are in
  the new SEARCH tab.
- Code folding: ▾/▸ arrows in the gutter, Ctrl+Shift+[ / ], Fold All and Unfold All.
- Multiple cursors: Alt+Click, Ctrl+Shift+Up/Down, Ctrl+D and Ctrl+Shift+L.
- Split editor (Ctrl+\\): a second editor beside the first, showing any open file.
- File > Open Recent (files and folders), File > Auto Save, and crash recovery that offers
  unsaved work back after a crash.
- Python autocomplete: suggestions from your file, your project, built-ins and the standard
  library, while you type or with Ctrl+Shift+Space.
- Help for any Python name: hover the mouse over it or press Ctrl+K.
- Go to Definition (F12 or Ctrl+Click) and Go Back (Alt+Left).
- Rename Symbol (F2): renames a name everywhere it's used, across project files, with a
  preview and one undo step per file.
- Step-through debugger for Python (Linux and macOS): breakpoints (F9 or click the gutter),
  F5 pauses at them, F11 steps from the start; while paused F10/F11/Shift+F11 step over,
  into and out. The DEBUGGER tab shows the call stack, expandable variables and an
  Evaluate box. F10 still opens the menus when nothing is paused.
- Insert menu (menu bar, right-click, Ctrl+I): common Python code like print, functions,
  if/else, loops, classes, try/except and files, with placeholders to type over.
- Choosing a function from the suggestions fills in its brackets and required parameters.
- Command Palette (Ctrl+Shift+P), the TESTS tab (pytest or unittest, Ctrl+Shift+T), and
  the PROBLEMS tab (Ruff checks for the whole project).
- One window: files opened from the file manager become tabs in the open PyEditor.
- A right-click menu in the editor.
- Save is grayed out (menu and toolbar) while the file has nothing new to save.
- File > Auto Save lets you choose when: 1.5 s, 5 s, 30 s or 2 minutes after you stop
  typing, or when you switch tabs or leave PyEditor.
- Markdown Preview (F5 or Ctrl+Shift+V in a .md file, or View > Markdown Preview):
  - Shows the formatted page beside the editor. It updates as you type and scrolls along
    with the editor.
  - Handles headings, emphasis, code, quotes, nested lists, checkboxes, tables, links and
    images.
  - Open in Browser shows it in your web browser, reloading on every save.
  - Raw HTML is never run, and only web, email, heading and file links work.
- The TERMINAL tab also pastes with Ctrl+Shift+V, like other terminals.

- Theme > One Dark Pro (dark): the colors of the popular VS Code theme (MIT License,
  credit in the README), with comments, panel text and errors a shade lighter for
  readability.
- Theme > Monokai (dark): the classic Monokai colors, from VS Code's built-in Monokai theme
  (MIT License, credit in the README). Keywords, comments and errors are a shade lighter
  and the current-line highlight a shade darker, for readability.
- Theme > Add Theme from File… and Theme > Use This File as a Theme: pick or open a theme's
  .json and PyEditor checks it, saves a copy in your themes folder and switches to it (no
  more copying files by hand).
- Theme > Dracula (dark): the free Dracula theme's colors exactly as in VS Code (MIT License,
  credit in the README).
- PACKAGES tab (View > Packages): install and remove pip packages without typing commands.
  Shows PyPI's details (what it is, who made it, licence, age) before every install; Find
  Packages lists beginner-friendly packages by category; Search PyPI… opens pypi.org; More ▾
  updates, installs a specific version or everything in requirements.txt.
- Each project gets its own package space (`.venv`); loose files share one. Run, Tests, the
  debugger, the TERMINAL tab and code suggestions all use it, and requirements.txt is kept
  up to date.
- When a program stops with "No module named …", PyEditor offers to install it (and knows
  that `import cv2` means opencv-python, `import PIL` means pillow).
- Debugger: Pause (F8, Run > Pause, or the ⏸ button) stops a running Python program at the
  next line of your code, even with no breakpoints, such as a loop that never ends.
- Debugger: breakpoints are remembered for each file between sessions, and setting or
  removing one while the program runs takes effect at once.
- Debugger: the Windows version is written (the program gets its private pipes through a
  Windows handle list), ready for the Windows installer. It hasn't been tested on Windows yet.
- Browser errors come back to PyEditor: while a page is open in the live preview, its
  console messages, errors and files that failed to load show in the Output panel, the
  error's line is marked in your file, and the DEBUGGER tab shows the stack (Chrome, Edge,
  Firefox, Safari). Node.js crashes in ES modules and on Windows now show their stack too.
- JavaScript warnings, built in: names that aren't defined (with "did you mean…?"),
  variables never used, `=` where `===` was meant, `==` instead of `===`, and missing
  semicolons that change what the code does (a line starting with `(`, `[` or `` ` ``, and
  `return` on a line of its own).
- HTML and CSS checks: links, scripts, stylesheets, pictures and CSS `url(…)` files that
  don't exist (noting when only upper/lower case is wrong), pictures without alt text,
  misspelled tags and CSS properties, colors that aren't colors, and classes no CSS on the
  page styles.
- Claude spending estimates are kept between sessions: the panel shows this session and
  this month, and ⚙ > Spending Estimates… lists each month and the total (⚙ > Start the
  Spending Totals Over… resets them).

### Fixed
- Forest theme: code colors no longer blend into the green background. They now avoid
  greens (strings are amber, built-ins cyan, comments warm gray), and the background is
  darker, so every color is at least 7:1.
- Typing in long files no longer stalls: coloring the code and drawing the minimap after
  each pause took about 2.5 seconds on a 2,700-line file and now takes about 0.3 seconds.
- Right-click and Insert menus open faster and no longer pile up hidden copies of
  themselves each time they open.
- Menus, suggestions and hover help close when PyEditor is minimized or you switch to
  another app, and clicking elsewhere closes an open menu (on Linux they could stay on
  screen).
- Works on Python 3.10 and 3.11 again (Ubuntu 22.04, Pop!_OS 22.04): empty menus and the
  new Insert menu stopped PyEditor from starting, built-in help showed no signatures, and
  help opened under the mouse could close at once.
- Help and suggestion pop-ups never take your typing, even where focus follows the mouse.
- The Command Palette marks the current choice in lists like Auto Save, Theme and Language.
- The Outline shows Markdown headings as plain words, without their `**`, `_` and `` ` ``
  marks.
- Closing a tab could leave an error behind from the minimap drawing itself after the tab
  was gone.

### Changed
- The .deb installer now asks for Python 3.10 or newer (the oldest version tested).
- Opening a file while PyEditor is already open adds it as a tab instead of starting a
  second window (`pyeditor --new-window` still starts one).
- Ctrl+S on a file with nothing new to save says "Already saved" instead of writing it again.
- Choosing a word that has a snippet (for, def, if…) from the suggestion list expands the
  snippet.
- File > Auto Save is now a submenu of timings instead of an on/off switch.
- Every Python run goes through the debugger (so Pause always works). With no breakpoints it
  stops watching once the program starts, so programs run just as fast.
- The .deb installer also brings in python3-venv, which the Packages tab needs. Tested on
  real Pop!_OS 22.04 and 24.04 systems, where neither Tk nor python3-venv is installed
  by default.

### Security
- Regular-expression searches and Find in Files run in a time-limited helper process, so a
  runaway pattern can't freeze PyEditor.
- Crash-recovery copies are private to your account, hide passwords and keys, and skip
  secret files.
- Search results show control characters and text-direction marks visibly
  ("Trojan Source" protection).
- Python code help never runs your project's code. Standard modules are looked at in an
  isolated helper process, and modules that act on import are never imported. Keys and
  passwords are hidden in help pop-ups.
- The debugger talks to your program over private pipes passed only to that program; it
  opens no network port. Key-like values are hidden on screen.
- Tests only run when you ask; Stop ends everything they started. Failure messages and the
  PROBLEMS list hide key-like text.
- Adding a theme from a file only accepts real theme files (256 KB at most, valid colors),
  keeps only the name, light/dark and colors, cleans control and text-direction characters
  and `../` out of the name so the copy always lands in the themes folder, and never
  replaces a built-in theme.
- One window: a second launch hands over its files through a socket in a folder only your
  account can open (the sender's account is checked on Linux); only file paths are accepted.
- Packages: nothing installs without your OK; warnings for look-alike names, brand-new
  packages and known security problems; names are checked and passed after `--` so they
  can't act as pip options; only pypi.org is used and pip reads no settings files;
  requirements.txt lines with links, paths or options are skipped; never system Python or
  sudo. A package space that came with a project needs your OK before use, and the
  terminal only switches to ones PyEditor made or you approved.
- Live preview error reports are only taken with a secret code made fresh for each preview
  (other web sites can't send fake ones), from the preview's own address, at most 16 KB
  each and 20 a second, and are shown as plain text with keys hidden. Stack lines pointing
  outside the site's folder are ignored.
- The web page checks only look at files inside the site's folder, and never at network
  paths (`\\server\share`), which on Windows could leak your login.
- The settings file (`~/.config/pyeditor.json`: recent files, breakpoints, spending
  estimates) is now readable only by your account, and is saved safely (a half-written
  file can't replace it).

### Documentation
- README: PyEditor is not made, endorsed or supported by Anthropic.
- README: a fuller explanation of why Claude costs money in PyEditor (Console credit, tokens,
  what makes it cost more, how to spend less).
- README: the COURSE section says there's no built-in course and the teacher is an AI. It
  also gives a copy-and-paste prompt for making your own course in Python, JavaScript,
  HTML/CSS or Markdown.

## [0.7.2] - 2026-12-17

### Added
- Accessibility (see the README's Accessibility section):
  - Three high-contrast themes: High Contrast (dark), High Contrast (light) and
    High Contrast Yellow (dark). Every color is at least 7:1 against the background.
  - Read Aloud (View > Accessibility). It uses the computer's own voice for lines, problems,
    output, list items, run results and Claude's replies. Passwords and keys are never spoken.
  - Keyboard access: F6 / Shift+F6 move between areas, Tab and Enter/Space work every
    button, focused buttons are outlined, Alt + letter opens menus, F1 shows keyboard help, and
    Ctrl+Shift+U / M / G jump to Output / Debugger / Git.
  - Errors and warnings show ✖ / ▲ shapes and words, not only color. Error lines are
    underlined. The Stop button says "(running)".

### Changed
- Raised low-contrast colors in every built-in theme to at least 4.5:1 (WCAG AA):
  comments, line numbers, and some Paper and Sepia syntax colors.

## [0.7.1] - 2026-12-17

### Changed
- The splash screen stays up for 1.1 seconds.

### Security
- **Live preview** no longer serves hidden files or folders (`.git`, `.env`, `.ssh`, ...), files
  made for secrets (keys, credentials), anything a link points to outside the website's
  folder, or folder listings; it only answers requests addressed to 127.0.0.1/localhost
  (blocks "DNS rebinding" from web pages), and refuses to serve a whole home folder.
- **Nothing secret goes to Claude:** the open file, selection, Output, crash details, learning
  notes and your typed message pass through the new `secretguard.py`, which replaces
  passwords, API keys, tokens and private keys with `[hidden by PyEditor]` and tells you.
  Files made for secrets (`.env`, SSH keys, `*.pem`, credentials) are never sent. Claude is
  told never to ask for a real password or key.
- **Encrypted keyrings only:** the Claude key is stored only in Secret Service, KDE Wallet,
  the macOS Keychain or Windows Credential Manager; plaintext keyrings are refused.
- **Pinned, checksummed libraries:** the Claude library, keyring and Ruff install from
  `data/requirements-*.txt` with exact versions and SHA-256 checksums (`pip --require-hashes`,
  wheels only), everywhere: first use, install.sh and the snap. `packaging/make-locks.py`
  regenerates them.
- **Extensions need your OK:** PyEditor asks before running a new extension, and again
  whenever one changes. Its own examples are trusted as shipped.
- A new learning-notes file is created readable only by you (like saved chats).
- The GIT tab hides passwords or tokens inside remote addresses in its messages.
- New `SECURITY.md` (how to report a problem, what's protected, known limits), a
  "Security and privacy" section in the README, and a safety note in EXTENSIONS.md.

## [0.7.0] - 2026-12-17

### Fixed
- Theme > Open Themes Folder works on a Mac (Finder) and Windows (File Explorer), not just
  Linux.

### Added
- **License:** PyEditor is free software under the GNU GPL v3 (or later). The `LICENSE`
  file is included in the repository and every installer, and the README links to it.
- **Installers for other computers** (`packaging/`): a `.deb` for Ubuntu/Debian, a
  `.flatpak` for any Linux (it builds its own Python with Tk; git, the terminal and the file
  chooser use the host's through flatpak-spawn), and a Mac app (`PyEditor.app` in a zip; it
  uses Python from python.org and offers the download if it's missing). All three are built
  from one shared file list. They go in `dist/`.
- **TERMINAL tab** (Ctrl+` or Run > Terminal): a real shell in the bottom panel, opened in the
  project folder, for git, pip and anything else. Ctrl+C stops a command, ↑/↓ recall
  earlier ones at the prompt (and the arrow keys reach running programs, for menus like
  `gh auth login`), password prompts are hidden, and `git commit` without `-m` explains what to
  do instead of hanging. New file `terminalpanel.py`.
- **On a Mac:** ⌘ works for the keyboard shortcuts, files open from Finder, and ⌘Q asks
  about unsaved changes.
- The GIT tab and the Ubuntu file chooser work inside the Flatpak (through the host).
- **Theme guide for every computer:** `HOW-TO-CHANGE-THEMES.txt` now says where the themes
  folder is on Linux (install.sh, .deb, Flatpak, snap), Mac and Windows, and how to reach
  the hidden folder and edit theme files safely on each.
- **README updated:** how to build and install on other computers (.deb, Flatpak, Mac),
  the TERMINAL tab, the Ctrl+` shortcut, and the new files in the project layout.
- **New logo and app icon** (designed by William McKeever): the splash screen shows the
  logo (with dark "Editor" lettering on light themes), and the window, taskbar, app menu
  and App Center use the new icon in every size from 16 to 512 pixels. The README opens
  with the logo too. Replaces the old SVG icon.
- **Python code warnings** from Ruff while you type: unused imports and variables, names
  that aren't defined (typos that would crash), and more, in plain words, in the gutter and
  the Debugger. Edit > Python Code Warnings (Ruff) turns them off. Ruff installs itself
  quietly the first time it's needed.
- **Live preview for web pages:** Run opens pages through a small local web server (this
  computer only) and the page reloads by itself whenever you save one of the site's files.
  New file `livepreview.py`.
- **GIT tab** in the bottom panel: branch and status, changed files, Show Changes (a
  colored line-by-line diff), commit, pull (fast-forward only) and push (never forced), and
  "Start a Repository Here". The snap bundles git and ssh and asks for the `ssh-keys`
  permission. New file `gitpanel.py`.
- **COURSE sidebar section:** reads the course map and progress in your learning notes
  and shows units, lessons and projects as done / current / to come; double-click one and
  Claude starts it. New file `coursepanel.py`.
- **Markdown** is its own language now (`.md`, `.markdown`): colors for headings, bold,
  italic, code, links, lists, checkboxes, quotes and comments; headings in the Outline;
  Ctrl+/ comments with `<!-- -->`; the notes snippets work in it.
- **Programs can ask questions:** when a program calls `input()`, PyEditor jumps to the
  Output panel; type the answer there and press Enter. Prompts like "Name? " appear before
  the program waits (output now arrives as it's printed, not line by line), answers are
  shown in color, and Stop works while a program is waiting.
- **Format Document** (Edit menu, Ctrl+Shift+I) and **Format on Save**: Python is
  formatted with Ruff, which install.sh installs, the snap bundles, and PyEditor otherwise
  downloads into its own folder on first use; JSON is re-laid out; HTML, CSS and
  JavaScript get their indentation fixed. One Ctrl+Z undoes it. New file `formatter.py`.
- Status-bar messages such as "✓ Formatted" now stay visible for a few seconds.
- This changelog.
- **Saved chats** in the Claude panel: conversations are saved as you go, your last chat
  is back when you reopen PyEditor, and **☰** (or ⚙ > Past Chats) reopens older ones.
  The newest 50 are kept, in files only your user account can read. ⚙ > Delete This Chat
  removes one.
- **Learning notes** (`~/.config/pyeditor/claude-notes.md`): Claude reads them at the start
  of every chat so it builds on what you already know. Open them with ⚙ > Learning Notes….
  **Save to my notes** has Claude add a few bullet points about the current chat; if the
  notes are open with unsaved edits, the bullet points go into that tab instead.
- **Nothing lost on close:** when PyEditor closes, an open notes tab with unsaved edits is
  saved without asking, and (if you use learning notes) Claude adds a summary of anything
  you learned since the last "Save to my notes", including where you are in a course.
  Turn it off with ⚙ > Save My Progress to Notes When Closing.
- **Snippets for every language:** type a word like `for`, `def`, `!`, `flex` or `log`
  and press Tab to insert ready-made code, then Tab through the blanks. 142 built-in
  snippets for Python, HTML (with CSS/JS inside `<style>`/`<script>`), CSS, JavaScript,
  JSON and text/Markdown; the status bar hints when Tab will insert one. Edit > Insert
  Snippet… (Ctrl+Space) lists them all; Edit > My Snippets… holds your own in VS Code's
  snippet format; Edit > Tab Expands Snippets turns it off. Extensions can add snippets
  with `editor.add_snippet()`. New file `snippets.py`.
- **Clearer Run and Stop:** each run is numbered and timed ("▶ Run 2: hello.py (started
  11:12:05 PM)" … "Run 2 finished in 0.03 seconds"), so running again visibly does
  something even when the output is the same. Stop is dimmed when nothing is running and
  says so if pressed; a program that ignores Stop is ended after 1.5 seconds.
- **Ubuntu's file chooser everywhere:** Open, Save As, Open Folder, the new-website folder
  and the notes menus now use the system file chooser (with **New Folder**, bookmarks and
  search) when it's available, instead of Tk's basic dialog. New file `filechooser.py`.
- ⚙ > **Use a Different Notes File…** lets the learning notes live anywhere (for example
  a course file in a projects folder), and ⚙ > **New Notes File…** creates one, which opens
  in a tab ready to write in. Both use Ubuntu's own file chooser when it's available.
  "Save to my notes" also records where you are in a course written in the notes.

### Fixed
- **Pressing Enter in the Claude panel closed PyEditor** when no code was selected in the
  editor. The panel now checks for a selection before reading it.
- Safety net: if a hidden error ever reaches PyEditor's main loop again, it's shown in the
  Output panel and PyEditor keeps running instead of closing.
- Claude's reply started on the same line as the "Claude" label.
- The notes file chooser's folder drop-down closed as soon as the mouse moved.
- Open and Save windows had no way to make a new folder (they now use Ubuntu's chooser).
- Pressing Run again looked like it did nothing, and Stop gave no feedback, for programs
  that finish instantly (see "Clearer Run and Stop" above).
- **"Invalid `signature` in `thinking` block" error** after your learning notes changed
  mid-chat. Each chat now keeps the instructions it started with, and newer notes are sent
  along with your next message instead. As a safety net, the panel asks the API to drop
  old thinking that no longer fits rather than fail (beta
  `thinking-binding-controls-2026-08-01`), so older saved chats keep working too.

## [0.6.0] - 2026-12-16

### Added
- **Claude panel** on the right side of the window (View > Claude Panel, or Ctrl+L), for
  asking Claude about your code without leaving the editor.
  - **Sign in with Claude** button: opens the browser, you approve, and you're chatting.
    The first time, PyEditor sets itself up automatically. Uses a Claude Console account
    (pay-as-you-go); Claude Pro/Max subscriptions can't be used by other apps.
  - **Use an API key instead** option. The key is kept encrypted in the system keyring
    (GNOME Keyring), never in a plain file. With no keyring, it's kept in memory only and
    asked for again next time.
  - Claude sees the open file (with line numbers), your selection, the Debugger's problems
    and your last run's output. This can be turned off under ⚙ > Show Claude my open file.
  - One-click questions: **Explain selection**, **Why the error?** and **Review my code**,
    plus **Ask Claude** on the Output/Debugger bar.
  - **Insert** and **Copy** buttons on every code block in a reply (Ctrl+Z undoes Insert).
  - Model choice under ⚙ (Opus 5.5, Sonnet 5.5, Haiku 5.5) and a rough cost estimate for
    the session at the bottom of the panel.
  - Replies stream in as they're written, with a **Stop** button; **＋** starts a new chat.
  - Plain-words messages for problems such as an expired sign-in, no internet or an
    account that's out of credit.
  - **×** button and a **Not now** link to close the panel. It stays closed on the next
    start, and PyEditor doesn't connect to Claude at all while it's hidden. A one-time note
    explains how to bring it back.
- `editor.ask_claude("question")` for extensions (see EXTENSIONS.md).
- **Splash screen** for just under a second at startup: the PyEditor icon, name and
  tagline, a random encouraging quote for programmers, and "Designed by William McKeever".
  It uses the colors of your current theme.
- PNG version of the icon (`data/pyeditor.png`), also used as the window's icon.
- `.gitignore` for Python caches and snap build folders.

### Changed
- **Much faster startup** (about 7 seconds down to about half a second): PyEditor now asks
  the system font list which fonts are fixed-width instead of measuring every installed
  font. The Font menu lists the same fonts as before.
- `install.sh` also sets up the Claude panel's libraries (Anthropic's `anthropic` and
  `keyring`) in `~/.local/share/pyeditor/`, without changing anything system-wide.
- Snap package (App Center version):
  - Bundles Anthropic's Python library and the `ant` sign-in tool (version 2.21.0,
    checksum-verified), so the Claude panel works with no extra setup.
  - New permissions: `network-bind` (to finish signing in) and
    `password-manager-service` (to keep an API key in the keyring).
  - Version 0.6.0.
- README: new Claude panel section, Ctrl+L shortcut, updated project layout and snap
  publishing steps (including asking the Snap Store for keyring access).
- The project now lives in `~/Projects/PyEditor` and on GitHub at
  https://github.com/MckeeverGit/PyEditor.

### Fixed
- The snap build failed because `snap/gui/pyeditor.svg` was missing; the icon is now there.

## [0.5.0]

The version PyEditor was at when this changelog was started. Its features:

- Color-coding, auto-closing brackets and quotes, smart indenting
- Python, HTML, CSS, JavaScript and JSON, each with an Outline and live problem checking
- Run with F5: an Output panel, and a Debugger panel showing each error's line, stack trace
  and variables; web pages open in the browser, JavaScript runs with Node.js
- Tabs, file Explorer, Outline and Minimap
- Light and dark themes, plus your own themes from JSON files
- Any installed font for code and for menus/panels
- Extensions written in plain Python, and boilerplate templates (File > New from Template)
- File > New Website: a linked `index.html`, `style.css` and `script.js`
- `install.sh` / `uninstall.sh` for the app menu, and Snap packaging for the Ubuntu App Center
