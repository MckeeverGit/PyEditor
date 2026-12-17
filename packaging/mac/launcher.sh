#!/bin/bash
# PyEditor.app's starter: finds a Python 3 that has Tk 8.6 and runs PyEditor with it.
# python.org's macOS installer includes Tk; Homebrew's Python needs `brew install python-tk`.
# (Apple's own /usr/bin/python3 has an old Tk that doesn't work well, so it's skipped.)
HERE="$(cd "$(dirname "$0")/.." && pwd)"
MAIN="$HERE/Resources/app/pyeditor.py"
args=()
for a in "$@"; do [[ "$a" == -psn_* ]] || args+=("$a"); done   # old macOS adds a -psn_ argument

for py in /Library/Frameworks/Python.framework/Versions/Current/bin/python3 \
          $(ls -d /Library/Frameworks/Python.framework/Versions/3.*/bin/python3 2>/dev/null | sort -t. -k2 -n -r) \
          /opt/homebrew/bin/python3 /usr/local/bin/python3; do
    [ -x "$py" ] || continue
    if "$py" -c 'import sys, tkinter; sys.exit(0 if sys.version_info >= (3, 8) and tkinter.TkVersion >= 8.6 else 1)' 2>/dev/null; then
        exec "$py" "$MAIN" "${args[@]}"
    fi
done

answer=$(osascript -e 'button returned of (display dialog "PyEditor needs Python 3.\n\nDownload the macOS installer from python.org (it includes everything PyEditor needs), install it, then open PyEditor again." buttons {"Cancel", "Get Python"} default button "Get Python" with title "PyEditor" with icon caution)' 2>/dev/null)
[ "$answer" = "Get Python" ] && open "https://www.python.org/downloads/macos/"
exit 1
