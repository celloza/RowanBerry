"""Reusable declarative menu engine for 2-line (16x2) LCD + 2-button UIs.

Designed for 2-button navigation (Prev / Next) with long-press Select
("hold either button to select"), supporting arbitrary submenu nesting.
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from typing import Callable

log = logging.getLogger(__name__)


def scroll_window(text: str, width: int, tick: int, pause_ticks: int = 3) -> str:
    """Return a `width`-char slice of `text`, smoothly scrolling if longer."""
    if len(text) <= width:
        return text
    if tick < pause_ticks:
        return text[:width]
    padded = f"{text}   "
    offset = (tick - pause_ticks) % len(padded)
    doubled = padded + padded
    return doubled[offset : offset + width]


@dataclass
class ActionContext:
    """Passed to ActionItem callbacks so they can update the LCD or pop/stop."""

    show: Callable[[str, str], None]
    pop: Callable[[], None]
    stop: Callable[[], None]


@dataclass
class StatItem:
    """Displays a live dynamic value; holding Select triggers a manual refresh.

    `value_fn` may return either a `str` (using `title` for line 0) or a
    `(title, value)` tuple when the title itself is dynamic.
    """

    title: str
    value_fn: Callable[[], str | tuple[str, str]]


@dataclass
class ActionItem:
    """Runs `action_fn(ctx)` when selected via long-press."""

    title: str
    action_fn: Callable[[ActionContext], None]
    subtitle: str = "Hold to Run"


@dataclass
class BackItem:
    """Returns to the parent menu when selected via long-press."""

    title: str = "Back"
    subtitle: str = "Hold to Return"


@dataclass
class SubMenu:
    """Nested menu pushed onto the navigation stack on long-press."""

    title: str
    items: list[MenuItem]
    summary_fn: Callable[[], str] | None = None
    prefix: str = ""
    auto_back: bool = True
    _resolved_items: list[MenuItem] = field(init=False, repr=False)

    def __post_init__(self) -> None:
        self._resolved_items = list(self.items)
        if self.auto_back and not any(isinstance(i, BackItem) for i in self._resolved_items):
            self._resolved_items.append(BackItem())


MenuItem = StatItem | ActionItem | BackItem | SubMenu


@dataclass
class Menu:
    """Top-level or nested menu container."""

    title: str
    items: list[MenuItem]
    prefix: str = ""


class MenuEngine:
    """Stack-based 2-line menu controller decoupled from LCD and GPIO drivers."""

    def __init__(
        self,
        root: Menu,
        width: int = 16,
        select_cooldown: float = 0.6,
    ) -> None:
        self.width = width
        self.select_cooldown = select_cooldown
        self._stack: list[tuple[Menu, int]] = [(root, 0)]
        self._cached_title = ""
        self._cached_value = ""
        self._scroll_tick = 0
        self._nav_at = 0.0
        self.refresh()

    @property
    def current_menu(self) -> Menu:
        return self._stack[-1][0]

    @property
    def current_index(self) -> int:
        return self._stack[-1][1]

    @property
    def current_item(self) -> MenuItem:
        return self.current_menu.items[self.current_index]

    @property
    def needs_scroll(self) -> bool:
        return len(self._cached_value) > self.width

    def _set_index(self, idx: int) -> None:
        menu, _ = self._stack[-1]
        self._stack[-1] = (menu, idx % len(menu.items))
        self._scroll_tick = 0

    def next(self) -> tuple[str, str]:
        self._set_index(self.current_index + 1)
        self.refresh()
        return self.render()

    def prev(self) -> tuple[str, str]:
        self._set_index(self.current_index - 1)
        self.refresh()
        return self.render()

    def tick_scroll(self) -> tuple[str, str]:
        self._scroll_tick += 1
        return self.render()

    def pop(self) -> bool:
        """Pop the active submenu back to its parent. Returns False if at root."""
        if len(self._stack) <= 1:
            return False
        self._stack.pop()
        self._scroll_tick = 0
        self._nav_at = time.monotonic()
        self.refresh()
        return True

    def push(self, submenu: SubMenu) -> None:
        menu = Menu(
            title=submenu.title,
            items=submenu._resolved_items,
            prefix=submenu.prefix,
        )
        self._stack.append((menu, 0))
        self._scroll_tick = 0
        self._nav_at = time.monotonic()
        self.refresh()

    def select(self, ctx: ActionContext) -> tuple[str, str] | None:
        """Handle long-press Select on the active item.

        Returns `(line0, line1)` to display, or `None` if an action handled output.
        """
        if time.monotonic() - self._nav_at < self.select_cooldown:
            log.info("Ignoring SELECT during post-navigation cooldown")
            return self.render()

        item = self.current_item
        if isinstance(item, SubMenu):
            self.push(item)
            return self.render()

        if isinstance(item, BackItem):
            self.pop()
            return self.render()

        if isinstance(item, ActionItem):
            self._nav_at = time.monotonic()
            item.action_fn(ctx)
            return None

        # StatItem: force immediate refresh
        self._scroll_tick = 0
        self.refresh()
        return self.render()

    def refresh(self) -> None:
        """Re-evaluate the active item's dynamic title and value."""
        item = self.current_item
        try:
            if isinstance(item, StatItem):
                res = item.value_fn()
                if isinstance(res, tuple):
                    self._cached_title, self._cached_value = res
                else:
                    self._cached_title = item.title
                    self._cached_value = res
            elif isinstance(item, SubMenu):
                self._cached_title = item.title
                self._cached_value = item.summary_fn() if item.summary_fn else "Hold to Open"
            elif isinstance(item, ActionItem):
                self._cached_title = item.title
                self._cached_value = item.subtitle
            elif isinstance(item, BackItem):
                self._cached_title = item.title
                self._cached_value = item.subtitle
        except Exception as exc:  # pragma: no cover
            log.exception("Failed evaluating menu item '%s': %s", item.title, exc)
            self._cached_title = item.title
            self._cached_value = f"Err:{str(exc)[: self.width - 4]}"

    def render(self) -> tuple[str, str]:
        """Return `(line0, line1)` formatted for the LCD."""
        menu = self.current_menu
        total = len(menu.items)
        prefix = f"{menu.prefix} " if menu.prefix else ""
        header = f"{prefix}{self.current_index + 1}/{total} "
        title = self._cached_title[: max(0, self.width - len(header))]
        line0 = f"{header}{title}"
        line1 = scroll_window(self._cached_value, self.width, self._scroll_tick)
        return (line0, line1)
