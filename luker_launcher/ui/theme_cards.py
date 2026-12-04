"""主题卡片的悬停颜色、事件绑定和过渡动画。"""

from __future__ import annotations

import contextlib
import tkinter as tk
from collections.abc import Callable

import customtkinter as ctk

from luker_launcher.theme import mix_color
from luker_launcher.ui.elevation import ELEVATION_1, ELEVATION_4, ElevatedSurface
from luker_launcher.ui.motion import StepTicker, standard_decelerate
from luker_launcher.ui.tokens import MOTION_MATERIAL_INTERVAL_MS, MOTION_MATERIAL_STEPS


def bind_click_recursive(widget: tk.Misc, callback: Callable[[tk.Event], None]) -> None:
    """把点击绑定到控件及其所有后代，避免控件层级加深后漏绑。"""
    widget.bind('<Button-1>', callback)
    for child in widget.winfo_children():
        bind_click_recursive(child, callback)


def bind_hover_recursive(
    widget: tk.Misc,
    on_enter: Callable[[tk.Event], None],
    on_leave: Callable[[tk.Event], None],
) -> None:
    """把悬停事件绑定到控件及其所有后代，避免子控件打断卡片状态。"""
    widget.bind('<Enter>', on_enter, add='+')
    widget.bind('<Leave>', on_leave, add='+')
    for child in widget.winfo_children():
        bind_hover_recursive(child, on_enter, on_leave)


def theme_card_hover_colors(
    colors: dict[str, str],
    selected: bool,
    progress: float,
) -> tuple[str, str]:
    """返回主题卡片悬停过渡中的底色和边框颜色。"""
    factor = max(0.0, min(1.0, progress))
    fill = mix_color(colors['card'], colors['card_hover'], factor)
    border = colors['accent'] if selected else mix_color(colors['border'], colors['accent'], factor)
    return fill, border


class _ThemeCardHighlight:
    """单张主题卡片的颜色高亮；悬停不改变卡片几何和图片。"""

    def __init__(
        self,
        window: tk.Misc,
        card: ctk.CTkFrame,
        colors: dict[str, str],
        selected: bool,
        *,
        surface: ElevatedSurface | None = None,
    ) -> None:
        self._window = window
        self._card = card
        self._colors = colors
        self._selected = selected
        self._surface = surface
        self.progress = 0
        self.target = 0
        self._ticker: StepTicker | None = None

    def enter(self, _event: tk.Event | None = None) -> None:
        if self._surface is not None:
            self._surface.set_elevation(ELEVATION_4)
        self._set_target(MOTION_MATERIAL_STEPS)

    def leave(self, _event: tk.Event | None = None) -> None:
        if self._surface is not None:
            self._surface.set_elevation(ELEVATION_1)
        self._set_target(0)

    def set_selected(self, selected: bool) -> None:
        """只更新选中描边，保留悬停进度和进行中的颜色动画。"""
        self._selected = selected
        self._apply()

    def cancel(self) -> None:
        if self._ticker is not None:
            self._ticker.cancel()
            self._ticker = None

    def _set_target(self, target: int) -> None:
        self.target = target
        self.cancel()
        if self.progress == target:
            return
        start = self.progress
        self._ticker = StepTicker(
            self._window,
            steps=abs(target - start),
            interval_ms=MOTION_MATERIAL_INTERVAL_MS,
            on_step=lambda progress: self._advance(start, target, progress),
        )
        self._ticker.start(immediate=False)

    def _advance(self, start: int, target: int, progress: float) -> None:
        eased = standard_decelerate(progress)
        self.progress = round(start + (target - start) * eased)
        self._apply()

    def _apply(self) -> None:
        fill, border = theme_card_hover_colors(
            self._colors,
            self._selected,
            self.progress / MOTION_MATERIAL_STEPS,
        )
        if self._surface is not None:
            self._surface.set_fill_color(fill)
        else:
            with contextlib.suppress(tk.TclError):
                self._card.configure(fg_color=fill)
        with contextlib.suppress(tk.TclError):
            self._card.configure(border_color=border)
