#!/usr/bin/env bash
set -euo pipefail

readonly APP_NAME="homelab-monitor"
readonly INSTALL_DIR="/opt/${APP_NAME}"
readonly CONFIG_DIR="/etc/${APP_NAME}"
readonly DATA_DIR="/var/lib/${APP_NAME}"

if [[ "${EUID}" -ne 0 ]]; then
  echo "Run this installer with sudo or as root." >&2
  exit 1
fi

if ! command -v uv >/dev/null 2>&1; then
  echo "uv is required. Install it first: https://docs.astral.sh/uv/" >&2
  exit 1
fi

source_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
install -d -m 0755 "${INSTALL_DIR}" "${CONFIG_DIR}" "${DATA_DIR}"
cp -a "${source_dir}/homelab_monitor" "${source_dir}/pyproject.toml" "${source_dir}/README.md" "${INSTALL_DIR}/"
uv sync --project "${INSTALL_DIR}" --no-dev

if ! id -u "${APP_NAME}" >/dev/null 2>&1; then
  useradd --system --home-dir "${DATA_DIR}" --shell /usr/sbin/nologin "${APP_NAME}"
fi
chown -R "${APP_NAME}:${APP_NAME}" "${DATA_DIR}"

if [[ ! -f "${CONFIG_DIR}/config.yaml" ]]; then
  install -m 0640 "${source_dir}/config.example.yaml" "${CONFIG_DIR}/config.yaml"
  chown root:"${APP_NAME}" "${CONFIG_DIR}/config.yaml"
fi

install -m 0644 "${source_dir}/deploy/${APP_NAME}.service" "/etc/systemd/system/${APP_NAME}.service"
systemctl daemon-reload
systemctl enable --now "${APP_NAME}"
echo "HomeLab Monitor is running. Check: systemctl status ${APP_NAME}"
