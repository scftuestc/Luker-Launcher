"""Luker 进程管理协调：启动、停止、重启、路径切换与忙碌标志。"""

import logging
from collections.abc import Callable
from typing import Protocol

from luker_launcher.application.lifecycle_state import LifecycleState
from luker_launcher.application.protocols import LogSink, UiPoster
from luker_launcher.application.task_runner import TaskRunner
from luker_launcher.process.managers import LukerProcessManager
from luker_launcher.services.version import same_path

logger = logging.getLogger(__name__)


class ProcessConfig(Protocol):
    """进程协调需要的配置能力。"""

    @property
    def luker_path(self) -> str | None: ...

    @property
    def use_pwa_mode(self) -> bool: ...

    def get_server_port(self) -> int: ...


class ProcessCoordinator:
    """持有当前 Luker 进程管理器，并串行化启停操作。"""

    def __init__(
        self,
        *,
        config: ProcessConfig,
        task_runner: TaskRunner,
        post_ui: UiPoster,
        log: LogSink,
        lifecycle: LifecycleState,
        manager_factory: Callable[..., LukerProcessManager] = LukerProcessManager,
        on_status_reset: Callable[[], None] | None = None,
        on_manager_replaced: Callable[[], None] | None = None,
        on_finished: Callable[[], None] | None = None,
    ) -> None:
        self.config = config
        self.task_runner = task_runner
        self.post_ui = post_ui
        self.log = log
        self.lifecycle = lifecycle
        self.manager_factory = manager_factory
        self.on_status_reset = on_status_reset or (lambda: None)
        self.on_manager_replaced = on_manager_replaced or (lambda: None)
        self.on_finished = on_finished or (lambda: None)
        self.manager: LukerProcessManager | None = None
        self.busy = False

    def ensure_manager(self) -> LukerProcessManager | None:
        """确保进程管理器与当前配置的 Luker 路径保持一致。"""
        path = self.config.luker_path
        if not path or self.lifecycle.exiting:
            return None

        manager = self.manager
        if manager is None or not same_path(str(manager.luker_path), path):
            if manager is not None and manager.is_running:
                # 运行中不热切换，避免意外中断正在工作的进程
                return manager

            manager = self._create_manager(path)
            self.manager = manager
            self.on_manager_replaced()
        else:
            manager.let_luker_open_browser = not self.config.use_pwa_mode
            manager.server_port = self.config.get_server_port()

        return manager

    def _create_manager(self, path: str) -> LukerProcessManager:
        manager = self.manager_factory(
            path,
            let_luker_open_browser=not self.config.use_pwa_mode,
            server_port=self.config.get_server_port(),
            is_exiting=lambda: self.lifecycle.exiting,
        )
        manager.add_log_callback(self.log)
        return manager

    def start(self) -> None:
        if self.busy or self.lifecycle.exiting:
            return
        self.on_status_reset()
        self.run_action(lambda manager: manager.start())

    def stop(self) -> None:
        self.run_action(lambda manager: manager.stop())

    def restart(self) -> None:
        """先停服，主线程确认路径并接管后再启动。"""
        if self.busy or self.lifecycle.exiting:
            return
        path = self.config.luker_path
        if not path:
            self.log("[错误] 未配置 Luker 路径")
            return

        def resume() -> None:
            if self.lifecycle.exiting:
                self.finish_action()
                return
            current = self.config.luker_path
            if not current or not same_path(current, path):
                self.log("[警告] Luker 路径已再次更改，取消重启")
                self.finish_action()
                return

            # 此时旧进程已经停止，ensure_manager 可以安全地切换目录。
            self.busy = False
            self.start()

        def stop_before_restart(manager: LukerProcessManager) -> bool:
            if manager.stop():
                return True
            self.log("[错误] 旧 Luker 进程未停止或清理失败，已取消重启")
            return False

        self.log("[信息] 正在重启 Luker...")
        self.run_action(stop_before_restart, on_success=resume)

    def run_action(
        self,
        action: Callable[[LukerProcessManager], bool],
        *,
        on_success: Callable[[], None] | None = None,
    ) -> None:
        """后台操作完成后只经主线程控制队列续接下一步。"""
        if self.busy or self.lifecycle.exiting:
            return

        manager = self.ensure_manager()
        if manager is None:
            self.log("[错误] 未配置 Luker 路径")
            return

        def worker() -> None:
            done = self.finish_action
            try:
                if self.lifecycle.exiting:
                    return
                succeeded = action(manager)
                if succeeded and on_success is not None:
                    done = on_success
            except Exception:
                logger.exception("执行进程操作失败")
                self.log("[错误] 进程操作失败，请查看日志")
            finally:
                if not self.post_ui.post_control(done):
                    self.busy = False

        self.start_worker(worker)

    def start_worker(
        self,
        worker: Callable[[], None],
        *,
        on_failure: Callable[[], None] | None = None,
        context: str = "进程操作",
    ) -> bool:
        """启动一次进程操作；线程创建失败时复位 busy 并执行 on_failure。"""
        self.busy = True
        if not self.task_runner.run(worker):
            self.busy = False
            logger.error("%s线程启动失败", context)
            if on_failure is not None:
                on_failure()
            return False
        return True

    def finish_action(self) -> None:
        """结束一次进程操作：复位 busy 并刷新状态。"""
        self.busy = False
        self.on_finished()

    def stop_all(self) -> None:
        """退出时主线程已禁止接管新实例，只需回收当前管理器。"""
        manager = self.manager
        if manager is not None and not manager.stop():
            logger.warning("Luker 未能确认正常退出，请检查进程日志")
