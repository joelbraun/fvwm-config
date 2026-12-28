"""Capture all outputs or a selected rectangle using River's screencopy protocol."""
from datetime import datetime
from pathlib import Path
import shutil
import subprocess
import sys


def save(png):
    pictures = Path.home() / "Pictures"
    if shutil.which("xdg-user-dir"):
        result = subprocess.run(["xdg-user-dir", "PICTURES"], capture_output=True, text=True)
        directory = Path(result.stdout.strip())
        if result.returncode == 0 and directory.is_absolute():
            pictures = directory
    folder = pictures / "Screenshots"
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    path = folder / datetime.now().strftime("Screenshot %Y-%m-%d %H-%M-%S.%f.png")
    with path.open("xb") as stream:
        try:
            stream.write(png)
            stream.flush()
        except OSError:
            path.unlink()
            raise
    return path


def capture(mode):
    command = ["grim"]
    if mode in ("region", "region-copy"):
        slurp = shutil.which("slurp") or Path.home() / ".local/libexec/indigo-cow/slurp"
        result = subprocess.run(
            [slurp, "-d", "-b", "#232c5566", "-c", "#f1d6ce", "-w", "2",
             "-F", "Nimbus Sans"],
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, text=True)
        if result.returncode == 1 and not result.stdout.strip():
            return None  # Escape or click without dragging
        result.check_returncode()
        geometry = result.stdout.strip()
        if not geometry:
            return None
        command.extend(["-g", geometry])
    png = subprocess.check_output([*command, "-"], timeout=10)
    if not png.startswith(b"\x89PNG\r\n\x1a\n"):
        raise ValueError("No PNG received")
    if mode in ("copy", "region-copy"):
        subprocess.run(["wl-copy", "--type", "image/png"], input=png, check=True, timeout=5)
        return "Screenshot copied to clipboard"
    path = save(png)
    return f"Saved in {path.parent.parent.name}/Screenshots\n{path.name}"


if __name__ == "__main__":
    import os
    os.umask(0o077)
    try:
        message = capture(sys.argv[1])
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        print(f"Screenshot failed: {error}", file=sys.stderr)
        message = "Could not capture screenshot"
    if message is None:
        sys.exit(0)
    subprocess.run(["moocow", "notify", "-c", "-n", "IndigoCapture", "-t", "1600", message])
