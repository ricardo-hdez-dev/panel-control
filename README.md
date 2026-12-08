<div align="center">

# Panel Control

**A fast, Android-style quick settings panel for XFCE / X11, built with Python and GTK 3.**

[Español](README.es.md) · English

![Python](https://img.shields.io/badge/Python-3-3776AB?logo=python&logoColor=white)
![GTK](https://img.shields.io/badge/GTK-3-7FE719?logo=gtk&logoColor=white)
![Platform](https://img.shields.io/badge/platform-Linux%20%2F%20X11-FCC624?logo=linux&logoColor=black)
![License](https://img.shields.io/badge/license-MIT-F963A2)

<img src="docs/screenshot.png" alt="Panel Control screenshot" width="380">

</div>

## Features

- **Wi-Fi**: toggle the radio, see the current network, scan and connect (with password prompt) through NetworkManager.
- **Bluetooth**: power on/off and show the connected device.
- **Volume**: slider and mute, kept in sync live with `pactl subscribe` (changes made elsewhere show up instantly). **EasyEffects-aware**: when its virtual sink is the default, the panel controls the real output device, so volume keeps working.
- **Brightness**: laptop backlight control through `systemd-logind`, so no root or udev rules are needed.
- **Now playing**: album art, track info, seek bar and playback controls for any MPRIS player (Spotify, browsers, VLC…).
- **Instant toggle**: a single-instance `Gtk.Application`. `toggle.sh` activates it over D-Bus in ~10 ms instead of starting a new Python process (~300 ms).
- **Smooth animation**: unfolds downward and folds up at 60 fps with `Gtk.Revealer`, so blur and shadows from the compositor follow the real window size.
- **Smart positioning**: opens under the pointer's monitor, aligned with the top bar, and closes when it loses focus or with `Esc`.
- **Non-blocking**: every system command runs off the UI thread, so the panel never freezes.

## Requirements

Arch Linux / CachyOS (package names may differ on other distros):

```bash
sudo pacman -S python python-gobject python-dbus gtk3 networkmanager bluez-utils libpulse
```

An X11 session (tested on XFCE 4.20) and a compositor such as `picom` are recommended for transparency and blur.

## Installation

```bash
git clone https://github.com/ricardo-hdez-dev/panel-control.git
cd panel-control
./install.sh
```

This creates an application menu entry and an autostart entry that keeps the panel ready in the background.

## Usage

| Command | Action |
|---|---|
| `./toggle.sh` | Open / close the panel (bind it to a key or a bar button) |
| `./run.py` | Run in the foreground |
| `./run.py --background` | Start hidden (used at login) |

**Polybar** example:

```ini
[module/control]
type = custom/text
format = 󱕂
click-left = /path/to/panel-control/toggle.sh &
```

## Project structure

```
panel_control/
├── app.py        # Gtk.Application, window, positioning and animation
├── services.py   # Wi-Fi, Bluetooth, audio, brightness and MPRIS backends
├── widgets.py    # Tiles, sliders, media card and network popover
└── style.css     # Theme ("Neón" palette)
```

## License

[MIT](LICENSE)
