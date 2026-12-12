"""System vitals and RowanBerry hardware status collectors (stdlib only)."""

from __future__ import annotations

import os
import re
import shutil
import socket
import subprocess
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path


@dataclass(frozen=True)
class PageContent:
    title: str
    value: str


def _run(cmd: list[str], timeout: float = 2.0) -> str:
    try:
        res = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
        return res.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ""


def get_hostname() -> PageContent:
    return PageContent("Hostname", socket.gethostname())


def get_ip_addresses() -> PageContent:
    out = _run(["ip", "-4", "-o", "addr", "show", "scope", "global"])
    addrs: list[str] = []
    for line in out.splitlines():
        parts = line.split()
        if len(parts) >= 4:
            iface = parts[1]
            ip = parts[3].split("/")[0]
            # Shorten common interface names for a 16-char display
            short = iface.replace("wlan", "W").replace("eth", "E")
            addrs.append(f"{short}:{ip}")
    if not addrs:
        return PageContent("IP Address", "No IPv4")
    if len(addrs) == 1:
        # Show bare IP if it fits cleanly, otherwise prefixed
        ip_only = addrs[0].split(":", 1)[1]
        return PageContent(f"IP ({addrs[0].split(':', 1)[0]})", ip_only)
    return PageContent("IP Addresses", " ".join(addrs))


def get_wifi_status() -> PageContent:
    # Query active Wi-Fi SSID & signal via NetworkManager (nmcli)
    out = _run(["nmcli", "-t", "-f", "ACTIVE,SSID,SIGNAL", "dev", "wifi"])
    for line in out.splitlines():
        if line.startswith("yes:"):
            parts = line.split(":")
            ssid = parts[1] if len(parts) > 1 and parts[1] else "<hidden>"
            sig = parts[2] if len(parts) > 2 and parts[2] else ""
            label = f"{ssid} {sig}%" if sig else ssid
            return PageContent("Wi-Fi", label)
    # Fallback: check if an active wifi connection exists
    out2 = _run(["nmcli", "-t", "-f", "TYPE,NAME", "con", "show", "--active"])
    for line in out2.splitlines():
        if line.startswith("802-11-wireless:"):
            return PageContent("Wi-Fi", line.split(":", 1)[1])
    return PageContent("Wi-Fi", "Disconnected")


def get_cpu_and_temp() -> PageContent:
    load1, _, _ = os.getloadavg()
    temp_str = "--C"
    temp_path = Path("/sys/class/thermal/thermal_zone0/temp")
    if temp_path.exists():
        try:
            millic = int(temp_path.read_text().strip())
            temp_str = f"{millic / 1000.0:.1f}C"
        except ValueError:
            pass
    return PageContent("CPU / Temp", f"L:{load1:.2f} {temp_str}")


def get_memory_and_disk() -> PageContent:
    mem_pct = "--%"
    try:
        info: dict[str, int] = {}
        for line in Path("/proc/meminfo").read_text().splitlines():
            key, val = line.split(":", 1)
            info[key] = int(val.strip().split()[0])
        total = info.get("MemTotal", 0)
        avail = info.get("MemAvailable", 0)
        if total > 0:
            used_pct = round((total - avail) * 100 / total)
            mem_pct = f"{used_pct}%"
    except (OSError, ValueError):
        pass

    disk_pct = "--%"
    try:
        usage = shutil.disk_usage("/")
        disk_pct = f"{round(usage.used * 100 / usage.total)}%"
    except OSError:
        pass

    return PageContent("RAM / Disk", f"R:{mem_pct} D:{disk_pct}")


def get_uptime() -> PageContent:
    try:
        secs = int(float(Path("/proc/uptime").read_text().split()[0]))
        days, rem = divmod(secs, 86400)
        hours, rem = divmod(rem, 3600)
        mins, _ = divmod(rem, 60)
        if days > 0:
            val = f"{days}d {hours:02d}h {mins:02d}m"
        else:
            val = f"{hours:02d}h {mins:02d}m"
    except (OSError, ValueError):
        val = "Unknown"
    return PageContent("Uptime", val)


def get_hardware_status() -> PageContent:
    tpm_ok = "OK" if Path("/dev/tpm0").exists() else "NO"
    rs485_ok = "OK" if Path("/dev/ttyUSB0").exists() else "NO"
    return PageContent("Hardware", f"TPM:{tpm_ok} 485:{rs485_ok}")


@lru_cache(maxsize=1)
def _tpm_fixed_info() -> tuple[str, str]:
    """Return (chip_label, firmware_version) from tpm2_getcap properties-fixed."""
    if not Path("/dev/tpm0").exists():
        return ("Not detected", "--")

    ver_major = ""
    ver_path = Path("/sys/class/tpm/tpm0/tpm_version_major")
    if ver_path.exists():
        ver_major = ver_path.read_text().strip()

    out = _run(["tpm2_getcap", "properties-fixed"], timeout=3.0)
    if not out:
        return (f"TPM v{ver_major or '?'}", "--")

    def _str_val(prop: str) -> str:
        m = re.search(rf"{prop}:\s*\n\s*raw:[^\n]*\n\s*value:\s*\"([^\"]*)\"", out)
        return m.group(1).strip() if m else ""

    def _raw_val(prop: str) -> int | None:
        m = re.search(rf"{prop}:\s*\n\s*raw:\s*(0x[0-9a-fA-F]+|\d+)", out)
        return int(m.group(1), 0) if m else None

    mfg = _str_val("TPM2_PT_MANUFACTURER")
    model = _str_val("TPM2_PT_VENDOR_STRING_1") + _str_val("TPM2_PT_VENDOR_STRING_2")
    chip = " ".join(part for part in (mfg, model) if part) or "TPM"
    if ver_major:
        chip = f"{chip} v{ver_major}"

    fw1 = _raw_val("TPM2_PT_FIRMWARE_VERSION_1")
    if fw1 is not None:
        fw_str = f"{(fw1 >> 16) & 0xFFFF}.{fw1 & 0xFFFF}"
    else:
        fw_str = "--"
    return (chip, fw_str)


def get_tpm_chip() -> PageContent:
    chip, _ = _tpm_fixed_info()
    return PageContent("TPM Chip", chip)


def get_tpm_fw_and_keys() -> PageContent:
    if not Path("/dev/tpm0").exists():
        return PageContent("TPM FW", "Not detected")
    _, fw = _tpm_fixed_info()
    out = _run(["tpm2_getcap", "handles-persistent"], timeout=2.0)
    key_count = sum(1 for line in out.splitlines() if line.strip().startswith("-"))
    return PageContent("TPM FW", f"{fw} Keys:{key_count}")


def get_tpm_rng() -> PageContent:
    if not Path("/dev/tpm0").exists():
        return PageContent("TPM RNG", "Not detected")
    sample = _run(["tpm2_getrandom", "--hex", "4"], timeout=2.0)
    return PageContent("TPM RNG", f"0x{sample}" if sample else "Unavailable")


def _rs485_device_info() -> tuple[str, str]:
    """Return (device_name, vid_pid) for the first USB serial adapter."""
    if not Path("/dev/ttyUSB0").exists():
        return ("", "")
    vid_pid = ""
    try:
        usbser = Path("/proc/tty/driver/usbserial").read_text()
        m = re.search(r"vendor:([0-9a-fA-F]+)\s+product:([0-9a-fA-F]+)", usbser)
        if m:
            vid_pid = f"{m.group(1)}:{m.group(2)}"
    except OSError:
        pass
    return ("ttyUSB0", vid_pid)


def _is_device_in_use(dev_path: str) -> bool:
    """Check whether any running process currently has `dev_path` open."""
    my_pid = str(os.getpid())
    for entry in Path("/proc").iterdir():
        if not entry.name.isdigit() or entry.name == my_pid:
            continue
        fd_dir = entry / "fd"
        try:
            for fd in fd_dir.iterdir():
                try:
                    if os.readlink(fd) == dev_path:
                        return True
                except OSError:
                    continue
        except OSError:
            continue
    return False


def get_rs485_device() -> PageContent:
    dev, vid_pid = _rs485_device_info()
    if not dev:
        return PageContent("RS485", "Not detected")
    val = f"{dev} {vid_pid}".strip()
    return PageContent("RS485", val)


def get_rs485_config() -> PageContent:
    if not Path("/dev/ttyUSB0").exists():
        return PageContent("RS485 Cfg", "Not detected")
    baud = _run(["stty", "-F", "/dev/ttyUSB0", "speed"], timeout=1.5) or "?"
    state = "InUse" if _is_device_in_use("/dev/ttyUSB0") else "Idle"
    return PageContent("RS485 Cfg", f"{baud}b {state}")


STAT_PAGES = [
    get_hostname,
    get_ip_addresses,
    get_wifi_status,
    get_cpu_and_temp,
    get_memory_and_disk,
    get_uptime,
    get_hardware_status,
]

HARDWARE_SUBPAGES = [
    get_tpm_chip,
    get_tpm_fw_and_keys,
    get_tpm_rng,
    get_rs485_device,
    get_rs485_config,
]
