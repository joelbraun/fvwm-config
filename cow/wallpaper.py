"""Wallpaper picker for ~/Pictures/Wallpapers. The choice survives logins and display changes."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

TYPES = (".png", ".jpg", ".jpeg", ".webp", ".svg", ".xpm")
TILE_BELOW = 512  # Images smaller than this on both sides tile at their own size.
BUILTIN = {"gradient": "Indigo Magic", "flat": "Indigo Flat"}


def folder():
    return Path.home() / "Pictures/Wallpapers"


def state():
    return Path(os.getenv("XDG_CONFIG_HOME") or Path.home() / ".config") / "indigo-cow/wallpaper"


def saved():
    try:
        return state().read_text().rstrip("\n") or "gradient"
    except OSError:
        return "gradient"


def images():
    if not folder().is_dir():
        return []
    return sorted((p for p in folder().iterdir() if p.suffix.lower() in TYPES and p.is_file()),
                  key=lambda p: p.name.lower())


def prepare(directory, width, height, choice):
    """Return the CoW image value for a choice: a PNG in the session folder, or none."""
    if choice == "flat":
        return "none"
    source = directory / "indigo.png" if choice == "gradient" else folder() / choice.removeprefix("file:")
    # CoW caches by path, so the name changes whenever the content would.
    stamp = f"{choice}\0{source.stat().st_mtime_ns}\0{width}x{height}"
    dest = directory / f"wall-{hashlib.sha256(os.fsencode(stamp)).hexdigest()[:16]}.png"
    dest.unlink(missing_ok=True)
    if choice == "gradient":
        dest.hardlink_to(source)
        return str(dest)
    size = subprocess.check_output(["magick", "identify", "-format", "%w %h\n", str(source)],
                                   timeout=30, text=True)
    w, h = map(int, size.splitlines()[0].split())
    args = ["magick", str(source), "-delete", "1--1", "-auto-orient"]
    if w >= TILE_BELOW or h >= TILE_BELOW:
        # CoW never scales, so fill the screen and crop the overflow here.
        box = f"{width}x{height}"
        args += ["-resize", box + "^", "-gravity", "center", "-extent", box]
    subprocess.run(args + [f"png:{dest}"], check=True, timeout=60)
    return str(dest)


def configure(directory, width, height, choice):
    """Put the choice in the session's cow.conf, so a reload keeps it."""
    value = prepare(directory, width, height, choice)
    path = directory / "cow.conf"
    lines = [f"background image {value}" if line.startswith("background image ") else line
             for line in path.read_text().splitlines()]
    path.write_text("\n".join(lines) + "\n")
    return value


def moocow(*args):
    reply = json.loads(subprocess.check_output(["moocow", *args], timeout=5))
    if not reply.get("ok"):
        raise RuntimeError(reply.get("error"))


def apply(choice):
    from start import output
    panel = output()
    mode = next(m for m in panel["modes"] if m["current"])
    width, height = (round(mode[k] / panel["scale"]) for k in ("width", "height"))
    moocow("background", "image", configure(Path(os.environ["INDIGO_RUN"]), width, height, choice))
    state().parent.mkdir(parents=True, exist_ok=True)
    state().write_text(choice + "\n")


def entries():
    """(label, command) pairs. File names travel as hex so no quoting can break them."""
    current = saved()
    mark = lambda choice: "* " if choice == current else ""
    rows = [(mark(c) + label, f"exec indigo wallpaper set {c}") for c, label in BUILTIN.items()]
    rows.append(("-", "-"))
    for path in images():
        label = "".join(ch for ch in path.name if ch.isprintable() and ch not in "\"'\\#$")
        rows.append((mark("file:" + path.name) + label,
                     f"exec indigo wallpaper file {os.fsencode(path.name).hex()}"))
    return rows


def menu():
    folder().mkdir(parents=True, exist_ok=True)
    # Rebuilt on every opening, so newly added files appear.
    # Fails harmlessly the first time, when the menu does not exist yet.
    subprocess.run(["moocow", "menu-clear", "Wallpapers"], capture_output=True, timeout=5)
    for row in [("Wallpapers", "title"), ("From ~/Pictures/Wallpapers", "nop"),
                ("Under 512x512 px: tiled", "nop"), ("-", "-"), *entries()]:
        moocow("menu-add", "Wallpapers", *row)
    moocow("menu-show", "Wallpapers")


def main(command, value=None):
    try:
        if command == "menu":
            menu()
        elif command == "set" and value in BUILTIN:
            apply(value)
        elif command == "file":
            apply("file:" + os.fsdecode(bytes.fromhex(value)))
        else:
            raise SystemExit("usage: indigo wallpaper menu | set gradient|flat | file HEX")
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
        print(f"wallpaper: {error}", file=sys.stderr)
        subprocess.run(["moocow", "notify", "-t", "5000", "Could not set the wallpaper"])
        raise SystemExit(1)


if __name__ == "__main__":
    main(*sys.argv[1:])
