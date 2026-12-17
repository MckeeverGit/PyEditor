#!/bin/sh
# Builds dist/PyEditor-VERSION.flatpak, a single file you can copy to another Linux
# machine and install with:  flatpak install --user PyEditor-VERSION.flatpak
# Needs flatpak, plus (once):
#   flatpak install --user flathub org.flatpak.Builder org.freedesktop.Sdk//25.08 org.freedesktop.Platform//25.08
# The first build takes several minutes (it compiles Python); later ones reuse it.
set -e
SRC="$(cd "$(dirname "$0")/.." && pwd)"
VERSION="$(sed -n 's/^APP_VERSION = "\(.*\)"/\1/p' "$SRC/pyeditor.py")"
ID=io.github.mckeevergit.PyEditor
FP="$SRC/packaging/flatpak"
cd "$FP"
flatpak run org.flatpak.Builder --force-clean --disable-rofiles-fuse \
    --state-dir="$FP/.flatpak-builder" --repo="$FP/repo" "$FP/build" "$FP/$ID.yml"
mkdir -p "$SRC/dist"
flatpak build-bundle --runtime-repo=https://dl.flathub.org/repo/flathub.flatpakrepo \
    "$FP/repo" "$SRC/dist/PyEditor-$VERSION.flatpak" "$ID"
echo "Built $SRC/dist/PyEditor-$VERSION.flatpak"
