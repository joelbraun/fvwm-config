import asyncio
import json
import os
from pathlib import Path
import runpy
import shutil
import signal
import subprocess
import tempfile
import unittest
from unittest.mock import AsyncMock, Mock, patch

import bench
import messages
import screenshot
import start
import status
from status import net
import tray
import wallpaper

place = runpy.run_path(str(Path(__file__).with_name("install")))["place"]


class Desktop(unittest.TestCase):
    def test_gdm_wayland_entry(self):
        from gi.repository import GLib
        desktop = GLib.KeyFile.new()
        desktop.load_from_file(str(start.ROOT / "octant.desktop"), 0)
        command = desktop.get_string("Desktop Entry", "Exec")
        # Fedora GDM 51.2 wraps Exec in double quotes, then the worker
        # and gdm-wayland-session each parse a command line.
        program = f'/usr/libexec/gdm-wayland-session --handle-registration "{command}"'
        worker = GLib.shell_parse_argv(program)[1]
        self.assertEqual(len(worker[2:]), 1, worker)
        with tempfile.TemporaryDirectory(prefix="login test ") as home:
            launcher = Path(home, ".local/bin/octant-session")
            launcher.parent.mkdir(parents=True)
            launcher.write_text("#!/bin/sh\necho launched\n")
            launcher.chmod(0o755)
            for line in (worker[2], command):
                args = GLib.shell_parse_argv(line)[1]
                result = subprocess.check_output(args, env={"HOME":home}, text=True)
                self.assertEqual(result.strip(), "launched")

    def test_login_upgrade(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp, "octant.desktop")
            path.write_text("original")
            place(path, True, False)
            state = path.with_name("." + path.name + ".octant-backup")
            for file in (path, state / "installed"):
                file.write_text("old managed entry")
            place(path, True, False)
            self.assertEqual(path.read_bytes(), (start.ROOT / path.name).read_bytes())
            place(path, True, False)
            place(path, True, True)
            self.assertEqual(path.read_text(), "original")

    def test_display_preference(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {"XDG_CONFIG_HOME": tmp}, clear=True), \
                patch.object(start, "TEST", None), patch.object(start, "LARGE", True):
            self.assertFalse(start.use_large_profile())
            start.preference().parent.mkdir()
            start.preference().write_text("sharp\n")
            self.assertTrue(start.use_large_profile())
            start.modules(Path(tmp))
            self.assertIn("200 height 224", Path(tmp, "dock").read_text())
            self.assertIn("cell 150 38", Path(tmp, "tools").read_text())
            self.assertIn("Italic 14", Path(tmp, "launcher.rasi").read_text())
            os.environ["OCTANT_SCALE"] = "1.25"
            self.assertFalse(start.use_large_profile())

    def test_delayed_panel(self):
        panel = dict(name="eDP-1", enabled=True, modes=[dict(current=True)], scale=1.25)
        states = [[], [panel | {"modes": []}], [panel | {"scale": 1}], [panel]]
        with patch.object(start.subprocess, "check_output", side_effect=map(json.dumps, states)), \
                patch.object(start.time, "sleep") as sleep:
            self.assertEqual(start.output("eDP-1", 1.25), panel)
            self.assertEqual(sleep.call_count, 3)

    def test_rollback(self):
        for system in (False, True):
            with tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp, "dest")
                path.write_text("original")
                place(path, system, False)
                place(path, system, False)
                place(path, system, True)
                self.assertEqual(path.read_text(), "original")
                place(path, system, False)
                path.unlink()
                path.write_text("edited")
                with self.assertRaises(SystemExit):
                    place(path, system, True)
                self.assertEqual(path.read_text(), "edited")
                self.assertEqual((path.parent / ".dest.octant-backup/previous").read_text(), "original")

    def test_shared_values(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(net, "POWER_SUPPLY", tmp):
            for name, now, full, scope in [("BAT0", 1, 10, "System"), ("BAT1", 18, 30, "System"),
                                           ("mouse", 90, 100, "Device")]:
                folder = Path(tmp, name)
                folder.mkdir()
                for key, value in dict(capacity=round(100*now/full), status="Discharging",
                                       energy_now=now, energy_full=full, type="Battery", scope=scope).items():
                    (folder / key).write_text(str(value))
            b = net.battery()
            self.assertEqual([p["pct"] for p in b["bats"]], [10,60])
            self.assertEqual(b["pct"], 48)
            self.assertEqual(net.battery_text(b), "Battery  48%")
            rows = {"bat": 'Title "Battery  48%"', "wifi": "unchanged"}
            self.assertEqual(net.panel_cmds(rows, {"wifi": "unchanged"}),
                             ['SendToModule StatusPanel ChangeButton bat Title "Battery  48%"'])
            self.assertEqual(net.terse(r'wlan:demo\:guest'), ["wlan", "demo:guest"])

    def test_indicators(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, OCTANT_RUN=tmp), \
                patch.object(net, "run") as run, patch.object(net, "vol") as vol, \
                patch.object(net, "bright") as bright, patch.object(net, "brightness", return_value=31), \
                patch.object(net, "volume", side_effect=[(70,False),(70,True),(70,False),None]):
            for action, heading in [("up", "Volume"), ("mute", "Muted"), ("mute", "Unmuted")]:
                status.media("vol", action)
                vol.assert_called_with(action, None)
                args = run.call_args.args
                self.assertEqual(args[:-1], ("moocow","notify","-c","-n","OctantMedia","-t","1400"))
                self.assertTrue(args[-1].startswith(heading + "   70%"))
                self.assertEqual(args[-1].count("■"), 14)
            status.media("vol", "down")
            self.assertEqual(run.call_args.args[-1], "Volume unavailable")
            status.media("bright", "set", 30)
            bright.assert_called_once_with("set", 30)
            self.assertTrue(run.call_args.args[-1].startswith("Brightness   31%"))
            self.assertEqual(status.indicator("Volume", 125).count("■"), 20)
            self.assertEqual(status.indicator("Brightness", 0).count("□"), 20)

    def test_region_capture(self):
        png = b"\x89PNG\r\n\x1a\nfixture"
        with patch.object(subprocess, "run") as run, patch.object(subprocess, "check_output", return_value=png) as grim, \
                patch.object(screenshot, "save", return_value=Path("/Pictures/Screenshots/test.png")) as save:
            run.return_value = subprocess.CompletedProcess(["slurp"], 1, "")
            self.assertIsNone(screenshot.capture("region"))
            grim.assert_not_called()
            save.assert_not_called()
            run.return_value = subprocess.CompletedProcess(["slurp"], 0, "-40,20 300x200\n")
            screenshot.capture("region")
            grim.assert_called_once_with(["grim", "-g", "-40,20 300x200", "-"], timeout=10)
            save.assert_called_once_with(png)
            screenshot.capture("region-copy")
            run.assert_called_with(["wl-copy", "--type", "image/png"], input=png, check=True, timeout=5)
            save.assert_called_once()

    def test_screenshot_destinations(self):
        png = b"\x89PNG\r\n\x1a\nfixture"
        with tempfile.TemporaryDirectory() as tmp, patch.object(screenshot.shutil, "which", return_value=None), \
                patch.object(Path, "home", return_value=Path(tmp)), \
                patch.object(subprocess, "check_output", return_value=png), patch.object(subprocess, "run") as run:
            screenshot.capture("copy")
            run.assert_called_once_with(["wl-copy", "--type", "image/png"], input=png, check=True, timeout=5)
            self.assertFalse(list(Path(tmp).iterdir()))
            screenshot.capture("save")
            [saved] = Path(tmp, "Pictures/Screenshots").glob("*.png")
            self.assertEqual(saved.read_bytes(), png)
            self.assertEqual(run.call_count, 1)

    def test_thresholds(self):
        alarm = status.Alarm()
        sleep, warnings = Mock(return_value=True), []
        def check(pct, now, state="Discharging", ac=False):
            alarm.check(dict(ac=ac, status=state, pct=pct), now, warnings.append, sleep)
        for i, p in enumerate((11,10,10,9,5,4,3,2)):
            check(p, i)
        self.assertEqual(len(warnings), 3)
        sleep.assert_called_once()
        check(2, 126)
        self.assertEqual(sleep.call_count, 2)
        check(1, 320, ac=True)
        check(1, 330, "Charging")
        check(1, 340, "Unknown")
        self.assertEqual(sleep.call_count, 2)
        check(10, 350)
        self.assertEqual(len(warnings), 5)

    def test_suspend_gate(self):
        with patch.object(status, "TEST", False), patch.object(status.socket, "socket") as sock, \
                patch.object(net, "run", return_value=(0,"","")) as run, patch.dict(os.environ, OCTANT_RUN="/test"):
            client = sock.return_value.__enter__.return_value
            client.recv.return_value = b""
            self.assertFalse(status.lock(True))
            run.assert_not_called()
            client.recv.return_value = b"locked\n"
            self.assertTrue(status.lock(True))
            run.assert_called_once_with("systemctl","suspend",timeout=30)

    def test_idle_suspend(self):
        for battery, suspend in [(dict(ac=False, status="Discharging"), True),
                                 (dict(ac=True, status="Discharging"), False),
                                 (dict(ac=False, status="Charging"), False), (None, False)]:
            with patch.object(net, "battery", return_value=battery), patch.object(status, "lock") as lock:
                status.idle()
                lock.assert_called_once_with(suspend)

    def test_ready_fd(self):
        async def test():
            child = Mock(returncode=None)
            child.stdout.readline = AsyncMock(side_effect=[b"", b"\n"])
            with patch.object(start, "spawn", AsyncMock(return_value=child)) as spawn, \
                    patch.object(start.shutil, "which", return_value=None):
                locker = start.Locker()
                self.assertFalse(await locker.lock())
                self.assertEqual(await asyncio.gather(locker.lock(),locker.lock()), [True,True])
                self.assertEqual(spawn.await_count,2)
        asyncio.run(test())

    def test_lock_fallback(self):
        async def test():
            broken, working = Mock(returncode=1), Mock(returncode=None)
            broken.stdout.readline = AsyncMock(return_value=b"")
            working.stdout.readline = AsyncMock(return_value=b"\n")
            with patch.object(start, "spawn", AsyncMock(side_effect=[broken, working])) as spawn, \
                    patch.object(start.shutil, "which", return_value="/usr/bin/gtklock"):
                self.assertTrue(await start.Locker().lock())
                self.assertEqual([c.args[0] for c in spawn.await_args_list], ["gtklock", "swaylock"])
        asyncio.run(test())

    def test_slow_locker(self):
        async def test():
            late = asyncio.Event()
            async def eventually():
                await late.wait()
                return b"\n"
            async def never():
                await asyncio.Event().wait()
            def child(read):
                return Mock(returncode=None, stdout=Mock(readline=read))
            quick = AsyncMock(return_value=b"\n")
            with patch.object(start.Locker, "WAIT", .02), \
                    patch.object(start.shutil, "which", return_value="/usr/bin/gtklock"):
                # A hung gtklock must not keep swaylock from locking before sleep.
                with patch.object(start, "spawn", AsyncMock(side_effect=[child(never), child(quick)])) as spawn:
                    hung = start.Locker()   # kept, as the session keeps its own
                    self.assertTrue(await hung.lock())
                    self.assertEqual([c.args[0] for c in spawn.await_args_list], ["gtklock", "swaylock"])
                # One that confirms late is still recognized, without starting more.
                slow = child(eventually)
                with patch.object(start, "spawn", AsyncMock(side_effect=[slow, child(never)])) as spawn:
                    locker = start.Locker()
                    self.assertFalse(await locker.lock())
                    late.set()
                    self.assertTrue(await locker.lock())
                    self.assertIs(locker.child, slow)
                    self.assertEqual(spawn.await_count, 2)
                # One that locked late and was unlocked since must not count as locked.
                slow = child(eventually)
                late.clear()
                with patch.object(start, "spawn", AsyncMock(side_effect=[slow, child(never), child(quick)])) as spawn:
                    locker = start.Locker()
                    self.assertFalse(await locker.lock())
                    late.set()
                    slow.returncode = 0
                    self.assertTrue(await locker.lock())
                    self.assertIsNot(locker.child, slow)
        asyncio.run(test())

    def test_lock_is_announced(self):
        async def test():
            for code, expected in ((0, [True, False]), (1, [True])):   # a crash leaves the screen locked
                child = Mock(returncode=None, wait=AsyncMock(return_value=code))
                child.stdout.readline = AsyncMock(return_value=b"\n")
                told = []
                with patch.object(start, "spawn", AsyncMock(return_value=child)):
                    locker = start.Locker(told.append)
                    self.assertTrue(await locker.lock())
                    self.assertTrue(await locker.lock())   # already locked, so not repeated
                    await locker.watch
                self.assertEqual(told, expected)
        asyncio.run(test())

    @unittest.skipUnless(shutil.which("dbus-run-session"), "needs a private bus")
    def test_screensaver_service(self):
        # A private session bus and no system bus, so the real login is not touched.
        script = """
import subprocess, sys
from gi.repository import Gio, GLib
bus = Gio.bus_get_sync(Gio.BusType.SESSION)
name, path = "org.gnome.ScreenSaver", "/org/gnome/ScreenSaver"
loop, seen = GLib.MainLoop(), []
child = subprocess.Popen([sys.executable, "-B", sys.argv[1]], stdin=subprocess.PIPE, stderr=subprocess.DEVNULL)
def active():
    return bus.call_sync(name, path, name, "GetActive", None, None, 0, 3000).unpack()[0]
def tell(*_):
    child.stdin.write(b"1\\n1\\n"); child.stdin.flush()
def changed(*args):
    seen.append((args[5].unpack()[0], active()))
    if len(seen) == 1:
        bus.call_sync(name, path, name, "SetActive", GLib.Variant("(b)", (False,)), None, 0, 3000)
        assert active()   # nobody but the lock screen may unlock
        child.stdin.write(b"0\\n"); child.stdin.flush()
    else:
        loop.quit()
bus.signal_subscribe(None, name, "ActiveChanged", path, None, 0, changed)
Gio.bus_watch_name_on_connection(bus, name, 0, tell, None)
GLib.timeout_add_seconds(8, loop.quit)
loop.run()
child.stdin.close()
assert child.wait(5) == 0
print(seen)
"""
        env = os.environ | {"DBUS_SYSTEM_BUS_ADDRESS": "unix:path=/nonexistent"}
        result = subprocess.run(["dbus-run-session", "--", "python3", "-c", script, start.ROOT / "screensaver.py"],
                                env=env, capture_output=True, text=True, timeout=20)
        self.assertEqual(result.stdout.strip(), "[(True, True), (False, False)]", result.stderr)

    def test_bluetooth_addresses(self):
        good = "AA:BB:CC:DD:EE:FF"
        listing = f"Device {good} Head set\nDevice ;touch${{IFS}}/tmp/x; name\nDevice {good}; name\nDevice AA:BB name"
        with patch.object(net, "run", return_value=(0, listing, "")):
            self.assertEqual(net.bt_devices("Paired"), [(good, "Head set")])

    def test_credentials(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(net, "RUNDIR", tmp):
            secret = "fixture-secret"
            def nm(*args, **kwargs):
                self.assertNotIn(secret, repr((args, kwargs)))
                if "passwd-file" in args:
                    f = Path(args[-1])
                    self.assertEqual(f.stat().st_mode & 0o777, 0o600)
                    self.assertIn(secret, f.read_text())
                return 0, "(" + "a"*36 + ")", ""
            with patch.object(net, "run", side_effect=nm) as run:
                net.wifi_join_secured("fixture", "WPA2", secret)
                self.assertEqual(run.call_count,2)
                self.assertFalse(list(Path(tmp).iterdir()))

    def test_wallpaper(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(Path, "home", return_value=Path(tmp)), \
                patch.dict(os.environ, {"XDG_CONFIG_HOME": tmp}):
            run = Path(tmp, "run")
            run.mkdir()
            wallpaper.folder().mkdir(parents=True)
            (run / "octant.png").write_bytes(b"gradient")
            (run / "cow.conf").write_text("background colour 0\nbackground image octant.png\n")
            def size(path):
                return subprocess.check_output(["magick", "identify", "-format", "%wx%h", path], text=True)
            for name, source, expected in [("tile.png", "511x511", "511x511"),
                                           ("a 'wide' $one.jpg", "512x100", "800x600"),
                                           ("big.webp", "1200x900", "800x600")]:
                subprocess.run(["magick", "-size", source, "xc:red", wallpaper.folder() / name], check=True)
                value = wallpaper.configure(run, 800, 600, "file:" + name)
                self.assertEqual(size(value), expected)
                self.assertIn(f"background image {value}\n", (run / "cow.conf").read_text())
            self.assertEqual(wallpaper.configure(run, 800, 600, "flat"), "none")
            self.assertEqual(Path(wallpaper.configure(run, 800, 600, "gradient")).read_bytes(), b"gradient")
            for label, command in wallpaper.entries():
                if " file " in command:
                    self.assertNotIn("'", label)
                    name = bytes.fromhex(command.split()[-1]).decode()
                    self.assertTrue((wallpaper.folder() / name).is_file())

    def test_benchmark(self):
        rows = [dict(seconds=i*30, awake=i*30, raw=[100], packs=["A"], Wh=40-i*.04) for i in range(61)]
        self.assertAlmostEqual(bench.watts(rows),4.8)
        for change in [dict(Wh=42), dict(raw=[98]), dict(seconds=8100), dict(awake=5), dict(packs=["B"])]:
            with self.assertRaises(ValueError):
                bench.watts(rows[:1]+[rows[1]|change]+rows[2:])
        with self.assertRaises(ValueError):
            bench.watts([row|dict(Wh=40) for row in rows])


class Faces(unittest.TestCase):
    def test_icons_exist_and_words_stay_clear(self):
        cases = {("bat", "Battery  100%  charging"): "100%  Charging", ("bat", "Battery  7%"): "7%", ("bat", "Power  AC"): "AC Power",
                 ("bat", "Battery  55%  AC"): "55%  AC", ("wifi", "Wi-Fi  Home"): "Home", ("wifi", "Wi-Fi  off"): "Wi-Fi Off",
                 ("wifi", "Wi-Fi  not connected"): "Wi-Fi Not Connected", ("wifi", "Wired  LAN"): "LAN",
                 ("bt", "Bluetooth  on"): "Bluetooth On", ("bt", "Bluetooth  Buds"): "Buds", ("bt", "Bluetooth  off"): "Bluetooth Off",
                 ("vol", "Volume  40%"): "40%", ("vol", "Volume  100%"): "100%", ("vol", "Volume  muted"): "Volume Muted",
                 ("theme", "Theme  dark"): "Dark Theme", ("theme", "Theme  light"): "Light Theme",
                 ("msgs", "No Messages"): "No Messages", ("msgs", "2 Messages"): "2 Messages",
                 ("apps", "No Background Items"): "No Background Items", ("clock", "Tue 4:10 PM"): "Tue 4:10 PM"}
        for (key, value), label in cases.items():
            icon, shown = status.face(key, value)
            self.assertEqual(shown, label)
            self.assertTrue(list(Path("/usr/share/icons/Adwaita").glob(f"symbolic/*/{icon}.svg")), icon)


class Messages(unittest.TestCase):
    def test_untrusted_text_and_timing(self):
        self.assertEqual(messages.plain("<b>Hi</b> &amp; <a href='x'>bye</a><br/>1 < 2"), "Hi & bye\n1 < 2")
        self.assertEqual(messages.pairs(["default", "Open", "r", "Reply"]), ("default", [("r", "Reply")]))
        self.assertEqual(messages.pairs([]), (None, []))
        self.assertIsNone(messages.lifetime(2, 5000))
        self.assertIsNone(messages.lifetime(1, 0))
        self.assertEqual([messages.lifetime(1, t) for t in (-1, 100, 5000, 900000)], [7, 3, 5, 30])
        self.assertEqual([messages.text([{}] * n) for n in (0, 1, 2)], ["No Messages", "1 Message", "2 Messages"])

    def test_image_data_must_cover_its_size(self):
        def image(width=64, height=64, stride=256, alpha=True, bits=8, channels=4, size=16384):
            return messages.sound((width, height, stride, alpha, bits, channels, bytes(size)))
        self.assertTrue(image())
        self.assertTrue(image(stride=192, alpha=False, channels=3, size=12288))
        self.assertTrue(image(stride=260, size=260 * 63 + 256))   # the last row may lack padding
        for bad in (dict(stride=20000), dict(stride=255), dict(stride=-256), dict(size=16383), dict(width=0),
                    dict(height=-1), dict(bits=16), dict(channels=3), dict(width=2**30, height=2**30)):
            self.assertFalse(image(**bad), bad)


class About(unittest.TestCase):
    def test_details_are_readable(self):
        import about
        self.assertEqual(about.graphics('00:02.0 "VGA compatible controller" "Intel Corporation" "Core Ultra 200V Series Processors '
                                        'Arc Graphics 130V/140V GPU" -r04 "HP" "Device"'), "Intel Arc Graphics 130V/140V GPU")
        self.assertEqual(about.graphics('01:00.0 "VGA compatible controller" "NVIDIA Corporation" "AD107 [GeForce RTX 4060]"'),
                         "NVIDIA GeForce RTX 4060")
        self.assertEqual([about.duration(n) for n in (30, 60, 7260, 90000)],
                         ["Less than a minute", "1 minute", "2 hours, 1 minute", "1 day, 1 hour"])
        mode = dict(current=True, width=1920, height=1200, refresh=60.003)
        self.assertEqual(about.displays([dict(name="eDP-1", enabled=True, scale=1.25, modes=[mode]),
                                         dict(name="DP-1", enabled=False, scale=1, modes=[])]),
                         "eDP-1  1920 × 1200, 60 Hz at 125%")


class Tray(unittest.TestCase):
    def test_row_text(self):
        row = lambda name, attention=False: dict(name=name, attention=attention)
        self.assertEqual(tray.text([]), ("No Background Items", False))
        self.assertEqual(tray.text([row("1Password")]), ("1 Background Item", False))
        self.assertEqual(tray.text([row("A"), row("B", True)]), ("2 Background Items", True))

    def test_menu_offers_quit_once(self):
        node = lambda i, label, kids=(), **p: (i, dict(label=label, **p), list(kids))
        root = (0, {}, [node(1, "_Lock"), node(2, "", type="separator"), node(3, "Hidden", visible=False),
                        node(4, "More", [node(5, "Deep")]), node(6, "Quit 1Password")])
        self.assertEqual(tray.flatten(root), [(1, "Lock", []), (4, "More", [(5, "Deep", [])]), (6, "Quit 1Password", [])])
        row = dict(name="X", pid=5, command="x", menu="/m")
        for entries, labels in ((tray.flatten(root), ["Open", "Lock", "More  ›", "Quit 1Password"]), ([], ["Open", "Quit"])):
            choose = Mock()
            with patch.object(tray, "layout", return_value=entries):
                tray.app_menu(row, choose)
            self.assertEqual([label for label, _ in choose.call_args.args[1]], labels)

    def test_last_window_closed(self):
        row = dict(aliases=["1password"])
        self.assertEqual(tray.closed({"1password", "x"}, {"x"}, [row]), [row])
        self.assertEqual(tray.closed({"x"}, set(), [row]), [])


class Touchpad(unittest.TestCase):
    def test_configures_only_touchpads(self):
        import struct
        import touchpad
        sent = []
        c = touchpad.Client(sent.append, dict(tap=1, click=2, natural=1), lambda *_: None)
        u = lambda n: struct.pack("=I", n)
        for n, name in ((9, "river_libinput_config_v1"), (8, "river_input_manager_v1")):
            c.event(2, 0, u(n) + touchpad.string(name) + u(2))
        self.assertIn(b"river_input_manager_v1", sent[1])
        self.assertIn(b"river_libinput_config_v1", sent[2])
        del sent[:]
        mouse, pad = 0xff000000, 0xff000001
        for device, fingers, methods in ((mouse, 0, 0), (pad, 5, 3)):
            c.event(4, 1, u(device))
            c.event(device, touchpad.TAP_SUPPORT, u(fingers))
            c.event(device, touchpad.NATURAL_SUPPORT, u(1))   # mice support it too
            c.event(device, touchpad.CLICK_SUPPORT, u(methods))
        self.assertEqual(sent, [touchpad.message(pad, 2, u(5) + u(1)), touchpad.message(pad, 11, u(6) + u(1)),
                                touchpad.message(pad, 13, u(7) + u(2))])


class Theme(unittest.TestCase):
    def test_dark_changes_only_known_colors(self):
        import theme
        text = "bg 0xa8b4bd; x: #000000; viewport 0x00000000; other #123456"
        self.assertEqual(theme.tint(text, "light"), text)
        self.assertEqual(theme.tint(text, "dark"),
                         "bg 0x343b44; x: #e6eaee; viewport 0x00000000; other #123456")

    def test_modules_follow_theme(self):
        with tempfile.TemporaryDirectory() as tmp:
            for name in ("light", "dark"):
                with patch.object(start.theme, "saved", return_value=name):
                    start.modules(Path(tmp))
                self.assertEqual(Path(tmp, "theme").read_text(), name)
                for file in ("dock", "tools", "launcher.rasi", "pager", "gtklock.css"):
                    self.assertEqual("d2aaa0" in Path(tmp, file).read_text() or "b4c0c8" in Path(tmp, file).read_text()
                                     or "a8b4bd" in Path(tmp, file).read_text(), name == "light", file)


class Power(unittest.TestCase):
    def test_saver_holds_once_and_releases_on_ac(self):
        call = Mock(return_value=7)
        saver = status.Saver(call)
        def check(pct, ac=False):
            saver.check(dict(pct=pct, ac=ac, status="Charging" if ac else "Discharging"))
        for pct in (50, 20, 19):
            check(pct)
        call.assert_called_once_with("HoldProfile", "(sss)", ("power-saver", "Battery low", "octant"))
        check(19, True)
        check(19, True)
        self.assertEqual(call.call_count, 2)
        call.assert_called_with("ReleaseProfile", "(u)", (7,))

    def test_unplugged_while_idle(self):
        out = dict(ac=False, status="Discharging")
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, OCTANT_RUN=tmp):
            self.assertFalse(status.unplugged_idle(out))
            Path(tmp, "idle").touch()
            self.assertFalse(status.unplugged_idle(dict(ac=True, status="Charging")))
            self.assertTrue(status.unplugged_idle(out))
            self.assertFalse(status.unplugged_idle(out))

    def test_remaining(self):
        values = dict(energy_now="30000000", energy_full="50000000", power_now="8000000")
        with patch.object(net, "supply_attr", side_effect=lambda _, k: values[k]):
            self.assertEqual(status.remaining(dict(status="Discharging", bats=[dict(name="BAT0")])), "3:45 remaining")
            self.assertEqual(status.remaining(dict(status="Charging", bats=[dict(name="BAT0")])), "2:30 until full")


class Idle(unittest.TestCase):
    def test_restarts_after_resume_only(self):
        async def test():
            started = []
            async def fake(*command):
                started.append(command)
                script = "sleep 9" if len(started) == 1 else "exit 3"
                child = await asyncio.create_subprocess_exec("sh", "-c", "exec " + script if len(started) == 1 else script)
                if len(started) == 1:
                    asyncio.get_running_loop().call_later(.1, os.kill, os.getpid(), signal.SIGUSR2)
                return child
            with patch.object(start, "spawn", fake):
                self.assertEqual(await asyncio.wait_for(start.watch_idle(), 5), 3)
            self.assertEqual(len(started), 2)
        asyncio.run(test())

    def test_battery_screen_off(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "bin").mkdir()
            log = root / "log"
            for name in ("octant", "wlopm"):
                tool = root / "bin" / name
                tool.write_text(f'#!/bin/sh\necho {name} "$@" >> "{log}"\n[ {name} != octant ] || exit ${{LOCK_FAILS:-0}}\n')
                tool.chmod(0o755)
            supply = root / "supply/AC"
            supply.mkdir(parents=True)
            (supply / "type").write_text("Mains\n")
            env = dict(os.environ, PATH=f"{root / 'bin'}:{os.environ['PATH']}", OCTANT_RUN=tmp,
                       OCTANT_SUPPLY=str(root / "supply"))
            def run(online, **more):
                log.write_text("")
                (supply / "online").write_text(online)
                subprocess.run([start.ROOT / "bin/octant", "screen-off", "battery"], env=env | more)
                return log.read_text().splitlines()
            self.assertEqual(run("1"), [])
            self.assertEqual(run("0"), ["octant lock", "wlopm --off *"])
            self.assertEqual(run("0", LOCK_FAILS="1"), ["octant lock"])


class Dictation(unittest.TestCase):
    def test_silence_is_not_transcribed(self):
        import dictate
        with tempfile.TemporaryDirectory() as tmp, patch.object(dictate, "load") as load, \
                patch.object(dictate, "notify") as notify, patch.object(dictate, "deliver") as deliver, \
                patch.object(dictate, "record", side_effect=lambda _, path: path.write_bytes(bytes(3200))):
            dictate.start(Path(tmp))
            load.return_value.generate.assert_not_called()
            deliver.assert_not_called()
            self.assertTrue(notify.call_args.args[0].startswith("No speech"))
            self.assertFalse(Path(tmp, "dictate.raw").exists())

    def test_locked_screen_copies(self):
        import dictate
        with patch.object(dictate.shutil, "which", return_value="/usr/bin/wtype"), \
                patch.object(dictate, "locked", return_value=True), patch.object(subprocess, "run") as run:
            self.assertEqual(dictate.deliver("hello"), "Copied to clipboard")
            self.assertEqual(run.call_args.args[0], ["wl-copy"])


class AutoBrightness(unittest.TestCase):
    def test_follows_light_and_learns_manual_changes(self):
        import autobright
        screen, stored = [41], [(True, None)]
        f = autobright.Follower(lambda: screen[0], lambda: stored[0], lambda *v: stored.__setitem__(0, v))
        self.assertIsNone(f.decide(30))           # first run adopts the current level
        self.assertIsNone(f.decide(33))           # flicker is ignored
        goal = f.decide(1000)
        self.assertGreater(goal, 65)
        screen[0] = f.last = goal
        screen[0] = goal - 20                     # brightness key, then the light drops
        dimmer = f.decide(30)
        self.assertAlmostEqual(stored[0][1], goal - 20 - autobright.curve(1000), delta=1)
        self.assertLess(dimmer, 30)
        self.assertEqual(autobright.target(0, -50), 2)
        stored[0] = (False, None)
        self.assertIsNone(f.decide(1000))


if __name__ == "__main__":
    unittest.main()
