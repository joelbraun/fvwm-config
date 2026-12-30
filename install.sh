#!/bin/sh
# Install the Octant Desktop for fvwm3 into $HOME.
#   ./install.sh          symlink files from this repo (edits stay in git)
#   ./install.sh --copy   copy files instead
# Anything already there is backed up as <file>.bak-<timestamp>.
set -e
repo=$(cd "$(dirname "$0")" && pwd)
mode=link; [ "$1" = "--copy" ] && mode=copy
ts=$(date +%Y%m%d-%H%M%S)

place() {  # repo-relative-src dest
    src="$repo/$1"; dest="$2"
    mkdir -p "$(dirname "$dest")"
    if [ -L "$dest" ] && [ "$(readlink "$dest")" = "$src" ]; then
        echo "ok        $dest"; return
    fi
    if [ -e "$dest" ] || [ -L "$dest" ]; then
        mv "$dest" "$dest.bak-$ts"; echo "backed up $dest -> $dest.bak-$ts"
    fi
    if [ $mode = link ]; then ln -s "$src" "$dest"; else cp -R "$src" "$dest"; fi
    echo "$mode      $dest"
}

place fvwm/config      "$HOME/.fvwm/config"
place fvwm/octant-bg.svg "$HOME/.fvwm/octant-bg.svg"
place fvwm/scripts     "$HOME/.fvwm/scripts"
place fvwm/icons       "$HOME/.fvwm/icons"
place x11/Xresources    "$HOME/.fvwm/Xresources"
place wezterm/wezterm.lua "$HOME/.config/wezterm/wezterm.lua"
place rofi/config.rasi "$HOME/.config/rofi/config.rasi"
place rofi/octant.rasi   "$HOME/.config/rofi/octant.rasi"

missing=""
for c in fvwm3 rofi xsetroot fvwm-root python3 nmcli bluetoothctl pactl brightnessctl xsecurelock xss-lock feh xmessage; do command -v $c >/dev/null || missing="$missing $c"; done
fc-list 2>/dev/null | grep -q "Nimbus Sans" || missing="$missing fonts-urw-base35"
[ -n "$missing" ] && printf "\nmissing:%s\n  run: sudo ./deps.sh --wezterm\n" "$missing"
command -v wezterm >/dev/null || echo "note: wezterm not found; terminals fall back to xterm (https://wezterm.org)"
echo "Done. Restart fvwm (desktop menu -> Restart Desktop) or log into an FVWM3 session."
