#!/bin/sh
# Builds dist/pyeditor_VERSION_all.deb, an installer for Ubuntu and Debian.
# Install it on another machine with:  sudo apt install ./pyeditor_VERSION_all.deb
# (apt also installs Python's Tk support if it's missing, and python3-venv for the
# Packages tab.)
set -e
SRC="$(cd "$(dirname "$0")/.." && pwd)"
VERSION="$(sed -n 's/^APP_VERSION = "\(.*\)"/\1/p' "$SRC/pyeditor.py")"
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT
ROOT="$WORK/pyeditor"

sh "$SRC/packaging/stage.sh" "$ROOT/opt/pyeditor"
mkdir -p "$ROOT/usr/bin" "$ROOT/usr/share/applications" "$ROOT/usr/share/icons" "$ROOT/DEBIAN"
ln -s /opt/pyeditor/pyeditor.py "$ROOT/usr/bin/pyeditor"
cp "$SRC/data/pyeditor.desktop" "$ROOT/usr/share/applications/pyeditor.desktop"
cp -r "$SRC/data/icons/hicolor" "$ROOT/usr/share/icons/"

mkdir -p "$ROOT/usr/share/doc/pyeditor"
cat > "$ROOT/usr/share/doc/pyeditor/copyright" <<COPYRIGHT
Format: https://www.debian.org/doc/packaging-manuals/copyright-format/1.0/
Upstream-Name: PyEditor
Source: https://github.com/MckeeverGit/PyEditor

Files: *
Copyright: 2026 William McKeever
License: GPL-3.0+
 On Debian systems, the full text of the GNU General Public License version 3
 can be found in /usr/share/common-licenses/GPL-3, and in /opt/pyeditor/LICENSE.
COPYRIGHT
chmod -R u=rwX,go=rX "$ROOT"
cat > "$ROOT/DEBIAN/control" <<CONTROL
Package: pyeditor
Version: $VERSION
Section: devel
Priority: optional
Architecture: all
Depends: python3 (>= 3.10), python3-tk
Recommends: git, zenity, python3-pip, python3-venv
Installed-Size: $(du -sk "$ROOT" | cut -f1)
Maintainer: William McKeever <william.mckeever@proton.me>
Homepage: https://github.com/MckeeverGit/PyEditor
Description: simple, friendly code editor for learning Python
 PyEditor edits and runs Python, HTML, CSS, JavaScript, JSON and Markdown, with
 color-coding, a debugger, snippets, formatting, a Git tab, a terminal and a
 built-in Claude panel for help while you learn.
CONTROL

mkdir -p "$SRC/dist"
OUT="$SRC/dist/pyeditor_${VERSION}_all.deb"
dpkg-deb --build --root-owner-group -Zxz "$ROOT" "$OUT" >/dev/null
echo "Built $OUT"
