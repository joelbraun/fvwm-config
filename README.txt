fvwm-config: IRIX / 4Dwm look for fvwm3
=========================================

fvwm-config/          the repo (working copy + .git)
fvwm-config.bundle    the same repo as a single git bundle (full history)

exFAT can't store Unix permissions, so restore with git rather than copying
the folder (that brings back the executable bits on the scripts):

    git clone /path/to/usb/fvwm-config.bundle ~/git/fvwm-config
    cd ~/git/fvwm-config
    sudo ./deps.sh            # add --wezterm on machines with OpenGL 3.3
    ./install.sh

Then log into an FVWM3 session.
