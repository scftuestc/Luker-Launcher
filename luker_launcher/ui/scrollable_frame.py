"""带全局滚动绑定清理的 CTkScrollableFrame。"""

from __future__ import annotations

import contextlib
import tkinter as tk
from collections.abc import Callable

import customtkinter as ctk

from luker_launcher.ui.ctk_adapter import replace_vertical_scrollbar
from luker_launcher.ui.scrollbar import BoundedScrollbar
from luker_launcher.ui.tokens import RADIUS_0


# CTkScrollableFrame 通过 bind_all 注册全局滚轮/Shift 事件；CTk 6.0 销毁时
# 不会解绑，旧控件树会被 root 的绑定脚本一直引用。这里只清理本控件注册的
# 回调，避免影响其他滚动区域。
def remove_binding_script(script: str, funcid: str) -> str:
    """从 root 的 "all" 绑定脚本中删除指定回调行。"""
    if not script or funcid not in script:
        return script
    return '\n'.join(line for line in script.splitlines() if funcid not in line)


class _TrackedScrollableFrame(ctk.CTkScrollableFrame):
    """记录并清理自身全局滚动绑定的 CTkScrollableFrame。"""

    def __init__(self, *args: object, **kwargs: object) -> None:
        self._global_bindings: list[tuple[str, str]] = []
        super().__init__(*args, **kwargs)
        replace_vertical_scrollbar(self, BoundedScrollbar, corner_radius=RADIUS_0)

    def bind_all(
        self,
        sequence: str | None = None,
        func: Callable[[tk.Event], object] | str | None = None,
        add: bool | str | None = None,
    ) -> str | None:
        funcid = super().bind_all(sequence, func, add)
        if isinstance(sequence, str) and callable(func) and isinstance(funcid, str):
            self._global_bindings.append((sequence, funcid))
        return funcid

    def cleanup_scroll_bindings(self) -> None:
        """从 root 的 "all" 绑定中移除本控件注册的回调。"""
        for sequence, funcid in self._global_bindings:
            with contextlib.suppress(tk.TclError):
                script = str(self.tk.call('bind', 'all', sequence))
                updated = remove_binding_script(script, funcid)
                if updated != script:
                    self.tk.call('bind', 'all', sequence, updated)
        self._global_bindings.clear()

    def destroy(self) -> None:
        self.cleanup_scroll_bindings()
        super().destroy()
