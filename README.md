# fvwm-config

An IRIX / Indigo Magic (4Dwm) look for **fvwm3**: rose and slate bevelled frames,
bold-oblique Helvetica (Nimbus Sans), the three IRIX title buttons, a Toolchest,
a desk pager, a gradient desktop, and a Super+Space app launcher (rofi).

![The desktop at 1024x768: Toolchest with its Desktop menu open, terminals, a calculator and the pager](docs/screenshot.png)

## Install

```sh
git clone <this repo> ~/git/fvwm-config
~/git/fvwm-config/install.sh          # symlinks into ~/.fvwm and ~/.config/rofi
~/git/fvwm-config/install.sh --copy   # or copy instead of symlinking
```

Existing files are backed up as `<file>.bak-<timestamp>`.

Dependencies (Debian/Ubuntu), before `install.sh`:

```sh
sudo ./deps.sh --wezterm   # everything, including wezterm from its own apt repo
sudo ./deps.sh             # everything except wezterm (terminals fall back to xterm)
```

Tested with fvwm3 1.0.6a (Ubuntu 24.04).

Then log into an **FVWM3** session (or restart fvwm from the desktop menu).

## Layout

| Path | Installed to | Purpose |
|---|---|---|
| `fvwm/config` | `~/.fvwm/config` | the whole fvwm setup |
| `fvwm/irix-bg.svg` | `~/.fvwm/irix-bg.svg` | gradient background |
| `fvwm/scripts/netctl.py` | `~/.fvwm/scripts/` | status panel, system menus, media keys, screen lock |
| `fvwm/icons/` | `~/.fvwm/icons/` | IRIX-style icons for minimized windows (terminal, browser, editor, folder, documents, default) |
| `wezterm/wezterm.lua` | `~/.config/wezterm/wezterm.lua` | IRIX winterm colours for wezterm |
| `x11/Xresources` | `~/.fvwm/Xresources` | the same winterm look for xterm (merged by fvwm at startup) |
| `rofi/config.rasi` | `~/.config/rofi/config.rasi` | launcher settings |
| `rofi/irix.rasi` | `~/.config/rofi/irix.rasi` | launcher theme |

## Keys

| Key | Action |
|---|---|
| Super+Space | search and launch applications |
| Super+Tab | find a window |
| Super+Left / Right | snap to left / right half |
| Super+Up / Down | maximize / restore |
| Ctrl+Alt+Return | terminal |
| Alt+Tab | cycle windows |
| Alt+Escape | desktop menu |
| Alt+F4 / F9 / F10 | close / minimize / maximize |
| Super+L | lock screen (also after 10 idle minutes and before suspend; xsecurelock, styled as a 4Dwm dialog) |
| Volume / brightness keys | adjust volume / backlight |

Mouse: left-click the desktop for the Desktop menu, middle for the window list,
right for window operations. The title bar's left button opens the window menu
(double-click closes).

## Status panel

Above the pager (bottom-right): battery, Wi-Fi, Bluetooth, volume and a clock (click it for a
three-month calendar), updated
by one small background helper that wakes on :00 and :30 and only redraws what changed.
The battery row turns red below 10%; you get alerts at 10% and 5%,
and the machine locks and suspends at 3%. With two batteries (say, main plus UltraBay)
these are percentages of both together, and the Power menu lists each one.
Click a row for its menu. Wi-Fi lists nearby networks to join (new secured networks
prompt for a password via rofi); Bluetooth toggles power and connects paired devices;
Volume has levels, mute and the mixer (scroll on the row to adjust, right-click to
mute); Power shows charge details, brightness, Lock Screen and Suspend. Needs NetworkManager (`nmcli`), BlueZ
(`bluetoothctl`) and python3.

## Older hardware

Runs fine on old machines (e.g. a ThinkPad T60, Core 2 Duo, 3 GB): the window manager
stack is ~85 MB and the panel helper uses ~0.2% of one core. Two tips:

- Skip wezterm (`sudo ./deps.sh` without `--wezterm`). It needs OpenGL 3.3, which
  GMA 950 / Radeon X1x00 graphics lack, so it would render on the CPU. Terminals then
  open in xterm, themed the same way.
- If you don't use a screen reader, stop speech-dispatcher from auto-starting:
  `systemctl --user mask --now speech-dispatcher.socket speech-dispatcher.service`

## fvwm3 gotchas this config works around

- Quote xft font names that contain spaces in `Style` / `MenuStyle`, or they get cut off.
- `InfoStore` values survive `Restart` and override the config, so this uses `SetEnv` and functions.
- `!StaysOnBottom` after `StaysOnTop` cancels it.
- `FvwmMFL` sets `FVWMMFL_SOCKET` a moment after it starts, so helpers that need it are launched with `Schedule`.
- FvwmMFL clients must read the greeting before sending, or commands are dropped.
- An open menu grabs input; commands sent via FvwmCommand queue until it closes.
