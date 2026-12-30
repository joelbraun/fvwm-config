"""Follow the ambient light sensor. Brightness keys teach it a preferred offset."""
import fcntl
import math
import os
from pathlib import Path
import signal
import sys

import start

SENSOR = ("net.hadess.SensorProxy", "/net/hadess/SensorProxy", "net.hadess.SensorProxy")
THRESHOLD = 5   # ignore smaller differences, in percent
SETTLE = 1500   # ms the light must hold before the screen reacts


def curve(lux):
    return 8 + 22 * math.log10(1 + max(0, lux))


def target(lux, offset):
    return round(max(2, min(100, curve(lux) + offset)))


def setting():
    return start.preference().with_name("auto-brightness")


def load():
    """Return (enabled, offset). The offset is None until one is learned."""
    try:
        words = setting().read_text().split()
        return words[0] != "off", float(words[1]) if len(words) > 1 else None
    except (OSError, ValueError, IndexError):
        return True, None


def save(enabled, offset):
    path = setting()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(("on" if enabled else "off") + ("" if offset is None else f" {offset:.1f}") + "\n")


class Follower:
    """Decides what to do. Screen access is passed in, so tests need no hardware."""
    def __init__(self, read, load=load, save=save):
        self.read, self.load, self.save = read, load, save
        self.lux = self.last = None

    def decide(self, lux):
        """Return a new brightness percentage, or None to leave it alone."""
        enabled, offset = self.load()
        actual = self.read()
        if not enabled:
            self.lux = self.last = None
            return None
        moved = self.last is not None and abs(actual - self.last) > 1
        if offset is None or moved:
            # Changed by hand, under the light that was present before this event.
            offset = actual - curve(lux if self.lux is None else self.lux)
            self.save(True, offset)
        self.lux, self.last = lux, actual
        goal = target(lux, offset)
        return goal if abs(goal - actual) >= THRESHOLD else None


def run():
    from gi.repository import Gio, GLib
    device = next((d for d in sorted(Path("/sys/class/backlight").glob("*"))), None)
    if device is None:
        return
    top = int((device / "max_brightness").read_text())
    bus = Gio.bus_get_sync(Gio.BusType.SYSTEM)
    loop = GLib.MainLoop()
    directory = Path(os.environ["OCTANT_RUN"])
    state = {"lux": None, "timer": 0, "ramp": 0, "held": None}

    def read():
        return round(int((device / "brightness").read_text()) * 100 / top)

    def write(percent):
        bus.call_sync("org.freedesktop.login1", "/org/freedesktop/login1/session/auto",
                      "org.freedesktop.login1.Session", "SetBrightness",
                      GLib.Variant("(ssu)", ("backlight", device.name, round(percent * top / 100))),
                      None, Gio.DBusCallFlags.NONE, 2000)

    follower = Follower(read)

    def step(goal):
        actual = read()
        if (directory / "dimmed").exists() or abs(actual - follower.last) > 1 or actual == goal:
            state["ramp"] = 0   # finished, or a brightness key took over
            return False
        follower.last = actual + (1 if goal > actual else -1)
        write(follower.last)
        return True

    def settle():
        state["timer"] = 0
        if not directory.is_dir():
            loop.quit()
            return False
        if state["lux"] is None or (directory / "dimmed").exists():
            return False   # "octant active" signals us after undoing the idle dim
        goal = follower.decide(state["lux"])
        if goal is not None:
            state["ramp"] = GLib.timeout_add(25, step, goal)
        return False

    def light(lux):
        state["lux"] = lux
        if state["ramp"]:
            GLib.source_remove(state["ramp"])
            state["ramp"] = 0
        if state["timer"]:
            if abs(curve(lux) - curve(state["held"])) < THRESHOLD:
                return
            GLib.source_remove(state["timer"])
        state["held"] = lux
        state["timer"] = GLib.timeout_add(SETTLE, settle)

    def changed(_bus, _sender, _path, _iface, _signal, args):
        values = args.unpack()[1]
        if "LightLevel" in values:
            light(values["LightLevel"])

    def appeared(*_):
        # Claims are lost when the sensor service restarts, so claim each time.
        # Claiming soon after a release can take over ten seconds.
        bus.call(*SENSOR, "ClaimLight", None, None, Gio.DBusCallFlags.NONE, 60000, None, claimed)

    def claimed(_bus, result):
        try:
            bus.call_finish(result)
            reply = bus.call_sync(SENSOR[0], SENSOR[1], "org.freedesktop.DBus.Properties", "Get",
                                  GLib.Variant("(ss)", (SENSOR[2], "LightLevel")),
                                  None, Gio.DBusCallFlags.NONE, 5000)
            light(reply.unpack()[0])
        except GLib.Error as error:
            print("auto-brightness:", error.message, file=sys.stderr, flush=True)

    bus.signal_subscribe(SENSOR[0], "org.freedesktop.DBus.Properties", "PropertiesChanged",
                         SENSOR[1], None, Gio.DBusSignalFlags.NONE, changed)
    Gio.bus_watch_name_on_connection(bus, SENSOR[0], Gio.BusNameWatcherFlags.AUTO_START, appeared, None)

    def undimmed():
        if not state["timer"] and not state["ramp"]:
            settle()
        return True

    GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGUSR1, undimmed)
    (directory / "autobright.pid").write_text(str(os.getpid()))
    loop.run()


if __name__ == "__main__":
    action = sys.argv[1] if len(sys.argv) > 1 else "run"
    if action in ("on", "off"):
        # Forget the old offset when enabling, so it starts from the current level.
        save(action == "on", None)
        print("Automatic brightness", action)
    elif action == "run":
        guard = open(Path(os.environ["OCTANT_RUN"]) / "autobright.lock", "w")
        fcntl.flock(guard, fcntl.LOCK_EX | fcntl.LOCK_NB)
        run()
    else:
        sys.exit("usage: octant auto-brightness [on|off]")
