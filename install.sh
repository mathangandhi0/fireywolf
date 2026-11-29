#!/usr/bin/env bash
set -euo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

THEME_DEST="$HOME/.local/share/themes/FireyWolf"
APP_DEST="$HOME/.local/share/fireywolf"
BIN_DIR="$HOME/.local/bin"
APPS_DIR="$HOME/.local/share/applications"
CONFIG_DIR="$HOME/.config/fireywolf"
GTK3_DIR="$HOME/.config/gtk-3.0"
GTK4_DIR="$HOME/.config/gtk-4.0"

echo "Installing FireyWolf theme and configurator..."

# 1. Back up existing GTK stylesheets — only when no .bak already exists so
#    the original pre-FireyWolf file is never overwritten on reinstall.
for css_file in "$GTK3_DIR/gtk.css" "$GTK4_DIR/gtk.css"; do
  if [[ -f "$css_file" && ! -f "${css_file}.bak" ]]; then
    cp "$css_file" "${css_file}.bak"
  fi
done

# 2. Install GNOME Shell & GTK 3 theme
mkdir -p "$HOME/.local/share/themes"
rm -rf "$THEME_DEST"
cp -r "$REPO_DIR/FireyWolf" "$THEME_DEST"

# 3. Install GTK 3 and GTK 4 stylesheets
mkdir -p "$GTK3_DIR" "$GTK4_DIR"
if [[ -f "$REPO_DIR/FireyWolf/gtk-3.0/gtk.css" ]]; then
  cp "$REPO_DIR/FireyWolf/gtk-3.0/gtk.css" "$GTK3_DIR/gtk.css"
fi
if [[ -f "$REPO_DIR/gtk-4.0/gtk.css" ]]; then
  cp "$REPO_DIR/gtk-4.0/gtk.css" "$GTK4_DIR/gtk.css"
fi

# 4. Seed default config.json if user doesn't already have one
mkdir -p "$CONFIG_DIR"
if [[ ! -f "$CONFIG_DIR/config.json" && -f "$REPO_DIR/config.json" ]]; then
  cp "$REPO_DIR/config.json" "$CONFIG_DIR/config.json"
fi

# 5. Load P7 Borders dconf settings if available and file is non-empty
if command -v dconf > /dev/null 2>&1 && [[ -s "$REPO_DIR/p7-borders.dconf" ]]; then
  dconf load /org/gnome/shell/extensions/p7-borders/ < "$REPO_DIR/p7-borders.dconf" || true
fi

# 6. Install Python configurator files to ~/.local/share/fireywolf
mkdir -p "$APP_DEST" "$BIN_DIR" "$APPS_DIR"
cp "$REPO_DIR/fireywolf_backend.py" "$APP_DEST/"
cp "$REPO_DIR/fireywolf_configurator.py" "$APP_DEST/"

# 7. Create executable launcher in ~/.local/bin/fireywolf-configurator
# APP_DEST is expanded at install-time so the launcher has an absolute path
# and is not sensitive to repo location at runtime.
_app_dest="$APP_DEST"
cat > "$BIN_DIR/fireywolf-configurator" << 'LAUNCHER_EOF'
#!/usr/bin/env bash
set -euo pipefail
LAUNCHER_EOF
# Append the lines that need variable expansion at install time
printf 'export PYTHONPATH="%s${PYTHONPATH:+:$PYTHONPATH}"\n' "$_app_dest" >> "$BIN_DIR/fireywolf-configurator"
printf 'exec python3 "%s/fireywolf_configurator.py" "$@"\n' "$_app_dest" >> "$BIN_DIR/fireywolf-configurator"
chmod +x "$BIN_DIR/fireywolf-configurator"

# 8. Create XDG desktop entry with resolved absolute path
cat > "$APPS_DIR/io.github.mathangandhi0.FireyWolfConfigurator.desktop" << DESKTOP_EOF
[Desktop Entry]
Type=Application
Name=FireyWolf Configurator
Comment=Customize FireyWolf GNOME theme borders, colors, and headerbars
Exec=$BIN_DIR/fireywolf-configurator
Icon=preferences-desktop-theme
Terminal=false
Categories=Settings;DesktopSettings;GTK;
StartupNotify=true
StartupWMClass=io.github.mathangandhi0.FireyWolfConfigurator
DESKTOP_EOF

if command -v update-desktop-database > /dev/null 2>&1; then
  update-desktop-database "$APPS_DIR" || true
fi

# 9. Configure Qt6ct environment variable if qt6ct is installed
if command -v qt6ct > /dev/null 2>&1; then
  ENV_DIR="$HOME/.config/environment.d"
  mkdir -p "$ENV_DIR"
  if [[ ! -f "$ENV_DIR/qt6ct.conf" ]]; then
    echo "QT_QPA_PLATFORMTHEME=qt6ct" > "$ENV_DIR/qt6ct.conf"
  fi
fi

# 10. Automatically apply all FireyWolf settings (GTK 3/4, Shell, Qt6/qbtheme, P7 Borders)
if command -v python3 > /dev/null 2>&1; then
  echo "Applying FireyWolf settings..."
  PYTHONPATH="$APP_DEST${PYTHONPATH:+:$PYTHONPATH}" python3 -c \
    "from fireywolf_backend import FireyWolfManager; m = FireyWolfManager(); cfg = m.load_config(); print('\n'.join(m.apply(cfg)))" || true
fi

# 11. Set GNOME Shell User Theme to FireyWolf if schema is available
if command -v gsettings > /dev/null 2>&1; then
  gsettings set org.gnome.shell.extensions.user-theme name 'FireyWolf' 2>/dev/null || true
fi

echo ""
echo "Installation complete! All FireyWolf settings have been applied."
echo "1. Open GNOME Tweaks -> Appearance if you need to verify Shell ('FireyWolf') or Legacy Applications."
echo "2. Open 'FireyWolf Configurator' from your application menu to customize borders, radius, and colors."
echo "3. For qBittorrent: Tools -> Preferences -> Behavior -> Custom UI Theme -> ~/.config/fireywolf/FireyWolf.qbtheme"
echo "4. Log out and log back in if GNOME Shell / environment.d changes need a session reload."
