#!/bin/sh
# Copies the files PyEditor needs to run into one folder. Used by every installer
# build (Flatpak, .deb, Mac), so they all ship exactly the same app.
#   sh packaging/stage.sh /path/to/folder
set -e
SRC="$(cd "$(dirname "$0")/.." && pwd)"
DEST="$1"
[ -n "$DEST" ] || { echo "usage: stage.sh DEST" >&2; exit 1; }
mkdir -p "$DEST/data"
cp "$SRC"/*.py "$DEST/"
cp -r "$SRC/examples" "$DEST/"
cp "$SRC/data/pyeditor.png" "$SRC"/data/splash-logo*.png "$SRC"/data/requirements-*.txt "$DEST/data/"
cp -r "$SRC/data/icons" "$DEST/data/"
cp "$SRC/LICENSE" "$SRC/SECURITY.md" "$SRC/README.md" "$SRC/CHANGELOG.md" "$SRC/EXTENSIONS.md" \
   "$SRC/HOW-TO-CHANGE-THEMES.txt" "$SRC/theme-template.json" "$DEST/"
find "$DEST" -name __pycache__ -prune -exec rm -rf {} +
chmod 755 "$DEST/pyeditor.py"
