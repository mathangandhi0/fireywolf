#!/usr/bin/env bash
set -euo pipefail

rm -rf "$HOME/.local/share/themes/FireyWolf"
rm -rf "$HOME/.local/share/fireywolf"
rm -f "$HOME/.local/bin/fireywolf-configurator"
rm -f "$HOME/.local/share/applications/io.github.mathangandhi0.FireyWolfConfigurator.desktop"

for css_file in "$HOME/.config/gtk-3.0/gtk.css" "$HOME/.config/gtk-4.0/gtk.css"; do
  if [[ -f "${css_file}.bak" ]]; then
    mv "${css_file}.bak" "$css_file"
  else
    rm -f "$css_file"
  fi
done

if command -v update-desktop-database >/dev/null 2>&1; then
  update-desktop-database "$HOME/.local/share/applications" || true
fi

echo "FireyWolf uninstalled. Switch back to the Default theme in GNOME Tweaks."
