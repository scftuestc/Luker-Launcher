"""无边框固定尺寸根窗口的初始定尺与跨屏 DPI 适配。"""

import tkinter as tk

from luker_launcher.ui.dpi import (
    get_monitor_info,
    plan_window_placement,
    refit_window_to_monitor,
    sync_window_scaling,
)
from luker_launcher.ui.tokens import (
    SCREEN_MARGIN_MAIN,
    WINDOW_MAIN_HEIGHT,
    WINDOW_MAIN_MIN_HEIGHT,
    WINDOW_MAIN_MIN_WIDTH,
    WINDOW_MAIN_WIDTH,
)

# 窗口的初始尺寸和最小尺寸（CTk 逻辑像素）
DEFAULT_WIDTH = WINDOW_MAIN_WIDTH
DEFAULT_HEIGHT = WINDOW_MAIN_HEIGHT
MIN_WIDTH = WINDOW_MAIN_MIN_WIDTH
MIN_HEIGHT = WINDOW_MAIN_MIN_HEIGHT
# 距离工作区边缘的留白（物理像素）
SCREEN_MARGIN = SCREEN_MARGIN_MAIN


class WindowResizer:
    """维护固定尺寸无边框根窗口的几何：初始定尺和跨屏适配。"""

    def __init__(
        self,
        window: tk.Tk,
        *,
        width: int = DEFAULT_WIDTH,
        height: int = DEFAULT_HEIGHT,
        min_width: int = MIN_WIDTH,
        min_height: int = MIN_HEIGHT,
        margin: int = SCREEN_MARGIN,
    ) -> None:
        self._window = window
        self._width = width
        self._height = height
        self._min_width = min_width
        self._min_height = min_height
        self._margin = margin

        self._monitor_signature: tuple[int, int, int, int, int] | None = None
        self._pending_fit = False

    def apply_initial_geometry(self) -> None:
        """按主屏工作区设置初始尺寸并居中。"""
        monitor = get_monitor_info()
        scale = sync_window_scaling(self._window, monitor.scale)
        placement = plan_window_placement(
            self._width,
            self._height,
            monitor,
            scale,
            margin=self._margin,
            minimum=(self._min_width, self._min_height),
        )
        self._window.geometry(placement.geometry)
        self._window.minsize(placement.logical_width, placement.logical_height)
        self._window.maxsize(placement.logical_width, placement.logical_height)
        self._monitor_signature = monitor.signature()

    def bind_events(self) -> None:
        """绑定跨屏适配所需的窗口事件。"""
        self._window.bind('<Configure>', self._on_configure, add='+')

    def fit_to_current_monitor(self) -> None:
        """移动到不同 DPI 的显示器后重新限制尺寸和位置。"""
        if not self._window.winfo_exists() or not self._window.winfo_viewable():
            return

        result = refit_window_to_monitor(
            self._window,
            width=self._width,
            height=self._height,
            margin=self._margin,
            signature=self._monitor_signature,
            minimum=(self._min_width, self._min_height),
        )
        if result is None:
            return

        self._monitor_signature = result.signature
        placement = result.placement
        # 固定窗口：最小和最大尺寸锁到当前显示器上的实际尺寸
        self._window.minsize(placement.logical_width, placement.logical_height)
        self._window.maxsize(placement.logical_width, placement.logical_height)

    def _on_configure(self, event: tk.Event) -> None:
        # 合并拖动过程中连续的 Configure 事件，空闲时只检查一次显示器
        if event.widget is self._window and not self._pending_fit:
            self._pending_fit = True
            self._window.after_idle(self._fit_once)

    def _fit_once(self) -> None:
        self._pending_fit = False
        self.fit_to_current_monitor()
