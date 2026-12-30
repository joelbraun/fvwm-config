"""Change the Indigo profile without replacing River or application windows."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import time

import start


def cow(*args):
    result = json.loads(subprocess.check_output(["moocow", *args], timeout=5))
    if not result.get("ok"):
        raise RuntimeError(result.get("error"))
    return result.get("data")


def hosts():
    return {w["title"]: w for w in cow("show", "-a", "window")
            if w["app_id"] == "cowbuttons" and w["title"] in
            ("cowbuttons:Toolchest", "cowbuttons:Indigo")}


def apply(profile, directory, restart=False):
    focused = next((w["id"] for w in cow("show", "-a", "window") if w["focused"]
                    and w["app_id"] not in ("cowbuttons", "cowpager", "indigo-status")), None)
    sharp = profile == "sharp"
    start.LARGE = sharp
    os.environ["INDIGO_SCALE"] = "1" if sharp else "1.25"
    size = start.geometry()
    # Allow GTK's output-change handler to finish updating the old profile.
    time.sleep(.6)
    start.render(directory, *size)
    start.modules(directory)
    cow("quit", "-r")
    # The session supervisor recreates these two hosts from the new files.
    expected = {"cowbuttons:Toolchest": 150 if sharp else 120,
                "cowbuttons:Indigo": 200 if sharp else 160}
    closed = set()
    for title, host in hosts().items():
        if restart or host["width"] != expected[title]:
            closed.add(host["id"])
            cow("winops", "-t", "#" + host["id"], "-c")
    for _ in range(25):
        time.sleep(.2)
        panels = hosts()
        if closed & {w["id"] for w in panels.values()}:
            continue
        if {t: w["width"] for t, w in panels.items()} == expected:
            clients = cow("show", "-a", "window")
            if not {"indigo-status", "cowpager"}.issubset({w["app_id"] for w in clients}):
                continue
            if focused and any(w["id"] == focused for w in clients):
                cow("focus", "-t", "#" + focused)
            return size
    raise RuntimeError("Indigo panels did not resize")


def redraw():
    """Redraw everything in the saved theme, keeping the display profile and windows."""
    directory = Path(os.environ["INDIGO_RUN"])
    apply((directory / "profile").read_text().strip(), directory, True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("profile", choices=["sharp", "scaled"])
    args = parser.parse_args()
    directory = Path(os.environ["INDIGO_RUN"])
    if start.TEST or not (directory / "lock").is_socket() or len(hosts()) != 2:
        parser.error("Run inside the Indigo login with both panels open")
    pref = start.preference()
    if pref.exists() and pref.read_text().strip() not in ("sharp", "scaled"):
        parser.error(f"Unrecognized settings in {pref}")
    size = apply(args.profile, directory)
    pref.parent.mkdir(parents=True, exist_ok=True)
    pref.write_text(args.profile + "\n")
    print(f"Indigo {args.profile} · {size[0]} × {size[1]} logical pixels")
