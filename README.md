# FireyWolf

A dark, minimalist GNOME theme setup featuring `#18181A` backgrounds, dynamic
`1px` GNOME system accent borders (`-st-accent-color` / `@accent_bg_color`),
Firefox-style gradient headerbars, and clean transparent hover states.

## Requirements

- GNOME 47+
- **User Themes** GNOME Shell extension
- **P7 Borders** GNOME Shell extension

**Dash to Panel** and **ArcMenu** are optional. Their theme rules are harmless
when those extensions are not installed.

## Install

```sh
git clone https://github.com/mathangandhi0/fireywolf.git
cd fireywolf
./install.sh
```

In GNOME Tweaks, select **FireyWolf** for Shell and Legacy Applications, then
restart Nautilus with `nautilus -q`.

The installer imports `p7-borders.dconf` when `dconf` is available. That file
is currently empty because `dconf` was unavailable when this project was
prepared; export your P7 Borders settings into it if you want to include them.

## Uninstall

```sh
./uninstall.sh
```

In GNOME Tweaks, switch Shell and Legacy Applications back to **Default**.

## Screenshots

_Drop screenshots here._
