#!/usr/bin/env python3
"""Status panel, system menus, media keys and screen lock for the fvwm setup.

Background (Exec, never blocks fvwm):
    daemon                 keep the StatusPanel updated (one process, wakes
                           every 30 s on :00/:30; started by fvwm)
    refresh                ask the daemon to update now (falls back to status)
    status                 one-off refresh of every row
    lock                   lock the screen with xsecurelock (used by xss-lock)
    lock-image             print path of the lock background PNG
    wifi-connect HEXSSID   join a network (rofi password prompt if needed)
    wifi-toggle | wifi-disconnect
    bt-power on|off | bt-toggle MAC
    vol up|down|mute|set N
    bright up|down|set N
    calendar               pop up a three-month calendar (clock row click)

Menu builders (PipeRead, only when you open a menu; print fvwm commands):
    wifi-menu | bt-menu | power-menu | vol-menu

Commands reach fvwm through the FvwmMFL socket. SSIDs are passed
hex-encoded so no shell or fvwm quoting can break them.
"""
import calendar
import datetime
import fcntl
import html
import os
import re
import select
import signal
import shutil
import socket
import struct
import subprocess
import sys
import time
import zlib

ME = os.path.abspath(__file__)
PANEL = "StatusPanel"
NETCTL = f"Exec exec python3 -I {ME}"
RUNDIR = os.environ.get("XDG_RUNTIME_DIR") or f"/tmp/fvwm-{os.getuid()}"
os.makedirs(RUNDIR, exist_ok=True)

POWER_SUPPLY = "/sys/class/power_supply"

# Battery alarms (percent of all batteries together, while discharging)
BAT_WARN, BAT_CRIT, BAT_SUSPEND = 10, 5, 3
# Still at or below BAT_SUSPEND after waking up: suspend again after this
# many seconds awake (monotonic time doesn't count time spent suspended).
BAT_RESUSPEND_AFTER = 120
COLORSET_NORMAL, COLORSET_ALERT = 7, 11


# ---------------------------------------------------------------- helpers
def run(*cmd, timeout=5, input=None):
    try:
        p = subprocess.run(cmd, capture_output=True, text=True,
                           timeout=timeout, input=input)
        return p.returncode, p.stdout.strip(), p.stderr.strip()
    except (OSError, subprocess.TimeoutExpired) as e:
        return 1, "", str(e)


def spawn(*cmd):
    subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     start_new_session=True)


def terse(line):
    """Split one line of `nmcli -t` output (':' separated, '\\' escaped)."""
    out, cur, esc = [], [], False
    for ch in line:
        if esc:
            cur.append(ch); esc = False
        elif ch == "\\":
            esc = True
        elif ch == ":":
            out.append("".join(cur)); cur = []
        else:
            cur.append(ch)
    out.append("".join(cur))
    return out


def label(s, limit=None, menu=True):
    """Make text safe inside an fvwm double-quoted menu (or button) label."""
    s = s.replace('"', "'").replace("\\", "").replace("\t", " ")
    if limit and len(s) > limit:
        s = s[: limit - 1].rstrip() + "..."
    # fvwm specials: $ variables everywhere; in menus also & hotkey,
    # % mini-icon, * and @ pictures
    for c in ("&%*@$" if menu else "$"):
        s = s.replace(c, c + c)
    return s


def send(*cmds):
    """Send fvwm commands over the FvwmMFL socket (no-op if unavailable)."""
    path = os.environ.get("FVWMMFL_SOCKET")
    if not path or not cmds:
        return bool(path)
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
            s.settimeout(2)
            s.connect(path)
            s.recv(4096)  # FvwmMFL greets first; hanging up before this loses the commands
            s.sendall(("\n".join(cmds) + "\n").encode())
            s.settimeout(0.3)
            try:
                s.recv(4096)  # give FvwmMFL a moment to read before we close
            except socket.timeout:
                pass
        return True
    except OSError:
        return False


def alert(text):
    """A plain slate dialog that doesn't grab the keyboard."""
    spawn("xmessage", "-center", "-title", "System Alert",
          "-bg", "#b4c0c8", "-fg", "black", "-buttons", "OK", text)


def error(text):
    spawn("rofi", "-e", text) if shutil.which("rofi") else alert(text)


# ---------------------------------------------------------------- battery
def supply_attr(dev, name):
    """One sysfs power-supply attribute, or "" if missing or unreadable."""
    try:
        with open(f"{POWER_SUPPLY}/{dev}/{name}") as f:
            return f.read().strip()
    except OSError:
        return ""


def battery_charge(dev, kind):
    """(now, full) in the units of `kind` ("energy" or "charge"), or None."""
    try:
        now = int(supply_attr(dev, f"{kind}_now"))
        full = int(supply_attr(dev, f"{kind}_full"))
    except ValueError:
        return None
    return (now, full) if full > 0 else None


def battery():
    """Combined state of the machine's own batteries, or None without one.

    A ThinkPad can have two (main plus UltraBay or slice), so the percentage
    covers all of them, weighted by size. Mice, headsets and other peripherals
    report scope "Device" and are ignored.
    """
    try:
        devs = sorted(os.listdir(POWER_SUPPLY))
    except OSError:
        return None
    bats, ac = [], None
    for d in devs:
        kind = supply_attr(d, "type")
        if kind == "Mains":
            ac = bool(ac) or supply_attr(d, "online") == "1"
        elif kind == "Battery" and supply_attr(d, "scope") != "Device":
            try:
                bats.append({"name": d, "pct": int(supply_attr(d, "capacity")),
                             "status": supply_attr(d, "status")})
            except ValueError:
                pass  # empty bay, or no charge reading
    if not bats:
        return None
    pct = round(sum(b["pct"] for b in bats) / len(bats))
    if len(bats) > 1:
        for kind in ("energy", "charge"):
            sizes = [battery_charge(b["name"], kind) for b in bats]
            if all(sizes):
                pct = min(100, round(100 * sum(n for n, _ in sizes) / sum(f for _, f in sizes)))
                break
    # The idle one of two batteries reports "Unknown" or "Not charging".
    states = [b["status"] for b in bats]
    status = next((s for s in ("Charging", "Discharging") if s in states), states[0])
    return {"pct": pct, "status": status, "ac": ac, "bats": bats}


def battery_text(b):
    if not b:
        return "Power  AC"
    s = f"Battery  {b['pct']}%"
    if b["status"] == "Charging":
        s += "  charging"
    elif b["ac"]:
        s += "  AC"
    return s


def battery_check(b):
    """Warn at 10% and 5% (once per discharge) and suspend at 3%.

    The suspend repeats if the machine is woken and left unplugged for
    BAT_RESUSPEND_AFTER seconds, so it can't run the battery flat.
    """
    state_file = f"{RUNDIR}/fvwm-battery-alarm"
    try:
        fired, _, when = open(state_file).read().strip().partition(" ")
    except OSError:
        fired, when = "", ""
    if not b or b["ac"] or b["status"] == "Charging":
        if fired:
            os.remove(state_file)
        return False
    pct, level = b["pct"], None
    if pct <= BAT_SUSPEND:
        level = "suspend"
    elif pct <= BAT_CRIT:
        level = "crit"
    elif pct <= BAT_WARN:
        level = "warn"
    rank = {"": 0, "warn": 1, "crit": 2, "suspend": 3}
    try:
        awake = time.monotonic() - float(when)
    except ValueError:
        awake = 0
    again = level == "suspend" and fired == "suspend" and awake >= BAT_RESUSPEND_AFTER
    if level and (rank[level] > rank.get(fired, 0) or again):
        open(state_file, "w").write(f"{level} {time.monotonic()}")
        if level == "suspend":
            alert(f"Battery at {pct}%. Suspending now.\n"
                  f"If woken without power, it suspends again after "
                  f"{BAT_RESUSPEND_AFTER // 60} minutes.")
            time.sleep(3)
            run("loginctl", "lock-session")
            run("systemctl", "suspend")
        elif level == "crit":
            alert(f"Battery critically low: {pct}% left.\n"
                  f"The system will suspend at {BAT_SUSPEND}%. Plug in now.")
        else:
            alert(f"Battery low: {pct}% left.")
    return pct <= BAT_WARN


# ---------------------------------------------------------------- wifi
def wifi_dev():
    _, out, _ = run("nmcli", "-t", "-f", "DEVICE,TYPE,STATE,CONNECTION", "dev")
    wifi = eth = None
    for line in out.splitlines():
        dev, typ, state, conn = (terse(line) + ["", "", "", ""])[:4]
        if typ == "wifi" and wifi is None:
            wifi = (dev, state, conn)
        elif typ == "ethernet" and state == "connected":
            eth = conn
    return wifi, eth


def wifi_radio_on():
    return run("nmcli", "radio", "wifi")[1] == "enabled"


def wifi_text():
    if not shutil.which("nmcli"):
        return "Wi-Fi  n/a"
    wifi, eth = wifi_dev()
    if wifi and wifi[1] == "connected":
        return "Wi-Fi  " + wifi[2]
    if eth:
        return "Wired  " + eth
    if not wifi_radio_on():
        return "Wi-Fi  off"
    return "Wi-Fi  not connected"


def scan():
    """Visible networks, strongest BSSID per SSID, best first."""
    _, out, _ = run("nmcli", "-t", "-f", "IN-USE,SSID,SIGNAL,SECURITY",
                    "dev", "wifi", "list", "--rescan", "no")
    nets = {}
    for line in out.splitlines():
        inuse, ssid, sig, sec = (terse(line) + ["", "", "0", ""])[:4]
        if not ssid:
            continue
        sig = int(sig or 0)
        n = nets.setdefault(ssid, {"ssid": ssid, "sig": 0, "sec": sec, "active": False})
        n["sig"] = max(n["sig"], sig)
        n["active"] = n["active"] or inuse == "*"
    return sorted(nets.values(), key=lambda n: (not n["active"], -n["sig"]))


def saved_ssids():
    _, out, _ = run("nmcli", "-t", "-f", "NAME,TYPE", "con", "show")
    ssids = set()
    for line in out.splitlines():
        name, typ = (terse(line) + [""])[:2]
        if typ == "802-11-wireless":
            ssids.add(run("nmcli", "-g", "802-11-wireless.ssid", "con", "show", name)[1])
    return ssids


def bars(sig):
    return "||||" if sig >= 75 else "|||" if sig >= 50 else "||" if sig >= 25 else "|"


def wifi_menu():
    spawn("nmcli", "dev", "wifi", "rescan")  # fresh list for next time
    on = wifi_radio_on()
    p = ['DestroyMenu recreate MenuWifi', 'AddToMenu MenuWifi "Wi-Fi" Title']
    p.append(f'+ "Wi-Fi is {"On" if on else "Off"}\tturn {"off" if on else "on"}" {NETCTL} wifi-toggle')
    if on:
        p.append('+ "" Nop')
        nets = scan()
        if not nets:
            p.append('+ "(no networks found - try Rescan)" Nop')
        for n in nets[:15]:
            mark = "> " if n["active"] else "   "
            lock = "" if n["sec"] and n["sec"] != "--" else "  open"
            text = mark + label(n["ssid"], 28) + "\t" + label(f'{bars(n["sig"])} {n["sig"]}%{lock}')
            p.append(f'+ "{text}" {NETCTL} wifi-connect {n["ssid"].encode().hex()}')
        p.append('+ "" Nop')
        p.append('+ "Rescan" Exec exec nmcli dev wifi rescan')
        wifi, _ = wifi_dev()
        if wifi and wifi[1] == "connected":
            p.append(f'+ "Disconnect" {NETCTL} wifi-disconnect')
    if shutil.which("nm-connection-editor"):
        p.append('+ "Network Settings..." Exec exec nm-connection-editor')
    p.append("AddToMenu MenuWifi DynamicPopupAction WifiMenuBuild")
    print("\n".join(p))


def wifi_join_secured(ssid, sec, pw):
    """Make a profile for a new secured network and bring it up.

    The password goes to nmcli in a private passwd-file, never on the
    command line, where any user could read it with `ps`.
    Returns (rc, message).
    """
    words = sec.split()
    if "802.1X" in words:
        return 1, "This is an enterprise (802.1X) network; set it up in Network Settings."
    if "WEP" in words:
        mgmt, key = "none", "802-11-wireless-security.wep-key0"
    elif "WPA3" in words and not ({"WPA1", "WPA2"} & set(words)):
        mgmt, key = "sae", "802-11-wireless-security.psk"
    else:
        mgmt, key = "wpa-psk", "802-11-wireless-security.psk"
    rc, out, err = run("nmcli", "con", "add", "type", "wifi", "con-name", ssid,
                       "ssid", ssid, "wifi-sec.key-mgmt", mgmt)
    m = re.search(r"\(([0-9a-f-]{36})\)", out)
    if rc != 0 or not m:
        return 1, err or out
    uuid = m.group(1)
    pwfile = f"{RUNDIR}/fvwm-wifi-{os.getpid()}"
    try:
        fd = os.open(pwfile, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w") as f:
            f.write(f"{key}:{pw}\n")
        rc, out, err = run("nmcli", "--wait", "30", "con", "up", "uuid", uuid,
                           "passwd-file", pwfile, timeout=40)
    finally:
        try:
            os.remove(pwfile)
        except OSError:
            pass
    if rc != 0:  # don't leave a broken profile that looks "saved" next time
        run("nmcli", "con", "delete", "uuid", uuid)
    return rc, err or out


def wifi_connect(hexid):
    ssid = bytes.fromhex(hexid).decode(errors="replace")
    nets = {n["ssid"]: n for n in scan()}
    sec = nets.get(ssid, {}).get("sec", "")
    if sec.strip("- ") and ssid not in saved_ssids():
        rc, pw, _ = run("rofi", "-dmenu", "-password", "-lines", "0",
                        "-p", f"Password for {ssid}", timeout=300)
        if rc != 0 or not pw:
            return
        rc, msg = wifi_join_secured(ssid, sec, pw)
    else:
        rc, out, err = run("nmcli", "--wait", "30", "dev", "wifi", "connect", ssid, timeout=40)
        msg = err or out
    if rc != 0:
        error(f"Could not join {ssid}:\n{msg}")
    refresh()


def wifi_toggle():
    run("nmcli", "radio", "wifi", "off" if wifi_radio_on() else "on")
    refresh()


def wifi_disconnect():
    wifi, _ = wifi_dev()
    if wifi:
        run("nmcli", "dev", "disconnect", wifi[0])
    refresh()


# ---------------------------------------------------------------- bluetooth
def bt(*args, timeout=2):
    return run("bluetoothctl", *args, timeout=timeout)


def bt_powered():
    rc, out, _ = bt("show")
    if rc != 0 or "Controller" not in out:
        return None
    return "Powered: yes" in out


def bt_devices(kind):
    _, out, _ = bt("devices", kind)
    devs = []
    for line in out.splitlines():
        parts = line.split(" ", 2)
        # The address ends up in a shell command, and a device picks its own name.
        if len(parts) == 3 and parts[0] == "Device" and re.fullmatch(r"(?:[0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}", parts[1]):
            devs.append((parts[1], parts[2]))
    return devs


def bt_text():
    if not shutil.which("bluetoothctl"):
        return "Bluetooth  n/a"
    p = bt_powered()
    if p is None:
        return "Bluetooth  n/a"
    if not p:
        return "Bluetooth  off"
    conn = bt_devices("Connected")
    if conn:
        return "Bluetooth  " + (conn[0][1] if len(conn) == 1 else f"{len(conn)} devices")
    return "Bluetooth  on"


def bt_menu():
    p = ['DestroyMenu recreate MenuBluetooth', 'AddToMenu MenuBluetooth "Bluetooth" Title']
    pw = bt_powered()
    if pw is None:
        p.append('+ "No Bluetooth controller" Nop')
    else:
        p.append(f'+ "Bluetooth is {"On" if pw else "Off"}\tturn {"off" if pw else "on"}" '
                 f'{NETCTL} bt-power {"off" if pw else "on"}')
        if pw:
            p.append('+ "" Nop')
            connected = {mac for mac, _ in bt_devices("Connected")}
            paired = bt_devices("Paired")
            if not paired:
                p.append('+ "(no paired devices)" Nop')
            for mac, name in paired:
                on = mac in connected
                p.append(f'+ "{"> " if on else "   "}{label(name, 28)}\t{"disconnect" if on else "connect"}" '
                         f'{NETCTL} bt-toggle {mac}')
            p.append('+ "" Nop')
            p.append('+ "Pair a Device..." TermRun bluetoothctl')
    p.append("AddToMenu MenuBluetooth DynamicPopupAction BluetoothMenuBuild")
    print("\n".join(p))


def bt_power(state):
    bt("power", state, timeout=5)
    refresh()


def bt_toggle(mac):
    connected = {m for m, _ in bt_devices("Connected")}
    rc, out, err = bt("disconnect" if mac in connected else "connect", mac, timeout=20)
    if rc != 0:
        error(f"Bluetooth: {err or out}")
    refresh()


# ---------------------------------------------------------------- volume
def volume():
    """(percent, muted) of the default sink, or None."""
    if not shutil.which("pactl"):
        return None
    rc, out, _ = run("pactl", "get-sink-volume", "@DEFAULT_SINK@", timeout=2)
    if rc != 0:
        return None
    pcts = [int(w.rstrip("%")) for w in out.split() if w.endswith("%") and w[:-1].isdigit()]
    muted = run("pactl", "get-sink-mute", "@DEFAULT_SINK@", timeout=2)[1].endswith("yes")
    return (round(sum(pcts) / len(pcts)) if pcts else 0, muted)


def volume_text():
    v = volume()
    if v is None:
        return "Volume  n/a"
    return "Volume  muted" if v[1] else f"Volume  {v[0]}%"


def vol(action, n=None):
    if action == "up":
        v = volume()
        if v and v[0] < 100:  # cap at 100%
            run("pactl", "set-sink-volume", "@DEFAULT_SINK@", f"{min(100, v[0] + 5)}%")
        run("pactl", "set-sink-mute", "@DEFAULT_SINK@", "0")
    elif action == "down":
        run("pactl", "set-sink-volume", "@DEFAULT_SINK@", "-5%")
    elif action == "mute":
        run("pactl", "set-sink-mute", "@DEFAULT_SINK@", "toggle")
    elif action == "set" and n is not None:
        run("pactl", "set-sink-volume", "@DEFAULT_SINK@", f"{int(n)}%")
        run("pactl", "set-sink-mute", "@DEFAULT_SINK@", "0")
    refresh()


def vol_menu():
    p = ['DestroyMenu recreate MenuVolume', 'AddToMenu MenuVolume "Volume" Title']
    v = volume()
    if v is None:
        p.append('+ "No audio output" Nop')
    else:
        p.append(f'+ "{"Unmute" if v[1] else "Mute"}" {NETCTL} vol mute')
        p.append('+ "" Nop')
        for lvl in (100, 75, 50, 25, 10):
            mark = "> " if not v[1] and abs(v[0] - lvl) < 3 else "   "
            p.append(f'+ "{mark}{lvl}%%" {NETCTL} vol set {lvl}')
        p.append('+ "" Nop')
    if shutil.which("pavucontrol"):
        p.append('+ "Sound Mixer..." Exec exec pavucontrol')
    else:
        p.append('+ "Sound Mixer..." TermRun alsamixer')
    p.append("AddToMenu MenuVolume DynamicPopupAction VolumeMenuBuild")
    print("\n".join(p))


# ---------------------------------------------------------------- brightness
def brightness():
    if not shutil.which("brightnessctl"):
        return None
    rc, out, _ = run("brightnessctl", "-m", "info", timeout=2)
    try:
        return int(out.split(",")[3].rstrip("%")) if rc == 0 else None
    except (IndexError, ValueError):
        return None


def bright(action, n=None):
    arg = {"up": "5%+", "down": "5%-"}.get(action)
    if action == "set" and n is not None:
        arg = f"{max(1, int(n))}%"
    if arg:
        # never go fully black with the Down key
        run("brightnessctl", "-q", "--min-value=1%", "set", arg)


# ---------------------------------------------------------------- power
def power_menu():
    p = ['DestroyMenu recreate MenuPower', 'AddToMenu MenuPower "Power" Title']
    b = battery()
    if b:
        p.append(f'+ "Charge\t{b["pct"]}%%" Nop')
        if len(b["bats"]) > 1:
            for x in b["bats"]:
                p.append(f'+ "   {label(x["name"])}\t{x["pct"]}%%" Nop')
        p.append(f'+ "State\t{label(b["status"])}" Nop')
        p.append(f'+ "Power source\t{"AC adapter" if b["ac"] else "battery"}" Nop')
        if shutil.which("upower"):
            _, dev, _ = run("upower", "-e")
            bats = [d for d in dev.splitlines() if "BAT" in d]
            if bats:
                # DisplayDevice is upower's own total over several batteries
                which = bats[0] if len(bats) == 1 else "/org/freedesktop/UPower/devices/DisplayDevice"
                _, info, _ = run("upower", "-i", which)
                for line in info.splitlines():
                    k, _, v = line.strip().partition(":")
                    if k in ("time to empty", "time to full"):
                        p.append(f'+ "{k.capitalize()}\t{label(v.strip())}" Nop')
    else:
        p.append('+ "No battery (AC power)" Nop')
    br = brightness()
    if br is not None:
        p.append('+ "" Nop')
        p.append(f'+ "Brightness\t{br}%%" Nop')
        for lvl in (100, 75, 50, 25):
            mark = "> " if abs(br - lvl) < 3 else "   "
            p.append(f'+ "{mark}{lvl}%%" {NETCTL} bright set {lvl}')
    p.append('+ "" Nop')
    p.append('+ "Lock Screen" Exec exec loginctl lock-session')
    p.append('+ "Suspend" Exec exec systemctl suspend')
    p.append("AddToMenu MenuPower DynamicPopupAction PowerMenuBuild")
    print("\n".join(p))


# ---------------------------------------------------------------- clock
def clock_text():
    return datetime.datetime.now().strftime("%a %b %-d  %-I:%M %p")


def show_calendar():
    """Last, this and next month side by side, today in rose, via rofi."""
    today = datetime.date.today()
    first = today.replace(day=1)
    prev = (first - datetime.timedelta(days=1)).replace(day=1)
    nxt = (first + datetime.timedelta(days=32)).replace(day=1)
    cal = calendar.TextCalendar(calendar.SUNDAY)
    blocks = [cal.formatmonth(d.year, d.month).rstrip("\n").split("\n") for d in (prev, first, nxt)]
    height = max(len(b) for b in blocks)
    width = 20
    lines = []
    for i in range(height):
        parts = []
        for bi, b in enumerate(blocks):
            cell = html.escape(b[i].ljust(width) if i < len(b) else " " * width)
            if bi == 1 and i >= 2:  # highlight today in the middle month
                day = f"{today.day:2d}"
                raw = b[i].ljust(width) if i < len(b) else ""
                for col in range(0, width, 3):
                    if raw[col:col + 2] == day:
                        cell = (html.escape(raw[:col]) +
                                f'<span background="#d2aaa0" weight="bold">{day}</span>' +
                                html.escape(raw[col + 2:]))
                        break
            parts.append(cell)
        lines.append("   ".join(parts))
    header = f'<span font="Nimbus Sans Bold Italic 13">{today.strftime("%A, %B %-d %Y")}</span>'
    body = header + "\n\n" + "\n".join(lines) + "\n"   # rofi sizes the box a little short for the tall header
    spawn("rofi", "-markup", "-theme-str",
          'textbox { font: "DejaVu Sans Mono 10"; padding: 8px 12px; } '
          'window { width: 640px; }', "-e", body)


# ---------------------------------------------------------------- lock
def screen_size():
    rc, out, _ = run("xdpyinfo", timeout=3)
    for line in out.splitlines():
        if "dimensions:" in line:
            try:
                w, h = line.split()[1].split("x")
                return int(w), int(h)
            except (IndexError, ValueError):
                break
    return 1920, 1080


def gradient_png(path, width, height, stops=None):
    """Octant vertical gradient, same stops as octant-bg.svg."""
    stops = stops or [(0.0, (0x23, 0x2c, 0x55)), (0.45, (0x4b, 0x5a, 0x8a)),
                      (0.8, (0x85, 0x90, 0xb4)), (1.0, (0xae, 0xb2, 0xcc))]
    rows = []
    for y in range(height):
        t = y / max(1, height - 1)
        for (t0, c0), (t1, c1) in zip(stops, stops[1:]):
            if t <= t1:
                f = (t - t0) / (t1 - t0)
                px = bytes(round(a + (b - a) * f) for a, b in zip(c0, c1))
                rows.append(b"\0" + px * width)
                break
    def chunk(tag, data):
        c = tag + data
        return struct.pack(">I", len(data)) + c + struct.pack(">I", zlib.crc32(c))
    png = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(b"".join(rows), 9)) + chunk(b"IEND", b""))
    tmp = path + ".tmp"
    with open(tmp, "wb") as f:
        f.write(png)
    os.replace(tmp, path)


def lock_image():
    """Path to a screen-sized gradient PNG (cached per resolution)."""
    w, h = screen_size()
    img = f"{RUNDIR}/fvwm-lock-{w}x{h}.png"
    if not os.path.exists(img):
        gradient_png(img, w, h)
    return img


def lock():
    """Lock with xsecurelock, styled to match over the gradient.

    xsecurelock does the security-critical part (grabs, PAM); we only pick
    colours, font and a saver that paints the background.
    """
    lock_image()  # make sure the saver has its image ready
    env = dict(os.environ,
        XSECURELOCK_SAVER=os.path.join(os.path.dirname(ME), "saver_octant"),
        XSECURELOCK_FONT="Nimbus Sans:style=Bold Italic:size=13",
        XSECURELOCK_AUTH_BACKGROUND_COLOR="#b4c0c8",
        XSECURELOCK_AUTH_FOREGROUND_COLOR="#000000",
        XSECURELOCK_AUTH_WARNING_COLOR="#a8322a",
        XSECURELOCK_PASSWORD_PROMPT="asterisks",
        XSECURELOCK_SHOW_USERNAME="1",
        XSECURELOCK_SHOW_HOSTNAME="1",
        XSECURELOCK_SHOW_DATETIME="1",
        XSECURELOCK_SHOW_KEYBOARD_LAYOUT="0",
        XSECURELOCK_DATETIME_FORMAT="%a %b %e  %l:%M %p",
        XSECURELOCK_BLANK_TIMEOUT="300",
    )
    # Replaces this process so xss-lock's sleep-delay fd stays with the locker.
    os.execvpe("xsecurelock", ["xsecurelock"], env)


# ---------------------------------------------------------------- status
def panel_rows():
    """Current panel contents as {button-id: fvwm ChangeButton arguments}."""
    b = battery()
    low = battery_check(b)
    rows = {bid: f'Title "{label(text, 24, menu=False)}"' for bid, text in (
        ("bat", battery_text(b)), ("wifi", wifi_text()), ("bt", bt_text()),
        ("vol", volume_text()), ("clock", clock_text()))}
    rows["bat-colour"] = f"Colorset {COLORSET_ALERT if low else COLORSET_NORMAL}"
    return rows


def panel_cmds(rows, last=None):
    """ChangeButton commands for rows that differ from `last` (all if None)."""
    return [f"SendToModule {PANEL} ChangeButton {bid.split('-')[0]} {args}"
            for bid, args in rows.items() if last is None or last.get(bid) != args]


def status():
    """One-off refresh of every row (used when the daemon isn't running)."""
    send(*panel_cmds(panel_rows()))


DAEMON_LOCK = f"{RUNDIR}/fvwm-statusd.lock"


def daemon_pid():
    """PID of the running daemon, or None."""
    try:
        with open(DAEMON_LOCK) as f:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)  # succeeds = nobody holds it
            return None
    except BlockingIOError:
        try:
            return int(open(DAEMON_LOCK).read().strip())
        except (OSError, ValueError):
            return None
    except OSError:
        return None


def refresh():
    """Ask the daemon for an immediate full refresh; refresh directly if it's not up."""
    pid = daemon_pid()
    if pid:
        try:
            os.kill(pid, signal.SIGUSR1)
            return
        except OSError:
            pass
    status()


def daemon():
    """Long-running panel updater: one process instead of one per refresh.

    Wakes on :00 and :30 (so the clock turns over on the minute), sends only
    rows that changed, and refreshes everything at once on SIGUSR1 (an action
    changed something) or SIGUSR2 (fvwm restarted, panel is new). Started
    again while running, it just pokes the running copy and exits. Exits by
    itself when fvwm has gone away.
    """
    lockf = open(DAEMON_LOCK, "a+")
    try:
        fcntl.flock(lockf, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        pid = daemon_pid()
        if pid:
            os.kill(pid, signal.SIGUSR2)
        return
    lockf.seek(0); lockf.truncate(); lockf.write(str(os.getpid())); lockf.flush()

    rfd, wfd = os.pipe()
    os.set_blocking(wfd, False)
    signal.set_wakeup_fd(wfd)
    pending = set()
    for sig in (signal.SIGUSR1, signal.SIGUSR2):
        signal.signal(sig, lambda s, f: pending.add(s))

    last, failures = None, 0
    time.sleep(1.5)  # let the StatusPanel module come up first
    while True:
        rows = panel_rows()
        cmds = panel_cmds(rows, last)
        if send(*cmds) if cmds else os.path.exists(os.environ.get("FVWMMFL_SOCKET", "")):
            last, failures = rows, 0
        else:
            failures += 1
            if failures >= 3:  # fvwm (and its socket) are gone: log out happened
                return
        delay = 30 - (time.time() % 30) + 0.05
        if select.select([rfd], [], [], delay)[0]:
            os.read(rfd, 64)
        if pending:
            if signal.SIGUSR2 in pending:
                time.sleep(1.5)
            pending.clear()
            last = None  # full refresh


def main():
    table = {
        "status": status, "refresh": refresh, "daemon": daemon, "lock": lock,
        "lock-image": lambda: print(lock_image()),
        "wifi-menu": wifi_menu, "bt-menu": bt_menu,
        "power-menu": power_menu, "vol-menu": vol_menu,
        "wifi-connect": wifi_connect, "wifi-toggle": wifi_toggle,
        "wifi-disconnect": wifi_disconnect,
        "bt-power": bt_power, "bt-toggle": bt_toggle,
        "vol": vol, "bright": bright, "calendar": show_calendar,
    }
    if len(sys.argv) < 2 or sys.argv[1] not in table:
        sys.exit(__doc__)
    table[sys.argv[1]](*sys.argv[2:])


if __name__ == "__main__":
    main()
