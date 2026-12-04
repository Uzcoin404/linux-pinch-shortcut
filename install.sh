#!/usr/bin/env bash
set -euo pipefail

REPO_RAW_URL="${REPO_URL:-https://raw.githubusercontent.com/Uzcoin404/linux-pinch-shortcut/main}"
BIN_DIR="${HOME}/.local/bin"
SCRIPT_PATH="${BIN_DIR}/pinch-shortcut.py"
SYSTEMD_DIR="${HOME}/.config/systemd/user"
SERVICE_PATH="${SYSTEMD_DIR}/pinch-shortcut.service"
UDEV_RULE_PATH="/etc/udev/rules.d/99-pinch-shortcut-uinput.rules"
UDEV_RULE_CONTENT='KERNEL=="uinput", MODE="0660", GROUP="uinput", TAG+="uaccess"'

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

info "Configuring /dev/uinput access..."
sudo modprobe uinput 2>/dev/null || true

if ! getent group uinput >/dev/null 2>&1; then
  sudo groupadd --system uinput
fi

GROUP_ADDED=0
if ! id -nG "${USER}" | grep -qw "uinput"; then
  sudo usermod -aG uinput "${USER}"
  GROUP_ADDED=1
fi

CURRENT_RULE=""
if [[ -f "${UDEV_RULE_PATH}" ]]; then
  CURRENT_RULE="$(<"${UDEV_RULE_PATH}")"
fi

if [[ "${CURRENT_RULE}" != "${UDEV_RULE_CONTENT}" ]]; then
  printf '%s\n' "${UDEV_RULE_CONTENT}" | sudo tee "${UDEV_RULE_PATH}" >/dev/null
  sudo udevadm control --reload-rules
  sudo udevadm trigger /dev/uinput 2>/dev/null || true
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

if [[ "${GROUP_ADDED}" -eq 0 ]] && [[ -w /dev/uinput ]]; then
  systemctl --user restart pinch-shortcut.service
  info "Service started. Hold Alt and scroll the mouse wheel to pinch-zoom."
else
  info "Installation complete."
  warn "Log out and log back in (or reboot) so your session picks up the uinput group and starts the service cleanly."
fi