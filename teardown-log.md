# RowanBerry: Teardown & Reverse-Engineering Log

A chronological record of inspecting the Rowan SmartMiner hardware and stock SD card image. *(Note: Any device-specific secrets, Wi-Fi PSKs, API keys, or serial numbers discovered during inspection are intentionally omitted from this public log.)*

---

## 2026-12-12: Initial Hardware Inventory & `bootfs` Inspection

### 1. External & Internal Visual Inspection
- **Enclosure & SD Card Access:** The microSD card slot is accessible from the outside of the DIN enclosure by peeling off the silver *"authentic"* sticker (printed with a serial number) on the side of the case. Full disassembly is not required just to swap or back up the SD card.
- **Compute:** Raspberry Pi with USB-C power port (Pi 4 or Pi 5; exact model revision still to be confirmed).
- **Display:** `Waveshare LCD1602 I2C` module (16×2 character LCD, native I2C AiP31068 controller).
- **Front-panel Controls:** Two tactile push buttons labeled **Next** and **Previous**, connected to Raspberry Pi GPIO pins. Case text notes: *"hold either buttons to [select]"*.
- **RS485 Interface:** Internally connected `Waveshare USB TO RS485` module (USB-to-RS485 converter).
- **Hardware Security Module:** Small 2×5 GPIO plug-in board silkscreened `Letstrust.de` and `pi3g.com`, identified as the **LetsTrust TPM** (Infineon OPTIGA™ TPM 2.0).
- **Power Supply:** Internal **Mean Well IRM-30-5ST** (`5 V DC / 6 A / 30 W`, `85–305 V AC` screw-terminal encapsulated PSU, Class II / OVC III). Plenty of headroom for the Pi and peripherals.

### 2. SD Card Partition Layout
Pulled the internal microSD card and connected it via a USB-SD card reader (`\\.\PHYSICALDRIVE1`, MBR, 16 GB):
- **Partition 1 (`bootfs`):** `512 MB` FAT32 (`XINT13`)
- **Partition 2 (`rootfs`):** `~3.01 GB` `ext4` (`PARTUUID=7788c428-02`), notably not expanded to the full 16 GB card capacity.

> **Observation:** `issue.txt` and `cmdline.txt.orig` on `bootfs` returned unreadable/corrupted file handles on Windows, likely due to an unclean power-off. The SD card is being treated strictly **read-only** during inspection.

### 3. `bootfs` Configuration Findings
- **Base OS:** Raspberry Pi OS Bookworm 64-bit (`arm_64bit=1`, Dec 2023 image timestamps, `/boot/firmware` layout).
- **`cmdline.txt`:**
  ```text
  console=tty1 root=PARTUUID=7788c428-02 rootfstype=ext4 fsck.repair=yes rootwait quiet
  ```
- **`config.txt` diff vs. `config.txt.orig`:** Only three additions/changes were made over stock Raspberry Pi OS:
  ```ini
  dtparam=i2c_arm=on
  dtparam=spi=on

  [all]
  # Enable LetsTrust TPM
  dtoverlay=tpm-slb9670
  ```
  This confirms the TPM IC is the **Infineon SLB 9670** using the standard mainline `tpm-slb9670` SPI overlay.

### 4. Physical GPIO Wiring Trace
Traced all connections on the 40-pin Raspberry Pi header (Pins 27–40 are completely unused):
- **Power (Mean Well IRM-30-5ST → GPIO):** Red `PSU+` → Pin 4 (`5V`), Black `PSU-` → Pin 6 (`GND`).
- **Waveshare LCD1602 I2C (3.3 V):** Green → Pin 1 (`3.3V`), Yellow → Pin 3 (`GPIO2 / SDA`), Blue → Pin 5 (`GPIO3 / SCL`), Purple → Pin 9 (`GND`).
- **Button Daughterboard (Active-Low):** White → Pin 8 (`GPIO14`), Grey → Pin 10 (`GPIO15`), Black → Pin 14 (`GND`). *(Note: UART0 serial console must stay disabled so `GPIO14`/`GPIO15` remain free as GPIOs.)*
- **LetsTrust TPM 2.0:** 2×5 header on Pins 17–26 (`SPI0` / `CE1`).

### 5. `rootfs` Inspection (Mounted Read-Only via WSL2)
Imaged the stock 16 GB microSD card with **ImageUSB** (`smartminer.bin`). Confirmed the 512-byte PassMark `imageUSB` UTF-16LE header at offset `0x00`, so Partition 2 (`rootfs`) starts at byte offset `541065216 + 512 = 541065728` and mounts cleanly read-only in WSL2 with:
```bash
sudo mount -o ro,noload,loop,offset=541065728 /mnt/c/<path>/smartminer.bin /mnt/rowan-root
```

Key findings from the stock **Debian 12 (Bookworm) 64-bit** filesystem:
- **Software Architecture:**
  - **Telemetry Engine (`emonhub.service` → `/opt/emonhub`):** Open-source OpenEnergyMonitor **emonHub** using `EmonHubMinimalModbusInterfacer`.
    - Serial device: **`/dev/ttyUSB0`** at **`9600` baud** (confirms FTDI USB-serial chipset rather than CH343G, which enumerates as `/dev/ttyACM*`).
    - Target meter: **Eastron SDM230** single-phase Modbus RTU generation meter (`address = 1`, `read_interval = 5 s`, 12 registers: `0, 6, 12, 70, 72, 74, 84, 88, 92, 258, 342, 384` covering voltage, current, power, frequency, import/export/total energy, and power/current demand).
    - Upstream push: `EmonHubEmoncmsHTTPInterfacer` posting bulk JSON every `60 s` to an internal WireGuard (`wg0`) endpoint.
  - **UI & Provisioning Daemon (`smartminer.service` → `/opt/smartminer/smartminer.py`):** Python 3 service obfuscated with **PyArmor 8.4.4 Pro** (including `smui/controls.py` and `smui/lcddriverwaveshare.py`).
    - Plain-text config (`/opt/smartminer/sm.cfg`) reveals UI behavior: `16`-char width, `120 s` backlight timeout, `2 s` idle refresh rate, and **`0.7 s` button hold threshold** (`hold_time = 0.7`) for the *"hold either button to [select]"* action.
    - Included a captive-portal Wi-Fi setup mode (`hostapd` AP `RowanSmartMiner` at `192.168.97.1/24` + web UI on port `8080`).
  - **SD Card Longevity:** Uses **`log2ram`** (`log2ram.service`) to keep `/var/log` in RAM and minimize microSD write wear.
  - **UART0 Masked:** `/etc/systemd/system/serial-getty@ttyAMA0.service -> /dev/null`, which explicitly disables serial console so `GPIO14`/`GPIO15` remain free for the front-panel buttons.
  - **Kernel Modules:** `i2c-dev` loaded via `/etc/modules`.
  - **Installed Python Hardware Stack:** `python3-smbus`, `python3-smbus2`, `python3-gpiozero`, `python3-lgpio`, `python3-libgpiod`, `python3-pymodbus`, `python3-serial`, `i2c-tools`.
  - **WireGuard & TPM:** WireGuard keys were generated directly via `wg genkey` (`generate-vpn-files.sh`), and `tpm2-tools` was not installed via `apt`, meaning the LetsTrust SLB 9670 TPM is completely free to repurpose on a fresh OS.

### 6. Live Hardware Verification (Fresh Raspberry Pi OS Lite 64-bit)
- **SBC Confirmed:** `Raspberry Pi 4 Model B Rev 1.5` (**4 GB RAM**).
- **Waveshare LCD1602 I2C Confirmed:** `i2cdetect -y 1` shows **only `0x3E`** (monochrome AiP31068 variant, no separate RGB/backlight I2C controller). Successfully wrote test text over `smbus` (`0x80` command / `0x40` data bytes).
- **LetsTrust TPM 2.0 Confirmed:** `/dev/tpm0` and `/dev/tpmrm0` both enumerate cleanly via `dtoverlay=tpm-slb9670`.
- **USB-RS485 Confirmed:** `0403:6001 Future Technology Devices International, Ltd FT232 Serial (UART) IC` (FTDI FT232R), exposed as `/dev/serial/by-id/usb-FTDI_FT232R_USB_UART_<serial>-if00-port0 -> ../../ttyUSB0`.
- **Gotchas caught for `HOWTO.md`:**
  - `dtparam=i2c_arm=on` alone isn't enough for `/dev/i2c-1`: the `i2c-dev` kernel module must also be loaded (`sudo modprobe i2c-dev` / `sudo raspi-config nonint do_i2c 0`).
  - Newer Raspberry Pi OS ships **`libgpiod v2`** (`v2.2.1`), where `gpiomon` requires `-c gpiochip0` instead of a positional chip argument (`gpiomon -c gpiochip0 --bias=pull-up 14 15`).
- **Front-Panel Buttons Confirmed (`gpiomon -c gpiochip0 --bias=pull-up 14 15`):** Active-low (falling edge on press, rising edge on release):
  - **`GPIO15`** (Pin 10, Grey) = **Next**
  - **`GPIO14`** (Pin 8, White) = **Previous**
  - **Pin 14** (Black) = Common `GND`
- **Hardware Reverse-Engineering Complete:** Every subsystem on the Rowan SmartMiner is now verified working on a clean Raspberry Pi OS Lite (64-bit) image.
