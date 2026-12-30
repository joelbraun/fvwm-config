# Indigo Magic on River and CoW

This is an opt-in session for the same checkout as [FVWM3](../README.md). Keep the checkout in place. The user launcher is a symlink. Nothing writes to the FVWM, rofi, WezTerm, GNOME or River defaults.

[![1920×1080 nested River at 125%](evidence/nested-1920x1080-1.25.png)](evidence/nested-1920x1080-1.25.png)

The image is a real **nested** session with network and device labels hidden. [Results and limitations](RESULTS.md) include the original-size crops. Direct login and physical scale switching work on the T490. Suspend and power comparisons are pending. Keep GNOME available until those tests pass.

## Install on Fedora 45 Workstation

Use modern River 0.5.x, CoW 0.4 and a Wayland-capable WezTerm. The tested machine already had WezTerm from a nightly RPM. The other packages are available through Fedora. Use the repository root for these commands.

```sh
sudo dnf install river cow swayidle swaylock gtklock wayland-utils wlr-randr grim slurp wl-clipboard ImageMagick \
  xorg-x11-server-Xwayland xterm rofi urw-base35-fonts dejavu-sans-mono-fonts \
  python3-gobject python3-cairo gtk3 util-linux NetworkManager bluez brightnessctl wlopm \
  pulseaudio-utils pavucontrol gnome-calculator gnome-clocks nautilus firefox
cow/install check
cow/install install
~/.local/bin/indigo-session smoke
~/.local/bin/indigo-session nested
sudo cow/install install --login
```

Smoke opens a terminal. Type, open another with Ctrl+Alt+Return, use Alt+Tab, launch xterm and exit with Super+Alt+Escape. Repeat for restart. Close the smoke session before starting nested. Nested mode omits idle and automatic sleep handlers. Network, sound and brightness controls still affect the host. Never launch the session as root.

The last command registers **Indigo Magic (CoW)** in GDM for the machine. Each user who selects it needs their own launcher. Save work, log out, select your account and choose that name at the gear menu. The packaged entries called cow and river do not load this configuration. GDM can remember the last selection. Choose GNOME again for recovery. The installer does not set a default.

## Sharp text on the T490

Run `indigo display sharp` in an Indigo terminal for native 1920×1080 pixels and enlarged desktop controls. Run `indigo display scaled` to restore 125% output scaling. Both commands update the running session and save the choice in `~/.config/indigo-cow/profile` (or XDG_CONFIG_HOME). This per-user preference stays on disk after removing the launcher. The Toolchest and dock restart, and application windows stay open. Existing terminals retain their own zoom. Use Ctrl+= or Ctrl+- to adjust them, and Ctrl+0 to reset. Newly launched Indigo terminals follow the selected profile. Other applications may need their own zoom setting.

## Use

- Left, middle and right on the desktop open Desktop, the window list and target selection. The title's left button opens window operations. Double-click it to close. Drag the title to move or an edge to resize. Alt+left and Alt+right drag inside a client. A single click restores an icon.
- Super+Space launches, Super+Tab filters managed windows, Alt+Tab cycles, Alt+Escape opens Desktop. Alt+F4 closes, Super+M or Alt+F9 minimizes and Alt+F10 toggles maximize. Super+arrows tile, maximize or unmaximize. Ctrl+Alt+arrows change pages.
- Print Screen starts a selection and copies it on release. Ctrl+Print Screen selects and saves a PNG in Pictures/Screenshots. Hold Space while dragging to move the selection, or Escape to cancel.
- Shift+Print Screen copies all displays. Ctrl+Shift+Print Screen saves all displays.
- Super+Shift+4 still saves a selection and Ctrl+Super+Shift+4 copies it. The selector uses slurp from PATH or ~/.local/libexec/indigo-cow.
- Click status rows for menus. Scroll audio or right-click to mute. The sound and brightness keys, panel scroll and level menus show a centered 1.4-second indicator. Muted shows the saved volume level. Repeated actions replace the previous indicator without taking focus. Super+L locks. The power menu uses the same lock gate before requesting sleep. Verify the lock locally before relying on lid close. Log out through Desktop or Super+Alt+Escape.
- The internal eDP/LVDS output is preferred, otherwise the first enabled output. Its existing mode is preserved. Scale defaults to 1.25. Try `INDIGO_SCALE=1.5 cow/session nested` or the enlarged 100% workaround `INDIGO_LARGE=1 INDIGO_MODE=1920x1080 cow/session nested`. Only nested tests honor INDIGO_MODE. For a physical comparison from a spare TTY use `INDIGO_SCALE=1 cow/session login` or `INDIGO_LARGE=1 cow/session login` after logging out of other desktops. Avoid concurrent CoW logins under the same UID.
- The 100% workaround enlarges the frame, title, menu text and spacing, icon tiles, terminal, Toolchest and dock. Other clients retain their own scaling. Desktop reload re-reads the generated session file. Restart the login after editing the checkout.

## Automatic brightness

On machines with an ambient light sensor (through iio-sensor-proxy), the screen follows the room light. Adjust brightness as usual and it keeps your preference as an offset, saved in `~/.config/indigo-cow/auto-brightness` (or XDG_CONFIG_HOME). Run `indigo auto-brightness off` to stop it and `indigo auto-brightness on` to start again from the current level. Nested sessions never run it.

## Dictation

Hold the Copilot key and speak. When you let go, Whisper transcribes on the Intel NPU and types the text into the focused window. Without `wtype`, or if the screen is locked, the text goes to the clipboard. Recording stops by itself after five minutes. Audio stays on this machine and is deleted after transcription.

```sh
sudo dnf install intel-npu-driver intel-npu-compiler wtype
d=~/.local/share/indigo-dictate
python3 -m venv $d/venv
$d/venv/bin/pip install openvino-genai huggingface_hub
$d/venv/bin/hf download OpenVINO/whisper-large-v3-turbo-fp16-ov --local-dir $d/models/whisper-large-v3-turbo-fp16-ov
indigo dictate check
```

The check compiles the model for the NPU, which takes a minute or two and is cached in `~/.cache/indigo-dictate`. Run it again after an NPU driver update. Set `INDIGO_WHISPER` to another folder name in `models` to change the model.

## Power

The Power menu switches between the Performance, Balanced and Power Saver profiles (needs tuned-ppd or power-profiles-daemon), and has Suspend, Restart and Power Off. Power Saver is held automatically at 20% battery until you plug in. The screen dims 30 seconds before the idle lock, or before it turns off on battery. Unplugging after the idle lock suspends the machine.

logind handles the power button, and its default is to shut down. For GNOME's behavior set `HandlePowerKey=suspend` in `/etc/systemd/logind.conf.d/`.

## Keyring

The login starts Fedora's oo7 Secret Service, which GDM unlocks with your password. Logging in by fingerprint cannot unlock it. The login also starts the desktop portals, which give apps the light or dark setting, file pickers and Flatpak secrets. It writes `~/.config/xdg-desktop-portal/indigo-portals.conf`, which only this desktop uses. Browser screen sharing also needs `xdg-desktop-portal-wlr`.

## Messages

App notifications appear in the top right corner. Click one to open it, or use its buttons. Urgent ones stay until dismissed. Ones you miss, including while the screen is locked, are counted in the dock's Messages row until you read or clear them. They are forgotten at logout.

## Background apps

Apps that keep running without a window, and would show a tray icon elsewhere, are counted in the dock's Background Items row. Click it to open an app, use its own menu or quit it. The row turns rose when an app wants attention. The first time such an app's window closes, a message says it is still running. System, Running Programs lists every open app, including ones without a tray icon, and can quit them.

## Password prompts

With `mate-polkit` installed, the login starts its agent, so apps can ask for your password or fingerprint. Without it those requests fail.

## Touchpad

The login applies GNOME's click method, tap-to-click and natural scrolling settings, so by default a two-finger click or tap is a right-click and content follows your fingers. After changing them with GNOME Settings or `gsettings` (org.gnome.desktop.peripherals.touchpad), log in again. Scroll speed and the mouse wheel keep the hardware defaults.

## Light and dark

Click the Theme row in the dock, use Desktop, Customize, Light / Dark, or run `indigo theme light` or `indigo theme dark`. Windows stay open while the panels restart. The choice is saved in `~/.config/indigo-cow/theme` (or XDG_CONFIG_HOME). It also sets the desktop-wide color preference that GTK apps and Firefox follow, which GNOME shares. xterm keeps its light colors.

## Wallpapers

Put PNG, JPEG, WebP, SVG or XPM files in `~/Pictures/Wallpapers`, then open Desktop, Customize, Wallpapers. Images under 512×512 (both sides) tile at their own size. Larger ones are scaled to fill the screen and cropped. The choice is saved in `~/.config/indigo-cow/wallpaper` (or XDG_CONFIG_HOME) and survives logins and display changes. If the file is gone or unreadable, the Indigo Magic gradient is shown.

## Lock screen

With gtklock installed, Super+L, the idle timeout and suspend copy the FVWM session's xsecurelock dialog over the gradient. Without it, or if it exits or takes over two seconds before locking, swaylock shows a plain screen. Styling is in `gtklock.css`. The GDM login screen is not changed.

Locking is announced to other programs through logind (`loginctl show-session -p LockedHint`) and the `org.gnome.ScreenSaver` D-Bus service. 1Password looks for the latter, so it should lock with the screen if its Security settings allow it. Restart it after updating this session.

The display powers off after 3 idle minutes when locked with Super+L, or 10 seconds after the idle lock (needs `wlopm`), and comes back on any key or pointer movement.

On battery, the screen locks and powers off after 5 idle minutes, and 10 suspends the machine. The idle timers start again after each resume, so a machine that wakes by itself goes back to sleep. On AC it only locks. Applications that inhibit idle (such as video players) hold both off, but background audio or downloads may not.

## Recovery and removal

Try Super+Alt+Escape first. For a stuck physical login, switch to Ctrl+Alt+F3, sign in and run `loginctl list-sessions`. Check the intended ID with `loginctl session-status ID`. Only if necessary, run `loginctl terminate-session ID` for the affected graphical login. This loses unsaved work in it. Return to the greeter (usually Ctrl+Alt+F1 or F2) and choose GNOME. For a stuck nested test, terminate just its River PID from the host terminal. Do not terminate the host login.

From GNOME or a TTY, in the same checkout:

```sh
sudo cow/install remove --login
cow/install remove
```

To update an older managed GDM entry, rerun `sudo cow/install install --login`. Installation backs up the old entry beside each destination in a hidden .NAME.indigo-backup directory. Reinstall is idempotent. Removal restores the prior file or link. If the installed contents or link target changed, both the edit and backup are retained. Inspect them before resolving the conflict. Packages and the original desktop remain in place.

## Repeat checks

```sh
python3 -B cow/test.py -v
cow/visual-test "$(mktemp -d)"
```

The latter needs a real Wayland host. It starts five nested sessions in sequence, launches three real terminals, minimizes one, positions the others, opens Desktop, captures, then exits. Use a new output folder for each run. Run `wayland-info`, `moocow show -a output` and `wlr-randr` inside the target session. Redact serials and client titles before sharing output. See [the measurement procedure](POWER.md).
