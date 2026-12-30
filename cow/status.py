"""Native Wayland status client. Import data and actions only, never FvwmMFL."""
import fcntl
import importlib.util
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import time
import messages
import theme as themes
import tray
from concurrent.futures import ThreadPoolExecutor

spec = importlib.util.spec_from_file_location("net", Path(__file__).resolve().parents[1] / "fvwm/scripts/netctl.py")
net = importlib.util.module_from_spec(spec)
spec.loader.exec_module(net)
TEST = bool(os.getenv("INDIGO_TEST"))
net.refresh = lambda: None  # panel observes service events independently

def spawn(*cmd, start=net.spawn):
    if cmd[0] == "rofi":   # the calendar otherwise uses rofi's own default look
        look = themes.current()
        cmd = ("rofi", "-no-config", "-theme", str(Path(os.environ["INDIGO_RUN"]) / "launcher.rasi"),
               *(themes.tint(arg, look) for arg in cmd[1:]))
    start(*cmd)


net.spawn = spawn
net.error = lambda _: net.run("rofi", "-e", "Operation failed. Check connection settings.")


def lock(suspend=False):
    if suspend and TEST:
        return False
    with socket.socket(socket.AF_UNIX) as client:
        client.settimeout(5)
        client.connect(str(Path(os.environ["INDIGO_RUN"]) / "lock"))
        if client.recv(32) != b"locked\n":
            return False
    return not suspend or net.run("systemctl", "suspend", timeout=30)[0] == 0


def idle():
    """Lock, and also suspend when running on battery."""
    # Read the kernel's view: UPower has been seen reporting stale AC state.
    b = net.battery()
    return lock(bool(b and not b["ac"] and b["status"] == "Discharging"))


class Alarm:
    def __init__(self):
        self.level = self.last = 0

    def check(self, b, now, notify, sleep):
        if not b or b["ac"] or b["status"] != "Discharging":
            self.level = 0
            return
        pct = b["pct"]
        level = sum(pct <= n for n in (net.BAT_WARN, net.BAT_CRIT, net.BAT_SUSPEND))
        if level > self.level or level == 3 and now - self.last >= net.BAT_RESUSPEND_AFTER:
            self.level, self.last = level, now
            notify(f"Battery at {pct}%. " + ("Locking for suspend." if level == 3 else "Plug in now."))
            if level == 3 and not sleep():
                notify("Suspend failed. Check the lock and connect power.")


PROFILES = ("org.freedesktop.UPower.PowerProfiles", "/org/freedesktop/UPower/PowerProfiles",
            "org.freedesktop.UPower.PowerProfiles")
BAT_SAVER = 20


def profile():
    rc, out, _ = net.run("busctl", "--system", "--json=short", "get-property", *PROFILES, "ActiveProfile")
    return json.loads(out)["data"] if rc == 0 else None


def set_profile(name):
    if net.run("busctl", "--system", "set-property", *PROFILES, "ActiveProfile", "s", name)[0]:
        net.error(None)


class Saver:
    """Hold the power-saver profile while the battery is low, like GNOME."""
    def __init__(self, call):
        self.call, self.cookie = call, None

    def check(self, b):
        try:
            if self.cookie is None:
                if b and not b["ac"] and b["status"] == "Discharging" and b["pct"] <= BAT_SAVER:
                    self.cookie = self.call("HoldProfile", "(sss)", ("power-saver", "Battery low", "indigo"))
            elif not b or b["ac"]:
                cookie, self.cookie = self.cookie, None
                self.call("ReleaseProfile", "(u)", (cookie,))
        except Exception as error:   # no profile service, or the user already overrode the hold
            print("power saver:", error, file=sys.stderr, flush=True)


def unplugged_idle(b):
    """True once if power was lost after the idle lock, which only suspends on battery."""
    marker = Path(os.environ["INDIGO_RUN"]) / "idle"
    if b and not b["ac"] and b["status"] == "Discharging" and marker.exists():
        marker.unlink(missing_ok=True)
        return True
    return False


def remaining(b):
    """Time to empty or full from the kernel's current draw, or None."""
    now = full = power = 0
    try:
        for x in b["bats"]:
            now += int(net.supply_attr(x["name"], "energy_now"))
            full += int(net.supply_attr(x["name"], "energy_full"))
            power += abs(int(net.supply_attr(x["name"], "power_now")))
    except ValueError:
        return None
    left = {"Discharging": now, "Charging": full - now}.get(b["status"])
    if not power or left is None:
        return None
    minutes = round(left * 60 / power)
    return f"{minutes // 60}:{minutes % 60:02} " + ("until full" if b["status"] == "Charging" else "remaining")


def confirm(label, verb):
    choice(label + "?", [("Cancel", lambda: None), (label, lambda: net.run("systemctl", verb, timeout=30))])


def indicator(title, percent):
    if percent is None:
        return title + " unavailable"
    count = max(0, min(20, (percent + 2) // 5))
    bar = "\u2009".join("■" * count + "□" * (20 - count))
    return f"{title}   {percent}%\n{bar}"


def media(kind, action, value=None):
    # Serialize repeated keys with panel clicks. Read back the actual device
    # level so rounding, clipping and mute state match what the user hears.
    with open(Path(os.environ["INDIGO_RUN"]) / "media.lock", "a") as guard:
        fcntl.flock(guard, fcntl.LOCK_EX)
        if kind == "bright":
            net.bright(action, value)
            text = indicator("Brightness", net.brightness())
        else:
            net.vol(action, value)
            level = net.volume()
            if level is None:
                text = indicator("Volume", None)
            else:
                pct, muted = level
                title = "Muted" if muted else "Unmuted" if action == "mute" else "Volume"
                text = indicator(title, pct)
        net.run("moocow", "notify", "-c", "-n", "IndigoMedia", "-t", "1400", text)


def choice(title, entries):
    labels = [" ".join(label.splitlines()) for label, _ in entries]
    rc, index, _ = net.run("rofi", "-no-config", "-theme", str(Path(os.environ["INDIGO_RUN"]) / "launcher.rasi"),
                           "-dmenu", "-no-custom", "-format", "i", "-p", title,
                           input="\n".join(labels), timeout=180)
    if not rc and index.isdigit() and int(index) < len(entries):
        entries[int(index)][1]()


def menu(row):
    if row == "theme":
        # Detached, because redrawing restarts this panel.
        return net.spawn("indigo", "theme", "toggle")
    if row == "msgs":
        return messages.menu(choice)
    if row == "apps":
        return tray.menu(choice)
    if row == "clock":
        return net.show_calendar()
    if row == "bat":
        b = net.battery()
        items = [(net.battery_text(b), lambda: None)]
        if b:
            items += [(f"{x['name']}  {x['pct']}%  {x['status']}", lambda: None) for x in b["bats"]]
            left = remaining(b)
            if left:
                items.append((left, lambda: None))
        active = profile()
        if active:
            items += [(f"Profile: {label}" + ("  (current)" if name == active else ""), lambda name=name: set_profile(name))
                      for name, label in (("performance", "Performance"), ("balanced", "Balanced"),
                                          ("power-saver", "Power Saver"))]
        items += [(f"Brightness {n}%", lambda n=n: media("bright", "set", n)) for n in (100, 75, 50, 25)]
        items.append(("Lock Screen", lock))
        if not TEST:
            items += [("Suspend", lambda: lock(True)), ("Restart...", lambda: confirm("Restart", "reboot")),
                      ("Power Off...", lambda: confirm("Power Off", "poweroff"))]
        return choice("Power", items)
    if row == "vol":
        return choice("Volume", [("Toggle mute", lambda: media("vol", "mute"))] +
                      [(f"{n}%", lambda n=n: media("vol", "set", n)) for n in (100, 75, 50, 25, 10)] +
                      [("Mixer", lambda: net.spawn("pavucontrol"))])
    if row == "bt":
        on = net.bt_powered()
        return choice("Bluetooth", [("Turn off" if on else "Turn on", lambda: net.bt_power("off" if on else "on"))] +
                      [(name, lambda addr=addr: net.bt_toggle(addr)) for addr, name in net.bt_devices("Paired")] +
                      [("Pair...", lambda: net.spawn("indigo", "term", "--", "bluetoothctl"))])
    net.spawn("nmcli", "dev", "wifi", "rescan")
    choice("Wi-Fi", [("Toggle radio", net.wifi_toggle), ("Disconnect", net.wifi_disconnect)] +
           [(f"{n['ssid']}  {n['sig']}%  {n['sec']}", lambda n=n: net.wifi_connect(n["ssid"].encode().hex()))
            for n in net.scan()])


def face(key, value):
    """(icon name, text) for a dock row. The icon replaces the row's name where the rest is clear."""
    name, _, rest = value.partition("  ")
    words = f"{name} {'N/A' if rest == 'n/a' else rest.title()}"   # "Wi-Fi  not connected" reads "Wi-Fi Not Connected"
    if key == "bat":
        if not rest[:1].isdigit():
            return "ac-adapter-symbolic", "AC Power"
        level = round(int(rest.split("%")[0]) / 10) * 10
        state = "-charging" if "charging" in rest else "-plugged-in" if rest.endswith("AC") else ""
        if level == 100 and state == "-charging":
            state = "-charged"
        return f"battery-level-{level}{state}-symbolic", rest.replace("charging", "Charging")
    if key == "wifi":
        if name == "Wired":
            return "network-wired-symbolic", rest
        idle = rest in ("off", "not connected", "n/a", "[hidden]")
        icon = {"off": "disabled", "n/a": "disabled", "not connected": "offline"}.get(rest, "signal-excellent")
        return f"network-wireless-{icon}-symbolic", words if idle else rest
    if key == "bt":
        return (f"bluetooth-{'disabled' if rest in ('off', 'n/a') else 'active'}-symbolic",
                words if rest in ("on", "off", "n/a", "[hidden]") else rest)
    if key == "vol":
        if not rest[:1].isdigit():
            return "audio-volume-muted-symbolic", words
        level = int(rest.split("%")[0])
        return f"audio-volume-{'low' if level < 34 else 'medium' if level < 67 else 'high'}-symbolic", rest
    if key == "theme":
        return ("weather-clear-night-symbolic", "Dark Theme") if rest == "dark" else ("weather-clear-symbolic", "Light Theme")
    if key == "msgs":
        return f"mail-{'read' if value.startswith('No ') else 'unread'}-symbolic", value
    return {"apps": "view-list-bullet-symbolic", "clock": "preferences-system-time-symbolic"}[key], value


NM = "org.freedesktop.NetworkManager"
BT = "org.bluez"


def service_text(bus, key):
    from gi.repository import Gio, GLib
    def call(service, path, interface, method, args=None):
        return bus.call_sync(service, path, interface, method, args, None,
                             Gio.DBusCallFlags.NO_AUTO_START, 1500, None).unpack()[0]

    def properties(path, interface):
        return call(NM, path, "org.freedesktop.DBus.Properties", "GetAll",
                    GLib.Variant("(s)", (interface,)))
    try:
        if key == "wifi":
            manager = properties("/org/freedesktop/NetworkManager", NM)
            wired = None
            for path in manager["ActiveConnections"]:
                active = properties(path, NM + ".Connection.Active")
                if active["State"] != 2:
                    continue
                if active["Type"] == "802-11-wireless":
                    return "Wi-Fi  " + active["Id"]
                if active["Type"] == "802-3-ethernet":
                    wired = active["Id"]
            if wired:
                return "Wired  " + wired
            return "Wi-Fi  " + ("not connected" if manager["WirelessEnabled"] else "off")
        objects = call(BT, "/", "org.freedesktop.DBus.ObjectManager", "GetManagedObjects")
        adapters = [o["org.bluez.Adapter1"] for o in objects.values() if "org.bluez.Adapter1" in o]
        if not adapters:
            return "Bluetooth  n/a"
        if not any(a.get("Powered") for a in adapters):
            return "Bluetooth  off"
        devices = [o["org.bluez.Device1"] for o in objects.values() if "org.bluez.Device1" in o]
        names = [d.get("Alias", "device") for d in devices if d.get("Connected")]
        return "Bluetooth  " + ("on" if not names else names[0] if len(names)==1 else f"{len(names)} devices")
    except (GLib.Error, KeyError):
        return "Wi-Fi  n/a" if key == "wifi" else "Bluetooth  n/a"


def panel():
    import gi
    gi.require_version("Gtk", "3.0")
    from gi.repository import GLib, Gio, Gtk, Gdk, Pango
    GLib.set_prgname("indigo-status")
    Gtk.init([])
    win = Gtk.Window(title="Indigo status")
    win.set_decorated(False)
    win.connect("destroy", Gtk.main_quit)
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, homogeneous=True)
    win.add(box)
    css = Gtk.CssProvider()
    large = os.getenv("INDIGO_LARGE") == "1"
    theme = b"""
    button {background: #a8b4bd; color: #000000; border-radius: 0; min-height: 0;
      padding: 0 6px; margin: 0; font: italic bold 12px "Nimbus Sans";
      border: 1px solid; border-color: #d6dee4 #5c6873 #5c6873 #d6dee4;}
    button.low {background: #b0483a; color: white;}
    button.attention {background: #d2aaa0;}
    button:hover {background: #c7d2d9; color: #000000;}
    button:active {background: #d2aaa0; border-color: #5c6873 #d6dee4 #d6dee4 #5c6873;}
    """
    look = themes.current()
    theme = themes.tint(theme.decode(), look).encode()
    css.load_from_data(theme.replace(b"12px", b"15px") if large else theme)
    Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), css, 800)
    alarm = Alarm()
    def profiles(method, kind, args):
        reply = bus.call_sync(*PROFILES, method, GLib.Variant(kind, args), None,
                              Gio.DBusCallFlags.NONE, 5000, None).unpack()
        return reply[0] if reply else None
    saver = Saver(profiles)
    pool = ThreadPoolExecutor(1)
    actions = ThreadPoolExecutor(1)
    buttons, images, labels, shown = {}, {}, {}, {}
    pending = set()
    busy = False
    timer = None

    def show(key, value):
        if shown.get(key) != value:
            shown[key] = value
            icon, label = face(key, value)
            images[key].set_from_icon_name(icon, Gtk.IconSize.MENU)
            labels[key].set_text(label)
            buttons[key].get_accessible().set_name(value)

    def update(values, low):
        nonlocal busy
        for key, value in values.items():
            button = buttons[key]
            show(key, value)
            if key == "bat":
                ctx = button.get_style_context()
                if low != ctx.has_class("low"):
                    (ctx.add_class if low else ctx.remove_class)("low")
        busy = False
        if pending:
            schedule()

    def read(keys):
        values = {}
        low = False
        try:
            for key in keys:
                if key == "bat":
                    b = net.battery()
                    low = bool(b and b["pct"] < 10)
                    values[key] = net.battery_text(b)
                    if not TEST:
                        alarm.check(b, time.monotonic(), lambda msg: net.run("moocow", "notify", "-t", "30000", msg),
                                    lambda: lock(True))
                        saver.check(b)
                        if unplugged_idle(b):
                            lock(True)
                elif key in ("wifi", "bt") and os.getenv("INDIGO_REDACT"):
                    values[key] = "Wi-Fi  [hidden]" if key == "wifi" else "Bluetooth  [hidden]"
                elif key in ("wifi", "bt"):
                    values[key] = service_text(bus, key)
                else:
                    values[key] = net.volume_text() if key == "vol" else net.clock_text()
        finally:
            GLib.idle_add(update, values, low)

    def flush():
        nonlocal busy, timer
        timer = None
        busy = True
        pool.submit(read, pending.copy())
        pending.clear()

    def schedule(*keys):
        nonlocal timer
        pending.update(keys)
        if timer is None and not busy:
            timer = GLib.timeout_add(180, flush)

    def fallback():
        schedule("bat", "clock", "bt", "wifi")
        if pulse.poll() is not None or "vol" not in shown:
            schedule("vol")
        GLib.timeout_add(int(30050 - time.time() % 30 * 1000), fallback)

    def volume(_, event):
        if event.type == Gdk.EventType.BUTTON_PRESS:
            if event.button != 3:
                return False
            action = "mute"
        else:
            if event.direction == Gdk.ScrollDirection.SMOOTH:
                if not event.delta_y:
                    return True
                action = "up" if event.delta_y < 0 else "down"
            else:
                action = "up" if event.direction == Gdk.ScrollDirection.UP else "down"
        actions.submit(media, "vol", action)
        return True

    for key in ("bat", "wifi", "bt", "vol", "msgs", "apps", "theme", "clock"):
        btn = buttons[key] = Gtk.Button()
        btn.set_size_request(160, 22)
        label = labels[key] = Gtk.Label(label="…", xalign=0)
        label.set_ellipsize(Pango.EllipsizeMode.END)
        image = images[key] = Gtk.Image()
        image.set_pixel_size(18 if large else 14)
        row = Gtk.Box(spacing=8 if large else 6)
        row.pack_start(image, False, False, 0)
        row.pack_start(label, True, True, 0)
        btn.add(row)
        if key == "theme":
            show(key, "Theme  " + look)
        btn.connect("clicked", lambda _, k=key: actions.submit(menu, k))
        if key == "vol":
            btn.add_events(Gdk.EventMask.SCROLL_MASK | Gdk.EventMask.SMOOTH_SCROLL_MASK)
            btn.connect("scroll-event", volume)
            btn.connect("button-press-event", volume)
        box.pack_start(btn, True, True, 0)
    bus = Gio.bus_get_sync(Gio.BusType.SYSTEM)
    def changed(connection, sender, path, interface, signal, params, key):
        iface, fields, invalidated = params.unpack()
        if key == "wifi" and (iface not in (NM, NM+".Connection.Active") or
                              not {"State", "ActiveConnections", "WirelessEnabled", "Id"}.intersection(fields)):
            return
        if key == "bt" and not {"Powered", "Connected", "Alias"}.intersection(fields):
            return
        schedule(key)

    for service, key in ((NM, "wifi"), (BT, "bt"),
                         ("org.freedesktop.UPower", "bat")):
        bus.signal_subscribe(service, "org.freedesktop.DBus.Properties", "PropertiesChanged",
                             None, None, Gio.DBusSignalFlags.NONE, changed, key)
    pulse = subprocess.Popen(["setpriv", "--pdeathsig", "TERM", "pactl", "subscribe"], stdout=subprocess.PIPE, bufsize=0)
    def audio(stream, condition):
        line = stream.readline()
        if b"on sink " in line or b"on server " in line:
            schedule("vol")
        return bool(line)
    GLib.io_add_watch(pulse.stdout, GLib.PRIORITY_DEFAULT, GLib.IO_IN | GLib.IO_HUP, audio)
    # Watch geometry changes in the existing GTK event loop, outside the
    # high-frequency CoW window status feed. Refresh only after a real resize.
    def dimensions():
        display = win.get_display()
        monitor = display.get_monitor_at_window(win.get_window())
        rect = monitor.get_geometry()
        return rect.width, rect.height

    def resize(*_):
        nonlocal size
        current = dimensions()
        if current != size:
            size = current
            pool.submit(reconfigure, *current)

    def reconfigure(width, height):
        from start import render, iconbox
        directory = Path(os.environ["INDIGO_RUN"])
        config = render(directory, width, height)
        image = next(line for line in config.read_text().splitlines() if line.startswith("background image "))
        net.run("moocow", *image.split(" ", 2))
        net.run("moocow", "icon-placement", "box", iconbox(width))

    def background(*_):
        label, attention = tray.text(tray.items())
        show("apps", label)
        ctx = buttons["apps"].get_style_context()
        (ctx.add_class if attention else ctx.remove_class)("attention")

    watch = Gio.File.new_for_path(str(tray.state())).monitor_file(Gio.FileMonitorFlags.WATCH_MOVES, None)
    watch.connect("changed", background)
    background()
    inbox = Gio.File.new_for_path(str(messages.state())).monitor_file(Gio.FileMonitorFlags.WATCH_MOVES, None)
    inbox.connect("changed", lambda *_: show("msgs", messages.text(messages.missed())))
    show("msgs", messages.text(messages.missed()))
    win.show_all()
    size = dimensions()
    win.get_screen().connect("monitors-changed", resize)
    fallback()
    Gtk.main()
    pulse.terminate()


if __name__ == "__main__":
    os.environ.update(LC_ALL="C.UTF-8", GDK_BACKEND="wayland")
    cmd = sys.argv[1]
    if cmd == "panel":
        guard = open(Path(os.environ["INDIGO_RUN"]) / "panel.lock", "w")
        fcntl.flock(guard, fcntl.LOCK_EX | fcntl.LOCK_NB)
        panel()
    elif cmd in ("vol", "bright"):
        media(cmd, *sys.argv[2:])
    elif cmd == "idle":
        sys.exit(0 if idle() else 1)
    else:
        sys.exit(0 if lock(cmd == "suspend") else 1)
