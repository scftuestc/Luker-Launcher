"""日志渲染缓冲与颜色标签。"""

import datetime
import tkinter as tk
import tkinter.font as tkfont
from collections.abc import Callable, Mapping

import customtkinter as ctk

from luker_launcher.log.classify import get_tag_for_line
from luker_launcher.log.window import WindowEntry, preview_entry
from luker_launcher.theme import mix_color

_TAG_COLOR_KEYS = {
    'time': 'text_muted',
    'info': 'info',
    'success': 'success',
    'error': 'error',
    'warn': 'warning',
    'accent': 'accent',
    'dim': 'text_dim',
}


def measure_log_indent(textbox: tk.Text) -> int:
    """返回与 "[00:00:00] " 时间戳前缀等宽的像素缩进。"""
    try:
        font = tkfont.Font(root=textbox, font=textbox.cget("font"))
        return font.measure("[00:00:00] ")
    except (AttributeError, TypeError, ValueError, tk.TclError):
        return 0


def configure_log_tags(
    textbox: tk.Text,
    colors: Mapping[str, str],
    *,
    body_indent: int | None = None,
) -> None:
    """把日志级别映射到文本标签颜色，并为换行正文设置悬挂缩进。"""
    for tag, color_key in _TAG_COLOR_KEYS.items():
        textbox.tag_configure(tag, foreground=colors[color_key])
    textbox.tag_configure('separator', foreground=colors['accent'], elide=False)
    textbox.tag_configure('long_log', foreground=colors['text_muted'], underline=True)
    indent = measure_log_indent(textbox) if body_indent is None else body_indent
    if indent > 0:
        textbox.tag_configure('body', lmargin1=0, lmargin2=indent)
    if 'card' in colors and 'text' in colors:
        textbox.tag_configure(
            'error_reveal',
            background=mix_color(colors['card'], colors['error'], 0.35),
            foreground=colors['text'],
        )


class LogDisplay:
    """按有界窗口的 ID 顺序绘制，Text 行号只作即时定位。"""

    def __init__(
        self,
        get_textbox: Callable[[], tk.Text],
        count_label: ctk.CTkLabel,
    ) -> None:
        self._get_textbox = get_textbox
        self._count_label = count_label
        self.last_timestamp: datetime.datetime | None = None
        self.count = 0
        self.entry_ids: list[int] = []
        self.entry_lines: list[int] = []
        self._entries: dict[int, WindowEntry] = {}
        self.display_bytes = 0
        self.last_folded_entry: WindowEntry | None = None

    def reset(self) -> None:
        """清空窗口的临时 Text 状态，不分配或复用日志 ID。"""
        self.last_timestamp = None
        self.entry_ids.clear()
        self.entry_lines.clear()
        self._entries.clear()
        self.display_bytes = 0
        self.last_folded_entry = None
        tb = self._get_textbox()
        tb.configure(state="normal")
        tb.delete("1.0", "end")
        tb.configure(state="disabled")

    def append(
        self,
        entries: list[WindowEntry],
        *,
        auto_scroll: bool,
        count: int,
    ) -> None:
        """只向末尾追加尚未显示的日志；调用方负责旧头部裁剪。"""
        if not entries:
            self._update_state([], count)
            return
        tb = self._get_textbox()
        tb.configure(state="normal")
        for entry in entries:
            if entry.id in self.entry_ids:
                continue
            before = int(tb.index('end-1c').split('.')[0])
            self._insert_entry(tb, entry)
            self.entry_ids.append(entry.id)
            self._entries[entry.id] = entry
            self.entry_lines.append(int(tb.index('end-1c').split('.')[0]) - before)
            self.display_bytes += entry.display_bytes
        tb.configure(state="disabled")
        if auto_scroll:
            tb.see("end")
        self._update_state(entries, count)

    def apply_window(
        self,
        entries: list[WindowEntry],
        *,
        count: int,
        auto_scroll: bool,
        anchor_id: int | None = None,
        at_end: bool = False,
    ) -> None:
        """保留共同前缀，只删除旧头部并追加新尾部；不连续时替换有界窗口。"""
        target_ids = [entry.id for entry in entries]
        if anchor_id is not None or at_end or not self.entry_ids:
            self.render(entries, count=count, anchor_id=anchor_id, at_end=at_end)
            return
        removed = 0
        found = False
        for candidate in range(len(self.entry_ids) + 1):
            remaining = self.entry_ids[candidate:]
            if remaining == target_ids[: len(remaining)]:
                removed = candidate
                found = True
                break
        if not found:
            self.render(entries, count=count)
            return
        if removed:
            self._remove_prefix(removed)
        self.append(entries[len(self.entry_ids) :], auto_scroll=False, count=count)
        if auto_scroll:
            self._get_textbox().see('end')

    def _remove_prefix(self, count: int) -> None:
        """按完整日志块删除头部，一次 Tk 调用处理整批布局。"""
        removed_lines = sum(self.entry_lines[:count])
        tb = self._get_textbox()
        tb.configure(state='normal')
        if removed_lines:
            tb.delete('1.0', f'{removed_lines + 1}.0')
        tb.configure(state='disabled')
        self.display_bytes -= sum(
            entry.display_bytes
            for entry_id in self.entry_ids[:count]
            if (entry := self._entries.get(entry_id)) is not None
        )
        for entry_id in self.entry_ids[:count]:
            self._entries.pop(entry_id, None)
        del self.entry_ids[:count]
        del self.entry_lines[:count]
        self.last_timestamp = None

    def text_position(self, entry_id: int, column: int = 0) -> tuple[str, str] | None:
        """Text 行号即时计算，包含时间分隔线，不跨窗口缓存。"""
        if entry_id not in self.entry_ids:
            return None
        index = self.entry_ids.index(entry_id)
        line = sum(self.entry_lines[:index]) + 1
        return f'{line}.{column + 11}', f'{line}.end'

    def render(
        self,
        entries: list[WindowEntry],
        *,
        count: int,
        anchor_id: int | None = None,
        at_end: bool = False,
    ) -> None:
        """有界替换当前窗口，并按 ID 恢复锚点或回到末尾。"""
        self.reset()
        self.append(entries, auto_scroll=False, count=count)
        tb = self._get_textbox()
        if anchor_id is not None:
            position = self.text_position(anchor_id)
            if position is not None:
                tb.see(position[0])
        elif at_end:
            tb.see('end')

    def _insert_entry(self, tb: tk.Text, entry: WindowEntry) -> None:
        ts = entry.timestamp.strftime("%H:%M:%S")
        tag = get_tag_for_line(entry.text)
        if (
            self.last_timestamp is not None
            and (entry.timestamp - self.last_timestamp).total_seconds() >= 60
        ):
            tb.insert("end", "\n")
            tb.insert("end", "─" * 40 + "\n", "separator")
        self.last_timestamp = entry.timestamp
        # 每条日志自己携带换行；窗口 ID 映射不依赖时间分隔线
        tb.insert("end", f"[{ts}] ", ("time", "body"))
        body_start = tb.index("end-1c")
        tb.insert("end", f"{entry.preview}\n", (tag, "body"))
        if entry.folded:
            tb.tag_add('long_log', f'{body_start} linestart', f'{body_start} lineend')

    def _update_state(self, entries: list[WindowEntry], count: int) -> None:
        self.count = count
        self.last_folded_entry = next((entry for entry in reversed(entries) if entry.folded), None)
        self._update_count_label()

    def _update_count_label(self) -> None:
        self._count_label.configure(text=f"{self.count} 条日志")


# 小范围测试仍可直接验证预览；生产路径只接受 WindowEntry
__all__ = ['LogDisplay', 'configure_log_tags', 'measure_log_indent', 'preview_entry']
