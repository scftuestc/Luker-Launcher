"""日志管线：线程安全队列、分批重放与日志控制器。"""

from collections import deque
from collections.abc import Callable, Sequence
from threading import Lock

from luker_launcher.log.store import MAX_LOG_BYTES, LogEntry, LogStore
from luker_launcher.log.window import LogDisplayWindow, WindowEntry

# 每条队列每轮最多处理的日志行数
MAX_LOG_LINES_PER_CYCLE = 10
# 等待渲染的日志队列上限，超出条数或字节时丢弃最旧的行
MAX_LOG_QUEUE_SIZE = 5000
# 日志泵的轮询间隔（毫秒）
ACTIVE_POLL_MS = 10
VISIBLE_POLL_MS = 100
HIDDEN_POLL_MS = 500
# 实时日志到达后合并搜索刷新，避免每批日志都全量扫描
LIVE_SEARCH_REFRESH_MS = 250
# 重放时每批插入的日志条数和让出主线程的间隔
REPLAY_BATCH_SIZE = 200
REPLAY_YIELD_MS = 1


class BoundedLogQueue:
    """线程安全的日志行队列，同时限制行数和 UTF-8 字节数。"""

    def __init__(self, max_lines: int, max_bytes: int) -> None:
        self._items: deque[tuple[str, int]] = deque()
        self._bytes = 0
        self._max_lines = max_lines
        self._max_bytes = max_bytes
        self._lock = Lock()

    @staticmethod
    def _size(line: str) -> int:
        return len(line.encode("utf-8", errors="replace"))

    def put(self, line: str) -> None:
        size = self._size(line)
        with self._lock:
            self._items.append((line, size))
            self._bytes += size
            while self._items and (
                len(self._items) > self._max_lines or self._bytes > self._max_bytes
            ):
                _, removed_size = self._items.popleft()
                self._bytes -= removed_size

    def get_nowait(self) -> str | None:
        with self._lock:
            if not self._items:
                return None
            line, size = self._items.popleft()
            self._bytes -= size
            return line

    def empty(self) -> bool:
        with self._lock:
            return not self._items

    def clear(self) -> None:
        with self._lock:
            self._items.clear()
            self._bytes = 0


class LogController:
    """维护日志存储、队列和重放状态，不直接操作 Tk 控件。"""

    def __init__(
        self,
        *,
        schedule: Callable[[int, Callable[[], None]], str],
        cancel: Callable[[str], None],
        exists: Callable[[], bool],
        viewable: Callable[[], bool],
        reset_display: Callable[[], None],
        apply_window: Callable[[list[WindowEntry]], None],
        adjust_search: Callable[[Sequence[int]], None],
        has_query: Callable[[], bool],
        on_search_rerun: Callable[[Sequence[int]], None],
        on_replay_state_change: Callable[[bool], None] | None = None,
    ) -> None:
        self._schedule = schedule
        self._cancel = cancel
        self._exists = exists
        self._viewable = viewable
        self._reset_display = reset_display
        self._apply_window = apply_window
        self._adjust_search = adjust_search
        self._has_query = has_query
        self._on_search_rerun = on_search_rerun
        self._on_replay_state_change = on_replay_state_change

        self._evicted: list[int] = []
        self._store = LogStore(on_evict=self._on_evict)
        self.display = LogDisplayWindow()
        self._pending_search: list[int] = []
        self._queue = BoundedLogQueue(MAX_LOG_QUEUE_SIZE, MAX_LOG_BYTES)
        # 屏幕文本是否已与 store 脱节，下次可见时需要整段重建
        self._needs_rebuild = False
        self._started = False
        self._pump_job: str | None = None
        self._search_job: str | None = None
        self._replay_job: str | None = None

    @property
    def replaying(self) -> bool:
        return self._replay_job is not None

    @property
    def needs_rebuild(self) -> bool:
        return self._needs_rebuild

    @property
    def last_error(self) -> LogEntry | None:
        """最近一条错误；供错误横幅使用。"""
        return self._store.last_error()

    def find_text(self, query: str) -> list[tuple[int, int]]:
        return self.display.search(query)

    def original(self, entry_id: int) -> LogEntry | None:
        """原文只在当前有界存储中存在；淘汰后不保留 UI 引用。"""
        return next((entry for entry in self._store.snapshot() if entry.id == entry_id), None)

    def matches(self, entry_ids: Sequence[int], query: str) -> list[tuple[int, int]]:
        return self.display.matches(entry_ids, query)

    def load_earlier(self) -> bool:
        return self.display.load_earlier()

    def show_latest(self) -> None:
        self.display.show_latest()

    def center(self, entry_id: int) -> bool:
        return self.display.center(entry_id)

    def _on_evict(self, entry_id: int) -> None:
        """只收集本轮日志泵的淘汰记录。"""
        self._evicted.append(entry_id)

    def start(self) -> None:
        """启动日志泵；重复调用不产生第二条轮询链。"""
        if self._started:
            return
        self._started = True
        self._pump()

    def stop(self) -> None:
        """停止日志泵并取消当前重放。"""
        self._started = False
        self._cancel_search_refresh()
        self._cancel_replay()
        self._notify_replay(False)
        if self._pump_job is not None:
            self._cancel(self._pump_job)
            self._pump_job = None

    def add_log(self, line: str) -> None:
        """把一行 Luker 日志放入队列。"""
        self._queue.put(line)

    def drain_once(self) -> None:
        """执行一轮日志泵，但不续排；供测试和调试使用。"""
        if not self._exists():
            return
        if self._needs_rebuild and self._viewable():
            self.refresh()
        # 重放期间的新日志留在原有有界队列，下一轮日志泵继续处理。
        if not self.replaying:
            self._drain_queue()

    def refresh(self) -> None:
        """只建一次历史索引，分批绘制当前页。"""
        self._cancel_search_refresh()
        self._cancel_replay()
        self._notify_replay(True)
        self.display.replay(self._store.snapshot())
        self._evicted.clear()
        self._reset_display()
        self._needs_rebuild = False
        if self.display.ids:
            self._schedule_replay(REPLAY_BATCH_SIZE)
        else:
            self._on_replay_finished()

    def _schedule_replay(self, limit: int) -> None:
        self._replay_job = self._schedule(REPLAY_YIELD_MS, lambda: self._render_replay(limit))

    def _render_replay(self, limit: int) -> None:
        if not self.replaying:
            return
        self._replay_job = None
        if not self._exists():
            return
        # 每批只扩大目标页的可见前缀，Text 复用上一批已绘制的记录。
        self._apply_window(self.display.page(limit))
        if limit < len(self.display.ids):
            self._schedule_replay(limit + REPLAY_BATCH_SIZE)
        else:
            self._on_replay_finished()

    def _cancel_replay(self) -> None:
        if self._replay_job is not None:
            self._cancel(self._replay_job)
            self._replay_job = None

    def clear(self) -> None:
        """清空历史、队列和当前显示。"""
        self._cancel_search_refresh()
        self._cancel_replay()
        self._notify_replay(False)
        self._store.clear()
        self._queue.clear()
        self.display.reset()
        self._reset_display()
        self._evicted.clear()
        self._needs_rebuild = False

    def on_show(self) -> None:
        """窗口显示时补上隐藏期间积压的日志。"""
        if self._needs_rebuild and not self.replaying:
            self.refresh()

    def on_hide(self) -> None:
        """窗口隐藏时中断重放，下次显示再重建。"""
        if self.replaying or self._search_job is not None:
            self._needs_rebuild = True
        self._cancel_search_refresh()
        self._cancel_replay()
        self._notify_replay(False)

    def _pump(self) -> None:
        self._pump_job = None
        if not self._started or not self._exists():
            self._started = False
            return

        self.drain_once()
        if not self._started:
            return
        if not self._queue.empty():
            delay = ACTIVE_POLL_MS
        else:
            # 隐藏到托盘时降低轮询频率
            delay = VISIBLE_POLL_MS if self._viewable() else HIDDEN_POLL_MS
        self._pump_job = self._schedule(delay, self._pump)

    def _drain_queue(self) -> None:
        """取一批日志写入存储；窗口可见时渲染。"""
        entries = []
        for _ in range(MAX_LOG_LINES_PER_CYCLE):
            line = self._queue.get_nowait()
            if line is None:
                break

            entries.append(self._store.append(line))

        if not entries:
            return

        evicted, self._evicted = self._evicted, []
        if not self._viewable():
            # 恢复时以存储快照为准，隐藏期间无需保留淘汰通知。
            self._needs_rebuild = True
            return

        self.display.append(entries, evicted=evicted)
        self._apply_window(self.display.page())
        if evicted:
            self._adjust_search(evicted)
            self._pending_search = [i for i in self._pending_search if self.display.contains(i)]
        if self._has_query():
            self._pending_search.extend(e.id for e in entries if self.display.contains(e.id))
            if self._pending_search:
                self._schedule_search_refresh()

    def _schedule_search_refresh(self) -> None:
        """合并实时日志触发的增量搜索，避免每批日志都全量扫描。"""
        if self._search_job is not None:
            return
        self._search_job = self._schedule(LIVE_SEARCH_REFRESH_MS, self._run_search_refresh)

    def _run_search_refresh(self) -> None:
        self._search_job = None
        pending, self._pending_search = self._pending_search, []
        if pending and self._has_query():
            self._on_search_rerun(pending)

    def _cancel_search_refresh(self) -> None:
        self._pending_search.clear()
        if self._search_job is None:
            return
        self._cancel(self._search_job)
        self._search_job = None

    def _notify_replay(self, active: bool) -> None:
        if self._on_replay_state_change is not None:
            self._on_replay_state_change(active)

    def _on_replay_finished(self) -> None:
        self._notify_replay(False)
        if self._has_query():
            self._on_search_rerun([])
