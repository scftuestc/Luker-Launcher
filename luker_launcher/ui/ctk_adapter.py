"""CustomTkinter 私有绘制接口的唯一适配层。

CTkSwitch 的滑块动画依赖 _canvas、_draw_engine 等私有属性；
集中在这里后，升级 CustomTkinter 时只需要回归本文件。
缺少私有接口时 supported 为 False，调用方退化为无动画切换。
"""

from __future__ import annotations

import tkinter as tk
from typing import Any

import customtkinter as ctk

_REQUIRED_ATTRIBUTES = (
    '_canvas',
    '_draw_engine',
    '_switch_width',
    '_switch_height',
    '_corner_radius',
    '_border_width',
    '_button_length',
    '_apply_widget_scaling',
)


def get_textbox(widget: Any) -> Any:
    """返回 CTkTextbox 内部 Text 控件；升级 CTk 时只回归这里。"""
    return widget._textbox


def get_widget_scaling(widget: Any) -> float:
    """返回 CTk 控件的逻辑缩放；私有方法不可用时回退 1.0。"""
    getter = getattr(widget, '_get_widget_scaling', None)
    if not callable(getter):
        return 1.0
    try:
        scale = float(getter())
    except (AttributeError, TypeError, ValueError, tk.TclError):
        return 1.0
    return scale if scale > 0 else 1.0


def get_window_dpi_scaling(window: Any) -> float:
    """读取 CTk 为窗口缓存的 DPI 缩放。"""
    return ctk.ScalingTracker.get_window_dpi_scaling(window)


def clear_geometry_manager_call(widget: Any) -> None:
    """清除 CTk 记录的 grid 参数，避免缩放变化时把隐藏控件重新 grid。"""
    if hasattr(widget, '_last_geometry_manager_call'):
        widget._last_geometry_manager_call = None


def set_window_scaling_cache(window: Any, scale: float) -> bool:
    """更新 CTk 的窗口缩放缓存；返回是否发生变化。"""
    tracker = ctk.ScalingTracker
    if tracker.window_dpi_scaling_dict.get(window) == scale:
        return False
    tracker.window_dpi_scaling_dict[window] = scale
    tracker.update_scaling_callbacks_for_window(window)
    return True


def discard_window_scaling_cache(window: Any) -> None:
    """移除已销毁窗口的缩放缓存。"""
    ctk.ScalingTracker.window_dpi_scaling_dict.pop(window, None)


class CtkButtonPressAdapter:
    """集中处理 CTkButton 按压高光的画布与文字标签。"""

    def __init__(self, button: ctk.CTkButton) -> None:
        self._button = button
        self._canvas: Any = getattr(button, '_canvas', None)
        self._labels = [
            label
            for label in (
                getattr(button, '_text_label', None),
                getattr(button, '_image_label', None),
            )
            if label is not None
        ]
        self._supported = self._canvas is not None and callable(
            getattr(button, '_apply_appearance_mode', None)
        )

    @property
    def supported(self) -> bool:
        return self._supported

    def apply(self, color: str) -> None:
        """把内部按钮面换成按压高光色；描边和文字保持不变。"""
        if not self._supported:
            return
        try:
            resolved = self._button._apply_appearance_mode(color)
            self._canvas.itemconfig('inner_parts', fill=resolved, outline=resolved)
            for label in self._labels:
                label.configure(bg=resolved)
        except (AttributeError, tk.TclError):
            return

    def restore(self, inside: bool) -> None:
        """让 CTk 自己恢复底色；指针仍在按钮内时回到 hover 状态。"""
        if not self._supported:
            return
        try:
            self._button._on_leave()
            if inside:
                self._button._on_enter()
        except (AttributeError, tk.TclError):
            return


class CtkScrollbarAdapter:
    """集中处理 CTk 垂直滚动条的绘制、物理坐标与颜色刷新。"""

    def __init__(self, scrollbar: ctk.CTkScrollbar) -> None:
        self._scrollbar = scrollbar
        self._canvas: Any = getattr(scrollbar, '_canvas', None)
        self._draw_engine: Any = getattr(scrollbar, '_draw_engine', None)
        self._supported = (
            self._canvas is not None
            and self._draw_engine is not None
            and all(
                hasattr(scrollbar, name)
                for name in (
                    '_current_height',
                    '_border_spacing',
                    '_hover',
                    '_hover_state',
                    '_corner_radius',
                    '_orientation',
                    '_fg_color',
                    '_bg_color',
                    '_button_color',
                    '_button_hover_color',
                )
            )
        )

    @property
    def supported(self) -> bool:
        return self._supported

    def track_length(self) -> float:
        """返回物理像素高度；与鼠标事件坐标使用同一单位。"""
        scrollbar = self._scrollbar
        return scrollbar._apply_widget_scaling(
            scrollbar._current_height - 2 * scrollbar._border_spacing
        )

    def widget_scaling(self) -> float:
        return get_widget_scaling(self._scrollbar)

    def pointer_fraction(self, pointer: float) -> float:
        length = self.track_length()
        if length <= 0:
            return 0.0
        spacing = self._scrollbar._apply_widget_scaling(self._scrollbar._border_spacing)
        return (pointer - spacing) / length

    def draw_thumb(self, start: float, end: float, *, maximum_length: int) -> None:
        """按视觉比例绘制，再把真实内容比例写回供滚动事件使用。"""
        if not self._supported or self._scrollbar._orientation != 'vertical':
            return
        scrollbar = self._scrollbar
        first, last = scrollbar._start_value, scrollbar._end_value
        scrollbar._start_value, scrollbar._end_value = start, end
        scrollbar._minimum_pixel_length = maximum_length
        try:
            requires_recoloring = self._draw_engine.draw_rounded_scrollbar(
                scrollbar._apply_widget_scaling(scrollbar._current_width),
                scrollbar._apply_widget_scaling(scrollbar._current_height),
                scrollbar._apply_widget_scaling(scrollbar._corner_radius),
                scrollbar._apply_widget_scaling(scrollbar._border_spacing),
                start,
                end,
                scrollbar._orientation,
            )
        finally:
            scrollbar._start_value, scrollbar._end_value = first, last
        self._refresh_colors(requires_recoloring)

    def _refresh_colors(self, requires_recoloring: bool) -> None:
        scrollbar = self._scrollbar
        color = (
            scrollbar._button_hover_color
            if scrollbar._hover_state and scrollbar._hover
            else scrollbar._button_color
        )
        color = scrollbar._apply_appearance_mode(color)
        self._canvas.itemconfig('scrollbar_parts', fill=color, outline=color)
        background = scrollbar._apply_appearance_mode(scrollbar._bg_color)
        if scrollbar._fg_color == 'transparent':
            self._canvas.configure(bg=background)
            self._canvas.itemconfig('border_parts', fill=background, outline=background)
        else:
            track = scrollbar._apply_appearance_mode(scrollbar._fg_color)
            self._canvas.configure(bg=track)
            self._canvas.itemconfig('border_parts', fill=track, outline=track)
        # 交给 Tk 正常绘制周期；滚动回调不能强制处理整棵控件树的空闲布局

    def configure(self, **options: object) -> None:
        self._scrollbar.configure(**options)


def replace_vertical_scrollbar(
    frame: ctk.CTkScrollableFrame,
    scrollbar_type: type[ctk.CTkScrollbar],
    **options: object,
) -> ctk.CTkScrollbar:
    """替换 CTkScrollableFrame 的内部垂直滚动条，保留画布与原布局。"""
    previous = frame._scrollbar
    grid_options = previous.grid_info()
    replacement = scrollbar_type(
        previous.master,
        orientation='vertical',
        command=frame._parent_canvas.yview,
        fg_color=previous.cget('fg_color'),
        button_color=previous.cget('button_color'),
        button_hover_color=previous.cget('button_hover_color'),
        **options,
    )
    frame._parent_canvas.configure(yscrollcommand=replacement.set)
    previous.destroy()
    frame._scrollbar = replacement
    replacement.grid(**grid_options)
    return replacement


class CtkSwitchAdapter:
    """封装 CTkSwitch 私有画布和绘制引擎访问。"""

    def __init__(self, switch: ctk.CTkSwitch) -> None:
        self._switch = switch
        self._canvas: Any = getattr(switch, '_canvas', None)
        self._draw_engine: Any = getattr(switch, '_draw_engine', None)
        self._supported = (
            self._canvas is not None
            and self._draw_engine is not None
            and all(hasattr(switch, name) for name in _REQUIRED_ATTRIBUTES)
        )

    @property
    def supported(self) -> bool:
        return self._supported

    def set_track_colors(self, off: str, on: str) -> None:
        """更新轨道关闭/开启颜色。"""
        if not self._supported:
            return
        self._canvas.itemconfig('inner_parts', fill=off, outline=off)
        self._canvas.itemconfig('progress_parts', fill=on, outline=on)

    def draw_slider(self, progress: float, thumb_color: str) -> None:
        """按 0..1 的进度重绘滑块位置和填充色。"""
        if not self._supported:
            return
        switch = self._switch
        self._canvas.itemconfig('slider_parts', fill=thumb_color, outline=thumb_color)
        self._draw_engine.draw_rounded_slider_with_border_and_button(
            switch._apply_widget_scaling(switch._switch_width),
            switch._apply_widget_scaling(switch._switch_height),
            switch._apply_widget_scaling(switch._corner_radius),
            switch._apply_widget_scaling(switch._border_width),
            switch._apply_widget_scaling(switch._button_length),
            switch._apply_widget_scaling(switch._corner_radius),
            progress,
            'w',
        )
