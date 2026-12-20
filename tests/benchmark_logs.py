"""手动测量日志泵、重放和搜索。使用隐藏 Tk Text，计时不含轮询等待。"""

import tkinter as tk
from collections import deque
from math import ceil
from statistics import median
from time import perf_counter

from luker_launcher.log.pipeline import MAX_LOG_LINES_PER_CYCLE, MAX_LOG_QUEUE_SIZE, LogController
from luker_launcher.log.store import MAX_LOG_BYTES, MAX_LOG_ENTRIES
from luker_launcher.log.window import MAX_DISPLAY_BYTES, MAX_DISPLAY_ENTRIES
from luker_launcher.ui.log_view.display import LogDisplay
from tests.support.widgets import FakeWidget


def report(label, samples):
    p95 = sorted(samples)[ceil(len(samples) * 0.95) - 1]
    print(
        f"{label}  n={len(samples)}  p50={median(samples) * 1000:.3f} ms  p95={p95 * 1000:.3f} ms"
    )


def measure(root, payload, *, auto_scroll=True):
    text = tk.Text(root)
    # 隐藏且未布局的 Text 只有 1 像素宽，自动滚动会按单字折行。
    text.place(x=0, y=0, width=880, height=380)
    root.update_idletasks()
    assert text.winfo_width() == 880
    display = LogDisplay(lambda: text, FakeWidget())
    pending = deque()
    visible = False

    def schedule(delay, callback):
        pending.append(callback)
        return str(len(pending))

    def paint(page):
        display.apply_window(page, count=controller.display.total, auto_scroll=auto_scroll)

    controller = LogController(
        schedule=schedule,
        cancel=lambda job: pending.clear(),
        exists=lambda: True,
        viewable=lambda: visible,
        reset_display=display.reset,
        apply_window=paint,
        adjust_search=lambda ids: None,
        has_query=lambda: False,
        on_search_rerun=lambda ids: None,
    )
    # 等宽序号使每条 UTF-8 字节数相同，行数和字节上限可分别核对。
    size = len(f"event 00000 {payload}".encode())
    queued = min(MAX_LOG_QUEUE_SIZE, MAX_LOG_BYTES // size)
    kept = min(queued, MAX_LOG_ENTRIES)
    print(f"line={size} B  auto_scroll={auto_scroll}  queued={queued}  history={kept}")
    for index in range(10_000):
        controller.add_log(f"event {index:05d} {payload}")
    start = perf_counter()
    for _ in range(ceil(queued / MAX_LOG_LINES_PER_CYCLE)):
        controller.drain_once()
    print(f"hidden drain={(perf_counter() - start) * 1000:.3f} ms")
    assert controller.needs_rebuild and not display.entry_ids

    visible = True
    replay, search, live = [], [], []
    for _ in range(21):
        start = perf_counter()
        controller.refresh()
        while pending:
            pending.popleft()()
        replay.append(perf_counter() - start)
        start = perf_counter()
        matches = controller.find_text("EVENT")
        search.append(perf_counter() - start)
        assert [match.entry_id for match in matches] == list(range(queued - kept + 1, queued + 1))
        assert display.entry_ids == controller.display.ids
        assert len(display.entry_ids) <= MAX_DISPLAY_ENTRIES
        assert display.display_bytes <= MAX_DISPLAY_BYTES
    assert "event 09999 " in text.get("1.0", "end")
    print(f"page={len(display.entry_ids)}  preview={display.display_bytes} B")
    for index in range(100):
        for _ in range(MAX_LOG_LINES_PER_CYCLE):
            controller.add_log(f"event {index:05d} {payload}")
        start = perf_counter()
        controller.drain_once()
        live.append(perf_counter() - start)
    assert "event 00099 " in text.get("1.0", "end")
    assert controller.display.total == kept
    assert display.entry_ids == controller.display.ids
    assert display.display_bytes <= MAX_DISPLAY_BYTES
    report("replay", replay)
    report("search", search)
    report("live batch", live)
    text.destroy()


if __name__ == "__main__":
    root = tk.Tk()
    root.withdraw()
    try:
        measure(root, "x" * 100)
        measure(root, "长" * 2048)
        # 仍写入同一页，只省略 Text.see，单独观察自动滚动开销。
        measure(root, "长" * 2048, auto_scroll=False)
    finally:
        root.destroy()
