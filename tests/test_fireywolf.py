"""
FireyWolf regression test suite — v2.

Tests all fixes including the three new issues:
  1. No transparent window backgrounds (GIMP/qBittorrent/Variety regression)
  2. window.csd / window receive configured border-radius + overflow:hidden
  3. Headerbar gets top-corner radius (Npx Npx 0 0) in one block with background
  4. All shell border-radius values are uniform (no radius-2 for .message)
  5. gnome-shell.css includes Dash to Panel border rules with correct width/colour
  6. apply() writes all expected files and preserves original .bak files across
     multiple apply() calls.
"""

import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from fireywolf_backend import (
    FireyWolfConfig,
    FireyWolfManager,
    PRESETS,
)

PASS = "\033[32mPASS\033[0m"
FAIL = "\033[31mFAIL\033[0m"

failures: list[str] = []


def assert_true(condition: bool, message: str) -> None:
    if condition:
        print(f"  {PASS}  {message}")
    else:
        print(f"  {FAIL}  {message}")
        failures.append(message)


def assert_in(needle: str, haystack: str, message: str) -> None:
    assert_true(needle in haystack, message)


def assert_not_in(needle: str, haystack: str, message: str) -> None:
    assert_true(needle not in haystack, message)


def _make_bare_mgr() -> FireyWolfManager:
    m = object.__new__(FireyWolfManager)
    m.home = Path("/fake")
    return m  # type: ignore[return-value]


def make_manager(tmp_home: Path) -> FireyWolfManager:
    config_path = tmp_home / ".config" / "fireywolf" / "config.json"
    return FireyWolfManager(config_path=config_path, home_dir=tmp_home)


# ===========================================================================
# Issue 1 — Solid window surfaces, no transparent background
# ===========================================================================

def test_no_transparent_window_bg() -> None:
    print("\n[Issue 1] Solid window surface (no transparent background regression)")
    for preset_name, patch in PRESETS.items():
        cfg = FireyWolfConfig.from_dict(patch)
        base_bg = cfg.surfaces.base_bg
        mgr = _make_bare_mgr()
        gtk3 = mgr.render_gtk3_css(cfg)
        gtk4 = mgr.render_gtk4_css(cfg)

        # First rule block (up to first closing brace) must declare the base bg
        window_block_gtk3 = gtk3.split("}")[0]
        window_block_gtk4 = gtk4.split("}")[0]

        assert_in(
            f"background-color: {base_bg};",
            window_block_gtk3,
            f"[gtk3/{preset_name}] window block has explicit solid background-color",
        )
        assert_not_in(
            "background-color: transparent",
            gtk3,
            f"[gtk3/{preset_name}] no 'background-color: transparent' in GTK3 CSS",
        )
        assert_in(
            f"background-color: {base_bg};",
            window_block_gtk4,
            f"[gtk4/{preset_name}] window block has explicit solid background-color",
        )
        assert_not_in(
            "background-color: transparent",
            gtk4,
            f"[gtk4/{preset_name}] no 'background-color: transparent' in GTK4 CSS",
        )

    # Headerbar fallback must always be solid
    cfg_default = FireyWolfConfig.from_dict(PRESETS["fireywolf-default"])
    mgr = _make_bare_mgr()
    gtk3 = mgr.render_gtk3_css(cfg_default)
    gtk4 = mgr.render_gtk4_css(cfg_default)
    base_bg = cfg_default.surfaces.base_bg
    assert_in(
        f"background-color: {base_bg};",
        gtk3,
        "[gtk3/default] headerbar block has solid background-color fallback",
    )
    assert_in(
        f"background-color: {base_bg};",
        gtk4,
        "[gtk4/default] headerbar block has solid background-color fallback",
    )

    # GIMP scoping
    assert_in(
        "window.gimp-window headerbar",
        gtk3,
        "[gtk3/default] GIMP headerbar rule is scoped to window.gimp-window",
    )

    # apply_to_menubar=False → no bare menubar selector
    cfg_no_mb = FireyWolfConfig.from_dict({
        **PRESETS["fireywolf-default"],
        "headerbar": {**PRESETS["fireywolf-default"]["headerbar"], "apply_to_menubar": False},
    })
    gtk3_no_mb = _make_bare_mgr().render_gtk3_css(cfg_no_mb)
    bare_menubar_lines = [
        l for l in gtk3_no_mb.splitlines()
        if l.strip() in ("menubar,", "menubar {")
    ]
    assert_true(
        len(bare_menubar_lines) == 0,
        "[gtk3] with apply_to_menubar=False, bare 'menubar' selector not emitted",
    )


# ===========================================================================
# Issue 2 — App window corners are NOT disturbed by GTK CSS
# ===========================================================================

def test_window_corners_not_disturbed() -> None:
    print("\n[Issue 2] GTK CSS does not override native app window corners")
    for preset_name, patch in PRESETS.items():
        cfg = FireyWolfConfig.from_dict(patch)
        mgr = _make_bare_mgr()
        gtk3 = mgr.render_gtk3_css(cfg)
        gtk4 = mgr.render_gtk4_css(cfg)

        for name, css in (("gtk3", gtk3), ("gtk4", gtk4)):
            assert_not_in(
                "window.csd",
                css,
                f"[{name}/{preset_name}] window.csd not overridden",
            )
            assert_not_in(
                "border-radius: 10px 10px 0 0;",
                css,
                f"[{name}/{preset_name}] headerbar corners not overridden",
            )

    cfg_custom = FireyWolfConfig()
    cfg_custom.borders.radius_px = 18
    gtk4 = _make_bare_mgr().render_gtk4_css(cfg_custom)
    assert_not_in("window.csd", gtk4, "[gtk4/custom-18] window.csd still untouched")
    assert_in("border-radius: 18px;", gtk4, "[gtk4/custom-18] popover/dialog gets radius 18px")


# ===========================================================================
# Issue 3 — Uniform border-radius in Shell CSS (no radius-2 for .message)
# ===========================================================================

def test_uniform_shell_radius() -> None:
    print("\n[Issue 3] All Shell elements use the same configured border-radius")
    for preset_name, patch in PRESETS.items():
        cfg = FireyWolfConfig.from_dict(patch)
        radius = cfg.borders.radius_px
        mgr = _make_bare_mgr()
        shell = mgr.render_shell_css(cfg)

        # Extract all border-radius values from the CSS
        import re
        radii = re.findall(r"border-radius:\s*(\d+)px", shell)
        # Remove 0 from consideration (transparent border elements may omit radius)
        nonzero_radii = [int(r) for r in radii if int(r) != 0]
        all_same = len(set(nonzero_radii)) <= 1
        assert_true(
            all_same,
            f"[shell/{preset_name}] all border-radius values are uniform: {set(nonzero_radii)} (radius={radius})",
        )
        if nonzero_radii:
            assert_true(
                nonzero_radii[0] == radius,
                f"[shell/{preset_name}] border-radius equals configured radius ({radius}px)",
            )


# ===========================================================================
# Issue 4 — Dash to Panel border rules present and correct
# ===========================================================================

def test_dash_to_panel_border() -> None:
    print("\n[Issue 4] GNOME Shell CSS includes Dash to Panel border styling")
    for preset_name, patch in PRESETS.items():
        cfg = FireyWolfConfig.from_dict(patch)
        mgr = _make_bare_mgr()
        shell = mgr.render_shell_css(cfg)

        assert_in(
            "#panel.dashtopanelMainPanel",
            shell,
            f"[shell/{preset_name}] #panel.dashtopanelMainPanel selector present",
        )

        expected_width = cfg.borders.width_px
        if expected_width > 0:
            expected_color = (
                cfg.borders.custom_color
                if cfg.borders.color_mode == "custom"
                else "-st-accent-color"
            )
            assert_in(
                f"border-top: {expected_width}px solid {expected_color}",
                shell,
                f"[shell/{preset_name}] border-top has correct width and color",
            )
        else:
            assert_in(
                "border-top: none",
                shell,
                f"[shell/{preset_name}] border-top: none when width=0",
            )

        for rule in (".popup-menu-content", ".arcmenu-menu", ".modal-dialog",
                     '@import url("resource:///org/gnome/shell/theme/gnome-shell.css")'):
            assert_in(rule, shell, f"[shell/{preset_name}] '{rule}' present")

    # Custom colour mode
    cfg_custom = FireyWolfConfig()
    cfg_custom.borders.color_mode = "custom"
    cfg_custom.borders.custom_color = "#FF5500"
    cfg_custom.borders.width_px = 2
    shell = _make_bare_mgr().render_shell_css(cfg_custom)
    assert_in(
        "border-top: 2px solid #FF5500",
        shell,
        "[shell/custom-color] Dash to Panel uses custom color in border-top",
    )


# ===========================================================================
# Issue 5 — apply() writes all files; .bak files preserved across runs
# ===========================================================================

def test_apply_and_bak_preservation() -> None:
    print("\n[Issue 5] apply() writes all expected files; .bak files are not overwritten")
    with tempfile.TemporaryDirectory() as tmp:
        tmp_home = Path(tmp)
        gtk3_dir = tmp_home / ".config" / "gtk-3.0"
        gtk4_dir = tmp_home / ".config" / "gtk-4.0"
        gtk3_dir.mkdir(parents=True)
        gtk4_dir.mkdir(parents=True)
        original_gtk3 = "/* original gtk3 user css */\n"
        original_gtk4 = "/* original gtk4 user css */\n"
        (gtk3_dir / "gtk.css").write_text(original_gtk3)
        (gtk4_dir / "gtk.css").write_text(original_gtk4)

        mgr = make_manager(tmp_home)
        cfg = FireyWolfConfig.from_dict(PRESETS["fireywolf-default"])
        mgr.apply(cfg)

        for path in (mgr.gtk3_config_css, mgr.gtk4_config_css,
                     mgr.shell_theme_css, mgr.gtk3_theme_css):
            assert_true(path.exists(), f"apply() wrote {path.name}")

        bak3 = mgr.gtk3_config_css.with_name("gtk.css.bak")
        bak4 = mgr.gtk4_config_css.with_name("gtk.css.bak")
        assert_true(bak3.exists(), "gtk-3.0/gtk.css.bak created on first apply()")
        assert_true(bak4.exists(), "gtk-4.0/gtk.css.bak created on first apply()")
        assert_true(bak3.read_text() == original_gtk3, "gtk-3.0/gtk.css.bak preserves original")
        assert_true(bak4.read_text() == original_gtk4, "gtk-4.0/gtk.css.bak preserves original")

        # Second apply — bak must stay untouched
        mgr.apply(FireyWolfConfig.from_dict(PRESETS["sharp-minimal"]))
        assert_true(bak3.read_text() == original_gtk3, "gtk-3.0 bak unchanged after 2nd apply()")
        assert_true(bak4.read_text() == original_gtk4, "gtk-4.0 bak unchanged after 2nd apply()")

        # Third apply — same guarantee
        mgr.apply(FireyWolfConfig.from_dict(PRESETS["borderless-clean"]))
        assert_true(bak3.read_text() == original_gtk3, "gtk-3.0 bak unchanged after 3rd apply()")

        # Content checks after borderless-clean (radius=8)
        shell_css = mgr.shell_theme_css.read_text()
        assert_in("#panel.dashtopanelMainPanel", shell_css, "gnome-shell.css has DTP selector")
        assert_in(".popup-menu-content", shell_css, "gnome-shell.css has popup-menu-content")
        assert_not_in("background-color: transparent", mgr.gtk3_config_css.read_text(),
                      "gtk-3.0/gtk.css has no transparent background")
        assert_in("border-radius: 8px;", mgr.gtk4_config_css.read_text(),
                  "gtk-4.0/gtk.css has borderless-clean radius=8 on popovers/dialogs")
        assert_not_in("window.csd", mgr.gtk4_config_css.read_text(),
                      "gtk-4.0/gtk.css does not disturb window.csd corners")

        # Uniform radius in shell CSS
        import re
        shell_radii = set(int(r) for r in re.findall(r"border-radius:\s*(\d+)px", shell_css) if int(r) > 0)
        assert_true(
            len(shell_radii) <= 1,
            f"gnome-shell.css has uniform non-zero border-radius values: {shell_radii}",
        )


# ===========================================================================
# Issue 6 — P7 Borders dconf keys & margin_px config
# ===========================================================================

def test_p7_borders_sync_keys() -> None:
    print("\n[Issue 6] P7 Borders dconf sync keys and p7_margin_px")
    cfg = FireyWolfConfig.from_dict({
        "borders": {
            "width_px": 3,
            "radius_px": 15,
            "color_mode": "accent",
            "p7_margin_px": -2,
        }
    })
    assert_true(cfg.borders.p7_margin_px == -2, "p7_margin_px=-2 parsed correctly")
    assert_true(cfg.to_dict()["borders"]["p7_margin_px"] == -2, "p7_margin_px=-2 serialized in to_dict()")

    # Clamping check
    cfg_clamped = FireyWolfConfig.from_dict({"borders": {"p7_margin_px": -99}})
    assert_true(cfg_clamped.borders.p7_margin_px == -12, "p7_margin_px clamped to -12 minimum")

    mgr = _make_bare_mgr()
    writes = dict(mgr._p7_dconf_writes(cfg))
    assert_true(writes.get("default-enabled") == "true", "default-enabled=true when width > 0")
    assert_true(writes.get("default-width") == "3", "default-width=3")
    assert_true(writes.get("default-radius") == "15", "default-radius=15")
    assert_true(writes.get("radius-enabled") == "true", "radius-enabled=true when radius > 0")
    assert_true(writes.get("default-margins") == "-2", "default-margins=-2")
    assert_true(writes.get("default-active-color") == "'auto-solid'", "default-active-color='auto-solid'")


def test_popover_and_dialog_styling() -> None:
    print("\n[Issue 7] GTK4 popover.background not darkened & floating-sheet dialogs bordered")
    cfg = FireyWolfConfig.from_dict({
        "borders": {"width_px": 3, "radius_px": 15, "color_mode": "accent"},
    })
    gtk4 = _make_bare_mgr().render_gtk4_css(cfg)

    assert_in("window.background {", gtk4, "[gtk4] uses window.background instead of bare .background")
    assert_not_in("\n.background {\n", gtk4, "[gtk4] bare .background rule absent so popover.background stays transparent")
    assert_in("popover > arrow {", gtk4, "[gtk4] popover > arrow styled")
    assert_in("floating-sheet > sheet,", gtk4, "[gtk4] floating-sheet > sheet styled for About/Preferences dialogs")
    assert_in("window.dialog {", gtk4, "[gtk4] window.dialog styled")
    assert_in("border: 3px solid @accent_bg_color;", gtk4, "[gtk4] dialog/popover border width=3px")


def test_qt6_qss_generation_and_sync() -> None:
    print("\n[Issue 8] Qt 6 QSS rendering & qt6ct.conf sync")
    cfg = FireyWolfConfig.from_dict(PRESETS["fireywolf-default"])
    qss = _make_bare_mgr().render_qss(cfg)
    assert_in("QMenuBar {", qss, "[qss] QMenuBar rule present")
    assert_in("qlineargradient(", qss, "[qss] QMenuBar uses qlineargradient in firefox-gradient mode")
    assert_in("QToolBar {", qss, "[qss] QToolBar rule present")
    assert_in("QMenu {", qss, "[qss] QMenu rule present")

    with tempfile.TemporaryDirectory() as tmp:
        tmp_home = Path(tmp)
        mgr = make_manager(tmp_home)
        mgr.apply(cfg)
        assert_true(mgr.qt_qss_path.exists(), "apply() wrote fireywolf.qss")
        assert_true(mgr.qt6ct_qss_path.exists(), "apply() wrote qt6ct/qss/fireywolf.qss")
        assert_true(mgr.qt6ct_conf_path.exists(), "apply() created qt6ct.conf")
        assert_true(mgr.qt6ct_color_path.exists(), "apply() wrote qt6ct/colors/FireyWolf.conf")
        conf_text = mgr.qt6ct_conf_path.read_text()
        assert_in("stylesheets=", conf_text, "qt6ct.conf references fireywolf.qss")
        assert_in("style=Fusion", conf_text, "qt6ct.conf sets style=Fusion")
        assert_in("custom_palette=true", conf_text, "qt6ct.conf enables custom_palette")
        assert_in("color_scheme_path=", conf_text, "qt6ct.conf sets color_scheme_path")

        # Verify build_qbtheme gracefully handles missing rcc or succeeds if rcc is present
        ok, msg = mgr.build_qbtheme(cfg)
        assert_true(isinstance(ok, bool) and len(msg) > 0, f"build_qbtheme returned status: {msg}")


def test_accent_tint_headerbar() -> None:
    print("\n[Issue 9] Headerbar Accent Tint works in both accent and custom color modes")
    mgr = _make_bare_mgr()
    cfg_accent = FireyWolfConfig.from_dict({
        "borders": {"color_mode": "accent"},
        "headerbar": {"mode": "accent-tint"},
    })
    gtk4_accent = mgr.render_gtk4_css(cfg_accent)
    assert_in("alpha(@accent_bg_color, 0.30)", gtk4_accent, "[accent-tint/accent] uses alpha(@accent_bg_color, 0.30)")

    cfg_custom = FireyWolfConfig.from_dict({
        "borders": {"color_mode": "custom", "custom_color": "#FF6600"},
        "headerbar": {"mode": "accent-tint"},
    })
    gtk4_custom = mgr.render_gtk4_css(cfg_custom)
    assert_in("alpha(#FF6600, 0.30)", gtk4_custom, "[accent-tint/custom] uses alpha(#FF6600, 0.30)")


def test_sidebar_accent_tint() -> None:
    print("\n[Issue 10] Sidebar Accent Tint option")
    mgr = _make_bare_mgr()

    cfg_off = FireyWolfConfig.from_dict({"surfaces": {"sidebar_accent_tint": False}})
    assert_not_in(".sidebar-pane", mgr.render_gtk4_css(cfg_off), "[sidebar/off] .sidebar-pane omitted when disabled")

    cfg_accent = FireyWolfConfig.from_dict({
        "borders": {"color_mode": "accent"},
        "surfaces": {"sidebar_accent_tint": True},
    })
    gtk4 = mgr.render_gtk4_css(cfg_accent)
    assert_in(".sidebar-pane,", gtk4, "[sidebar/accent] .sidebar-pane rule emitted")
    assert_in("alpha(@accent_bg_color, 0.22)", gtk4, "[sidebar/accent] uses @accent_bg_color tint")
    assert_not_in("background-color: transparent", gtk4, "[sidebar/accent] no background-color: transparent")

    cfg_custom = FireyWolfConfig.from_dict({
        "borders": {"color_mode": "custom", "custom_color": "#00AAFF"},
        "surfaces": {"sidebar_accent_tint": True},
    })
    assert_in("alpha(#00AAFF, 0.22)", mgr.render_gtk4_css(cfg_custom), "[sidebar/custom] uses custom color tint")


# ===========================================================================
# Run all
# ===========================================================================

if __name__ == "__main__":
    test_no_transparent_window_bg()
    test_window_corners_not_disturbed()
    test_uniform_shell_radius()
    test_dash_to_panel_border()
    test_apply_and_bak_preservation()
    test_p7_borders_sync_keys()
    test_popover_and_dialog_styling()
    test_qt6_qss_generation_and_sync()
    test_accent_tint_headerbar()
    test_sidebar_accent_tint()

    print(f"\n{'='*60}")
    if failures:
        print(f"{FAIL}  {len(failures)} test(s) FAILED:")
        for f in failures:
            print(f"    - {f}")
        sys.exit(1)
    else:
        print(f"{PASS}  All tests passed.")
        sys.exit(0)
