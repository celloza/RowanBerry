# RowanBerry

Hardware documentation, reverse-engineering notes, and open-source repurposing toolkit for the **Rowan Energy SmartMiner**, a DIN-rail mounted Raspberry Pi 4 appliance left orphaned after the collapse of Rowan Energy.

<img width="590" height="515" alt="image" src="https://github.com/user-attachments/assets/b466b01e-3032-4750-8794-61f70d471051" />


---

## Background

**Rowan Energy** was a UK green-tech / Web3 startup that sold the **SmartMiner**, a DIN-rail IoT gateway installed alongside residential solar PV systems to read generation meters and mint `RWN` tokens. Following the exposure of an undisclosed `mintToken` backdoor in April 2025 and the company's subsequent collapse and token retirement in June 2025, the cloud backend is defunct, leaving behind well-packaged, DIN-rail Raspberry Pi hardware.

- **Context / Post-mortem:** [The Rise and Fall of Rowan Energy (Fredrik Ahlgren, Substack)](https://frahlg.substack.com/p/the-rise-and-fall-of-rowan-energy)

Instead of letting these units become e-waste, this repository documents the hardware inside and how to repurpose it into a general-purpose local energy monitor, Modbus RTU bridge, or Home Assistant companion node.

---

## Repository Contents

- [`HOWTO.md`](HOWTO.md): Step-by-step guide to backing up the stock card, flashing a fresh Raspberry Pi OS Lite image, enabling hardware overlays, verifying each peripheral, and installing the LCD menu service.
- [`hardware.md`](hardware.md): Component inventory, datasheets/chipsets, complete 40-pin GPIO pinout map, `config.txt` diff, and verification commands.
- [`teardown-log.md`](teardown-log.md): Chronological discovery and reverse-engineering log (SD card inspection, firmware findings, live pinout verification).
- [`install.sh`](install.sh): One-command installer for Raspberry Pi OS Lite (installs `apt` dependencies, enables I2C/SPI/TPM overlays, masks UART0, and enables `rowanberry-lcd.service`).
- [`app/`](app/): Python 3 LCD1602 vitals menu daemon (`lcd1602.py`, `buttons.py`, `menu.py`, `stats.py`, `rowanberry_ui.py`).
- [`systemd/rowanberry-lcd.service`](systemd/rowanberry-lcd.service): Systemd unit file for running the LCD UI on boot.

---

## Quick Start (On the Raspberry Pi via SSH)

After flashing Raspberry Pi OS Lite (64-bit) onto a microSD card (see [`HOWTO.md`](HOWTO.md) for full setup and backup steps):

```bash
git clone https://github.com/celloza/RowanBerry.git rowanberry
cd rowanberry
sudo ./install.sh
```

Installing the starter LCD menu is optional. Use **Next** (`GPIO15`) and **Previous** (`GPIO14`) on the front panel to cycle through Hostname, IP addresses, Wi-Fi SSID/signal, CPU/Temp, RAM/Disk, Uptime, a **Hardware** submenu (TPM chip/FW/live RNG & RS485 device/baud/state), and a **System Power** submenu (hold either button for `0.7 s` to select). You can customise or extend the menu in `build_menu()` inside [`app/rowanberry_ui.py`](app/rowanberry_ui.py).

---

## Hardware Summary

| Subsystem | Component | Interface | Status |
| :--- | :--- | :--- | :--- |
| **Compute** | **Raspberry Pi 4 Model B Rev 1.5 (4 GB RAM)** | DIN-rail enclosure | Confirmed |
| **Storage** | 16 GB microSD *(accessible under the side "authentic" sticker; stock RPi OS Bookworm 64-bit)* | microSD | `bootfs` & `rootfs` inspected |
| **Display** | Waveshare LCD1602 I2C Module (monochrome AiP31068) | I2C1 (`0x3E` only) | Verified live |
| **User Input** | 2× Front-panel push buttons (`Next` / `Previous`, hold `0.7 s` to select) | `GPIO14` = **Previous** (Pin 8), `GPIO15` = **Next** (Pin 10), active-low to `GND` (Pin 14) | Verified live |
| **Fieldbus** | Waveshare USB TO RS485 *(internal, FTDI FT232R `0403:6001`)* | USB → RS485 (`/dev/ttyUSB0`, `A+` / `B-` / `GND`) | Verified live |
| **Security** | LetsTrust TPM (`Letstrust.de` / `pi3g.com`, Infineon SLB 9670) | GPIO SPI0 (`dtoverlay=tpm-slb9670` → `/dev/tpm0`, `/dev/tpmrm0`) | Verified live |
| **Power Supply** | Mean Well IRM-30-5ST (`5 V / 6 A / 30 W`, `85–305 V AC`) | Screw terminals → GPIO Pin 4 (`5V`) / Pin 6 (`GND`) | Confirmed |

---

## Repurposing Ideas

1. **Local Solar / Energy Telemetry Display & Modbus RTU Bridge**
   - Poll Modbus RTU devices (generation meters like Eastron SDM230/630, hybrid inverters, heat pumps, EV chargers, or DIN relay boards) over the internal Waveshare USB-to-RS485 converter and publish telemetry to Home Assistant via MQTT.
   - Render live status pages on the 16×2 LCD cycled via the `Next` / `Previous` buttons, with long-press triggering actions or sub-menus.
2. **Hardened Edge / Network Utility Node**
   - Run a DIN-mounted WireGuard/Tailscale gateway, NUT UPS monitor, SSH bastion, or local DNS (Pi-hole / Unbound) directly at the consumer unit with zero wall-wart clutter.
3. **Power-Quality & Grid Logger**
   - Log mains voltage, frequency, and power factor from a Modbus meter into InfluxDB/SQLite with live readouts on the enclosure front.

### Why Keep the LetsTrust TPM 2.0?

A standard Raspberry Pi has no hardware secret storage: anyone who pops out the microSD card (accessible under the side sticker on this enclosure) can read Wi-Fi passwords, SSH keys, and API tokens in plain text. The onboard **Infineon SLB 9670 TPM 2.0** gives you:

- **Unextractable device identity:** Generate mTLS, MQTT, or SSH keys inside the TPM silicon so the private key can never be copied off the SD card.
- **Unattended encrypted storage:** Seal a LUKS key to the TPM (`systemd-cryptenroll --tpm2-device=auto`) so the Pi boots automatically after a power cut on *this* board, while remaining unreadable if the SD card is moved elsewhere.
- **Hardware randomness (TRNG):** Real cryptographic entropy right from early boot.
- **Signed telemetry:** Cryptographically sign meter readings or audit logs in hardware.
