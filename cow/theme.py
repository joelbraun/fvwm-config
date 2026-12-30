"""Light and dark themes. Files hold the light colors; dark is a mapping over them."""
import os
from pathlib import Path
import re
import subprocess
import sys

DARK = {
    "a8b4bd": "343b44", "b4c0c8": "2e353d", "c7d2d9": "46505b",   # panels, menus, hover
    "d2aaa0": "7d4f49", "8a6058": "4a2e2a", "9fabb5": "3f4852",   # active rose, its shadow, inactive
    "000000": "e6eaee", "1c1c24": "aab4bd", "3c4852": "9aa6b0",   # text, inactive text, dim text
    "6e4a44": "c9a59d", "a8322a": "e88a7c",                       # placeholder, errors
    "d6dee4": "56616c", "e2e9ee": "56616c",                       # bevel highlights
    "5c6873": "171b20", "6c7a84": "171b20",                       # bevel shadows
    "56677f": "242b36", "ffffff": "8a96a2", "4b5a8a": "1c2440",   # desktop, pager lines, lock
}
LIGHT_GRADIENT = [(0.0, (0x23, 0x2c, 0x55)), (0.45, (0x4b, 0x5a, 0x8a)), (1.0, (0x85, 0x90, 0xb4))]
GRADIENT = [(0.0, (0x0e, 0x12, 0x24)), (0.45, (0x1e, 0x26, 0x42)),
            (0.8, (0x34, 0x3b, 0x58)), (1.0, (0x46, 0x4a, 0x62))]


def preference():
    return Path(os.getenv("XDG_CONFIG_HOME") or Path.home() / ".config") / "octant/theme"


def saved():
    if os.getenv("OCTANT_TEST"):   # nested tests ignore the login's choice
        return "dark" if os.getenv("OCTANT_THEME") == "dark" else "light"
    try:
        return "dark" if preference().read_text().strip() == "dark" else "light"
    except OSError:
        return "light"


def current():
    """The theme this session was last drawn with."""
    try:
        return (Path(os.environ["OCTANT_RUN"]) / "theme").read_text().strip()
    except (KeyError, OSError):
        return "light"


def tint(text, name):
    if name != "dark":
        return text
    return re.sub(r"(0x|#)([0-9a-f]{6})\b", lambda m: m[1] + DARK.get(m[2], m[2]), text)


def applications(name):
    """Ask GTK, Firefox and other desktop apps to match. GNOME shares these settings."""
    schema = "org.gnome.desktop.interface"
    def setting(*args):
        return subprocess.run(["gsettings", *args], capture_output=True, text=True, timeout=5).stdout.strip()
    dark = name == "dark"
    setting("set", schema, "color-scheme", "prefer-dark" if dark else "default")
    # Leave a GTK theme chosen by the user alone.
    if setting("get", schema, "gtk-theme") == ("'Adwaita'" if dark else "'Adwaita-dark'"):
        setting("set", schema, "gtk-theme", "Adwaita-dark" if dark else "Adwaita")


def main(name="toggle"):
    if name == "toggle":
        name = "light" if current() == "dark" else "dark"
    if name not in ("light", "dark"):
        raise SystemExit("usage: octant theme [light|dark|toggle]")
    import display
    previous = saved()
    path = preference()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(name + "\n")
    try:
        display.redraw()
    except Exception:
        path.write_text(previous + "\n")
        subprocess.run(["moocow", "notify", "-t", "5000", "Could not change the theme"])
        raise
    applications(name)


if __name__ == "__main__":
    main(*sys.argv[1:])
