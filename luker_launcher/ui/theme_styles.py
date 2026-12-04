"""按视图管理控件主题样式与调色板过渡，不持有配置或业务状态。"""

from __future__ import annotations

import contextlib
import tkinter as tk
from collections.abc import Callable
from typing import Any, Protocol, runtime_checkable

from luker_launcher.theme import ThemeColorKey
from luker_launcher.ui.buttons import ButtonRole, apply_button_style, button_colors
from luker_launcher.ui.motion import StepTicker, ease_in_out_cubic, fade_palette
from luker_launcher.ui.tokens import MOTION_FADE_INTERVAL_MS, MOTION_THEME_FADE_MS

Palette = dict[str, str]


@runtime_checkable
class StyledWidget(Protocol):
    def configure(self, **kwargs: Any) -> object: ...


class ThemeStyleRegistry:
    """登记一个视图存活期内的控件样式；销毁控件由所属视图统一清理。"""

    def __init__(self) -> None:
        self._bindings: list[tuple[tk.Misc, dict[str, ThemeColorKey]]] = []
        self._buttons: list[tuple[tk.Misc, ButtonRole]] = []
        self._callbacks: list[Callable[[Palette], None]] = []

    @property
    def bindings(self) -> list[tuple[tk.Misc, dict[str, ThemeColorKey]]]:
        return self._bindings

    @property
    def buttons(self) -> list[tuple[tk.Misc, ButtonRole]]:
        return self._buttons

    def bind(self, widget: tk.Misc, **options: ThemeColorKey) -> None:
        self._bindings.append((widget, options))

    def register_button(self, widget: tk.Misc, role: ButtonRole) -> None:
        self._buttons.append((widget, role))

    def register(self, callback: Callable[[Palette], None]) -> None:
        self._callbacks.append(callback)

    def apply(self, palette: Palette) -> None:
        for widget, options in self._bindings:
            with contextlib.suppress(tk.TclError):
                widget.configure(**{option: palette[key] for option, key in options.items()})
        for widget, role in self._buttons:
            with contextlib.suppress(tk.TclError):
                apply_button_style(widget, **button_colors(role, palette))
        for callback in self._callbacks:
            with contextlib.suppress(tk.TclError):
                callback(palette)

        # CTk 在创建透明子控件时缓存父背景；用公开 bg_color 同步整棵控件树。
        for widget, _options in self._bindings:
            self._sync_transparent_children(widget)

    @staticmethod
    def _sync_transparent_children(widget: tk.Misc) -> None:
        try:
            children = widget.winfo_children()
            background = widget.cget('fg_color')
        except (tk.TclError, ValueError, TypeError, AttributeError):
            return
        if not isinstance(background, str):
            background = 'transparent'
        for child in children:
            styled_child = child if isinstance(child, StyledWidget) else None
            if styled_child is not None:
                with contextlib.suppress(tk.TclError, ValueError):
                    styled_child.configure(bg_color=background)
            ThemeStyleRegistry._sync_transparent_children(child)


class ThemeTransition:
    """把当前实际色板过渡到最新目标；昂贵刷新只在最终目标执行。"""

    def __init__(
        self,
        widget: tk.Misc,
        *,
        apply_frame: Callable[[Palette], None],
        finish: Callable[[], None],
    ) -> None:
        self._widget = widget
        self._apply_frame = apply_frame
        self._finish = finish
        self._ticker: StepTicker | None = None
        self._start: Palette | None = None
        self._target: Palette | None = None

    @property
    def running(self) -> bool:
        return self._ticker is not None and self._ticker.running

    def start(self, current: Palette, target: Palette) -> None:
        self.cancel()
        self._start = dict(current)
        self._target = dict(target)
        steps = max(1, round(MOTION_THEME_FADE_MS / MOTION_FADE_INTERVAL_MS))
        self._ticker = StepTicker(
            self._widget,
            steps=steps,
            interval_ms=MOTION_FADE_INTERVAL_MS,
            on_step=self._step,
            on_done=self._finish_latest,
        )
        self._ticker.start()

    def _step(self, progress: float) -> None:
        if self._start is None or self._target is None:
            return
        self._apply_frame(fade_palette(self._start, self._target, ease_in_out_cubic(progress)))

    def _finish_latest(self) -> None:
        target = self._target
        self._ticker = None
        self._start = None
        self._target = None
        if target is not None:
            self._apply_frame(target)
        self._finish()

    def cancel(self) -> None:
        if self._ticker is not None:
            self._ticker.cancel()
        self._ticker = None
        self._start = None
        self._target = None
