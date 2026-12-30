# Octant Desktop

A Wayland desktop with bevelled rose and slate frames, a Tools menu, a dock and four pages of
workspace. It runs on the [River](https://codeberg.org/river/river) compositor and the
[CoW](https://cow-wm.codeberg.page/cow/) window manager, in light and dark.

| Light | Dark |
|---|---|
| <img src="docs/images/desktop-light.png" alt="The desktop with its menu, a terminal, the file manager and the dock, light"> | <img src="docs/images/desktop-dark.png" alt="The desktop with its menu, a terminal, the file manager and the dock, dark"> |

There is also an older version for X11, [on fvwm3](#the-fvwm3-version).

**Contents:** [Features](#features) · [Dependencies](#dependencies) · [Setup](#setup) ·
[Keys](#keys) · [Mouse](#mouse) · [Commands](#commands) · [Settings files](#settings-files) ·
[fvwm3 version](#the-fvwm3-version)

## Features

### Light and dark

Click **Theme** in the dock, or use Desktop, Customize, Light / Dark. Windows stay open. GTK apps and
Firefox follow along.

### Dock

Battery, Wi-Fi, Bluetooth, volume, messages, background apps, theme and clock, above a map of the four
pages. Click a row for its menu. Scroll on the volume row to adjust it, or right-click to mute.

| Light | Dark |
|---|---|
| <img src="docs/images/dock-light.png" alt="The dock, light"> | <img src="docs/images/dock-dark.png" alt="The dock, dark"> |

### Launcher

Super+Space, then type part of a name. Super+Tab finds an open window the same way.

| Light | Dark |
|---|---|
| <img src="docs/images/launcher-light.png" alt="The launcher searching for cal, light" width="380"> | <img src="docs/images/launcher-dark.png" alt="The launcher searching for cal, dark" width="380"> |

### Power

Charge and time remaining, performance profiles, brightness, lock, suspend, restart and power off. Power
Saver turns on at 20% battery. Alerts come at 10% and 5%, and the computer locks and suspends at 3%.

| Light | Dark |
|---|---|
| <img src="docs/images/power-light.png" alt="The Power menu, light" width="380"> | <img src="docs/images/power-dark.png" alt="The Power menu, dark" width="380"> |

### Sound and brightness

The keys show the new level in the middle of the screen. The Volume menu has set levels, mute and the mixer.
With a light sensor, the screen also [follows the room light](cow/README.md#automatic-brightness).

| Light | Dark |
|---|---|
| <img src="docs/images/indicator-light.png" alt="The volume indicator, light"> | <img src="docs/images/indicator-dark.png" alt="The volume indicator, dark"> |
| <img src="docs/images/volume-light.png" alt="The Volume menu, light" width="380"> | <img src="docs/images/volume-dark.png" alt="The Volume menu, dark" width="380"> |

### Messages

App notifications appear at the top right. Missed ones, including those that arrive while the screen is
locked, wait in the dock's Messages row.

| Light | Dark |
|---|---|
| <img src="docs/images/message-light.png" alt="A notification with two buttons, light" width="380"> | <img src="docs/images/message-dark.png" alt="A notification with two buttons, dark" width="380"> |

### Background apps

Apps that keep running without a window are counted in the dock. Click the row to open one, use its menu or
quit it. System, Running Programs lists every open app.

| Light | Dark |
|---|---|
| <img src="docs/images/background-light.png" alt="The menu for an app running in the background, light" width="380"> | <img src="docs/images/background-dark.png" alt="The menu for an app running in the background, dark" width="380"> |

### Calendar

Click the clock for last month, this month and next month.

| Light | Dark |
|---|---|
| <img src="docs/images/calendar-light.png" alt="The three-month calendar, light" width="420"> | <img src="docs/images/calendar-dark.png" alt="The three-month calendar, dark" width="420"> |

### Wallpapers

Put pictures in `~/Pictures/Wallpapers`, then open Desktop, Customize, Wallpapers.

| Light | Dark |
|---|---|
| <img src="docs/images/wallpapers-light.png" alt="The Wallpapers menu, light"> | <img src="docs/images/wallpapers-dark.png" alt="The Wallpapers menu, dark"> |

### Lock screen

Super+L, after 10 idle minutes (5 on battery), and before sleep. Apps are told about it, so 1Password can
lock too.

| Light | Dark |
|---|---|
| <img src="docs/images/lock-light.png" alt="The lock screen, light" width="380"> | <img src="docs/images/lock-dark.png" alt="The lock screen, dark" width="380"> |

### About this Desktop

Help, About this Desktop describes the computer and the session. Copy Details puts it on the clipboard for a bug report,
without serial numbers, addresses or the computer's name.

| Light | Dark |
|---|---|
| <img src="docs/images/about-light.png" alt="The About window, light" width="360"> | <img src="docs/images/about-dark.png" alt="The About window, dark" width="360"> |

### Also included

- **Screenshots** of a region or every display, copied or saved. See [Keys](#keys).
- **Dictation:** hold the Copilot key and speak. It runs on the Intel NPU and the audio stays on the computer. [Setup](cow/README.md#dictation)
- **Keyring, file pickers and password prompts** for apps that expect them. [Details](cow/README.md#keyring)
- **Touchpad** settings shared with GNOME, such as tap to click. [Details](cow/README.md#touchpad)
- **Sharp text:** native pixels with larger controls, instead of a scaled picture. [Details](cow/README.md#sharp-text)

## Dependencies

Tested on Fedora 45 with River 0.5.1 and CoW 0.4. Other River 0.5 releases should work. `cow/install check`
requires CoW 0.4 exactly.

| Needed for | Fedora packages |
|---|---|
| Desktop | `river` `cow` `rofi` `wezterm` `xorg-x11-server-Xwayland` |
| Panels and menus | `python3-gobject` `python3-cairo` `gtk3` `gtk-layer-shell` `adwaita-icon-theme` |
| Fonts | `urw-base35-fonts` `dejavu-sans-mono-fonts` |
| Lock and idle | `gtklock` `swaylock` `swayidle` `wlopm` |
| Displays and screenshots | `wlr-randr` `wayland-utils` `grim` `slurp` `wl-clipboard` `ImageMagick` |
| Network, sound, brightness | `NetworkManager` `bluez` `pulseaudio-utils` `pavucontrol` `brightnessctl` |
| System | `git` `util-linux` `pciutils` `glib2` |
| Apps in the menus | `firefox` `nautilus` `gnome-calculator` `gnome-clocks` `xterm` |

Optional:

| Adds | Fedora packages |
|---|---|
| Password prompts for apps | `mate-polkit` |
| Keyring | `oo7-daemon` |
| Light and dark in apps, file pickers | `xdg-desktop-portal` `xdg-desktop-portal-gtk` `xdg-desktop-portal-gnome` |
| Screen sharing in browsers | `xdg-desktop-portal-wlr` |
| Power profiles | `tuned-ppd` |
| Automatic brightness | `iio-sensor-proxy` |
| Dictation (Intel NPU only) | `intel-npu-driver` `intel-npu-compiler` `wtype`, plus a [model download](cow/README.md#dictation) |

WezTerm is not in Fedora. The setup below uses its author's nightly builds.

## Setup

1. Install the packages.

   ```sh
   sudo dnf copr enable wezfurlong/wezterm-nightly
   sudo dnf install river cow rofi wezterm xorg-x11-server-Xwayland \
     python3-gobject python3-cairo gtk3 gtk-layer-shell adwaita-icon-theme \
     urw-base35-fonts dejavu-sans-mono-fonts gtklock swaylock swayidle wlopm \
     wlr-randr wayland-utils grim slurp wl-clipboard ImageMagick \
     NetworkManager bluez pulseaudio-utils pavucontrol brightnessctl \
     git util-linux pciutils glib2 firefox nautilus gnome-calculator gnome-clocks xterm
   ```

   And the optional ones, except dictation:

   ```sh
   sudo dnf install mate-polkit oo7-daemon xdg-desktop-portal xdg-desktop-portal-gtk \
     xdg-desktop-portal-gnome xdg-desktop-portal-wlr tuned-ppd iio-sensor-proxy
   ```

2. Get the code. Keep the folder, because the desktop runs from it.

   ```sh
   git clone https://github.com/joelbraun/fvwm-config.git ~/git/fvwm-config
   cd ~/git/fvwm-config
   ```

3. Check for anything missing, then install the launcher for your account.

   ```sh
   cow/install check
   cow/install install
   ```

4. Try it in a window first, from any Wayland desktop. Super+Alt+Escape closes it.

   ```sh
   ~/.local/bin/octant-session nested
   ```

5. Add it to the login screen.

   ```sh
   sudo cow/install install --login
   ```

6. Save your work and log out. Pick your name, choose **Octant Desktop** from the gear menu, and log in.
7. Press Super+L and check that your password unlocks the screen before you rely on closing the lid.

**Update** with `git pull`, then log out and back in. **Remove** it with `sudo cow/install remove --login` and
`cow/install remove`. If a login gets stuck, see [recovery](cow/README.md#recovery-and-removal). GNOME stays installed
and can be chosen from the same gear menu.

## Keys

Super is the Windows key.

### Apps and session

| Key | Action |
|---|---|
| Super+Space | Search and open apps |
| Ctrl+Alt+Return | Terminal |
| Alt+Escape | Desktop menu |
| Super+L | Lock the screen |
| Copilot key (Super+Shift+F23) | Dictate while held |
| Super+Alt+Escape | Log out at once, without asking |

### Windows

| Key | Action |
|---|---|
| Alt+Tab | Next window |
| Super+Tab | Find a window |
| Super+Left / Super+Right | Fill the left or right half |
| Super+Up | Maximize |
| Super+Down | Restore |
| Alt+F10 | Maximize or restore |
| Super+M or Alt+F9 | Minimize |
| Alt+F4 | Close |

### Pages

| Key | Action |
|---|---|
| Ctrl+Alt+Left / Right / Up / Down | Go to the page in that direction |

### Screenshots

Saved pictures go to `~/Pictures/Screenshots`. While selecting, hold Space to move the selection or press Escape to cancel.

| Key | Action |
|---|---|
| Print Screen | Copy a region |
| Ctrl+Print Screen | Save a region |
| Shift+Print Screen | Copy every display |
| Ctrl+Shift+Print Screen | Save every display |
| Super+Shift+4 | Save a region |
| Ctrl+Super+Shift+4 | Copy a region |

### Sound and brightness keys

| Key | Action |
|---|---|
| Volume up / down | Adjust the volume |
| Mute | Mute or unmute |
| Brightness up / down | Adjust the screen |

The terminal has its own zoom: Ctrl+= and Ctrl+- to change it, Ctrl+0 to reset.

## Mouse

| Where | Left | Middle | Right |
|---|---|---|---|
| Desktop | Desktop menu | Window list | Selected menu, then pick a window |
| Title bar | Drag to move, double-click to maximize | Send to back | Window menu |
| Title bar's left button | Window menu, double-click to close | | Window menu |
| Minimize button | Minimize | Minimize | Minimize |
| Maximize button | Maximize | Maximize height only | Maximize width only |
| Window edge or corner | Drag to resize, double-click to send to back | Move | Window menu |
| Inside a window, with Alt held | Move | | Resize |
| Minimized icon | Restore | | Window menu |

## Commands

Run these in a terminal inside the desktop.

| Command | Action |
|---|---|
| `octant theme light`, `dark` or `toggle` | Change the theme |
| `octant display sharp` or `scaled` | Native pixels with larger controls, or 125% scaling |
| `octant auto-brightness on` or `off` | Follow the room light |
| `octant wallpaper menu` | Choose a wallpaper |
| `octant running` | List and quit open apps |
| `octant about` | Open the About window. Add `--text` to print it |
| `octant lock` | Lock the screen |
| `octant dictate check` | Test dictation |

## Settings files

| Path | Purpose |
|---|---|
| `~/.config/octant/` | Your theme, display, brightness and wallpaper choices |
| `cow/cow.conf` | Keys, mouse, menus and window style |
| `cow/tools`, `cow/dock` | The Tools menu and the dock |
| `cow/theme.py` | Light and dark colors |
| `wezterm/wezterm.lua` | Terminal |

Log in again after editing the files in `cow/`. To check a change, run `python3 -B cow/test.py`. To retake the pictures on this
page, run `docs/screenshots`. [More about each feature](cow/README.md) · [Test record](cow/RESULTS.md)

## The fvwm3 version

The same look for X11, suited to older computers. It has the Tools menu, launcher, status panel, pager and lock
screen, but no dark mode, message list, background app list or dictation.

### Install on Debian or Ubuntu

```sh
git clone https://github.com/joelbraun/fvwm-config.git ~/git/fvwm-config
cd ~/git/fvwm-config
sudo ./deps.sh --wezterm   # leave out --wezterm to use xterm
./install.sh               # links into ~/.fvwm and ~/.config, or add --copy
```

Existing files are backed up as `<file>.bak-<timestamp>`. Then log into an **FVWM3** session. Tested with fvwm3 1.0.6a on Ubuntu 24.04.
`deps.sh` installs fvwm3, rofi, xterm, python3, NetworkManager, BlueZ, xsecurelock, xss-lock, feh, brightnessctl, pavucontrol, mate-polkit, pulseaudio-utils,
the X11 utilities and the URW fonts.

### fvwm3 layout

| Path | Installed to | Purpose |
|---|---|---|
| `fvwm/config` | `~/.fvwm/config` | the whole fvwm setup |
| `fvwm/octant-bg.svg` | `~/.fvwm/octant-bg.svg` | gradient background |
| `fvwm/scripts/netctl.py` | `~/.fvwm/scripts/` | status panel, system menus, media keys, screen lock |
| `fvwm/icons/` | `~/.fvwm/icons/` | bevelled icons for minimized windows (terminal, browser, editor, folder, documents, default) |
| `wezterm/wezterm.lua` | `~/.config/wezterm/wezterm.lua` | terminal colours for wezterm |
| `x11/Xresources` | `~/.fvwm/Xresources` | the same look for xterm (merged by fvwm at startup) |
| `rofi/config.rasi` | `~/.config/rofi/config.rasi` | launcher settings |
| `rofi/octant.rasi` | `~/.config/rofi/octant.rasi` | launcher theme |

### fvwm3 keys

| Key | Action |
|---|---|
| Super+Space | Search and open apps |
| Super+Tab | Find a window |
| Alt+Tab | Switch windows |
| Super+Left / Super+Right | Fill the left or right half |
| Super+Up / Super+Down | Maximize / restore |
| Ctrl+Alt+arrows | Change page |
| Ctrl+Alt+Return | Terminal |
| Alt+Escape | Desktop menu |
| Alt+F4 / F9 / F10 | Close / minimize / maximize |
| Super+L | Lock (also after 10 idle minutes and before sleep) |
| Volume and brightness keys | Adjust them |

Left-click the desktop for the Desktop menu, middle-click for the window list and right-click for window operations.

### Older hardware

Runs fine on old machines (e.g. a ThinkPad T60, Core 2 Duo, 3 GB): the window manager
stack is ~85 MB and the panel helper uses ~0.2% of one core. Two tips:

- Skip wezterm (`sudo ./deps.sh` without `--wezterm`). It needs OpenGL 3.3, which
  GMA 950 / Radeon X1x00 graphics lack, so it would render on the CPU. Terminals then
  open in xterm, themed the same way.
- If you don't use a screen reader, stop speech-dispatcher from auto-starting:
  `systemctl --user mask --now speech-dispatcher.socket speech-dispatcher.service`

### fvwm3 gotchas this config works around

- Quote xft font names that contain spaces in `Style` / `MenuStyle`, or they get cut off.
- `InfoStore` values survive `Restart` and override the config, so this uses `SetEnv` and functions.
- `!StaysOnBottom` after `StaysOnTop` cancels it.
- `FvwmMFL` sets `FVWMMFL_SOCKET` a moment after it starts, so helpers that need it are launched with `Schedule`.
- FvwmMFL clients must read the greeting before sending, or commands are dropped.
- An open menu grabs input; commands sent via FvwmCommand queue until it closes.
