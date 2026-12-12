"""Minimal driver for the monochrome Waveshare LCD1602 I2C (AiP31068 @ 0x3E)."""

from __future__ import annotations

import time

try:
    import smbus
except ImportError:  # pragma: no cover
    import smbus2 as smbus  # type: ignore[no-redef]


class LCD1602:
    """Waveshare LCD1602 native-I2C (AiP31068) 16x2 character display driver."""

    CMD_REG = 0x80
    DATA_REG = 0x40
    LINE_ADDR = (0x80, 0xC0)

    def __init__(self, bus_num: int = 1, address: int = 0x3E, width: int = 16) -> None:
        self.bus_num = bus_num
        self.address = address
        self.width = width
        self._bus = smbus.SMBus(bus_num)
        self._cache: list[str] = ["", ""]
        self.init_display()

    def _cmd(self, value: int, delay: float = 0.002) -> None:
        self._bus.write_byte_data(self.address, self.CMD_REG, value)
        if delay:
            time.sleep(delay)

    def init_display(self) -> None:
        """Initialize the AiP31068 for 2-line, 5x8 font, cursor off."""
        self._cmd(0x28, 0.005)  # Function set: 2-line, 5x8
        self._cmd(0x28, 0.005)
        self._cmd(0x0C, 0.002)  # Display ON, cursor OFF, blink OFF
        self._cmd(0x01, 0.005)  # Clear display
        self._cmd(0x06, 0.002)  # Entry mode: increment, no shift
        self._cache = ["", ""]

    def clear(self) -> None:
        """Clear both lines of the display."""
        self._cmd(0x01, 0.005)
        self._cache = ["", ""]

    def display_on(self, enabled: bool = True) -> None:
        """Toggle display output (note: monochrome backlight is hardwired)."""
        self._cmd(0x0C if enabled else 0x08, 0.002)

    def write_line(self, line: int, text: str) -> None:
        """Write a string to line 0 or 1, padded/truncated to display width."""
        if line not in (0, 1):
            raise ValueError("line must be 0 or 1")
        # Keep strictly printable ASCII so AiP31068 CGROM renders cleanly
        clean = "".join(ch if 32 <= ord(ch) <= 126 else "?" for ch in text)
        padded = clean.ljust(self.width)[: self.width]
        if padded == self._cache[line]:
            return
        self._cmd(self.LINE_ADDR[line], 0.001)
        for ch in padded:
            self._bus.write_byte_data(self.address, self.DATA_REG, ord(ch))
        self._cache[line] = padded

    def write(self, line0: str, line1: str = "") -> None:
        """Update both lines (only sends I2C traffic for lines that changed)."""
        self.write_line(0, line0)
        self.write_line(1, line1)

    def close(self) -> None:
        self._bus.close()
