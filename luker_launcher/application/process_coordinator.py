"""Luker 进程管理协调：启动、停止、重启、路径切换与忙碌标志。"""

import logging
from collections.abc import Callable
from pathlib import Path
from typing import Protocol

from luker_launcher.application.lifecycle_state import LifecycleState
from luker_launcher.application.protocols import LogSink, UiPoster
from luker_launcher.application.task_runner import TaskRunner
from luker_launcher.endpoints import ServerAddress
from luker_launcher.paths import same_path
from luker_launcher.process.managers import LukerProcessManager
from luker_launcher.project import ProjectProfile, detect_project
from luker_launcher.services.runtime import RuntimeSession

logger = logging.getLogger(__name__)


class ProcessConfig(Protocol):
    """进程协调需要的配置能力。"""

    @property
    def luker_path(self) -> str | None: ...

    @property
    def use_pwa_mode(self) -> bool: ...

    def get_server_options(self, project: ProjectProfile) -> tuple[int | None, ServerAddress]: ...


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
        on_finished: Callable[[], None] | None = None,
    ) -> None:
        self.config = config
        self.task_runner = task_runner
        self.post_ui = post_ui
        self.log = log
        self.lifecycle = lifecycle
        self.manager_factory = manager_factory
        self.on_finished = on_finished or (lambda: None)
        self.manager: LukerProcessManager | None = None
        self.busy = False
        self._generation = 0
        self._session: RuntimeSession | None = None

    def current_session(self) -> RuntimeSession | None:
        """仅返回当前受管 PID 仍存活的那次启动。"""
        session = self._session
        manager = self.manager
        if session is None or manager is None or manager.running_pid != session.pid:
            return None
        return session if self._session is session else None

    def ensure_manager(self) -> LukerProcessManager | None:
        """确保进程管理器与当前配置的 Luker 路径保持一致。"""
        if self.lifecycle.exiting:
            return None
        manager = self.manager
        if manager is not None and manager.is_running:
            return manager

        path = self.config.luker_path
        if not path:
            return None

        if manager is None or not same_path(str(manager.luker_path), path):
            project = detect_project(Path(path))
            port, address = self.config.get_server_options(project)
            manager = self.manager_factory(
                path,
                let_luker_open_browser=not self.config.use_pwa_mode,
                project=project,
                server_port=port,
                address=address,
                is_exiting=lambda: self.lifecycle.exiting,
            )
            manager.add_log_callback(self.log)
            self.manager = manager
        else:
            self.refresh_stopped_options(manager)
        return manager

    def refresh_stopped_options(self, manager: LukerProcessManager) -> None:
        """停服后重新解析启动参数，更新期间也可能切换 config.yaml。"""
        if manager is self.manager and not manager.is_running:
            manager.let_luker_open_browser = not self.config.use_pwa_mode
            manager.project = detect_project(manager.luker_path)
            manager.server_port, manager.address = self.config.get_server_options(manager.project)

    def start_manager(self, manager: LukerProcessManager) -> RuntimeSession | None:
        """普通启动、重启及更新恢复共用此入口，调用方已串行化进程操作。"""
        if self.lifecycle.exiting or manager is not self.manager:
            return None
        if manager.is_running:
            return self.current_session()
        self._session = None
        port = manager.server_port
        if port is None:
            self.log(f"[错误] 无法确认 {manager.project.display_name} 端口，请检查端口设置")
            return None
        if not manager.start():
            return None
        pid = manager.running_pid
        if pid is None:
            self.log(f"[错误] {manager.project.display_name} 启动后立即退出，请查看日志")
            return None

        self._generation += 1
        self._session = RuntimeSession(
            self._generation,
            manager.luker_path,
            pid,
            port,
            not manager.let_luker_open_browser,
            project=manager.project,
            address=manager.address,
        )
        return self._session

    def start(self, *, on_started: Callable[[], None] | None = None) -> None:
        def started() -> None:
            self.finish_action()
            if on_started is not None and not self.lifecycle.exiting:
                on_started()

        self.run_action(lambda manager: self.start_manager(manager) is not None, on_success=started)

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
