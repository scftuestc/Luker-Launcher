"""日志渲染缓冲与颜色标签。"""

import datetime
import tkinter as tk
import tkinter.font as tkfont
from collections import deque
from collections.abc import Callable, Mapping, Sequence

import customtkinter as ctk

from luker_launcher.log.classify import get_tag_for_line
from luker_launcher.log.store import MAX_LOG_BYTES, MAX_LOG_ENTRIES, LogEntry
from luker_launcher.theme import mix_color
from luker_launcher.ui.log_view.formatting import fold_long_log_text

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
    """维护 Text 控件中每条日志占用的行数/字节数，并按上限裁剪。"""

    def __init__(
        self,
        get_textbox: Callable[[], tk.Text],
        count_label: ctk.CTkLabel,
    ) -> None:
        self._get_textbox = get_textbox
        self._count_label = count_label
        self.entry_lines: deque[int] = deque()
        self.entry_bytes: deque[int] = deque()
        self.bytes = 0
        self.last_timestamp: datetime.datetime | None = None
        self.last_folded_entry: LogEntry | None = None
        self.last_folded_index: str | None = None
        # 最近一条错误日志在 Text 中的起始位置，供“定位”按钮滚动
        self.last_error_index: str | None = None

    @property
    def count(self) -> int:
        return len(self.entry_lines)

    def reset(self) -> None:
        """清空缓冲并同步计数标签。"""
        self.entry_lines.clear()
        self.entry_bytes.clear()
        self.bytes = 0
        self.last_timestamp = None
        self.last_folded_entry = None
        self.last_folded_index = None
        self.last_error_index = None
        self._update_count_label()

    def add_entries(self, entries: Sequence[LogEntry], *, auto_scroll: bool) -> int:
        """批量插入日志，返回因超限删除的文本行数。"""
        if not entries:
            return 0

        tb = self._get_textbox()
        tb.configure(state="normal")
        for entry in entries:
            self._insert_entry(tb, entry.text, entry.timestamp)

        if auto_scroll:
            tb.see("end")
        tb.configure(state="disabled")

        removed_lines = self.trim()
        self._update_last_error_index(tb)
        self._update_count_label()
        return removed_lines

    def trim(self) -> int:
        """超过条数或字节上限时从 Text 头部删除最旧的日志。"""
        if len(self.entry_lines) <= MAX_LOG_ENTRIES and self.bytes <= MAX_LOG_BYTES:
            return 0

        removed_lines = 0
        while self.entry_lines and (
            len(self.entry_lines) > MAX_LOG_ENTRIES or self.bytes > MAX_LOG_BYTES
        ):
            removed_lines += self.entry_lines.popleft()
            self.bytes -= self.entry_bytes.popleft()

        if removed_lines <= 0:
            return 0

        tb = self._get_textbox()
        tb.configure(state="normal")
        tb.delete("1.0", f"{removed_lines + 1}.0")
        tb.configure(state="disabled")
        self._update_last_error_index(tb)
        self._update_count_label()
        if self.last_folded_index is not None and (
            int(self.last_folded_index.split(".")[0]) <= removed_lines
        ):
            self.last_folded_entry = None
            self.last_folded_index = None
        return removed_lines

    def _update_last_error_index(self, tb: tk.Text) -> None:
        """从 Text 的 error 标签范围反推最近一条错误的位置。"""
        tag_ranges = getattr(tb, "tag_ranges", None)
        if tag_ranges is None:
            # 测试替身可能只实现插入/删除，没有标签查询
            self.last_error_index = None
            return
        ranges = tag_ranges("error")
        self.last_error_index = str(ranges[-2]) if ranges else None

    def _insert_entry(self, tb: tk.Text, text: str, timestamp: datetime.datetime) -> None:
        ts = timestamp.strftime("%H:%M:%S")
        tag = get_tag_for_line(text)

        lines_before = int(tb.index("end-1c").split(".")[0])

        if (
            self.last_timestamp is not None
            and (timestamp - self.last_timestamp).total_seconds() >= 60
        ):
            tb.insert("end", "\n")
            tb.insert("end", "─" * 40 + "\n", "separator")

        self.last_timestamp = timestamp
        preview, _, folded = fold_long_log_text(text)

        # Tk 的 insert 只接受一个 tag 列表，多个标签必须打包成 tuple
        tb.insert("end", f"[{ts}] ", ("time", "body"))
        tb.insert("end", f"{preview}\n", (tag, "body"))
        if folded:
            position = tb.index("end-1c")
            tb.tag_add('long_log', f'{position} linestart', f'{position} lineend')
            self.last_folded_entry = LogEntry(timestamp, text)
            self.last_folded_index = position

        lines_after = int(tb.index("end-1c").split(".")[0])
        self.entry_lines.append(lines_after - lines_before)
        size = len(text.encode("utf-8", errors="replace"))
        self.entry_bytes.append(size)
        self.bytes += size

    def _update_count_label(self) -> None:
        self._count_label.configure(text=f"{len(self.entry_lines)} 条日志")
