"""Front-panel button handler for RowanBerry (GPIO14 Prev, GPIO15 Next)."""

from __future__ import annotations

import time
from typing import Callable

from gpiozero import Button

# Confirmed BCM GPIO assignments on the front-panel button daughterboard
PIN_PREV = 14  # Physical Pin 8  (White wire)
PIN_NEXT = 15  # Physical Pin 10 (Grey wire)


class ButtonController:
    """Handles short-press (prev/next) and long-press (select) on both buttons.

    Matches the enclosure legend: "hold either buttons to [select]".
    """

    def __init__(
        self,
        on_prev: Callable[[], None],
        on_next: Callable[[], None],
        on_select: Callable[[], None],
        prev_pin: int = PIN_PREV,
        next_pin: int = PIN_NEXT,
        hold_time: float = 0.7,
        bounce_time: float = 0.05,
    ) -> None:
        self._on_prev = on_prev
        self._on_next = on_next
        self._on_select = on_select

        self._prev_held = False
        self._next_held = False
        self._last_select = 0.0
        self._select_cooldown = 0.6

        self.prev_btn = Button(
            prev_pin,
            pull_up=True,
            bounce_time=bounce_time,
            hold_time=hold_time,
        )
        self.next_btn = Button(
            next_pin,
            pull_up=True,
            bounce_time=bounce_time,
            hold_time=hold_time,
        )

        self.prev_btn.when_held = self._handle_prev_held
        self.prev_btn.when_released = self._handle_prev_released

        self.next_btn.when_held = self._handle_next_held
        self.next_btn.when_released = self._handle_next_released

    def _emit_select(self) -> None:
        now = time.monotonic()
        if now - self._last_select < self._select_cooldown:
            return
        self._last_select = now
        self._on_select()

    def _handle_prev_held(self) -> None:
        self._prev_held = True
        self._emit_select()

    def _handle_prev_released(self) -> None:
        if self._prev_held:
            self._prev_held = False
            return
        self._on_prev()

    def _handle_next_held(self) -> None:
        self._next_held = True
        self._emit_select()

    def _handle_next_released(self) -> None:
        if self._next_held:
            self._next_held = False
            return
        self._on_next()

    def close(self) -> None:
        self.prev_btn.close()
        self.next_btn.close()
