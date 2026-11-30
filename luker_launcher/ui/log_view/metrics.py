"""日志窗口的尺寸与滚动辅助函数。"""

from __future__ import annotations

from luker_launcher.ui import ctk_adapter


def fit_character_size(
    native_size: tuple[int, int],
    panel_width: int,
    panel_height: int,
    padding: int,
) -> tuple[int, int]:
    """在内边距内等比缩放角色立绘，尽量填满右侧面板。"""
    native_width, native_height = native_size
    if native_width <= 0 or native_height <= 0:
        return (1, 1)

    available_width = max(1, panel_width - padding * 2)
    available_height = max(1, panel_height - padding * 2)
    scale = min(available_width / native_width, available_height / native_height)
    return (
        max(1, round(native_width * scale)),
        max(1, round(native_height * scale)),
    )


def scrollbar_visible(first: float, last: float) -> bool:
    """内容超出可视区域时才显示滚动条。"""
    return first > 0.0 or last < 1.0


def widget_scaling(widget: object) -> float:
    """返回控件缩放系数；Tk 的 winfo_* 是物理像素，CTkImage 尺寸是逻辑像素。"""
    return ctk_adapter.get_widget_scaling(widget)
