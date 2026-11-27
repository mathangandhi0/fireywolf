#!/usr/bin/env bash
set -eu

project_dir="$(cd -- "$(dirname -- "$0")" && pwd)"
theme_dir="$HOME/.local/share/themes/FireyWolf"
gtk_dir="$HOME/.config/gtk-4.0"
gtk_css="$gtk_dir/gtk.css"

mkdir -p "$HOME/.local/share/themes" "$gtk_dir"

if [ -f "$gtk_css" ]; then
  cp "$gtk_css" "$gtk_css.bak"
  printf 'Backed up existing GTK CSS to %s\n' "$gtk_css.bak"
fi

cp -R "$project_dir/FireyWolf" "$theme_dir"
cp "$project_dir/gtk-4.0/gtk.css" "$gtk_css"

if command -v dconf >/dev/null 2>&1; then
  dconf load /org/gnome/shell/extensions/p7-borders/ < "$project_dir/p7-borders.dconf"
else
  printf 'dconf is unavailable; skipped P7 Borders settings import.\n'
fi

printf '\nFireyWolf is installed.\n'
printf 'In GNOME Tweaks, select FireyWolf for Shell and Legacy Applications.\n'
printf 'Restart Nautilus to apply GTK changes: nautilus -q\n'
