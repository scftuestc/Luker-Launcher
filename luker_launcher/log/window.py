"""有界日志显示窗口；历史容量和 ID 由 LogStore 拥有，不依赖 UI。"""

from __future__ import annotations

import datetime
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import NamedTuple

from luker_launcher.log.store import LogEntry

MAX_DISPLAY_ENTRIES = 300
MAX_DISPLAY_BYTES = 128 * 1024
PREVIEW_CHARS = 512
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


class LogMatch(NamedTuple):
    """在原始预览中的字符范围，不使用大小写折叠后的偏移。"""

    entry_id: int
    column: int
    length: int


class LogDisplayWindow:
    """按存储的插入顺序索引历史预览，ids 只记录当前页。"""

    def __init__(
        self, max_entries: int = MAX_DISPLAY_ENTRIES, max_bytes: int = MAX_DISPLAY_BYTES
    ) -> None:
        self._max_entries = max_entries
        self._max_bytes = max_bytes
        self._entries: dict[int, WindowEntry] = {}
        self.ids: list[int] = []
        self.following = True
        self.pending = 0

    @property
    def total(self) -> int:
        return len(self._entries)

    @property
    def has_earlier(self) -> bool:
        return bool(self.ids and self.ids[0] != next(iter(self._entries)))

    @property
    def display_bytes(self) -> int:
        return sum(self._entries[entry_id].display_bytes for entry_id in self.ids)

    def append(self, entries: Sequence[LogEntry], evicted: Sequence[int]) -> None:
        """应用 LogStore 的淘汰通知，再追加新记录；容量不在这里重算。"""
        removed = set(evicted)
        if removed:
            for entry_id in removed:
                self._entries.pop(entry_id, None)
            if not self.following:
                self.ids = [entry_id for entry_id in self.ids if entry_id not in removed]
        # 一条大日志可能挤掉同批中先写入的记录。
        for entry in entries:
            if entry.id not in removed:
                self._entries[entry.id] = preview_entry(entry)
        if self.following:
            self.show_latest()
        else:
            self._update_pending()

    def replay(self, entries: Sequence[LogEntry]) -> None:
        """从历史快照重建索引，绘制当前页时不再追加历史。"""
        self._entries = {entry.id: preview_entry(entry) for entry in entries}
        self.show_latest()

    def page(self, limit: int | None = None) -> list[WindowEntry]:
        """返回当前页或重放时已可见的部分。"""
        return [self._entries[entry_id] for entry_id in self.ids[:limit]]

    def show_latest(self) -> None:
        self.following = True
        self.pending = 0
        self.ids = []
        remaining = self._max_bytes
        for entry_id in reversed(self._entries):
            remaining -= self._entries[entry_id].display_bytes
            if remaining < 0 or len(self.ids) >= self._max_entries:
                break
            self.ids.append(entry_id)
        self.ids.reverse()

    def pause_follow(self) -> None:
        self.following = False
        self._update_pending()

    def load_earlier(self) -> bool:
        """向前翻页，容量允许时保留旧首条作为视口锚点。"""
        if not self.has_earlier:
            return False
        return self._select_page(self.ids[0], earlier=True)

    def center(self, entry_id: int) -> bool:
        """先为定位目标保留容量，再填入前后文。"""
        if entry_id not in self._entries:
            return False
        return self._select_page(entry_id, earlier=False)

    def _select_page(self, entry_id: int, *, earlier: bool) -> bool:
        history = list(self._entries)
        target = history.index(entry_id)
        remaining = self._max_bytes - self._entries[entry_id].display_bytes
        if remaining < 0 or self._max_entries < 1:
            return False

        # 搜索时给后文留出约一半空间，翻页时优先显示前文。
        before = min(EARLIER_PAGE, self._max_entries - 1) if earlier else self._max_entries // 2
        budget = remaining if earlier else min(remaining, self._max_bytes // 2)
        start = target
        while start > 0 and target - start < before:
            size = self._entries[history[start - 1]].display_bytes
            if size > budget:
                break
            start -= 1
            budget -= size
            remaining -= size

        if earlier and start == target:
            # 两条不能共存时至少前进一条，避免在同一页反复加载。
            return self.center(history[target - 1])

        end = target + 1
        while end < len(history) and end - start < self._max_entries:
            size = self._entries[history[end]].display_bytes
            if size > remaining:
                break
            remaining -= size
            end += 1
        self.ids = history[start:end]
        self.following = False
        self.pending = len(history) - end if earlier else 0
        return True

    def contains(self, entry_id: int) -> bool:
        return entry_id in self._entries

    def search(self, query: str) -> list[LogMatch]:
        """查询变化时扫描有界历史，每条预览只保留首个命中。"""
        return self.matches(self._entries, query)

    def matches(self, entry_ids: Iterable[int], query: str) -> list[LogMatch]:
        """实时日志只检查新增 ID，不重新扫描历史或 Text。"""
        folded = query.casefold()
        if not folded:
            return []
        return [
            result
            for entry_id in entry_ids
            if (result := self._match(entry_id, folded)) is not None
        ]

    def _match(self, entry_id: int, query: str) -> LogMatch | None:
        entry = self._entries.get(entry_id)
        if entry is None:
            return None
        preview = entry.preview
        folded = preview.casefold()
        start = folded.find(query)
        if start < 0:
            return None
        if len(folded) == len(preview):
            return LogMatch(entry_id, start, len(query))

        # 例如 ß 折叠为 ss。仅在长度变化时映射回原文的起止字符。
        offsets = [i for i, char in enumerate(preview) for _ in char.casefold()]
        column = offsets[start]
        length = offsets[start + len(query) - 1] - column + 1
        return LogMatch(entry_id, column, length)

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
        self.ids.clear()
        self.following = True
        self.pending = 0

    def _update_pending(self) -> None:
        if not self.ids:
            self.pending = self.total
        else:
            self.pending = self.total - list(self._entries).index(self.ids[-1]) - 1
