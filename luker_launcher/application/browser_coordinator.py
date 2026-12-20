"""手动打开页面，或在首次启动的受管实例就绪后打开 PWA。"""

import logging
import time
from collections.abc import Callable
from typing import Protocol

from luker_launcher.application.lifecycle_state import LifecycleState
from luker_launcher.application.process_coordinator import ProcessCoordinator
from luker_launcher.application.protocols import LogSink, UiPoster
from luker_launcher.application.task_runner import TaskRunner
from luker_launcher.project import ProjectProfile
from luker_launcher.services.runtime import RuntimeSession

logger = logging.getLogger(__name__)

BROWSER_WAIT_TIMEOUT_SECONDS = 30


class BrowserConfig(Protocol):
    """没有受管实例时，手动打开页面所需的配置。"""

    @property
    def use_pwa_mode(self) -> bool: ...

    def get_browser_target(self) -> tuple[ProjectProfile, str | None]: ...


class BrowserCoordinator:
    """在主线程处理就绪通知和超时，实际打开操作交给后台线程。"""

    def __init__(
        self,
        *,
        process: ProcessCoordinator,
        config: BrowserConfig,
        task_runner: TaskRunner,
        post_ui: UiPoster,
        log: LogSink,
        open_browser: Callable[..., bool],
        lifecycle: LifecycleState,
        schedule: Callable[[int, Callable[[], None]], object],
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.process = process
        self.config = config
        self.task_runner = task_runner
        self.post_ui = post_ui
        self.log = log
        self.open_browser = open_browser
        self.lifecycle = lifecycle
        self.schedule = schedule
        self.clock = clock
        self._busy = False
        self._auto_allowed = True
        self._pending: RuntimeSession | None = None
        self._deadline = 0.0

    @property
    def busy(self) -> bool:
        return self._busy

    @property
    def auto_pending(self) -> bool:
        return self._pending is not None

    def schedule_auto_open_if_needed(self) -> None:
        """仅由首次启动的成功回调调用，手动打开可提前取消。"""
        if not self._auto_allowed or self.lifecycle.exiting:
            return
        self._auto_allowed = False
        session = self.process.current_session()
        if session is None or not session.use_pwa_mode:
            return
        self._pending = session
        self._deadline = self.clock() + BROWSER_WAIT_TIMEOUT_SECONDS
        self.schedule(BROWSER_WAIT_TIMEOUT_SECONDS * 1000, self.on_state_change)
        self.on_state_change()

    def on_state_change(self) -> None:
        """复用当前会话的就绪事件，排除已停止、被替换或正在停服的实例。"""
        session = self._pending
        if session is None:
            return
        if (
            self.lifecycle.exiting
            or self.process.busy
            or self.process.current_session() is not session
        ):
            self._pending = None
        elif self.clock() >= self._deadline:
            self._pending = None
            self.log(f"[启动器] 等待 {session.project.display_name} 启动超时，请手动打开浏览器")
        elif session.ready.is_set():
            self._pending = None
            self._open(session, automatic=True)

    def open(self) -> None:
        """手动打开不等待就绪，且取消尚未执行的自动请求。"""
        self._auto_allowed = False
        self._pending = None
        self._open(self.process.current_session(), automatic=False)

    def _open(self, session: RuntimeSession | None, *, automatic: bool) -> None:
        if self.lifecycle.exiting or self._busy:
            return
        if session is None:
            project, url = self.config.get_browser_target()
            if not url:
                self.log(f"[错误] 无法确认 {project.display_name} 端口，请检查端口设置")
                return
            prefer_pwa = self.config.use_pwa_mode
        else:
            project, url = session.project, session.browser_url
            prefer_pwa = session.use_pwa_mode
        self._busy = True

        def worker() -> None:
            try:
                if self.lifecycle.exiting or self.process.current_session() is not session:
                    return
                if automatic:
                    if self.process.busy:
                        return
                    self.log(
                        f"[启动器] 检测到 {project.display_name} 已启动，正在打开沉浸应用窗口..."
                    )
                self.open_browser(url, prefer_pwa=prefer_pwa, project=project)
            finally:
                if not self.post_ui.post_control(self._finish_open):
                    self._busy = False

        if not self.task_runner.run(worker):
            self._busy = False
            logger.error("启动浏览器打开线程失败")

    def _finish_open(self) -> None:
        self._busy = False
