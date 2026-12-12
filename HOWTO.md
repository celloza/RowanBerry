# RowanBerry: How to Repurpose a Rowan Energy SmartMiner

This guide walks through converting an orphaned **Rowan Energy SmartMiner** (DIN-rail mounted Raspberry Pi 4) into a clean, self-hosted Raspberry Pi OS appliance with working access to its built-in **Waveshare LCD1602 I2C display**, **front-panel buttons**, **Waveshare USB-to-RS485 converter**, and **LetsTrust TPM 2.0**.

---

## Prerequisites

- **Hardware:**
  - Rowan SmartMiner unit (**disconnect and safely isolate from power** before opening the enclosure).
  - A **spare microSD card** (16 GB+ High Endurance / A1 recommended) so the original Rowan card can be kept untouched.
  - A USB microSD card reader.

> [!NOTE]
> You *can* reuse the existing 16 GB microSD card from inside the unit instead of buying a new one, **but flashing Raspberry Pi OS onto it will permanently erase the original Rowan firmware and contents forever**. If you want to preserve the stock image for reference or rollback, either use a spare card or take a full backup image in Step 1 first.
- **Software:**
  - [Raspberry Pi Imager](https://www.raspberrypi.com/software/)
  - Optional (for backing up the original card): **ImageUSB**, **Win32DiskImager**, or `dd` (Linux/macOS).

---

## Step 1: Remove & Back Up the Original SD Card (Recommended)

> **Tip (No full teardown required):** You don't need to disassemble the DIN enclosure just to reach the microSD card. Look on the **side of the case** for a silver *"authentic"* tamper/serial sticker; the Raspberry Pi's microSD card slot is directly underneath it.
> Tamper sticker             |  Removed
> :-------------------------:|:-------------------------:
>  <img alt="image" src="https://github.com/user-attachments/assets/50bd4ca3-ebe0-4483-b4d7-64426433733d" /> |  <img width="591" height="542" alt="image" src="https://github.com/user-attachments/assets/af064c67-f712-410e-9414-2bcf8af8f10f" />


After isolating power, peel back the silver label on the side, remove the internal 16 GB microSD card, and keep it untouched (or take a raw backup image first).

> **Read-only warning:** Many units experienced an unclean power-off when decommissioned, which can leave minor FAT corruption on `bootfs`. Always treat the original card as **read-only**.

### Option A: ImageUSB / Win32DiskImager (Windows GUI)
- Use **ImageUSB** or **Win32DiskImager** to save a raw backup image of the SD card to your PC.
- *(Note: ImageUSB saves a `.bin` file with a 512-byte PassMark header and images the full 16 GB capacity, including unallocated space.)*

### Option B: Fast Used-Space Backup via PowerShell (Windows)
The stock Rowan image only uses the first **~3.52 GB** of the 16 GB card (`512 MB` `bootfs` + `~3.01 GB` `rootfs`). In an **Administrator PowerShell** window (verify the disk number first with `Get-Disk`):

```powershell
New-Item -ItemType Directory -Force -Path C:\temp | Out-Null
$src = [System.IO.File]::Open("\\.\PHYSICALDRIVE1", "Open", "Read", "ReadWrite")
$dst = [System.IO.File]::Create("C:\temp\rowan-smartminer.img")
$buf = New-Object byte[] 4194304
for ($i = 1; $i -le 900; $i++) {
    $n = $src.Read($buf, 0, $buf.Length)
    if ($n -le 0) { break }
    $dst.Write($buf, 0, $n)
    if ($i % 50 -eq 0) { Write-Host ("{0} / 3600 MB..." -f ($i * 4)) }
}
$dst.Close(); $src.Close()
Write-Host "Done!"
```

### Option C: Linux / macOS
```bash
# Replace /dev/sdX with your SD card device (check with lsblk)
sudo dd if=/dev/sdX of=rowan-smartminer.img bs=4M status=progress conv=fsync
```

> **Windows WSL2 note:** `wsl --mount \\.\PHYSICALDRIVE1` typically fails on removable USB SD card readers with `ERROR_INVALID_DRIVE`. Imaging the card to a local `.img` file first lets you loop-mount the `ext4` root partition read-only inside WSL2 cleanly:
> ```bash
> sudo mkdir -p /mnt/rowan-root
> sudo mount -o ro,loop,offset=541065216 /mnt/c/temp/rowan-smartminer.img /mnt/rowan-root
> ```
> *(If using an ImageUSB `.bin` file, add `512` to the offset → `541065728`.)*

---

## Step 2: Flash a Fresh SD Card with Raspberry Pi Imager

Insert your **new** spare microSD card and open **Raspberry Pi Imager**:

1. **Raspberry Pi Device:** Select the exact model printed on your Pi's PCB (or **No filtering**). The SmartMiner runs a 64-bit capable Raspberry Pi (`arm_64bit=1`).
2. **Operating System:** Select **Raspberry Pi OS Lite (64-bit)**. It is headless, lightweight, and matches the 64-bit architecture used by the stock image.
3. **OS Customisation ("Edit Settings"):**
   - **Hostname:** e.g. `rowan-pi` or `din-monitor`
   - **Username & Password:** Set a custom username and strong password (avoid `pi`).
   - **Wireless LAN:** Configure your Wi-Fi SSID, password, and country code (e.g. `GB`) if the unit will not use wired Ethernet.
   - **Locale:** Set your timezone and keyboard layout (e.g. `Europe/London`, `gb`).
   - **Services → SSH:** Enable SSH (public-key authentication recommended).
4. Write the image to the new microSD card.

---

## Step 3: Enable Hardware Interfaces in `config.txt`

Before ejecting the newly flashed SD card, open the `bootfs` partition and edit `config.txt`.

Ensure the following settings are enabled (these are the exact three hardware overrides used by the stock Rowan image):

```ini
dtparam=i2c_arm=on
dtparam=spi=on

[all]
# Enable LetsTrust TPM (Infineon OPTIGA SLB 9670)
dtoverlay=tpm-slb9670
```

- **`dtparam=i2c_arm=on`**: Enables I2C1 for the **Waveshare LCD1602 I2C** display (`0x3E`).
- **`dtparam=spi=on` + `dtoverlay=tpm-slb9670`**: Enables SPI0 and loads the Linux kernel driver for the **LetsTrust TPM 2.0** module (`/dev/tpm0`, `/dev/tpmrm0`).
- **USB-to-RS485 & Buttons:** No `config.txt` changes needed. Linux includes built-in FTDI serial drivers (`/dev/ttyUSB0`) for the Waveshare USB TO RS485 module, and the front-panel buttons use `GPIO14` (Pin 8) and `GPIO15` (Pin 10) with common ground on Pin 14.
  - **Important:** Do **not** enable the serial console / `enable_uart=1` on UART0 (and keep `serial-getty@ttyAMA0.service` masked/disabled), as `GPIO14`/`GPIO15` are wired to the front-panel buttons.
  - **Optional SD card longevity tip:** The stock image also runs `log2ram` to keep `/var/log` in RAM and reduce microSD write wear, which is worth installing if you plan to run the unit 24/7 on a DIN rail.

Safely eject the SD card, insert it into the Raspberry Pi, and power on the unit.

> **Bench-testing via USB-C:** If you have the enclosure open and want to bench-test using a standard 5 V / 3 A USB-C power supply instead of mains power through the Mean Well PSU, **first disconnect the Red `PSU+` wire from GPIO Pin 4** (and ensure the Mean Well PSU is completely isolated from mains). Never power both USB-C and GPIO Pin 4 simultaneously, and unplugging Pin 4 prevents backfeeding into the Mean Well's output stage. All peripherals (LCD1602, TPM, buttons, USB-RS485) work identically over USB-C.

---

## Step 4: First Boot & Hardware Verification

SSH into your Pi (`ssh <user>@<hostname>.local`) and install basic hardware diagnostic tools:

```bash
sudo apt update
sudo apt install -y i2c-tools gpiod tpm2-tools python3-smbus
```

Then verify each subsystem:

### 1. Identify the Raspberry Pi Model
```bash
cat /proc/device-tree/model; echo
```

### 2. Verify the Waveshare LCD1602 I2C Module
Even with `dtparam=i2c_arm=on` in `config.txt`, the `i2c-dev` kernel module must be loaded for `/dev/i2c-1` to appear (enable persistently with `sudo raspi-config nonint do_i2c 0` or by adding `i2c-dev` to `/etc/modules-load.d/i2c.conf`):

```bash
sudo raspi-config nonint do_i2c 0
sudo modprobe i2c-dev
/usr/sbin/i2cdetect -y 1
```
- Expect to see **only `0x3e`** (monochrome AiP31068 native I2C LCD controller; no separate RGB/backlight I2C driver).
- *Important:* The AiP31068 is **not** a PCF8574 backpack; standard PCF8574 `LiquidCrystal_I2C` libraries will not work.

Quick LCD smoke test (writes two lines to the display):
```bash
python3 - <<'EOF'
import smbus, time
bus = smbus.SMBus(1)
ADDR = 0x3E
def cmd(c):
    bus.write_byte_data(ADDR, 0x80, c)
    time.sleep(0.005)
def text(line, s):
    cmd(0x80 if line == 0 else 0xC0)
    for ch in s.ljust(16)[:16]:
        bus.write_byte_data(ADDR, 0x40, ord(ch))
cmd(0x28); cmd(0x28); cmd(0x0C); cmd(0x01); time.sleep(0.005); cmd(0x06)
text(0, "Rowan Repurpose!")
text(1, "LCD1602 OK @0x3E")
EOF
```

### 3. Verify the LetsTrust TPM 2.0 (SLB 9670)
```bash
ls -l /dev/tpm*
sudo tpm2_getcap properties-fixed | head -n 20
```
- Expect `/dev/tpm0` and `/dev/tpmrm0` to be present and `tpm2_getcap` to return Infineon SLB 9670 capabilities.

### 4. Verify the Waveshare USB TO RS485 Converter
```bash
lsusb
ls -l /dev/serial/by-id/
```
- Look for an **FTDI (`FT232R`)** or **WCH (`CH343`)** USB-serial adapter mapped to `/dev/ttyUSB0` or `/dev/ttyACM0`.
- Always reference the device via `/dev/serial/by-id/...` in your services so the path never shifts across reboots.

### 5. Verify the Front-Panel Buttons (`Next` / `Previous`)
The button daughterboard is wired **active-low** (falling edge on press, rising edge on release) with common `GND` on Pin 14 (Black):
- **Previous:** `GPIO14` (Pin 8, White)
- **Next:** `GPIO15` (Pin 10, Grey)

Test both buttons live with `gpiomon`:
```bash
# libgpiod v2 (Raspberry Pi OS Trixie / newer)
gpiomon -c gpiochip0 --bias=pull-up 14 15

# libgpiod v1 (Raspberry Pi OS Bookworm / older)
# gpiomon --bias=pull-up gpiochip0 14 15
```

---

## Step 5 (Optional): Install the RowanBerry LCD Vitals Menu

> [!NOTE]
> This step is completely **optional**. Once Step 4 is complete, you already have a clean Raspberry Pi 4 with working I2C, SPI, TPM 2.0, RS485, and GPIO buttons ready for any software you want to run.
>
> The included RowanBerry service simply adds a lightweight starter menu on the 16×2 LCD (vitals, TPM/RS485 status, and power actions). You can modify, reorder, or extend the menu as you see fit by editing `build_menu()` in [`app/rowanberry_ui.py`](app/rowanberry_ui.py), or skip this step entirely and build your own application.

To install the starter menu, SSH into your Pi, clone this repository, and run the included installer:

```bash
git clone https://github.com/celloza/RowanBerry.git rowanberry
cd rowanberry
sudo ./install.sh
```

### What `install.sh` Does
1. Installs required `apt` packages (`i2c-tools`, `gpiod`, `python3-smbus`, `python3-gpiozero`, `python3-lgpio`, `tpm2-tools`), with no `pip` or virtualenv friction.
2. Enables I2C (`i2c-dev`), SPI, and `dtoverlay=tpm-slb9670` in `config.txt`, and masks `serial-getty@ttyAMA0.service` so `GPIO14`/`GPIO15` stay free for the front-panel buttons.
3. Installs the Python app from `app/` to `/opt/rowanberry/`.
4. Installs, enables, and starts `rowanberry-lcd.service` (auto-starts on every boot).

### Using the Front-Panel Menu
- **Next (`GPIO15`) / Previous (`GPIO14`):** Short-press to cycle through the 8 pages:
  1. **Hostname**
  2. **IP Address(es)** (auto-scrolls if multiple interfaces or > 16 chars)
  3. **Wi-Fi Network** (active SSID & signal %)
  4. **CPU Load & SoC Temperature**
  5. **RAM & Disk Usage**
  6. **Uptime**
  7. **Hardware** (hold either button to open the **Hardware Submenu**: TPM chip/version, TPM firmware & persistent key count, live TPM hardware RNG hex sample, RS485 device/VID:PID, RS485 baud & idle/in-use status, and `Back`)
  8. **System Power** (hold either button to open the safe `Cancel` / `Reboot Pi` / `Shutdown Pi` submenu)
- **Hold either button:** Opens submenus on the Hardware/Power pages, confirms selections, or forces an immediate refresh on stat pages.
- **Auto-sleep (`30 s`):** After 30 seconds of inactivity, the LCD turns off and stat polling pauses to save power. Press either button to wake it back up (the wake press won't accidentally change pages or trigger an action).

### Checking Service Logs
```bash
sudo systemctl status rowanberry-lcd.service
journalctl -u rowanberry-lcd.service -f
```

---

## Usage & Customisation Examples

### Example 1: Add a Custom Page or Submenu to the LCD
Because the menu is declarative ([`app/menu.py`](app/menu.py)), adding your own live readout or nested submenu is just a few lines inside `build_menu()` in [`app/rowanberry_ui.py`](app/rowanberry_ui.py):

```python
from menu import StatItem, SubMenu

# Add a single stat page
StatItem("Solar Now", lambda: "3.42 kW")

# Or a nested submenu (Back item is added automatically)
SubMenu(
    title="Solar",
    prefix="PV",
    items=[
        StatItem("Output", lambda: "3.42 kW"),
        StatItem("Battery", lambda: "SoC 84%"),
    ],
)
```

After editing `/opt/rowanberry/rowanberry_ui.py`, restart the service:
```bash
sudo systemctl restart rowanberry-lcd.service
```

### Example 2: Read a Modbus RTU Meter over the Internal RS485 Port
The built-in **Waveshare USB TO RS485** (FTDI FT232R) handles TX/RX direction automatically and appears at `/dev/ttyUSB0`. Example polling voltage (`register 0`) and active power (`register 12`) from an **Eastron SDM230** single-phase meter (the same meter the stock Rowan firmware polled):

```bash
sudo apt install -y python3-pymodbus
```

```python
import struct
from pymodbus.client import ModbusSerialClient

client = ModbusSerialClient(port="/dev/ttyUSB0", baudrate=9600, timeout=1)
if client.connect():
    def read_float(reg: int, unit: int = 1) -> float:
        rr = client.read_input_registers(address=reg, count=2, slave=unit)
        raw = struct.pack(">HH", rr.registers[0], rr.registers[1])
        return struct.unpack(">f", raw)[0]

    print(f"Voltage: {read_float(0):.1f} V")
    print(f"Power:   {read_float(12):.1f} W")
    client.close()
```

### Example 3: Use the LetsTrust TPM 2.0 (SLB 9670)
`tpm2-tools` is **not** installed by default on Raspberry Pi OS, so install it via `apt` first (this is already handled automatically if you ran `install.sh`):

```bash
sudo apt install -y tpm2-tools
```

With `tpm2-tools` installed and `dtoverlay=tpm-slb9670` enabled, `/dev/tpmrm0` is ready for hardware-backed security:

```bash
# 1. Generate 16 bytes of hardware-backed cryptographic randomness
sudo tpm2_getrandom --hex 16

# 2. Inspect TPM manufacturer, firmware version, and persistent handles
sudo tpm2_getcap properties-fixed | grep -A2 -E 'MANUFACTURER|VENDOR_STRING|FIRMWARE_VERSION'
sudo tpm2_getcap handles-persistent

# 3. Enroll the TPM for unattended LUKS disk/partition unlock (replace /dev/sdXn)
sudo systemd-cryptenroll --tpm2-device=auto /dev/sdXn
```
