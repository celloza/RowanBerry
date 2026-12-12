# RowanBerry — Hardware Reference

This document tracks the physical hardware, interfaces, pinouts, and software/driver requirements for the repurposed **Rowan SmartMiner** DIN-rail unit.

> **Status:** 100% verified on live hardware (fresh Raspberry Pi OS Lite 64-bit).

---

## 1. Core Platform & Enclosure

| Attribute | Value |
| :--- | :--- |
| **Form Factor** | DIN-rail mounted enclosure |
| **SBC** | **Raspberry Pi 4 Model B Rev 1.5 — 4 GB RAM** (64-bit ARM, USB-C power port) |
| **Storage** | 16 GB microSD (`MBR` · Partition 1: `512 MB` FAT32 `bootfs`, Partition 2: `~3.01 GB` `ext4` `rootfs`, `PARTUUID=7788c428-02`). Accessible externally by peeling the silver *"authentic"* serial sticker on the side of the DIN enclosure. |
| **Original OS** | Raspberry Pi OS Bookworm 64-bit (Dec 2023 image; `/boot/firmware` layout) |
| **Power Supply** | **Mean Well IRM-30-5ST** (`5 V DC / 6 A / 30 W` encapsulated AC-DC, screw-terminal style, `85–305 V AC` input) |
| **Networking** | *TBD (Ethernet / Wi-Fi)* |

### Confirmed `config.txt` Modifications (vs. Stock Bookworm `config.txt.orig`)

Rowan made only three changes to stock Raspberry Pi OS `config.txt`:

```ini
dtparam=i2c_arm=on
dtparam=spi=on

[all]
# Enable LetsTrust TPM
dtoverlay=tpm-slb9670
```

---

## 2. Subsystems & Peripherals

### 2.1 Waveshare LCD1602 I2C Module

- **Type:** 16×2 character LCD with native I2C interface.
- **Controller:** **AiP31068** (or AiP31068L).
  - *Important:* Unlike common PCF8574 I2C backpack LCDs (`0x27` / `0x3F`), the AiP31068 speaks native I2C and is **not** compatible with standard PCF8574 libraries.
- **I2C Addressing (Verified via `i2cdetect -y 1`):**
  - **LCD Controller:** **`0x3E`** (7-bit) / `0x7C` (8-bit write) — fixed address.
  - **Backlight / RGB Driver:** **None** — only `0x3E` appears on I2C1, confirming this is the monochrome Waveshare LCD1602 I2C variant (backlight is hardwired on, no separate PCA9633/SN3193 RGB controller).
- **Protocol Notes:**
  - Control byte `0x80` precedes a command byte.
  - Control byte `0x40` precedes character data bytes.
- **Wiring (Confirmed):** Powered from **3.3 V** on the GPIO header:
  - **Green** → Pin 1 (`3.3V` / `VCC`)
  - **Yellow** → Pin 3 (`GPIO2` / `I2C1 SDA`)
  - **Blue** → Pin 5 (`GPIO3` / `I2C1 SCL`)
  - **Purple** → Pin 9 (`GND`)

### 2.2 Front-Panel Push Buttons

- **Layout:** Two physical buttons mounted on a small front-panel daughterboard:
  - **Previous**
  - **Next**
- **Case Legend:** *"hold either buttons to [select]"* — confirmed in `/opt/smartminer/sm.cfg`: short-press cycles pages, and holding either button for **`0.7 s`** (`hold_time = 0.7`) triggers select/confirm.
- **Wiring (Verified live via `gpiomon`):** 3-wire connection to the GPIO header (**active-low** to common `GND`, use internal `PUD_UP` — falling edge on press, rising edge on release):
  - **White** → Pin 8 (`GPIO14`) — **Previous**
  - **Grey** → Pin 10 (`GPIO15`) — **Next**
  - **Black** → Pin 14 (`GND`) — Common ground
- **Important UART Note:** `GPIO14` (`TXD`) and `GPIO15` (`RXD`) are the Raspberry Pi's default UART0 pins. The stock image masks `serial-getty@ttyAMA0.service` (`-> /dev/null`) and keeps `console=tty1` only in `cmdline.txt` (no `enable_uart=1`) so they remain free as regular GPIOs.

### 2.3 Waveshare USB TO RS485 (Internal)

- **Markings:** `Waveshare USB TO RS485`
- **Connection:** Internally wired to one of the Raspberry Pi's USB ports; RS485 terminals (`A+`, `B-`, `GND`) routed out for fieldbus/meter connection.
- **Chipset:** **FTDI FT232R (`0403:6001` — `Future Technology Devices International, Ltd FT232 Serial (UART) IC`)** — confirmed via `lsusb`.
- **Linux Device Path (Verified):** `/dev/ttyUSB0` via `/dev/serial/by-id/usb-FTDI_FT232R_USB_UART_<serial>-if00-port0` (bind via `/dev/serial/by-id/...` for stability across reboots).
- **Hardware Features:**
  - Automatic hardware TX/RX direction control (zero-delay transceiver — no RTS toggling required in software).
  - TVS / ESD surge protection and onboard `PWR`, `TXD`, `RXD` status LEDs.
  - Optional galvanic power/signal isolation depending on the specific Waveshare SKU.
- **Original Role:** Polling an **Eastron SDM230** single-phase Modbus RTU generation meter (`9600` baud, Modbus address `1`, `5 s` interval) via OpenEnergyMonitor `emonhub` (`EmonHubMinimalModbusInterfacer`).

### 2.4 LetsTrust TPM Module (`Letstrust.de` / `pi3g.com`)

- **Markings:** `Letstrust.de`, `pi3g.com`
- **Function:** Hardware Trusted Platform Module (**TPM 2.0**) plug-in board for Raspberry Pi, manufactured by **pi3g**.
- **Chip:** Infineon **OPTIGA™ TPM SLB 9670** *(confirmed via `dtoverlay=tpm-slb9670` in `config.txt`)*.
- **Physical Footprint:** Compact 2×5 female header occupying GPIO **Pins 17–26** on the 40-pin header (leaving I2C and most other GPIOs free).
- **Interface:** SPI0 using Chip Select 1 (`CE1` / `GPIO7`).
- **Original Role:** Hardware root of trust for signing/attesting SmartMiner energy readings on the Rowan network.
- **Linux / Raspberry Pi OS Support:**
  - Enable in `/boot/firmware/config.txt` (or `/boot/config.txt` on older OS):
    ```ini
    dtparam=spi=on
    dtoverlay=tpm-slb9670
    ```
  - Exposes `/dev/tpm0` and `/dev/tpmrm0` (resource manager).
  - Install user-space tooling via `sudo apt install -y tpm2-tools` *(not pre-installed on stock Raspberry Pi OS; also installs `tpm-udev` and `libtss2-*`)*, giving you `tpm2_getrandom`, `tpm2_getcap`, and TPM-backed TLS/SSH/MQTT keys or LUKS key sealing.

### 2.5 Power Supply — Mean Well IRM-30-5ST

> **Mains Safety:** The IRM-30-5ST takes live AC mains (`85–305 V AC`) directly on its input screw terminals inside the DIN enclosure. Always disconnect and verify isolation before opening the case.

- **Model:** **Mean Well IRM-30-5ST** (`-ST` = screw terminal block variant, fully potted 94V-0 enclosure)
- **Output:** `5 V DC`, `6 A` (`30 W` continuous, non-adjustable, `±2.0%` tolerance, `80 mVp-p` max ripple) — ample headroom for any Raspberry Pi plus USB/GPIO peripherals.
- **Input:** `85–305 V AC` (`47–440 Hz`) or `120–430 V DC`, `~83%` typical efficiency, `< 0.1 W` no-load power consumption.
- **Safety & Protection:** Class II (no FG/earth pin required), OVC III, `4 kVAC` I/P–O/P withstand voltage, auto-recovery overload/short-circuit/over-voltage protection, `-30 °C` to `+70 °C` operating range.

- **Wiring (Confirmed):** Fed directly into the Raspberry Pi GPIO 5 V header pins (bypassing the USB power input):
  - **Red (`PSU+`)** → Pin 4 (`5V`)
  - **Black (`PSU-`)** → Pin 6 (`GND`)

---

## 3. GPIO Pinout Map

Every connected pin on the 40-pin Raspberry Pi header (Pins 27–40 are completely unused / available for expansion):

| Physical Pin | BCM GPIO | Function | Wire Color | Connected Peripheral | Notes |
| :---: | :---: | :--- | :--- | :--- | :--- |
| **1** | — | `3.3V` | Green | Waveshare LCD1602 | `VCC` (3.3 V rail) |
| 2 | — | `5V` | — | *NC* | |
| **3** | `GPIO2` | `I2C1 SDA` | Yellow | Waveshare LCD1602 | `SDA` |
| **4** | — | `5V` | Red | Mean Well IRM-30-5ST | `PSU+` (direct 5 V feed) |
| **5** | `GPIO3` | `I2C1 SCL` | Blue | Waveshare LCD1602 | `SCL` |
| **6** | — | `GND` | Black | Mean Well IRM-30-5ST | `PSU-` |
| 7 | `GPIO4` | `GPIO` | — | *NC* | |
| **8** | `GPIO14` | `GPIO` *(UART0 TX)* | White | Button Daughterboard | **Previous** (active-low); keep UART disabled |
| **9** | — | `GND` | Purple | Waveshare LCD1602 | `GND` |
| **10** | `GPIO15` | `GPIO` *(UART0 RX)* | Grey | Button Daughterboard | **Next** (active-low); keep UART disabled |
| 11 | `GPIO17` | `GPIO` | — | *NC* | |
| 12 | `GPIO18` | `GPIO` | — | *NC* | |
| 13 | `GPIO27` | `GPIO` | — | *NC* | |
| **14** | — | `GND` | Black | Button Daughterboard | Common ground for both buttons |
| 15 | `GPIO22` | `GPIO` | — | *NC* | |
| 16 | `GPIO23` | `GPIO` | — | *NC* | |
| **17** | — | `3.3V` | *(Header)* | LetsTrust TPM | 2×5 plug-in block (Pins 17–26) |
| **18** | `GPIO24` | `GPIO` | *(Header)* | LetsTrust TPM | Reset (`RST`) |
| **19** | `GPIO10` | `SPI0 MOSI` | *(Header)* | LetsTrust TPM | |
| **20** | — | `GND` | *(Header)* | LetsTrust TPM | |
| **21** | `GPIO9` | `SPI0 MISO` | *(Header)* | LetsTrust TPM | |
| **22** | `GPIO25` | `GPIO` | *(Header)* | LetsTrust TPM | Interrupt (`PIRQ`) |
| **23** | `GPIO11` | `SPI0 SCLK` | *(Header)* | LetsTrust TPM | |
| **24** | `GPIO8` | `SPI0 CE0` | *(Header)* | LetsTrust TPM | Unused by TPM (passes through) |
| **25** | — | `GND` | *(Header)* | LetsTrust TPM | |
| **26** | `GPIO7` | `SPI0 CE1` | *(Header)* | LetsTrust TPM | TPM Chip Select |
| 27–40 | — | — | — | *NC* | Completely free for expansion |

---

## 4. Verification & Discovery Commands

Once running on Raspberry Pi OS (with `i2c-tools`, `gpiod`, and `tpm2-tools` installed):

```bash
# Identify Raspberry Pi model
cat /proc/device-tree/model; echo

# Check Waveshare USB-to-RS485 chipset and serial path
lsusb
ls -l /dev/serial/by-id/

# Scan I2C bus for Waveshare LCD1602 (expect 0x3e, plus optional backlight driver)
i2cdetect -y 1

# Verify LetsTrust TPM 2.0 device
ls -l /dev/tpm*
tpm2_getcap properties-fixed | head -n 20

# Inspect GPIO line states (useful for discovering button pins while pressing them)
gpioinfo
```
