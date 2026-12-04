#!/usr/bin/env bash
set -euo pipefail

REPO_RAW_URL="${REPO_URL:-https://raw.githubusercontent.com/Uzcoin404/linux-pinch-shortcut/main}"
BIN_DIR="${HOME}/.local/bin"
SCRIPT_PATH="${BIN_DIR}/pinch-shortcut.py"
SYSTEMD_DIR="${HOME}/.config/systemd/user"
SERVICE_PATH="${SYSTEMD_DIR}/pinch-shortcut.service"
UDEV_RULE_PATH="/etc/udev/rules.d/70-pinch-shortcut-input.rules"
MODULES_LOAD_PATH="/etc/modules-load.d/pinch-shortcut.conf"
MODULES_LOAD_CONTENT="uinput"
UDEV_RULE_CONTENT='SUBSYSTEM=="input", KERNEL=="event*", ENV{ID_INPUT_MOUSE}=="1", TAG+="uaccess"
SUBSYSTEM=="input", KERNEL=="event*", ENV{ID_INPUT_KEYBOARD}=="1", TAG+="uaccess"
KERNEL=="uinput", TAG+="uaccess"'

info()  { printf "\033[1;34m==>\033[0m %s\n" "$*"; }
warn()  { printf "\033[1;33m[warn]\033[0m %s\n" "$*"; }
error() { printf "\033[1;31m[error]\033[0m %s\n" "$*" >&2; exit 1; }

if [[ "${EUID}" -eq 0 ]]; then
  error "Run as your normal user, not root (sudo is used where needed)."
fi

if [[ "${XDG_SESSION_TYPE:-}" != "wayland" ]]; then
  warn "XDG_SESSION_TYPE is '${XDG_SESSION_TYPE:-unset}'. This script is intended for Wayland sessions."
fi

if ! python3 -c "import evdev" 2>/dev/null; then
  error "Python 'evdev' module is not available. Install python3 and evdev first, then re-run."
fi

info "Configuring uinput to load at boot..."
CURRENT_MODULES_LOAD=""
if [[ -f "${MODULES_LOAD_PATH}" ]]; then
  CURRENT_MODULES_LOAD="$(<"${MODULES_LOAD_PATH}")"
fi

if [[ "${CURRENT_MODULES_LOAD}" != "${MODULES_LOAD_CONTENT}" ]]; then
  printf '%s\n' "${MODULES_LOAD_CONTENT}" | sudo tee "${MODULES_LOAD_PATH}" >/dev/null
fi

sudo modprobe uinput

info "Configuring input device access..."

CURRENT_RULE=""
if [[ -f "${UDEV_RULE_PATH}" ]]; then
  CURRENT_RULE="$(<"${UDEV_RULE_PATH}")"
fi

UDEV_RULES_CHANGED=0
if [[ "${CURRENT_RULE}" != "${UDEV_RULE_CONTENT}" ]]; then
  printf '%s\n' "${UDEV_RULE_CONTENT}" | sudo tee "${UDEV_RULE_PATH}" >/dev/null
  UDEV_RULES_CHANGED=1
fi

if [[ "${UDEV_RULES_CHANGED}" -eq 1 ]]; then
  sudo udevadm control --reload-rules
  sudo udevadm trigger --subsystem-match=input
  sudo udevadm trigger --sysname-match=uinput
fi

info "Downloading script..."
mkdir -p "${BIN_DIR}"
curl -fsSL "${REPO_RAW_URL}/pinch-shortcut.py" -o "${SCRIPT_PATH}"
chmod +x "${SCRIPT_PATH}"

info "Configuring systemd user service..."
mkdir -p "${SYSTEMD_DIR}"
cat > "${SERVICE_PATH}" <<EOF
[Unit]
Description=Alt + Mouse Wheel synthetic pinch gesture daemon
After=graphical-session.target

[Service]
Type=simple
ExecStart=/usr/bin/env python3 "${SCRIPT_PATH}"
Restart=on-failure
RestartSec=2

[Install]
WantedBy=default.target
EOF

systemctl --user daemon-reload
systemctl --user enable pinch-shortcut.service

if [[ -w /dev/uinput ]]; then
  systemctl --user restart pinch-shortcut.service
  info "Service started. Hold Alt and scroll the mouse wheel to pinch-zoom."
else
  info "Installation complete."
  warn "Log out and back in (or reboot) so udev can grant this session access to input devices and /dev/uinput, then start the service."
fi