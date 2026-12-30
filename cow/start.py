"""River init. All processes inherit River's login-specific process group."""
import asyncio
import json
import os
from pathlib import Path
import shutil
import signal
import socket
import subprocess
import tempfile
import time
import traceback
import sys

import theme

ROOT = Path(__file__).resolve().parent
TEST = os.getenv("INDIGO_TEST")
LARGE = os.getenv("INDIGO_LARGE") == "1"
spawn = asyncio.create_subprocess_exec
POLKIT_AGENT = "/usr/libexec/polkit-mate-authentication-agent-1"


def preference():
    return Path(os.getenv("XDG_CONFIG_HOME") or Path.home() / ".config") / "indigo-cow/profile"


def use_large_profile():
    # An explicit comparison run always wins over a saved login preference.
    if TEST or "INDIGO_SCALE" in os.environ or "INDIGO_LARGE" in os.environ:
        return os.getenv("INDIGO_LARGE") == "1"
    path = preference()
    return path.is_file() and path.read_text().strip() == "sharp"


def output(name=None, scale=None):
    # On DRM the internal panel may not have committed its first mode yet.
    deadline = time.monotonic() + 8
    while True:
        outputs = json.loads(subprocess.check_output(["wlr-randr", "--json"], timeout=5))
        active = [o for o in outputs if o["enabled"] and (name is None or o["name"] == name)]
        if active:
            panel = next((o for o in active if o["name"].startswith(("eDP", "LVDS"))), active[0])
            if (any(m["current"] for m in panel["modes"]) and
                    (scale is None or abs(panel["scale"] - scale) < .001)):
                return panel
        if time.monotonic() >= deadline:
            raise RuntimeError(f"No active display mode for {name or 'startup'} at scale {scale}")
        time.sleep(.2)


def geometry():
    scale = 1 if LARGE else float(os.getenv("INDIGO_SCALE", "1.25"))
    if scale not in (1, 1.25, 1.5):
        raise ValueError("INDIGO_SCALE must be 1, 1.25 or 1.5")
    name = output()["name"]
    if TEST and os.getenv("INDIGO_MODE"):
        subprocess.run(["wlr-randr", "--output", name, "--custom-mode", os.environ["INDIGO_MODE"]], check=True)
    subprocess.run(["wlr-randr", "--output", name, "--scale", str(scale)], check=True)
    current = output(name, scale)
    mode = next(m for m in current["modes"] if m["current"])
    print(name, mode["width"], mode["height"], "scale", current["scale"], flush=True)
    return tuple(round(mode[k] / current["scale"]) for k in ("width", "height"))


def iconbox(width):
    return f"{max(60, width-(230 if LARGE else 188))}x110+8-8"


def render(directory, width, height):
    # CoW tiles at intrinsic size. Its SVG decoder flattens this gradient.
    from status import net
    look = theme.saved()
    net.gradient_png(str(directory / "indigo.png"), width, height,
                     theme.GRADIENT if look == "dark" else None)
    config = theme.tint((ROOT / "cow.conf").read_text(), look).replace("@ICONS@", str(ROOT.parent / "fvwm/icons"))
    config = config.replace("@BOX@", iconbox(width))
    if LARGE:
        for key, old, new in (("border.width",6,8), ("titlebar.height",22,28),
                              ("Bold Italic",10,13), ("icon.size",48,60),
                              ("padding.y",5,7), ("padding.x",6,8)):
            config = config.replace(f"{key} {old}", f"{key} {new}")
    path = directory / "cow.conf"
    path.write_text(config)
    if not TEST:
        import wallpaper
        try:
            wallpaper.configure(directory, width, height, wallpaper.saved())
        except (OSError, ValueError, subprocess.SubprocessError):
            # A deleted or damaged picture must not stop the login.
            traceback.print_exc()
            wallpaper.configure(directory, width, height, "gradient")
    return path


def modules(directory):
    from chest import build
    look = theme.saved()
    build(ROOT / "toolchest", directory, LARGE, look)
    dock = theme.tint((ROOT / "dock").read_text(), look)
    if LARGE:
        dock = dock.replace("160 height 176", "200 height 224").replace("160 height 120", "200 height 150")
    (directory / "dock").write_text(dock)
    rasi = theme.tint((ROOT.parent / "rofi/irix.rasi").read_text(), look)
    if LARGE:
        import re
        rasi = rasi.replace("Bold Italic 11", "Bold Italic 14")
        rasi = re.sub(r"(\d+)px", lambda m: f"{round(int(m[1]) * 1.25)}px", rasi)
    (directory / "launcher.rasi").write_text(rasi)
    for file in ("pager", "gtklock.css"):
        (directory / file).write_text(theme.tint((ROOT / file).read_text(), look))
    if look == "dark":   # keep the focused window visible on the active page
        pager = directory / "pager"
        pager.write_text(pager.read_text().replace("page.active.bg 0x7d4f49", "page.active.bg 0x4b4348"))
    (directory / "theme").write_text(look)
    (directory / "profile").write_text("sharp" if LARGE else "scaled")


def lockers():
    """Lock commands in order of preference. Each prints a newline once locked."""
    swaylock = ("swaylock", "-C", "/dev/null", "-c", "232c55", "--ready-fd", "1")
    if not shutil.which("gtklock"):
        return [swaylock]
    who = f"{os.getenv('USER', '')}@{socket.gethostname().split('.')[0]} -".replace("%", "%%")
    style = Path(os.getenv("INDIGO_RUN", "")) / "gtklock.css"
    command = ["gtklock", "--config", "/dev/null", "--style", str(style if style.is_file() else ROOT / "gtklock.css"),
               "--layout", str(ROOT / "gtklock.ui"),
               # The layout shows the time format first, then this name before "Password:".
               "--time-format", "%a %b %e  %l:%M %p", "--date-format", who,
               # gtklock runs this only after the compositor confirms the lock.
               "--lock-command", "echo"]
    background = Path(os.getenv("INDIGO_RUN", "")) / "indigo.png"
    if background.is_file():
        command += ["--background", str(background)]
    return [tuple(command), swaylock]


async def desktop_services():
    """Start what GNOME's own session targets would. Failures must not stop the login."""
    portals = preference().parents[1] / "xdg-desktop-portal/indigo-portals.conf"
    try:
        portals.parent.mkdir(parents=True, exist_ok=True)
        portals.write_text((ROOT / "indigo-portals.conf").read_text())
        # Keyring prompts and portals need to know the display and desktop.
        await (await spawn("dbus-update-activation-environment", "--systemd", "WAYLAND_DISPLAY",
                           "DISPLAY", "XDG_CURRENT_DESKTOP", "XDG_SESSION_TYPE")).wait()
        # Portals only run while graphical-session.target is active, and it cannot be
        # started directly. This unit holds it and ends when this process does.
        await (await spawn("systemd-run", "--user", "--quiet", "--collect", "--unit=indigo-session",
                           "--property=BindsTo=graphical-session.target",
                           "--property=Before=graphical-session.target",
                           "waitpid", str(os.getpid()))).wait()
        # The keyring must start within two minutes to receive the password from GDM.
        await spawn("systemctl", "--user", "--no-block", "start", "oo7-daemon.service")
    except OSError:
        traceback.print_exc()


class Locker:
    WAIT = 2   # seconds per locker, so two fit in the 5 that logind delays sleep

    def __init__(self, announce=None):
        self.announce, self.watch = announce, None
        self.mutex = asyncio.Lock()
        self.child = None
        self.slow = {}   # pending read: process, for lockers that have not confirmed yet

    async def lock(self):
        async with self.mutex:
            if self.child and self.child.returncode is None:
                return True
            self.slow = {reading: child for reading, child in self.slow.items() if child.returncode is None}
            commands = lockers()
            if self.slow:
                if await self.confirm():
                    return True
                commands = commands[-1:]
            for command in commands:
                # The compositor lets only one lock, so a late one cannot do harm.
                child = await spawn(*command, stdout=asyncio.subprocess.PIPE)
                self.slow[asyncio.ensure_future(child.stdout.readline())] = child
                if await self.confirm():
                    return True
            return False

    async def confirm(self):
        """Wait for a started locker. Only remember one that positively confirmed the lock."""
        clock = asyncio.get_running_loop().time
        deadline = clock() + self.WAIT
        while self.slow and (left := deadline - clock()) > 0:
            done, _ = await asyncio.wait(self.slow, timeout=left, return_when=asyncio.FIRST_COMPLETED)
            for reading in done:
                child = self.slow.pop(reading)
                if reading.result() == b"\n" and child.returncode is None:
                    self.child = child
                    if self.announce:
                        self.watch = asyncio.create_task(self.follow(child))
                    return True
        return False

    async def follow(self, child):
        """Announce the lock and the unlock. After a crash the compositor stays locked."""
        self.announce(True)
        if await child.wait() == 0:
            self.announce(False)

    async def request(self, reader, writer):
        try:
            if await self.lock():
                writer.write(b"locked\n")
                await writer.drain()
        finally:
            writer.close()


async def announcer():
    """Start screensaver.py and return a function that tells it the lock state."""
    child = await spawn("setpriv", "--pdeathsig", "TERM", "python3", "-B", ROOT / "screensaver.py",
                        stdin=asyncio.subprocess.PIPE)
    def announce(locked):
        if child.returncode is None:   # losing it must never affect locking
            child.stdin.write(b"1\n" if locked else b"0\n")
    return announce


def idle_command():
    return ("swayidle", "-w", "timeout", "600", "indigo idle", "resume", "indigo active",
            "timeout", "570", "indigo dim", "resume", "indigo active",
            # On battery, dim, then lock and power the panel off, after 5 minutes.
            "timeout", "270", "indigo dim battery", "resume", "indigo active",
            "timeout", "300", "indigo screen-off battery", "resume", "indigo screen-on",
            # Power the panel off after 3 idle minutes if locked by hand,
            # or just after the idle lock, and back on with input.
            "timeout", "180", "indigo screen-off locked", "resume", "indigo screen-on",
            "timeout", "610", "indigo screen-off", "resume", "indigo screen-on",
            "lock", "indigo lock", "before-sleep", "indigo lock",
            "after-resume", f"indigo screen-on; kill -USR2 {os.getpid()}")


async def watch_idle():
    """Run swayidle, and restart it after each resume from sleep.

    Its timeouts fire once until there is input, so a machine that woke by itself
    would otherwise stay awake. Returns if swayidle ends for any other reason.
    """
    resumed = asyncio.Event()
    asyncio.get_running_loop().add_signal_handler(signal.SIGUSR2, resumed.set)
    while True:
        resumed.clear()
        child = await spawn(*idle_command())
        ended, wake = asyncio.create_task(child.wait()), asyncio.create_task(resumed.wait())
        await asyncio.wait((ended, wake), return_when=asyncio.FIRST_COMPLETED)
        wake.cancel()
        if ended.done():
            return child.returncode
        child.terminate()
        await ended


async def buttons(config):
    # Closing a utility window must never log out or lose unrelated clients.
    while True:
        child = await spawn("cowbuttons", "-c", config)
        await child.wait()
        await asyncio.sleep(1)


async def start(directory):
    global LARGE
    os.environ["INDIGO_RUN"] = str(directory)
    LARGE = use_large_profile()
    if not TEST:
        # Apps keep their GNOME behavior, while portals pick indigo-portals.conf.
        os.environ["XDG_CURRENT_DESKTOP"] = "Indigo:GNOME"
    if TEST == "smoke":
        return await (await spawn("cow", "-n", "-c", ROOT / "smoke.conf")).wait()
    protocols = subprocess.check_output(["wayland-info"], text=True)
    for name in ("river_window_manager_v1", "wp_fractional_scale_manager_v1",
                 "wp_viewporter", "ext_session_lock_manager_v1"):
        print(name, name in protocols, flush=True)
    if not TEST and "ext_session_lock_manager_v1" not in protocols:
        raise RuntimeError("session lock unavailable")
    config = render(directory, *geometry())
    modules(directory)
    # Started before any app, since some look for a screen saver service only once.
    locker = Locker(None if TEST else await announcer())
    server = await asyncio.start_unix_server(locker.request, directory / "lock")
    async with server:
        wm = await spawn("cow", "-n", "-c", config)
        tasks = [asyncio.create_task(wm.wait())]
        if not TEST:
            await desktop_services()
            tasks.append(asyncio.create_task(watch_idle()))
            # Optional, so it is not in tasks: losing it must not end the session.
            await spawn("setpriv", "--pdeathsig", "TERM", "indigo", "auto-brightness")
            await spawn("setpriv", "--pdeathsig", "TERM", "python3", "-B", ROOT / "touchpad.py")
            for helper in ("tray.py", "messages.py"):
                await spawn("setpriv", "--pdeathsig", "TERM", "python3", "-B", ROOT / helper)
            # Shows the system's password prompts, which GNOME Shell does itself.
            if os.access(POLKIT_AGENT, os.X_OK):
                await spawn("setpriv", "--pdeathsig", "TERM", POLKIT_AGENT)
        for _ in range(100):
            if wm.returncode is not None:
                raise RuntimeError("CoW stopped during startup")
            probe = await spawn("moocow", "nop", stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            if await probe.wait() == 0:
                break
            await asyncio.sleep(.05)
        else:
            raise RuntimeError("CoW IPC not ready")
        for file in ("toolchest", "dock"):
            tasks.append(asyncio.create_task(buttons(directory / file)))
        if TEST == "nested" and os.getenv("INDIGO_CAPTURE"):
            await asyncio.sleep(1.2)
            capture = await spawn(ROOT / "capture", os.environ["INDIGO_CAPTURE"])
            if await capture.wait():
                raise RuntimeError("nested capture failed")
            await (await spawn("moocow", "quit")).wait()
        await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        if wm.returncode is None:
            raise RuntimeError("session helper exited")
        return wm.returncode


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    try:
        with tempfile.TemporaryDirectory(prefix="indigo-", dir=os.environ["XDG_RUNTIME_DIR"]) as folder:
            raise SystemExit(asyncio.run(start(Path(folder))))
    except Exception:
        traceback.print_exc()
        raise
    finally:
        # End only the River that started us, including on init errors.
        parent = int(os.environ["INDIGO_RIVER"])
        if parent > 1 and os.getppid() == parent:
            os.kill(parent, signal.SIGTERM)
