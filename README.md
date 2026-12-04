# Linux Pinch Shortcut

This script lets you emulate touchpad pinch gestures (zoom in/out) on Linux. It creates a virtual touchpad and feeds it synthetic two-finger touches, so the system treats the result as a real pinch. It's very useful on desktop PCs, which don't have a touch device, when you quickly need to zoom in or out (e.g., in a web browser or image viewer). Requires Wayland.

To find out if your system is running Wayland, run `echo $XDG_SESSION_TYPE`. If it prints `wayland`, then you're good to go.


## Prerequisites

You need `python3` + `evdev`:

```bash
# Ubuntu/Debian
sudo apt-get install python3-evdev

# Arch Linux
sudo pacman -S python-evdev

# Fedora
sudo dnf install python3-evdev
```

## Installation

Run the following one-liner to install the script:

```bash
curl -fsSL https://raw.githubusercontent.com/YOUR_USER/linux-pinch-shortcut/main/install.sh | bash
```
Log out and back in after installation

**Why `sudo` is needed:** The installer loads `uinput`, adds you to the `uinput` group, and writes a udev rule so the script can create a virtual touchpad as your user instead of `root` (which lets user-session apps inject synthetic input), while also setting up a `systemd --user` service.

You can inspect install.sh before running it.

## Usage

Hold Alt and scroll the mouse wheel to zoom using pinch gestures. It will zoom toward the cursor position. Scrolling without Alt keeps the normal wheel behavior.

Note that the pinch gesture is hardcoded to the `Alt` + `Mouse Wheel` combination. You can change the modifier key by editing the script if you want to use a different combination. 

## Notes

- XWayland apps and apps that don't implement pinch ignore it.
- Unlike `Ctrl` + `Mouse Wheel` which adjusts page zoom in browsers, this sends a true pinch gesture—letting you zoom into the viewport or canvas around the cursor without resizing the rest of the page.

## Uninstall

Run the following command to uninstall the script:

```bash
curl -fsSL https://raw.githubusercontent.com/YOUR_USER/linux-pinch-shortcut/main/uninstall.sh | bash
```

**What it removes:** The uninstaller stops and disables the `systemd --user` service, deletes the service file and script, and removes the udev rule with `sudo`.

**Note that it leaves your uinput group membership intact.** You can remove it with `sudo gpasswd -d $USER uinput` if you don't use other input remapping tools that require it.