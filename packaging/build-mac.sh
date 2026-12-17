#!/bin/sh
# Builds dist/PyEditor-VERSION-mac.zip containing PyEditor.app, for macOS 11 or newer.
# Runs on Linux or a Mac. Needs python3 with Pillow (for the app icon).
# On the Mac, PyEditor uses Python from python.org (its installer includes Tk);
# if that's missing, the app says so and offers the download page.
set -e
SRC="$(cd "$(dirname "$0")/.." && pwd)"
VERSION="$(sed -n 's/^APP_VERSION = "\(.*\)"/\1/p' "$SRC/pyeditor.py")"
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT
APP="$WORK/PyEditor.app"

sh "$SRC/packaging/stage.sh" "$APP/Contents/Resources/app"
mkdir -p "$APP/Contents/MacOS"
cp "$SRC/packaging/mac/launcher.sh" "$APP/Contents/MacOS/PyEditor"
chmod 755 "$APP/Contents/MacOS/PyEditor"
sed "s/@VERSION@/$VERSION/g" "$SRC/packaging/mac/Info.plist" > "$APP/Contents/Info.plist"
printf 'APPL????' > "$APP/Contents/PkgInfo"

mkdir -p "$SRC/dist"
OUT="$SRC/dist/PyEditor-$VERSION-mac.zip"
python3 - "$SRC" "$APP" "$OUT" <<'PY'
import os, sys, zipfile
from PIL import Image
src, app, out = sys.argv[1:]
icon = Image.open(os.path.join(src, "data/icons/hicolor/512x512/apps/pyeditor.png")).convert("RGBA")
icon.save(os.path.join(app, "Contents/Resources/PyEditor.icns"))
# zip it keeping the launcher's "can run" permission (macOS's Archive Utility honours it)
with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
    base = os.path.dirname(app)
    for folder, dirs, files in os.walk(app):
        dirs.sort()
        rel = os.path.relpath(folder, base)
        info = zipfile.ZipInfo(rel + "/")
        info.external_attr = (0o40755 << 16) | 0x10
        z.writestr(info, "")
        for name in sorted(files):
            path = os.path.join(folder, name)
            info = zipfile.ZipInfo.from_file(path, os.path.relpath(path, base))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.create_system = 3          # Unix, so the permissions are read
            with open(path, "rb") as f:
                z.writestr(info, f.read())
PY
echo "Built $OUT"
