#!/usr/bin/env bash
set -euo pipefail

readonly APP_NAME="homelab-monitor"

if [[ "${EUID}" -ne 0 ]]; then
  echo "Run this script with sudo or as root." >&2
  exit 1
fi

systemctl disable --now "${APP_NAME}" 2>/dev/null || true
rm -f "/etc/systemd/system/${APP_NAME}.service"
systemctl daemon-reload
echo "Removed the systemd service. Application, data and configuration files were kept."

