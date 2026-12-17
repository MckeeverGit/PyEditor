#!/bin/sh
# Adds PyEditor to your app menu (just for you, no sudo needed for that part).
# It runs straight from this folder, so updates to pyeditor.py take effect
# right away. If you move this folder, run this script again.
set -e
HERE="$(cd "$(dirname "$0")" && pwd)"
APPS="$HOME/.local/share/applications"
ICONS="$HOME/.local/share/icons/hicolor"
BIN="$HOME/.local/bin"

mkdir -p "$APPS" "$ICONS" "$BIN"
chmod +x "$HERE/pyeditor.py"
ln -sf "$HERE/pyeditor.py" "$BIN/pyeditor"
# the app icon in every size the desktop uses (16x16 ... 512x512)
cp -r "$HERE/data/icons/hicolor/." "$ICONS/"
rm -f "$ICONS/scalable/apps/pyeditor.svg"   # the old icon, from before the new logo
sed "s|^Exec=.*|Exec=\"$HERE/pyeditor.py\" %F|" "$HERE/data/pyeditor.desktop" > "$APPS/pyeditor.desktop"
chmod +x "$APPS/pyeditor.desktop"

update-desktop-database "$APPS" 2>/dev/null || true
gtk-update-icon-cache -f -t "$ICONS" 2>/dev/null || true
echo "PyEditor installed. Find it in your app menu, or type: pyeditor"

# Claude panel: Anthropic's library plus keyring (which keeps API keys encrypted), and
# Ruff (Edit > Format Document for Python), in
# PyEditor's own folder so nothing system-wide changes. PyEditor also does this itself
# the first time you click "Sign in with Claude", so it's fine if this step fails.
PYLIB="${XDG_DATA_HOME:-$HOME/.local/share}/pyeditor/pylib"
if python3 -m pip --version >/dev/null 2>&1; then
    echo "Setting up the Claude panel (about a minute)..."
    # exact versions with checksums: pip refuses anything that doesn't match
    python3 -m pip install --quiet --disable-pip-version-check --upgrade --require-hashes \
        --only-binary=:all: --target "$PYLIB" \
        -r "$HERE/data/requirements-claude.txt" -r "$HERE/data/requirements-ruff.txt" \
        && echo "Claude panel ready." \
        || echo "Claude setup didn't finish. PyEditor will try again when you sign in."
fi

# The questions below need someone at the keyboard; skip them otherwise.
[ -t 0 ] || exit 0

# Optional: Node.js lets PyEditor run and check JavaScript files.
if ! command -v node >/dev/null 2>&1 && command -v apt-get >/dev/null 2>&1; then
    printf "\nInstall Node.js so PyEditor can run and check JavaScript? [Y/n] "
    read -r answer
    case "$answer" in
        [Nn]*) echo "Skipped. You can install it later from PyEditor's Run menu." ;;
        *) { sudo apt-get -o DPkg::Lock::Timeout=120 update; sudo apt-get -o DPkg::Lock::Timeout=120 install -y nodejs; } \
               || echo "Node.js wasn't installed. You can try again from PyEditor's Run menu." ;;
    esac
fi

# Optional (Linux + GNOME on Wayland only): sharp text on scaled screens.
if [ "$XDG_SESSION_TYPE" = "wayland" ] &&
   current=$(gsettings get org.gnome.mutter.wayland xwayland-scaling-factor 2>/dev/null) &&
   [ "$current" = "1.0" ]; then
    printf "\nMake PyEditor's text sharp on scaled screens (e.g. 150%%)?\n"
    printf "This changes a GNOME setting that also affects other X11 apps. [y/N] "
    read -r answer
    case "$answer" in
        [Yy]*) gsettings set org.gnome.mutter.wayland xwayland-scaling-factor 0 &&
               echo "Done. To undo: gsettings set org.gnome.mutter.wayland xwayland-scaling-factor 1.0" ;;
    esac
fi
