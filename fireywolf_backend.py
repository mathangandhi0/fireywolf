from __future__ import annotations

import copy
import json
import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

HEX_COLOR_RE = re.compile(r"^#[0-9A-Fa-f]{6}$")
P7_BORDERS_PATH = "/org/gnome/shell/extensions/p7-borders/"


@dataclass
class GradientStop:
    pos: str
    color: str


@dataclass
class BordersConfig:
    width_px: int = 3
    radius_px: int = 14
    color_mode: str = "accent"  # "accent" | "custom"
    custom_color: str = "#7C5CFF"
    sync_p7_borders: bool = True
    p7_margin_px: int = -3


@dataclass
class SurfacesConfig:
    base_bg: str = "#18181A"
    backdrop_mode: str = "solid-base"  # "solid-base" | "dimmed-gradient"
    sidebar_accent_tint: bool = False


@dataclass
class HeaderbarConfig:
    mode: str = "firefox-gradient"  # "firefox-gradient" | "solid-base" | "accent-tint"
    gradient_stops: list[GradientStop] = field(
        default_factory=lambda: [
            GradientStop(pos="0%", color="#262038"),
            GradientStop(pos="35%", color="#2B2538"),
            GradientStop(pos="75%", color="#3A252B"),
            GradientStop(pos="100%", color="#442624"),
        ]
    )
    solid_color: str = "#18181A"
    apply_to_menubar: bool = True


@dataclass
class AppOverridesConfig:
    gimp_gradient: bool = True
    restart_nautilus_on_apply: bool = True
    qt_qss: bool = True


@dataclass
class FireyWolfConfig:
    version: int = 1
    preset: str = "fireywolf-default"
    borders: BordersConfig = field(default_factory=BordersConfig)
    surfaces: SurfacesConfig = field(default_factory=SurfacesConfig)
    headerbar: HeaderbarConfig = field(default_factory=HeaderbarConfig)
    app_overrides: AppOverridesConfig = field(default_factory=AppOverridesConfig)

    def to_dict(self) -> dict[str, Any]:
        return {
            "version": self.version,
            "preset": self.preset,
            "borders": {
                "width_px": self.borders.width_px,
                "radius_px": self.borders.radius_px,
                "color_mode": self.borders.color_mode,
                "custom_color": self.borders.custom_color,
                "sync_p7_borders": self.borders.sync_p7_borders,
                "p7_margin_px": self.borders.p7_margin_px,
            },
            "surfaces": {
                "base_bg": self.surfaces.base_bg,
                "backdrop_mode": self.surfaces.backdrop_mode,
                "sidebar_accent_tint": self.surfaces.sidebar_accent_tint,
            },
            "headerbar": {
                "mode": self.headerbar.mode,
                "gradient_stops": [
                    {"pos": stop.pos, "color": stop.color}
                    for stop in self.headerbar.gradient_stops
                ],
                "solid_color": self.headerbar.solid_color,
                "apply_to_menubar": self.headerbar.apply_to_menubar,
            },
            "app_overrides": {
                "gimp_gradient": self.app_overrides.gimp_gradient,
                "restart_nautilus_on_apply": self.app_overrides.restart_nautilus_on_apply,
                "qt_qss": self.app_overrides.qt_qss,
            },
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "FireyWolfConfig":
        cfg = cls()
        cfg.version = int(data.get("version", 1))
        cfg.preset = str(data.get("preset", "custom"))

        borders = data.get("borders", {})
        cfg.borders.width_px = _clamp_int(borders.get("width_px", 3), 0, 8)
        cfg.borders.radius_px = _clamp_int(borders.get("radius_px", 14), 0, 24)
        color_mode = str(borders.get("color_mode", "accent"))
        cfg.borders.color_mode = color_mode if color_mode in {"accent", "custom"} else "accent"
        cfg.borders.custom_color = _validate_hex(borders.get("custom_color"), "#7C5CFF")
        cfg.borders.sync_p7_borders = bool(borders.get("sync_p7_borders", True))
        cfg.borders.p7_margin_px = _clamp_int(borders.get("p7_margin_px", -3), -12, 12)

        surfaces = data.get("surfaces", {})
        cfg.surfaces.base_bg = _validate_hex(surfaces.get("base_bg"), "#18181A")
        backdrop_mode = str(surfaces.get("backdrop_mode", "solid-base"))
        cfg.surfaces.backdrop_mode = (
            backdrop_mode if backdrop_mode in {"solid-base", "dimmed-gradient"} else "solid-base"
        )
        cfg.surfaces.sidebar_accent_tint = bool(surfaces.get("sidebar_accent_tint", False))

        headerbar = data.get("headerbar", {})
        hb_mode = str(headerbar.get("mode", "firefox-gradient"))
        cfg.headerbar.mode = (
            hb_mode if hb_mode in {"firefox-gradient", "solid-base", "accent-tint"} else "firefox-gradient"
        )
        cfg.headerbar.solid_color = _validate_hex(headerbar.get("solid_color"), cfg.surfaces.base_bg)
        cfg.headerbar.apply_to_menubar = bool(headerbar.get("apply_to_menubar", True))

        raw_stops = headerbar.get("gradient_stops")
        if isinstance(raw_stops, list) and raw_stops:
            parsed_stops: list[GradientStop] = []
            for item in raw_stops:
                if isinstance(item, dict):
                    pos = _sanitize_stop_pos(str(item.get("pos", "0%")))
                    color = _validate_hex(item.get("color"), "#262038")
                    parsed_stops.append(GradientStop(pos=pos, color=color))
            if parsed_stops:
                cfg.headerbar.gradient_stops = parsed_stops

        overrides = data.get("app_overrides", {})
        cfg.app_overrides.gimp_gradient = bool(overrides.get("gimp_gradient", True))
        cfg.app_overrides.restart_nautilus_on_apply = bool(
            overrides.get("restart_nautilus_on_apply", True)
        )
        cfg.app_overrides.qt_qss = bool(overrides.get("qt_qss", True))
        return cfg


PRESETS: dict[str, dict[str, Any]] = {
    "fireywolf-default": {
        "preset": "fireywolf-default",
        "borders": {"width_px": 3, "radius_px": 14, "color_mode": "accent", "p7_margin_px": -3},
        "surfaces": {"base_bg": "#18181A", "backdrop_mode": "solid-base"},
        "headerbar": {"mode": "firefox-gradient", "apply_to_menubar": True},
        "app_overrides": {"gimp_gradient": True, "qt_qss": True},
    },
    "sharp-minimal": {
        "preset": "sharp-minimal",
        "borders": {"width_px": 1, "radius_px": 0, "color_mode": "accent"},
        "surfaces": {"base_bg": "#18181A", "backdrop_mode": "solid-base"},
        "headerbar": {"mode": "solid-base", "apply_to_menubar": False},
        "app_overrides": {"gimp_gradient": False},
    },
    "borderless-clean": {
        "preset": "borderless-clean",
        "borders": {"width_px": 0, "radius_px": 8, "color_mode": "accent"},
        "surfaces": {"base_bg": "#18181A", "backdrop_mode": "solid-base"},
        "headerbar": {"mode": "firefox-gradient", "apply_to_menubar": True},
        "app_overrides": {"gimp_gradient": True},
    },
}


def _clamp_int(value: Any, minimum: int, maximum: int) -> int:
    try:
        ivalue = int(value)
    except (TypeError, ValueError):
        return minimum
    return max(minimum, min(maximum, ivalue))


def _validate_hex(value: Any, fallback: str) -> str:
    if isinstance(value, str) and HEX_COLOR_RE.match(value.strip()):
        return value.strip().upper()
    return fallback


def _sanitize_stop_pos(pos: str) -> str:
    cleaned = pos.strip()
    if re.fullmatch(r"\d{1,3}%", cleaned):
        pct = _clamp_int(cleaned[:-1], 0, 100)
        return f"{pct}%"
    return "0%"


class FireyWolfManager:
    """Loads/saves FireyWolf config, renders CSS stylesheets, and applies theme changes."""

    def __init__(self, config_path: Path | None = None, home_dir: Path | None = None) -> None:
        self.home = home_dir or Path.home()
        self.config_path = config_path or (self.home / ".config" / "fireywolf" / "config.json")
        self.theme_dir = self.home / ".local" / "share" / "themes" / "FireyWolf"
        self.gtk3_theme_css = self.theme_dir / "gtk-3.0" / "gtk.css"
        self.gtk3_config_css = self.home / ".config" / "gtk-3.0" / "gtk.css"
        self.gtk4_config_css = self.home / ".config" / "gtk-4.0" / "gtk.css"
        self.shell_theme_css = self.theme_dir / "gnome-shell" / "gnome-shell.css"
        self.qt_qss_path = self.home / ".config" / "fireywolf" / "fireywolf.qss"
        self.qbtheme_path = self.home / ".config" / "fireywolf" / "FireyWolf.qbtheme"
        self.qt6ct_qss_path = self.home / ".config" / "qt6ct" / "qss" / "fireywolf.qss"
        self.qt6ct_conf_path = self.home / ".config" / "qt6ct" / "qt6ct.conf"
        self.qt6ct_color_path = self.home / ".config" / "qt6ct" / "colors" / "FireyWolf.conf"

    def load_config(self) -> FireyWolfConfig:
        if not self.config_path.exists():
            cfg = FireyWolfConfig()
            self.save_config(cfg)
            return cfg
        raw = json.loads(self.config_path.read_text(encoding="utf-8"))
        return FireyWolfConfig.from_dict(raw)

    def save_config(self, config: FireyWolfConfig) -> None:
        self.config_path.parent.mkdir(parents=True, exist_ok=True)
        payload = json.dumps(config.to_dict(), indent=2) + "\n"
        self.config_path.write_text(payload, encoding="utf-8")

    def apply_preset(self, config: FireyWolfConfig, preset_name: str) -> FireyWolfConfig:
        patch = PRESETS.get(preset_name)
        if not patch:
            raise ValueError(f"Unknown preset: {preset_name}")
        merged = copy.deepcopy(config.to_dict())
        for section, values in patch.items():
            if isinstance(values, dict) and isinstance(merged.get(section), dict):
                merged[section].update(values)
            else:
                merged[section] = values
        return FireyWolfConfig.from_dict(merged)

    def _gtk_border_expr(self, config: FireyWolfConfig, accent_token: str) -> str:
        if config.borders.width_px <= 0:
            return "none"
        color_expr = (
            accent_token
            if config.borders.color_mode == "accent"
            else config.borders.custom_color
        )
        return f"{config.borders.width_px}px solid {color_expr}"

    def _headerbar_background_css(self, config: FireyWolfConfig) -> str:
        fallback_bg = config.surfaces.base_bg
        mode = config.headerbar.mode
        if mode == "solid-base":
            color = _validate_hex(config.headerbar.solid_color, fallback_bg)
            return f"background-image: none;\n  background-color: {color};"
        if mode == "accent-tint":
            tint_color = (
                config.borders.custom_color
                if config.borders.color_mode == "custom"
                else "@accent_bg_color"
            )
            return (
                f"background-image: linear-gradient(90deg, {fallback_bg} 0%, alpha({tint_color}, 0.30) 100%);\n"
                f"  background-color: {fallback_bg};"
            )
        stops_str = ", ".join(
            f"{stop.color} {stop.pos}" for stop in config.headerbar.gradient_stops
        )
        return (
            f"background-image: linear-gradient(90deg, {stops_str});\n"
            f"  background-color: {fallback_bg};"
        )

    def _sidebar_tint_css(self, config: FireyWolfConfig) -> str:
        if not config.surfaces.sidebar_accent_tint:
            return ""
        base_bg = config.surfaces.base_bg
        tint_color = (
            config.borders.custom_color
            if config.borders.color_mode == "custom"
            else "@accent_bg_color"
        )
        return (
            "/* Left sidebar accent tint (Nautilus, Settings, Tweaks) */\n"
            ".sidebar-pane,\n"
            "placessidebar {\n"
            f"  background-image: linear-gradient(180deg, alpha({tint_color}, 0.22) 0%, alpha({tint_color}, 0.08) 100%);\n"
            f"  background-color: {base_bg};\n"
            "}\n\n"
            ".sidebar-pane .navigation-sidebar,\n"
            ".sidebar-pane list.navigation-sidebar,\n"
            "placessidebar > viewport > list {\n"
            "  background: none;\n"
            "}\n\n"
            ".sidebar-pane:backdrop,\n"
            "placessidebar:backdrop {\n"
            "  background-image: none;\n"
            f"  background-color: {base_bg};\n"
            "}\n\n"
        )

    def render_gtk3_css(self, config: FireyWolfConfig) -> str:
        base_bg = config.surfaces.base_bg
        radius = config.borders.radius_px
        border_rule = self._gtk_border_expr(config, "@accent_bg_color")
        hb_active = self._headerbar_background_css(config)
        sidebar_block = self._sidebar_tint_css(config)

        # Build headerbar/menubar selectors — keep GIMP rules scoped to
        # window.gimp-window so they never bleed onto qBittorrent / Variety.
        selectors = ["headerbar"]
        if config.headerbar.apply_to_menubar:
            selectors.append("menubar")
        if config.app_overrides.gimp_gradient:
            selectors.extend(["window.gimp-window headerbar", "window.gimp-window menubar"])
        header_selector_block = ",\n".join(dict.fromkeys(selectors))

        # Backdrop selectors — GIMP only when gradient is enabled
        backdrop_selectors = ["headerbar:backdrop"]
        if config.app_overrides.gimp_gradient:
            backdrop_selectors.append("window.gimp-window headerbar:backdrop")
        backdrop_selector_block = ",\n".join(backdrop_selectors)

        return (
            "/* Generated by FireyWolf Configurator — do not hand-edit if regenerating */\n\n"
            "/* Solid dark base surface — scoped to window so popover.background\n"
            "   does not paint an opaque box outside rounded popover > contents. */\n"
            "window,\n"
            "window.background {\n"
            f"  background-color: {base_bg};\n"
            "}\n\n"
            f"{sidebar_block}"
            "popover,\n"
            "popover.background,\n"
            "menu,\n"
            ".csd menu,\n"
            ".menu,\n"
            ".context-menu {\n"
            f"  background-color: {base_bg};\n"
            f"  border: {border_rule};\n"
            f"  border-radius: {radius}px;\n"
            "}\n\n"
            f"{header_selector_block} {{\n"
            f"  {hb_active}\n"
            "}\n\n"
            f"{backdrop_selector_block} {{\n"
            "  background-image: none;\n"
            f"  background-color: {base_bg};\n"
            "}\n"
        )

    def render_gtk4_css(self, config: FireyWolfConfig) -> str:
        base_bg = config.surfaces.base_bg
        radius = config.borders.radius_px
        border_rule = self._gtk_border_expr(config, "@accent_bg_color")
        hb_active = self._headerbar_background_css(config)
        sidebar_block = self._sidebar_tint_css(config)
        sidebar_block = self._sidebar_tint_css(config)
        dialog_overflow_line = "  overflow: hidden;\n" if radius > 0 else ""

        return (
            "/* Generated by FireyWolf Configurator — do not hand-edit if regenerating */\n\n"
            "/* Solid dark base surface — scoped to window so popover.background\n"
            "   does not paint a dark square outside rounded popover > contents. */\n"
            "window,\n"
            "window.background {\n"
            f"  background-color: {base_bg};\n"
            "}\n\n"
            f"{sidebar_block}"
            "popover > contents,\n"
            "popover.background > contents {\n"
            f"  background-color: {base_bg};\n"
            f"  border: {border_rule};\n"
            f"  border-radius: {radius}px;\n"
            "}\n\n"
            "popover > arrow {\n"
            f"  background-color: {base_bg};\n"
            f"  border: {border_rule};\n"
            "}\n\n"
            "/* Libadwaita floating/bottom sheets and dialogs (About, Preferences, Alerts) */\n"
            "floating-sheet > sheet,\n"
            "bottom-sheet > sheet,\n"
            "window.dialog {\n"
            f"  background-color: {base_bg};\n"
            f"  border: {border_rule};\n"
            f"  border-radius: {radius}px;\n"
            f"{dialog_overflow_line}"
            "}\n\n"
            "headerbar,\n"
            "windowhandle > headerbar {\n"
            f"  {hb_active}\n"
            "}\n\n"
            "headerbar:backdrop {\n"
            "  background-image: none;\n"
            f"  background-color: {base_bg};\n"
            "}\n"
        )

    def render_shell_css(self, config: FireyWolfConfig) -> str:
        base_bg = config.surfaces.base_bg
        radius = config.borders.radius_px
        border_rule = self._gtk_border_expr(config, "-st-accent-color")

        # Dash to Panel panel border — applied to the top edge of the panel.
        # Uses the same border width + colour as other UI elements, but only
        # the top edge so the panel blends into the compositor.
        dtp_border_width = config.borders.width_px
        if config.borders.color_mode == "custom":
            dtp_border_color = config.borders.custom_color
        else:
            dtp_border_color = "-st-accent-color"
        dtp_border_expr = (
            f"{dtp_border_width}px solid {dtp_border_color}"
            if dtp_border_width > 0
            else "none"
        )

        # Notification message card radius — same as all other UI elements,
        # controlled exclusively by the GUI's Corner Radius setting.
        msg_radius = radius

        return (
            "/* Generated by FireyWolf Configurator — do not hand-edit if regenerating */\n"
            "@import url(\"resource:///org/gnome/shell/theme/gnome-shell.css\");\n\n"
            "/* Calendar, Quick Settings, Dash to Panel, and ArcMenu pop-ups */\n"
            ".popup-menu-content,\n"
            ".arcmenu-menu .popup-menu-content,\n"
            ".notification-banner {\n"
            f"  background-color: {base_bg};\n"
            f"  border: {border_rule};\n"
            f"  border-radius: {radius}px;\n"
            "}\n\n"
            "/* Individual notification cards inside the Calendar / Message Tray */\n"
            ".message {\n"
            f"  background-color: {base_bg};\n"
            f"  border: {border_rule};\n"
            f"  border-radius: {msg_radius}px;\n"
            "}\n\n"
            "/* Dash to Panel taskbar (bottom-docked) */\n"
            "#panel.dashtopanelMainPanel {\n"
            f"  background-color: {base_bg};\n"
            f"  border-top: {dtp_border_expr};\n"
            "}\n\n"
            "/* Dash to Panel app icons & panel buttons - prevent layout shift */\n"
            "#panel.dashtopanelMainPanel .app-well-app .overview-icon,\n"
            "#panel.dashtopanelMainPanel .panel-button {\n"
            f"  border: {dtp_border_width}px solid transparent;\n"
            f"  border-radius: {radius}px;\n"
            "  box-shadow: none;\n"
            "}\n\n"
            "/* Remove Adwaita inner grey pill on the Date/Time clock */\n"
            "#panel.dashtopanelMainPanel .panel-button.clock-display .clock,\n"
            "#panel.dashtopanelMainPanel .panel-button.clock-display:hover .clock,\n"
            "#panel.dashtopanelMainPanel .panel-button.clock-display:active .clock,\n"
            "#panel.dashtopanelMainPanel .panel-button.clock-display:checked .clock {\n"
            "  background-color: transparent;\n"
            "  box-shadow: none;\n"
            "}\n\n"
            "/* Dash to Panel hover / active states (matches ArcMenu) */\n"
            "#panel.dashtopanelMainPanel .app-well-app:hover .overview-icon,\n"
            "#panel.dashtopanelMainPanel .app-well-app:focus .overview-icon,\n"
            "#panel.dashtopanelMainPanel .panel-button:hover,\n"
            "#panel.dashtopanelMainPanel .panel-button:active,\n"
            "#panel.dashtopanelMainPanel .panel-button:checked,\n"
            "#panel.dashtopanelMainPanel .panel-button.clock-display:hover,\n"
            "#panel.dashtopanelMainPanel .panel-button.clock-display:active,\n"
            "#panel.dashtopanelMainPanel .panel-button.clock-display:checked {\n"
            "  background-color: transparent;\n"
            "  box-shadow: none;\n"
            "}\n\n"
            "/* ArcMenu icon tiles & buttons - prevent layout shift on hover */\n"
            ".arcmenu-menu .popup-menu-item,\n"
            ".arcmenu-menu .arcmenu-button {\n"
            f"  border: {dtp_border_width}px solid transparent;\n"
            f"  border-radius: {radius}px;\n"
            "}\n\n"
            "/* ArcMenu hover / keyboard-focus state */\n"
            ".arcmenu-menu .popup-menu-item:hover,\n"
            ".arcmenu-menu .popup-menu-item:focus,\n"
            ".arcmenu-menu .popup-menu-item.selected,\n"
            ".arcmenu-menu .arcmenu-button:hover,\n"
            ".arcmenu-menu .arcmenu-button:focus {\n"
            "  background-color: transparent;\n"
            "  box-shadow: none;\n"
            "}\n\n"
            "/* Password / Authentication prompts and system modal dialogs */\n"
            ".modal-dialog {\n"
            f"  background-color: {base_bg};\n"
            f"  border: {border_rule};\n"
            f"  border-radius: {radius}px;\n"
            "}\n"
        )

    def _qss_header_background(self, config: FireyWolfConfig) -> str:
        fallback_bg = config.surfaces.base_bg
        mode = config.headerbar.mode
        if mode == "solid-base":
            return _validate_hex(config.headerbar.solid_color, fallback_bg)
        if mode == "accent-tint":
            tint = config.borders.custom_color
            # Blend 30% of tint color with base_bg for QSS (no @accent_bg_color in Qt)
            r1, g1, b1 = int(fallback_bg[1:3], 16), int(fallback_bg[3:5], 16), int(fallback_bg[5:7], 16)
            r2, g2, b2 = int(tint[1:3], 16), int(tint[3:5], 16), int(tint[5:7], 16)
            blended = f"#{round(r1 * 0.7 + r2 * 0.3):02X}{round(g1 * 0.7 + g2 * 0.3):02X}{round(b1 * 0.7 + b2 * 0.3):02X}"
            return f"qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {fallback_bg}, stop:1 {blended})"

        stops: list[str] = []
        for stop in config.headerbar.gradient_stops:
            pct = _clamp_int(stop.pos.rstrip("%"), 0, 100) / 100.0
            stops.append(f"stop:{pct:.2f} {stop.color}")
        return f"qlineargradient(x1:0, y1:0, x2:1, y2:0, {', '.join(stops)})"

    def render_qss(self, config: FireyWolfConfig) -> str:
        """Render a Qt 6 StyleSheet (.qss) for Whatsie, qBittorrent, and Qt apps."""
        base_bg = config.surfaces.base_bg
        radius = config.borders.radius_px
        width = config.borders.width_px
        border_color = config.borders.custom_color
        border_rule = f"{width}px solid {border_color}" if width > 0 else "none"
        hb_bg = self._qss_header_background(config)
        item_radius = max(0, radius - 4) if radius > 0 else 0

        return (
            "/* Generated by FireyWolf Configurator — Qt 6 StyleSheet (.qss) */\n\n"
            "QMainWindow,\n"
            "QDialog {\n"
            f"  background-color: {base_bg};\n"
            "  color: #EAEAEA;\n"
            "}\n\n"
            "QMenuBar {\n"
            f"  background: {hb_bg};\n"
            "  color: #EAEAEA;\n"
            "  border: none;\n"
            "}\n\n"
            "QMenuBar::item {\n"
            "  background: transparent;\n"
            "  padding: 5px 10px;\n"
            f"  border-radius: {item_radius}px;\n"
            "}\n\n"
            "QMenuBar::item:selected,\n"
            "QMenuBar::item:pressed {\n"
            "  background-color: rgba(255, 255, 255, 0.12);\n"
            "}\n\n"
            "QToolBar {\n"
            f"  background: {hb_bg};\n"
            "  color: #EAEAEA;\n"
            "  border: none;\n"
            "  spacing: 4px;\n"
            "}\n\n"
            "QMenu {\n"
            f"  background-color: {base_bg};\n"
            "  color: #EAEAEA;\n"
            f"  border: {border_rule};\n"
            f"  border-radius: {radius}px;\n"
            "  padding: 4px;\n"
            "}\n\n"
            "QMenu::item {\n"
            "  padding: 6px 18px;\n"
            f"  border-radius: {item_radius}px;\n"
            "}\n\n"
            "QMenu::item:selected {\n"
            "  background-color: rgba(255, 255, 255, 0.10);\n"
            "}\n\n"
            "QStatusBar {\n"
            f"  background-color: {base_bg};\n"
            "  color: #EAEAEA;\n"
            "}\n"
        )

    def render_all(self, config: FireyWolfConfig) -> dict[str, str]:
        return {
            "gtk3": self.render_gtk3_css(config),
            "gtk4": self.render_gtk4_css(config),
            "shell": self.render_shell_css(config),
            "qss": self.render_qss(config),
        }

    def _backup_if_exists(self, target: Path) -> None:
        """Back up *target* to target.bak only when no .bak already exists.

        This ensures the first backup preserves the user's original
        pre-FireyWolf file and is never overwritten by later apply() runs.
        """
        bak = target.with_name(f"{target.name}.bak")
        if target.exists() and not bak.exists():
            shutil.copy2(target, bak)

    def _p7_dconf_writes(self, config: FireyWolfConfig) -> list[tuple[str, str]]:
        """Return (key, gvariant_str) pairs for P7 Borders dconf schema."""
        active_color = (
            f"'{config.borders.custom_color}'"
            if config.borders.color_mode == "custom"
            else "'auto-solid'"
        )
        return [
            ("default-enabled", "true" if config.borders.width_px > 0 else "false"),
            ("default-width", str(config.borders.width_px)),
            ("default-radius", str(config.borders.radius_px)),
            ("radius-enabled", "true" if config.borders.radius_px > 0 else "false"),
            ("default-margins", str(config.borders.p7_margin_px)),
            ("default-active-color", active_color),
        ]

    def render_qt6ct_palette(self, config: FireyWolfConfig) -> str:
        """Render a dark qt6ct [ColorScheme] palette matching FireyWolf."""
        bg = config.surfaces.base_bg
        accent = config.borders.custom_color
        # 21 QPalette::ColorRole entries:
        # WindowText, Button, Light, Midlight, Dark, Mid, Text, BrightText,
        # ButtonText, Base, Window, Shadow, Highlight, HighlightedText,
        # Link, LinkVisited, AlternateBase, NoRole, ToolTipBase, ToolTipText, PlaceholderText
        active = (
            f"#eaeaea, #232327, #323238, #2a2a2f, #121214, #1c1c1e, #eaeaea, #ffffff, "
            f"#eaeaea, {bg}, {bg}, #0c0c0e, {accent}, #ffffff, "
            f"{accent}, #a98eff, #202024, #000000, #232327, #eaeaea, #808088"
        )
        disabled = (
            f"#7a7a82, #1e1e22, #2a2a2f, #242428, #121214, #18181a, #7a7a82, #ffffff, "
            f"#7a7a82, {bg}, {bg}, #0c0c0e, #36363c, #9a9aa2, "
            f"#666670, #666670, #1d1d20, #000000, #232327, #7a7a82, #55555d"
        )
        return (
            "[ColorScheme]\n"
            f"active_colors={active}\n"
            f"disabled_colors={disabled}\n"
            f"inactive_colors={active}\n"
        )

    def _sync_qt6ct_conf(self, qss_path: Path, color_path: Path) -> None:
        """Ensure qt6ct.conf uses Fusion + dark palette + FireyWolf .qss."""
        self.qt6ct_conf_path.parent.mkdir(parents=True, exist_ok=True)
        self._backup_if_exists(self.qt6ct_conf_path)
        qss_str = str(qss_path)
        color_str = str(color_path)

        desired = {
            "style": "Fusion",
            "custom_palette": "true",
            "color_scheme_path": color_str,
            "stylesheets": qss_str,
        }

        if not self.qt6ct_conf_path.exists():
            body = "\n".join(f"{k}={v}" for k, v in desired.items())
            self.qt6ct_conf_path.write_text(f"[Appearance]\n{body}\n", encoding="utf-8")
            return

        lines = self.qt6ct_conf_path.read_text(encoding="utf-8").splitlines()
        out_lines: list[str] = []
        in_appearance = False
        found_appearance = False
        seen_keys: set[str] = set()

        for line in lines:
            stripped = line.strip()
            if stripped.startswith("[") and stripped.endswith("]"):
                if in_appearance:
                    for k, v in desired.items():
                        if k not in seen_keys:
                            out_lines.append(f"{k}={v}")
                in_appearance = stripped.lower() == "[appearance]"
                if in_appearance:
                    found_appearance = True
                out_lines.append(line)
            elif in_appearance and "=" in stripped:
                key = stripped.split("=", 1)[0].strip()
                if key == "stylesheets":
                    existing = [s.strip() for s in stripped.split("=", 1)[1].split(",") if s.strip()]
                    if qss_str not in existing:
                        existing.append(qss_str)
                    out_lines.append(f"stylesheets={', '.join(existing)}")
                    seen_keys.add("stylesheets")
                elif key in desired:
                    out_lines.append(f"{key}={desired[key]}")
                    seen_keys.add(key)
                else:
                    out_lines.append(line)
            else:
                out_lines.append(line)

        if not found_appearance:
            out_lines.extend(["", "[Appearance]"] + [f"{k}={v}" for k, v in desired.items()])
        elif in_appearance:
            for k, v in desired.items():
                if k not in seen_keys:
                    out_lines.append(f"{k}={v}")

        self.qt6ct_conf_path.write_text("\n".join(out_lines) + "\n", encoding="utf-8")

    @staticmethod
    def _find_qt_rcc() -> str | None:
        for candidate in ("rcc-qt6", "rcc", "/usr/lib/qt6/rcc", "/usr/lib64/qt6/rcc"):
            if candidate.startswith("/"):
                if Path(candidate).is_file():
                    return candidate
            else:
                found = shutil.which(candidate)
                if found:
                    return found
        return None

    def build_qbtheme(self, config: FireyWolfConfig) -> tuple[bool, str]:
        """Compile a qBittorrent .qbtheme binary resource using Qt's rcc."""
        rcc_bin = self._find_qt_rcc()
        if not rcc_bin:
            return False, "Skipped FireyWolf.qbtheme (Qt rcc tool not found)."

        qss_content = self.render_qss(config)
        self.qbtheme_path.parent.mkdir(parents=True, exist_ok=True)

        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            (tmp_dir / "stylesheet.qss").write_text(qss_content, encoding="utf-8")
            (tmp_dir / "config.json").write_text('{"colors": {}}\n', encoding="utf-8")
            # qBittorrent mounts the .qbtheme .rcc at "/uitheme" via
            # QResource::registerResource(path, "/uitheme"), so the .qrc
            # must use prefix="/" for files to resolve at :/uitheme/stylesheet.qss.
            (tmp_dir / "fireywolf.qrc").write_text(
                '<!DOCTYPE RCC>\n'
                '<RCC version="1.0">\n'
                '  <qresource prefix="/">\n'
                '    <file>stylesheet.qss</file>\n'
                '    <file>config.json</file>\n'
                '  </qresource>\n'
                '</RCC>\n',
                encoding="utf-8",
            )
            try:
                subprocess.run(
                    [rcc_bin, "-binary", "fireywolf.qrc", "-o", str(self.qbtheme_path)],
                    cwd=tmp_dir,
                    check=True,
                    capture_output=True,
                    text=True,
                )
            except subprocess.CalledProcessError as exc:
                return False, f"Skipped FireyWolf.qbtheme: {exc.stderr.strip()}"

        return True, f"Built qBittorrent theme at {self.qbtheme_path}."

    def apply(self, config: FireyWolfConfig) -> list[str]:
        """Write config + CSS files, optionally sync dconf and restart Nautilus."""
        notes: list[str] = []
        self.save_config(config)

        rendered = self.render_all(config)

        for target in (self.gtk3_theme_css, self.gtk3_config_css):
            target.parent.mkdir(parents=True, exist_ok=True)
            self._backup_if_exists(target)
            target.write_text(rendered["gtk3"], encoding="utf-8")

        self.gtk4_config_css.parent.mkdir(parents=True, exist_ok=True)
        self._backup_if_exists(self.gtk4_config_css)
        self.gtk4_config_css.write_text(rendered["gtk4"], encoding="utf-8")

        self.shell_theme_css.parent.mkdir(parents=True, exist_ok=True)
        self._backup_if_exists(self.shell_theme_css)
        self.shell_theme_css.write_text(rendered["shell"], encoding="utf-8")
        notes.append("Wrote GTK 3, GTK 4, and GNOME Shell CSS files (with .bak backups).")

        if config.app_overrides.qt_qss:
            self.qt_qss_path.parent.mkdir(parents=True, exist_ok=True)
            self.qt_qss_path.write_text(rendered["qss"], encoding="utf-8")
            self.qt6ct_qss_path.parent.mkdir(parents=True, exist_ok=True)
            self.qt6ct_qss_path.write_text(rendered["qss"], encoding="utf-8")
            self.qt6ct_color_path.parent.mkdir(parents=True, exist_ok=True)
            self.qt6ct_color_path.write_text(self.render_qt6ct_palette(config), encoding="utf-8")
            self._sync_qt6ct_conf(self.qt6ct_qss_path, self.qt6ct_color_path)
            notes.append("Wrote Qt 6 StyleSheet (.qss), dark palette, and synced qt6ct.conf.")
            _ok, qb_note = self.build_qbtheme(config)
            notes.append(qb_note)

        if config.borders.sync_p7_borders and shutil.which("dconf"):
            try:
                for key, val in self._p7_dconf_writes(config):
                    subprocess.run(
                        ["dconf", "write", f"{P7_BORDERS_PATH}{key}", val],
                        check=True,
                        capture_output=True,
                        text=True,
                    )
                notes.append(
                    f"Synced P7 Borders (width={config.borders.width_px}px, "
                    f"radius={config.borders.radius_px}px, margin={config.borders.p7_margin_px}px) via dconf."
                )
            except subprocess.CalledProcessError as exc:
                notes.append(f"Skipped P7 Borders dconf write: {exc.stderr.strip()}")

        if config.app_overrides.restart_nautilus_on_apply and shutil.which("nautilus"):
            subprocess.run(["nautilus", "-q"], check=False)
            notes.append("Restarted Nautilus to apply updated styles.")

        return notes
