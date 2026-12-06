"""有界日志显示窗口；历史容量和 ID 由 LogStore 拥有，不依赖 UI。"""

from __future__ import annotations

import datetime
from collections.abc import Callable, Sequence
from dataclasses import dataclass

from luker_launcher.log.store import LogEntry

MAX_DISPLAY_ENTRIES = 300
MAX_DISPLAY_BYTES = 128 * 1024
PREVIEW_CHARS = 512
PREVIEW_SUFFIX = ' … [此条日志过长，已折叠；请查看原文]'
EARLIER_PAGE = 60


def fold_long_log_text(text: str, limit: int = PREVIEW_CHARS) -> tuple[str, int, bool]:
    """只限制送入 Text 的单条预览，完整原文仍由有界历史保存。"""
    if len(text) <= limit:
        return text, len(text), False
    preview = f'{text[:limit]} … [此条日志过长，已折叠 {len(text) - limit:,} 字符；请查看原文]'
    return preview, len(text), True


@dataclass(frozen=True)
class WindowEntry:
    id: int
    timestamp: datetime.datetime
    text: str
    preview: str
    display_bytes: int
    folded: bool


def preview_entry(entry: LogEntry) -> WindowEntry:
    preview, _length, folded = fold_long_log_text(entry.text)
    return WindowEntry(
        entry.id,
        entry.timestamp,
        entry.text,
        preview,
        len(preview.encode('utf-8', errors='replace')),
        folded,
    )


class LogDisplayWindow:
    """只保存当前渲染 ID；历史 ID 用于分页，不复制完整日志文本。"""

    def __init__(
        self, max_entries: int = MAX_DISPLAY_ENTRIES, max_bytes: int = MAX_DISPLAY_BYTES
    ) -> None:
        self._max_entries = max_entries
        self._max_bytes = max_bytes
        self.on_changed: Callable[[], None] | None = None
        self._entries: dict[int, WindowEntry] = {}
        self._history_ids: list[int] = []
        self.ids: list[int] = []
        self.following = True
        self.pending = 0

    @property
    def total(self) -> int:
        return len(self._history_ids)

    @property
    def has_earlier(self) -> bool:
        return bool(self.ids and self._history_ids and self.ids[0] != self._history_ids[0])

    @property
    def display_bytes(self) -> int:
        return sum(self._entries[entry_id].display_bytes for entry_id in self.ids)

    def append(self, entries: Sequence[LogEntry], evicted: Sequence[int]) -> None:
        """应用 LogStore 的淘汰通知，再追加新记录；容量不在这里重算。"""
        for entry_id in evicted:
            self._entries.pop(entry_id, None)
        self._history_ids = [entry_id for entry_id in self._history_ids if entry_id not in evicted]
        self.ids = [entry_id for entry_id in self.ids if entry_id not in evicted]
        for entry in entries:
            self._entries[entry.id] = preview_entry(entry)
            self._history_ids.append(entry.id)
        if self.following:
            self.ids.extend(entry.id for entry in entries)
            self._trim(at_end=True)
        self._update_pending()

    def replay(self, entries: Sequence[LogEntry], target_id: int | None = None) -> None:
        """同一 LogStore 对象重放不改变 ID；只选择可见范围。"""
        self._entries = {entry.id: preview_entry(entry) for entry in entries}
        self._history_ids = [entry.id for entry in entries]
        if target_id is None:
            self.show_latest()
        else:
            self.center(target_id)
        self._notify()

    def show_latest(self) -> None:
        self.following = True
        self.pending = 0
        self.ids = self._history_ids[-self._max_entries :]
        self._trim(at_end=True)
        self._notify()

    def pause_follow(self) -> None:
        self.following = False
        self._update_pending()

    def load_earlier(self) -> bool:
        """以旧首条为锚点加载前文，UI 负责恢复其视口位置。"""
        if not self.has_earlier:
            return False
        first = self._history_ids.index(self.ids[0])
        self.following = False
        self.ids = self._history_ids[max(0, first - EARLIER_PAGE) :]
        self._trim(at_end=False)
        self._update_pending()
        self._notify()
        return True

    def center(self, entry_id: int) -> bool:
        if entry_id not in self._entries:
            return False
        target = self._history_ids.index(entry_id)
        self.following = False
        self.pending = 0
        self.ids = self._history_ids[max(0, target - self._max_entries // 2) :]
        self._trim(at_end=False)
        self._notify()
        return True

    def contains(self, entry_id: int) -> bool:
        return entry_id in self._entries

    def get(self, entry_id: int) -> WindowEntry | None:
        return self._entries.get(entry_id)

    def search(self, query: str) -> list[tuple[int, int]]:
        """查询变化时扫描有界历史；每条日志只保留预览中的首个命中。"""
        folded = query.casefold()
        if not folded:
            return []
        return [
            result
            for entry_id in self._history_ids
            if (result := self._match(entry_id, folded)) is not None
        ]

    def matches(self, entry_ids: Sequence[int], query: str) -> list[tuple[int, int]]:
        """实时日志只检查新增 ID，不重新扫描历史或 Text。"""
        folded = query.casefold()
        if not folded:
            return []
        return [
            result
            for entry_id in entry_ids
            if (result := self._match(entry_id, folded)) is not None
        ]

    def _match(self, entry_id: int, query: str) -> tuple[int, int] | None:
        entry = self._entries.get(entry_id)
        if entry is None:
            return None
        column = entry.preview.casefold().find(query)
        return (entry_id, column) if column >= 0 else None

    def text_position(self, entry_id: int, column: int = 0) -> tuple[str, str] | None:
        """每次窗口变化后按当前 ID 重新计算，不缓存 Text 行号。"""
        if entry_id not in self.ids:
            return None
        line = self.ids.index(entry_id) + 1
        return f'{line}.{column + 11}', f'{line}.end'

    def last_folded(self) -> WindowEntry | None:
        return next(
            (
                self._entries[entry_id]
                for entry_id in reversed(self.ids)
                if self._entries[entry_id].folded
            ),
            None,
        )

    def reset(self) -> None:
        self._entries.clear()
        self._history_ids.clear()
        self.ids.clear()
        self.following = True
        self.pending = 0

    def _trim(self, *, at_end: bool) -> None:
        if at_end:
            self.ids = self.ids[-self._max_entries :]
            size = 0
            first = len(self.ids)
            for index in range(len(self.ids) - 1, -1, -1):
                size += self._entries[self.ids[index]].display_bytes
                if size > self._max_bytes:
                    break
                first = index
            self.ids = self.ids[first:]
            return
        self.ids = self.ids[: self._max_entries]
        size = 0
        end = len(self.ids)
        for index, entry_id in enumerate(self.ids):
            size += self._entries[entry_id].display_bytes
            if size > self._max_bytes:
                end = index + 1
                break
        self.ids = self.ids[:end]

    def _update_pending(self) -> None:
        if self.following or not self.ids:
            self.pending = 0
            return
        last = self._history_ids.index(self.ids[-1])
        self.pending = self.total - last - 1

    def _notify(self) -> None:
        if self.on_changed is not None:
            self.on_changed()
