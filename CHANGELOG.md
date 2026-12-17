# Changelog

All notable changes to PyEditor are listed here, newest first.
Version numbers match `version:` in `snap/snapcraft.yaml`.

## [Unreleased]

### Added
- This changelog.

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
