"""Background apps: receives tray icons (StatusNotifierItem) and lists them as text for the dock.

The listener lives as long as the login, so redrawing the dock does not drop any app.
It writes $INDIGO_RUN/tray.json, which the panel watches.
"""
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import time

WATCHER, WATCHER_PATH = "org.kde.StatusNotifierWatcher", "/StatusNotifierWatcher"
ITEM, MENU, PROPS = "org.kde.StatusNotifierItem", "com.canonical.dbusmenu", "org.freedesktop.DBus.Properties"
XML = f"""<node><interface name="{WATCHER}">
<method name="RegisterStatusNotifierItem"><arg type="s" direction="in"/></method>
<method name="RegisterStatusNotifierHost"><arg type="s" direction="in"/></method>
<property name="RegisteredStatusNotifierItems" type="as" access="read"/>
<property name="IsStatusNotifierHostRegistered" type="b" access="read"/>
<property name="ProtocolVersion" type="i" access="read"/>
<signal name="StatusNotifierItemRegistered"><arg type="s"/></signal>
<signal name="StatusNotifierItemUnregistered"><arg type="s"/></signal>
<signal name="StatusNotifierHostRegistered"/>
</interface></node>"""


def state():
    return Path(os.environ["INDIGO_RUN"]) / "tray.json"


def items():
    try:
        return json.loads(state().read_text())
    except (OSError, ValueError, KeyError):
        return []


def text(rows):
    """The dock row, and whether something wants attention."""
    label = f"{len(rows) or 'No'} Background Item" + ("" if len(rows) == 1 else "s")
    return label, any(r["attention"] for r in rows)


def program(pid):
    """Command name of a process. The command line stays readable for hardened apps."""
    try:
        return Path(Path(f"/proc/{pid}/cmdline").read_bytes().split(b"\0")[0].decode()).name
    except (OSError, UnicodeDecodeError):
        return ""


def launchers():
    """Map executable names to installed applications."""
    from gi.repository import Gio
    found = {}
    for app in Gio.AppInfo.get_all():
        command = Path(app.get_executable() or "").name
        if app.should_show() and command not in ("", "env", "sh", "bash", "flatpak", "python3"):
            found.setdefault(command, app)
    return found


def aliases(app, *more):
    """Names a window of this app may use as its app_id, in lower case."""
    names = [*more]
    if app:
        ident = (app.get_id() or "").removesuffix(".desktop")
        names += [ident, ident.rpartition(".")[2], app.get_startup_wm_class(), app.get_name(), app.get_executable()]
    return sorted({Path(n).name.lower() for n in names if n})


def display_name(app, props, command):
    if app:
        return app.get_name()
    tip = props.get("ToolTip")
    for name in (props.get("Title"), tip[2] if tip and len(tip) > 2 else "", props.get("Id"), command):
        if name and not name.startswith("chrome_status_icon"):
            return " ".join(name.split())[:40]
    return "Unknown app"


def closed(before, after, rows):
    """Background apps whose last window has just gone."""
    return [r for r in rows if before & set(r["aliases"]) and not after & set(r["aliases"])]


def windows():
    reply = json.loads(subprocess.check_output(["moocow", "show", "-a", "window"], timeout=5))
    return {w["app_id"].lower() for w in reply["data"]}


def listen():
    from gi.repository import Gio, GLib
    bus = Gio.bus_get_sync(Gio.BusType.SESSION)
    loop = GLib.MainLoop()
    known, watches, shown = {}, {}, {"windows": windows()}
    seen = Path(os.getenv("XDG_CONFIG_HOME") or Path.home() / ".config") / "indigo-cow/background-seen"

    def publish():
        rows = sorted(known.values(), key=lambda r: r["name"].lower())
        part = state().with_suffix(".new")
        part.write_text(json.dumps(rows))
        part.replace(state())

    def announce(name, value=None):
        bus.emit_signal(None, WATCHER_PATH, WATCHER, name, GLib.Variant("(s)", (value,)) if value else None)

    def refresh(key):
        service, _, path = key.partition("/")
        path = "/" + path
        def pid_ready(_bus, result, props):
            try:
                pid = bus.call_finish(result).unpack()[0]
            except GLib.Error:
                pid = 0
            if key not in watches:
                return
            command = program(pid)
            app = launchers().get(command)
            known[key] = {"service": service, "path": path, "pid": pid, "command": command,
                          "name": display_name(app, props, command), "menu": props.get("Menu", ""),
                          "desktop": app.get_id() if app else "", "aliases": aliases(app, command),
                          "attention": props.get("Status") == "NeedsAttention"}
            publish()
            focus()   # its window may already be open
        def props_ready(_bus, result):
            try:
                props = bus.call_finish(result).unpack()[0]
            except GLib.Error as error:
                print("tray:", key, error.message, file=sys.stderr, flush=True)
                props = {}
            bus.call("org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus",
                     "GetConnectionUnixProcessID", GLib.Variant("(s)", (service,)), None, 0, 3000, None, pid_ready, props)
        bus.call(service, path, PROPS, "GetAll", GLib.Variant("(s)", (ITEM,)), None, 0, 5000, None, props_ready)

    def gone(_bus, name):
        for key in [k for k in watches if k.partition("/")[0] == name]:
            Gio.bus_unwatch_name(watches.pop(key))
            known.pop(key, None)
            announce("StatusNotifierItemUnregistered", key)
        publish()

    def call(_bus, sender, _path, _iface, method, args, invocation):
        invocation.return_value(None)
        if method != "RegisterStatusNotifierItem":
            return
        value = args.unpack()[0]
        key = sender + value if value.startswith("/") else value + "/StatusNotifierItem"
        if key not in watches:
            watches[key] = Gio.bus_watch_name_on_connection(bus, key.partition("/")[0], 0, None, gone)
            announce("StatusNotifierItemRegistered", key)
        refresh(key)

    def get(_bus, _sender, _path, _iface, name):
        return {"RegisteredStatusNotifierItems": GLib.Variant("as", list(watches)),
                "IsStatusNotifierHostRegistered": GLib.Variant("b", True),
                "ProtocolVersion": GLib.Variant("i", 0)}[name]

    def changed(_bus, sender, path, _iface, _signal, _args):
        for key in watches:
            service, _, rest = key.partition("/")
            if "/" + rest == path and (service == sender or not service.startswith(":")):
                refresh(key)

    def focus():
        # CoW reports no window closing, but closing a focused window moves the focus.
        # Its window list lags the event slightly, and one check can serve a burst.
        if known and not shown.get("timer"):
            shown["timer"] = GLib.timeout_add(400, compare)
        return True

    def compare():
        shown["timer"] = 0
        try:
            now = windows()
        except (OSError, ValueError, KeyError, subprocess.SubprocessError):
            return False
        before, shown["windows"] = shown["windows"], now
        told = seen.read_text().splitlines() if seen.exists() else []
        for row in closed(before, now, known.values()):
            if row["command"] not in told:
                seen.parent.mkdir(parents=True, exist_ok=True)
                with seen.open("a") as file:
                    file.write(row["command"] + "\n")
                GLib.timeout_add(700, still_running, dict(row))
        return False

    def still_running(row):
        # Quitting also closes the window, so only speak up if it stayed.
        if any(r["pid"] == row["pid"] for r in known.values()):
            subprocess.Popen(["moocow", "notify", "-n", "IndigoTray", "-t", "7000",
                              f"{row['name']} is still running. Click Background Items in the dock to open or quit it."],
                             stdout=subprocess.DEVNULL)
        return False

    publish()
    Path(os.environ["INDIGO_RUN"], "tray.pid").write_text(f"{os.getpid()}\n")   # sh read needs the newline
    GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGUSR2, focus)
    bus.register_object(WATCHER_PATH, Gio.DBusNodeInfo.new_for_xml(XML).interfaces[0], call, get, None)
    bus.signal_subscribe(None, ITEM, None, None, None, 0, changed)
    Gio.bus_own_name_on_connection(bus, f"org.kde.StatusNotifierHost-{os.getpid()}", 0, None, None)
    Gio.bus_own_name_on_connection(bus, WATCHER, 0, lambda *_: announce("StatusNotifierHostRegistered"),
                                   lambda *_: loop.quit())
    loop.run()


def request(service, path, interface, method, args=None, timeout=5000):
    from gi.repository import Gio
    return Gio.bus_get_sync(Gio.BusType.SESSION).call_sync(service, path, interface, method, args, None, 0, timeout)


def flatten(node):
    """(id, label, children) for the usable entries of a DBusMenu layout."""
    rows = []
    for child in node[2]:
        ident, props, _ = child
        label = props.get("label", "").replace("__", "\0").replace("_", "").replace("\0", "_").strip()
        if not label or not props.get("visible", True) or not props.get("enabled", True) or props.get("type") == "separator":
            continue
        mark = "* " if props.get("toggle-state") == 1 else ""
        rows.append((ident, mark + label, flatten(child)))
    return rows


def layout(row):
    from gi.repository import GLib
    if not row["menu"] or row["menu"] == "/NO_DBUSMENU":
        return []
    try:
        try:
            request(row["service"], row["menu"], MENU, "AboutToShow", GLib.Variant("(i)", (0,)), 2000)
        except GLib.Error:
            pass
        return flatten(request(row["service"], row["menu"], MENU, "GetLayout",
                               GLib.Variant("(iias)", (0, -1, []))).unpack()[1])
    except GLib.Error as error:
        print("tray:", error.message, file=sys.stderr)
        return []


def press(row, ident):
    from gi.repository import GLib
    request(row["service"], row["menu"], MENU, "Event",
            GLib.Variant("(isvu)", (ident, "clicked", GLib.Variant("i", 0), int(time.time()) & 0xffffffff)))


def reveal(row):
    from gi.repository import Gio, GLib
    try:
        request(row["service"], row["path"], ITEM, "Activate", GLib.Variant("(ii)", (0, 0)))
    except GLib.Error:   # menu-only icons: launching again usually raises the running copy
        app = Gio.DesktopAppInfo.new(row["desktop"]) if row["desktop"] else None
        if app:
            app.launch([], None)


def quits(label):
    return label.lower().split()[:1] in (["quit"], ["exit"])


def app_menu(row, choose):
    def submenu(title, rows):
        choose(title, [(label + ("  ›" if kids else ""),
                        (lambda label=label, kids=kids: submenu(label, kids)) if kids else
                        (lambda ident=ident: press(row, ident))) for ident, label, kids in rows])
    own = layout(row)
    entries = [("Open", lambda: reveal(row))]
    entries += [(label + ("  ›" if kids else ""),
                 (lambda label=label, kids=kids: submenu(label, kids)) if kids else
                 (lambda ident=ident: press(row, ident))) for ident, label, kids in own]
    # A sandboxed app's connection belongs to its proxy, which must not be killed.
    if not any(quits(label) for _, label, _ in own) and row["pid"] and row["command"] not in ("", "xdg-dbus-proxy"):
        entries.append(("Quit", lambda: end(row["pid"], row["command"])))
    choose(row["name"], entries)


def menu(choose):
    rows = items()
    if not rows:
        return choose("Background", [("No apps are running in the background", lambda: None)])
    if len(rows) == 1:
        return app_menu(rows[0], choose)
    choose("Background", [(r["name"] + ("  (needs attention)" if r["attention"] else ""),
                           lambda r=r: app_menu(r, choose)) for r in rows])


def end(pid, command):
    if program(pid) == command:   # the number may have been reused meanwhile
        os.kill(pid, signal.SIGTERM)


def running():
    """(name, pid, command, MB) for installed apps this user is running, without their helpers."""
    apps, rows, commands, parents = launchers(), [], {}, {}
    for path in Path("/proc").glob("[0-9]*"):
        try:
            if path.stat().st_uid == os.getuid():
                pid = int(path.name)
                commands[pid] = program(pid)
                parents[pid] = int((path / "stat").read_text().rpartition(")")[2].split()[1])
        except (OSError, ValueError, IndexError):
            continue
    for pid, command in commands.items():
        if command in apps and commands.get(parents.get(pid)) != command:
            try:
                size = int(Path(f"/proc/{pid}/statm").read_text().split()[1]) * os.sysconf("SC_PAGE_SIZE") >> 20
            except (OSError, ValueError):
                continue
            rows.append((apps[command].get_name(), pid, command, size))
    return sorted(rows, key=lambda r: r[0].lower())


def running_menu(choose):
    def ask(name, pid, command):
        choose(f"Quit {name}? Unsaved work may be lost", [("Cancel", lambda: None), (f"Quit {name}", lambda: end(pid, command))])
    choose("Running Programs", [(f"{name}  {size} MB", lambda name=name, pid=pid, command=command: ask(name, pid, command))
                                for name, pid, command, size in running()])


if __name__ == "__main__":
    if sys.argv[1:] == ["running"]:
        from status import choice
        running_menu(choice)
    else:
        listen()
