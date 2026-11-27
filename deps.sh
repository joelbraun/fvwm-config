#!/bin/sh
# Install everything this setup uses on Debian/Ubuntu (run with sudo or as root).
#   sudo ./deps.sh              core packages
#   sudo ./deps.sh --wezterm    also add WezTerm's apt repo and install wezterm
set -e
[ "$(id -u)" = 0 ] || { echo "run as root: sudo $0 $*"; exit 1; }

apt-get update
apt-get install -y \
    fvwm3 fonts-urw-base35 x11-xserver-utils x11-utils xterm \
    rofi python3 network-manager bluez pulseaudio-utils brightnessctl \
    xsecurelock xss-lock feh mate-polkit pavucontrol

if [ "$1" = "--wezterm" ]; then
    apt-get install -y curl gpg
    curl -fsSL https://apt.fury.io/wez/gpg.key | gpg --yes --dearmor -o /usr/share/keyrings/wezterm-fury.gpg
    chmod 644 /usr/share/keyrings/wezterm-fury.gpg
    echo 'deb [signed-by=/usr/share/keyrings/wezterm-fury.gpg] https://apt.fury.io/wez/ * *' \
        > /etc/apt/sources.list.d/wezterm.list
    apt-get update
    apt-get install -y wezterm
fi
echo "Dependencies installed. Now run ./install.sh as your normal user."
