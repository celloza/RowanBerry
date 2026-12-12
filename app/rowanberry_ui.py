#!/usr/bin/env python3
"""RowanBerry — LCD1602 vitals menu daemon."""

from __future__ import annotations

import logging
import os
import queue
import signal
import subprocess
import sys
import time

from buttons import ButtonController
from lcd1602 import LCD1602
from menu import ActionContext, ActionItem, Menu, MenuEngine, StatItem, SubMenu
from stats import (
    get_cpu_and_temp,
    get_hostname,
    get_ip_addresses,
    get_memory_and_disk,
    get_rs485_config,
    get_rs485_device,
    get_tpm_chip,
    get_tpm_fw_and_keys,
    get_tpm_rng,
    get_uptime,
    get_wifi_status,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
log = logging.getLogger("rowanberry")

REFRESH_INTERVAL_SECS = 2.0
SCROLL_INTERVAL_SECS = 0.45
SPLASH_DURATION_SECS = 2.5
IDLE_TIMEOUT_SECS = 30.0
LCD_WIDTH = 16


def _stat_from_page(fn) -> StatItem:
    """Wrap a stats.PageContent collector into a declarative StatItem."""

    def _collect() -> tuple[str, str]:
        page = fn()
        return (page.title, page.value)

    return StatItem(title=fn.__name__, value_fn=_collect)


def _reboot_action(ctx: ActionContext) -> None:
    log.info("Reboot requested via front-panel menu")
    ctx.show("Rebooting...", "Please wait")
    prefix = [] if os.geteuid() == 0 else ["sudo"]
    subprocess.Popen([*prefix, "systemctl", "reboot"])
    ctx.stop()


def _shutdown_action(ctx: ActionContext) -> None:
    log.info("Shutdown requested via front-panel menu")
    ctx.show("Shutting down...", "Safe to unplug")
    prefix = [] if os.geteuid() == 0 else ["sudo"]
    subprocess.Popen([*prefix, "systemctl", "poweroff"])
    ctx.stop()


def build_menu() -> Menu:
    """Define the LCD menu tree. Add or reorder pages/submenus here."""
    return Menu(
        title="Main",
        items=[
            _stat_from_page(get_hostname),
            _stat_from_page(get_ip_addresses),
            _stat_from_page(get_wifi_status),
            _stat_from_page(get_cpu_and_temp),
            _stat_from_page(get_memory_and_disk),
            _stat_from_page(get_uptime),
            SubMenu(
                title="Hardware",
                prefix="HW",
                items=[
                    _stat_from_page(get_tpm_chip),
                    _stat_from_page(get_tpm_fw_and_keys),
                    _stat_from_page(get_tpm_rng),
                    _stat_from_page(get_rs485_device),
                    _stat_from_page(get_rs485_config),
                ],
            ),
            SubMenu(
                title="System Power",
                prefix="PWR",
                items=[
                    ActionItem("Reboot Pi", _reboot_action, subtitle="Hold to Reboot"),
                    ActionItem("Shutdown Pi", _shutdown_action, subtitle="Hold to PowerOff"),
                ],
            ),
        ],
    )


class RowanBerryUI:
    """Wires LCD1602, ButtonController, and MenuEngine into the main event loop."""

    def __init__(self) -> None:
        self.lcd = LCD1602(width=LCD_WIDTH)
        self.engine = MenuEngine(build_menu(), width=LCD_WIDTH)
        self.events: queue.Queue[str] = queue.Queue()
        self.buttons = ButtonController(
            on_prev=lambda: self.events.put("PREV"),
            on_next=lambda: self.events.put("NEXT"),
            on_select=lambda: self.events.put("SELECT"),
        )
        self.running = True
        self.sleeping = False

    def _drain_events(self) -> None:
        while True:
            try:
                self.events.get_nowait()
            except queue.Empty:
                break

    def _show_splash(self) -> None:
        """Display a brief startup screen (dismissible immediately by any button)."""
        self.lcd.write("RowanBerry Pi", "Starting up...")
        deadline = time.monotonic() + SPLASH_DURATION_SECS
        while self.running and time.monotonic() < deadline:
            try:
                self.events.get(timeout=0.1)
                break
            except queue.Empty:
                pass
        self._drain_events()

    def _sleep(self) -> None:
        if self.sleeping:
            return
        log.info("No input for %.0fs — turning display off", IDLE_TIMEOUT_SECS)
        self.lcd.display_on(False)
        self.sleeping = True

    def _wake(self) -> None:
        if not self.sleeping:
            return
        log.info("Button pressed — waking display")
        self.sleeping = False
        self.lcd.display_on(True)
        self.engine.refresh()
        self.lcd.write(*self.engine.render())

    def _handle_event(self, event: str) -> None:
        if self.sleeping:
            self._wake()
            self._drain_events()
            return
        log.info(
            "Button: %s (menu=%s, idx=%d)",
            event,
            self.engine.current_menu.title,
            self.engine.current_index,
        )
        if event == "NEXT":
            self.lcd.write(*self.engine.next())
        elif event == "PREV":
            self.lcd.write(*self.engine.prev())
        elif event == "SELECT":
            ctx = ActionContext(
                show=self.lcd.write,
                pop=self.engine.pop,
                stop=self._stop,
            )
            result = self.engine.select(ctx)
            self._drain_events()
            if result is not None and self.running:
                self.lcd.write(*result)

    def _stop(self) -> None:
        self.running = False

    def run(self) -> None:
        log.info(
            "Starting RowanBerry LCD UI (%d root items)",
            len(self.engine.current_menu.items),
        )
        self._show_splash()
        if not self.running:
            return

        self.engine.refresh()
        self.lcd.write(*self.engine.render())

        last_activity = time.monotonic()
        last_refresh = last_activity
        last_scroll = last_activity

        while self.running:
            try:
                event = self.events.get(timeout=0.1)
                self._handle_event(event)
                now = time.monotonic()
                last_activity = now
                last_refresh = now
                last_scroll = now
            except queue.Empty:
                pass

            now = time.monotonic()
            if self.sleeping:
                continue

            if now - last_activity >= IDLE_TIMEOUT_SECS:
                self._sleep()
                continue

            if now - last_refresh >= REFRESH_INTERVAL_SECS:
                self.engine.refresh()
                self.lcd.write(*self.engine.render())
                last_refresh = now
            elif self.engine.needs_scroll and now - last_scroll >= SCROLL_INTERVAL_SECS:
                self.lcd.write(*self.engine.tick_scroll())
                last_scroll = now

    def shutdown(self) -> None:
        self.running = False
        try:
            self.lcd.write("RowanBerry Pi", "Stopped")
        except OSError:
            pass
        self.buttons.close()
        self.lcd.close()


def main() -> int:
    ui = RowanBerryUI()

    def _on_signal(signum: int, _frame: object) -> None:
        log.info("Received signal %d, shutting down", signum)
        ui.running = False

    signal.signal(signal.SIGTERM, _on_signal)
    signal.signal(signal.SIGINT, _on_signal)

    try:
        ui.run()
    finally:
        ui.shutdown()
    return 0


if __name__ == "__main__":
    sys.exit(main())
