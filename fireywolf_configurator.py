from __future__ import annotations

import sys
from pathlib import Path

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
gi.require_version("Gdk", "4.0")

from gi.repository import Adw, Gdk, Gtk

from fireywolf_backend import (
    PRESETS,
    FireyWolfConfig,
    FireyWolfManager,
    GradientStop,
)

COLOR_MODES = ["accent", "custom"]
HEADERBAR_MODES = ["firefox-gradient", "solid-base", "accent-tint"]
BACKDROP_MODES = ["solid-base", "dimmed-gradient"]


def _rgba_to_hex(rgba: Gdk.RGBA) -> str:
    r = max(0, min(255, round(rgba.red * 255)))
    g = max(0, min(255, round(rgba.green * 255)))
    b = max(0, min(255, round(rgba.blue * 255)))
    return f"#{r:02X}{g:02X}{b:02X}"


def _hex_to_rgba(hex_str: str) -> Gdk.RGBA:
    rgba = Gdk.RGBA()
    if not rgba.parse(hex_str):
        rgba.parse("#18181A")
    return rgba


class FireyWolfWindow(Adw.ApplicationWindow):
    def __init__(self, app: Adw.Application, manager: FireyWolfManager) -> None:
        super().__init__(application=app, title="FireyWolf Configurator")
        self.manager = manager
        self.config: FireyWolfConfig = self.manager.load_config()
        self._syncing_ui = False

        self.set_default_size(640, 760)
        self._build_ui()
        self._load_config_into_ui()

    def _build_ui(self) -> None:
        self.toast_overlay = Adw.ToastOverlay()
        self.set_content(self.toast_overlay)

        toolbar_view = Adw.ToolbarView()
        self.toast_overlay.set_child(toolbar_view)

        header = Adw.HeaderBar()
        toolbar_view.add_top_bar(header)

        # Preset dropdown in headerbar
        preset_labels = [
            "FireyWolf Default",
            "Sharp Minimal",
            "Borderless Clean",
            "Custom",
        ]
        self.preset_combo = Gtk.ComboBoxText()
        for label in preset_labels:
            self.preset_combo.append_text(label)
        self.preset_combo.set_tooltip_text("Select a preset")
        self.preset_combo.connect("changed", self._on_preset_changed)
        header.pack_start(self.preset_combo)

        preview_btn = Gtk.Button(label="Preview CSS")
        preview_btn.connect("clicked", self._on_preview_clicked)
        header.pack_end(preview_btn)

        apply_btn = Gtk.Button(label="Apply")
        apply_btn.add_css_class("suggested-action")
        apply_btn.connect("clicked", self._on_apply_clicked)
        header.pack_end(apply_btn)

        # Preferences page inside a scrolled container
        page = Adw.PreferencesPage()
        toolbar_view.set_content(page)

        # --- Group 1: Borders & Corners ---
        borders_group = Adw.PreferencesGroup(
            title="Borders & Corners",
            description="Control border width, corner radius, and accent color behavior.",
        )
        page.add(borders_group)

        self.width_row = Adw.SpinRow.new_with_range(0, 8, 1)
        self.width_row.set_title("Border Width (px)")
        self.width_row.set_subtitle("0 disables borders; 1px matches minimalist framing")
        self.width_row.connect("changed", self._on_field_changed)
        borders_group.add(self.width_row)

        self.radius_row = Adw.SpinRow.new_with_range(0, 24, 1)
        self.radius_row.set_title("Corner Radius (px)")
        self.radius_row.set_subtitle("Rounded radius for popovers, menus, dialogs, and P7/Shell borders")
        self.radius_row.connect("changed", self._on_field_changed)
        borders_group.add(self.radius_row)

        self.color_mode_row = Adw.ComboRow(title="Border Color Source")
        self.color_mode_row.set_model(
            Gtk.StringList.new(["System Accent", "Custom Hex Color"])
        )
        self.color_mode_row.connect("notify::selected", self._on_color_mode_changed)
        borders_group.add(self.color_mode_row)

        self.custom_color_btn = Gtk.ColorButton()
        self.custom_color_row = Adw.ActionRow(
            title="Custom Border Color",
            subtitle="Used when Border Color Source is set to Custom Hex Color",
        )
        self.custom_color_row.add_suffix(self.custom_color_btn)
        self.custom_color_btn.connect("color-set", self._on_field_changed)
        borders_group.add(self.custom_color_row)

        self.sync_p7_row = Adw.SwitchRow(
            title="Sync with P7 Borders",
            subtitle="Sync width, radius, margin, and color to P7 Borders via dconf on Apply",
        )
        self.sync_p7_row.connect("notify::active", self._on_sync_p7_changed)
        borders_group.add(self.sync_p7_row)

        self.p7_margin_row = Adw.SpinRow.new_with_range(-12, 12, 1)
        self.p7_margin_row.set_title("P7 Borders Margin (px)")
        self.p7_margin_row.set_subtitle("Negative values (e.g. -2) pull P7 borders inward if edges look thin/clipped")
        self.p7_margin_row.connect("changed", self._on_field_changed)
        borders_group.add(self.p7_margin_row)

        # --- Group 2: Surfaces & Headerbar ---
        surfaces_group = Adw.PreferencesGroup(
            title="Surfaces & Headerbar",
            description="Configure dark base surfaces and headerbar gradient styling.",
        )
        page.add(surfaces_group)

        self.base_bg_btn = Gtk.ColorButton()
        base_bg_row = Adw.ActionRow(
            title="Base Surface Color",
            subtitle="Primary dark background surface (default #18181A)",
        )
        base_bg_row.add_suffix(self.base_bg_btn)
        self.base_bg_btn.connect("color-set", self._on_field_changed)
        surfaces_group.add(base_bg_row)

        self.headerbar_mode_row = Adw.ComboRow(title="Headerbar Style")
        self.headerbar_mode_row.set_model(
            Gtk.StringList.new(["Firefox Gradient", "Solid Base", "Accent Tint"])
        )
        self.headerbar_mode_row.connect("notify::selected", self._on_headerbar_mode_changed)
        surfaces_group.add(self.headerbar_mode_row)

        self.solid_hb_btn = Gtk.ColorButton()
        self.solid_hb_row = Adw.ActionRow(
            title="Solid Headerbar Color",
            subtitle="Used when Headerbar Style is set to Solid Base",
        )
        self.solid_hb_row.add_suffix(self.solid_hb_btn)
        self.solid_hb_btn.connect("color-set", self._on_field_changed)
        surfaces_group.add(self.solid_hb_row)

        # Four gradient stop pickers for Firefox-style horizontal gradient
        self.stop_rows: list[tuple[Adw.ActionRow, Gtk.ColorButton, str]] = []
        default_positions = ["0%", "35%", "75%", "100%"]
        for pos in default_positions:
            btn = Gtk.ColorButton()
            row = Adw.ActionRow(
                title=f"Gradient Stop ({pos})",
                subtitle="Horizontal gradient color stop",
            )
            row.add_suffix(btn)
            btn.connect("color-set", self._on_field_changed)
            surfaces_group.add(row)
            self.stop_rows.append((row, btn, pos))

        self.backdrop_mode_row = Adw.ComboRow(title="Unfocused Window Header")
        self.backdrop_mode_row.set_model(
            Gtk.StringList.new(["Solid Base", "Dimmed Gradient"])
        )
        self.backdrop_mode_row.connect("notify::selected", self._on_field_changed)
        surfaces_group.add(self.backdrop_mode_row)

        self.apply_menubar_row = Adw.SwitchRow(
            title="Apply Gradient to Menubars",
            subtitle="Style GTK 3 menubar elements alongside headerbars",
        )
        self.apply_menubar_row.connect("notify::active", self._on_field_changed)
        surfaces_group.add(self.apply_menubar_row)

        self.sidebar_tint_row = Adw.SwitchRow(
            title="Sidebar Accent Tint",
            subtitle="Apply subtle accent tint to left sidebars (Nautilus, Settings, Tweaks)",
        )
        self.sidebar_tint_row.connect("notify::active", self._on_field_changed)
        surfaces_group.add(self.sidebar_tint_row)

        # --- Group 3: Application Tweaks ---
        apps_group = Adw.PreferencesGroup(
            title="Application Overrides",
            description="Application-specific behavior and reload actions.",
        )
        page.add(apps_group)

        self.gimp_gradient_row = Adw.SwitchRow(
            title="GIMP Header & Menubar Gradient",
            subtitle="Include window.gimp-window rules in GTK 3 CSS",
        )
        self.gimp_gradient_row.connect("notify::active", self._on_field_changed)
        apps_group.add(self.gimp_gradient_row)

        self.restart_nautilus_row = Adw.SwitchRow(
            title="Restart Nautilus on Apply",
            subtitle="Run nautilus -q after applying so file manager windows refresh",
        )
        self.restart_nautilus_row.connect("notify::active", self._on_field_changed)
        apps_group.add(self.restart_nautilus_row)

        self.qt_qss_row = Adw.SwitchRow(
            title="Qt 6 StyleSheet (Whatsie, qBittorrent)",
            subtitle="Generate fireywolf.qss, FireyWolf.qbtheme (qBittorrent), and sync qt6ct.conf",
        )
        self.qt_qss_row.connect("notify::active", self._on_field_changed)
        apps_group.add(self.qt_qss_row)

    def _load_config_into_ui(self) -> None:
        self._syncing_ui = True
        try:
            preset_map = {
                "fireywolf-default": 0,
                "sharp-minimal": 1,
                "borderless-clean": 2,
            }
            self.preset_combo.set_active(preset_map.get(self.config.preset, 3))

            self.width_row.set_value(float(self.config.borders.width_px))
            self.radius_row.set_value(float(self.config.borders.radius_px))

            mode_idx = 1 if self.config.borders.color_mode == "custom" else 0
            self.color_mode_row.set_selected(mode_idx)
            self.custom_color_btn.set_rgba(_hex_to_rgba(self.config.borders.custom_color))
            self.custom_color_row.set_sensitive(mode_idx == 1)

            self.sync_p7_row.set_active(self.config.borders.sync_p7_borders)
            self.p7_margin_row.set_value(float(self.config.borders.p7_margin_px))
            self.p7_margin_row.set_sensitive(self.config.borders.sync_p7_borders)
            self.base_bg_btn.set_rgba(_hex_to_rgba(self.config.surfaces.base_bg))

            hb_idx = (
                HEADERBAR_MODES.index(self.config.headerbar.mode)
                if self.config.headerbar.mode in HEADERBAR_MODES
                else 0
            )
            self.headerbar_mode_row.set_selected(hb_idx)
            self.solid_hb_btn.set_rgba(_hex_to_rgba(self.config.headerbar.solid_color))
            self.solid_hb_row.set_sensitive(hb_idx == 1)

            stops = self.config.headerbar.gradient_stops
            for i, (row, btn, _) in enumerate(self.stop_rows):
                stop_color = stops[i].color if i < len(stops) else "#262038"
                btn.set_rgba(_hex_to_rgba(stop_color))
                row.set_sensitive(hb_idx == 0)

            bd_idx = (
                BACKDROP_MODES.index(self.config.surfaces.backdrop_mode)
                if self.config.surfaces.backdrop_mode in BACKDROP_MODES
                else 0
            )
            self.backdrop_mode_row.set_selected(bd_idx)
            self.apply_menubar_row.set_active(self.config.headerbar.apply_to_menubar)
            self.sidebar_tint_row.set_active(self.config.surfaces.sidebar_accent_tint)

            self.gimp_gradient_row.set_active(self.config.app_overrides.gimp_gradient)
            self.restart_nautilus_row.set_active(
                self.config.app_overrides.restart_nautilus_on_apply
            )
            self.qt_qss_row.set_active(self.config.app_overrides.qt_qss)
        finally:
            self._syncing_ui = False

    def _collect_config_from_ui(self) -> FireyWolfConfig:
        color_mode = COLOR_MODES[self.color_mode_row.get_selected()]
        hb_mode = HEADERBAR_MODES[self.headerbar_mode_row.get_selected()]
        bd_mode = BACKDROP_MODES[self.backdrop_mode_row.get_selected()]

        stops: list[GradientStop] = []
        for _, btn, pos in self.stop_rows:
            stops.append(GradientStop(pos=pos, color=_rgba_to_hex(btn.get_rgba())))

        preset_idx = self.preset_combo.get_active()
        preset_keys = ["fireywolf-default", "sharp-minimal", "borderless-clean", "custom"]
        preset_name = preset_keys[preset_idx] if 0 <= preset_idx < len(preset_keys) else "custom"

        data = self.config.to_dict()
        data["preset"] = preset_name
        data["borders"] = {
            "width_px": int(self.width_row.get_value()),
            "radius_px": int(self.radius_row.get_value()),
            "color_mode": color_mode,
            "custom_color": _rgba_to_hex(self.custom_color_btn.get_rgba()),
            "sync_p7_borders": self.sync_p7_row.get_active(),
            "p7_margin_px": int(self.p7_margin_row.get_value()),
        }
        data["surfaces"] = {
            "base_bg": _rgba_to_hex(self.base_bg_btn.get_rgba()),
            "backdrop_mode": bd_mode,
            "sidebar_accent_tint": self.sidebar_tint_row.get_active(),
        }
        data["headerbar"] = {
            "mode": hb_mode,
            "gradient_stops": [{"pos": s.pos, "color": s.color} for s in stops],
            "solid_color": _rgba_to_hex(self.solid_hb_btn.get_rgba()),
            "apply_to_menubar": self.apply_menubar_row.get_active(),
        }
        data["app_overrides"] = {
            "gimp_gradient": self.gimp_gradient_row.get_active(),
            "restart_nautilus_on_apply": self.restart_nautilus_row.get_active(),
            "qt_qss": self.qt_qss_row.get_active(),
        }
        return FireyWolfConfig.from_dict(data)

    def _on_preset_changed(self, combo: Gtk.ComboBoxText) -> None:
        if self._syncing_ui:
            return
        idx = combo.get_active()
        keys = list(PRESETS.keys())
        if 0 <= idx < len(keys):
            current = self._collect_config_from_ui()
            self.config = self.manager.apply_preset(current, keys[idx])
            self._load_config_into_ui()
            self.toast_overlay.add_toast(
                Adw.Toast.new(f"Loaded preset: {keys[idx]} (click Apply to write)")
            )

    def _on_sync_p7_changed(self, *_args) -> None:
        if self._syncing_ui:
            return
        self.p7_margin_row.set_sensitive(self.sync_p7_row.get_active())
        self._on_field_changed()

    def _on_color_mode_changed(self, *_args) -> None:
        if self._syncing_ui:
            return
        is_custom = self.color_mode_row.get_selected() == 1
        self.custom_color_row.set_sensitive(is_custom)
        self._on_field_changed()

    def _on_headerbar_mode_changed(self, *_args) -> None:
        if self._syncing_ui:
            return
        hb_idx = self.headerbar_mode_row.get_selected()
        self.solid_hb_row.set_sensitive(hb_idx == 1)
        for row, _, _ in self.stop_rows:
            row.set_sensitive(hb_idx == 0)
        self._on_field_changed()

    def _on_field_changed(self, *_args) -> None:
        if self._syncing_ui:
            return
        self.config = self._collect_config_from_ui()
        if self.preset_combo.get_active() != 3:
            self._syncing_ui = True
            self.preset_combo.set_active(3)
            self.config.preset = "custom"
            self._syncing_ui = False

    def _on_preview_clicked(self, _button: Gtk.Button) -> None:
        cfg = self._collect_config_from_ui()
        rendered = self.manager.render_all(cfg)
        preview_text = (
            "=== GTK 3 (~/.config/gtk-3.0/gtk.css) ===\n"
            f"{rendered['gtk3']}\n"
            "=== GTK 4 (~/.config/gtk-4.0/gtk.css) ===\n"
            f"{rendered['gtk4']}\n"
            "=== GNOME Shell (~/.local/share/themes/FireyWolf/gnome-shell/gnome-shell.css) ===\n"
            f"{rendered['shell']}\n"
            "=== Qt 6 QSS (~/.config/fireywolf/fireywolf.qss) ===\n"
            f"{rendered['qss']}"
        )

        dialog = Adw.Window(transient_for=self, modal=True, title="Generated CSS Preview")
        dialog.set_default_size(680, 520)

        view = Adw.ToolbarView()
        dialog.set_content(view)
        view.add_top_bar(Adw.HeaderBar())

        scroller = Gtk.ScrolledWindow()
        text_view = Gtk.TextView(editable=False, monospace=True)
        text_view.set_margin_top(12)
        text_view.set_margin_bottom(12)
        text_view.set_margin_start(12)
        text_view.set_margin_end(12)
        text_view.get_buffer().set_text(preview_text)
        scroller.set_child(text_view)
        view.set_content(scroller)
        dialog.present()

    def _on_apply_clicked(self, _button: Gtk.Button) -> None:
        cfg = self._collect_config_from_ui()
        self.config = cfg
        notes = self.manager.apply(cfg)
        summary = notes[0] if notes else "Applied FireyWolf settings."
        self.toast_overlay.add_toast(Adw.Toast.new(summary))


class FireyWolfApp(Adw.Application):
    def __init__(self) -> None:
        super().__init__(application_id="io.github.mathangandhi0.FireyWolfConfigurator")
        self.manager = FireyWolfManager()

    def do_activate(self) -> None:
        win = self.get_active_window()
        if not win:
            win = FireyWolfWindow(self, self.manager)
        win.present()


def main() -> int:
    app = FireyWolfApp()
    return app.run(sys.argv)


if __name__ == "__main__":
    raise SystemExit(main())
