#!/usr/bin/env bash
set -euo pipefail

SCRIPT_PATH="${HOME}/.local/bin/pinch-shortcut.py"
SERVICE_NAME="pinch-shortcut.service"
SERVICE_PATH="${HOME}/.config/systemd/user/${SERVICE_NAME}"
UDEV_RULE_PATH="/etc/udev/rules.d/99-pinch-shortcut-uinput.rules"

info() { printf "\033[1;34m==>\033[0m %s\n" "$*"; }
warn() { printf "\033[1;33m[warn]\033[0m %s\n" "$*"; }

if [[ "${EUID}" -eq 0 ]]; then
  warn "Running as root; user-level ~/.local and ~/.config paths will target /root unless run as your normal user."
fi

info "Stopping and disabling systemd user service..."
if systemctl --user is-active --quiet "${SERVICE_NAME}" 2>/dev/null; then
  systemctl --user stop "${SERVICE_NAME}"
fi
if systemctl --user is-enabled --quiet "${SERVICE_NAME}" 2>/dev/null; then
  systemctl --user disable "${SERVICE_NAME}"
fi
rm -f "${SERVICE_PATH}"
systemctl --user daemon-reload 2>/dev/null || true

info "Removing script..."
rm -f "${SCRIPT_PATH}"

if [[ -f "${UDEV_RULE_PATH}" ]]; then
  info "Removing udev rule..."
  sudo rm -f "${UDEV_RULE_PATH}"
  sudo udevadm control --reload-rules
  sudo udevadm trigger /dev/uinput 2>/dev/null || true
fi

info "Uninstall complete."