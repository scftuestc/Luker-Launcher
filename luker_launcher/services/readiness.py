"""Luker 进程与本地服务的就绪状态探测。"""

import http.client
import logging
import threading
from collections.abc import Callable
from contextlib import closing
from enum import Enum
from urllib.parse import urlsplit

from luker_launcher.services.runtime import RuntimeSession

logger = logging.getLogger(__name__)


class LukerState(Enum):
    """界面使用的 Luker 运行状态。"""

    STOPPED = 'stopped'
    STARTING = 'starting'
    READY = 'ready'


class LukerReadinessMonitor:
    """在后台探测 Luker 本地服务，就绪后通知界面。

    进程存活只是启动条件；本地服务连续 required_successes 次响应后才算
    READY。进入 READY 后保持到进程退出，避免网络抖动导致呼吸灯反复闪烁。
    """

    def __init__(
        self,
        current_session: Callable[[], RuntimeSession | None],
        on_change: Callable[[], None],
        *,
        interval: float = 1.0,
        timeout: float = 1.0,
        required_successes: int = 2,
    ) -> None:
        self._current_session = current_session
        self._on_change = on_change
        self._interval = max(0.01, interval)
        self._timeout = max(0.05, timeout)
        self._required_successes = max(1, required_successes)
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(
            target=self._run,
            name="LukerReadiness",
            daemon=True,
        )
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        thread = self._thread
        if thread is not None and thread.is_alive():
            thread.join(timeout=2)
        self._thread = None

    def _run(self) -> None:
        previous: RuntimeSession | None = None
        successes = 0
        while not self._stop_event.is_set():
            session = self._current_session()
            if session is not previous:
                previous = session
                successes = 0
                self._notify()
            if session is not None and not session.ready.is_set():
                successes = successes + 1 if self._probe(session.url) else 0
                # HTTP 请求期间进程可能已退出，甚至已用同一 PID 重新启动。
                if (
                    successes >= self._required_successes
                    and not self._stop_event.is_set()
                    and self._current_session() is session
                ):
                    session.ready.set()
                    self._notify()
            self._stop_event.wait(self._interval)

    def _probe(self, url: str) -> bool:
        # 只看回环服务的首个响应，绕开代理且不跟随重定向。HTTPS 使用默认校验。
        try:
            target = urlsplit(url)
            client = (
                http.client.HTTPSConnection
                if target.scheme == "https"
                else http.client.HTTPConnection
            )
            with closing(client(target.netloc, timeout=self._timeout)) as connection:
                connection.request("GET", "/")
                with connection.getresponse():
                    return True  # 4xx/5xx 也说明目标正在监听
        except (http.client.HTTPException, OSError, ValueError):
            return False

    def _notify(self) -> None:
        try:
            self._on_change()
        except Exception:
            logger.exception("Luker 就绪状态回调失败")
