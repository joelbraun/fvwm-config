"""About this Desktop: a window describing the machine and this session."""
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

import theme

ROOT = Path(__file__).resolve().parent
CSS = """
window, .body {background: #b4c0c8;}
label {color: #000000; font: 13px "Nimbus Sans";}
label.name {font: italic bold 13px "Nimbus Sans";}
.banner label {color: white;}
.banner label.title {font: italic bold 30px "Nimbus Sans";}
.banner label.sub {font: italic bold 13px "Nimbus Sans";}
button {background: #a8b4bd; color: #000000; border-radius: 0; padding: 4px 16px; box-shadow: none; text-shadow: none;
  border: 2px solid; border-color: #d6dee4 #5c6873 #5c6873 #d6dee4;}
button label {font: italic bold 13px "Nimbus Sans";}
button:hover {background: #c7d2d9;}
button:active {background: #d2aaa0; border-color: #5c6873 #d6dee4 #d6dee4 #5c6873;}
"""


def read(path):
    try:
        return Path(path).read_text().strip()
    except OSError:
        return ""


def output(*command):
    try:
        return subprocess.run(command, capture_output=True, text=True, timeout=5).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ""


def machine():
    maker, product = (read(f"/sys/class/dmi/id/{name}") for name in ("sys_vendor", "product_name"))
    product = re.sub(r"\s+(?:[\d.]+ inch|Notebook|Laptop)\b.*", "", product)
    return product if product.lower().startswith(maker.lower()) else f"{maker} {product}".strip()


def processor(info):
    name = next((line.partition(":")[2] for line in info.splitlines() if line.startswith("model name")), "")
    name = re.sub(r"\((?:R|TM)\)|\bCPU\b|@.*", "", name, flags=re.I)
    count = os.cpu_count()
    return f"{' '.join(name.split())} ({count} threads)" if name.strip() else f"{count} threads"


def graphics(listing):
    """Names from `lspci -mm`, preferring the marketing name in brackets."""
    found = []
    for line in listing.splitlines():
        fields = re.findall(r'"([^"]*)"', line)
        if len(fields) > 2 and re.search("VGA|Display|3D", fields[0]):
            name = re.sub(r"^.*Processors? ", "", fields[2])
            found.append(re.sub(r" (?:Corporation|Inc\.?|\[.*\])", "", fields[1]) + " " + (re.findall(r"\[(.+)\]", name) or [name])[-1])
    return ", ".join(found)


def duration(seconds):
    days, hours, minutes = seconds // 86400, seconds // 3600 % 24, seconds // 60 % 60
    parts = [f"{n} {word}{'' if n == 1 else 's'}" for n, word in ((days, "day"), (hours, "hour"), (minutes, "minute")) if n]
    return ", ".join(parts[:2]) or "Less than a minute"


def displays(data):
    rows = []
    for item in data:
        mode = next((m for m in item["modes"] if m["current"]), None)
        if item["enabled"] and mode:
            scale = "" if item["scale"] == 1 else f" at {item['scale']:.0%}"
            rate = f", {mode['refresh']:.0f} Hz" if mode["refresh"] else ""
            rows.append(f"{item['name']}  {mode['width']} × {mode['height']}{rate}{scale}")
    return "\n".join(rows)


def details():
    """(heading, value) pairs. Leaves out serial numbers, addresses and the host name."""
    memory = re.search(r"MemTotal:\s+(\d+)", read("/proc/meminfo"))
    disk = shutil.disk_usage("/")
    system = dict(line.split("=", 1) for line in read("/etc/os-release").splitlines() if "=" in line)
    try:
        screens = displays(json.loads(output("wlr-randr", "--json")))
    except (ValueError, KeyError, TypeError):
        screens = ""
    commit = output("git", "-C", str(ROOT), "log", "-1", "--format=%h, %ad", "--date=format:%B %-d, %Y")
    changed = " (modified)" if commit and output("git", "-C", str(ROOT), "status", "--porcelain") else ""
    rows = [("Computer", machine()), ("Processor", processor(read("/proc/cpuinfo"))), ("Graphics", graphics(output("lspci", "-mm"))),
            ("Memory", f"{int(memory[1]) / 2**20:.0f} GB usable" if memory else ""),
            ("Disk", f"{disk.free / 1e9:.0f} GB free of {disk.total / 1e9:.0f} GB"), ("Displays", screens),
            ("System", system.get("PRETTY_NAME", "").strip('"')), ("Kernel", os.uname().release),
            ("Desktop", f"River {output('river', '-version').split(' ')[0]}, CoW {output('cow', '-v').removeprefix('cow ')}"),
            ("Configuration", commit + changed), ("Theme", theme.current().title()),
            ("Running for", duration(int(float(read("/proc/uptime").split()[0]))))]
    return [(name, value) for name, value in rows if value]


def main():
    import cairo
    import gi
    gi.require_version("Gtk", "3.0")
    gi.require_version("Gdk", "3.0")
    gi.require_foreign("cairo")
    from gi.repository import Gdk, GLib, Gtk
    GLib.set_prgname("octant-about")
    Gtk.init([])
    large = os.getenv("OCTANT_LARGE") == "1"
    grow = 1.25 if large else 1
    look = theme.current()
    css = Gtk.CssProvider()
    css.load_from_data(theme.tint(re.sub(r"(\d+)px \"", lambda m: f"{round(int(m[1]) * grow)}px \"", CSS), look).encode())
    Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), css, 800)
    rows = details()
    window = Gtk.Window(title="About this Desktop", resizable=False, decorated=False)   # CoW draws the frame
    window.connect("destroy", Gtk.main_quit)
    window.connect("key-press-event", lambda _, event: event.keyval == Gdk.KEY_Escape and window.destroy())

    def label(text, *names, **options):
        item = Gtk.Label(label=text, xalign=0, **options)
        for name in names:
            item.get_style_context().add_class(name)
        return item

    banner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, border_width=round(18 * grow))
    banner.get_style_context().add_class("banner")
    banner.add(label("Octant Desktop", "title"))
    banner.add(label("For River and CoW", "sub"))

    def paint(widget, ctx):
        box = widget.get_allocation()
        stops = theme.GRADIENT if look == "dark" else theme.LIGHT_GRADIENT
        fill = cairo.LinearGradient(0, 0, box.width, 0)
        for place, color in stops:
            fill.add_color_stop_rgb(place, *(c / 255 for c in color))
        ctx.set_source(fill)
        ctx.rectangle(0, 0, box.width, box.height)   # paint() would cover the rest of the window
        ctx.fill()
        return False
    banner_box = Gtk.EventBox(app_paintable=True)
    banner_box.connect("draw", paint)
    banner_box.add(banner)

    grid = Gtk.Grid(column_spacing=round(18 * grow), row_spacing=round(7 * grow), border_width=round(18 * grow))
    for index, (name, value) in enumerate(rows):
        grid.attach(label(name, "name", yalign=0), 0, index, 1, 1)
        grid.attach(label(value, wrap=True, max_width_chars=46, selectable=True, can_focus=False), 1, index, 1, 1)
    buttons = Gtk.Box(spacing=8, border_width=round(12 * grow))
    close, copy = Gtk.Button(label="Close"), Gtk.Button(label="Copy Details")
    close.connect("clicked", lambda _: window.destroy())

    def copied(_):
        text = "\n".join(f"{name}: {value.replace(chr(10), '; ')}" for name, value in rows)
        subprocess.run(["wl-copy"], input=text, text=True, timeout=5)   # survives this window closing
        copy.set_label("Copied")
    copy.connect("clicked", copied)
    buttons.pack_end(close, False, False, 0)
    buttons.pack_end(copy, False, False, 0)
    body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
    for part in (banner_box, grid, buttons):
        body.add(part)
    window.add(body)
    close.grab_focus()
    window.show_all()
    Gtk.main()


if __name__ == "__main__":
    if sys.argv[1:] == ["--text"]:
        print("\n".join(f"{name}: {value}" for name, value in details()))
    else:
        main()
