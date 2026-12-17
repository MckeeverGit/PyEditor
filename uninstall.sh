#!/bin/sh
# Removes PyEditor from the app menu. Your settings, themes and extensions in
# ~/.config/pyeditor are kept; delete that folder too if you want them gone.
rm -f "$HOME/.local/share/applications/pyeditor.desktop" \
      "$HOME/.local/share/icons/hicolor/scalable/apps/pyeditor.svg" \
      "$HOME"/.local/share/icons/hicolor/*/apps/pyeditor.png \
      "$HOME/.local/bin/pyeditor"
update-desktop-database "$HOME/.local/share/applications" 2>/dev/null || true
echo "PyEditor removed from the app menu."
