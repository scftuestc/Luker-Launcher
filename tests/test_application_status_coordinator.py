import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

from luker_launcher.application.status_coordinator import StatusCoordinator
from luker_launcher.services.readiness import LukerState
from luker_launcher.services.runtime import RuntimeSession


class StatusCoordinatorTests(unittest.TestCase):
    def setUp(self):
        self.session = RuntimeSession(1, Path("C:/Luker"), 123, 8123, True)
        self.current = self.session
        self.process = SimpleNamespace(manager=object(), current_session=lambda: self.current)
        self.poster = Mock()
        self.factory = Mock()
        self.app_running = True
        self.applied = []
        self.tray = []
        self.scheduled = []
        self.coordinator = StatusCoordinator(
            process=self.process,
            post_ui=self.poster,
            apply_state=self.applied.append,
            update_tray_status=self.tray.append,
            schedule=lambda delay, callback: self.scheduled.append((delay, callback)),
            is_running=lambda: self.app_running,
            readiness_factory=self.factory,
        )
        self.coordinator.start()

    def test_monitor_uses_live_session_provider_and_starts(self):
        current_session, _on_change = self.factory.call_args.args
        self.factory.return_value.start.assert_called_once_with()
        self.assertIs(current_session(), self.session)
        self.current = None
        self.assertIsNone(current_session())

    def test_stopped_without_live_session_even_if_old_session_was_ready(self):
        self.session.ready.set()
        self.current = None
        self.assertIs(self.coordinator.current_state(), LukerState.STOPPED)

    def test_starting_when_process_alive_but_service_not_ready(self):
        self.assertIs(self.coordinator.current_state(), LukerState.STARTING)

    def test_ready_when_service_is_ready(self):
        self.session.ready.set()
        self.assertIs(self.coordinator.current_state(), LukerState.READY)

    def queued_refresh(self):
        _provider, on_change = self.factory.call_args.args
        on_change()
        self.assertEqual(self.applied, [])
        self.poster.post.assert_called_once()
        callback, key = self.poster.post.call_args.args
        self.assertEqual(key, "luker_state")
        return callback

    def test_stale_callback_recomputes_current_ready_state(self):
        callback = self.queued_refresh()
        self.session.ready.set()
        callback()
        self.assertEqual(self.applied, [LukerState.READY])

    def test_queued_ready_callback_cannot_mark_reused_pid_ready(self):
        self.session.ready.set()
        callback = self.queued_refresh()
        self.current = RuntimeSession(
            2, self.session.path, self.session.pid, self.session.port, True
        )
        callback()
        self.assertEqual(self.applied, [LukerState.STARTING])

    def test_queued_ready_callback_after_exit_reports_stopped(self):
        self.session.ready.set()
        callback = self.queued_refresh()
        self.current = None
        callback()
        self.assertEqual(self.applied, [LukerState.STOPPED])

    def test_apply_state_is_deduplicated(self):
        self.coordinator.refresh()
        self.coordinator.refresh()
        self.session.ready.set()
        self.coordinator.refresh()
        self.assertEqual(self.applied, [LukerState.STARTING, LukerState.READY])

    def test_update_without_manager_does_not_touch_tray(self):
        self.process.manager = None
        self.current = None
        self.coordinator.update()
        self.assertEqual(self.tray, [])
        self.assertEqual(self.applied, [])

    def test_update_reports_tray_and_current_state(self):
        self.coordinator.update()
        self.session.ready.set()
        self.coordinator.update()
        self.current = None
        self.coordinator.update()
        self.assertEqual(self.tray, [True, True, False])
        self.assertEqual(self.applied, [LukerState.STARTING, LukerState.READY, LukerState.STOPPED])

    def test_schedule_poll_updates_and_requeues(self):
        self.coordinator.schedule_poll()
        self.assertEqual(self.applied, [LukerState.STARTING])
        self.assertEqual(self.scheduled, [(2000, self.coordinator.schedule_poll)])

    def test_schedule_poll_logs_failure_and_requeues(self):
        self.coordinator.update = Mock(side_effect=RuntimeError("boom"))
        with self.assertLogs("luker_launcher.application.status_coordinator", level="ERROR"):
            self.coordinator.schedule_poll()
        self.assertEqual(len(self.scheduled), 1)

    def test_schedule_poll_stops_when_app_is_not_running(self):
        self.app_running = False
        self.coordinator.schedule_poll()
        self.assertEqual(self.scheduled, [])

    def test_stop_stops_readiness(self):
        self.coordinator.stop()
        self.factory.return_value.stop.assert_called_once_with()


if __name__ == "__main__":
    unittest.main()
