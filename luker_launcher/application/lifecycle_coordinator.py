"""关闭窗口、退出流程与幂等清理。"""

import logging
from collections.abc import Callable
from threading import Lock
from typing import Any, Protocol

from luker_launcher.application.lifecycle_state import LifecycleState
from luker_launcher.application.process_coordinator import ProcessCoordinator
from luker_launcher.application.protocols import LogSink, UiPoster
from luker_launcher.application.status_coordinator import StatusCoordinator
from luker_launcher.application.task_runner import TaskRunner
from luker_launcher.services.readiness import LukerState

logger = logging.getLogger(__name__)


class LifecycleUi(Protocol):
    def stop(self) -> None: ...


class LifecycleWindow(Protocol):
    def hide(self) -> None: ...

    def focus_force(self) -> None: ...

    def quit(self) -> None: ...


class LifecycleTray(Protocol):
    def stop(self) -> None: ...


class LifecycleConfig(Protocol):
    @property
    def close_behavior(self) -> str: ...

    @close_behavior.setter
    def close_behavior(self, value: str) -> None: ...


class LifecycleCoordinator:
    """按配置隐藏、退出或询问，并统一执行幂等清理。"""

    def __init__(
        self,
        *,
        config: LifecycleConfig,
        process: ProcessCoordinator,
        status: StatusCoordinator,
        ui: LifecycleUi,
        task_runner: TaskRunner,
        post_ui: UiPoster,
        log: LogSink,
        lifecycle: LifecycleState,
        window_provider: Callable[[], LifecycleWindow | None],
        tray_icon_provider: Callable[[], LifecycleTray | None],
        tray_ready: Callable[[], bool],
        hide_window: Callable[[], None],
        current_state: Callable[[], LukerState],
        is_updating: Callable[[], bool],
        set_running: Callable[[bool], None],
        close_dialog: Callable[..., None],
        messagebox_api: Any,
    ) -> None:
        self.config = config
        self.process = process
        self.status = status
        self.ui = ui
        self.task_runner = task_runner
        self.post_ui = post_ui
        self.log = log
        self.lifecycle = lifecycle
        self.window_provider = window_provider
        self.tray_icon_provider = tray_icon_provider
        self.tray_ready = tray_ready
        self.hide_window = hide_window
        self.current_state = current_state
        self.is_updating = is_updating
        self.set_running = set_running
        self.close_dialog = close_dialog
        self.messagebox_api = messagebox_api
        self._exit_dialog_open = False
        self._stop_lock = Lock()
        self._services_stopped = False
        self._shutdown_done = False

    @property
    def exit_dialog_open(self) -> bool:
        return self._exit_dialog_open

    def request_exit(self) -> None:
        """日志窗口关闭按钮：按配置隐藏到托盘、退出或询问。"""
        if self.is_updating():
            self.log("[警告] 正在更新 Luker，请等待完成后再退出")
            return

        window = self.window_provider()
        if self.lifecycle.exiting or self._exit_dialog_open or window is None:
            return

        behavior = self.config.close_behavior
        allow_hide = self.tray_ready() and self.tray_icon_provider() is not None

        if behavior == "exit":
            window.hide()
            self.exit()
            return

        if behavior == "tray" and allow_hide:
            self.hide_window()
            return

        self._exit_dialog_open = True
        state = self.current_state()

        def on_hide(remember: bool) -> None:
            self._exit_dialog_open = False
            if remember:
                self.config.close_behavior = "tray"
            self.hide_window()

        def on_exit(remember: bool) -> None:
            self._exit_dialog_open = False
            if remember:
                self.config.close_behavior = "exit"
            current = self.window_provider()
            if current is not None:
                current.hide()
            self.exit()

        def on_cancel() -> None:
            self._exit_dialog_open = False
            current = self.window_provider()
            if current is not None:
                current.focus_force()

        try:
            self.close_dialog(
                window,
                state,
                allow_hide=allow_hide,
                on_hide=on_hide,
                on_exit=on_exit,
                on_cancel=on_cancel,
            )
        except Exception:
            logger.exception("显示关闭窗口选择框失败，回退到系统对话框")
            self._exit_dialog_open = False
            try:
                if allow_hide:
                    answer = self.messagebox_api.askyesnocancel(
                        "关闭窗口",
                        "要隐藏到系统托盘吗？\n选择“否”将退出 Luker Launcher，选择“取消”返回。",
                        parent=window,
                    )
                    if answer is None:
                        on_cancel()
                    elif answer:
                        on_hide(False)
                    else:
                        on_exit(False)
                else:
                    confirmed = self.messagebox_api.askyesno(
                        "关闭窗口",
                        "系统托盘不可用，关闭窗口将退出 Luker Launcher。\n确定要退出吗？",
                        parent=window,
                    )
                    if confirmed:
                        on_exit(False)
                    else:
                        on_cancel()
            except Exception:
                logger.exception("显示系统关闭窗口对话框失败")

    def _begin_exit(self) -> bool:
        if self.lifecycle.exiting:
            return False
        self.lifecycle.exiting = True
        self.set_running(False)
        return True

    @staticmethod
    def _stop(name: str, stop: Callable[[], None]) -> None:
        try:
            stop()
        except Exception:
            logger.exception("停止%s失败", name)

    def _stop_services(self) -> None:
        # 主循环可能在退出线程完成前返回。等待正在进行的回收，或由主线程接手。
        with self._stop_lock:
            if self._services_stopped:
                return
            self._stop("就绪探测", self.status.stop)
            self._stop("Luker 进程", self.process.stop_all)
            self._services_stopped = True

    def exit(self) -> None:
        if self.is_updating():
            self.log("[警告] 正在更新 Luker，请等待完成后再退出")
            return
        if not self._begin_exit():
            return

        # 停止进程可能耗时数秒，放到后台，完成后再结束主循环
        def worker() -> None:
            try:
                self._stop_services()
            finally:
                if not self.post_ui.post_control(self.finish_exit):
                    logger.debug("UI 泵已停止，由主循环返回后的清理收尾")

        if not self.task_runner.run(worker):
            logger.error("启动退出线程失败，改为同步停止 Luker")
            self.finish_exit()

    def finish_exit(self) -> None:
        """停止托盘并结束 Tk 主循环。"""
        try:
            self.shutdown()
        finally:
            window = self.window_provider()
            if window is not None:
                window.quit()

    def shutdown(self) -> None:
        """主线程统一回收，覆盖启动失败、主循环异常和正常退出。"""
        if self._shutdown_done:
            return
        self._shutdown_done = True
        self._begin_exit()
        self._stop_services()
        self._stop("UI 泵", self.ui.stop)
        tray = self.tray_icon_provider()
        if tray is not None:
            self._stop("托盘", tray.stop)
