"""App notifications: pop-ups in the top right corner, and a list of missed ones for the dock.

Nothing is written to disk outside $INDIGO_RUN, which is private and removed at logout.
The lock screen covers pop-ups, so those that time out behind it are listed as missed.
"""
import html
import json
import os
from pathlib import Path
import re
import sys
import time

NAME, PATH = "org.freedesktop.Notifications", "/org/freedesktop/Notifications"
OURS = "org.indigo.Messages"
SECONDS, VISIBLE, KEEP = 7, 4, 50
EXPIRED, DISMISSED, CLOSED = 1, 2, 3
XML = f"""<node><interface name="{NAME}">
<method name="Notify"><arg type="s" direction="in"/><arg type="u" direction="in"/><arg type="s" direction="in"/>
<arg type="s" direction="in"/><arg type="s" direction="in"/><arg type="as" direction="in"/>
<arg type="a{{sv}}" direction="in"/><arg type="i" direction="in"/><arg type="u" direction="out"/></method>
<method name="CloseNotification"><arg type="u" direction="in"/></method>
<method name="GetCapabilities"><arg type="as" direction="out"/></method>
<method name="GetServerInformation"><arg type="s" direction="out"/><arg type="s" direction="out"/>
<arg type="s" direction="out"/><arg type="s" direction="out"/></method>
<signal name="NotificationClosed"><arg type="u"/><arg type="u"/></signal>
<signal name="ActionInvoked"><arg type="u"/><arg type="s"/></signal></interface>
<interface name="{OURS}"><method name="Open"><arg type="u" direction="in"/></method><method name="Clear"/></interface></node>"""
CSS = """
window {background: transparent;}
.card {background: #b4c0c8; border: 2px solid; border-color: #d6dee4 #5c6873 #5c6873 #d6dee4;}
.title {background: #d2aaa0; padding: 3px 4px 3px 8px;}
.urgent .title {background: #b0483a;}
label {color: #000000; font: italic bold 13px "Nimbus Sans";}
.urgent .title label {color: white;}
image {color: #000000;}
label.body {font: 13px "Nimbus Sans";}
.content {padding: 8px;}
button {background: #a8b4bd; color: #000000; border-radius: 0; padding: 2px 8px; min-height: 0; min-width: 0;
  box-shadow: none; text-shadow: none; border: 1px solid; border-color: #d6dee4 #5c6873 #5c6873 #d6dee4;}
button:hover {background: #c7d2d9;}
"""


def state():
    return Path(os.environ["INDIGO_RUN"]) / "messages.json"


def missed():
    try:
        return json.loads(state().read_text())
    except (OSError, ValueError, KeyError):
        return []


def text(rows):
    return f"{len(rows) or 'No'} Message" + ("" if len(rows) == 1 else "s")


def plain(markup, limit=600):
    """Body text without markup. Senders are not trusted to supply valid markup."""
    markup = re.sub(r"<br\s*/?>", "\n", markup)
    return html.unescape(re.sub(r"</?(?:b|i|u|a|img|span|p)\b[^>]*>", "", markup)).strip()[:limit]


def pairs(actions):
    """(default action or None, [(key, label)]) from the flat D-Bus list."""
    found = list(zip(actions[::2], actions[1::2]))
    default = next((key for key, _ in found if key == "default"), None)
    return default, [(key, label) for key, label in found if key != "default" and label][:3]


def lifetime(urgency, timeout):
    """Seconds on screen, or None to stay until dismissed."""
    if urgency == 2 or timeout == 0:
        return None
    return SECONDS if timeout < 0 else max(3, min(30, timeout / 1000))


def sound(data):
    """Whether image data really covers the size it claims. GdkPixbuf does not check the stride."""
    width, height, stride, alpha, bits, channels, raw = data
    return (bits == 8 and channels == (4 if alpha else 3) and 0 < width <= 4096 and 0 < height <= 4096
            and stride >= width * channels and len(raw) >= stride * (height - 1) + width * channels)


def serve():
    import gi
    gi.require_version("Gtk", "3.0")
    gi.require_version("Gdk", "3.0")
    gi.require_version("GtkLayerShell", "0.1")
    from gi.repository import Gdk, GdkPixbuf, Gio, GLib, Gtk, GtkLayerShell, Pango
    import theme
    GLib.set_prgname("indigo-messages")
    Gtk.init([])
    bus = Gio.bus_get_sync(Gio.BusType.SESSION)
    large = os.getenv("INDIGO_LARGE") == "1" or (Path(os.environ["INDIGO_RUN"]) / "profile").read_text() == "sharp"
    css = Gtk.CssProvider()
    Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), css, 800)
    window = Gtk.Window()
    GtkLayerShell.init_for_window(window)
    GtkLayerShell.set_namespace(window, "indigo-messages")
    GtkLayerShell.set_layer(window, GtkLayerShell.Layer.OVERLAY)
    for edge in (GtkLayerShell.Edge.TOP, GtkLayerShell.Edge.RIGHT):
        GtkLayerShell.set_anchor(window, edge, True)
        GtkLayerShell.set_margin(window, edge, 8)
    stack = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
    window.add(stack)
    live, waiting, listed, last = {}, [], [], [0]

    def publish():
        part = state().with_suffix(".new")
        part.write_text(json.dumps([{k: m[k] for k in ("id", "app", "summary", "body", "time")} for m in listed]))
        part.replace(state())

    def emit(name, *args):
        kind = "(us)" if name == "ActionInvoked" else "(uu)"
        bus.emit_signal(None, PATH, NAME, name, GLib.Variant(kind, args))

    def remove(ident, reason):
        message = live.pop(ident, None)
        if message is None:
            message = next((m for m in waiting if m["id"] == ident), None)
            if message is None:
                return
            waiting.remove(message)
        if message.get("timer"):
            GLib.source_remove(message["timer"])
        if message.get("card"):
            message["card"].destroy()
        if reason == EXPIRED and not message["transient"]:
            # Kept open for its sender, so choosing it later can still act on it.
            listed.insert(0, message)
            for old in listed[KEEP:]:
                emit("NotificationClosed", old["id"], EXPIRED)
            del listed[KEEP:]
            publish()
        else:
            emit("NotificationClosed", ident, reason)
        advance()

    def advance():
        while waiting and len(live) < VISIBLE:
            show(waiting.pop(0))
        if live:
            window.resize(1, 1)
            window.show_all()
        else:
            window.hide()

    def act(ident, key):
        emit("ActionInvoked", ident, key)
        remove(ident, DISMISSED)

    def expire(ident):
        live[ident]["timer"] = 0
        remove(ident, EXPIRED)
        return False

    def picture(message):
        size = 40 if large else 32
        hints = message["hints"]
        data = hints.get("image-data") or hints.get("image_data") or hints.get("icon_data")
        names = [hints.get("image-path"), hints.get("image_path"), message["icon"], hints.get("desktop-entry")]
        try:
            if data and sound(data):
                width, height, stride, alpha, bits, _, raw = data
                pixbuf = GdkPixbuf.Pixbuf.new_from_bytes(GLib.Bytes.new(bytes(raw)), GdkPixbuf.Colorspace.RGB,
                                                         alpha, bits, width, height, stride)
                scale = size / max(width, height)
                return Gtk.Image.new_from_pixbuf(pixbuf.scale_simple(max(1, round(width * scale)), max(1, round(height * scale)),
                                                                     GdkPixbuf.InterpType.BILINEAR))
            for name in filter(None, names):
                path = GLib.filename_from_uri(name)[0] if name.startswith("file://") else name
                if path.startswith("/"):
                    return Gtk.Image.new_from_pixbuf(GdkPixbuf.Pixbuf.new_from_file_at_size(path, size, size))
                if Gtk.IconTheme.get_default().has_icon(name):
                    image = Gtk.Image.new_from_icon_name(name, Gtk.IconSize.DIALOG)
                    image.set_pixel_size(size)
                    return image
        except (GLib.Error, TypeError, ValueError):
            pass
        return None

    def show(message):
        ident, width = message["id"], 380 if large else 310
        look = CSS.replace("13px", "16px") if large else CSS
        css.load_from_data(theme.tint(look, theme.current()).encode())
        card = message["card"] = Gtk.EventBox()
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        box.set_size_request(width, -1)
        for name in ("card", *(["urgent"] if message["urgency"] == 2 else [])):
            box.get_style_context().add_class(name)
        card.add(box)

        def label(value, lines, name=None):
            item = Gtk.Label(label=value, xalign=0, wrap=True, wrap_mode=Pango.WrapMode.WORD_CHAR, lines=lines,
                             ellipsize=Pango.EllipsizeMode.END, max_width_chars=36)
            if name:
                item.get_style_context().add_class(name)
            return item
        title = Gtk.Box()
        title.get_style_context().add_class("title")
        title.pack_start(label(message["app"], 1), True, True, 0)
        close = Gtk.Button.new_from_icon_name("window-close-symbolic", Gtk.IconSize.MENU)
        close.get_accessible().set_name("Dismiss")
        close.connect("clicked", lambda _: remove(ident, DISMISSED))
        title.pack_end(close, False, False, 0)
        box.add(title)
        content = Gtk.Box(spacing=10)
        content.get_style_context().add_class("content")
        image = picture(message)
        if image:
            image.set_valign(Gtk.Align.START)
            content.pack_start(image, False, False, 0)
        words = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        words.add(label(message["summary"], 2))
        if message["body"]:
            words.add(label(message["body"], 5, "body"))
        content.pack_start(words, True, True, 0)
        box.add(content)
        default, buttons = pairs(message["actions"])
        if buttons:
            row = Gtk.Box(spacing=6, homogeneous=True)
            row.get_style_context().add_class("content")
            for key, name in buttons:
                button = Gtk.Button(label=name)
                button.connect("clicked", lambda _, key=key: act(ident, key))
                row.pack_start(button, True, True, 0)
            box.add(row)
        # Clicking the message opens it, or dismisses it when it has nothing to open.
        card.connect("button-release-event",
                     lambda *_: act(ident, default) if default else remove(ident, DISMISSED))
        live[ident] = message
        stack.add(card)
        seconds = lifetime(message["urgency"], message["timeout"])
        message["timer"] = GLib.timeout_add(int(seconds * 1000), expire, ident) if seconds else 0

    def notify(app, replaces, icon, summary, body, actions, hints, timeout):
        old = [m for m in (*live.values(), *waiting, *listed) if m["id"] == replaces]
        if old:   # an update keeps its number, so nothing is reported closed
            if replaces in live:
                message = live.pop(replaces)
                if message["timer"]:
                    GLib.source_remove(message["timer"])
                message["card"].destroy()
            waiting[:] = [m for m in waiting if m["id"] != replaces]
            listed[:] = [m for m in listed if m["id"] != replaces]
            publish()
            ident = replaces
        else:
            ident = last[0] = last[0] + 1
        urgency = hints.get("urgency", 1)
        waiting.append({"id": ident, "app": " ".join(app.split())[:60] or "Message", "icon": icon,
                        "summary": plain(summary, 200), "body": plain(body), "actions": actions, "hints": hints,
                        "urgency": urgency, "timeout": timeout, "transient": bool(hints.get("transient")),
                        "time": time.time()})
        if urgency == 2:
            waiting.insert(0, waiting.pop())
        advance()
        return ident

    def call(_bus, _sender, _path, _iface, method, args, invocation):
        reply = None
        if method == "Notify":
            reply = GLib.Variant("(u)", (notify(*args.unpack()),))
        elif method == "CloseNotification":
            ident = args.unpack()[0]
            gone = [m for m in listed if m["id"] == ident]
            if gone:
                listed.remove(gone[0])
                publish()
                emit("NotificationClosed", ident, CLOSED)
            remove(ident, CLOSED)
        elif method == "GetCapabilities":
            reply = GLib.Variant("(as)", (["actions", "body", "icon-static", "persistence"],))
        elif method == "GetServerInformation":
            reply = GLib.Variant("(ssss)", ("Indigo Messages", "fvwm-config", "1", "1.2"))
        elif method in ("Open", "Clear"):
            chosen = [m for m in listed if method == "Clear" or m["id"] == args.unpack()[0]]
            for message in chosen:
                listed.remove(message)
                default = pairs(message["actions"])[0]
                if method == "Open" and default:
                    emit("ActionInvoked", message["id"], default)
                emit("NotificationClosed", message["id"], DISMISSED)
            publish()
        invocation.return_value(reply)

    publish()
    for interface in Gio.DBusNodeInfo.new_for_xml(XML).interfaces:
        bus.register_object(PATH, interface, call, None, None)
    # Give way if another notification service already runs.
    Gio.bus_own_name_on_connection(bus, NAME, Gio.BusNameOwnerFlags.DO_NOT_QUEUE, None, lambda *_: Gtk.main_quit())
    Gtk.main()


def request(method, args=None):
    from gi.repository import Gio
    Gio.bus_get_sync(Gio.BusType.SESSION).call_sync(NAME, PATH, OURS, method, args, None,
                                                    Gio.DBusCallFlags.NO_AUTO_START, 5000)


def menu(choose):
    from gi.repository import GLib
    rows = missed()
    if not rows:
        return choose("Messages", [("No messages", lambda: None)])

    def read(row):
        body = [line for line in row["body"].splitlines() if line.strip()]
        choose(row["app"], [(line, lambda: request("Open", GLib.Variant("(u)", (row["id"],)))) for line in (row["summary"], *body)] +
               [("Back", lambda: menu(choose))])
    choose("Messages", [(f"{time.strftime('%l:%M %p', time.localtime(r['time'])).strip()}  {r['app']}: {r['summary']}",
                         lambda r=r: read(r)) for r in rows] + [("Clear All", lambda: request("Clear"))])


if __name__ == "__main__":
    serve()
