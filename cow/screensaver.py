"""Tell other programs when the screen locks: logind's LockedHint, and the ScreenSaver signal GNOME sends.

1Password 8.12 looks for a ScreenSaver service. It appears to use logind only for sleep.
start.py writes 1 to standard input once the lock is confirmed and 0 after an unlock.
"""
import subprocess
import sys
import time

NAME, PATH = "org.gnome.ScreenSaver", "/org/gnome/ScreenSaver"
XML = f"""<node><interface name="{NAME}">
<method name="Lock"/>
<method name="GetActive"><arg type="b" direction="out"/></method>
<method name="SetActive"><arg type="b" direction="in"/></method>
<method name="GetActiveTime"><arg type="u" direction="out"/></method>
<signal name="ActiveChanged"><arg type="b"/></signal>
</interface></node>"""


def main():
    from gi.repository import Gio, GLib
    bus = Gio.bus_get_sync(Gio.BusType.SESSION)
    loop = GLib.MainLoop()
    since = None

    def hint(locked):
        try:
            Gio.bus_get_sync(Gio.BusType.SYSTEM).call_sync(
                "org.freedesktop.login1", "/org/freedesktop/login1/session/auto", "org.freedesktop.login1.Session",
                "SetLockedHint", GLib.Variant("(b)", (locked,)), None, Gio.DBusCallFlags.NONE, 2000)
        except GLib.Error as error:
            print("screensaver:", error.message, file=sys.stderr, flush=True)

    def read(stream, _condition):
        nonlocal since
        line = stream.readline()
        if not line:
            loop.quit()
            return False
        locked = line.strip() == b"1"
        if locked != (since is not None):
            since = time.monotonic() if locked else None
            bus.emit_signal(None, PATH, NAME, "ActiveChanged", GLib.Variant("(b)", (locked,)))
            hint(locked)
        return True

    def call(_bus, _sender, _path, _iface, method, args, invocation):
        reply = None
        if method == "GetActive":
            reply = GLib.Variant("(b)", (since is not None,))
        elif method == "GetActiveTime":
            reply = GLib.Variant("(u)", (int(time.monotonic() - since) if since is not None else 0,))
        elif method == "Lock" or args.unpack()[0]:
            subprocess.Popen(["indigo", "lock"])
        # SetActive(false) is ignored: only the lock screen may unlock.
        invocation.return_value(reply)

    bus.register_object(PATH, Gio.DBusNodeInfo.new_for_xml(XML).interfaces[0], call, None, None)
    Gio.bus_own_name_on_connection(bus, NAME, Gio.BusNameOwnerFlags.NONE, None, None)
    # Unbuffered, so a line never waits unseen behind the one just read.
    GLib.io_add_watch(open(0, "rb", buffering=0), GLib.PRIORITY_DEFAULT, GLib.IO_IN | GLib.IO_HUP, read)
    loop.run()


if __name__ == "__main__":
    main()
