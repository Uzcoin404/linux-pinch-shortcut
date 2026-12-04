#!/usr/bin/env bash
set -euo pipefail

SCRIPT_PATH="${HOME}/.local/bin/pinch-shortcut.py"
SERVICE_NAME="pinch-shortcut.service"
SERVICE_PATH="${HOME}/.config/systemd/user/${SERVICE_NAME}"
UDEV_RULE_PATH="/etc/udev/rules.d/99-pinch-shortcut-input.rules"
MODULES_LOAD_PATH="/etc/modules-load.d/pinch-shortcut.conf"

info()  { printf "\033[1;34m==>\033[0m %s\n" "$*"; }
warn()  { printf "\033[1;33m[warn]\033[0m %s\n" "$*"; }
error() { printf "\033[1;31m[error]\033[0m %s\n" "$*" >&2; exit 1; }

if [[ "${EUID}" -eq 0 ]]; then
  error "Run as your normal user, not root (sudo will be prompted when removing the udev rule)."
fi

info "Stopping and disabling systemd user service..."
if systemctl --user show-environment >/dev/null 2>&1; then
  systemctl --user stop "${SERVICE_NAME}" 2>/dev/null || true
  systemctl --user disable "${SERVICE_NAME}" 2>/dev/null || true
  rm -f "${SERVICE_PATH}"
  systemctl --user daemon-reload 2>/dev/null || true
  systemctl --user reset-failed "${SERVICE_NAME}" 2>/dev/null || true
else
  warn "No active systemd --user session detected; removing unit file directly."
  rm -f "${SERVICE_PATH}"
fi

info "Removing script..."
rm -f "${SCRIPT_PATH}"

if [[ -f "${UDEV_RULE_PATH}" ]]; then
  info "Removing udev rule..."
  sudo rm -f "${UDEV_RULE_PATH}"
  sudo udevadm control --reload-rules
  sudo udevadm trigger --subsystem-match=input
  sudo udevadm trigger --sysname-match=uinput
fi

if [[ -f "${MODULES_LOAD_PATH}" ]]; then
  info "Removing boot-time uinput configuration..."
  sudo rm -f "${MODULES_LOAD_PATH}"
fi

info "Uninstall complete."