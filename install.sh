#!/usr/bin/env bash
set -euo pipefail

INSTALL_DIR="/opt/rowanberry"
SERVICE_NAME="rowanberry-lcd.service"
SERVICE_DST="/etc/systemd/system/${SERVICE_NAME}"

if [[ "${EUID}" -ne 0 ]]; then
  echo "Please run as root: sudo ./install.sh"
  exit 1
fi

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
if [[ ! -d "${SCRIPT_DIR}/app" ]]; then
  echo "Error: Could not find 'app/' directory alongside install.sh."
  echo "Clone the repository first, then run: sudo ./install.sh"
  exit 1
fi

echo "==> [1/5] Installing required apt packages..."
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
apt-get install -y -qq \
  i2c-tools \
  gpiod \
  python3-smbus \
  python3-gpiozero \
  python3-lgpio \
  tpm2-tools

echo "==> [2/5] Enabling I2C, SPI, LetsTrust TPM overlay, and freeing GPIO14/15..."
# Enable I2C hardware + i2c-dev kernel module
if command -v raspi-config >/dev/null 2>&1; then
  raspi-config nonint do_i2c 0 || true
  raspi-config nonint do_spi 0 || true
fi
modprobe i2c-dev || true

# Ensure TPM overlay is configured in config.txt
CONFIG_TXT="/boot/firmware/config.txt"
[[ -f "${CONFIG_TXT}" ]] || CONFIG_TXT="/boot/config.txt"

NEEDS_REBOOT=0
if [[ -f "${CONFIG_TXT}" ]]; then
  if ! grep -Eq '^\s*dtparam=i2c_arm=on' "${CONFIG_TXT}"; then
    echo "dtparam=i2c_arm=on" >> "${CONFIG_TXT}"
    NEEDS_REBOOT=1
  fi
  if ! grep -Eq '^\s*dtparam=spi=on' "${CONFIG_TXT}"; then
    echo "dtparam=spi=on" >> "${CONFIG_TXT}"
    NEEDS_REBOOT=1
  fi
  if ! grep -Eq '^\s*dtoverlay=tpm-slb9670' "${CONFIG_TXT}"; then
    printf '\n# Enable LetsTrust TPM (Infineon OPTIGA SLB 9670)\ndtoverlay=tpm-slb9670\n' >> "${CONFIG_TXT}"
    NEEDS_REBOOT=1
  fi
fi

# Keep UART0 serial console disabled so GPIO14/GPIO15 stay free for buttons
systemctl mask serial-getty@ttyAMA0.service >/dev/null 2>&1 || true

echo "==> [3/5] Installing application files to ${INSTALL_DIR}..."
mkdir -p "${INSTALL_DIR}"
cp -f "${SCRIPT_DIR}/app/"*.py "${INSTALL_DIR}/"
chmod +x "${INSTALL_DIR}/rowanberry_ui.py"

echo "==> [4/5] Installing and enabling ${SERVICE_NAME}..."
cp -f "${SCRIPT_DIR}/systemd/${SERVICE_NAME}" "${SERVICE_DST}"
systemctl daemon-reload
systemctl enable "${SERVICE_NAME}"

echo "==> [5/5] Starting ${SERVICE_NAME}..."
if [[ -e /dev/i2c-1 ]]; then
  systemctl restart "${SERVICE_NAME}"
  sleep 1
  systemctl --no-pager --lines=5 status "${SERVICE_NAME}" || true
else
  echo "Note: /dev/i2c-1 is not active yet — reboot to load I2C/TPM overlays."
  NEEDS_REBOOT=1
fi

echo ""
echo "Installation complete!"
if [[ "${NEEDS_REBOOT}" -eq 1 ]]; then
  echo "A reboot is required to activate new boot/config.txt overlays: sudo reboot"
fi
