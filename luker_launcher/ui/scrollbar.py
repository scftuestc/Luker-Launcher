"""滑块长度有上限的垂直滚动条；内容比例与视觉比例分开。"""

from __future__ import annotations

from typing import Any

import customtkinter as ctk

from luker_launcher.ui.ctk_adapter import CtkScrollbarAdapter
from luker_launcher.ui.tokens import (
    SCROLLBAR_CORNER_RADIUS,
    SCROLLBAR_THUMB_MAX_LENGTH,
    SCROLLBAR_WIDTH,
)


def bounded_thumb_geometry(
    first: float,
    last: float,
    track_length: float,
    scale: float,
    maximum_length: int = SCROLLBAR_THUMB_MAX_LENGTH,
    minimum_length: int = 20,
) -> tuple[float, float]:
    """返回滑块在轨道内的像素起止点；内容比例决定长度，最大长度只限制显示。"""
    if track_length <= 0:
        return 0.0, 0.0
    first, last = max(0.0, min(1.0, first)), max(0.0, min(1.0, last))
    if last - first >= 1.0:
        return 0.0, track_length
    if last <= first:
        return 0.0, min(track_length, minimum_length * scale)
    natural_length = (last - first) * track_length
    thumb_length = min(
        max(natural_length, minimum_length * scale),
        maximum_length * scale,
        track_length,
    )
    if last >= 1.0:
        start = track_length - thumb_length
    else:
        travel = track_length - thumb_length
        start = travel * first / (1.0 - (last - first))
    return start, start + thumb_length


def thumb_center_to_fraction(center: float, thumb_length: float, track_length: float) -> float:
    """将滑块中心映射为真实滚动起点，端点对应首尾位置。"""
    travel = track_length - thumb_length
    if travel <= 0:
        return 0.0
    return max(0.0, min(1.0, (center - thumb_length / 2) / travel))


class BoundedScrollbar(ctk.CTkScrollbar):
    """只覆盖垂直滑块几何和拖动；其他绘制/事件仍由 CTk 处理。"""

    _start_value: float
    _end_value: float

    def __init__(
        self,
        master: Any,
        *args: object,
        maximum_thumb_length: int = SCROLLBAR_THUMB_MAX_LENGTH,
        **kwargs: object,
    ) -> None:
        kwargs.setdefault('width', SCROLLBAR_WIDTH)
        kwargs.setdefault('corner_radius', SCROLLBAR_CORNER_RADIUS)
        kwargs.setdefault('border_spacing', 0)
        super().__init__(master, *args, **kwargs)
        self._adapter = CtkScrollbarAdapter(self)
        self._maximum_thumb_length = max(1, maximum_thumb_length)
        self._minimum_thumb_length = int(self.cget('minimum_pixel_length'))
        self._motion_center_offset = 0.0
        self._draw()

    def _thumb_geometry(self) -> tuple[float, float]:
        return bounded_thumb_geometry(
            self._start_value,
            self._end_value,
            self._adapter.track_length(),
            self._adapter.widget_scaling(),
            self._maximum_thumb_length,
            self._minimum_thumb_length,
        )

    def _draw(self, no_color_updates: bool = False) -> None:
        adapter = self.__dict__.get('_adapter')
        if adapter is None or not adapter.supported:
            super()._draw(no_color_updates)
            return
        start, end = self._thumb_geometry()
        track_length = self._adapter.track_length()
        visual_range = (start / track_length, end / track_length) if track_length else (0.0, 1.0)
        self._adapter.draw_thumb(*visual_range, maximum_length=self._maximum_thumb_length)

    def _clicked_scrollbar(self, event: Any) -> None:
        if not self._adapter.supported:
            super()._clicked_scrollbar(event)
            return
        pointer = self._adapter.pointer_fraction(event.y)
        center = self._thumb_center()
        self._motion_center_offset = center - pointer

    def _thumb_center(self) -> float:
        start, end = self._thumb_geometry()
        track_length = self._adapter.track_length()
        return (start + end) / 2 / track_length if track_length else 0.0

    def _on_motion(self, event: Any) -> None:
        if not self._adapter.supported:
            super()._on_motion(event)
            return
        pointer = self._adapter.pointer_fraction(event.y)
        track_length = self._adapter.track_length()
        start, end = self._thumb_geometry()
        center = (pointer + self._motion_center_offset) * track_length
        first = thumb_center_to_fraction(center, end - start, track_length)
        visible = self._end_value - self._start_value
        self._start_value = first
        self._end_value = first + visible
        self._draw()
        if self._command is not None:
            self._command('moveto', self._start_value)

    def _clicked(self, event: Any) -> None:
        if not self._adapter.supported:
            super()._clicked(event)
            return
        self._motion_center_offset = 0.0
        self._on_motion(event)

    def configure(self, require_redraw: bool = False, **kwargs: object) -> None:
        super().configure(require_redraw=require_redraw, **kwargs)
