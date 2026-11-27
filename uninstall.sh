#!/usr/bin/env bash
set -eu

rm -rf "$HOME/.local/share/themes/FireyWolf"

gtk_css="$HOME/.config/gtk-4.0/gtk.css"
if [ -f "$gtk_css.bak" ]; then
  mv -f "$gtk_css.bak" "$gtk_css"
  printf 'Restored GTK CSS from %s\n' "$gtk_css.bak"
else
  rm -f "$gtk_css"
  printf 'Removed %s (no backup was found).\n' "$gtk_css"
fi

printf 'In GNOME Tweaks, switch Shell and Legacy Applications back to Default.\n'
