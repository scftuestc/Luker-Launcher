"""Luker 运行状态协调：就绪探测、三态计算与状态轮询。"""

import logging
from collections.abc import Callable

from luker_launcher.application.process_coordinator import ProcessCoordinator
from luker_launcher.application.protocols import UiPoster
from luker_launcher.services.readiness import LukerReadinessMonitor, LukerState

logger = logging.getLogger(__name__)

STATUS_POLL_INTERVAL = 2
STATUS_POLL_INTERVAL_MS = STATUS_POLL_INTERVAL * 1000
UI_KEY_LUKER_STATE = "luker_state"


class StatusCoordinator:
    """综合进程存活和本地服务探测结果，向界面通知三态。"""

    def __init__(
        self,
        *,
        process: ProcessCoordinator,
        post_ui: UiPoster,
        apply_state: Callable[[LukerState], None],
        update_tray_status: Callable[[bool], None],
        schedule: Callable[[int, Callable[[], None]], object],
        is_running: Callable[[], bool],
        readiness_factory: Callable[..., LukerReadinessMonitor] = LukerReadinessMonitor,
        poll_interval_ms: int = STATUS_POLL_INTERVAL_MS,
    ) -> None:
        self.process = process
        self.post_ui = post_ui
        self.apply = apply_state
        self.update_tray_status = update_tray_status
        self.schedule = schedule
        self.is_running = is_running
        self.readiness_factory = readiness_factory
        self.poll_interval_ms = poll_interval_ms
        self.last_state: LukerState | None = None
        self._readiness: LukerReadinessMonitor | None = None

    def start(self) -> None:
        self._readiness = self.readiness_factory(
            self.process.current_session,
            self.on_luker_state_change,
        )
        self._readiness.start()

    def stop(self) -> None:
        readiness = self._readiness
        if readiness is not None:
            readiness.stop()

    def current_state(self) -> LukerState:
        """综合进程存活和本地服务探测结果，返回界面使用的三态。"""
        session = self.process.current_session()
        if session is None:
            return LukerState.STOPPED
        return LukerState.READY if session.ready.is_set() else LukerState.STARTING

    def on_luker_state_change(self) -> None:
        """只唤醒主线程，不携带可能已过期的探测状态。"""
        self.post_ui.post(self.refresh, UI_KEY_LUKER_STATE)

    def refresh(self) -> None:
        self.apply_state(self.current_state())

    def apply_state(self, state: LukerState) -> None:
        if state is self.last_state:
            return
        self.last_state = state
        self.apply(state)

    def update(self) -> None:
        manager = self.process.manager
        if manager is None:
            return
        state = self.current_state()
        self.update_tray_status(state is not LukerState.STOPPED)
        self.apply_state(state)

    def schedule_poll(self) -> None:
        """在 Tk 主线程按固定间隔检查进程状态，不再单独占用监控线程。"""
        if not self.is_running():
            return

        try:
            self.update()
        except Exception:
            logger.exception("更新进程状态失败")
        finally:
            if self.is_running():
                self.schedule(self.poll_interval_ms, self.schedule_poll)
